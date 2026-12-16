"""Sucesiones, modelo agregado v2 (motor.sucesiones_plantilla) y reglas del cónyuge en el motor."""
import csv
from pathlib import Path

import pytest

from motor import isd, sucesiones_plantilla as SP
from borradores import BORRADOR_IP  # noqa: E402

DATOS = Path(__file__).resolve().parent.parent / "datos"


@pytest.fixture(scope="module")
def modelo():
    return SP.Modelo()


# ------------------------------------------------------------------ motor: cónyuge, edad mínima, otras reducciones
def test_conyuge_cataluna_bonificacion_99():
    hijo = isd.liquidar(isd.Heredero(800_000, "II", 50), "CAT", 2023)
    con = isd.liquidar(isd.Heredero(800_000, "II", 50, conyuge=True), "CAT", 2023)
    assert con.cuota_tributaria == pytest.approx(hijo.cuota_tributaria)
    assert con.a_ingresar == pytest.approx(0.01 * con.cuota_tributaria)
    assert hijo.a_ingresar > 10 * con.a_ingresar


def test_conyuge_cataluna_2011_reduccion_500000():
    assert isd.liquidar(isd.Heredero(800_000, "II", 50, conyuge=True), "CAT", 2012).reduccion_parentesco == 500_000
    assert isd.liquidar(isd.Heredero(800_000, "II", 50), "CAT", 2012).reduccion_parentesco == 275_000


def test_conyuge_canarias_y_sin_reglas_propias():
    assert isd.liquidar(isd.Heredero(300_000, "II", 70, conyuge=True), "CAN", 2023).reduccion_parentesco == 40_400
    a = isd.liquidar(isd.Heredero(300_000, "II", 70, conyuge=True), "MAD", 2023)
    b = isd.liquidar(isd.Heredero(300_000, "II", 70), "MAD", 2023)
    assert a.a_ingresar == pytest.approx(b.a_ingresar)


def test_reduccion_75_anios_cataluna():
    joven = isd.liquidar(isd.Heredero(800_000, "II", 74), "CAT", 2023)
    mayor = isd.liquidar(isd.Heredero(800_000, "II", 75), "CAT", 2023)
    assert mayor.reducciones_propias - joven.reducciones_propias == 275_000
    # desde 2014, solo grupo II; en 2011-2013, todos los grupos
    assert isd.liquidar(isd.Heredero(800_000, "III", 80), "CAT", 2023).reducciones_propias == 0
    assert isd.liquidar(isd.Heredero(800_000, "III", 80), "CAT", 2012).reducciones_propias == 275_000


def test_otras_reducciones():
    a = isd.liquidar(isd.Heredero(500_000, "II", 50), "AST", 2023)
    b = isd.liquidar(isd.Heredero(500_000, "II", 50, otras_reducciones=100_000), "AST", 2023)
    assert a.base_liquidable - b.base_liquidable == pytest.approx(100_000)


# ------------------------------------------------------------------ plantilla y validación
def test_plantilla_reproduce_cataluna_2023(modelo):
    assert sum(c[1] for c in modelo.celdas) == pytest.approx(115_369, abs=1)
    assert modelo.base("CAT", 2023) == pytest.approx(18_059, rel=1e-3)
    obs = {r["grupo"]: float(r["cuota_final_meur"]) for r in csv.DictReader(open(DATOS / "isd_cat_2023_grupos.csv", encoding="utf-8"))}
    assert modelo.liquidar("CAT", 2023) == pytest.approx(sum(obs.values()), rel=0.01)
    g = modelo.liquidar("CAT", 2023, por_grupo=True)
    assert g["II"] == pytest.approx(obs["G2_conyuge"] + obs["G2_sin_conyuge"], rel=0.01)
    assert g["III"] == pytest.approx(obs["G3"], rel=0.01) and g["IV"] == pytest.approx(obs["G4"], rel=0.01)


