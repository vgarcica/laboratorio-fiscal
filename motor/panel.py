"""Genera el panel de tipos efectivos simulados (CCAA x año x contribuyente tipo).

Uso:  python3 -m motor.panel [--desde 2011 --hasta 2025] [--salida salidas/]
Solo incluye CCAA-año con parámetros cargados; informa de la cobertura.
"""
from __future__ import annotations

import argparse
import csv
from pathlib import Path

from . import ip, isd

BASES_IP = [500e3, 800e3, 1e6, 1.5e6, 2e6, 3e6, 4e6, 5e6, 10e6, 20e6, 40e6, 100e6]
RENDIMIENTOS = [None, 0.01, 0.03]  # None = sin límite conjunto (tipo legal); 1 % y 3 % = renta del ahorro
BASES_ISD = [100e3, 200e3, 500e3, 800e3, 1e6, 2e6, 5e6]
HEREDEROS = [("I", 18), ("II", 30), ("III", 40)]  # hijo de 18, hijo de 30, sobrino


def panel_ip(desde, hasta):
    filas, faltan = [], set()
    for ccaa in ip.CCAA_REGIMEN_COMUN:
        for anio in range(desde, hasta + 1):
            try:
                r = ip.regimen(ccaa, anio)
            except KeyError:
                faltan.add((ccaa, anio))
                continue
            for b in BASES_IP:
                for rend in RENDIMIENTOS:
                    c = ip.Contribuyente.tipo(b, anio, rend)
                    l = ip.liquidar(c, ccaa, anio)
                    d = l.como_dict()
                    d.update(rendimiento=("sin_limite" if rend is None else rend),
                             tipo_marginal=ip.tipo_marginal(c, ccaa, anio),
                             recaudacion_ccaa=l.ip_a_ingresar, recaudacion_estado=l.itsgf_a_ingresar,
                             provisional=r.provisional, nombre=ip.NOMBRES[ccaa])
                    filas.append(d)
    return filas, faltan


def panel_isd(desde, hasta):
    filas, faltan = [], set()
    for ccaa in ip.CCAA_REGIMEN_COMUN:
        for anio in range(desde, hasta + 1):
            try:
                isd._regimen_dict(ccaa, anio, False)
            except KeyError:
                faltan.add((ccaa, anio))
                continue
            for b in BASES_ISD:
                for grupo, edad in HEREDEROS:
                    l = isd.liquidar(isd.Heredero(b, grupo, edad), ccaa, anio)
                    d = l.como_dict()
                    d.update(edad=edad, nombre=ip.NOMBRES[ccaa])
                    filas.append(d)
    return filas, faltan


def _escribir(filas, ruta):
    if not filas:
        return
    with open(ruta, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(filas[0].keys()))
        w.writeheader()
        w.writerows(filas)


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--desde", type=int, default=2011)
    ap.add_argument("--hasta", type=int, default=2026)
    ap.add_argument("--salida", default=str(ip.RAIZ / "salidas"))
    a = ap.parse_args(argv)
    out = Path(a.salida)
    out.mkdir(parents=True, exist_ok=True)
    fi, mi = panel_ip(a.desde, a.hasta)
    fs, ms = panel_isd(a.desde, a.hasta)
    _escribir(fi, out / "panel_ip_itsgf.csv")
    _escribir(fs, out / "panel_isd.csv")
    n = len(ip.CCAA_REGIMEN_COMUN) * (a.hasta - a.desde + 1)
    print(f"IP:  {n - len(mi)}/{n} CCAA-año con parámetros, {len(fi)} filas")
    print(f"ISD: {n - len(ms)}/{n} CCAA-año con parámetros, {len(fs)} filas")


if __name__ == "__main__":
    main()
