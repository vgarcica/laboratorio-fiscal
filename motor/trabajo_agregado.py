"""Agregado del IRPF de la base general (trabajo y actividades) por comunidad: calibración, validación y escenarios.

  python -m motor.trabajo_agregado                 calibra 2024, valida y escribe datos/trabajo_calibracion.csv

Datos (AEAT, Estadística de los declarantes del IRPF por tramos de rendimientos y comunidad): base liquidable
general y cuota íntegra general, parte estatal y parte autonómica (`herramientas/descargar_aeat_irpf_cuotas.py`).

Método. La cuota íntegra general de cada declarante es escala(base) − escala(mínimo personal y familiar). De cada
tramo de renta y comunidad se conocen el número de declarantes, la base total y las dos cuotas, pero no el mínimo
ni el reparto de la base dentro del tramo. Se supone:
  - una lognormal para la base dentro del tramo, con la media observada y una dispersión fijada por la anchura
    del tramo (±2 sigmas cubren el tramo). El último tramo es abierto: su dispersión se calibra;
  - un mínimo personal y familiar medio por tramo y comunidad, que se calibra para reproducir exactamente la cuota
    ESTATAL declarada (en el tramo abierto se hereda el mínimo del tramo anterior).
La cuota AUTONÓMICA no se usa para calibrar: se predice con la escala propia de cada comunidad y se compara con la
declarada. Es la validación fuera de muestra: 15 escalas distintas, con tipos máximos del 20,5 % al 29,5 %.
Lo que el modelo no tiene (mínimos autonómicos propios, rentas exentas con progresividad, tributación conjunta)
aparece en ese error.

Escenarios: una escala general estatal nueva [(desde €, tipo)] sobre la misma distribución y los mismos mínimos.
Efecto mecánico sobre la cuota íntegra estatal, sin respuesta de comportamiento ni cambios en las deducciones.
"""
from __future__ import annotations

import argparse
import csv
import math

from . import ahorro_agregado as AH
from . import irpf
from .extraer_estadisticas import DATOS
from .ip import CCAA_REGIMEN_COMUN

TABLAS = ("bl_general", "ci_general_est", "ci_general_aut")
# Límites de los tramos de renta en miles de €: la dispersión de los tramos cerrados sale de su anchura
LIMITES = {"0": (0.3, 1.5), "1.5": (1.5, 6), "6": (6, 12), "12": (12, 21), "21": (21, 30), "30": (30, 60),
           "60": (60, 150), "150": (150, 601)}
ABIERTO = "601"
MIN_MAX = 60_000.0


def sigma_anchura(k, factor=1.0):
    lo, hi = LIMITES[k]
    return factor * math.log(hi / lo) / 4


def _tabla(tarifa):
    return [(f[0], f[2]) for f in tarifa.filas]


def cuota_media(tramos, pts, minimo):
    """Cuota íntegra media: escala(base) − escala(min(mínimo, base)), sobre los puntos [(peso, base)]."""
    return sum(p * (AH.cuota(tramos, x) - AH.cuota(tramos, min(minimo, x))) for p, x in pts)


def _minimo(tramos, pts, obs):
    """Mínimo medio que hace que la cuota media sea la observada (la cuota decrece con el mínimo)."""
    if cuota_media(tramos, pts, 0.0) <= obs:
        return 0.0
    lo, hi = 0.0, MIN_MAX
    for _ in range(60):
        mid = (lo + hi) / 2
        if cuota_media(tramos, pts, mid) > obs:
            lo = mid
        else:
            hi = mid
    return (lo + hi) / 2


def calibrar(datos, anio, cc, factor_sigma=1.0):
    """Tramos calibrados de una comunidad: dict(tramo, n, media, sigma, minimo, kappa, cuota_est_obs, cuota_est_sim,
    cuota_aut_obs, cuota_aut_sim). `factor_sigma` escala la dispersión de los tramos cerrados (0 = sin dispersión)."""
    Te = _tabla(irpf.escala_general_estatal(anio))
    Ta = _tabla(irpf.escala_general_autonomica(cc, anio))
    t, out, m_prev = datos[cc], [], 0.0
    for k in AH.TRAMOS:
        _, n, base = t["bl_general"].get(k, (0, 0, 0.0))
        ce, ca = t["ci_general_est"].get(k, (0, 0, 0.0))[2], t["ci_general_aut"].get(k, (0, 0, 0.0))[2]
        if n <= 0 or base <= 0:
            continue
        media, obs = base / n, ce / n
        if k != ABIERTO:
            sigma = sigma_anchura(k, factor_sigma)
            pts = AH.puntos_lognormal(media, sigma)
            minimo = _minimo(Te, pts, obs)
        else:                                   # tramo abierto: mínimo del tramo anterior y dispersión calibrada
            minimo, lo, hi = m_prev, 0.0, AH.SIGMA_MAX
            f = lambda s: cuota_media(Te, AH.puntos_lognormal(media, s), minimo)      # noqa: E731
            if f(0.0) >= obs:
                sigma, minimo = 0.0, _minimo(Te, AH.puntos_lognormal(media, 0.0), obs)
            else:
                for _ in range(50):
                    mid = (lo + hi) / 2
                    lo, hi = (mid, hi) if f(mid) < obs else (lo, mid)
                sigma = (lo + hi) / 2
            pts = AH.puntos_lognormal(media, sigma)
        sim = cuota_media(Te, pts, minimo)
        kappa = obs / sim if sim > 0 else 0.0   # 1 salvo que el mínimo o la dispersión toquen su límite
        out.append(dict(tramo=k, n=n, media=media, sigma=sigma, minimo=minimo, kappa=kappa,
                        cuota_est_obs=ce, cuota_est_sim=kappa * n * sim,
                        cuota_aut_obs=ca, cuota_aut_sim=kappa * n * cuota_media(Ta, pts, minimo)))
        m_prev = minimo
    return out


