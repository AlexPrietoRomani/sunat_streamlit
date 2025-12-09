"""
Funciones convenientes para leer archivos ZIP o DBF.

Este módulo proporciona una envoltura sencilla alrededor de
``DBFUtils`` que acepta tanto rutas como bytes y devuelve un
DataFrame o ``None``.
"""

from pathlib import Path
from typing import Optional, Union

import pandas as pd  # type: ignore

from .dbf_utils import DBFUtils


def read_zip_or_dbf(path_or_bytes: Union[str, Path, bytes, bytearray]) -> Optional[pd.DataFrame]:
    """
    Lee un archivo ZIP o DBF y devuelve un DataFrame.

    Parameters
    ----------
    path_or_bytes: Union[str, Path, bytes, bytearray]
        Ruta del archivo ZIP/DBF o su contenido como bytes.

    Returns
    -------
    pandas.DataFrame or None
        DataFrame con los datos concatenados, o ``None`` si ocurre un
        error de lectura.
    """
    try:
        if isinstance(path_or_bytes, (str, Path)):
            return DBFUtils.read_file(Path(path_or_bytes))
        elif isinstance(path_or_bytes, (bytes, bytearray)):
            return DBFUtils.read_stream(bytes(path_or_bytes))
    except Exception:
        return None
    return None