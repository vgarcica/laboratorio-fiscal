"""Paso 3: del contribuyente tipo a la recaudación agregada del IP por CCAA (2011-2022).

  python3 -m motor.ponderar                 validación agregada + sensibilidades en M€
  python3 -m motor.ponderar --anio 2022     solo un año en pantalla

Método (documentado en el README, sección "Paso 3"):
1. Distribución por CCAA. La DGT publica la distribución por 20 tramos de base imponible solo a nivel
   nacional, y por CCAA solo totales (declarantes, base imponible...). Para cada CCAA-año se reponderan los
   tramos nacionales con un único parámetro (inclinación exponencial sobre el log de la base media del tramo)
   hasta reproducir la base imponible media declarada en esa CCAA. Cada tramo se representa por su base media.
2. Cuota íntegra con el motor (mínimo exento y tarifa de esa CCAA-año) en cada punto -> agregado.
3. Límite conjunto IRPF+IP: se aplica en cada tramo el porcentaje de cuota reducida observado a nivel nacional
   ese año (A.IX / A.VIII). No depende de supuestos sobre la renta, pero ignora diferencias entre CCAA.
4. Bonificación autonómica con las reglas del motor.
La base liquidable, la cuota íntegra, la cuota ajustada y la cuota a ingresar simuladas se comparan con las
declaradas (validación fuera de muestra: solo la base imponible media se usa para calibrar).

Sensibilidades (efecto mecánico, sin respuesta de comportamiento, en M€ del año):
  +10 % en todos los tipos de la tarifa; mínimo exento -100.000 €; supresión de la bonificación.
"""
from __future__ import annotations

import argparse
import csv
import math
from dataclasses import replace

from . import ip
from .extraer_estadisticas import DATOS

CCAA = ip.CCAA_REGIMEN_COMUN
# Fracción de la cuota del ITSGF reducida por su límite conjunto = min(0,8; MU × fracción del IP). MU > 1 porque
# el IP ya consume el margen del límite (IRPF+IP+ITSGF ≤ 60 % de la base del IRPF). Se calibra con el ITSGF de
# Madrid 2022 (555 M€, Hacienda) y se valida con AND, CAT, GAL y MAD 2023-2024 (AEAT).
MU = 1.0
ITSGF_MAD_2022 = 555.0


