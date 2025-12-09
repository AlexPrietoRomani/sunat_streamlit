#!/usr/bin/env python
"""
Script para descargar y unir archivos de exportación de SUNAT.

Uso:
    python descargar_unir.py --req-id 00252920 --salida unido.csv

Se puede pasar varios IDs separando con coma.  El script consultará la
página de resultados, descargará el ZIP correspondiente a cada ID,
extraerá los archivos DBF y los unirá en un único DataFrame que se
guarda en CSV.
"""

import argparse
import pandas as pd

from sunat.client import SunatClient
from sunat.flows import descargar_y_unir


def parse_args():
    p = argparse.ArgumentParser("Descargar y unir exportaciones de SUNAT")
    p.add_argument("--req-id", required=True, help="Identificador(es) de requerimiento, separados por coma")
    p.add_argument("--salida", required=True, help="Archivo CSV de salida")
    p.add_argument("--base", default=None, help="URL base del portal (opcional)")
    return p.parse_args()


def main():
    args = parse_args()
    client = SunatClient(base_url=args.base)
    req_ids = [r.strip() for r in args.req_id.split(',') if r.strip()]
    df = descargar_y_unir(client, req_ids)
    df.to_csv(args.salida, index=False)
    print(f"Filas combinadas: {len(df)}; guardadas en {args.salida}")


if __name__ == "__main__":
    main()