import os
import re
import io
import zipfile
import requests
import pandas as pd
from datetime import date
from pathlib import Path
from typing import List, Optional, Tuple, Dict
from parsel import Selector
from bs4 import BeautifulSoup, Comment
from dbfread import DBF

from database import db_conn, new_group_code

# --------------------------- Config básica ---------------------------

BASE_URL = os.environ.get("SUNAT_BASE_URL", "http://www.aduanet.gob.pe").rstrip("/")
DL_DIR    = Path(os.environ.get("DOWNLOAD_DIR", "./downloads"))
DL_DIR.mkdir(parents=True, exist_ok=True)

HEADERS = {"User-Agent": "Mozilla/5.0 (compatible; AduanasScraper/1.0)"}

# Sesión HTTP compartida (mantiene cookies entre pasos)
SESS = requests.Session()
SESS.headers.update(HEADERS)
TIMEOUT = 45

def ABS(path: str) -> str:
    return path if path.startswith("http") else f"{BASE_URL}{path}"

# ---------------------- Utilidades de normalización --------------------

def normalizar_partida(s: str) -> str:
    p = re.sub(r"[^0-9]", "", s or "")
    if len(p) != 10:
        raise ValueError("La subpartida debe tener 10 dígitos (con o sin puntos).")
    return p

def split_por_anno(dini: date, dfin: date) -> List[Tuple[date, date]]:
    out = []
    year = dini.year
    while year <= dfin.year:
        a = date(year, 1, 1) if year > dini.year else dini
        b = date(year, 12, 31) if year < dfin.year else dfin
        out.append((a, b))
        year += 1
    return out

# ---------------------- Paso 1: Buscar subpartidas ---------------------

def _parse_subpartidas_tabla(html: str) -> List[Dict[str, str]]:
    sel = Selector(text=html)
    rows = []
    # Cualquier <tr> con primera <a> que tenga nro tipo 0000.00.00.00
    for tr in sel.css("tr"):
        a = tr.css("a[href]")
        tds = tr.css("td")
        if a and len(tds) >= 2:
            nro = a[0].xpath("normalize-space(string())").get("")
            if re.match(r"^\d{4}\.\d{2}\.\d{2}\.\d{2}$", nro):
                desc = tds[1].xpath("normalize-space(string())").get("")
                href = a[0].attrib.get("href", "")
                rows.append({"nro_partida": nro, "descripcion": desc, "href": href})
    return rows

def buscar_subpartidas(termino: str) -> pd.DataFrame:
    t = (termino or "").strip()
    # Si ya es 10 dígitos, devolvemos fila manual + (opcional) confirmación
    dig = re.sub(r"[^0-9]", "", t)
    if len(dig) == 10:
        return pd.DataFrame([{
            "nro_partida": f"{dig[0:4]}.{dig[4:6]}.{dig[6:8]}.{dig[8:10]}",
            "descripcion": "(Ingresada manualmente)",
            "href": f"/servlet/EAIScroll?Partida={dig}&Desc="
        }])

    # Init session with home page to get cookies
    try:
        SESS.get(BASE_URL, timeout=TIMEOUT)
    except Exception as e:
        print(f"Warning: Could not load base URL: {e}")

    # Carga AIScrollini (inicializa estado + JS)
    try:
        r0 = SESS.get(ABS("/servlet/AIScrollini"), timeout=TIMEOUT)
        if r0.status_code == 500:
            print("AIScrollini returned 500 (expected behavior sometimes). Proceeding to fallback.")
        else:
            r0.raise_for_status()
    except Exception as e:
         print(f"Error accessing AIScrollini: {e}")

    # Intentar deducir el destino que arma consultar() del sitio
    target = None
    if 'r0' in locals() and r0.ok:
        for m in re.finditer(r"location\.href\s*=\s*'(?P<path>/servlet/[^']+?Desc=)'", r0.text):
            target = m.group("path")
            break
    
    print(f"Target deduced: {target}")

    if not target:
        target = "/servlet/EAIScroll?Desc="
        # Fallback a rutas conocidas
        for p in ("/servlet/EAIScrollini", "/servlet/EAIScroll"):
            print(f"Trying fallback: {p} with term '{t}'")
            try:
                r = SESS.get(ABS(p), params={"Desc": t}, timeout=TIMEOUT)
                print(f"Fallback {p} status: {r.status_code}")
                if r.ok:
                    rows = _parse_subpartidas_tabla(r.text)
                    print(f"Rows found: {len(rows)}")
                    if rows:
                        return pd.DataFrame(rows)
            except Exception as ex:
                print(f"Fallback error on {p}: {ex}")

    # Ejecutar la “consulta” como lo haría el botón
    try:
        # Use simple concatenation if possible or quote
        url_target = ABS(f"{target}{requests.utils.quote(t)}")
        # Fix: sometimes target already has query params, ensure we append correctly
        if '?' not in target:
             # This largely depends on what target string we got. 
             # Usually standard one is /servlet/EAIScroll?Desc=
             pass
        
        r1 = SESS.get(url_target, timeout=TIMEOUT)
        if r1.ok:
            rows = _parse_subpartidas_tabla(r1.text)
            return pd.DataFrame(rows)
    except Exception as e:
        print(f"Error searching subpartidas: {e}")

    return pd.DataFrame([])

