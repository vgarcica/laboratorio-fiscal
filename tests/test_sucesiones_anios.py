"""Sensibilidad de Sucesiones al año de la plantilla (motor.sucesiones_anios) y cuadros de las memorias de 2013-2016."""
import csv
from collections import defaultdict
from pathlib import Path

import pytest

from motor import sucesiones_anios as SA, sucesiones_plantilla as SP

DATOS = Path(__file__).resolve().parent.parent / "datos"


def _leer(nombre):
    return list(csv.DictReader(open(DATOS / nombre, encoding="utf-8")))


def test_memorias_cuadran_con_los_totales_impresos():
    n, bi, qi, qf = (defaultdict(float) for _ in range(4))
    for r in _leer("isd_cat_memorias_tramos_grupo.csv"):
        a = int(r["anio"])
        n[a] += int(r["autoliquidaciones"]); bi[a] += float(r["base_imponible_eur"])
        qi[a] += float(r["cuota_integra_eur"]); qf[a] += float(r["cuota_final_eur"])
    assert dict(n) == {2013: 91_793, 2014: 94_095, 2015: 101_465, 2016: 98_972}
    esperado = {2013: (10_350_626_929, 530_597_147), 2014: (9_834_958_917, 586_012_595),
                2015: (10_933_771_362, 638_910_531), 2016: (10_918_449_981, 711_645_178)}
    for a, (b, q) in esperado.items():
        assert bi[a] == pytest.approx(b, abs=30) and qi[a] == pytest.approx(q, abs=30)
        assert qf[a] / 1e6 == pytest.approx(SP.CAT_OBS[a][1], abs=0.06)


def test_el_modelo_central_sigue_siendo_2023():
    M = SP.Modelo()
    assert M.ref == 2023 and M.celdas == SP.plantilla(2023)


@pytest.mark.parametrize("anio", [2014, 2015, 2016])
def test_plantillas_de_las_memorias(anio):
    """Reproducen la base de su año y predicen la cuota de 2023 (fuera de muestra) con menos de un 10 % de error."""
    M = SP.Modelo(anio_plantilla=anio)
    assert M.base("CAT", anio) == pytest.approx(SP.CAT_OBS[anio][0], rel=1e-3)
    assert M.liquidar("CAT", 2023) == pytest.approx(SP.CAT_OBS[2023][1], rel=0.10)


def test_la_plantilla_de_2013_no_sirve():
    v = [r for r in _leer("isd_v2_anios_validacion.csv") if r["plantilla"] == "2013" and r["dentro_de_muestra"] == "no"]
    assert len(v) == 4 and min(float(r["cuota_error"]) for r in v) > 0.45
    assert 2013 not in SA.VALIDOS


def test_banda_por_anio_de_plantilla():
    e = {r["indicador"]: r for r in _leer("isd_v2_anios_estimaciones.csv")}
    for ind, central, lo, hi in (("coste de los beneficios autonómicos, 15 comunidades", 8951, 8159, 9137),
                                 ("coste, Madrid", 2785, 2512, 2797), ("coste, Cataluña", 1741, 1533, 1753),
                                 ("mínimo estatal del 100 % desde 1 M€, 15 comunidades", 3011, 2934, 3279)):
        r = e[ind]
        assert float(r["plantilla 2023"]) == pytest.approx(central, abs=1)
        assert float(r["banda mínimo"]) == pytest.approx(lo, abs=1) and float(r["banda máximo"]) == pytest.approx(hi, abs=1)


def test_umbrales_dentro_del_tramo_abierto():
    """1 M€ de 2023 cae en el tramo abierto de las memorias (más de 800.000 €), que es lo que permite la Pareto."""
    f = SA.ipc()
    assert f[2023] == 1 and all(800_000 < 1_000_000 / f[a] < 840_000 for a in (2013, 2014, 2015, 2016))
