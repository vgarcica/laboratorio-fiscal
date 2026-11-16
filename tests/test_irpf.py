"""Pruebas del motor del IRPF: escalas autonómicas (capítulo IV), estatales (BOE, AEAT) y liquidación."""
import csv
import sys
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))
from motor import ip, irpf  # noqa: E402

ANIOS = range(2011, 2027)
COTEJADOS = list(ANIOS)          # desde el 16/11/2026 están cotejados todos los ejercicios


# --------------------------------------------------------------------------- escalas autonómicas
@pytest.mark.parametrize("cc", ip.CCAA_REGIMEN_COMUN)
def test_escala_autonomica_cubre_2011_2026_y_se_autoverifica(cc):
    for anio in ANIOS:
        t = irpf.escala_general_autonomica(cc, anio)      # Tarifa.desde_filas valida la integración (±0,02 €)
        assert t.filas[0][0] == 0.0 and len(t.filas) >= 4
        assert 0.07 < t.filas[0][2] < 0.13 and 0.18 < t.filas[-1][2] < 0.30


def test_informe_de_extraccion_sin_huecos():
    filas = list(csv.DictReader(open(RAIZ / "extraccion" / "irpf" / "informe.csv", encoding="utf-8")))
    assert len(filas) == 240
    assert {r["estado"] for r in filas} <= {"ok", "corregida"}
    assert sum(r["estado"] == "corregida" for r in filas) == 3      # CLM 2014, CNT 2014 y MUR 2022


def test_tipo_maximo_coincide_con_la_extraccion_independiente():
    """motor/irpf_tipos.py lee el tipo máximo con otra lógica: debe coincidir en las 240 comunidades-año."""
    n = 0
    for r in csv.DictReader(open(RAIZ / "datos" / "irpf_tipo_max_ccaa.csv", encoding="utf-8")):
        if r["tipo_max_autonomico"]:
            t = irpf.escala_general_autonomica(r["ccaa"], int(r["anio"]))
            assert 100 * t.filas[-1][2] == pytest.approx(float(r["tipo_max_autonomico"]), abs=1e-6), (r["anio"], r["ccaa"])
            n += 1
    assert n >= 230


@pytest.mark.parametrize("cc, anio, tramos, primero, ultimo", [
    ("MAD", 2024, 5, 0.085, 0.205),       # Cap. IV 2024, tabla 24
    ("CAT", 2012, 6, 0.12, 0.255),        # Cap. IV 2012
    ("AND", 2019, 8, 0.0975, 0.249),      # escala transitoria de 2019
    ("AND", 2020, 8, 0.095, 0.243),
    ("VAL", 2024, 11, 0.09, 0.295),
])
def test_escalas_autonomicas_conocidas(cc, anio, tramos, primero, ultimo):
    t = irpf.escala_general_autonomica(cc, anio)
    assert len(t.filas) == tramos
    assert t.filas[0][2] == pytest.approx(primero) and t.filas[-1][2] == pytest.approx(ultimo)


def test_madrid_2024_cuota_publicada():
    # Tabla 24 del Cap. IV 2024: 57.320,40 € -> 7.651,10 €
    assert irpf.escala_general_autonomica("MAD", 2024).cuota(57_320.40) == pytest.approx(7_651.10, abs=0.02)


# --------------------------------------------------------------------------- escalas estatales
@pytest.mark.parametrize("anio", COTEJADOS)
def test_escalas_estatales_se_autoverifican(anio):
    irpf.escala_general_estatal(anio).validar()
    e, a = irpf.escala_ahorro(anio)
    e.validar(), a.validar()
    if anio not in (2012, 2013, 2014, 2015):
        assert e.filas == a.filas
    assert irpf.disponible(anio)


def test_gravamen_complementario_2012_2014():
    """Disposición adicional 35.ª (RDL 20/2011): la cuota estatal es la de la escala más el complemento."""
    for anio in (2012, 2013, 2014):
        t = irpf.escala_general_estatal(anio)
        assert [round(100 * f[2], 2) for f in t.filas] == [12.75, 16.0, 21.5, 25.5, 27.5, 29.5, 30.5]
        assert t.cuota(175_000.20) == pytest.approx(34_733.36 + 6_464.52, abs=0.02)       # las dos cuotas publicadas
        assert t.cuota(300_000.20) == pytest.approx(34_733.36 + 125_000 * 0.235 + 13_964.52, abs=0.02)
        e, a = irpf.escala_ahorro(anio)
        assert [round(100 * f[2], 2) for f in e.filas] == [11.5, 14.5, 16.5] and [f[0] for f in e.filas] == [0, 6000, 24000]
        assert [round(100 * f[2], 2) for f in a.filas] == [9.5, 10.5]
        assert e.cuota(24_000) == pytest.approx(570 + 18_000 * 0.105 + 840, abs=0.02)


def test_escalas_transitorias_de_2015():
    """RDL 9/2015, disposición adicional 31.ª: escala general con umbral en 34.000 € y ahorro al 19,5/21,5/23,5 %."""
    t = irpf.escala_general_estatal(2015)
    assert t.cuota(60_000) == pytest.approx(8_992.75, abs=0.02) and t.filas[3][0] == 34_000
    e, a = irpf.escala_ahorro(2015)
    assert a.cuota(50_000) == pytest.approx(5_440, abs=0.02) and e.cuota(50_000) == pytest.approx(5_190, abs=0.02)
    assert irpf.cuota_ahorro(100_000, 2015) == pytest.approx(6_000 * .195 + 44_000 * .215 + 50_000 * .235)