# ----------------- Paso 2: Enviar requerimiento SUNAT ------------------

def enviar_requerimiento(partida10: str, f_ini: date, f_fin: date, formato: str) -> Dict[str, str]:
    """Devuelve {ok, req_id, message}"""
    try:
        p10 = normalizar_partida(partida10)
    except ValueError as e:
        return {"ok": False, "req_id": "", "message": str(e)}

    f1 = f_ini.strftime("%d/%m/%Y")
    f2 = f_fin.strftime("%d/%m/%Y")
    formato_code = {"DBF": "D", "TXT": "T", "AMBOS": "A"}[formato]

    # Visitar el formulario antes (establece cookies/estado)
    form_paths = [
        "/cl-ad-itestdesp/FrmConsultaSumin.jsp",
        "/cl-ad-itsuministro/FrmConsultaSumin.jsp"
    ]
    for fp in form_paths:
        try:
            SESS.get(ABS(fp), params={"tcon": "B"}, timeout=TIMEOUT)
        except:
            pass 

    payload = {
        "PARTIDA": p10,
        "FECINI": f1,
        "FECFIN": f2,
        "TODAS_ADUANAS": "on",
        "TODOS_PAISES": "on",
        "FORMATO": formato_code,
        "tcon": "B",
    }
    paths = [
        "/cl-ad-itestdesp/SEGrabaReq",
        "/cl-ad-itestdesp/SEGRABAREQ",
        "/cl-ad-itestdesp/SEGrabaReq.jsp",
        "/cl-ad-itsuministro/SEGrabaReq",
        "/cl-ad-itsuministro/SEGRABAREQ",
        "/cl-ad-itsuministro/SEGrabaReq.jsp",
    ]
    last_text = ""
    req_id = ""
    ok = False
    for p in paths:
        try:
            r = SESS.post(ABS(p), data=payload, timeout=TIMEOUT)
            last_text = r.text
            # Look for success pattern: NNNNNNNN.CON
            m = re.search(r"(\d{8})\.CON", last_text)
            if r.ok and m:
                req_id = m.group(1)
                ok = True
                break
        except requests.RequestException as ex:
            last_text = str(ex)
    return {"ok": ok, "req_id": req_id, "message": ("OK" if ok else last_text[:400])}

def enviar_reqs_por_anno(partidas: List[str], d_ini: date, d_fin: date, formato: str) -> Dict:
    conn = db_conn()
    group_code = new_group_code(conn)
    results = []
    for p in partidas:
        for a,b in split_por_anno(d_ini, d_fin):
            out = enviar_requerimiento(p, a, b, formato)
            conn.execute("""INSERT OR IGNORE INTO requerimientos
                            (partida,fecha_ini,fecha_fin,formato,req_id,ok,message)
                            VALUES (?,?,?,?,?,?,?)""",
                         (normalizar_partida(p),
                          a.strftime("%d/%m/%Y"),
                          b.strftime("%d/%m/%Y"),
                          formato,
                          out["req_id"], int(out["ok"]), out["message"]))
            if out["ok"]:
                conn.execute("""INSERT INTO group_reqs(group_code,req_id,partida,fecha_ini,fecha_fin,formato)
                                VALUES (?,?,?,?,?,?)""",
                             (group_code, out["req_id"], normalizar_partida(p),
                              a.strftime("%d/%m/%Y"), b.strftime("%d/%m/%Y"), formato))
            results.append({"partida": normalizar_partida(p),
                            "fecha_ini": a.strftime("%d/%m/%Y"),
                            "fecha_fin": b.strftime("%d/%m/%Y"),
                            "formato": formato, **out})
    conn.commit()
    conn.close()
    return {"group_code": group_code, "rows": results}

# ----------------- Paso 3: Estado / Descarga / Unión DBF ---------------

