"""Valida una tarifa transcrita: python3 -m motor.validar_tarifa '<json filas>'  o  --fichero f.json

filas = [[base_desde, cuota_publicada_en_base_desde, tipo_marginal_en_tanto_por_uno], ...]
La primera fila empieza en 0. Si la tabla publicada viene como "base hasta / cuota / resto / tipo %",
cada fila publicada se convierte en [base_hasta, cuota, tipo/100]. Sale con código 1 si no cuadra.
"""
import json
import sys

from .ip import Tarifa, ErrorTarifa


def main(argv=None):
    argv = argv or sys.argv[1:]
    if argv and argv[0] == "--fichero":
        filas = json.load(open(argv[1], encoding="utf-8"))
    else:
        filas = json.loads(argv[0])
    try:
        Tarifa.desde_filas(filas, "tarifa").validar()
    except ErrorTarifa as e:
        print("ERROR:", e)
        sys.exit(1)
    print(f"OK: {len(filas)} filas consistentes")


if __name__ == "__main__":
    main()
