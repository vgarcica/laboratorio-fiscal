"""Movilidad de los contribuyentes de renta alta con el IRPF por CCAA (AEAT, 2011-2024).

  python3 -m motor.movilidad_irpf

Variable de resultado independiente de la obligación de declarar el IP: número de declaraciones del IRPF con
rendimientos e imputaciones de más de 601.000 € (y de 150.000-601.000 €) por CCAA, y su base del ahorro.
Tratamientos: tipo simulado del IP+ITSGF a distribución fija (datos/tipo_simulado_ccaa.csv) y tipo marginal
máximo autonómico del IRPF (datos/irpf_tipo_max_ccaa.csv). Efectos fijos de CCAA y año; errores agrupados por
CCAA y wild bootstrap (Webb). Control sintético de Madrid (ITSGF 2022) y de Andalucía (bonificación 2022).
Salidas: datos/movilidad_irpf_panel.csv y datos/movilidad_irpf_resultados.csv.
"""
from __future__ import annotations

import csv
import math

import numpy as np

from .extraer_estadisticas import DATOS
from .ip import CCAA_REGIMEN_COMUN as CCAA
from .comportamiento import _demean2, control_sintetico

ANIOS = list(range(2012, 2025))


def cargar():
    irpf = {}
    for r in csv.DictReader(open(DATOS / "irpf_ccaa_tramos.csv", encoding="utf-8")):
        if r["tabla"] != "bi_ahorro_0":
            continue
        k = (int(r["anio"]), r["ccaa"])
        irpf.setdefault(k, {})[r["tramo"]] = (int(r["liquidaciones"]), float(r["importe_eur"]))
    tip = {(int(r["anio"]), r["ccaa"]): float(r["tipo_con_limite"])
           for r in csv.DictReader(open(DATOS / "tipo_simulado_ccaa.csv", encoding="utf-8"))}
    tirpf = {(int(r["anio"]), r["ccaa"]): float(r["tipo_max_autonomico"])
             for r in csv.DictReader(open(DATOS / "irpf_tipo_max_ccaa.csv", encoding="utf-8")) if r["tipo_max_autonomico"]}
    return irpf, tip, tirpf


def fe_multi(y, X, g1, g2, B=999, seed=1):
    """y ~ X (k columnas) + FE g1 + FE g2. Devuelve beta, e.e. agrupados por g1 (CR1) y p wild (Webb) por coef."""
    yd = _demean2(y, g1, g2)
    Xd = np.column_stack([_demean2(X[:, j], g1, g2) for j in range(X.shape[1])])
    XtX_inv = np.linalg.inv(Xd.T @ Xd)
    b = XtX_inv @ Xd.T @ yd
    e = yd - Xd @ b
    G = np.unique(g1)
    n, k = len(y), X.shape[1] + len(G) + len(np.unique(g2)) - 1
    c = len(G) / (len(G) - 1) * (n - 1) / (n - k)

    def vcov(res):
        meat = sum(np.outer(Xd[g1 == g].T @ res[g1 == g], Xd[g1 == g].T @ res[g1 == g]) for g in G)
        return c * XtX_inv @ meat @ XtX_inv
    se = np.sqrt(np.diag(vcov(e)))
    rng = np.random.default_rng(seed)
    webb = np.array([-math.sqrt(1.5), -1, -math.sqrt(0.5), math.sqrt(0.5), 1, math.sqrt(1.5)])
    pvals = []
    for j in range(len(b)):
        # nula impuesta para el coeficiente j
        otros = [i for i in range(len(b)) if i != j]
        if otros:
            Xo = Xd[:, otros]
            bo = np.linalg.lstsq(Xo, yd, rcond=None)[0]
            fit0, e0 = Xo @ bo, yd - Xo @ bo
        else:
            fit0, e0 = np.zeros_like(yd), yd
        t0 = b[j] / se[j]
        cnt = 0
        for _ in range(B):
            v = dict(zip(G, rng.choice(webb, len(G))))
            yb = fit0 + e0 * np.array([v[g] for g in g1])
            bb = XtX_inv @ Xd.T @ yb
            eb = yb - Xd @ bb
            cnt += abs(bb[j] / math.sqrt(vcov(eb)[j, j])) >= abs(t0)
        pvals.append((cnt + 1) / (B + 1))
    return b, se, pvals


