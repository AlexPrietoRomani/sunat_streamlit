"""
flows.py
========

Funciones de alto nivel que combinan las operaciones básicas del
cliente de SUNAT con la lógica de negocio: dividir rangos de fechas
por año, enviar múltiples requerimientos y descargar y unir datos.

Estas funciones son convenientes para scripts automatizados y evitan
duplicar código en distintos puntos.  Se espera que el consumidor de
estas funciones maneje los errores y control de estado (por ejemplo,
esperar a que el servidor genere los reportes antes de descargarlos).
"""

from __future__ import annotations

import datetime as _dt
from typing import Iterable, List, Optional

import pandas as pd

from .client import SunatClient
from .dbf_utils import DBFUtils


def split_range_by_year(start: _dt.date, end: _dt.date) -> List[tuple[_dt.date, _dt.date]]:
    """Divide un rango de fechas en tramos anuales.

    SUNAT procesa un año a la vez; para consultar un período que abarca
    varios años, es necesario enviar requerimientos separados por
    año.  Esta función recibe fechas de inicio y fin y devuelve una
    lista de parejas (inicio, fin) que cubren cada año del rango.

    Parameters
    ----------
    start: datetime.date
        Fecha inicial del rango.
    end: datetime.date
        Fecha final del rango.

    Returns
    -------
    List[tuple[date,date]]
        Lista de tramos por año (inclusive).
    """
    if start > end:
        raise ValueError("start must be before or equal to end")
    ranges = []
    y = start.year
    while y <= end.year:
        s = _dt.date(y, 1, 1)
        e = _dt.date(y, 12, 31)
        if y == start.year:
            s = start
        if y == end.year:
            e = end
        ranges.append((s, e))
        y += 1
    return ranges


# Conveniencia: buscar subpartidas y retornar DataFrame
def buscar_subpartidas_texto(termino: str, base: Optional[str] = None) -> pd.DataFrame:
    """
    Busca subpartidas en el portal de SUNAT a partir de una descripción o
    de un código exacto de 10 dígitos.  Devuelve un DataFrame con las
    columnas ``nro_partida``, ``descripcion`` y ``href``.

    Parameters
    ----------
    termino: str
        Término de búsqueda; puede ser una descripción o una
        subpartida exacta.
    base: Optional[str]
        URL base del portal (por defecto se toma de la variable de
        entorno ``SUNAT_BASE_URL``).

    Returns
    -------
    pandas.DataFrame
        DataFrame con los resultados.
    """
    client = SunatClient(base_url=base)
    rows = client.buscar_subpartidas(termino)
    return pd.DataFrame(rows)


def generar_reqs_por_anio(
    partida: str,
    fecha_ini: _dt.date,
    fecha_fin: _dt.date,
    base: Optional[str] = None,
    formato: str = "DBF",
) -> pd.DataFrame:
    """
    Envía uno o varios requerimientos para una subpartida y un rango
    potencialmente multianual.  Utiliza ``SunatClient`` interno.

    Parameters
    ----------
    partida: str
        Subpartida (10 dígitos) con o sin puntos.
    fecha_ini: date
        Fecha inicial.
    fecha_fin: date
        Fecha final.
    base: Optional[str]
        URL base del portal.
    formato: str
        Formato (``DBF``, ``TXT`` o ``AMBOS``).

    Returns
    -------
    pandas.DataFrame
        DataFrame con el resultado de cada requerimiento, incluyendo
        ``req_id`` (si se obtuvo) y ``ok`` (True/False).
    """
    client = SunatClient(base_url=base)
    res_list = enviar_reqs_por_anio(client, [partida], fecha_ini, fecha_fin, formato)
    for r in res_list:
        r['ok'] = bool(r.get('req_id'))
    return pd.DataFrame(res_list)


