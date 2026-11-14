"""Tests del motor IP/ITSGF contra casos con solución cerrada o calculada a mano."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from motor import ip  # noqa: E402
from motor.ip import Contribuyente, Tarifa, ErrorTarifa  # noqa: E402


# ---------------------------------------------------------------- tarifas estatales
@pytest.mark.parametrize("anio", [2011, 2015, 2020, 2021, 2025])
def test_tarifa_estatal_autoconsistente(anio):
    ip.tarifa_ip_estatal(anio).validar()


def test_tarifa_itsgf_autoconsistente():
    ip.tarifa_itsgf().validar()


def test_tope_estatal_cambia_en_2021():
    assert ip.tarifa_ip_estatal(2020).marginal(2e7) == pytest.approx(0.025)
    assert ip.tarifa_ip_estatal(2021).marginal(2e7) == pytest.approx(0.035)


def test_itsgf_caso_publicado_gap():
    # Ejemplo GA-P (enero 2023): BL 9.000.000 -> 0 + 39.915,97 + 76.692,04 = 116.608,01
    assert ip.tarifa_itsgf().cuota(9_000_000) == pytest.approx(116_608.01, abs=0.01)


def test_itsgf_cero_hasta_3M():
    assert ip.tarifa_itsgf().cuota(3_000_000) == 0.0
    assert ip.tarifa_itsgf().cuota(2_999_999) == 0.0


def test_validacion_detecta_errata():
    filas = [[0, 0, 0.002], [167129.45, 334.26, 0.003], [334252.88, 900.00, 0.005]]  # 900 != 835,63
    with pytest.raises(ErrorTarifa):
        Tarifa.desde_filas(filas, "errata")


def test_continuidad_y_monotonia():
    t = ip.tarifa_ip_estatal(2025)
    for f in t.filas[1:]:
        u = f[0]
        assert t.cuota(u - 1e-6) == pytest.approx(t.cuota(u), abs=0.01)  # cuota publicada redondeada a céntimos
    xs = [i * 37_000.0 for i in range(1, 2000)]
    cs = [t.cuota(x) for x in xs]
    assert all(b >= a for a, b in zip(cs, cs[1:]))


# ---------------------------------------------------------------- liquidación estatal supletoria
def _liq(bi, anio=2021, **kw):
    return ip.liquidar(Contribuyente(bi, **kw), "XXX", anio, permitir_supletorio=True)


def test_debajo_minimo_exento():
    assert _liq(700_000).ip_a_ingresar == 0.0


def test_caso_manual_estatal():
    # BI 1.000.000 -> BL 300.000: 334,26 + (300.000-167.129,45)*0,3 % = 334,26 + 398,61 = 732,87
    assert _liq(1_000_000).ip_cuota_integra == pytest.approx(732.87, abs=0.01)


def test_limite_conjunto_caso_manual():
    # BI_IP 10.700.000 -> BL 10.000.000 (tarifa 2021). CI_IP = 71.362,33 + 4.652.001,97*2,1 % = 169.054,37
    # IRPF: BI 100.000, cuota 25.000 (supuesta). Límite 60 % = 60.000. Exceso = 194.054,37 - 60.000.
    # Reducción = min(134.054,37 ; 80 % * 169.054,37 = 135.243,50) = 134.054,37 -> IP = 35.000,00
    l = _liq(10_700_000, bi_irpf=100_000, cuota_irpf=25_000)
    assert l.ip_cuota_integra == pytest.approx(169_054.37, abs=0.01)
    assert l.ip_tras_limite == pytest.approx(35_000.00, abs=0.01)


def test_limite_suelo_20_por_ciento():
    l = _liq(10_700_000, bi_irpf=1_000, cuota_irpf=0)
    assert l.ip_tras_limite == pytest.approx(0.2 * l.ip_cuota_integra, rel=1e-12)


def test_parte_no_productiva_no_reducible():
    l = _liq(10_700_000, bi_irpf=1_000, cuota_irpf=0, frac_no_productiva=0.5)
    # Reducción limitada a la parte productiva (50 %) aunque el 80 % lo permitiría.
    assert l.ip_tras_limite == pytest.approx(0.5 * l.ip_cuota_integra, rel=1e-12)


def test_itsgf_deduce_ip_satisfecho():
    # Sin bonificación: ITSGF a ingresar = max(0, ITSGF - IP). Con tarifa estatal IP >= ITSGF siempre
    # (mismo tope, tipos IP > 0 por debajo de 3 M) -> ITSGF a ingresar = 0.
    for bi in [3.8e6, 5e6, 2e7, 1e8]:
        l = _liq(bi, anio=2023)
        assert l.itsgf_cuota_integra > 0
        assert l.itsgf_a_ingresar == 0.0


def test_ip_suprimido_2008_2010():
    with pytest.raises(ValueError):
        _liq(5e6, anio=2009)


# ---------------------------------------------------------------- bonificaciones (régimen sintético)
def _liq_bonif(spec, bi, anio=2023, **kw):
    c = Contribuyente(bi, **kw)
    r = ip.regimen("XXX", anio, True)
    r.bonificacion = spec  # régimen sintético solo para el test
    try:
        return ip.liquidar(c, "XXX", anio, permitir_supletorio=True)
    finally:
        ip.regimen.cache_clear()


def test_bonif_100_pre_itsgf():
    l = _liq_bonif({"tipo": "porcentaje", "pct": 1.0}, 2e7, anio=2021)
    assert l.total == 0.0


def test_bonif_100_con_itsgf_traslada_al_estado():
    # Bonificación fija del 100 % con ITSGF vigente: la CCAA no recauda y el Estado cobra el ITSGF entero.
    l = _liq_bonif({"tipo": "porcentaje", "pct": 1.0}, 2e7, anio=2023)
    assert l.ip_a_ingresar == 0.0
    assert l.itsgf_a_ingresar == pytest.approx(l.itsgf_tras_limite)


def test_bonif_diferencia_itsgf_retiene_en_ccaa():
    # Bonificación variable: el contribuyente paga lo mismo que con la del 100 %, pero en IP (a la CCAA).
    fija = _liq_bonif({"tipo": "porcentaje", "pct": 1.0}, 2e7, anio=2023)
    var = _liq_bonif({"tipo": "diferencia_itsgf"}, 2e7, anio=2023)
    assert var.total == pytest.approx(fija.total, abs=0.01)
    assert var.itsgf_a_ingresar == pytest.approx(0.0, abs=0.01)
    assert var.ip_a_ingresar == pytest.approx(fija.itsgf_a_ingresar, abs=0.01)


def test_bonif_umbral():
    spec = {"tipo": "umbral", "umbral": 3.7e6, "debajo": {"tipo": "porcentaje", "pct": 1.0},
            "encima": {"tipo": "diferencia_itsgf"}}
    assert _liq_bonif(spec, 3.0e6, anio=2025).total == 0.0
    assert _liq_bonif(spec, 1.0e7, anio=2025).total > 0.0


# ---------------------------------------------------------------- IRPF ahorro
def test_irpf_ahorro_2025():
    # 6.000*19 % + 44.000*21 % + 150.000*23 % + 100.000*27 % + 100.000*30 % = 1.140+9.240+34.500+27.000+30.000
    assert ip.cuota_irpf_ahorro(400_000, 2025) == pytest.approx(101_880.0)
