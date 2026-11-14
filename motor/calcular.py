"""Calculadora de un caso concreto (IP + ITSGF o ISD) con desglose paso a paso.

Ejemplos:
  python3 -m motor.calcular ip  --ccaa CAT --anio 2025 --patrimonio 5000000
  python3 -m motor.calcular ip  --ccaa MAD --anio 2025 --patrimonio 20000000 --rendimiento 0.01
  python3 -m motor.calcular isd --ccaa AND --anio 2026 --base 800000 --grupo II --vivienda 200000
  python3 -m motor.calcular isd --ccaa AST --anio 2026 --base 800000 --donacion
  python3 -m motor.calcular comparar --anio 2025 --patrimonio 5000000      (todas las CCAA, IP)
  python3 -m motor.calcular comparar --anio 2026 --base 800000 --isd       (todas las CCAA, ISD)

Importes en euros. --patrimonio es la base imponible del IP (patrimonio neto ya sin la vivienda habitual
exenta hasta 300.000 €). --rendimiento activa el límite conjunto IRPF+IP suponiendo que toda la renta es
del ahorro (rendimiento x patrimonio). En el ISD, --base es lo que recibe el heredero; --vivienda la parte
que es vivienda habitual del causante; grupos: I (<21 años), II (hijos >=21, cónyuge, padres), III, IV.
"""
from __future__ import annotations

import argparse

from . import ip, isd


def e(x):
    return f"{x:>15,.2f} €".replace(",", "X").replace(".", ",").replace("X", ".")


def pc(x):
    return f"{100 * x:>13.3f} %".replace(".", ",")


def caso_ip(a):
    c = ip.Contribuyente.tipo(a.patrimonio, a.anio, a.rendimiento)
    l = ip.liquidar(c, a.ccaa, a.anio)
    r = ip.regimen(a.ccaa, a.anio)
    print(f"IP + ITSGF  {ip.NOMBRES.get(a.ccaa, a.ccaa)} {a.anio}  "
          f"({'tarifa propia' if r.tarifa_propia else 'tarifa estatal'}; bonificación: {l.bonificacion_tipo})")
    filas = [("Base imponible", l.base_imponible), ("Mínimo exento", l.minimo_exento),
             ("Base liquidable", l.base_liquidable), ("Cuota íntegra IP", l.ip_cuota_integra),
             ("Reducción por límite conjunto", l.ip_reduccion_limite), ("Bonificación autonómica", l.ip_bonificacion),
             ("IP a ingresar (CCAA)", l.ip_a_ingresar)]
    if ip.itsgf_vigente(a.anio):
        filas += [("ITSGF cuota íntegra", l.itsgf_cuota_integra), ("ITSGF reducción límite", l.itsgf_reduccion_limite),
                  ("ITSGF a ingresar (Estado)", l.itsgf_a_ingresar)]
    filas.append(("TOTAL", l.total))
    for k, v in filas:
        print(f"  {k:<32}{e(v)}")
    print(f"  {'Tipo medio efectivo':<32}{pc(l.total / l.base_imponible)}")
    print(f"  {'Tipo marginal efectivo':<32}{pc(ip.tipo_marginal(c, a.ccaa, a.anio))}")
    if a.rendimiento is None:
        print("  (sin límite conjunto: use --rendimiento 0.01 para un patrimonio con poca renta)")


def caso_isd(a):
    h = isd.Heredero(a.base, a.grupo, a.edad, a.preexistente, a.vivienda if not a.donacion else 0.0)
    mod = "donacion" if a.donacion else "sucesion"
    l = isd.liquidar(h, a.ccaa, a.anio, modalidad=mod)
    print(f"ISD {'donación' if a.donacion else 'herencia'}  {ip.NOMBRES.get(a.ccaa, a.ccaa)} "
          f"{a.anio}  grupo {a.grupo}, {a.edad} años")
    for k, v in [("Base imponible", l.base_imponible), ("Reducción por parentesco", l.reduccion_parentesco),
                 ("Otras reducciones (propias, vivienda)", l.reducciones_propias), ("Base liquidable", l.base_liquidable),
                 ("Cuota íntegra", l.cuota_integra)]:
        print(f"  {k:<38}{e(v)}")
    print(f"  {'Coeficiente multiplicador':<38}{l.coeficiente:>15.4f}")
    for k, v in [("Cuota tributaria", l.cuota_tributaria), ("Bonificación / deducción", l.bonificacion),
                 ("A INGRESAR", l.a_ingresar)]:
        print(f"  {k:<38}{e(v)}")
    print(f"  {'Tipo medio sobre lo recibido':<38}{pc(l.a_ingresar / l.base_imponible)}")


def comparar(a):
    print(f"{'CCAA':<24}{'a ingresar':>18}{'tipo medio':>12}")
    res = []
    for cc in ip.CCAA_REGIMEN_COMUN:
        if a.isd:
            h = isd.Heredero(a.base, a.grupo, a.edad, a.preexistente, a.vivienda if not a.donacion else 0.0)
            v = isd.liquidar(h, cc, a.anio, modalidad="donacion" if a.donacion else "sucesion").a_ingresar
            b = a.base
        else:
            v = ip.liquidar(ip.Contribuyente.tipo(a.patrimonio, a.anio, a.rendimiento), cc, a.anio).total
            b = a.patrimonio
        res.append((v, cc, b))
    for v, cc, b in sorted(res):
        print(f"{ip.NOMBRES.get(cc, cc):<24}{e(v)}{pc(v / b)}")


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("modo", choices=["ip", "isd", "comparar"])
    p.add_argument("--ccaa", default="MAD", help="código: " + " ".join(ip.CCAA_REGIMEN_COMUN))
    p.add_argument("--anio", type=int, default=2025)
    p.add_argument("--patrimonio", type=float, default=5e6)
    p.add_argument("--rendimiento", type=float, default=None)
    p.add_argument("--isd", action="store_true", help="en 'comparar': ISD en lugar de IP")
    p.add_argument("--base", type=float, default=800e3)
    p.add_argument("--grupo", default="II", choices=list(isd.GRUPOS))
    p.add_argument("--edad", type=int, default=None)
    p.add_argument("--vivienda", type=float, default=0.0)
    p.add_argument("--preexistente", type=float, default=0.0, help="patrimonio preexistente del heredero")
    p.add_argument("--donacion", action="store_true")
    a = p.parse_args(argv)
    if a.edad is None:
        a.edad = 18 if a.grupo == "I" else 30 if a.grupo == "II" else 40
    a.ccaa = a.ccaa.upper()
    {"ip": caso_ip, "isd": caso_isd, "comparar": comparar}[a.modo](a)


if __name__ == "__main__":
    main()
