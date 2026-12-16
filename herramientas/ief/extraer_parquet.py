"""Extractor en flujo (7-Zip -> Parquet ZSTD) del Panel de Hogares IEF/AEAT/INE (2016-2023).

Uso:
  python herramientas/ief/extraer_parquet.py --tablas 10_iden,adicionales,6_m714,1_iden,5_patrimonio
  python herramientas/ief/extraer_parquet.py --tablas 2_renta --anios 2016-2023

Lee directamente desde C:/data/ief_microdatos/originales/P HOGARES 2023.rar con `7z e -so` (el RAR no es sólido,
permite acceso directo fichero a fichero sin descomprimir .txt a disco) usando los Excels oficiales de diseño de
registro en documentacion/00_DiseñoRegistro_*.xlsx.

Escribe Parquet comprimido con ZSTD en C:/data/ief_microdatos/parquet/<tabla>/.
En 6_M714 filtra en vuelo los no declarantes (líneas vacías o solo puntos), reduciendo ~18 GB de texto a <200 MB.
"""
from __future__ import annotations

import argparse
import csv
import io
import os
import re
import subprocess
import time
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path

import openpyxl
import pyarrow as pa
import pyarrow.parquet as pq

BASE_IEF = Path(os.environ.get("IEF_MICRODATOS_DIR", r"C:\data\ief_microdatos"))
RAR_HOGARES = BASE_IEF / "originales" / "P HOGARES 2023.rar"
DOC_DIR = BASE_IEF / "documentacion"
PARQUET_DIR = BASE_IEF / "parquet"
SEVENZ = os.environ.get("SEVENZ_EXE", r"C:\Program Files\7-Zip\7z.exe")

ANIOS_PANEL = list(range(2016, 2024))
CHUNK_ROWS = 200_000


def _excel_para_anio(anio: int) -> Path:
    if anio <= 2019:
        return DOC_DIR / "00_DiseñoRegistro_2016_2019.xlsx"
    return DOC_DIR / f"00_DiseñoRegistro_{anio}.xlsx"


def _esquema_fijo(anio: int, hoja: str, bloque: int = 1) -> list[tuple[str, int, int, str, int]]:
    """Devuelve [(nombre, start0, end0, tipo, decimales)] desde el Excel oficial de diseño de registro."""
    wb = openpyxl.load_workbook(_excel_para_anio(anio), read_only=True, data_only=True)
    ws = wb[hoja]
    rows = list(ws.iter_rows(values_only=True))
    wb.close()
    hi = next(i for i, r in enumerate(rows[:15]) if any(str(c).strip() == "Variable" for c in r if c))
    offset = 0 if bloque == 1 else 7
    cols = []
    for r in rows[hi + 1:]:
        if len(r) <= offset + 3:
            continue
        pos, var, tipo, lon = r[offset], r[offset + 1], r[offset + 2], r[offset + 3]
        dec = r[offset + 4] if len(r) > offset + 4 and isinstance(r[offset + 4], (int, float)) else 0
        if isinstance(pos, (int, float)) and var:
            s0 = int(pos) - 1
            cols.append((str(var).strip(), s0, s0 + int(lon), str(tipo).strip(), int(dec or 0)))
    assert cols, f"Sin columnas en {hoja} ({anio}, bloque {bloque})"
    return cols


def _rutas_rar() -> list[str]:
    raw = (DOC_DIR / "P HOGARES 2023.txt").read_bytes()
    txt = raw.decode("utf-16") if raw[:2] in (b"\xff\xfe", b"\xfe\xff") else raw.decode("utf-8", errors="ignore")
    return re.findall(r"(P HOGARES 2023\\[^\r\n]+)", txt)


def _buscar_miembro(rutas: list[str], anio: int, prefijo: str) -> str:
    """Localiza el fichero interno del año (con o sin guion bajo inicial en 2021-2023)."""
    carpeta = f"P HOGARES 2023\\{anio}\\"
    cands = [r for r in rutas if r.startswith(carpeta)]
    pat = re.compile(rf"^_?{re.escape(prefijo)}_?{anio}\.txt$", re.I)
    for c in cands:
        if pat.match(c.split("\\")[-1]):
            return c
    raise FileNotFoundError(f"No encontrado {prefijo} para {anio} en {cands[:6]}")


