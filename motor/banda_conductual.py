"""Banda de respuesta de comportamiento sobre los efectos mecánicos del IP (cuadro 2 del artículo).

  python -m motor.banda_conductual

De dónde sale. `motor.comportamiento` compara, en cada reforma autonómica del IP de 2013-2024, el efecto mecánico
con la variación observada de la recaudación, neta del crecimiento común (`datos/descomposicion_recaudacion_ip.csv`).
En las diez subidas, la recaudación del primer año queda un 23 % por debajo del efecto mecánico en conjunto; reforma a
reforma, la pérdida va del 3 % al 43 % (rango intercuartílico). Se excluyen, como allí, Andalucía 2022 y Galicia
2022-2023.

Qué se hace. Los escenarios del cuadro 2 son todos subidas. A su efecto mecánico se le aplica:
  central   la compensación agregada de las subidas (−23 %);
  banda     el rango intercuartílico de la compensación reforma a reforma (−3 % a −43 %).

Qué NO es. No es una elasticidad estimada ni un intervalo de confianza: es la dispersión observada en diez reformas
autonómicas, pequeñas (hasta 41 M€ de efecto mecánico) y del primer año. Incluye el desplazamiento de bases entre
comunidades, que una reforma común a todas no provocaría.

Dónde se aplica (opción ii, aceptada por Víctor el 17/11/2026). Solo a los escenarios cuyo efecto mecánico es del mismo
orden de magnitud que el de las reformas observadas (menos de ORDEN veces la mayor subida observada, 41 M€; la mayor bajada, 65 M€): tarifas y mínimo exento.
La supresión de bonificaciones y la armonización completa (de 18 a 34 veces la mayor subida, concentradas en Madrid)
quedan sin estimar; también la supresión del límite conjunto: ninguna reforma observada lo tocó y la literatura lo
señala como la vía principal de elusión.

Salida: `datos/banda_conductual.csv`.
"""
from __future__ import annotations

import csv
import statistics as st

from . import armonizacion
from .extraer_estadisticas import DATOS
from .ip import CCAA_REGIMEN_COMUN

EXCLUIDAS = {("AND", 2022), ("GAL", 2022), ("GAL", 2023)}      # las mismas que en motor.comportamiento
# Parte del impacto recaudatorio de la elusión del IP que se produce a través del límite conjunto (cambios en la
# composición de activos y rentas para aprovecharlo): Mas-Montserrat, Durán-Cabré y Esteller-Moré (2025), Journal of
# Public Economics 246, resumen. Declaraciones de Cataluña, 2011-2015. Lo usa el panel: sin límite conjunto, esa vía
# de elusión desaparece y la compensación se reduce en esta proporción.
VIA_LIMITE = 0.926
ORDEN = 10          # la banda se aplica si el efecto mecánico es menor que ORDEN × la mayor subida observada


def compensacion():
    """dict con la compensación de las subidas y de las bajadas: agregada, mediana, cuartiles y número de reformas.
    Compensación = resto / efecto mecánico (negativa: se ingresa menos de lo que dice el cálculo mecánico)."""
    filas = [r for r in csv.DictReader(open(DATOS / "descomposicion_recaudacion_ip.csv", encoding="utf-8"))
             if r["resto"] not in ("", None) and (r["ccaa"], int(r["anio"])) not in EXCLUIDAS
             and abs(float(r["delta_mecanico_ip"])) > 0]
    out = {}
    for nombre, signo in (("subidas", 1), ("bajadas", -1)):
        xs = [(float(r["delta_mecanico_ip"]), float(r["resto"])) for r in filas if signo * float(r["delta_mecanico_ip"]) > 0]
        rat = sorted(b / a for a, b in xs)
        q = st.quantiles(rat, n=4)
        out[nombre] = dict(n=len(xs), mecanico=sum(a for a, _ in xs), resto=sum(b for _, b in xs), max_mec=max(abs(a) for a, _ in xs),
                           agregada=sum(b for _, b in xs) / sum(a for a, _ in xs), mediana=st.median(rat), q1=q[0], q3=q[2])
    return out


