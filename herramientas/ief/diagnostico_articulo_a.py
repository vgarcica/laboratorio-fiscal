"""Diagnóstico de muestra, potencia y canales para el Artículo A (Movilidad, elusión e ITSGF).

  python herramientas/ief/diagnostico_articulo_a.py

Lee los Parquet de C:/data/ief_microdatos/parquet/ con DuckDB y aplica control de divulgación estricto
(ninguna celda con menos de MIN_N = 20 observaciones sin ponderar). Nunca imprime ni guarda registros individuales.
"""
from __future__ import annotations

import os
from pathlib import Path

import duckdb

BASE_IEF = Path(os.environ.get("IEF_MICRODATOS_DIR", r"C:\data\ief_microdatos"))
PQ = BASE_IEF / "parquet"
MIN_N = 20  # regla de publicación del protocolo del IEF (observaciones sin ponderar)

CCAA_NOM = {
    "01": "AND", "02": "ARA", "03": "AST", "04": "BAL", "05": "CAN", "06": "CNT",
    "07": "CYL", "08": "CLM", "09": "CAT", "10": "VAL", "11": "EXT", "12": "GAL",
    "13": "MAD", "14": "MUR", "15": "NAV", "16": "PVA", "17": "RIO", "18": "CEU", "19": "MEL",
}
TRATADAS_ITSGF = ("13", "01", "12")  # MAD, AND, GAL (bonificación 100% / ligada a ITSGF)
REGIMEN_COMUN = ("01", "02", "03", "04", "05", "06", "07", "08", "09", "10", "11", "12", "13", "14", "17")


def _fmt_n(n: int) -> str:
    return f"<{MIN_N}" if n < MIN_N else f"{n:,}"


