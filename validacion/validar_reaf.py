"""Compara las liquidaciones del motor con los ejemplos numéricos del Panorama REAF.

REAF: patrimonio ya neto de la exención de vivienda habitual, sin discapacidad, sin límite conjunto
(no da renta). Opción 1 en AND/MAD = pagar en la CCAA (bonificación variable); opción 2 = pagar ITSGF.
Uso: python3 validacion/validar_reaf.py [--tol 0.05]
"""
import csv
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))
from motor import ip  # noqa: E402


def main(tol=0.05):
    ok = mal = sin = 0
    detalle = []
    with open(RAIZ / "validacion" / "reaf_ip.csv", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            anio, c, b = int(r["anio"]), r["ccaa"], float(r["base_imponible"])
            if r["opcion"] == "2":
                continue  # misma carga total que la opción 1; solo cambia el acreedor
            try:
                l = ip.liquidar(ip.Contribuyente(b), c, anio)
            except KeyError as e:
                sin += 1
                detalle.append((anio, c, b, "SIN PARÁMETROS", str(e)))
                continue
            dif_ip = l.ip_a_ingresar - float(r["ip"])
            dif_g = (l.itsgf_a_ingresar - float(r["itsgf"])) if r["itsgf"] != "" else 0.0
            bien = abs(dif_ip) <= tol and abs(dif_g) <= tol
            ok += bien
            mal += not bien
            if not bien:
                detalle.append((anio, c, b, f"IP motor {l.ip_a_ingresar:,.2f} vs REAF {float(r['ip']):,.2f}",
                                f"ITSGF motor {l.itsgf_a_ingresar:,.2f} vs REAF {r['itsgf'] or '-'}"))
    print(f"REAF IP: {ok} coinciden, {mal} discrepan, {sin} sin parámetros (tolerancia {tol} €)")
    for d in detalle:
        print("  ", *d)
    return mal


if __name__ == "__main__":
    t = float(sys.argv[sys.argv.index("--tol") + 1]) if "--tol" in sys.argv else 0.05
    sys.exit(1 if main(t) else 0)
