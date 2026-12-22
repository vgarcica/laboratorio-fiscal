"""Genera laboratorio/datos.json para el laboratorio v2.

  python3 herramientas/generar_laboratorio.py && python3 herramientas/montar_laboratorio.py

Contenido: rejillas de la calculadora; distribución calibrada del IP por CCAA (2024) para el configurador;
casos agregados del ISD (2023); base del ahorro del IRPF (2024); arquetipos; histórico de recaudación relativa
y periodos de gobierno. Todo sale del motor y de datos/, sin cifras escritas a mano salvo los gobiernos.
"""
import csv, json, math, sys
from collections import defaultdict
sys.path.insert(0, '.')
from motor import ip, irpf, isd, ponderar as P
try:
    from motor import sucesiones_plantilla as SP
except ImportError:            # versión reducida sin el modelo de Sucesiones
    SP = None
from motor import limite_conjunto as LC, armonizacion as AR, ahorro_agregado as AH, trabajo_agregado as TR

CC = list(ip.NOMBRES)
ANIOS = list(range(2011, 2027))
ANIO_IP, ANIO_ISD, ANIO_IRPF = 2024, 2023, 2024
out = dict(nombres=ip.NOMBRES, ccaa=CC, anios=ANIOS, anio_ip=ANIO_IP, anio_isd=ANIO_ISD, anio_irpf=ANIO_IRPF)

# ---------- 1. Calculadora
Pg = [round(3e5 * (2e8 / 3e5) ** (i / 63), -3) for i in range(64)]
REND = [None, 0.01, 0.03]
Bg = [round(2e4 * (1e7 / 2e4) ** (i / 47), -3) for i in range(48)]
GR = [("II", 50), ("III", 60)]
out.update(P=Pg, B=Bg, ip={}, isd={})
for cc in CC:
    out["ip"][cc], out["isd"][cc] = {}, {}
    for a in ANIOS:
        filas = []
        for r in REND:
            ls = [ip.liquidar(ip.Contribuyente.tipo(p, a, r), cc, a) for p in Pg]
            filas.append([[round(l.ip_a_ingresar) for l in ls], [round(l.itsgf_a_ingresar) for l in ls]])
        out["ip"][cc][a] = filas
        out["isd"][cc][a] = [[round(isd.liquidar(isd.Heredero(b, g, e, 0, 0), cc, a).a_ingresar) for b in Bg] for g, e in GR]

# ---------- 2. Patrimonio: distribución calibrada 2024 y liquidación vigente por punto
tramos, obs = P.cargar()
pr = P.preparar(tramos, obs, 2022, "MAD")
lo, hi = 1.0, 3.0
for _ in range(40):
    P.MU = (lo + hi) / 2
    if P.simular(pr["reg"], 2022, pr["n"], pr["pts"], pr["w"])["itsgf"] > P.ITSGF_MAD_2022:
        lo = P.MU
    else:
        hi = P.MU
out["mu"] = round(P.MU, 4)
est = ip.estado()["itsgf"]
out["itsgf_vigente"] = dict(minimo=est["minimo_exento"], filas=[[f[0], f[2]] for f in ip.tarifa_itsgf().filas]
                            if hasattr(ip.tarifa_itsgf(), "filas") else None)
out["pat"] = {}
for cc in CC:
    pr = P.preparar(tramos, obs, ANIO_IP, cc)
    reg, pts = pr["reg"], []
    for (_, m, f), w in zip(pr["pts"], pr["w"]):
        n = pr["n"] * w
        c = ip.Contribuyente(m)
        ci = reg.tarifa.cuota(max(0.0, m - reg.minimo_exento))
        tl = ci * (1 - f)
        g_tl = ip._itsgf_tras_limite(c, ANIO_IP, tl)[1] * (1 - min(0.8, P.MU * f))
        b = min(tl, ip._bonificacion(reg.bonificacion, c, ANIO_IP, tl, g_tl))
        g_pagar = max(0.0, g_tl - (tl - b))
        # [n, base, fracción absorbida por el límite, cuota CCAA tras límite, cuota CCAA sin límite, hoy CCAA, hoy Estado]
        pts.append([round(n, 2), round(m), round(f, 4), round(tl, 1), round(ci, 1), round(tl - b, 1), round(g_pagar, 1)])
    out.setdefault("bonif", {})[cc] = reg.bonificacion
    # norma propia de la comunidad, para las palancas autonómicas: mínimo exento y tarifa [[desde €, tipo]]
    out.setdefault("reg", {})[cc] = dict(min=reg.minimo_exento, filas=[[f[0], f[2]] for f in reg.tarifa.filas])
    out["pat"][cc] = pts
# límite inferior de cada tramo de base (€), en el orden de los puntos: para el umbral de la tasa Zucman
out["pat_lim"] = [round(desde * 1000) for (a, desde), v in sorted(tramos.items())
                  if a == min(ANIO_IP, 2022) and "bi" in v and v["bi"][0] > 0]
