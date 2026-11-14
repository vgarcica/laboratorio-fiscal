"""Extracción del IP autonómico 2011-2026 desde Hacienda, Tributación Autonómica. Medidas <año>, Cap. IV.

Lee SOLO fuentes/txt/<año>/IP.txt (texto verbatim de pdftotext -layout) y IP_<CCAA>.txt (para delimitar secciones).
Las cifras de las tarifas se leen del texto (no se teclean); mínimos y bonificaciones se fijan aquí con
anclas literales que el script busca en el documento de CADA año: si un ancla no aparece, el script falla.
Cada dato sale con fuente = página del documento + líneas de IP.txt + texto literal.

Uso:  python3 -I extraccion/generar_hacienda_ip.py   (escribe extraccion/hacienda/*.json)
"""
from __future__ import annotations

import bisect
import json
import re
import sys
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))
from motor.ip import Tarifa, ErrorTarifa  # noqa: E402

TXT = RAIZ / "fuentes" / "txt"
OUT = RAIZ / "extraccion" / "hacienda"
CCAA = "AND ARA AST BAL CAN CNT CLM CYL CAT EXT GAL MAD MUR RIO VAL".split()
ANIOS = list(range(2011, 2027))
DB = "re:(?i)deducciones y bonificaciones"
NHC = "No ha ejercido competencias"
SUPUESTO_ITSGF = ("Medida condicionada a la vigencia del ITSGF. El Cap. IV no recoge la vigencia del impuesto estatal; "
                  "se supone vigente en 2022-2026 (params/estado.json: Ley 38/2022, prorrogado por RDL 8/2023).")


# ----------------------------------------------------------------------------- utilidades de texto
def norm(s: str) -> str:
    s = re.sub(r"\s+", " ", s)
    return re.sub(r" (?=[%€])", "", s)


NUM = r"(?<![\d.,])\d{1,3}(?:\.\d{3})*(?:,\d+)?(?!\d)"
TOK = re.compile(r"[Ee]n adelante|" + NUM)


def dnum(t: str) -> Decimal:
    return Decimal(t.replace(".", "").replace(",", "."))


class Doc:
    def __init__(self, y: int):
        self.y = y
        self.lines = (TXT / str(y) / "IP.txt").read_text(encoding="utf-8").split("\n")
        self.sec = {}
        for c in CCAA:
            sub = (TXT / str(y) / f"IP_{c}.txt").read_text(encoding="utf-8").split("\n")
            k = min(5, len(sub))
            off = next(i for i in range(len(self.lines) - k + 1) if self.lines[i:i + k] == sub[:k])
            self.sec[c] = (off + 1, off + len(sub))
        self.pags = [(i, int(m.group(1))) for i, l in enumerate(self.lines, 1)
                     if (m := re.fullmatch(r"\s*(?:IV - )?(\d{1,3})\s*", l))]
        comp = (TXT / str(y) / "completo.txt").read_text(encoding="utf-8").split("\n")[:60]
        self.actualizado = next((norm(l).strip() for l in comp if "Actualizado a" in l), "")
        self._cache = {}

    def pag(self, n):
        for i, p in self.pags:
            if i >= n:
                return p
        return None

    def texto(self, c):
        if c not in self._cache:
            a, b = self.sec[c]
            s, starts, nums = "", [], []
            for n in range(a, b + 1):
                t = norm(self.lines[n - 1]).strip()
                if t:
                    starts.append(len(s)); nums.append(n); s += t + " "
            self._cache[c] = (s, starts, nums)
        return self._cache[c]

    def linea_de(self, c, pos):
        s, starts, nums = self.texto(c)
        return nums[bisect.bisect_right(starts, pos) - 1]

    def buscar(self, c, anclas):
        """Busca las anclas en orden dentro de la sección c; devuelve dict con líneas, páginas y texto literal."""
        s, starts, nums = self.texto(c)
        pos, hits = 0, []
        for a in anclas:
            if a.startswith("re:"):
                m = re.compile(a[3:]).search(s, pos)
                if not m:
                    raise LookupError(f"{self.y} {c}: ancla no encontrada: {a!r}")
                i, j = m.start(), m.end()
            else:
                an = norm(a)
                i = s.find(an, pos)
                if i < 0:
                    raise LookupError(f"{self.y} {c}: ancla no encontrada: {a!r}")
                j = i + len(an)
            hits.append((i, j, s[i:j])); pos = j
        l0, l1 = self.linea_de(c, hits[0][0]), self.linea_de(c, hits[-1][1] - 1)
        k0 = nums.index(l0); k1 = nums.index(l1)
        lit = s[starts[k0]: starts[k1 + 1] if k1 + 1 < len(starts) else len(s)].strip()
        if len(lit) > 900:
            lit = lit[:900] + " […]"
        return {"l0": l0, "l1": l1, "hits": hits, "literal": lit}

    def fuente(self, r):
        p0, p1 = self.pag(r["l0"]), self.pag(r["l1"])
        pp = f"p. {p0}" if p0 == p1 else f"pp. {p0}-{p1}"
        ll = f"l. {r['l0']}" if r["l0"] == r["l1"] else f"l. {r['l0']}-{r['l1']}"
        return f"Hacienda, Tributación Autonómica. Medidas {self.y}, Cap. IV, {pp}; fuentes/txt/{self.y}/IP.txt {ll}"

    def tabla(self, c, anclas, nfilas):
        r = self.buscar(c, anclas)
        a, b = self.sec[c]
        filas, lineas, n = [], [], r["l1"]
        while n <= b and len(filas) < nfilas:
            toks = TOK.findall(self.lines[n - 1])
            if len(toks) == 4 and (filas or dnum(toks[0]) == 0):
                filas.append(toks); lineas.append(n)
            n += 1
        if len(filas) != nfilas:
            raise LookupError(f"{self.y} {c}: tabla tras {anclas} con {len(filas)} filas (esperadas {nfilas})")
        if not re.fullmatch(r"[Ee]n adelante", filas[-1][2]):
            raise LookupError(f"{self.y} {c}: la última fila no termina en 'en adelante': {filas[-1]}")
        intro = {"l0": r["l0"], "l1": lineas[0] - 1, "literal": r["literal"]}
        return filas, lineas, intro


# ----------------------------------------------------------------------------- tarifas
def a_filas(toks):
    return [[float(dnum(t[0])), float(dnum(t[1])), float(dnum(t[3]) / 100)] for t in toks]


def desviaciones(filas):
    out = []
    for i in range(1, len(filas)):
        esp = filas[i - 1][1] + (filas[i][0] - filas[i - 1][0]) * filas[i - 1][2]
        out.append(round(esp - filas[i][1], 4))
    return out


def valida(filas, etq):
    try:
        Tarifa.desde_filas(filas, etq, validar=False).validar()
        return True, ""
    except ErrorTarifa as e:
        return False, str(e)


def chequeo_resto(toks):
    """base_i + resto_i debe ser base_{i+1} (columna 'Resto de base liquidable hasta')."""
    err = []
    for i in range(len(toks) - 1):
        suma = dnum(toks[i][0]) + dnum(toks[i][2])
        if suma != dnum(toks[i + 1][0]):
            err.append(f"fila {i + 1}: {toks[i][0]} + {toks[i][2]} = {suma:,.2f} ≠ umbral siguiente {toks[i + 1][0]}")
    return err


