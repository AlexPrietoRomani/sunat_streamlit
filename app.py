# app.py — Shiny (Python) Refactored
# Ejecuta:  shiny run app.py

from __future__ import annotations

import io
from datetime import date
import pandas as pd
from shiny import App, ui, render, reactive, req

# Import business logic from modules
from database import db_conn
from sunat_scraper import (
    buscar_subpartidas,
    enviar_reqs_por_anno,
    estados_por_group,
    descargar_y_unir,
    normalizar_partida
)

# --------------------------- UI (Shiny core) ---------------------------

app_ui = ui.page_fluid(
    ui.h3("SUNAT Exportaciones — Subpartida (Scrapy/Parsel + Shiny Python)"),
    ui.navset_tab(
        # ---- TAB 1: Búsqueda ----
        ui.nav_panel(
            "1) Buscar subpartida",
            ui.markdown("**Página**: `http://www.aduanet.gob.pe/servlet/AIScrollini?partida`"),
            ui.row(
                ui.column(8, ui.input_text("termino", "Descripción o subpartida (10 dígitos)", "palta")),
                ui.column(2, ui.input_action_button("btn_buscar", "Consultar", class_="btn-primary")),
                ui.column(2, ui.input_action_button("btn_guardar_sel", "Usar selección → pestaña 2")),
            ),
            ui.output_data_frame("tabla_subp"),
            ui.markdown(
                "Tip: si ingresas 10 dígitos (con o sin puntos), se toma directo. "
                "Para texto, la app carga *AIScrollini* y emula el `consultar()` del sitio."
            ),
        ),
        # ---- TAB 2: Requerimiento ----
        ui.nav_panel(
            "2) Requerimiento (SUNAT)",
            ui.markdown("**Formulario**: `http://www.aduanet.gob.pe/cl-ad-itestdesp/FrmConsultaSumin.jsp?tcon=B`"),
            ui.row(
                ui.column(6, ui.input_text("partidas", "Subpartidas (10 dígitos, separadas por coma)", "")),
                ui.column(3, ui.input_date("fecha_ini", "Fecha inicio", value=date(date.today().year,1,1))),
                ui.column(3, ui.input_date("fecha_fin", "Fecha fin", value=date.today())),
            ),
            ui.row(
                ui.column(3, ui.input_select("formato", "Formato", {"DBF":"DBF","TXT":"TXT","AMBOS":"AMBOS"}, selected="DBF")),
                ui.column(3, ui.input_action_button("btn_enviar", "Enviar requerimientos", class_="btn-primary")),
            ),
            ui.output_text("txt_group"),
            ui.output_data_frame("tabla_reqs"),
        ),
        # ---- TAB 3: Descargas y unión ----
        ui.nav_panel(
            "3) Descargas y Unión",
            ui.markdown("**Listado**: `http://www.aduanet.gob.pe/cl-ad-itsuministro/descargaS01Alias?accion=cargarFrmDescargarResultado`"),
            ui.row(
                ui.column(6, ui.input_text("group_code", "Código único (YYYYMMDD#####)", "")),
                ui.column(3, ui.input_action_button("btn_estado", "Buscar estado")),
                ui.column(3, ui.input_action_button("btn_descargar", "Descargar y unir (si 100%)", class_="btn-success")),
            ),
            ui.output_data_frame("tabla_estado"),
            ui.output_text("txt_descarga"),
            ui.output_data_frame("tabla_merged"),
            ui.row(
                ui.column(3, ui.download_button("dl_csv", "Descargar CSV")),
                ui.column(3, ui.download_button("dl_parquet", "Descargar Parquet")),
                ui.column(3, ui.download_button("dl_xlsx", "Descargar Excel"))
            )
        ),
    )
)

# --------------------------- Server (Shiny) ----------------------------

