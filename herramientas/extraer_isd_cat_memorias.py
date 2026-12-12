"""Sucesiones de Cataluña, devengos de 2013 a 2016: cuadro de grupo de parentesco x tramo de base imponible de las
memorias de la Generalitat -> datos/isd_cat_memorias_tramos_grupo.csv

  python herramientas/extraer_isd_cat_memorias.py

Fuente: memòries tributàries de l'impost sobre successions (fuentes/estadisticas/isd_cat/*.pdf, no incluidas en el
repositorio; ver biblio/FUENTES.md), taules A-1.4 (2013 y 2014) y A-2 (2015 y 2016). Es el mismo cruce que publican los
datos abiertos para 2023 (conjunto xaxt-fghh), con otros cortes: 50, 150, 200, 400, 600 y 800 miles de euros, y un tramo
abierto desde 800.000 EUR.

Cada fila impresa se lee por la posición de las palabras. El script se detiene si la suma de los tramos no da el total
impreso de cada grupo, o la de los grupos el de Cataluña (tolerancia: 5 euros por redondeo).
"""
from __future__ import annotations

import csv
import re
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
PDF = RAIZ / "fuentes" / "estadisticas" / "isd_cat"
SALIDA = RAIZ / "datos" / "isd_cat_memorias_tramos_grupo.csv"
PAGINAS = {2013: ("memoria_isd_cat_2013_2014.pdf", 47), 2014: ("memoria_isd_cat_2013_2014.pdf", 49),
           2015: ("memoria_isd_cat_2015.pdf", 38), 2016: ("memoria_isd_cat_2016.pdf", 47)}      # y la página siguiente
GRUPOS = ("G1", "G2_conyuge", "G2_sin_conyuge", "G3", "G4", "TOTAL")
DESDE = (0, 50, 150, 200, 400, 600, 800)                  # miles de euros
MEDIAS = (2015, 2016)                                     # estas memorias intercalan la media tras cada importe
NUM = re.compile(r"^\d{1,3}(\.\d{3})*$")


def _filas(pagina):
    """Filas de datos de la página: [(es_total, [números sin porcentajes, '-' como None])], de arriba abajo."""
    pal = sorted(((w[1] + w[3]) / 2, w[0], w[4]) for w in pagina.get_text("words"))
    marcas = [(y, t == "Total") for y, x, t in pal if t in ("Fins", "Entre", "Més", "Total") and x < 175]
    out = []
    for y0, total in marcas:
        fila = sorted((x, t) for y, x, t in pal if abs(y - y0) < 3 and x > 178)
        out.append((total, [None if t == "-" else int(t.replace(".", "")) for _, t in fila if NUM.match(t) or t == "-"]))
    return out


def leer(anio):
    import pymupdf
    nombre, pag = PAGINAS[anio]
    doc = pymupdf.open(PDF / nombre)
    f1, f2 = _filas(doc[pag - 1]), _filas(doc[pag])
    if len(f1) != 48 or len(f2) != 48:
        raise SystemExit(f"{anio}: se esperaban 48 filas por página y hay {len(f1)} y {len(f2)}")
    datos = {}
    for i, ((t1, a), (t2, b)) in enumerate(zip(f1, f2)):
        g, k = GRUPOS[i // 8], i % 8
        if t1 != (k == 7) or t2 != (k == 7):
            raise SystemExit(f"{anio} {g}: fila {k} fuera de sitio")
        if anio in MEDIAS:
            n, bi, bl, qi = a[0], a[1], a[3], a[5]
        else:
            n, bi, bl, qi = a[:4]
        b = [x for x in b if x is not None]
        qf = b[-2] if anio in MEDIAS else b[-1]           # cuota a ingresar: último importe de la fila
        datos[(g, "total" if k == 7 else DESDE[k])] = dict(n=n, bi=bi, bl=bl, qi=qi, qf=qf)
    return datos


def comprobar(anio, datos, campos=("n", "bi", "bl", "qi", "qf")):
    for c in campos:
        for g in GRUPOS:
            s, t = sum(datos[(g, k)][c] for k in DESDE), datos[(g, "total")][c]
            if abs(s - t) > 5:
                raise SystemExit(f"{anio} {g} {c}: los tramos suman {s} y el total impreso es {t}")
        for k in (*DESDE, "total"):
            s, t = sum(datos[(g, k)][c] for g in GRUPOS[:-1]), datos[("TOTAL", k)][c]
            if abs(s - t) > 5:
                raise SystemExit(f"{anio} tramo {k} {c}: los grupos suman {s} y el total impreso es {t}")


def main():
    filas = []
    for a in PAGINAS:
        datos = leer(a)
        comprobar(a, datos)
        for g in GRUPOS[:-1]:
            for k in DESDE:
                d = datos[(g, k)]
                filas.append(dict(anio=a, grupo=g, base_desde_miles=k, autoliquidaciones=d["n"],
                                  base_imponible_eur=d["bi"], base_liquidable_eur=d["bl"], cuota_integra_eur=d["qi"],
                                  cuota_final_eur=d["qf"]))
        t = datos[("TOTAL", "total")]
        print(f"{a}: {t['n']:,} autoliquidaciones, base {t['bi'] / 1e6:,.1f} M€, cuota íntegra {t['qi'] / 1e6:,.1f} M€, "
              f"a ingresar {t['qf'] / 1e6:,.1f} M€; cuadra con los totales impresos")
    with open(SALIDA, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(filas[0]), lineterminator="\n")
        w.writeheader()
        w.writerows(filas)
    print(f"{SALIDA.relative_to(RAIZ)}: {len(filas)} filas")


if __name__ == "__main__":
    main()
