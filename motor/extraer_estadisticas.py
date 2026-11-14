"""Paso 3: extrae las estadísticas observadas a CSV limpios en datos/.

  python3 -m motor.extraer_estadisticas

Fuentes (fuentes/estadisticas/):
  libros_ip_excel/  DGT, "El Impuesto sobre el Patrimonio en <año>", anexo estadístico en Excel (2011-2017)
  libros_ip_pdf/    mismos libros en PDF (2011-2022); para 2018-2022 son la única fuente
  aeat_html/        AEAT, Estadística de declarantes 2023-2024 (solo total nacional)
  recaudacion_pdf/  Inspección General, Recaudación definitiva de tributos cedidos (2014-2023) y
                    "Las Haciendas Autonómicas en cifras" (2012-2013)

Salidas:
  datos/ip_ccaa.csv         anio, ccaa, variable, declarantes, importe_meur, fuente
  datos/ip_tramos.csv       anio, tramo_desde, tramo_hasta (miles €), variable, declarantes, importe_meur, fuente
  datos/ip_nacional_aeat.csv  2023-2024: resumen nacional y tramos/decilas AEAT
  datos/recaudacion_ccaa.csv  anio_caja, ccaa, impuesto (IP|ISD), miles_eur, fuente
  datos/erratas_estadisticas.csv  incoherencias detectadas en las fuentes
Variables IP: bi, minimo, bl, ci (cuota íntegra antes del límite), ajuste_limite, ci_ajustada, bonif, cuota.
"""
from __future__ import annotations

import csv
import re
import subprocess
import unicodedata
from pathlib import Path

from .ip import RAIZ

FUENTES = RAIZ / "fuentes" / "estadisticas"
DATOS = RAIZ / "datos"

CCAA_NOMBRES = {
    "andalucia": "AND", "aragon": "ARA", "principadodeasturias": "AST", "asturias": "AST",
    "illesbalears": "BAL", "baleares": "BAL", "canarias": "CAN", "cantabria": "CNT",
    "castilla-lamancha": "CLM", "castillaleon": "CYL", "castillalamancha": "CLM", "castillayleon": "CYL", "cataluna": "CAT",
    "extremadura": "EXT", "galicia": "GAL", "comunidaddemadrid": "MAD", "madrid": "MAD",
    "regiondemurcia": "MUR", "murcia": "MUR", "larioja": "RIO", "rioja": "RIO",
    "comunidadvalenciana": "VAL", "comunitatvalenciana": "VAL", "valencia": "VAL",
    "ceuta": "CEU", "melilla": "MEL", "noresidentes": "NR", "total": "TOT",
}

VARIABLES = [  # (clave, patrón sobre el título normalizado)
    ("ajuste_limite", r"AJUSTE DE LA CUOTA"),
    ("ci_ajustada", r"CUOTA INTEGRA (DESPUES|AJUSTADA)"),
    ("ci", r"CUOTA INTEGRA ANTES"),
    ("minimo", r"MINIMO EXENTO"),
    ("bi", r"^BASE IMPONIBLE$"),
    ("bl", r"^BASE LIQUIDABLE$"),
    ("bonif", r"BONIFICACIONES AUTONOMICAS"),
    ("cuota", r"CUOTA A INGRESAR"),
]


def norm(s: str) -> str:
    s = unicodedata.normalize("NFKD", str(s)).encode("ascii", "ignore").decode()
    return re.sub(r"\s+", " ", s).strip().upper()


def codigo_ccaa(nombre: str):
    k = re.sub(r"[\s.]", "", unicodedata.normalize("NFKD", nombre).encode("ascii", "ignore").decode().lower())
    return CCAA_NOMBRES.get(k)


def variable_de_titulo(t: str):
    t = norm(re.sub(r"^\s*[A-F]\.[IVX]+\.?\s*", "", t))
    for clave, pat in VARIABLES:
        if re.search(pat, t):
            return clave
    return None


