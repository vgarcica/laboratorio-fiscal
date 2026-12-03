"""Extractor en flujo (7-Zip -> Parquet ZSTD) del Módulo Inmobiliario IEF/AEAT (2022-2023).

Uso:
  python herramientas/ief/extraer_inmobiliario.py --anios 2023
  python herramientas/ief/extraer_inmobiliario.py --anios 2022,2023 --tablas vivhab,inm_pr

Lee directamente desde C:/data/ief_microdatos/originales/MODULO INMOBILIARIO 2023.rar con `7z e -so`
(el RAR no es sólido, permite acceso directo fichero a fichero sin descomprimir .txt a disco),
filtra en vuelo las líneas vacías tras IDENPER y guarda Parquet ZSTD en
C:/data/ief_microdatos/parquet/inmobiliario/.

Esquema verificado contra documentacion/DiseñoRegistro_Inmuebles_2022_2023.xlsx:
- VIVHAB<anio>.TXT (LRECL=29): IDENPER(1-11), TIPO(12-13), URBACLAVE(14), RC_ANONIMA(15-25), MARCA(26-29)
- INM_PR<anio>.TXT (LRECL=61): IDENPER(1-11), URBACODERE(12-13), URBAPORBIN(14-19), URBAVALORC(20-34),
                               URBAFECHIN(35-42), URBAFECHFI(43-50), RC_ANONIMA(51-61)
"""
from __future__ import annotations

import argparse
import os
import subprocess
import time
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq

BASE_IEF = Path(os.environ.get("IEF_MICRODATOS_DIR", r"C:\data\ief_microdatos"))
RAR_INMOB = BASE_IEF / "originales" / "MODULO INMOBILIARIO 2023.rar"
PARQUET_INMOB = BASE_IEF / "parquet" / "inmobiliario"
SEVENZ = os.environ.get("SEVENZ_EXE", r"C:\Program Files\7-Zip\7z.exe")
CHUNK_ROWS = 250_000

# (nombre, start0, end0, tipo_pa)
COLS_VIVHAB = [
    ("IDENPER", 0, 11, pa.int64()),
    ("TIPO", 11, 13, pa.string()),
    ("URBACLAVE", 13, 14, pa.string()),
    ("RC_ANONIMA", 14, 25, pa.int64()),
    ("MARCA", 25, 29, pa.string()),
]

COLS_INM_PR = [
    ("IDENPER", 0, 11, pa.int64()),
    ("URBACODERE", 11, 13, pa.string()),
    ("URBAPORBIN", 13, 19, pa.float64()),
    ("URBAVALORC", 19, 34, pa.float64()),
    ("URBAFECHIN", 34, 42, pa.int32()),
    ("URBAFECHFI", 42, 50, pa.int32()),
    ("RC_ANONIMA", 50, 61, pa.int64()),
]


def extraer_tabla_inmob(
    miembro: str,
    destino: Path,
    anio: int,
    cols: list[tuple[str, int, int, pa.DataType]],
    forzar: bool = False,
) -> tuple[int, int]:
    """Extrae una tabla de ancho fijo del RAR del módulo inmobiliario a Parquet ZSTD, filtrando filas vacías."""
    if destino.exists() and not forzar:
        pf = pq.ParquetFile(destino)
        print(f"  [saltado] {destino.name} ({pf.metadata.num_rows:,} filas)")
        return pf.metadata.num_rows, pf.metadata.num_rows

    destino.parent.mkdir(parents=True, exist_ok=True)
    tmp = destino.with_suffix(".parquet.tmp")
    schema = pa.schema([pa.field("anio", pa.int16())] + [pa.field(n, t) for n, _, _, t in cols])

    # Precompila tipo rápido: 0=str, 1=int, 2=float
    kind_cols = []
    for k, (_, s0, e0, t) in enumerate(cols):
        if pa.types.is_string(t):
            tc = 0
        elif pa.types.is_integer(t):
            tc = 1
        else:
            tc = 2
        kind_cols.append((k, s0, e0, tc))

    t0 = time.time()
    proc = subprocess.Popen(
        [SEVENZ, "e", "-so", str(RAR_INMOB), miembro],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    leidas = escritas = 0
    buf = [[] for _ in cols]

    def flush(writer):
        nonlocal buf
        n = len(buf[0])
        if not n:
            return
        arrays = [pa.array([anio] * n, type=pa.int16())] + [
            pa.array(buf[k], type=cols[k][3]) for k in range(len(cols))
        ]
        writer.write_batch(pa.RecordBatch.from_arrays(arrays, schema=schema))
        buf = [[] for _ in cols]

    _int = int
    _float = float
    with pq.ParquetWriter(tmp, schema, compression="zstd", compression_level=5) as writer:
        assert proc.stdout is not None
        for raw in proc.stdout:
            leidas += 1
            # Filtra en vuelo registros de personas sin datos inmobiliarios (blancos tras IDENPER)
            if not raw[11:].strip(b" .\r\n"):
                continue
            for k, s0, e0, tc in kind_cols:
                s = raw[s0:e0].strip()
                if not s or s == b".":
                    buf[k].append(None)
                elif tc == 1:
                    buf[k].append(_int(s))
                elif tc == 2:
                    buf[k].append(_float(s.replace(b",", b".") if b"," in s else s))
                else:
                    buf[k].append(s.decode("latin-1"))
            escritas += 1
            if len(buf[0]) >= CHUNK_ROWS:
                flush(writer)
        flush(writer)

    err = proc.stderr.read().decode("latin-1", errors="ignore") if proc.stderr else ""
    rc = proc.wait()
    if rc != 0:
        tmp.unlink(missing_ok=True)
        raise RuntimeError(f"7z falló ({rc}) en {miembro}: {err[:400]}")
    tmp.replace(destino)
    mb = destino.stat().st_size / (1024 * 1024)
    print(f"  OK {destino.name}: {escritas:,} / {leidas:,} filas ({mb:.1f} MB, {time.time() - t0:.1f} s)")
    return leidas, escritas


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--anios", default="2023", help="Lista separada por comas (ej. 2023 o 2022,2023)")
    ap.add_argument("--tablas", default="vivhab,inm_pr", help="vivhab,inm_pr")
    ap.add_argument("--forzar", action="store_true")
    args = ap.parse_args(argv)

    anios = [int(x) for x in args.anios.split(",") if x.strip()]
    tablas = [t.strip().lower() for t in args.tablas.split(",") if t.strip()]

    for anio in anios:
        if "vivhab" in tablas:
            print(f"=== VIVHAB {anio} ===")
            extraer_tabla_inmob(
                rf"MODULO INMOBILIARIO 2023\panel_inmob_txt\VIVHAB{anio}.TXT",
                PARQUET_INMOB / f"vivhab_{anio}.parquet",
                anio,
                COLS_VIVHAB,
                forzar=args.forzar,
            )
        if "inm_pr" in tablas:
            print(f"=== INM_PR {anio} ===")
            extraer_tabla_inmob(
                rf"MODULO INMOBILIARIO 2023\panel_inmob_txt\INM_PR{anio}.TXT",
                PARQUET_INMOB / f"inm_pr_{anio}.parquet",
                anio,
                COLS_INM_PR,
                forzar=args.forzar,
            )


if __name__ == "__main__":
    main()
