"""Validación de los agregados del IRPF (ahorro y base general) en todos los ejercicios con datos descargados.

  python -m motor.irpf_validacion          -> datos/irpf_validacion_anios.csv

Repite, año a año, las dos validaciones fuera de muestra que se usan para 2024:
  ahorro    la dispersión se calibra solo con el total nacional y se predice la cuota del ahorro de cada comunidad
            (`motor.ahorro_agregado`);
  general   el modelo se calibra con la cuota íntegra estatal y se predice la cuota íntegra autonómica de cada
            comunidad con su escala propia (`motor.trabajo_agregado`).
Sirve para comprobar que el error medido en 2024 no es una casualidad de ese ejercicio y que las escalas de cada año
(incluidos el gravamen complementario de 2012-2014 y la transitoria de 2015) están bien cargadas: una escala mal
transcrita dispararía el error de ese año.

En el ahorro se separan las comunidades con dos tramos altos fundidos por secreto estadístico (ver
`ahorro_agregado.fusionar`): la forma nacional por tramos no es comparable con un tramo fundido y su error no mide el
método. Los ejercicios sin tablas descargadas se omiten y se listan.
Descarga: herramientas/descargar_aeat_irpf_cuotas.py.
"""
from __future__ import annotations

import csv

from . import ahorro_agregado as AH
from . import trabajo_agregado as TR
from .extraer_estadisticas import DATOS

ANIOS = range(2011, 2025)


def _med_max(errs):
    e = sorted(errs.items(), key=lambda kv: kv[1])
    return 100 * e[len(e) // 2][1], 100 * e[-1][1], e[-1][0]


def validar():
    filas, faltan = [], []
    for anio in ANIOS:
        try:
            _, res, nac = AH.analizar(anio)
            if nac:
                err = {cc: abs(r["cuota_forma_nacional"] / r["cuota_obs"] - 1) for cc, r in res.items() if r["fusion"] < 2}
                fundidas = sorted(cc for cc, r in res.items() if r["fusion"] >= 2)
                med, mx, peor = _med_max(err)
                filas.append(dict(anio=anio, base="ahorro", cuota_obs_meur=round(sum(r["cuota_obs"] for r in res.values()), 1),
                                  ccaa=len(err), error_mediano_pct=round(med, 2), error_maximo_pct=round(mx, 2), peor=peor,
                                  fundidas=" ".join(fundidas)))
            tr = TR.analizar(anio)
            med, mx, peor = _med_max({cc: abs(r["aut_sim"] / r["aut_obs"] - 1) for cc, r in tr.items()})
            filas.append(dict(anio=anio, base="general", cuota_obs_meur=round(sum(r["aut_obs"] for r in tr.values()), 1),
                              ccaa=len(tr), error_mediano_pct=round(med, 2), error_maximo_pct=round(mx, 2), peor=peor,
                              fundidas=""))
        except AH.FaltanDatos:
            faltan.append(anio)
    return filas, faltan


def main():
    filas, faltan = validar()
    with open(DATOS / "irpf_validacion_anios.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(filas[0]), lineterminator="\n")
        w.writeheader()
        w.writerows(filas)
    print("Validación fuera de muestra de los agregados del IRPF, por ejercicio (error absoluto por comunidad, %)")
    print(f"  {'año':<6}{'base':<9}{'cuota declarada M€':>20}{'CCAA':>6}{'mediana':>9}{'máximo':>8}  peor  fundidas")
    for r in filas:
        print(f"  {r['anio']:<6}{r['base']:<9}{r['cuota_obs_meur']:20.1f}{r['ccaa']:6d}{r['error_mediano_pct']:9.2f}"
              f"{r['error_maximo_pct']:8.2f}  {r['peor']}   {r['fundidas']}")
    for base in ("ahorro", "general"):
        xs = [r for r in filas if r["base"] == base]
        if xs:
            print(f"  {base}: {len(xs)} ejercicios; error mediano entre {min(r['error_mediano_pct'] for r in xs):.2f} y "
                  f"{max(r['error_mediano_pct'] for r in xs):.2f} %; máximo {max(r['error_maximo_pct'] for r in xs):.2f} %")
    if faltan:
        print("  Sin tablas descargadas:", ", ".join(map(str, faltan)))
    print("\nDetalle: datos/irpf_validacion_anios.csv")


if __name__ == "__main__":
    main()