def tramo(label: str):
    """'700-800' -> (700, 800); 'Menor o igual a 700' -> (0, 700); 'Más de 100.000' -> (100000, inf)."""
    l = norm(label)
    m = re.match(r"MENOR O IGUAL A ([\d.]+)", l)
    if m:
        return 0.0, float(m.group(1).replace(".", ""))
    m = re.match(r"MAS DE ([\d.]+)", l)
    if m:
        return float(m.group(1).replace(".", "")), float("inf")
    m = re.match(r"([\d.]+)\s*-\s*([\d.]+)$", l)
    if m:
        return float(m.group(1).replace(".", "")), float(m.group(2).replace(".", ""))
    return None


# --------------------------------------------------------------------------- Excel 2011-2017
def leer_excel(anio):
    import openpyxl
    base = FUENTES / "libros_ip_excel" / f"IP_{anio}_Anexo"
    filas = []
    for f in sorted(base.rglob("*.xlsx")):
        ws = openpyxl.load_workbook(f, data_only=True, read_only=True).worksheets[0]
        rows = [list(r) for r in ws.iter_rows(values_only=True)]
        textos = [c for r in rows[:15] for c in r if isinstance(c, str)]
        if len(textos) < 2:
            continue
        bloque, titulo = norm(textos[0]), textos[1]
        if "TOTAL DECLARANTES" in bloque:
            tipo = "tramos"
        elif "TERRITORIAL" in bloque:
            tipo = "ccaa"
        else:
            continue
        var = variable_de_titulo(titulo)
        if var is None:
            continue
        # columnas: la fila de cabecera con 'Número' y 'Millones de euros'
        cN = cI = None
        for r in rows[:20]:
            for j, c in enumerate(r):
                if isinstance(c, str) and norm(c) == "NUMERO" and cN is None:
                    cN = j
                if isinstance(c, str) and "MILLONES" in norm(c) and cI is None:
                    cI = j
        if cN is None or cI is None:
            continue
        for r in rows:
            lab = next((c for c in r[:cN] if isinstance(c, str)), None)
            if lab is None or not isinstance(r[cN], (int, float)):
                continue
            n, imp = r[cN], r[cI] if isinstance(r[cI], (int, float)) else 0.0
            if tipo == "ccaa":
                cc = codigo_ccaa(lab)
                if cc:
                    filas.append(dict(anio=anio, tipo="ccaa", clave=cc, variable=var, declarantes=int(n),
                                      importe_meur=float(imp), fuente=f"DGT libro IP {anio} Excel {f.name}"))
            else:
                t = tramo(lab) if norm(lab) != "TOTAL" else ("TOTAL",)
                if t:
                    filas.append(dict(anio=anio, tipo="tramos", clave=t, variable=var, declarantes=int(n),
                                      importe_meur=float(imp), fuente=f"DGT libro IP {anio} Excel {f.name}"))
    return filas


# --------------------------------------------------------------------------- PDF
NUM = re.compile(r"^-?[\d.]+(,\d+)?%?$|^-$")


def _num(tok):
    if tok == "-":
        return 0.0
    return float(tok.rstrip("%").replace(".", "").replace(",", "."))


def fuentes_pdf(carpeta: Path, patron: str):
    """PDFs de una carpeta, o sus .txt ya extraídos si el PDF no se distribuye (paquete ligero)."""
    pdfs = {p.stem: p for p in carpeta.glob(patron + ".pdf")}
    for t in carpeta.glob(patron + ".txt"):
        pdfs.setdefault(t.stem, t.with_suffix(".pdf"))
    return [pdfs[k] for k in sorted(pdfs)]


def texto_pdf(pdf: Path) -> list[str]:
    cache = pdf.with_suffix(".txt")
    if not cache.exists():
        subprocess.run(["pdftotext", "-layout", str(pdf), str(cache)], check=True)
    return cache.read_text(encoding="utf-8", errors="ignore").splitlines()


TITULO_PDF = re.compile(r"^\s*([A-F])\.([IVX]+)\.\s+([A-ZÁÉÍÓÚÑ ]{6,}.*)$")


