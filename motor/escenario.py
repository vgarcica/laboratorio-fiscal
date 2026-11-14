"""Escenarios contrafactuales ("¿qué pasa si...?") sobre la normativa vigente de un año.

Efecto MECÁNICO por contribuyente tipo (sin cambios de comportamiento ni ponderación por número de
contribuyentes: eso llega en los pasos 3-5). Separa lo que cambia para la CCAA (IP, ISD) y para el Estado
(ITSGF), porque en el IP una subida autonómica puede quedar compensada por una bajada del ITSGF.

Palancas (combinables):
  --factor-tipos F   multiplica todos los tipos marginales de la tarifa (1.10 = +10 %; 0 = suprimir)
  --bonif P          sustituye la bonificación autonómica por una del P (0.5 = 50 %; 0 = quitarla)
  --minimo M         (solo IP) mínimo exento en euros

Ejemplos:
  python3 -m motor.escenario ip  --anio 2025 --factor-tipos 1.10
  python3 -m motor.escenario ip  --anio 2025 --bonif 0 --ccaa MAD,AND,EXT
  python3 -m motor.escenario ip  --anio 2025 --minimo 500000 --rendimiento 0.01
  python3 -m motor.escenario isd --anio 2026 --bonif 0.99 --grupo II
  python3 -m motor.escenario isd --anio 2026 --factor-tipos 0.5 --donacion

Escribe además el detalle completo en salidas/escenario_<impuesto>_<año>.csv.
"""
from __future__ import annotations

import argparse
import copy
import csv
from dataclasses import replace

from . import ip, isd
from .calcular import e
from .panel import BASES_IP, BASES_ISD

SAL = ip.RAIZ / "salidas"


def regimen_ip(cc, anio, a):
    r = ip.regimen(cc, anio)
    cambios = {}
    if a.factor_tipos is not None:
        cambios["tarifa"] = ip.escalar_tarifa(r.tarifa, a.factor_tipos)
    if a.bonif is not None:
        cambios["bonificacion"] = {"tipo": "porcentaje", "pct": a.bonif} if a.bonif > 0 else {"tipo": "ninguna"}
    if a.minimo is not None:
        cambios["minimo_exento"] = a.minimo
    return replace(r, **cambios)


def regimen_isd(cc, anio, a, grupo):
    reg = copy.deepcopy(isd._regimen_dict(cc, anio, False))
    don = a.donacion
    if a.factor_tipos is not None:
        base_reg = isd._subregimen_donacion(reg) if don else reg
        t = isd._tarifa(base_reg, grupo, cc, anio)
        filas = [list(f) for f in ip.escalar_tarifa(t, a.factor_tipos).filas]
        if don:
            reg.setdefault("donaciones", {})["tarifa"] = filas
        else:
            reg["tarifa"] = filas
    if a.bonif is not None:
        spec = {"tipo": "porcentaje", "pct": a.bonif} if a.bonif > 0 else {"tipo": "ninguna"}
        destino = reg.setdefault("donaciones", {}) if don else reg
        destino["bonificacion"] = {**destino.get("bonificacion", {}), grupo: spec}
    return reg


def correr_ip(a, ccaa, bases):
    filas = []
    for cc in ccaa:
        alt = regimen_ip(cc, a.anio, a)
        for b in bases:
            c = ip.Contribuyente.tipo(b, a.anio, a.rendimiento)
            l0 = ip.liquidar(c, cc, a.anio)
            l1 = ip.liquidar(c, cc, a.anio, regimen_override=alt)
            filas.append(dict(ccaa=cc, base=b, actual=l0.total, escenario=l1.total,
                              d_ccaa=l1.ip_a_ingresar - l0.ip_a_ingresar,
                              d_estado=l1.itsgf_a_ingresar - l0.itsgf_a_ingresar))
    return filas