def _sensibilidad(anio, escenario):
    fs = [r for r in csv.DictReader(open(DATOS / "sensibilidad_mecanica_ip.csv", encoding="utf-8"))
          if int(r["anio"]) == anio and r["escenario"] == escenario and r["ccaa"] in CCAA_REGIMEN_COMUN]
    return sum(float(r["delta_min_meur"]) for r in fs), sum(float(r["delta_meur"]) for r in fs)


def escenarios():
    """Filas del cuadro 2 a las que se aplica la banda: (escenario, año, mecánico mínimo, mecánico máximo)."""
    _, arm = armonizacion.analizar(2024)
    return [("Tarifas +10 %", 2022, *_sensibilidad(2022, "tipos_+10%")),
            ("Tarifas +10 %", 2024, *_sensibilidad(2024, "tipos_+10%")),
            ("Mínimo exento −100.000 €", 2022, *_sensibilidad(2022, "minimo_-100k")),
            ("Supresión de bonificaciones", 2022, *_sensibilidad(2022, "sin_bonificacion")),
            ("Supresión de bonificaciones", 2023, *_sensibilidad(2023, "sin_bonificacion")),
            ("Supresión de bonificaciones", 2024, *_sensibilidad(2024, "sin_bonificacion")),
            ("Armonización completa", 2024, arm["arm_ccaa_min"], arm["arm_ccaa_max"])]


def aplicar():
    """[dict(escenario, anio, mec_min, mec_max, veces, aplica, central_min, ...)] en M€. `veces`: efecto mecánico máximo
    / mayor subida observada; `aplica`: veces < ORDEN (si no, el cuadro dice «No estimada»)."""
    cc = compensacion(); c = cc["subidas"]
    mayor = c["max_mec"]                                    # la mayor subida observada (41 M€)
    out = []
    for nombre, anio, lo, hi in escenarios():
        out.append(dict(escenario=nombre, anio=anio, mec_min=lo, mec_max=hi, veces=hi / mayor, aplica=hi / mayor < ORDEN,
                        central_min=lo * (1 + c["agregada"]), central_max=hi * (1 + c["agregada"]),
                        banda_inf=lo * (1 + c["q1"]), banda_sup=hi * (1 + c["q3"])))
    return out


def main():
    c = compensacion()
    for k, v in c.items():
        print(f"{k}: {v['n']} reformas; efecto mecánico {v['mecanico']:+.1f} M€; resto {v['resto']:+.1f} M€; compensación "
              f"agregada {100 * v['agregada']:+.1f} %; mediana {100 * v['mediana']:+.1f} %; cuartiles {100 * v['q1']:+.1f} % y "
              f"{100 * v['q3']:+.1f} %; mayor {v['max_mec']:.1f} M€")
    filas = aplicar()
    with open(DATOS / "banda_conductual.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(filas[0]), lineterminator="\n")
        w.writeheader()
        for r in filas:
            w.writerow({k: (round(v, 1) if isinstance(v, float) else v) for k, v in r.items()})
    print(f"\n  {'Escenario':<30}{'año':>5}{'mecánico':>16}{'con respuesta (−23 %)':>24}{'banda entre reformas':>24}")
    for r in filas:
        rg = lambda a, b: f"{a:.0f}" if round(a) == round(b) else f"{a:.0f} a {b:.0f}"      # noqa: E731
        print(f"  {r['escenario']:<30}{r['anio']:>5}{rg(r['mec_min'], r['mec_max']):>16}"
              f"{rg(r['central_min'], r['central_max']):>24}{rg(r['banda_inf'], r['banda_sup']):>24}"
              f"   {r['veces']:.1f} veces la mayor subida" + ("" if r["aplica"] else ": no estimada"))
    print("\nDetalle: datos/banda_conductual.csv")


if __name__ == "__main__":
    main()