def leer_pdf(anio):
    lineas = texto_pdf(FUENTES / "libros_ip_pdf" / f"Libro_IP_{anio}.pdf")
    filas, vistos = [], set()
    i = 0
    while i < len(lineas):
        m = TITULO_PDF.match(lineas[i])
        if not m or "...." in lineas[i] or m.group(3).strip() != m.group(3).strip().upper():
            i += 1
            continue
        letra, var = m.group(1), variable_de_titulo(m.group(3))
        if var is None:
            i += 1
            continue
        bloque = []
        for j in range(i + 1, min(i + 45, len(lineas))):
            l = lineas[j].strip()
            if not l:
                continue
            toks = l.split()
            # etiqueta = tokens iniciales hasta el primer número que no forma parte de la etiqueta de tramo
            k = 0
            etiqueta = []
            if re.match(r"^(Menor|Más|[\d.]+-[\d.]+)", l):
                mt = re.match(r"^(Menor o igual a [\d.]+|Más de [\d.]+|[\d.]+-[\d.]+)\s+(.*)$", l)
                if not mt:
                    continue
                etiqueta, resto = mt.group(1), mt.group(2).split()
            else:
                while k < len(toks) and not NUM.match(toks[k]):
                    k += 1
                etiqueta, resto = " ".join(toks[:k]), toks[k:]
            nums = [t for t in resto if NUM.match(t) and not t.endswith("%")]
            if not etiqueta or len(nums) < 2:
                continue
            bloque.append((etiqueta, _num(nums[0]), _num(nums[1])))
            if norm(etiqueta) == "TOTAL":
                break
        i += 1
        if not bloque:
            continue
        es_ccaa = sum(1 for e, *_ in bloque if codigo_ccaa(e)) >= 10
        es_tramos = sum(1 for e, *_ in bloque if tramo(e)) >= 10
        tipo = "ccaa" if es_ccaa else "tramos" if es_tramos and letra == "A" else None
        if tipo is None or (tipo, var) in vistos:
            continue
        vistos.add((tipo, var))
        for e_, n, imp in bloque:
            clave = codigo_ccaa(e_) if tipo == "ccaa" else (("TOTAL",) if norm(e_) == "TOTAL" else tramo(e_))
            if clave:
                filas.append(dict(anio=anio, tipo=tipo, clave=clave, variable=var, declarantes=int(n),
                                  importe_meur=imp, fuente=f"DGT libro IP {anio} PDF anexo {letra}.{m.group(2)}"))
    return filas


# --------------------------------------------------------------------------- AEAT HTML 2023-2024
def leer_aeat_html():
    import pandas as pd
    out = []
    for f in sorted((FUENTES / "aeat_html").glob("AEAT_*_*.html")):
        anio, tipo = re.match(r"AEAT_(\d{4})_(\w+)\.html", f.name).groups()
        t = pd.read_html(f, decimal=",", thousands=".")[0]
        t.columns = [" ".join(dict.fromkeys(str(x) for x in c)) if isinstance(c, tuple) else str(c) for c in t.columns]
        for _, r in t.iterrows():
            vals = list(r.values)
            out.append(dict(anio=int(anio), tabla=tipo, etiqueta=str(vals[0]), **{
                f"c{j}": v for j, v in enumerate(vals[1:], 1)}))
    return out


# --------------------------------------------------------------------------- AEAT 2023-2024 por CCAA
FILAS_RESUMEN = {  # etiqueta normalizada -> variable (mismo significado que en los libros DGT)
    "BASE IMPONIBLE": "bi", "BASE LIQUIDABLE": "bl", "029 CUOTA INTEGRA": "ci",
    "040 TOTAL CUOTA INTEGRA": "ci_ajustada", "050 IMPORTE DE LA BONIFICACION AUTONOMICA": "bonif",
    "RESULTADO DE LA DECLARACION": "cuota", "026 REDUCCION EN CONCEPTO DE MINIMO EXENTO": "minimo",
    "030 SUMAS BI DE IRPF": "bi_irpf", "034 CUOTAS INTEGRAS DEL IRPF": "cuota_irpf",
    "038 EXCESO (037-033)": "exceso_limite",
}


