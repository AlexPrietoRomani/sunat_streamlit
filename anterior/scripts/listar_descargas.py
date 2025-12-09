#!/usr/bin/env python
"""
Script para listar descargas en la página de resultados de SUNAT.

Uso:
    python listar_descargas.py --req-id 00252920 --salida descargas.csv

Si no se especifica ``req_id``, se listarán todas las filas de la
tabla de resultados.  El CSV resultante tendrá columnas: ``req_id``,
``archivo``, ``estado``, ``link_js`` y ``link_directo``.
"""

import argparse
import pandas as pd

from sunat.client import SunatClient


def parse_args():
    p = argparse.ArgumentParser("Listar descargas de SUNAT")
    p.add_argument("--req-id", default=None, help="ID de requerimiento (8 dígitos)")
    p.add_argument("--salida", required=True, help="Archivo CSV para guardar resultados")
    p.add_argument("--base", default=None, help="URL base del portal (opcional)")
    return p.parse_args()


def main():
    args = parse_args()
    client = SunatClient(base_url=args.base)
    rows = client.listar_descargas(req_id=args.req_id)
    df = pd.DataFrame(rows)
    df.to_csv(args.salida, index=False)
    print(f"Filas encontradas: {len(df)}; guardadas en {args.salida}")


if __name__ == "__main__":
    main()