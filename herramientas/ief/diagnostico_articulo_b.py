"""Fase 1 del Artículo B: diagnóstico maestro del panel administrativo (2016-2024),
cobertura del grafo familiar Relaciones (sin etiquetas ISD endógenas), regla de los 5 años,
arbitraje por residencia del donatario, retrasos de registro y enlace donante-donatario.

Uso:
  python herramientas/ief/diagnostico_articulo_b.py

Lee exclusivamente los Parquet locales en C:/data/ief_microdatos/parquet/ y escribe el
resumen agregado en datos/articulo_b_descriptivos.csv aplicando estrictamente el protocolo
de divulgación del IEF (N >= 20 sin ponderar, sin enteros < 50).
"""
from __future__ import annotations

import csv
import os
import sys
from pathlib import Path

import duckdb

RAIZ = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(RAIZ))

from herramientas.ief.divulgacion import N_MIN_PUBLICAR as MIN_N, N_NOTA, etiqueta_n  # noqa: E402
from herramientas.ief.fase13_quien_paga_ief import (  # noqa: E402
    CCAA_MAP,
    CCAA_SQL,
    PARQUET_DIR,
    DATOS_DIR,
    crear_vistas,
)

# Etiquetas de Relaciones derivadas estrictamente del IRPF / convivencia (excluye las construidas
# a posteriori desde ISD: 'Desc. y adopt. >= 21...', 'Asc.,Conyg.,Desc.', 'Colaterales...', 'Descendientes y adoptados < 21')
REL_HIJO_EXOG = "('Descendiente')"
REL_CONY_EXOG = "('Conyuge')"

# CCAA de alto ISD en 2017-2022 y de bajo ISD para diagnostico preliminar de arbitraje
CCAA_ALTO_ISD = "('09','03','02','10','04')"          # CAT, AST, ARA, VAL, BAL
CCAA_BAJO_ISD_DON = "('13','06','01','14','07')"      # MAD, CNT, AND, MUR, CYL


def _ok(n: int, ctx: str, minimo: int = MIN_N) -> str:
    assert n >= minimo, f"Protocolo IEF violado ({ctx}): N={n} < {minimo}"
    return str(etiqueta_n(n))


