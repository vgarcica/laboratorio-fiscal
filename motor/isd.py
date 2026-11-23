"""Motor del Impuesto sobre Sucesiones (modalidad mortis causa) por CCAA y ejercicio.

Liquidación por heredero (adquisición individual):
  1. Base imponible     = valor neto de la porción hereditaria (+ ajuar si se incluye)
  2. Reducciones        = parentesco (estatal o autonómica) + reducciones propias autonómicas
  3. Base liquidable    = max(0, BI - reducciones)
  4. Cuota íntegra      = tarifa (autonómica o estatal) sobre la BL
  5. Cuota tributaria   = cuota íntegra x coeficiente multiplicador (patrimonio preexistente, grupo)
  6. Bonificaciones     autonómicas por grupo -> cuota a ingresar

Casos excluidos de los contribuyentes tipo (documentados): vivienda habitual, empresa familiar,
discapacidad, seguros de vida, explotaciones agrarias. Se pueden añadir como reducciones propias.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, asdict
from functools import lru_cache
from pathlib import Path

from .ip import Tarifa, _en_vigencia, PARAMS

GRUPOS = ("I", "II", "III", "IV")
SUBGRUPOS = ("", "colateral2", "colateral3", "afin_colateral", "afin_linea")


@lru_cache(maxsize=None)
def estado_isd() -> dict:
    return json.loads((PARAMS / "estado_isd.json").read_text(encoding="utf-8"))


@lru_cache(maxsize=None)
def tarifa_isd_estatal() -> Tarifa:
    return Tarifa.desde_filas(estado_isd()["tarifa"], "ISD estatal")


@dataclass
class Heredero:
    """Adquirente. base_imponible ya incluye el ajuar si se quiere computar (ver con_ajuar).

    valor_vivienda: parte de la adquisición que es la vivienda habitual del causante (reducción art. 20.2.c).
    conyuge: el adquirente del grupo II es el cónyuge (se aplica el bloque "conyuge" del régimen, si lo hay).
    otras_reducciones: importe de otras reducciones de la base (vivienda, empresa familiar, seguros...) dado
        desde fuera, sin regla propia; lo usa el modelo agregado (motor.sucesiones_plantilla).
    subgrupo: dentro del grupo III, «colateral2» (hermanos), «colateral3» (sobrinos y tíos), «afin_colateral»
        (colaterales por afinidad) o «afin_linea» (ascendientes y descendientes por afinidad); vacío, sin distinguir.
        Las reglas propias de un subgrupo van en la clave «subgrupos» del grupo (reducciones y bonificaciones) o en
        una fila «III_<subgrupo>» de los coeficientes.
    """
    base_imponible: float
    grupo: str = "II"
    edad: int = 30
    patrimonio_preexistente: float = 0.0
    valor_vivienda: float = 0.0
    conyuge: bool = False
    otras_reducciones: float = 0.0
    subgrupo: str = ""

    def __post_init__(self):
        if self.grupo not in GRUPOS:
            raise ValueError(f"grupo {self.grupo}")
        if self.subgrupo not in SUBGRUPOS:
            raise ValueError(f"subgrupo {self.subgrupo}")


def _sub(spec, h):
    """Regla propia del subgrupo del heredero, si la hay."""
    if isinstance(spec, dict) and h.subgrupo and h.subgrupo in spec.get("subgrupos", {}):
        return spec["subgrupos"][h.subgrupo]
    return spec


def reduccion_parentesco_estatal(h: Heredero) -> float:
    r = estado_isd()["reducciones_parentesco"][h.grupo]
    if h.grupo == "I":
        return min(r["maximo"], r["base"] + r["por_anio_menor_21"] * max(0, 21 - h.edad))
    return r["base"]


def _grupo_coef(grupo):
    return "I_II" if grupo in ("I", "II") else grupo


def coeficiente(h: Heredero, tabla=None) -> float:
    t = tabla or estado_isd()["coeficientes_multiplicadores"]
    tramos = t["tramos_patrimonio_preexistente"]  # [0, u1, u2, u3]: "de 0 a u1", "de más de u1 a u2"...
    fila = t.get(f"{h.grupo}_{h.subgrupo}") if h.subgrupo else None
    fila = fila or t[_grupo_coef(h.grupo)]
    idx = sum(1 for u in tramos[1:] if h.patrimonio_preexistente > u)
    return fila[idx]


# --------------------------------------------------------------------------- régimen autonómico
@lru_cache(maxsize=None)
def _fichero(ccaa):
    p = PARAMS / "ccaa_isd" / f"{ccaa}.json"
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else None


def _regimen_dict(ccaa, anio, permitir_supletorio):
    d = _fichero(ccaa)
    if d is None:
        if permitir_supletorio:
            return {}
        raise KeyError(f"Sin parámetros ISD para {ccaa}")
    for r in d["regimenes"]:
        if _en_vigencia(r["vigencia"], anio):
            return r
    raise KeyError(f"{ccaa}: ningún régimen ISD cubre {anio}")


def _tarifa(reg, grupo, ccaa, anio):
    t = reg.get("tarifa", "estatal")
    if t == "estatal":
        return tarifa_isd_estatal()
    if isinstance(t, dict):  # tarifas por grupo
        clave = next(k for k in t if grupo in k.split("_"))
        filas = t[clave]
        return tarifa_isd_estatal() if filas == "estatal" else Tarifa.desde_filas(filas, f"ISD {ccaa} {anio} {clave}")
    return Tarifa.desde_filas(t, f"ISD {ccaa} {anio}")


def _reduccion_parentesco(reg, h):
    spec = _sub(reg.get("reducciones_parentesco", {}).get(h.grupo, "estatal"), h)
    if spec == "estatal":
        return reduccion_parentesco_estatal(h)
    if h.grupo == "I" and "por_anio_menor_21" in spec:
        return min(spec.get("maximo", float("inf")), spec["base"] + spec["por_anio_menor_21"] * max(0, 21 - h.edad))
    return spec["base"]


def _reducciones_propias(reg, h, bi):
    total = 0.0
    for r in reg.get("reducciones_propias", []):
        if h.grupo not in r["grupos"]:
            continue
        if r.get("edad_max") is not None and h.edad > r["edad_max"]:
            continue
        if r.get("edad_min") is not None and h.edad < r["edad_min"]:
            continue
        if r.get("base_maxima") is not None and bi > r["base_maxima"]:
            continue
        if r.get("patrimonio_preexistente_max") is not None and h.patrimonio_preexistente > r["patrimonio_preexistente_max"]:
            continue
        t = r["tipo"]
        if t == "fija":
            total += r["importe"]
        elif t == "complemento_hasta":
            # Eleva la reducción total por parentesco hasta un importe (p. ej. "reducción de 1.000.000 €").
            total += max(0.0, r["importe"] - _reduccion_parentesco(reg, h))
        elif t == "decreciente":
            # importe que disminuye linealmente desde base_desde hasta anularse en base_hasta
            if bi <= r["base_desde"]:
                total += r["importe"]
            elif bi < r["base_hasta"]:
                total += r["importe"] * (r["base_hasta"] - bi) / (r["base_hasta"] - r["base_desde"])
        elif t in ("pct_exceso_base_con_maximo", "complemento_total_hasta"):
            pass  # se calcula en liquidar(), después de las demás reducciones
        else:
            raise ValueError(f"reducción propia desconocida: {t}")
    return total


def _bonificacion(spec, h, bi, bl, cuota_trib, tarifa, coef):
    if not spec:
        return 0.0
    t = spec["tipo"]
    if t == "ninguna":
        return 0.0
    if t == "porcentaje":
        b = spec["pct"] * cuota_trib
    elif t == "umbral_base":
        sub = spec["debajo"] if bi <= spec["umbral"] else spec["encima"]
        return _bonificacion(sub, h, bi, bl, cuota_trib, tarifa, coef)
    elif t == "umbral_base_liquidable":
        sub = spec["debajo"] if bl <= spec["umbral"] else spec["encima"]
        return _bonificacion(sub, h, bi, bl, cuota_trib, tarifa, coef)
    elif t == "media_ponderada":
        # Porcentaje medio ponderado por tramos de una base (imponible o liquidable), aplicado a toda la cuota.
        base = bi if spec.get("base", "base_imponible") == "base_imponible" else bl
        if base <= 0:
            return 0.0
        acc, filas = 0.0, spec["tramos"]  # [[desde, pct], ...] o [[desde, pct_medio_publicado, pct_marginal], ...]
        if filas and len(filas[0]) == 3:
            # Norma con porcentaje medio publicado en cada umbral (Cataluña): p = (medio(d)*d + marginal*(base-d)) / base
            d, medio, marg = max((f for f in filas if f[0] <= base), key=lambda f: f[0])
            b = (medio * d + marg * (base - d)) / base * cuota_trib
            if spec.get("maximo") is not None:
                b = min(b, spec["maximo"])
            return min(b, cuota_trib)
        for i, (desde, pct) in enumerate(filas):
            hasta = filas[i + 1][0] if i + 1 < len(filas) else float("inf")
            if base > desde:
                acc += pct * (min(base, hasta) - desde)
        b = acc / base * cuota_trib
    elif t == "tramo_cuota_exceso":
        # Canarias 2020-2023: pct_base sobre los primeros `umbral` € de cuota + pct del tramo de la cuota total
        # sobre el exceso. tramos = [[cuota_desde, pct], ...] (cuota en (desde, siguiente]).
        u = spec["umbral"]
        if cuota_trib <= u:
            b = spec["pct_base"] * cuota_trib
        else:
            pct = 0.0
            for desde, q in spec["tramos"]:
                if cuota_trib > desde:
                    pct = q
            b = spec["pct_base"] * u + pct * (cuota_trib - u)
    elif t == "tipo_minimo_base":
        # Baleares: deducción = cuota − pct × base (imponible o liquidable); cero si fuera negativa.
        # Equivale a limitar la cuota a pct × base.
        base = bi if spec.get("base", "base_imponible") == "base_imponible" else bl
        b = max(0.0, cuota_trib - spec["pct"] * base)
    elif t == "secuencia":
        # Bonificaciones/deducciones encadenadas: cada una actúa sobre la cuota que deja la anterior.
        resto = cuota_trib
        for sub in spec["pasos"]:
            resto -= _bonificacion(sub, h, bi, bl, resto, tarifa, coef)
        b = cuota_trib - resto
    elif t == "tramos_base_liquidable":
        # Porcentaje aplicado a la cuota atribuible a cada tramo de base liquidable.
        b = 0.0
        filas = spec["tramos"]  # [[desde, pct], ...]
        for i, (desde, pct) in enumerate(filas):
            hasta = filas[i + 1][0] if i + 1 < len(filas) else float("inf")
            if bl > desde:
                b += pct * (tarifa.cuota(min(bl, hasta)) - tarifa.cuota(desde)) * coef
    else:
        raise ValueError(f"bonificación ISD desconocida: {t}")
    if spec.get("maximo") is not None:
        b = min(b, spec["maximo"])
    return min(b, cuota_trib)


@dataclass
class LiquidacionISD:
    ccaa: str
    anio: int
    grupo: str
    base_imponible: float
    reduccion_parentesco: float
    reducciones_propias: float
    base_liquidable: float
    cuota_integra: float
    coeficiente: float
    cuota_tributaria: float
    bonificacion: float
    a_ingresar: float

    def como_dict(self):
        d = asdict(self)
        d["tipo_medio"] = self.a_ingresar / self.base_imponible if self.base_imponible > 0 else 0.0
        return d


def _reduccion_vivienda(reg, h):
    if h.valor_vivienda <= 0:
        return 0.0
    spec = reg.get("reduccion_vivienda", "estatal")
    if spec == "estatal":
        spec = estado_isd()["otras_reducciones"]["vivienda_habitual"]
        spec = {"pct": spec["pct"], "maximo": spec["maximo_por_sujeto"], "grupos": ["I", "II"]}
    if h.grupo not in spec.get("grupos", ["I", "II"]):
        return 0.0
    pct = spec.get("pct")
    if "tramos" in spec:  # porcentaje según el valor de la vivienda adquirida (Andalucía 2018-2021)
        pct = max((t for t in spec["tramos"] if h.valor_vivienda >= t[0]), key=lambda t: t[0])[1]
    return min(pct * h.valor_vivienda, spec.get("maximo") or float("inf"))


def _con_conyuge(reg):
    """Régimen para el cónyuge: el bloque "conyuge" sustituye, grupo a grupo, las reducciones por parentesco y las
    bonificaciones, y por entero cualquier otra clave (p. ej. "reducciones_propias")."""
    r = dict(reg)
    for k, v in reg["conyuge"].items():
        if k in ("reducciones_parentesco", "bonificacion") and isinstance(v, dict):
            r[k] = {**reg.get(k, {}), **v}
        elif not k.startswith("_"):
            r[k] = v
    return r


def _subregimen_donacion(reg):
    """Las donaciones heredan tarifa y coeficientes salvo que el régimen los redefina; sin reducción
    por parentesco estatal (art. 20.2.a solo aplica a adquisiciones mortis causa)."""
    d = dict(reg.get("donaciones", {}))
    for k in ("tarifa", "coeficientes"):
        d.setdefault(k, reg.get(k, "estatal"))
    d.setdefault("reducciones_parentesco", {g: {"base": 0.0} for g in GRUPOS})
    return d


def liquidar(h: Heredero, ccaa: str, anio: int, permitir_supletorio=False, modalidad="sucesion",
             regimen_override=None) -> LiquidacionISD:
    """`regimen_override`: dict de régimen alternativo (escenarios contrafactuales, ver motor.escenario)."""
    reg = regimen_override if regimen_override is not None else _regimen_dict(ccaa, anio, permitir_supletorio)
    if h.conyuge and h.grupo == "II" and reg.get("conyuge") and modalidad == "sucesion":
        reg = _con_conyuge(reg)
    if modalidad == "donacion":
        reg = _subregimen_donacion(reg)
    elif modalidad != "sucesion":
        raise ValueError(modalidad)
    bi = h.base_imponible
    rp = _reduccion_parentesco(reg, h)
    rprop = _reducciones_propias(reg, h, bi) + (_reduccion_vivienda(reg, h) + h.otras_reducciones
                                                if modalidad == "sucesion" else 0.0)
    # Reducción adicional sobre el exceso tras las demás reducciones (Cataluña 2011-2013, art. 30 Ley 19/2010)
    for r in reg.get("reducciones_propias", []):
        if r.get("tipo") == "pct_exceso_base_con_maximo" and h.grupo in r["grupos"] and modalidad == "sucesion":
            rprop += min(r["pct"] * max(0.0, bi - rp - rprop), r["maximo"])
    # Reducción variable que completa el total de reducciones (incluida vivienda) hasta un importe (CYL 2013-)
    for r in reg.get("reducciones_propias", []):
        if r.get("tipo") == "complemento_total_hasta" and h.grupo in r["grupos"] and modalidad == "sucesion":
            if r.get("patrimonio_preexistente_max") is None or h.patrimonio_preexistente <= r["patrimonio_preexistente_max"]:
                rprop += max(0.0, r["importe"] - rp - rprop)
    rp = min(rp, bi)
    rprop = min(rprop, bi - rp)  # las reducciones no pueden superar la base (informativo; BL ya era ≥ 0)
    bl = max(0.0, bi - rp - rprop)
    tar = _tarifa(reg, h.grupo, ccaa, anio)
    ci = tar.cuota(bl)
    coefs = reg.get("coeficientes", "estatal")
    k = coeficiente(h, None if coefs == "estatal" else coefs)
    ct = ci * k
    bon = _bonificacion(_sub(reg.get("bonificacion", {}).get(h.grupo), h), h, bi, bl, ct, tar, k)
    return LiquidacionISD(ccaa, anio, h.grupo, bi, rp, rprop, bl, ci, k, ct, bon, ct - bon)


def con_ajuar(total, pct=None):
    """Base imponible incluyendo el ajuar doméstico presunto (3 % del caudal relicto, art. 15)."""
    pct = estado_isd()["ajuar_domestico_pct"] if pct is None else pct
    return total * (1 + pct)