def test_falta_de_escala_se_avisa_y_no_se_calcula():
    with pytest.raises(irpf.EscalaNoDisponible):
        irpf.liquidar(50_000, 10_000, "MAD", 2010)
    assert not irpf.disponible(2030)


def test_estatal_2024_cuota_publicada():
    assert irpf.escala_general_estatal(2024).cuota(300_000) == pytest.approx(62_950.75, abs=0.02)   # art. 63.1
    assert irpf.escala_ahorro(2024)[0].cuota(300_000) == pytest.approx(35_940, abs=0.02)          # art. 66.1


@pytest.mark.parametrize("anio", COTEJADOS)
def test_ahorro_coincide_con_la_escala_total_del_motor_del_ip(anio):
    """params/estado.json guardaba la escala total del ahorro «pendiente de cotejo»: el BOE la confirma."""
    for base in (3_000, 6_000, 30_000, 50_000, 120_000, 200_000, 250_000, 300_000, 1_000_000):
        assert irpf.cuota_ahorro(base, anio) == pytest.approx(ip.cuota_irpf_ahorro(base, anio), abs=0.01), (anio, base)


# --------------------------------------------------------------------------- liquidación
def test_minimo_se_aplica_primero_a_la_base_general():
    l = irpf.liquidar(3_000, 10_000, "MAD", 2024)          # mínimo 5.550: 3.000 en general y 2.550 en ahorro
    assert l.estatal_general == 0 and l.autonomica_general == 0
    assert l.cuota_ahorro == pytest.approx((10_000 - 2_550) * 0.19 + 0, abs=120)   # 7.450 € entre el 19 % y el 21 %
    assert l.cuota_ahorro == pytest.approx(irpf.cuota_ahorro(10_000, 2024) - irpf.cuota_ahorro(2_550, 2024))


def test_tipo_marginal_maximo_2024():
    assert irpf.tipo_marginal_maximo("MAD", 2024) == pytest.approx(0.45)        # 24,5 + 20,5
    assert irpf.tipo_marginal_maximo("VAL", 2024) == pytest.approx(0.54)        # 24,5 + 29,5
    assert irpf.tipo_marginal_maximo("CLM", 2024) == pytest.approx(0.47)        # 24,5 + 22,5


def test_madrid_paga_menos_que_valencia_con_la_misma_renta():
    m, v = irpf.liquidar(200_000, 0, "MAD", 2024), irpf.liquidar(200_000, 0, "VAL", 2024)
    assert m.cuota_estatal == pytest.approx(v.cuota_estatal)
    assert m.cuota_autonomica < v.cuota_autonomica
    assert irpf.liquidar(0, 200_000, "MAD", 2024).cuota_integra == pytest.approx(irpf.liquidar(0, 200_000, "VAL", 2024).cuota_integra)


# --------------------------------------------------------------------------- IRPF en el límite conjunto del IP
def test_contribuyente_tipo_sin_comunidad_no_cambia():
    c = ip.Contribuyente.tipo(30e6, 2024, 0.01)
    assert c.bi_irpf == pytest.approx(300_000) and c.cuota_irpf == pytest.approx(ip.cuota_irpf_ahorro(300_000, 2024))


def test_contribuyente_tipo_con_comunidad_usa_el_motor_del_irpf():
    m = ip.Contribuyente.tipo(5e6, 2024, 0.02, ccaa="MAD", renta_general=150_000)
    v = ip.Contribuyente.tipo(5e6, 2024, 0.02, ccaa="VAL", renta_general=150_000)
    assert m.bi_irpf == v.bi_irpf == pytest.approx(250_000)
    assert m.cuota_irpf == pytest.approx(irpf.liquidar(150_000, 100_000, "MAD", 2024).cuota_integra)
    assert v.cuota_irpf > m.cuota_irpf           # misma renta, escala autonómica más alta en la C. Valenciana
    with pytest.raises(ValueError):
        ip.Contribuyente.tipo(5e6, 2024, 0.02, renta_general=150_000)


def test_la_renta_general_reduce_el_efecto_del_limite_conjunto():
    """Con salario, la base del IRPF crece y el límite (60 %) absorbe menos cuota de Patrimonio."""
    solo_ahorro = ip.liquidar(ip.Contribuyente.tipo(10e6, 2024, 0.005, ccaa="CAT"), "CAT", 2024)
    con_salario = ip.liquidar(ip.Contribuyente.tipo(10e6, 2024, 0.005, ccaa="CAT", renta_general=300_000), "CAT", 2024)
    assert solo_ahorro.ip_reduccion_limite > con_salario.ip_reduccion_limite >= 0
    assert solo_ahorro.ip_reduccion_limite == pytest.approx(0.8 * solo_ahorro.ip_cuota_integra)


def test_escala_desde_tramos_reproduce_la_vigente():
    e, _ = irpf.escala_ahorro(2024)
    alt = irpf.escala_desde_tramos([(f[0], f[2]) for f in e.filas])
    for b in (5_000, 60_000, 400_000):
        assert alt.cuota(b) == pytest.approx(e.cuota(b), abs=0.01)
