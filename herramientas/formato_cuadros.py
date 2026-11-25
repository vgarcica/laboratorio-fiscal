"""Formato de números y de cuadros del artículo (desde el 21/11/2026).

En todo el texto en español:
  - separador decimal: punto (3.75 %, 0.55);
  - millares: sin separador en las cifras de cuatro dígitos (5346 M€) y con espacio duro en las de cinco o más
    (216 645 declarantes), como recomienda la RAE cuando el punto es decimal;
  - el resumen en inglés sigue la norma inglesa y no se toca.
Cuadros: el ancho de cada columna (los guiones de la línea que separa la cabecera) se reparte según la palabra más
larga y la longitud de sus celdas, para que pandoc no corte palabras en la primera columna.

  from formato_cuadros import numeros, anchos, separador
"""
import re

NBSP = " "
_MILES = re.compile(r"(?<![\d.,])([1-9]\d{0,2}(?:\.\d{3})+)(?![\d]|[.,]\d)")
_DECIMAL = re.compile(r"(?<=\d),(?=\d)")
_LARGO = re.compile(r"(?<![\d.,\w/-])(\d{5,})(?![\d]|[.,]\d)")


def agrupar(digitos):
    """'216645' -> '216 645' (espacio duro); cuatro cifras o menos, sin separador."""
    if len(digitos) <= 4:
        return digitos
    g = []
    while digitos:
        g.insert(0, digitos[-3:]); digitos = digitos[:-3]
    return NBSP.join(g)


def _linea_texto(l):
    l = _MILES.sub(lambda m: agrupar(m.group(1).replace(".", "")), l)
    return _DECIMAL.sub(".", l)


def _linea_cuadro(l):
    l = _DECIMAL.sub(".", l)
    l = re.sub(r"\bp ([=≈<>]) (?=\d)", lambda m: f"p{NBSP}{m.group(1)}{NBSP}", l)   # p = 0.003 sin cortes
    l = re.sub(r"(?<=\d) %", NBSP + "%", l)                                            # 100 % sin cortes
    return _LARGO.sub(lambda m: agrupar(m.group(1)), l)


def numeros(md):
    """Aplica el formato de números al borrador en markdown (salvo la cabecera YAML, el resumen en inglés, las
    referencias bibliográficas y las ecuaciones)."""
    out, seccion, yaml = [], "", False
    for i, l in enumerate(md.split("\n")):
        if i == 0 and l.strip() == "---":
            yaml = True; out.append(l); continue
        if yaml:
            yaml = l.strip() != "---"; out.append(l); continue
        if l.startswith("# "):
            seccion = l[2:].strip()
        if seccion in ("Abstract", "Referencias bibliográficas") or "$$" in l or l.lstrip().startswith("**Keywords"):
            out.append(l); continue
        out.append(_linea_cuadro(l) if l.startswith("|") else _linea_texto(l))
    return "\n".join(out)


def separador(filas, alineacion=None, total=76, cabecera=True):
    """Línea |---| con guiones proporcionales al ancho de cada columna (pandoc reparte el ancho de la página en esa
    proporción). Mínimo: la palabra más larga, o la celda entera si es corta (12 caracteres o menos), más el margen
    de la celda; el ancho que sobra se reparte según lo que le falta a cada columna para su celda más larga.
    total: caracteres que caben en una línea (unos 76 en Times de 12 puntos y 16 cm).
    cabecera: si es False, la cabecera (primera fila) solo cuenta por su palabra más larga, no por su longitud: las
    cabeceras largas se reparten en varias líneas y el ancho va a las columnas con celdas largas."""
    n = max(len(f) for f in filas)
    alineacion = alineacion or [""] * n
    mins, desea = [], []
    for j in range(n):
        celdas = [f[j].strip() for f in filas if j < len(f)]
        cuerpo = celdas if cabecera else [f[j].strip() for f in filas[1:] if j < len(f)]
        palabra = max((len(x) for c in celdas for x in c.split(" ")), default=3)   # el espacio duro no corta
        corta = max((len(c) for c in cuerpo if len(c) <= 12), default=0)
        mins.append(max(palabra, corta, 3) + 3)
        desea.append(max((len(c) for c in cuerpo), default=3) + 3)
    w = list(mins)
    sobra = total - sum(mins)
    falta = [max(0, d - m) for d, m in zip(desea, mins)]
    if sobra > 0 and sum(falta):
        w = [m + min(f, sobra * f / sum(falta)) for m, f in zip(mins, falta)]
    d = [max(3, round(x)) for x in w]
    return "|" + "|".join("-" * (k - 1) + ":" if a == ":" else "-" * k for k, a in zip(d, alineacion)) + "|"


def anchos(md, cabecera=True, total=76):
    """Recalcula la línea separadora de cada cuadro del markdown (cabecera: ver separador)."""
    L = md.split("\n"); i = 0
    while i < len(L):
        if L[i].startswith("|") and i + 1 < len(L) and re.fullmatch(r"\|(\s*:?-+:?\s*\|)+", L[i + 1].strip()):
            j = i + 2
            while j < len(L) and L[j].startswith("|"):
                j += 1
            filas = [[c for c in L[k].strip().strip("|").split("|")] for k in [i] + list(range(i + 2, j))]
            al = [":" if c.strip().endswith(":") else "" for c in L[i + 1].strip().strip("|").split("|")]
            L[i + 1] = separador(filas, al, total=total, cabecera=cabecera)
            i = j
        else:
            i += 1
    return "\n".join(L)