assert len(out["pat_lim"]) == len(next(iter(out["pat"].values())))
# Bienes exentos por tramo de base imponible (AEAT, Estadística por partidas 2024, partida D12 «Total bienes y derechos
# exentos», y partida 025 «Base imponible»; todo el territorio de la AEAT). La tasa Zucman grava el patrimonio total, con
# los exentos (sobre todo, participaciones en la empresa familiar): [[desde (€ de base), exentos / base imponible]].
def _tramos_aeat(fichero):
    import html as _h, re as _re
    t = _h.unescape(_re.sub(r"<[^>]+>", "|", open(fichero, encoding="utf-8", errors="ignore").read()))
    t = _re.sub(r"\s+", " ", _re.sub(r"\|\s*\|+", "|", t))
    filas = _re.findall(r"\|(Hasta 36|[\d.]+-[\d.]+|M\S+s 30\.050)\|([\d.]+)\|[\d,]+\|([\d.]+)\|[\d,]+\|(-?[\d.]+)\|", t)
    assert len(filas) == 10, fichero
    desde = lambda e: 0 if e.startswith("Hasta") else float(e.split("-")[0].replace(".", "")) * 1000 if "-" in e else 30_050_000
    return [(desde(e), float(imp.replace(".", ""))) for e, _, _, imp in filas]
_bi = _tramos_aeat("fuentes/estadisticas/aeat_html/AEAT_2024_tramos_bi.html")
_ex = _tramos_aeat("fuentes/estadisticas/aeat_html/AEAT_2024_exentos_tramos_bi.html")
_aeat = [(d, e / b) for (d, b), (_, e) in zip(_bi, _ex) if d >= 300_000]       # [(desde €, exentos / base)], 2024
# Reparto fino: cuadro 5 del libro de la DGT de 2022 (exenciones por los 20 tramos de base imponible, los mismos del
# panel; vivienda habitual, bienes afectos, acciones negociadas y no negociadas). Las celdas en secreto estadístico se
# recuperan: bienes afectos de 75-100 y más de 100 M€, por diferencia con el total, repartida según la base; acciones
# negociadas de más de 100 M€, el 37,8 % del total que da el texto del libro, y las de 75-100 M€, por diferencia.
def _exentos_dgt_2022():
    import re as _re
    t = open("fuentes/estadisticas/libros_ip_pdf/Libro_IP_2022.txt", encoding="utf-8").read()
    t = t[t.index("EXENCIONES SEGÚN TRAMOS DE BASE IMPONIBLE. IP 2022"):]
    t = t[:t.index("(*) La exención se establece")]
    num = lambda x: None if x == "s.e." else float(x.replace(".", "").replace(",", "."))   # noqa: E731
    filas = []
    for l in t.splitlines():
        m = _re.match(r"\s*(Menor o igual a 700|[\d.]+-[\d.]+|Más de 100\.000|Total)\s+(.*)$", l)
        if m:
            v = m.group(2).split()
            assert len(v) == 8, l
            filas.append((m.group(1), [num(x) for x in v[1::2]], num(v[6])))   # importes (M€); titulares de no cotizadas
    assert len(filas) == 21 and filas[-1][0] == "Total"
    tot = filas[-1][1]; filas = filas[:-1]
    bi22 = [v["bi"][1] for (a, _), v in sorted(tramos.items()) if a == 2022 and "bi" in v and v["bi"][0] > 0]
    n22 = [v["bi"][0] for (a, _), v in sorted(tramos.items()) if a == 2022 and "bi" in v and v["bi"][0] > 0]
    assert len(bi22) == 20
    global _titulares
    _titulares = [min(1.0, f[2] / n) for f, n in zip(filas, n22)]
    resto_af = tot[1] - sum(f[1][1] for f in filas if f[1][1] is not None)
    neg100 = 0.378 * tot[2]; resto_neg = tot[2] - neg100 - sum(f[1][2] for f in filas if f[1][2] is not None)
    out = []
    for i, (et, v, _) in enumerate(filas):
        if v[1] is None: v[1] = resto_af * bi22[i] / (bi22[18] + bi22[19])
        if v[2] is None: v[2] = neg100 if i == 19 else resto_neg
        out.append(sum(v))
    return out, bi22
_ex22, _bi22 = _exentos_dgt_2022()
# nivel de 2024: en cada tramo de la AEAT, la proporción de 2024; dentro de él, el reparto de 2022 entre los tramos de la DGT
_tramo_aeat = lambda d: max(k for k, (a, _) in enumerate(_aeat) if d >= a or k == 0)    # noqa: E731
_lims = out["pat_lim"]
_k = [_tramo_aeat(d) for d in _lims]
_f = {k: _aeat[k][1] / (sum(e for e, kk in zip(_ex22, _k) if kk == k) / sum(b for b, kk in zip(_bi22, _k) if kk == k)) for k in set(_k)}
out["exentos"] = [round(e / b * _f[k], 4) for e, b, k in zip(_ex22, _bi22, _k)]       # uno por tramo de out["pat_lim"]
# Los exentos no se reparten por igual: casi todo son participaciones no cotizadas, que solo tiene una parte de cada
# tramo (DGT 2022: declarantes con esa exención / declarantes del tramo). La tasa Zucman se calcula aparte para los
# titulares, que concentran los exentos del tramo, y para el resto, sin exentos.
out["exentos_tit"] = [round(x, 4) for x in _titulares]
print("bienes exentos / base imponible por tramo (DGT 2022, nivel AEAT 2024):", list(zip(_lims, out["exentos"])))
print("parte de cada tramo con participaciones no cotizadas exentas (DGT 2022):", list(zip(_lims, out["exentos_tit"])))
# Grandes patrimonios según los microdatos de la AEAT (Panel de Hogares de 2023, módulo del IP; patrimonio total con los
# exentos, a valores fiscales): Alcázar, Cantó y García-Rodríguez (2026), «Un tope a la riqueza para España», the Wealth
# Cap Project, apartado 6.1. [umbral €, personas, patrimonio neto total €, IP + ITSGF pagado / patrimonio]
out["zuc_micro"] = dict(anio=2023, puntos=[[1e7, 14902, 506.6e9, 0.0020], [1e8, 538, 190.7e9, 0.0015]],
                        # Observatorio Fiscal de la UE (Parrinello, Varaschin y Zucman, 2025, cuadro 1): 27 milmillonarios
                        # de Forbes con 185.700 M€; multiplicador de 1,55 para pasar a los de más de 100 M€
                        mercado=dict(u=1e8, w=round(1.55 * 185.7e9)))
