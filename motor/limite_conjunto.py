"""Supresión del límite conjunto IRPF-IP-ITSGF: estimación central, sensibilidad y cotas contables.

  python -m motor.limite_conjunto              2024 (el año del artículo y del laboratorio)
  python -m motor.limite_conjunto --anio 2023

Pregunta: ¿cuánto más se recaudaría por IP e ITSGF en las 15 comunidades de régimen común si no existiera el
límite conjunto y todo lo demás siguiera igual (tarifas, mínimos, bonificaciones, bases declaradas)? Efecto
mecánico, sin respuesta de comportamiento.

Tres capas, de más a menos dependiente del modelo:

1. Estimación central (la del laboratorio). Distribución calibrada de cada comunidad (`ponderar.preparar`),
   fracción de cuota del IP absorbida por el límite en cada tramo (la nacional de la DGT, escalada por comunidad
   para reproducir la cuota tras el límite declarada) y, para el ITSGF, fracción min(0,8; MU × la del IP).

2. Sensibilidad. La recaudación SIN límite solo depende de la distribución y de las reglas de bonificación, no
   del supuesto sobre cómo se reparte el límite. Por eso:
   - se ancla la situación de partida a la recaudación observada (AEAT), en lugar de la simulada;
   - se cambia la forma de la distribución nacional por tramos (2019 a 2022) que se repondera por comunidad;
   - se sustituye MU por sus dos extremos lógicos (ver `cotas_tramo`).

3. Cotas contables, con datos declarados y la letra de la ley, sin distribución:
   - Comunidades sin bonificación general: lo que el límite quita es CI − CI tras el límite (dato AEAT).
   - Comunidades que bonifican hasta el ITSGF (Madrid, Andalucía): sus residentes pagan en total la cuota del
     ITSGF tras el límite. Con tarifa estatal y mínimo de 700.000 €, la cuota íntegra del ITSGF de cada
     contribuyente es max(0, ci − c0), con c0 la cuota del IP para 3 M€ de base liquidable. De ahí:
       G ≥ CI − N·c0                      (suma sobre los N declarantes con cuota)
       reducción del ITSGF ≥ R − 0,8·N_lim·c0   (los N_lim afectados por el límite del IP pierden el 80 % de
                                                  su ITSGF, y su cuota del IP es al menos R/0,8)
       reducción del ITSGF ≤ 4 × lo pagado       (la reducción no puede pasar del 80 % de la cuota)
       G ≤ CI − N_pagan·c0                (en estas comunidades solo paga quien supera el umbral del ITSGF,
                                           y cada uno de ellos tiene una cuota del IP de al menos c0)
   - Galicia (50 % menos ITSGF): sin límite se paga 0,5·ci + min(0,5·ci; g), entre 0,5·CI + 0,5·(CI − N·c0) y CI.
   - Extremadura y Cantabria (100 % por debajo del ITSGF): entre 0 y la cuota íntegra declarada.

Salida: `datos/limite_conjunto_cotas.csv`.
"""
from __future__ import annotations

import argparse
import csv

from . import ip
from . import ponderar as P
from .extraer_estadisticas import DATOS

CCAA = ip.CCAA_REGIMEN_COMUN
RED_MAX = ip.estado()["itsgf"]["limite_conjunto"]["reduccion_maxima"]   # 0,8
FORMAS = (2019, 2020, 2021, 2022)   # años cuya distribución nacional por tramos se usa como forma


# --------------------------------------------------------------------------- piezas comunes
def calibrar_mu(tramos, obs) -> float:
    """MU: factor entre la fracción del ITSGF y la del IP absorbidas por el límite. Madrid 2022 = 555 M€."""
    pr = P.preparar(tramos, obs, 2022, "MAD")
    lo, hi = 1.0, 3.0
    previo = P.MU
    try:
        for _ in range(40):
            P.MU = (lo + hi) / 2
            if P.simular(pr["reg"], 2022, pr["n"], pr["pts"], pr["w"])["itsgf"] > P.ITSGF_MAD_2022:
                lo = P.MU
            else:
                hi = P.MU
        return P.MU
    finally:
        P.MU = previo


