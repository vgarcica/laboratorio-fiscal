"""Fase 2 econométrica del Artículo A (L3):
  A) Movilidad interautonómica con modelo pooled (LPM + EE agrupados, sin sesgo de FE en evento absorbente):
     entradas a Madrid y a Andalucía desde 12 CCAA de control (vs. placebo 1,5-3,0 M y vs. rentas altas >=150k),
     salidas desde Madrid, y heterogeneidad por CCAA de origen (CAT, VAL+BAL, resto).
  B) Descomposición de mecanismos y heterogeneidad:
     - Panel estrictamente balanceado M714 (2018-2023, cero atrición/selección de declarantes).
     - Empresa familiar (PAR13): margen extensivo (PAR13_2020==0) vs. intensivo (PAR13_2020>0) y patrimonio
       total declarado (BI + exentos empresariales).
     - Donaciones 2022: heterogeneidad por edad (>=65 vs <65) y parentesco (Grupos I-II bonificados vs III-IV placebo).
     - Límite conjunto: diagnóstico de cumplimentación (PAR30/PAR34/PAR36/PAR38), separación por cumplimentadores
       de 2021 y por propensión pre-reforma al límite (simulada con motor/ip.py sobre 2020).
     - Densidad / bunching alrededor del umbral de 3,7 M€ (tramos de 150 k€, 2,5-5,5 M€).
  C) Elasticidad estructural de la riqueza gravable (Gruber-Saez con tipo simulado por motor/ip.py)
     y contabilidad de fugas recaudatorias del ITSGF por canal.

Control de secreto estadístico:
  - Ningún registro individual se imprime ni exporta.
  - Todas las celdas y estimaciones exigen N >= 20 sin ponderar (protocolo del IEF) (assert estricto).

Uso:
  python -u herramientas/ief/fase2_articulo_a.py
"""
from __future__ import annotations

import csv
import os
import sys
import time
from pathlib import Path

import duckdb
import numpy as np
from scipy import stats

RAIZ = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(RAIZ))

from motor import ip  # noqa: E402
from herramientas.ief.estimacion_articulo_a import (  # noqa: E402
    COMUN_15,
    CONTROL_12,
    MIN_N_CELDA,
    TRATADAS_3,
    crear_panel_cohorte_m714,
    fe_ols_cluster,
    pretrend_wald_p,
    run_ddd_event_study,
)

PARQUET_DIR = Path(os.environ.get("IEF_MICRODATOS_DIR", r"C:\data\ief_microdatos")) / "parquet"
OUT_MOV = RAIZ / "datos" / "articulo_a_movilidad_pooled.csv"
OUT_MEC = RAIZ / "datos" / "articulo_a_mecanismos.csv"
OUT_BUN = RAIZ / "datos" / "articulo_a_bunching.csv"
OUT_ELA = RAIZ / "datos" / "articulo_a_elasticidad_fugas.csv"

IEF_A_CCAA = {
    "01": "AND", "02": "ARA", "03": "AST", "04": "BAL", "05": "CAN",
    "06": "CNT", "07": "CYL", "08": "CLM", "09": "CAT", "10": "VAL",
    "11": "EXT", "12": "GAL", "13": "MAD", "14": "MUR", "17": "RIO",
}


# --------------------------------------------------------------------------- OLS pooled con EE agrupados por individuo
def pooled_ols_cluster(
    ids: np.ndarray,
    y: np.ndarray,
    X: np.ndarray,
    w: np.ndarray | None = None,
    k_interest: int = 6,
) -> dict:
    """MCO pooled (sin FE individuales) con errores estándar agrupados por individuo (cluster-robust)."""
    mask = np.isfinite(y) & np.all(np.isfinite(X), axis=1)
    if w is not None:
        mask &= np.isfinite(w) & (w > 0)
    ids = ids[mask]
    y = y[mask].astype(np.float64, copy=False)
    X = X[mask].astype(np.float64, copy=False)
    w = np.ones_like(y) if w is None else w[mask].astype(np.float64, copy=False)

    _, g_idx = np.unique(ids, return_inverse=True)
    N = len(y)
    G = int(g_idx.max()) + 1 if N > 0 else 0
    if G < MIN_N_CELDA or N <= X.shape[1] + 2:
        return {"ok": False, "N": N, "G": G}

    sw = np.sqrt(w)
    Xw = X * sw[:, None]
    yw = y * sw

    u, s, vt = np.linalg.svd(Xw, full_matrices=False)
    tol = max(Xw.shape) * np.finfo(np.float64).eps * s[0]
    rank = int(np.sum(s > tol))
    s_inv = np.where(s > tol, 1.0 / s, 0.0)
    beta = (vt.T * s_inv) @ (u.T @ yw)
    resid = y - X @ beta

    we = w * resid
    K = X.shape[1]
    S = np.empty((G, K), dtype=np.float64)
    for j in range(K):
        S[:, j] = np.bincount(g_idx, weights=we * X[:, j], minlength=G)
    meat = S.T @ S
    bread = (vt.T * (s_inv ** 2)) @ vt
    dof_corr = (G / (G - 1.0)) * ((N - 1.0) / max(1.0, N - rank))
    V = dof_corr * (bread @ meat @ bread)

    b_int = beta[:k_interest]
    V_int = V[:k_interest, :k_interest]
    se_int = np.sqrt(np.maximum(0.0, np.diag(V_int)))
    t_int = np.divide(b_int, se_int, out=np.zeros_like(b_int), where=se_int > 0)
    p_int = 2.0 * stats.t.sf(np.abs(t_int), df=G - 1)
    return {
        "ok": True, "N": int(N), "G": int(G), "rank": int(rank),
        "coef": b_int, "se": se_int, "t": t_int, "p": p_int, "V": V_int,
    }


def run_pooled_dd(
    ids: np.ndarray,
    anios: np.ndarray,
    ccaa_idx: np.ndarray,
    expuesto: np.ndarray,
    edad: np.ndarray,
    mujer: np.ndarray,
    y: np.ndarray,
    w: np.ndarray,
    anios_lista: list[int],
    ref_anio: int = 2021,
) -> dict:
    """Event-study DD pooled (sin FE individuales):
       y_{it} = alpha_w + gamma_{c,t} + beta_X * demog_i + sum_{k!=ref} beta_k * 1[t=k] * Exp_i + eps_{it}
    """
    event_years = [a for a in anios_lista if a != ref_anio]
    k_int = len(event_years)
    cols = []
    # 1) Interacciones de interés: 1[t=k] * Expuesto
    for k in event_years:
        cols.append(((anios == k) & (expuesto == 1)).astype(np.float64))
    # 2) Nivel base del grupo expuesto + controles demográficos (edad, edad^2/100, mujer)
    cols.append(expuesto.astype(np.float64))
    ed_c = (edad - 60.0) / 10.0
    cols.append(ed_c)
    cols.append(ed_c ** 2)
    cols.append(mujer.astype(np.float64))
    # 3) FE CCAA_origen × Año (incluye constante y efectos de año)
    uniq_cc = np.unique(ccaa_idx)
    for c in uniq_cc:
        for k in anios_lista:
            cols.append(((anios == k) & (ccaa_idx == c)).astype(np.float64))
    X = np.column_stack(cols)
    res = pooled_ols_cluster(ids, y, X, w=w, k_interest=k_int)
    res["event_years"] = event_years
    n_pre = sum(1 for a in event_years if a < ref_anio)
    res["pre_F"], res["pre_p"] = pretrend_wald_p(res, n_pre)
    return res


def run_pooled_post_dd(
    ids: np.ndarray,
    anios: np.ndarray,
    ccaa_idx: np.ndarray,
    expuesto: np.ndarray,
    edad: np.ndarray,
    mujer: np.ndarray,
    y: np.ndarray,
    w: np.ndarray,
    anios_lista: list[int],
    post_years: tuple[int, ...] = (2022, 2023),
) -> dict:
    """DD pooled compacto (Post * Expuesto) frente a todos los años pre-reforma."""
    is_post = np.isin(anios, post_years)
    cols = [
        (is_post & (expuesto == 1)).astype(np.float64),
        expuesto.astype(np.float64),
        (edad - 60.0) / 10.0,
        ((edad - 60.0) / 10.0) ** 2,
        mujer.astype(np.float64),
    ]
    for c in np.unique(ccaa_idx):
        for k in anios_lista:
            cols.append(((anios == k) & (ccaa_idx == c)).astype(np.float64))
    X = np.column_stack(cols)
    return pooled_ols_cluster(ids, y, X, w=w, k_interest=1)