def corregir(toks):
    """Tarifa alternativa: umbrales desde la columna 'resto' y, si aun así no cuadra, cuotas por integración."""
    base = [Decimal(0)]
    for t in toks[:-1]:
        base.append(base[-1] + dnum(t[2]))
    tipos = [dnum(t[3]) / 100 for t in toks]
    cuotas = [dnum(t[1]) for t in toks]
    f = [[float(b), float(q), float(t)] for b, q, t in zip(base, cuotas, tipos)]
    ok, _ = valida(f, "corr")
    pasos = []
    if any(dnum(t[0]) != b for t, b in zip(toks, base)):
        pasos.append("umbrales recalculados acumulando la columna 'Resto de base liquidable hasta'")
    if not ok:
        q = [Decimal(0)]
        for i in range(1, len(toks)):
            q.append((q[-1] + (base[i] - base[i - 1]) * tipos[i - 1]).quantize(Decimal("0.01"), ROUND_HALF_UP))
        f = [[float(b), float(x), float(t)] for b, x, t in zip(base, q, tipos)]
        pasos.append("cuotas recalculadas integrando los tipos publicados (redondeo al céntimo en cada umbral)")
    return f, pasos


ESTADO = json.loads((RAIZ / "params" / "estado.json").read_text(encoding="utf-8"))


def coincide_estatal(filas, y):
    for t in ESTADO["ip"]["tarifas_estatales"]:
        if t["vigencia"][0] <= y <= t["vigencia"][1]:
            e = t["filas"]
            return len(e) == len(filas) and all(
                abs(a[0] - b[0]) < 1e-6 and abs(a[2] - b[2]) < 1e-12 and abs(a[1] - b[1]) <= 0.02 for a, b in zip(e, filas))
    return False


# ----------------------------------------------------------------------------- configuración (anclas literales)
def E(anclas, norma="Sin tarifa autonómica aplicable: art. 30 Ley 19/1991 (escala estatal supletoria)", nota="", otras=()):
    return {"estatal": True, "anclas": anclas, "norma": norma, "nota": nota, "otras": list(otras)}


def T(anclas, n, norma, nota="", otras=()):
    return {"estatal": False, "anclas": anclas, "n": n, "norma": norma, "nota": nota, "otras": list(otras)}


TAR = {
    "CAT": [((2011, 2011), E(["Tarifa", NHC])),
            ((2012, 2021), T(["Se regula por primera vez, con efectos desde 31-12-2012"], 8,
                             "Art. único.2 Decreto-ley 7/2012 (efectos desde 31-12-2012)")),
            ((2022, 2023), T(["No obstante, para los dos primeros ejercicios"], 9,
                             "Arts. 1 y 2 Decreto-ley 16/2022: escala para los dos primeros ejercicios del IP devengados desde la entrada en vigor del ITSGF (2022 y 2023)",
                             otras=[(["Se regula por primera vez, con efectos desde 31-12-2012"], 8,
                                     "Escala general (art. único.2 DL 7/2012), desplazada en este ejercicio por la del DL 16/2022")])),
            ((2024, 2026), T(["No obstante, mientras se mantenga vigente el Impuesto temporal"], 9,
                             "DT 1ª Libro sexto del Código tributario de Cataluña (D.Leg. 1/2024), redacción art. único DL 10/2024: rige mientras se mantenga vigente el ITSGF",
                             nota=SUPUESTO_ITSGF,
                             otras=[(["Se regula la escala de gravamen (art. 621-2"], 8,
                                     "Escala general (art. 621-2 Libro sexto CTC), desplazada mientras se mantenga vigente el ITSGF")]))],
    "GAL": [((2011, 2012), E(["Tarifa", NHC])),
            ((2013, 2018), T(["Se regula la siguiente escala de gravamen"], 8,
                             "Art. 13 bis TR D.Leg. 1/2011, introducido por art. 72 Ley 2/2013 (vigor 2013)")),
            ((2019, 2022), T(["Se regula la siguiente escala de gravamen"], 8,
                             "Art. 13 bis TR D.Leg. 1/2011, redacción art. 3 Ley 3/2018 (vigor 2019)")),
            ((2023, 2026), T(["se suspende la vigencia del artículo 13 bis"], 8,
                             "DT 3ª.Uno TR D.Leg. 1/2011 (art. 5 Ley 10/2023): sustituye al art. 13 bis mientras resulte de aplicación el ITSGF",
                             nota=SUPUESTO_ITSGF,
                             otras=[(["Se regula la siguiente escala de gravamen"], 8,
                                     "Escala del art. 13 bis (redacción Ley 3/2018), suspendida mientras resulte de aplicación el ITSGF")]))],
    "AND": [((2011, 2011), T(["Aprueba la escala del impuesto"], 8,
                             "Art. 16 bis TR D.Leg. 1/2009, introducido por art. primero.Dos Ley 17/2011 (efectos 1-1-2011): tipos estatales +10 %")),
            ((2012, 2017), T(["Aprueba la escala del impuesto"], 8,
                             "Art. 16 bis TR D.Leg. 1/2009, redacción art. 2.Tres Ley 3/2012 (vigor 2012): tipos estatales +21 %")),
            ((2018, 2020), T(["Aprueba la escala del impuesto"], 8,
                             "Art. 19 TR D.Leg. 1/2018; escala fijada por art. 2.Tres Ley 3/2012 (vigor 2012): tipos estatales +21 %")),
            ((2021, 2021), T(["durante el ejercicio 2021"], 8,
                             "DT 5ª TR D.Leg. 1/2018, introducida por DF 3ª.Ocho Ley 3/2020: escala del ejercicio 2021",
                             otras=[(["a partir del ejercicio 2022"], 8,
                                     "Escala del art. 19 TR D.Leg. 1/2018 (DF 3ª.Dos Ley 3/2020) para 2022 y siguientes; no aplicable al devengo 2021")])),
            ((2022, 2023), T(["Se regula la escala del impuesto aplicable a la base liquidable"], 8, "Art. 25 Ley 5/2021 (vigor 2022)")),
            ((2024, 2026), E(["queda sin efecto mientras esté vigente el Impuesto Temporal"],
                             norma="Art. 25 Ley 5/2021 sin efecto mientras esté vigente el ITSGF (DT 5ª Ley 5/2021, DF 5ª.Cuatro Ley 7/2024, vigor 31-12-2024): rige el art. 30 Ley 19/1991",
                             nota=SUPUESTO_ITSGF,
                             otras=[(["Se regula la escala del impuesto aplicable a la base liquidable"], 8,
                                     "Escala del art. 25 Ley 5/2021, sin efecto mientras esté vigente el ITSGF")]))],
    "AST": [((2011, 2011), E([NHC])),
            ((2012, 2013), T(["Se regula la siguiente escala de gravamen"], 8, "Art. 6 Ley 4/2012 (vigor 1-1-2012)")),
            ((2014, 2026), T(["Se regula la siguiente escala de gravamen"], 8,
                             "Art. 15 TR D.Leg. 2/2014 (regulada por primera vez en art. 6 Ley 4/2012, vigor 1-1-2012)"))],
    "CNT": [((2011, 2016), T(["Actualmente la escala, que coincide"], 8,
                             "Art. 4 TR D.Leg. 62/2008 (art. 5 en el documento de 2014), redacción art. 7.Uno Ley 5/2011 (efectos 31-12-2011); el documento dice que coincide con la escala estatal")),
            ((2017, 2026), T(["en vigor desde 30-12-2017"], 8,
                             "Art. 4 TR D.Leg. 62/2008, redacción art. 3.Dos Ley 9/2017 (vigor 30-12-2017)"))],
    "RIO": [((2011, 2014), E([NHC])),
            ((2015, 2015), E(["LA RIOJA", DB], nota="La sección solo contiene el apartado de bonificaciones; no regula tarifa")),
            ((2016, 2026), E(["Tarifa", NHC]))],
    "MUR": [((2011, 2012), E([NHC])),
            ((2013, 2024), T(["Aprueba la escala del impuesto"], 8,
                             "Art. 13 TR D.Leg. 1/2010, introducido por art. 1.Seis Ley 6/2013 (efectos 1-1-2013): tipos estatales +20 %")),
            ((2025, 2026), T(["Aprueba la escala del impuesto"], 8,
                             "Art. 13 TR D.Leg. 1/2010, redacción art. 55.Diecisiete Ley 3/2025 (vigor 1-1-2025)"))],
    "VAL": [((2011, 2015), E(["regulaba la tarifa del impuesto"],
                             nota="Regulación autonómica de la tarifa suprimida desde 31-12-2009 (art. 26 Ley 12/2009)")),
            ((2016, 2020), T(["Aprueba la escala del impuesto"], 8, "Art. 9 Ley 13/1997, redacción art. 47 Ley 10/2015 (vigor 2016)")),
            ((2021, 2026), T(["Aprueba la escala del impuesto"], 8, "Art. 9 Ley 13/1997, redacción art. 53 Ley 3/2020 (vigor 2021)"))],
    "ARA": [((2011, 2013), E([NHC])), ((2014, 2026), E(["Tarifa", NHC]))],
    "CLM": [((2011, 2011), E([NHC])),
            ((2012, 2020), E(["serán de aplicación las normas contenidas en la Ley 19/1991"])),
            ((2021, 2026), E(["No ejerce competencias"]))],
    "CAN": [((2011, 2026), E(["Tarifa", NHC]))],
    "EXT": [((2011, 2011), E(["Tarifa", NHC])),
            ((2012, 2012), T(["Aprueba la escala del impuesto"], 8,
                             "Art. 2 Ley 2/2012 (DF 7ª: hechos imponibles devengados el 31-12-2012): tipos estatales +50 %")),
            ((2013, 2017), T(["Aprueba la escala del impuesto"], 8, "Art. 13 TR D.Leg. 1/2013 (regulada por primera vez en art. 2 Ley 2/2012)")),
            ((2018, 2026), T(["Aprueba la escala del impuesto"], 8, "Art. 15 TR D.Leg. 1/2018 (regulada por primera vez en art. 2 Ley 2/2012, vigor 31-12-2012)"))],
    "BAL": [((2011, 2013), T(["Aprueba la escala del impuesto"], 8, "Art. 10 Ley 6/2007 (vigor 2008)")),
            ((2014, 2014), T(["Aprueba la escala del impuesto"], 8, "Art. 9 TR D.Leg. 1/2014 (regulada por primera vez en art. 10 Ley 6/2007, vigor 2008)")),
            ((2015, 2023), T(["Aprueba la escala del impuesto"], 8, "Art. 9 TR D.Leg. 1/2014, redacción DF 2ª.9 Ley 12/2015 (efectos 31-12-2015)")),
            ((2024, 2026), T(["Se regula la siguiente escala de gravamen"], 8, "Art. 9 TR D.Leg. 1/2014, redacción DF 2ª.9 Ley 12/2015 (efectos 31-12-2015)"))],
    "MAD": [((2011, 2026), E(["Tarifa", "re:(?i)esta tarifa fue derogada"],
                             nota="La tarifa propia del art. 2.Dos Ley 7/2007 fue derogada por la Ley 3/2008"))],
    "CYL": [((2011, 2026), E(["Tarifa", NHC]))],
}

