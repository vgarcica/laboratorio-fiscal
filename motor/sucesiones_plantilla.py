"""Sucesiones, modelo agregado v2: herederos de Cataluña 2023 como plantilla (paso 4 de L1).

  python -m motor.sucesiones_plantilla

El modelo v1 (motor.sucesiones_agregado) construye los herederos con supuestos: lognormal de riqueza por edad (EFF),
dos hijos por causante, el cónyuge no hereda y la vivienda es el 40 % del caudal. Le faltan los cónyuges herederos,
la cola de grandes herencias y las reducciones por empresa familiar, y por eso infraestima el coste de las
bonificaciones (contrastes de la sección 7 del artículo).

El v2 parte de los herederos observados: las autoliquidaciones de Sucesiones de Cataluña devengadas en 2023 (datos
abiertos de la ATC, datos/isd_cat_2023_tramos_grupo.csv), por grupo de parentesco (G1, cónyuge, resto del grupo II,
G3, G4) y tramo de base imponible: número, base imponible y base liquidable.

1. Celda = (grupo, tramo): un heredero con la base imponible media de la celda. El tramo abierto (más de 2 M€) se
   reparte en una cola de Pareto cuyo índice sale de la media del tramo (alfa = m / (m − 2 M€)).
2. Otras reducciones (vivienda, empresa familiar, seguros, discapacidad): la parte de la base que reducen se deduce
   de la celda: phi = (BI − BL − reducción por parentesco de Cataluña) / BI. Si la celda queda casi entera reducida
   (BL < 5 % de BI), phi no se identifica y se toma la del primer tramo identificado del mismo grupo. Se aplica la
   misma phi en todas las comunidades y en la norma estatal (supuesto: igual peso de la vivienda y de la empresa
   familiar por grupo y tramo que en Cataluña).
3. Cónyuges: el 58,9 % tiene 75 años o más (memoria de 2016: 11.368 reducciones de personas mayores sobre 19.308
   cónyuges), lo que en Cataluña da la reducción de 275.000 €. Las normas con reglas propias del cónyuge están en el
   bloque «conyuge» de params/ccaa_isd (Cataluña y Canarias); en el resto el cónyuge tributa como un hijo.
4. Otra comunidad y otro año: número de herederos de cada grupo × fallecidos de la clase correspondiente respecto a
   Cataluña 2023 (casados para los cónyuges; solteros para G3 y G4; casados y viudos o separados para G1 y el resto
   del grupo II; INE). Bases × nivel de riqueza respecto a Cataluña 2023: renta media relativa de la comunidad (IRPF)
   × riqueza media de los hogares de 65 o más años (EFF, interpolada).
5. Patrimonio preexistente: nulo (coeficiente mínimo). En Cataluña 2023 la cuota tributaria es un 3-6 % mayor que la
   íntegra en los grupos I y II por este motivo: el modelo la infraestima en esa cuantía.

Validación (salida datos/validacion_isd_v2.csv):
  a) Cataluña 2023, dentro de muestra: cuota final por grupo frente a la publicada (742 M€).
  b) Cataluña 2013-2016, fuera de muestra (memorias de la DGT): base imponible y cuota a ingresar; 2013 tiene la
     bonificación del 99 % y 2014 la tabla de la Ley 2/2014.
  c) Coste de los beneficios autonómicos de 2023 frente a las cifras oficiales: Cataluña, liquidación del presupuesto
     de beneficios fiscales de 2023 (1.572 M€, de ellos 683 de bonificación; incluye donaciones y la mejora autonómica
     de la reducción por vivienda, que el modelo deja en la norma estatal); Madrid, Memoria de Beneficios Fiscales del
     presupuesto de 2025 (3.645 M€, adquisiciones por causa de muerte; previsión de 2025).
  d) Las 15 comunidades, 2012-2023: caja simulada (media del devengo de t y t − 1) frente a la recaudación del ISD,
     que incluye donaciones. El cociente ya no es un factor de escala: mide lo que el modelo no tiene.

Escenarios de 2023 (datos/sensibilidad_mecanica_isd_v2.csv): vigente, norma estatal (sin beneficios autonómicos),
tarifa +10 % y sin bonificaciones en cuota, sin escalar.
"""
from __future__ import annotations

import copy
import csv
import math
from collections import defaultdict

from . import ip, isd
from . import sucesiones_agregado as V1
from .extraer_estadisticas import DATOS