def estado_y_link(req_id: str, base: Optional[str] = None) -> Dict[str, Optional[str]]:
    """
    Obtiene el estado y el enlace de descarga para un ``req_id``.

    Parameters
    ----------
    req_id: str
        Identificador de requerimiento (8 dígitos).
    base: Optional[str]
        URL base del portal.

    Returns
    -------
    dict
        Diccionario con ``req_id``, ``estado`` y ``link`` (puede ser
        None si aún no está disponible).
    """
    client = SunatClient(base_url=base)
    rows = client.listar_descargas(req_id=req_id)
    if not rows:
        return {'req_id': req_id, 'estado': 'No encontrado', 'link': None}
    row = rows[0]
    link = client.get_download_link(row)
    return {'req_id': req_id, 'estado': row.get('estado'), 'link': link}


def enviar_reqs_por_anio(
    client: SunatClient,
    partidas: Iterable[str],
    fecha_inicio: _dt.date,
    fecha_fin: _dt.date,
    formato: str = "DBF",
) -> List[dict]:
    """Envía requerimientos para múltiples subpartidas y años.

    Para cada subpartida en ``partidas`` y para cada tramo anual
    resultante de dividir ``[fecha_inicio, fecha_fin]``, se llama a
    ``client.enviar_requerimiento``.  Devuelve una lista con todos los
    resultados.

    Parameters
    ----------
    client: SunatClient
        Instancia del cliente de SUNAT.
    partidas: Iterable[str]
        Iterable de subpartidas (10 dígitos con o sin puntos).
    fecha_inicio: datetime.date
        Fecha inicial del rango global.
    fecha_fin: datetime.date
        Fecha final del rango global.
    formato: str
        Formato de archivo: ``DBF``, ``TXT`` o ``AMBOS``.

    Returns
    -------
    List[dict]
        Resultado de cada llamada a ``enviar_requerimiento``.
    """
    ranges = split_range_by_year(fecha_inicio, fecha_fin)
    results = []
    for partida in partidas:
        digits = ''.join(filter(str.isdigit, partida))
        for s, e in ranges:
            fi = s.strftime("%d/%m/%Y")
            ff = e.strftime("%d/%m/%Y")
            res = client.enviar_requerimiento(digits, fi, ff, formato=formato)
            results.append(res)
    return results


def descargar_y_unir(
    client: SunatClient,
    req_ids: Iterable[str],
    output_format: str = "dataframe",
) -> pd.DataFrame:
    """Descarga y concatena resultados para uno o más requerimientos.

    Esta función consulta la página de descargas para cada ``req_id``
    proporcionado, obtiene el enlace de descarga y descarga el ZIP.
    Luego utiliza ``DBFUtils`` para extraer y concatenar los DBF de
    cada archivo.  El resultado se devuelve como un DataFrame.  Si se
    requieren formatos alternativos (CSV, Excel, etc.), se pueden
    utilizar las funciones de pandas para exportar.

    Parameters
    ----------
    client: SunatClient
        Instancia del cliente de SUNAT.
    req_ids: Iterable[str]
        Identificadores de requerimiento (8 dígitos) que se
        descargan y unen.
    output_format: str
        Formato de retorno (actualmente sólo ``dataframe``).

    Returns
    -------
    pandas.DataFrame
        DataFrame concatenado con todas las filas de los DBF
        descargados.
    """
    frames = []
    for req_id in req_ids:
        descs = client.listar_descargas(req_id=req_id)
        # tomar el primer registro que tenga link disponible y estado
        for row in descs:
            link = client.get_download_link(row)
            if not link:
                continue
            try:
                resp = client.session.get(link, timeout=120)
                if resp.ok:
                    df = DBFUtils.read_stream(resp.content)
                    if not df.empty:
                        df['REQ_ID'] = req_id
                        frames.append(df)
                break  # descargar sólo un archivo por req_id
            except Exception:
                continue
    return pd.concat(frames, ignore_index=True) if frames else pd.DataFrame()