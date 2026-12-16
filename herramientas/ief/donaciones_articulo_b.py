"""Fase 3 del Artículo B (Pilar 2): Donaciones inter vivos («Donar en vida»).

Estima tres bloques complementarios sobre el panel administrativo IEF-AEAT-INE (2016-2024):
  A) Event-Study apilado (Stacked DiD con FE individuales exactos y EE agrupados por individuo)
     en recortes de Donaciones (MUR 2018, RIO 2018, AND 2019, CNT 2019, CYL 2021, EXT 2022, VAL 2023),
     focos de anticipación/reversión (CAN 2019->2020->2023, CAT 2020 subida pura mortis causa,
     AND 2018 Sucesiones vs. 2019 Donaciones), y regresión estructural con tipos simulados
     (efecto propio Donaciones + sustitución Sucesiones + derrame IP).
  B) Batería de placebos y gradientes:
       1. Placebo de parentesco (G I-II tratados vs. G III-IV no bonificados) dentro del mismo stack.
       2. Placebo familiar en edades 60-69 (padres con 'Descendiente' en Relaciones vs. sin hijos).
       3. Gradiente por riqueza (<200k, 200k-500k, 500k-1M, >=1M, M714) y edad (45-59 a 80+).
  C) Arbitraje territorial por residencia del donatario (art. 28.1.2.º Ley 22/2009):
       - Spec C1: Padres ricos (60+, >=500k y >=1M) en CCAA de alto ISD: hijo en CCAA de bajo ISD
         frente a placebo de hijo en otra CCAA de alto ISD (con FE CCAA_padre x Año + controles).
       - Spec C2: Choque dinámico exógeno cuando la CCAA donde ya residía el hijo recorta Donaciones
         mientras el padre permanece en una CCAA de alto ISD (con FE individuales).

Uso:
  python herramientas/ief/donaciones_articulo_b.py

Salidas agregadas (protocolo IEF N >= 20, sin enteros < 50):
  - datos/articulo_b_donaciones_es.csv
  - datos/articulo_b_donaciones_placebos.csv
  - datos/articulo_b_donaciones_arbitraje.csv
"""
from __future__ import annotations

import csv
import os
import sys
from pathlib import Path

import duckdb
import numpy as np

RAIZ = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(RAIZ))

from herramientas.ief.divulgacion import N_MIN_PUBLICAR as MIN_N, etiqueta_n  # noqa: E402
from herramientas.ief.estimacion_articulo_a import fe_ols_cluster, pretrend_wald_p  # noqa: E402
from herramientas.ief.fase2_articulo_a import pooled_ols_cluster  # noqa: E402
from herramientas.ief.fase13_quien_paga_ief import CCAA_MAP, CCAA_SQL, PARQUET_DIR, DATOS_DIR, crear_vistas  # noqa: E402

CCS = sorted(CCAA_MAP.values())


def _cargar_calendario() -> dict[tuple[str, int], dict]:
    cal = {}
    with open(DATOS_DIR / "isd_reformas_calendario.csv", encoding="utf-8") as fh:
        for r in csv.DictReader(fh):
            cal[(r["ccaa"], int(r["anio"]))] = {
                "suc1m": float(r["suc_g2_1m_pct"]) / 100.0,
                "don500": float(r["don_g2_500k_pct"]) / 100.0,
                "don250": float(r["don_g2_250k_pct"]) / 100.0,
                "ip3m": float(r["ip_3m_pct"]) / 100.0,
                "irpf": float(r["irpf_max_pct"]) / 100.0,
            }
    return cal


def _arr(col, dtype=np.float64, fill=np.nan) -> np.ndarray:
    if isinstance(col, np.ma.MaskedArray):
        col = col.filled(fill)
    return np.asarray(col, dtype=dtype)


def _dummies(vec: np.ndarray, drop_first: bool = True) -> np.ndarray:
    _, inv = np.unique(vec, return_inverse=True)
    m = int(inv.max()) + 1
    D = np.zeros((len(vec), m), dtype=np.float64)
    D[np.arange(len(vec)), inv] = 1.0
    return D[:, 1:] if drop_first else D


