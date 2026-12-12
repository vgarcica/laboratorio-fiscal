"""Sucesiones: ¿cambian los resultados con otro año de herencias como plantilla? (sensibilidad; 2023 sigue siendo el central).

  python -m motor.sucesiones_anios

Los datos abiertos de Cataluña solo tienen el devengo de 2023. Las memorias de la Generalitat publican el mismo cuadro (grupo
de parentesco x tramo de base) para los devengos de 2013 a 2016; no se ha localizado ninguna de 2012 ni de 2017 a 2022, y la
de 2011 sigue el año de presentación. Este módulo:

1. Compara los años en euros de 2023 (datos/isd_v2_anios_variabilidad.csv). Índice: media anual del IPC general del INE
   (serie IPC251852), porque el devengo se reparte por todo el año y lo que se compara es poder adquisitivo. No se usa el
   índice de riqueza del modelo (EFF x renta relativa), que al crecer más llevaría 1 M€ de 2023 por debajo del tramo
   abierto de las memorias y mezclaría la comparación con un supuesto del propio modelo. Con el IPC, 1 M€ de 2023 equivale a
   unos 831.000-838.000 EUR de 2013-2016: cae dentro del tramo abierto (desde 800.000 EUR) y se separa con una Pareto por
   grupo. La comparación con el mismo corte nominal (800.000 EUR) es directa: la Generalitat lo da también para 2023.
2. Repite las estimaciones de 2023 con cada año como plantilla (datos/isd_v2_anios_estimaciones.csv). Reducciones y
   dispersión se deducen con la norma catalana de ese año; después, todo se escala a 2023 igual que el modelo central.
   Incluye 2023 con un tramo abierto más bajo, para medir lo que se pierde por el corte de 800.000 EUR.
3. Valida cada plantilla con los demás años (datos/isd_v2_anios_validacion.csv). 2013 no es utilizable: con reducciones de
   275.000 y 500.000 EUR y una bonificación del 99 %, las demás reducciones no se observan en la mayor parte de la base, y
   la plantilla predice entre un 48 y un 70 % más de cuota que la observada en el resto de años. Queda fuera de la banda.
   2014 incluye enero, todavía con las reducciones anteriores a la Ley 2/2014.

La banda recoge tres devengos consecutivos y dos épocas, pero son cuatro años de una sola comunidad: es una comprobación de
robustez, no un intervalo de confianza.
"""
from __future__ import annotations

import csv
import json
import statistics
from collections import defaultdict

from . import sucesiones_agregado as V1
from . import sucesiones_plantilla as SP
from .extraer_estadisticas import DATOS, RAIZ

CENTRAL = SP.ANIO_PLANTILLA
VALIDOS = (2014, 2015, 2016, CENTRAL)         # plantillas de la banda
ANIOS = (2013, *VALIDOS)
CORTES = {"2023 (tramo abierto desde 1 M€)": 1_000_000, "2023 (tramo abierto desde 500.000 €)": 500_000}
UMBRALES = (1_000_000, 2_000_000)             # euros de 2023
# «L'impost sobre successions en xifres», devengo de 2023, p. 4: bases de más de 800.000 EUR (número, M€ de base, M€ de cuota)
XIFRES_2023_800 = (2521, 5570.0, 430.0)
GRUPO_AND = range(2011, 2018)

def ipc():
    """{año: factor a euros de 2023} con la media anual del IPC general."""
    d = json.load(open(RAIZ / "fuentes" / "ine_ipc251852.json", encoding="utf-8"))["Data"]
    m = {a: statistics.mean(r["Valor"] for r in d if r["Anyo"] == a) for a in ANIOS}
    return {a: m[CENTRAL] / v for a, v in m.items()}

def _sobre(filas, umbral):
    """(número, base en EUR) de los herederos con base de umbral o más en un grupo; Pareto dentro del tramo abierto."""
    abierto = max(filas)
    n = bi = 0.0
    for d, nn, m, *_ in filas:
        if d >= umbral:
            n, bi = n + nn, bi + nn * m
        elif d == abierto[0]:
            alfa = m / (m - d)
            k = nn * (d / umbral) ** alfa
            n, bi = n + k, bi + k * umbral * alfa / (alfa - 1)
    return n, bi

