"""Coteja dos extracciones independientes de parámetros del IP (p. ej. AEAT vs Hacienda Cap. IV).

Uso: python3 -m motor.cotejar_fuentes extraccion/aeat extraccion/hacienda
Compara por CCAA-año: mínimo exento, tarifa (fila a fila, ±0,01) y esquema/porcentaje de bonificación.
"""
import json
import sys
from pathlib import Path

from .ip import CCAA_REGIMEN_COMUN


def _carga(d, patron):
    out = {}
    for p in Path(d).glob(patron):
        j = json.loads(p.read_text(encoding="utf-8"))
        out[int(j["anio"])] = j
    return out


def _tarifa(esc, c):
    if c in esc.get("ccaa_escala_estatal", []):
        return "estatal"
    t = esc.get("ccaa", {}).get(c)
    if not t:
        return None
    if t.get("igual_a_estatal"):
        return "estatal"
    return t.get("tarifa")


def _igual_tarifa(a, b):
    if a is None or b is None:
        return None
    if isinstance(a, str) or isinstance(b, str):
        return a == b
    if len(a) != len(b):
        return False
    return all(abs(x - y) <= 0.011 for fa, fb in zip(a, b) for x, y in zip(fa, fb))


def main(argv=None):
    argv = argv or sys.argv[1:]
    A, B = argv[0], argv[1]
    ea, eb = _carga(A, "escalas_*.json"), _carga(B, "escalas_*.json")
    ma, mb = _carga(A, "minimos_bonif_*.json"), _carga(B, "minimos_bonif_*.json")
    anios = sorted(set(ea) & set(eb))
    n = dif = 0
    for y in anios:
        for c in CCAA_REGIMEN_COMUN:
            msgs = []
            ta, tb = _tarifa(ea[y], c), _tarifa(eb[y], c)
            it = _igual_tarifa(ta, tb)
            if it is False:
                # tarifas propias numéricamente iguales a la estatal cuentan como estatal
                msgs.append(f"tarifa {'estatal' if ta == 'estatal' else 'propia'} vs {'estatal' if tb == 'estatal' else 'propia'}"
                            + ("" if isinstance(ta, str) or isinstance(tb, str) else " (filas distintas)"))
            va = ma.get(y, {}).get("minimo_exento", {}).get(c, {}).get("valor")
            vb = mb.get(y, {}).get("minimo_exento", {}).get(c, {}).get("valor")
            if va is not None and vb is not None and float(va) != float(vb):
                msgs.append(f"mínimo {va} vs {vb}")
            ba = ma.get(y, {}).get("bonificaciones", {}).get(c, {})
            bb = mb.get(y, {}).get("bonificaciones", {}).get(c, {})
            if ba and bb and (ba.get("esquema") != bb.get("esquema") or (ba.get("pct") or 0) != (bb.get("pct") or 0)):
                msgs.append(f"bonif {ba.get('esquema')}/{ba.get('pct')} vs {bb.get('esquema')}/{bb.get('pct')}")
            n += 1
            if msgs:
                dif += 1
                print(f"{y} {c}: " + "; ".join(msgs))
    print(f"{n} CCAA-año cotejados en {anios}; {dif} con diferencias")


if __name__ == "__main__":
    main()