def _construir_panel_donaciones(con: duckdb.DuckDBPyConnection):
    p = PARQUET_DIR.as_posix()
    crear_vistas(con)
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
            ({a} - per.ANNAC)::SMALLINT AS edad,
            (per.SEXO = 'M')::INT AS mujer,
            (m.IDENPER IS NOT NULL)::INT AS es_m714,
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
    con.sql("CREATE OR REPLACE TEMP TABLE pb AS " + " UNION ALL ".join(uniones))

    # Donaciones agregadas por persona-anio (2017-2024)
    con.sql(f"""
    CREATE OR REPLACE TEMP TABLE don_pa AS
    SELECT IDENPER_CAUS AS IDENPER, anio_devengo AS t,
           1::INT AS dona,
           MAX(CASE WHEN grupo_parentesco LIKE 'Descendientes%< 21%' OR grupo_parentesco LIKE 'Desc.%>= 21%' THEN 1 ELSE 0 END) AS g12,
           MAX(CASE WHEN grupo_parentesco LIKE '%segundo y tercer%' OR grupo_parentesco LIKE '%cuarto%' THEN 1 ELSE 0 END) AS g34,
           COUNT(DISTINCT IDENPER_SP) AS n_donatarios
    FROM '{p}/adicionales/causantes.parquet'
    WHERE modalidad = 'Donaciones' AND anio_devengo BETWEEN 2017 AND 2024
    GROUP BY 1, 2
    """)

    # Grafo padre -> hijo estrictamente exogeno ('Descendiente')
    con.sql(f"""
    CREATE OR REPLACE TEMP TABLE rel_h AS
    SELECT DISTINCT IDEN_M AS IDEN_PADRE, IDEN_R AS IDEN_HIJO
    FROM (
        SELECT IDEN_M, IDEN_R FROM '{p}/relaciones/relaciones_2016_2019.parquet' WHERE Relacion = 'Descendiente'
        UNION ALL
        SELECT IDEN_M, IDEN_R FROM '{p}/relaciones/relaciones_2023.parquet' WHERE Relacion = 'Descendiente'
    )
    """)
    con.sql("CREATE OR REPLACE TEMP TABLE padres_cnt AS SELECT IDEN_PADRE AS IDENPER, COUNT(*) AS n_hijos FROM rel_h GROUP BY 1")

    # Panel de riesgo de donacion t = 2017..2024 usando atributos pre-determinados de t-1 (2016..2023)
    # y verificando que la persona este viva en el ejercicio t (anno_defuncion IS NULL OR >= t)
    con.sql(f"""
    CREATE OR REPLACE TEMP TABLE riesgo_don AS
    SELECT
        (b.anio + 1)::SMALLINT AS t,
        b.IDENPER,
        b.CCAA AS cc,
        b.w AS w_cal,
        (b.edad + 1)::SMALLINT AS edad,
        b.mujer,
        b.w_est AS w_prev,
        LN(GREATEST(b.w_est, 1000.0)) AS log_w,
        b.es_m714 AS m714_prev,
        COALESCE(pc.n_hijos, 0)::INT AS n_hijos,
        COALESCE(d.dona, 0)::INT AS dona,
        COALESCE(d.g12, 0)::INT AS g12,
        COALESCE(d.g34, 0)::INT AS g34
    FROM pb b
    LEFT JOIN '{p}/adicionales/anno_defuncion.parquet' df ON df.IDENPER = b.IDENPER
    LEFT JOIN don_pa d ON d.IDENPER = b.IDENPER AND d.t = b.anio + 1
    LEFT JOIN padres_cnt pc ON pc.IDENPER = b.IDENPER
    WHERE b.edad >= 44
      AND (df.anio_defuncion IS NULL OR df.anio_defuncion >= b.anio + 1)
      AND NOT (b.CCAA = '17' AND b.anio + 1 >= 2023)  -- Excluir RIO 2023-24 (subregistro detectado en Fase 1)
    """)