CCAA = ip.CCAA_REGIMEN_COMUN
ANIO_PLANTILLA = 2023
P75_CONYUGE = 11368 / 19308       # memoria del ISD de Cataluña 2016: reducciones de 75 o más años / cónyuges
GRUPO = {"G1": "I", "G2_conyuge": "II", "G2_sin_conyuge": "II", "G3": "III", "G4": "IV"}
EDAD = {"G1": 12, "G2_sin_conyuge": 55, "G3": 60, "G4": 55}
CLASE = {"G1": ("casado", "otros"), "G2_sin_conyuge": ("casado", "otros"), "G2_conyuge": ("casado",),
         "G3": ("soltero",), "G4": ("soltero",)}
COLA = 1_000_000                  # herederos de la cola: base imponible de la plantilla de 1 M€ o más
COLA_IP = 2_000_000               # patrimonio del IP con que se escala la cola (todos obligados a declarar)
CORTES_PARETO = [1, 0.8, 0.6, 0.4, 0.2, 0.1, 0.05, 0.02, 0.01, 0.0]
# Cataluña, memorias de la DGT (fuentes/estadisticas/isd_cat): base imponible y cuota a ingresar, M€
CAT_OBS = {2013: (10350.6, 137.2), 2014: (9835.0, 281.8), 2015: (10933.8, 277.1), 2016: (10918.4, 317.3),
           2023: (18059.0, 742.0)}
CAT_GRUPOS_OBS = {2013: {"I": 0.1, "II": 4.4, "III": 74.9, "IV": 57.7}, 2014: {"I": 9.9, "II": 110.5, "III": 103.7, "IV": 57.7},
                  2015: {"I": 0.8, "II": 91.8, "III": 122.5, "IV": 62.1}}
MADRID_MEMORIA = 3645.0           # Memoria de Beneficios Fiscales de la Comunidad de Madrid 2025, mortis causa
# Liquidación del presupuesto de beneficios fiscales de Cataluña de 2023 (proyecto de presupuesto de 2025), ISD, M€:
# beneficios de la norma autonómica (sucesiones y donaciones) y bonificación de la cuota de los grupos I y II
CAT_BENEFICIOS_2023 = 1572.2
CAT_BONIFICACION_2023 = 683.2
# Patrimonio preexistente: fracción de herederos de los grupos I y II con 1 M€ (coeficiente 1,10 en Cataluña 2023 y
# 1,05 en la norma estatal), la que reproduce el cociente cuota tributaria / cuota íntegra de Cataluña 2023 por grupo
PREEXISTENTE = 1_000_000
# Grupo III por subgrupo: herederos de Cataluña devengados en 2016 (memoria de la DGT, cuadro por parentesco): colaterales
# por consanguinidad de 2º grado (hermanos) 3.736 y de 3º (sobrinos y tíos) 5.261; colaterales por afinidad de 2º y 3º
# grado 185 + 510; descendientes y ascendientes por afinidad 226 + 11 (total 9.929). Cada celda del grupo III se reparte
# así, con la misma base: Cataluña no distingue subgrupos, de modo que la plantilla no cambia.
SUBGRUPOS_G3 = {"colateral2": 3736, "colateral3": 5261, "afin_colateral": 695, "afin_linea": 237}


def _rp_cat(g, anio=ANIO_PLANTILLA):
    """Reducción por parentesco (y de 75 años) de Cataluña en la celda, con la norma del año de la plantilla."""
    reg = isd._regimen_dict("CAT", anio, False)
    if g == "G2_conyuge":
        return sum(p * (isd._reduccion_parentesco(reg, isd.Heredero(1e9, "II", e, conyuge=True))
                        + isd._reducciones_propias(reg, isd.Heredero(1e9, "II", e, conyuge=True), 1e9))
                   for e, p in ((80, P75_CONYUGE), (68, 1 - P75_CONYUGE)))
    h = isd.Heredero(1e9, GRUPO[g], EDAD[g])
    return isd._reduccion_parentesco(reg, h) + isd._reducciones_propias(reg, h, 1e9)


def _adicional_cat(g, bi, rp, anio):
    """Reducción adicional de Cataluña (50 % del exceso, con máximo; solo hasta el 31/1/2014): depende de la base, y el
    motor ya la aplica, de modo que hay que descontarla de phi."""
    reg = isd._regimen_dict("CAT", anio, False)
    return sum(min(r["pct"] * max(0.0, bi - rp), r["maximo"]) for r in reg.get("reducciones_propias", [])
               if r.get("tipo") == "pct_exceso_base_con_maximo" and GRUPO[g] in r["grupos"])


def _heredero(g, b, phi, edad=None, pp=0.0, sub=""):
    return isd.Heredero(b, GRUPO[g], edad or EDAD[g], pp, conyuge=g == "G2_conyuge", otras_reducciones=phi * b, subgrupo=sub)


def _subgrupos(g):
    if g != "G3":
        return (("", 1.0),)
    t = sum(SUBGRUPOS_G3.values())
    return tuple((k, v / t) for k, v in SUBGRUPOS_G3.items())


