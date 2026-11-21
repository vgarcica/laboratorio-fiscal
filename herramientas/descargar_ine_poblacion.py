#!/usr/bin/env python3
"""Población residente de 18 o más años por comunidad a 1 de enero de 2025 (INE, Estadística Continua de Población,
tabla 56940: «Población residente por fecha, sexo y edad»). Es la población a la fecha de devengo del Patrimonio de 2024
(31/12/2024) y define los grupos de riqueza de «quién paga» (el 1 %, el 0,1 % y el 0,01 % de los adultos).

  python herramientas/descargar_ine_poblacion.py

Guarda la respuesta en bruto en fuentes/ine_56940.json y el resultado en datos/poblacion_adulta_ccaa.csv.
"""
import csv
import json
import pathlib
import re
import ssl
import sys
import urllib.request

RAIZ = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))
from motor.sucesiones_agregado import _cc  # noqa: E402

URL = "https://servicios.ine.es/wstempus/js/ES/DATOS_TABLA/56940?nult=4"
ANIO, PERIODO = 2025, 19          # 1 de enero de 2025


def main():
    try:
        import truststore
        ctx = truststore.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    except ImportError:
        ctx = ssl.create_default_context()
    crudo = urllib.request.urlopen(urllib.request.Request(URL, headers={"User-Agent": "Mozilla/5.0"}), context=ctx,
                                   timeout=180).read()
    (RAIZ / "fuentes" / "ine_56940.json").write_bytes(crudo)
    adultos, total = {}, {}
    for s in json.loads(crudo):
        partes = [p.strip() for p in s["Nombre"].split(".")]
        if partes[0] != "Total" or len(partes) < 3:
            continue
        cc = _cc(partes[2])
        if cc is None:
            continue
        v = next((x["Valor"] for x in s["Data"] if x["Anyo"] == ANIO and x["FK_Periodo"] == PERIODO), None)
        if v is None:
            continue
        if partes[1] == "Todas las edades":
            total[cc] = v
            continue
        m = re.match(r"(\d+)", partes[1])
        if m and int(m.group(1)) >= 18:
            adultos[cc] = adultos.get(cc, 0) + v
    assert len(adultos) == 15 and len(total) == 15, (len(adultos), len(total))
    with open(RAIZ / "datos" / "poblacion_adulta_ccaa.csv", "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh, lineterminator="\n")
        w.writerow(["ccaa", "fecha", "poblacion_total", "poblacion_18_o_mas"])
        for cc in sorted(adultos):
            w.writerow([cc, "2025-01-01", int(total[cc]), int(adultos[cc])])
    print(f"Adultos en las 15 comunidades a 1/1/2025: {sum(adultos.values()):,.0f} (población total {sum(total.values()):,.0f})")


if __name__ == "__main__":
    main()