NOTAS_TAR = {
    ("CNT", 2014): "Rareza: la sección abre con 'Tarifa: No ha ejercido competencias' y después reproduce la escala propia (Ley 5/2011) igual a la estatal; cita art. 5 TR (art. 4 en los demás años).",
    ("CNT", 2015): "Rareza: la sección abre con 'Tarifa: No ha ejercido competencias' y después reproduce la escala propia (Ley 5/2011) igual a la estatal.",
    ("CNT", 2017): "La escala de la Ley 9/2017 está 'en vigor desde 30-12-2017' y el documento de 2017 la da como vigente: se aplica al devengo de 31-12-2017. El documento de 2024 confirma que la escala anterior 'estuvo vigente hasta 30-12-2017'.",
    ("AND", 2021): "El texto del documento cita 'art. primero.Dos Ley 7/2011' como primera regulación (errata por Ley 17/2011; corregida desde el documento de 2024).",
    ("AND", 2022): "El texto cita 'art. primero.Dos Ley 7/2011' (errata por Ley 17/2011). Tipo máximo 2,5 % frente al 3,5 % estatal.",
    ("AND", 2023): "El texto cita 'art. primero.Dos Ley 7/2011' (errata por Ley 17/2011). Tipo máximo 2,5 % frente al 3,5 % estatal.",
    ("GAL", 2021): "Escala propia numéricamente igual a la estatal de 2011-2020 (tipo máximo 2,5 %), inferior a la estatal de 2021 (3,5 %).",
    ("GAL", 2022): "Escala propia numéricamente igual a la estatal de 2011-2020 (tipo máximo 2,5 %), inferior a la estatal de 2022 (3,5 %).",
}

# mínimo exento general: estatal=True si la CCAA no lo regula
def M(valor, anclas, norma, nota="", estatal=False):
    return {"valor": valor, "anclas": anclas, "norma": norma, "nota": nota, "estatal": estatal}


def ME(anclas, norma="No regula mínimo exento general: art. 28 Ley 19/1991 (700.000 €)", nota=""):
    return M(700000, anclas, norma, nota, estatal=True)