def _edades(g):
    return ((80, P75_CONYUGE), (68, 1 - P75_CONYUGE)) if g == "G2_conyuge" else ((None, 1.0),)


def _qi(g, bases, phi, anio=ANIO_PLANTILLA):
    """Cuota íntegra media (Cataluña, norma del año) de los herederos de la celda con esas bases (pesos iguales)."""
    return sum(p * isd.liquidar(_heredero(g, b, phi, e), "CAT", anio).cuota_integra
               for b in bases for e, p in _edades(g)) / len(bases)


def _dispersion(g, bi, phi, qi_obs, anio=ANIO_PLANTILLA):
    """d tal que los herederos bi·(1 − d) y bi·(1 + d) dan la cuota íntegra observada de la celda (0 ≤ d ≤ 0,95)."""
    if qi_obs <= 0 or _qi(g, [bi], phi, anio) >= qi_obs:
        return 0.0
    if _qi(g, [0.05 * bi, 1.95 * bi], phi, anio) <= qi_obs:
        return 0.95
    lo, hi = 0.0, 0.95
    for _ in range(40):
        m = (lo + hi) / 2
        lo, hi = (m, hi) if _qi(g, [bi * (1 - m), bi * (1 + m)], phi, anio) < qi_obs else (lo, m)
    return (lo + hi) / 2


def preexistente():
    """{grupo de la plantilla: fracción con patrimonio preexistente} que reproduce QT/QI de Cataluña 2023."""
    reg = isd._regimen_dict("CAT", ANIO_PLANTILLA, False)
    k = isd.coeficiente(isd.Heredero(1, "II", 30, PREEXISTENTE), reg["coeficientes"])
    out = {}
    for r in csv.DictReader(open(DATOS / "isd_cat_2023_grupos.csv", encoding="utf-8")):
        if r["grupo"] in ("G1", "G2_conyuge", "G2_sin_conyuge"):
            out[r["grupo"]] = min(1.0, max(0.0, (float(r["cuota_tributaria_meur"]) / float(r["cuota_integra_meur"]) - 1) / (k - 1)))
    return out


def filas_plantilla(anio=ANIO_PLANTILLA, abierto=None):
    """{grupo: [(inicio del tramo, número, base imponible, base liquidable y cuota íntegra medias)]} de Cataluña: datos
    abiertos para 2023; memorias de la Generalitat para 2013-2016 (herramientas/extraer_isd_cat_memorias.py).
    abierto: funde los tramos desde esa base en uno solo (para medir qué se pierde con un tramo abierto más bajo)."""
    if anio == ANIO_PLANTILLA:
        crudas = [(r["grupo"], int(r["base_desde_miles"]) * 1000, int(r["autoliquidaciones"]), float(r["base_imponible_meur"]) * 1e6,
                   float(r["base_liquidable_meur"]) * 1e6, float(r["cuota_integra_meur"]) * 1e6)
                  for r in csv.DictReader(open(DATOS / "isd_cat_2023_tramos_grupo.csv", encoding="utf-8"))]
    else:
        crudas = [(r["grupo"], int(r["base_desde_miles"]) * 1000, int(r["autoliquidaciones"]), float(r["base_imponible_eur"]),
                   float(r["base_liquidable_eur"]), float(r["cuota_integra_eur"]))
                  for r in csv.DictReader(open(DATOS / "isd_cat_memorias_tramos_grupo.csv", encoding="utf-8")) if int(r["anio"]) == anio]
    if not crudas:
        raise ValueError(f"sin cuadro de grupo por tramo para el devengo de {anio}")
    if abierto:
        acc = defaultdict(lambda: [0, 0.0, 0.0, 0.0])
        for g, d, *v in crudas:
            for i, x in enumerate(v):
                acc[(g, min(d, abierto))][i] += x
        crudas = [(g, d, *v) for (g, d), v in acc.items()]
    filas = defaultdict(list)
    for g, d, n, bi, bl, qi in crudas:
        if n:
            filas[g].append((d, n, bi / n, bl / n, qi / n))
    return filas


