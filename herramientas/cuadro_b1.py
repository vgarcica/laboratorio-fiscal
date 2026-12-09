"""Cuadro B1 del artículo: mínimo exento, tipo marginal máximo y bonificación general del IP por comunidad.

  python herramientas/cuadro_b1.py            escribe docs/patrimonio/cuadro_B1.md y lo inserta en el borrador
  python herramientas/cuadro_b1.py --ver      solo lo muestra en pantalla

Todo sale de `motor.ip.regimen(ccaa, año)`, es decir, de `params/ccaa_ip/*.json`, `params/overrides_ip.json` y
`params/estado.json`. No hay ninguna cifra escrita a mano. El cuadro se inserta en
el borrador local (`docs/patrimonio/borrador_articulo_*.md`, fuera del repositorio) entre las marcas `<!-- B1:inicio -->` y `<!-- B1:fin -->`.

Formato: título encima, fuente debajo, notas con letras
minúsculas y punto como separador decimal en los cuadros.
"""
from __future__ import annotations

import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))
from motor import ip  # noqa: E402

ANIOS = (2012, 2021, 2022, 2024)
_B = sorted((RAIZ / "docs" / "patrimonio").glob("borrador_articulo_*.md"))
BORRADOR = _B[0] if _B else RAIZ / "docs" / "patrimonio" / "borrador_articulo.md"
SALIDA = RAIZ / "docs" / "patrimonio" / "cuadro_B1.md"
MARCAS = ("<!-- B1:inicio -->", "<!-- B1:fin -->")


def _miles(x: float) -> str:
    """Miles de euros, sin separador de millares: la revista pide punto decimal en los cuadros y así no hay
    ambigüedad entre el punto de millares español y el decimal."""
    return f"{round(x / 1000)}"


def bonificacion(spec: dict) -> str:
    """Descripción corta de la bonificación general, a partir de la especificación del motor."""
    t = spec.get("tipo", "ninguna")
    if t == "ninguna":
        return "—"
    if t == "porcentaje":
        return f"{100 * spec['pct']:.0f} %"
    if t == "diferencia_itsgf":
        return "IP − ITSGF"
    if t == "porcentaje_menos_itsgf":
        return f"{100 * spec['pct']:.0f} % − ITSGF"
    if t == "umbral":
        return (f"{bonificacion(spec['debajo'])} hasta {spec['umbral'] / 1e6:.1f} M€; "
                f"{bonificacion(spec['encima'])} por encima")
    raise ValueError(f"Tipo de bonificación sin descripción: {t}")


def nota_tarifa(cc: str, anio: int) -> str:
    """Letra de la nota del panel B: 'a' estatal supletoria sin escala propia; 'b' escala propia suspendida
    mientras rija el ITSGF (se aplica la estatal); 'c' escala propia transitoria ligada al ITSGF; '' escala propia."""
    bruto = next(r for r in ip._fichero_ccaa(cc)["regimenes"] if r["vigencia"][0] <= anio <= r["vigencia"][1])
    if bruto.get("tarifa_suspendida"):
        return "b"
    if bruto.get("tarifa_transitoria_itsgf"):
        return "c"
    return "" if ip.regimen(cc, anio).tarifa_propia else "a"


def filas():
    """[(código, nombre, {año: (mínimo €, tipo máximo en tanto por uno, tarifa propia, bonificación, nota)})]."""
    out = []
    for cc in ip.CCAA_REGIMEN_COMUN:
        d = {}
        for a in ANIOS:
            r = ip.regimen(cc, a)
            d[a] = (r.minimo_exento, r.tarifa.filas[-1][2], r.tarifa_propia, bonificacion(r.bonificacion),
                    nota_tarifa(cc, a))
        out.append((cc, ip.NOMBRES[cc], d))
    return sorted(out, key=lambda f: f[1])


def _tabla(cabecera, lineas):
    sep = "|---|" + "---:|" * (len(cabecera) - 1)
    return "\n".join(["| " + " | ".join(cabecera) + " |", sep] + ["| " + " | ".join(l) + " |" for l in lineas])


def markdown() -> str:
    from formato_cuadros import anchos, numeros   # anchos de columna proporcionales y formato de números
    return anchos(numeros(_markdown()))


def _markdown() -> str:
    fs = filas()
    cab = ["Comunidad"] + [str(a) for a in ANIOS]
    estatal_min = [_miles(ip.minimo_exento_estatal(a)) for a in ANIOS]
    estatal_max = [f"{100 * ip.tarifa_ip_estatal(a).filas[-1][2]:.2f}" for a in ANIOS]
    a_min = [[n] + [_miles(d[a][0]) for a in ANIOS] for _, n, d in fs] + [["*Norma estatal*"] + estatal_min]
    a_max = [[n] + [f"{100 * d[a][1]:.2f}" + (f"^{d[a][4]}^" if d[a][4] else "") for a in ANIOS] for _, n, d in fs]
    a_max.append(["*Norma estatal*"] + estatal_max)
    a_bon = [[n] + [d[a][3] for a in ANIOS] for _, n, d in fs]
    cab_bon = "|---|" + "---|" * len(ANIOS)
    t_bon = "\n".join(["| " + " | ".join(cab) + " |", cab_bon] + ["| " + " | ".join(l) + " |" for l in a_bon])
    return "\n\n".join([
        "**Cuadro B1. Parámetros del Impuesto sobre el Patrimonio por comunidad autónoma, 2012, 2021, 2022 y 2024**",
        "*Panel A. Mínimo exento (miles de euros)*",
        _tabla(cab, a_min),
        "*Panel B. Tipo marginal máximo de la tarifa (%)*",
        _tabla(cab, a_max),
        "*Panel C. Bonificación general de la cuota*",
        t_bon,
        "^a^ Tarifa estatal supletoria: la comunidad no ha aprobado tarifa propia. ^b^ La comunidad tiene tarifa "
        "propia (máximo del 2.50 %), sin efecto mientras rija el ITSGF: se aplica la estatal. ^c^ Tarifa propia "
        "transitoria mientras rija el ITSGF, idéntica a la estatal; suspende la ordinaria (máximo del 2.50 %). "
        "«IP − ITSGF»: se bonifica la parte de la cuota del IP que excede de la cuota del ITSGF, de modo que el "
        "contribuyente paga a la comunidad lo que de otro modo pagaría al Estado. No se recogen las bonificaciones "
        "específicas (discapacidad, patrimonios protegidos, bienes en el extranjero).",
        "Fuente: elaboración propia a partir de Ministerio de Hacienda, *Tributación Autonómica*, capítulo IV, y "
        "AEAT, *Manual práctico de Patrimonio*. Años de devengo (31 de diciembre).",
    ])


def insertar(texto: str) -> bool:
    """Sustituye el bloque entre las marcas del borrador. Devuelve False si las marcas o el borrador (privado, fuera
    del repositorio) no están."""
    if not BORRADOR.exists():
        return False
    s = BORRADOR.read_text(encoding="utf-8")
    ini, fin = MARCAS
    if ini not in s or fin not in s:
        return False
    a, b = s.index(ini) + len(ini), s.index(fin)
    BORRADOR.write_text(s[:a] + "\n\n" + texto + "\n\n" + s[b:], encoding="utf-8", newline="\n")
    return True


if __name__ == "__main__":
    md = markdown()
    if "--ver" in sys.argv:
        sys.stdout.reconfigure(encoding="utf-8")
        print(md)
    else:
        SALIDA.write_text(md + "\n", encoding="utf-8", newline="\n")
        print(f"Escrito {SALIDA.relative_to(RAIZ)}; borrador actualizado: {insertar(md)}")
