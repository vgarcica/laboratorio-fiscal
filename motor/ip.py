"""Motor de cálculo del Impuesto sobre el Patrimonio (IP) y del ITSGF por CCAA y ejercicio.

Orden de liquidación (por contribuyente, obligación personal, régimen común):
  1. Base imponible IP  = patrimonio neto - exenciones (vivienda habitual hasta 300 k, empresa familiar...)
  2. Base liquidable    = BI - mínimo exento (autonómico si existe; si no, estatal)
  3. Cuota íntegra      = tarifa autonómica (o estatal supletoria) sobre la BL
  4. Límite conjunto    : CI_IP + CI_IRPF <= 60 % BI_IRPF; reducción <= 80 % de CI_IP
  5. Bonificación autonómica (porcentaje, umbral, diferencia con ITSGF...)
  6. ITSGF (2022-): BL = BI - 700 k; tarifa 0 % hasta 3 M; límite IRPF+IP+ITSGF <= 60 %;
     se deduce la cuota de IP satisfecha; resultado >= 0.

Todo el detalle normativo vive en params/ (JSON con fuentes); este módulo solo es lógica.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field, asdict
from functools import lru_cache
from pathlib import Path
from typing import Optional

RAIZ = Path(__file__).resolve().parent.parent
PARAMS = RAIZ / "params"

CCAA_REGIMEN_COMUN = [
    "AND", "ARA", "AST", "BAL", "CAN", "CNT", "CLM", "CYL",
    "CAT", "EXT", "GAL", "MAD", "MUR", "RIO", "VAL",
]
NOMBRES = {
    "AND": "Andalucía", "ARA": "Aragón", "AST": "Asturias", "BAL": "Illes Balears",
    "CAN": "Canarias", "CNT": "Cantabria", "CLM": "Castilla-La Mancha", "CYL": "Castilla y León",
    "CAT": "Cataluña", "EXT": "Extremadura", "GAL": "Galicia", "MAD": "Madrid",
    "MUR": "Región de Murcia", "RIO": "La Rioja", "VAL": "Comunitat Valenciana",
}

TOL_CUOTA = 0.02  # EUR: tolerancia al reproducir la cuota publicada en cada umbral


# --------------------------------------------------------------------------- tarifas
class ErrorTarifa(ValueError):
    pass


@dataclass(frozen=True)
class Tarifa:
    """Tarifa progresiva por tramos. filas = [(base_desde, cuota_publicada, tipo_marginal), ...]."""
    filas: tuple
    etiqueta: str = ""

    @classmethod
    def desde_filas(cls, filas, etiqueta="", validar=True):
        t = cls(tuple(tuple(float(x) for x in f) for f in filas), etiqueta)
        if validar:
            t.validar()
        return t

    def validar(self):
        f = self.filas
        if not f or f[0][0] != 0.0:
            raise ErrorTarifa(f"{self.etiqueta}: la primera fila debe empezar en base 0")
        for i in range(1, len(f)):
            if f[i][0] <= f[i - 1][0]:
                raise ErrorTarifa(f"{self.etiqueta}: umbrales no crecientes en fila {i}")
            if f[i][2] < f[i - 1][2]:
                raise ErrorTarifa(f"{self.etiqueta}: tipo marginal decreciente en fila {i} (no progresiva)")
            esperado = f[i - 1][1] + (f[i][0] - f[i - 1][0]) * f[i - 1][2]
            if abs(esperado - f[i][1]) > TOL_CUOTA:
                raise ErrorTarifa(
                    f"{self.etiqueta}: la cuota publicada en {f[i][0]:,.2f} es {f[i][1]:,.2f} "
                    f"pero la integración de tipos da {esperado:,.2f} (dif {esperado - f[i][1]:+.2f})"
                )

    def cuota(self, base: float) -> float:
        if base <= 0:
            return 0.0
        f = self.filas
        for i in range(len(f) - 1, -1, -1):
            if base >= f[i][0]:
                return f[i][1] + (base - f[i][0]) * f[i][2]
        return 0.0

    def marginal(self, base: float) -> float:
        f = self.filas
        for i in range(len(f) - 1, -1, -1):
            if base >= f[i][0]:
                return f[i][2]
        return f[0][2]


def _en_vigencia(v, anio):
    return v[0] <= anio <= v[1]


@lru_cache(maxsize=None)
def estado() -> dict:
    return json.loads((PARAMS / "estado.json").read_text(encoding="utf-8"))


def _por_vigencia(lista, anio, que):
    for item in lista:
        if _en_vigencia(item["vigencia"], anio):
            return item
    raise KeyError(f"No hay {que} estatal vigente en {anio}")


@lru_cache(maxsize=None)
def tarifa_ip_estatal(anio: int) -> Tarifa:
    item = _por_vigencia(estado()["ip"]["tarifas_estatales"], anio, "tarifa IP")
    return Tarifa.desde_filas(item["filas"], f"IP estatal {anio}")


@lru_cache(maxsize=None)
def tarifa_itsgf() -> Tarifa:
    return Tarifa.desde_filas(estado()["itsgf"]["filas"], "ITSGF")


def minimo_exento_estatal(anio):
    return _por_vigencia(estado()["ip"]["minimo_exento_estatal"], anio, "mínimo exento")["valor"]


def itsgf_vigente(anio):
    return _en_vigencia(estado()["itsgf"]["vigencia"], anio)


def cuota_irpf_ahorro(base: float, anio: int) -> float:
    item = _por_vigencia(estado()["irpf_ahorro"]["escalas"], anio, "escala del ahorro")
    filas = item["filas"]
    cuota = 0.0
    for i, (desde, tipo) in enumerate(filas):
        hasta = filas[i + 1][0] if i + 1 < len(filas) else float("inf")
        if base > desde:
            cuota += (min(base, hasta) - desde) * tipo
    return cuota


# --------------------------------------------------------------------------- régimen autonómico
@lru_cache(maxsize=None)
def _fichero_ccaa(ccaa: str) -> Optional[dict]:
    p = PARAMS / "ccaa_ip" / f"{ccaa}.json"
    if not p.exists():
        return None
    return json.loads(p.read_text(encoding="utf-8"))


@dataclass
class Regimen:
    ccaa: str
    anio: int
    minimo_exento: float
    tarifa: Tarifa
    tarifa_propia: bool
    bonificacion: dict
    fuente: str = ""
    provisional: bool = True


@lru_cache(maxsize=None)
def regimen(ccaa: str, anio: int, permitir_supletorio: bool = False) -> Regimen:
    """Normativa IP aplicable a un residente en `ccaa` en el ejercicio `anio` (devengo 31-dic)."""
    datos = _fichero_ccaa(ccaa)
    if datos is None:
        if not permitir_supletorio:
            raise KeyError(f"Sin parámetros para {ccaa}")
        return Regimen(ccaa, anio, minimo_exento_estatal(anio), tarifa_ip_estatal(anio), False,
                       {"tipo": "ninguna"}, "supletorio estatal", True)
    for r in datos["regimenes"]:
        if _en_vigencia(r["vigencia"], anio):
            me = r.get("minimo_exento")
            me = minimo_exento_estatal(anio) if me is None else float(me)
            filas = r.get("tarifa")
            if filas is None or filas == "estatal":
                tar, propia = tarifa_ip_estatal(anio), False
            else:
                tar, propia = Tarifa.desde_filas(filas, f"IP {ccaa} {r['vigencia']}"), True
            return Regimen(ccaa, anio, me, tar, propia, r.get("bonificacion", {"tipo": "ninguna"}),
                           "; ".join(r.get("fuentes", [])), r.get("provisional", True))
    raise KeyError(f"{ccaa}: ningún régimen cubre {anio}")


# --------------------------------------------------------------------------- contribuyente
@dataclass
class Contribuyente:
    """Situación patrimonial y de renta. Importes en EUR a 31-dic.

    base_imponible_ip: patrimonio neto ya descontadas exenciones (vivienda habitual hasta 300 k,
        empresa familiar, etc.). Es la variable de la rejilla de contribuyentes tipo.
    bi_irpf / cuota_irpf: base imponible y cuota íntegra del IRPF computables para el límite
        conjunto (excluidas ganancias patrimoniales a más de un año). None => sin límite.
    frac_no_productiva: fracción de la base liquidable correspondiente a elementos no
        susceptibles de producir rendimientos (su cuota no es reducible por el límite).
    """
    base_imponible_ip: float
    bi_irpf: Optional[float] = None
    cuota_irpf: Optional[float] = None
    frac_no_productiva: float = 0.0

    @classmethod
    def tipo(cls, base_imponible_ip, anio, rendimiento=None, frac_no_productiva=0.0, ccaa=None, renta_general=0.0):
        """Contribuyente tipo: renta del ahorro = rendimiento × base imponible IP, más una renta general opcional.

        Sin `ccaa` (uso original): toda la renta es del ahorro y su cuota sale de la escala total del ahorro, que
        es la misma en todas las comunidades. Con `ccaa`: la cuota íntegra del IRPF la da `motor.irpf` con la
        escala autonómica de esa comunidad y el mínimo del contribuyente, lo que permite añadir renta general
        (trabajo, actividades) al límite conjunto."""
        if rendimiento is None and not renta_general:
            return cls(base_imponible_ip, None, None, frac_no_productiva)
        ahorro = (rendimiento or 0.0) * base_imponible_ip
        if ccaa is None:
            if renta_general:
                raise ValueError("La renta general necesita la comunidad (ccaa) para aplicar su escala autonómica")
            return cls(base_imponible_ip, ahorro, cuota_irpf_ahorro(ahorro, anio), frac_no_productiva)
        from . import irpf
        liq = irpf.liquidar(renta_general, ahorro, ccaa, anio)
        return cls(base_imponible_ip, renta_general + ahorro, liq.cuota_integra, frac_no_productiva)


def _reduccion_limite(ci_reducible, ci_total, suma_cuotas, bi_irpf, pct, red_max):
    exceso = suma_cuotas - pct * bi_irpf
    if exceso <= 0:
        return 0.0
    return min(exceso, red_max * ci_total, ci_reducible)


# --------------------------------------------------------------------------- liquidación
@dataclass
class Liquidacion:
    ccaa: str
    anio: int
    base_imponible: float
    minimo_exento: float
    base_liquidable: float
    ip_cuota_integra: float
    ip_reduccion_limite: float
    ip_tras_limite: float
    ip_bonificacion: float
    ip_a_ingresar: float
    itsgf_base_liquidable: float = 0.0
    itsgf_cuota_integra: float = 0.0
    itsgf_reduccion_limite: float = 0.0
    itsgf_tras_limite: float = 0.0
    itsgf_a_ingresar: float = 0.0
    limite_aplicado: bool = False
    tarifa_propia: bool = False
    bonificacion_tipo: str = "ninguna"

    @property
    def total(self):
        return self.ip_a_ingresar + self.itsgf_a_ingresar

    def como_dict(self):
        d = asdict(self)
        d["total"] = self.total
        d["tipo_medio"] = self.total / self.base_imponible if self.base_imponible > 0 else 0.0
        return d


def _itsgf_tras_limite(c: Contribuyente, anio, ip_tras_limite):
    est = estado()["itsgf"]
    bl = max(0.0, c.base_imponible_ip - est["minimo_exento"])
    ci = tarifa_itsgf().cuota(bl)
    red = 0.0
    if c.bi_irpf is not None and ci > 0:
        lim = est["limite_conjunto"]
        ci_prod = ci * (1 - c.frac_no_productiva)
        ip_tl_prod = ip_tras_limite * (1 - c.frac_no_productiva)
        red = _reduccion_limite(ci_prod, ci,
                                c.cuota_irpf + ip_tl_prod + ci_prod, c.bi_irpf,
                                lim["pct_base_irpf"], lim["reduccion_maxima"])
    return bl, ci, red, ci - red


def _bonificacion(spec: dict, c: Contribuyente, anio, ip_tras_limite, itsgf_tras):
    """Importe de la bonificación autonómica sobre la cuota IP tras el límite."""
    t = spec.get("tipo", "ninguna")
    if t == "ninguna":
        return 0.0
    if t == "porcentaje":
        return spec["pct"] * ip_tras_limite
    if t == "diferencia_itsgf":
        # Bonificación = cuota IP tras límite - cuota ITSGF tras límite (>= 0).
        # Si el ITSGF no está vigente, opera como bonificación del 100 %.
        if not itsgf_vigente(anio):
            return ip_tras_limite
        return max(0.0, ip_tras_limite - itsgf_tras)
    if t == "umbral":
        # Si la base de referencia no supera el umbral, se aplica `debajo`; si lo supera, `encima`.
        ref = c.base_imponible_ip if spec.get("referencia", "base_imponible") == "base_imponible" else c.base_imponible_ip
        sub = spec["debajo"] if ref <= spec["umbral"] else spec["encima"]
        return _bonificacion(sub, c, anio, ip_tras_limite, itsgf_tras)
    if t == "porcentaje_menos_itsgf":
        # Bonificación porcentual minorada en el ITSGF *a pagar* tras dicha bonificación
        # (DT 3ª.Dos Ley 10/2023 de Galicia): b = max(0, pct * ip_tl - max(0, itsgf_tras - (1 - pct) * ip_tl))
        # = max(0, min(pct * ip_tl, ip_tl - itsgf_tras)). Verificado sobre 1.747 M714 reales de Galicia 2023.
        b = spec["pct"] * ip_tras_limite
        if itsgf_vigente(anio):
            itsgf_a_pagar = max(0.0, itsgf_tras - (1.0 - spec["pct"]) * ip_tras_limite)
            b -= itsgf_a_pagar
        return max(0.0, b)
    raise ValueError(f"Tipo de bonificación desconocido: {t}")


def escalar_tarifa(t: Tarifa, factor: float, etiqueta="") -> Tarifa:
    """Misma tarifa con todos los tipos marginales multiplicados por `factor` (cuotas reintegradas)."""
    filas, cuota = [], 0.0
    for i, (desde, _, tipo) in enumerate(t.filas):
        if i:
            cuota += (desde - t.filas[i - 1][0]) * t.filas[i - 1][2] * factor
        filas.append((desde, cuota, tipo * factor))
    return Tarifa.desde_filas(filas, etiqueta or f"{t.etiqueta} x{factor}")


def liquidar(c: Contribuyente, ccaa: str, anio: int, permitir_supletorio=False,
             regimen_override: Optional[Regimen] = None) -> Liquidacion:
    """`regimen_override`: régimen alternativo (escenarios contrafactuales, ver motor.escenario)."""
    if anio in estado()["ip"]["anios_suprimido"]:
        raise ValueError(f"{anio}: IP suprimido mediante bonificación estatal del 100 %")
    r = regimen_override or regimen(ccaa, anio, permitir_supletorio)
    bi = c.base_imponible_ip
    bl = max(0.0, bi - r.minimo_exento)
    ci = r.tarifa.cuota(bl)

    red = 0.0
    if c.bi_irpf is not None and ci > 0:
        lim = estado()["ip"]["limite_conjunto"]
        # Art. 31.Uno LIP: la cuota de elementos no susceptibles de producir rendimientos
        # queda excluida tanto de la suma de cuotas como de la reducción del límite conjunto.
        ci_prod = ci * (1 - c.frac_no_productiva)
        red = _reduccion_limite(ci_prod, ci, ci_prod + c.cuota_irpf, c.bi_irpf,
                                lim["pct_base_irpf"], lim["reduccion_maxima"])
    ip_tl = ci - red

    if itsgf_vigente(anio):
        g_bl, g_ci, g_red, g_tl = _itsgf_tras_limite(c, anio, ip_tl)
    else:
        g_bl = g_ci = g_red = g_tl = 0.0

    bonif = min(ip_tl, _bonificacion(r.bonificacion, c, anio, ip_tl, g_tl))
    ip_pagar = ip_tl - bonif
    g_pagar = max(0.0, g_tl - ip_pagar) if itsgf_vigente(anio) else 0.0

    return Liquidacion(
        ccaa, anio, bi, r.minimo_exento, bl, ci, red, ip_tl, bonif, ip_pagar,
        g_bl, g_ci, g_red, g_tl, g_pagar,
        limite_aplicado=(red > 0 or g_red > 0), tarifa_propia=r.tarifa_propia,
        bonificacion_tipo=r.bonificacion.get("tipo", "ninguna"),
    )


def tipo_marginal(c: Contribuyente, ccaa, anio, delta_rel=0.001, **kw) -> float:
    """Tipo marginal efectivo total (IP + ITSGF) por diferencia finita sobre la base imponible."""
    d = max(1.0, delta_rel * c.base_imponible_ip)
    c2 = Contribuyente(c.base_imponible_ip + d,
                       None if c.bi_irpf is None else c.bi_irpf * (c.base_imponible_ip + d) / c.base_imponible_ip,
                       None, c.frac_no_productiva)
    if c.bi_irpf is not None:
        c2.cuota_irpf = cuota_irpf_ahorro(c2.bi_irpf, anio)
    return (liquidar(c2, ccaa, anio, **kw).total - liquidar(c, ccaa, anio, **kw).total) / d
