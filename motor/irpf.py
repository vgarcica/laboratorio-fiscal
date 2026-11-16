"""Motor del IRPF: cuota íntegra estatal y autonómica de la base general y de la base del ahorro.

  python -m motor.irpf --ccaa MAD --anio 2024 --general 150000 --ahorro 50000
  python -m motor.irpf --comparar --anio 2024 --general 150000 --ahorro 50000

Qué calcula (art. 62 a 76 de la Ley 35/2006):
  cuota estatal    = escala general estatal(BL general) + escala estatal del ahorro(BL ahorro) − mínimo
  cuota autonómica = escala autonómica de la comunidad(BL general) + escala autonómica del ahorro(BL ahorro) − mínimo
El mínimo personal se resta aplicando cada escala al propio mínimo, primero en la base general y, si sobra, en la
del ahorro (arts. 63, 66, 74 y 76).

Parámetros:
  params/irpf_autonomico.json   escalas autonómicas de la base general, 15 comunidades, 2011-2026. Las extrae y
                                autoverifica motor/parsear_irpf_hacienda.py del capítulo IV de Hacienda.
  params/irpf_estado.json       escala general estatal, escalas del ahorro y mínimo del contribuyente, cotejados
                                en el BOE y en el manual de Renta de la AEAT.

Qué NO modela (y por tanto no sirve todavía para liquidar una declaración real):
  - reducciones de la base, deducciones estatales y autonómicas, tributación conjunta;
  - mínimos por descendientes, ascendientes, edad y discapacidad, y los mínimos propios de algunas comunidades
    (se aplica a todas el mínimo estatal del contribuyente);
  - anualidades por alimentos y rentas exentas con progresividad (casos especiales de aplicación de la escala).
Si falta una escala cotejada, el motor lanza `EscalaNoDisponible` con el dato que falta en lugar de dar una cifra.
"""
from __future__ import annotations

import argparse
import json
from dataclasses import dataclass
from functools import lru_cache

from .ip import CCAA_REGIMEN_COMUN, NOMBRES, PARAMS, Tarifa


class EscalaNoDisponible(KeyError):
    """No hay escala cotejada para ese ejercicio. El mensaje dice qué dato falta."""

    def __str__(self):
        return str(self.args[0]) if self.args else ""


@lru_cache(maxsize=None)
def _estado() -> dict:
    return json.loads((PARAMS / "irpf_estado.json").read_text(encoding="utf-8"))


@lru_cache(maxsize=None)
def _autonomico() -> dict:
    return json.loads((PARAMS / "irpf_autonomico.json").read_text(encoding="utf-8"))["ccaa"]


def _vigente(lista, anio, que):
    for item in lista:
        if item["vigencia"][0] <= anio <= item["vigencia"][1]:
            if "no_disponible" in item:
                raise EscalaNoDisponible(f"{que} {anio}: {item['no_disponible']}")
            return item
    raise EscalaNoDisponible(f"{que} {anio}: fuera del periodo 2011-2026")


def _sumar(f1, f2):
    """Suma de dos escalas [base, cuota, tipo]: umbrales de ambas, tipos sumados y cuotas reintegradas."""
    Tarifa.desde_filas(f1, "escala"), Tarifa.desde_filas(f2, "gravamen complementario")     # cada una se autoverifica
    umb = sorted({f[0] for f in f1} | {f[0] for f in f2})
    tipo = lambda fs, b: next(f[2] for f in reversed(fs) if b >= f[0])      # noqa: E731
    filas, cuota = [], 0.0
    for i, u in enumerate(umb):
        if i:
            cuota += (u - umb[i - 1]) * (tipo(f1, umb[i - 1]) + tipo(f2, umb[i - 1]))
        filas.append([u, round(cuota, 2), round(tipo(f1, u) + tipo(f2, u), 6)])
    return filas


@lru_cache(maxsize=None)
def escala_general_estatal(anio: int) -> Tarifa:
    """Escala general estatal. En 2012-2014 incluye el gravamen complementario (disposición adicional 35.ª)."""
    r = _vigente(_estado()["general_estatal"], anio, "escala general estatal")
    filas = _sumar(r["filas"], r["complementario"]) if "complementario" in r else r["filas"]
    return Tarifa.desde_filas(filas, f"IRPF general estatal {anio}")


@lru_cache(maxsize=None)
def escala_general_autonomica(ccaa: str, anio: int) -> Tarifa:
    if ccaa not in _autonomico():
        raise EscalaNoDisponible(f"escala autonómica: sin parámetros para {ccaa}")
    r = _vigente(_autonomico()[ccaa], anio, f"escala autonómica de {ccaa}")
    return Tarifa.desde_filas(r["filas"], f"IRPF general {ccaa} {anio}")


@lru_cache(maxsize=None)
def escala_ahorro(anio: int):
    """(escala estatal, escala autonómica) de la base liquidable del ahorro. La autonómica la fija la ley estatal
    y es la misma en todas las comunidades. Coincide con la estatal salvo en 2012-2014 (gravamen complementario,
    solo estatal) y en 2015 (escala transitoria)."""
    r = _vigente(_estado()["ahorro"], anio, "escala del ahorro")
    est = _sumar(r["estatal"], r["estatal_complementario"]) if "estatal_complementario" in r else r["estatal"]
    return (Tarifa.desde_filas(est, f"IRPF ahorro estatal {anio}"),
            Tarifa.desde_filas(r["autonomica"], f"IRPF ahorro autonómica {anio}"))