# --------------------------------------------------------------------------- A. Movilidad pooled
def modulo_a_movilidad(con: duckdb.DuckDBPyConnection) -> list[dict]:
    print("\n" + "=" * 95)
    print("A. MOVILIDAD INTERAUTONÓMICA POOLED (2017-2023, sin FE indiv., EE agrupados por IDENPER)")
    print("=" * 95)

    p_iden = (PARQUET_DIR / "1_iden" / "1_iden_*.parquet").as_posix()
    p_m714 = (PARQUET_DIR / "6_m714" / "6_m714_*.parquet").as_posix()
    p_renta = (PARQUET_DIR / "2_renta" / "2_renta_*.parquet").as_posix()
    p_pat = (PARQUET_DIR / "5_patrimonio" / "5_patrimonio_*.parquet").as_posix()
    p_pers = (PARQUET_DIR / "personas_10_iden.parquet").as_posix()
    p_def = (PARQUET_DIR / "adicionales" / "anno_defuncion.parquet").as_posix()
    comun_sql = ",".join(f"'{c}'" for c in COMUN_15)
    ccaa_map = {c: i for i, c in enumerate(COMUN_15)}

    con.execute(f"""
    CREATE OR REPLACE TEMP TABLE mov_pares AS
    WITH id_t AS (
        SELECT IDENPER, anio, LPAD(TRIM(CAST(CCAA AS VARCHAR)),2,'0') AS cc,
               COALESCE(FACTORCAL, 1.0) AS w
        FROM read_parquet('{p_iden}', union_by_name=true)
        WHERE LPAD(TRIM(CAST(CCAA AS VARCHAR)),2,'0') IN ({comun_sql})
    ),
    m_lag AS (
        SELECT IDENPER, anio + 1 AS anio, COALESCE(PAR25, 0.0) AS bi_lag
        FROM read_parquet('{p_m714}', union_by_name=true)
        WHERE PAR25 > 0
    ),
    r_lag AS (
        SELECT IDENPER, anio + 1 AS anio, COALESCE(RB, 0.0) AS rb_lag
        FROM read_parquet('{p_renta}', union_by_name=true)
        WHERE RB >= 150000
    ),
    p_lag AS (
        SELECT IDENPER, anio + 1 AS anio,
               COALESCE(IR112111a,0)+COALESCE(IR112112a,0)+COALESCE(IR112113a,0)
               +COALESCE(IR11212,0)+COALESCE(IR112131,0)+COALESCE(IR112132,0)
               +COALESCE(IR112133,0)+COALESCE(IR112134,0)+COALESCE(IR112135,0)
               +COALESCE(IR11214,0)-COALESCE(IR1122,0) AS pat5_lag
        FROM read_parquet('{p_pat}', union_by_name=true)
    ),
    pers AS (
        SELECT IDENPER, COALESCE(ANNAC, 1960) AS annac,
               CASE WHEN SEXO = '6' THEN 1 ELSE 0 END AS mujer
        FROM read_parquet('{p_pers}')
    ),
    def AS (
        SELECT IDENPER, MIN(anio_defuncion) AS anio_def FROM read_parquet('{p_def}') GROUP BY 1
    )
    SELECT
        t.IDENPER, t.anio, lag.cc AS cc_lag, t.cc AS cc_t, lag.w,
        GREATEST(18, LEAST(95, t.anio - COALESCE(pe.annac, 1960))) AS edad,
        COALESCE(pe.mujer, 0) AS mujer,
        COALESCE(m.bi_lag, 0.0) AS bi_lag,
        COALESCE(r.rb_lag, 0.0) AS rb_lag,
        COALESCE(p.pat5_lag, 0.0) AS pat5_lag,
        CASE
            WHEN COALESCE(m.bi_lag, 0.0) >= 3700000 THEN 'GE37'
            WHEN COALESCE(m.bi_lag, 0.0) >= 1500000 AND COALESCE(m.bi_lag, 0.0) < 3000000 THEN 'PLAC_15_30'
            WHEN COALESCE(m.bi_lag, 0.0) < 1000000 AND COALESCE(r.rb_lag, 0.0) >= 150000 AND COALESCE(p.pat5_lag, 0.0) < 1000000 THEN 'RENTA_150K'
            ELSE 'OTRO'
        END AS grp
    FROM id_t t
    INNER JOIN id_t lag ON t.IDENPER = lag.IDENPER AND lag.anio = t.anio - 1
    LEFT JOIN m_lag m ON t.IDENPER = m.IDENPER AND m.anio = t.anio
    LEFT JOIN r_lag r ON t.IDENPER = r.IDENPER AND r.anio = t.anio
    LEFT JOIN p_lag p ON t.IDENPER = p.IDENPER AND p.anio = t.anio
    LEFT JOIN pers pe ON t.IDENPER = pe.IDENPER
    LEFT JOIN def d ON t.IDENPER = d.IDENPER
    WHERE t.anio BETWEEN 2017 AND 2023
      AND t.anio < COALESCE(d.anio_def, 9999)
      AND (COALESCE(m.bi_lag, 0.0) >= 1500000 OR COALESCE(r.rb_lag, 0.0) >= 150000)
    """)

    # 1) Tasas descriptivas anuales (sin ponderar) por grupo para Madrid y Andalucía
    print("\n--- Tasas anuales de migración desde 12 CCAA control hacia MAD y hacia AND (2017-2023) ---")
    desc_mov = con.execute("""
    SELECT
        grp, anio,
        COUNT(*) AS n_ctrl,
        ROUND(100.0 * AVG(CASE WHEN cc_t = '13' THEN 1.0 ELSE 0.0 END), 3) AS to_mad_pct,
        ROUND(100.0 * AVG(CASE WHEN cc_t = '01' THEN 1.0 ELSE 0.0 END), 3) AS to_and_pct,
        ROUND(100.0 * AVG(CASE WHEN cc_t != cc_lag THEN 1.0 ELSE 0.0 END), 3) AS any_move_pct
    FROM mov_pares
    WHERE grp IN ('GE37', 'PLAC_15_30', 'RENTA_150K')
      AND cc_lag NOT IN ('13', '01', '12')
    GROUP BY 1, 2 ORDER BY 1, 2
    """).fetchall()
    for grp, a, n, tm, ta, am in desc_mov:
        assert n >= MIN_N_CELDA
        print(f"  {grp:<11} {a}: n={n:>6,} | ->MAD={tm:>6.3f}% | ->AND={ta:>6.3f}% | cualquier_cambio={am:>6.3f}%")

    # 2) Estimaciones Pooled DD (event-study ref=2021 y ref=2019, + Post 2022-23 y 2023)
    anios_mov = list(range(2017, 2024))
    out_rows = []
    specs_mov = [
        ("ENT_MAD_vs_15_30", "12_ctrl", "grp IN ('GE37','PLAC_15_30') AND cc_lag NOT IN ('13','01','12')", "CASE WHEN cc_t='13' THEN 100.0 ELSE 0.0 END", "1.0"),
        ("ENT_MAD_vs_15_30_WIN", "12_ctrl", "grp IN ('GE37','PLAC_15_30') AND cc_lag NOT IN ('13','01','12')", "CASE WHEN cc_t='13' THEN 100.0 ELSE 0.0 END", "LEAST(w, 20.0)"),
        ("ENT_MAD_vs_RENTA150", "12_ctrl", "grp IN ('GE37','RENTA_150K') AND cc_lag NOT IN ('13','01','12')", "CASE WHEN cc_t='13' THEN 100.0 ELSE 0.0 END", "1.0"),
        ("ENT_AND_vs_15_30", "12_ctrl", "grp IN ('GE37','PLAC_15_30') AND cc_lag NOT IN ('13','01','12')", "CASE WHEN cc_t='01' THEN 100.0 ELSE 0.0 END", "1.0"),
        ("ENT_MAD_AND_vs_15_30", "12_ctrl", "grp IN ('GE37','PLAC_15_30') AND cc_lag NOT IN ('13','01','12')", "CASE WHEN cc_t IN ('13','01') THEN 100.0 ELSE 0.0 END", "1.0"),
        ("ENT_MAD_desde_CAT", "CAT", "grp IN ('GE37','PLAC_15_30') AND cc_lag = '09'", "CASE WHEN cc_t='13' THEN 100.0 ELSE 0.0 END", "1.0"),
        ("ENT_MAD_desde_VAL_BAL", "VAL_BAL", "grp IN ('GE37','PLAC_15_30') AND cc_lag IN ('10','04')", "CASE WHEN cc_t='13' THEN 100.0 ELSE 0.0 END", "1.0"),
        ("ENT_MAD_desde_RESTO9", "RESTO_9", "grp IN ('GE37','PLAC_15_30') AND cc_lag NOT IN ('13','01','12','09','10','04')", "CASE WHEN cc_t='13' THEN 100.0 ELSE 0.0 END", "1.0"),
        ("SAL_MAD_vs_15_30", "MAD", "grp IN ('GE37','PLAC_15_30') AND cc_lag = '13'", "CASE WHEN cc_t!='13' THEN 100.0 ELSE 0.0 END", "1.0"),
        ("SAL_MAD_vs_RENTA150", "MAD", "grp IN ('GE37','RENTA_150K') AND cc_lag = '13'", "CASE WHEN cc_t!='13' THEN 100.0 ELSE 0.0 END", "1.0"),
    ]

    print("\n--- Event-Study Pooled DD (ref=2021) y DD Compacto Post (2022-23 vs 2017-21, y solo 2023 vs 2017-21) ---")
    for nombre, origen, cond, y_expr, w_expr in specs_mov:
        rows = con.execute(f"""
            SELECT IDENPER, anio, cc_lag, CASE WHEN grp='GE37' THEN 1 ELSE 0 END,
                   edad, mujer, ({y_expr}) AS y, ({w_expr}) AS w
            FROM mov_pares WHERE {cond}
        """).fetchall()
        ids = np.array([r[0] for r in rows], dtype=np.int64)
        an = np.array([r[1] for r in rows], dtype=np.int32)
        cc = np.array([ccaa_map[r[2]] for r in rows], dtype=np.int32)
        ex = np.array([r[3] for r in rows], dtype=np.int8)
        ed = np.array([r[4] for r in rows], dtype=np.float64)
        mj = np.array([r[5] for r in rows], dtype=np.float64)
        y = np.array([r[6] for r in rows], dtype=np.float64)
        w = np.array([r[7] for r in rows], dtype=np.float64)

        res_ev = run_pooled_dd(ids, an, cc, ex, ed, mj, y, w, anios_mov, ref_anio=2021)
        res_post = run_pooled_post_dd(ids, an, cc, ex, ed, mj, y, w, anios_mov, post_years=(2022, 2023))
        res_23 = run_pooled_post_dd(ids[an != 2022], an[an != 2022], cc[an != 2022], ex[an != 2022],
                                    ed[an != 2022], mj[an != 2022], y[an != 2022], w[an != 2022],
                                    [a for a in anios_mov if a != 2022], post_years=(2023,))
        # También ref=2019 (pre-pandemia!)
        res_19 = run_pooled_dd(ids, an, cc, ex, ed, mj, y, w, anios_mov, ref_anio=2019)

        i22, i23 = res_ev["event_years"].index(2022), res_ev["event_years"].index(2023)
        j22, j23 = res_19["event_years"].index(2022), res_19["event_years"].index(2023)
        print(
            f"  {nombre:<22} G={res_ev['G']:>6,} | Post22-23={res_post['coef'][0]:+.3f}({res_post['se'][0]:.3f},p={res_post['p'][0]:.3f}) | "
            f"Post23={res_23['coef'][0]:+.3f}(p={res_23['p'][0]:.3f}) | "
            f"ref21[22:{res_ev['coef'][i22]:+.3f},23:{res_ev['coef'][i23]:+.3f},pre={res_ev['pre_p']:.2f}] | "
            f"ref19[22:{res_19['coef'][j22]:+.3f}(p={res_19['p'][j22]:.2f}),23:{res_19['coef'][j23]:+.3f}(p={res_19['p'][j23]:.2f})]"
        )

        # Guardar event-study ref=2021, ref=2019 y Post compactos
        for ref_lbl, r_obj in [("event_ref2021", res_ev), ("event_ref2019", res_19)]:
            for idx, k in enumerate(r_obj["event_years"]):
                out_rows.append({
                    "especificacion": nombre, "origen": origen, "modelo": ref_lbl, "anio_evento": k,
                    "coef": round(float(r_obj["coef"][idx]), 5), "se": round(float(r_obj["se"][idx]), 5),
                    "p": round(float(r_obj["p"][idx]), 4),
                    "pre_p": round(float(r_obj["pre_p"]), 4) if np.isfinite(r_obj["pre_p"]) else "",
                    "N_obs": r_obj["N"], "G_indiv": r_obj["G"],
                })
        for lbl, r_obj in [("post_2022_2023", res_post), ("post_2023", res_23)]:
            out_rows.append({
                "especificacion": nombre, "origen": origen, "modelo": lbl, "anio_evento": 2023 if lbl == "post_2023" else 202223,
                "coef": round(float(r_obj["coef"][0]), 5), "se": round(float(r_obj["se"][0]), 5),
                "p": round(float(r_obj["p"][0]), 4), "pre_p": "",
                "N_obs": r_obj["N"], "G_indiv": r_obj["G"],
            })

    # Añadir también descriptivos anuales al final como filas 'desc_tasa' en CSV separado o en mismo CSV? Guardamos solo coeficientes en OUT_MOV
    OUT_MOV.parent.mkdir(parents=True, exist_ok=True)
    with OUT_MOV.open("w", newline="", encoding="utf-8") as fh:
        wcsv = csv.DictWriter(fh, fieldnames=list(out_rows[0].keys()))
        wcsv.writeheader()
        wcsv.writerows(out_rows)
    return out_rows