def plantilla(anio=ANIO_PLANTILLA, abierto=None):
    """[(grupo de la plantilla, número, base imponible, phi, ¿cola?)] de Cataluña: dos herederos por celda con la
    dispersión que reproduce su cuota íntegra, y cola de Pareto en el tramo abierto (2 M€ en 2023; 800.000 € en las
    memorias de 2013-2016, donde la parte de la cola de COLA o más se separa con la propia Pareto)."""
    filas = filas_plantilla(anio, abierto)
    tope = abierto or max(f[0] for fs in filas.values() for f in fs)
    celdas = []
    for g, fs in filas.items():
        rp = _rp_cat(g, anio)
        phis = [(max(0.0, bi - bl - rp - _adicional_cat(g, bi, rp, anio)) / bi if bl >= 0.05 * bi else None) for _, _, bi, bl, _ in sorted(fs)]
        primera = next((p for p in phis if p is not None), 0.0)
        for (desde, n, bi, _, qi), phi in zip(sorted(fs), phis):
            phi = primera if phi is None else phi
            if desde < tope:
                d = _dispersion(g, bi, phi, qi, anio)
                c = desde >= COLA
                celdas += [(g, n / 2, bi * (1 - d), phi, c), (g, n / 2, bi * (1 + d), phi, c)] if d else [(g, n, bi, phi, c)]
                continue
            alfa = bi / (bi - desde)
            s = min(1.0, (desde / COLA) ** alfa)                          # supervivencia en COLA (1 si el tramo empieza en COLA o más)
            cortes = ([1.0] if s < 1 else []) + [s * x for x in CORTES_PARETO]
            for s0, s1 in zip(cortes[:-1], cortes[1:]):                  # media de cada franja de supervivencia
                m = desde * alfa / (alfa - 1) * (s0 ** (1 - 1 / alfa) - s1 ** (1 - 1 / alfa)) / (s0 - s1)
                celdas.append((g, n * (s0 - s1), m, phi, s0 <= s))
    return celdas


def _riqueza_mayores(eff, anio):
    """Riqueza media de los hogares de 65 o más años (EFF, euros corrientes, interpolada)."""
    v = []
    for g in (4, 5):
        med, sig = V1.riqueza(eff, anio, g)
        v.append(med * math.exp(sig ** 2 / 2))
    return sum(v) / 2


def patrimonio_ip_cola(anios, umbral=COLA_IP):
    """{(año, cc): base imponible del IP de los declarantes de `umbral` o más (M€)}, de la distribución calibrada
    de cada comunidad y año (motor.ponderar: tramos nacionales reponderados a la base y la cuota de la comunidad)."""
    from . import ponderar as P
    tr, obs = P.cargar()
    out = {}
    for a in anios:
        for cc in CCAA:
            c = P.preparar(tr, obs, a, cc)
            if c is not None:
                out[(a, cc)] = float(sum(c["n"] * w * m for (_, m, _), w in zip(c["pts"], c["w"]) if m >= umbral)) / 1e6
    return out


class Modelo:
    """cola: 'renta' (todos los herederos se escalan con la renta media y los fallecidos) o 'ip' (los de la cola, de
    COLA o más, se escalan para que su base total siga al patrimonio del IP de más de COLA_IP de la comunidad)."""
    def __init__(self, cola="ip", escala="renta", anio_plantilla=ANIO_PLANTILLA, abierto=None):
        """escala: 'renta' (central) o 'vivienda' (sensibilidad: las herencias medianas, por debajo de COLA en la
        plantilla, siguen al valor tasado relativo de la vivienda libre en lugar de a la renta media relativa).
        anio_plantilla: devengo de Cataluña del que salen los herederos (2023, central; 2013-2016, sensibilidad en
        motor.sucesiones_anios). abierto: ver filas_plantilla."""
        self.escala = escala
        self.ref = anio_plantilla
        self.viv = ({(int(r["anio"]), r["ccaa"]): float(r["eur_m2"])
                     for r in csv.DictReader(open(DATOS / "vivienda_tasada_ccaa.csv", encoding="utf-8"))}
                    if escala == "vivienda" else {})
        self.defu, self.eff, self.renta, self.rec = V1.cargar()
        self.celdas = plantilla(anio_plantilla, abierto)
        self.pp = preexistente()
        self.cola = cola
        self._nivel_ref = self.nivel("CAT", self.ref)
        self.ip = patrimonio_ip_cola(range(2011, 2025)) if cola == "ip" else {}

    def fallecidos(self, cc, anio, clases):
        return sum(n for (a, c, _, e), n in self.defu.items() if a == anio and c == cc and e in clases)

    def nivel(self, cc, anio):
        return self.renta[(anio, cc)] / self.renta[(anio, "TOT")] * _riqueza_mayores(self.eff, anio)

    def herederos(self, cc, anio):
        """[(peso, Heredero)] de la comunidad y el año."""
        esc = self.nivel(cc, anio) / self._nivel_ref
        esc_med = esc
        if self.escala == "vivienda":
            rel = lambda c_, a_: self.viv[(a_, c_)] / self.viv[(a_, "TOT")]   # noqa: E731
            esc_med = (rel(cc, anio) * _riqueza_mayores(self.eff, anio)
                       / (rel("CAT", self.ref) * _riqueza_mayores(self.eff, self.ref)))
        fn = {cl: self.fallecidos(cc, anio, cl) / self.fallecidos("CAT", self.ref, cl) for cl in set(CLASE.values())}
        t = self.ip.get((anio, cc)), self.ip.get((self.ref, "CAT"))
        f_cola = t[0] / t[1] / esc if self.cola == "ip" and t[0] else None
        out = []
        for g, n, bi, phi, cola in self.celdas:
            w, b = n * (f_cola if f_cola is not None and cola else fn[CLASE[g]]), bi * (esc if cola else esc_med)
            q = self.pp.get(g, 0.0)
            for e, p in _edades(g):
                for pp, pq in ((PREEXISTENTE, q), (0.0, 1 - q)):
                    for sub, ps in _subgrupos(g):
                        if p * pq * ps > 0:
                            out.append((w * p * pq * ps, _heredero(g, b, phi, e, pp, sub)))
        return out

    def liquidar(self, cc, anio, reg=None, por_grupo=False):
        """Cuota a ingresar simulada (M€); con por_grupo, {grupo de parentesco: M€}. reg: régimen alternativo."""
        acc = defaultdict(float)
        for w, h in self.herederos(cc, anio):
            acc[h.grupo] += w * isd.liquidar(h, cc, anio, permitir_supletorio=True, regimen_override=reg).a_ingresar / 1e6
        return dict(acc) if por_grupo else sum(acc.values())

    def base(self, cc, anio):
        return sum(w * h.base_imponible for w, h in self.herederos(cc, anio)) / 1e6


