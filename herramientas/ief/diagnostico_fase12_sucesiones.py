"""Fase 1.2: diagnóstico integral de Sucesiones con microdatos IEF (Causantes, Herederos,
Defunciones) y diagnóstico de potencia para el Artículo B («Mudarse para morir»).

  python herramientas/ief/diagnostico_fase12_sucesiones.py

Lee exclusivamente los Parquet locales de C:/data/ief_microdatos/parquet/ con DuckDB y aplica
estrictamente el protocolo de divulgación del IEF (N >= 20 sin ponderar en toda celda mostrada).
Nunca imprime ni guarda registros individuales.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

import duckdb

RAIZ = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(RAIZ))

from herramientas.ief.fase13_quien_paga_ief import CCAA_MAP, CCAA_SQL, crear_vistas  # noqa: E402

PQ = Path(os.environ.get("IEF_MICRODATOS_DIR", r"C:\data\ief_microdatos")) / "parquet"
MIN_N = 20


def _fn(n: int) -> str:
    return f"<{MIN_N}" if n < MIN_N else f"{n:,}"


def main():
    con = duckdb.connect()
    p = PQ.as_posix()

    # Reutiliza las vistas exactas de Fase 1.3 (mult_ccaa, adultos_2023 y ranking de riqueza 2023)
    print("Construyendo vistas base de Fase 1.3 (adultos_2023, mult_ccaa)...")
    crear_vistas(con)

    # Vista unificada de patrimonio neto aproximado por persona-año (2016-2023)
    # Usa m_lt2m de 2023 por CCAA para escalar inmuebles catastrales, o M714 total si declara IP.
    con.sql(f"""
    CREATE OR REPLACE TEMP VIEW panel_w AS
    SELECT
        i.anio,
        i.IDENPER,
        i.CCAA,
        i.FACTORCAL AS w,
        i.anio - per.ANNAC AS edad,
        (m.IDENPER IS NOT NULL) AS es_m714,
        COALESCE(m.PAR25, 0.0) AS bi_m714,
        COALESCE(m.PAR25,0.0)+COALESCE(m.PAR4,0.0)+COALESCE(m.PAR12,0.0)
          +COALESCE(m.PAR13,0.0)+COALESCE(m.PAR60,0.0) AS w_m714,
        mc.m_lt2m * (COALESCE(p5.IR112111a,0.0)+COALESCE(p5.IR112112a,0.0)+COALESCE(p5.IR112113a,0.0))
          + COALESCE(p5.IR11212,0.0)+COALESCE(p5.IR112131,0.0)+COALESCE(p5.IR112132,0.0)
          + COALESCE(p5.IR112133,0.0)+COALESCE(p5.IR112134,0.0)+COALESCE(p5.IR112135,0.0)
          + COALESCE(p5.IR112136,0.0)+COALESCE(p5.IR11214,0.0)
          - COALESCE(p5.IR1122,0.0) AS w_pat5,
        CASE WHEN m.IDENPER IS NOT NULL THEN
            GREATEST(
                COALESCE(m.PAR25,0.0)+COALESCE(m.PAR4,0.0)+COALESCE(m.PAR12,0.0)
                  +COALESCE(m.PAR13,0.0)+COALESCE(m.PAR60,0.0),
                mc.m_lt2m * (COALESCE(p5.IR112111a,0.0)+COALESCE(p5.IR112112a,0.0)+COALESCE(p5.IR112113a,0.0))
                  + COALESCE(p5.IR11212,0.0)+COALESCE(p5.IR112131,0.0)+COALESCE(p5.IR112132,0.0)
                  + COALESCE(p5.IR112133,0.0)+COALESCE(p5.IR112134,0.0)+COALESCE(p5.IR112135,0.0)
                  + COALESCE(p5.IR112136,0.0)+COALESCE(p5.IR11214,0.0)
                  - COALESCE(p5.IR1122,0.0)
            )
        ELSE
            mc.m_lt2m * (COALESCE(p5.IR112111a,0.0)+COALESCE(p5.IR112112a,0.0)+COALESCE(p5.IR112113a,0.0))
              + COALESCE(p5.IR11212,0.0)+COALESCE(p5.IR112131,0.0)+COALESCE(p5.IR112132,0.0)
              + COALESCE(p5.IR112133,0.0)+COALESCE(p5.IR112134,0.0)+COALESCE(p5.IR112135,0.0)
              + COALESCE(p5.IR112136,0.0)+COALESCE(p5.IR11214,0.0)
              - COALESCE(p5.IR1122,0.0)
        END AS w_est
    FROM read_parquet('{p}/1_iden/1_iden_*.parquet', union_by_name=true) i
    JOIN '{p}/personas_10_iden.parquet' per USING (IDENPER)
    JOIN mult_ccaa mc USING (CCAA)
    LEFT JOIN read_parquet('{p}/5_patrimonio/5_patrimonio_*.parquet', union_by_name=true) p5
      ON p5.anio = i.anio AND p5.IDENPER = i.IDENPER
    LEFT JOIN read_parquet('{p}/6_m714/6_m714_*.parquet', union_by_name=true) m
      ON m.anio = i.anio AND m.IDENPER = i.IDENPER
    WHERE i.CCAA IN {CCAA_SQL}
    """)

    # =========================================================================
    # BLOQUE 1: COBERTURA DE CAUSANTES DE SUCESIONES (2017-2024)
    # =========================================================================
    print("\n=== BLOQUE 1. CAUSANTES DE SUCESIONES POR AÑO DE DEVENGO (15 CCAA, CRUCE t-1) ===")
    rows = con.sql(f"""
    WITH caus_ag AS (
        SELECT
            IDENPER_CAUS,
            anio_devengo,
            COUNT(*) AS n_reg,
            COUNT(DISTINCT IDENPER_SP) AS n_her,
            SUM(CASE WHEN grupo_parentesco LIKE 'Descendientes%< 21%' THEN 1 ELSE 0 END) AS n_g1,
            SUM(CASE WHEN grupo_parentesco LIKE 'Desc.%>= 21%' THEN 1 ELSE 0 END) AS n_g2,
            SUM(CASE WHEN grupo_parentesco LIKE '%segundo y tercer%' THEN 1 ELSE 0 END) AS n_g3,
            SUM(CASE WHEN grupo_parentesco LIKE '%cuarto%' THEN 1 ELSE 0 END) AS n_g4
        FROM '{p}/adicionales/causantes.parquet'
        WHERE modalidad = 'Sucesiones' AND anio_devengo BETWEEN 2017 AND 2024
        GROUP BY 1, 2
    )
    SELECT
        c.anio_devengo,
        COUNT(*) AS n_caus_raw,
        COUNT(pw.IDENPER) AS n_cruce_t1,
        ROUND(SUM(pw.w)) AS caus_pond,
        ROUND(SUM(pw.w * c.n_her)) AS her_pond,
        COUNT(*) FILTER (WHERE pw.es_m714) AS n_m714_t1,
        COUNT(d.IDENPER) AS n_en_def,
        ROUND(AVG(c.n_her) FILTER (WHERE pw.IDENPER IS NOT NULL), 2) AS her_x_caus,
        ROUND(SUM(pw.w * GREATEST(0, pw.w_est)) / NULLIF(SUM(pw.w), 0) / 1e3, 1) AS w_med_k,
        ROUND(SUM(pw.w * GREATEST(0, pw.w_est)) / NULLIF(SUM(pw.w * c.n_her), 0) / 1e3, 1) AS her_med_k
    FROM caus_ag c
    LEFT JOIN panel_w pw ON pw.IDENPER = c.IDENPER_CAUS AND pw.anio = c.anio_devengo - 1
    LEFT JOIN '{p}/adicionales/anno_defuncion.parquet' d ON d.IDENPER = c.IDENPER_CAUS
    GROUP BY 1 ORDER BY 1
    """).fetchall()
    print(f"{'Año':<5} {'CausRaw':>8} {'Cruce_t1':>9} {'CausPond':>10} {'HerPond':>10} {'M714_t1':>8} {'EnDef':>8} {'Her/C':>6} {'W_med(k€)':>10} {'Her_med(k€)':>11}")
    for r in rows:
        print(f"{r[0]:<5} {r[1]:>8,} {r[2]:>9,} {int(r[3] or 0):>10,} {int(r[4] or 0):>10,} {_fn(r[5]):>8} {r[6]:>8,} {r[7] or 0:>6.2f} {r[8] or 0:>10.1f} {r[9] or 0:>11.1f}")

    # =========================================================================
    # BLOQUE 2: DISTRIBUCIÓN REAL POR CCAA (2022-2024 agrupado, anualizado)
    # =========================================================================
    print("\n=== BLOQUE 2. HERENCIAS REALES POR CCAA (DEVENGOS 2022-2024, ANUALIZADO, CRUCE t-1) ===")
    rows2 = con.sql(f"""
    WITH caus_ag AS (
        SELECT
            IDENPER_CAUS,
            anio_devengo,
            COUNT(DISTINCT IDENPER_SP) AS n_her,
            SUM(CASE WHEN grupo_parentesco LIKE 'Descendientes%< 21%' THEN 1 ELSE 0 END) AS n_g1,
            SUM(CASE WHEN grupo_parentesco LIKE 'Desc.%>= 21%' THEN 1 ELSE 0 END) AS n_g2,
            SUM(CASE WHEN grupo_parentesco LIKE '%segundo y tercer%' THEN 1 ELSE 0 END) AS n_g3,
            SUM(CASE WHEN grupo_parentesco LIKE '%cuarto%' THEN 1 ELSE 0 END) AS n_g4,
            SUM(CASE WHEN grupo_parentesco = 'No consta' THEN 1 ELSE 0 END) AS n_nc
        FROM '{p}/adicionales/causantes.parquet'
        WHERE modalidad = 'Sucesiones' AND anio_devengo IN (2022, 2023, 2024)
        GROUP BY 1, 2
    )
    SELECT
        pw.CCAA,
        COUNT(*) AS n_caus_m,
        ROUND(SUM(pw.w) / 3.0) AS caus_anual,
        ROUND(SUM(pw.w * c.n_her) / 3.0) AS her_anual,
        ROUND(SUM(pw.w * c.n_her) / SUM(pw.w), 2) AS her_x_caus,
        ROUND(100.0 * SUM(pw.w * (c.n_g1 + c.n_g2)) / NULLIF(SUM(pw.w * (c.n_g1+c.n_g2+c.n_g3+c.n_g4)), 0), 1) AS pct_g12,
        ROUND(100.0 * SUM(pw.w * c.n_g3) / NULLIF(SUM(pw.w * (c.n_g1+c.n_g2+c.n_g3+c.n_g4)), 0), 1) AS pct_g3,
        ROUND(100.0 * SUM(pw.w * c.n_g4) / NULLIF(SUM(pw.w * (c.n_g1+c.n_g2+c.n_g3+c.n_g4)), 0), 1) AS pct_g4,
        ROUND(SUM(pw.w * GREATEST(0, pw.w_est)) / SUM(pw.w) / 1e3, 1) AS caus_w_k,
        ROUND(SUM(pw.w * GREATEST(0, pw.w_est)) / SUM(pw.w * c.n_her) / 1e3, 1) AS her_base_k,
        COUNT(*) FILTER (WHERE pw.w_est / GREATEST(1, c.n_her) >= 1e6) AS n_her_ge1m,
        ROUND(SUM(pw.w * GREATEST(0, pw.w_est)) / 3.0 / 1e9, 2) AS caudal_anual_bn
    FROM caus_ag c
    JOIN panel_w pw ON pw.IDENPER = c.IDENPER_CAUS AND pw.anio = c.anio_devengo - 1
    GROUP BY 1 ORDER BY caus_w_k DESC
    """).fetchall()
    print(f"{'CCAA':<5} {'N_caus':>7} {'Caus/a':>8} {'Her/a':>9} {'H/C':>5} {'%G12':>6} {'%G3':>6} {'%G4':>5} {'W_caus(k)':>10} {'Base_h(k)':>10} {'N>=1M/h':>8} {'Caudal(B€)':>10}")
    for r in rows2:
        cc = CCAA_MAP.get(r[0], r[0])
        print(f"{cc:<5} {_fn(r[1]):>7} {int(r[2]):>8,} {int(r[3]):>9,} {r[4]:>5.2f} {r[5]:>6.1f} {r[6]:>6.1f} {r[7]:>5.1f} {r[8]:>10.1f} {r[9]:>10.1f} {_fn(r[10]):>8} {r[11]:>10.2f}")

    # =========================================================================
    # BLOQUE 3: «QUIÉN LO PAGA» REAL EN SUCESIONES (HEREDEROS EN ADULTOS 2023)
    # =========================================================================
    print("\n=== BLOQUE 3. HEREDEROS DE SUCESIONES (2021-2023) EN LOS GRUPOS DE RIQUEZA DE ADULTOS 2023 ===")
    rows3 = con.sql(f"""
    WITH her_u AS (
        SELECT
            IDENPER_SP AS IDENPER,
            MIN(anio_devengo) AS primer_anio,
            COUNT(*) AS n_herencias,
            MAX(CASE WHEN grupo_parentesco LIKE 'Descendientes%< 21%' THEN 1
                     WHEN grupo_parentesco LIKE 'Desc.%>= 21%' THEN 2
                     WHEN grupo_parentesco LIKE '%segundo y tercer%' THEN 3
                     WHEN grupo_parentesco LIKE '%cuarto%' THEN 4 ELSE 0 END) AS grp_max
        FROM '{p}/adicionales/herederos.parquet'
        WHERE modalidad = 'Sucesiones' AND anio_devengo IN (2021, 2022, 2023)
        GROUP BY 1
    ),
    ranked AS (
        SELECT
            a.IDENPER,
            a.w,
            a.w_total,
            a.es_m714,
            (SUM(a.w) OVER (ORDER BY a.w_total DESC, a.IDENPER) - 0.5 * a.w)
              / SUM(a.w) OVER () AS p_top
        FROM adultos_2023 a
    ),
    joined AS (
        SELECT
            r.IDENPER,
            r.w,
            r.w_total,
            h.n_herencias,
            h.grp_max,
            CASE
              WHEN r.p_top < 1e-4 THEN '1. Top 0.01%'
              WHEN r.p_top < 1e-3 THEN '2. 0.01-0.1%'
              WHEN r.p_top < 1e-2 THEN '3. 0.1-1%'
              WHEN r.p_top < 0.10 THEN '4. 1-10%'
              WHEN r.p_top < 0.50 THEN '5. 10-50%'
              ELSE '6. 50-100%'
            END AS grupo_w,
            pw20.w_est AS w_2020,
            GREATEST(0.0, r.w_total - COALESCE(pw20.w_est, r.w_total)) AS dw_pos
        FROM her_u h
        JOIN ranked r USING (IDENPER)
        LEFT JOIN panel_w pw20 ON pw20.IDENPER = r.IDENPER AND pw20.anio = 2020
    )
    SELECT
        grupo_w,
        COUNT(*) AS n_her_m,
        ROUND(SUM(w)) AS her_pond,
        ROUND(100.0 * SUM(w) / SUM(SUM(w)) OVER (), 2) AS pct_her,
        ROUND(SUM(w * w_total) / SUM(w) / 1e3, 1) AS w23_med_k,
        ROUND(SUM(w * dw_pos) / SUM(w) / 1e3, 1) AS dw_pos_med_k,
        ROUND(100.0 * SUM(w * dw_pos) / SUM(SUM(w * dw_pos)) OVER (), 2) AS pct_masa_dw
    FROM joined
    GROUP BY 1 ORDER BY 1
    """).fetchall()
    print(f"{'Grupo riqueza 2023':<16} {'N_her_m':>9} {'HerPond':>11} {'%Her':>7} {'W23_med(k)':>11} {'dW+_med(k)':>11} {'%Masa_dW+':>10}")
    for r in rows3:
        print(f"{r[0]:<16} {_fn(r[1]):>9} {int(r[2]):>11,} {r[3]:>7.2f} {r[4]:>11.1f} {r[5]:>11.1f} {r[6]:>10.2f}")

    # También: porcentaje de herederos 2022 que también tienen a su CAUSANTE en panel_w (t-1)!
    cross = con.sql(f"""
    SELECT
        COUNT(*) AS tot_her_22_23,
        COUNT(a.IDENPER) AS her_en_adultos23,
        COUNT(pwc.IDENPER) AS caus_tambien_en_panel
    FROM '{p}/adicionales/herederos.parquet' h
    LEFT JOIN adultos_2023 a ON a.IDENPER = h.IDENPER_SP
    LEFT JOIN panel_w pwc ON pwc.IDENPER = h.IDENPER_CAUS AND pwc.anio = h.anio_devengo - 1
    WHERE h.modalidad = 'Sucesiones' AND h.anio_devengo IN (2022, 2023)
    """).fetchall()[0]
    print(f"\n  Cruce herederos 2022-2023: total={cross[0]:,} | heredero en adultos_2023={cross[1]:,} ({cross[1]/cross[0]*100:.1f}%) | causante tambien en panel_w(t-1)={cross[2]:,} ({cross[2]/cross[0]*100:.1f}%)")

    # =========================================================================
    # BLOQUE 4: POTENCIA PARA ARTÍCULO B («MUDARSE PARA MORIR», 2017-2023)
    # =========================================================================
    print("\n=== BLOQUE 4A. POTENCIA ARTÍCULO B: MAYORES (>=65 Y >=75), FALLECIDOS Y MUDANZAS (2017-2023) ===")
    rows4 = con.sql(f"""
    WITH pares AS (
        SELECT
            t.anio,
            t.IDENPER,
            t.edad,
            t0.CCAA AS ccaa_orig,
            t.CCAA AS ccaa_dest,
            (t.CCAA <> t0.CCAA) AS se_muda,
            t0.w_est AS w_prev,
            t0.es_m714 AS m714_prev,
            (d.anio_defuncion IS NOT NULL AND d.anio_defuncion BETWEEN t.anio AND 2024) AS fallece_post,
            CASE
              WHEN t0.w_est < 5e5 THEN '1. < 0.5M'
              WHEN t0.w_est < 1e6 THEN '2. 0.5-1M'
              WHEN t0.w_est < 2e6 THEN '3. 1-2M'
              WHEN t0.w_est < 3.7e6 THEN '4. 2-3.7M'
              ELSE '5. >= 3.7M'
            END AS franja_w
        FROM panel_w t
        JOIN panel_w t0 ON t0.IDENPER = t.IDENPER AND t0.anio = t.anio - 1
        LEFT JOIN '{p}/adicionales/anno_defuncion.parquet' d ON d.IDENPER = t.IDENPER
        WHERE t.anio BETWEEN 2017 AND 2023 AND t.edad >= 65
    )
    SELECT
        franja_w,
        COUNT(*) AS n_pers_anio_65,
        COUNT(*) FILTER (WHERE se_muda) AS mudanzas_65,
        ROUND(100.0 * COUNT(*) FILTER (WHERE se_muda) / COUNT(*), 3) AS tasa_65_pct,
        COUNT(*) FILTER (WHERE edad >= 75) AS n_pers_anio_75,
        COUNT(*) FILTER (WHERE edad >= 75 AND se_muda) AS mudanzas_75,
        ROUND(100.0 * COUNT(*) FILTER (WHERE edad >= 75 AND se_muda) / NULLIF(COUNT(*) FILTER (WHERE edad >= 75), 0), 3) AS tasa_75_pct,
        COUNT(DISTINCT IDENPER) FILTER (WHERE fallece_post) AS fallecidos_65,
        COUNT(DISTINCT IDENPER) FILTER (WHERE fallece_post AND se_muda) AS fallec_mudados
    FROM pares
    GROUP BY 1 ORDER BY 1
    """).fetchall()
    print(f"{'Franja riqueza':<12} {'PersA_65+':>10} {'Mud_65+':>8} {'Tasa65%':>8} {'PersA_75+':>10} {'Mud_75+':>8} {'Tasa75%':>8} {'Fall_65+':>9} {'FallMud':>8}")
    for r in rows4:
        print(f"{r[0]:<12} {r[1]:>10,} {_fn(r[2]):>8} {r[3]:>8.3f} {r[4]:>10,} {_fn(r[5]):>8} {r[6] or 0:>8.3f} {_fn(r[7]):>9} {_fn(r[8]):>8}")

    print("\n=== BLOQUE 4B. FLUJOS DE MAYORES >=65 CON W>=1M€ HACIA CCAA REFORMADORAS DEL ISD (2017-2023) ===")
    rows4b = con.sql(f"""
    WITH pares AS (
        SELECT
            t.anio,
            t0.CCAA AS orig,
            t.CCAA AS dest
        FROM panel_w t
        JOIN panel_w t0 ON t0.IDENPER = t.IDENPER AND t0.anio = t.anio - 1
        WHERE t.anio BETWEEN 2017 AND 2023
          AND t.edad >= 65
          AND t0.w_est >= 1e6
          AND t.CCAA <> t0.CCAA
    )
    SELECT
        dest,
        COUNT(*) FILTER (WHERE anio BETWEEN 2017 AND 2018) AS ent_17_18,
        COUNT(*) FILTER (WHERE anio BETWEEN 2019 AND 2021) AS ent_19_21,
        COUNT(*) FILTER (WHERE anio BETWEEN 2022 AND 2023) AS ent_22_23,
        COUNT(*) AS tot_ent
    FROM pares
    GROUP BY 1 ORDER BY tot_ent DESC
    """).fetchall()
    print(f"{'Destino':<8} {'2017-18':>9} {'2019-21':>9} {'2022-23':>9} {'Total':>9}")
    for r in rows4b:
        cc = CCAA_MAP.get(r[0], r[0])
        print(f"{cc:<8} {_fn(r[1]):>9} {_fn(r[2]):>9} {_fn(r[3]):>9} {_fn(r[4]):>9}")


if __name__ == "__main__":
    main()