# tarifa y mínimo estatales del IP: suelo de la armonización completa (la mayor entre la cuota propia y la estatal)
out["reg_est"] = dict(min=ip.minimo_exento_estatal(ANIO_IP), filas=[[f[0], f[2]] for f in ip.tarifa_ip_estatal(ANIO_IP).filas])

# ---------- 3. Arquetipos (supuestos ilustrativos). El IRPF sale de motor.irpf: escala autonómica de cada
# comunidad sobre la renta general (salario) y escala del ahorro sobre el rendimiento del patrimonio.
# Salario del trabajador de clase media: base liquidable general media de los declarantes de 2024 (AEAT, total
# nacional); si no están descargadas las tablas, 0 y se avisa.
try:
    _bl = AH.cargar(ANIO_IRPF, ("bl_general",))["TOT"]["bl_general"]["total"]
    SALARIO_MEDIO = round(_bl[2] / _bl[1], -2)
except AH.FaltanDatos:
    SALARIO_MEDIO = 0
    print("AVISO: sin tablas de la base general; el trabajador de clase media queda sin salario")
out["salario_medio"] = SALARIO_MEDIO
# Nombres sistemáticos: tamaño del patrimonio · perfil de renta (asalariado, directivo, renta normal, renta minimizada)
ARQ = [("Clase media · asalariado", 1e5, 0.01, SALARIO_MEDIO), ("Patrimonio alto · renta normal", 1.5e6, 0.03, 40_000),
       ("Patrimonio muy alto · directivo", 5e6, 0.02, 150_000), ("Patrimonio muy alto · renta normal", 5e6, 0.03, 0),
       ("Gran patrimonio · renta normal", 30e6, 0.03, 100_000), ("Gran patrimonio · renta minimizada", 30e6, 0.003, 0),
       ("Gran fortuna · renta minimizada", 150e6, 0.002, 0), ("Milmillonario · renta minimizada", 1e9, 0.001, 0)]
out["arq_def"] = [dict(nombre=n, patrimonio=w, rend=r, general=g) for n, w, r, g in ARQ]
out["arq"] = {}
for cc in CC:
    reg, filas = ip.regimen(cc, ANIO_IP), []
    for _, w, r, g in ARQ:
        c = ip.Contribuyente.tipo(w, ANIO_IP, r, ccaa=cc, renta_general=g)
        l = ip.liquidar(c, cc, ANIO_IP)
        ci = l.ip_cuota_integra
        tl = ci - l.ip_reduccion_limite
        filas.append([round(c.bi_irpf), round(c.cuota_irpf), round(l.ip_a_ingresar), round(l.itsgf_a_ingresar), round(tl), round(ci),
                      round(r * w)])
    # [renta total, IRPF, hoy CCAA, hoy Estado, cuota CCAA tras límite, cuota CCAA sin límite, renta del ahorro]
    out["arq"][cc] = filas
out["limite"] = dict(pct=est["limite_conjunto"]["pct_base_irpf"], red_max=est["limite_conjunto"]["reduccion_maxima"])
# Exceso sobre el límite que el tope del 80 % no deja absorber (AEAT 2024: exceso declarado − reducción efectiva), M€.
# Acota cuánto más se reduciría la cuota si la reducción máxima subiera por encima del 80 %.
out["exceso_libre"] = {cc: round(max(0.0, obs[(ANIO_IP, cc)]["exceso_limite"][1] - (obs[(ANIO_IP, cc)]["ci"][1]
                                                                                 - obs[(ANIO_IP, cc)]["ci_ajustada"][1])), 2)
                       for cc in CC}

# Cuota íntegra del IRPF que declaran los contribuyentes del IP de cada comunidad (AEAT 2024, casilla 034 del límite
# conjunto), M€. Para estimar la tasa Zucman, que cuenta el IRPF: no se publica por tramo de patrimonio.
out["irpf_ip"] = {r["ccaa"]: round(float(r["importe_meur"]), 2) for r in csv.DictReader(open("datos/ip_ccaa.csv", encoding="utf-8"))
                  if r["anio"] == str(ANIO_IP) and r["variable"] == "cuota_irpf" and r["ccaa"] in CC}
# Base imponible del IRPF (general más ahorro) de los mismos declarantes (AEAT 2024, casilla 030), M€: para llevar a ellos
# los cambios del IRPF del configurador, que interactúan con el límite conjunto y con la tasa Zucman.
out["irpf_ip_bi"] = {r["ccaa"]: round(float(r["importe_meur"]), 2) for r in csv.DictReader(open("datos/ip_ccaa.csv", encoding="utf-8"))
                     if r["anio"] == str(ANIO_IP) and r["variable"] == "bi_irpf" and r["ccaa"] in CC}