def _tarifa_mas10(reg):
    def esc_t(t_):
        if t_ == "estatal":
            return [list(f) for f in ip.escalar_tarifa(isd.tarifa_isd_estatal(), 1.10).filas]
        if isinstance(t_, dict):
            return {kk: esc_t(vv) for kk, vv in t_.items()}
        return [list(f) for f in ip.escalar_tarifa(ip.Tarifa.desde_filas(t_, "t"), 1.10).filas]
    r = copy.deepcopy(reg)
    r["tarifa"] = esc_t(r.get("tarifa", "estatal"))
    return r


def escenarios(M, anio=ANIO_PLANTILLA):
    filas = []
    for cc in CCAA:
        reg = copy.deepcopy(isd._regimen_dict(cc, anio, False))
        vig = M.liquidar(cc, anio)
        est = M.liquidar(cc, anio, reg={})
        mas10 = M.liquidar(cc, anio, reg=_tarifa_mas10(reg))
        rsb = copy.deepcopy(reg)
        rsb["bonificacion"] = {}
        if "conyuge" in rsb:
            rsb["conyuge"] = {k: v for k, v in rsb["conyuge"].items() if k != "bonificacion"}
        sinb = M.liquidar(cc, anio, reg=rsb)
        filas.append(dict(anio=anio, ccaa=cc, vigente_meur=round(vig, 1), norma_estatal_meur=round(est, 1),
                          coste_beneficios_meur=round(est - vig, 1), tarifa_mas10_delta_meur=round(mas10 - vig, 1),
                          sin_bonificacion_delta_meur=round(sinb - vig, 1)))
    return filas


