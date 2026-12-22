"""Pruebas del agregado del ahorro, de la armonización del IP y de que el panel (laboratorio/app.js) da las
mismas cifras que el motor. El código del panel se ejecuta con Node; sin Node, esas pruebas se omiten."""
import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))
from motor import ahorro_agregado as AH, armonizacion as AR, ip, limite_conjunto as L  # noqa: E402


# --------------------------------------------------------------------------- armonización del IP
@pytest.fixture(scope="module")
def arm():
    return AR.analizar(2024)


def test_armonizacion_sin_suelo_es_el_coste_de_las_bonificaciones(arm):
    _, s = arm
    assert s["sin_bonif_ccaa"] == pytest.approx(975, abs=1)          # v2 tras ajuste Galicia DT 3.ª (antes 915)


def test_armonizacion_cifras_del_articulo(arm):
    _, s = arm
    assert s["arm_ccaa_min"] == pytest.approx(1024, abs=1) and s["arm_ccaa_max"] == pytest.approx(1033, abs=1)
    assert s["arm_sin_limite_ccaa"] == pytest.approx(4184, abs=1)
    assert -3 < s["arm_estado_max"] <= 0 and -3 < s["arm_sin_limite_estado"] <= 0
    assert s["arm_ccaa_min"] <= s["arm_ccaa_max"] and s["sin_bonif_ccaa"] <= s["arm_ccaa_min"]


def test_el_suelo_solo_sube_la_cuota_donde_la_norma_propia_es_mas_baja():
    for cc in ip.CCAA_REGIMEN_COMUN:
        reg = ip.regimen(cc, 2024)
        for m in (8e5, 2e6, 5e6, 2e7, 1e8):
            propia, a = AR.cuota_armonizada(reg, 2024, m)
            assert a >= propia
    # Baleares: mínimo de 3 M€ en 2024; con 2 M€ no paga por su norma y sí por el suelo estatal
    propia, a = AR.cuota_armonizada(ip.regimen("BAL", 2024), 2024, 2e6)
    assert propia == 0 and a == pytest.approx(ip.tarifa_ip_estatal(2024).cuota(1.3e6))


# --------------------------------------------------------------------------- agregado del ahorro
@pytest.fixture(scope="module")
def aho():
    try:
        return AH.analizar(2024)
    except AH.FaltanDatos as e:
        pytest.skip(str(e))


def test_lognormal_discreta_conserva_la_media():
    for media, sigma in ((1_000, 0.5), (50_000, 2.0), (400_000, 3.5)):
        pts = AH.puntos_lognormal(media, sigma)
        assert sum(p for p, _ in pts) == pytest.approx(1.0)
        assert sum(p * x for p, x in pts) == pytest.approx(media)


def test_calibracion_reproduce_la_cuota_declarada(aho):
    _, res, _ = aho
    for cc, r in res.items():
        assert r["cuota_sim"] == pytest.approx(r["cuota_obs"], rel=1e-6), cc
    assert sum(r["cuota_obs"] for r in res.values()) == pytest.approx(13_226, abs=5)


