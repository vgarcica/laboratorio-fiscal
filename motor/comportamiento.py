"""Pasos 4-5: respuestas de comportamiento y movilidad (IP, 15 CCAA, 2012-2024).

  python3 -m motor.comportamiento

1. Tipo simulado a distribución FIJA (la calibrada de cada CCAA en 2012, en euros nominales de 2012) con las
   normas de cada año: varía solo por la normativa (IP autonómico + ITSGF estatal). Dos versiones: sin límite
   conjunto (tipo legal) y con el límite de 2012.
2. Respuesta de la base: log(base imponible declarada) y log(declarantes) sobre el tipo simulado, con efectos
   fijos de CCAA y año (el año absorbe ciclo, bolsa e inflación comunes). Errores agrupados por CCAA
   (15 grupos) y wild bootstrap por CCAA (pesos de Webb), más versiones sin Madrid y sin 2022-2024.
3. Descomposición de la recaudación: cambio mecánico (normas nuevas sobre la base del año anterior) frente al
   observado, acumulado por CCAA.
4. Control sintético (Abadie): Madrid ante el ITSGF (2022) y Andalucía ante su bonificación del 100 % (2022),
   periodo previo 2012-2021, con placebos en el espacio para la inferencia.
Salidas en datos/: tipo_simulado_ccaa.csv, respuesta_base_ip.csv, descomposicion_recaudacion_ip.csv,
control_sintetico_ip.csv.
"""
from __future__ import annotations

import csv
import math

import numpy as np

from . import ip
from .extraer_estadisticas import DATOS
from . import ponderar as P

CCAA = ip.CCAA_REGIMEN_COMUN
ANIOS = list(range(2012, 2025))
ANIO_DIST = 2012


# ------------------------------------------------------------------ 1. tipo simulado a distribución fija
def tipos_simulados(tramos, obs):
    out = []
    for cc in CCAA:
        pr = P.preparar(tramos, obs, ANIO_DIST, cc)
        if pr is None:
            continue
        bi_tot = pr["n"] * sum(w * m for w, (_, m, _) in zip(pr["w"], pr["pts"])) / 1e6
        pts_sin = [(n, m, 0.0) for n, m, _ in pr["pts"]]
        for anio in ANIOS:
            reg = ip.regimen(cc, anio)
            s_lim = P.simular(reg, anio, pr["n"], pr["pts"], pr["w"])
            s_leg = P.simular(reg, anio, pr["n"], pts_sin, pr["w"])
            # tipo marginal a la cola: +1 % de base en todos los puntos (semielasticidad mecánica)
            out.append(dict(anio=anio, ccaa=cc,
                            tipo_legal=100 * (s_leg["cuota"] + s_leg["itsgf"]) / bi_tot,
                            tipo_con_limite=100 * (s_lim["cuota"] + s_lim["itsgf"]) / bi_tot,
                            tipo_ccaa_con_limite=100 * s_lim["cuota"] / bi_tot,
                            tipo_estado_con_limite=100 * s_lim["itsgf"] / bi_tot))
    return out


# ------------------------------------------------------------------ 2. regresión con efectos fijos
def _demean2(y, g1, g2, iters=200):
    y = y.astype(float).copy()
    for _ in range(iters):
        for g in (g1, g2):
            m = {k: y[g == k].mean() for k in np.unique(g)}
            y -= np.array([m[k] for k in g])
    return y


def fe_ols(y, x, ccaa, anio, B=999, seed=1):
    """y ~ x + FE ccaa + FE año. Devuelve beta, se agrupado por CCAA (CR1) y p-valor wild bootstrap (Webb)."""
    yd, xd = _demean2(y, ccaa, anio), _demean2(x, ccaa, anio)
    beta = float((xd @ yd) / (xd @ xd))
    e = yd - beta * xd
    G = np.unique(ccaa)
    n, k = len(y), 1 + len(G) + len(np.unique(anio)) - 1
    meat = sum((xd[ccaa == g] @ e[ccaa == g]) ** 2 for g in G)
    c = len(G) / (len(G) - 1) * (n - 1) / (n - k)
    se = math.sqrt(c * meat) / (xd @ xd)
    # wild cluster bootstrap con la hipótesis nula impuesta (beta = 0), pesos de Webb de 6 puntos
    rng = np.random.default_rng(seed)
    webb = np.array([-math.sqrt(1.5), -1, -math.sqrt(0.5), math.sqrt(0.5), 1, math.sqrt(1.5)])
    t0 = beta / se
    cnt = 0
    for _ in range(B):
        v = dict(zip(G, rng.choice(webb, len(G))))
        yb = yd * np.array([v[g] for g in ccaa])  # bajo H0 el residuo es yd
        bb = float((xd @ yb) / (xd @ xd))
        eb = yb - bb * xd
        mb = sum((xd[ccaa == g] @ eb[ccaa == g]) ** 2 for g in G)
        tb = bb / (math.sqrt(c * mb) / (xd @ xd))
        cnt += abs(tb) >= abs(t0)
    return beta, se, (cnt + 1) / (B + 1)