def validar(M):
    out = []
    # a) Cataluña 2023 por grupo
    obs = {r["grupo"]: float(r["cuota_final_meur"]) for r in csv.DictReader(open(DATOS / "isd_cat_2023_grupos.csv", encoding="utf-8"))}
    sim = M.liquidar("CAT", 2023, por_grupo=True)
    o_g = {"I": obs["G1"], "II": obs["G2_conyuge"] + obs["G2_sin_conyuge"], "III": obs["G3"], "IV": obs["G4"]}
    for g in ("I", "II", "III", "IV"):
        out.append(dict(contraste="CAT 2023 por grupo (dentro de muestra)", clave=g, observado=o_g[g], simulado=round(sim.get(g, 0), 1)))
    # b) Cataluña 2013-2016 y 2023: base imponible y cuota
    for a, (bi, q) in CAT_OBS.items():
        out.append(dict(contraste="CAT base imponible", clave=a, observado=bi, simulado=round(M.base("CAT", a), 1)))
        out.append(dict(contraste="CAT cuota a ingresar", clave=a, observado=q, simulado=round(M.liquidar("CAT", a), 1)))
    for a, gs in CAT_GRUPOS_OBS.items():
        sg = M.liquidar("CAT", a, por_grupo=True)
        for g, v in gs.items():
            out.append(dict(contraste=f"CAT {a} por grupo (fuera de muestra)", clave=g, observado=v, simulado=round(sg.get(g, 0), 1)))
    # c) Cataluña (liquidación de beneficios fiscales de 2023) y Madrid (memoria de 2025)
    rsb = copy.deepcopy(isd._regimen_dict("CAT", 2023, False))
    rsb["bonificacion"] = {}
    rsb["conyuge"] = {k: v for k, v in rsb.get("conyuge", {}).items() if k != "bonificacion"}
    vig = M.liquidar("CAT", 2023)
    out.append(dict(contraste="CAT beneficios autonómicos (liquidación 2023)", clave=2023, observado=CAT_BENEFICIOS_2023,
                    simulado=round(M.liquidar("CAT", 2023, reg={}) - vig, 1)))
    out.append(dict(contraste="CAT bonificación grupos I y II (liquidación 2023)", clave=2023, observado=CAT_BONIFICACION_2023,
                    simulado=round(M.liquidar("CAT", 2023, reg=rsb) - vig, 1)))
    out.append(dict(contraste="MAD coste de los beneficios propios", clave=2023, observado=MADRID_MEMORIA,
                    simulado=round(M.liquidar("MAD", 2023, reg={}) - M.liquidar("MAD", 2023), 1)))
    # d) Andalucía, fuera de muestra: importe de las autoliquidaciones de sucesiones por año de devengo y grupo de
    #    parentesco (Agencia Tributaria de Andalucía, BADEA; datos/isd_and_badea_grupos.csv)
    obs_and = defaultdict(dict)
    for r in csv.DictReader(open(DATOS / "isd_and_badea_grupos.csv", encoding="utf-8")):
        obs_and[int(r["anio_devengo"])][r["grupo"]] = int(r["importe_miles"]) / 1000
    for a in sorted(obs_and):
        if a > ANIO_PLANTILLA:
            continue
        sg = M.liquidar("AND", a, por_grupo=True)
        for g in ("I", "II", "III", "IV"):
            out.append(dict(contraste="AND por grupo (fuera de muestra)", clave=f"{a} {g}", observado=obs_and[a][g],
                            simulado=round(sg.get(g, 0), 1)))
    return out


def serie(M, anios=range(2011, 2024)):
    dev = {(a, cc): M.liquidar(cc, a) for cc in CCAA for a in anios}
    filas = []
    for cc in CCAA:
        for a in list(anios)[1:]:
            caja = 0.5 * (dev[(a, cc)] + dev[(a - 1, cc)])
            filas.append(dict(anio=a, ccaa=cc, recaudacion_obs_meur=round(M.rec[(a, cc)], 2), caja_sim_meur=round(caja, 2),
                              devengo_sim_meur=round(dev[(a, cc)], 2)))
    return filas


TRAMOS_HEREDERO = (0, 100_000, 500_000, 1_000_000, 2_000_000)     # base imponible del heredero (euros)
NIVELES_MINIMO = (0.25, 0.5, 0.75, 1.0)                            # mínimo estatal: fracción de la cuota estatal
UMBRAL_GRANDES = 1_000_000                                         # mínimo solo para herederos de 1 M€ o más


def _clase(h):
    return "G2_conyuge" if h.conyuge else {"I": "G1", "II": "G2_sin_conyuge", "III": "G3", "IV": "G4"}[h.grupo]


def _cuotas(M, cc, anio):
    """[(peso, heredero, cuota vigente, cuota con la norma estatal)] en euros."""
    return [(w, h, isd.liquidar(h, cc, anio, permitir_supletorio=True).a_ingresar,
             isd.liquidar(h, cc, anio, permitir_supletorio=True, regimen_override={}).a_ingresar)
            for w, h in M.herederos(cc, anio)]


def distribucion(M, anio=ANIO_PLANTILLA, Q=None):
    """Coste de los beneficios autonómicos por comunidad, tramo de base imponible del heredero y grupo de parentesco."""
    acc = defaultdict(lambda: [0.0] * 4)
    for cc in CCAA:
        for w, h, v, e in (Q or {}).get(cc) or _cuotas(M, cc, anio):
            t = max(x for x in TRAMOS_HEREDERO if h.base_imponible >= x)
            a = acc[(cc, t, _clase(h))]
            a[0] += w; a[1] += w * h.base_imponible / 1e6; a[2] += w * v / 1e6; a[3] += w * e / 1e6
    return [dict(anio=anio, ccaa=cc, tramo_desde=t, grupo=g, herederos=round(a[0], 1), base_meur=round(a[1], 2),
                 vigente_meur=round(a[2], 3), norma_estatal_meur=round(a[3], 3), coste_beneficios_meur=round(a[3] - a[2], 3))
            for (cc, t, g), a in sorted(acc.items())]