DISC_AND_1 = "Mínimo para contribuyentes con discapacidad >= 33 %: 700.000 € (art. 16 TR D.Leg. 1/2009 / art. 18 TR D.Leg. 1/2018)."
DISC_AND_2 = "Mínimos solo para contribuyentes con discapacidad: 1.250.000 € (>= 33 % y < 65 %) y 1.500.000 € (>= 65 %) (art. 24 Ley 5/2021)."
MIN = {
    "CAT": [((2011, 2011), M(700000, ["General (art. 2 Ley 31/2002", "700.000"],
                             "Art. 2 Ley 31/2002; cuantía fijada con efectos desde 31-12-2011 por art. 59 Ley 5/2012")),
            ((2012, 2023), M(500000, ["General (art. 2 Ley 31/2002", "500.000"],
                             "Art. 2 Ley 31/2002; cuantía fijada con efectos desde 31-12-2012 por art. único Decreto-ley 7/2012")),
            ((2024, 2026), M(500000, ["General (art. 621-1", "500.000"],
                             "Art. 621-1 Libro sexto del Código tributario de Cataluña (D.Leg. 1/2024); cuantía vigente desde 31-12-2012 (DL 7/2012)"))],
    "GAL": [((2011, 2026), M(700000, ["General (art. 13 TR", "700.000"],
                             "Art. 13 TR D.Leg. 1/2011, redacción dada con efectos desde 31-12-2011 por art. 2 Ley 12/2011"))],
    "AND": [((2011, 2021), ME(["General:", "------"], nota=DISC_AND_1)),
            ((2022, 2022), ME(["General:", "------"], nota=DISC_AND_2)),
            ((2023, 2026), ME(["Mínimo Exento", "Contribuyente con discapacidad en grado igual o superior al 33"],
                              nota="El apartado no recoge mínimo general. " + DISC_AND_2))],
    "AST": [((2011, 2011), ME([NHC])),
            ((2012, 2015), ME(["PRINCIPADO DE ASTURIAS", "Se regula"], nota="La sección no contiene apartado de mínimo exento (solo tarifa y bonificaciones)")),
            ((2016, 2026), ME(["Mínimo Exento", NHC]))],
    "CNT": [((2011, 2016), M(700000, ["General (art.", "700.000"],
                             "Art. 3 TR D.Leg. 62/2008 (art. 4 en el documento de 2014), redacción con efectos desde 31-12-2011 por art. 7.Uno Ley 5/2011")),
            ((2017, 2026), M(700000, ["General (art. 3 TR", "700.000"], "Art. 3 TR D.Leg. 62/2008, redacción art. 10.Dos Ley 2/2017"))],
    "RIO": [((2011, 2014), ME([NHC])),
            ((2015, 2015), ME(["LA RIOJA", DB], nota="La sección solo contiene el apartado de bonificaciones")),
            ((2016, 2024), ME(["Mínimo Exento", NHC])),
            ((2025, 2026), M(700000, ["General (art. 33 Ley 10/2017", "700.000"],
                             "Art. 33 Ley 10/2017, introducido por art. 1.Uno Ley 6/2024 (vigor 2025)"))],
    "MUR": [((2011, 2012), ME([NHC])),
            ((2013, 2022), ME(["Mínimo Exento", NHC])),
            ((2023, 2023), M(3700000, ["con vigencia exclusiva para devengos", "3.700.000"],
                             "DA 8ª TR D.Leg. 1/2010, introducida por art. 56.Cinco Ley 12/2022 (vigor 2023): solo para el devengo de 31-12-2023")),
            ((2024, 2024), M(3700000, ["con vigencia exclusiva para devengos", "3.700.000"],
                             "DA 8ª TR D.Leg. 1/2010 (art. 56.Cinco Ley 12/2022), redacción art. 55.Dieciocho Ley 4/2023: devengos de 31-12-2023 y 31-12-2024")),
            ((2025, 2026), ME(["Se aprobó, con vigencia exclusiva para devengos producidos en fecha 31 de diciembre de 2023 y 31 de diciembre de 2024"],
                              nota="El mínimo de 3.700.000 € (DA 8ª TR D.Leg. 1/2010) solo rigió en 2023 y 2024"))],
    "VAL": [((2011, 2015), ME(["regulaba el mínimo exento"], nota="Regulación autonómica suprimida desde 31-12-2009 (art. 26 Ley 12/2009)")),
            ((2016, 2020), M(600000, ["General (art. 8 Ley 13/1997", "600.000"],
                             "Art. 8 Ley 13/1997, redacción dada con efectos desde 1-1-2016 por art. 46 Ley 10/2015")),
            ((2021, 2022), M(500000, ["General (art. 8 Ley 13/1997", "500.000"],
                             "Art. 8 Ley 13/1997, redacción dada con efectos desde 1-1-2021 por art. 53 Ley 3/2020")),
            ((2023, 2024), M(500000, ["General (art. 8 Ley 13/1997", "500.000"], "Art. 8 Ley 13/1997, redacción art. 18 Ley 8/2022")),
            ((2025, 2025), M(1000000, ["General (art. 8 Ley 13/1997", "1.000.000"],
                             "Art. 8 Ley 13/1997, redacción art. 30 Ley 5/2025 (en vigor desde 31-12-2025)")),
            ((2026, 2026), M(2000000, ["General (art. 8 Ley 13/1997", "2.000.000"],
                             "Art. 8 Ley 13/1997, redacción art. 19 Ley 5/2026 (en vigor desde 11-8-2026)"))],
    "ARA": [((2011, 2013), ME([NHC])),
            ((2014, 2014), ME(["Mínimo Exento", NHC])),
            ((2015, 2015), M(500000, ["General (art. 150-2", "500.000"],
                             "Art. 150-2 TR D.Leg. 1/2005, introducido por art. 4 Ley 10/2015 (vigor 31-12-2015)")),
            ((2016, 2022), M(400000, ["General (art. 150.2", "400.000"],
                             "Art. 150.2 TR D.Leg. 1/2005 (art. 4 Ley 10/2015: 500.000 € desde 31-12-2015 y 400.000 € desde 31-12-2016)")),
            ((2023, 2023), M(700000, ["General (art. 150.2", "): 700.000"],
                             "Art. 150.2 TR D.Leg. 1/2005, redacción art. 64.Nueve Ley 17/2023 (efectos desde 2023)")),
            ((2024, 2026), M(700000, ["General: 700.000"],
                             "Art. 150.2 TR D.Leg. 1/2005, redacción art. 64.Nueve Ley 17/2023 (efectos desde 1-1-2023)"))],
    "CLM": [((2011, 2011), ME([NHC])),
            ((2012, 2020), ME(["serán de aplicación las normas contenidas en la Ley 19/1991"])),
            ((2021, 2026), ME(["No ejerce competencias"]))],
    "CAN": [((2011, 2013), M(700000, ["General (art. 29 TR", "700.000"],
                             "Art. 29 TR D.Leg. 1/2009, redacción dada con efectos desde 31-12-2011 por art. 3.Cinco Ley 11/2011")),
            ((2014, 2026), M(700000, ["General (art. 29 TR", "700.000"],
                             "Art. 29 TR D.Leg. 1/2009, redacción art. 4.Seis Ley 9/2014; cuantía vigente desde 31-12-2011 (art. 3.Cinco Ley 11/2011)"))],
    "EXT": [((2011, 2012), M(700000, ["General (art. 8 TR", "700.000"],
                             "Art. 8 TR D.Leg. 1/2006, redacción DA 7ª Ley 1/2012 (vigor 31-12-2011)")),
            ((2013, 2015), M(700000, ["General (art. 12 TR", "700.000"],
                             "Art. 12 TR D.Leg. 1/2013 (cuantía fijada por DA 7ª Ley 1/2012, vigor 31-12-2011)")),
            ((2016, 2017), M(500000, ["General (art. 12 TR", "500.000"],
                             "Art. 12 TR D.Leg. 1/2013, redacción art. 1 Ley 8/2016 (efectos desde 1-1-2016)")),
            ((2018, 2023), M(500000, ["General (art. 14 TR", "500.000"],
                             "Art. 14 TR D.Leg. 1/2018, redacción art. 1 Ley 8/2016 (efectos desde 1-1-2016)")),
            ((2024, 2026), M(500000, ["General (art. 14 TR", "500.000"],
                             "Art. 14 TR D.Leg. 1/2018, redacción DF 1ª.Cuatro Ley 1/2024; cuantía vigente desde 1-1-2016 (art. 1 Ley 8/2016)"))],
    "BAL": [((2011, 2011), ME(["Esta regulación se suprime por el Decreto Ley 6/2011"],
                              nota="El mínimo propio (art. 9 Ley 6/2007) fue suprimido por el DL 6/2011; rige el estatal")),
            ((2012, 2013), M(700000, ["que se establece en", "700.000"],
                             "Art. 5 Ley 3/2012, redacción DF 2ª.1 Ley 15/2012 (vigor 31-12-2012)")),
            ((2014, 2014), M(700000, ["que se establece en", "700.000"],
                             "Art. 8 TR D.Leg. 1/2014; cuantía desde 31-12-2012 (art. 5 Ley 3/2012, redacción DF 2ª.1 Ley 15/2012)")),
            ((2015, 2023), M(700000, ["cuya cuantía asciende a", "700.000"],
                             "Art. 8 TR D.Leg. 1/2014, redacción DF 2ª.8 Ley 12/2015 (efectos desde 31-12-2015)")),
            ((2024, 2026), M(3000000, ["General (art. 8 TR", "3.000.000"],
                             "Art. 8 TR D.Leg. 1/2014, redacción DF 2ª.13 Ley 12/2023 (vigor 2024)"))],
    "MAD": [((2011, 2011), M(112000, ["General (art. 19 TR", "112.000"],
                             "Art. 19 TR D.Leg. 1/2010 (cuantía introducida por art. 2 Ley 2/2004, vigor 2-6-2004)",
                             nota="Cuantía autonómica anterior a la restauración del impuesto; sin efecto práctico por la bonificación del 100 %. Desde 2012: 700.000 € (Ley 6/2011).")),
            ((2012, 2026), M(700000, ["General (art. 19 TR", "700.000"],
                             "Art. 19 TR D.Leg. 1/2010, redacción art. 1.Dos Ley 6/2011 (vigor 2012)"))],
    "CYL": [((2011, 2026), ME(["Mínimo Exento", "No lo regula"]))],
}
NOTAS_MIN = {
    ("VAL", 2011): "Rareza: en el documento de 2011 los epígrafes 'Tarifa' y 'Mínimo Exento' están intercambiados respecto de su texto.",
    ("VAL", 2025): "El texto dice: 'la cuantía actual, en vigor desde 31/12/2025, se fija en 1.000.000 €' (coincide con la fecha de devengo).",
    ("VAL", 2026): "El documento de 2026 está actualizado a 23-9-2026; no recoge cambios posteriores. Del 31-12-2025 al 10-8-2026 rigió 1.000.000 €.",
}


