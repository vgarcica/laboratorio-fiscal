"""Regresión ISD: casos REAF (herencia 800 k con 200 k de vivienda a hijo de 30; donación 800 k en metálico)."""
import csv, sys
from pathlib import Path
import pytest
RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))
from motor import isd  # noqa: E402

def _casos():
    vistos = set()
    for nombre in ("reaf_isd.csv", "reaf_isd_detalle.csv"):
        for r in csv.DictReader(open(RAIZ / "validacion" / nombre, encoding="utf-8")):
            k = (int(r["anio"]), r["ccaa"], r["modalidad"])
            if k not in vistos:
                vistos.add(k); yield k + (float(r["cuota_liquida"]),)

# Normas posteriores a la publicación del REAF (febrero-marzo) con efectos en ese ejercicio
EXCEPCIONES = {(2019, "AND", "donacion"): "DL 1/2019 (vigor 11-4-2019): bonificación 99 % inter vivos I-II",
               (2018, "ARA", "herencia"): "Ley 10/2018 (vigor 1-11-2018): reducción propia hasta 500.000",
               (2021, "CYL", "herencia"): "Ley 3/2021 (vigor 9-5-2021): bonificación 99 % mortis causa I-II",
               (2021, "CYL", "donacion"): "Ley 3/2021 (vigor 9-5-2021): bonificación 99 % inter vivos I-II"}

@pytest.mark.parametrize("anio,ccaa,mod,esperado", list(_casos()))
def test_reaf_isd(anio, ccaa, mod, esperado):
    if (anio, ccaa, mod) in EXCEPCIONES:
        pytest.skip(EXCEPCIONES[(anio, ccaa, mod)])
    if not (RAIZ / "params" / "ccaa_isd" / f"{ccaa}.json").exists():
        pytest.skip("sin parámetros ISD")
    h = isd.Heredero(800_000, "II", 30, 0.0, 200_000 if mod == "herencia" else 0.0)
    l = isd.liquidar(h, ccaa, anio, modalidad="sucesion" if mod == "herencia" else "donacion")
    assert l.a_ingresar == pytest.approx(esperado, abs=0.05)