# ------------------------------------------------------------------ 4. control sintético
def control_sintetico(Y, tratada, donantes, pre):
    """Y: dict ccaa -> array por año. Pesos >= 0 que suman 1 minimizando el ECM previo."""
    from scipy.optimize import minimize
    y1 = Y[tratada][pre]
    X0 = np.array([Y[d][pre] for d in donantes]).T
    k = len(donantes)
    res = minimize(lambda w: ((y1 - X0 @ w) ** 2).sum(), np.full(k, 1 / k), method="SLSQP",
                   bounds=[(0, 1)] * k, constraints=[{"type": "eq", "fun": lambda w: w.sum() - 1}],
                   options={"maxiter": 500, "ftol": 1e-12})
    w = res.x
    sint = np.array([Y[d] for d in donantes]).T @ w
    return w, sint


def main():
    tramos, obs = P.cargar()
    # MU del ITSGF (igual que en ponderar)
    pr = P.preparar(tramos, obs, 2022, "MAD")
    lo, hi = 1.0, 3.0
    for _ in range(40):
        P.MU = (lo + hi) / 2
        if P.simular(pr["reg"], 2022, pr["n"], pr["pts"], pr["w"])["itsgf"] > P.ITSGF_MAD_2022:
            lo = P.MU
        else:
            hi = P.MU

    tipos = tipos_simulados(tramos, obs)
    with open(DATOS / "tipo_simulado_ccaa.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(tipos[0]))
        w.writeheader()
        w.writerows({k: (round(v, 4) if isinstance(v, float) else v) for k, v in r.items()} for r in tipos)
    T = {(r["anio"], r["ccaa"]): r for r in tipos}

    # panel observado
    filas = []
    for cc in CCAA:
        for an in ANIOS:
            o = obs.get((an, cc), {})
            if "bi" in o and (an, cc) in T:
                n_bi, bi = o["bi"]
                filas.append(dict(anio=an, ccaa=cc, lbi=math.log(bi), ln=math.log(o["bl"][0]),
                                  lmedia=math.log(bi / n_bi), **{k: T[(an, cc)][k] for k in ("tipo_legal", "tipo_con_limite")}))
    print(f"Panel: {len(filas)} CCAA-año ({min(ANIOS)}-{max(ANIOS)})")
    print("\nTipo simulado a distribución fija 2012 (IP+ITSGF, % de la base, con límite):")
    print("  " + " ".join(f"{a % 100:>5}" for a in ANIOS))
    for cc in CCAA:
        print(f"  {cc} " + " ".join(f"{T[(a, cc)]['tipo_con_limite']:5.2f}" for a in ANIOS))

    # 2. regresiones
    res = []
    print("\nRespuesta de la base declarada al tipo simulado (semielasticidad: % por punto porcentual)")
    print(f"  {'muestra':<22}{'regresor':<17}{'resultado':<14}{'beta':>8}{'e.e.':>8}{'p boot':>8}{'N':>5}")
    muestras = {"todas": lambda r: True, "sin Madrid": lambda r: r["ccaa"] != "MAD",
                "2012-2021": lambda r: r["anio"] <= 2021, "sin MAD, 2012-2021": lambda r: r["ccaa"] != "MAD" and r["anio"] <= 2021}
    for nm, filt in muestras.items():
        xs = [r for r in filas if filt(r)]
        cc_ = np.array([r["ccaa"] for r in xs]); an_ = np.array([r["anio"] for r in xs])
        for reg_ in ("tipo_legal", "tipo_con_limite"):
            for yv in ("lbi", "ln", "lmedia"):
                b, se, p = fe_ols(np.array([r[yv] for r in xs]), np.array([r[reg_] for r in xs]), cc_, an_)
                res.append(dict(muestra=nm, regresor=reg_, resultado=yv, beta_pct_por_pp=round(100 * b, 2),
                                ee=round(100 * se, 2), p_wild=round(p, 3), n=len(xs)))
                if reg_ == "tipo_con_limite" or yv == "lbi":
                    print(f"  {nm:<22}{reg_:<17}{yv:<14}{100 * b:8.1f}{100 * se:8.1f}{p:8.3f}{len(xs):5d}")
    with open(DATOS / "respuesta_base_ip.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(res[0]))
        w.writeheader()
        w.writerows(res)

    # 3. descomposición mecánica vs observada
    desc = []
    for cc in CCAA:
        for an in ANIOS[1:]:
            prev = P.preparar(tramos, obs, an - 1, cc)
            cur = obs.get((an, cc), {})
            if prev is None or "cuota" not in cur or "cuota" not in obs.get((an - 1, cc), {}):
                continue
            base_prev = P.simular(prev["reg"], an - 1, prev["n"], prev["pts"], prev["w"])
            nueva = P.simular(ip.regimen(cc, an), an, prev["n"], prev["pts"], prev["w"])
            mec = (nueva["cuota"] + nueva["itsgf"]) - (base_prev["cuota"] + base_prev["itsgf"])
            o0 = obs[(an - 1, cc)]["cuota"][1]
            desc.append(dict(anio=an, ccaa=cc, cuota_prev_obs=round(o0, 2), cuota_obs=round(cur["cuota"][1], 2),
                             delta_obs=round(cur["cuota"][1] - o0, 2), delta_mecanico_ip_itsgf=round(mec, 2),
                             delta_mecanico_ip=round(nueva["cuota"] - base_prev["cuota"], 2)))
    with open(DATOS / "descomposicion_recaudacion_ip.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(desc[0]))
        w.writeheader()
        w.writerows(desc)
    # crecimiento "común" (mediana de las CCAA sin cambio normativo ese año) para separar el resto
    print("\nReformas (|Δ mecánico IP| > 5 % de la cuota previa): observado vs mecánico + crecimiento común")
    print(f"  {'año':<5}{'CCAA':<5}{'cuota previa':>13}{'Δ mecánico':>12}{'Δ esperado':>12}{'Δ observado':>13}{'resto':>9}")
    for an in ANIOS[1:]:
        xs = [d for d in desc if d["anio"] == an]
        sin = [d["delta_obs"] / d["cuota_prev_obs"] for d in xs
               if d["cuota_prev_obs"] > 1 and abs(d["delta_mecanico_ip"]) < 0.02 * d["cuota_prev_obs"]]
        g = float(np.median(sin)) if sin else 0.0
        for d in xs:
            if d["cuota_prev_obs"] > 1 and abs(d["delta_mecanico_ip"]) > 0.05 * d["cuota_prev_obs"]:
                esp = d["delta_mecanico_ip"] + g * (d["cuota_prev_obs"] + d["delta_mecanico_ip"])
                d.update(crec_comun=round(g, 4), delta_esperado=round(esp, 2), resto=round(d["delta_obs"] - esp, 2))
                print(f"  {an:<5}{d['ccaa']:<5}{d['cuota_prev_obs']:13.1f}{d['delta_mecanico_ip']:12.1f}{esp:12.1f}"
                      f"{d['delta_obs']:13.1f}{d['resto']:9.1f}")

    # Compensación conductual en el año de la reforma: resto / Δ mecánico, por signo de la reforma.
    # Se excluyen: bonificaciones del 100 % (AND 2022: la cuota se anula y el resto no informa) y Galicia
    # 2022-2023 (bonificación ligada al ITSGF, mal reproducida por la ponderación; ver README).
    ev = [d for d in desc if "resto" in d and not (d["ccaa"] == "AND" and d["anio"] == 2022)
          and not (d["ccaa"] == "GAL" and d["anio"] in (2022, 2023))]
    print("\nCompensación conductual en el año de la reforma (Σ resto / Σ Δ mecánico):")
    for nombre, f_ in (("subidas", lambda d: d["delta_mecanico_ip"] > 0), ("bajadas", lambda d: d["delta_mecanico_ip"] < 0)):
        xs = [d for d in ev if f_(d)]
        sm, sr = sum(d["delta_mecanico_ip"] for d in xs), sum(d["resto"] for d in xs)
        print(f"  {nombre}: {len(xs)} reformas, Δ mecánico {sm:+.1f} M€, resto {sr:+.1f} M€ -> {100 * sr / sm:+.0f} % del mecánico")
    # semielasticidad de la base en el año de la reforma: resto/(cuota esperada) frente a Δ tipo simulado
    xs_, ys_ = [], []
    for d in ev:
        dt = T[(d["anio"], d["ccaa"])]["tipo_con_limite"] - T[(d["anio"] - 1, d["ccaa"])]["tipo_con_limite"]
        esp = d["cuota_prev_obs"] + d["delta_esperado"]
        if abs(dt) > 1e-6 and esp > 1:
            xs_.append(dt); ys_.append(d["resto"] / esp)
            d["delta_tipo_sim_pp"] = round(dt, 4)
    xs_, ys_ = np.array(xs_), np.array(ys_)
    b_ev = float(xs_ @ ys_ / (xs_ @ xs_))
    print(f"  semielasticidad de la base en el año de la reforma (sin constante, {len(xs_)} reformas): "
          f"{100 * b_ev:.0f} % por punto de tipo medio")
    with open(DATOS / "descomposicion_recaudacion_ip.csv", "w", newline="", encoding="utf-8") as f:
        campos = list(dict.fromkeys(k for d in desc for k in d))
        w = csv.DictWriter(f, fieldnames=campos)
        w.writeheader()
        w.writerows(desc)

    # 4. control sintético (log base imponible y log declarantes)
    sc_rows = []
    pre = np.array([a <= 2021 for a in ANIOS])
    for yv, nombre in (("lbi", "log base imponible"), ("ln", "log declarantes"), ("lmedia", "log base media")):
        Y = {cc: np.array([next(r[yv] for r in filas if r["ccaa"] == cc and r["anio"] == a) for a in ANIOS]) for cc in CCAA}
        # donantes "limpios": sin cambio normativo propio relevante en 2022-2024 (|Δ mecánico| > 5 %)
        con_reforma = {d["ccaa"] for d in desc if d["anio"] >= 2022 and d["cuota_prev_obs"] > 0
                       and abs(d["delta_mecanico_ip"]) > 0.05 * d["cuota_prev_obs"]}
        for trat, excl in (("MAD", {"AND"}), ("AND", {"MAD"})):
            don = [c for c in CCAA if c != trat and c not in excl and c not in con_reforma]
            # normalizar a 2012 (comparar trayectorias, no niveles)
            Yn = {c: v - v[0] for c, v in Y.items()}
            w, sint = control_sintetico(Yn, trat, don, pre)
            gap = Yn[trat] - sint
            rmspe_pre = math.sqrt((gap[pre] ** 2).mean())
            rmspe_post = math.sqrt((gap[~pre] ** 2).mean())
            ratios = []
            for pl in don:
                d2 = [c for c in don if c != pl] + ([trat] if False else [])
                _, s2 = control_sintetico(Yn, pl, d2, pre)
                g2 = Yn[pl] - s2
                ratios.append(math.sqrt((g2[~pre] ** 2).mean()) / max(1e-9, math.sqrt((g2[pre] ** 2).mean())))
            ratio = rmspe_post / max(1e-9, rmspe_pre)
            rango = 1 + sum(r >= ratio for r in ratios)
            pesos = ", ".join(f"{d} {x:.2f}" for d, x in sorted(zip(don, w), key=lambda t: -t[1]) if x > 0.02)
            print(f"\nControl sintético {trat}, {nombre}: donantes {','.join(don)}; pesos [{pesos}]")
            print("  brecha (tratada − sintética, log): " + " ".join(f"{a % 100}:{g:+.3f}" for a, g in zip(ANIOS, gap)))
            print(f"  RMSPE previo {rmspe_pre:.3f}, posterior {rmspe_post:.3f}; cociente {ratio:.1f}; "
                  f"rango entre {len(don) + 1}: {rango} (p ≈ {rango / (len(don) + 1):.2f})")
            for a, g, s_ in zip(ANIOS, gap, sint):
                sc_rows.append(dict(resultado=yv, tratada=trat, anio=a, brecha_log=round(float(g), 4),
                                    sintetica_log_vs_2012=round(float(s_), 4), p_placebo=round(rango / (len(don) + 1), 3),
                                    pesos=pesos))
    with open(DATOS / "control_sintetico_ip.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(sc_rows[0]))
        w.writeheader()
        w.writerows(sc_rows)


if __name__ == "__main__":
    main()