def cuotas_memorias():
    """{(año, inicio del tramo): cuota a ingresar en M€} de las memorias."""
    acc = defaultdict(float)
    for r in csv.DictReader(open(DATOS / "isd_cat_memorias_tramos_grupo.csv", encoding="utf-8")):
        acc[(int(r["anio"]), int(r["base_desde_miles"]) * 1000)] += float(r["cuota_final_eur"]) / 1e6
    return acc

def variabilidad():
    f, qf, defu = ipc(), cuotas_memorias(), V1.cargar()[0]
    out = []
    for a in ANIOS:
        F = SP.filas_plantilla(a)
        tot_n, tot_bi = sum(x[1] for fs in F.values() for x in fs), sum(x[1] * x[2] for fs in F.values() for x in fs) / 1e6
        tot_qi = sum(x[1] * x[4] for fs in F.values() for x in fs) / 1e6
        cuota = SP.CAT_OBS[a][1]
        if a == CENTRAL:
            n8, b8, q8 = XIFRES_2023_800
        else:
            ab = [x for fs in F.values() for x in fs if x[0] == 800_000]
            n8, b8, q8 = sum(x[1] for x in ab), sum(x[1] * x[2] for x in ab) / 1e6, qf[(a, 800_000)]
        def fila(grupo, concepto, valor, observado):
            out.append(dict(anio=a, grupo=grupo, concepto=concepto, valor=round(valor, 3), observado=observado))
        fila("todos", "autoliquidaciones", tot_n, "sí")
        fila("todos", "autoliquidaciones por fallecido", tot_n / sum(n for (b, c, *_), n in defu.items() if (b, c) == (a, "CAT")), "sí")
        dir_ = [x for g, fs in F.items() if g in ("G1", "G2_conyuge", "G2_sin_conyuge") for x in fs]
        fila("grupos I y II", "% de la base en celdas con las demás reducciones sin identificar (base liquidable < 5 %)",
             100 * sum(x[1] * x[2] for x in dir_ if x[3] < 0.05 * x[2]) / sum(x[1] * x[2] for x in dir_), "sí")
        fila("todos", "base imponible, M€ de 2023", tot_bi * f[a], "sí")
        fila("todos", "cuota íntegra, M€ de 2023", tot_qi * f[a], "sí")
        fila("todos", "cuota a ingresar, M€ de 2023", cuota * f[a], "sí")
        fila("todos", "base de más de 800.000 € nominales: % de autoliquidaciones", 100 * n8 / tot_n, "sí")
        fila("todos", "base de más de 800.000 € nominales: % de la base", 100 * b8 / tot_bi, "sí")
        fila("todos", "base de más de 800.000 € nominales: % de la cuota a ingresar", 100 * q8 / cuota, "sí")
        for u in UMBRALES:
            obs = "sí" if a == CENTRAL else "Pareto"
            r = {g: _sobre(fs, u / f[a]) for g, fs in F.items()}
            n, b = sum(x[0] for x in r.values()), sum(x[1] for x in r.values()) / 1e6
            e = f"{u // 1_000_000} M€ de 2023 o más"
            fila("todos", f"{e}: autoliquidaciones", n, obs)
            fila("todos", f"{e}: % de autoliquidaciones", 100 * n / tot_n, obs)
            fila("todos", f"{e}: base, M€ de 2023", b * f[a], obs)
            fila("todos", f"{e}: % de la base", 100 * b / tot_bi, obs)
            for g in r:
                fila(g, f"{e}: autoliquidaciones", r[g][0], obs)
        for g, fs in F.items():
            fila(g, "autoliquidaciones", sum(x[1] for x in fs), "sí")
            fila(g, "base imponible, M€ de 2023", sum(x[1] * x[2] for x in fs) / 1e6 * f[a], "sí")
            fila(g, "cuota íntegra, M€ de 2023", sum(x[1] * x[4] for x in fs) / 1e6 * f[a], "sí")
    return out