def main():
    irpf, tip, tirpf = cargar()
    filas = []
    for cc in CCAA:
        for a in ANIOS:
            d = irpf.get((a, cc), {})
            if "601" not in d or (a, cc) not in tip:
                continue
            filas.append(dict(anio=a, ccaa=cc, n601=d["601"][0], n150=d.get("150", (0, 0))[0],
                              bi_ahorro601_meur=d["601"][1] / 1e6, tipo_ip=tip[(a, cc)], tipo_irpf=tirpf.get((a, cc))))
    with open(DATOS / "movilidad_irpf_panel.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(filas[0]))
        w.writeheader()
        w.writerows(filas)

    # 1. descriptivo: peso de Madrid
    print("Peso de Madrid entre las 15 CCAA (IRPF, rendimientos > 601.000 €):")
    print("  año   declarantes  % MAD   base ahorro M€  % MAD")
    for a in ANIOS:
        xs = [r for r in filas if r["anio"] == a]
        n, b = sum(r["n601"] for r in xs), sum(r["bi_ahorro601_meur"] for r in xs)
        m = next(r for r in xs if r["ccaa"] == "MAD")
        print(f"  {a}  {n:11d}  {100 * m['n601'] / n:5.1f}   {b:14.0f}  {100 * m['bi_ahorro601_meur'] / b:5.1f}")

    # 2. efectos fijos
    res = []
    print("\nRespuesta al tipo simulado del IP (% por punto) controlando el tipo máximo autonómico del IRPF (% por punto)")
    print(f"  {'resultado':<22}{'muestra':<14}{'β IP':>8}{'e.e.':>7}{'p':>7}{'β IRPF':>9}{'e.e.':>7}{'p':>7}{'N':>5}")
    for yv, nom in (("n601", "log decl. >601k"), ("n150", "log decl. 150-601k"), ("bi_ahorro601_meur", "log base ahorro >601k")):
        for mu, filt in (("todas", lambda r: True), ("sin Madrid", lambda r: r["ccaa"] != "MAD"),
                         ("2012-2021", lambda r: r["anio"] <= 2021)):
            xs = [r for r in filas if filt(r) and r["tipo_irpf"] is not None and r[yv] > 0]
            y = np.log(np.array([r[yv] for r in xs], float))
            X = np.array([[r["tipo_ip"], r["tipo_irpf"]] for r in xs], float)
            b, se, p = fe_multi(y, X, np.array([r["ccaa"] for r in xs]), np.array([r["anio"] for r in xs]))
            res.append(dict(resultado=yv, muestra=mu, beta_ip_pct_pp=round(100 * b[0], 2), ee_ip=round(100 * se[0], 2),
                            p_ip=round(p[0], 3), beta_irpf_pct_pp=round(100 * b[1], 2), ee_irpf=round(100 * se[1], 2),
                            p_irpf=round(p[1], 3), n=len(xs)))
            print(f"  {nom:<22}{mu:<14}{100 * b[0]:8.1f}{100 * se[0]:7.1f}{p[0]:7.3f}{100 * b[1]:9.1f}{100 * se[1]:7.1f}{p[1]:7.3f}{len(xs):5d}")
    with open(DATOS / "movilidad_irpf_resultados.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(res[0]))
        w.writeheader()
        w.writerows(res)

    # 3. control sintético con log(declarantes > 601k), normalizado a 2012
    pre = np.array([a <= 2021 for a in ANIOS])
    # donantes sin cambios relevantes en IP (2022-2024) ni en el tipo máximo del IRPF (2021-2024)
    def estable(cc):
        t = {a: r for a, r in ((r["anio"], r) for r in filas if r["ccaa"] == cc)}
        return (max(abs(t[a]["tipo_ip"] - t[2021]["tipo_ip"]) for a in (2022, 2023, 2024)) < 0.05
                and max(abs((t[a]["tipo_irpf"] or 0) - (t[2021]["tipo_irpf"] or 0)) for a in (2022, 2023, 2024)) < 0.6)
    for yv in ("n601", "bi_ahorro601_meur"):
        Y = {cc: np.log(np.array([next(r[yv] for r in filas if r["ccaa"] == cc and r["anio"] == a) for a in ANIOS]))
             for cc in CCAA}
        Yn = {c: v - v[0] for c, v in Y.items()}
        for trat in ("MAD", "AND"):
            don = [c for c in CCAA if c not in ("MAD", "AND") and estable(c)]
            w, sint = control_sintetico(Yn, trat, don, pre)
            gap = Yn[trat] - sint
            r_pre = math.sqrt((gap[pre] ** 2).mean())
            ratios = []
            for pl in don:
                _, s2 = control_sintetico(Yn, pl, [c for c in don if c != pl], pre)
                g2 = Yn[pl] - s2
                ratios.append(math.sqrt((g2[~pre] ** 2).mean()) / max(1e-9, math.sqrt((g2[pre] ** 2).mean())))
            ratio = math.sqrt((gap[~pre] ** 2).mean()) / max(1e-9, r_pre)
            rango = 1 + sum(x >= ratio for x in ratios)
            pesos = ", ".join(f"{d} {x:.2f}" for d, x in sorted(zip(don, w), key=lambda t: -t[1]) if x > 0.02)
            print(f"\nControl sintético {trat}, log {yv}: donantes {','.join(don)}; pesos [{pesos}]")
            print("  brecha: " + " ".join(f"{a % 100}:{g:+.3f}" for a, g in zip(ANIOS, gap)))
            print(f"  RMSPE previo {r_pre:.3f}; brecha media 2022-24 {gap[~pre].mean():+.3f}; "
                  f"rango {rango} de {len(don) + 1} (p ≈ {rango / (len(don) + 1):.2f})")


if __name__ == "__main__":
    main()
