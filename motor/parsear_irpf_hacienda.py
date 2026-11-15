"""Escalas autonómicas del IRPF (base liquidable general) por comunidad y ejercicio, del Cap. IV de Hacienda.

  python -m motor.parsear_irpf_hacienda            -> params/irpf_autonomico.json + extraccion/irpf/informe.csv
  python -m motor.parsear_irpf_hacienda --ver AND 2019   muestra las tablas halladas en ese capítulo

Fuente: `fuentes/txt/<año>/completo.txt` (texto literal de *Tributación Autonómica. Medidas <año>*, capítulo IV).
En la sección de IRPF de cada comunidad se localizan las tablas con filas

    base liquidable hasta | cuota íntegra | resto de base liquidable | tipo aplicable

y se elige la del ejercicio del capítulo: la rotulada «Ejercicio <año>» si la hay; si no, la que el texto
previo asigna a ese ejercicio; si no, la primera tabla tras «escala autonómica».

Autoverificación (como en el IP): la tarifa se reintegra tipo a tipo y debe reproducir la cuota publicada en cada
umbral, y la columna «resto» debe ser la diferencia entre umbrales. Cada comunidad-año queda con un estado:
  ok          todo cuadra al céntimo (±0,02 €)
  corregida   una celda del texto no cuadra con las demás y se sustituye por el valor que impone la integración
              (errata de la fuente o de la conversión del PDF); se anota cuál
  sin_tabla, incompleta, incoherente
              no se ha encontrado la tabla, se corta sin tramo final o no cuadra: queda sin parámetros (no se inventa)
La ley estatal fija la escala del ahorro (las comunidades no pueden cambiarla): no aparece en el capítulo IV.
"""
from __future__ import annotations

import argparse
import csv
import json
import re

from .ip import RAIZ, CCAA_REGIMEN_COMUN
from .irpf_tipos import TXT, seccion_irpf, trozos_ccaa

SALIDA = RAIZ / "params" / "irpf_autonomico.json"
INFORME = RAIZ / "extraccion" / "irpf" / "informe.csv"
TOL = 0.02
NUM = r"\d{1,3}(?:\.\d{3})*(?:[.,]\d{1,2})?|\d+(?:,\d{1,2})?"
FILA = re.compile(rf"^\s*({NUM})\s+({NUM})\s+([\d.,]+|En adelante|en adelante|Resto|resto)\s+({NUM})\s*%?\s*$")
CABECERA = re.compile(r"^\s*(?:(?:Base|base|liquidable|liquidables|Hasta|Desde|Cuota|[ií]ntegra|Resto|resto|Tipo|aplicable|"
                      r"Porcentaje|[Ee]uros|\(%\)|%)\s*)+$")
# Último tramo descrito en texto: «Cuando la base liquidable sea superior a 60.000,00 euros la cuota íntegra será de
# 8.716,67 euros más la cantidad resultante de aplicar el tipo del 22,70% a la parte ... que exceda de 60.000 euros»
COLA = re.compile(rf"superior a ({NUM}) euros.{{0,40}}?cuota [ií]ntegra ser[áa] de ({NUM}) euros.{{0,120}}?tipo del ({NUM})\s*%")
# Mobiliario de página que puede partir una tabla: número de página, pie «IV - 34» y cabecera del documento.
RUIDO = re.compile(r"^\s*(\d{1,3}|IV\s*-\s*\d+|Secretar[ií]a General.*|Subdirecci[oó]n General.*|"
                   r"Tributaci[oó]n Auton[oó]mica\. Medidas.*)\s*$")


FINAL = "en adelante"       # marca del último tramo en la columna «resto»


def _num(s: str) -> float:
    s = s.strip()
    m = re.fullmatch(r"(\d{1,3}(?:\.\d{3})*)\.(\d{2})", s)      # errata: punto decimal («21.894.72»)
    if m and s.count(".") >= 2:
        return float(m.group(1).replace(".", "") + "." + m.group(2))
    return float(s.replace(".", "").replace(",", "."))


