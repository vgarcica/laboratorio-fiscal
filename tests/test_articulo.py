"""Pruebas de lo que el artículo toma del motor: cuadro B1 y supresión del límite conjunto."""
import json
import sys
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "herramientas"))

from motor import ip, limite_conjunto as L  # noqa: E402
import cuadro_b1  # noqa: E402


# --------------------------------------------------------------------------- cuadro B1
def test_cuadro_b1_cubre_15_comunidades_y_cuatro_anios():
    fs = cuadro_b1.filas()
    assert len(fs) == 15
    assert all(set(d) == set(cuadro_b1.ANIOS) for _, _, d in fs)


@pytest.mark.parametrize("cc, anio, minimo, tipo_max, bonif", [
    ("MAD", 2012, 700_000, 0.025, "100 %"),
    ("MAD", 2024, 700_000, 0.035, "IP − ITSGF"),
    ("CAT", 2022, 500_000, 0.0348, "—"),
    ("EXT", 2024, 500_000, 0.0375, "100 %"),
    ("BAL", 2024, 3_000_000, 0.0345, "—"),
    ("GAL", 2022, 700_000, 0.025, "25 %"),
    ("GAL", 2024, 700_000, 0.035, "50 % − ITSGF"),
    ("AND", 2022, 700_000, 0.025, "100 %"),
    ("ARA", 2021, 400_000, 0.035, "—"),
])
def test_cuadro_b1_valores(cc, anio, minimo, tipo_max, bonif):
    d = {c: datos for c, _, datos in cuadro_b1.filas()}[cc][anio]
    assert d[0] == minimo
    assert d[1] == pytest.approx(tipo_max, abs=1e-6)
    assert d[3] == bonif


def test_tarifa_de_galicia_y_andalucia_bajo_el_itsgf():
    """Capítulo IV de 2024: Galicia tiene una escala propia transitoria idéntica a la estatal; Andalucía tiene
    la suya sin efecto y aplica la estatal supletoria."""
    gal, andalucia = ip.regimen("GAL", 2024), ip.regimen("AND", 2024)
    assert gal.tarifa_propia and gal.tarifa.filas == ip.tarifa_ip_estatal(2024).filas
    assert not andalucia.tarifa_propia
    assert cuadro_b1.nota_tarifa("GAL", 2024) == "c" and cuadro_b1.nota_tarifa("AND", 2024) == "b"
    assert cuadro_b1.nota_tarifa("MAD", 2024) == "a" and cuadro_b1.nota_tarifa("CAT", 2024) == ""
    assert ip.regimen("AND", 2023).tarifa_propia and ip.regimen("AND", 2023).tarifa.filas[-1][2] == 0.025


def test_cuadro_b1_describe_todas_las_bonificaciones_del_motor():
    for cc in ip.CCAA_REGIMEN_COMUN:
        for anio in range(2011, 2027):
            assert cuadro_b1.bonificacion(ip.regimen(cc, anio).bonificacion)


# --------------------------------------------------------------------------- límite conjunto
@pytest.fixture(scope="module")
def analisis():
    return L.analizar(2024)


def test_c0_es_la_cuota_estatal_para_tres_millones():
    # 25.904,35 € hasta 2.673.999,01 € y el 1,7 % sobre el resto hasta 3 M€
    assert L.cuota_ip_3m(2024) == pytest.approx(25_904.35 + (3_000_000 - 2_673_999.01) * 0.017, abs=0.05)


def test_itsgf_integro_es_ip_menos_c0_con_tarifa_estatal():
    assert L._itsgf_es_ip_menos_c0(ip.regimen("MAD", 2024), 2024)
    assert L._itsgf_es_ip_menos_c0(ip.regimen("AND", 2024), 2024)
    assert L._itsgf_es_ip_menos_c0(ip.regimen("GAL", 2024), 2024)
    assert not L._itsgf_es_ip_menos_c0(ip.regimen("CAT", 2024), 2024)


def test_central_reproduce_la_cifra_del_articulo(analisis):
    filas, s = analisis
    assert s["delta_central"] == pytest.approx(3400, abs=50)
    assert {r["ccaa"]: r for r in filas}["MAD"]["delta_central"] == pytest.approx(2100, abs=50)
    assert s["mu"] == pytest.approx(1.361, abs=0.001)


def test_central_coincide_con_los_datos_del_laboratorio(analisis):
    """El configurador (app.js) calcula la supresión del límite con laboratorio/datos.json: mismos puntos."""
    filas, _ = analisis
    d = json.loads((RAIZ / "laboratorio" / "datos.json").read_text(encoding="utf-8"))
    for r in filas:
        cc, reg = r["ccaa"], ip.regimen(r["ccaa"], 2024)
        hoy = sin = 0.0
        for n, m, _f, _tl, ci, hoy_ccaa, hoy_estado, *_ in d["pat"][cc]:
            c = ip.Contribuyente(m)
            g = ip._itsgf_tras_limite(c, 2024, ci)[1]
            hoy += n * (hoy_ccaa + hoy_estado) / 1e6
            sin += n * sum(L.pagos(reg, c, 2024, ci, g)) / 1e6
        assert sin - hoy == pytest.approx(r["delta_central"], abs=0.5), cc


