"""Paso 3: datos observados extraídos y validación agregada (se omiten si no se han generado los CSV)."""
import csv

import pytest

from motor.ip import RAIZ

D = RAIZ / "datos"
pytestmark = pytest.mark.skipif(not (D / "ip_ccaa.csv").exists(), reason="ejecute python3 -m motor.extraer_estadisticas")


def _leer(n):
    return list(csv.DictReader(open(D / n, encoding="utf-8")))


def test_totales_conocidos_libro_2017():
    filas = {(r["ccaa"], r["variable"]): r for r in _leer("ip_ccaa.csv") if r["anio"] == "2017"}
    assert int(filas[("TOT", "bi")]["declarantes"]) == 201486
    assert float(filas[("TOT", "bi")]["importe_meur"]) == pytest.approx(379968.59, abs=0.05)
    assert float(filas[("TOT", "cuota")]["importe_meur"]) == pytest.approx(1111.98, abs=0.05)


def test_cobertura_ip_2011_2022():
    filas = _leer("ip_ccaa.csv")
    for anio in range(2012, 2023):
        cc = {r["ccaa"] for r in filas if r["anio"] == str(anio) and r["variable"] == "cuota"}
        assert {"AND", "CAT", "MAD", "VAL", "TOT"} <= cc


def test_recaudacion_completa_y_cuadra():
    filas = _leer("recaudacion_ccaa.csv")
    for anio in range(2012, 2024):
        for imp in ("IP", "ISD"):
            xs = [r for r in filas if r["anio_caja"] == str(anio) and r["impuesto"] == imp]
            assert len(xs) == 16, (anio, imp)
            tot = next(float(r["miles_eur"]) for r in xs if r["ccaa"] == "TOT")
            assert sum(float(r["miles_eur"]) for r in xs if r["ccaa"] != "TOT") == pytest.approx(tot, abs=3)
    cat14 = next(r for r in filas if r["anio_caja"] == "2014" and r["ccaa"] == "CAT" and r["impuesto"] == "IP")
    assert float(cat14["miles_eur"]) == 431053


@pytest.mark.skipif(not (D / "validacion_agregada_ip.csv").exists(), reason="ejecute python3 -m motor.ponderar")
def test_validacion_agregada_fuera_de_muestra():
    v = _leer("validacion_agregada_ip.csv")
    err_bl = sorted(abs(float(r["bl_sim"]) / float(r["bl_obs"]) - 1) for r in v if float(r["bl_obs"]) > 1)
    assert err_bl[len(err_bl) // 2] < 0.02  # base liquidable: no se usa en la calibración
    err_c = sorted(abs(float(r["cuota_sim"]) / float(r["cuota_obs"]) - 1) for r in v if float(r["cuota_obs"]) > 1)
    assert err_c[int(0.9 * (len(err_c) - 1))] < 0.02  # cuota a ingresar: valida las bonificaciones del motor


def test_aeat_2023_2024_por_ccaa():
    filas = [r for r in _leer("ip_ccaa.csv") if r["anio"] in ("2023", "2024") and r["variable"] == "cuota"]
    assert len({r["ccaa"] for r in filas if r["ccaa"] != "TOT15"}) == 15
    mad = next(r for r in filas if r["anio"] == "2023" and r["ccaa"] == "MAD")
    assert float(mad["importe_meur"]) == pytest.approx(569.27, abs=0.01)
    it = {(r["anio"], r["territorio"]): r for r in _leer("ip_itsgf_territorios.csv")}
    assert float(it[("2023", "MAD")]["itsgf_meur"]) == pytest.approx(10.75, abs=0.01)


@pytest.mark.skipif(not (D / "validacion_agregada_ip.csv").exists(), reason="ejecute python3 -m motor.ponderar")
def test_validacion_2023_2024_madrid_con_itsgf():
    # El factor del límite del ITSGF se calibra con Madrid 2022; Madrid 2023-2024 es validación fuera de muestra.
    v = {(r["anio"], r["ccaa"]): r for r in _leer("validacion_agregada_ip.csv")}
    for an in ("2023", "2024"):
        r = v[(an, "MAD")]
        assert abs(float(r["cuota_sim"]) / float(r["cuota_obs"]) - 1) < 0.08


@pytest.mark.skipif(not (D / "tipo_simulado_ccaa.csv").exists(), reason="ejecute python3 -m motor.comportamiento")
def test_tipo_simulado_refleja_reformas():
    t = {(r["anio"], r["ccaa"]): float(r["tipo_con_limite"]) for r in _leer("tipo_simulado_ccaa.csv")}
    assert t[("2021", "MAD")] == 0.0 and t[("2022", "MAD")] > 0.3   # ITSGF
    assert t[("2016", "VAL")] > t[("2015", "VAL")]                    # subida valenciana 2016
    assert t[("2024", "BAL")] < 0.5 * t[("2023", "BAL")]              # mínimo de 3 M en Baleares
    assert t[("2016", "CLM")] == pytest.approx(t[("2015", "CLM")], abs=1e-6)  # sin cambios


@pytest.mark.skipif(not (D / "irpf_ccaa_tramos.csv").exists(), reason="requiere los datos del IRPF")
def test_irpf_ccaa_suma_total_y_tipos_irpf():
    import collections
    s = collections.defaultdict(int)
    tot = {}
    for r in _leer("irpf_ccaa_tramos.csv"):
        if r["tabla"] == "bi_ahorro_0" and r["tramo"] == "601":
            if r["ccaa"] == "TOT":
                tot[r["anio"]] = int(r["liquidaciones"])
            else:
                s[r["anio"]] += int(r["liquidaciones"])
    assert len(tot) == 14
    for a, t in tot.items():
        assert 0 <= t - s[a] <= 40  # Ceuta, Melilla y no residentes
    assert tot["2024"] == 18829
    t = {(r["anio"], r["ccaa"]): float(r["tipo_max_autonomico"]) for r in _leer("irpf_tipo_max_ccaa.csv")}
    assert t[("2022", "VAL")] == 29.5 and t[("2020", "CAT")] == 25.5 and t[("2023", "MAD")] == 20.5


@pytest.mark.skipif(not (D / "defunciones_ccaa.csv").exists(), reason="requiere defunciones INE y EFF")
def test_sucesiones_agregado_datos_y_reforma_andaluza():
    from motor import sucesiones_agregado as S
    defu, eff, renta, rec = S.cargar()
    assert len({k[1] for k in defu}) == 15
    assert eff[(2024, 5)][0] == pytest.approx(214500)          # EFF2024, mayores de 74: mediana 214,5 mil €
    antes = S.cuota_ccaa(2017, "AND", defu, eff, renta)
    despues = S.cuota_ccaa(2018, "AND", defu, eff, renta)
    assert despues < 0.5 * antes                                 # reducción hasta 1.000.000 € (Ley 5/2017)
    assert S.cuota_ccaa(2019, "AND", defu, eff, renta) < despues  # bonificación del 99 % (DL 1/2019)