def _ent(v):
    try:
        return float(str(v).replace(".", "").replace(",", "."))
    except ValueError:
        return 0.0


def leer_aeat_ccaa():
    """Resumen del impuesto por CCAA (AEAT 2023-2024) y recaudación conjunta IP+ITSGF por territorios."""
    import pandas as pd
    d = FUENTES / "aeat_ccaa"
    filas, itsgf = [], []
    for f in sorted(d.glob("AEAT_*_resumen_*.html")):
        anio, cc = re.match(r"AEAT_(\d{4})_resumen_(\w+)\.html", f.name).groups()
        t = pd.read_html(f, decimal=",", thousands=".")[0]
        for _, r in t.iterrows():
            var = FILAS_RESUMEN.get(norm(r.iloc[0]))
            if var:
                filas.append(dict(anio=int(anio), ccaa=cc, variable=var, declarantes=int(_ent(r.iloc[1])),
                                  importe_meur=round(_ent(r.iloc[2]) / 1e6, 4), fuente=f"AEAT estadística IP {anio}, resumen {cc}"))
    for f in sorted(d.glob("AEAT_*_recaudacion_ip_itsgf.html")):
        anio = int(re.search(r"(\d{4})", f.name).group(1))
        t = pd.read_html(f, decimal=",", thousands=".")[0]
        for _, r in t.iterrows():
            nombre = norm(r.iloc[0])
            cc = codigo_ccaa(str(r.iloc[0])) or {"OTROS TERRITORIOS": "OTROS", "OTROS": "OTROS",
                                                   "TOTAL TERRITORIOS SE": "RESTO", "RESTO": "RESTO"}.get(nombre)
            if cc:
                itsgf.append(dict(anio=anio, territorio=cc, declarantes_714=int(_ent(r.iloc[1])),
                                  declarantes_con_cuota=int(_ent(r.iloc[2])),
                                  cuota_ip_mas_itsgf_meur=round(_ent(r.iloc[4]) / 1e6, 4),
                                  fuente=f"AEAT estadística IP {anio}, recaudación IP e ITSGF"))
    return filas, itsgf


# --------------------------------------------------------------------------- recaudación
REC_CCAA = re.compile(r"^\s*([A-Za-zÁÉÍÓÚáéíóúñÑ .\-]+?)\s{2,}(-?[\d.]+(?:,\d+)?)\s+(-?[\d.]+(?:,\d+)?)\s")


def _miles(tok):
    return float(tok.replace(".", "").replace(",", "."))


def _anexo_i(lin):
    """Anexo I de la Recaudación definitiva: secciones por concepto (1.ª Patrimonio, 2.ª Sucesiones y
    Donaciones), filas por CCAA y servicio territorial con [año, año-1, ...]. Primera aparición = CCAA."""
    secs, cur = [], None
    for l in lin:
        if "Ingresos aplicados" in l and "Incremento" in l:
            cur = {}
            secs.append(cur)
            continue
        if cur is None:
            continue
        m = re.match(r"^\s*([A-Za-zÁÉÍÓÚáéíóúñÑ .\-]+?)\s{2,}(-?[\d.]+)\s+(-?[\d.]+)\s", l)
        if m:
            cc = codigo_ccaa(m.group(1))
            if cc and cc not in cur:
                cur[cc] = (_miles(m.group(2)), _miles(m.group(3)))
    return [x for x in secs if len(x) >= 15]


def _tabla3(lin):
    ini = next((i for i, l in enumerate(lin) if re.search(r"Tabla 3\.", l)
                and any(REC_CCAA.match(x) for x in lin[i:i + 12])), None)
    out = {}
    if ini is None:
        return out
    for l in lin[ini:ini + 40]:
        m = REC_CCAA.match(l)
        if m and codigo_ccaa(m.group(1)):
            out[codigo_ccaa(m.group(1))] = (_miles(m.group(2)), _miles(m.group(3)))
            if codigo_ccaa(m.group(1)) == "TOT":
                break
    return out