# bonificación general
def B(esquema, anclas, norma, pct=None, formula="", condiciones="", nota="", **extra):
    d = {"esquema": esquema, "anclas": anclas, "norma": norma, "pct": pct, "formula": formula,
         "condiciones": condiciones, "nota": nota}
    d.update(extra)
    return d


def BN(anclas, nota=""):
    return B("ninguna", anclas, "Sin bonificación general autonómica", pct=0.0, nota=nota)


DIF = ("B = max(0; CI_IP − CI_ITSGF), donde CI_IP = cuota íntegra del IP tras el límite conjunto del art. 31 Ley 19/1991 "
       "y CI_ITSGF = cuota íntegra del ITSGF tras el límite conjunto del art. 3.Doce Ley 38/2022.")
POST = "Se aplica con posterioridad a las deducciones y bonificaciones estatales."
ESP = "Solo bonificaciones o exenciones sobre bienes concretos (ver bonificaciones_especificas)."
BON = {
    "CAT": [((2011, 2026), BN([DB, "Bonificación del 99"], nota=ESP))],
    "GAL": [((2011, 2012), BN([DB, NHC])),
            ((2013, 2021), BN([DB, "Si entre los bienes"], nota="Solo bonificación/deducciones sobre bienes concretos (ver bonificaciones_especificas y deducciones).")),
            ((2022, 2022), B("porcentaje", ["Se regula una bonificación general en la cuota del 25%"],
                             "Art. 13 quater TR D.Leg. 1/2011, introducido por art. 2.Uno Ley 18/2021 (vigor 2022)", pct=0.25,
                             formula="B = 0,25 × cuota", condiciones="El documento no indica sobre qué cuota ni condiciones o umbrales.")),
            ((2023, 2026), B("porcentaje_menos_itsgf", ["bonificación general en la cuota del 50%", "se suspende la vigencia del artículo 13 quater",
                                                        "sin que el resultado pueda ser negativo"],
                             "Art. 13 quater TR D.Leg. 1/2011 (50 % desde 2023, art. 6 Ley 7/2022), suspendido mientras se aplique el ITSGF; régimen transitorio DT 3ª.Dos TR D.Leg. 1/2011 (art. 5 Ley 10/2023)",
                             pct=0.5,
                             formula="B = max(0; 0,50 × cuota íntegra − cuota a pagar del ITSGF del mismo ejercicio). Si la reducción agota la bonificación, se reducen en lo necesario otras deducciones autonómicas, sin resultado negativo.",
                             condiciones="Texto literal: 'sobre la cuota íntegra del impuesto se aplicará una bonificación del 50 % de su importe. Esta deducción se reducirá en el importe a pagar que derive de la aplicación de la normativa del ITSGF para el mismo ejercicio'. Sin umbral.",
                             nota=SUPUESTO_ITSGF + " Fuera de la vigencia del ITSGF regiría el art. 13 quater: 50 % de la cuota."))],
    "AND": [((2011, 2021), BN([DB, NHC])),
            ((2022, 2022), B("porcentaje", ["bonificación general en la cuota del 100%", "vigor 22-9-2022"],
                             "Art. 25 bis Ley 5/2021, introducido por art. primero.Tres Decreto-ley 7/2022 (vigor 22-9-2022)", pct=1.0,
                             formula="B = 1,00 × cuota", condiciones=POST + " Sin umbral.")),
            ((2023, 2023), B("otro", ["bonificación general en la cuota del 100%", "podrá optar por aplicar una de las dos siguientes bonificaciones",
                                       "La bonificación general del 100% de la cuota"],
                             "Art. 25 bis Ley 5/2021 (DL 7/2022) y DT 5ª Ley 5/2021, introducida por DF 5ª.Cuatro Ley 12/2023 (vigor 30-12-2023)",
                             formula="A elección del contribuyente: (a) " + DIF + " o (b) B = 1,00 × cuota (art. 25 bis).",
                             condiciones="Opción mientras esté vigente el ITSGF. Carga total IP+ITSGF idéntica con ambas opciones; cambia el reparto CCAA/Estado.",
                             opciones=[{"esquema": "diferencia_itsgf"}, {"esquema": "porcentaje", "pct": 1.0}], nota=SUPUESTO_ITSGF)),
            ((2024, 2026), B("diferencia_itsgf", ["no será aplicable esta bonificación general mientras esté vigente", "solo es aplicable la bonificación variable"],
                             "Art. 25 bis Ley 5/2021 suspendido mientras esté vigente el ITSGF; DT 5ª Ley 5/2021 (Ley 12/2023), redacción DF 5ª.Cuatro Ley 7/2024 (desde 31-12-2024 solo la bonificación variable)",
                             formula=DIF, condiciones="Sustituye a la bonificación del 100 % mientras esté vigente el ITSGF. Sin umbral.", nota=SUPUESTO_ITSGF))],
    "AST": [((2011, 2011), BN([NHC])), ((2012, 2026), BN([DB, "re:(?i)bonificación del 99%"], nota=ESP))],
    "CNT": [((2011, 2023), BN([DB, NHC])),
            ((2024, 2026), B("umbral", ["bonificación general en la cuota del 100%", "patrimonio neto del sujeto pasivo sea superior a 3.000.000", "3.Ocho Ley 3/2024"],
                             "Art. 4 bis TR D.Leg. 62/2008 (art. 3.Diez Ley 3/2023, vigor 2024); DA 3ª TR D.Leg. 62/2008 (art. 3.Veintidós Ley 3/2023, redacción art. 3.Ocho Ley 3/2024)",
                             umbral=3000000,
                             magnitud_umbral="Literal: 'patrimonio neto del sujeto pasivo [...] superior a 3.000.000 € una vez descontado el mínimo exento de 700.000 €', es decir, patrimonio neto − 700.000 € > 3.000.000 € (patrimonio neto > 3.700.000 €). Como el art. 9 Ley 19/1991 define la base imponible como el valor del patrimonio neto, equivale a base liquidable > 3.000.000 € (lectura propia, no del documento).",
                             debajo={"esquema": "porcentaje", "pct": 1.0}, encima={"esquema": "diferencia_itsgf"},
                             formula="Si patrimonio neto − 700.000 <= 3.000.000: B = 1,00 × cuota. Si es mayor (mientras esté vigente el ITSGF): " + DIF,
                             condiciones="El 100 % se aplica con posterioridad a las deducciones y bonificaciones de la normativa del Estado.",
                             nota=SUPUESTO_ITSGF))],
    "RIO": [((2011, 2014), BN([NHC])),
            ((2015, 2015), B("porcentaje", ["bonificación general en la cuota del 50%"], "Art. 4 Ley 7/2014 (vigor 2015)", pct=0.5,
                             formula="B = 0,50 × cuota", condiciones=POST + " No se aplica si la cuota resultase nula. Sin umbral.")),
            ((2016, 2016), B("porcentaje", ["bonificación general en la cuota del 50%"], "Art. 4 Ley 6/2015 (regulada por primera vez en art. 4 Ley 7/2014, vigor 2015)", pct=0.5,
                             formula="B = 0,50 × cuota", condiciones=POST + " No se aplica si la cuota resultase nula. Sin umbral.")),
            ((2017, 2017), B("porcentaje", ["bonificación general en la cuota del 50%"], "Art. 33 Ley 10/2017 (regulada por primera vez en art. 4 Ley 7/2014, vigor 2015)", pct=0.5,
                             formula="B = 0,50 × cuota", condiciones=POST + " No se aplica si la cuota resultase nula. Sin umbral.")),
            ((2018, 2019), B("porcentaje", ["bonificación general en la cuota del 75%"], "Art. 33 Ley 10/2017, redacción art. 1.Cinco Ley 2/2018 (vigor 2018)", pct=0.75,
                             formula="B = 0,75 × cuota", condiciones=POST + " No se aplica si la cuota resultase nula. Sin umbral.")),
            ((2020, 2020), BN([DB, NHC, "suprime esta bonificación a partir de 2020"])),
            ((2021, 2024), BN([DB, "re:Ley 2/2020 supr"], nota="La bonificación general fue suprimida desde 2020 (Ley 2/2020).")),
            ((2025, 2026), B("diferencia_itsgf", ["bonificación general del 100% de la cuota", "no será aplicable esta bonificación y, en su lugar", "DA cuarta Ley 10/2017"],
                             "Art. 33 bis Ley 10/2017 (art. 1.Uno Ley 6/2024, vigor 2025), suspendido mientras esté vigente el ITSGF; DA 4ª Ley 10/2017 (art. 1.Seis Ley 6/2024, vigor 2025)",
                             formula=DIF, condiciones="Sustituye a la bonificación del 100 % (si la cuota es positiva) mientras esté vigente el ITSGF.",
                             nota=SUPUESTO_ITSGF + " Sin ITSGF regiría B = 1,00 × cuota."))],
    "MUR": [((2011, 2012), BN([NHC])), ((2013, 2021), BN([DB, NHC])),
            ((2022, 2024), BN([DB, "deducción por aportaciones a proyectos"], nota="Solo una deducción (ver deducciones).")),
            ((2025, 2026), B("diferencia_itsgf", ["Mientras esté vigente el Impuesto Temporal de Solidaridad", "vigor 25-7-2025"],
                             "DT 2ª TR D.Leg. 1/2010, introducida por art. 55.Dieciocho Ley 3/2025 (vigor 25-7-2025)",
                             formula=DIF, condiciones="Mientras esté vigente el ITSGF. Sin umbral.", nota=SUPUESTO_ITSGF))],
    "VAL": [((2011, 2011), B("porcentaje", ["Se regula para los años 2011 y 2012 una bonificación general en la cuota del 100%"],
                             "DA 10ª Ley 13/1997, introducida por art. 38 Ley 9/2011", pct=1.0, formula="B = 1,00 × cuota",
                             condiciones=POST + " Sin umbral.",
                             nota="El documento de 2011 la da para 2011 y 2012; los documentos de 2012 en adelante dicen que se suprime para 2012 (art. 64 Ley 10/2012).")),
            ((2012, 2026), BN([DB, "se suprime para el año 2012"]))],
    "ARA": [((2011, 2013), BN([NHC])), ((2014, 2026), BN([DB, "re:(?i)bonificación del 99%"], nota=ESP))],
    "CLM": [((2011, 2011), BN([NHC])), ((2012, 2020), BN(["serán de aplicación las normas contenidas en la Ley 19/1991"])),
            ((2021, 2026), BN(["No ejerce competencias"]))],
    "CAN": [((2011, 2026), BN([DB, NHC]))],
    "EXT": [((2011, 2022), BN([DB, NHC])),
            ((2023, 2026), B("porcentaje", ["bonificación general en la cuota del 100%", "Decreto-ley 4/2023"],
                             "Art. 15 bis TR D.Leg. 1/2018, introducido por art. 1.3 Decreto-ley 4/2023 (vigor 2023)", pct=1.0,
                             formula="B = 1,00 × cuota", condiciones=POST + " Solo si la cuota resultase positiva. Sin umbral."))],
    "BAL": [((2011, 2011), B("porcentaje", ["bonificación autonómica del 100% de la cuota"],
                             "Art. 5 Decreto Ley 6/2011 (hechos imponibles devengados el 31-12-2011 y el 31-12-2012)", pct=1.0,
                             formula="B = 1,00 × cuota", condiciones="Sujetos pasivos por obligación personal con residencia habitual en Illes Balears. Sin umbral.",
                             nota="Suprimida con efectos de 31-12-2012 (DF 2ª.13 Ley 15/2012), según el documento de 2012.")),
            ((2012, 2014), BN([DB, "se suprime, con efectos de 31-12-"])),
            ((2015, 2026), BN([DB, "bonificación del 90%", "se suprime, con efectos de 31-12-"], nota=ESP))],
    "MAD": [((2011, 2022), B("porcentaje", ["bonificación general en la cuota del 100%", "no se aplicará la bonificación si la cuota resultase nula"],
                             "Art. 20 TR D.Leg. 1/2010 (regulada por primera vez en art. 2.Dos Ley 3/2008, vigor 2009)", pct=1.0,
                             formula="B = 1,00 × cuota", condiciones=POST + " No se aplica si la cuota resultase nula. Sin umbral.")),
            ((2023, 2026), B("diferencia_itsgf", ["bonificación general en la cuota del 100%", "no será aplicable esta bonificación y, en su lugar", "vigor 1-1-2023"],
                             "Art. 20 TR D.Leg. 1/2010 suspendido mientras esté vigente el ITSGF; DT 7ª TR D.Leg. 1/2010, introducida por art. único.Dos Ley 12/2023 (vigor 1-1-2023)",
                             formula=DIF, condiciones="Sustituye a la bonificación del 100 % mientras esté vigente el ITSGF. Sin umbral.",
                             nota=SUPUESTO_ITSGF + " Sin ITSGF regiría B = 1,00 × cuota."))],
    "CYL": [((2011, 2026), BN([DB, NHC]))],
}

