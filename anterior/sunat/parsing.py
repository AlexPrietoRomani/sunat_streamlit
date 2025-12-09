"""
parsing.py
==========

Funciones auxiliares para analizar páginas HTML de SUNAT y extraer
información relevante.  Se utilizan para deducir la URL de búsqueda de
subpartidas, analizar tablas de resultados y reconstruir enlaces de
descarga.

Todas las funciones están separadas de las clases de cliente para
facilitar la prueba unitaria y el reuso.
"""

from __future__ import annotations

import re
from typing import List, Optional

from bs4 import BeautifulSoup, Comment


def deduce_consult_path(html: str) -> Optional[str]:
    """Busca en el HTML de la página AIScrollini el destino del
    formulario de búsqueda.  La página incluye un script con una
    llamada ``consultar()`` que asigna ``location.href`` a una ruta que
    termina en ``Desc=``.  Esta función extrae y devuelve ese
    fragmento de ruta sin el parámetro de descripción.  Si no se
    encuentra el patrón, devuelve ``None``.

    Parameters
    ----------
    html: str
        Código HTML de la página ``AIScrollini``.

    Returns
    -------
    Optional[str]
        La ruta relativa (comenzando con ``/``) utilizada por el
        script para la búsqueda de subpartidas, o ``None`` si no se
        encuentra.
    """
    soup = BeautifulSoup(html, "lxml")
    scripts = soup.find_all("script")
    for sc in scripts:
        js = sc.string or ""
        # patrón 1: location.href='.../servlet/EAIScrollini?Desc=' + ...
        m = re.search(r"location\.href\s*=\s*'(/servlet/[^']+?Desc=)'", js)
        if m:
            return m.group(1)
        # patrón 2: form.action='.../servlet/EAIScrollini'; form.submit()
        m2 = re.search(r"action\s*=\s*'(/servlet/[^']+?)'", js)
        if m2 and 'Desc' in js:
            return m2.group(1) + "?Desc="
    return None


def parse_subpartida_table(html: str) -> List[dict]:
    """Extrae filas de subpartidas de la tabla de resultados.

    Cada fila contiene un número de partida (por ejemplo
    ``0804.40.00.00``) y una descripción.  La función devuelve una
    lista de diccionarios con claves ``nro_partida``, ``descripcion`` y
    ``href`` que corresponde al enlace relativo de la fila, si
    estuviera presente.

    Parameters
    ----------
    html: str
        Código HTML de la página de resultados de ``EAIScrollini`` o
        ``EAIScroll``.

    Returns
    -------
    List[dict]
        Una lista de registros extraídos de la tabla.  Si no se
        encuentra ninguna fila, se devuelve una lista vacía.
    """
    soup = BeautifulSoup(html, "lxml")
    rows = []
    for tr in soup.find_all("tr"):
        a = tr.find("a", href=True)
        tds = tr.find_all("td")
        if a and len(tds) >= 2:
            nro = a.get_text(strip=True)
            # asegurarse de que tiene patrón de subpartida con puntos
            if re.match(r"^\d{4}\.\d{2}\.\d{2}\.\d{2}$", nro):
                desc = tds[1].get_text(" ", strip=True)
                rows.append({
                    "nro_partida": nro,
                    "descripcion": desc,
                    "href": a['href']
                })
    return rows


def extract_req_id(html: str) -> Optional[str]:
    """Extrae el identificador de requerimiento (.CON) de la
    respuesta HTML de ``SEGrabaReq``.

    La respuesta suele contener una cadena como ``XXXXXXX.CON`` o
    ``XXXXXXXX.CON`` donde ``X`` es un dígito.  Se busca un patrón de
    ocho dígitos seguido de ``.CON``.  Si se encuentra, se devuelve
    sólo los ocho dígitos; de lo contrario, se devuelve ``None``.

    Parameters
    ----------
    html: str
        Código HTML devuelto por el servidor al enviar el
        requerimiento.

    Returns
    -------
    Optional[str]
        El identificador numérico de 8 dígitos del requerimiento, o
        ``None`` si no se encuentra.
    """
    m = re.search(r"(\d{8})\.CON", html)
    return m.group(1) if m else None


