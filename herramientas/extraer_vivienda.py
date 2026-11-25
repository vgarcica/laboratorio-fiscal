"""Valor tasado medio de la vivienda libre por comunidad (€/m2, media anual de los trimestres publicados).

  python herramientas/extraer_vivienda.py

Fuente: Ministerio de Vivienda y Agenda Urbana, Estadística de Valor Tasado de la Vivienda (VDP006_01.csv, datos.gob.es),
descargada en fuentes/estadisticas/vivienda/. Escribe datos/vivienda_tasada_ccaa.csv (anio, ccaa, eur_m2, trimestres).
"""
import csv
import sys
from collections import defaultdict
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))
from motor import ip  # noqa: E402

NOMBRE = {"Andalucía": "AND", "Aragón": "ARA", "Asturias, Principado de": "AST", "Balears, Illes": "BAL", "Canarias": "CAN",
          "Cantabria": "CNT", "Castilla y León": "CYL", "Castilla-La Mancha": "CLM", "Cataluña": "CAT",
          "Comunitat Valenciana": "VAL", "Extremadura": "EXT", "Galicia": "GAL", "Madrid, Comunidad de": "MAD",
          "Murcia, Region de": "MUR", "Rioja, La": "RIO", "Total nacional": "TOT"}


def main():
    v, uni = defaultdict(dict), defaultdict(dict)
    with open(RAIZ / "fuentes" / "estadisticas" / "vivienda" / "VDP006_01.csv", encoding="utf-8-sig") as f:
        for r in csv.DictReader(f, delimiter=";"):
            cc = NOMBRE.get(r["Comunidad_Autónoma"])
            if r["Régimen"] != "Libre" or not r["Valor"] or not cc:
                continue
            k = (int(r["Año"]), cc)
            if r["Provincia"] == "Total CCAA":
                v[k][int(r["Trimestre"])] = float(r["Valor"])
            elif r["Provincia"] == r["Comunidad_Autónoma"]:       # uniprovinciales sin fila «Total CCAA» (BAL, CNT, RIO)
                uni[k][int(r["Trimestre"])] = float(r["Valor"])
    for k, t in uni.items():
        v.setdefault(k, t)
    filas = [dict(anio=a, ccaa=cc, eur_m2=round(sum(t.values()) / len(t), 1), trimestres=len(t))
             for (a, cc), t in sorted(v.items()) if 2009 <= a <= 2024]
    faltan = [(a, cc) for a in range(2011, 2024) for cc in list(ip.NOMBRES) + ["TOT"] if (a, cc) not in v]
    assert not faltan, faltan
    with open(RAIZ / "datos" / "vivienda_tasada_ccaa.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(filas[0]), lineterminator="\n"); w.writeheader(); w.writerows(filas)
    print(len(filas), "filas")


if __name__ == "__main__":
    main()