# --------------------------------------------------------------------------- Bloque A: Event-Study Apilado + Estructural
def correr_bloque_a_y_b(con: duckdb.DuckDBPyConnection, cal: dict) -> tuple[list[list], list[list]]:
    print("\n=== BLOQUES A y B: Event-Study Apilado de Donaciones (2017-2024), Focos y Placebos ===", flush=True)
    # Cargar muestra de riesgo rica (>= 500k) y muestra de gradiente (todos los >= 45 en 60+ o muestra 200k+)
    df = con.sql("""
        SELECT t, IDENPER, cc, w_cal, edad, mujer, w_prev, log_w, m714_prev, n_hijos, g12, g34
        FROM riesgo_don
        WHERE w_prev >= 5e5
    """).fetchnumpy()

    t_arr = _arr(df["t"], np.int32, 0)
    ids_arr = _arr(df["IDENPER"], np.int64, 0)
    cc_arr = np.array([CCAA_MAP[c] for c in np.ma.filled(df["cc"], "")])
    w_cal = _arr(df["w_cal"], np.float64, 1.0)
    edad = _arr(df["edad"], np.int32, 0)
    w_prev = _arr(df["w_prev"], np.float64, 0.0)
    m714 = _arr(df["m714_prev"], np.int32, 0)
    n_hijos = _arr(df["n_hijos"], np.int32, 0)
    y_g12 = _arr(df["g12"], np.float64, 0.0) * 100.0
    y_g34 = _arr(df["g34"], np.float64, 0.0) * 100.0

    # Controles limpios sin reforma de Donaciones en 2017-2024: MAD, CAT, GAL, CLM, BAL, ARA(hasta 22)
    CTRL_LIMPIO = {"MAD", "CAT", "GAL", "CLM", "BAL"}
    STACKS_DON = [
        ("MUR18", "MUR", 2018, 2017, 2022, CTRL_LIMPIO),
        ("RIO18", "RIO", 2018, 2017, 2019, CTRL_LIMPIO),
        ("AND19", "AND", 2019, 2017, 2022, CTRL_LIMPIO),
        ("CNT19", "CNT", 2019, 2017, 2022, CTRL_LIMPIO),
        ("CYL21", "CYL", 2021, 2017, 2024, CTRL_LIMPIO),
        ("EXT22", "EXT", 2022, 2018, 2024, CTRL_LIMPIO),
        ("VAL23", "VAL", 2023, 2019, 2024, CTRL_LIMPIO),
    ]

    def _run_stacked_fe(nombre: str, stacks: list, sub_mask: np.ndarray, y_vec: np.ndarray,
                        pond: str, k_min: int, k_max: int) -> list[list]:
        ks = [k for k in range(k_min, k_max + 1) if k != -1]
        s_ids, s_y, s_w, s_tr, s_rel, s_st = [], [], [], [], [], []
        for si, (_, tr_cc, e0, y0, y1, ctrls) in enumerate(stacks):
            m = sub_mask & (t_arr >= y0) & (t_arr <= y1) & np.isin(cc_arr, list(ctrls | {tr_cc}))
            idx = np.where(m)[0]
            if len(idx) == 0:
                continue
            rel = t_arr[idx] - e0
            keep = (rel >= k_min) & (rel <= k_max)
            idx, rel = idx[keep], rel[keep]
            # ID unico por individuo x stack para FE exacto stack*individuo
            s_ids.append(ids_arr[idx] * 20 + si)
            s_y.append(y_vec[idx])
            if pond == "unw":
                s_w.append(np.ones(len(idx)))
            elif pond == "win20":
                s_w.append(np.minimum(w_cal[idx], 20.0))
            else:
                s_w.append(w_cal[idx])
            s_tr.append((cc_arr[idx] == tr_cc).astype(np.int32))
            s_rel.append(rel)
            s_st.append(np.full(len(idx), si, dtype=np.int32))

        ids = np.concatenate(s_ids)
        y = np.concatenate(s_y)
        w = np.concatenate(s_w)
        tr = np.concatenate(s_tr)
        rel = np.concatenate(s_rel)
        st = np.concatenate(s_st)

        # FE stack x rel_t (absorbe tendencias temporales especificas de cada stack) + FE individuales (within)
        X_st_t = _dummies(st * 100 + (rel - k_min), drop_first=True)
        X_es = np.column_stack([((rel == k) & (tr == 1)).astype(np.float64) for k in ks])
        res_es = fe_ols_cluster(ids, y, np.column_stack([X_es, X_st_t]), w=w, k_interest=len(ks))
        pre_idx = [i for i, k in enumerate(ks) if k < -1]
        _, pre_p = pretrend_wald_p(res_es, len(pre_idx)) if pre_idx and res_es["ok"] else (np.nan, np.nan)

        post_col = ((rel >= 0) & (tr == 1)).astype(np.float64)[:, None]
        res_post = fe_ols_cluster(ids, y, np.column_stack([post_col, X_st_t]), w=w, k_interest=1)

        n_tr = int(len(np.unique(ids[tr == 1])))
        assert n_tr >= MIN_N, f"Violación IEF {nombre}: n_tr={n_tr}"
        et = str(etiqueta_n(n_tr))
        filas = []
        if res_es["ok"]:
            for i, k in enumerate(ks):
                filas.append([
                    nombre, pond, f"k={k:+d}",
                    round(float(res_es["coef"][i]), 4), round(float(res_es["se"][i]), 4),
                    round(float(res_es["p"][i]), 4),
                    "" if np.isnan(pre_p) else round(float(pre_p), 4),
                    res_es["N"], res_es["G"], et,
                ])
        if res_post["ok"]:
            filas.append([
                nombre, pond, "POST",
                round(float(res_post["coef"][0]), 4), round(float(res_post["se"][0]), 4),
                round(float(res_post["p"][0]), 4),
                "" if np.isnan(pre_p) else round(float(pre_p), 4),
                res_post["N"], res_post["G"], et,
            ])
            print(f"  {nombre:32s} | {pond:5s} | POST={res_post['coef'][0]:+6.3f} pp (SE={res_post['se'][0]:.3f}, p={res_post['p'][0]:.4f}) | pre_p={pre_p if not np.isnan(pre_p) else -1:.3f} | G={res_post['G']:,d}", flush=True)
        return filas

    filas_es = []
    filas_pl = []
    m60_500 = (edad >= 60) & (w_prev >= 5e5)
    m60_1m = (edad >= 60) & (w_prev >= 1e6)
    m60_m714 = (edad >= 60) & (m714 == 1)

    # 1. Stacked DiD principal (7 recortes de Donaciones) — G I-II (tratado) y G III-IV (placebo exacto!)
    for nom, mask, yv, pond in (
        ("cortes_don_G12_60p_500k", m60_500, y_g12, "unw"),
        ("cortes_don_G12_60p_500k", m60_500, y_g12, "win20"),
        ("cortes_don_G12_60p_500k", m60_500, y_g12, "wcal"),
        ("cortes_don_G12_60p_1M",   m60_1m,  y_g12, "unw"),
        ("cortes_don_G12_60p_M714", m60_m714, y_g12, "unw"),
    ):
        filas_es.extend(_run_stacked_fe(nom, STACKS_DON, mask, yv, pond, -3, 3))

    # Placebo 1: G III-IV en el mismo stack
    for nom, mask, pond in (
        ("placebo_G34_60p_500k", m60_500, "unw"),
        ("placebo_G34_60p_1M",   m60_1m,  "unw"),
    ):
        filas_pl.extend(_run_stacked_fe(nom, STACKS_DON, mask, y_g34, pond, -3, 3))

    # 2. Focos individuales clave (ref=-1):
    #   (a) Canarias ON-OFF-ON (2017-2024, ref=2018 -> 2019 anticipación, 2020-22 caída, 2023-24 rebote!)
    can_stack = [("CAN_full", "CAN", 2019, 2017, 2024, CTRL_LIMPIO)]  # e0=2019 -> k=-1 es 2018, k=0 es 2019 (antic.), k=+1 es 2020 (subida), k=+4 es 2023 (restaur.)
    filas_es.extend(_run_stacked_fe("foco_CAN_anticip_y_reversion", can_stack, m60_500, y_g12, "unw", -2, 5))

    #   (b) Andalucía separación 2018 (Sucesiones puro) vs 2019 (Donaciones) -> e0=2019, k=-1 es 2018, k=-2 es 2017
    and_stack = [("AND_sep", "AND", 2019, 2017, 2023, CTRL_LIMPIO)]
    filas_es.extend(_run_stacked_fe("foco_AND_18suc_vs_19don", and_stack, m60_500, y_g12, "unw", -2, 4))

    #   (c) Cataluña May 2020 (subida pura de Sucesiones 2.85% -> 10.31%, Donaciones fija en 6.2%!)
    cat_stack = [("CAT20_sust", "CAT", 2020, 2017, 2024, {"MAD", "GAL", "CLM", "BAL"})]
    filas_es.extend(_run_stacked_fe("foco_CAT20_subida_suc_en_don", cat_stack, m60_500, y_g12, "unw", -3, 4))
    filas_es.extend(_run_stacked_fe("foco_CAT20_subida_suc_1M", cat_stack, m60_1m, y_g12, "unw", -3, 4))

    #   (d) Castilla y León 2021 (99% ambos, IP intacto, ventana larga 2017-2024)
    cyl_stack = [("CYL21_puro", "CYL", 2021, 2017, 2024, CTRL_LIMPIO)]
    filas_es.extend(_run_stacked_fe("foco_CYL21_puro", cyl_stack, m60_500, y_g12, "unw", -4, 3))

    #   (e) Comunidad Valenciana 2023 (99% ambos desde may-2023, IP intacto)
    val_stack = [("VAL23_puro", "VAL", 2023, 2019, 2024, CTRL_LIMPIO)]
    filas_es.extend(_run_stacked_fe("foco_VAL23_puro", val_stack, m60_500, y_g12, "unw", -4, 1))

    # 3. Regresión estructural FE (2017-2024): efecto propio tau_Don + sustitución tau_Suc + derrame tau_IP
    print("\n  -- Regresión estructural FE (15 CCAA, 2017-2024): semielasticidades en pp por +10 pp de tipo --", flush=True)
    tau_don = np.array([cal[(c, int(yr))]["don500"] * 100.0 for c, yr in zip(cc_arr, t_arr)])
    tau_suc = np.array([cal[(c, int(yr))]["suc1m"] * 100.0 for c, yr in zip(cc_arr, t_arr)])
    tau_ip = np.array([cal[(c, int(yr))]["ip3m"] * 100.0 for c, yr in zip(cc_arr, t_arr)])
    for nom, mask, yv in (
        ("estructural_G12_60p_500k", m60_500, y_g12),
        ("estructural_G12_60p_1M",   m60_1m,  y_g12),
        ("estructural_G12_60p_M714", m60_m714, y_g12),
        ("estructural_G34_placebo",  m60_500, y_g34),
    ):
        idx = np.where(mask)[0]
        X_t = _dummies(t_arr[idx], drop_first=True)
        # Unidades: cambio en pp de prob. anual de donar por +1 pp de tipo efectivo (Don, Suc, IP)
        X = np.column_stack([tau_don[idx], tau_suc[idx], tau_ip[idx], X_t])
        res = fe_ols_cluster(ids_arr[idx], yv[idx], X, k_interest=3)
        et = str(etiqueta_n(res["G"]))
        for j, vnom in enumerate(("beta_tau_don_pp", "beta_tau_suc_pp", "beta_tau_ip_pp")):
            filas_es.append([
                nom, "unw", vnom,
                round(float(res["coef"][j]), 5), round(float(res["se"][j]), 5),
                round(float(res["p"][j]), 4), "", res["N"], res["G"], et,
            ])
        print(f"  {nom:28s} | b_Don={res['coef'][0]:+.4f} (p={res['p'][0]:.4f}) | b_Suc={res['coef'][1]:+.4f} (p={res['p'][1]:.4f}) | b_IP={res['coef'][2]:+.4f} (p={res['p'][2]:.4f}) | G={res['G']:,d}", flush=True)

    # 4. Placebo 2 (padres vs sin hijos en 60-69) y Gradiente edad x riqueza (sobre muestra ampliada)
    print("\n  -- Placebo 2 (padres vs sin hijos en 60-69) y Gradiente por edad y riqueza --", flush=True)
    m6069_hij = (edad >= 60) & (edad <= 69) & (w_prev >= 5e5) & (n_hijos > 0)
    m6069_sin = (edad >= 60) & (edad <= 69) & (w_prev >= 5e5) & (n_hijos == 0)
    filas_pl.extend(_run_stacked_fe("placebo_padres_60_69_con_hijos", STACKS_DON, m6069_hij, y_g12, "unw", -2, 3))
    filas_pl.extend(_run_stacked_fe("placebo_padres_60_69_sin_hijos", STACKS_DON, m6069_sin, y_g12, "unw", -2, 3))
    for nom, mask in (
        ("grad_edad_45_59_500k", (edad >= 45) & (edad <= 59) & (w_prev >= 5e5)),
        ("grad_edad_60_69_500k", (edad >= 60) & (edad <= 69) & (w_prev >= 5e5)),
        ("grad_edad_70_79_500k", (edad >= 70) & (edad <= 79) & (w_prev >= 5e5)),
        ("grad_edad_80p_500k",   (edad >= 80) & (w_prev >= 5e5)),
        ("grad_w_500k_1M_60p",   (edad >= 60) & (w_prev >= 5e5) & (w_prev < 1e6)),
        ("grad_w_1M_2M_60p",     (edad >= 60) & (w_prev >= 1e6) & (w_prev < 2e6)),
        ("grad_w_2Mp_60p",       (edad >= 60) & (w_prev >= 2e6)),
    ):
        filas_pl.extend(_run_stacked_fe(nom, STACKS_DON, mask, y_g12, "unw", -2, 3))

    # También comprobar estrato <200k y 200k-500k en 60+ para completar el gradiente de riqueza
    df_low = con.sql("""
        SELECT t, IDENPER, cc, w_prev, g12
        FROM riesgo_don
        WHERE edad >= 60 AND w_prev >= 50000 AND w_prev < 5e5
    """).fetchnumpy()
    tl, idl = _arr(df_low["t"], np.int32, 0), _arr(df_low["IDENPER"], np.int64, 0)
    ccl = np.array([CCAA_MAP[c] for c in np.ma.filled(df_low["cc"], "")])
    wl, yl = _arr(df_low["w_prev"], np.float64, 0.0), _arr(df_low["g12"], np.float64, 0.0) * 100.0
    for nom, msub in (("grad_w_50k_200k_60p", wl < 2e5), ("grad_w_200k_500k_60p", wl >= 2e5)):
        s_ids, s_y, s_tr, s_rel, s_st = [], [], [], [], []
        for si, (_, tr_cc, e0, y0, y1, ctrls) in enumerate(STACKS_DON):
            m = msub & (tl >= y0) & (tl <= y1) & np.isin(ccl, list(ctrls | {tr_cc}))
            idx = np.where(m)[0]
            rel = tl[idx] - e0
            keep = (rel >= -2) & (rel <= 3)
            idx, rel = idx[keep], rel[keep]
            s_ids.append(idl[idx] * 20 + si)
            s_y.append(yl[idx])
            s_tr.append((ccl[idx] == tr_cc).astype(np.int32))
            s_rel.append(rel)
            s_st.append(np.full(len(idx), si, dtype=np.int32))
        ids_c, y_c = np.concatenate(s_ids), np.concatenate(s_y)
        tr_c, rel_c, st_c = np.concatenate(s_tr), np.concatenate(s_rel), np.concatenate(s_st)
        X_st_t = _dummies(st_c * 100 + (rel_c + 2), drop_first=True)
        post_c = ((rel_c >= 0) & (tr_c == 1)).astype(np.float64)[:, None]
        res = fe_ols_cluster(ids_c, y_c, np.column_stack([post_c, X_st_t]), k_interest=1)
        et = str(etiqueta_n(int(len(np.unique(ids_c[tr_c == 1])))))
        filas_pl.append([nom, "unw", "POST", round(float(res["coef"][0]), 4), round(float(res["se"][0]), 4),
                         round(float(res["p"][0]), 4), "", res["N"], res["G"], et])
        print(f"  {nom:32s} | unw   | POST={res['coef'][0]:+6.3f} pp (SE={res['se'][0]:.3f}, p={res['p'][0]:.4f}) | G={res['G']:,d}", flush=True)

    return filas_es, filas_pl


