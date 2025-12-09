"""
SUNAT scraping utilities
-----------------------

Este paquete proporciona funciones de alto nivel para buscar
subpartidas, enviar requerimientos a la plataforma de exportaciones de
SUNAT y descargar y unir los archivos DBF resultantes.  Está diseñado
para funcionar sin necesidad de Selenium ni automatización de
navegadores; en su lugar se utilizan ``requests`` y ``BeautifulSoup``
para interactuar con la interfaz web.
"""

from .client import SunatClient  # noqa: F401
from .dbf_utils import DBFUtils  # noqa: F401