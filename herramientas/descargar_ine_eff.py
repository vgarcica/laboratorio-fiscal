#!/usr/bin/env python3
"""Datos para la ponderación de Sucesiones: defunciones del INE y Encuesta Financiera de las Familias (BdE).

Uso:   python3 descargar_ine_eff.py        (en Windows: py descargar_ine_eff.py)
Solo biblioteca estándar. Crea sucesiones_datos/ junto al script, se salta lo ya descargado, espera 1 s entre
peticiones y al final crea sucesiones_datos.zip para enviármelo. Tarda unos 3-5 minutos.

1. INE, Movimiento Natural de la Población, "Defunción por años cumplidos y año de nacimiento", 2009-2024:
   abre la página de cada año, localiza sus tablas (por comunidad autónoma, por provincia, nacional y
   extranjeros) y baja cada una en CSV (o PC-Axis si el CSV no está). Guarda también la página de cada año.
2. Banco de España, Encuesta Financiera de las Familias: los documentos de resultados de 2014, 2022 y 2024
   (sus cuadros 1.B cubren la riqueza neta por edad de 2008 a 2024), más cualquier Excel de cuadros enlazado.
"""
import pathlib
import re
import html as H
import time
import urllib.error
import urllib.parse
import urllib.request
import zipfile

RAIZ = pathlib.Path(__file__).resolve().parent / "sucesiones_datos"
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
                    "Chrome/124.0 Safari/537.36", "Accept-Language": "es-ES,es;q=0.9"}
INE_ANIOS = {2024: 12799, 2023: 12090, 2022: 10083, 2021: 10084, 2020: 10085, 2019: 10086, 2018: 10087,
             2017: 10088, 2016: 10089, 2015: 10090, 2014: 10091, 2013: 10092, 2012: 10093, 2011: 10094,
             2010: 10095, 2009: 10096}
INE_PAGINA = "https://www.ine.es/dynt3/inebase/index.htm?padre=1684&capsel={}"
INE_FICHEROS = ["https://www.ine.es/jaxi/files/tpx/es/csv_bdsc/{}.csv", "https://www.ine.es/jaxi/files/tpx/es/csv_bd/{}.csv",
                "https://www.ine.es/jaxi/files/tpx/es/csv/{}.csv", "https://www.ine.es/jaxi/files/tpx/es/px/{}.px",
                "https://www.ine.es/jaxi/files/tpx/csv_bdsc/{}.csv", "https://www.ine.es/jaxi/files/tpx/px/{}.px"]
EFF = {  # nombre local -> URLs candidatas (PDF directo o página de la que colgar los PDF/Excel)
    "EFF2022_do2413.pdf": ["https://repositorio.bde.es/bitstream/123456789/36572/1/do2413.pdf",
                           "https://www.bde.es/f/webbe/SES/Secciones/Publicaciones/PublicacionesSeriadas/DocumentosOcasionales/24/Fich/do2413.pdf"],
    "EFF2014_articulo.pdf": ["https://www.bde.es/f/webbde/SES/Secciones/Publicaciones/InformesBoletinesRevistas/ArticulosAnaliticos/2017/T1/fich/beaa1701-art2.pdf",
                             "https://d500.epimg.net/descargables/2017/01/24/4bf9c00a46ef6f948276177bb8dd283a.pdf"],
}
EFF_PAGINAS = [
    "https://www.bde.es/wbe/es/publicaciones/analisis-economico-investigacion/documentos-ocasionales/encuesta-financiera-de-las-familias-eff-2024-metodos-resultados-y-cambios-desde-2022.html",
    "https://www.bde.es/wbe/es/inicio/noticias/encuesta-financiera-de-las-familias-eff-2024.html",
    "https://www.bde.es/wbe/es/publicaciones/analisis-economico-investigacion/documentos-ocasionales/encuesta-financiera-de-las-familias--eff--2022--metodos--resultados-y-cambios-desde-2020.html",
]
log = []


def get(url, binario=False):
    time.sleep(1.0)
    err = None
    for _ in range(2):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=120) as r:
                datos = r.read()
            return datos if binario else datos.decode("utf-8", errors="ignore")
        except (urllib.error.URLError, TimeoutError, ConnectionError) as e:
            err = e
            time.sleep(3)
    log.append(f"ERROR {url}: {err}")
    return None