def test_validacion_fuera_de_muestra_con_la_forma_nacional(aho):
    """Error de calibración anotado en COBERTURA.md: mediana 0,3 % y máximo 1,0 % por comunidad."""
    _, res, nac = aho
    assert nac == "TOT"
    err = sorted(abs(r["cuota_forma_nacional"] / r["cuota_obs"] - 1) for r in res.values())
    assert err[len(err) // 2] < 0.005 and err[-1] < 0.012


def test_escala_vigente_no_cambia_nada_y_un_punto_mas_recauda_menos_que_la_base(aho):
    _, res, _ = aho
    T = AH.escala_total(2024)
    assert sum(AH.efecto(res, 2024, T).values()) == pytest.approx(0, abs=1e-6)
    mas1 = sum(AH.efecto(res, 2024, [(d, t + 0.01) for d, t in T]).values())
    base = 0.01 * sum(r["base"] for r in res.values())
    assert 0.9 * base < mas1 < base                 # el mínimo personal cubre parte de la base en rentas bajas


# --------------------------------------------------------------------------- el panel frente al motor
@pytest.fixture(scope="module")
def panel():
    if not shutil.which("node"):
        pytest.skip("Node no está instalado: no se puede ejecutar laboratorio/app.js")
    r = subprocess.run(["node", str(RAIZ / "herramientas" / "probar_panel.js")], capture_output=True, text=True,
                       encoding="utf-8", cwd=RAIZ)
    assert r.returncode == 0, r.stderr[-800:]
    return json.loads(r.stdout)


def test_panel_norma_vigente_no_cambia_nada(panel):
    assert panel["defecto"]["pat"] == [0, 0] and panel["defecto"]["ahorro"] == 0
    assert panel["vuelta"]["pat"] == [0, 0]


def test_panel_reproduce_la_supresion_del_limite_y_sus_cotas(panel):
    filas, s = L.analizar(2024)
    assert sum(panel["sin_limite"]["pat"]) == pytest.approx(s["delta_central"], abs=0.5)
    for r in filas:
        assert sum(panel["sin_limite"]["por_ccaa"][r["ccaa"]]) == pytest.approx(r["delta_central"], abs=0.5), r["ccaa"]
    assert not panel["sin_limite"]["cotas_oculto"]
    assert "2.902" in panel["sin_limite"]["cotas"] and "3.633" in panel["sin_limite"]["cotas"]


def test_panel_reproduce_la_armonizacion(panel, arm):
    _, s = arm
    assert panel["arm_con_limite"]["pat"][0] == pytest.approx(s["arm_ccaa_max"], abs=0.5)
    assert panel["arm_con_limite"]["pat"][1] == pytest.approx(s["arm_estado_max"], abs=0.5)
    assert panel["arm_sin_limite"]["pat"][0] == pytest.approx(s["arm_sin_limite_ccaa"], abs=0.5)


def test_panel_reproduce_el_agregado_del_ahorro(panel, aho):
    _, res, _ = aho
    T = AH.escala_total(2024)
    motor = AH.efecto(res, 2024, [(d, t + 0.01) for d, t in T])
    assert panel["ahorro_mas1"]["total"] == pytest.approx(sum(motor.values()), rel=2e-4)
    for cc, v in motor.items():
        assert panel["ahorro_mas1"]["por_ccaa"][cc] == pytest.approx(v, rel=1e-3), cc
    top30 = sum(AH.efecto(res, 2024, [(0, .19), (6000, .21), (50000, .23), (200000, .27), (300000, .30)]).values())
    assert panel["ahorro_top30"] == pytest.approx(top30, rel=2e-4)


@pytest.mark.skipif(not (RAIZ / "datos" / "sensibilidad_mecanica_isd_v2.csv").exists(), reason="modelo de Sucesiones: no va en el paquete del artículo")
def test_panel_sucesiones_al_cien_por_cien(panel):
    # coste de los beneficios autonómicos de 2023 del modelo v2 (motor.sucesiones_plantilla); el panel agrupa herederos
    import csv
    filas = list(csv.DictReader(open(RAIZ / "datos" / "sensibilidad_mecanica_isd_v2.csv", encoding="utf-8")))
    motor = sum(float(r["coste_beneficios_meur"]) for r in filas)
    assert panel["sucesiones_100"] == pytest.approx(motor, rel=2e-3)


# --------------------------------------------------------------------------- agregado del trabajo (base general)
from motor import irpf, trabajo_agregado as TR  # noqa: E402


@pytest.fixture(scope="module")
def tra():
    try:
        return TR.analizar(2024)
    except AH.FaltanDatos as e:
        pytest.skip(str(e))


def test_trabajo_reproduce_la_cuota_estatal_declarada(tra):
    for cc, r in tra.items():
        assert r["est_sim"] == pytest.approx(r["est_obs"], rel=1e-6), cc
    assert sum(r["est_obs"] for r in tra.values()) == pytest.approx(63_095, abs=5)


def test_trabajo_predice_la_cuota_autonomica_fuera_de_muestra(tra):
    """Error anotado en COBERTURA.md: 0,26 % en mediana y 1,57 % como máximo (C. Valenciana)."""
    med, mx = TR.errores(tra)
    assert med < 0.005 and mx < 0.02
    # también sin dispersión dentro de los tramos: la validación no depende de ese supuesto
    med0, mx0 = TR.errores(TR.analizar(2024, 0.0))
    assert med0 < 0.01 and mx0 < 0.02


def test_trabajo_un_punto_mas_equivale_a_la_base_menos_el_minimo(tra):
    Te = [(f[0], f[2]) for f in irpf.escala_general_estatal(2024).filas]
    assert sum(TR.efecto(tra, 2024, Te).values()) == pytest.approx(0, abs=1e-6)
    mas1 = sum(TR.efecto(tra, 2024, [(d, t + 0.01) for d, t in Te]).values())
    assert mas1 == pytest.approx(0.01 * sum(r["gravada"] for r in tra.values()), rel=0.01)


def test_panel_reproduce_el_agregado_del_trabajo(panel, tra):
    Te = [(f[0], f[2]) for f in irpf.escala_general_estatal(2024).filas]
    motor = TR.efecto(tra, 2024, [(d, t + 0.01) for d, t in Te])
    assert panel["trabajo_mas1"]["total"] == pytest.approx(sum(motor.values()), rel=2e-4)
    for cc, v in motor.items():
        assert panel["trabajo_mas1"]["por_ccaa"][cc] == pytest.approx(v, rel=1e-3), cc
    top = sum(TR.efecto(tra, 2024, Te[:-1] + [(Te[-1][0], Te[-1][1] + 0.01)]).values())
    assert panel["trabajo_top"] == pytest.approx(top, rel=1e-3)
    assert panel["trabajo_vig"] == 0
    assert panel["trabajo_arq"][2] <= 1          # el directivo, con 150.000 € de salario, no llega al último tramo


# --------------------------------------------------------------------------- palancas autonómicas (cuadro 2, 2024)
def _sens(escenario):
    import csv
    fs = [r for r in csv.DictReader(open(RAIZ / "datos" / "sensibilidad_mecanica_ip.csv", encoding="utf-8"))
          if r["anio"] == "2024" and r["escenario"] == escenario and r["ccaa"] in ip.CCAA_REGIMEN_COMUN]
    return {k: sum(float(r[k]) for r in fs) for k in ("delta_meur", "delta_min_meur", "delta_estado_meur")}


def test_panel_reproduce_la_subida_de_tarifas_del_cuadro_2(panel):
    m = _sens("tipos_+10%")
    (sup, e_sup), (inf, _) = panel["tarifas_mas10"]
    assert sup == pytest.approx(m["delta_meur"], abs=0.5) and inf == pytest.approx(m["delta_min_meur"], abs=0.5)
    assert e_sup == pytest.approx(m["delta_estado_meur"], abs=0.1)
    assert round(inf) == 106 and round(sup) == 130                      # v2 tras ajuste Galicia DT 3.ª
    assert abs(panel["tarifas_mas10_mad"][0]) < 1e-6                    # en Madrid la bonificación absorbe la subida
    assert "+106 M€ y +130 M€" in panel["tarifas_mas10_texto"]


def test_panel_reproduce_el_minimo_y_las_bonificaciones_del_cuadro_2(panel):
    m = _sens("minimo_-100k")
    (sup, _), (inf, _) = panel["minimo_menos100_declarantes"]   # el motor (cuadro 2) solo ve a quien hoy declara
    assert sup == pytest.approx(m["delta_meur"], abs=0.5) and inf == pytest.approx(m["delta_min_meur"], abs=0.5)
    assert panel["minimo_menos100"][0][0] > sup                     # el panel suma a quien no declara (EFF)
    b = _sens("sin_bonificacion")
    assert panel["sin_bonificaciones"][0] == pytest.approx(b["delta_meur"], abs=0.5)
    assert round(panel["sin_bonificaciones"][0]) == 975


# --------------------------------------------------------------------------- secreto estadístico y validación por años
def test_secreto_estadistico_se_resuelve_fundiendo_los_tramos_altos():
    """Extremadura 2014: la AEAT oculta la base y la cuota del ahorro de los tramos de 150.000 a 601.000 € y de más
    de 601.000 €. Se funden en uno, cuyo valor es el resto hasta el total publicado."""
    try:
        t, b = AH.cargar(2014)["EXT"], AH.cargar(2014, bruto=True)["EXT"]
    except AH.FaltanDatos as e:
        pytest.skip(str(e))
    assert {"150", "601"} <= b["bl_ahorro"]["_se"]
    assert t["bl_ahorro"]["_fusion"] == ["150", "601"] and t["bl_ahorro"]["150"][1] == 0 and t["bl_ahorro"]["601"][1] > 0
    for x in ("bl_ahorro", "ci_ahorro_est", "ci_ahorro_aut"):
        assert sum(t[x][k][2] for k in AH.TRAMOS + ["neg"] if k in t[x]) == pytest.approx(t[x]["total"][2], rel=1e-9)


def test_validacion_fuera_de_muestra_en_todos_los_ejercicios():
    """14 ejercicios (2011-2024): el error por comunidad es bajo todos los años, también en 2012-2015, cuyas escalas
    estatales (gravamen complementario y transitoria de 2015) se cotejaron aparte."""
    from motor import irpf_validacion as V
    filas, faltan = V.validar()
    if faltan:
        pytest.skip("faltan tablas del IRPF de " + ", ".join(map(str, faltan)))
    assert len(filas) == 28
    for r in filas:
        assert r["error_mediano_pct"] < 1.0 and r["error_maximo_pct"] < 2.5, (r["anio"], r["base"])


# --------------------------------------------------------------------------- ronda del 17/11/2026
def test_panel_suelo_autonomico_del_trabajo(panel, tra):
    """Con la escala estatal vigente como suelo de la autonómica: Σ w·max(0, cuota estatal − cuota autonómica), por
    comunidad, igual que en el motor. Solo ganan las comunidades; Cataluña, con una escala más alta, no gana nada."""
    Te = [(f[0], f[2]) for f in irpf.escala_general_estatal(2024).filas]
    total = 0.0
    for cc, r in tra.items():
        Ta = [(f[0], f[2]) for f in irpf.escala_general_autonomica(cc, 2024).filas]
        q = lambda T, b, m: AH.cuota(T, b) - AH.cuota(T, min(m, b))      # noqa: E731
        v = sum(w * max(0.0, q(Te, b, m) - q(Ta, b, m)) for w, b, m in TR.puntos(r["cal"])) / 1e6
        c, e = panel["suelo_vigente"]["ccaa"][cc]
        assert c == pytest.approx(v, rel=1e-3, abs=0.05) and e == 0, cc
        total += v
    assert panel["suelo_vigente"]["ccaa"]["CAT"][0] == 0
    assert panel["suelo_vigente"]["ccaa"]["MAD"][0] > 0.6 * total            # la mayor parte, en Madrid
    assert "IRPF trabajo" in panel["suelo_vigente"]["desglose"]


def test_panel_armonizacion_combina_con_las_palancas(panel, arm):
    _, s = arm
    assert panel["arm_con_limite"]["pat"][0] == pytest.approx(s["arm_ccaa_max"], abs=0.5)
    # con las tarifas autonómicas un 20 % más bajas el suelo estatal compensa casi todo: se recauda más que sin armonizar
    assert panel["tarifas_menos20"][0] < 0 < panel["arm_palancas"]["inf"] <= panel["arm_palancas"]["pat"][0] < s["arm_ccaa_max"]


def test_panel_barras_con_signo(panel):
    assert panel["barras_neg"]["apila"] == "apila s neg"
    assert panel["barras_mix"]["apila"] == "apila s mix" and 'class="pista s mix"' in panel["barras_mix"]["ccaa"]
    assert ' neg" style="left:' in panel["barras_mix"]["ccaa"]
    for x in ("IRPF capital", "IRPF trabajo", "<tfoot>"):
        assert x in panel["barras_mix"]["desglose"]


def test_panel_escala_de_sucesiones(panel):
    t = panel["isd_4tramos"]["tabla"]
    assert [r[0] for r in t] == [0, 39943.26, 79880.52, 797555.08]          # umbrales de la tarifa estatal
    assert [r[1] for r in t] == [10, 16.67, 23.33, 30]
    assert "<td>5,35</td>" in panel["isd_tabla_reparto"]                     # 7,65 % × (1 − 0,3) con reparto +30 %


def test_panel_contribuyentes_tipo(panel):
    a = {r[0]: r for r in panel["arquetipos"]}
    assert len(a) == 8 and "Milmillonario · renta minimizada" in a
    t = a["Clase media · asalariado"]
    assert t[4] == pytest.approx(25_600, abs=100) and t[5] == 1_000            # salario medio de 2024 y 1 % de 100.000 €
    assert a["Patrimonio muy alto · directivo"][4:6] == [150_000, 100_000]
    assert "25.600 €<br>1.000 €" in panel["arq_tabla"] and " → " in panel["arq_tabla"]


def test_panel_respuesta_de_los_contribuyentes(panel):
    """Con respuesta: el Patrimonio aplica la compensación observada en las subidas (−23,5 %; intervalo del 90 % por remuestreo, −31 % a −13 %).
    Sin límite conjunto, la compensación se reduce un 92,6 % (vía del límite, Mas-Montserrat et al., 2025)."""
    from motor import banda_conductual as B
    c = B.compensacion()["subidas"]
    r = panel["resp_tarifas"]
    assert r["central"] == pytest.approx(r["mec"] * (1 + c["agregada"]), rel=1e-3)
    assert r["a"] == pytest.approx(r["mec"] * (1 + c["b_hi"]), rel=1e-3) and r["b"] == pytest.approx(r["mec"] * (1 + c["b_lo"]), rel=1e-3)
    assert "frente a +130 M€ de efecto mecánico" in r["nota"]
    s = panel["resp_sinlim"]
    assert s["central"] == pytest.approx(s["mec"] * (1 + c["agregada"] * (1 - B.VIA_LIMITE)), rel=1e-3)
    assert s["b"] == pytest.approx(s["mec"] * (1 + c["agregada"]), rel=1e-3)
    assert "principal vía de elusión" in s["nota"]


def test_panel_tasa_zucman_controles():
    """La tasa Zucman es un impuesto mínimo con tipo (No, 1-4 %) y umbral (10 a 100 M€); por defecto, sin tasa y 100 M€."""
    html = (RAIZ / "laboratorio" / "cuerpo.html").read_text(encoding="utf-8")
    app = (RAIZ / "laboratorio" / "app.js").read_text(encoding="utf-8")
    assert 'data-v="zuc"' not in html and "Tasa Zucman, en gris" not in html and 'id="p-zt-b" hidden' not in html
    assert 'data-v="0" aria-pressed="true">No<' in html and 'data-v="100000000" aria-pressed="true">100 M€<' in html
    for u in ("10000000", "30000000", "50000000"):
        assert f'data-v="{u}" aria-pressed="false"' in html
    assert 'data-v="1000000"' not in html and 'data-v="5000000"' not in html      # sin umbrales de 1 y 5 M€ (20/11/2026)
    assert "zt: 0, zu: 1e8," in app and "topeZ" not in app


def test_panel_tasa_zucman_es_un_minimo(panel):
    """Quien tiene el umbral o más y paga entre IRPF, IP e ITSGF menos de zt × patrimonio paga la diferencia; quien paga
    más, nada. Exacta en los contribuyentes tipo; estimada en el agregado, y siempre para el Estado."""
    z = panel["zuc"]
    for lim in ("vig", "sin"):
        o = z[lim]
        tots = [o["z"][k]["tot"] for k in ("0.01", "0.02", "0.03", "0.04")]
        assert all(t >= o["base"] - 1e-6 for t in tots) and tots == sorted(tots)        # nunca resta y crece con el tipo
        for k in ("0.01", "0.02", "0.03", "0.04"):
            assert o["z"][k]["tot"] - o["base"] == pytest.approx(o["z"][k]["zuc"], abs=1e-6)
            # contribuyentes tipo: los de 100 M€ o más pagan max(lo de hoy, zt × patrimonio); el resto, igual
            for i, (a, b) in enumerate(zip(o["arq0"], o["arq"][k])):
                W = (150e6, 1e9)[i - 6] if i >= 6 else None
                assert b == (max(a, round(float(k) * W)) if W else a)
        us = [o["u"][u]["zuc"] for u in ("1000000.0", "5000000.0", "10000000.0", "30000000.0", "50000000.0", "100000000.0")
              if u in o["u"]] or [o["u"][u]["zuc"] for u in o["u"]]
        assert us == sorted(us, reverse=True)                                           # más umbral, menos tasa
        for r in o["rep"].values():
            assert min(r) <= r[1] <= max(r)
    assert abs(z["vig"]["base"]) < 0.05 and z["vig"]["z"]["0.02"]["zuc"] > 0
    # sin límite conjunto, con el 2 % y 100 M€ recauda mucho menos: la cuota completa del IP y del ITSGF ya cubre buena
    # parte del 2 % del patrimonio total
    assert 0 < z["sin"]["z"]["0.02"]["zuc"] < 0.5 * z["vig"]["z"]["0.02"]["zuc"]
    # con 1 M€ entra el directivo de 5 M€ de Madrid si paga menos del 2 %: paga exactamente 100.000 €
    assert z["vig"]["u"][next(k for k in z["vig"]["u"] if float(k) == 1e6)]["arq"][2] == 100000


def test_panel_tasa_zucman_textos(panel):
    r = panel["zuc"]["resp"]
    assert "Valor estimado" in r["nota"] and "microdatos" in r["nota"] and "bienes exentos" in r["nota"]
    assert "Pareto" not in r["nota"] and "Pareto" in panel["zuc"]["nota30"]
    assert "microdatos" in r["ayuda"] and "Estimación" in r["total_n"] and "tasa Zucman" in r["arq_nota"]
    # la tasa Zucman no se rebaja por elusión: se suma entera al Patrimonio con elusión
    v = panel["zuc"]["resp_vig"]                    # límite vigente: el único cambio es la tasa, y la elusión no la toca
    assert v["zuc"] > 0 and v["central"] == pytest.approx(v["zuc"]) and v["a"] == pytest.approx(v["zuc"]) == v["b"]


def test_panel_texto_del_total_igual_en_los_dos_modos(panel):
    """La cifra del balance no se mueve al cambiar de modo: el texto de al lado solo cambia en una palabra."""
    z = panel["zuc"]
    assert z["resp"]["total_n"].replace("con elusión", "X") == z["total_n_mec"].replace("efecto mecánico", "X", 1)
    assert z["total_n_mec"].count("Estimación") == 1


def test_historico_tipos_simulados_reproducen_el_motor():
    """El Histórico muestra el tipo medio simulado de un contribuyente fijo con la norma de cada comunidad y año."""
    from motor import isd
    d = json.loads((RAIZ / "laboratorio" / "datos.json").read_text(encoding="utf-8"))["hist_t"]
    for cc, a, b, rend in (("CAT", 2024, 3e6, None), ("VAL", 2016, 10e6, 0.01), ("MAD", 2023, 100e6, None)):
        l = ip.liquidar(ip.Contribuyente.tipo(b, a, rend), cc, a)
        v = d["IP"][f"{'sin' if rend is None else rend}|{int(b)}"][cc][str(a)]
        assert v[0] == pytest.approx(100 * l.ip_a_ingresar / b, abs=1e-4)
        assert v[1] == pytest.approx(100 * (l.ip_a_ingresar + l.itsgf_a_ingresar) / b, abs=1e-4)
    mad = d["IP"]["sin|10000000"]["MAD"]
    assert all(mad[str(a)] == [0, 0] for a in range(2011, 2022)) and mad["2022"][0] == 0 < mad["2022"][1]
    l = isd.liquidar(isd.Heredero(1e6, "II", 30), "AND", 2011)
    assert d["ISD"]["1000000"]["AND"]["2011"] == pytest.approx(100 * l.a_ingresar / 1e6, abs=1e-4)
    assert d["ISD"]["1000000"]["AND"]["2024"] == 0


def test_panel_rebaja_maxima_del_limite_conjunto(panel):
    """Rebaja máxima intermedia: entre las dos cotas, monótona y coherente con los extremos (0 % = sin límite)."""
    filas, lim = L.analizar(2024)
    r40 = panel["rmax40"]
    assert panel["rmax0"] == pytest.approx(lim["delta_central"], abs=0.5)
    assert abs(panel["rmax80"]) < 0.05                                      # 80 % es la norma vigente
    assert 0 < r40["inf"] < r40["central"] < r40["sup"] < panel["rmax0"]
    assert r40["central"] == pytest.approx((r40["inf"] + r40["sup"]) / 2)
    assert r40["sup"] == pytest.approx(0.5 * panel["rmax0"], rel=0.05)      # en proporción: la mitad de la rebaja
    assert "entre" in r40["nota"] and r40["salida"] == "40 %" and r40["desactivado"] is False
    assert panel["rmax_vig"]["desactivado"] is True and panel["rmax_vig"]["salida"] == "80 % (vigente)"
    # por encima del 80 %: se pierde recaudación, como mucho el exceso declarado que hoy no se absorbe (278 M€)
    assert panel["rmax90"]["sup"] == pytest.approx(0, abs=0.05) and -280 < panel["rmax90"]["inf"] < 0


def test_panel_elusion_con_limite_parcial(panel):
    """Con un tope del 40 % se cierra la mitad de la vía del límite: compensación × (1 − 0,926 × 0,5)."""
    from motor import banda_conductual as B
    c = B.compensacion()["subidas"]["agregada"]
    r = panel["resp_rmax40"]
    assert r["central"] == pytest.approx(r["mec"] * (1 + c * (1 - B.VIA_LIMITE * 0.5)), rel=1e-3)
    assert r["b"] == pytest.approx(r["mec"] * (1 + c), rel=1e-3)


def test_panel_elusion_por_defecto_e_historico_visible(panel):
    app = (RAIZ / "laboratorio" / "app.js").read_text(encoding="utf-8")
    html = (RAIZ / "laboratorio" / "cuerpo.html").read_text(encoding="utf-8")
    assert "resp: true" in app and 'data-v="resp" aria-pressed="true">Con elusión' in html
    assert 'href="#historico"' in html and "'historico'" in app.split("function ruta")[1][:300]
    assert "tipo medio" in panel["hist"]["titulo"] and "hereda" in panel["hist"]["titulo_isd"]
    assert 'href="documento.html"' in html



def test_historico_escalones_en_la_fecha_de_cada_norma():
    """Los escalones de normas que empezaron a regir con el año comenzado van en su fecha: el tipo simulado cambia de verdad
    ese año y, si hubo cambio de gobierno, la fecha cae en el periodo del gobierno que la aprobó."""
    d = json.loads((RAIZ / "laboratorio" / "datos.json").read_text(encoding="utf-8"))
    gob = lambda cc, t: next((p for p in d["gob"][cc] if p[0] <= t < p[1]), None)      # noqa: E731
    n, relevo = 0, {("IP", "ARA", 2015), ("IP", "ARA", 2023), ("IP", "AST", 2012), ("IP", "BAL", 2015), ("IP", "EXT", 2023),
                    ("ISD", "AND", 2019), ("ISD", "BAL", 2023), ("ISD", "CAN", 2023), ("ISD", "VAL", 2023)}
    for imp, por_cc in d["hist_normas"].items():
        for cc, anios in por_cc.items():
            for a, (f, norma, texto, _) in anios.items():
                a = int(a)
                assert a < f < a + 1 and texto.endswith(f"/{a}"), (imp, cc, a)
                if (imp, cc, a) in relevo:
                    assert gob(cc, f) is not gob(cc, a) and gob(cc, f)[0] > a, (imp, cc, a)
                series = d["hist_t"][imp].values()
                v = lambda s, y: s[cc][str(y)][0] if imp == "IP" else s[cc][str(y)]   # noqa: E731
                assert any(abs(v(s, a) - v(s, a - 1)) > 0.005 for s in series), (imp, cc, a)
                n += 1
    assert n == 43 and all(per[-1][1] == 2026.0 for per in d["gob"].values())
    fecha = lambda imp, cc, a: d["hist_normas"][imp][cc][str(a)][2]      # noqa: E731
    assert fecha("ISD", "AND", 2019) == "11/4/2019" and fecha("IP", "AND", 2022) == "22/9/2022"
    assert fecha("ISD", "CYL", 2021) == "9/5/2021" and d["hist_normas"]["ISD"]["VAL"]["2023"][3] == "28/5/2023"
    app = (RAIZ / "laboratorio" / "app.js").read_text(encoding="utf-8")
    assert "inicio(cc, a)" in app and "x(a + 0.5)" in app


def test_historico_itsgf_desde_su_entrada_en_vigor():
    """La Ley 38/2022 está en vigor desde el 29-12-2022: ni la línea vertical ni el ITSGF pueden empezar el 1 de enero."""
    d = json.loads((RAIZ / "laboratorio" / "datos.json").read_text(encoding="utf-8"))
    app = (RAIZ / "laboratorio" / "app.js").read_text(encoding="utf-8")
    assert d["hist_itsgf"][1] == "29/12/2022" and 2022.99 < d["hist_itsgf"][0] < 2023
    assert "xg = x(tg)" in app and "tramo(de, tg, soloIP(cc))" in app and "x(2022)" not in app


def test_tarifa_de_baleares_2014_completa():
    """Hacienda (2014, cap. IV): el último tramo de Baleares era el 2,5 % desde 10.909.915,99 €, como en 2011-2013."""
    cuota = lambda a: ip.liquidar(ip.Contribuyente.tipo(30e6, a, None), "BAL", a).ip_a_ingresar      # noqa: E731
    assert cuota(2014) == pytest.approx(cuota(2013), abs=1)


def test_panel_tramos_nuevos_por_debajo(panel):
    """Al subir el número de tramos, los tres del ITSGF vigente se mantienen y los nuevos van por debajo, con umbrales y
    tipos menores; al bajarlo, se quitan los de abajo."""
    vig = [[3.7, 1.7], [6.04799803, 2.1], [11.39599606, 3.5]]
    t = panel["tramos"]
    assert t["3"] == vig and t["2"] == vig[1:]
    for k in ("5", "8"):
        assert len(t[k]) == int(k) and t[k][-3:] == vig
        bajo = t[k][:-3]
        assert bajo[0][0] == 1 and all(a[0] < b[0] and a[1] < b[1] for a, b in zip(t[k], t[k][1:]))
        assert all(r[1] < 1.7 and r[0] < 3.7 for r in bajo)


def test_panel_ayudas_plegables_e_itsgf_en_historico():
    html = (RAIZ / "laboratorio" / "cuerpo.html").read_text(encoding="utf-8")
    app = (RAIZ / "laboratorio" / "app.js").read_text(encoding="utf-8")
    assert html.count('class="ayuda plegable"') == 8 and html.count("data-ancla=") == 8
    assert "p.plegable" in app and "'Más información'" in app and "aria-expanded" in app
    assert "H.imp === 'IP'" in app and 'class="itsgf"' in app and "Grandes Fortunas</text>" in app
    assert "para quitar o cambiar el tope" in app and "quien ya paga más no paga nada" not in app


def test_panel_tasa_zucman_con_bienes_exentos(panel):
    """Base de la tasa Zucman: el patrimonio total (base imponible + exentos). Fuente por defecto: los microdatos de la AEAT
    de 2023 (Alcázar, Cantó y García-Rodríguez, 2026: 538 personas y 190.700 M€ por encima de 100 M€; 14.902 y 506.600 M€
    por encima de 10 M€). Alternativa: la estadística agregada (cota baja), con los exentos de los 20 tramos de la DGT."""
    z = panel["zuc_total"]
    html = (RAIZ / "laboratorio" / "cuerpo.html").read_text(encoding="utf-8")
    assert 'id="p-zb"' not in html and 'id="p-zf"' in html and 'data-v="micro" aria-pressed="true"' in html
    d = json.loads((RAIZ / "laboratorio" / "datos.json").read_text(encoding="utf-8"))
    assert len(d["exentos"]) == len(d["pat_lim"]) == 20 and len(d["exentos_tit"]) == 20
    assert d["exentos_tit"][-1] == pytest.approx(75 / 123, abs=1e-3)              # más de 100 M€: 75 de 123 declarantes
    assert d["zuc_micro"]["puntos"] == [[1e7, 14902, 506.6e9, 0.002], [1e8, 538, 190.7e9, 0.0015]]
    v = z["vig|0.02|100000000.0"] if "vig|0.02|100000000.0" in z else z["vig|0.02|100000000"]
    assert v["zuc"] == pytest.approx(2871, abs=10) and min(v["rep"]) <= v["zuc"] <= max(v["rep"])
    assert z["agregado"] == pytest.approx(1062, abs=5)                              # cota baja (v2 Galicia DT 3.ª)
    us = [z[k] for k in sorted((k for k in z if k.startswith("u|")), key=lambda k: float(k[2:]))]
    assert us == sorted(us, reverse=True)                                           # más umbral, menos tasa
    for k, w in z.items():
        if isinstance(w, dict) and k.startswith("vig|"):
            sin = z[k.replace("vig|", "sin|")]
            assert sin["zuc"] < w["zuc"]                                            # sin límite se paga más Patrimonio
    assert "microdatos" in z["nota"] and "Alcázar" in z["nota"] and "5.200 M€" in z["nota"] and "no se suma" in z["nota"]
    assert "estadística agregada" in z["nota5"] and "cota baja" in z["nota_agr"]


def test_panel_tasa_zucman_diseno_y_fuentes(panel):
    """Se aplica a todo el patrimonio (Zucman) o solo al exceso sobre el umbral (Alcázar et al.); patrimonio de los
    microdatos, agregado (cota baja) o a precios de mercado (Observatorio Fiscal de la UE, solo desde 100 M€)."""
    z = panel["zuc_dis"]
    html = (RAIZ / "laboratorio" / "cuerpo.html").read_text(encoding="utf-8")
    assert 'id="p-zd"' in html and 'data-v="todo" aria-pressed="true"' in html and 'data-v="mercado"' in html
    d = json.loads((RAIZ / "laboratorio" / "datos.json").read_text(encoding="utf-8"))
    assert d["zuc_micro"]["mercado"] == {"u": 1e8, "w": round(1.55 * 185.7e9)}
    for lim in ("vig", "sin"):
        orden = [z[f"todo|{f}|{lim}"] for f in ("agregado", "micro", "mercado")]
        assert orden == sorted(orden)                                   # cota baja < microdatos < mercado
        for f in ("agregado", "micro", "mercado"):
            assert z[f"exceso|{f}|{lim}"] < z[f"todo|{f}|{lim}"]
            assert z[f"todo|{f}|sin"] < z[f"todo|{f}|vig"]
    assert z["todo|mercado|vig"] == pytest.approx(4814, abs=10) and z["exceso|micro|vig"] == pytest.approx(1795, abs=10)
    assert z["mercado50"] == pytest.approx(z["micro50"])                # Forbes solo da 100 M€: con 50 M€, microdatos
    assert "<details" in panel["zuc_total"]["nota"] and "<summary>" in panel["zuc_total"]["nota"]


def test_panel_ayudas_debajo_de_su_etiqueta():
    """El texto de cada botón «i» se coloca justo debajo de la etiqueta que lo lleva (o de su fila .cab)."""
    app = (RAIZ / "laboratorio" / "app.js").read_text(encoding="utf-8")
    assert "(a.closest('.cab') || a).insertAdjacentElement('afterend', p)" in app
    css = (RAIZ / "laboratorio" / "estilo.css").read_text(encoding="utf-8")
    assert ".seg.mini{display:inline-flex;flex-wrap:wrap" in css


def test_panel_irpf_y_patrimonio_no_se_suman(panel):
    """Subir el IRPF del ahorro (+2 puntos): una parte la pagan los declarantes del IP; con el límite conjunto vigente,
    quien está en el tope paga menos Patrimonio; sin límite, el Patrimonio no cambia; la tasa Zucman descuenta ese IRPF."""
    d = panel["irpf_ip"]
    assert 100 < d["vig"]["di"] < 1187                                    # parte del IRPF adicional, no todo
    assert d["vig"]["pat"] < -1                                           # el límite absorbe parte
    assert d["sin"]["pat"] == pytest.approx(panel["sin_limite"]["pat"][0] + panel["sin_limite"]["pat"][1], abs=0.5)
    assert d["zuc"] < d["zuc0"]                                           # la tasa descuenta el IRPF adicional
    assert "no se suman sin más" in d["nota"] and "tope del límite conjunto" in d["nota"]


def test_panel_quien_paga_por_grupos_de_riqueza(panel):
    """«Quién lo paga»: cada impuesto se reparte entero entre los grupos de riqueza de los adultos; el Patrimonio cae en
    el 1 % más rico (los declarantes son el 0,54 % de los adultos); la tasa Zucman, solo en el 0,01 %; el IRPF llega a
    todos los grupos; de Sucesiones solo se asigna la cúspide y el resto queda sin asignar."""
    d = json.loads((RAIZ / "laboratorio" / "datos.json").read_text(encoding="utf-8"))["qp"]
    assert d["adultos"] == 40021893 and d["n_ip"] == 216645
    assert 0.5 < d["rho_tra"] < d["rho_aho"] < 0.9 and d["ccaa_ip"] == pytest.approx(d["objetivo_meur"], rel=1e-3)
    e = d["eff"]                                   # EFF 2022: el ahorro, más ligado a la riqueza; la cúspide, mal recogida
    assert e["rho_tra"] < e["rho_aho"] and e["partes"]["ahorro"]["0.1"] > 2 * e["partes"]["general"]["0.1"]
    assert e["ip_meur"] < 0.5 * d["objetivo_meur"]
    assert d["partes"]["ahorro"]["0.1"] > d["partes"]["general"]["0.1"]
    q = panel["qp"]
    s = q["sin_limite"]
    assert sum(s["pat"]) == pytest.approx(s["tot"]["pat"], rel=1e-6) and s["tot"]["pat"] == pytest.approx(3448, abs=5)
    assert [round(x) for x in s["pat"][:3]] == [2348, 1076, 24] and all(abs(x) < 1e-6 for x in s["pat"][3:])
    assert s["umbrales"][0][1] == pytest.approx(17.6e6, rel=0.01) and s["umbrales"][1][1] == pytest.approx(2.6e6, rel=0.01)
    assert sum(q["deciles"]["pat"]) == pytest.approx(q["deciles"]["pat"][0], rel=1e-9)        # todo en el decil 10
    z = q["zucman"]
    assert z["pat"][0] == pytest.approx(sum(z["pat"]), rel=1e-6) and z["pat"][0] == pytest.approx(2871, abs=5)
    r = q["irpf_isd"]                                                     # piketty: 1 / 9 / 40 / 50 %
    assert sum(r["cap"]) == pytest.approx(r["tot"]["cap"], rel=1e-6) and all(x > 0 for x in r["cap"])
    assert sum(r["suc"]) + r["sinAsignar"] == pytest.approx(r["tot"]["suc"], rel=1e-6)
    assert r["suc"][0] > 0 and r["suc"][1:] == [0, 0, 0] and r["sinAsignar"] > 0
    assert "cópula gaussiana" in q["nota"] and "sin asignar" in q["nota"] and "<summary>" in q["nota"]


def test_quien_paga_csv_del_articulo():
    """datos/quien_paga.csv (herramientas/quien_paga.js): figura 5 de la propuesta del apartado 5.3."""
    import csv
    filas = list(csv.DictReader(open(RAIZ / "datos" / "quien_paga.csv", encoding="utf-8")))
    v = {(r["medida"], r["grupo"]): float(r["meur"]) for r in filas}
    assert round(v[("sin_limite", "0,01 % más rico")]) == 2311 and round(v[("sin_limite", "0,09 % siguiente")]) == 1077
    assert v[("zucman_2", "0,09 % siguiente")] == 0 and round(v[("zucman_2", "0,01 % más rico")]) == 2871
    assert all(v[(m, g)] == 0 for m, _ in v for g in ("9 % siguiente", "40 % siguiente", "50 % más pobre"))


def test_licencia_mit_y_casillas_iguales():
    """Licencia MIT en la raíz y casillas que no se encogen con el texto."""
    assert (RAIZ / "LICENSE").read_text(encoding="utf-8").startswith("MIT License")
    assert "licencia MIT" in (RAIZ / "README.md").read_text(encoding="utf-8")
    assert ".conm input{flex:none;width:16px;height:16px" in (RAIZ / "laboratorio" / "estilo.css").read_text(encoding="utf-8")


def test_quien_paga_por_defecto_1_9_40_50():
    """«Quién lo paga» se abre con los grupos 1 / 9 / 40 / 50 %, el primer botón del selector."""
    app = (RAIZ / "laboratorio" / "app.js").read_text(encoding="utf-8")
    cuerpo = (RAIZ / "laboratorio" / "cuerpo.html").read_text(encoding="utf-8")
    assert "qg: 'piketty'" in app
    sel = cuerpo.split('id="g-qg"')[1].split("</div>")[0]
    assert sel.index('data-v="piketty" aria-pressed="true"') < sel.index('data-v="cuspide" aria-pressed="false"')


def test_panel_aviso_de_quien_no_declara(panel):
    """Si la reforma grava por debajo del mínimo exento vigente, quien hoy no declara se estima con la EFF y se avisa."""
    n = panel["nodecl"]
    assert not n["defecto"] and "Estimado." in n["minimo"] and "Encuesta Financiera" in n["minimo"] and n["tabla"]
    # con la EFF: quien no declara no paga con la norma vigente y sí al bajar el mínimo exento 300.000 €
    assert n["nd0"] == 0 and 100 < n["nd"] < 0.5 * n["pat"]
    assert n["qp"][1] > 0 and sum(n["qp"]) == pytest.approx(n["pat"], rel=1e-6)   # el 9 % siguiente ya paga
    d = json.loads((RAIZ / "laboratorio" / "datos.json").read_text(encoding="utf-8"))
    assert 0.2 < d["nd"]["k"] < 0.6 and abs(d["nd"]["val_1_2"][0] / d["nd"]["val_1_2"][1] - 1) < 0.15
    assert len({len(v) for v in d["pat_nd"].values()}) == 1                        # mismas franjas en todas


def test_eff_renta_riqueza():
    """datos/eff_renta_riqueza.csv (motor.eff_renta_riqueza, EFF 2022): parte de cada renta del 1, 10 y 50 % más rico."""
    import csv
    v = {(r["base"], r["medida"]): float(r["valor"]) for r in csv.DictReader(open(RAIZ / "datos" / "eff_renta_riqueza.csv", encoding="utf-8"))}
    for b in ("general", "ahorro"):
        assert 0 < v[(b, "parte_top_0.01")] < v[(b, "parte_top_0.1")] < v[(b, "parte_top_0.5")] < 1
    assert v[("ahorro", "parte_top_0.1")] > v[("general", "parte_top_0.1")]


def test_patrimonio_en_cuatro_subbloques_y_zucman_plegada():
    """Patrimonio: límite conjunto, Grandes Fortunas, tasa Zucman y normas autonómicas, en ese orden y separados; las
    opciones de la tasa Zucman (umbral, base y fuente) solo se ven con tasa."""
    html = (RAIZ / "laboratorio" / "cuerpo.html").read_text(encoding="utf-8")
    pat = html.split('id="g-pat"')[1].split('id="g-suc"')[0]
    t = [x.split("</h4>")[0].split(">")[-1] for x in pat.split('class="subt"')[1:]]
    assert t == ["Límite conjunto con el IRPF", "Impuesto Temporal de Solidaridad de las Grandes Fortunas", "Tasa Zucman",
                 "Normas autonómicas"]
    assert pat.count('<section class="sub"') == 4 and 'id="p-zt-opc" hidden' in pat
    assert pat.index('id="p-zt-opc"') < pat.index('id="p-zu"') < pat.index('id="p-zf"')
    app = (RAIZ / "laboratorio" / "app.js").read_text(encoding="utf-8")
    assert "$('p-zt-opc').hidden = !T;" in app
    css = (RAIZ / "laboratorio" / "estilo.css").read_text(encoding="utf-8")
    assert ".subt{" in css and "text-transform:uppercase" in css.split(".subt{")[1].split("}")[0]
    assert "text-transform:none" in css.split(".sub label,.sub .etq{")[1].split("}")[0]


# --------------------------------------------------------------------------- Fase 1.3: Microdatos IEF 2023 + Legacy
def test_panel_fase13_conmutador_y_copia_legacy(panel):
    """Por defecto el panel abre en modo Microdatos IEF (2023), ofrece el conmutador en vivo con Legacy (EFF + cópula)
    y conserva congelada la versión v2 en laboratorio/legacy.html enlazada desde «Método y límites»."""
    html = (RAIZ / "laboratorio" / "cuerpo.html").read_text(encoding="utf-8")
    app = (RAIZ / "laboratorio" / "app.js").read_text(encoding="utf-8")
    assert panel["ief"]["defecto_dist"] == "ief" and "dist: 'ief'" in app
    assert 'id="g-dist"' in html and 'data-v="ief" aria-pressed="true"' in html and 'data-v="legacy" aria-pressed="false"' in html
    assert 'href="legacy.html"' in html and (RAIZ / "laboratorio" / "legacy.html").exists()


def test_panel_fase13_ief_quien_paga_y_no_declarantes(panel):
    """Con Microdatos IEF 2023: la matriz empírica conserva totales en piketty/cuspide/deciles, corrige el sesgo de la
    cópula en la mitad más pobre (trabajo) y los no declarantes por CCAA + Módulo Inmobiliario dan 0 bajo norma vigente."""
    x = panel["ief"]
    for clave, imp in (("aho_piketty", "cap"), ("aho_cuspide", "cap"), ("aho_deciles", "cap"),
                       ("tra_piketty", "tra"), ("tra_deciles", "tra")):
        assert sum(x[clave][imp]) == pytest.approx(x[clave]["tot"][imp], rel=1e-6), clave
        assert all(v >= -1e-9 for v in x[clave][imp]), clave
    # En +1 pt trabajo, la mitad más pobre en riqueza paga >20 % (25,9 % real vs 14,1 % con la cópula)
    tra_pct = [100 * v / x["tra_piketty"]["tot"]["tra"] for v in x["tra_piketty"]["tra"]]
    assert 20 < tra_pct[3] < 32 and 4 < tra_pct[0] < 10
    # En +2 pt ahorro, el 1 % más rico paga ~42,6 % y el 0,1 % más rico (0,01 + 0,09) supera el 20 %
    aho_pct = [100 * v / x["aho_piketty"]["tot"]["cap"] for v in x["aho_piketty"]["cap"]]
    aho_top01 = 100 * (x["aho_cuspide"]["cap"][0] + x["aho_cuspide"]["cap"][1]) / x["aho_cuspide"]["tot"]["cap"]
    assert 38 < aho_pct[0] < 48 and aho_top01 > 20
    assert "Microdatos IEF 2023" in x["qp_nota"] and "Sin cópula gaussiana" in x["qp_nota"]
    # No declarantes IEF 2023 por CCAA + Módulo Inmobiliario
    assert x["nd0"] == 0
    m = x["min300"]
    assert 120 < m["nd"] < 200 and m["pat"] > 500 and m["qp"][1] > 100
    assert sum(m["qp"]) == pytest.approx(m["pat"], rel=1e-6)
    assert "Panel de Hogares IEF" in m["nota"] and "Módulo Inmobiliario" in m["nota"]


def test_panel_fase13_ief_zucman_e_interaccion_irpf(panel):
    """Con IRPF observado de declarantes M714 en IEF 2023 (0,237 % en >= 100 M€), la tasa Zucman 2 % desde 100 M€ sube
    de 2.871 M€ (Legacy) a ~3.076 M€, y la interacción IRPF-IP refleja la cuota real de M714 en el ahorro."""
    z = panel["ief"]["zuc"]
    assert z["irpf_pct"] == pytest.approx(0.2371, abs=0.005)
    assert z["micro_vig"] == pytest.approx(3076, abs=10)
    assert z["micro_sin"] == pytest.approx(2119, abs=10)
    assert z["agr_vig"] == pytest.approx(1093, abs=10)
    assert z["mkt_vig"] == pytest.approx(5019, abs=10)
    assert z["agr_vig"] < z["micro_vig"] < z["mkt_vig"] and z["micro_sin"] < z["micro_vig"]
    assert "Panel de Hogares IEF" in z["nota"] and "IRPF observado" in z["nota"]
    ii = panel["ief"]["irpf_ip"]
    assert 300 < ii["di"] < 500 and ii["pat"] < -40 and ii["zuc"] < ii["zuc0"]


def test_panel_fase12_sucesiones_ief_elimina_sin_asignar(panel):
    """Fase 1.2: en modo Microdatos IEF (2023), la matriz empírica causante-heredero reparte todo el mínimo estatal de
    Sucesiones entre grupos de riqueza (sinAsignar === 0 en piketty, cuspide y deciles), mientras que Legacy conserva
    intacta la aproximación previa con «Sin asignar» y ambos modos producen exactamente la misma recaudación total."""
    x = panel["ief"]
    tot_ref = x["suc_piketty"]["tot"]["suc"]
    assert tot_ref == pytest.approx(x["suc_legacy_piketty"]["tot"]["suc"], rel=1e-9)
    for clave in ("suc_piketty", "suc_cuspide", "suc_deciles"):
        q = x[clave]
        assert q["sinAsignar"] == 0, clave
        assert sum(q["suc"]) == pytest.approx(tot_ref, rel=1e-6), clave
        assert all(v >= 0 for v in q["suc"]), clave
    assert "Sin asignar" not in x["suc_html"]
    assert "Sucesiones (Microdatos IEF 2023)" in x["qp_nota"] and "sin barra «Sin asignar»" in x["qp_nota"]
    # Concentración realista en 1 / 9 / 40 / 50 %: el 1 % más rico ~34,5 %, el 10 % ~68,1 %, 50 % más pobre ~5,1 %
    pct = [100 * v / tot_ref for v in x["suc_piketty"]["suc"]]
    assert 30 < pct[0] < 40 and 63 < pct[0] + pct[1] < 73 and 2 < pct[3] < 10
    # Modo Legacy intacto: sigue dejando >7.000 M€ sin asignar
    leg = x["suc_legacy_piketty"]
    assert leg["sinAsignar"] > 7000 and sum(leg["suc"]) + leg["sinAsignar"] == pytest.approx(tot_ref, rel=1e-6)


def test_panel_sucesiones_deflactacion_ipc_y_minimo_exento(panel):
    """Las dos nuevas palancas del mínimo estatal de Sucesiones (deflactación al IPC 2000–2023 y mínimo exento estatal
    adicional, 0 € por defecto) reducen la recaudación de forma monótona, concentran más la carga arriba y mantienen
    sinAsignar === 0 en modo IEF 2023."""
    x = panel["ief"]
    tot_ref = x["suc_piketty"]["tot"]["suc"]
    d_def = x["suc_deflactado"]
    d_200 = x["suc_min200"]
    d_1m = x["suc_min1000"]
    assert 0 < d_1m["tot"] < d_200["tot"] < tot_ref
    assert 0 < d_def["tot"] < tot_ref
    assert 0 < x["suc_ambos"] < min(d_def["tot"], d_200["tot"])
    # Al deflactar por ×1,7337, el último umbral (797.555 €) pasa a ~1.382.721 € y la reducción por parentesco pasa de
    # 15.957 € a 27.664 € (rebajando el suelo del 100 % de ~8.948 M€ a ~6.950 M€, unos −570 M€ extra frente a solo tramos)
    assert "1.382.721" in d_def["tabla"] and "13.858" in d_def["tabla"]
    assert "15.957 €" in x["suc_red_nom"] and "500.000 €" in x["suc_red_nom"]
    assert "27.664 €" in d_def["nota_red"] and "13.858 €" in d_def["nota_red"] and "500.000 €" in d_def["nota_red"]
    assert d_def["tot"] == pytest.approx(6950, abs=15)
    assert d_200["salida"] == "200.000 €"
    # Sigue sin haber «Sin asignar» y el mínimo exento de 1 M€ concentra la carga en la cúspide
    for bloque in (d_def, d_200, d_1m):
        assert bloque["qp"]["sinAsignar"] == 0
        assert sum(bloque["qp"]["suc"]) == pytest.approx(bloque["tot"], rel=1e-6)
    top1_base = x["suc_piketty"]["suc"][0] / tot_ref
    top1_1m = d_1m["qp"]["suc"][0] / d_1m["tot"]
    assert top1_1m > top1_base + 0.20