def leer_recaudacion():
    """Devuelve (filas, contrastes). Fuente principal: Anexo I de cada Recaudación definitiva (año corriente);
    la columna del año anterior y la tabla 3 sirven de contraste."""
    out, contrastes = [], []
    d = FUENTES / "recaudacion_pdf"
    previos = {}
    for pdf in fuentes_pdf(d, "RecaudacionDefinitiva*"):
        anio = int(re.search(r"(\d{4})", pdf.name).group(1))
        lin = texto_pdf(pdf)
        secs = _anexo_i(lin)
        t3 = _tabla3(lin)
        for k, imp in ((0, "IP"), (1, "ISD")):
            for cc, (cur, prev) in secs[k].items():
                out.append(dict(anio_caja=anio, ccaa=cc, impuesto=imp, miles_eur=cur,
                                fuente=f"IG Recaudación definitiva {anio}, anexo I"))
                previos[(anio - 1, cc, imp)] = (prev, f"IG Recaudación definitiva {anio}, anexo I (año anterior)")
                if cc in t3 and abs(t3[cc][k] - cur) > 1:
                    contrastes.append(dict(anio=anio, donde=f"recaudación {imp} anexo I vs tabla 3", clave=cc,
                                           detalle=f"{cur:.0f} vs {t3[cc][k]:.0f}"))
    for pdf in fuentes_pdf(d, "HaciendasAutonomicasEnCifras_*"):
        anio = int(re.search(r"(\d{4})", pdf.name).group(1))
        lin = texto_pdf(pdf)
        for imp, patron, col in (("ISD", r"RECAUDACIÓN REAL DE TRIBUTOS CEDIDOS NO SUJETOS A LIQUIDACIÓN", 2),
                                 ("IP", r"OTROS TRIBUTOS: IMPUESTO SOBRE EL PATRIMONIO E IMPUESTO SOBRE", 0)):
            ini = next(i for i, l in enumerate(lin) if re.search(patron, l))
            for l in lin[ini:ini + 45]:
                m = re.match(r"^\s*([A-ZÁÉÍÓÚÑ .\-]+?)\s{2,}(.*)$", l)
                if not m or not codigo_ccaa(m.group(1)):
                    continue
                nums = re.findall(r"-?[\d.]+,\d{2}", m.group(2))
                if len(nums) > col:
                    cc = codigo_ccaa(m.group(1))
                    v = _miles(nums[col])
                    out.append(dict(anio_caja=anio, ccaa=cc, impuesto=imp, miles_eur=v,
                                    fuente=f"Las Haciendas Autonómicas en cifras {anio}"))
                    if cc == "TOT":
                        break
    ya = {(r["anio_caja"], r["ccaa"], r["impuesto"]): r for r in out}
    for k, (v, f) in previos.items():
        if k in ya:
            if abs(ya[k]["miles_eur"] - v) > max(2.0, 0.01 * abs(v)):
                contrastes.append(dict(anio=k[0], donde=f"recaudación {k[2]} revisión", clave=k[1],
                                       detalle=f"{ya[k]['fuente']}: {ya[k]['miles_eur']:.0f}; {f}: {v:.0f}"))
        else:
            out.append(dict(anio_caja=k[0], ccaa=k[1], impuesto=k[2], miles_eur=v, fuente=f))
    return sorted(out, key=lambda r: (r["impuesto"], r["anio_caja"], r["ccaa"])), contrastes


# --------------------------------------------------------------------------- principal
def escribir(nombre, filas, campos):
    DATOS.mkdir(exist_ok=True)
    with open(DATOS / nombre, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=campos, extrasaction="ignore")
        w.writeheader()
        w.writerows(filas)


