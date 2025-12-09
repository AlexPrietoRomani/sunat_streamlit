#!/usr/bin/env python
"""
Script para buscar subpartidas por descripción en el portal de SUNAT.

Uso:
    python buscar_subpartidas.py --termino "palta" --salida subpartidas.csv

Si el término contiene 10 dígitos (con o sin puntos), se considera
subpartida exacta y se devuelve la fila correspondiente.  El resultado
se guarda en CSV con columnas ``nro_partida``, ``descripcion`` y
``href``.
"""

import argparse
import pandas as pd

from sunat.client import SunatClient


def parse_args():
    p = argparse.ArgumentParser("Buscar subpartidas por descripción")
    p.add_argument("--termino", required=True, help="Descripción o subpartida (10 dígitos)")
    p.add_argument("--salida", required=True, help="Archivo CSV de salida")
    p.add_argument("--base", default=None, help="URL base del portal (opcional)")
    return p.parse_args()


def main():
    args = parse_args()
    client = SunatClient(base_url=args.base)
    rows = client.buscar_subpartidas(args.termino)
    df = pd.DataFrame(rows)
    df.to_csv(args.salida, index=False)
    print(f"Se encontraron {len(df)} subpartidas; guardado en {args.salida}")


if __name__ == "__main__":
    main()