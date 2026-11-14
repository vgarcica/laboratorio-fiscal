"""Tipo marginal máximo autonómico del IRPF (escala autonómica de la base liquidable general) por CCAA y año,
extraído del Cap. IV de Hacienda (fuentes/txt/<año>/completo.txt). Control para el análisis de movilidad.

  python3 -m motor.irpf_tipos   ->  datos/irpf_tipo_max_ccaa.csv

Regla: en la sección de IRPF de cada CCAA se toma la primera escala autonómica tras "escala autonómica";
si hay escalas por ejercicio ("Ejercicio 2022:"), la del año del capítulo. El tipo máximo es el de la fila
"En adelante" o, si la tabla termina en texto ("aplicar el tipo del X % a la parte ... que exceda"), ese X.
"""
from __future__ import annotations

import csv
import re

from .ip import RAIZ
from .trocear_pdf import CABECERAS_CCAA

TXT = RAIZ / "fuentes" / "txt"
PCT = r"(\d{1,2},\d{1,2})\s*%?"


def _num(s):
    return float(s.replace(".", "").replace(",", "."))


def seccion_irpf(lineas):
    ini = next(i for i, l in enumerate(lineas) if re.match(r"^\s*IMPUESTO SOBRE LA RENTA DE LAS PERSONAS F[IÍ]SICAS\s*$", l))
    fin = next(i for i, l in enumerate(lineas) if i > ini + 100 and re.match(r"^\s*I?MPUESTO SOBRE (?:EL )?PATRIMONIO\s*\*?\s*$", l))
    return lineas[ini:fin]


def trozos_ccaa(sec):
    marcas = []
    for i, l in enumerate(sec):
        s = l.strip()
        for cc, pat in CABECERAS_CCAA.items():
            if re.fullmatch(rf"(?:{pat})", s):
                marcas.append((i, cc))
                break
    out = {}
    for k, (i, cc) in enumerate(marcas):
        j = marcas[k + 1][0] if k + 1 < len(marcas) else len(sec)
        if len(sec[i:j]) > len(out.get(cc, [])):  # la sección real es el trozo más largo (no el índice)
            out[cc] = sec[i:j]
    return out


def tipo_max(trozo, anio):
    i0 = next((i for i, l in enumerate(trozo) if re.search(r"escala auton[oó]mica", l, re.I)), None)
    if i0 is None:
        return None, "sin escala"
    bloque = trozo[i0:i0 + 90]
    # si hay escalas por ejercicio, empezar en la del año
    k = next((i for i, l in enumerate(bloque) if re.match(rf"^\s*Ejercicio {anio}\s*:?", l)), None)
    if k is not None:
        bloque = bloque[k:]
    filas_pct = []
    for l in bloque[1:]:
        m = re.search(rf"(?:En adelante|[Rr]esto|[Ee]xceso)\s+{PCT}\s*$", l)
        if m:
            return _num(m.group(1)), "en adelante"
        m = re.search(rf"tipo (?:marginal )?del\s+{PCT}.*exceda", l)
        if m:
            return _num(m.group(1)), "texto"
        m = re.match(rf"^\s*[\d.]+,\d\d\s+[\d.]+,\d\d\s+[\d.]+,\d\d\s+{PCT}\s*$", l)
        if m:
            filas_pct.append(_num(m.group(1)))
        elif filas_pct and re.match(r"^\s*Ejercicio \d{4}", l):
            break
    return (max(filas_pct), "máximo de la tabla") if filas_pct else (None, "no leído")


def main():
    filas = []
    for d in sorted(TXT.glob("20*")):
        anio = int(d.name)
        f = d / "completo.txt"
        if not f.exists():
            continue
        trozos = trozos_ccaa(seccion_irpf(f.read_text(encoding="utf-8").splitlines()))
        for cc in sorted(CABECERAS_CCAA):
            t, como = tipo_max(trozos.get(cc, []), anio) if cc in trozos else (None, "sin sección")
            filas.append(dict(anio=anio, ccaa=cc, tipo_max_autonomico=t, metodo=como))
    with open(RAIZ / "datos" / "irpf_tipo_max_ccaa.csv", "w", newline="", encoding="utf-8") as fo:
        w = csv.DictWriter(fo, fieldnames=list(filas[0]))
        w.writeheader()
        w.writerows(filas)
    import collections
    print(collections.Counter(r["metodo"] for r in filas))
    anios = sorted({r["anio"] for r in filas})
    print("     " + " ".join(f"{a % 100:>5}" for a in anios))
    for cc in sorted(CABECERAS_CCAA):
        print(f"  {cc} " + " ".join(f"{(r['tipo_max_autonomico'] or 0):5.2f}" for r in filas if r["ccaa"] == cc))


if __name__ == "__main__":
    main()
