"""Parser automático del IP en el Cap. IV de Hacienda: tarifas y mínimo exento por CCAA-año.
Las tarifas se validan; si la columna de cuota publicada es inconsistente, se recalcula por integración
y se marca 'cuota_recalculada'. Salida: extraccion/hacienda_auto/ip_<año>.json"""
import json, re, sys
from pathlib import Path
from .ip import Tarifa, ErrorTarifa, CCAA_REGIMEN_COMUN, RAIZ
N = r"\d{1,3}(?:\.\d{3})*,\d{2}"
FILA = re.compile(rf"^\s*({N})\s+({N})\s+([\d.,]+|En adelante|en adelante)\s+(\d{{1,2}},\d{{1,3}})\s*%?\s*$")
RUIDO = re.compile(r"Tributaci.n Auton.mica|Cap.tulo IV|IV - \d+|Secretar.a General|Subdirecci.n General|^\s*\d+\s*$|Base liquidable|Hasta euros|Cuota .ntegra|Porcentaje|Resto")
num = lambda s: float(s.replace(".", "").replace(",", "."))

def tablas(lineas):
    bloques, act = [], []
    for i, l in enumerate(lineas):
        m = FILA.match(l)
        if m:
            act.append((i, m.groups()))
        elif act and l.strip() and not RUIDO.search(l):
            bloques.append(act); act = []
    if act: bloques.append(act)
    out = []
    for b in bloques:
        if len(b) < 3 or num(b[0][1][0]) != 0: continue
        filas = [[num(g[0]), num(g[1]), num(g[3]) / 100] for _, g in b]
        out.append((b[0][0] + 1, filas))
    return out

def recalcular(filas):
    f = [list(filas[0])]
    for i in range(1, len(filas)):
        f.append([filas[i][0], round(f[-1][1] + (filas[i][0] - f[-1][0]) * f[-1][2], 2), filas[i][2]])
    return f

def minimo(lineas):
    txt = "\n".join(lineas)
    m = re.search(r"M[íi]nimo [Ee]xento(.*?)(?:\n\s*Tarifa|\n\s*Escala|\n\s*Deducciones|$)", txt, re.S)
    if not m: return None, ""
    bloque = m.group(1)
    amts = re.findall(r"(\d{1,3}(?:\.\d{3})+(?:,\d{2})?)\s*(?:€|euros)", bloque)
    return (num(amts[0] if "," in amts[0] else amts[0] + ",00") if amts else None), re.sub(r"\s+", " ", bloque)[:400]

def main():
    for y in range(2011, 2027):
        d = RAIZ / "fuentes" / "txt" / str(y)
        res = {"anio": y, "ccaa": {}}
        for c in CCAA_REGIMEN_COMUN:
            p = d / f"IP_{c}.txt"
            L = p.read_text(encoding="utf-8").splitlines() if p.exists() else []
            ts = []
            for linea, filas in tablas(L):
                ok, rec = True, False
                try: Tarifa.desde_filas(filas, f"{c}{y}").validar()
                except ErrorTarifa:
                    f2 = recalcular(filas)
                    try: Tarifa.desde_filas(f2, "r").validar(); filas, rec = f2, True
                    except ErrorTarifa: ok = False
                ts.append({"linea": linea, "filas": filas, "validada": ok, "cuota_recalculada": rec})
            me, txt = minimo(L)
            res["ccaa"][c] = {"tarifas": ts, "minimo_exento_primer_importe": me, "minimo_texto": txt,
                              "fuente": f"Hacienda Cap. IV {y}, IP_{c}.txt"}
        (RAIZ / "extraccion" / "hacienda_auto" / f"ip_{y}.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
        print(y, " ".join(f"{c}:{len(v['tarifas'])}{'r' if any(t['cuota_recalculada'] for t in v['tarifas']) else ''}{'!' if any(not t['validada'] for t in v['tarifas']) else ''}/{int(v['minimo_exento_primer_importe'] or 0)//1000}k"
                        for c, v in res["ccaa"].items()))
if __name__ == "__main__": main()