def armonizacion(M, anio=ANIO_PLANTILLA, Q=None):
    """Mínimo estatal: cada heredero paga al menos s × su cuota con la norma estatal (s en NIVELES_MINIMO), en todos los
    herederos o solo en los de UMBRAL_GRANDES o más de base imponible. Efecto mecánico, M€."""
    filas = []
    for cc in CCAA:
        q = (Q or {}).get(cc) or _cuotas(M, cc, anio)
        vig = sum(w * v for w, _, v, _ in q) / 1e6
        for ambito, umbral in (("todos", 0), ("grandes", UMBRAL_GRANDES)):
            for s in NIVELES_MINIMO:
                c = sum(w * (max(v, s * e) if h.base_imponible >= umbral else v) for w, h, v, e in q) / 1e6
                af = sum(w for w, h, v, e in q if h.base_imponible >= umbral and s * e > v + 1)   # pagan más (más de 1 €)
                filas.append(dict(anio=anio, ccaa=cc, ambito=ambito, nivel=s, vigente_meur=round(vig, 2),
                                  cuota_meur=round(c, 2), delta_meur=round(c - vig, 2), herederos_afectados=round(af, 1)))
    return filas


UMBRAL_AND = 175_000      # Andalucía 2011-2016: reducción que deja exenta la base de los grupos I y II hasta 175.000 €


def sensibilidad(M, anios_and=range(2011, 2018)):
    """Tratamiento del sesgo detectado con Andalucía (decisión del 25/11/2026).

    1) Opción C, escala de la vivienda: se adopta solo si (i) mejora claramente el grupo II de Andalucía en 2011-2017,
       (ii) acerca Madrid a su cifra oficial y (iii) no empeora Cataluña 2013-2016. Se calcula para documentar el
       resultado; no cumple (i) ni (iii), y queda como sensibilidad.
    2) Opción A, cota baja de Andalucía: el coste de los herederos del grupo II con base de 175.000 € o más (los que
       pagaban con la norma andaluza de 2011-2016) se multiplica por el cociente observado / simulado de su cuota en
       2011-2017; el resto, sin cambios."""
    obs = {}
    for r in csv.DictReader(open(DATOS / "isd_and_badea_grupos.csv", encoding="utf-8")):
        obs[(int(r["anio_devengo"]), r["grupo"])] = int(r["importe_miles"]) / 1000
    filas = []
    for nombre, m in (("renta", M), ("vivienda", Modelo(escala="vivienda"))):
        g2 = [m.liquidar("AND", a, por_grupo=True).get("II", 0) / obs[(a, "II")] for a in anios_and]
        cat = [m.liquidar("CAT", a) / CAT_OBS[a][1] - 1 for a in (2013, 2014, 2015, 2016)]
        mad = m.liquidar("MAD", ANIO_PLANTILLA, reg={}) - m.liquidar("MAD", ANIO_PLANTILLA)
        tot = sum(m.liquidar(cc, ANIO_PLANTILLA, reg={}) - m.liquidar(cc, ANIO_PLANTILLA) for cc in CCAA)
        filas += [dict(escala=nombre, indicador="AND grupo II 2011-2017 sim/obs, mínimo", valor=round(min(g2), 3)),
                  dict(escala=nombre, indicador="AND grupo II 2011-2017 sim/obs, máximo", valor=round(max(g2), 3)),
                  dict(escala=nombre, indicador="MAD coste 2023 / memoria - 1", valor=round(mad / MADRID_MEMORIA - 1, 4)),
                  dict(escala=nombre, indicador="CAT 2013-2016 error absoluto medio", valor=round(sum(map(abs, cat)) / 4, 4)),
                  dict(escala=nombre, indicador="coste total 2023 (M€)", valor=round(tot, 1))]
    r = sum(obs[(a, "II")] for a in anios_and) / sum(M.liquidar("AND", a, por_grupo=True)["II"] for a in anios_and)
    Q = _cuotas(M, "AND", ANIO_PLANTILLA)
    alto = sum(w * (e - v) for w, h, v, e in Q if h.grupo == "II" and h.base_imponible >= UMBRAL_AND) / 1e6
    total_and = sum(w * (e - v) for w, h, v, e in Q) / 1e6
    tot = next(f["valor"] for f in filas if f["escala"] == "renta" and f["indicador"].startswith("coste total"))
    filas += [dict(escala="renta", indicador="AND grupo II 2011-2017 obs/sim (corrección)", valor=round(r, 4)),
              dict(escala="renta", indicador="AND coste 2023 (M€)", valor=round(total_and, 1)),
              dict(escala="renta", indicador="AND coste 2023, cota baja (M€)", valor=round(total_and - (1 - r) * alto, 1)),
              dict(escala="renta", indicador="coste total 2023 con la cota baja de AND (M€)", valor=round(tot - (1 - r) * alto, 1))]
    return filas


def _escribir(nombre, filas):
    with open(DATOS / nombre, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(filas[0]), lineterminator="\n")
        w.writeheader()
        w.writerows(filas)