def es_html(b):
    return b[:300].lstrip().lower().startswith((b"<!doctype", b"<html"))


def ine():
    d = RAIZ / "ine_defunciones"
    d.mkdir(parents=True, exist_ok=True)
    for anio, capsel in sorted(INE_ANIOS.items()):
        pag = get(INE_PAGINA.format(capsel))
        if not pag:
            continue
        (d / f"{anio}_pagina.html").write_text(pag, encoding="utf-8")
        tablas = {}
        for href, txt in re.findall(r'<a[^>]+href="([^"]*Tabla\.htm\?[^"]*tpx=\d+[^"]*)"[^>]*>(.*?)</a>', pag, re.S | re.I):
            tpx = re.search(r"tpx=(\d+)", href).group(1)
            txt = re.sub(r"\s+", " ", H.unescape(re.sub(r"<[^>]+>", "", txt))).strip()
            if txt and tpx not in tablas:
                tablas[tpx] = txt
        if not tablas:
            tablas = {t: "" for t in dict.fromkeys(re.findall(r"tpx=(\d+)", pag))}
        if not tablas:
            log.append(f"INE {anio}: sin tablas en la página")
        for tpx, txt in tablas.items():
            t = txt.lower()
            tipo = ("ccaa" if "comunidad" in t else "provincia" if "provincia" in t else
                    "extranjeros" if "extranjer" in t else "nacional")
            if list(d.glob(f"{anio}_{tipo}_{tpx}.*")):
                continue
            ok = False
            for patron in INE_FICHEROS:
                b = get(patron.format(tpx), binario=True)
                if b and len(b) > 5000 and not es_html(b):
                    (d / f"{anio}_{tipo}_{tpx}{pathlib.Path(patron).suffix}").write_bytes(b)
                    ok = True
                    break
            if not ok:
                log.append(f"INE {anio} tabla {tpx} ({txt[:60]}): no se pudo bajar el fichero")
                exp = get(f"https://www.ine.es/jaxi/dlgExport.htm?tpx={tpx}&L=0")
                if exp:
                    (d / f"{anio}_{tipo}_{tpx}_exportar.html").write_text(exp, encoding="utf-8")
            print(f"INE {anio} {tipo:<11} tpx={tpx}: {'OK' if ok else 'FALLO'}")


def eff():
    d = RAIZ / "eff"
    d.mkdir(parents=True, exist_ok=True)
    for nombre, urls in EFF.items():
        if (d / nombre).exists():
            continue
        for u in urls:
            b = get(u, binario=True)
            if b and b[:4] == b"%PDF":
                (d / nombre).write_bytes(b)
                break
        print(f"EFF {nombre}: {'OK' if (d / nombre).exists() else 'FALLO'}")
    for k, pag_url in enumerate(EFF_PAGINAS):
        pag = get(pag_url)
        if not pag:
            continue
        (d / f"pagina_{k}.html").write_text(pag, encoding="utf-8")
        for href in dict.fromkeys(re.findall(r'href="([^"]+\.(?:pdf|xlsx?|zip|csv))"', pag, re.I)):
            u = urllib.parse.urljoin(pag_url, H.unescape(href))
            nombre = re.sub(r"[^A-Za-z0-9_.-]+", "_", urllib.parse.unquote(u.split("/")[-1]))[-80:]
            if (d / nombre).exists() or not re.search(r"eff|do26|do24|encuesta|financiera|cuadro", u, re.I):
                continue
            b = get(u, binario=True)
            if b and not es_html(b):
                (d / nombre).write_bytes(b)
                print(f"EFF {nombre}: OK")


def main():
    RAIZ.mkdir(exist_ok=True)
    ine()
    eff()
    (RAIZ / "registro.txt").write_text("\n".join(log), encoding="utf-8")
    zp = RAIZ.with_suffix(".zip")
    with zipfile.ZipFile(zp, "w", zipfile.ZIP_DEFLATED) as z:
        for f in sorted(RAIZ.rglob("*")):
            if f.is_file():
                z.write(f, f.relative_to(RAIZ.parent))
    print(f"\nListo: {zp}  (envíamelo). Incidencias: {len(log)} (ver sucesiones_datos/registro.txt)")


if __name__ == "__main__":
    main()
