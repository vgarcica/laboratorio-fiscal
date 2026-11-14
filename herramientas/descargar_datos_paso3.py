#!/usr/bin/env python3
"""Descarga los PDF del paso 3 (recaudación por CCAA y estadística del Impuesto sobre el Patrimonio).

Uso:   python3 descargar_datos_paso3.py          (en Windows: py descargar_datos_paso3.py)
Solo usa la biblioteca estándar de Python. Crea la carpeta datos_paso3/ junto al script,
no vuelve a bajar lo que ya existe y al final crea datos_paso3.zip para enviármelo.
Los nombres de los libros cambian según el año, así que el script prueba varias variantes.
"""
import pathlib
import time
import urllib.error
import urllib.request
import zipfile

H = "https://www.hacienda.gob.es"
RAIZ = pathlib.Path(__file__).resolve().parent / "datos_paso3"
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
                    "Chrome/124.0 Safari/537.36", "Accept": "application/pdf,*/*"}


def candidatos_recaudacion(a):
    return [f"{H}/CDI/Impuestos/RecaudacionDefinitiva{a}.pdf",
            f"{H}/Documentacion/Publico/CDI/Impuestos/RecaudacionDefinitiva{a}.pdf"]


def candidatos_libro_ip(a):
    carpetas = [f"{H}/SGT/Tributos/Estadisticas/IP/{a}", f"{H}/sgt/tributos/estadisticas/ip/{a}",
                f"{H}/SGT/Tributos/estadisticas/ip/{a}", f"{H}/Documentacion/Publico/Tributos/Estadisticas/IP/{a}"]
    nombres = [f"Analisis_estadistico_IP_{a}.pdf", f"Libro-IP-{a}-web.pdf", f"libro-ip-{a}-web.pdf",
               f"Libro-IP-{a}-Web.pdf", f"Libro_IP_{a}.pdf"]
    return [f"{c}/{n}" for c in carpetas for n in nombres]


def bajar(urls, destino):
    if destino.exists() and destino.stat().st_size > 10_000:
        return "ya estaba"
    for u in urls:
        try:
            with urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=60) as r:
                datos = r.read()
            if datos[:4] == b"%PDF":
                destino.write_bytes(datos)
                return f"OK  ({len(datos) // 1024} KB)  {u}"
        except (urllib.error.URLError, TimeoutError, ConnectionError):
            pass
        time.sleep(0.5)
    return "NO ENCONTRADO (bájalo a mano si existe)"


def main():
    tareas = []
    for a in range(2011, 2026):
        tareas.append((candidatos_recaudacion(a), RAIZ / "recaudacion" / f"RecaudacionDefinitiva{a}.pdf"))
    for a in range(2011, 2025):
        tareas.append((candidatos_libro_ip(a), RAIZ / "libros_ip" / f"Libro_IP_{a}.pdf"))
    fallos = []
    for urls, destino in tareas:
        destino.parent.mkdir(parents=True, exist_ok=True)
        res = bajar(urls, destino)
        print(f"{destino.parent.name}/{destino.name:<32} {res}")
        if res.startswith("NO"):
            fallos.append(destino.name)
    zp = RAIZ.with_suffix(".zip")
    with zipfile.ZipFile(zp, "w", zipfile.ZIP_DEFLATED) as z:
        for f in sorted(RAIZ.rglob("*.pdf")):
            z.write(f, f.relative_to(RAIZ.parent))
    print(f"\nListo: {zp}  (envíame este zip)")
    if fallos:
        print("No encontrados (normal en los años más recientes, aún sin publicar):", ", ".join(fallos))


if __name__ == "__main__":
    main()