# bonificaciones/exenciones sobre bienes concretos
def S(desc, anclas, naturaleza="bonificacion"):
    return {"descripcion": desc, "anclas": anclas, "naturaleza": naturaleza}


ESPECIFICAS = {
    "CAT": [((2011, 2026), [S("99 % del valor de los bienes y derechos de patrimonios especialmente protegidos de contribuyentes con discapacidad (art. 2 Ley 7/2004; desde 2016 incluye los constituidos al amparo de la Ley 25/2010; desde 2024 art. 622-1 Libro sexto CTC)", ["Bonificación del 99%"]),
                            S("95 % de la parte de cuota que corresponda a propiedades forestales con instrumento de ordenación aprobado (art. 60 Ley 5/2012, efectos 31-12-2011; desde 2024 art. 622-2 Libro sexto CTC)", ["Bonificación del 95%"])])],
    "AST": [((2012, 2026), [S("99 % de la parte de cuota que corresponda a patrimonios especialmente protegidos de contribuyentes con discapacidad (Ley 41/2003) (art. 7 Ley 4/2012; desde 2014 art. 16 TR D.Leg. 2/2014)", ["re:(?i)bonificación del 99%"])])],
    "ARA": [((2014, 2015), [S("99 % de la parte de cuota que corresponda a patrimonios especialmente protegidos de contribuyentes con discapacidad (art. 150-1 TR D.Leg. 1/2005, art. 5 Ley 2/2014, vigor 2014)", ["re:(?i)bonificación del 99%"])]),
            ((2016, 2026), [S("99 % de la parte de cuota que corresponda a patrimonios especialmente protegidos de contribuyentes con discapacidad, con límite de 300.000 € (art. 150-1 TR D.Leg. 1/2005; límite por art. 4 Ley 2/2016, vigor 4-2-2016)", ["re:(?i)bonificación del 99%", "límite de 300.000"])])],
    "GAL": [((2013, 2017), [S("75 %, con límite de 4.000 €, de la parte de cuota que corresponda a bienes o derechos a los que se apliquen las deducciones autonómicas del IRPF por creación de nuevas empresas o ampliación de capital en entidades de nueva creación (art. 13 ter TR D.Leg. 1/2011, DF 1ª.Cinco Ley 9/2013, vigor 2013). Desde 2018 el documento la denomina deducción.", ["bonificación en el IP del 75%"])])],
    "BAL": [((2015, 2026), [S("90 % de la parte de cuota que corresponda al pleno dominio de bienes de consumo cultural (art. 5 Ley 3/2015) (art. 9 bis TR D.Leg. 1/2014, DF 2ª.2 Ley 3/2015, vigor 29-3-2015)", ["bonificación del 90%"])])],
    "CAN": [((2012, 2026), [S("Exención de los bienes y derechos de patrimonios especialmente protegidos de contribuyentes con discapacidad (art. 29-bis TR D.Leg. 1/2009, art. 47 Ley 4/2012, vigor 1-7-2012)", ["Exención patrimonios especialmente protegidos"], "exencion")])],
    "CYL": [((2011, 2026), [S("Exención de los bienes y derechos de patrimonios especialmente protegidos de contribuyentes con discapacidad (art. 14 TR D.Leg. 1/2008 hasta 2012; art. 11 TR D.Leg. 1/2013 desde 2013; regulada por primera vez en art. 7 Ley 13/2005)", ["Exención patrimonios especialmente protegidos"], "exencion")])],
}