def server(input, output, session):

    # Estado en memoria (por sesión)
    seleccion_df = reactive.Value(pd.DataFrame())
    resultados_envio = reactive.Value({"group_code": "", "rows": []})
    estados_df = reactive.Value(pd.DataFrame())
    merged_df = reactive.Value(pd.DataFrame())

    # ---- TAB 1: Buscar ----
    @reactive.event(input.btn_buscar)
    def _do_buscar():
        t = input.termino()
        df = buscar_subpartidas(t)
        # log en SQLite
        try:
            with db_conn() as c:
                c.execute("INSERT INTO searches(termino,encontrados) VALUES (?,?)", (t, len(df)))
                c.commit()
        except Exception as e:
            print(f"Error logging search: {e}")
        
        seleccion_df.set(df)

    @output
    @render.data_frame
    def tabla_subp():
        df = seleccion_df.get()
        if df is None or df.empty:
            return pd.DataFrame()
        return render.DataGrid(df, width="100%")

    @reactive.event(input.btn_guardar_sel)
    def _guardar_seleccion():
        df = seleccion_df.get()
        if df is None or df.empty:
            return
        # Si el usuario seleccionó una fila en el grid no lo sabremos aquí; pedimos usar la caja en Tab 2.
        # Copiamos el primero como sugerencia en el input de Tab 2.
        first = df.iloc[0]["nro_partida"]
        try:
            p10 = normalizar_partida(first)
        except Exception:
            p10 = ""
        session.send_input_message("partidas", {"value": p10})

    # ---- TAB 2: Requerimiento ----
    @output
    @render.text
    def txt_group():
        res = resultados_envio.get()
        if not res or not res.get("group_code"):
            return "—"
        return f"Código único generado: {res['group_code']}"

    @reactive.event(input.btn_enviar)
    def _do_enviar():
        parts = [p.strip() for p in input.partidas().split(",") if p.strip()]
        if not parts:
            ui.modal_show(ui.modal("Ingrese al menos una subpartida (10 dígitos)."))
            return
        res = enviar_reqs_por_anno(parts, input.fecha_ini(), input.fecha_fin(), input.formato())
        resultados_envio.set(res)
        # sugerir el código en la pestaña 3
        session.send_input_message("group_code", {"value": res["group_code"]})

    @output
    @render.data_frame
    def tabla_reqs():
        res = resultados_envio.get()
        rows = res.get("rows", []) if res else []
        df = pd.DataFrame(rows)
        return render.DataGrid(df, width="100%") if not df.empty else pd.DataFrame()

    # ---- TAB 3: Estado / Descargas ----
    @reactive.event(input.btn_estado)
    def _do_estado():
        code = input.group_code().strip()
        if not code:
            ui.modal_show(ui.modal("Ingrese código único."))
            return
        df = estados_por_group(code)
        estados_df.set(df)

    @output
    @render.data_frame
    def tabla_estado():
        df = estados_df.get()
        return render.DataGrid(df, width="100%") if df is not None and not df.empty else pd.DataFrame()

    @reactive.event(input.btn_descargar)
    def _do_descargar():
        code = input.group_code().strip()
        df_est = estados_df.get()
        if df_est is None or df_est.empty or "listo" not in df_est.columns or not df_est["listo"].all():
            ui.modal_show(ui.modal("Aún no está al 100%. Refresca estado cuando el sitio muestre 'Reporte' con link."))
            return
        df = descargar_y_unir(code)
        merged_df.set(df)

    @output
    @render.text
    def txt_descarga():
        df = merged_df.get()
        return "—" if df is None or df.empty else f"Filas combinadas: {len(df)}"

    @output
    @render.data_frame
    def tabla_merged():
        df = merged_df.get()
        return render.DataGrid(df.head(300), width="100%") if df is not None and not df.empty else pd.DataFrame()

    # ---- Descargas (CSV/Parquet/Excel) ----
    @render.download(filename=lambda: f"{input.group_code() or 'sunat'}.csv")
    def dl_csv():
        df = merged_df.get()
        req(df is not None and not df.empty)
        yield df.to_csv(index=False).encode("utf-8")

    @render.download(filename=lambda: f"{input.group_code() or 'sunat'}.parquet")
    def dl_parquet():
        df = merged_df.get()
        req(df is not None and not df.empty)
        import pyarrow as pa  # noqa
        import pyarrow.parquet as pq  # noqa
        buf = io.BytesIO()
        df.to_parquet(buf, index=False)
        buf.seek(0)
        yield buf.read()

    @render.download(filename=lambda: f"{input.group_code() or 'sunat'}.xlsx")
    def dl_xlsx():
        df = merged_df.get()
        req(df is not None and not df.empty)
        import openpyxl  # noqa
        buf = io.BytesIO()
        with pd.ExcelWriter(buf, engine="openpyxl") as writer:
            df.to_excel(writer, index=False, sheet_name="SUNAT")
        buf.seek(0)
        yield buf.read()

app = App(app_ui, server)
