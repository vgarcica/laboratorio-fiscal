"""Armonización completa del Impuesto sobre el Patrimonio: efecto mecánico por comunidad y para el Estado.

  python -m motor.armonizacion            2024 (artículo, cuadro 2, y configurador del laboratorio)

Escenario: la tarifa y el mínimo exento estatales actúan como suelo en todas las comunidades (cada contribuyente
paga la mayor de dos cuotas: la de su comunidad o la estatal) y desaparecen las bonificaciones generales. El
impuesto sigue siendo cedido: lo recauda la comunidad. El ITSGF sigue vigente y descuenta lo pagado a la
comunidad, así que el Estado deja de ingresar casi todo lo que hoy recauda por él.

Se calcula con y sin límite conjunto, sobre la distribución calibrada de cada comunidad (`ponderar.preparar`):
  con límite   la cuota armonizada se reduce en la misma fracción que hoy absorbe el límite en cada tramo (cota
               superior) o, como cota inferior, el límite absorbe todo el aumento de quienes ya lo tienen activo
               (misma banda que las sensibilidades de `ponderar`);
  sin límite   la cuota armonizada íntegra.
Además se separa cuánto se debe a quitar las bonificaciones con las tarifas actuales y cuánto al suelo estatal.

Salida: `datos/armonizacion_ip.csv`.
"""
from __future__ import annotations

import argparse
import csv

from . import ip
from . import limite_conjunto as L
from . import ponderar as P
from .extraer_estadisticas import DATOS

CCAA = ip.CCAA_REGIMEN_COMUN


def cuota_armonizada(reg, anio, m):
    """(cuota de la comunidad, cuota armonizada) para una base imponible m: la mayor entre la propia y la estatal."""
    propia = reg.tarifa.cuota(max(0.0, m - reg.minimo_exento))
    estatal = ip.tarifa_ip_estatal(anio).cuota(max(0.0, m - ip.minimo_exento_estatal(anio)))
    return propia, max(propia, estatal)


def simular_ccaa(pr, anio, mu):
    reg = pr["reg"]
    k = ("hoy_ccaa", "hoy_estado", "sinbon_ccaa", "sinbon_estado", "arm_ccaa", "arm_estado", "arm_min_ccaa",
         "arm_min_estado", "arm_sin_ccaa", "arm_sin_estado")
    acc = dict.fromkeys(k, 0.0)
    for (_, m, f), w in zip(pr["pts"], pr["w"]):
        n = pr["n"] * w / 1e6
        c = ip.Contribuyente(m)
        propia, arm = cuota_armonizada(reg, anio, m)
        tl = propia * (1 - f)
        g = ip._itsgf_tras_limite(c, anio, tl)[1] if ip.itsgf_vigente(anio) else 0.0
        g_tl = g * (1 - L.frac_itsgf(f, mu))
        h_c, h_e = L.pagos(reg, c, anio, tl, g_tl)
        arm_tl = arm * (1 - f)                                           # misma fracción absorbida
        arm_tl_min = tl + (arm - propia) * (1 - min(1.0, f / L.RED_MAX))   # el límite absorbe el aumento de los afectados
        for nombre, v in (("hoy_ccaa", h_c), ("hoy_estado", h_e),
                          ("sinbon_ccaa", tl), ("sinbon_estado", max(0.0, g_tl - tl)),
                          ("arm_ccaa", arm_tl), ("arm_estado", max(0.0, g_tl - arm_tl)),
                          ("arm_min_ccaa", arm_tl_min), ("arm_min_estado", max(0.0, g_tl - arm_tl_min)),
                          ("arm_sin_ccaa", arm), ("arm_sin_estado", max(0.0, g - arm))):
            acc[nombre] += n * v
    return acc


def analizar(anio=2024, tramos=None, obs=None):
    if tramos is None:
        tramos, obs = P.cargar()
    mu = L.calibrar_mu(tramos, obs)
    filas = []
    for cc in CCAA:
        r = simular_ccaa(L.preparar(tramos, obs, anio, cc), anio, mu)
        filas.append(dict(anio=anio, ccaa=cc, **r))
    tot = {k: sum(f[k] for f in filas) for k in filas[0] if k not in ("anio", "ccaa")}
    d = lambda a, b: tot[a] - tot[b]      # noqa: E731
    resumen = dict(
        anio=anio, mu=mu, **tot,
        sin_bonif_ccaa=d("sinbon_ccaa", "hoy_ccaa"), sin_bonif_estado=d("sinbon_estado", "hoy_estado"),
        arm_ccaa_max=d("arm_ccaa", "hoy_ccaa"), arm_ccaa_min=d("arm_min_ccaa", "hoy_ccaa"),
        arm_estado_max=d("arm_estado", "hoy_estado"), arm_estado_min=d("arm_min_estado", "hoy_estado"),
        arm_sin_limite_ccaa=d("arm_sin_ccaa", "hoy_ccaa"), arm_sin_limite_estado=d("arm_sin_estado", "hoy_estado"),
    )
    return filas, resumen


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--anio", type=int, default=2024)
    a = p.parse_args(argv)
    filas, s = analizar(a.anio)
    if a.anio == 2024:
        with open(DATOS / "armonizacion_ip.csv", "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=list(filas[0]), lineterminator="\n")
            w.writeheader()
            for r in filas:
                w.writerow({k: (round(v, 2) + 0.0 if isinstance(v, float) else v) for k, v in r.items()})
    print(f"Armonización completa del IP, {a.anio}. Recaudación en M€ (comunidad + Estado por ITSGF)")
    print(f"  {'CCAA':<5}{'hoy':>14}{'sin bonif.':>14}{'armonizado':>22}{'arm. sin límite':>18}")
    for r in filas:
        print(f"  {r['ccaa']:<5}{r['hoy_ccaa']:8.1f}+{r['hoy_estado']:5.1f}{r['sinbon_ccaa']:8.1f}+{r['sinbon_estado']:5.1f}"
              f"{r['arm_min_ccaa']:9.1f} a{r['arm_ccaa']:7.1f}+{r['arm_estado']:4.1f}{r['arm_sin_ccaa']:12.1f}+{r['arm_sin_estado']:5.1f}")
    print(f"  15   {s['hoy_ccaa']:8.1f}+{s['hoy_estado']:5.1f}{s['sinbon_ccaa']:8.1f}+{s['sinbon_estado']:5.1f}"
          f"{s['arm_min_ccaa']:9.1f} a{s['arm_ccaa']:7.1f}+{s['arm_estado']:4.1f}{s['arm_sin_ccaa']:12.1f}+{s['arm_sin_estado']:5.1f}")
    print("\n  Cambio respecto a hoy (M€):")
    print(f"    solo suprimir bonificaciones:        comunidades {s['sin_bonif_ccaa']:+8.1f}; Estado {s['sin_bonif_estado']:+7.1f}")
    print(f"    armonización completa, con límite:   comunidades {s['arm_ccaa_min']:+8.1f} a {s['arm_ccaa_max']:+8.1f}; "
          f"Estado {s['arm_estado_max']:+7.1f} a {s['arm_estado_min']:+7.1f}")
    print(f"    armonización completa, sin límite:   comunidades {s['arm_sin_limite_ccaa']:+8.1f}; Estado {s['arm_sin_limite_estado']:+7.1f}")
    if a.anio == 2024:
        print("\nDetalle: datos/armonizacion_ip.csv")


if __name__ == "__main__":
    main()