GAL_DED_2018 = [
    ("13 ter.Uno: 75 % (límite 4.000 €) de la parte de cuota de bienes o derechos con deducción autonómica del IRPF por creación de nuevas empresas o ampliación de capital", ["re:ter\\.\\s?Uno"]),
    ("13 ter.Dos: 100 % de la parte de cuota de participaciones en Sociedades de Fomento Forestal", ["re:ter\\.\\s?Dos"]),
    ("13 ter.Tres: 100 % de la parte de cuota de participaciones en cooperativas agrarias o de explotación comunitaria de la tierra", ["re:ter\\.\\s?Tres"]),
    ("13 ter.Cuatro: 100 % de la parte de cuota de terrenos rústicos afectos a una explotación agraria inscrita (o cedidos en arrendamiento)", ["re:ter\\.\\s?Cuatro"]),
    ("13 ter.Cinco: 100 % de la parte de cuota de participaciones en entidades con objeto social agrario (y créditos a ellas)", ["re:ter\\.\\s?Cinco"]),
    ("13 ter.Seis: 100 % de la parte de cuota de inmuebles en centros históricos afectos a actividad económica", ["re:ter\\.\\s?Seis"]),
    ("13 ter.Siete: 100 % de la parte de cuota de participaciones en entidades con inmuebles en centros históricos afectos a actividad económica", ["re:ter\\.\\s?Siete"]),
]
GAL_DED_2021 = [
    ("13 ter.Uno: 75 % (límite 4.000 €) de la parte de cuota de bienes o derechos con deducción autonómica del IRPF por creación de nuevas empresas o ampliación de capital", ["re:ter\\.\\s?Uno"]),
    ("13 ter.Dos: 100 % de la parte de cuota de participaciones en Sociedades de Fomento Forestal, entidades y cooperativas agrarias, entidades de movilización de tierras agrarias (Ley 11/2021), préstamos y garantías a ellas y cuentas en participación agrarias", ["re:ter\\.\\s?Dos"]),
    ("13 ter.Tres: 100 % de la parte de cuota de terrenos rústicos afectos a una explotación agraria inscrita (o cedidos en arrendamiento)", ["re:ter\\.\\s?Tres"]),
    ("13 ter.Cuatro: 100 % de la parte de cuota de inmuebles en centros históricos afectos a actividad económica", ["re:ter\\.\\s?Cuatro"]),
    ("13 ter.Cinco: 100 % de la parte de cuota de participaciones en entidades con inmuebles en centros históricos afectos a actividad económica", ["re:ter\\.\\s?Cinco"]),
    ("13 ter.Seis: 100 % de la parte de cuota de bienes incorporados a polígonos agroforestales, aldeas modelo o agrupaciones de gestión conjunta (Ley 11/2021, vigor 22-5-2021)", ["re:ter\\.\\s?Seis"]),
]
DEDUCCIONES = {
    "GAL": [((2018, 2020), GAL_DED_2018), ((2021, 2026), GAL_DED_2021)],
    "RIO": [((2021, 2026), [("25 % de las aportaciones a la constitución o ampliación de la dotación de fundaciones de La Rioja (art. 33 Ley 10/2017, DF 1ª.Dos Ley 3/2021, vigor 30-4-2021; art. 33 ter desde la Ley 6/2024)", ["dotación a fundaciones"])])],
    "MUR": [((2022, 2026), [("100 % de las aportaciones dinerarias a proyectos de excepcional interés público regional (art. 13 bis TR D.Leg. 1/2010, art. 57.Tres Ley 1/2022)", ["proyectos de excepcional interés"])])],
    "VAL": [((2025, 2026), [("100 % de la parte de cuota que corresponda a acciones o participaciones en Empresas Emergentes de la Comunitat Valenciana y a préstamos a ellas (art. 9 bis Ley 13/1997, DL 14/2025, vigor 30-12-2025)", ["Empresas Emergentes"])])],
}
NOTAS_DED = {
    ("MUR", 2021): "Incoherencia entre documentos: el documento de 2021 (actualizado a enero de 2022) no recoge deducciones para Murcia, pero los de 2022-2026 dicen que la deducción por aportaciones a proyectos de excepcional interés público regional (Ley 1/2022) 'se aplica también a los devengos [...] de 31 de diciembre de 2021' (DT única Ley 1/2022).",
}


# ----------------------------------------------------------------------------- construcción
def regimen(tabla_cfg, c, y):
    for (a, b), v in tabla_cfg.get(c, []):
        if a <= y <= b:
            return v
    return None