# ---------- 3 bis'. Respuesta de los contribuyentes en el Patrimonio (motor.banda_conductual)
from motor import banda_conductual as BC
_c = BC.compensacion()
out["resp"] = {k: {x: round(v[x], 4) for x in ("agregada", "b_lo", "b_hi")} | {"n": v["n"]} for k, v in _c.items()}
out["resp"]["via_limite"] = BC.VIA_LIMITE

# ---------- 3 bis. Cotas del límite conjunto y armonización completa (motor.limite_conjunto, motor.armonizacion)
_, _s = LC.analizar(ANIO_IP, tramos, obs)
out["lim_cotas"] = dict(central=round(_s["delta_central"]), anclado=round(_s["delta_anclado"]),
                        inf=round(_s["cota_inf"]), sup=round(_s["cota_sup"]))
_, _a = AR.analizar(ANIO_IP, tramos, obs)
out["armonizacion"] = {k: round(_a[k], 1) for k in ("sin_bonif_ccaa", "arm_ccaa_min", "arm_ccaa_max", "arm_estado_max",
                                                    "arm_sin_limite_ccaa", "arm_sin_limite_estado")}

# ---------- 3 ter. IRPF del ahorro: distribución calibrada a la cuota declarada (motor.ahorro_agregado)
try:
    _, _res, _nac = AH.analizar(ANIO_IRPF)
    out["aho"] = {cc: [[round(w, 4), round(x, 1)] for w, x in AH.puntos(_res[cc]["cal"]) if w * x > 0] for cc in CC}
    out["aho_vig"] = [[d, round(100 * t, 4)] for d, t in AH.escala_total(ANIO_IRPF)]
    out["aho_obs"] = round(sum(r["cuota_obs"] for r in _res.values()), 1)
except AH.FaltanDatos as e:
    out["aho"], out["aho_falta"] = None, str(e)
    out["aho_vig"] = [[d, round(100 * t, 4)] for d, t in AH.escala_total(ANIO_IRPF)]

# ---------- 3 quater. IRPF de la base general: distribución y mínimos calibrados (motor.trabajo_agregado)
out["tra_vig"] = [[f[0], round(100 * f[2], 4)] for f in irpf.escala_general_estatal(ANIO_IRPF).filas]
out["minimo"] = irpf.minimo_contribuyente(ANIO_IRPF)
# escalas autonómicas de la base general (suelo autonómico del configurador del trabajo)
out["tra_aut"] = {cc: [[f[0], round(100 * f[2], 4)] for f in irpf.escala_general_autonomica(cc, ANIO_IRPF).filas] for cc in CC}
try:
    _tr = TR.analizar(ANIO_IRPF)
    out["tra"] = {cc: [[round(w, 4), round(x, 1), round(m, 1)] for w, x, m in TR.puntos(_tr[cc]["cal"]) if w * x > 0]
                  for cc in CC}
    out["tra_err"] = [round(100 * e, 2) for e in TR.errores(_tr)]
except AH.FaltanDatos as e:
    out["tra"], out["tra_falta"] = None, str(e)

# ---------- 3 sexies. Patrimonio de quien no declara (motor.eff_patrimonio, EFF 2022)
# La estadística del IP solo recoge a los obligados a declarar. Por debajo de 700.000 € de base (el primer tramo de la
# distribución) se añaden los adultos que no declaran, con la base aproximada de la EFF (datos/eff_base_ip.csv). El
# nivel se ajusta con un factor k sobre la base de la EFF (valor de mercado frente a valor fiscal, 2022 frente a 2024)
# que iguala los adultos de 0,7 a 1 M€ a los declarantes de esos tramos en 2024; se comprueba con los de 1 a 2 M€. Se
# reparten entre comunidades como sus declarantes de 0,7 a 1 M€; en cada una solo cuentan por debajo de su mínimo exento
# vigente (por encima, ya declaran) y se les restan los declarantes del primer tramo que quedan por debajo. Vigente: no pagan; con una reforma que baje el mínimo exento o el primer tramo
# estatal, sí. Es una aproximación: la EFF no trae la comunidad ni la base imponible del impuesto.
def _no_declarantes():
    from scipy.optimize import brentq
    H = [(float(r["desde"]), float(r["hasta"]), float(r["adultos"]), float(r["base_media"]))
         for r in csv.DictReader(open("datos/eff_base_ip.csv", encoding="utf-8"))]
    lim = out["pat_lim"]; i07, i1, i2 = lim.index(700000), lim.index(1000000), lim.index(2000000)
    dec = lambda a, b: sum(out["pat"][cc][i][0] for cc in CC for i in range(a, b))    # noqa: E731
    def entre(k, t0, t1):                                   # adultos y base de la EFF (× k) entre t0 y t1
        n = sb = 0.0
        for a, b, w, m in H:
            lo, hi = k * a, k * b
            o0, o1 = max(lo, t0), min(hi, t1)
            if hi > lo and o1 > o0:
                fr = (o1 - o0) / (hi - lo); n += w * fr; sb += w * fr * (o0 + o1) / 2 if b > a and a > 0 else w * fr * k * m
        return n, sb
    k = brentq(lambda k: entre(k, 7e5, 1e6)[0] - dec(i07, i1), 0.05, 3)
    bordes = list(range(0, 700001, 50000))
    nac = [entre(k, bordes[j], bordes[j + 1]) for j in range(len(bordes) - 1)]
    cuota = {cc: sum(out["pat"][cc][i][0] for i in range(i07, i1)) for cc in CC}; tc = sum(cuota.values())
    res = {}
    for cc in CC:
        pts = [[n * cuota[cc] / tc, sb / n if n else 0] for n, sb in nac]
        # por encima del mínimo exento vigente de la comunidad hay cuota y obligación de declarar: ya están en la
        # estadística; por debajo, se restan los declarantes del primer tramo que no caben por encima del mínimo
        mn = out["reg"][cc]["min"]
        arriba = sum(x[0] for j, x in enumerate(pts) if bordes[j] >= mn)
        for j, x in enumerate(pts):
            if bordes[j] >= mn:
                x[0] = 0.0
        quitar = max(0.0, out["pat"][cc][0][0] - arriba)
        for x in reversed(pts):
            q_ = min(quitar, x[0]); x[0] -= q_; quitar -= q_
        res[cc] = [[round(n, 1), round(m)] for n, m in pts]       # todas las franjas: mismo orden en todas
    return dict(k=round(k, 4), bordes=bordes, n=round(sum(x[0] for v in res.values() for x in v)),
                val_1_2=[round(entre(k, 1e6, 2e6)[0]), round(dec(i1, i2))]), res
