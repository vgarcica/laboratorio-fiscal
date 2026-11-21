"""Renta y riqueza de los mismos hogares: Encuesta Financiera de las Familias (EFF) 2022 del Banco de España.

  python -m motor.eff_renta_riqueza        -> datos/eff_renta_riqueza.csv

Para el reparto del IRPF por grupos de riqueza del laboratorio («quién lo paga»): qué parte de la renta que va a la base
general del IRPF y qué parte de la que va a la base del ahorro tienen el 1 %, el 10 % y el 50 % de adultos más ricos.
Con esas partes se calibra una correlación de la cópula para cada base (herramientas/generar_laboratorio.py).

Microdatos (no van al repositorio, ver .gitignore): fuentes/eff_microdatos/ con databol_2022_csv.zip y
eff_2022_imp{1..5}_csv.zip, descargados con registro gratuito en https://app.bde.es/efs_www (pestaña «Microdatos»).
Unidad: el adulto (18 años o más). La riqueza neta (riquezanet) y la renta del hogar se reparten por igual entre sus
adultos, y cada adulto pesa el factor de elevación del hogar (facine3). Las cinco imputaciones se promedian.
  Base general: trabajo por cuenta ajena (con especie), cuenta propia, desempleo, pensiones públicas y privadas,
                viudedad y orfandad, consejos de administración y alquileres (p6_64, p6_66, p6_68, p6_72, p6_74,
                p6_74b, p6_74c, p6_75b, p6_76b, p7_2).
  Base del ahorro: intereses, dividendos y otras rentas financieras, rentas de negocios no gestionados y plusvalías
                (p7_10, p7_12, p7_12a, p7_4a, p7_6a, p7_8a).
Renta de 2021 (la que declara la EFF de 2022). Los códigos negativos (no sabe, no contesta) cuentan como cero.
"""
import csv
import io
import zipfile
from pathlib import Path

import numpy as np
from scipy.stats import norm

RAIZ = Path(__file__).resolve().parent.parent
EFF = RAIZ / "fuentes" / "eff_microdatos"
SALIDA = RAIZ / "datos" / "eff_renta_riqueza.csv"
CORTES = (0.01, 0.10, 0.50)
MIEMBRO_GENERAL = ("p6_64", "p6_66", "p6_68", "p6_72", "p6_74", "p6_74b", "p6_74c")
HOGAR_GENERAL = ("p6_75b", "p6_76b")
OTRAS_GENERAL = ("p7_2",)
OTRAS_AHORRO = ("p7_10", "p7_12", "p7_12a", "p7_4a", "p7_6a", "p7_8a")


def _num(x):
    try:
        v = float(x)
    except (TypeError, ValueError):
        return 0.0
    return v if v > -9990 else 0.0


def _leer(zf, nombre):
    with zipfile.ZipFile(zf) as z:
        return {r["h_2022"]: r for r in csv.DictReader(io.TextIOWrapper(z.open(nombre), encoding="latin-1"), delimiter=";")}


def hogares(k):
    """[(peso del adulto, adultos, riqueza por adulto, base general por adulto, base del ahorro por adulto)]."""
    bol = _leer(EFF / "databol_2022_csv.zip", f"databol{k}.csv")
    otr = _leer(EFF / f"eff_2022_imp{k}_csv.zip", f"otras_secciones_2022_imp{k}.csv")
    s6 = _leer(EFF / f"eff_2022_imp{k}_csv.zip", f"seccion6_2022_imp{k}.csv")
    out = []
    for h, b in bol.items():
        o, s = otr[h], s6[h]
        adultos = sum(1 for i in range(1, 10) if _num(o.get(f"p1_2d_{i}")) >= 18) or 1
        gen = sum(_num(s.get(f"{v}_{i}")) for v in MIEMBRO_GENERAL for i in range(1, 10))
        gen += sum(_num(s.get(v)) for v in HOGAR_GENERAL) + sum(_num(o.get(v)) for v in OTRAS_GENERAL)
        aho = max(0.0, sum(_num(o.get(v)) for v in OTRAS_AHORRO))
        out.append((float(b["facine3"]) * adultos, adultos, _num(b["riquezanet"]) / adultos, gen / adultos, aho / adultos))
    return out


def partes(filas):
    """Parte de cada renta que tienen los adultos más ricos (CORTES) y correlación de rangos normalizados."""
    w = np.array([f[0] for f in filas]); W = np.array([f[2] for f in filas])
    o = np.argsort(-W, kind="stable"); w, W = w[o], W[o]
    arriba = (np.cumsum(w) - w / 2) / w.sum()               # puesto en riqueza desde arriba (0 = el más rico)
    res = {}
    for j, nom in ((3, "general"), (4, "ahorro")):
        x = np.array([f[j] for f in filas])[o]
        tot = (w * x).sum()
        res[nom] = {q: float((w * x)[arriba < q].sum() / tot) for q in CORTES}
        # correlación de las puntuaciones normales de los puestos (empates al rango medio)
        ox = np.argsort(x, kind="stable"); cx = np.empty_like(arriba)
        cum = np.cumsum(w[ox]) - w[ox] / 2; cx[ox] = cum / w.sum()
        vals = x[ox]; i = 0
        while i < len(vals):
            j2 = i
            while j2 + 1 < len(vals) and vals[j2 + 1] == vals[i]:
                j2 += 1
            if j2 > i:
                cx[ox[i:j2 + 1]] = cx[ox[i:j2 + 1]].mean()
            i = j2 + 1
        zr, zx = norm.ppf(1 - arriba), norm.ppf(np.clip(cx, 1e-9, 1 - 1e-9))
        c = np.cov(zr, zx, aweights=w)
        res[nom]["rho_rangos"] = float(c[0, 1] / np.sqrt(c[0, 0] * c[1, 1]))
    return res


def main():
    r = [partes(hogares(k)) for k in range(1, 6)]
    filas = [["base", "medida", "valor", "minimo_imputaciones", "maximo_imputaciones"]]
    for b in ("general", "ahorro"):
        for m in list(CORTES) + ["rho_rangos"]:
            v = [x[b][m] for x in r]
            nom = f"parte_top_{m:g}" if m != "rho_rangos" else m
            filas.append([b, nom, round(float(np.mean(v)), 4), round(min(v), 4), round(max(v), 4)])
    with open(SALIDA, "w", newline="", encoding="utf-8") as f:
        csv.writer(f, lineterminator="\n").writerows(filas)
    for f_ in filas:
        print(*f_, sep="\t")


if __name__ == "__main__":
    main()
