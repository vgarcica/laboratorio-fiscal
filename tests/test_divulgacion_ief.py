"""Regla de publicación del protocolo del IEF sobre lo que va a git (y de ahí a Zenodo).

No lee microdatos: solo los CSV agregados de datos/ y datos sintéticos.
"""
import csv
import glob
import sys
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))

from herramientas.ief.divulgacion import (  # noqa: E402
    N_MIN_PUBLICAR,
    etiqueta_n,
    validacion_publicable,
)

# Columnas que son número de observaciones o de personas (no de comunidades ni de permutaciones).
COLUMNAS_N = {"n_bin", "n_obs", "N_obs", "N", "G_indiv"}


@pytest.mark.parametrize("ruta", sorted(glob.glob(str(RAIZ / "datos" / "articulo_a_*.csv"))))
def test_articulo_a_sin_celdas_pequenas(ruta):
    with open(ruta, encoding="utf-8") as fh:
        filas = list(csv.DictReader(fh))
    for f in filas:
        for c in COLUMNAS_N & set(f):
            if f[c] not in ("", None):
                assert float(f[c]) >= N_MIN_PUBLICAR, (Path(ruta).name, c, "celda con menos de 20")


def test_validacion_publica_sin_tamanos_pequenos():
    ruta = RAIZ / "datos" / "ief_validacion_ip_individual_publico.csv"
    with ruta.open(encoding="utf-8") as fh:
        filas = list(csv.DictReader(fh))
    for f in filas:
        for c in ("n_muestra", "n_conj_irpf", "n_sin_lim_cas"):
            v = f[c]
            if v.isdigit():
                assert int(v) >= 50, (f["nivel"], f["clave"], c)
            else:
                assert v in ("<20", "20-49", "suprimido"), v


def test_csv_interno_fuera_de_git():
    assert "datos/ief_validacion_ip_individual.csv" in (RAIZ / ".gitignore").read_text(encoding="utf-8")


def test_etiquetas():
    assert etiqueta_n(0) == "<20" and etiqueta_n(19) == "<20"
    assert etiqueta_n(20) == "20-49" and etiqueta_n(49) == "20-49"
    assert etiqueta_n(50) == 50


def test_subcelda_pequena_no_se_deduce_por_diferencia():
    fila = {"nivel": "ccaa_2023", "clave": "XXX", "n_muestra": "600", "n_conj_irpf": "4",
            "n_sin_lim_cas": "117", "pct_ok_tl_indiv": "98.3"}
    (r,) = validacion_publicable([fila])
    assert r["n_conj_irpf"] == "<20"
    # La menor de las otras dos se suprime también: así n_conj no sale de n_muestra - n_sin - n_indiv.
    assert r["n_sin_lim_cas"] == "suprimido"
    assert r["pct_ok_tl_indiv"] == "98.3"  # n_indiv (479) es grande


def test_resultado_de_subcelda_pequena_se_suprime():
    fila = {"nivel": "x", "clave": "y", "n_muestra": "100", "n_conj_irpf": "50",
            "n_sin_lim_cas": "40", "pct_ok_tl_indiv": "90.0"}  # n_indiv = 10
    (r,) = validacion_publicable([fila])
    assert r["pct_ok_tl_indiv"] == ""
    assert r["n_sin_lim_cas"] == "suprimido"  # complementaria