out["nd"], out["pat_nd"] = _no_declarantes()
print("no declarantes (EFF):", out["nd"])

# ---------- 3 quinquies. Quién paga por grupos de riqueza de los adultos
# Adultos (18 o más) de las 15 comunidades a 1/1/2025 (INE, tabla 56940): definen el 1 %, el 0,1 % y el 0,01 %.
_adultos = sum(int(r["poblacion_18_o_mas"]) for r in csv.DictReader(open("datos/poblacion_adulta_ccaa.csv", encoding="utf-8")))
# IRPF: no hay datos fiscales conjuntos de renta y riqueza. Regla aproximada (solo para el panel): cópula gaussiana
# entre el puesto en riqueza y el puesto en renta de los adultos, con una correlación para la base general y otra para la
# del ahorro. La EFF 2022 (motor.eff_renta_riqueza, datos/eff_renta_riqueza.csv) da la parte de cada renta que tiene el
# 10 % más rico; calibradas solo con ella, las correlaciones dejan a los declarantes del Patrimonio con mucha menos base
# del IRPF de la que publica la AEAT (la encuesta recoge mal la cúspide). Por eso de la EFF se toma solo la diferencia
# entre las dos bases (en la escala z de Fisher), y el nivel se fija con el dato fiscal: los declarantes del Patrimonio
# (los más ricos: tantos como declaran) declaran la base del IRPF que publica la AEAT para ellos (2024: casilla 030 por
# comunidad, más la parte de ganancias del ahorro de la casilla 032, nacional, en la misma proporción).
def _calibrar_rho():
    from scipy.stats import norm
    from scipy.optimize import brentq
    import numpy as np
    n_ip = sum(p[0] for cc in CC for p in out["pat"][cc])
    q = n_ip / _adultos
    b030 = sum(out["irpf_ip_bi"][cc] for cc in CC) * 1e6
    objetivo = b030 * (1 + 7_558_157_530 / 36_754_259_139)          # AEAT 2024, resumen nacional: casillas 032 y 030
    def puntos(dist):
        pts = sorted((x[1], x[0]) for cc in CC for x in dist[cc])
        w = np.array([p[1] for p in pts]); b = np.array([p[0] for p in pts])
        ceros = max(0.0, _adultos - w.sum())
        v = (ceros + np.cumsum(w) - w / 2) / _adultos
        return w, b, norm.ppf(np.clip(v, 1e-9, 1 - 1e-9))
    G_ = dict(general=puntos(out["tra"]), ahorro=puntos(out["aho"]))
    def arriba(k, rho, qq):                                         # base k que tienen los qq más ricos
        w, b, z = G_[k]; s_ = np.sqrt(1 - rho ** 2)
        return float((w * b * norm.sf((norm.ppf(1 - qq) - rho * z) / s_)).sum())
    tot = {k: float((G_[k][0] * G_[k][1]).sum()) for k in G_}
    eff = {(r["base"], r["medida"]): float(r["valor"]) for r in csv.DictReader(open("datos/eff_renta_riqueza.csv", encoding="utf-8"))}
    r_eff = {k: brentq(lambda r: arriba(k, r, 0.1) / tot[k] - eff[(k, "parte_top_0.1")], -0.99, 0.999) for k in G_}
    dz = math.atanh(r_eff["ahorro"]) - math.atanh(r_eff["general"])
    par = lambda r: (r, math.tanh(math.atanh(r) + dz))              # noqa: E731
    esperado = lambda r: arriba("general", par(r)[0], q) + arriba("ahorro", par(r)[1], q)   # noqa: E731
    rt = brentq(lambda r: esperado(r) - objetivo, 0.0, 0.99); ra = par(rt)[1]
    partes = lambda rg, rh: {k: {f"{qq:g}": round(arriba(k, (rg, rh)[i], qq) / tot[k], 3) for qq in (0.01, 0.1, 0.5)}   # noqa: E731
                             for i, k in enumerate(("general", "ahorro"))}
    return dict(adultos=_adultos, n_ip=round(n_ip), rho_tra=round(rt, 4), rho_aho=round(ra, 4),
                objetivo_meur=round(objetivo / 1e6, 1), ccaa_ip=round(esperado(rt) / 1e6, 1),
                eff=dict(rho_tra=round(r_eff["general"], 4), rho_aho=round(r_eff["ahorro"], 4),
                         ip_meur=round((arriba("general", r_eff["general"], q) + arriba("ahorro", r_eff["ahorro"], q)) / 1e6, 1),
                         partes={k: {qq: eff[(k, f"parte_top_{qq}")] for qq in ("0.01", "0.1", "0.5")} for k in G_}),
                partes=partes(rt, ra))
