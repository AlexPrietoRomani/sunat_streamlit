# SUNAT Exportaciones - Shiny App

Esta aplicación permite consultar y descargar información de exportaciones desde el portal de ADUANET (SUNAT) de manera automatizada. Utiliza **Shiny for Python** para la interfaz web y un scraper personalizado con **Requests** y **Pandas**.

## Características

1.  **Búsqueda de Subpartidas**: Consulta el catálogo de subpartidas arancelarias (10 dígitos).
2.  **Generación de Requerimientos**: Envía solicitudes de descarga masiva por rangos de fecha.
3.  **Descarga y Unificación**: Monitorea el estado de los reportes, descarga los archivos ZIP/DBF y los une en un solo Dataset consolidado.
4.  **Exportación**: Permite exportar la data unificada a CSV, Excel o Parquet.

## Estructura del Proyecto

El código ha sido refactorizado para ser modular:

-   `app.py`: Interfaz de usuario (UI) y lógica de eventos (Server) con Shiny.
-   `sunat_scraper.py`: Lógica de conexión con SUNAT, manejo de cookies y parsing de HTML.
-   `database.py`: Gestión de la base de datos SQLite local para historial y colas.

## Instalación

1.  Clonar el repositorio.
2.  Instalar dependencias:
    ```bash
    pip install -r requirements.txt
    ```

## Ejecución

Para iniciar la aplicación localmente:

```bash
shiny run app.py
```

La aplicación estará disponible en `http://localhost:8000`.

## Notas sobre el estado actual

> [!WARNING]
> Actualmente los endpoints de SUNAT (`itestdesp`, `itsuministro`) parecen haber cambiado o no estar disponibles públicamente, por lo que las funciones de "Enviar Requerimiento" pueden devolver error 404. Se requiere actualizar las URLs en `sunat_scraper.py` con las direcciones vigentes.