def construir_tabla(doc, c, anclas, n):
    toks, lineas, intro = doc.tabla(c, anclas, n)
    filas = a_filas(toks)
    ok, err = valida(filas, f"{c} {doc.y}")
    resto = chequeo_resto(toks)
    r = {"l0": intro["l0"], "l1": lineas[-1]}
    d = {"tarifa": filas, "validada": ok}
    if not ok:
        d["error_validacion"] = err
    d["fuente"] = doc.fuente(r)
    d["lineas_tabla"] = [lineas[0], lineas[-1]]
    d["texto_introductorio"] = intro["literal"]
    d["desviacion_cuota_por_umbral"] = desviaciones(filas)
    d["comprobacion_resto"] = "ok" if not resto else resto
    if resto or not ok:
        corr, pasos = corregir(toks)
        okc, errc = valida(corr, "corr")
        d["tarifa_corregida"] = corr
        d["tarifa_corregida_validada"] = okc
        d["correccion"] = "; ".join(pasos) + ". La corrección usa solo columnas del propio documento."
    return d


def escalas_anio(doc):
    y = doc.y
    out = {"anio": y,
           "documento": f"Hacienda, Tributación Autonómica. Medidas {y}, Cap. IV (Resumen de medidas vigentes en tributos cedidos). {doc.actualizado}",
           "convencion": "Filas [base_desde, cuota_en_base_desde, tipo_en_tanto_por_uno] leídas del texto (columna 'Base liquidable hasta' = base_desde de la fila). Validadas con motor.validar_tarifa (±0,02 €). Se comprueba además que base + 'resto de base liquidable hasta' = umbral siguiente.",
           "ccaa": {}, "ccaa_escala_estatal": [], "fuentes_escala_estatal": {}, "no_leidas": []}
    for c in CCAA:
        cfg = regimen(TAR, c, y)
        if cfg is None:
            out["no_leidas"].append({"ccaa": c, "motivo": "sin configuración"}); continue
        nota = " ".join(x for x in [cfg["nota"], NOTAS_TAR.get((c, y), "")] if x)
        otras = []
        for anc, n, motivo in cfg["otras"]:
            t = construir_tabla(doc, c, anc, n)
            otras.append({"motivo_no_aplicable": motivo, "tarifa": t["tarifa"], "validada": t["validada"], "fuente": t["fuente"],
                          "tipo_maximo": t["tarifa"][-1][2]})
        if cfg["estatal"]:
            r = doc.buscar(c, cfg["anclas"])
            out["ccaa_escala_estatal"].append(c)
            e = {"fuente": doc.fuente(r), "texto_literal": r["literal"], "norma": cfg["norma"], "reconstruido": False}
            if nota:
                e["nota"] = nota
            if otras:
                e["tarifa_autonomica_sin_efecto"] = otras
            out["fuentes_escala_estatal"][c] = e
            continue
        d = construir_tabla(doc, c, cfg["anclas"], cfg["n"])
        f = d["tarifa"]
        coinc = coincide_estatal(f, y)
        base_nota = f"Escala propia de {len(f)} tramos; tipo máximo {f[-1][2] * 100:.3f}".rstrip("0").rstrip(".") + " %."
        if coinc:
            base_nota += " Numéricamente igual a la escala estatal (art. 30 Ley 19/1991) vigente en el ejercicio."
        if d["comprobacion_resto"] != "ok":
            base_nota += " ERRATA en la columna de umbrales: no cuadra con la columna 'resto de base liquidable' (ver comprobacion_resto y tarifa_corregida)."
        if not d["validada"]:
            base_nota += " La tabla literal NO valida (ver error_validacion); se ofrece tarifa_corregida."
        entrada = {"tarifa": f, "validada": d["validada"], "fuente": d["fuente"], "norma": cfg["norma"], "reconstruido": False,
                   "nota": " ".join(x for x in [base_nota, nota] if x), "tipo_maximo": f[-1][2], "coincide_con_estatal": coinc}
        for k in ("error_validacion", "lineas_tabla", "texto_introductorio", "desviacion_cuota_por_umbral", "comprobacion_resto",
                  "tarifa_corregida", "tarifa_corregida_validada", "correccion"):
            if k in d:
                entrada[k] = d[k]
        if otras:
            entrada["otras_tarifas_en_documento"] = otras
        out["ccaa"][c] = entrada
    assert sorted(list(out["ccaa"]) + out["ccaa_escala_estatal"] + [x["ccaa"] for x in out["no_leidas"]]) == sorted(CCAA)
    return out


def minimos_anio(doc):
    y = doc.y
    out = {"anio": y,
           "documento": f"Hacienda, Tributación Autonómica. Medidas {y}, Cap. IV. {doc.actualizado}",
           "minimo_exento": {}, "bonificaciones": {}, "bonificaciones_especificas": {}, "deducciones": {}, "no_leidas": []}
    for c in CCAA:
        m = regimen(MIN, c, y)
        r = doc.buscar(c, m["anclas"])
        if not m["estatal"]:
            txt = r["hits"][-1][2]
            v = int(dnum(re.search(NUM, txt).group(0)))
            assert v == m["valor"], (y, c, txt, m["valor"])
        e = {"valor": m["valor"], "estatal": m["estatal"], "fuente": doc.fuente(r), "norma": m["norma"], "reconstruido": False,
             "texto_literal": r["literal"]}
        nota = " ".join(x for x in [m["nota"], NOTAS_MIN.get((c, y), "")] if x)
        if nota:
            e["nota"] = nota
        out["minimo_exento"][c] = e

        b = regimen(BON, c, y)
        r = doc.buscar(c, b["anclas"])
        e = {k: v for k, v in b.items() if k not in ("anclas",)}
        e.update({"fuente": doc.fuente(r), "reconstruido": False, "texto_literal": r["literal"]})
        if not e["nota"]:
            e.pop("nota")
        out["bonificaciones"][c] = e

        s = regimen(ESPECIFICAS, c, y)
        if s:
            lst = []
            for it in s:
                r = doc.buscar(c, it["anclas"])
                lst.append({"descripcion": it["descripcion"], "naturaleza": it["naturaleza"], "fuente": doc.fuente(r), "texto_literal": r["literal"]})
            out["bonificaciones_especificas"][c] = lst

        dd = regimen(DEDUCCIONES, c, y)
        lst = []
        for nombre, anc in (dd or []):
            r = doc.buscar(c, [DB] + anc)
            lst.append({"nombre": nombre, "fuente": doc.fuente(r)})
        if lst or (c, y) in NOTAS_DED:
            out["deducciones"][c] = {"lista": lst}
            if (c, y) in NOTAS_DED:
                out["deducciones"][c]["nota_coherencia"] = NOTAS_DED[(c, y)]
    return out


def volcar(obj):
    s = json.dumps(obj, ensure_ascii=False, indent=1)
    num = r"-?\d+(?:\.\d+)?(?:e-?\d+)?"
    return re.sub(rf"\[\s*({num}),\s*({num}),\s*({num})\s*\]", r"[\1, \2, \3]", s) + "\n"


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    for y in ANIOS:
        doc = Doc(y)
        esc, mb = escalas_anio(doc), minimos_anio(doc)
        (OUT / f"escalas_{y}.json").write_text(volcar(esc), encoding="utf-8")
        (OUT / f"minimos_bonif_{y}.json").write_text(volcar(mb), encoding="utf-8")
        malas = [c for c, v in esc["ccaa"].items() if not v["validada"]]
        resto = [c for c, v in esc["ccaa"].items() if v.get("comprobacion_resto") != "ok"]
        print(y, "propia:", " ".join(f"{c}:{v['tipo_maximo'] * 100:g}" for c, v in esc["ccaa"].items()),
              "| estatal:", " ".join(esc["ccaa_escala_estatal"]), "| NO valida:", malas, "| resto≠:", resto)


if __name__ == "__main__":
    main()