def preparar(tramos, obs, anio, cc, forma=None):
    """Como `ponderar.preparar`, pero permitiendo elegir el año de la forma nacional por tramos."""
    if forma is None:
        return P.preparar(tramos, obs, anio, cc)
    pts = P.puntos_nacionales(tramos, forma)
    o = obs[(anio, cc)]
    n_bi, bi = o["bi"]
    reg = ip.regimen(cc, anio)
    _, _, w, _ = P.calibrar(pts, bi * 1e6 / n_bi, reg, o["ci"][1], n_bi)
    cuotas = [n_bi * wk * reg.tarifa.cuota(max(0.0, mk - reg.minimo_exento)) for (_, mk, _), wk in zip(pts, w)]
    red_pot = sum(c * fk for c, (_, _, fk) in zip(cuotas, pts)) / 1e6
    lam = max(0.0, (sum(cuotas) / 1e6 - o["ci_ajustada"][1]) / red_pot) if red_pot > 0 else 1.0
    return dict(reg=reg, n=n_bi, w=w, pts=[(nk, mk, min(RED_MAX, fk * lam)) for nk, mk, fk in pts], lam=lam)


def pagos(reg, c, anio, ip_cuota, itsgf_cuota):
    """(a la comunidad, al Estado) dadas las cuotas del IP y del ITSGF antes de bonificación y deducción.
    Misma lógica que `ip.liquidar` y `ponderar.simular`."""
    b = min(ip_cuota, ip._bonificacion(reg.bonificacion, c, anio, ip_cuota, itsgf_cuota))
    a_ccaa = ip_cuota - b
    return a_ccaa, max(0.0, itsgf_cuota - a_ccaa) if ip.itsgf_vigente(anio) else 0.0


def frac_itsgf(f, mu, regla="mu"):
    """Fracción de la cuota del ITSGF absorbida por su límite en un tramo, según la del IP (f).
    'mu': min(0,8; MU·f), la central. 'min': f (cota inferior). 'max': 0,8 donde el límite del IP actúa."""
    if regla == "mu":
        return min(RED_MAX, mu * f)
    if regla == "min":
        return min(RED_MAX, f)
    if regla == "max":
        return RED_MAX if f > 0 else 0.0
    raise ValueError(regla)


def simular_ccaa(pr, anio, mu, regla="mu"):
    """Recaudación (M€) de una comunidad con y sin límite conjunto. Devuelve un dict de agregados."""
    reg = pr["reg"]
    acc = dict(hoy_ccaa=0.0, hoy_estado=0.0, sin_ccaa=0.0, sin_estado=0.0, ci=0.0, ci_tl=0.0,
               itsgf_integra=0.0, itsgf_tl=0.0)
    for (_, m, f), w in zip(pr["pts"], pr["w"]):
        n = pr["n"] * w / 1e6
        c = ip.Contribuyente(m)
        ci = reg.tarifa.cuota(max(0.0, m - reg.minimo_exento))
        tl = ci * (1 - f)
        g = ip._itsgf_tras_limite(c, anio, tl)[1] if ip.itsgf_vigente(anio) else 0.0
        g_tl = g * (1 - frac_itsgf(f, mu, regla))
        h_c, h_e = pagos(reg, c, anio, tl, g_tl)
        s_c, s_e = pagos(reg, c, anio, ci, g)
        for k, v in (("hoy_ccaa", h_c), ("hoy_estado", h_e), ("sin_ccaa", s_c), ("sin_estado", s_e),
                     ("ci", ci), ("ci_tl", tl), ("itsgf_integra", g), ("itsgf_tl", g_tl)):
            acc[k] += n * v
    acc["hoy"] = acc["hoy_ccaa"] + acc["hoy_estado"]
    acc["sin"] = acc["sin_ccaa"] + acc["sin_estado"]
    acc["delta"] = acc["sin"] - acc["hoy"]
    return acc