def test_simulacion_de_partida_cerca_de_lo_observado(analisis):
    _, s = analisis
    # v2 tras ajuste Galicia DT 3.ª: 2.036 vs 2.104 M€ (−3,2 %; antes el error +34 M€ de Galicia compensaba Madrid)
    assert s["hoy_sim"] == pytest.approx(s["pagado_obs"], rel=0.035)


def test_cotas_contienen_la_estimacion_anclada(analisis):
    filas, s = analisis
    for r in filas:
        assert r["cota_inf"] - 0.05 <= r["delta_anclado"] <= r["cota_sup"] + 0.05, r["ccaa"]
    assert s["cota_inf"] < s["delta_anclado"] < s["cota_sup"]


def test_sin_bonificacion_general_el_efecto_es_el_dato_declarado(analisis):
    filas, _ = analisis
    for r in filas:
        if r["regla"] == "sin bonificación general" and r["ccaa"] not in ("MUR", "CAT"):
            # MUR y CAT tienen ITSGF residual apreciable sin límite (mínimo de 3,7 M€; tipo máximo del 3,48 %)
            assert r["delta_anclado"] == pytest.approx(r["reduccion_ip_obs"], abs=0.3), r["ccaa"]


def test_la_forma_de_la_distribucion_apenas_mueve_el_resultado(analisis):
    _, s = analisis
    assert max(s["delta_forma"].values()) - min(s["delta_forma"].values()) < 10


# --------------------------------------------------------------------------- banda de respuesta conductual
def test_compensacion_de_las_subidas():
    from motor import banda_conductual as B
    c = B.compensacion()
    assert c["subidas"]["n"] == 10 and c["bajadas"]["n"] == 9
    assert c["subidas"]["agregada"] == pytest.approx(-0.235, abs=0.002)        # el 23 % del apartado 5.4
    assert c["bajadas"]["agregada"] == pytest.approx(-0.308, abs=0.002)        # el 31 %
    assert c["subidas"]["q1"] < c["subidas"]["agregada"] < c["subidas"]["q3"] < 0
    assert c["subidas"]["b_lo"] < c["subidas"]["agregada"] < c["subidas"]["b_hi"] < 0


@pytest.mark.skipif(not (RAIZ / "docs" / "patrimonio" / "borrador_articulo_IP.md").exists(), reason="borrador privado: no está en el repositorio")
def test_el_cuadro_2_del_borrador_lleva_la_banda_calculada():
    from motor import banda_conductual as B
    texto = (RAIZ / "docs" / "patrimonio" / "borrador_articulo_IP.md").read_text(encoding="utf-8")
    cuadro = texto[texto.index("| Escenario | Año |"):texto.index("^a^ Efecto mecánico")]
    filas = B.aplicar()
    for r in filas:
        if not r["aplica"]:
            continue
        assert 0 < r["banda_inf"] <= r["central_min"] <= r["central_max"] <= r["banda_sup"]
        # El borrador del artículo 1 (motor v1) queda congelado; en 2024 el ajuste de Galicia DT 3.ª
        # solo modifica la fila «Tarifas +10 %» (v2: +81 a +100 M€ frente a v1: +88 a +109 M€).
        if not (r["escenario"] == "Tarifas +10 %" and r["anio"] == 2024):
            a, b = r["central_min"], r["central_max"]
            central = f"+{a:.0f}" if round(a) == round(b) else f"+{a:.0f} a +{b:.0f}"
            assert f"| {central} (+{r['banda_inf']:.0f} a +{r['banda_sup']:.0f}) |" in cuadro, (r["escenario"], r["anio"])
    # Opción (ii): tarifas y mínimo, sí; bonificaciones (3 filas) y armonización, no; tampoco las dos del límite conjunto
    # ni la del impuesto mínimo (Zucman).
    assert [r["aplica"] for r in filas] == [True] * 3 + [False] * 4
    assert cuadro.count("No estimada") == 7
    no = [r["veces"] for r in filas if not r["aplica"]]
    mayor = B.compensacion()["subidas"]["max_mec"]
    assert 18 <= min(no) <= 20 and 33 <= max(no) <= 36 and f"({mayor:.0f} M€)" in texto
    si = [r for r in filas if r["aplica"]]
    assert min(r["mec_min"] for r in si) > 80 and max(r["mec_max"] for r in si) <= 145



