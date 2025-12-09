#!/usr/bin/env python
"""
Script para enviar requerimientos de exportación a SUNAT.

Uso:
    python enviar_requerimientos.py --partida 0810400000 --ini 2024-01-01 --fin 2024-12-31 --salida reqs.csv

Si el rango abarca más de un año, se generará un requerimiento por
cada año.  Se acepta una o varias subpartidas separadas por coma.
"""

import argparse
import datetime as dt
import pandas as pd

from sunat.client import SunatClient
from sunat.flows import enviar_reqs_por_anio


def parse_args():
    p = argparse.ArgumentParser("Enviar requerimientos de exportación a SUNAT")
    p.add_argument("--partida", required=True, help="Subpartida(s) de 10 dígitos, separadas por coma")
    p.add_argument("--ini", required=True, help="Fecha de inicio (YYYY-MM-DD)")
    p.add_argument("--fin", required=True, help="Fecha de fin (YYYY-MM-DD)")
    p.add_argument("--formato", default="DBF", choices=["DBF", "TXT", "AMBOS"], help="Formato de archivo a solicitar")
    p.add_argument("--salida", required=True, help="Archivo CSV para guardar resultados")
    p.add_argument("--base", default=None, help="URL base del portal (opcional)")
    return p.parse_args()


def main():
    args = parse_args()
    client = SunatClient(base_url=args.base)
    partes = [p.strip() for p in args.partida.split(',') if p.strip()]
    d_ini = dt.datetime.strptime(args.ini, "%Y-%m-%d").date()
    d_fin = dt.datetime.strptime(args.fin, "%Y-%m-%d").date()
    results = enviar_reqs_por_anio(client, partes, d_ini, d_fin, formato=args.formato)
    df = pd.DataFrame(results)
    df.to_csv(args.salida, index=False)
    print(f"Requerimientos enviados: {len(df)}; guardados en {args.salida}")


if __name__ == "__main__":
    main()