# --------------------------------------------------------------------------- datos observados
def observado(obs, anio):
    """Recaudación observada (M€) de IP + ITSGF por comunidad: cuota del IP (AEAT, resumen por comunidad) más
    ITSGF. El ITSGF solo se publica para AND, CAT, GAL y MAD; el del resto de las 15 se obtiene por diferencia
    y se devuelve agregado en la clave 'RESTO_ITSGF'."""
    ip_cuota = {cc: obs[(anio, cc)]["cuota"][1] for cc in CCAA}
    itsgf, resto = {}, None
    p = DATOS / "ip_itsgf_territorios.csv"
    with open(p, encoding="utf-8") as f:
        for r in csv.DictReader(f):
            if int(r["anio"]) != anio:
                continue
            if r["territorio"] in CCAA and r["itsgf_meur"]:
                itsgf[r["territorio"]] = float(r["itsgf_meur"])
            elif r["territorio"] == "RESTO":
                resto = float(r["cuota_ip_mas_itsgf_meur"])
    out = {cc: dict(ip=ip_cuota[cc], itsgf=itsgf.get(cc)) for cc in CCAA}
    if resto is not None:
        out["RESTO_ITSGF"] = resto - sum(v for cc, v in ip_cuota.items() if cc not in itsgf)
    return out


def cuota_ip_3m(anio) -> float:
    """c0: cuota del IP con tarifa estatal para una base liquidable igual al tramo a tipo cero del ITSGF."""
    return ip.tarifa_ip_estatal(anio).cuota(ip.tarifa_itsgf().filas[1][0])


def _itsgf_es_ip_menos_c0(reg, anio) -> bool:
    """¿La cuota íntegra del ITSGF es max(0, ci − c0)? Solo con una tarifa igual a la estatal (supletoria o
    propia, como la transitoria de Galicia) y el mínimo del ITSGF. Se comprueba numéricamente."""
    if reg.minimo_exento != ip.estado()["itsgf"]["minimo_exento"]:
        return False
    c0 = cuota_ip_3m(anio)
    for m in (1e6, 3.7e6, 5e6, 8e6, 2e7, 1e8, 5e8):
        ci = reg.tarifa.cuota(max(0.0, m - reg.minimo_exento))
        g = ip._itsgf_tras_limite(ip.Contribuyente(m), anio, ci)[1]
        if abs(g - max(0.0, ci - c0)) > 1.0:
            return False
    return True


def cotas_contables(obs, anio, cc, central, pagado):
    """(tipo, cota inferior, cota superior) del efecto de suprimir el límite en una comunidad, en M€.

    `central`: resultado de `simular_ccaa`. `pagado`: IP + ITSGF pagado hoy por sus residentes (observado si se
    publica el ITSGF de la comunidad; si no, cuota del IP observada más el ITSGF residual simulado)."""
    o = obs[(anio, cc)]
    reg = ip.regimen(cc, anio)
    n, ci = o["ci"]
    ci_tl = o["ci_ajustada"][1]
    red = ci - ci_tl                                   # lo que el límite quita a la cuota del IP (dato)
    n_lim = o.get("exceso_limite", (0, 0.0))[0]
    c0 = cuota_ip_3m(anio) / 1e6
    t = reg.bonificacion.get("tipo", "ninguna")
    if t == "ninguna":
        # La comunidad cobra CI en lugar de CI tras el límite. Queda el ITSGF residual: nulo como mínimo;
        # como máximo, el que da el modelo sin límite.
        base = ci - pagado
        return "sin bonificación general", base, base + central["sin_estado"]
    if t == "diferencia_itsgf" and _itsgf_es_ip_menos_c0(reg, anio):
        n_pagan = o["cuota"][0]                        # declarantes con cuota a ingresar: los que superan el umbral
        inf = max(0.0, ci - n * c0 - pagado, red - RED_MAX * n_lim * c0)
        sup = min(RED_MAX / (1 - RED_MAX) * pagado, ci - n_pagan * c0 - pagado)
        return "bonifica hasta el ITSGF", inf, sup
    if t == "porcentaje_menos_itsgf" and _itsgf_es_ip_menos_c0(reg, anio):
        pct = reg.bonificacion["pct"]
        inf = (1 - pct) * ci + (1 - pct) * max(0.0, ci - n * c0) - pagado
        return f"{100 * pct:.0f} % menos ITSGF", max(0.0, inf), ci - pagado
    # 100 % (Extremadura) o por umbral (Cantabria): sin límite se paga el ITSGF íntegro, que no supera la cuota
    # íntegra del IP salvo por el tipo máximo, que el modelo recoge en `sin`.
    return "bonificación total bajo el ITSGF", 0.0, max(ci, central["sin"]) - pagado