def _pa_schema(cols: list[tuple[str, int, int, str, int]], incluir_anio: bool = True) -> pa.Schema:
    fields = [pa.field("anio", pa.int16())] if incluir_anio else []
    for name, _, _, tipo, dec in cols:
        if tipo.lower() == "char":
            t = pa.string()
        elif dec == 0 and name in ("IDENPER", "IDENHOG", "IDENPERS_CONY"):
            t = pa.int64()
        elif dec == 0:
            t = pa.float64()
        else:
            t = pa.float64()
        fields.append(pa.field(name, t))
    return pa.schema(fields)


def _parse_int(b: bytes):
    s = b.strip()
    if not s or s == b".":
        return None
    try:
        return int(s)
    except ValueError:
        return int(float(s))


def _parse_float(b: bytes):
    s = b.strip()
    if not s or s == b".":
        return None
    if b"," in s:
        s = s.replace(b",", b"") if b"." in s else s.replace(b",", b".")
    return float(s)


def _parse_str(b: bytes):
    s = b.strip()
    if not s or s == b".":
        return None
    return s.decode("latin-1")


def extraer_fijo(
    miembro: str,
    destino: Path,
    anio: int,
    cols: list[tuple[str, int, int, str, int]],
    solo_no_vacio_desde: int | None = None,
    forzar: bool = False,
) -> tuple[int, int]:
    """Convierte un fichero de ancho fijo del RAR a Parquet en flujo. Devuelve (filas_leidas, filas_escritas)."""
    if destino.exists() and not forzar:
        pf = pq.ParquetFile(destino)
        print(f"  [saltado] {destino.name} ({pf.metadata.num_rows:,} filas)")
        return pf.metadata.num_rows, pf.metadata.num_rows
    destino.parent.mkdir(parents=True, exist_ok=True)
    tmp = destino.with_suffix(".parquet.tmp")
    schema = _pa_schema(cols, incluir_anio=True)
    # Prepara índices tipados para minimizar llamadas en el bucle interno
    kind_cols: list[tuple[int, int, int, int, frozenset[bytes]]] = []
    # tipo_cod: 0=str, 1=int, 2=float
    for k, (name, s0, e0, tipo, dec) in enumerate(cols):
        w = e0 - s0
        empties = frozenset((b" " * w, b" " * (w - 1) + b".", b"." + b" " * (w - 1)))
        if tipo.lower() == "char":
            tc = 0
        elif dec == 0 and name in ("IDENPER", "IDENHOG", "IDENPERS_CONY"):
            tc = 1
        else:
            tc = 2
        kind_cols.append((k, s0, e0, tc, empties))

    t0 = time.time()
    proc = subprocess.Popen([SEVENZ, "e", "-so", str(RAR_HOGARES), miembro], stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    leidas = escritas = 0
    buf = [[] for _ in cols]

    def flush(writer):
        nonlocal buf
        n = len(buf[0])
        if not n:
            return
        arrays = [pa.array([anio] * n, type=pa.int16())] + [
            pa.array(col_vals, type=schema.field(k + 1).type) for k, col_vals in enumerate(buf)
        ]
        writer.write_batch(pa.RecordBatch.from_arrays(arrays, schema=schema))
        buf = [[] for _ in cols]

    _float = float
    _int = int
    with pq.ParquetWriter(tmp, schema, compression="zstd", compression_level=5) as writer:
        assert proc.stdout is not None
        for raw in proc.stdout:
            leidas += 1
            if solo_no_vacio_desde is not None and not raw[solo_no_vacio_desde:].strip(b" .\r\n"):
                continue
            for k, s0, e0, tc, empties in kind_cols:
                v = raw[s0:e0]
                if v in empties:
                    buf[k].append(None)
                elif tc == 2:
                    try:
                        buf[k].append(_float(v))
                    except ValueError:
                        s = v.strip()
                        if not s or s == b".":
                            buf[k].append(None)
                        else:
                            buf[k].append(_float(s.replace(b",", b"") if b"." in s else s.replace(b",", b".")))
                elif tc == 1:
                    try:
                        buf[k].append(_int(v))
                    except ValueError:
                        s = v.strip()
                        buf[k].append(None if (not s or s == b".") else _int(_float(s)))
                else:
                    s = v.strip()
                    buf[k].append(None if (not s or s == b".") else s.decode("latin-1"))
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


def extraer_csv_rar(
    miembro: str,
    destino: Path,
    columnas: list[tuple[str, pa.DataType]],
    tiene_cabecera: bool,
    forzar: bool = False,
) -> int:
    """Convierte un fichero delimitado por `;` del RAR a Parquet en flujo."""
    if destino.exists() and not forzar:
        pf = pq.ParquetFile(destino)
        print(f"  [saltado] {destino.name} ({pf.metadata.num_rows:,} filas)")
        return pf.metadata.num_rows
    destino.parent.mkdir(parents=True, exist_ok=True)
    tmp = destino.with_suffix(".parquet.tmp")
    schema = pa.schema([pa.field(n, t) for n, t in columnas])
    t0 = time.time()
    proc = subprocess.Popen([SEVENZ, "e", "-so", str(RAR_HOGARES), miembro], stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    assert proc.stdout is not None
    reader = csv.reader(io.TextIOWrapper(proc.stdout, encoding="latin-1", errors="replace"), delimiter=";")
    if tiene_cabecera:
        next(reader, None)
    buf = [[] for _ in columnas]
    total = 0

    def conv(val: str, t: pa.DataType):
        s = val.strip()
        if not s or s == ".":
            return None
        if pa.types.is_integer(t):
            return int(s)
        if pa.types.is_floating(t):
            return float(s.replace(",", "."))
        return s

    with pq.ParquetWriter(tmp, schema, compression="zstd", compression_level=5) as writer:
        for row in reader:
            if not row:
                continue
            for k, (_, t) in enumerate(columnas):
                buf[k].append(conv(row[k], t) if k < len(row) else None)
            total += 1
            if len(buf[0]) >= CHUNK_ROWS:
                writer.write_batch(pa.RecordBatch.from_arrays(
                    [pa.array(buf[k], type=columnas[k][1]) for k in range(len(columnas))], schema=schema))
                buf = [[] for _ in columnas]
        if buf[0]:
            writer.write_batch(pa.RecordBatch.from_arrays(
                [pa.array(buf[k], type=columnas[k][1]) for k in range(len(columnas))], schema=schema))
    rc = proc.wait()
    if rc != 0:
        tmp.unlink(missing_ok=True)
        raise RuntimeError(f"7z falló ({rc}) en {miembro}")
    tmp.replace(destino)
    mb = destino.stat().st_size / (1024 * 1024)
    print(f"  OK {destino.name}: {total:,} filas ({mb:.1f} MB, {time.time() - t0:.1f} s)")
    return total


def _tarea_fijo(tarea: tuple[str, Path, int, list[tuple[str, int, int, str, int]], int | None, bool]):
    return extraer_fijo(*tarea)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--tablas", default="10_iden,adicionales,6_m714,1_iden,5_patrimonio",
                    help="Lista separada por comas: 10_iden, adicionales, relaciones, 6_m714, 1_iden, 5_patrimonio, 2_renta")
    ap.add_argument("--anios", default="2016-2023", help="Rango (ej. 2016-2023) o lista (ej. 2021,2022,2023)")
    ap.add_argument("--workers", type=int, default=1, help="Procesos en paralelo por año (recomendado 4-6 para 2_renta)")
    ap.add_argument("--forzar", action="store_true")
    args = ap.parse_args(argv)

    if "-" in args.anios:
        a0, a1 = (int(x) for x in args.anios.split("-"))
        anios = list(range(a0, a1 + 1))
    else:
        anios = [int(x) for x in args.anios.split(",")]
    tablas = [t.strip().lower() for t in args.tablas.split(",") if t.strip()]
    rutas = _rutas_rar()

    if "10_iden" in tablas:
        print("=== 10_IDEN (personas 2016-2023) ===")
        extraer_csv_rar(
            r"P HOGARES 2023\000 IDEN\10_IDEN_2023.txt",
            PARQUET_DIR / "personas_10_iden.parquet",
            [("IDENPER", pa.int64()), ("SEXO", pa.string()), ("ANNAC", pa.int16()), ("PAISNACIM", pa.string())],
            tiene_cabecera=True,
            forzar=args.forzar,
        )

    if "relaciones" in tablas:
        print("=== 001 Relaciones (lazos familiares 2016-2023) ===")
        cols_rel = [("IDEN_M", pa.int64()), ("Relacion", pa.string()), ("IDEN_R", pa.int64())]
        for tag, suf in (("2016_2019", "2016_2019"), ("2020", "2020"), ("2021", "2021"), ("2022", "2022"), ("2023", "2023")):
            extraer_csv_rar(
                rf"P HOGARES 2023\001 Relaciones\Relaciones_{suf}.txt",
                PARQUET_DIR / "relaciones" / f"relaciones_{tag}.parquet",
                cols_rel,
                tiene_cabecera=True,
                forzar=args.forzar,
            )

    if "adicionales" in tablas:
        print("=== 002 Ficheros adicionales (AnnoDefuncion, Causantes, Herederos) ===")
        extraer_csv_rar(
            r"P HOGARES 2023\002 Ficheros adicionales\AnnoDefuncion.txt",
            PARQUET_DIR / "adicionales" / "anno_defuncion.parquet",
            [("IDENPER", pa.int64()), ("anio_defuncion", pa.int16())],
            tiene_cabecera=False,
            forzar=args.forzar,
        )
        cols_isd = [
            ("IDENPER_SP", pa.int64()), ("IDENPER_CAUS", pa.int64()), ("modalidad", pa.string()),
            ("anio_devengo", pa.int16()), ("anio_baja", pa.int16()), ("grupo_parentesco", pa.string()),
        ]
        extraer_csv_rar(
            r"P HOGARES 2023\002 Ficheros adicionales\Causantes.txt",
            PARQUET_DIR / "adicionales" / "causantes.parquet",
            cols_isd,
            tiene_cabecera=False,
            forzar=args.forzar,
        )
        extraer_csv_rar(
            r"P HOGARES 2023\002 Ficheros adicionales\Herederos.txt",
            PARQUET_DIR / "adicionales" / "herederos.parquet",
            cols_isd,
            tiene_cabecera=False,
            forzar=args.forzar,
        )

    tareas: list[tuple[str, Path, int, list[tuple[str, int, int, str, int]], int | None, bool]] = []
    for nombre, hoja, bloque_def, pref, filtro_desde in (
        ("6_m714", "6_Mod714", 1, "6_M714", 22),
        ("1_iden", "1_IDEN", 2, "1_IDEN", None),
        ("5_patrimonio", "5_Patrimonio", 1, "5_Patrimonio", None),
        ("2_renta", "2_Renta", 1, "2_Renta", None),
    ):
        if nombre not in tablas:
            continue
        print(f"=== {nombre} ({anios[0]}-{anios[-1]}) ===", flush=True)
        for a in anios:
            miembro = _buscar_miembro(rutas, a, pref)
            # En 00_DiseñoRegistro_2016_2019.xlsx, 6_Mod714 y 2_Renta ponen 2016-2017 en bloque 1 y 2018-2019 en bloque 2
            bloque = 2 if (a in (2018, 2019) and nombre in ("6_m714", "2_renta")) else bloque_def
            cols = _esquema_fijo(a, hoja, bloque=bloque)
            tareas.append((miembro, PARQUET_DIR / nombre / f"{nombre}_{a}.parquet", a, cols, filtro_desde, args.forzar))

    if args.workers <= 1 or len(tareas) <= 1:
        for t in tareas:
            extraer_fijo(*t)
    else:
        with ProcessPoolExecutor(max_workers=args.workers) as ex:
            futs = [ex.submit(_tarea_fijo, t) for t in tareas]
            for f in as_completed(futs):
                f.result()


if __name__ == "__main__":
    main()