def tablas(trozo):
    """[(línea inicial, contexto previo, filas brutas)] con filas = [(base, cuota, resto | None, tipo %)]."""
    out, i = [], 0
    while i < len(trozo):
        if not FILA.match(trozo[i]):
            i += 1
            continue
        ini, filas, j = i, [], i
        while j < len(trozo):
            m = FILA.match(trozo[j])
            if m:
                if not re.match(r"\d", m.group(3)):
                    resto = FINAL
                else:
                    try:
                        resto = _num(m.group(3))
                    except ValueError:       # celda ilegible («55.00000»): el umbral siguiente la sustituye
                        resto = None
                filas.append((_num(m.group(1)), _num(m.group(2)), resto, _num(m.group(4))))
                j += 1
            elif not trozo[j].strip() or RUIDO.match(trozo[j]) or CABECERA.match(trozo[j]):
                j += 1          # líneas en blanco, saltos de página y cabeceras repetidas dentro de una tabla
            else:
                break
            if filas and filas[-1][2] is FINAL:
                break
        if filas and filas[-1][2] is not FINAL:
            m = COLA.search(" ".join(l.strip() for l in trozo[j:j + 8]))
            if m:
                filas.append((_num(m.group(1)), _num(m.group(2)), FINAL, _num(m.group(3))))
        ctx = " ".join(l.strip() for l in trozo[max(0, ini - 16):ini]
                       if l.strip() and not RUIDO.match(l) and not CABECERA.match(l))
        if len(filas) >= 3 and filas[0][0] == 0.0:
            out.append((ini, ctx, filas))
        i = max(j, i + 1)
    return out


def _ejercicios(ctx: str):
    """Ejercicios a los que el texto inmediatamente anterior asigna la tabla."""
    m = re.findall(r"Ejercicio (\d{4})\s*:?\s*$", ctx)
    if m:
        return {int(m[-1])}
    # «durante el ejercicio 2019», «durante los ejercicios 2020, 2021, 2022 y 2023»: vale la última mención del
    # párrafo que introduce la tabla (el contexto no incluye cabeceras ni saltos de página)
    ms = list(re.finditer(r"durante (?:el|los) eje\w*\s+((?:\d{4}(?:,| y | a )?\s*)+)", ctx[-700:]))
    if ms:
        m = ms[-1]
        an = [int(x) for x in re.findall(r"\d{4}", m.group(1))]
        if " a " in m.group(1) and len(an) == 2:
            an = list(range(an[0], an[1] + 1))
        return set(an)
    return set()


def elegir(trozo, anio):
    ts = [t for t in tablas(trozo)]
    if not ts:
        return None, "sin tabla"
    for t in ts:
        if anio in _ejercicios(t[1]):
            return t, "rotulada con el ejercicio"
    for t in ts:
        if re.search(r"escala auton[oó]mica", t[1], re.I) and not _ejercicios(t[1]):
            return t, "primera escala autonómica"
    libres = [t for t in ts if not _ejercicios(t[1])]
    return (libres[0], "primera tabla") if libres else (None, "solo tablas de otros ejercicios")


def verificar(filas):
    """Devuelve (filas [base, cuota, tipo], estado, nota). Reintegra y, si una sola celda desentona, la corrige."""
    if filas[-1][2] is not FINAL:
        return None, "incompleta", f"la tabla se corta en {filas[-1][0]:.2f} sin tramo final"
    bases = [f[0] for f in filas]
    cuotas = [f[1] for f in filas]
    tipos = [f[3] / 100 for f in filas]
    restos = [f[2] for f in filas]
    notas = []
    # 1) umbrales frente a la columna «resto»
    for k in range(len(filas) - 1):
        if restos[k] not in (None, FINAL) and abs(bases[k] + restos[k] - bases[k + 1]) > TOL:
            # ¿qué umbral cuadra con la integración de cuotas?
            alt = bases[k] + restos[k]
            ok_pub = abs(cuotas[k] + (bases[k + 1] - bases[k]) * tipos[k] - cuotas[k + 1]) <= TOL
            ok_alt = abs(cuotas[k] + (alt - bases[k]) * tipos[k] - cuotas[k + 1]) <= TOL
            if ok_alt and not ok_pub:
                notas.append(f"umbral {bases[k + 1]:.2f} -> {alt:.2f} (por la columna resto y la cuota)")
                bases[k + 1] = alt
            elif not ok_pub:
                notas.append(f"resto de la fila {k + 1} no cuadra con los umbrales")
    # 2) cuotas frente a la integración de tipos
    malas = []
    for k in range(1, len(filas)):
        esp = cuotas[k - 1] + (bases[k] - bases[k - 1]) * tipos[k - 1]
        if abs(esp - cuotas[k]) > TOL:
            malas.append((k, esp))
    for k, esp in malas:
        # una cuota errónea rompe su fila y, si las siguientes son coherentes entre sí partiendo de ella, también
        # la siguiente. Se acepta la corrección si con la cuota esperada la fila siguiente cuadra.
        sig_ok = k + 1 >= len(filas) or abs(esp + (bases[k + 1] - bases[k]) * tipos[k] - cuotas[k + 1]) <= TOL
        if sig_ok:
            notas.append(f"cuota en {bases[k]:.2f}: {cuotas[k]:.2f} -> {esp:.2f} (integración)")
            cuotas[k] = round(esp, 2)
    # comprobación final
    for k in range(1, len(filas)):
        if abs(cuotas[k - 1] + (bases[k] - bases[k - 1]) * tipos[k - 1] - cuotas[k]) > TOL:
            return None, "incoherente", "; ".join(notas) or "la integración no reproduce las cuotas"
    if any(tipos[k] < tipos[k - 1] - 1e-9 for k in range(1, len(tipos))):
        return None, "incoherente", "tipos no crecientes"
    out = [[bases[k], cuotas[k], round(tipos[k], 6)] for k in range(len(filas))]
    return out, ("corregida" if notas else "ok"), "; ".join(notas)


