"""Regresión: los parámetros cargados deben reproducir los ejemplos REAF salvo discrepancias documentadas."""
import csv
import sys
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))
from motor import ip  # noqa: E402

# REAF 2024 se publicó en marzo de 2024; no recoge normas de diciembre de 2024 que rigen para el devengo 2024:
#  - Andalucía: DT 5ª Ley 5/2021 / Ley 7/2024 -> tarifa estatal (REAF usa la escala andaluza). Misma carga total.
#  - Cantabria: Ley 3/2024 (efectos 30-12-2024) -> bonificación variable por encima de 3,7 M.
EXCEPCIONES = {(2024, "AND", 15e6), (2024, "AND", 40e6), (2024, "CNT", 4e6), (2024, "CNT", 15e6)}
# REAF 2022 (marzo) es anterior al DL andaluz de septiembre de 2022 (bonificación 100 %): se compara la cuota íntegra.
ANTES_DE_BONIFICAR = {(2022, "AND")}


def _casos():
    with open(RAIZ / "validacion" / "reaf_ip.csv", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            if r["opcion"] == "2":
                continue
            anio = int(r["anio"])
            anio_norma = 2025 if anio == 2026 else anio  # REAF 2026 = normativa vigente desde 2025 sin cambios
            yield anio, anio_norma, r


@pytest.mark.parametrize("anio,anio_norma,r", list(_casos()))
def test_reaf(anio, anio_norma, r):
    b = float(r["base_imponible"])
    try:
        ip.regimen(r["ccaa"], anio_norma)
    except KeyError:
        pytest.skip("sin parámetros")
    l = ip.liquidar(ip.Contribuyente(b), r["ccaa"], anio_norma)
    if (anio, r["ccaa"]) in ANTES_DE_BONIFICAR:
        assert l.ip_cuota_integra == pytest.approx(float(r["ip"]), abs=0.05)
        return
    if (anio, r["ccaa"], b) in EXCEPCIONES:
        # La carga total sí debe coincidir en Andalucía (solo cambia el reparto CCAA/Estado)
        if r["ccaa"] == "AND":
            assert l.total == pytest.approx(float(r["ip"]) + float(r["itsgf"] or 0), abs=0.05)
        return
    assert l.ip_a_ingresar == pytest.approx(float(r["ip"]), abs=0.05)
    if r["itsgf"] != "":
        assert l.itsgf_a_ingresar == pytest.approx(float(r["itsgf"]), abs=0.05)


def test_todas_las_tarifas_cargadas_validan():
    for c in ip.CCAA_REGIMEN_COMUN:
        for y in range(2011, 2026):
            try:
                ip.regimen(c, y).tarifa.validar()
            except KeyError:
                pass
