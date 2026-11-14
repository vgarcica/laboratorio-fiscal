"""Consolida extracciones anuales (extraccion/<fuente>/escalas_<año>.json y minimos_bonif_<año>.json)
en params/ccaa_ip/<CCAA>.json, fusionando años consecutivos con normativa idéntica.

Las bonificaciones complejas se fijan a mano en params/overrides_ip.json:
  {"MAD": {"2023-2099": {"tipo": "diferencia_itsgf"}}, ...}
Uso: python3 -m motor.consolidar_ip extraccion/aeat [--escribir]
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

from .ip import CCAA_REGIMEN_COMUN, PARAMS, RAIZ, Tarifa, ErrorTarifa

ESQUEMAS_SIMPLES = {"ninguna", "porcentaje"}


def _cargar(dir_, patron):
    out = {}
    for p in sorted(Path(dir_).glob(patron)):
        d = json.loads(p.read_text(encoding="utf-8"))
        out[int(d["anio"])] = d
    return out


def _overrides():
    p = PARAMS / "overrides_ip.json"
    if not p.exists():
        return {}
    raw = json.loads(p.read_text(encoding="utf-8"))
    out = {}
    for ccaa, rangos in raw.items():
        if ccaa.startswith("_"):
            continue
        for rango, spec in rangos.items():
            a, b = (int(x) for x in rango.split("-"))
            for y in range(a, b + 1):
                out[(ccaa, y)] = spec
    return out


def anual(dir_):
    esc = _cargar(dir_, "escalas_*.json")
    mb = _cargar(dir_, "minimos_bonif_*.json")
    ov = _overrides()
    anios = sorted(set(esc) | set(mb))
    filas, problemas = {}, []
    for y in anios:
        for c in CCAA_REGIMEN_COMUN:
            reg, fuentes, pend = {}, [], []
            # mínimo exento
            m = mb.get(y, {}).get("minimo_exento", {}).get(c)
            if m is None:
                pend.append("minimo_exento")
            else:
                reg["minimo_exento"] = None if float(m["valor"]) == 700000 else float(m["valor"])
                fuentes.append(m.get("url") or m.get("fuente", ""))
            # tarifa
            e = esc.get(y, {})
            if c in e.get("ccaa_escala_estatal", []):
                reg["tarifa"] = "estatal"
            elif c in e.get("ccaa", {}) and e["ccaa"][c].get("igual_a_estatal"):
                reg["tarifa"] = "estatal"
            elif c in e.get("ccaa", {}):
                t = e["ccaa"][c]
                try:
                    Tarifa.desde_filas(t["tarifa"], f"{c} {y}").validar()
                    reg["tarifa"] = t["tarifa"]
                    fuentes.append(t.get("url") or t.get("fuente", ""))
                except ErrorTarifa as err:
                    pend.append(f"tarifa no valida: {err}")
            else:
                pend.append("tarifa")
            # bonificación
            if (c, y) in ov:
                reg["bonificacion"] = ov[(c, y)]
            else:
                b = mb.get(y, {}).get("bonificaciones", {}).get(c)
                if b is None:
                    pend.append("bonificacion")
                elif b.get("esquema") == "ninguna":
                    reg["bonificacion"] = {"tipo": "ninguna"}
                elif b.get("esquema") == "porcentaje" and b.get("pct") is not None:
                    reg["bonificacion"] = {"tipo": "porcentaje", "pct": float(b["pct"])}
                    fuentes.append(b.get("url") or b.get("fuente", ""))
                else:
                    pend.append(f"bonificacion compleja ({b.get('esquema')}): {b.get('formula', '')[:120]}")
            filas[(c, y)] = (reg, [f for f in fuentes if f], pend)
            if pend:
                problemas.append((c, y, pend))
    return filas, problemas


def fusionar(filas):
    por_ccaa = {}
    for (c, y), (reg, fuentes, pend) in sorted(filas.items()):
        if pend:
            continue
        clave = json.dumps(reg, sort_keys=True)
        lst = por_ccaa.setdefault(c, [])
        if lst and lst[-1]["_clave"] == clave and lst[-1]["vigencia"][1] == y - 1:
            lst[-1]["vigencia"][1] = y
            lst[-1]["fuentes"] = sorted(set(lst[-1]["fuentes"]) | set(fuentes))
        else:
            lst.append({"_clave": clave, "vigencia": [y, y], **reg, "fuentes": sorted(set(fuentes)), "provisional": True})
    for c in por_ccaa:
        for r in por_ccaa[c]:
            r.pop("_clave")
    return por_ccaa


def main(argv=None):
    argv = argv or sys.argv[1:]
    dir_ = Path(argv[0]) if argv else RAIZ / "extraccion" / "aeat"
    filas, problemas = anual(dir_)
    print(f"{len(filas)} CCAA-año leídos; {len(problemas)} con pendientes")
    for c, y, p in problemas:
        print(f"  {c} {y}: {'; '.join(p)}")
    regs = fusionar(filas)
    if "--escribir" in argv:
        for c, lst in regs.items():
            (PARAMS / "ccaa_ip" / f"{c}.json").write_text(
                json.dumps({"ccaa": c, "regimenes": lst}, ensure_ascii=False, indent=1), encoding="utf-8")
        print(f"escritos {len(regs)} ficheros en params/ccaa_ip/")
    else:
        for c, lst in regs.items():
            print(c, [(r["vigencia"], r.get("minimo_exento"), "propia" if isinstance(r.get("tarifa"), list) else r.get("tarifa"),
                       r.get("bonificacion")) for r in lst])


if __name__ == "__main__":
    main()
