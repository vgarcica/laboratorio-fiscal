#!/usr/bin/env python3
"""Segunda tanda de descargas del paso 3. Complementa a descargar_datos_paso3.py.

Uso:   python3 descargar_datos_paso3_b.py      (en Windows: py descargar_datos_paso3_b.py)
Ponlo en la MISMA carpeta que el primer script: usa la misma carpeta datos_paso3/, no vuelve a pedir
nada que ya exista (ni de esta tanda ni de la anterior) y al final rehace datos_paso3.zip con todo.

Qué baja:
  1. Anexos en Excel de los libros del Impuesto sobre el Patrimonio 2011-2022 (cuadros y anexo
     estadístico por tramos y CCAA): leer Excel es mucho más fiable que extraer tablas de un PDF.
  2. Recaudación por CCAA de 2011-2013, que no está en la serie "Recaudación definitiva" (empieza en
     2014): se prueba el informe de la Inspección General y "Las Haciendas Autonómicas en cifras".
"""
import pathlib
import time
import urllib.error
import urllib.parse
import urllib.request
import zipfile

H = "https://www.hacienda.gob.es"
RAIZ = pathlib.Path(__file__).resolve().parent / "datos_paso3"
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
                    "Chrome/124.0 Safari/537.36", "Accept": "*/*"}
FIRMAS = {".pdf": b"%PDF", ".zip": b"PK", ".xlsx": b"PK", ".xls": b"\xd0\xcf\x11\xe0"}


def carpetas_ip(a):
    return [f"{H}/Documentacion/Publico/Tributos/Estadisticas/IP/{a}", f"{H}/SGT/Tributos/Estadisticas/IP/{a}",
            f"{H}/sgt/tributos/estadisticas/ip/{a}", f"{H}/SGT/Tributos/estadisticas/ip/{a}"]


def anexos_ip(a):
    """(nombre local, [urls candidatas]) para los ficheros Excel de cada libro."""
    grupos = {
        "Cuadros": ["Cuadros.zip", "Cuadros_IP.zip", "cuadros.zip", f"Cuadros-IP-{a}.zip", f"cuadros-ip-{a}.zip"],
        "Anexo": ["Anexo.zip", "Anexo_IP.zip", "anexo.zip", f"Anexo-IP-{a}.zip", f"anexo-ip-{a}.zip",
                  "Anexo_IP.xls", "Anexo IP.xls", "Anexo.xlsx", "anexo.xlsx"],
    }
    out = []
    for g, nombres in grupos.items():
        urls = [f"{c}/{urllib.parse.quote(n)}" for c in carpetas_ip(a) for n in nombres]
        out.append((f"IP_{a}_{g}", urls))
    return out


def recaudacion_antigua(a):
    hac = urllib.parse.quote("LasHaciendasAutonómicasEnCifras")
    return [
        (f"IngresosAplicadosCCAA_{a}", [f"{H}/IG/Web/CCAA/{a}/IngresosAplicadosCCAA-Conceptos.pdf"]),
        (f"HaciendasAutonomicasEnCifras_{a}",
         [f"{H}/Documentacion/Publico/PortalVarios/FinanciacionTerritorial/Autonomica/{hac}{a}.pdf",
          f"{H}/Documentacion/Publico/PortalVarios/FinanciacionTerritorial/Autonomica/LasHaciendasAutonomicasEnCifras{a}.pdf"]),
    ]


def existe(carpeta, base):
    return any(p.stat().st_size > 5_000 for p in carpeta.glob(base + ".*"))


def bajar(urls, carpeta, base):
    if existe(carpeta, base):
        return "ya estaba"
    for u in urls:
        ext = pathlib.Path(urllib.parse.unquote(u)).suffix.lower()
        try:
            with urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=90) as r:
                datos = r.read()
            if datos.startswith(FIRMAS.get(ext, b"")) and len(datos) > 5_000:
                (carpeta / (base + ext)).write_bytes(datos)
                return f"OK  ({len(datos) // 1024} KB)  {u}"
        except (urllib.error.URLError, TimeoutError, ConnectionError):
            pass
        time.sleep(0.3)
    return "no encontrado"


def main():
    tareas = []
    for a in range(2011, 2023):
        tareas += [(RAIZ / "libros_ip_excel", b, u) for b, u in anexos_ip(a)]
    for a in range(2011, 2014):
        tareas += [(RAIZ / "recaudacion", b, u) for b, u in recaudacion_antigua(a)]
    for carpeta, base, urls in tareas:
        carpeta.mkdir(parents=True, exist_ok=True)
        print(f"{carpeta.name}/{base:<36} {bajar(urls, carpeta, base)}")
    zp = RAIZ.with_suffix(".zip")
    with zipfile.ZipFile(zp, "w", zipfile.ZIP_DEFLATED) as z:
        for f in sorted(p for p in RAIZ.rglob("*") if p.is_file()):
            z.write(f, f.relative_to(RAIZ.parent))
    print(f"\nListo: {zp}  (envíame este zip; incluye también lo de la primera tanda)")


if __name__ == "__main__":
    main()