# --------------------------------------------------------------------------- análisis
def analizar(anio=2024, tramos=None, obs=None):
    """Devuelve (filas por comunidad, resumen). Importes en M€."""
    if tramos is None:
        tramos, obs = P.cargar()
    mu = calibrar_mu(tramos, obs)
    ob = observado(obs, anio)
    filas = []
    for cc in CCAA:
        pr = preparar(tramos, obs, anio, cc)
        c = simular_ccaa(pr, anio, mu)
        itsgf_obs = ob[cc]["itsgf"]
        pagado = ob[cc]["ip"] + (itsgf_obs if itsgf_obs is not None else c["hoy_estado"])
        tipo, inf, sup = cotas_contables(obs, anio, cc, c, pagado)
        formas = {}
        for fa in FORMAS:
            try:
                formas[fa] = simular_ccaa(preparar(tramos, obs, anio, cc, fa), anio, mu)["sin"]
            except Exception:       # una forma que no permite calibrar esa comunidad se omite
                continue
        o = obs[(anio, cc)]
        filas.append(dict(
            anio=anio, ccaa=cc, regla=tipo,
            ci_obs=o["ci"][1], ci_tras_limite_obs=o["ci_ajustada"][1],
            reduccion_ip_obs=o["ci"][1] - o["ci_ajustada"][1],
            pagado_obs=pagado, itsgf_obs_publicado=itsgf_obs is not None,
            hoy_sim=c["hoy"], sin_limite_sim=c["sin"], delta_central=c["delta"],
            delta_anclado=c["sin"] - pagado,
            delta_mu_min=simular_ccaa(pr, anio, mu, "min")["delta"],
            delta_mu_max=simular_ccaa(pr, anio, mu, "max")["delta"],
            delta_forma_min=min(formas.values()) - pagado, delta_forma_max=max(formas.values()) - pagado,
            cota_inf=inf, cota_sup=sup,
            _formas=formas,
        ))
    tot = lambda k: sum(r[k] for r in filas)                    # noqa: E731
    por_forma = {fa: sum(r["_formas"][fa] for r in filas) - tot("pagado_obs")
                 for fa in FORMAS if all(fa in r["_formas"] for r in filas)}
    # En las comunidades sin ITSGF publicado, `pagado_obs` lleva el ITSGF residual simulado. El total observado
    # usa en su lugar el ITSGF del conjunto de esas comunidades, obtenido por diferencia; `ajuste` es la distancia.
    resto = ob.get("RESTO_ITSGF")
    ajuste = 0.0 if resto is None else resto - sum(simular_ccaa(preparar(tramos, obs, anio, r["ccaa"]), anio, mu)["hoy_estado"]
                                                    for r in filas if not r["itsgf_obs_publicado"])
    por_forma = {k: v - ajuste for k, v in por_forma.items()}
    resumen = dict(
        anio=anio, mu=mu,
        delta_central=tot("delta_central"), delta_anclado=tot("delta_anclado") - ajuste,
        delta_mu_min=tot("delta_mu_min"), delta_mu_max=tot("delta_mu_max"),
        delta_forma=por_forma,
        cota_inf=tot("cota_inf") - ajuste, cota_sup=tot("cota_sup") - ajuste,
        reduccion_ip_obs=tot("reduccion_ip_obs"), pagado_obs=tot("pagado_obs") + ajuste, hoy_sim=tot("hoy_sim"),
        itsgf_resto_obs=resto,
        ligado_itsgf=dict(central=sum(r["delta_anclado"] for r in filas if r["regla"] != "sin bonificación general"),
                          inf=sum(r["cota_inf"] for r in filas if r["regla"] != "sin bonificación general"),
                          sup=sum(r["cota_sup"] for r in filas if r["regla"] != "sin bonificación general")),
        fijado_por_datos=sum(r["cota_inf"] for r in filas if r["regla"] == "sin bonificación general"),
    )
    return filas, resumen