def listar_descargas(req_id: Optional[str] = None) -> List[Dict[str, str]]:
    url = ABS("/cl-ad-itsuministro/descargaS01Alias")
    try:
        r = SESS.get(url, params={"accion": "cargarFrmDescargarResultado"}, timeout=TIMEOUT)
        r.raise_for_status()
    except Exception as e:
        print(f"Error fetching download list: {e}")
        return []

    soup = BeautifulSoup(r.text, "lxml")
    out = []
    for tr in soup.find_all("tr"):
        tds = tr.find_all("td")
        if len(tds) >= 7:
            arch_td = tds[6]
            archivo_text = arch_td.get_text(strip=True)
            if not archivo_text:
                continue
            link_js = None
            a = arch_td.find("a")
            if a and a.has_attr("href") and a["href"].startswith("javascript:"):
                link_js = a["href"]
            link_directo = None
            for c in arch_td.find_all(string=lambda x: isinstance(x, Comment)):
                m = re.search(r'href="(?P<path>/descarga-ad/[^"]+)"', str(c))
                if m:
                    link_directo = ABS(m.group("path"))
                    break
            row = {
                "fecha_registro": tds[0].get_text(strip=True),
                "fecha_ini": tds[1].get_text(strip=True),
                "hora_ini": tds[2].get_text(strip=True),
                "hora_fin": tds[3].get_text(strip=True),
                "estado": tds[4].get_text(strip=True),
                "registros": tds[5].get_text(strip=True),
                "archivo": archivo_text,
                "link_js": link_js,
                "link_directo": link_directo
            }
            if (req_id is None) or (req_id in archivo_text):
                out.append(row)
    return out

def resolver_link_js(link_js: str) -> Optional[str]:
    m = re.search(r"jsDescargarArchivo\('(?P<file>[^']+)'\s*,\s*'(?P<ymd>\d{8})'\s*,\s*'(?P<hms>\d{6})'\)", link_js or "")
    if not m:
        return None
    file = m.group("file")
    # Ruta más común observada en la web de SUNAT:
    return ABS(f"/descarga-ad/aduanas/seinfest/dbsumi/{file}")

def estados_por_group(group_code: str) -> pd.DataFrame:
    conn = db_conn()
    df_reqs = pd.read_sql_query(
        "SELECT req_id, partida, fecha_ini, fecha_fin, formato FROM group_reqs WHERE group_code=? ORDER BY req_id",
        conn, params=(group_code,))
    conn.close()
    if df_reqs.empty:
        return pd.DataFrame()
    estados = []
    for req_id in df_reqs["req_id"].tolist():
        rows = listar_descargas(req_id)
        if not rows:
            estados.append({"req_id": req_id, "estado": "No encontrado", "archivo": None, "link": None})
        else:
            r = rows[0]
            link = r.get("link_directo") or resolver_link_js(r.get("link_js") or "")
            estados.append({"req_id": req_id, "estado": r["estado"], "archivo": r["archivo"], "link": link})
    out = pd.DataFrame(estados)
    if not out.empty:
        ready = out["link"].notna() & out["estado"].str.contains("Reporte", case=False, na=False)
        out["listo"] = ready
        out["pct_ok"] = round(100.0 * ready.sum() / len(out), 2)
        out["group_code"] = group_code
    return out

def leer_dbf_bytes(content: bytes) -> pd.DataFrame:
    bio = io.BytesIO(content)
    try:
        table = DBF(bio, load=True, encoding="latin-1", ignore_missing_memofile=True)
        rows = list(table)
        df = pd.DataFrame(rows)
        if not df.empty:
            df.columns = [c.upper() for c in df.columns]
        return df
    except Exception as e:
        print(f"Error parseando DBF: {e}")
        return pd.DataFrame()

def leer_zip_dbf(path: Path) -> pd.DataFrame:
    frames = []
    try:
        with zipfile.ZipFile(path) as z:
            for name in z.namelist():
                if name.lower().endswith(".dbf"):
                    with z.open(name) as f:
                        frames.append(leer_dbf_bytes(f.read()))
        return pd.concat(frames, ignore_index=True) if frames else pd.DataFrame()
    except Exception as e:
        print(f"Error reading ZIP {path}: {e}")
        return pd.DataFrame()

def descargar_y_unir(group_code: str) -> pd.DataFrame:
    df_est = estados_por_group(group_code)
    if df_est.empty or "listo" not in df_est.columns or not df_est["listo"].all():
        return pd.DataFrame()
    conn = db_conn()
    gdir = DL_DIR / group_code
    gdir.mkdir(parents=True, exist_ok=True)
    frames = []
    for _, row in df_est.iterrows():
        link = row["link"]
        req_id = row["req_id"]
        if not link:
            continue
        try:
            resp = SESS.get(link, timeout=120)
            resp.raise_for_status()
            fname = (row["archivo"] or f"{req_id}.ZIP").replace("/", "_")
            fpath = gdir / fname
            with open(fpath, "wb") as f:
                f.write(resp.content)
            df = leer_zip_dbf(fpath)
            frames.append(df)
            conn.execute("""INSERT INTO downloads(group_code,req_id,filename,saved_path,rows)
                            VALUES (?,?,?,?,?)""",
                         (group_code, req_id, fname, str(fpath), len(df)))
        except Exception as e:
            print(f"Error downloading/processing {link}: {e}")

    conn.commit()
    conn.close()
    return pd.concat(frames, ignore_index=True) if frames else pd.DataFrame()
