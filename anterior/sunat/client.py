"""
client.py
=========

Implementación de un cliente HTTP para interactuar con el portal de
exportaciones de SUNAT.  Esta clase centraliza las solicitudes y
parsing necesarios para buscar subpartidas, enviar requerimientos y
consultar la lista de descargas.  Está pensada para ser utilizada
como biblioteca dentro de scripts o notebooks.

Nota: este cliente no utiliza Selenium ni automatización de
navegadores; en su lugar, utiliza únicamente la biblioteca ``requests``
para realizar peticiones HTTP y ``BeautifulSoup`` para analizar el
código HTML.  Debido a la naturaleza de los sitios web de SUNAT,
algunas rutas y formularios pueden cambiar sin aviso.  Si el código
deja de funcionar, será necesario inspeccionar de nuevo el HTML.
"""

from __future__ import annotations

import datetime as _dt
import os
import re
from typing import Dict, List, Optional

import requests
from bs4 import BeautifulSoup

from . import parsing


class SunatClient:
    """Cliente para interactuar con el portal de exportaciones de SUNAT.

    La clase mantiene una sesión HTTP para preservar cookies entre
    solicitudes.  Proporciona métodos para buscar subpartidas por
    descripción, enviar requerimientos y consultar la tabla de
    descargas.  Además, puede reconstruir enlaces de descarga a partir
    de llamadas JavaScript.

    Parameters
    ----------
    base_url: str, optional
        URL base del portal.  Por defecto es ``http://www.aduanet.gob.pe``.
    timeout: int, optional
        Tiempo de espera en segundos para las solicitudes.
    """

    def __init__(self, base_url: Optional[str] = None, timeout: int = 30) -> None:
        self.base_url = (base_url or os.getenv("SUNAT_BASE_URL", "http://www.aduanet.gob.pe")).rstrip('/')
        self.session = requests.Session()
        self.session.headers.update({
            "User-Agent": "Mozilla/5.0 (compatible; SunatClient/1.0)",
        })
        self.timeout = timeout

    def _abs_url(self, path: str) -> str:
        """Convierte una ruta relativa en una URL absoluta.
        Si ``path`` ya empieza por ``http``, se devuelve tal cual.
        """
        if path.startswith("http"):
            return path
        return f"{self.base_url}{path}"

    # -----------------------------------------------------------------
    # 1) Búsqueda de subpartidas
    # -----------------------------------------------------------------
    def buscar_subpartidas(self, termino: str) -> List[Dict[str, str]]:
        """Busca subpartidas por descripción.

        Si ``termino`` tiene 10 dígitos (con o sin puntos), se asume
        que es una subpartida exacta y se devuelve una lista con un
        único registro construido manualmente.  En caso contrario, se
        consulta la página ``AIScrollini`` para emular la función
        ``consultar()`` mediante la extracción de la ruta de búsqueda
        del script.  Se intentan varias rutas de fallback en caso de
        error.

        Parameters
        ----------
        termino: str
            Palabra clave o código de subpartida.  Puede contener
            puntos.  Si contiene 10 dígitos, se considera código
            exacto.

        Returns
        -------
        List[dict]
            Cada elemento del listado incluye ``nro_partida``,
            ``descripcion`` y ``href``.  Puede estar vacío si no se
            encuentran resultados.
        """
        termino = (termino or "").strip()
        # Si ya es un código de 10 dígitos (ignorando puntos), devolver manual
        digits = re.sub(r"[^0-9]", "", termino)
        if len(digits) == 10:
            # reconstruir con puntos
            nro = f"{digits[0:4]}.{digits[4:6]}.{digits[6:8]}.{digits[8:10]}"
            return [
                {
                    "nro_partida": nro,
                    "descripcion": "(Ingresada manualmente)",
                    "href": f"/servlet/EAIScroll?Partida={digits}&Desc="
                }
            ]

        # Intentar cargar AIScrollini sin parámetros para obtener el script
        urls = [
            "/servlet/AIScrollini",
            "/servlet/EAIScrollini",
            "/servlet/EAIScroll",
        ]
        consult_path = None
        for path in urls:
            try:
                resp = self.session.get(self._abs_url(path), timeout=self.timeout)
                if not resp.ok:
                    continue
                consult_path = parsing.deduce_consult_path(resp.text)
                if consult_path:
                    break
            except Exception:
                continue

        # Si no se pudo deducir ruta de consulta, probar con fallbacks directos
        candidate_paths = []
        if consult_path:
            candidate_paths.append(consult_path)
        # Fallbacks: EAIScrollini y EAIScroll con Desc directo
        candidate_paths.extend([
            "/servlet/EAIScrollini?Desc=",
            "/servlet/EAIScroll?Desc=",
        ])

        results: List[Dict[str, str]] = []
        for cpath in candidate_paths:
            url = self._abs_url(cpath + requests.utils.quote(termino))
            try:
                r = self.session.get(url, timeout=self.timeout)
                if not r.ok:
                    continue
                results = parsing.parse_subpartida_table(r.text)
                # si se encuentran, detener
                if results:
                    return results
            except Exception:
                continue
        return results

    # -----------------------------------------------------------------
    # 2) Envío de requerimientos
    # -----------------------------------------------------------------
    def enviar_requerimiento(
        self,
        partida: str,
        fecha_ini: str,
        fecha_fin: str,
        formato: str = "DBF",
    ) -> Dict[str, str]:
        """Envía un requerimiento de exportación.

        El portal de SUNAT divide los requerimientos por año y requiere
        campos específicos.  Esta función construye un diccionario
        adecuado para el envío.  El parámetro ``formato`` puede ser
        ``DBF``, ``TXT`` o ``AMBOS``.

        Se intentan varias rutas de ``SEGrabaReq`` (mayúsculas y
        minúsculas) y se incluye una cabecera ``Referer`` que apunta a
        ``FrmConsultaSumin.jsp?tcon=B``, ya que el servidor espera
        provenir de esa página.  Si la respuesta contiene un
        identificador de requerimiento, se devuelve en la clave
        ``req_id``.  De lo contrario, se incluye el contenido de la
        respuesta truncado bajo la clave ``message``.

        Parameters
        ----------
        partida: str
            Subpartida numérica de 10 dígitos (sin puntos).
        fecha_ini: str
            Fecha inicial en formato ``dd/mm/yyyy``.
        fecha_fin: str
            Fecha final en formato ``dd/mm/yyyy``.
        formato: str
            Formato de archivo deseado: ``DBF``, ``TXT`` o ``AMBOS``.

        Returns
        -------
        Dict[str,str]
            Diccionario con claves ``partida``, ``fecha_ini``,
            ``fecha_fin``, ``formato``, ``req_id`` (si se obtuvo) y
            ``message`` (si ocurrió un error o no se identificó ``req_id``).
        """
        # Normalizar subpartida a 10 dígitos
        digits = re.sub(r"[^0-9]", "", partida or "")
        if len(digits) != 10:
            raise ValueError("La subpartida debe contener 10 dígitos")
        formato = formato.upper()
        formato_code = {"DBF": "D", "TXT": "T", "AMBOS": "A"}.get(formato, "D")
        payload = {
            "PARTIDA": digits,
            "FECINI": fecha_ini,
            "FECFIN": fecha_fin,
            "TODAS_ADUANAS": "on",
            "TODOS_PAISES": "on",
            "FORMATO": formato_code,
            "tcon": "B",
        }
        referer = self._abs_url("/cl-ad-itestdesp/FrmConsultaSumin.jsp?tcon=B")
        headers = {"Referer": referer}

        result: Dict[str, str] = {
            "partida": digits,
            "fecha_ini": fecha_ini,
            "fecha_fin": fecha_fin,
            "formato": formato,
            "req_id": "",
            "message": "",
        }
        # posibles rutas (mayúsculas/minúsculas) para SEGrabaReq
        paths = [
            "/cl-ad-itestdesp/SEGrabaReq",
            "/cl-ad-itestdesp/SEGRABAREQ",
            "/cl-ad-itestdesp/segrareq",
        ]
        for path in paths:
            try:
                r = self.session.post(self._abs_url(path), data=payload, headers=headers, timeout=self.timeout)
                text = r.text
                req_id = parsing.extract_req_id(text)
                if req_id:
                    result["req_id"] = req_id
                    result["message"] = "OK"
                    return result
            except Exception as e:
                result["message"] = str(e)
                continue
        # no se encontró req_id
        result["message"] = (text[:500] if 'text' in locals() else "No se obtuvo req_id")
        return result

    # -----------------------------------------------------------------
    # 3) Descargas / Resultados
    # -----------------------------------------------------------------
    def listar_descargas(self, req_id: Optional[str] = None) -> List[Dict[str, str]]:
        """Consulta la página de resultados y devuelve la lista de descargas.

        Si ``req_id`` se proporciona, se filtrarán las filas cuyo
        archivo comience con dicho ID.  Cada elemento de la lista
        contiene ``req_id``, ``archivo``, ``estado``, ``link_js`` y
        ``link_directo``.  Si ``link_directo`` está presente, indica
        que el enlace directo al ZIP está disponible; de lo contrario,
        puede reconstruirse a partir de ``link_js`` usando la función
        ``reconstruct_from_js``.

        Parameters
        ----------
        req_id: Optional[str]
            Identificador de requerimiento (8 dígitos).  Si se
            especifica, se filtrarán sólo las filas correspondientes.

        Returns
        -------
        List[dict]
            Filas con información de descargas.
        """
        url = self._abs_url("/cl-ad-itsuministro/descargaS01Alias")
        try:
            r = self.session.get(url, params={"accion": "cargarFrmDescargarResultado"}, timeout=self.timeout)
            r.raise_for_status()
        except Exception as e:
            raise RuntimeError(f"No se pudo cargar la página de descargas: {e}")
        rows = parsing.parse_descargas_table(r.text)
        if req_id:
            rows = [row for row in rows if row.get("req_id") == req_id]
        # Convertir path relativo en absoluto si link_directo existe
        for row in rows:
            if row.get("link_directo"):
                row["link_directo"] = self._abs_url(row["link_directo"])
        return rows

    def get_download_link(self, row: Dict[str, str]) -> Optional[str]:
        """Obtiene el enlace de descarga para una fila.

        Si la fila contiene ``link_directo``, lo devuelve.  De lo
        contrario, si contiene ``link_js``, se intenta reconstruir el
        enlace utilizando la función de parsing.  Si no se puede
        obtener un enlace, devuelve ``None``.

        Parameters
        ----------
        row: Dict[str,str]
            Fila retornada por ``listar_descargas``.

        Returns
        -------
        Optional[str]
            Enlace completo al archivo ZIP, o ``None`` si no está
            disponible.
        """
        if row.get("link_directo"):
            return row["link_directo"]
        base = self.base_url
        link = parsing.reconstruct_from_js(row.get("link_js"), base_url=base)
        return link