# --------------------------------------------------------------------------- B. Mecanismos, heterogeneidad y bunching
def modulo_b_mecanismos(con: duckdb.DuckDBPyConnection) -> list[dict]:
    print("\n" + "=" * 95)
    print("B. DESCOMPOSICIÓN DE MECANISMOS, HETEROGENEIDAD Y BUNCHING (cohorte fija, sin ponderar)")
    print("=" * 95)

    p_m714 = (PARQUET_DIR / "6_m714" / "6_m714_*.parquet").as_posix()
    p_iden = (PARQUET_DIR / "1_iden" / "1_iden_*.parquet").as_posix()
    p_pers = (PARQUET_DIR / "personas_10_iden.parquet").as_posix()
    p_caus = (PARQUET_DIR / "adicionales" / "causantes.parquet").as_posix()
    ccaa_map = {c: i for i, c in enumerate(COMUN_15)}
    anios_full = list(range(2016, 2024))
    anios_bal = list(range(2018, 2024))

    # Enriquecer panel_cohorte con variables de mecanismos:
    #   - edad_2021, par13_2020_pos, balanced_18_23, donaciones Grupo I-II vs III-IV,
    #   - cumplimentación límite 2021 (par30_21, par34_21, par38_21),
    #   - propensión pre-reforma al límite (simulada con 2020 BI y 2020 RB en 2_Renta: rb_2020 / bi_2020 < 4 %)
    con.execute(f"""
    CREATE OR REPLACE TEMP TABLE don_grupo_iy AS
    SELECT
        IDENPER_CAUS AS IDENPER, anio_devengo AS anio,
        MAX(CASE WHEN LOWER(grupo_parentesco) LIKE 'desc%' THEN 100.0 ELSE 0.0 END) AS dona_g12_pct,
        MAX(CASE WHEN LOWER(grupo_parentesco) LIKE 'colat%' THEN 100.0 ELSE 0.0 END) AS dona_g34_pct
    FROM read_parquet('{p_caus}')
    WHERE LOWER(TRIM(modalidad)) LIKE 'donac%'
      AND anio_devengo BETWEEN 2016 AND 2023
    GROUP BY 1, 2
    """)

    con.execute(f"""
    CREATE OR REPLACE TEMP TABLE cohorte_feats AS
    WITH pers AS (
        SELECT IDENPER, COALESCE(ANNAC, 1960) AS annac FROM read_parquet('{p_pers}')
    ),
    m20 AS (
        SELECT IDENPER, COALESCE(PAR13, 0.0) AS par13_2020,
               COALESCE(PAR4,0)+COALESCE(PAR12,0)+COALESCE(PAR13,0) AS ex_emp_2020,
               COALESCE(PAR30,0) AS par30_2020, COALESCE(PAR34,0) AS par34_2020,
               COALESCE(PAR29,0) AS par29_2020, COALESCE(PAR38,0) AS par38_2020
        FROM read_parquet('{PARQUET_DIR.as_posix()}/6_m714/6_m714_2020.parquet')
    ),
    m21 AS (
        SELECT IDENPER, COALESCE(PAR30,0) AS par30_2021, COALESCE(PAR34,0) AS par34_2021,
               COALESCE(PAR36,0) AS par36_2021, COALESCE(PAR38,0) AS par38_2021
        FROM read_parquet('{PARQUET_DIR.as_posix()}/6_m714/6_m714_2021.parquet')
    ),
    r20 AS (
        SELECT IDENPER, COALESCE(RB, 0.0) AS rb_2020, COALESCE(M22, 0.0) AS div_2020
        FROM read_parquet('{PARQUET_DIR.as_posix()}/2_renta/2_renta_2020.parquet')
    ),
    bal AS (
        SELECT IDENPER,
               COUNT(DISTINCT anio) FILTER (WHERE anio BETWEEN 2018 AND 2023 AND declara_m714 = 1 AND par25 > 0) AS n_anios_m714_18_23
        FROM panel_cohorte
        GROUP BY 1
    )
    SELECT
        c.IDENPER,
        2021 - COALESCE(p.annac, 1960) AS edad_2021,
        CASE WHEN COALESCE(m20.par13_2020, 0) > 0 THEN 1 ELSE 0 END AS tenia_par13_2020,
        CASE WHEN COALESCE(m21.par30_2021, 0) > 0 AND COALESCE(m21.par34_2021, 0) > 0 THEN 1 ELSE 0 END AS rep_lim_2021,
        CASE WHEN COALESCE(m21.par38_2021, 0) > 0 THEN 1 ELSE 0 END AS lim_activo_2021,
        CASE WHEN COALESCE(r20.rb_2020, 0) / NULLIF(c.bi_2020, 0) < 0.05 THEN 1 ELSE 0 END AS baja_renta_rel_2020,
        CASE WHEN COALESCE(b.n_anios_m714_18_23, 0) = 6 THEN 1 ELSE 0 END AS bal_18_23
    FROM cohorte_base c
    LEFT JOIN pers p ON c.IDENPER = p.IDENPER
    LEFT JOIN m20 ON c.IDENPER = m20.IDENPER
    LEFT JOIN m21 ON c.IDENPER = m21.IDENPER
    LEFT JOIN r20 ON c.IDENPER = r20.IDENPER
    LEFT JOIN bal b ON c.IDENPER = b.IDENPER
    """)

    # Diagnóstico rápido de cumplimentación de casillas del límite en MAD >= 3.7M vs CTRL >= 3.7M (2018-2023)
    print("\n--- Diagnóstico de cumplimentación de casillas del límite conjunto en M714 (cohorte fija >=3.7M) ---")
    diag_lim = con.execute("""
    SELECT
        p.anio,
        CASE WHEN p.es_mad = 1 THEN 'MAD' ELSE 'CTRL_12' END AS reg,
        COUNT(*) AS n,
        ROUND(100.0 * AVG(CASE WHEN m.PAR30 > 0 THEN 1.0 ELSE 0.0 END), 1) AS pct_p30,
        ROUND(100.0 * AVG(CASE WHEN m.PAR34 > 0 THEN 1.0 ELSE 0.0 END), 1) AS pct_p34,
        ROUND(100.0 * AVG(CASE WHEN m.PAR36 > 0 THEN 1.0 ELSE 0.0 END), 1) AS pct_p36,
        ROUND(100.0 * AVG(CASE WHEN m.PAR38 > 0 THEN 1.0 ELSE 0.0 END), 1) AS pct_p38,
        ROUND(AVG(CASE WHEN m.PAR29 > 0 THEN 100.0 * GREATEST(0, m.PAR29 - m.PAR40)/m.PAR29 END), 1) AS pct_ci_red
    FROM panel_cohorte p
    INNER JOIN read_parquet('C:/data/ief_microdatos/parquet/6_m714/6_m714_*.parquet', union_by_name=true) m
        ON p.IDENPER = m.IDENPER AND p.anio = m.anio
    WHERE p.expuesto_2020 = 1 AND p.ccaa_2021 NOT IN ('01','12') AND p.anio >= 2018
    GROUP BY 1, 2 ORDER BY 2, 1
    """).fetchall()
    for a, reg, n, p30, p34, p36, p38, red in diag_lim:
        assert n >= MIN_N_CELDA
        print(f"  {reg:<7} {a} (N={n:>4,}): PAR30>0={p30:>5.1f}% PAR34>0={p34:>5.1f}% PAR36>0={p36:>5.1f}% PAR38>0={p38:>5.1f}% | CI_reduc={red:>5.1f}%")

    # Helper para ejecutar DDD sobre subgrupos (solo MAD y 3 CCAA, sin ponderar, placebo 2.1-3.0M o 1.5-3.0M)
    mec_rows = []

    def _run_mec(bloque: str, nombre: str, y_expr: str, cond_extra: str, reg_solo_mad: bool = True,
                 placebo_min: float = 2_100_000.0, anios_list: list[int] = anios_full):
        col_tr = "p.es_mad" if reg_solo_mad else "p.tratada_3"
        cond_reg = "p.ccaa_2021 NOT IN ('01','12')" if reg_solo_mad else "1=1"
        a0, a1 = anios_list[0], anios_list[-1]
        sql = f"""
        SELECT p.IDENPER, p.anio, p.ccaa_2021, {col_tr},
               CASE WHEN p.bi_2020 >= 3700000 THEN 1 ELSE 0 END AS exp,
               1.0 AS w, ({y_expr}) AS y
        FROM panel_cohorte p
        INNER JOIN cohorte_feats f ON p.IDENPER = f.IDENPER
        LEFT JOIN don_grupo_iy dg ON p.IDENPER = dg.IDENPER AND p.anio = dg.anio
        WHERE (p.bi_2020 >= 3700000 OR (p.bi_2020 >= {placebo_min} AND p.bi_2020 < 3000000))
          AND p.anio BETWEEN {a0} AND {a1}
          AND ({cond_reg}) AND ({cond_extra})
        """
        rows = con.execute(sql).fetchall()
        ids = np.array([r[0] for r in rows], dtype=np.int64)
        an = np.array([r[1] for r in rows], dtype=np.int32)
        cc = np.array([ccaa_map[r[2]] for r in rows], dtype=np.int32)
        tr = np.array([r[3] for r in rows], dtype=np.int8)
        ex = np.array([r[4] for r in rows], dtype=np.int8)
        w = np.array([r[5] for r in rows], dtype=np.float64)
        y = np.array([np.nan if r[6] is None else float(r[6]) for r in rows], dtype=np.float64)
        res = run_ddd_event_study(ids, an, cc, tr, ex, y, w, anios_list, ref_anio=2021)
        if not res.get("ok"):
            print(f"  [SKIP] {bloque} | {nombre}")
            return
        i22, i23 = res["event_years"].index(2022), res["event_years"].index(2023)
        print(
            f"  {bloque:<16} {nombre:<30} G={res['G']:>5,} | pre_p={res['pre_p']:.3f} | "
            f"2022: {res['coef'][i22]:+.3f} ({res['se'][i22]:.3f}, p={res['p'][i22]:.3f}) | "
            f"2023: {res['coef'][i23]:+.3f} ({res['se'][i23]:.3f}, p={res['p'][i23]:.3f})"
        )
        for j, k in enumerate(res["event_years"]):
            mec_rows.append({
                "bloque": bloque, "especificacion": nombre,
                "region": "MAD" if reg_solo_mad else "3CCAA",
                "anio_evento": k,
                "coef": round(float(res["coef"][j]), 5), "se": round(float(res["se"][j]), 5),
                "p": round(float(res["p"][j]), 4),
                "pre_p": round(float(res["pre_p"]), 4) if np.isfinite(res["pre_p"]) else "",
                "N_obs": res["N"], "G_indiv": res["G"],
            })

    print("\n--- B1. Panel estrictamente balanceado M714 (2018-2023, 0 % atrición) ---")
    _run_mec("B1_Balanceado", "log_bi_m714 (MAD)", "LN(1.0 + GREATEST(0.0, p.par25))", "f.bal_18_23 = 1", True, 2_100_000, anios_bal)
    _run_mec("B1_Balanceado", "log_bi_m714 (3CCAA)", "LN(1.0 + GREATEST(0.0, p.par25))", "f.bal_18_23 = 1", False, 2_100_000, anios_bal)
    _run_mec("B1_Balanceado", "log_bi_mas_exentos (MAD)", "LN(1.0 + GREATEST(0.0, p.par25 + p.ex_emp))", "f.bal_18_23 = 1", True, 2_100_000, anios_bal)
    _run_mec("B1_Balanceado", "log_bi_mas_exentos (3CCAA)", "LN(1.0 + GREATEST(0.0, p.par25 + p.ex_emp))", "f.bal_18_23 = 1", False, 2_100_000, anios_bal)
    _run_mec("B1_Balanceado", "share_emp_fam_pp (MAD)", "p.share_emp_fam", "f.bal_18_23 = 1 AND p.share_emp_fam IS NOT NULL", True, 2_100_000, anios_bal)
    _run_mec("B1_Balanceado", "log_pat5_fin (MAD)", "LN(1.0 + GREATEST(0.0, p.pat5_fin))", "f.bal_18_23 = 1 AND p.pat5_fin IS NOT NULL", True, 2_100_000, anios_bal)
    _run_mec("B1_Balanceado", "log_m2_capmob (MAD)", "LN(1.0 + GREATEST(0.0, p.m2_capmob))", "f.bal_18_23 = 1 AND p.m2_capmob IS NOT NULL", True, 2_100_000, anios_bal)
    _run_mec("B1_Balanceado", "log_m22_dividendos (MAD)", "LN(1.0 + GREATEST(0.0, p.m22_div))", "f.bal_18_23 = 1 AND p.m22_div IS NOT NULL", True, 2_100_000, anios_bal)

    print("\n--- B2. Empresa familiar (PAR13): margen extensivo (PAR13_2020=0) vs. intensivo (PAR13_2020>0) ---")
    _run_mec("B2_EmpFam", "tiene_par13_pct (sin PAR13 en 20)", "CASE WHEN p.par13 > 0 THEN 100.0 ELSE 0.0 END", "p.declara_m714=1 AND f.tenia_par13_2020=0", True)
    _run_mec("B2_EmpFam", "share_emp_fam_pp (sin PAR13 20)", "p.share_emp_fam", "p.declara_m714=1 AND p.share_emp_fam IS NOT NULL AND f.tenia_par13_2020=0", True)
    _run_mec("B2_EmpFam", "share_emp_fam_pp (con PAR13 20)", "p.share_emp_fam", "p.declara_m714=1 AND p.share_emp_fam IS NOT NULL AND f.tenia_par13_2020=1", True)
    _run_mec("B2_EmpFam", "log_bi_m714 (sin PAR13 en 20)", "LN(1.0 + GREATEST(0.0, p.par25))", "p.declara_m714=1 AND p.par25>0 AND f.tenia_par13_2020=0", True)
    _run_mec("B2_EmpFam", "log_bi_m714 (con PAR13 en 20)", "LN(1.0 + GREATEST(0.0, p.par25))", "p.declara_m714=1 AND p.par25>0 AND f.tenia_par13_2020=1", True)
    _run_mec("B2_EmpFam", "log_bi+exentos (con PAR13 20)", "LN(1.0 + GREATEST(0.0, p.par25 + p.ex_emp))", "p.declara_m714=1 AND f.tenia_par13_2020=1", True)

    print("\n--- B3. Donaciones inter vivos: por edad (>=65 vs <65) y parentesco (G I-II vs G III-IV placebo) ---")
    _run_mec("B3_Donaciones", "dona_pct (edad >= 65, MAD)", "p.dona_pct", "f.edad_2021 >= 65", True, 1_500_000)
    _run_mec("B3_Donaciones", "dona_pct (edad < 65, MAD)", "p.dona_pct", "f.edad_2021 < 65", True, 1_500_000)
    _run_mec("B3_Donaciones", "dona_pct (edad >= 70, 3CCAA)", "p.dona_pct", "f.edad_2021 >= 70", False, 1_500_000)
    _run_mec("B3_Donaciones", "dona_G12_hijos (MAD, bonif 99%)", "COALESCE(dg.dona_g12_pct, 0.0)", "1=1", True, 1_500_000)
    _run_mec("B3_Donaciones", "dona_G34_colat (MAD, placebo)", "COALESCE(dg.dona_g34_pct, 0.0)", "1=1", True, 1_500_000)

    print("\n--- B4. Límite conjunto: cumplimentadores 2021 y propensión por ratio RB/BI (<5 % vs >=5 %) ---")
    _run_mec("B4_Limite", "pct_ci_reduc (PAR30&34>0 en 21)", "p.pct_ci_reduc", "p.declara_m714=1 AND p.pct_ci_reduc IS NOT NULL AND f.rep_lim_2021=1", True)
    _run_mec("B4_Limite", "pct_ci_reduc (sin PAR30/34 21)", "p.pct_ci_reduc", "p.declara_m714=1 AND p.pct_ci_reduc IS NOT NULL AND f.rep_lim_2021=0", True)
    _run_mec("B4_Limite", "log_m2_capmob (RB/BI < 5%)", "LN(1.0 + GREATEST(0.0, p.m2_capmob))", "p.m2_capmob IS NOT NULL AND f.baja_renta_rel_2020=1", True)
    _run_mec("B4_Limite", "log_m2_capmob (RB/BI >= 5%)", "LN(1.0 + GREATEST(0.0, p.m2_capmob))", "p.m2_capmob IS NOT NULL AND f.baja_renta_rel_2020=0", True)
    _run_mec("B4_Limite", "log_m22_div (RB/BI < 5%)", "LN(1.0 + GREATEST(0.0, p.m22_div))", "p.m22_div IS NOT NULL AND f.baja_renta_rel_2020=1", True)
    _run_mec("B4_Limite", "log_m22_div (RB/BI >= 5%)", "LN(1.0 + GREATEST(0.0, p.m22_div))", "p.m22_div IS NOT NULL AND f.baja_renta_rel_2020=0", True)
    _run_mec("B4_Limite", "log_m22_div (lim_activo_2021=1)", "LN(1.0 + GREATEST(0.0, p.m22_div))", "p.m22_div IS NOT NULL AND f.lim_activo_2021=1", True)
    _run_mec("B4_Limite", "log_m22_div (lim_activo_2021=0)", "LN(1.0 + GREATEST(0.0, p.m22_div))", "p.m22_div IS NOT NULL AND f.lim_activo_2021=0", True)

    OUT_MEC.parent.mkdir(parents=True, exist_ok=True)
    with OUT_MEC.open("w", newline="", encoding="utf-8") as fh:
        wcsv = csv.DictWriter(fh, fieldnames=list(mec_rows[0].keys()))
        wcsv.writeheader()
        wcsv.writerows(mec_rows)

    # B5. Bunching / densidad alrededor del umbral ITSGF de 3,7 M€ (tramos de 150 k€, 2,5 M a 5,5 M)
    print("\n--- B5. Densidad alrededor del umbral ITSGF (3,7 M€): cuota relativa en [3,1-3,7 M) vs [3,7-4,3 M) ---")
    bun_rows = con.execute(f"""
    WITH base AS (
        SELECT
            m.anio,
            CASE WHEN LPAD(TRIM(CAST(i.CCAA AS VARCHAR)),2,'0') IN ('13','01','12') THEN 'TRAT_3' ELSE 'CTRL_12' END AS reg,
            FLOOR((m.PAR25 - 2500000.0) / 150000.0)::INT AS bin_idx
        FROM read_parquet('{p_m714}', union_by_name=true) m
        INNER JOIN read_parquet('{p_iden}', union_by_name=true) i
            ON m.IDENPER = i.IDENPER AND m.anio = i.anio
        WHERE m.anio IN (2020, 2021, 2022, 2023)
          AND LPAD(TRIM(CAST(i.CCAA AS VARCHAR)),2,'0') IN ({",".join(f"'{c}'" for c in COMUN_15)})
          AND m.PAR25 >= 2500000 AND m.PAR25 < 5500000
    ),
    tot AS (
        SELECT anio, reg, COUNT(*) AS n_tot FROM base GROUP BY 1, 2
    )
    SELECT
        b.anio, b.reg, b.bin_idx,
        ROUND(2.5 + b.bin_idx * 0.15, 2) AS desde_M,
        ROUND(2.5 + (b.bin_idx + 1) * 0.15, 2) AS hasta_M,
        COUNT(*) AS n_bin,
        ROUND(100.0 * COUNT(*) / t.n_tot, 3) AS pct_bin
    FROM base b
    INNER JOIN tot t ON b.anio = t.anio AND b.reg = t.reg
    GROUP BY 1, 2, 3, 4, 5, t.n_tot
    ORDER BY 2, 1, 3
    """).fetchall()

    bun_out = []
    for a, reg, bi, dM, hM, nb, pb in bun_rows:
        assert nb >= MIN_N_CELDA, f"Celda bunching < {MIN_N_CELDA}: {a} {reg} {dM}-{hM}: {nb}"
        bun_out.append({"anio": a, "region": reg, "bin_idx": bi, "desde_M": dM, "hasta_M": hM, "n_bin": nb, "pct_bin": pb})
    with OUT_BUN.open("w", newline="", encoding="utf-8") as fh:
        wcsv = csv.DictWriter(fh, fieldnames=list(bun_out[0].keys()))
        wcsv.writeheader()
        wcsv.writerows(bun_out)

    # Resumen compacto de densidad justo debajo [3,1-3,7M) vs justo encima [3,7-4,3M)
    for reg in ("TRAT_3", "CTRL_12"):
        line = []
        for a in (2020, 2021, 2022, 2023):
            b_lo = sum(r["pct_bin"] for r in bun_out if r["region"] == reg and r["anio"] == a and 3.10 <= r["desde_M"] < 3.69)
            b_hi = sum(r["pct_bin"] for r in bun_out if r["region"] == reg and r["anio"] == a and 3.70 <= r["desde_M"] < 4.29)
            ratio = b_lo / b_hi if b_hi > 0 else 0.0
            line.append(f"{a}: {b_lo:.1f}%/{b_hi:.1f}% (ratio={ratio:.2f})")
        print(f"  {reg:<7} [3.1-3.7M]/[3.7-4.3M] -> " + " | ".join(line))
    return mec_rows


