"""Convierte los PDF de 'Tributación Autonómica. Medidas [año] - Capítulo IV' a texto y extrae
las secciones de Impuesto sobre el Patrimonio y de Sucesiones y Donaciones, troceadas por CCAA.

Uso: python3 -m motor.trocear_pdf fuentes/pdf/  ->  fuentes/txt/<año>/{IP,ISD}_<CCAA>.txt
"""
from __future__ import annotations

import re
import subprocess
import sys
import unicodedata
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent

CABECERAS_CCAA = {
    "CAT": r"CATALU[ÑN]A", "GAL": r"GALICIA", "AND": r"ANDALUC[ÍI]A", "AST": r"PRINCIPADO DE ASTURIAS",
    "CNT": r"CANTABRIA", "RIO": r"LA RIOJA", "MUR": r"REGI[ÓO]N DE MURCIA", "VAL": r"COMUNI(?:TAT|DAD) VALENCIANA",
    "ARA": r"ARAG[ÓO]N", "CLM": r"CASTILLA[- ]LA MANCHA", "CAN": r"CANARIAS", "EXT": r"EXTREMADURA",
    "BAL": r"ILLES BALEARS|ISLAS BALEARES", "MAD": r"MADRID", "CYL": r"CASTILLA Y LE[ÓO]N",
}
SECCIONES = {
    "IP": r"^\s*I?MPUESTO SOBRE (?:EL )?PATRIMONIO\s*\*?\s*$",
    "ISD": r"^\s*IMPUESTO SOBRE SUCESIONES Y DONACIONES\s*$",
    "_FIN": r"^\s*IMPUESTO SOBRE TRANSMISIONES PATRIMONIALES",
}


def pdf_a_texto(pdf: Path) -> str:
    return subprocess.run(["pdftotext", "-layout", str(pdf), "-"], capture_output=True, text=True, check=True).stdout


def anio_de(nombre: str) -> int:
    m = re.findall(r"(20[12]\d)", nombre)
    if not m:
        raise ValueError(f"No encuentro el año en {nombre}")
    return int(m[-1])


def _secciones(texto: str):
    """Localiza el inicio del bloque 'MEDIDAS AUTONÓMICAS VIGENTES' de IP e ISD (no el índice)."""
    lineas = texto.splitlines()
    pos = {}
    for clave, pat in SECCIONES.items():
        hits = [i for i, l in enumerate(lineas) if re.match(pat, l)]
        # La primera aparición suele ser el índice; la sección real va seguida de cabeceras de CCAA.
        pos[clave] = hits
    return lineas, pos


def trocear(pdf: Path, destino: Path):
    texto = pdf_a_texto(pdf)
    anio = anio_de(pdf.name)
    d = destino / str(anio)
    d.mkdir(parents=True, exist_ok=True)
    (d / "completo.txt").write_text(texto, encoding="utf-8")
    lineas, pos = _secciones(texto)
    informe = {}
    for imp, sig in (("IP", "ISD"), ("ISD", "_FIN")):
        # elegir la aparición con más contenido hasta la siguiente sección
        mejor = None
        for ini in pos[imp]:
            fins = [j for j in pos[sig] if j > ini]
            if not fins:
                continue
            fin = fins[0]
            if mejor is None or (fin - ini) > (mejor[1] - mejor[0]):
                mejor = (ini, fin)
        if mejor is None:
            informe[imp] = "NO ENCONTRADA"
            continue
        bloque = lineas[mejor[0]:mejor[1]]
        (d / f"{imp}.txt").write_text("\n".join(bloque), encoding="utf-8")
        # trocear por CCAA (cabecera sola en una línea)
        marcas = []
        for i, l in enumerate(bloque):
            s = l.strip()
            for cod, pat in CABECERAS_CCAA.items():
                if re.fullmatch(pat, s):
                    marcas.append((i, cod))
        trozos = {}
        for k, (i, cod) in enumerate(marcas):
            fin = marcas[k + 1][0] if k + 1 < len(marcas) else len(bloque)
            if cod in trozos:  # cabecera repetida (índice interno): conservar el trozo más largo
                if fin - i <= len(trozos[cod]):
                    continue
            trozos[cod] = bloque[i:fin]
        for cod, tr in trozos.items():
            (d / f"{imp}_{cod}.txt").write_text("\n".join(tr), encoding="utf-8")
        informe[imp] = f"{len(bloque)} líneas, CCAA: {sorted(trozos)}"
    return anio, informe


def main(argv=None):
    argv = argv or sys.argv[1:]
    src = Path(argv[0]) if argv else RAIZ / "fuentes" / "pdf"
    for pdf in sorted(src.glob("*.pdf")):
        try:
            anio, inf = trocear(pdf, RAIZ / "fuentes" / "txt")
            print(anio, pdf.name, inf)
        except Exception as e:  # noqa: BLE001
            print("ERROR", pdf.name, e)


if __name__ == "__main__":
    main()
