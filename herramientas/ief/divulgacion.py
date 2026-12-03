"""Control de divulgación del Panel de Hogares IEF-AEAT-INE.

Regla del protocolo del IEF («Normas para la recepción y uso de muestras de microdatos de información tributaria»,
4/12/2024), para toda publicación o documento con resultados:
  - no se publican resultados de celdas con menos de 20 observaciones muestrales;
  - las celdas de 20 a 49 observaciones se marcan con una nota;
  - si se dan tamaños muestrales, se escribe «<20» o «20-49», nunca el número exacto, y el tamaño de una celda
    de menos de 20 no puede deducirse de otras cifras publicadas.

Los cálculos internos (estimaciones intermedias, insumos del motor o del laboratorio que no se publican celda a
celda) pueden usar celdas más pequeñas. Lo que sale a GitHub, Zenodo, los artículos o el laboratorio web pasa por
aquí.

Uso:
  python herramientas/ief/divulgacion.py      # datos/ief_validacion_ip_individual.csv -> ..._publico.csv
"""
from __future__ import annotations

import csv
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent.parent

N_MIN_PUBLICAR = 20
N_NOTA = 50
SUPRIMIDO = "<20"
RANGO_NOTA = "20-49"


def etiqueta_n(n: int) -> str | int:
    """Tamaño muestral tal como puede publicarse."""
    if n < N_MIN_PUBLICAR:
        return SUPRIMIDO
    if n < N_NOTA:
        return RANGO_NOTA
    return n


# Fichero de validación: qué columnas son tamaños de subcelda y qué resultados dependen de cada una.
# n_indiv_lim no se escribe en el CSV, pero es n_muestra - n_conj_irpf - n_sin_lim_cas.
VALIDACION_PRIVADO = RAIZ / "datos" / "ief_validacion_ip_individual.csv"
VALIDACION_PUBLICO = RAIZ / "datos" / "ief_validacion_ip_individual_publico.csv"
VALIDACION_SUBCELDAS = {
    "n_conj_irpf": [],
    "n_sin_lim_cas": [],
    "n_indiv_lim": ["pct_ok_tl_indiv"],
}


def validacion_publicable(filas: list[dict]) -> list[dict]:
    """Copia de las filas de la validación individual que cumple la regla del IEF."""
    salida = []
    for f in filas:
        r = dict(f)
        n = int(r["n_muestra"])
        if n < N_MIN_PUBLICAR:
            continue
        sub = {
            "n_conj_irpf": int(r["n_conj_irpf"]),
            "n_sin_lim_cas": int(r["n_sin_lim_cas"]),
        }
        sub["n_indiv_lim"] = n - sub["n_conj_irpf"] - sub["n_sin_lim_cas"]
        notas = []
        if n < N_NOTA:
            notas.append("n_muestra 20-49")
        r["n_muestra"] = etiqueta_n(n)
        # Cada subcelda de menos de 20 se suprime junto con sus resultados. Si solo una de las tres lo es,
        # se suprime también la menor de las otras dos, para que no pueda deducirse por diferencia con n_muestra.
        pequenas = [k for k, v in sub.items() if v < N_MIN_PUBLICAR]
        if len(pequenas) == 1:
            otras = sorted((v, k) for k, v in sub.items() if k != pequenas[0])
            pequenas.append(otras[0][1])
        for k, v in sub.items():
            if k in pequenas:
                for dep in VALIDACION_SUBCELDAS[k]:
                    r[dep] = ""
                if k in r:
                    r[k] = SUPRIMIDO if v < N_MIN_PUBLICAR else "suprimido"
                notas.append(f"{k} suprimido")
            elif k in r:
                r[k] = etiqueta_n(v)
                if v < N_NOTA:
                    notas.append(f"{k} 20-49")
            elif v < N_NOTA:
                notas.append(f"{k} 20-49")
        r["nota_divulgacion"] = "; ".join(notas)
        salida.append(r)
    return salida


def escribir_validacion_publica(origen: Path = VALIDACION_PRIVADO, destino: Path = VALIDACION_PUBLICO) -> int:
    with origen.open(encoding="utf-8") as fh:
        filas = list(csv.DictReader(fh))
    pub = validacion_publicable(filas)
    with destino.open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=list(pub[0].keys()))
        w.writeheader()
        w.writerows(pub)
    return len(pub)


if __name__ == "__main__":
    k = escribir_validacion_publica()
    print(f"{VALIDACION_PUBLICO.relative_to(RAIZ)}: {k} filas (regla del IEF: <20 suprimido, 20-49 con nota)")
