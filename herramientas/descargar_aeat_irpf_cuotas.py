#!/usr/bin/env python3
"""Descarga de la AEAT las tablas del IRPF por tramos con BASE LIQUIDABLE y CUOTA ÍNTEGRA, por comunidad.

Uso (desde la raíz del proyecto; solo biblioteca estándar):

    python herramientas/descargar_aeat_irpf_cuotas.py                 todo: 2011-2024, 15 comunidades y total
    python herramientas/descargar_aeat_irpf_cuotas.py --anio 2024     solo un ejercicio (unos 3 minutos)
    python herramientas/descargar_aeat_irpf_cuotas.py --anio 2024 --ccaa MAD

Qué baja: de la Estadística de los declarantes del IRPF (AEAT), para cada ejercicio y comunidad, las tablas por
tramos de rendimiento de estas partidas:

    bl_general       Base liquidable general
    bl_ahorro        Base liquidable del ahorro
    ci_general_est   Cuota íntegra general (parte estatal)
    ci_general_aut   Cuota íntegra general (parte autonómica)
    ci_ahorro_est    Cuota íntegra del ahorro (parte estatal)
    ci_ahorro_aut    Cuota íntegra del ahorro (parte autonómica)
    ci_estatal       Cuota íntegra estatal (total)
    ci_autonomica    Cuota íntegra autonómica (total)
    cuota_resultante Cuota resultante de la autoliquidación

Las guarda en fuentes/estadisticas/irpf_ccaa/irpf_ccaa/<año>/<CCAA>/<tabla>_0.html, junto a las que ya bajó
`descargar_aeat_irpf.py`. Después:

    python -m motor.extraer_estadisticas     # las incorpora a datos/irpf_ccaa_tramos.csv
    python -m motor.ahorro_agregado          # calibra el agregado del ahorro con la cuota observada

Se salta lo ya descargado, espera 1 s entre peticiones y, si se corta, continúa donde lo dejó al relanzarlo.
Todo son unas 2.000 peticiones: algo más de media hora. Las incidencias quedan en
fuentes/estadisticas/irpf_ccaa/registro_cuotas.txt.

Si la red tiene un certificado propio (error CERTIFICATE_VERIFY_FAILED): `pip install truststore` y relanzar; el
script lo usa si está instalado, para validar con el almacén de certificados del sistema.
"""
import argparse
import importlib.util
import pathlib
import re
import time
import urllib.error
import urllib.request

try:                                    # certificados del sistema (redes con inspección TLS)
    import truststore
    truststore.inject_into_ssl()
except ImportError:
    pass

AQUI = pathlib.Path(__file__).resolve().parent
RAIZ = AQUI.parent / "fuentes" / "estadisticas" / "irpf_ccaa" / "irpf_ccaa"

# Las direcciones de los mapas web por ejercicio y comunidad son las de descargar_aeat_irpf.py
_spec = importlib.util.spec_from_file_location("descargar_aeat_irpf", AQUI / "descargar_aeat_irpf.py")
_base = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_base)
BASE, MAPAS, UA, enlaces = _base.BASE, _base.MAPAS, _base.UA, _base.enlaces

N = r"^\d+\.?\s*"
TABLAS = {  # nombre -> patrón del título de la partida en el mapa web (el número de partida cambia cada año)
    "bl_general": N + r"Base liquidable general$",
    "bl_ahorro": N + r"Base liquidable del ahorro$",
    "ci_general_est": N + r"Cuota [ií]ntegra general \(parte estatal\)$",
    "ci_general_aut": N + r"Cuota [ií]ntegra general \(parte auton[oó]mica\)$",
    "ci_ahorro_est": N + r"Cuota [ií]ntegra del ahorro \(parte estatal\)$",
    "ci_ahorro_aut": N + r"Cuota [ií]ntegra del ahorro \(parte auton[oó]mica\)$",
    "ci_estatal": N + r"Cuota [ií]ntegra (total \(parte estatal\)|estatal)$",
    "ci_autonomica": N + r"Cuota [ií]ntegra (total \(parte auton[oó]mica\)|auton[oó]mica)$",
    "cuota_resultante": N + r"Cuota resultante de la autoliquidaci[oó]n$",
}
log = []


def get(url, intentos=3):
    for k in range(intentos):
        try:
            time.sleep(1.0)
            with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=40) as r:
                return r.read().decode("utf-8", errors="replace")
        except (urllib.error.URLError, TimeoutError, OSError) as e:
            err = e
            time.sleep(3 * (k + 1))
    log.append(f"ERROR {url}: {err}")
    print("   error:", err)
    return None


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--anio", type=int, nargs="*", help="ejercicios (por defecto, todos)")
    p.add_argument("--ccaa", nargs="*", help="comunidades (por defecto, todas las del mapa)")
    a = p.parse_args(argv)
    nuevas = 0
    for anio, mapas in sorted(MAPAS.items()):
        if a.anio and anio not in a.anio:
            continue
        for cc, ruta in mapas.items():
            if a.ccaa and cc not in a.ccaa:
                continue
            d = RAIZ / str(anio) / cc
            d.mkdir(parents=True, exist_ok=True)
            faltan = [t for t in TABLAS if not (d / f"{t}_0.html").exists()]
            if not faltan:
                continue
            url_mapa = BASE + ruta
            mapa = get(url_mapa)
            if not mapa:
                continue
            ls = enlaces(mapa, url_mapa)
            for nombre in faltan:
                hits = [(t, u) for t, u in ls if re.search(TABLAS[nombre], t, re.I)]
                if not hits:
                    log.append(f"{anio} {cc}: sin tabla {nombre}")
                    continue
                h = get(hits[0][1])
                if h and "<table" in h.lower():
                    (d / f"{nombre}_0.html").write_text(h, encoding="utf-8")
                    nuevas += 1
                elif h:
                    log.append(f"{anio} {cc}: {nombre} sin tabla en la página")
            print(f"{anio} {cc}: {sum((d / f'{t}_0.html').exists() for t in TABLAS)} de {len(TABLAS)} tablas")
    (RAIZ.parent / "registro_cuotas.txt").write_text("\n".join(log), encoding="utf-8")
    print(f"\nTablas nuevas: {nuevas}. Incidencias: {len(log)} (fuentes/estadisticas/irpf_ccaa/registro_cuotas.txt)")
    print("Siguiente paso: python -m motor.extraer_estadisticas")


if __name__ == "__main__":
    main()