out["qp"] = _calibrar_rho() if out.get("tra") and out.get("aho") else dict(adultos=_adultos, rho_tra=None, rho_aho=None)
print("quién paga (legacy EFF+cópula):", out["qp"])

# ---------- 3 septies. Fase 1.3: datos distributivos reales del Panel de Hogares IEF-AEAT-INE 2023
# Leídos exclusivamente de los CSV agregados en datos/ (verificados con protocolo IEF N >= 20 por
# herramientas/ief/fase13_quien_paga_ief.py; nunca lee microdatos). Coexisten con el modo legacy (EFF + cópula)
# para poder conmutar en vivo dentro del panel y comparar resultados.
def _cargar_ief_2023():
    from pathlib import Path
    ruta_mat = Path("datos/ief_renta_riqueza_matriz.csv")
    if not ruta_mat.exists():
        return None, None
    # 1. No declarantes de IP por CCAA [0..700k € en 14 franjas de 50k], ajustados al padrón adulto 2025 de cada CCAA
    ad25 = {r["ccaa"]: float(r["poblacion_18_o_mas"])
            for r in csv.DictReader(open("datos/poblacion_adulta_ccaa.csv", encoding="utf-8"))}
    meta = {r["ccaa"]: r for r in csv.DictReader(open("datos/ief_pat_no_declarantes_meta.csv", encoding="utf-8"))}
    bordes = list(range(0, 700001, 50000))
    por_cc = {cc: [] for cc in CC}
    for r in csv.DictReader(open("datos/ief_pat_no_declarantes.csv", encoding="utf-8")):
        cc = r["ccaa"]
        if cc in por_cc:
            esc = ad25[cc] / float(meta[cc]["adultos_ief_2023"])
            por_cc[cc].append([float(r["adultos_ief_2023"]) * esc, float(r["base_media_eur"]), int(r["desde_eur"])])
    pat_nd_ief = {}
    for cc in CC:
        por_cc[cc].sort(key=lambda x: x[2])
        pts = [[n, m] for n, m, _ in por_cc[cc]]
        mn = out["reg"][cc]["min"]
        arriba = sum(x[0] for j, x in enumerate(pts) if bordes[j] >= mn)
        for j, x in enumerate(pts):
            if bordes[j] >= mn:
                x[0] = 0.0
        quitar = max(0.0, out["pat"][cc][0][0] - arriba)
        for x in reversed(pts):
            q_ = min(quitar, x[0]); x[0] -= q_; quitar -= q_
        pat_nd_ief[cc] = [[round(n, 1), round(m)] for n, m in pts]

    cc_sb = ("ARA", "AST", "CAN", "CAT", "CLM", "CYL", "RIO", "VAL")
    mults = [float(meta[cc]["mult_inm_lt2m"]) for cc in CC]
    nd_ief = dict(
        anio=2023,
        bordes=bordes,
        n=round(sum(x[0] for v in pat_nd_ief.values() for x in v)),
        mult_rango=[round(min(mults), 2), round(max(mults), 2)],
        val_1_2=[round(sum(float(meta[cc]["est_1_2"]) for cc in cc_sb)),
                 round(sum(float(meta[cc]["m714_1_2"]) for cc in cc_sb))],
    )

    # 2. Matriz empírica renta x riqueza (general y ahorro) y resumen de cuotas de la cúspide
    res_ief = {}
    for r in csv.DictReader(open("datos/ief_renta_riqueza_resumen.csv", encoding="utf-8")):
        res_ief.setdefault(r["base"], {})[r["medida"]] = float(r["valor"])
    mat_raw = {"general": defaultdict(list), "ahorro": defaultdict(list)}
    tr_meta = {"general": {}, "ahorro": {}}
    for r in csv.DictReader(open("datos/ief_renta_riqueza_matriz.csv", encoding="utf-8")):
        b, tid = r["base"], int(r["tramo_id"])
        tr_meta[b][tid] = (float(r["u_desde"]), float(r["u_hasta"]), float(r["parte_m714_masa"]))
        mat_raw[b][tid].append([float(r["w_desde"]), float(r["w_hasta"]), round(float(r["prob_masa"]), 6)])
    matriz = {}
    for b in ("general", "ahorro"):
        matriz[b] = [[u0, u1, round(pm, 6), mat_raw[b][tid]]
                     for tid, (u0, u1, pm) in sorted(tr_meta[b].items())]

    # 3. Perfil real de IRPF de declarantes M714 (por tramo de BI y por umbrales Zucman)
    tr_irpf, zuc_irpf = [], {}
    for r in csv.DictReader(open("datos/ief_irpf_tramos_ip.csv", encoding="utf-8")):
        if r["tipo"] == "tramo_bi":
            tr_irpf.append([round(float(r["bi_media_eur"])), round(float(r["irpf_medio_eur"]))])
        elif r["tipo"] == "umbral_zucman":
            zuc_irpf[str(int(float(r["desde_eur"])))] = round(float(r["irpf_sobre_wtot"]), 6)
    tr_irpf.sort(key=lambda x: x[0])

    # 4. Fase 1.2: matriz empírica de Sucesiones P(grupo_riqueza | tramo_herencia) sobre pares reales Causante-Heredero
    suc_qp = None
    ruta_suc_mat = Path("datos/ief_sucesiones_quien_paga.csv")
    if ruta_suc_mat.exists():
        s_raw = defaultdict(list)
        s_meta = {}
        for r in csv.DictReader(open(ruta_suc_mat, encoding="utf-8")):
            tid = int(r["tramo_id"])
            lo = float(r["base_desde_eur"])
            hi = float(r["base_hasta_eur"]) if r["base_hasta_eur"] != "" else None
            s_meta[tid] = (lo, hi)
            s_raw[tid].append([float(r["w_desde"]), float(r["w_hasta"]), round(float(r["prob_masa"]), 6)])
        suc_mat = [[lo, hi, s_raw[tid]] for tid, (lo, hi) in sorted(s_meta.items())]
        s_res = {}
        for r in csv.DictReader(open("datos/ief_sucesiones_resumen.csv", encoding="utf-8")):
            s_res.setdefault(r["bloque"], {})[r["medida"]] = float(r["valor"])
        suc_qp = dict(
            matriz=suc_mat,
            resumen=dict(
                pares=round(s_res["cobertura"]["pares_causante_heredero_2019_2023"]),
                cobertura_pct=round(s_res["cobertura"]["herederos_2021_2023_en_adultos_pct"], 2),
                k_val=round(s_res["cobertura"]["factor_valoracion_cat_atc"], 4),
                rho=round(s_res["pares_masa"]["rho_rangos"], 4),
                partes={k.replace("parte_top_", ""): round(v, 4)
                        for k, v in s_res["pares_masa"].items() if k.startswith("parte_top_")},
            ),
        )

    ief = dict(
        anio=2023,
        adultos_ief=round(res_ief["poblacion"]["adultos_15ccaa"]),
        n_ip_ief=round(res_ief["poblacion"]["declarantes_m714"]),
        nd=nd_ief,
        qp=dict(
            matriz=matriz,
            partes={b: {k.replace("parte_top_", ""): round(v, 4)
                        for k, v in res_ief[b].items() if k.startswith("parte_top_")}
                    for b in ("general", "ahorro")},
            parte_m714={b: round(res_ief[b]["parte_declarantes_m714"], 4) for b in ("general", "ahorro")},
            rho={b: round(res_ief[b]["rho_rangos"], 4) for b in ("general", "ahorro")},
        ),
        irpf_ip=dict(tramos=tr_irpf, zucman=zuc_irpf),
        suc_qp=suc_qp,
    )
    return ief, pat_nd_ief