# --------------------------------------------------------------------------- C. Elasticidad estructural + fugas recaudatorias
def modulo_c_elasticidad_y_fugas(con: duckdb.DuckDBPyConnection):
    print("\n" + "=" * 95)
    print("C. ELASTICIDAD ESTRUCTURAL (GRUBER-SAEZ CON motor/ip.py) Y CONTABILIDAD DE FUGAS ITSGF")
    print("=" * 95)

    ccaa_map = {c: i for i, c in enumerate(COMUN_15)}

    # 1) Simular para cada individuo de la cohorte fija (BI_2020 >= 1.5M) su choque mecánico de tipo marginal
    #    y tipo medio usando motor/ip.py sobre sus datos FIJOS de 2020 (instrumento simulado puro!).
    base_ind = con.execute("""
    SELECT
        c.IDENPER, c.ccaa_2021, c.peso_2021, c.bi_2020,
        COALESCE(m20.PAR30, 0.0) AS par30_20,
        COALESCE(m20.PAR32, 0.0) AS par32_20,
        COALESCE(m20.PAR33, 0.0) AS par33_20,
        COALESCE(m20.PAR34, 0.0) AS par34_20,
        COALESCE(m20.PAR35, 0.0) AS par35_20,
        COALESCE(m20.PAR29, 0.0) AS par29_20,
        COALESCE(m20.PAR36, 0.0) AS par36_20,
        COALESCE(m20.PAR38, 0.0) AS par38_20
    FROM cohorte_base c
    INNER JOIN read_parquet('C:/data/ief_microdatos/parquet/6_m714/6_m714_2020.parquet') m20
        ON c.IDENPER = m20.IDENPER
    WHERE c.bi_2020 >= 1500000
    """).fetchall()

    reg_cache = {(cc, a): ip.regimen(cc, a) for cc in ip.CCAA_REGIMEN_COMUN for a in (2021, 2022, 2023)}
    shocks = {}  # IDENPER -> (d_ln1m_stat, d_tau_stat, d_ln1m_eff, d_tau_eff, d_atr_eff)

    delta_bi = 10_000.0
    for row in base_ind:
        iden, cc_cod, w21, bi20, p30, p32, p33, p34, p35, p29, p36, p38 = row
        ccaa = IEF_A_CCAA[cc_cod]

        # (i) Tipo marginal estatutario (sin límite conjunto): depende solo de CCAA_2021 y BI_2020
        c0_s = ip.Contribuyente(bi20)
        c1_s = ip.Contribuyente(bi20 + delta_bi)
        l21_0 = ip.liquidar(c0_s, ccaa, 2021, regimen_override=reg_cache[(ccaa, 2021)])
        l21_1 = ip.liquidar(c1_s, ccaa, 2021, regimen_override=reg_cache[(ccaa, 2021)])
        l22_0 = ip.liquidar(c0_s, ccaa, 2022, regimen_override=reg_cache[(ccaa, 2022)])
        l22_1 = ip.liquidar(c1_s, ccaa, 2022, regimen_override=reg_cache[(ccaa, 2022)])
        tau21_s = (l21_1.total - l21_0.total) / delta_bi
        tau22_s = (l22_1.total - l22_0.total) / delta_bi

        # (ii) Tipo marginal efectivo con límite conjunto de 2020 (manteniendo IRPF 2020 fijo)
        tiene_lim = (p33 > 0.0) or (p30 > 0.0) or (p34 > 0.0)
        if tiene_lim:
            bi_irpf = (p33 / 0.6) if p33 > 0.0 else max(0.0, p30 - p32)
            c_irpf = max(0.0, p34 - p35)
            fnp = max(0.0, min(1.0, 1.0 - p36 / p29)) if (p29 > 0.0 and 0.0 < p36 <= p29 + 1.0) else 0.0
        else:
            bi_irpf = c_irpf = None
            fnp = 0.0
        c0_e = ip.Contribuyente(bi20, bi_irpf, c_irpf, fnp)
        c1_e = ip.Contribuyente(bi20 + delta_bi, bi_irpf, c_irpf, fnp)
        e21_0 = ip.liquidar(c0_e, ccaa, 2021, regimen_override=reg_cache[(ccaa, 2021)])
        e21_1 = ip.liquidar(c1_e, ccaa, 2021, regimen_override=reg_cache[(ccaa, 2021)])
        e22_0 = ip.liquidar(c0_e, ccaa, 2022, regimen_override=reg_cache[(ccaa, 2022)])
        e22_1 = ip.liquidar(c1_e, ccaa, 2022, regimen_override=reg_cache[(ccaa, 2022)])
        tau21_e = (e21_1.total - e21_0.total) / delta_bi
        tau22_e = (e22_1.total - e22_0.total) / delta_bi
        atr21_e = e21_0.total / bi20
        atr22_e = e22_0.total / bi20

        d_tau_s = tau22_s - tau21_s
        d_ln1m_s = float(np.log(1.0 - tau22_s) - np.log(1.0 - tau21_s))
        d_tau_e = tau22_e - tau21_e
        d_ln1m_e = float(np.log(1.0 - tau22_e) - np.log(1.0 - tau21_e))
        d_atr_e = atr22_e - atr21_e
        shocks[iden] = (d_ln1m_s, d_tau_s, d_ln1m_e, d_tau_e, d_atr_e)

    # Regresión de elasticidad continua (2016-2023, ref=2021):
    #   ln(BI_it) = alpha_i + gamma_{c,t} + delta_{bin_BI20,t} + sum_{k!=2021} eps_k * 1[t=k] * Delta_ln(1 - tau_i) + u_it
    # Con 6 tramos de BI_2020 ([1.5-2.1, 2.1-3.0, 3.0-3.7, 3.7-6.0, 6.0-11.4, >11.4 M€]) × Año!
    panel_el = con.execute("""
    SELECT
        p.IDENPER, p.anio, p.ccaa_2021, p.peso_2021, p.bi_2020,
        LN(1.0 + GREATEST(0.0, p.par25)) AS log_bi,
        CASE
            WHEN p.bi_2020 < 2100000 THEN 0
            WHEN p.bi_2020 < 3000000 THEN 1
            WHEN p.bi_2020 < 3700000 THEN 2
            WHEN p.bi_2020 < 6048000 THEN 3
            WHEN p.bi_2020 < 11396000 THEN 4
            ELSE 5
        END AS wbin,
        f.bal_18_23
    FROM panel_cohorte p
    INNER JOIN cohorte_feats f ON p.IDENPER = f.IDENPER
    WHERE p.bi_2020 >= 2100000
      AND p.declara_m714 = 1 AND p.par25 > 0
      AND p.ccaa_2021 NOT IN ('01', '12')
    """).fetchall()

    # Incluir también versión 15 CCAA completas (con AND y GAL)
    panel_el_all = con.execute("""
    SELECT
        p.IDENPER, p.anio, p.ccaa_2021, p.peso_2021, p.bi_2020,
        LN(1.0 + GREATEST(0.0, p.par25)) AS log_bi,
        CASE
            WHEN p.bi_2020 < 2100000 THEN 0
            WHEN p.bi_2020 < 3000000 THEN 1
            WHEN p.bi_2020 < 3700000 THEN 2
            WHEN p.bi_2020 < 6048000 THEN 3
            WHEN p.bi_2020 < 11396000 THEN 4
            ELSE 5
        END AS wbin,
        f.bal_18_23
    FROM panel_cohorte p
    INNER JOIN cohorte_feats f ON p.IDENPER = f.IDENPER
    WHERE p.bi_2020 >= 2100000
      AND p.declara_m714 = 1 AND p.par25 > 0
    """).fetchall()

    ela_out = []

    def _estimar_elasticidad(etiqueta: str, data_rows, idx_shock: int, usar_pesos: bool, solo_bal: bool = False):
        anios_l = list(range(2018, 2024)) if solo_bal else list(range(2016, 2024))
        ev_years = [a for a in anios_l if a != 2021]
        sub = [r for r in data_rows if r[0] in shocks and r[1] >= anios_l[0] and (not solo_bal or r[7] == 1)]
        ids = np.array([r[0] for r in sub], dtype=np.int64)
        an = np.array([r[1] for r in sub], dtype=np.int32)
        cc = np.array([ccaa_map[r[2]] for r in sub], dtype=np.int32)
        w = np.array([min(r[3], 20.0) if usar_pesos else 1.0 for r in sub], dtype=np.float64)
        y = np.array([r[5] for r in sub], dtype=np.float64)
        wb = np.array([r[6] for r in sub], dtype=np.int32)
        sh = np.array([shocks[r[0]][idx_shock] for r in sub], dtype=np.float64)

        cols = []
        # Regresores de interés: 1[t=k] * shock_i
        for k in ev_years:
            cols.append(np.where(an == k, sh, 0.0))
        # Controles: CCAA×Año y WealthBin×Año
        for c in np.unique(cc):
            for k in ev_years:
                cols.append(((an == k) & (cc == c)).astype(np.float64))
        for b in np.unique(wb):
            for k in ev_years:
                cols.append(((an == k) & (wb == b)).astype(np.float64))
        X = np.column_stack(cols)
        res = fe_ols_cluster(ids, y, X, w=w, k_interest=len(ev_years))
        n_pre = sum(1 for a in ev_years if a < 2021)
        pre_F, pre_p = pretrend_wald_p(res, n_pre)
        i22, i23 = ev_years.index(2022), ev_years.index(2023)
        print(
            f"  {etiqueta:<42} G={res['G']:>5,} | pre_p={pre_p:.3f} | "
            f"2022: {res['coef'][i22]:+.2f} ({res['se'][i22]:.2f}, p={res['p'][i22]:.4f}) | "
            f"2023: {res['coef'][i23]:+.2f} ({res['se'][i23]:.2f}, p={res['p'][i23]:.4f})"
        )
        for j, k in enumerate(ev_years):
            ela_out.append({
                "bloque": "elasticidad", "especificacion": etiqueta, "anio": k,
                "valor": round(float(res["coef"][j]), 4), "se": round(float(res["se"][j]), 4),
                "p": round(float(res["p"][j]), 4), "pre_p": round(float(pre_p), 4),
                "N_obs": res["N"], "G_indiv": res["G"],
            })

    print("\n--- Elasticidad neta-de-impuesto eps = d ln(BI) / d ln(1 - tau) y semi-elasticidad d ln(BI) / d(tau en pp) ---")
    # idx_shock: 0=d_ln1m_stat, 1=d_tau_stat (decimal, luego /100 = pp), 2=d_ln1m_eff, 3=d_tau_eff, 4=d_atr_eff
    _estimar_elasticidad("eps_net_of_tax_STAT (MAD+12ctrl, unw)", panel_el, 0, False, False)
    _estimar_elasticidad("eps_net_of_tax_STAT (MAD+12ctrl, bal18)", panel_el, 0, False, True)
    _estimar_elasticidad("eps_net_of_tax_STAT (15 CCAA, unw)", panel_el_all, 0, False, False)
    _estimar_elasticidad("eps_net_of_tax_STAT (15 CCAA, win20)", panel_el_all, 0, True, False)
    _estimar_elasticidad("eps_net_of_tax_EFF_CAP (MAD+12ctrl, unw)", panel_el, 2, False, False)
    _estimar_elasticidad("eps_net_of_tax_EFF_CAP (15 CCAA, unw)", panel_el_all, 2, False, False)
    # Semi-elasticidad respecto al tipo medio efectivo (en decimales: coef = % caída por +100 pp; coef/100 = % caída por +1 pp)
    _estimar_elasticidad("semi_elas_ATR_EFF (MAD+12ctrl, unw)", panel_el, 4, False, False)

    # 2) Contabilidad de fugas recaudatorias del ITSGF en 2022 y 2023 (cohorte fija MAD+AND+GAL con BI_2020 >= 3.7M)
    #    Compara recaudación mecánica (aplicando ley 2022/2023 sobre base contrafactual crecida como el control)
    #    frente a recaudación efectiva observada (simulando IP+ITSGF con las bases e IRPF reales de 2022 y 2023).
    print("\n--- Contabilidad de fugas recaudatorias (cohorte fija MAD+AND+GAL, BI_2020 >= 3,7 M€, ponderado M€) ---")
    # Paso 1: tasas de crecimiento contrafactuales 2021->2022 y 2021->2023 en las 12 CCAA de control (>= 3.7M)
    g_ctrl = con.execute("""
    WITH x AS (
        SELECT
            anio,
            SUM(peso_2021 * par25) AS w_bi
        FROM panel_cohorte
        WHERE tratada_3 = 0 AND expuesto_2020 = 1 AND declara_m714 = 1 AND anio IN (2021, 2022, 2023)
        GROUP BY 1
    )
    SELECT anio, w_bi FROM x ORDER BY 1
    """).fetchall()
    w_bi_ctrl = {a: v for a, v in g_ctrl}
    g22 = w_bi_ctrl[2022] / w_bi_ctrl[2021]
    g23 = w_bi_ctrl[2023] / w_bi_ctrl[2021]
    print(f"  Crecimiento contrafactual de BI en 12 CCAA control (>=3,7M): 2021->2022 = {(g22-1)*100:+.2f}%, 2021->2023 = {(g23-1)*100:+.2f}%")

    # Paso 2: para cada individuo en MAD/AND/GAL (expuesto_2020 = 1, presente en 2021 y vivo en 2022/2023),
    #         simular recaudación IP+ITSGF bajo 4 escenarios contables en 2022 y 2023:
    #         (S0) Mecánico puro (BI_2021 * g_ctrl, IRPF_2021 * g_ctrl, ley t, en CCAA_2021)
    #         (S1) Solo caída de BI (BI real t, IRPF_2021 * g_ctrl, ley t) -> mide fuga por base imponible (emp. fam. + donac.)
    #         (S2) BI real t + IRPF/límite real t (ley t, en CCAA_2021) -> diferencia S1-S2 mide fuga adicional por límite conjunto
    #         (S3) Real completo con residencia real CCAA_t -> diferencia S2-S3 mide efecto neto de migración post-reforma
    fugas_rows = con.execute("""
    WITH m_all AS (
        SELECT IDENPER, anio,
               COALESCE(PAR25,0) AS bi, COALESCE(PAR29,0) AS p29,
               COALESCE(PAR30,0) AS p30, COALESCE(PAR32,0) AS p32, COALESCE(PAR33,0) AS p33,
               COALESCE(PAR34,0) AS p34, COALESCE(PAR35,0) AS p35, COALESCE(PAR36,0) AS p36
        FROM read_parquet('C:/data/ief_microdatos/parquet/6_m714/6_m714_*.parquet', union_by_name=true)
        WHERE anio IN (2021, 2022, 2023)
          AND IDENPER IN (SELECT IDENPER FROM cohorte_base WHERE tratada_3 = 1 AND expuesto_2020 = 1)
    ),
    id_all AS (
        SELECT IDENPER, anio, LPAD(TRIM(CAST(CCAA AS VARCHAR)),2,'0') AS cc_t
        FROM read_parquet('C:/data/ief_microdatos/parquet/1_iden/1_iden_*.parquet', union_by_name=true)
        WHERE anio IN (2022, 2023)
          AND IDENPER IN (SELECT IDENPER FROM cohorte_base WHERE tratada_3 = 1 AND expuesto_2020 = 1)
    )
    SELECT
        c.IDENPER, c.ccaa_2021, c.peso_2021, c.anio_def,
        m21.bi, m21.p29, m21.p30, m21.p32, m21.p33, m21.p34, m21.p35, m21.p36,
        m22.bi, m22.p29, m22.p30, m22.p32, m22.p33, m22.p34, m22.p35, m22.p36, i22.cc_t,
        m23.bi, m23.p29, m23.p30, m23.p32, m23.p33, m23.p34, m23.p35, m23.p36, i23.cc_t
    FROM cohorte_base c
    INNER JOIN m_all m21 ON c.IDENPER = m21.IDENPER AND m21.anio = 2021
    LEFT JOIN m_all m22 ON c.IDENPER = m22.IDENPER AND m22.anio = 2022
    LEFT JOIN id_all i22 ON c.IDENPER = i22.IDENPER AND i22.anio = 2022
    LEFT JOIN m_all m23 ON c.IDENPER = m23.IDENPER AND m23.anio = 2023
    LEFT JOIN id_all i23 ON c.IDENPER = i23.IDENPER AND i23.anio = 2023
    WHERE c.tratada_3 = 1 AND c.expuesto_2020 = 1 AND m21.bi > 0
    """).fetchall()

    def _irpf_tuple(p29, p30, p32, p33, p34, p35, p36, escala=1.0):
        tiene = (p33 > 0.0) or (p30 > 0.0) or (p34 > 0.0)
        if not tiene:
            return None, None, 0.0
        bi_i = ((p33 / 0.6) if p33 > 0.0 else max(0.0, p30 - p32)) * escala
        cu_i = max(0.0, p34 - p35) * escala
        fnp = max(0.0, min(1.0, 1.0 - p36 / p29)) if (p29 > 0.0 and 0.0 < p36 <= p29 + 1.0) else 0.0
        return bi_i, cu_i, fnp

    for anio_t, g_t, off in [(2022, g22, 12), (2023, g23, 21)]:
        # Acumuladores ponderados (M€): solo MAD y total 3 CCAA
        for sub_lbl, filtro_cc in [("MAD", {"13"}), ("TRAT_3", {"13", "01", "12"})]:
            s0 = s1 = s2 = s3 = 0.0
            n_vivos = 0
            for r in fugas_rows:
                cc21 = r[1]
                if cc21 not in filtro_cc:
                    continue
                if r[3] <= anio_t:  # fallecido
                    continue
                bi_t = r[off]
                cc_t = r[off + 8]
                if bi_t is None or bi_t <= 0 or cc_t not in IEF_A_CCAA:
                    continue
                n_vivos += 1
                w = r[2]
                ccaa21 = IEF_A_CCAA[cc21]
                ccaa_t = IEF_A_CCAA[cc_t]
                # Pre (2021 escalado)
                bi_mech = r[4] * g_t
                ir_bi_m, ir_cu_m, fnp_m = _irpf_tuple(r[5], r[6], r[7], r[8], r[9], r[10], r[11], escala=g_t)
                # Real t
                ir_bi_r, ir_cu_r, fnp_r = _irpf_tuple(r[off+1], r[off+2], r[off+3], r[off+4], r[off+5], r[off+6], r[off+7], escala=1.0)

                # Nota: usamos regla literal GAL 2023 para no distorsionar GAL 2023 con +32% mecánico
                def _liq_tot(bi_v, ir_b, ir_c, fnp_v, ccaa_v):
                    l = ip.liquidar(ip.Contribuyente(bi_v, ir_b, ir_c, fnp_v), ccaa_v, anio_t, regimen_override=reg_cache[(ccaa_v, anio_t)])
                    if ccaa_v == "GAL" and anio_t == 2023:
                        itsgf_p = max(0.0, l.itsgf_tras_limite - 0.5 * l.ip_tras_limite)
                        bon = max(0.0, 0.5 * l.ip_tras_limite - itsgf_p)
                        return max(0.0, l.ip_tras_limite - bon) + max(0.0, l.itsgf_tras_limite - max(0.0, l.ip_tras_limite - bon))
                    return l.total

                t0 = _liq_tot(bi_mech, ir_bi_m, ir_cu_m, fnp_m, ccaa21)
                t1 = _liq_tot(bi_t, ir_bi_m, ir_cu_m, fnp_m, ccaa21)
                t2 = _liq_tot(bi_t, ir_bi_r, ir_cu_r, fnp_r, ccaa21)
                t3 = _liq_tot(bi_t, ir_bi_r, ir_cu_r, fnp_r, ccaa_t)
                s0 += w * t0 / 1e6
                s1 += w * t1 / 1e6
                s2 += w * t2 / 1e6
                s3 += w * t3 / 1e6

            assert n_vivos >= MIN_N_CELDA
            fuga_bi = s1 - s0
            fuga_lim = s2 - s1
            fuga_mig = s3 - s2
            fuga_tot = s3 - s0
            pct_tot = 100.0 * fuga_tot / s0 if s0 > 0 else 0.0
            pct_bi = 100.0 * fuga_bi / s0 if s0 > 0 else 0.0
            pct_lim = 100.0 * fuga_lim / s0 if s0 > 0 else 0.0
            pct_mig = 100.0 * fuga_mig / s0 if s0 > 0 else 0.0
            print(
                f"  {sub_lbl:<6} {anio_t} (N={n_vivos:>4,}): Mecánico={s0:>6.1f}M | Real={s3:>6.1f}M | "
                f"Total={fuga_tot:>+6.1f}M ({pct_tot:>+5.1f}%) = Base:{fuga_bi:>+6.1f}M ({pct_bi:>+5.1f}%) "
                f"+ Límite:{fuga_lim:>+6.1f}M ({pct_lim:>+5.1f}%) + Migración:{fuga_mig:>+5.1f}M ({pct_mig:>+4.1f}%)"
            )
            for comp, val, pct in [
                ("mecanico_M", s0, 100.0), ("real_M", s3, 100.0 + pct_tot),
                ("fuga_total_M", fuga_tot, pct_tot), ("fuga_base_M", fuga_bi, pct_bi),
                ("fuga_limite_M", fuga_lim, pct_lim), ("fuga_migracion_M", fuga_mig, pct_mig),
            ]:
                ela_out.append({
                    "bloque": f"fugas_{sub_lbl}", "especificacion": comp, "anio": anio_t,
                    "valor": round(val, 2), "se": round(pct, 2), "p": "", "pre_p": "",
                    "N_obs": n_vivos, "G_indiv": n_vivos,
                })

    OUT_ELA.parent.mkdir(parents=True, exist_ok=True)
    with OUT_ELA.open("w", newline="", encoding="utf-8") as fh:
        wcsv = csv.DictWriter(fh, fieldnames=list(ela_out[0].keys()))
        wcsv.writeheader()
        wcsv.writerows(ela_out)


def main():
    t0 = time.time()
    con = duckdb.connect()
    print("Cargando cohorte fija pre-reforma...", flush=True)
    crear_panel_cohorte_m714(con)
    modulo_a_movilidad(con)
    modulo_b_mecanismos(con)
    modulo_c_elasticidad_y_fugas(con)
    print(f"\nFase 2 completada en {time.time() - t0:.1f} s.")
    print(f"CSV guardados: {OUT_MOV.name}, {OUT_MEC.name}, {OUT_BUN.name}, {OUT_ELA.name}")


if __name__ == "__main__":
    main()