def main():
    ip_rows, erratas = [], []
    fuente_anio = {}
    for anio in range(2011, 2023):
        filas = leer_excel(anio) if anio <= 2017 else []
        pdf = leer_pdf(anio)
        if filas:
            # contraste Excel-PDF del mismo año (comprueba el lector de PDF)
            ex = {(r["tipo"], str(r["clave"]), r["variable"]): r for r in filas}
            for r in pdf:
                k = (r["tipo"], str(r["clave"]), r["variable"])
                if k in ex and (abs(ex[k]["declarantes"] - r["declarantes"]) > 0
                                or abs(ex[k]["importe_meur"] - r["importe_meur"]) > 0.051 + 1e-4 * abs(r["importe_meur"])):
                    erratas.append(dict(anio=anio, donde="Excel vs PDF", clave=k, detalle=f"excel {ex[k]['declarantes']} / "
                                        f"{ex[k]['importe_meur']:.1f} ; pdf {r['declarantes']} / {r['importe_meur']:.1f}"))
        else:
            filas = pdf
        fuente_anio[anio] = "Excel" if anio <= 2017 else "PDF"
        # coherencia: suma de CCAA = TOTAL y total territorial = total nacional por tramos
        for var in {r["variable"] for r in filas}:
            cc = [r for r in filas if r["tipo"] == "ccaa" and r["variable"] == var]
            tr = [r for r in filas if r["tipo"] == "tramos" and r["variable"] == var]
            tot_cc = next((r for r in cc if r["clave"] == "TOT"), None)
            tot_tr = next((r for r in tr if r["clave"] == ("TOTAL",)), None)
            if tot_cc:
                s = sum(r["importe_meur"] for r in cc if r["clave"] != "TOT")
                if abs(s - tot_cc["importe_meur"]) > max(1.0, 0.002 * abs(s)):
                    erratas.append(dict(anio=anio, donde="suma CCAA", clave=var, detalle=f"suma {s:.1f} vs total {tot_cc['importe_meur']:.1f}"))
            if tot_cc and tot_tr and tot_cc["declarantes"] != tot_tr["declarantes"]:
                erratas.append(dict(anio=anio, donde="N territorial vs tramos", clave=var,
                                    detalle=f"territorial {tot_cc['declarantes']} vs tramos {tot_tr['declarantes']}"))
        ip_rows += filas
    cc_rows = [dict(anio=r["anio"], ccaa=r["clave"], variable=r["variable"], declarantes=r["declarantes"],
                    importe_meur=round(r["importe_meur"], 4), fuente=r["fuente"]) for r in ip_rows if r["tipo"] == "ccaa"]
    tr_rows = []
    for r in ip_rows:
        if r["tipo"] != "tramos":
            continue
        d, h = ("TOTAL", "TOTAL") if r["clave"] == ("TOTAL",) else r["clave"]
        tr_rows.append(dict(anio=r["anio"], tramo_desde=d, tramo_hasta=h, variable=r["variable"],
                            declarantes=r["declarantes"], importe_meur=round(r["importe_meur"], 4), fuente=r["fuente"]))
    a_cc, a_itsgf = leer_aeat_ccaa()
    for anio in sorted({r["anio"] for r in a_cc}):
        xs = [r for r in a_cc if r["anio"] == anio]
        for var in {r["variable"] for r in xs}:
            vs = [r for r in xs if r["variable"] == var]
            vs.append(dict(anio=anio, ccaa="TOT15", variable=var, declarantes=sum(r["declarantes"] for r in vs),
                           importe_meur=round(sum(r["importe_meur"] for r in vs), 4), fuente="suma de las 15 CCAA"))
            cc_rows.extend(vs)
    # IP+ITSGF por territorio menos la cuota IP de la CCAA = ITSGF (solo AND, CAT, GAL, MAD se publican aparte)
    ip_res = {(r["anio"], r["ccaa"]): r["importe_meur"] for r in a_cc if r["variable"] == "cuota"}
    for r in a_itsgf:
        if (r["anio"], r["territorio"]) in ip_res:
            r["cuota_ip_meur"] = ip_res[(r["anio"], r["territorio"])]
            r["itsgf_meur"] = round(r["cuota_ip_mas_itsgf_meur"] - r["cuota_ip_meur"], 4)
    escribir("ip_itsgf_territorios.csv", a_itsgf, ["anio", "territorio", "declarantes_714", "declarantes_con_cuota",
                                                    "cuota_ip_mas_itsgf_meur", "cuota_ip_meur", "itsgf_meur", "fuente"])
    escribir("ip_ccaa.csv", cc_rows, ["anio", "ccaa", "variable", "declarantes", "importe_meur", "fuente"])
    escribir("ip_tramos.csv", tr_rows, ["anio", "tramo_desde", "tramo_hasta", "variable", "declarantes", "importe_meur", "fuente"])
    aeat = leer_aeat_html()
    campos = ["anio", "tabla", "etiqueta"] + sorted({k for r in aeat for k in r if k.startswith("c")}, key=lambda s: int(s[1:]))
    escribir("ip_nacional_aeat.csv", aeat, campos)
    rec, contr = leer_recaudacion()
    erratas += contr
    escribir("recaudacion_ccaa.csv", rec, ["anio_caja", "ccaa", "impuesto", "miles_eur", "fuente"])
    for imp in ("IP", "ISD"):
        for a in sorted({r["anio_caja"] for r in rec}):
            xs = [r for r in rec if r["anio_caja"] == a and r["impuesto"] == imp]
            tot = next((r["miles_eur"] for r in xs if r["ccaa"] == "TOT"), None)
            s = sum(r["miles_eur"] for r in xs if r["ccaa"] != "TOT")
            n = sum(1 for r in xs if r["ccaa"] != "TOT")
            if tot is None or n != 15 or abs(s - tot) > 3:
                erratas.append(dict(anio=a, donde=f"recaudación {imp}", clave=n, detalle=f"suma {s:.0f} vs total {tot}"))
    escribir("erratas_estadisticas.csv", erratas, ["anio", "donde", "clave", "detalle"])
    print(f"ip_ccaa.csv: {len(cc_rows)} filas; ip_tramos.csv: {len(tr_rows)}; recaudacion: {len(rec)}; "
          f"aeat: {len(aeat)}; incidencias: {len(erratas)}")
    for e in erratas:
        print("  ", e)