out["ief"], out["pat_nd_ief"] = _cargar_ief_2023()
if out["ief"]:
    print("IEF 2023 cargado: no declarantes", out["ief"]["nd"], "| zucman IRPF/W:", out["ief"]["irpf_ip"]["zucman"])

# ---------- 4. Sucesiones: herederos de 2023 del modelo v2 (motor.sucesiones_plantilla: plantilla de Cataluña 2023,
# cónyuges y cola de Pareto, sin factor de escala), con la norma vigente y la base liquidable estatal. Se agrupan los
# herederos con el mismo grupo, el mismo coeficiente estatal y una base parecida (escalones del 12 %).
e_isd = isd.estado_isd()
# IPC acumulado dic 1999 -> dic 2023 (INE, series enlazadas IPC206449 + IPC251852: +73,4 % desde la última
# actualización estatal de los tramos y reducciones de la Ley 29/1987 por Ley 54/1999 de PGE 2000).
IPC_ISD = 1.7337
out["isd_estatal"] = dict(
    tarifa=[[f[0], f[2]] for f in e_isd["tarifa"]],
    ipc_2000_2023=IPC_ISD,
    rp_g2=round(e_isd["reducciones_parentesco"]["II"]["base"], 2),
    rp_g3=round(e_isd["reducciones_parentesco"]["III"]["base"], 2),
)
reg_rp_def = {
    "reducciones_parentesco": {
        g: {k: v * IPC_ISD for k, v in spec.items()}
        for g, spec in e_isd["reducciones_parentesco"].items()
    }
}
out["suc"] = {}
if SP is None:                  # sin el modelo: se conservan los casos del datos.json ya generado
    out["suc"] = json.load(open("laboratorio/datos.json", encoding="utf-8"))["suc"]
