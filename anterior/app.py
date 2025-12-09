import os
from datetime import date
from pathlib import Path
import pandas as pd
import streamlit as st

from sunat.flows import (
    buscar_subpartidas_texto,
    generar_reqs_por_anio,
    estado_y_link,
)
from sunat.dbf_utils_wrappers import read_zip_or_dbf
from sunat.client import SunatClient


st.set_page_config(page_title="SUNAT Exportaciones — Subpartida", layout="wide")
st.title("SUNAT Exportaciones — Subpartida")

# Sidebar configuration
st.sidebar.header("Configuración")
base = st.sidebar.text_input(
    "Base URL (opcional)", value=os.getenv("SUNAT_BASE_URL", "http://www.aduanet.gob.pe")
)
outdir = Path(
    st.sidebar.text_input(
        "Carpeta de descargas", value=str(Path.cwd() / "downloads")
    )
)
outdir.mkdir(parents=True, exist_ok=True)

# Tabs
tab1, tab2, tab3 = st.tabs(
    ["1) Buscar subpartidas", "2) Enviar requerimiento(s)", "3) Resultados y descarga"]
)


# Tab 1: Buscar subpartidas
with tab1:
    st.subheader("Buscar por descripción (ej.: palta, arándano, mandarina)")
    termino = st.text_input("Descripción o subpartida (10 dígitos)")
    if st.button("Buscar", key="buscar_subpartidas"):
        with st.spinner("Consultando AIScrollini / fallbacks..."):
            try:
                df = buscar_subpartidas_texto(termino, base=base or None)
                if df.empty:
                    st.warning(
                        "Sin resultados. Prueba con otra descripción o ingresa la subpartida exacta (10 dígitos)."
                    )
                else:
                    st.success(f"{len(df)} resultado(s).")
                    st.dataframe(df, use_container_width=True)
                    st.session_state["subpartidas_df"] = df
            except Exception as e:
                st.error(f"Error buscando subpartidas: {e}")

# Tab 2: Enviar requerimientos
with tab2:
    st.subheader("Generar requerimiento(s) por año")
    st.caption(
        "Ingresa una subpartida (10 dígitos, con o sin puntos). Si el rango cubre varios años, se generan N requerimientos."
    )
    partida = st.text_input(
        "Subpartida (10 dígitos, con o sin puntos)", value="0810400000"
    )
    c1, c2, c3 = st.columns(3)
    with c1:
        f_ini = st.date_input(
            "Fecha inicio", value=date(date.today().year, 1, 1), key="fecha_ini"
        )
    with c2:
        f_fin = st.date_input("Fecha fin", value=date.today(), key="fecha_fin")
    with c3:
        formato = st.selectbox("Formato", ["DBF", "TXT", "AMBOS"], index=0)

    if st.button("Enviar requerimiento(s)", key="enviar_reqs"):
        try:
            with st.spinner("Enviando requerimientos por año..."):
                df = generar_reqs_por_anio(
                    partida, f_ini, f_fin, base=base or None, formato=formato
                )
            st.dataframe(df, use_container_width=True)
            ok_rows = df[df["ok"] == True]
            if ok_rows.empty:
                st.warning(
                    "No se obtuvo req_id. Revisa la subpartida, fechas o vuelve a intentar."
                )
            else:
                ids = ", ".join(ok_rows["req_id"].astype(str).tolist())
                st.success(f"req_id generados: {ids}")
                st.session_state["req_ids"] = ok_rows["req_id"].astype(str).tolist()
        except Exception as e:
            st.error(f"Error enviando requerimientos: {e}")

# Tab 3: Resultados y descarga
with tab3:
    st.subheader("Consultar estado y descargar/combinar")
    default_req = ",".join(st.session_state.get("req_ids", []))
    req_text = st.text_input(
        "req_id (separa varios con coma)", value=default_req, key="req_id_input"
    )

    # Consultar estado
    if st.button("Consultar estado", key="consultar_estado"):
        try:
            rows = []
            for rid in [r.strip() for r in req_text.split(",") if r.strip()]:
                info = estado_y_link(rid, base=base or None)
                rows.append(info)
            if not rows:
                st.warning("No se ingresaron req_id válidos.")
            else:
                df = pd.DataFrame(rows)
                st.dataframe(df, use_container_width=True)
                st.session_state["estado_df"] = df
        except Exception as e:
            st.error(f"Error consultando estado: {e}")

    # Descargar y unir
    if st.button("Descargar y unir", key="descargar_unir"):
        try:
            df_estado = st.session_state.get("estado_df")
            if df_estado is None or df_estado.empty:
                st.warning("Primero consulta el estado.")
            else:
                frames = []
                client = SunatClient(base_url=base or None)
                for _, row in df_estado.iterrows():
                    rid = str(row["req_id"])
                    link = row.get("link")
                    if not link:
                        st.info(f"{rid}: aún sin link disponible.")
                        continue
                    st.write(f"Descargando {rid}...")
                    r = client.session.get(link, timeout=120)
                    r.raise_for_status()
                    zpath = outdir / f"{rid}.zip"
                    with open(zpath, "wb") as f:
                        f.write(r.content)
                    df_zip = read_zip_or_dbf(zpath)
                    if df_zip is not None and not df_zip.empty:
                        frames.append(df_zip)
                if frames:
                    merged = pd.concat(frames, ignore_index=True)
                    st.success(f"Filas combinadas: {len(merged)}")
                    st.dataframe(merged.head(200), use_container_width=True)
                    csv_bytes = merged.to_csv(index=False).encode("utf-8")
                    st.download_button(
                        "Descargar CSV",
                        csv_bytes,
                        file_name="sunat_exportaciones.csv",
                        mime="text/csv",
                    )
                else:
                    st.warning(
                        "No se pudieron combinar filas (¿ZIPs sin DBF aún disponibles?)."
                    )
        except Exception as e:
            st.error(f"Error al descargar/unir: {e}")