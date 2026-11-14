"""Tests del motor ISD (sucesiones) con normativa estatal supletoria y regímenes sintéticos."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from motor import isd  # noqa: E402
from motor.isd import Heredero  # noqa: E402


def test_tarifa_estatal_autoconsistente():
    isd.tarifa_isd_estatal().validar()


def test_reduccion_grupo_I_por_edad():
    assert isd.reduccion_parentesco_estatal(Heredero(1e5, "I", edad=15)) == pytest.approx(15956.87 + 6 * 3990.72)
    assert isd.reduccion_parentesco_estatal(Heredero(1e5, "I", edad=5)) == pytest.approx(47858.59)  # tope


@pytest.mark.parametrize("pp,grupo,k", [
    (0, "II", 1.0), (402678.11, "II", 1.0), (402678.12, "II", 1.05), (3e6, "II", 1.10), (5e6, "II", 1.20),
    (0, "III", 1.5882), (5e6, "III", 1.9059), (1e6, "IV", 2.1),
])
def test_coeficientes(pp, grupo, k):
    assert isd.coeficiente(Heredero(1e5, grupo, patrimonio_preexistente=pp)) == pytest.approx(k)


def _liq(bi, grupo="II", anio=2020, **kw):
    return isd.liquidar(Heredero(bi, grupo, **kw), "XXX", anio, permitir_supletorio=True)


def test_caso_manual_hijo_200k():
    # BL = 200.000 - 15.956,87 = 184.043,13 ; cuota = 23.063,25 + (184.043,13 - 159.634,83) * 21,25 %
    bl = 200000 - 15956.87
    esperado = 23063.25 + (bl - 159634.83) * 0.2125
    l = _liq(200_000)
    assert l.base_liquidable == pytest.approx(bl)
    assert l.a_ingresar == pytest.approx(esperado, abs=0.01)


def test_caso_manual_sobrino_100k():
    bl = 100000 - 7993.46
    esperado = (9166.06 + (bl - 79880.52) * 0.1615) * 1.5882
    assert _liq(100_000, "III").a_ingresar == pytest.approx(esperado, abs=0.01)


def test_por_debajo_reduccion():
    assert _liq(10_000).a_ingresar == 0.0


def test_bonificacion_tramos_equivale_a_uniforme():
    # Si todos los tramos tienen el mismo porcentaje, debe coincidir con la bonificación uniforme.
    reg = {"bonificacion": {"II": {"tipo": "tramos_base_liquidable", "tramos": [[0, 0.5], [100000, 0.5], [500000, 0.5]]}}}
    h = Heredero(800_000, "II")
    tar = isd.tarifa_isd_estatal()
    bl = 800_000 - 15956.87
    ct = tar.cuota(bl)
    b = isd._bonificacion(reg["bonificacion"]["II"], h, 800_000, bl, ct, tar, 1.0)
    assert b == pytest.approx(0.5 * ct, rel=1e-12)


def test_reduccion_complemento_hasta():
    reg = {"reducciones_propias": [{"grupos": ["I", "II"], "tipo": "complemento_hasta", "importe": 1_000_000}]}
    h = Heredero(900_000, "II")
    assert isd._reducciones_propias(reg, h, 900_000) == pytest.approx(1_000_000 - 15956.87)


def test_reduccion_vivienda_estatal():
    h = Heredero(800_000, "II", valor_vivienda=200_000)
    l = isd.liquidar(h, "XXX", 2020, permitir_supletorio=True)
    assert l.reducciones_propias == pytest.approx(122606.47)  # 95 % de 200 k = 190 k > tope


def test_donacion_sin_reduccion_parentesco():
    l = isd.liquidar(Heredero(100_000, "II"), "XXX", 2020, permitir_supletorio=True, modalidad="donacion")
    assert l.reduccion_parentesco == 0.0
    assert l.base_liquidable == pytest.approx(100_000)


def test_bonificacion_tipo_minimo_base_y_secuencia():
    # Baleares 2011-2015: grupo I 99 % y después la cuota no puede superar el 1 % de la BI
    h = Heredero(800_000, "I", edad=15)
    ded = {"tipo": "tipo_minimo_base", "pct": 0.01, "base": "base_imponible"}
    assert isd._bonificacion(ded, h, 800_000, 600_000, 150_000, None, 1.0) == pytest.approx(142_000)
    assert isd._bonificacion(ded, h, 800_000, 600_000, 5_000, None, 1.0) == 0.0  # 1 % BI > cuota: deducción cero
    sec = {"tipo": "secuencia", "pasos": [{"tipo": "porcentaje", "pct": 0.99}, ded]}
    assert isd._bonificacion(sec, h, 800_000, 600_000, 150_000, None, 1.0) == pytest.approx(150_000 - 1_500)