def guardar(filas, ruta=None):
    ruta = ruta or DATOS / "limite_conjunto_cotas.csv"
    campos = [k for k in filas[0] if not k.startswith("_")]
    with open(ruta, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=campos, lineterminator="\n")
        w.writeheader()
        for r in filas:
            w.writerow({k: (round(v, 2) + 0.0 if isinstance(v, float) else v) for k, v in r.items() if k in campos})


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--anio", type=int, default=2024)
    a = p.parse_args(argv)
    filas, s = analizar(a.anio)
    if a.anio == 2024:
        guardar(filas)
    print(f"Supresión del límite conjunto, {a.anio}. Efecto mecánico en IP + ITSGF, M€ (MU = {s['mu']:.3f})")
    print(f"  {'CCAA':<5}{'red. IP obs.':>13}{'pagado obs.':>12}{'central':>9}{'anclado':>9}"
          f"{'formas':>17}{'cota inf.':>10}{'cota sup.':>10}  regla")
    for r in filas:
        print(f"  {r['ccaa']:<5}{r['reduccion_ip_obs']:13.1f}{r['pagado_obs']:12.1f}{r['delta_central']:9.1f}"
              f"{r['delta_anclado']:9.1f}{r['delta_forma_min']:9.1f} a{r['delta_forma_max']:6.1f}"
              f"{r['cota_inf']:10.1f}{r['cota_sup']:10.1f}  {r['regla']}")
    print(f"  {'15':<5}{s['reduccion_ip_obs']:13.1f}{s['pagado_obs']:12.1f}{s['delta_central']:9.1f}"
          f"{s['delta_anclado']:9.1f}{min(s['delta_forma'].values()):9.1f} a{max(s['delta_forma'].values()):6.1f}"
          f"{s['cota_inf']:10.1f}{s['cota_sup']:10.1f}")
    print(f"\n  Recaudación de partida: simulada {s['hoy_sim']:.1f}; observada {s['pagado_obs']:.1f} "
          f"(ITSGF de las 11 comunidades sin dato propio, por diferencia: {s['itsgf_resto_obs']:.1f})")
    print(f"  Central (como el laboratorio): {s['delta_central']:.0f}. Anclado a lo observado: {s['delta_anclado']:.0f}")
    print(f"  Fracción del ITSGF absorbida, extremos lógicos (f a 0,8): {s['delta_mu_min']:.0f} a {s['delta_mu_max']:.0f}")
    print("  Forma de la distribución nacional: " + ", ".join(f"{k}: {v:.0f}" for k, v in s["delta_forma"].items()))
    print(f"  Cotas contables (datos declarados y ley): {s['cota_inf']:.0f} a {s['cota_sup']:.0f}")
    li = s["ligado_itsgf"]
    print(f"    comunidades sin bonificación general (dato): {s['fijado_por_datos']:.0f}")
    print(f"    comunidades con bonificación ligada al ITSGF: {li['central']:.0f} (cotas {li['inf']:.0f} a {li['sup']:.0f})")
    if a.anio == 2024:
        print("\nDetalle: datos/limite_conjunto_cotas.csv")


if __name__ == "__main__":
    main()
