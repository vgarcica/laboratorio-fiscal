#!/usr/bin/env python3
"""IPC general nacional del INE (serie IPC251852, índice, base 2021), diciembre de 2011 a 2024.

  python herramientas/descargar_ine_ipc.py

Lo usa `motor/robustez_comportamiento.py` para pasar la distribución fija de 2012 a euros reales (prueba de robustez
del tipo simulado). Se toma diciembre porque el Patrimonio se devenga el 31 de diciembre. Guarda la respuesta en
bruto en fuentes/ine_ipc251852.json y la serie en datos/ipc_diciembre.csv. Solo biblioteca estándar.
"""
import csv
import json
import pathlib
import ssl
import urllib.request
from datetime import datetime, timezone

RAIZ = pathlib.Path(__file__).resolve().parent.parent
URL = "https://servicios.ine.es/wstempus/js/ES/DATOS_SERIE/IPC251852?date=20111201:20241231"


def main():
    try:
        import truststore
        ctx = truststore.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    except ImportError:
        ctx = ssl.create_default_context()
    crudo = urllib.request.urlopen(urllib.request.Request(URL, headers={"User-Agent": "Mozilla/5.0"}), context=ctx,
                                   timeout=60).read()
    (RAIZ / "fuentes" / "ine_ipc251852.json").write_bytes(crudo)
    d = json.loads(crudo)
    filas = []
    for x in d["Data"]:
        f = datetime.fromtimestamp(x["Fecha"] / 1000, tz=timezone.utc)
        if x["FK_Periodo"] == 12:
            filas.append(dict(anio=x["Anyo"], mes=12, indice=x["Valor"]))
    filas.sort(key=lambda r: r["anio"])
    assert [r["anio"] for r in filas] == list(range(2011, 2025)), [r["anio"] for r in filas]
    with open(RAIZ / "datos" / "ipc_diciembre.csv", "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=["anio", "mes", "indice"], lineterminator="\n")
        w.writeheader()
        w.writerows(filas)
    print(f"{d['Nombre']}: {len(filas)} diciembres; 2012 = {filas[1]['indice']}, 2024 = {filas[-1]['indice']}")


if __name__ == "__main__":
    main()
