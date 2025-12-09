# Estructura del Proyecto

Este documento detalla la organización de archivos y directorios del proyecto.

## Archivos Principales

| Archivo | Descripción |
| :--- | :--- |
| **`app.py`** | **Punto de entrada**. Contiene la definición de la interfaz gráfica (`app_ui`) y la lógica del servidor (`server`) usando Shiny. No contiene lógica de negocio compleja, solo interacción UI. |
| **`sunat_scraper.py`** | **Núcleo del Scraping**. Contiene funciones para: <br> - `buscar_subpartidas()`: Consulta el catálogo. <br> - `enviar_requerimiento()`: Postea formularios a SUNAT. <br> - `descargar_y_unir()`: Gestiona ZIPs y DBFs. |
| **`database.py`** | **Persistencia**. Maneja la conexión a SQLite (`sunat_queries.sqlite`). Define las tablas: <br> - `searches`: Log de búsquedas. <br> - `requerimientos`: Peticiones enviadas. <br> - `downloads`: Archivos descargados. |
| **`requirements.txt`** | Lista de librerías Python necesarias (`shiny`, `requests`, `pandas`, `dbfread`, etc.). |
| **`test_scraping.py`** | Script de utilidad para probar la lógica de scraping desde la terminal, sin abrir la web app. |

## Directorios

| Directorio | Descripción |
| :--- | :--- |
| **`downloads/`** | (Generado autom.) Almacena los archivos ZIP y DBF descargados de SUNAT, organizados por código de grupo. |
| **`__pycache__/`** | (Generado autom.) Archivos de bytecode de Python compilado. |

## Flujo de Datos

1.  El usuario interactúa con **`app.py`**.
2.  `app.py` llama a funciones de **`sunat_scraper.py`**.
3.  `sunat_scraper.py` realiza peticiones HTTP a SUNAT y guarda metadatos usando **`database.py`**.
4.  Los archivos físicos se guardan en `downloads/`.
