"""Banda de respuesta de comportamiento sobre los efectos mecánicos del IP (cuadro 2 del artículo).

  python -m motor.banda_conductual

De dónde sale. `motor.comportamiento` compara, en cada reforma autonómica del IP de 2013-2024, el efecto mecánico
con la variación observada de la recaudación, neta del crecimiento común (`datos/descomposicion_recaudacion_ip.csv`).
En las diez subidas, la recaudación del primer año queda un 22,5 % por debajo del efecto mecánico en conjunto; reforma a
reforma, la pérdida va del 3 % al 43 % (rango intercuartílico). Se excluyen, como allí, Andalucía 2022 y Galicia
2022-2023.

Qué se hace. Los escenarios del cuadro 2 son todos subidas. A su efecto mecánico se le aplica:
  central   la compensación agregada de las subidas (−22,5 %);
  banda     su intervalo del 90 % por remuestreo de las reformas (bootstrap, 10.000 réplicas; desde el 19/11/2026;
            antes, el rango intercuartílico reforma a reforma, −3 % a −43 %, que mide la dispersión entre reformas y no
            la incertidumbre de la cifra que se aplica).

Validación (validacion(), datos/banda_validacion.csv; anexo C del artículo):
  1. Dejar una fuera: la central estimada sin cada reforma, y el error al predecir la que se deja fuera, frente al de
     suponer solo el efecto mecánico.
  2. Ruido: la desviación de los años sin reforma respecto al crecimiento común, y cuánto movería por sí sola la
     compensación agregada; prueba de signos de las subidas.
  3. Partición temporal: estimar con las subidas de 2013-2019 y predecir las de 2020-2024.
  4. Literatura: la compensación que implica la semielasticidad de Mas-Montserrat et al. (2025), −3,21 % de riqueza
     gravable a cuatro años por 0,1 puntos de tipo medio, en la subida de tarifas del 10 % de 2024.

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


B_REPLICAS, B_SEMILLA, B_NIVEL = 10_000, 2026, 0.90
SEMIELAST_MM = -0.321          # Mas-Montserrat et al. (2025): −3,21 % de riqueza gravable por 0,1 puntos de tipo medio


def bootstrap(xs, B=B_REPLICAS, semilla=B_SEMILLA, nivel=B_NIVEL):
    """Intervalo (percentiles) de la compensación agregada Σ resto / Σ mecánico remuestreando las reformas."""
    import random
    rnd, n, v = random.Random(semilla), len(xs), []
    for _ in range(B):
        s = [xs[rnd.randrange(n)] for _ in range(n)]
        m = sum(a for a, _ in s)
        if m:
            v.append(sum(b for _, b in s) / m)
    v.sort()
    a = (1 - nivel) / 2
    return v[int(a * len(v))], v[int((1 - a) * len(v)) - 1]


def _reformas():
    return [(r["ccaa"], int(r["anio"]), float(r["delta_mecanico_ip"]), float(r["resto"]), float(r["cuota_prev_obs"]))
            for r in csv.DictReader(open(DATOS / "descomposicion_recaudacion_ip.csv", encoding="utf-8"))
            if r["resto"] not in ("", None) and (r["ccaa"], int(r["anio"])) not in EXCLUIDAS
            and abs(float(r["delta_mecanico_ip"])) > 0]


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
        b_lo, b_hi = bootstrap(xs)
        out[nombre] = dict(n=len(xs), mecanico=sum(a for a, _ in xs), resto=sum(b for _, b in xs), max_mec=max(abs(a) for a, _ in xs),
                           agregada=sum(b for _, b in xs) / sum(a for a, _ in xs), mediana=st.median(rat), q1=q[0], q3=q[2],
                           b_lo=b_lo, b_hi=b_hi)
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
                        banda_inf=lo * (1 + c["b_lo"]), banda_sup=hi * (1 + c["b_hi"])))
    return out


def validacion():
    """Pruebas de la banda (docstring del módulo). Devuelve {indicador: valor}."""
    import math
    ref = _reformas()
    out = {}
    for nombre, signo in (("subidas", 1), ("bajadas", -1)):
        xs = [x for x in ref if signo * x[2] > 0]
        # 1. dejar una fuera
        cs, e_mec, e_c = [], 0.0, 0.0
        for i, (_, _, m, e, _) in enumerate(xs):
            otras = [x for j, x in enumerate(xs) if j != i]
            c = sum(x[3] for x in otras) / sum(x[2] for x in otras)
            cs.append(c)
            e_mec += abs(e)                       # solo efecto mecánico: el error es el resto entero
            e_c += abs(e - c * m)                 # efecto mecánico con la compensación de las demás
        out[f"{nombre}_loo_min"], out[f"{nombre}_loo_max"] = min(cs), max(cs)
        out[f"{nombre}_loo_error_mecanico"], out[f"{nombre}_loo_error_compensado"] = e_mec, e_c
        out[f"{nombre}_signo_negativo"] = sum(1 for x in xs if x[3] / x[2] < 0)
        out[f"{nombre}_n"] = len(xs)
    n, k = out["subidas_n"], out["subidas_signo_negativo"]
    out["subidas_signo_p"] = sum(math.comb(n, j) for j in range(k, n + 1)) / 2 ** n      # una cola
    # 2. ruido de los años sin reforma (cambio mecánico de menos del 2 % de la cuota previa)
    filas = list(csv.DictReader(open(DATOS / "descomposicion_recaudacion_ip.csv", encoding="utf-8")))
    g = {int(r["anio"]): float(r["crec_comun"]) for r in filas if r["crec_comun"]}
    ruido = sorted((float(r["delta_obs"]) - g[int(r["anio"])] * float(r["cuota_prev_obs"])) / float(r["cuota_prev_obs"])
                   for r in filas if int(r["anio"]) in g and float(r["cuota_prev_obs"]) > 1
                   and abs(float(r["delta_mecanico_ip"])) < 0.02 * float(r["cuota_prev_obs"]))
    q = st.quantiles(ruido, n=4)
    sd_rob = (q[2] - q[0]) / 1.349
    sub = [x for x in ref if x[2] > 0]
    out["ruido_n"], out["ruido_q1"], out["ruido_q3"], out["ruido_sd_robusta"] = len(ruido), q[0], q[2], sd_rob
    out["ruido_sd"] = st.pstdev(ruido)
    for nom, s in (("robusta", sd_rob), ("simple", out["ruido_sd"])):
        out[f"ruido_compensacion_sd_{nom}"] = math.sqrt(sum((s * x[4]) ** 2 for x in sub)) / sum(x[2] for x in sub)
    # 3. partición temporal de las subidas
    tr, te = [x for x in sub if x[1] <= 2019], [x for x in sub if x[1] >= 2020]
    c_tr = sum(x[3] for x in tr) / sum(x[2] for x in tr)
    lo, hi = bootstrap([(x[2], x[3]) for x in tr])
    out.update(temporal_n_estima=len(tr), temporal_central=c_tr, temporal_b_lo=lo, temporal_b_hi=hi,
               temporal_n_prueba=len(te), temporal_mecanico=sum(x[2] for x in te),
               temporal_resto_predicho=c_tr * sum(x[2] for x in te), temporal_resto_observado=sum(x[3] for x in te),
               temporal_compensacion_observada=sum(x[3] for x in te) / sum(x[2] for x in te))
    # 4. literatura: compensación implícita a cuatro años en «Tarifas +10 %» de 2024
    ip = {}
    for r in csv.DictReader(open(DATOS / "ip_ccaa.csv", encoding="utf-8")):
        if int(r["anio"]) == 2024 and r["ccaa"] in CCAA_REGIMEN_COMUN and r["variable"] in ("bi", "cuota"):
            ip.setdefault(r["ccaa"], {})[r["variable"]] = float(r["importe_meur"])
    sens = {r["ccaa"]: float(r["delta_meur"]) for r in csv.DictReader(open(DATOS / "sensibilidad_mecanica_ip.csv", encoding="utf-8"))
            if int(r["anio"]) == 2024 and r["escenario"] == "tipos_+10%" and r["ccaa"] in CCAA_REGIMEN_COMUN}
    perdida = sum(-SEMIELAST_MM * 100 * dc / ip[cc]["bi"] * (ip[cc]["cuota"] + dc) for cc, dc in sens.items())
    out["literatura_compensacion_4_anios"] = -perdida / sum(sens.values())
    out["literatura_tipo_medio_pp"] = 100 * sum(v["cuota"] for v in ip.values()) / sum(v["bi"] for v in ip.values())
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
    print(f"\n  {'Escenario':<30}{'año':>5}{'mecánico':>16}{'con respuesta (−22,5 %)':>24}{'intervalo del 90 %':>24}")
    for r in filas:
        rg = lambda a, b: f"{a:.0f}" if round(a) == round(b) else f"{a:.0f} a {b:.0f}"      # noqa: E731
        print(f"  {r['escenario']:<30}{r['anio']:>5}{rg(r['mec_min'], r['mec_max']):>16}"
              f"{rg(r['central_min'], r['central_max']):>24}{rg(r['banda_inf'], r['banda_sup']):>24}"
              f"   {r['veces']:.1f} veces la mayor subida" + ("" if r["aplica"] else ": no estimada"))
    v = validacion()
    with open(DATOS / "banda_validacion.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["indicador", "valor"])
        w.writerows([k, round(x, 5) if isinstance(x, float) else x] for k, x in v.items())
    print(f"\nValidación de la banda:")
    print(f"  intervalo del 90 % por remuestreo: subidas {100 * c['subidas']['b_lo']:+.0f} a {100 * c['subidas']['b_hi']:+.0f} %;"
          f" bajadas {100 * c['bajadas']['b_lo']:+.0f} a {100 * c['bajadas']['b_hi']:+.0f} %")
    for g in ("subidas", "bajadas"):
        print(f"  dejar una fuera ({g}): central de {100 * v[g + '_loo_min']:+.0f} a {100 * v[g + '_loo_max']:+.0f} %; error absoluto "
              f"{v[g + '_loo_error_compensado']:.1f} M€ con la compensación frente a {v[g + '_loo_error_mecanico']:.1f} M€ solo mecánico")
    print(f"  ruido (n = {v['ruido_n']}): mitad central {100 * v['ruido_q1']:+.1f} a {100 * v['ruido_q3']:+.1f} % de la cuota; "
          f"la compensación agregada se movería ±{100 * v['ruido_compensacion_sd_robusta']:.0f} a "
          f"±{100 * v['ruido_compensacion_sd_simple']:.0f} puntos solo por ruido; {v['subidas_signo_negativo']} de {v['subidas_n']} "
          f"subidas por debajo de lo mecánico (p = {v['subidas_signo_p']:.3f})")
    print(f"  partición temporal: {v['temporal_n_estima']} subidas de 2013-2019, central {100 * v['temporal_central']:+.0f} % "
          f"({100 * v['temporal_b_lo']:+.0f} a {100 * v['temporal_b_hi']:+.0f}); en las {v['temporal_n_prueba']} de 2020-2024, "
          f"predice {v['temporal_resto_predicho']:+.1f} M€ y se observa {v['temporal_resto_observado']:+.1f} M€ "
          f"({100 * v['temporal_compensacion_observada']:+.0f} %)")
    print(f"  literatura: con la semielasticidad de Mas-Montserrat et al. (2025), tarifas +10 % en 2024 compensan "
          f"{100 * v['literatura_compensacion_4_anios']:+.0f} % a cuatro años (tipo medio {v['literatura_tipo_medio_pp']:.2f} puntos)")
    print("\nDetalle: datos/banda_conductual.csv y datos/banda_validacion.csv")


if __name__ == "__main__":
    main()
