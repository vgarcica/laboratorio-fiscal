#!/usr/bin/env python3
"""Fase 1: explora la Estadística de declarantes del IRPF de la AEAT (2012-2024) y guarda las páginas que
enlazan los cuadros por comunidad autónoma, para preparar después la descarga exacta (fase 2).

Uso:   python3 explorar_aeat_irpf.py            (en Windows: py explorar_aeat_irpf.py)
       python3 explorar_aeat_irpf.py URL         (URL opcional: la página de la AEAT que lista los ejercicios
                                                  del IRPF, si la detección automática no encuentra los años)
Solo biblioteca estándar. Espera 1 s entre peticiones. Crea irpf_explorar/ y al final irpf_explorar.zip.

Qué hace, para cada ejercicio que encuentra:
  1. Guarda la página principal del ejercicio y su "Mapa web" (índice de todas las tablas).
  2. Guarda "ESTADÍSTICA POR PARTIDAS" y cada página enlazada desde ella (ahí está la elección de CCAA).
No baja todavía las tablas: con lo que guarde veo cómo están organizadas y te hago el script definitivo.
"""
import pathlib
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import zipfile

BASE = "https://sede.agenciatributaria.gob.es/AEAT/Contenidos_Comunes/La_Agencia_Tributaria/Estadisticas/Publicaciones/sites/irpf/"
SEMILLAS = {2024: BASE + "2024/home19acd02d1ee3ac6f6c24324458cdc83bd1f7fb72.html"}  # sacada de tu página guardada
PORTADAS = [  # páginas candidatas que listan los ejercicios; se prueban en orden
    "https://sede.agenciatributaria.gob.es/Sede/estadisticas/estadisticas-impuesto/estadistica-declarantes-irpf.html",
    "https://sede.agenciatributaria.gob.es/Sede/estadisticas/estadisticas-impuesto/irpf.html",
    "https://sede.agenciatributaria.gob.es/Sede/estadisticas.html",
]
RAIZ = pathlib.Path(__file__).resolve().parent / "irpf_explorar"
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
                    "Chrome/124.0 Safari/537.36", "Accept-Language": "es-ES,es;q=0.9"}
CCAA = ["Andaluc", "Arag", "Asturias", "Balears", "Canarias", "Cantabria", "Mancha", "Castilla y Le", "Catalu",
        "Extremadura", "Galicia", "Madrid", "Murcia", "Rioja", "Valencia"]
log = []


def get(url):
    time.sleep(1.0)
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=60) as r:
            return r.read().decode("utf-8", errors="ignore")
    except (urllib.error.URLError, TimeoutError, ConnectionError) as e:
        log.append(f"ERROR {url}: {e}")
        return None


def enlaces(html, base):
    out = []
    for href, txt in re.findall(r'<a[^>]+href="([^"#]+)"[^>]*>(.*?)</a>', html, re.S | re.I):
        txt = re.sub(r"<[^>]+>", "", txt)
        txt = re.sub(r"\s+", " ", txt).strip()
        title = ""
        out.append((urllib.parse.urljoin(base, href), txt))
    for href in re.findall(r'<a[^>]+href="([^"#]+)"[^>]*title="Mapa web"', html, re.I):
        out.append((urllib.parse.urljoin(base, href), "Mapa web"))
    return out


def guardar(anio, nombre, html):
    d = RAIZ / str(anio)
    d.mkdir(parents=True, exist_ok=True)
    (d / nombre).write_text(html, encoding="utf-8")


def homes_desde_portada(url):
    html = get(url)
    if not html:
        return {}
    (RAIZ / "portada.html").write_text(html, encoding="utf-8")
    homes = {}
    for u, _ in enlaces(html, url):
        m = re.search(r"/sites/irpf/(\d{4})/home[^/]*\.html", u)
        if m:
            homes.setdefault(int(m.group(1)), u)
    return homes


def main():
    RAIZ.mkdir(exist_ok=True)
    homes = dict(SEMILLAS)
    for p in ([sys.argv[1]] if len(sys.argv) > 1 else []) + PORTADAS:
        encontrados = homes_desde_portada(p)
        log.append(f"portada {p}: {len(encontrados)} ejercicios")
        homes.update({a: u for a, u in encontrados.items() if a not in homes})
        if len(homes) > 5:
            break
    print("Ejercicios encontrados:", sorted(homes))
    for anio, home in sorted(homes.items()):
        if anio < 2011:
            continue
        html = get(home)
        if not html:
            continue
        guardar(anio, "00_home.html", html)
        ls = enlaces(html, home)
        mapa = next((u for u, t in ls if t == "Mapa web" or "/mapa" in u), None)
        if mapa and (h := get(mapa)):
            guardar(anio, "01_mapa.html", h)
        partidas = next((u for u, t in ls if "ESTAD" in t.upper() and "PARTIDAS" in t.upper()), None)
        if not partidas:
            log.append(f"{anio}: sin enlace ESTADÍSTICA POR PARTIDAS")
            continue
        hp = get(partidas)
        if not hp:
            continue
        guardar(anio, "02_partidas.html", hp)
        n = 0
        for u, t in enlaces(hp, partidas):
            if f"/irpf/{anio}/" in u and u != partidas and (any(c.lower() in t.lower() for c in CCAA)
                                                          or "tramos" in t.lower() or t.strip() == "Total"):
                h = get(u)
                if h:
                    n += 1
                    guardar(anio, f"03_{n:02d}_{re.sub(r'[^A-Za-z0-9]+', '_', t)[:40]}.html", h)
        print(f"{anio}: home, mapa {'sí' if mapa else 'no'}, partidas y {n} páginas enlazadas")
    (RAIZ / "registro.txt").write_text("\n".join(log), encoding="utf-8")
    zp = RAIZ.with_suffix(".zip")
    with zipfile.ZipFile(zp, "w", zipfile.ZIP_DEFLATED) as z:
        for f in sorted(RAIZ.rglob("*")):
            if f.is_file():
                z.write(f, f.relative_to(RAIZ.parent))
    print(f"\nListo: {zp}  (envíamelo). Incidencias en irpf_explorar/registro.txt")
    if len(homes) <= 1:
        print("Solo se encontró 2024. Pásame la URL de la página de la AEAT donde eliges el ejercicio del IRPF y "
              "vuelve a ejecutar:  python3 explorar_aeat_irpf.py URL")


if __name__ == "__main__":
    main()
