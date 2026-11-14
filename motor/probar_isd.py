"""Comprueba los parámetros ISD de una CCAA contra los ejemplos REAF.

Uso: python3 -m motor.probar_isd <CCAA> [años...]
Casos REAF: (a) herencia: soltero de 30 años (grupo II) hereda de su padre 800.000 €, de los que 200.000 €
son la vivienda habitual del causante; sin ajuar; patrimonio preexistente bajo.
(b) donación: hijo de 30 años recibe 800.000 € en metálico sin destino, sin discapacidad.
Imprime el desglose del motor junto a la cuota líquida REAF y, si existe, la fila REAF con su desglose.
"""
import csv
import sys

from . import isd
from .ip import RAIZ


def objetivos(ccaa):
    out = {}
    for nombre in ("reaf_isd.csv", "reaf_isd_detalle.csv"):
        p = RAIZ / "validacion" / nombre
        if not p.exists():
            continue
        for r in csv.DictReader(open(p, encoding="utf-8")):
            if r["ccaa"] == ccaa:
                out.setdefault((int(r["anio"]), r["modalidad"]), (float(r["cuota_liquida"]), r.get("fila_reaf", ""), r["fuente"]))
    return out


def main(argv=None):
    argv = argv or sys.argv[1:]
    ccaa = argv[0]
    anios = [int(a) for a in argv[1:]]
    obj = objetivos(ccaa)
    anios = anios or sorted({a for a, _ in obj})
    isd._fichero.cache_clear()
    fallos = 0
    for a in anios:
        for mod in ("herencia", "donacion"):
            h = isd.Heredero(800_000, "II", 30, 0.0, 200_000 if mod == "herencia" else 0.0)
            try:
                l = isd.liquidar(h, ccaa, a,
                                 modalidad="sucesion" if mod == "herencia" else "donacion")
            except Exception as e:  # noqa: BLE001
                print(f"{a} {mod:9}: ERROR {e}")
                fallos += 1
                continue
            o = obj.get((a, mod))
            marca = ""
            if o:
                ok = abs(l.a_ingresar - o[0]) <= 0.05
                fallos += not ok
                marca = f"REAF {o[0]:>12,.2f}  {'OK' if ok else 'DISCREPA'}"
            print(f"{a} {mod:9}: red_par {l.reduccion_parentesco:>10,.2f} red_prop {l.reducciones_propias:>12,.2f} "
                  f"BL {l.base_liquidable:>12,.2f} CI {l.cuota_integra:>12,.2f} k {l.coeficiente:.4f} "
                  f"bonif {l.bonificacion:>12,.2f} -> {l.a_ingresar:>12,.2f}   {marca}")
            if o and o[1]:
                print(f"{'':16}REAF fila: {o[1]}")
    sys.exit(1 if fallos else 0)


if __name__ == "__main__":
    main()
