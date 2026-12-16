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


@pytest.mark.parametrize("ruta", sorted(glob.glob(str(RAIZ / "datos" / "articulo_b_*.csv"))))
def test_articulo_b_sin_celdas_pequenas(ruta):
    """Todos los CSV publicados del Artículo B cumplen la regla IEF (N >= 20, sin enteros < 50 en etiqueta_n*)."""
    with open(ruta, encoding="utf-8") as fh:
        filas = list(csv.DictReader(fh))
    assert filas, Path(ruta).name
    cols_et = [c for c in filas[0] if c.startswith("etiqueta_n")]
    for f in filas:
        for c in COLUMNAS_N & set(f):
            if f[c] not in ("", None):
                assert float(f[c]) >= N_MIN_PUBLICAR, (Path(ruta).name, c, "celda con menos de 20")
        for c in cols_et:
            v = f[c]
            if v.isdigit():
                assert int(v) >= 50, (Path(ruta).name, c, v)
            else:
                assert v in ("20-49", "<20", "suprimido"), (Path(ruta).name, c, v)
                if v in ("<20", "suprimido"):
                    assert f.get("valor", "") == "", (Path(ruta).name, f)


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


FASE13_CSVS = [
    "ief_renta_riqueza_matriz.csv",
    "ief_renta_riqueza_resumen.csv",
    "ief_pat_no_declarantes.csv",
    "ief_pat_no_declarantes_meta.csv",
    "ief_irpf_tramos_ip.csv",
    "ief_sucesiones_quien_paga.csv",
    "ief_sucesiones_resumen.csv",
    "ief_sucesiones_ccaa.csv",
]


@pytest.mark.parametrize("nombre", FASE13_CSVS)
def test_fase13_csvs_cumplen_regla_ief_20(nombre):
    """Todos los CSV publicados de las Fases 1.2 y 1.3 cumplen el protocolo IEF: ninguna celda < 20 y nunca enteros < 50."""
    ruta = RAIZ / "datos" / nombre
    assert ruta.exists(), nombre
    with ruta.open(encoding="utf-8") as fh:
        filas = list(csv.DictReader(fh))
    assert filas, nombre
    cols_et = [c for c in filas[0] if c.startswith("etiqueta_n")]
    assert cols_et, (nombre, "sin columna etiqueta_n")
    for f in filas:
        for c in cols_et:
            v = f[c]
            if v.isdigit():
                assert int(v) >= 50, (nombre, c, v)
            else:
                assert v in ("20-49", "suprimido"), (nombre, c, v)
                if v == "suprimido":
                    assert f.get("pct_g12", "") == "" and f.get("pct_colaterales", "") == "", (nombre, f)


def test_fase12_sucesiones_matriz_conserva_probabilidades_y_datos_json():
    """Fase 1.2: los 8 tramos de herencia suman exactamente 1, la cuota del 1 % más rico crece con la herencia y
    laboratorio/datos.json incorpora suc_qp sin identificadores."""
    import json
    from collections import defaultdict
    ruta = RAIZ / "datos" / "ief_sucesiones_quien_paga.csv"
    sumas = defaultdict(float)
    top1 = defaultdict(float)
    with ruta.open(encoding="utf-8") as fh:
        for f in csv.DictReader(fh):
            tid = int(f["tramo_id"])
            p = float(f["prob_masa"])
            sumas[tid] += p
            if float(f["w_hasta"]) <= 0.01 + 1e-9:
                top1[tid] += p
            assert f["etiqueta_n"].isdigit() and int(f["etiqueta_n"]) >= 50
    assert sorted(sumas) == list(range(8))
    for tid, s in sumas.items():
        assert s == pytest.approx(1.0, abs=1e-4), (tid, s)
    t1_vals = [top1[i] for i in range(8)]
    assert t1_vals == sorted(t1_vals) and t1_vals[0] < 0.02 and t1_vals[-1] > 0.65
    d = json.loads((RAIZ / "laboratorio" / "datos.json").read_text(encoding="utf-8"))
    sq = d["ief"]["suc_qp"]
    assert len(sq["matriz"]) == 8 and sq["resumen"]["pares"] >= 50_000
    assert 0.25 < sq["resumen"]["partes"]["0.01"] < 0.40 and 0.40 < sq["resumen"]["rho"] < 0.60


def test_fase13_matriz_conserva_probabilidades_y_datos_json_limpio():
    """Cada tramo de renta suma exactamente 1 en la matriz IEF, y laboratorio/datos.json no filtra identificadores."""
    import json
    from collections import defaultdict
    ruta = RAIZ / "datos" / "ief_renta_riqueza_matriz.csv"
    sumas = defaultdict(float)
    conteos = defaultdict(int)
    with ruta.open(encoding="utf-8") as fh:
        for f in csv.DictReader(fh):
            k = (f["base"], f["tramo_id"])
            sumas[k] += float(f["prob_masa"])
            conteos[k] += 1
    assert len(sumas) == 17  # 9 tramos base general + 8 tramos ahorro
    for k, s in sumas.items():
        assert s == pytest.approx(1.0, abs=1e-4), (k, s)
        assert conteos[k] >= 5, (k, conteos[k])
    raw = (RAIZ / "laboratorio" / "datos.json").read_text(encoding="utf-8")
    assert "IDENPER" not in raw and "IDENHOG" not in raw and "RC_ANONIMA" not in raw
    d = json.loads(raw)
    assert len(d["pat_nd_ief"]) == 15 and all(len(v) == 14 for v in d["pat_nd_ief"].values())
    assert set(d["ief"]["irpf_ip"]["zucman"]) == {"10000000", "30000000", "50000000", "100000000"}