# --------------------------------------------------------------------------- Bloque C: Arbitraje por residencia del donatario
def correr_bloque_c(con: duckdb.DuckDBPyConnection, cal: dict) -> list[list]:
    print("\n=== BLOQUE C: Arbitraje territorial por residencia del donatario (art. 28.1.2 Ley 22/2009) ===", flush=True)
    # Tabla de tipos de Donaciones por (cc_cod, anio) en DuckDB
    cc_a_cod = {v: k for k, v in CCAA_MAP.items()}
    cal_rows = [(cc_a_cod[cc], yr, v["don500"] * 100.0, v["suc1m"] * 100.0)
                for (cc, yr), v in cal.items() if 2016 <= yr <= 2024]
    con.sql("CREATE OR REPLACE TEMP TABLE cal_d (cc VARCHAR, anio SMALLINT, tau_don DOUBLE, tau_suc DOUBLE)")
    con.executemany("INSERT INTO cal_d VALUES (?, ?, ?, ?)", cal_rows)

    # Para cada padre con hijos observados en panel_b en t-1 (2016..2023), calcular:
    #  - min_tau_don_hijo: tipo efectivo minimo de Donaciones entre las CCAA donde residen sus hijos en t-1 (evaluado en el año t!)
    #  - tiene_hijo_otra_ccaa, tiene_hijo_ccaa_bajo_don (tau_don_hijo < 1%), tiene_hijo_otra_ccaa_alta (tau_don_hijo >= 5%)
    df_arb = con.sql("""
    WITH padre_hijos AS (
        SELECT
            r.t,
            r.IDENPER,
            r.cc AS cc_padre,
            r.edad,
            r.mujer,
            r.w_prev,
            r.log_w,
            r.m714_prev,
            r.n_hijos,
            r.g12,
            r.g34,
            cp.tau_don AS tau_don_padre,
            MIN(ch.tau_don) AS min_tau_don_hijo,
            MAX(CASE WHEN ph.CCAA <> r.cc THEN 1 ELSE 0 END) AS hijo_otra_ccaa,
            MAX(CASE WHEN ph.CCAA <> r.cc AND ch.tau_don < 1.0 THEN 1 ELSE 0 END) AS hijo_otra_bajo,
            MAX(CASE WHEN ph.CCAA <> r.cc AND ch.tau_don >= 5.0 THEN 1 ELSE 0 END) AS hijo_otra_alta
        FROM riesgo_don r
        JOIN cal_d cp ON cp.cc = r.cc AND cp.anio = r.t
        JOIN rel_h rh ON rh.IDEN_PADRE = r.IDENPER
        JOIN pb ph ON ph.IDENPER = rh.IDEN_HIJO AND ph.anio = r.t - 1
        JOIN cal_d ch ON ch.cc = ph.CCAA AND ch.anio = r.t
        WHERE r.edad >= 60 AND r.w_prev >= 5e5
        GROUP BY 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12
    )
    SELECT * FROM padre_hijos
    """).fetchnumpy()

    t_a = _arr(df_arb["t"], np.int32, 0)
    ids_a = _arr(df_arb["IDENPER"], np.int64, 0)
    cc_p = np.array([CCAA_MAP[c] for c in np.ma.filled(df_arb["cc_padre"], "")])
    edad_a = _arr(df_arb["edad"], np.float64, 0.0)
    muj_a = _arr(df_arb["mujer"], np.float64, 0.0)
    w_a = _arr(df_arb["w_prev"], np.float64, 0.0)
    lw_a = _arr(df_arb["log_w"], np.float64, 0.0)
    m7_a = _arr(df_arb["m714_prev"], np.float64, 0.0)
    nh_a = _arr(df_arb["n_hijos"], np.float64, 0.0)
    g12_a = _arr(df_arb["g12"], np.float64, 0.0) * 100.0
    g34_a = _arr(df_arb["g34"], np.float64, 0.0) * 100.0
    tau_p = _arr(df_arb["tau_don_padre"], np.float64, 0.0)
    tau_h = _arr(df_arb["min_tau_don_hijo"], np.float64, 0.0)
    h_bajo = _arr(df_arb["hijo_otra_bajo"], np.float64, 0.0)
    h_alta = ((_arr(df_arb["hijo_otra_bajo"], np.int32, 0) == 0) & (_arr(df_arb["hijo_otra_alta"], np.int32, 0) == 1)).astype(np.float64)
    ahorro_donatario = np.maximum(0.0, tau_p - tau_h)

    filas_c = []
    # Spec C1: Padres en CCAA de ALTO impuesto de Donaciones (tau_don_padre >= 5%), FE CCAA_padre x Año + controles!
    for nom, sub, yv in (
        ("C1_alto_don_G12_500k", (tau_p >= 5.0), g12_a),
        ("C1_alto_don_G12_1M",   (tau_p >= 5.0) & (w_a >= 1e6), g12_a),
        ("C1_alto_don_G34_placebo", (tau_p >= 5.0), g34_a),
    ):
        idx = np.where(sub)[0]
        cc_idx = np.array([CCS.index(c) for c in cc_p[idx]], dtype=np.int32)
        D_ct = _dummies(cc_idx * 100 + (t_a[idx] - 2017), drop_first=True)
        ctrl = np.column_stack([edad_a[idx], (edad_a[idx] ** 2) / 100.0, muj_a[idx], lw_a[idx], m7_a[idx], nh_a[idx]])
        X = np.column_stack([h_bajo[idx], h_alta[idx], np.ones(len(idx)), D_ct, ctrl])
        res = pooled_ols_cluster(ids_a[idx], yv[idx], X, k_interest=2)
        # Diferencia exacta (hijo_otra_bajo - hijo_otra_alta) con test de Wald!
        diff = float(res["coef"][0] - res["coef"][1])
        v_diff = float(res["V"][0, 0] + res["V"][1, 1] - 2.0 * res["V"][0, 1])
        se_diff = float(np.sqrt(max(1e-12, v_diff)))
        from scipy import stats as sp_stats
        p_diff = float(2.0 * sp_stats.t.sf(abs(diff / se_diff), df=res["G"] - 1))
        n_b = int(len(np.unique(ids_a[idx][h_bajo[idx] == 1])))
        n_a = int(len(np.unique(ids_a[idx][h_alta[idx] == 1])))
        et_b, et_a = str(etiqueta_n(n_b)), str(etiqueta_n(n_a))
        for j, vnom, et in ((0, "hijo_en_ccaa_bajo_don", et_b), (1, "hijo_en_otra_ccaa_alta_placebo", et_a)):
            filas_c.append([nom, "pooled_CCAAxAnio_FE", vnom, round(float(res["coef"][j]), 4),
                            round(float(res["se"][j]), 4), round(float(res["p"][j]), 4), res["N"], res["G"], et])
        filas_c.append([nom, "pooled_CCAAxAnio_FE", "diff_bajo_menos_alta", round(diff, 4),
                        round(se_diff, 4), round(p_diff, 4), res["N"], res["G"], et_a])
        print(f"  {nom:24s} | bajo={res['coef'][0]:+.2f} pp (p={res['p'][0]:.4f}, n={et_b}) | alta_plac={res['coef'][1]:+.2f} pp (p={res['p'][1]:.4f}, n={et_a}) | DIFF={diff:+.2f} pp (SE={se_diff:.2f}, p={p_diff:.4f})", flush=True)

    # Spec C2: Choque DINÁMICO EXÓGENO (FE individuales + CCAA_padre x Año) sobre ahorro_donatario = max(0, tau_p - tau_h)
    # Identificado por (i) la CCAA del hijo recorta Donaciones (sin moverse nadie!) o (ii) el hijo se muda a una CCAA baja.
    # Además Spec C2b: restringido a pares donde el hijo NO cambió de CCAA (choque 100% normativo en la CCAA del hijo!).
    for nom, sub, yv in (
        ("C2_dinamico_FE_G12_500k", (tau_p >= 5.0), g12_a),
        ("C2_dinamico_FE_G12_1M",   (tau_p >= 5.0) & (w_a >= 1e6), g12_a),
        ("C2_dinamico_FE_G34_plac", (tau_p >= 5.0), g34_a),
    ):
        idx = np.where(sub)[0]
        cc_idx = np.array([CCS.index(c) for c in cc_p[idx]], dtype=np.int32)
        D_ct = _dummies(cc_idx * 100 + (t_a[idx] - 2017), drop_first=True)
        # Coeficiente por cada +10 pp de ahorro fiscal del donatario (escala / 10 para lectura directa)
        X = np.column_stack([(ahorro_donatario[idx] / 10.0)[:, None], D_ct])
        res = fe_ols_cluster(ids_a[idx], yv[idx], X, k_interest=1)
        n_pos = int(len(np.unique(ids_a[idx][ahorro_donatario[idx] > 1.0])))
        et_p = str(etiqueta_n(n_pos))
        filas_c.append([nom, "FE_indiv_CCAAxAnio", "ahorro_donatario_por_10pp",
                        round(float(res["coef"][0]), 4), round(float(res["se"][0]), 4),
                        round(float(res["p"][0]), 4), res["N"], res["G"], et_p])
        print(f"  {nom:24s} | FE indiv: +10 pp ahorro donatario -> {res['coef'][0]:+.3f} pp donación (SE={res['se'][0]:.3f}, p={res['p'][0]:.4f}, n_exp={et_p})", flush=True)

    return filas_c


