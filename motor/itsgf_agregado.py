"""Recaudación conjunta del IP y del ITSGF en las 15 comunidades, 2021-2024, frente al efecto mecánico (apartado 5.2).

  python -m motor.itsgf_agregado

Datos observados (cuota a ingresar, M€):
  IP por comunidad: datos/ip_ccaa.csv (variable «cuota»).
  ITSGF 2022 por comunidad: datos/itsgf_2022_ccaa.csv (nota de prensa de Hacienda de 20/09/2023).
  IP + ITSGF 2023 y 2024: datos/ip_itsgf_territorios.csv (AEAT); el total de las 15 es el total menos «OTROS» (Ceuta,
  Melilla y no residentes). El ITSGF de 2023-2024 se publica para AND, CAT, GAL y MAD; el del resto, por diferencia.

Efecto mecánico: el de motor.comportamiento (datos/descomposicion_recaudacion_ip.csv, columna delta_mecanico_ip_itsgf):
las normas de cada año aplicadas a la distribución del año anterior, IP más ITSGF. Recaudación esperada = mecánico +
crecimiento común (mediana de las comunidades sin cambio normativo ese año) sobre la recaudación previa más el mecánico.

Aviso: el único parámetro del ITSGF del modelo (MU) se calibra con el ITSGF de Madrid en 2022, de modo que la
comparación de 2022 no es del todo independiente; la de 2023 y 2024 queda fuera de esa calibración.

Salida: datos/itsgf_agregado.csv.
"""
from __future__ import annotations

import csv
from collections import defaultdict

from .extraer_estadisticas import DATOS
from .ip import CCAA_REGIMEN_COMUN as CC

ANIOS = (2021, 2022, 2023, 2024)


def observado():
    """{año: {cc: [IP, ITSGF]}} en M€, más la clave 'RESTO' en 2023-2024 para el ITSGF no publicado por comunidad."""
    ip = defaultdict(dict)
    for r in csv.DictReader(open(DATOS / "ip_ccaa.csv", encoding="utf-8")):
        if r["variable"] == "cuota" and r["ccaa"] in CC and int(r["anio"]) in ANIOS:
            ip[int(r["anio"])][r["ccaa"]] = float(r["importe_meur"])
    out = {a: {cc: [ip[a][cc], 0.0] for cc in CC} for a in ANIOS}
    for r in csv.DictReader(open(DATOS / "itsgf_2022_ccaa.csv", encoding="utf-8")):
        if r["ccaa"] in CC:
            out[2022][r["ccaa"]][1] = float(r["itsgf_meur"])
    ter = defaultdict(dict)
    for r in csv.DictReader(open(DATOS / "ip_itsgf_territorios.csv", encoding="utf-8")):
        ter[int(r["anio"])][r["territorio"]] = r
    for a in (2023, 2024):
        t = ter[a]
        total15 = float(t["TOT"]["cuota_ip_mas_itsgf_meur"]) - float(t["OTROS"]["cuota_ip_mas_itsgf_meur"])
        for cc in ("AND", "CAT", "GAL", "MAD"):
            out[a][cc][1] = float(t[cc]["itsgf_meur"])
        out[a]["RESTO"] = [0.0, total15 - sum(sum(v) for v in out[a].values())]
    return out


def mecanico():
    """({año: {cc: Δ mecánico IP+ITSGF}}, {año: crecimiento común}, {año: Δ mecánico solo del ITSGF})"""
    d, it = defaultdict(dict), defaultdict(float)
    g = {}
    for r in csv.DictReader(open(DATOS / "descomposicion_recaudacion_ip.csv", encoding="utf-8")):
        a = int(r["anio"])
        if a in ANIOS[1:]:
            d[a][r["ccaa"]] = float(r["delta_mecanico_ip_itsgf"])
            it[a] += float(r["delta_mecanico_ip_itsgf"]) - float(r["delta_mecanico_ip"])
            if r["crec_comun"]:
                g[a] = float(r["crec_comun"])
    return d, g, it


def analizar():
    obs, (mec, g, it) = observado(), mecanico()
    tot = {a: sum(sum(v) for v in obs[a].values()) for a in ANIOS}
    filas = []
    for a in ANIOS[1:]:
        m = sum(mec[a].values())
        prev = {cc: sum(v) for cc, v in obs[a - 1].items()}
        esp = sum(mec[a].get(cc, 0.0) + g[a] * (prev.get(cc, 0.0) + mec[a].get(cc, 0.0)) for cc in set(prev) | set(mec[a]))
        filas.append(dict(anio=a, total_prev=tot[a - 1], total=tot[a], delta_obs=tot[a] - tot[a - 1], delta_mecanico=m,
                          crec_comun=g[a], delta_esperado=esp, resto=tot[a] - tot[a - 1] - esp,
                          itsgf=sum(v[1] for v in obs[a].values()),
                          mad=sum(obs[a]["MAD"]), mad_prev=sum(obs[a - 1]["MAD"]), mad_mec=mec[a]["MAD"]))
    itsgf_mec22 = it[2022]                      # parte del ITSGF en el efecto mecánico de 2022
    return tot, filas, itsgf_mec22


def main():
    tot, filas, itm = analizar()
    print("IP + ITSGF, 15 comunidades (M€): " + "; ".join(f"{a}: {v:.1f}" for a, v in tot.items()))
    print(f"\n  {'año':<6}{'Δ observado':>12}{'Δ mecánico':>12}{'crec. común':>12}{'Δ esperado':>12}{'resto':>9}{'resto/esp.':>11}"
          f"{'ITSGF':>8}{'Madrid':>9}{'crec. MAD':>10}")
    for f in filas:
        print(f"  {f['anio']:<6}{f['delta_obs']:12.1f}{f['delta_mecanico']:12.1f}{100 * f['crec_comun']:11.1f}%"
              f"{f['delta_esperado']:12.1f}{f['resto']:9.1f}{100 * f['resto'] / f['delta_esperado']:10.1f}%"
              f"{f['itsgf']:8.1f}{f['mad']:9.1f}{100 * (f['mad'] / f['mad_prev'] - 1) if f['mad_prev'] else float('nan'):9.1f}%")
    with open(DATOS / "itsgf_agregado.csv", "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=list(filas[0]), lineterminator="\n")
        w.writeheader()
        w.writerows({k: (round(v, 4) if isinstance(v, float) else v) for k, v in f.items()} for f in filas)
    print(f"\nITSGF de 2022: observado {filas[0]['itsgf']:.1f} M€; mecánico {itm:.1f} M€ "
          f"({100 * (filas[0]['itsgf'] / itm - 1):+.1f} %)")
    print("Detalle: datos/itsgf_agregado.csv")


if __name__ == "__main__":
    main()