def minimo_contribuyente(anio: int) -> float:
    return float(_vigente(_estado()["minimo_contribuyente"], anio, "mínimo del contribuyente")["valor"])


def disponible(anio: int, ccaa: str = "MAD") -> bool:
    """¿Se puede liquidar ese ejercicio (hay escala estatal, autonómica y del ahorro cotejadas)?"""
    try:
        escala_general_estatal(anio), escala_general_autonomica(ccaa, anio), escala_ahorro(anio)
        return True
    except EscalaNoDisponible:
        return False


def tipo_marginal_maximo(ccaa: str, anio: int) -> float:
    """Tipo marginal máximo de la base general: estatal más autonómico."""
    return escala_general_estatal(anio).filas[-1][2] + escala_general_autonomica(ccaa, anio).filas[-1][2]


@dataclass
class LiquidacionIRPF:
    ccaa: str
    anio: int
    base_general: float
    base_ahorro: float
    minimo: float
    estatal_general: float
    autonomica_general: float
    estatal_ahorro: float
    autonomica_ahorro: float

    @property
    def cuota_estatal(self):
        return self.estatal_general + self.estatal_ahorro

    @property
    def cuota_autonomica(self):
        return self.autonomica_general + self.autonomica_ahorro

    @property
    def cuota_ahorro(self):
        return self.estatal_ahorro + self.autonomica_ahorro

    @property
    def cuota_integra(self):
        return self.cuota_estatal + self.cuota_autonomica

    @property
    def tipo_medio(self):
        b = self.base_general + self.base_ahorro
        return self.cuota_integra / b if b > 0 else 0.0


def liquidar(base_general: float, base_ahorro: float, ccaa: str, anio: int, minimo: float | None = None,
             escala_ahorro_alt=None) -> LiquidacionIRPF:
    """Cuota íntegra del IRPF. `minimo`: mínimo personal y familiar (por defecto, el del contribuyente; 0 para
    no aplicarlo). `escala_ahorro_alt`: par (estatal, autonómica) alternativo, para escenarios."""
    bg, ba = max(0.0, base_general), max(0.0, base_ahorro)
    m = minimo_contribuyente(anio) if minimo is None else minimo
    m_g = min(m, bg)
    m_a = min(m - m_g, ba)
    eg, ag = escala_general_estatal(anio), escala_general_autonomica(ccaa, anio)
    ea, aa = escala_ahorro_alt or escala_ahorro(anio)
    return LiquidacionIRPF(ccaa, anio, bg, ba, m,
                           eg.cuota(bg) - eg.cuota(m_g), ag.cuota(bg) - ag.cuota(m_g),
                           ea.cuota(ba) - ea.cuota(m_a), aa.cuota(ba) - aa.cuota(m_a))


def cuota_ahorro(base_ahorro: float, anio: int) -> float:
    """Cuota total (estatal más autonómica) de una base del ahorro, sin mínimo personal."""
    e, a = escala_ahorro(anio)
    return e.cuota(base_ahorro) + a.cuota(base_ahorro)


def escala_desde_tramos(tramos) -> Tarifa:
    """Tarifa a partir de [(desde, tipo)], reintegrando las cuotas. Para escenarios del configurador."""
    filas, cuota = [], 0.0
    for i, (desde, tipo) in enumerate(tramos):
        if i:
            cuota += (desde - tramos[i - 1][0]) * tramos[i - 1][1]
        filas.append((desde, cuota, tipo))
    return Tarifa.desde_filas(filas, "escenario", validar=False)


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--ccaa", default="MAD")
    p.add_argument("--anio", type=int, default=2024)
    p.add_argument("--general", type=float, default=0.0, help="base liquidable general, en euros")
    p.add_argument("--ahorro", type=float, default=0.0, help="base liquidable del ahorro, en euros")
    p.add_argument("--comparar", action="store_true", help="las 15 comunidades")
    a = p.parse_args(argv)
    ccs = CCAA_REGIMEN_COMUN if a.comparar else [a.ccaa]
    print(f"IRPF {a.anio}: base general {a.general:,.0f} €, base del ahorro {a.ahorro:,.0f} €")
    print(f"  {'':<22}{'estatal':>11}{'autonómica':>12}{'del ahorro':>12}{'cuota':>11}{'tipo medio':>12}{'marginal máx.':>15}")
    for cc in ccs:
        try:
            l = liquidar(a.general, a.ahorro, cc, a.anio)
        except EscalaNoDisponible as e:
            print(f"  {NOMBRES[cc]:<22}no disponible: {e}")
            continue
        print(f"  {NOMBRES[cc]:<22}{l.cuota_estatal:11,.0f}{l.cuota_autonomica:12,.0f}{l.cuota_ahorro:12,.0f}"
              f"{l.cuota_integra:11,.0f}{100 * l.tipo_medio:11.1f}%{100 * tipo_marginal_maximo(cc, a.anio):14.1f}%")


if __name__ == "__main__":
    main()