def puntos(cal):
    """[(peso, base, mínimo)] de una comunidad calibrada."""
    return [(r["kappa"] * r["n"] * p, x, r["minimo"]) for r in cal for p, x in AH.puntos_lognormal(r["media"], r["sigma"])]


def recaudacion(pts, tramos):
    """Cuota íntegra en M€ de los puntos [(peso, base, mínimo)] con una escala [(desde, tipo)]."""
    return sum(w * (AH.cuota(tramos, x) - AH.cuota(tramos, min(m, x))) for w, x, m in pts) / 1e6


def analizar(anio=2024, factor_sigma=1.0):
    datos = AH.cargar(anio, TABLAS)
    res = {}
    for cc in CCAA_REGIMEN_COMUN:
        cal = calibrar(datos, anio, cc, factor_sigma)
        s = lambda k: sum(r[k] for r in cal) / 1e6      # noqa: E731
        res[cc] = dict(cal=cal, est_obs=s("cuota_est_obs"), est_sim=s("cuota_est_sim"), aut_obs=s("cuota_aut_obs"),
                       aut_sim=s("cuota_aut_sim"), base=sum(r["n"] * r["media"] for r in cal) / 1e6,
                       gravada=sum(r["kappa"] * r["n"] * max(0.0, r["media"] - r["minimo"]) for r in cal) / 1e6)
    return res


def efecto(res, anio, tramos_nuevos):
    """{cc: Δ cuota íntegra estatal en M€} al cambiar la escala general estatal por `tramos_nuevos`."""
    Te = _tabla(irpf.escala_general_estatal(anio))
    out = {}
    for cc, r in res.items():
        pts = puntos(r["cal"])
        out[cc] = recaudacion(pts, tramos_nuevos) - recaudacion(pts, Te)
    return out


def errores(res, obs="aut_obs", sim="aut_sim"):
    e = sorted(abs(r[sim] / r[obs] - 1) for r in res.values())
    return e[len(e) // 2], e[-1]


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--anio", type=int, default=2024)
    a = p.parse_args(argv)
    try:
        res = analizar(a.anio)
    except AH.FaltanDatos as e:
        print("EN GRIS:", e)
        return
    filas = [dict(anio=a.anio, ccaa=cc, **{k: (round(v, 4) if isinstance(v, float) else v) for k, v in r.items()})
             for cc, d in res.items() for r in d["cal"]]
    with open(DATOS / "trabajo_calibracion.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(filas[0]), lineterminator="\n")
        w.writeheader()
        w.writerows(filas)
    print(f"IRPF de la base general {a.anio}: cuota íntegra general, M€")
    print(f"  {'CCAA':<5}{'estatal decl.':>14}{'calibrada':>11}{'autonómica decl.':>18}{'predicha':>10}{'error %':>9}{'tipo máx. aut.':>16}")
    for cc, r in res.items():
        print(f"  {cc:<5}{r['est_obs']:14.1f}{r['est_sim']:11.1f}{r['aut_obs']:18.1f}{r['aut_sim']:10.1f}"
              f"{100 * (r['aut_sim'] / r['aut_obs'] - 1):9.2f}{100 * irpf.escala_general_autonomica(cc, a.anio).filas[-1][2]:15.1f}%")
    T = lambda k: sum(r[k] for r in res.values())      # noqa: E731
    print(f"  15   {T('est_obs'):14.1f}{T('est_sim'):11.1f}{T('aut_obs'):18.1f}{T('aut_sim'):10.1f}{100 * (T('aut_sim') / T('aut_obs') - 1):9.2f}")
    med, mx = errores(res)
    med_e, mx_e = errores(res, "est_obs", "est_sim")
    print(f"\n  Cuota estatal (calibrada): error {100 * med_e:.3f} % (mediana) / {100 * mx_e:.3f} % (máximo)")
    print(f"  Cuota autonómica (fuera de muestra, con la escala propia): {100 * med:.2f} % (mediana) / {100 * mx:.2f} % (máximo)")
    for fs, etq in ((0.0, "sin dispersión en los tramos cerrados"), (2.0, "con el doble de dispersión")):
        alt = analizar(a.anio, fs)
        m2, x2 = errores(alt)
        print(f"    sensibilidad, {etq}: {100 * m2:.2f} % / {100 * x2:.2f} %")
    Te = _tabla(irpf.escala_general_estatal(a.anio))
    mas1 = sum(efecto(res, a.anio, [(d, t + 0.01) for d, t in Te]).values())
    top = sum(efecto(res, a.anio, Te[:-1] + [(Te[-1][0], Te[-1][1] + 0.01)]).values())
    top0 = sum(efecto(analizar(a.anio, 0.0), a.anio, Te[:-1] + [(Te[-1][0], Te[-1][1] + 0.01)]).values())
    top2 = sum(efecto(analizar(a.anio, 2.0), a.anio, Te[:-1] + [(Te[-1][0], Te[-1][1] + 0.01)]).values())
    print(f"\n  +1 punto en todos los tramos estatales: {mas1:.0f} M€ (1 % de la base menos el mínimo: {0.01 * T('gravada'):.0f} M€)")
    print(f"  +1 punto solo en el último tramo (más de {Te[-1][0]:,.0f} €): {top:.1f} M€ "
          f"(sin dispersión {top0:.1f}; con el doble {top2:.1f})")
    print("\nDetalle: datos/trabajo_calibracion.csv")


if __name__ == "__main__":
    main()