@pytest.mark.skipif(not (RAIZ / "docs" / "patrimonio" / "borrador_articulo_IP.md").exists(), reason="borrador privado: no está en el repositorio")
def test_cierre_figuras_y_banda_por_remuestreo():
    """19/11/2026: figuras del ITSGF, del margen y de las reformas a todo el ancho; banda con el intervalo del 90 %."""
    s = (RAIZ / "docs" / "patrimonio" / "borrador_articulo_IP.md").read_text(encoding="utf-8")
    for f in ("figuras/fig_itsgf_agregado.png", "figuras/fig_margen.png", "figuras/fig3_reformas_v2.png"):
        assert f in s and (RAIZ / "docs" / f).exists()
    for k in range(1, 6):
        assert s.count(f"![Figura {k}.") == 1
    assert "+72 a +91 (+65 a +103)" in s and "+88 a +109 (+79 a +123)" in s and "+84 a +87 (+76 a +99)" in s
    assert "rango intercuartílico" not in s.split("# Anexo C")[0] and "13 % al 31 %" in s and "17 % a cuatro años" in s
    assert "2096 M€" in s and "6220 M€" in s and "# 7. Discusión y conclusiones" in s and "# 8." not in s


@pytest.mark.skipif(not (RAIZ / "docs" / "patrimonio" / "borrador_articulo_IP.md").exists(), reason="borrador privado: no está en el repositorio")
def test_tasa_zucman_en_el_articulo():
    """Cuadro 2, apartado 5.3 y figura 3: las cifras salen de datos/zucman_escenarios.csv (herramientas/zucman_cifras.js)."""
    import csv
    z = {(r["fuente"], r["tipo"], r["limite"]): r for r in csv.DictReader(open(RAIZ / "datos" / "zucman_escenarios.csv", encoding="utf-8")) if r["escenario"].startswith("minimo_")}
    v, s_ = z[("micro", "0.02", "vig")], z[("micro", "0.02", "sin")]
    assert round(float(v["zucman_meur"]), -1) == 2870 and round(float(s_["zucman_meur"]), -1) == 2020
    assert round(float(v["zucman_min"]), -1) == 2270 and round(float(v["zucman_max"]), -1) == 3470
    assert round(float(s_["total_meur"]), -1) == 5440 and round(float(z[("agregado", "0.02", "vig")]["zucman_meur"]), -1) == 1040
    t = (RAIZ / "docs" / "patrimonio" / "borrador_articulo_IP.md").read_text(encoding="utf-8")
    for cifra in ("+2870 (+2270 a +3470) para el Estado; sin límite conjunto, +2020", "unos 2870 M€", "unos 2020 M€",
                  "unos 5440 M€", "538 personas", "190 700 M€", "2700 M€", "5200 M€", "1040 M€", "Alcázar et al. (2026)"):
        assert cifra in t, cifra


@pytest.mark.skipif(not (RAIZ / "docs" / "patrimonio" / "borrador_articulo_IP.md").exists(), reason="borrador privado: no está en el repositorio")
def test_quien_paga_y_limite_por_comunidad():
    """21/11/2026: figura 3 (límite por comunidad) tras el primer párrafo de 5.3; párrafo y figura 5 de quién paga, con
    las cifras de datos/quien_paga.csv y datos/limite_conjunto_cotas.csv; siete figuras numeradas en orden."""
    import csv
    s = (RAIZ / "docs" / "patrimonio" / "borrador_articulo_IP.md").read_text(encoding="utf-8")
    for k in range(1, 8):
        assert s.count(f"![Figura {k}.") == 1
    p53 = s.split("**5.3.")[1]
    assert p53.index("figuras/fig_limite_ccaa.png") < p53.index("Esa segunda parte se puede acotar")
    assert p53.index("figuras/fig_margen.png") < p53.index("**¿Quién lo paga?**") < p53.index("figuras/fig_quien_paga.png")
    v = {(r["medida"], r["grupo"]): float(r["meur"]) for r in csv.DictReader(open(RAIZ / "datos" / "quien_paga.csv", encoding="utf-8"))}
    sl = [v[("sin_limite", g)] for g in ("0,01 % más rico", "0,09 % siguiente", "0,9 % siguiente")]   # claves de datos/quien_paga.csv
    assert f"{100 * sl[0] / sum(sl):.0f} % en el 0.01 %" in s and f"{100 * sl[1] / sum(sl):.0f} % en el 0.09 %" in s
    assert "(2310 M€)" in s and "(1080 M€)" in s and "24 M€ (figura 5)" in s and "216 645 declarantes" in s
    L24 = {r["ccaa"]: float(r["delta_central"]) for r in csv.DictReader(open(RAIZ / "datos" / "limite_conjunto_cotas.csv", encoding="utf-8")) if r["anio"] == "2024"}
    assert 0.78 < (L24["MAD"] + L24["CAT"]) / sum(L24.values()) < 0.82 and "cuatro quintas partes del efecto total (figura 3)" in s
    assert "| INE, Estadística Continua de Población |" in s and "Instituto Nacional de Estadística." in s
