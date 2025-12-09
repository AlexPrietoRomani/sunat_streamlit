# SUNAT Pipeline

Este proyecto proporciona utilidades en Python para consultar el portal
de exportaciones de la SUNAT (aduanas) sin necesidad de Selenium ni
automación de navegadores.  Permite:

* Buscar subpartidas arancelarias por descripción.
* Enviar requerimientos de exportación para uno o varios años y
  capturar los códigos de requerimiento.
* Consultar la tabla de resultados y obtener enlaces de descarga.
* Descargar los archivos ZIP resultantes, extraer los DBF y unirlos
  en un único DataFrame.

## Instalación

Se recomienda crear un entorno virtual (por ejemplo con `venv` o
`conda`) e instalar las dependencias:

```bash
python -m venv .venv
source .venv/bin/activate  # o .venv\Scripts\activate en Windows
pip install -r requirements.txt
```

El paquete requiere Python 3.8 o superior.  Para exportar a Excel o
Parquet se necesitan `openpyxl` y `pyarrow`, ya incluidos en
`requirements.txt`.

## Estructura

* `sunat/client.py`: clase `SunatClient` con métodos de alto nivel
  para buscar subpartidas, enviar requerimientos y listar descargas.
* `sunat/parsing.py`: funciones de soporte para analizar el HTML de
  SUNAT (deducir la ruta de búsqueda, extraer tablas, reconstruir
  enlaces).
* `sunat/dbf_utils.py`: funciones para leer archivos DBF y ZIP
  (utiliza `dbfread`).
* `sunat/flows.py`: funciones de flujo que combinan varios pasos
  (dividir rangos de fechas por año, enviar múltiples
  requerimientos, descargar y unir datos).
* `scripts/`: scripts de línea de comandos para ejecutar las
  operaciones comunes.

## Uso rápido

### Buscar subpartidas

```bash
python scripts/buscar_subpartidas.py --termino "palta" --salida subpartidas.csv
```

Este comando consultará la página de SUNAT y guardará en
`subpartidas.csv` las partidas y descripciones encontradas.  Si el
término es un código exacto de 10 dígitos (con o sin puntos), se
devuelve directamente la subpartida.

### Enviar requerimientos

```bash
python scripts/enviar_requerimientos.py --partida 0810400000 --ini 2024-01-01 --fin 2024-12-31 --salida reqs.csv
```

Genera uno o más requerimientos (uno por año) y guarda en `reqs.csv`
el identificador retornado por SUNAT.  Si el rango abarca más de un
año o si se pasan varias subpartidas separadas por coma, se generarán
varias filas.

### Listar descargas

```bash
python scripts/listar_descargas.py --req-id 00252920 --salida descargas.csv
```

Consulta la tabla de resultados de SUNAT y guarda en `descargas.csv`
las filas relacionadas con el identificador de requerimiento
`00252920`.  Si no se pasa `--req-id`, se listan todas las filas.

### Descargar y unir

```bash
python scripts/descargar_unir.py --req-id 00252920 --salida unido.csv
```

Descarga el archivo ZIP correspondiente al requerimiento
`00252920`, extrae el DBF, lo convierte a CSV y lo guarda como
`unido.csv`.  Se pueden pasar varios IDs separados por coma.

## Notas

* Este proyecto utiliza únicamente `requests` y `BeautifulSoup` para
  emular las interacciones con la página web.  A diferencia de
  soluciones basadas en Selenium, no necesita un navegador ni drivers.
* Algunas operaciones de SUNAT pueden tardar en generar los archivos
  ZIP; en ese caso, consulte la página de descargas periódicamente
  hasta que el estado cambie a *Reporte* y esté disponible el enlace.
* La estructura de las URLs y los formularios de SUNAT puede cambiar
  sin previo aviso.  Si los scripts dejan de funcionar, será
  necesario inspeccionar el HTML actualizado y modificar las rutas o
  selectores en las funciones de `parsing.py` o `client.py`.