def main():
    p = PARQUET_DIR.as_posix()
    con = duckdb.connect()

    print("=== 0. Cargando multiplicadores inmobiliarios por CCAA (Fase 1.3) ===", flush=True)
    crear_vistas(con)

    print("=== 1. Materializando panel maestro persona-anio (2016-2023, 15 CCAA) ===", flush=True)
    # Patrimonio neto estimado por persona-anio usando m_lt2m de cada CCAA + M714 cuando declara
    uniones = []
    for a in range(2016, 2024):
        cols_p5 = {r[0] for r in con.sql(f"DESCRIBE SELECT * FROM '{p}/5_patrimonio/5_patrimonio_{a}.parquet'").fetchall()}
        ex36 = "+COALESCE(p5.IR112136,0.0)" if "IR112136" in cols_p5 else ""
        w_p5 = (
            "mc.m_lt2m * (COALESCE(p5.IR112111a,0.0)+COALESCE(p5.IR112112a,0.0)+COALESCE(p5.IR112113a,0.0))"
            " + COALESCE(p5.IR11212,0.0)+COALESCE(p5.IR112131,0.0)+COALESCE(p5.IR112132,0.0)"
            f" + COALESCE(p5.IR112133,0.0)+COALESCE(p5.IR112134,0.0)+COALESCE(p5.IR112135,0.0){ex36}"
            " + COALESCE(p5.IR11214,0.0) - COALESCE(p5.IR1122,0.0)"
        )
        uniones.append(f"""
        SELECT
            {a}::SMALLINT AS anio,
            i.IDENPER,
            i.CCAA,
            i.FACTORCAL AS w,
            (i.IDENPERS_CONY IS NOT NULL)::INT AS tiene_cony_iden,
            ({a} - per.ANNAC)::SMALLINT AS edad,
            (m.IDENPER IS NOT NULL)::INT AS es_m714,
            COALESCE(m.PAR25, 0.0) AS bi_m714,
            CASE WHEN m.IDENPER IS NOT NULL THEN
                GREATEST(
                    COALESCE(m.PAR25,0.0)+COALESCE(m.PAR4,0.0)+COALESCE(m.PAR12,0.0)
                      +COALESCE(m.PAR13,0.0)+COALESCE(m.PAR60,0.0),
                    {w_p5}
                )
            ELSE {w_p5} END AS w_est
        FROM '{p}/1_iden/1_iden_{a}.parquet' i
        JOIN '{p}/personas_10_iden.parquet' per USING (IDENPER)
        JOIN mult_ccaa mc USING (CCAA)
        LEFT JOIN '{p}/5_patrimonio/5_patrimonio_{a}.parquet' p5 USING (IDENPER)
        LEFT JOIN '{p}/6_m714/6_m714_{a}.parquet' m USING (IDENPER)
        WHERE i.CCAA IN {CCAA_SQL}
        """)
    con.sql("CREATE OR REPLACE TEMP TABLE panel_b AS " + " UNION ALL ".join(uniones))

    # Cohorte fija pre-reforma: presentes en 2016 y 2017 en las 15 CCAA
    con.sql("""
    CREATE OR REPLACE TEMP TABLE cohorte_1617 AS
    SELECT a.IDENPER
    FROM (SELECT DISTINCT IDENPER FROM panel_b WHERE anio = 2016) a
    JOIN (SELECT DISTINCT IDENPER FROM panel_b WHERE anio = 2017) b USING (IDENPER)
    """)

    # Grafo padre -> hijo estrictamente exogeno (solo etiqueta 'Descendiente' de IRPF/hogar, union 2016_2019 y 2023)
    con.sql(f"""
    CREATE OR REPLACE TEMP TABLE rel_hijos AS
    SELECT DISTINCT IDEN_M AS IDEN_PADRE, IDEN_R AS IDEN_HIJO
    FROM (
        SELECT IDEN_M, IDEN_R FROM '{p}/relaciones/relaciones_2016_2019.parquet' WHERE Relacion IN {REL_HIJO_EXOG}
        UNION ALL
        SELECT IDEN_M, IDEN_R FROM '{p}/relaciones/relaciones_2023.parquet' WHERE Relacion IN {REL_HIJO_EXOG}
    )
    """)
    con.sql(f"""
    CREATE OR REPLACE TEMP TABLE rel_hijos_pre AS
    SELECT DISTINCT IDEN_M AS IDEN_PADRE, IDEN_R AS IDEN_HIJO
    FROM '{p}/relaciones/relaciones_2016_2019.parquet'
    WHERE Relacion IN {REL_HIJO_EXOG}
    """)
    con.sql("""
    CREATE OR REPLACE TEMP TABLE padres_resumen AS
    SELECT IDEN_PADRE AS IDENPER, COUNT(*) AS n_hijos FROM rel_hijos GROUP BY 1
    """)
    con.sql("""
    CREATE OR REPLACE TEMP TABLE padres_pre AS
    SELECT IDEN_PADRE AS IDENPER, COUNT(*) AS n_hijos_pre FROM rel_hijos_pre GROUP BY 1
    """)

    # Donaciones y defunciones por persona-anio
    con.sql(f"""
    CREATE OR REPLACE TEMP TABLE don_pa AS
    SELECT IDENPER_CAUS AS IDENPER, anio_devengo AS anio,
           1::INT AS dona,
           MAX(CASE WHEN grupo_parentesco LIKE 'Descendientes%< 21%' OR grupo_parentesco LIKE 'Desc.%>= 21%' THEN 1 ELSE 0 END) AS dona_g12,
           MAX(CASE WHEN grupo_parentesco LIKE '%segundo y tercer%' OR grupo_parentesco LIKE '%cuarto%' THEN 1 ELSE 0 END) AS dona_g34
    FROM '{p}/adicionales/causantes.parquet'
    WHERE modalidad = 'Donaciones' AND anio_devengo BETWEEN 2017 AND 2024
    GROUP BY 1, 2
    """)

    # Transiciones t-1 -> t (t = 2017..2023)
    con.sql(f"""
    CREATE OR REPLACE TEMP TABLE trans_b AS
    SELECT
        a.anio AS t,
        a.IDENPER,
        (c16.IDENPER IS NOT NULL)::INT AS en_coh_1617,
        b.CCAA AS orig,
        a.CCAA AS dest,
        (a.CCAA <> b.CCAA)::INT AS mov,
        b.w AS w_cal,
        b.edad AS edad_prev,
        b.w_est AS w_prev,
        a.w_est AS w_act,
        b.es_m714 AS m714_prev,
        b.tiene_cony_iden AS tiene_cony,
        COALESCE(pr.n_hijos, 0) AS n_hijos,
        COALESCE(pp.n_hijos_pre, 0) AS n_hijos_pre,
        COALESCE(d.dona, 0) AS dona,
        COALESCE(d.dona_g12, 0) AS dona_g12,
        COALESCE(d.dona_g34, 0) AS dona_g34,
        (df.anio_defuncion = a.anio)::INT AS fallece_t,
        CASE
            WHEN b.edad BETWEEN 45 AND 59 THEN '45-59'
            WHEN b.edad BETWEEN 60 AND 64 THEN '60-64'
            WHEN b.edad BETWEEN 65 AND 74 THEN '65-74'
            WHEN b.edad >= 75 THEN '75+'
            ELSE '<45'
        END AS g_edad,
        CASE
            WHEN b.w_est >= 1e6 THEN '>=1M'
            WHEN b.w_est >= 5e5 THEN '500k-1M'
            WHEN b.w_est >= 2e5 THEN '200k-500k'
            ELSE '<200k'
        END AS g_w
    FROM panel_b a
    JOIN panel_b b ON a.IDENPER = b.IDENPER AND a.anio = b.anio + 1
    LEFT JOIN cohorte_1617 c16 ON c16.IDENPER = a.IDENPER
    LEFT JOIN padres_resumen pr ON pr.IDENPER = a.IDENPER
    LEFT JOIN padres_pre pp ON pp.IDENPER = a.IDENPER
    LEFT JOIN don_pa d ON d.IDENPER = a.IDENPER AND d.anio = a.anio
    LEFT JOIN '{p}/adicionales/anno_defuncion.parquet' df ON df.IDENPER = a.IDENPER
    """)

    out_rows = []

    print("\n=== 2. Bloque 1: Descriptivos por edad x riqueza (2017-2023, panel completo y cohorte 16-17) ===", flush=True)
    for tag, cond in (("panel_completo", "1=1"), ("cohorte_1617", "en_coh_1617 = 1")):
        q = f"""
        SELECT g_w, g_edad,
               COUNT(*) AS n_obs,
               COUNT(DISTINCT IDENPER) AS n_ind,
               (POWER(SUM(w_cal), 2) / NULLIF(SUM(POWER(w_cal, 2)), 0)) AS n_kish,
               MEDIAN(w_prev) AS w_med,
               AVG(w_prev) AS w_avg,
               100.0 * AVG(m714_prev) AS pct_m714,
               100.0 * AVG(CASE WHEN n_hijos > 0 THEN 1.0 ELSE 0.0 END) AS pct_hijos,
               100.0 * AVG(mov) AS tasa_mov,
               SUM(mov) AS n_mov,
               100.0 * AVG(dona_g12) AS tasa_g12,
               100.0 * AVG(dona_g34) AS tasa_g34
        FROM trans_b
        WHERE g_edad <> '<45' AND {cond}
        GROUP BY 1, 2 ORDER BY 1, 2
        """
        for r in con.sql(q).fetchall():
            gw, ge, nobs, nind, nkish, wmed, wavg, pm714, phij, tmov, nmov, tg12, tg34 = r
            et = _ok(nind, f"b1_{tag}_{gw}_{ge}", minimo=N_NOTA)
            et_m = str(etiqueta_n(nmov)) if nmov >= MIN_N else "<20"
            tmov_pub = round(tmov, 4) if nmov >= MIN_N else ""
            out_rows.append([
                f"balance_{tag}", f"{gw}|{ge}", "n_obs", nobs, et
            ])
            out_rows.append([f"balance_{tag}", f"{gw}|{ge}", "n_kish", round(nkish, 1), et])
            out_rows.append([f"balance_{tag}", f"{gw}|{ge}", "w_mediana_eur", round(wmed, 1), et])
            out_rows.append([f"balance_{tag}", f"{gw}|{ge}", "pct_m714", round(pm714, 2), et])
            out_rows.append([f"balance_{tag}", f"{gw}|{ge}", "pct_tiene_hijos_rel", round(phij, 2), et])
            out_rows.append([f"balance_{tag}", f"{gw}|{ge}", "tasa_mov_pct", tmov_pub, et_m])
            out_rows.append([f"balance_{tag}", f"{gw}|{ge}", "tasa_don_g12_pct", round(tg12, 3), et])
            out_rows.append([f"balance_{tag}", f"{gw}|{ge}", "tasa_don_g34_pct", round(tg34, 3), et])
            if tag == "panel_completo" and gw in ("500k-1M", ">=1M"):
                print(f"  [{tag}] {gw:8s} {ge:5s}: ind={nind:6,d} (Kish={nkish:7,.0f}) m714={pm714:5.1f}% hijos={phij:4.1f}% mov={tmov:.3f}% (n={et_m}) g12={tg12:.2f}% g34={tg34:.3f}%", flush=True)

    print("\n=== 3. Bloque 2: Grafo Relaciones, padres vs sin hijos y arbitraje por residencia del hijo ===", flush=True)
    # Para cada padre rico (>=500k, edad>=60) en CCAA de alto ISD en t-1, ver si tiene un hijo en CCAA de bajo ISD en t-1
    con.sql(f"""
    CREATE OR REPLACE TEMP TABLE hijos_ccaa_t AS
    SELECT r.IDEN_PADRE, pb.anio,
           COUNT(DISTINCT r.IDEN_HIJO) AS n_hijos_obs,
           MAX(CASE WHEN pb.CCAA <> pp.CCAA THEN 1 ELSE 0 END) AS tiene_hijo_otra_ccaa,
           MAX(CASE WHEN pb.CCAA IN {CCAA_BAJO_ISD_DON} AND pb.CCAA <> pp.CCAA THEN 1 ELSE 0 END) AS tiene_hijo_bajo_isd
    FROM rel_hijos r
    JOIN panel_b pb ON pb.IDENPER = r.IDEN_HIJO
    JOIN panel_b pp ON pp.IDENPER = r.IDEN_PADRE AND pp.anio = pb.anio
    GROUP BY 1, 2
    """)

    q_arb = f"""
    SELECT
        CASE
            WHEN t.n_hijos = 0 THEN 'sin_hijos_en_rel'
            WHEN COALESCE(h.tiene_hijo_bajo_isd, 0) = 1 THEN 'hijo_en_ccaa_bajo_isd'
            WHEN COALESCE(h.tiene_hijo_otra_ccaa, 0) = 1 THEN 'hijo_en_otra_ccaa_alta'
            ELSE 'hijos_misma_ccaa'
        END AS tipo_fam,
        COUNT(*) AS n_obs,
        COUNT(DISTINCT t.IDENPER) AS n_ind,
        SUM(t.dona_g12) AS n_don12,
        100.0 * AVG(t.dona_g12) AS tasa_don12,
        SUM(t.mov) AS n_mov,
        100.0 * AVG(t.mov) AS tasa_mov
    FROM trans_b t
    LEFT JOIN hijos_ccaa_t h ON h.IDEN_PADRE = t.IDENPER AND h.anio = t.t - 1
    WHERE t.w_prev >= 5e5 AND t.edad_prev >= 60 AND t.orig IN {CCAA_ALTO_ISD}
    GROUP BY 1 ORDER BY 1
    """
    for r in con.sql(q_arb).fetchall():
        tf, nobs, nind, nd12, td12, nmov, tmov = r
        et = _ok(nind, f"arb_{tf}", minimo=MIN_N)
        et_m = str(etiqueta_n(nmov)) if nmov >= MIN_N else "<20"
        print(f"  Alto ISD (60+, >=500k) | {tf:24s}: obs={nobs:6,d} ind={nind:5,d} don_g12={td12:.2f}% (n={nd12}) mov={tmov:.3f}% (n={et_m})", flush=True)
        out_rows.append(["arbitraje_alto_isd", tf, "n_obs", nobs, et])
        out_rows.append(["arbitraje_alto_isd", tf, "tasa_don_g12_pct", round(td12, 3), _ok(nd12, f"arb_d_{tf}")])
        if nmov >= MIN_N:
            out_rows.append(["arbitraje_alto_isd", tf, "tasa_mov_pct", round(tmov, 4), et_m])

    print("\n=== 4. Bloque 3: Regla de los 5 anos (persistencia, proximidad familiar y fallecidos) ===", flush=True)
    # Entre mayores ricos (65+, >=500k) que se mudan en 2017-2023, que % ya tenia un hijo en la CCAA destino en t-1?
    q_prox = """
    WITH mv AS (
        SELECT t, IDENPER, orig, dest, edad_prev, n_hijos
        FROM trans_b WHERE mov = 1 AND w_prev >= 5e5 AND edad_prev >= 45
    ),
    mv_h AS (
        SELECT m.*,
               MAX(CASE WHEN pb.CCAA = m.dest THEN 1 ELSE 0 END) AS hijo_ya_en_dest,
               MAX(CASE WHEN pb.CCAA = m.orig THEN 1 ELSE 0 END) AS hijo_en_orig
        FROM mv m
        LEFT JOIN rel_hijos r ON r.IDEN_PADRE = m.IDENPER
        LEFT JOIN panel_b pb ON pb.IDENPER = r.IDEN_HIJO AND pb.anio = m.t - 1
        GROUP BY 1, 2, 3, 4, 5, 6
    )
    SELECT CASE WHEN edad_prev >= 65 THEN '65+' ELSE '45-64' END AS ge,
           COUNT(*) AS n_mov,
           SUM(CASE WHEN n_hijos > 0 THEN 1 ELSE 0 END) AS n_con_hijos,
           100.0 * AVG(CASE WHEN n_hijos > 0 THEN hijo_ya_en_dest END) AS pct_destino_con_hijo
    FROM mv_h GROUP BY 1 ORDER BY 1
    """
    for r in con.sql(q_prox).fetchall():
        ge, nmov, nch, p_dh = r
        et = _ok(nch, f"prox_{ge}", minimo=N_NOTA)
        print(f"  Movers >=500k ({ge:5s}): n_mov={nmov:5d}, con_hijos={nch:4d}, hijo_ya_en_dest={p_dh:.1f}%", flush=True)
        out_rows.append(["proximidad_familiar_movers", ge, "n_mov_con_hijos", nch, et])
        out_rows.append(["proximidad_familiar_movers", ge, "pct_hijo_ya_en_destino", round(p_dh, 2), et])

    # Persistencia t+1, t+2, t+3 de movers >=500k (2017-2020)
    q_pers = """
    WITH mv AS (
        SELECT t AS t0, IDENPER, orig, dest, edad_prev
        FROM trans_b WHERE mov = 1 AND w_prev >= 5e5 AND edad_prev >= 45 AND t BETWEEN 2017 AND 2020
    )
    SELECT CASE WHEN edad_prev >= 65 THEN '65+' ELSE '45-64' END AS ge,
           COUNT(*) AS n_mov,
           COUNT(p1.IDENPER) AS n1, 100.0 * AVG(CASE WHEN p1.CCAA = mv.dest THEN 1.0 ELSE 0.0 END) AS stay1,
           COUNT(p2.IDENPER) AS n2, 100.0 * AVG(CASE WHEN p2.CCAA = mv.dest THEN 1.0 ELSE 0.0 END) AS stay2,
           COUNT(p3.IDENPER) AS n3, 100.0 * AVG(CASE WHEN p3.CCAA = mv.dest THEN 1.0 ELSE 0.0 END) AS stay3
    FROM mv
    LEFT JOIN panel_b p1 ON p1.IDENPER = mv.IDENPER AND p1.anio = mv.t0 + 1
    LEFT JOIN panel_b p2 ON p2.IDENPER = mv.IDENPER AND p2.anio = mv.t0 + 2
    LEFT JOIN panel_b p3 ON p3.IDENPER = mv.IDENPER AND p3.anio = mv.t0 + 3
    GROUP BY 1 ORDER BY 1
    """
    for r in con.sql(q_pers).fetchall():
        ge, nmov, n1, s1, n2, s2, n3, s3 = r
        et = _ok(n3, f"pers_{ge}", minimo=N_NOTA)
        print(f"  Persistencia >=500k 2017-20 ({ge:5s}): n={nmov:4d} | t+1={s1:.1f}% (n={n1}) | t+2={s2:.1f}% (n={n2}) | t+3={s3:.1f}% (n={n3})", flush=True)
        out_rows.append(["persistencia_movers", ge, "pct_sigue_t1", round(s1, 2), _ok(n1, f"p1_{ge}")])
        out_rows.append(["persistencia_movers", ge, "pct_sigue_t2", round(s2, 2), _ok(n2, f"p2_{ge}")])
        out_rows.append(["persistencia_movers", ge, "pct_sigue_t3", round(s3, 2), et])

    print("\n=== 5. Bloque 4: Enlace Donante -> Donatario en 5_Patrimonio/M714 (Margen intensivo Pilar 3) ===", flush=True)
    q_link = f"""
    WITH pares_don AS (
        SELECT DISTINCT IDENPER_CAUS, IDENPER_SP, anio_devengo AS t
        FROM '{p}/adicionales/causantes.parquet'
        WHERE modalidad = 'Donaciones' AND anio_devengo BETWEEN 2017 AND 2023
          AND (grupo_parentesco LIKE 'Descendientes%< 21%' OR grupo_parentesco LIKE 'Desc.%>= 21%')
    ),
    unidos AS (
        SELECT d.t, d.IDENPER_CAUS, d.IDENPER_SP,
               p0.w_est AS wd0, p1.w_est AS wd1, (p1.w_est - p0.w_est) AS dwd,
               r0.w_est AS wr0, r1.w_est AS wr1, (r1.w_est - r0.w_est) AS dwr,
               (r0.IDENPER IS NOT NULL AND r1.IDENPER IS NOT NULL)::INT AS rec_en_panel
        FROM pares_don d
        JOIN panel_b p0 ON p0.IDENPER = d.IDENPER_CAUS AND p0.anio = d.t - 1
        JOIN panel_b p1 ON p1.IDENPER = d.IDENPER_CAUS AND p1.anio = d.t
        LEFT JOIN panel_b r0 ON r0.IDENPER = d.IDENPER_SP AND r0.anio = d.t - 1
        LEFT JOIN panel_b r1 ON r1.IDENPER = d.IDENPER_SP AND r1.anio = d.t
        WHERE p0.w_est >= 5e5 AND p0.edad >= 60
    )
    SELECT
        COUNT(*) AS n_pares,
        SUM(rec_en_panel) AS n_con_rec,
        100.0 * AVG(rec_en_panel) AS pct_rec_en_panel,
        MEDIAN(dwd) AS med_dw_donante,
        MEDIAN(CASE WHEN rec_en_panel = 1 THEN dwr END) AS med_dw_receptor,
        MEDIAN(CASE WHEN rec_en_panel = 1 THEN dwd END) AS med_dw_don_par
    FROM unidos
    """
    r = con.sql(q_link).fetchall()[0]
    et_l = _ok(r[1], "link_donante_receptor", minimo=N_NOTA)
    print(f"  Pares Donacion G12 (donante 60+, >=500k): N={r[0]:,d}, receptor en panel t-1 y t={r[1]:,d} ({r[2]:.1f}%)", flush=True)
    print(f"  Mediana dW donante={r[3]/1e3:,.1f}k EUR (en pares enlazados: {r[5]/1e3:,.1f}k EUR) | Mediana dW receptor=+{r[4]/1e3:,.1f}k EUR", flush=True)
    out_rows.append(["enlace_donante_receptor", "G12_60plus_500k", "n_pares_donante_en_panel", r[0], _ok(r[0], "link_tot")])
    out_rows.append(["enlace_donante_receptor", "G12_60plus_500k", "pct_receptor_en_panel", round(r[2], 2), et_l])
    out_rows.append(["enlace_donante_receptor", "G12_60plus_500k", "mediana_dw_donante_eur", round(r[3], 1), _ok(r[0], "link_dwd")])
    out_rows.append(["enlace_donante_receptor", "G12_60plus_500k", "mediana_dw_receptor_eur", round(r[4], 1), et_l])

    print("\n=== 6. Bloque 5: Verificacion de retraso de registro en Causantes Donaciones 2023-2024 vs 2021-2022 ===", flush=True)
    q_lag = f"""
    WITH d AS (
        SELECT DISTINCT IDENPER_CAUS, anio_devengo AS t
        FROM '{p}/adicionales/causantes.parquet'
        WHERE modalidad = 'Donaciones' AND anio_devengo BETWEEN 2021 AND 2024
    ),
    dcc AS (
        SELECT d.t, COALESCE(i0.CCAA, i1.CCAA) AS CCAA
        FROM d
        LEFT JOIN panel_b i0 ON i0.IDENPER = d.IDENPER_CAUS AND i0.anio = d.t
        LEFT JOIN panel_b i1 ON i1.IDENPER = d.IDENPER_CAUS AND i1.anio = LEAST(2023, d.t - 1)
        WHERE COALESCE(i0.CCAA, i1.CCAA) IS NOT NULL
    )
    SELECT CCAA,
           SUM(CASE WHEN t IN (2021,2022) THEN 1 ELSE 0 END) / 2.0 AS med_2122,
           SUM(CASE WHEN t = 2023 THEN 1 ELSE 0 END) AS n23,
           SUM(CASE WHEN t = 2024 THEN 1 ELSE 0 END) AS n24
    FROM dcc GROUP BY 1 ORDER BY 1
    """
    for cc_cod, m2122, n23, n24 in con.sql(q_lag).fetchall():
        cc = CCAA_MAP[cc_cod]
        r23 = n23 / m2122 if m2122 else 0
        r24 = n24 / m2122 if m2122 else 0
        flag = "  <-- ALERTA SUBREGISTRO" if r24 < 0.7 or r23 < 0.7 else ""
        print(f"  {cc}: med21-22={m2122:6.1f} | 2023={n23:5d} ({r23:.2f}x) | 2024={n24:5d} ({r24:.2f}x){flag}", flush=True)
        out_rows.append(["calidad_registro_don", cc, "ratio_2023_vs_2122", round(r23, 3), _ok(n23, f"lag23_{cc}")])
        out_rows.append(["calidad_registro_don", cc, "ratio_2024_vs_2122", round(r24, 3), _ok(n24, f"lag24_{cc}")])

    dest = DATOS_DIR / "articulo_b_descriptivos.csv"
    with dest.open("w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh, lineterminator="\n")
        w.writerow(["bloque", "grupo", "medida", "valor", "etiqueta_n"])
        w.writerows(out_rows)
    print(f"\nOK {dest.relative_to(RAIZ)}: {len(out_rows)} filas escritas.", flush=True)
    sys.stdout.flush()
    os._exit(0)


if __name__ == "__main__":
    main()