def parse_descargas_table(html: str) -> List[dict]:
    """Analiza la tabla de descargas en la página de "Resultados".

    La página de descargas contiene una tabla con filas que incluyen
    información de estado, número de registros y enlaces para
    descargar.  Esta función extrae las siguientes claves por fila:

    - ``req_id``: los primeros 8 dígitos del nombre de archivo (si
      coincide con ``req_id``),
    - ``archivo``: nombre del ZIP (por ejemplo ``00252920.ZIP``),
    - ``estado``: texto que indica el estado (Reporte, Boletin, etc.),
    - ``link_js``: la llamada JavaScript de descarga ``jsDescargarArchivo(...)``
    - ``link_directo``: el enlace directo al ZIP si se encuentra en
      comentarios HTML (dentro de ``<!-- ... -->``).

    Parameters
    ----------
    html: str
        El código HTML de la página de "Resultados".

    Returns
    -------
    List[dict]
        Lista de filas con los campos indicados.  Si no hay filas, se
        devuelve una lista vacía.
    """
    soup = BeautifulSoup(html, "lxml")
    results = []
    for tr in soup.find_all("tr"):
        tds = tr.find_all("td")
        if len(tds) >= 7:
            archivo = tds[6].get_text(strip=True)
            if not archivo:
                continue
            # el req_id son los primeros 8 dígitos del archivo
            req_id_match = re.match(r"(\d{8})", archivo)
            req_id = req_id_match.group(1) if req_id_match else None
            estado = tds[4].get_text(strip=True)
            # buscar enlace directo en comentarios
            link_directo = None
            for c in tds[6].find_all(string=lambda x: isinstance(x, Comment)):
                m = re.search(r"href=\"(?P<path>/[^\"]+)\"", c)
                if m:
                    link_directo = m.group("path")
                    break
            # enlace JavaScript
            link_tag = tds[6].find("a", href=True)
            link_js = link_tag['href'] if link_tag else None
            results.append({
                "req_id": req_id,
                "archivo": archivo,
                "estado": estado,
                "link_js": link_js,
                "link_directo": link_directo
            })
    return results


def reconstruct_from_js(link_js: Optional[str], base_url: str = "") -> Optional[str]:
    """Reconstruye un enlace de descarga a partir de la llamada JavaScript.

    Algunas páginas de resultados incluyen un enlace de descarga en forma
    de ``javascript:jsDescargarArchivo('FILE','YYYYMMDD','HHMMSS')``.
    El enlace directo suele ubicarse en ``/descarga-ad/aduanas/seinfest/dbsumi/FILE``.  Si se
    proporciona ``base_url``, se antepondrá al resultado.  Si no se
    encuentra un patrón conocido, se devuelve ``None``.

    Parameters
    ----------
    link_js: Optional[str]
        La cadena de enlace JavaScript (por ejemplo
        ``javascript:jsDescargarArchivo('00252920.ZIP','20250813','104530')``).
    base_url: str
        URL base a anteponer al enlace reconstruido.  Por defecto es
        una cadena vacía, lo que indica que se devolverá sólo la ruta.

    Returns
    -------
    Optional[str]
        La ruta completa del archivo ZIP a descargar, o ``None`` si no
        se puede reconstruir.
    """
    if not link_js:
        return None
    m = re.search(r"jsDescargarArchivo\('\s*(?P<file>[^']+)\'", link_js)
    if not m:
        return None
    filename = m.group("file")
    # ruta típica.  Puede necesitar ajuste si SUNAT cambia su estructura.
    path = f"/descarga-ad/aduanas/seinfest/dbsumi/{filename}"
    return base_url.rstrip('/') + path