@pytest.mark.parametrize("anio", [2013, 2014, 2015, 2016])
def test_cataluna_fuera_de_muestra(modelo, anio):
    assert modelo.liquidar("CAT", anio) == pytest.approx(SP.CAT_OBS[anio][1], rel=0.10)


def test_cifras_del_articulo():
    v = {(r["contraste"], r["clave"]): float(r["simulado"]) for r in csv.DictReader(open(DATOS / "validacion_isd_v2.csv", encoding="utf-8"))}
    assert v[("CAT beneficios autonómicos (liquidación 2023)", "2023")] == pytest.approx(1741, abs=5)
    assert v[("MAD coste de los beneficios propios", "2023")] == pytest.approx(2785, abs=5)
    e = list(csv.DictReader(open(DATOS / "sensibilidad_mecanica_isd_v2.csv", encoding="utf-8")))
    assert sum(float(r["vigente_meur"]) for r in e) == pytest.approx(2390, abs=5)
    assert sum(float(r["norma_estatal_meur"]) for r in e) == pytest.approx(11341, abs=10)
    assert sum(float(r["coste_beneficios_meur"]) for r in e) == pytest.approx(8951, abs=10)
    assert sum(float(r["sin_bonificacion_delta_meur"]) for r in e) == pytest.approx(4913, abs=10)


@pytest.mark.skipif(not (DATOS.parent / "docs" / "sucesiones" / "borrador_articulo_ISD.md").exists(), reason="borrador privado: no está en el repositorio")
def test_borrador_de_sucesiones_usa_el_modelo_v2():
    """Sucesiones salió del artículo de Patrimonio (19/11/2026) y pasó a su propio borrador, con las cifras del modelo v2."""
    raiz = DATOS.parent
    s = (raiz / "docs" / "sucesiones" / "borrador_articulo_ISD.md").read_text(encoding="utf-8")
    for cifra in ("115.369", "−8 % y el +5 %", "0,82", "1,13 veces", "11.300 M€", "9.000 M€", "4.900 M€", "1.741 M€",
                  "2.785 M€", "fig4_sucesiones_v2.png", "| **Total** | **2.390** | **11.341** | **8.951** | **4.913** |"):
        assert cifra in s, cifra
    pat = BORRADOR_IP.read_text(encoding="utf-8")
    assert "Extensión: el Impuesto sobre Sucesiones" not in pat and "Micó-Millán" not in pat and "9.000 M€" not in pat


def test_distribucion_y_minimo_estatal():
    """Cuadros 5 y 6 del borrador de Sucesiones: suman el coste del cuadro 4 y el mínimo crece con su nivel."""
    d = list(csv.DictReader(open(DATOS / "isd_v2_distribucion.csv", encoding="utf-8")))
    e = {r["ccaa"]: r for r in csv.DictReader(open(DATOS / "sensibilidad_mecanica_isd_v2.csv", encoding="utf-8"))}
    for cc, r in e.items():
        x = [f for f in d if f["ccaa"] == cc]
        assert sum(float(f["vigente_meur"]) for f in x) == pytest.approx(float(r["vigente_meur"]), abs=0.2)
        assert sum(float(f["coste_beneficios_meur"]) for f in x) == pytest.approx(float(r["coste_beneficios_meur"]), abs=0.2)
    ct = sum(float(f["coste_beneficios_meur"]) for f in d)
    grandes = sum(float(f["coste_beneficios_meur"]) for f in d if int(f["tramo_desde"]) >= 1_000_000)
    assert grandes / ct == pytest.approx(0.336, abs=0.005)
    a = list(csv.DictReader(open(DATOS / "isd_v2_armonizacion.csv", encoding="utf-8")))
    t = lambda amb, s: sum(float(r["delta_meur"]) for r in a if r["ambito"] == amb and float(r["nivel"]) == s)   # noqa: E731
    assert t("todos", 0.25) < t("todos", 0.5) < t("todos", 0.75) < t("todos", 1.0)
    assert t("todos", 1.0) == pytest.approx(ct, abs=10) and t("todos", 1.0) >= ct - 0.5   # donde la comunidad da más, no baja
    assert t("grandes", 1.0) == pytest.approx(3011, abs=5) and t("todos", 0.5) == pytest.approx(4150, abs=5)


