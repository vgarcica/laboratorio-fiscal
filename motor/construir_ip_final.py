"""Construye extraccion/final/{escalas,minimos_bonif}_<año>.json (2011-2026) combinando:
tarifas parseadas de Hacienda Cap. IV (hacienda_auto), mínimos 2011-2018 y 2026 leídos de Cap. IV,
mínimos y bonificaciones 2019-2025 de la AEAT (cotejados con Cap. IV). Bonificaciones complejas en overrides_ip.json."""
import json
from .ip import CCAA_REGIMEN_COMUN, RAIZ, tarifa_ip_estatal
EX = RAIZ / "extraccion"
SEL = {("AND", 2021): 0}  # dos tablas: la de 0,22 % rige en 2021 (REAF comparativa 2021-2022); la de 0,20 % es 2022
MANUAL_TARIFA = {("BAL", y): [[0,0,0.002],[170472.04,340.95,0.003],[340937.94,852.35,0.005],[681869.75,2557.00,0.009],
    [1363739.51,8693.83,0.013],[2727479.00,26422.44,0.017],[5454958.00,72789.58,0.021],[10909915.99,187343.70,0.025]] for y in (2011, 2012)}
def M(**k): return k
MIN = {}  # mínimos 2011-2018 y 2026 (Cap. IV); resto 700000
for y in range(2011, 2019):
    MIN[("CAT", y)] = 700000 if y == 2011 else 500000
    MIN[("MAD", y)] = 112000 if y == 2011 else 700000
    if y == 2015: MIN[("ARA", y)] = 500000
    if y >= 2016: MIN[("ARA", y)] = 400000; MIN[("EXT", y)] = 500000; MIN[("VAL", y)] = 600000
MIN.update({("CAT",2026):500000,("EXT",2026):500000,("BAL",2026):3000000,("VAL",2026):2000000})
def iguales(a, b): return len(a) == len(b) and all(abs(fa[0]-fb[0]) <= 0.06 and abs(fa[1]-fb[1]) <= 0.06 and abs(fa[2]-fb[2]) < 1e-9 for fa, fb in zip(a, b))
def main():
    for y in range(2011, 2027):
        auto = json.load(open(EX / "hacienda_auto" / f"ip_{y}.json"))["ccaa"]
        aeat_mb = EX / "aeat" / f"minimos_bonif_{y}.json"
        aeat_mb = json.load(open(aeat_mb)) if aeat_mb.exists() and 2019 <= y <= 2025 else None
        est = [list(f) for f in tarifa_ip_estatal(y).filas]
        esc = {"anio": y, "ccaa": {}, "ccaa_escala_estatal": []}
        mb = {"anio": y, "minimo_exento": {}, "bonificaciones": {}}
        for c in CCAA_REGIMEN_COMUN:
            ts = [t for t in auto[c]["tarifas"] if t["validada"]]
            if (c, y) in MANUAL_TARIFA: ts = [{"filas": MANUAL_TARIFA[(c, y)], "linea": "manual"}]
            if len(ts) > 1:
                if (c, y) in SEL: ts = [ts[SEL[(c, y)]]]
                else:
                    no_est = [t for t in ts if not iguales(t["filas"], est)]
                    largas = sorted(no_est or ts, key=lambda t: -len(t["filas"]))
                    ts = [largas[0]] if not (c == "GAL" and y in (2023, 2024)) else [{"filas": est}]
            if not ts or iguales(ts[0]["filas"], est):
                esc["ccaa_escala_estatal"].append(c)
            else:
                esc["ccaa"][c] = {"tarifa": ts[0]["filas"], "validada": True,
                                  "fuente": f"Hacienda Cap. IV {y}, IP_{c}.txt línea {ts[0]['linea']}"}
            if aeat_mb:
                v = aeat_mb["minimo_exento"][c]["valor"]; f = "AEAT " + str(aeat_mb["minimo_exento"][c].get("url", ""))[:90]
            else:
                v = MIN.get((c, y), 700000); f = f"Hacienda Cap. IV {y}, IP_{c}.txt"
            mb["minimo_exento"][c] = {"valor": v, "fuente": f}
            b = (aeat_mb or {}).get("bonificaciones", {}).get(c)
            mb["bonificaciones"][c] = ({"esquema": b["esquema"], "pct": b.get("pct"), "fuente": "AEAT"} if b and b["esquema"] in ("ninguna", "porcentaje")
                                       else {"esquema": "ninguna", "fuente": f"Hacienda Cap. IV {y} (bonificaciones generales en overrides_ip.json)"})
        json.dump(esc, open(EX / "final" / f"escalas_{y}.json", "w"), ensure_ascii=False, indent=1)
        json.dump(mb, open(EX / "final" / f"minimos_bonif_{y}.json", "w"), ensure_ascii=False, indent=1)
    precedencia_aeat()
    for y in range(2011, 2027):
        print(y, "propias:", " ".join(sorted(json.load(open(EX / "final" / f"escalas_{y}.json"))["ccaa"])))

def precedencia_aeat():
    """2023-2025: escalas AEAT (verificadas, REAF 60/60). CAT: escala transitoria de 9 tramos 2022-2026
    (DL 16/2022, prorrogada por DLeg 1/2024 DT 1ª). AND 2026: estatal (como 2024-2025, Ley 7/2024)."""
    cat9 = json.load(open(EX / "aeat" / "escalas_2024.json"))["ccaa"]["CAT"]
    for y in range(2022, 2027):
        p = EX / "final" / f"escalas_{y}.json"; f = json.load(open(p))
        if 2023 <= y <= 2025:
            a = json.load(open(EX / "aeat" / f"escalas_{y}.json"))
            f["ccaa"] = {c: v for c, v in a["ccaa"].items() if not v.get("igual_a_estatal")}
            f["ccaa_escala_estatal"] = sorted(set(a["ccaa_escala_estatal"]) | {c for c, v in a["ccaa"].items() if v.get("igual_a_estatal")})
        else:
            f["ccaa"]["CAT"] = dict(cat9, fuente="Escala transitoria DL 16/2022 / DLeg 1/2024 DT 1ª (tabla AEAT 2024)")
            if "CAT" in f["ccaa_escala_estatal"]: f["ccaa_escala_estatal"].remove("CAT")
            if y == 2026:
                # AND (Ley 7/2024) y GAL (art. 13 bis suspendido por DT 3ª mientras rija el ITSGF): estatal, como 2024-2025
                for c in ("AND", "GAL"):
                    f["ccaa"].pop(c, None)
                f["ccaa_escala_estatal"] = sorted(set(f["ccaa_escala_estatal"]) | {"AND", "GAL"})
        json.dump(f, open(p, "w"), ensure_ascii=False, indent=1)
if __name__ == "__main__": main()
