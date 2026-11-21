"""Patrimonio de quien no declara el Impuesto sobre el Patrimonio: aproximación con la EFF 2022 (Banco de España).

  python -m motor.eff_patrimonio        -> datos/eff_base_ip.csv

La estadística del IP solo recoge a quien está obligado a declarar. Para que el laboratorio pueda gravar patrimonios
por debajo del mínimo exento vigente, este módulo aproxima la base imponible del IP de todos los adultos con la EFF:

  base ≈ riqueza neta − vivienda principal neta de su deuda (exenta hasta 300.000 € por adulto) − planes de pensiones
         (derechos consolidados, exentos) − negocio por cuenta propia del hogar (exención de la empresa familiar)

repartida por igual entre los adultos del hogar (el IP es individual). La EFF valora los inmuebles a precio de mercado
y el IP por su valor fiscal, y la encuesta es de 2022: el nivel se ajusta después con un factor que iguala el número de
adultos por encima de 1 M€ al de declarantes de 2024 (herramientas/generar_laboratorio.py). Aquí solo se escribe el
histograma de la base sin ajustar (adultos y base media por tramo logarítmico, media de las cinco imputaciones).

Microdatos en fuentes/eff_microdatos/ (no van al repositorio; ver motor/eff_renta_riqueza.py).
"""
import csv
import io
import math
import zipfile
from pathlib import Path

import numpy as np

from .eff_renta_riqueza import EFF, _leer, _num

RAIZ = Path(__file__).resolve().parent.parent
SALIDA = RAIZ / "datos" / "eff_base_ip.csv"
EXENTA_VIVIENDA = 300_000
BORDES = np.concatenate([[0.0], np.logspace(math.log10(5e3), math.log10(2e9), 161)])   # 160 tramos logarítmicos


def bases(k):
    """[(peso del adulto, base aproximada del IP por adulto)] de la imputación k."""
    bol = _leer(EFF / "databol_2022_csv.zip", f"databol{k}.csv")
    otr = _leer(EFF / f"eff_2022_imp{k}_csv.zip", f"otras_secciones_2022_imp{k}.csv")
    out = []
    for h, b in bol.items():
        adultos = sum(1 for i in range(1, 10) if _num(otr[h].get(f"p1_2d_{i}")) >= 18) or 1
        viv = max(0.0, _num(b.get("np2_5")) - _num(b.get("dvivpral")))
        exento = min(viv, EXENTA_VIVIENDA * adultos) + max(0.0, _num(b.get("valor"))) + max(0.0, _num(b.get("valhog")))
        base = max(0.0, _num(b["riquezanet"]) - exento) / adultos
        out.append((float(b["facine3"]) * adultos, base))
    return out


def histograma():
    n = np.zeros(len(BORDES) - 1); s = np.zeros(len(BORDES) - 1)
    for k in range(1, 6):
        x = np.array(bases(k)); i = np.clip(np.searchsorted(BORDES, x[:, 1], side="right") - 1, 0, len(BORDES) - 2)
        np.add.at(n, i, x[:, 0] / 5); np.add.at(s, i, x[:, 0] * x[:, 1] / 5)
    return n, s


def main():
    n, s = histograma()
    with open(SALIDA, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["desde", "hasta", "adultos", "base_media"])
        for i in range(len(n)):
            if n[i] > 0:
                w.writerow([round(BORDES[i]), round(BORDES[i + 1]), round(n[i], 1), round(s[i] / n[i])])
    tot = n.sum(); arriba = lambda t: n[BORDES[:-1] >= t].sum()      # noqa: E731
    print(f"adultos (EFF 2022): {tot:,.0f}; con base > 0: {n[1:].sum() if BORDES[1] > 0 else tot:,.0f}")
    for t in (3e5, 7e5, 1e6, 2e6, 5e6):
        print(f"  base aproximada ≥ {t / 1e6:g} M€ (sin ajustar): {arriba(t):,.0f}")


if __name__ == "__main__":
    main()