MS = SP.Modelo() if SP else None
for cc in (CC if SP else []):
    acc = defaultdict(lambda: [0.0, 0.0, 0.0, 0.0, 0.0])
    for w, h in MS.herederos(cc, ANIO_ISD):
        vig = isd.liquidar(h, cc, ANIO_ISD, permitir_supletorio=True)
        es = isd.liquidar(h, cc, ANIO_ISD, permitir_supletorio=True, regimen_override={})
        es_def = isd.liquidar(h, cc, ANIO_ISD, permitir_supletorio=True, regimen_override=reg_rp_def)
        kk = (h.grupo, round(es.coeficiente, 4), int(math.log(max(h.base_imponible, 3000) / 3000) / math.log(1.12)))
        a = acc[kk]
        a[0] += w; a[1] += w * h.base_imponible; a[2] += w * es.base_liquidable; a[3] += w * vig.a_ingresar
        a[4] += w * es_def.base_liquidable
    # [peso, base, base liquidable estatal, coeficiente estatal, cuota vigente, bl estatal con parentesco deflactado]
    out["suc"][cc] = [[round(p, 3), round(b / p), round(bl / p), coef, round(q / p, 1), round(bld / p)]
                      for (grupo, coef, _), (p, b, bl, q, bld) in sorted(acc.items()) if p > 0]

# ---------- 5. IRPF: base del ahorro por CCAA
irpf = defaultdict(float)
for r in csv.DictReader(open("datos/irpf_ccaa_tramos.csv")):
    if r["tramo"] == "total" and r["tabla"] in ("bi_ahorro_0", "bi_general_0"):
        irpf[(int(r["anio"]), r["ccaa"], r["tabla"][3:-2])] = float(r["importe_eur"]) / 1e6
out["irpf_ahorro"] = {cc: round(irpf[(ANIO_IRPF, cc, "ahorro")], 1) for cc in CC}

# ---------- 6. Histórico: tipo medio simulado del mismo contribuyente con la norma de cada comunidad y año (motor.ip
# y motor.isd, como salidas/panel_*.csv). No depende de cuánta riqueza haya ni del ciclo: solo de la norma.
# IP: patrimonio sujeto (base imponible) y renta del ahorro (None = renta alta: el límite conjunto no actúa);
# valores [Patrimonio a ingresar, Patrimonio + Grandes Fortunas] en % del patrimonio. ISD: hijo de 30 años (grupo II),
# sin reducciones por vivienda ni empresa familiar; cuota a ingresar en % de la base imponible.
HIST_IP, HIST_REND, HIST_ISD, HIST_ANIOS = [1e6, 3e6, 10e6, 100e6], [None, 0.01], [2e5, 5e5, 1e6, 2e6], range(2011, 2027)
hist_t = {"IP": {}, "ISD": {}}
for cc in CC:
    for a in HIST_ANIOS:
        for b in HIST_IP:
            for rend in HIST_REND:
                l = ip.liquidar(ip.Contribuyente.tipo(b, a, rend), cc, a)
                hist_t["IP"].setdefault(f"{'sin' if rend is None else rend}|{int(b)}", {}).setdefault(cc, {})[a] = [
                    round(100 * l.ip_a_ingresar / b, 4), round(100 * (l.ip_a_ingresar + l.itsgf_a_ingresar) / b, 4)]
        for b in HIST_ISD:
            l = isd.liquidar(isd.Heredero(b, "II", 30), cc, a)
            hist_t["ISD"].setdefault(str(int(b)), {}).setdefault(cc, {})[a] = round(100 * l.a_ingresar / b, 4)
out["hist_t"] = hist_t
out["gob"] = json.load(open("datos/gobiernos_ccaa.json", encoding="utf-8"))["periodos"]
# Normas que rigen con el año ya comenzado: {imp: {cc: {año: [fecha decimal, norma, fecha, efectos retroactivos o ""]}}}
_dec = lambda f: round(f[0] + (f[1] - 1) / 12 + (f[2] - 1) / 365, 3)      # noqa: E731
_txt = lambda f: f"{f[2]}/{f[1]}/{f[0]}"                                  # noqa: E731
_fecha = lambda s: tuple(int(x) for x in s.split("-"))                    # noqa: E731
normas = json.load(open("datos/normas_historico.json", encoding="utf-8"))
out["hist_normas"] = {}
for n in normas["normas"]:
    f = _fecha(n["fecha"])
    out["hist_normas"].setdefault(n["impuesto"], {}).setdefault(n["ccaa"], {})[str(n["anio"])] = [
        _dec(f), n["norma"], _txt(f), _txt(_fecha(n["efectos"])) if "efectos" in n else ""]
_f = _fecha(normas["_meta"]["itsgf"]["fecha"])
out["hist_itsgf"] = [_dec(_f), _txt(_f)]      # entrada en vigor del Impuesto de Grandes Fortunas
json.dump(out, open('laboratorio/datos.json', 'w', encoding='utf-8'), separators=(',', ':'), ensure_ascii=False)
print(len(json.dumps(out)), 'bytes; MU', out["mu"])
tot_now = sum(p[0] * (p[5] + p[6]) for cc in CC for p in out["pat"][cc]) / 1e6
print("IP+ITSGF vigente 2024 simulado (M€):", round(tot_now, 1), '')
print("ISD vigente 2023 (cuota devengada, modelo v2, M€):", round(sum(c[0] * c[4] for cc in CC for c in out["suc"][cc]) / 1e6), "casos", sum(len(v) for v in out["suc"].values()))
print("Base del ahorro 2024 (M€):", round(sum(out["irpf_ahorro"].values())))
print("hist IP 10 M€ sin límite, MAD", out["hist_t"]["IP"]["sin|10000000"]["MAD"])
print(out['bonif'])