@pytest.mark.parametrize("cc,anio,sub,campo,esperado", [
    ("ARA", 2023, "colateral2", "reduccion_parentesco", 15000), ("ARA", 2023, "colateral3", "reduccion_parentesco", 7993.46),
    ("CNT", 2023, "colateral2", "reduccion_parentesco", 25000), ("CNT", 2023, "afin_linea", "reduccion_parentesco", 8000),
    ("GAL", 2023, "colateral2", "reduccion_parentesco", 16000), ("GAL", 2018, "colateral2", "reduccion_parentesco", 8000),
    ("BAL", 2023, "afin_colateral", "coeficiente", 1.6575), ("BAL", 2023, "colateral3", "coeficiente", 1.2706),
    ("BAL", 2012, "afin_colateral", "coeficiente", 1.95),
])
def test_grupo_iii_por_subgrupo(cc, anio, sub, campo, esperado):
    """Reglas del grupo III que distinguen hermanos, sobrinos y afines (Tributación Autonómica, cap. IV)."""
    r = isd.liquidar(isd.Heredero(200_000, "III", 50, subgrupo=sub), cc, anio).como_dict()
    assert r[campo] == pytest.approx(esperado)


@pytest.mark.parametrize("cc,anio,sub,pct", [
    ("MAD", 2023, "colateral2", 0.25), ("MAD", 2023, "afin_colateral", 0.0), ("MAD", 2020, "colateral2", 0.15),
    ("MAD", 2020, "colateral3", 0.10), ("BAL", 2023, "colateral3", 0.5), ("BAL", 2023, "afin_linea", 0.25),
    ("CNT", 2024, "colateral2", 0.5), ("CNT", 2023, "colateral2", 0.0), ("CAN", 2019, "colateral3", 0.999), ("CAN", 2018, "colateral3", 0.0),
])
def test_bonificacion_grupo_iii(cc, anio, sub, pct):
    r = isd.liquidar(isd.Heredero(200_000, "III", 50, subgrupo=sub), cc, anio)
    assert r.bonificacion == pytest.approx(pct * r.cuota_tributaria)


def test_reparto_del_grupo_iii():
    t = sum(SP.SUBGRUPOS_G3.values())
    assert t == 9929 and SP.SUBGRUPOS_G3["colateral2"] / t == pytest.approx(0.376, abs=0.001)


def test_sesgo_de_andalucia():
    """Decisión del 25/11/2026: la escala de la vivienda (opción C) no cumple los criterios fijados y queda como
    sensibilidad; Andalucía se acompaña de una cota baja (opción A)."""
    f = {(r["escala"], r["indicador"]): float(r["valor"]) for r in csv.DictReader(open(DATOS / "isd_v2_sensibilidad.csv", encoding="utf-8"))}
    # (i) Andalucía apenas mejora; (ii) Madrid se acerca; (iii) Cataluña empeora algo
    assert f[("vivienda", "AND grupo II 2011-2017 sim/obs, mínimo")] > 3 and f[("renta", "AND grupo II 2011-2017 sim/obs, máximo")] > 4.5
    assert abs(f[("vivienda", "MAD coste 2023 / memoria - 1")]) < abs(f[("renta", "MAD coste 2023 / memoria - 1")])
    assert f[("vivienda", "CAT 2013-2016 error absoluto medio")] > f[("renta", "CAT 2013-2016 error absoluto medio")]
    assert f[("renta", "AND coste 2023, cota baja (M€)")] == pytest.approx(536, abs=2)
    assert f[("renta", "coste total 2023 con la cota baja de AND (M€)")] == pytest.approx(8480, abs=3)
    assert f[("vivienda", "coste total 2023 (M€)")] == pytest.approx(8539, abs=3)