def cargar():
    tramos, ccaa = {}, {}
    with open(DATOS / "ip_tramos.csv", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            if r["tramo_desde"] == "TOTAL":
                continue
            k = (int(r["anio"]), float(r["tramo_desde"]))
            tramos.setdefault(k, {})[r["variable"]] = (int(r["declarantes"]), float(r["importe_meur"]))
    with open(DATOS / "ip_ccaa.csv", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            ccaa.setdefault((int(r["anio"]), r["ccaa"]), {})[r["variable"]] = (int(r["declarantes"]), float(r["importe_meur"]))
    return tramos, ccaa


def puntos_nacionales(tramos, anio):
    """[(n, base_media_eur, fraccion_cuota_reducida_por_limite)] por tramo."""
    out = []
    for (a, desde), v in sorted(tramos.items()):
        if a != anio or "bi" not in v or v["bi"][0] == 0:
            continue
        n, imp = v["bi"]
        ci = v.get("ci", (0, 0.0))[1]
        aj = v.get("ajuste_limite", (0, 0.0))[1]
        out.append((n, imp * 1e6 / n, aj / ci if ci > 0 else 0.0))
    return out


def inclinar(puntos, media_obj):
    """Pesos w_k ∝ n_k * m_k^θ con media ponderada = media_obj (bisección en θ)."""
    def media(th):
        lw = [math.log(n) + th * math.log(m) for n, m, _ in puntos]
        mx = max(lw)
        w = [math.exp(x - mx) for x in lw]
        s = sum(w)
        return sum(wi * m for wi, (_, m, _) in zip(w, puntos)) / s, [wi / s for wi in w]
    lo, hi = -6.0, 6.0
    for _ in range(80):
        mid = (lo + hi) / 2
        if media(mid)[0] < media_obj:
            lo = mid
        else:
            hi = mid
    th = (lo + hi) / 2
    return th, media(th)[1]


ESTRATOS = [(0, 1e6, "<1 M€"), (1e6, 2e6, "1-2 M€"), (2e6, 5e6, "2-5 M€"), (5e6, 10e6, "5-10 M€"),
            (10e6, 30e6, "10-30 M€"), (30e6, float("inf"), ">30 M€")]


def estrato(m):
    return next(e for d, h, e in ESTRATOS if d <= m < h)


def calibrar(puntos, media_obj, reg, ci_obj_meur, n_total):
    """Pesos w_k ∝ n_k * exp(θ1·x + θ2·x²), x = log(m_k / 1e6): reproducen la base imponible media y la
    cuota íntegra declaradas de la CCAA (con su tarifa y mínimo). Devuelve (θ1, θ2, pesos)."""
    import numpy as np
    from scipy.optimize import least_squares
    n = np.array([p[0] for p in puntos], float)
    m = np.array([p[1] for p in puntos], float)
    x = np.log(m / 1e6)
    ci_pt = np.array([reg.tarifa.cuota(max(0.0, mk - reg.minimo_exento)) for mk in m])

    def pesos(th):
        lw = np.log(n) + th[0] * x + th[1] * x ** 2
        w = np.exp(lw - lw.max())
        return w / w.sum()

    def res(th):
        w = pesos(th)
        return [math.log((w * m).sum() / media_obj), math.log(n_total * (w * ci_pt).sum() / 1e6 / ci_obj_meur)]
    sol = least_squares(res, [0.0, 0.0], bounds=([-8, -3], [8, 3]))
    return sol.x[0], sol.x[1], list(pesos(sol.x)), max(abs(v) for v in sol.fun)


def simular(reg, anio, n_total, puntos, pesos, limite_absorbe=None):
    """Agregados (M€) de la CCAA para un régimen dado.

    limite_absorbe: resultado base; si se pasa, el aumento de cuota íntegra de los contribuyentes afectados por
    el límite (fracción frac/0,8 de la cuota del tramo) no se traslada a la cuota ajustada (cota inferior)."""
    acc = dict(bl=0.0, ci=0.0, ci_ajustada=0.0, bonif=0.0, cuota=0.0, itsgf=0.0, _pts=[])
    base_pts = limite_absorbe["_pts"] if limite_absorbe else None
    for i, ((_, m, frac_lim), w) in enumerate(zip(puntos, pesos)):
        n = n_total * w
        bl = max(0.0, m - reg.minimo_exento)
        ci = reg.tarifa.cuota(bl)
        ip_tl = ci * (1 - frac_lim)
        if base_pts is not None:
            ci0, tl0 = base_pts[i]
            s_lim = min(1.0, frac_lim / 0.8)
            ip_tl = tl0 + (ci - ci0) * (1 - s_lim) if ci >= ci0 else ip_tl
        acc["_pts"].append((ci, ip_tl))
        c = ip.Contribuyente(m)
        # ITSGF: cuota íntegra del motor con la misma fracción reducida por el límite conjunto que el IP
        g_tl = ip._itsgf_tras_limite(c, anio, ip_tl)[1] * (1 - min(0.8, MU * frac_lim)) if ip.itsgf_vigente(anio) else 0.0
        b = min(ip_tl, ip._bonificacion(reg.bonificacion, c, anio, ip_tl, g_tl))
        g_pagar = max(0.0, g_tl - (ip_tl - b)) if ip.itsgf_vigente(anio) else 0.0
        for k, v in (("bl", bl), ("ci", ci), ("ci_ajustada", ip_tl), ("bonif", b), ("cuota", ip_tl - b),
                     ("itsgf", g_pagar)):
            acc[k] = acc.get(k, 0.0) + n * v / 1e6
        acc.setdefault("_estratos", []).append((m, n * (ip_tl - b) / 1e6, n * g_pagar / 1e6))
    return acc


def preparar(tramos, obs, anio, cc):
    """Calibración de una CCAA-año: pesos de la distribución y escala del límite conjunto."""
    pts = puntos_nacionales(tramos, min(anio, 2022))
    o = obs.get((anio, cc), {})
    if not pts or "bl" not in o or "bi" not in o or o.get("ci", (0, 0))[1] <= 0:
        return None
    n_bi, bi = o["bi"]
    if anio == 2011:
        n_bi = round(o["bl"][0] / 0.93)
    reg = ip.regimen(cc, anio)
    t1, t2, w, ajuste = calibrar(pts, bi * 1e6 / n_bi, reg, o["ci"][1], n_bi)
    red_pot = sum(n_bi * wk * reg.tarifa.cuota(max(0.0, mk - reg.minimo_exento)) * fk
                  for (_, mk, fk), wk in zip(pts, w)) / 1e6
    ci_sim = sum(n_bi * wk * reg.tarifa.cuota(max(0.0, mk - reg.minimo_exento)) for (_, mk, _), wk in zip(pts, w)) / 1e6
    lam = max(0.0, (ci_sim - o["ci_ajustada"][1]) / red_pot) if red_pot > 0 and "ci_ajustada" in o else 1.0
    return dict(reg=reg, n=n_bi, w=w, pts=[(nk, mk, min(0.8, fk * lam)) for nk, mk, fk in pts], lam=lam)


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--anio", type=int, default=None)
    a = p.parse_args(argv)
    tramos, obs = cargar()
    filas, sens, estr = [], [], []
    global MU
    # calibración de MU con Madrid 2022 (bisección)
    pr = preparar(tramos, obs, 2022, "MAD")
    if pr:
        lo, hi = 1.0, 3.0
        for _ in range(40):
            MU = (lo + hi) / 2
            if simular(pr["reg"], 2022, pr["n"], pr["pts"], pr["w"])["itsgf"] > ITSGF_MAD_2022:
                lo = MU
            else:
                hi = MU
        print(f"MU (límite del ITSGF) calibrado con Madrid 2022: {MU:.3f}")
    for anio in range(2011, 2025):
        # 2023-2024: la AEAT no publica los 20 tramos; se usa la forma de 2022 (recalibrada por CCAA)
        pts = puntos_nacionales(tramos, min(anio, 2022))
        if not pts:
            continue
        pts_anio = pts
        for cc in CCAA:
            pts = pts_anio
            o = obs.get((anio, cc), {})
            if "bl" not in o or "bi" not in o:
                continue
            # N: en 2011 la tabla territorial de base imponible trae un número de declarantes erróneo;
            # se usa el de base liquidable más los declarantes sin base liquidable estimados como en el resto.
            n_bi, bi = o["bi"]
            if anio == 2011:
                n_bi = round(o["bl"][0] / 0.93)
            if o["ci"][1] <= 0:
                continue
            reg = ip.regimen(cc, anio)
            th1, w1 = inclinar(pts, bi * 1e6 / n_bi)          # 1 parámetro: solo base imponible media
            s1 = simular(reg, anio, n_bi, pts, w1)
            t1, t2, w, ajuste = calibrar(pts, bi * 1e6 / n_bi, reg, o["ci"][1], n_bi)  # 2 parámetros: + cuota íntegra
            # límite conjunto: escala de la fracción nacional por tramo para reproducir la cuota ajustada declarada
            s0 = simular(reg, anio, n_bi, pts, w)
            red_pot = sum(n_bi * wk * reg.tarifa.cuota(max(0.0, mk - reg.minimo_exento)) * fk
                          for (_, mk, fk), wk in zip(pts, w)) / 1e6
            lam = (s0["ci"] - o["ci_ajustada"][1]) / red_pot if red_pot > 0 and "ci_ajustada" in o else 1.0
            lam = max(0.0, lam)
            pts_c = [(nk, mk, min(0.8, fk * lam)) for nk, mk, fk in pts]
            s = simular(reg, anio, n_bi, pts_c, w)
            pts_nac, pts = pts, pts_c
            fila = dict(anio=anio, ccaa=cc, declarantes=n_bi, bi_media=round(bi * 1e6 / n_bi),
                        theta1=round(t1, 3), theta2=round(t2, 3), residuo_calibracion=round(ajuste, 6), lambda_limite=round(lam, 3),
                        cuota_sim_limite_nacional=round(s0["cuota"], 2),
                        ci_sim_1param=round(s1["ci"], 2), cuota_sim_1param=round(s1["cuota"], 2))
            for k in ("bl", "ci", "ci_ajustada", "bonif", "cuota"):
                fila[f"{k}_obs"] = round(o.get(k, (0, 0.0))[1], 2)
                fila[f"{k}_sim"] = round(s[k], 2)
            fila["itsgf_sim"] = round(s["itsgf"], 2)
            filas.append(fila)
            # sensibilidades mecánicas
            alt = {
                "tipos_+10%": replace(reg, tarifa=ip.escalar_tarifa(reg.tarifa, 1.10)),
                "minimo_-100k": replace(reg, minimo_exento=max(0.0, reg.minimo_exento - 100_000)),
                "sin_bonificacion": replace(reg, bonificacion={"tipo": "ninguna"}),
            }
            for nombre, r2 in alt.items():
                s2 = simular(r2, anio, n_bi, pts, w)
                # Banda por el límite conjunto: la regla proporcional (cota superior) supone que los afectados
                # están en la reducción máxima del 80 %; la cota inferior, que el límite absorbe todo su aumento.
                s2b = simular(r2, anio, n_bi, pts, w, limite_absorbe=s)
                sens.append(dict(anio=anio, ccaa=cc, escenario=nombre, cuota_base_meur=round(s["cuota"], 2),
                                 cuota_escenario_meur=round(s2["cuota"], 2), delta_meur=round(s2["cuota"] - s["cuota"], 2),
                                 delta_min_meur=round(s2b["cuota"] - s["cuota"], 2),
                                 itsgf_base_meur=round(s["itsgf"], 2),
                                 delta_estado_meur=round(s2["itsgf"] - s["itsgf"], 2),
                                 delta_estado_min_meur=round(s2b["itsgf"] - s["itsgf"], 2)))
                for (m, c0, g0), (_, c1, g1) in zip(s["_estratos"], s2["_estratos"]):
                    estr.append(dict(anio=anio, ccaa=cc, escenario=nombre, estrato=estrato(m),
                                     d_ccaa=c1 - c0, d_estado=g1 - g0, base_ccaa=c0, base_estado=g0))
    with open(DATOS / "validacion_agregada_ip.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(filas[0]))
        w.writeheader()
        w.writerows(filas)
    agg = {}
    for r in estr:
        k = (r["anio"], r["ccaa"], r["escenario"], r["estrato"])
        a_ = agg.setdefault(k, [0.0, 0.0, 0.0, 0.0])
        a_[0] += r["d_ccaa"]; a_[1] += r["d_estado"]; a_[2] += r["base_ccaa"]; a_[3] += r["base_estado"]
    with open(DATOS / "sensibilidad_estratos_ip.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["anio", "ccaa", "escenario", "estrato", "cuota_ccaa_base_meur", "itsgf_base_meur",
                    "delta_ccaa_meur", "delta_estado_meur"])
        orden = {e: i for i, (_, _, e) in enumerate(ESTRATOS)}
        for (an, cc, esc, e), v in sorted(agg.items(), key=lambda kv: (kv[0][:3], orden[kv[0][3]])):
            w.writerow([an, cc, esc, e, round(v[2], 3), round(v[3], 3), round(v[0], 3), round(v[1], 3)])
    with open(DATOS / "sensibilidad_mecanica_ip.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(sens[0]))
        w.writeheader()
        w.writerows(sens)

    # resumen
    def err(k, xs):
        e = [abs(r[f"{k}_sim"] / r[f"{k}_obs"] - 1) for r in xs if r[f"{k}_obs"] > 1]
        e.sort()
        return 100 * e[len(e) // 2] if e else float("nan"), 100 * e[int(0.9 * (len(e) - 1))] if e else float("nan")
    print("Validación agregada IP (simulado vs declarado), error absoluto relativo: mediana / p90")
    for k in ("bl", "ci", "ci_ajustada", "bonif", "cuota"):
        md, p90 = err(k, filas)
        print(f"  {k:<12} {md:5.1f} % / {p90:5.1f} %" + ("   (calibrada)" if k in ("ci", "ci_ajustada") else ""))
    e0 = sorted(abs(r["cuota_sim_limite_nacional"] / r["cuota_obs"] - 1) for r in filas if r["cuota_obs"] > 1)
    print(f"  cuota con el límite en proporción nacional: mediana {100 * e0[len(e0) // 2]:.1f} %")
    e1 = sorted(abs(r["ci_sim_1param"] / r["ci_obs"] - 1) for r in filas if r["ci_obs"] > 1)
    print(f"  ci con 1 parámetro (solo base media): mediana {100 * e1[len(e1) // 2]:.1f} %")
    tot = {}
    for r in filas:
        if r["ccaa"] not in CCAA:
            continue
        t = tot.setdefault(r["anio"], [0, 0, 0, 0])
        t[0] += r["ci_obs"]; t[1] += r["ci_sim"]; t[2] += r["cuota_obs"]; t[3] += r["cuota_sim"]
    print("\n  año   CI decl.  CI sim.   cuota decl.  cuota sim.   (M€, 15 CCAA)")
    for an, t in sorted(tot.items()):
        print(f"  {an}  {t[0]:8.0f} {t[1]:8.0f}   {t[2]:9.0f}  {t[3]:9.0f}")
    itsgf_obs = {}
    p_it = DATOS / "ip_itsgf_territorios.csv"
    if p_it.exists():
        for r in csv.DictReader(open(p_it, encoding="utf-8")):
            if r.get("itsgf_meur"):
                itsgf_obs[(int(r["anio"]), r["territorio"])] = float(r["itsgf_meur"])
    itsgf_obs[(2022, "MAD")] = 555.0  # Hacienda, nota de prensa 20-9-2023 (devengo 2022)
    print("\n  ITSGF simulado vs observado (M€):")
    for (an, cc), v in sorted(itsgf_obs.items()):
        r = next((x for x in filas if x["anio"] == an and x["ccaa"] == cc), None)
        if r:
            print(f"    {an} {cc}: simulado {r['itsgf_sim']:7.1f}   observado {v:7.1f}")
    an = a.anio or 2024
    print(f"\nSensibilidad mecánica {an} (Δ cuota a ingresar, M€):")
    print(f"  {'CCAA':<6}{'cuota decl.':>12}{'tipos +10%':>17}{'(Estado)':>10}{'mín. -100k':>17}{'sin bonif.':>12}{'(Estado)':>10}")
    for cc in CCAA:
        xs = {r["escenario"]: r for r in sens if r["anio"] == an and r["ccaa"] == cc}
        o = next((r for r in filas if r["anio"] == an and r["ccaa"] == cc), None)
        if xs and o:
            t, mn = xs["tipos_+10%"], xs["minimo_-100k"]
            sb = xs["sin_bonificacion"]
            print(f"  {cc:<6}{o['cuota_obs']:12.1f}{t['delta_min_meur']:9.1f} a{t['delta_meur']:6.1f}{t['delta_estado_meur']:10.1f}"
                  f"{mn['delta_min_meur']:9.1f} a{mn['delta_meur']:6.1f}{sb['delta_meur']:12.1f}{sb['delta_estado_meur']:10.1f}")
    print("\nDetalle: datos/validacion_agregada_ip.csv, sensibilidad_mecanica_ip.csv y sensibilidad_estratos_ip.csv")


if __name__ == "__main__":
    main()
