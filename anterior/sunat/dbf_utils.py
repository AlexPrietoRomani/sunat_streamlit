"""
dbf_utils.py
============

Funciones para leer archivos DBF y ZIP que contienen DBF y
convertirlos a DataFrames de pandas.  Se utiliza la biblioteca
``dbfread`` para interpretar el formato DBF.  En caso de que el
contenido sea un ZIP, se extraen todos los archivos ``.dbf`` y se
concatenan en un único DataFrame.
"""

from __future__ import annotations

import io
import zipfile
from pathlib import Path
from typing import List, Optional

import pandas as pd
from dbfread import DBF


class DBFUtils:
    """Utilidades para leer archivos DBF y ZIP.

    Estas funciones permiten leer datos desde un stream de bytes,
    un archivo local o un archivo extraído de un ZIP.  Si se lee un
    ZIP, se concatenan todos los DBF contenidos en él.
    """

    @staticmethod
    def read_stream(stream: bytes) -> pd.DataFrame:
        """Lee un archivo DBF o ZIP desde un flujo de bytes.

        Parameters
        ----------
        stream: bytes
            Contenido binario del archivo.

        Returns
        -------
        pandas.DataFrame
            DataFrame resultante con los datos concatenados de todos los
            archivos DBF en el caso de un ZIP.  Si no contiene DBF, se
            devuelve un DataFrame vacío.
        """
        # Determinar si es ZIP
        bio = io.BytesIO(stream)
        if zipfile.is_zipfile(bio):
            with zipfile.ZipFile(bio) as z:
                frames = []
                for name in z.namelist():
                    if name.lower().endswith(".dbf"):
                        with z.open(name) as f:
                            frames.append(DBFUtils._read_dbf_bytes(f.read()))
                return pd.concat(frames, ignore_index=True) if frames else pd.DataFrame()
        else:
            return DBFUtils._read_dbf_bytes(stream)

    @staticmethod
    def read_file(path: Path) -> pd.DataFrame:
        """Lee un archivo desde disco.

        Parameters
        ----------
        path: Path
            Ruta del archivo a leer.  Puede ser ``.dbf`` o ``.zip``.

        Returns
        -------
        pandas.DataFrame
            DataFrame con los datos de todos los DBF encontrados.
        """
        path = Path(path)
        with open(path, "rb") as f:
            data = f.read()
        return DBFUtils.read_stream(data)

    @staticmethod
    def _read_dbf_bytes(content: bytes) -> pd.DataFrame:
        """Convierte bytes de un DBF en DataFrame.

        Parameters
        ----------
        content: bytes
            Contenido del archivo DBF.

        Returns
        -------
        pandas.DataFrame
            DataFrame con las filas del DBF.  Las columnas se
            convierten a mayúsculas.
        """
        table = DBF(io.BytesIO(content), load=True, encoding="latin-1", ignore_missing_memofile=True)
        rows = list(table)
        df = pd.DataFrame(rows)
        df.columns = [c.upper() for c in df.columns]
        return df