def test_norma_estatal_cotejada_con_el_boe():
    """Ley 29/1987 consolidada (BOE-A-1987-28141), arts. 20.2, 21.2 y 22.2, cotejada el 25/11/2026."""
    e = isd.estado_isd()
    assert [f[0] for f in e["tarifa"]] == [0.0, 7993.46, 15980.91, 23968.36, 31955.81, 39943.26, 47930.72, 55918.17, 63905.62,
                                           71893.07, 79880.52, 119757.67, 159634.83, 239389.13, 398777.54, 797555.08]
    assert [f[2] for f in e["tarifa"]] == pytest.approx([.0765, .085, .0935, .102, .1105, .119, .1275, .136, .1445, .153, .1615,
                                                         .187, .2125, .255, .2975, .34])
    assert e["tarifa"][-1][1] == pytest.approx(199291.40)
    c = e["coeficientes_multiplicadores"]
    assert c["tramos_patrimonio_preexistente"][1:] == [402678.11, 2007380.43, 4020770.98]
    assert c["III"] == [1.5882, 1.6676, 1.7471, 1.9059] and c["IV"] == [2.0, 2.1, 2.2, 2.4]
    r = e["reducciones_parentesco"]
    assert (r["I"]["base"], r["I"]["por_anio_menor_21"], r["I"]["maximo"], r["III"]["base"]) == (15956.87, 3990.72, 47858.59, 7993.46)
    assert e["otras_reducciones"]["vivienda_habitual"] == {"pct": 0.95, "maximo_por_sujeto": 122606.47}


def test_donaciones_auditadas_fase0_y_calendario_isd():
    """Fase 0 del Artículo B: CYL 2021 (Ley 3/2021, vigor 9-5-2021) y EXT 2022 (DL 2/2022) reflejan sus bonificaciones
    en Donaciones G I-II sin alterar Sucesiones, y datos/isd_reformas_calendario.csv cubre 15 CCAA x 10 años."""
    # CYL 2021: 99 % bonificacion en donaciones I-II (antes de 2021 sin bonificacion)
    cyl20 = isd.liquidar(isd.Heredero(500_000, "II", 30), "CYL", 2020, modalidad="donacion")
    cyl21 = isd.liquidar(isd.Heredero(500_000, "II", 30), "CYL", 2021, modalidad="donacion")
    assert cyl20.bonificacion == 0 and cyl21.bonificacion == pytest.approx(0.99 * cyl21.cuota_tributaria)
    # EXT 2022: 99 % hasta 300k y 50 % de 300k a 600k; por encima de 600k sin bonificacion (coherente con REAF 800k)
    ext21_500 = isd.liquidar(isd.Heredero(500_000, "II", 30), "EXT", 2021, modalidad="donacion")
    ext22_500 = isd.liquidar(isd.Heredero(500_000, "II", 30), "EXT", 2022, modalidad="donacion")
    ext22_800 = isd.liquidar(isd.Heredero(800_000, "II", 30), "EXT", 2022, modalidad="donacion")
    assert ext21_500.bonificacion == 0 and ext22_500.bonificacion > 0.75 * ext22_500.cuota_tributaria
    assert ext22_800.bonificacion == 0
    # Calendario normativo 2016-2025
    cal = list(csv.DictReader(open(DATOS / "isd_reformas_calendario.csv", encoding="utf-8")))
    assert len(cal) == 150
    por_k = {(r["ccaa"], int(r["anio"])): r for r in cal}
    assert por_k[("CYL", 2021)]["reforma_don"] == "corte" and por_k[("EXT", 2022)]["reforma_don"] == "corte"
    assert por_k[("AND", 2018)]["reforma_suc"] == "corte" and por_k[("AND", 2019)]["reforma_don"] == "corte"
    assert por_k[("CAT", 2020)]["reforma_suc"] == "subida" and por_k[("CAN", 2020)]["reforma_suc"] == "subida"