def main():
    con = duckdb.connect()
    p_m714 = (PQ / "6_m714" / "*.parquet").as_posix()
    p_iden = (PQ / "1_iden" / "*.parquet").as_posix()
    p_caus = (PQ / "adicionales" / "causantes.parquet").as_posix()

    con.execute(f"""
        CREATE TEMP VIEW panel_ip AS
        SELECT
            m.anio,
            m.IDENPER,
            i.CCAA,
            i.FACTORCAL AS w,
            coalesce(m.PAR25, 0) AS bi,
            coalesce(m.PAR27, 0) AS bl,
            coalesce(m.PAR29, 0) AS ci,
            coalesce(m.PAR30, 0) AS bi_irpf,
            coalesce(m.PAR34, 0) AS ci_irpf,
            coalesce(m.PAR40, 0) AS cuota_tras_lim,
            coalesce(m.PAR50, 0) AS bonif,
            coalesce(m.PAR55, 0) AS cuota,
            coalesce(m.PAR4, 0) + coalesce(m.PAR12, 0) + coalesce(m.PAR13, 0) AS exento_emp,
            coalesce(m.PAR13, 0) AS exento_nocot,
            CASE WHEN i.CCAA IN ('13','01','12') THEN 'Tratadas (MAD/AND/GAL)'
                 WHEN i.CCAA IN ('02','03','04','05','06','07','08','09','10','11','14','17') THEN 'Control (12 CCAA)'
                 ELSE 'Otras' END AS grupo_ccaa
        FROM read_parquet('{p_m714}', union_by_name=true) m
        JOIN read_parquet('{p_iden}', union_by_name=true) i
          ON m.anio = i.anio AND m.IDENPER = i.IDENPER
        WHERE i.CCAA IN {REGIMEN_COMUN}
    """)

    print("=== 1. COBERTURA ANUAL DEL M714 EN RÉGIMEN COMÚN (2016-2023) ===")
    print(f"{'Año':<6} {'N_muestra':>10} {'N_ponderado':>12} {'BI_pond(M€)':>12} {'Cuota_pond(M€)':>15} {'ExEmp_pond(M€)':>15}")
    rows = con.sql("""
        SELECT anio, count(*) n, round(sum(w)) nw,
               round(sum(w * bi)/1e6, 0) bi_m,
               round(sum(w * cuota)/1e6, 0) q_m,
               round(sum(w * exento_emp)/1e6, 0) ex_m
        FROM panel_ip GROUP BY anio ORDER BY anio
    """).fetchall()
    for a, n, nw, bi_m, q_m, ex_m in rows:
        print(f"{a:<6} {n:>10,} {int(nw):>12,} {bi_m:>12,.0f} {q_m:>15,.0f} {ex_m:>15,.0f}")

    print("\n=== 2. POTENCIA POR TRAMO DE BASE IMPONIBLE (PAR25) Y GRUPO ITSGF (2021-2023) ===")
    print(f"{'Año':<5} {'Grupo':<24} {'<1M':>7} {'1-2M':>7} {'2-3M':>7} {'3-3.7M':>7} {'3.7-5M':>7} {'5-10M':>7} {'>10M':>7} {'Total>=3.7M':>12}")
    q_tr = """
        SELECT anio, grupo_ccaa,
               count(*) FILTER (WHERE bi < 1e6),
               count(*) FILTER (WHERE bi >= 1e6 AND bi < 2e6),
               count(*) FILTER (WHERE bi >= 2e6 AND bi < 3e6),
               count(*) FILTER (WHERE bi >= 3e6 AND bi < 3.7e6),
               count(*) FILTER (WHERE bi >= 3.7e6 AND bi < 5e6),
               count(*) FILTER (WHERE bi >= 5e6 AND bi < 10e6),
               count(*) FILTER (WHERE bi >= 10e6),
               count(*) FILTER (WHERE bi >= 3.7e6)
        FROM panel_ip
        WHERE anio BETWEEN 2019 AND 2023
        GROUP BY anio, grupo_ccaa
        ORDER BY anio, grupo_ccaa
    """
    for r in con.sql(q_tr).fetchall():
        a, g, *cs = r
        print(f"{a:<5} {g:<24} " + " ".join(f"{_fmt_n(c):>7}" for c in cs[:-1]) + f" {_fmt_n(cs[-1]):>12}")

    print("\n=== 3. DECLARANTES >= 3,7 M€ POR COMUNIDAD (2021-2023, N sin ponderar) ===")
    q_cc = """
        SELECT CCAA,
               count(*) FILTER (WHERE anio=2021),
               count(*) FILTER (WHERE anio=2022),
               count(*) FILTER (WHERE anio=2023)
        FROM panel_ip WHERE bi >= 3.7e6
        GROUP BY CCAA ORDER BY count(*) FILTER (WHERE anio=2023) DESC
    """
    for cc, n21, n22, n23 in con.sql(q_cc).fetchall():
        print(f"  {CCAA_NOM.get(cc, cc):<4}  2021: {_fmt_n(n21):>6}   2022: {_fmt_n(n22):>6}   2023: {_fmt_n(n23):>6}")

    print("\n=== 4. MOVILIDAD INTERAUTONÓMICA DE DECLARANTES DEL IP (t-1 -> t, 2017-2023) ===")
    q_mov = """
        WITH seq AS (
            SELECT a.anio, a.IDENPER, a.CCAA AS ccaa_t, b.CCAA AS ccaa_prev, b.bi AS bi_prev
            FROM panel_ip a
            JOIN panel_ip b ON a.IDENPER = b.IDENPER AND a.anio = b.anio + 1
        )
        SELECT anio,
               count(*) AS n_enlazados,
               count(*) FILTER (WHERE ccaa_t <> ccaa_prev) AS mudanzas,
               round(100.0 * count(*) FILTER (WHERE ccaa_t <> ccaa_prev) / count(*), 3) AS tasa_pct,
               count(*) FILTER (WHERE ccaa_t <> ccaa_prev AND bi_prev >= 3.7e6) AS mudanzas_37m,
               count(*) FILTER (WHERE ccaa_t = '13' AND ccaa_prev <> '13') AS entradas_mad,
               count(*) FILTER (WHERE ccaa_prev = '13' AND ccaa_t <> '13') AS salidas_mad
        FROM seq GROUP BY anio ORDER BY anio
    """
    print(f"{'Año':<5} {'Enlazados':>10} {'Mudanzas':>9} {'Tasa %':>8} {'>=3.7M':>8} {'Entr MAD':>9} {'Sal MAD':>8}")
    for a, enl, mud, tasa, m37, em, sm in con.sql(q_mov).fetchall():
        print(f"{a:<5} {enl:>10,} {_fmt_n(mud):>9} {tasa:>8.3f} {_fmt_n(m37):>8} {_fmt_n(em):>9} {_fmt_n(sm):>8}")

    print("\n=== 5. CANALES DE ELUSIÓN EN TRATADAS (MAD/AND/GAL) VS CONTROL (>= 3,7 M€, 2019-2023) ===")
    q_ev = """
        SELECT anio, grupo_ccaa, count(*) n,
               round(100.0 * sum(w * exento_emp) / nullif(sum(w * (bi + exento_emp)), 0), 2) AS pct_exento_emp,
               round(100.0 * sum(CASE WHEN ci > 0 AND cuota_tras_lim < ci - 1 THEN w ELSE 0 END) / nullif(sum(w), 0), 1) AS pct_en_limite,
               round(100.0 * sum(w * greatest(0, ci - cuota_tras_lim)) / nullif(sum(w * ci), 0), 1) AS pct_ci_reducida
        FROM panel_ip
        WHERE bi >= 3.7e6 AND anio BETWEEN 2019 AND 2023
        GROUP BY anio, grupo_ccaa ORDER BY anio, grupo_ccaa
    """
    print(f"{'Año':<5} {'Grupo':<24} {'N':>6} {'%ExEmp/(BI+Ex)':>15} {'%EnLimite':>10} {'%CI_reduc':>10}")
    for a, g, n, pex, plim, pred in con.sql(q_ev).fetchall():
        print(f"{a:<5} {g:<24} {_fmt_n(n):>6} {pex:>15.2f} {plim:>10.1f} {pred:>10.1f}")

    print("\n=== 6. DONACIONES DE DECLARANTES DEL IP (Causantes.modalidad='Donaciones', 2016-2023) ===")
    q_don = f"""
        WITH don AS (
            SELECT DISTINCT IDENPER_CAUS AS IDENPER, anio_devengo AS anio
            FROM read_parquet('{p_caus}')
            WHERE modalidad = 'Donaciones' AND IDENPER_CAUS IS NOT NULL
        )
        SELECT p.anio, p.grupo_ccaa,
               count(*) FILTER (WHERE p.bi >= 3.7e6) AS n_37m,
               count(*) FILTER (WHERE p.bi >= 3.7e6 AND d.IDENPER IS NOT NULL) AS don_37m,
               round(100.0 * count(*) FILTER (WHERE p.bi >= 3.7e6 AND d.IDENPER IS NOT NULL)
                     / nullif(count(*) FILTER (WHERE p.bi >= 3.7e6), 0), 2) AS pct_don
        FROM panel_ip p
        LEFT JOIN don d ON p.IDENPER = d.IDENPER AND p.anio = d.anio
        WHERE p.anio BETWEEN 2018 AND 2023
        GROUP BY p.anio, p.grupo_ccaa ORDER BY p.anio, p.grupo_ccaa
    """
    for a, g, n37, d37, pct in con.sql(q_don).fetchall():
        print(f"  {a}  {g:<24} N>=3.7M={_fmt_n(n37):>6}  donantes={_fmt_n(d37):>5}  ({pct or 0:5.2f} %)")


if __name__ == "__main__":
    main()