def correr_isd(a, ccaa, bases):
    filas, mod = [], "donacion" if a.donacion else "sucesion"
    edad = 18 if a.grupo == "I" else 30 if a.grupo == "II" else 40
    for cc in ccaa:
        alt = regimen_isd(cc, a.anio, a, a.grupo)
        for b in bases:
            h = isd.Heredero(b, a.grupo, edad, 0.0, 0.0)
            v0 = isd.liquidar(h, cc, a.anio, modalidad=mod).a_ingresar
            v1 = isd.liquidar(h, cc, a.anio, modalidad=mod, regimen_override=alt).a_ingresar
            filas.append(dict(ccaa=cc, base=b, actual=v0, escenario=v1, d_ccaa=v1 - v0, d_estado=0.0))
    return filas


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("impuesto", choices=["ip", "isd"])
    p.add_argument("--anio", type=int, default=2025)
    p.add_argument("--ccaa", default=None, help="lista separada por comas; por defecto las 15")
    p.add_argument("--factor-tipos", type=float, default=None)
    p.add_argument("--bonif", type=float, default=None)
    p.add_argument("--minimo", type=float, default=None)
    p.add_argument("--rendimiento", type=float, default=None, help="IP: renta del ahorro / patrimonio")
    p.add_argument("--grupo", default="II", choices=list(isd.GRUPOS))
    p.add_argument("--donacion", action="store_true")
    p.add_argument("--bases", default=None, help="bases a mostrar en pantalla, p. ej. 1e6,3e6,10e6")
    a = p.parse_args(argv)
    if a.factor_tipos is None and a.bonif is None and a.minimo is None:
        p.error("indique al menos una palanca: --factor-tipos, --bonif o --minimo")
    if a.impuesto == "isd" and a.minimo is not None:
        p.error("--minimo solo aplica al IP")
    ccaa = [c.strip().upper() for c in a.ccaa.split(",")] if a.ccaa else ip.CCAA_REGIMEN_COMUN
    todas = BASES_IP if a.impuesto == "ip" else BASES_ISD
    filas = (correr_ip if a.impuesto == "ip" else correr_isd)(a, ccaa, todas)

    SAL.mkdir(exist_ok=True)
    out = SAL / f"escenario_{a.impuesto}_{a.anio}.csv"
    with open(out, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(filas[0]) + ["d_total", "d_pct"])
        w.writeheader()
        for r in filas:
            d = r["escenario"] - r["actual"]
            w.writerow({**r, "d_total": round(d, 2), "d_pct": round(100 * d / r["actual"], 2) if r["actual"] else ""})

    mostrar = [float(x) for x in a.bases.split(",")] if a.bases else (
        [1e6, 3e6, 10e6, 40e6] if a.impuesto == "ip" else [200e3, 800e3, 2e6])
    palancas = ", ".join(f"{k}={v}" for k, v in
                         [("factor_tipos", a.factor_tipos), ("bonif", a.bonif), ("minimo", a.minimo)] if v is not None)
    extra = f", rendimiento {a.rendimiento}" if a.impuesto == "ip" and a.rendimiento else (
        f", grupo {a.grupo}{' donación' if a.donacion else ' herencia'}" if a.impuesto == "isd" else "")
    print(f"Escenario {a.impuesto.upper()} {a.anio}: {palancas}{extra}. Efecto mecánico por contribuyente.")
    for b in mostrar:
        print(f"\nBase {e(b).strip()}")
        print(f"  {'CCAA':<22}{'actual':>17}{'escenario':>17}{'Δ CCAA':>17}" + (f"{'Δ Estado':>17}" if a.impuesto == "ip" else ""))
        for r in (r for r in filas if abs(r["base"] - b) < 1):
            print(f"  {ip.NOMBRES.get(r['ccaa'], r['ccaa']):<22}{e(r['actual'])}{e(r['escenario'])}{e(r['d_ccaa'])}"
                  + (e(r["d_estado"]) if a.impuesto == "ip" else ""))
    print(f"\nDetalle de todas las bases en {out.relative_to(ip.RAIZ)}")


if __name__ == "__main__":
    main()