if __name__ == "__main__":
    main()


# --------------------------------------------------------------------------- IRPF por CCAA y tramos (AEAT)
def leer_irpf_ccaa():
    """Tablas por tramos de rendimientos e imputaciones (AEAT, Estadística de declarantes del IRPF), por CCAA.

    Devuelve filas: anio, ccaa, tabla (bi_ahorro, bi_general, gp_ahorro, rcm_ahorro_i), partida, tramo
    (límite inferior en miles de €; 'neg' para negativo y cero), liquidaciones (total del tramo),
    liquidaciones_partida, importe_eur."""
    import html as H
    import pandas as pd
    raiz = FUENTES / "irpf_ccaa" / "irpf_ccaa"
    out = []
    for f in sorted(raiz.glob("*/*/*.html")):
        anio, cc = int(f.parent.parent.name), f.parent.name
        h = f.read_text(encoding="utf-8", errors="ignore")
        m = re.search(r"INFORMACI(?:Ó|&Oacute;)N SOBRE LA PARTIDA\s*([\w.]+)", h)
        partida = m.group(1) if m else ""
        t = pd.read_html(f, decimal=",", thousands=".")[0]
        for _, r in t.iterrows():
            lab = H.unescape(str(r.iloc[0])).strip()
            if lab.lower().startswith("negativo"):
                tramo = "neg"
            elif lab.lower().startswith("mayor"):
                tramo = "601"
            elif lab.lower().startswith("total"):
                tramo = "total"
            else:
                mm = re.match(r"\(?\s*([\d.,]+)\s*-", lab)
                if not mm:
                    continue
                tramo = mm.group(1).replace(",", ".")
            vals = [(0.0 if pd.isna(v) else float(v)) if isinstance(v, (int, float)) else _ent(v)
                    for v in r.iloc[1:].tolist()]
            out.append(dict(anio=anio, ccaa=cc, tabla=f.stem, partida=partida, tramo=tramo,
                            liquidaciones=int(vals[0]), liquidaciones_partida=int(vals[2]), importe_eur=vals[4]))
    return out