def estimar(M):
    """Cifras clave de 2023 con un modelo: {indicador: valor}."""
    Q = {cc: SP._cuotas(M, cc, CENTRAL) for cc in SP.CCAA}
    coste = {cc: sum(w * (e - v) for w, _, v, e in q) / 1e6 for cc, q in Q.items()}
    mini = {cc: sum(w * max(0.0, e - v) for w, h, v, e in q if h.base_imponible >= SP.UMBRAL_GRANDES) / 1e6 for cc, q in Q.items()}
    todo = [x for q in Q.values() for x in q]
    grandes = [x for x in todo if x[1].base_imponible >= SP.UMBRAL_GRANDES]
    total = sum(coste.values())
    return {"coste de los beneficios autonómicos, 15 comunidades": total, "coste, Madrid": coste["MAD"],
            "coste, Cataluña": coste["CAT"], "coste, Andalucía": coste["AND"],
            "cuota vigente, 15 comunidades": sum(w * v for w, _, v, _ in todo) / 1e6,
            "cuota vigente, Cataluña": sum(w * v for w, _, v, _ in Q["CAT"]) / 1e6,
            "mínimo estatal del 100 % desde 1 M€, 15 comunidades": sum(mini.values()),
            "mínimo estatal del 100 % desde 1 M€, Madrid": mini["MAD"],
            "mínimo estatal del 100 % desde 1 M€, Cataluña": mini["CAT"],
            "mínimo estatal del 50 % desde 1 M€, 15 comunidades":
                sum(w * max(0.0, 0.5 * e - v) for w, _, v, e in grandes) / 1e6,
            "herederos, 15 comunidades": sum(x[0] for x in todo),
            "herederos que pagan más con el mínimo desde 1 M€": sum(w for w, _, v, e in grandes if e > v + 1),
            "herederos de 1 M€ o más, % del total": 100 * sum(x[0] for x in grandes) / sum(x[0] for x in todo),
            "herederos de 1 M€ o más, % del coste": 100 * sum(w * (e - v) for w, _, v, e in grandes) / 1e6 / total}

def main():
    var = variabilidad()
    modelos = {str(a): SP.Modelo(anio_plantilla=a) for a in ANIOS} | {k: SP.Modelo(abierto=c) for k, c in CORTES.items()}
    est = {k: estimar(M) for k, M in modelos.items()}
    filas = []
    for ind in est[str(CENTRAL)]:
        v = {k: e[ind] for k, e in est.items()}
        banda = [v[str(a)] for a in VALIDOS]
        previos = statistics.mean(banda[:-1])
        filas.append({"indicador": ind, **{f"plantilla {k}": round(x, 2) for k, x in v.items()},
                      "media simple 2014, 2015, 2016 y 2023": round(statistics.mean(banda), 2),
                      "media de épocas (2014-2016 y 2023)": round((previos + v[str(CENTRAL)]) / 2, 2),
                      "banda mínimo": round(min(banda), 2), "banda máximo": round(max(banda), 2)})
    obs_and = {(int(r["anio_devengo"]), r["grupo"]): int(r["importe_miles"]) / 1000
               for r in csv.DictReader(open(DATOS / "isd_and_badea_grupos.csv", encoding="utf-8"))}
    val = []
    for a in ANIOS:
        M = modelos[str(a)]
        for b in ANIOS:
            s, sb = M.liquidar("CAT", b), M.base("CAT", b)
            val.append(dict(plantilla=a, anio=b, dentro_de_muestra="sí" if a == b else "no", base_sim_meur=round(sb, 1),
                            base_obs_meur=SP.CAT_OBS[b][0], base_error=round(sb / SP.CAT_OBS[b][0] - 1, 4),
                            cuota_sim_meur=round(s, 1), cuota_obs_meur=SP.CAT_OBS[b][1],
                            cuota_error=round(s / SP.CAT_OBS[b][1] - 1, 4)))
        r = sum(M.liquidar("AND", b, por_grupo=True)["II"] for b in GRUPO_AND) / sum(obs_and[(b, "II")] for b in GRUPO_AND)
        print(f"plantilla {a}: Andalucía, grupo II 2011-2017, simulado / observado = {r:.2f}")
    SP._escribir("isd_v2_anios_variabilidad.csv", var)
    SP._escribir("isd_v2_anios_estimaciones.csv", filas)
    SP._escribir("isd_v2_anios_validacion.csv", val)
    for r in var:
        if r["grupo"] == "todos":
            print(r["anio"], r["concepto"], r["valor"], r["observado"])
    for r in filas:
        print(r)
    for r in val:
        print(r["plantilla"], "->", r["anio"], f"base {r['base_error']:+.1%}, cuota {r['cuota_error']:+.1%}")

if __name__ == "__main__":
    main()