def main(cola="ip"):
    M = Modelo(cola)
    print(f"Plantilla: {len(M.celdas)} celdas; {sum(c[1] for c in M.celdas):,.0f} herederos; "
          f"base {sum(c[1] * c[2] for c in M.celdas) / 1e6:,.0f} M€ (Cataluña 2023)")
    val = validar(M)
    print("\nValidación:")
    for v in val:
        print(f"  {v['contraste']:<42}{str(v['clave']):>6}  obs {v['observado']:9.1f}  sim {v['simulado']:9.1f}"
              f"  ({100 * (v['simulado'] / v['observado'] - 1):+.0f} %)" if v["observado"] else "")
    s = serie(M)
    print("\nRecaudación del ISD (con donaciones) / caja simulada de Sucesiones, 2012-2023, y correlación temporal:")
    for cc in CCAA:
        o = [r["recaudacion_obs_meur"] for r in s if r["ccaa"] == cc]
        c = [r["caja_sim_meur"] for r in s if r["ccaa"] == cc]
        mo, mc = sum(o) / len(o), sum(c) / len(c)
        den = math.sqrt(sum((x - mo) ** 2 for x in o) * sum((y - mc) ** 2 for y in c))
        r_ = sum((x - mo) * (y - mc) for x, y in zip(o, c)) / den if den else float("nan")
        print(f"  {cc}  obs/sim {sum(o) / sum(c):5.2f}  r = {r_:+.2f}   2023: obs {o[-1]:6.0f}  sim {c[-1]:6.0f}")
        val.append(dict(contraste="recaudación / caja simulada 2012-2023", clave=cc, observado=round(sum(o), 1), simulado=round(sum(c), 1)))
        val.append(dict(contraste="correlación temporal 2012-2023", clave=cc, observado=1.0, simulado=round(r_, 3)))
    to, tc = sum(r["recaudacion_obs_meur"] for r in s), sum(r["caja_sim_meur"] for r in s)
    print(f"  conjunto: obs/sim {to / tc:.2f}")
    esc = escenarios(M)
    t = {k: sum(f[k] for f in esc) for k in esc[0] if k.endswith("meur")}
    print("\nEscenarios 2023 (M€, efecto mecánico, sin escalar):")
    for f in esc:
        print(f"  {f['ccaa']:<5}{f['vigente_meur']:8.0f}{f['norma_estatal_meur']:9.0f}{f['coste_beneficios_meur']:9.0f}"
              f"{f['tarifa_mas10_delta_meur']:8.1f}{f['sin_bonificacion_delta_meur']:9.0f}")
    print(f"  TOTAL{t['vigente_meur']:8.0f}{t['norma_estatal_meur']:9.0f}{t['coste_beneficios_meur']:9.0f}"
          f"{t['tarifa_mas10_delta_meur']:8.1f}{t['sin_bonificacion_delta_meur']:9.0f}")
    _escribir("validacion_isd_v2.csv", val)
    _escribir("serie_isd_v2.csv", s)
    _escribir("sensibilidad_mecanica_isd_v2.csv", esc)
    Q = {cc: _cuotas(M, cc, ANIO_PLANTILLA) for cc in CCAA}
    dis, arm = distribucion(M, Q=Q), armonizacion(M, Q=Q)
    ct = sum(f["coste_beneficios_meur"] for f in dis)
    print(f"\nCoste de los beneficios por tramo de base del heredero (2023, M€; total {ct:,.0f}):")
    for t in TRAMOS_HEREDERO:
        x = [f for f in dis if f["tramo_desde"] == t]
        c, n = sum(f["coste_beneficios_meur"] for f in x), sum(f["herederos"] for f in x)
        print(f"  desde {t / 1e6:4.1f} M€  herederos {n:9,.0f}  coste {c:7,.0f}  ({100 * c / ct:4.1f} %)")
    print("\nMínimo estatal (2023, M€ adicionales, todas las comunidades):")
    for ambito in ("todos", "grandes"):
        print(f"  {ambito:<8}" + "".join(f"  {s:.0%}: {sum(f['delta_meur'] for f in arm if f['ambito'] == ambito and f['nivel'] == s):7,.0f}"
                                         for s in NIVELES_MINIMO))
    _escribir("isd_v2_distribucion.csv", dis)
    _escribir("isd_v2_armonizacion.csv", arm)
    sen = sensibilidad(M)
    print("\nSesgo de Andalucía (opción C con la vivienda y cota baja, opción A):")
    for f in sen:
        print(f"  {f['escala']:<9}{f['indicador']:<52}{f['valor']}")
    _escribir("isd_v2_sensibilidad.csv", sen)


if __name__ == "__main__":
    import sys
    main(sys.argv[1] if len(sys.argv) > 1 else "ip")