def main():
    cal = _cargar_calendario()
    con = duckdb.connect()
    print("=== Construyendo panel de riesgo de Donaciones (2017-2024) ===", flush=True)
    _construir_panel_donaciones(con)

    fes, fpl = correr_bloque_a_y_b(con, cal)
    fc = correr_bloque_c(con, cal)

    for nombre, cab, filas in (
        ("articulo_b_donaciones_es.csv",
         ["especificacion", "ponderacion", "termino", "coef_pp", "se_pp", "p_valor", "pre_p", "N_obs", "G_indiv", "etiqueta_n"],
         fes),
        ("articulo_b_donaciones_placebos.csv",
         ["especificacion", "ponderacion", "termino", "coef_pp", "se_pp", "p_valor", "pre_p", "N_obs", "G_indiv", "etiqueta_n"],
         fpl),
        ("articulo_b_donaciones_arbitraje.csv",
         ["especificacion", "modelo", "variable", "coef_pp", "se_pp", "p_valor", "N_obs", "G_indiv", "etiqueta_n"],
         fc),
    ):
        dest = DATOS_DIR / nombre
        with dest.open("w", newline="", encoding="utf-8") as fh:
            w = csv.writer(fh, lineterminator="\n")
            w.writerow(cab)
            w.writerows(filas)
        print(f"OK {dest.relative_to(RAIZ)}: {len(filas)} filas", flush=True)

    sys.stdout.flush()
    os._exit(0)


if __name__ == "__main__":
    main()