def extraer():
    res = {}
    for d in sorted(TXT.glob("20*")):
        anio = int(d.name)
        lineas = (d / "completo.txt").read_text(encoding="utf-8").splitlines()
        trozos = trozos_ccaa(seccion_irpf(lineas))
        for cc in CCAA_REGIMEN_COMUN:
            if cc not in trozos:
                res[(anio, cc)] = dict(estado="sin_tabla", nota="comunidad no localizada en la sección de IRPF")
                continue
            t, como = elegir(trozos[cc], anio)
            if t is None:
                res[(anio, cc)] = dict(estado="sin_tabla", nota=como)
                continue
            filas, estado, nota = verificar(t[2])
            res[(anio, cc)] = dict(estado=estado, nota=nota, como=como, filas=filas, linea=t[0])
    return res


def consolidar(res):
    """{cc: [{vigencia: [a, b], filas, fuentes, estado}]} uniendo ejercicios consecutivos con la misma escala."""
    out = {}
    for cc in CCAA_REGIMEN_COMUN:
        regs = []
        for anio in sorted(a for (a, c) in res if c == cc):
            r = res[(anio, cc)]
            if not r.get("filas"):
                continue
            if regs and regs[-1]["vigencia"][1] == anio - 1 and regs[-1]["filas"] == r["filas"]:
                regs[-1]["vigencia"][1] = anio
                regs[-1]["fuentes"].append(f"Hacienda Cap. IV {anio}")
            else:
                regs.append(dict(vigencia=[anio, anio], filas=r["filas"], fuentes=[f"Hacienda Cap. IV {anio}"]))
            if r["estado"] == "corregida":
                regs[-1].setdefault("correcciones", []).append(f"{anio}: {r['nota']}")
        out[cc] = regs
    return out


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--ver", nargs=2, metavar=("CCAA", "AÑO"))
    a = p.parse_args(argv)
    if a.ver:
        cc, anio = a.ver[0], int(a.ver[1])
        lineas = (TXT / str(anio) / "completo.txt").read_text(encoding="utf-8").splitlines()
        tr = trozos_ccaa(seccion_irpf(lineas))[cc]
        for ini, ctx, filas in tablas(tr):
            print(f"--- línea {ini}; ejercicios {_ejercicios(ctx) or '-'}; contexto: ...{ctx[-200:]}")
            for f in filas:
                print("   ", f)
        print("elegida:", elegir(tr, anio)[1])
        return
    res = extraer()
    INFORME.parent.mkdir(parents=True, exist_ok=True)
    with open(INFORME, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["anio", "ccaa", "estado", "tramos", "tipo_max_pct", "seleccion", "nota"])
        for (anio, cc), r in sorted(res.items()):
            fl = r.get("filas")
            w.writerow([anio, cc, r["estado"], len(fl) if fl else "", round(100 * fl[-1][2], 2) if fl else "",
                        r.get("como", ""), r.get("nota", "")])
    datos = dict(_meta=("Escalas autonómicas del IRPF sobre la base liquidable general. Filas [base_desde, cuota, tipo]. "
                        "Generado por motor/parsear_irpf_hacienda.py desde fuentes/txt/<año>/completo.txt; no editar a "
                        "mano. Estado de cada comunidad-año en extraccion/irpf/informe.csv."),
                 ccaa=consolidar(res))
    SALIDA.write_text(json.dumps(datos, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")
    from collections import Counter
    c = Counter(r["estado"] for r in res.values())
    print("Escalas autonómicas del IRPF:", dict(c), "de", len(res))
    for (anio, cc), r in sorted(res.items()):
        if r["estado"] != "ok":
            print(f"  {anio} {cc}: {r['estado']}: {r.get('nota', '')[:150]}")


if __name__ == "__main__":
    main()
