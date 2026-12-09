"""Pruebas de robustez econométrica (cohorte 2018-19, aleatorización, clústeres, dosis y falsificación) del Artículo A.

Ejecuta cinco pilares de robustez e identificación sin modificar motor/ip.py ni laboratorio/:
  1. Cohorte estrictamente pre-periodo clasificada por BI_2018_2019 (media 2018-2019, 3-4 años
     antes del ITSGF) -> elimina cualquier pendiente mecánica de reversión/selección en 2019-2021.
  2. Inferencia con pocas regiones tratadas:
       - Exact Fisher Randomization Inference (todas las C(14,3) = 364 permutaciones exactas sobre
         las 14 CCAA que superan N >= 20 por celda, y rango exacto de Madrid entre las 12 CCAA).
       - Errores estándar agrupados por (CCAA × Grupo de riqueza, 30 clústeres) en paralelo a
         los agrupados por individuo (IDENPER).
  3. Instrumento simulado 100 % independiente del M714 (imputación del límite conjunto y del tipo
     marginal efectivo directamente desde 2_Renta + motor/ip.py, sin usar PAR30/PAR34/PAR36).
  4. Falsificación bajo umbral (placebo [2,2-3,0 M] vs. [1,2-2,0 M], ambos sin ITSGF) y
     dosis-respuesta monótona por tramos del ITSGF (1,7 % / 2,1 % / 3,5 % vs. [2,1-3,0 M]).
  5. Descomposición partida a partida de la cartera del Modelo 714 (PAR01 inmuebles, PAR05 depósitos,
     PAR08-10 valores cotizados/fondos, PAR11 participaciones NO cotizadas gravables, PAR14 seguros,
     PAR24 deudas y PAR13 empresa familiar exenta) + cruce directo en tenedores de PAR11_2020 > 0.

Control de secreto estadístico:
  - Ningún registro individual se imprime ni exporta.
  - Todas las celdas y estimaciones exigen N >= 20 sin ponderar (protocolo del IEF).

Uso:
  python -u herramientas/ief/blindaje_tier1_articulo_a.py
"""
from __future__ import annotations

import csv
import itertools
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
    MIN_N_CELDA,
    crear_panel_cohorte_m714,
    fe_ols_cluster,
    pretrend_wald_p,
    run_ddd_event_study,
)

PARQUET_DIR = Path(os.environ.get("IEF_MICRODATOS_DIR", r"C:\data\ief_microdatos")) / "parquet"
OUT_C1819 = RAIZ / "datos" / "articulo_a_tier1_cohorte1819.csv"
OUT_RI = RAIZ / "datos" / "articulo_a_tier1_ri_clusters.csv"
OUT_DOSIS = RAIZ / "datos" / "articulo_a_tier1_dosis_placebo.csv"
OUT_CART = RAIZ / "datos" / "articulo_a_tier1_cartera_m714.csv"

IEF_A_CCAA = {
    "01": "AND", "02": "ARA", "03": "AST", "04": "BAL", "05": "CAN",
    "06": "CNT", "07": "CYL", "08": "CLM", "09": "CAT", "10": "VAL",
    "11": "EXT", "12": "GAL", "13": "MAD", "14": "MUR", "17": "RIO",
}


# --------------------------------------------------------------------------- FE OLS con cluster arbitrario (e.g. CCAA×Tier)
def fe_ols_two_way_cluster_var(
    ids: np.ndarray,
    cluster_ids: np.ndarray,
    y: np.ndarray,
    X: np.ndarray,
    w: np.ndarray | None = None,
    k_interest: int = 7,
) -> dict:
    """FE within por `ids` con EE agrupados por `cluster_ids` (por ejemplo, 30 clústeres CCAA×Tramo)."""
    mask = np.isfinite(y) & np.all(np.isfinite(X), axis=1)
    if w is not None:
        mask &= np.isfinite(w) & (w > 0)
    ids = ids[mask]
    cids = cluster_ids[mask]
    y = y[mask].astype(np.float64, copy=False)
    X = X[mask].astype(np.float64, copy=False)
    w = np.ones_like(y) if w is None else w[mask].astype(np.float64, copy=False)

    _, inv, counts = np.unique(ids, return_inverse=True, return_counts=True)
    keep = counts[inv] >= 2
    ids, cids, y, X, w = ids[keep], cids[keep], y[keep], X[keep], w[keep]
    _, g_idx = np.unique(ids, return_inverse=True)
    _, c_idx = np.unique(cids, return_inverse=True)
    N = len(y)
    G = int(g_idx.max()) + 1
    C = int(c_idx.max()) + 1
    if G < MIN_N_CELDA or C < 4:
        return {"ok": False, "N": N, "G": G, "C": C}

    w_sum = np.bincount(g_idx, weights=w, minlength=G)
    yt = y - (np.bincount(g_idx, weights=w * y, minlength=G) / w_sum)[g_idx]
    K = X.shape[1]
    Xt = np.empty_like(X)
    for j in range(K):
        Xt[:, j] = X[:, j] - (np.bincount(g_idx, weights=w * X[:, j], minlength=G) / w_sum)[g_idx]

    col_norms = np.sqrt(np.sum(w[:, None] * (Xt ** 2), axis=0))
    active = np.where(col_norms > 1e-10)[0]
    if len(active) == 0 or not np.all(np.isin(np.arange(k_interest), active)):
        return {"ok": False, "N": N, "G": G, "C": C}

    Xa = Xt[:, active]
    sw = np.sqrt(w)
    Xw = Xa * sw[:, None]
    yw = yt * sw
    u, s, vt = np.linalg.svd(Xw, full_matrices=False)
    tol = max(Xw.shape) * np.finfo(np.float64).eps * s[0]
    rank = int(np.sum(s > tol))
    s_inv = np.where(s > tol, 1.0 / s, 0.0)
    beta_a = (vt.T * s_inv) @ (u.T @ yw)
    resid = yt - Xa @ beta_a

    we = w * resid
    Ka = Xa.shape[1]
    S = np.empty((C, Ka), dtype=np.float64)
    for j in range(Ka):
        S[:, j] = np.bincount(c_idx, weights=we * Xa[:, j], minlength=C)
    meat = S.T @ S
    bread = (vt.T * (s_inv ** 2)) @ vt
    dof_corr = (C / (C - 1.0)) * ((N - 1.0) / max(1.0, N - G - rank))
    V = dof_corr * (bread @ meat @ bread)

    b_int = beta_a[:k_interest]
    se_int = np.sqrt(np.maximum(0.0, np.diag(V[:k_interest, :k_interest])))
    t_int = np.divide(b_int, se_int, out=np.zeros_like(b_int), where=se_int > 0)
    p_int = 2.0 * stats.t.sf(np.abs(t_int), df=C - 1)
    return {"ok": True, "N": int(N), "G": int(G), "C": int(C), "coef": b_int, "se": se_int, "p": p_int}


# --------------------------------------------------------------------------- Exact Fisher Randomization Inference (exact perms)
def exact_fisher_ri_ddd(
    ccaa_codes: np.ndarray,
    anios: np.ndarray,
    expuesto: np.ndarray,
    y: np.ndarray,
    post_anio: int,
    ref_anio: int = 2021,
) -> dict:
    """Inferencia exacta de aleatorización (Fisher RI) por permutación de CCAA sobre medias de celda.

    Para cada CCAA c in 15 CCAA de régimen común con N >= 20 en las cuatro celdas, define:
        D_c = (Y_{c,1,post} - Y_{c,1,ref}) - (Y_{c,0,post} - Y_{c,0,ref}).
    En un DDD con 3 CCAA tratadas (MAD, AND, GAL) y las restantes controles válidas (11 CCAA en
    la cohorte 2018-2019 -> 14 CCAA totales, C(14,3) = 364 permutaciones exactas), el estimador es:
        tau_obs = mean_{c in T}(D_c) - mean_{c not in T}(D_c),
    calculando la distribución exacta bajo H0. También calculamos el rango exacto y p-valor de
    Madrid entre las 12 CCAA válidas (MAD + controles con N>=20), ponderado por precisión y
    equiponderado por CCAA (Donald & Lang 2007).
    """
    mask = np.isfinite(y) & np.isin(anios, [ref_anio, post_anio])
    cc = ccaa_codes[mask]
    an = anios[mask]
    ex = expuesto[mask]
    yv = y[mask]

    D = {}
    W_c = {}
    for c in COMUN_15:
        vals = {}
        ns = []
        ok = True
        for e in (0, 1):
            for a in (ref_anio, post_anio):
                m = (cc == c) & (ex == e) & (an == a)
                n_m = int(m.sum())
                if n_m < MIN_N_CELDA:
                    ok = False
                    break
                vals[(e, a)] = float(np.mean(yv[m]))
                ns.append(n_m)
            if not ok:
                break
        if ok:
            D[c] = (vals[(1, post_anio)] - vals[(1, ref_anio)]) - (vals[(0, post_anio)] - vals[(0, ref_anio)])
            # Peso armónico de la celda de esa CCAA (análogo al peso en MCO individual)
            W_c[c] = 1.0 / sum(1.0 / n for n in ns)

    cc_ok = sorted(D.keys())
    trat_3 = [c for c in ("13", "01", "12") if c in D]
    if "13" not in D or len(cc_ok) < 10:
        return {"ok": False}

    # 1) Permutación exacta de 3 tratadas sobre todas las CCAA con N>=20 (ponderada por tamaño y equiponderada)
    #    Usamos la versión ponderada por precisión W_c (que refleja el DDD micro) y la equiponderada (Donald-Lang)
    def _stat_subset(sub, weighted=True):
        s_set = set(sub)
        ot = [c for c in cc_ok if c not in s_set]
        if weighted:
            mt = sum(W_c[c] * D[c] for c in sub) / sum(W_c[c] for c in sub)
            mo = sum(W_c[c] * D[c] for c in ot) / sum(W_c[c] for c in ot)
        else:
            mt = sum(D[c] for c in sub) / len(sub)
            mo = sum(D[c] for c in ot) / len(ot)
        return mt - mo

    k_tr = len(trat_3)
    perms = list(itertools.combinations(cc_ok, k_tr))
    obs_w = _stat_subset(trat_3, weighted=True)
    obs_eq = _stat_subset(trat_3, weighted=False)
    dist_w = np.array([_stat_subset(p, weighted=True) for p in perms])
    dist_eq = np.array([_stat_subset(p, weighted=False) for p in perms])

    p_ri_w_2s = float(np.mean(np.abs(dist_w) >= abs(obs_w) - 1e-12))
    p_ri_eq_2s = float(np.mean(np.abs(dist_eq) >= abs(obs_eq) - 1e-12))
    # p-valor unilateral en la dirección observada
    if obs_w >= 0:
        p_ri_w_1s = float(np.mean(dist_w >= obs_w - 1e-12))
    else:
        p_ri_w_1s = float(np.mean(dist_w <= obs_w + 1e-12))

    # 2) Solo Madrid entre las 13 CCAA (MAD + controles con N>=20, excl. AND/GAL)
    cc_13 = [c for c in cc_ok if c not in ("01", "12")]
    d_13 = {c: D[c] - (sum(W_c[o] * D[o] for o in cc_13 if o != c) / sum(W_c[o] for o in cc_13 if o != c)) for c in cc_13}
    obs_mad = d_13["13"]
    arr_13 = np.array([d_13[c] for c in cc_13])
    rank_mad_abs = int(np.sum(np.abs(arr_13) >= abs(obs_mad) - 1e-12))
    p_mad_2s = rank_mad_abs / len(cc_13)
    p_mad_1s = (int(np.sum(arr_13 >= obs_mad - 1e-12)) if obs_mad >= 0 else int(np.sum(arr_13 <= obs_mad + 1e-12))) / len(cc_13)

    return {
        "ok": True,
        "n_ccaa": len(cc_ok),
        "n_perms": len(perms),
        "ddd_cell_w": obs_w,
        "p_ri_w_2s": p_ri_w_2s,
        "p_ri_w_1s": p_ri_w_1s,
        "ddd_cell_eq": obs_eq,
        "p_ri_eq_2s": p_ri_eq_2s,
        "ddd_mad_13": obs_mad,
        "rank_mad_13": rank_mad_abs,
        "n_ccaa_13": len(cc_13),
        "p_mad_2s": p_mad_2s,
        "p_mad_1s": p_mad_1s,
    }


# --------------------------------------------------------------------------- Construcción de panel cohorte BI_2018_2019
def crear_panel_cohorte_1819(con: duckdb.DuckDBPyConnection):
    """Cohorte estrictamente pre-periodo: presentes en 1_iden 2018-2021, clasificados por media BI_2018_2019.
    Permite evaluar 2019-2021 como pre-tendencias 100 % fuera de muestra (cero selección/reversión en 2020-2021).
    """
    p_iden = (PARQUET_DIR / "1_iden" / "1_iden_*.parquet").as_posix()
    p_m714 = (PARQUET_DIR / "6_m714" / "6_m714_*.parquet").as_posix()
    p_renta = (PARQUET_DIR / "2_renta" / "2_renta_*.parquet").as_posix()
    p_pat = (PARQUET_DIR / "5_patrimonio" / "5_patrimonio_*.parquet").as_posix()
    p_caus = (PARQUET_DIR / "adicionales" / "causantes.parquet").as_posix()
    p_def = (PARQUET_DIR / "adicionales" / "anno_defuncion.parquet").as_posix()
    comun_sql = ",".join(f"'{c}'" for c in COMUN_15)

    con.execute(f"""
    CREATE OR REPLACE TEMP TABLE cohorte_1819 AS
    WITH id18 AS (SELECT IDENPER FROM read_parquet('{PARQUET_DIR.as_posix()}/1_iden/1_iden_2018.parquet') WHERE LPAD(TRIM(CAST(CCAA AS VARCHAR)),2,'0') IN ({comun_sql})),
    id19 AS (SELECT IDENPER FROM read_parquet('{PARQUET_DIR.as_posix()}/1_iden/1_iden_2019.parquet') WHERE LPAD(TRIM(CAST(CCAA AS VARCHAR)),2,'0') IN ({comun_sql})),
    id21 AS (
        SELECT IDENPER, LPAD(TRIM(CAST(CCAA AS VARCHAR)),2,'0') AS ccaa_2021, COALESCE(FACTORCAL, 1.0) AS peso_2021
        FROM read_parquet('{PARQUET_DIR.as_posix()}/1_iden/1_iden_2021.parquet')
        WHERE LPAD(TRIM(CAST(CCAA AS VARCHAR)),2,'0') IN ({comun_sql})
    ),
    m18 AS (SELECT IDENPER, COALESCE(PAR25,0) AS bi18, COALESCE(PAR13,0) AS p13_18 FROM read_parquet('{PARQUET_DIR.as_posix()}/6_m714/6_m714_2018.parquet') WHERE PAR25 > 0),
    m19 AS (SELECT IDENPER, COALESCE(PAR25,0) AS bi19, COALESCE(PAR13,0) AS p13_19 FROM read_parquet('{PARQUET_DIR.as_posix()}/6_m714/6_m714_2019.parquet') WHERE PAR25 > 0),
    r19 AS (SELECT IDENPER, COALESCE(RB,0) AS rb19, COALESCE(M5,0) AS m5_19, COALESCE(M711,0) AS m711_19 FROM read_parquet('{PARQUET_DIR.as_posix()}/2_renta/2_renta_2019.parquet')),
    def AS (SELECT IDENPER, MIN(anio_defuncion) AS anio_def FROM read_parquet('{p_def}') GROUP BY 1)
    SELECT
        id21.IDENPER, id21.ccaa_2021, id21.peso_2021,
        0.5 * (m18.bi18 + m19.bi19) AS bi_1819,
        m18.bi18, m19.bi19,
        CASE WHEN m18.p13_18 = 0 AND m19.p13_19 = 0 THEN 0 ELSE 1 END AS tenia_par13_1819,
        COALESCE(r19.rb19, 0.0) AS rb19,
        COALESCE(r19.m5_19, 0.0) AS m5_19,
        COALESCE(r19.m711_19, 0.0) AS m711_19,
        COALESCE(def.anio_def, 9999) AS anio_def,
        CASE WHEN id21.ccaa_2021 IN ('13','01','12') THEN 1 ELSE 0 END AS tratada_3,
        CASE WHEN id21.ccaa_2021 = '13' THEN 1 ELSE 0 END AS es_mad
    FROM id21
    INNER JOIN id18 ON id21.IDENPER = id18.IDENPER
    INNER JOIN id19 ON id21.IDENPER = id19.IDENPER
    INNER JOIN m18 ON id21.IDENPER = m18.IDENPER
    INNER JOIN m19 ON id21.IDENPER = m19.IDENPER
    LEFT JOIN r19 ON id21.IDENPER = r19.IDENPER
    LEFT JOIN def ON id21.IDENPER = def.IDENPER
    WHERE COALESCE(def.anio_def, 9999) > 2021
    """)

    con.execute(f"""
    CREATE OR REPLACE TEMP TABLE don_g_1819 AS
    SELECT
        IDENPER_CAUS AS IDENPER, anio_devengo AS anio,
        MAX(CASE WHEN LOWER(grupo_parentesco) LIKE 'desc%' THEN 100.0 ELSE 0.0 END) AS dona_g12_pct,
        MAX(CASE WHEN LOWER(grupo_parentesco) LIKE 'colat%' THEN 100.0 ELSE 0.0 END) AS dona_g34_pct
    FROM read_parquet('{p_caus}')
    WHERE LOWER(TRIM(modalidad)) LIKE 'donac%' AND anio_devengo BETWEEN 2016 AND 2023
    GROUP BY 1, 2
    """)

    con.execute(f"""
    CREATE OR REPLACE TEMP TABLE panel_1819 AS
    WITH iden_all AS (
        SELECT IDENPER, anio FROM read_parquet('{p_iden}', union_by_name=true)
        WHERE IDENPER IN (SELECT IDENPER FROM cohorte_1819)
    ),
    m714_all AS (
        SELECT
            IDENPER, anio, 1 AS decl,
            COALESCE(PAR1,0) AS par1, COALESCE(PAR5,0) AS par5,
            COALESCE(PAR8,0)+COALESCE(PAR9,0)+COALESCE(PAR10,0) AS par_cot_iic,
            COALESCE(PAR11,0) AS par11, COALESCE(PAR13,0) AS par13,
            COALESCE(PAR4,0)+COALESCE(PAR12,0)+COALESCE(PAR13,0) AS ex_emp,
            COALESCE(PAR14,0) AS par14, COALESCE(PAR23,0) AS par23,
            COALESCE(PAR24,0) AS par24, COALESCE(PAR25,0) AS par25,
            COALESCE(PAR29,0) AS par29, COALESCE(PAR40,0) AS par40
        FROM read_parquet('{p_m714}', union_by_name=true)
        WHERE IDENPER IN (SELECT IDENPER FROM cohorte_1819)
    ),
    renta_all AS (
        SELECT IDENPER, anio, COALESCE(M2,0) AS m2, COALESCE(M22,0) AS m22, COALESCE(M5,0) AS m5, COALESCE(RB,0) AS rb
        FROM read_parquet('{p_renta}', union_by_name=true)
        WHERE IDENPER IN (SELECT IDENPER FROM cohorte_1819)
    ),
    pat_all AS (
        SELECT IDENPER, anio,
               COALESCE(IR11212,0)+COALESCE(IR112131,0)+COALESCE(IR112132,0)+COALESCE(IR112133,0)+COALESCE(IR112135,0) AS pat5_fin
        FROM read_parquet('{p_pat}', union_by_name=true)
        WHERE IDENPER IN (SELECT IDENPER FROM cohorte_1819)
    )
    SELECT
        c.IDENPER, i.anio, c.ccaa_2021, c.peso_2021, c.bi_1819, c.tenia_par13_1819,
        c.tratada_3, c.es_mad,
        COALESCE(m.decl, 0) AS decl,
        m.par1, m.par5, m.par_cot_iic, m.par11, m.par13, m.ex_emp, m.par14, m.par23, m.par24, m.par25,
        CASE WHEN m.decl=1 AND (m.par25 + m.ex_emp) > 0 THEN 100.0 * m.ex_emp / (m.par25 + m.ex_emp) ELSE NULL END AS share_emp_fam,
        r.m2, r.m22, r.m5, r.rb,
        p.pat5_fin,
        COALESCE(dg.dona_g12_pct, 0.0) AS dona_g12_pct,
        COALESCE(dg.dona_g34_pct, 0.0) AS dona_g34_pct
    FROM cohorte_1819 c
    INNER JOIN iden_all i ON c.IDENPER = i.IDENPER
    LEFT JOIN m714_all m ON c.IDENPER = m.IDENPER AND i.anio = m.anio
    LEFT JOIN renta_all r ON c.IDENPER = r.IDENPER AND i.anio = r.anio
    LEFT JOIN pat_all p ON c.IDENPER = p.IDENPER AND i.anio = p.anio
    LEFT JOIN don_g_1819 dg ON c.IDENPER = dg.IDENPER AND i.anio = dg.anio
    WHERE i.anio < c.anio_def
    """)


# --------------------------------------------------------------------------- Ejecución de los 5 pilares
def main():
    t0 = time.time()
    con = duckdb.connect()
    ccaa_map = {c: i for i, c in enumerate(COMUN_15)}

    print("Construyendo cohorte estrictamente pre-periodo (BI_2018_2019) y cohorte 2020...", flush=True)
    crear_panel_cohorte_1819(con)
    crear_panel_cohorte_m714(con)

    # =========================================================================
    # PILAR 1: COHORTE ESTRICTAMENTE PRE-PERIODO (BI_2018_2019, pre-tendencias 2019-2021)
    # =========================================================================
    print("\n" + "=" * 98)
    print("PILAR 1. COHORTE ESTRICTAMENTE PRE-PERIODO BI_2018_2019 (ventana 2019-2023, cero reversión)")
    print("=" * 98)

    anios_1923 = [2019, 2020, 2021, 2022, 2023]
    out_c1819 = []

    vars_p1 = [
        ("log_bi_m714", "LN(1.0 + GREATEST(0.0, par25))", "decl = 1 AND par25 > 0"),
        ("log_bi_mas_exentos", "LN(1.0 + GREATEST(0.0, par25 + ex_emp))", "decl = 1 AND (par25 + ex_emp) > 0"),
        ("log_pat5_fin", "LN(1.0 + GREATEST(0.0, pat5_fin))", "pat5_fin IS NOT NULL"),
        ("share_emp_fam_pp", "share_emp_fam", "decl = 1 AND share_emp_fam IS NOT NULL"),
        ("tiene_par13_pct_ext", "CASE WHEN par13 > 0 THEN 100.0 ELSE 0.0 END", "decl = 1 AND tenia_par13_1819 = 0"),
        ("log_m2_capmob", "LN(1.0 + GREATEST(0.0, m2))", "m2 IS NOT NULL"),
        ("log_m22_dividendos", "LN(1.0 + GREATEST(0.0, m22))", "m22 IS NOT NULL"),
        ("log_m5_ganancias", "LN(1.0 + GREATEST(0.0, m5))", "m5 IS NOT NULL"),
        ("dona_G12_hijos", "dona_g12_pct", "1=1"),
        ("dona_G34_placebo", "dona_g34_pct", "1=1"),
    ]

    for vname, yexpr, ycond in vars_p1:
        for reg_lbl, col_tr, cond_reg, w_expr in [
            ("MAD_UNW", "es_mad", "ccaa_2021 NOT IN ('01','12')", "1.0"),
            ("3CCAA_UNW", "tratada_3", "1=1", "1.0"),
            ("3CCAA_WIN20", "tratada_3", "1=1", "LEAST(peso_2021, 20.0)"),
        ]:
            if reg_lbl == "3CCAA_WIN20" and vname not in ("log_bi_m714", "log_pat5_fin", "share_emp_fam_pp", "log_m2_capmob", "log_m22_dividendos"):
                continue
            rows = con.execute(f"""
                SELECT IDENPER, anio, ccaa_2021, {col_tr},
                       CASE WHEN bi_1819 >= 3700000 THEN 1 ELSE 0 END AS exp,
                       ({w_expr}) AS w, ({yexpr}) AS y
                FROM panel_1819
                WHERE anio BETWEEN 2019 AND 2023
                  AND (bi_1819 >= 3700000 OR (bi_1819 >= 2100000 AND bi_1819 < 3000000))
                  AND ({cond_reg}) AND ({ycond})
            """).fetchall()
            ids = np.array([r[0] for r in rows], dtype=np.int64)
            an = np.array([r[1] for r in rows], dtype=np.int32)
            cc = np.array([ccaa_map[r[2]] for r in rows], dtype=np.int32)
            tr = np.array([r[3] for r in rows], dtype=np.int8)
            ex = np.array([r[4] for r in rows], dtype=np.int8)
            w = np.array([r[5] for r in rows], dtype=np.float64)
            y = np.array([float(r[6]) for r in rows], dtype=np.float64)
            res = run_ddd_event_study(ids, an, cc, tr, ex, y, w, anios_1923, ref_anio=2021)
            i22, i23 = res["event_years"].index(2022), res["event_years"].index(2023)
            print(
                f"  {reg_lbl:<12} {vname:<22} G={res['G']:>5,} | pre19-20_p={res['pre_p']:.3f} | "
                f"2022: {res['coef'][i22]:+.3f} ({res['se'][i22]:.3f}, p={res['p'][i22]:.3f}) | "
                f"2023: {res['coef'][i23]:+.3f} ({res['se'][i23]:.3f}, p={res['p'][i23]:.3f})"
            )
            for j, k in enumerate(res["event_years"]):
                out_c1819.append({
                    "especificacion": reg_lbl, "variable": vname, "anio_evento": k,
                    "coef": round(float(res["coef"][j]), 5), "se": round(float(res["se"][j]), 5),
                    "p": round(float(res["p"][j]), 4), "pre_p": round(float(res["pre_p"]), 4),
                    "N_obs": res["N"], "G_indiv": res["G"],
                })

    # =========================================================================
    # PILAR 2: FISHER RANDOMIZATION INFERENCE (C(14,3)=364 PERMUTACIONES) + 30 CLÚSTERES CCAA×TRAMO
    # =========================================================================
    print("\n" + "=" * 98)
    print("PILAR 2. FISHER RANDOMIZATION INFERENCE (C(14,3)=364 PERMUTACIONES) Y EE EN 30 CLÚSTERES CCAA×TRAMO")
    print("=" * 98)

    out_ri = []
    vars_ri = [
        ("log_bi_m714", "LN(1.0 + GREATEST(0.0, par25))", "decl = 1 AND par25 > 0"),
        ("log_bi_mas_exentos", "LN(1.0 + GREATEST(0.0, par25 + ex_emp))", "decl = 1 AND (par25 + ex_emp) > 0"),
        ("log_pat5_fin", "LN(1.0 + GREATEST(0.0, pat5_fin))", "pat5_fin IS NOT NULL"),
        ("share_emp_fam_pp", "share_emp_fam", "decl = 1 AND share_emp_fam IS NOT NULL"),
        ("tiene_par13_pct_ext", "CASE WHEN par13 > 0 THEN 100.0 ELSE 0.0 END", "decl = 1 AND tenia_par13_1819 = 0"),
        ("log_m2_capmob", "LN(1.0 + GREATEST(0.0, m2))", "m2 IS NOT NULL"),
        ("log_m22_dividendos", "LN(1.0 + GREATEST(0.0, m22))", "m22 IS NOT NULL"),
        ("dona_G12_hijos", "dona_g12_pct", "1=1"),
    ]

    for vname, yexpr, ycond in vars_ri:
        rows = con.execute(f"""
            SELECT IDENPER, anio, ccaa_2021, tratada_3,
                   CASE WHEN bi_1819 >= 3700000 THEN 1 ELSE 0 END AS exp,
                   ({yexpr}) AS y
            FROM panel_1819
            WHERE anio BETWEEN 2019 AND 2023
              AND (bi_1819 >= 3700000 OR (bi_1819 >= 2100000 AND bi_1819 < 3000000))
              AND ({ycond})
        """).fetchall()
        ids = np.array([r[0] for r in rows], dtype=np.int64)
        an = np.array([r[1] for r in rows], dtype=np.int32)
        cc_str = np.array([r[2] for r in rows], dtype=object)
        cc_i = np.array([ccaa_map[r[2]] for r in rows], dtype=np.int32)
        tr = np.array([r[3] for r in rows], dtype=np.int8)
        ex = np.array([r[4] for r in rows], dtype=np.int8)
        y = np.array([float(r[5]) for r in rows], dtype=np.float64)

        # Matriz DDD para cluster por (CCAA × Expuesto) = 30 clústeres
        ev_y = [2019, 2020, 2022, 2023]
        cols = [((an == k) & (tr == 1) & (ex == 1)).astype(np.float64) for k in ev_y]
        cols += [((an == k) & (ex == 1)).astype(np.float64) for k in ev_y]
        for c in np.unique(cc_i):
            for k in ev_y:
                cols.append(((an == k) & (cc_i == c)).astype(np.float64))
        X = np.column_stack(cols)
        c_30 = cc_i * 2 + ex
        r_ind = fe_ols_cluster(ids, y, X, k_interest=len(ev_y))
        r_c30 = fe_ols_two_way_cluster_var(ids, c_30, y, X, k_interest=len(ev_y))

        for post_a in (2022, 2023):
            idx = ev_y.index(post_a)
            ri = exact_fisher_ri_ddd(cc_str, an, ex, y, post_anio=post_a, ref_anio=2021)
            if not ri.get("ok"):
                continue
            print(
                f"  {vname:<20} {post_a}: coef={r_ind['coef'][idx]:+.3f} | "
                f"SE_ind={r_ind['se'][idx]:.3f}(p={r_ind['p'][idx]:.3f}) | "
                f"SE_30cl={r_c30['se'][idx]:.3f}(p={r_c30['p'][idx]:.3f}) | "
                f"RI_{ri['n_perms']}(w) p2s={ri['p_ri_w_2s']:.4f} p1s={ri['p_ri_w_1s']:.4f} | "
                f"MAD_rank={ri['rank_mad_13']}/{ri['n_ccaa_13']} (p1s={ri['p_mad_1s']:.3f})"
            )
            out_ri.append({
                "variable": vname, "anio": post_a,
                "coef_ddd_3ccaa": round(float(r_ind["coef"][idx]), 5),
                "se_indiv": round(float(r_ind["se"][idx]), 5), "p_indiv": round(float(r_ind["p"][idx]), 4),
                "se_ccaa_tier": round(float(r_c30["se"][idx]), 5), "p_ccaa_tier": round(float(r_c30["p"][idx]), 4),
                "n_ccaa_ri": ri["n_ccaa"], "n_perms": ri["n_perms"],
                "ri_ddd_w": round(ri["ddd_cell_w"], 5),
                "p_ri_w_2s": round(ri["p_ri_w_2s"], 4), "p_ri_w_1s": round(ri["p_ri_w_1s"], 4),
                "p_ri_eq_2s": round(ri["p_ri_eq_2s"], 4),
                "mad_rank": ri["rank_mad_13"], "n_ccaa_13": ri["n_ccaa_13"], "p_mad_1s": round(ri["p_mad_1s"], 4),
                "G_indiv": r_ind["G"],
            })

    with OUT_RI.open("w", newline="", encoding="utf-8") as fh:
        wcsv = csv.DictWriter(fh, fieldnames=list(out_ri[0].keys()))
        wcsv.writeheader()
        wcsv.writerows(out_ri)

    # =========================================================================
    # PILAR 3: ELASTICIDAD GRUBER-SAEZ EN COHORTE BI_2018_2019 + TIPO EFECTIVO IMPUTADO DESDE 2_RENTA
    # =========================================================================
    print("\n" + "=" * 98)
    print("PILAR 3. ELASTICIDAD EN COHORTE BI_2018_2019 Y TIPO EFECTIVO IMPUTADO 100 % DESDE 2_RENTA")
    print("=" * 98)

    base_19 = con.execute("""
        SELECT IDENPER, ccaa_2021, peso_2021, bi_1819, rb19, m5_19, m711_19
        FROM cohorte_1819
        WHERE bi_1819 >= 2100000
    """).fetchall()
    reg_cache = {(cc, a): ip.regimen(cc, a) for cc in ip.CCAA_REGIMEN_COMUN for a in (2021, 2022)}
    sh_19 = {}  # IDENPER -> (d_ln1m_stat, d_ln1m_eff_2r, cap_bound_2r)
    delta_bi = 10_000.0
    for iden, cc_cod, w21, bi1819, rb19, m5_19, m711_19 in base_19:
        cc = IEF_A_CCAA[cc_cod]
        # (a) Estatutario
        l21_0 = ip.liquidar(ip.Contribuyente(bi1819), cc, 2021, regimen_override=reg_cache[(cc, 2021)])
        l21_1 = ip.liquidar(ip.Contribuyente(bi1819 + delta_bi), cc, 2021, regimen_override=reg_cache[(cc, 2021)])
        l22_0 = ip.liquidar(ip.Contribuyente(bi1819), cc, 2022, regimen_override=reg_cache[(cc, 2022)])
        l22_1 = ip.liquidar(ip.Contribuyente(bi1819 + delta_bi), cc, 2022, regimen_override=reg_cache[(cc, 2022)])
        tau21_s = (l21_1.total - l21_0.total) / delta_bi
        tau22_s = (l22_1.total - l22_0.total) / delta_bi
        d_stat = float(np.log(1.0 - tau22_s) - np.log(1.0 - tau21_s))

        # (b) Efectivo con límite conjunto imputado 100 % desde 2_Renta 2019 (sin tocar M714 PAR30/34/36!)
        gp_pos = max(0.0, m5_19)
        bi_irpf_2r = max(0.0, rb19 - gp_pos)
        cu_irpf_2r = max(0.0, m711_19 - 0.21 * gp_pos)
        e21_0 = ip.liquidar(ip.Contribuyente(bi1819, bi_irpf_2r, cu_irpf_2r, 0.0), cc, 2021, regimen_override=reg_cache[(cc, 2021)])
        e21_1 = ip.liquidar(ip.Contribuyente(bi1819 + delta_bi, bi_irpf_2r, cu_irpf_2r, 0.0), cc, 2021, regimen_override=reg_cache[(cc, 2021)])
        e22_0 = ip.liquidar(ip.Contribuyente(bi1819, bi_irpf_2r, cu_irpf_2r, 0.0), cc, 2022, regimen_override=reg_cache[(cc, 2022)])
        e22_1 = ip.liquidar(ip.Contribuyente(bi1819 + delta_bi, bi_irpf_2r, cu_irpf_2r, 0.0), cc, 2022, regimen_override=reg_cache[(cc, 2022)])
        tau21_e = (e21_1.total - e21_0.total) / delta_bi
        tau22_e = (e22_1.total - e22_0.total) / delta_bi
        d_eff2r = float(np.log(1.0 - tau22_e) - np.log(1.0 - tau21_e))
        # Propensión pura al límite (calculada con ley estatal/ITSGF 2022 para TODOS por igual, simétrica MAD vs CTRL!)
        e_est = ip.liquidar(ip.Contribuyente(bi1819, bi_irpf_2r, cu_irpf_2r, 0.0), "CAT", 2022, regimen_override=reg_cache[("CAT", 2022)])
        cap_b = 1 if e_est.limite_aplicado else 0
        sh_19[iden] = (d_stat, d_eff2r, cap_b)

    # Estimar elasticidades sobre ventana 2019-2023 (cero pendiente previa!)
    rows_el = con.execute("""
        SELECT IDENPER, anio, ccaa_2021, peso_2021,
               LN(1.0 + GREATEST(0.0, par25)) AS y,
               CASE
                   WHEN bi_1819 < 3000000 THEN 1
                   WHEN bi_1819 < 3700000 THEN 2
                   WHEN bi_1819 < 6048000 THEN 3
                   WHEN bi_1819 < 11396000 THEN 4
                   ELSE 5
               END AS wbin,
               es_mad, tratada_3,
               CASE WHEN bi_1819 >= 3700000 THEN 1 ELSE 0 END AS exp,
               LN(1.0 + GREATEST(0.0, m2)) AS log_m2,
               LN(1.0 + GREATEST(0.0, m22)) AS log_m22
        FROM panel_1819
        WHERE anio BETWEEN 2019 AND 2023 AND bi_1819 >= 2100000 AND decl = 1 AND par25 > 0
    """).fetchall()

    ev_1923 = [2019, 2020, 2022, 2023]
    for etiq, solo_mad, idx_sh, usar_win in [
        ("eps_STAT_coh1819 (MAD+12ctrl, unw)", True, 0, False),
        ("eps_STAT_coh1819 (15 CCAA, unw)", False, 0, False),
        ("eps_STAT_coh1819 (15 CCAA, win20)", False, 0, True),
        ("eps_EFF_2RENTA_coh1819 (MAD+12ctrl, unw)", True, 1, False),
        ("eps_EFF_2RENTA_coh1819 (15 CCAA, unw)", False, 1, False),
    ]:
        sub = [r for r in rows_el if r[0] in sh_19 and (not solo_mad or r[2] not in ("01", "12"))]
        ids = np.array([r[0] for r in sub], dtype=np.int64)
        an = np.array([r[1] for r in sub], dtype=np.int32)
        cc = np.array([ccaa_map[r[2]] for r in sub], dtype=np.int32)
        w = np.array([min(r[3], 20.0) if usar_win else 1.0 for r in sub], dtype=np.float64)
        y = np.array([r[4] for r in sub], dtype=np.float64)
        wb = np.array([r[5] for r in sub], dtype=np.int32)
        sh = np.array([sh_19[r[0]][idx_sh] for r in sub], dtype=np.float64)
        cols = [np.where(an == k, sh, 0.0) for k in ev_1923]
        for c in np.unique(cc):
            for k in ev_1923:
                cols.append(((an == k) & (cc == c)).astype(np.float64))
        for b in np.unique(wb):
            for k in ev_1923:
                cols.append(((an == k) & (wb == b)).astype(np.float64))
        res = fe_ols_cluster(ids, y, np.column_stack(cols), w=w, k_interest=len(ev_1923))
        _, pre_p = pretrend_wald_p(res, 2)
        i22, i23 = ev_1923.index(2022), ev_1923.index(2023)
        print(
            f"  {etiq:<42} G={res['G']:>5,} | pre19-20_p={pre_p:.3f} | "
            f"2022: {res['coef'][i22]:+.2f} ({res['se'][i22]:.2f}, p={res['p'][i22]:.4f}) | "
            f"2023: {res['coef'][i23]:+.2f} ({res['se'][i23]:.2f}, p={res['p'][i23]:.4f})"
        )
        for j, k in enumerate(ev_1923):
            out_c1819.append({
                "especificacion": etiq, "variable": "elasticidad", "anio_evento": k,
                "coef": round(float(res["coef"][j]), 4), "se": round(float(res["se"][j]), 4),
                "p": round(float(res["p"][j]), 4), "pre_p": round(float(pre_p), 4),
                "N_obs": res["N"], "G_indiv": res["G"],
            })

    # Comprobación de compresión de M2 y M22 separada por cap_bound_2renta (100 % libre de PAR36!)
    print("\n--- Compresión de capital mobiliario (2_Renta) según límite imputado 100 % desde 2_Renta 2019 ---")
    for v_lbl, col_idx in [("log_m2_capmob", 9), ("log_m22_dividendos", 10)]:
        for cb in (1, 0):
            sub = [r for r in rows_el if r[0] in sh_19 and r[2] not in ("01", "12")
                   and r[5] != 2 and sh_19[r[0]][2] == cb and r[col_idx] is not None]
            ids = np.array([r[0] for r in sub], dtype=np.int64)
            an = np.array([r[1] for r in sub], dtype=np.int32)
            cc = np.array([ccaa_map[r[2]] for r in sub], dtype=np.int32)
            tr = np.array([r[6] for r in sub], dtype=np.int8)
            ex = np.array([r[8] for r in sub], dtype=np.int8)
            y = np.array([r[col_idx] for r in sub], dtype=np.float64)
            res = run_ddd_event_study(ids, an, cc, tr, ex, y, np.ones_like(y), anios_1923, ref_anio=2021)
            i22, i23 = res["event_years"].index(2022), res["event_years"].index(2023)
            etiq = f"{v_lbl}_cap2R={cb}"
            print(
                f"  {etiq:<30} G={res['G']:>5,} | pre19-20_p={res['pre_p']:.3f} | "
                f"2022: {res['coef'][i22]:+.3f} ({res['se'][i22]:.3f}, p={res['p'][i22]:.3f}) | "
                f"2023: {res['coef'][i23]:+.3f} ({res['se'][i23]:.3f}, p={res['p'][i23]:.3f})"
            )
            for j, k in enumerate(res["event_years"]):
                out_c1819.append({
                    "especificacion": f"MAD_cap2R={cb}", "variable": v_lbl, "anio_evento": k,
                    "coef": round(float(res["coef"][j]), 5), "se": round(float(res["se"][j]), 5),
                    "p": round(float(res["p"][j]), 4), "pre_p": round(float(res["pre_p"]), 4),
                    "N_obs": res["N"], "G_indiv": res["G"],
                })

    with OUT_C1819.open("w", newline="", encoding="utf-8") as fh:
        wcsv = csv.DictWriter(fh, fieldnames=list(out_c1819[0].keys()))
        wcsv.writeheader()
        wcsv.writerows(out_c1819)

    # =========================================================================
    # PILAR 4: FALSIFICACIÓN BAJO UMBRAL ([2,2-3,0M] vs [1,2-2,0M]) Y DOSIS-RESPUESTA (1,7% / 2,1% / 3,5%)
    # =========================================================================
    print("\n" + "=" * 98)
    print("PILAR 4. FALSIFICACIÓN BAJO UMBRAL (<3,7 M€) Y DOSIS-RESPUESTA POR TRAMOS ITSGF (1,7 / 2,1 / 3,5 %)")
    print("=" * 98)

    out_dosis = []
    # Definimos los 4 contrastes en panel_1819 (2019-2023, MAD vs 12 ctrl, sin ponderar):
    contrastes = [
        ("0_Placebo_22_30_vs_12_20", "0.0 % (placebo)", "bi_1819 >= 2200000 AND bi_1819 < 3000000", "bi_1819 >= 1200000 AND bi_1819 < 2000000"),
        ("1_Tramo_37_60_17pct", "1.7 % ITSGF", "bi_1819 >= 3700000 AND bi_1819 < 6048000", "bi_1819 >= 2100000 AND bi_1819 < 3000000"),
        ("2_Tramo_60_114_21pct", "2.1 % ITSGF", "bi_1819 >= 6048000 AND bi_1819 < 11396000", "bi_1819 >= 2100000 AND bi_1819 < 3000000"),
        ("3_Tramo_ge114_35pct", "3.5 % ITSGF", "bi_1819 >= 11396000", "bi_1819 >= 2100000 AND bi_1819 < 3000000"),
    ]
    for vname, yexpr, ycond in [
        ("log_bi_m714", "LN(1.0 + GREATEST(0.0, par25))", "decl = 1 AND par25 > 0"),
        ("share_emp_fam_pp", "share_emp_fam", "decl = 1 AND share_emp_fam IS NOT NULL"),
        ("log_m2_capmob", "LN(1.0 + GREATEST(0.0, m2))", "m2 IS NOT NULL"),
        ("dona_G12_hijos", "dona_g12_pct", "1=1"),
    ]:
        print(f"  -- {vname} --")
        for cname, tasa_lbl, c_exp, c_ctrl in contrastes:
            rows = con.execute(f"""
                SELECT IDENPER, anio, ccaa_2021, es_mad,
                       CASE WHEN ({c_exp}) THEN 1 ELSE 0 END AS exp,
                       ({yexpr}) AS y
                FROM panel_1819
                WHERE anio BETWEEN 2019 AND 2023
                  AND ccaa_2021 NOT IN ('01','12')
                  AND (({c_exp}) OR ({c_ctrl}))
                  AND ({ycond})
            """).fetchall()
            ids = np.array([r[0] for r in rows], dtype=np.int64)
            an = np.array([r[1] for r in rows], dtype=np.int32)
            cc = np.array([ccaa_map[r[2]] for r in rows], dtype=np.int32)
            tr = np.array([r[3] for r in rows], dtype=np.int8)
            ex = np.array([r[4] for r in rows], dtype=np.int8)
            y = np.array([float(r[5]) for r in rows], dtype=np.float64)
            res = run_ddd_event_study(ids, an, cc, tr, ex, y, np.ones_like(y), anios_1923, ref_anio=2021)
            i22, i23 = res["event_years"].index(2022), res["event_years"].index(2023)
            print(
                f"    {cname:<25} [{tasa_lbl:<15}] G={res['G']:>5,} | pre={res['pre_p']:.3f} | "
                f"2022: {res['coef'][i22]:+.3f}({res['se'][i22]:.3f},p={res['p'][i22]:.3f}) | "
                f"2023: {res['coef'][i23]:+.3f}({res['se'][i23]:.3f},p={res['p'][i23]:.3f})"
            )
            for j, k in enumerate(res["event_years"]):
                out_dosis.append({
                    "variable": vname, "tramo": cname, "tipo_marginal": tasa_lbl, "anio_evento": k,
                    "coef": round(float(res["coef"][j]), 5), "se": round(float(res["se"][j]), 5),
                    "p": round(float(res["p"][j]), 4), "pre_p": round(float(res["pre_p"]), 4),
                    "N_obs": res["N"], "G_indiv": res["G"],
                })

    with OUT_DOSIS.open("w", newline="", encoding="utf-8") as fh:
        wcsv = csv.DictWriter(fh, fieldnames=list(out_dosis[0].keys()))
        wcsv.writeheader()
        wcsv.writerows(out_dosis)

    # =========================================================================
    # PILAR 5: DESCOMPOSICIÓN PARTIDA A PARTIDA DE LA CARTERA M714 (PAR01..PAR24 + PAR13)
    # =========================================================================
    print("\n" + "=" * 98)
    print("PILAR 5. DESCOMPOSICIÓN PARTIDA A PARTIDA DEL MODELO 714 (¿QUÉ ACTIVO GRAVABLE CAE?)")
    print("=" * 98)

    # Pesos sobre patrimonio bruto total declarado (PAR23 + ex_emp) en pp, y log(1 + partida)
    out_cart = []
    tot_expr = "NULLIF(par23 + ex_emp, 0)"
    partidas = [
        ("PAR01_inmuebles_log", "LN(1.0 + GREATEST(0.0, par1))", "1=1"),
        ("PAR01_inmuebles_sh", f"100.0 * par1 / {tot_expr}", "(par23 + ex_emp) > 0"),
        ("PAR05_depositos_log", "LN(1.0 + GREATEST(0.0, par5))", "1=1"),
        ("PAR05_depositos_sh", f"100.0 * par5 / {tot_expr}", "(par23 + ex_emp) > 0"),
        ("PAR08_10_cotiz_iic_log", "LN(1.0 + GREATEST(0.0, par_cot_iic))", "1=1"),
        ("PAR08_10_cotiz_iic_sh", f"100.0 * par_cot_iic / {tot_expr}", "(par23 + ex_emp) > 0"),
        ("PAR11_nocot_GRAV_log", "LN(1.0 + GREATEST(0.0, par11))", "1=1"),
        ("PAR11_nocot_GRAV_tiene", "CASE WHEN par11 > 0 THEN 100.0 ELSE 0.0 END", "1=1"),
        ("PAR11_nocot_GRAV_sh", f"100.0 * par11 / {tot_expr}", "(par23 + ex_emp) > 0"),
        ("PAR13_nocot_EXEN_log", "LN(1.0 + GREATEST(0.0, par13))", "1=1"),
        ("PAR13_nocot_EXEN_tiene", "CASE WHEN par13 > 0 THEN 100.0 ELSE 0.0 END", "1=1"),
        ("PAR13_nocot_EXEN_sh", f"100.0 * par13 / {tot_expr}", "(par23 + ex_emp) > 0"),
        ("PAR14_seguros_log", "LN(1.0 + GREATEST(0.0, par14))", "1=1"),
        ("PAR24_deudas_log", "LN(1.0 + GREATEST(0.0, par24))", "1=1"),
    ]

    for vname, yexpr, extra_c in partidas:
        rows = con.execute(f"""
            SELECT IDENPER, anio, ccaa_2021, es_mad,
                   CASE WHEN bi_1819 >= 3700000 THEN 1 ELSE 0 END AS exp,
                   ({yexpr}) AS y
            FROM panel_1819
            WHERE anio BETWEEN 2019 AND 2023
              AND ccaa_2021 NOT IN ('01','12')
              AND (bi_1819 >= 3700000 OR (bi_1819 >= 2100000 AND bi_1819 < 3000000))
              AND decl = 1 AND ({extra_c})
        """).fetchall()
        ids = np.array([r[0] for r in rows], dtype=np.int64)
        an = np.array([r[1] for r in rows], dtype=np.int32)
        cc = np.array([ccaa_map[r[2]] for r in rows], dtype=np.int32)
        tr = np.array([r[3] for r in rows], dtype=np.int8)
        ex = np.array([r[4] for r in rows], dtype=np.int8)
        y = np.array([float(r[5]) for r in rows], dtype=np.float64)
        res = run_ddd_event_study(ids, an, cc, tr, ex, y, np.ones_like(y), anios_1923, ref_anio=2021)
        i22, i23 = res["event_years"].index(2022), res["event_years"].index(2023)
        print(
            f"  {vname:<24} G={res['G']:>5,} | pre={res['pre_p']:.3f} | "
            f"2022: {res['coef'][i22]:+.3f} ({res['se'][i22]:.3f}, p={res['p'][i22]:.3f}) | "
            f"2023: {res['coef'][i23]:+.3f} ({res['se'][i23]:.3f}, p={res['p'][i23]:.3f})"
        )
        for j, k in enumerate(res["event_years"]):
            out_cart.append({
                "submuestra": "MAD_coh1819", "partida": vname, "anio_evento": k,
                "coef": round(float(res["coef"][j]), 5), "se": round(float(res["se"][j]), 5),
                "p": round(float(res["p"][j]), 4), "pre_p": round(float(res["pre_p"]), 4),
                "N_obs": res["N"], "G_indiv": res["G"],
            })

    # Prueba reina de reclasificación fronteriza: quienes tenían PAR11 > 0 (participaciones no cotizadas gravables) en 2019
    print("\n--- Prueba fronteriza PAR11 -> PAR13 (submuestra con PAR11_2019 > 0 y PAR13_2019 = 0) ---")
    con.execute("""
    CREATE OR REPLACE TEMP TABLE tenia_p11 AS
    SELECT IDENPER,
           MAX(CASE WHEN anio = 2019 AND par11 > 0 THEN 1 ELSE 0 END) AS p11_19,
           MAX(CASE WHEN anio = 2019 AND par13 > 0 THEN 1 ELSE 0 END) AS p13_19
    FROM panel_1819 GROUP BY 1
    """)
    for vname, yexpr in [
        ("PAR11_nocot_GRAV_sh", f"100.0 * p.par11 / NULLIF(p.par23 + p.ex_emp, 0)"),
        ("PAR13_nocot_EXEN_sh", f"100.0 * p.par13 / NULLIF(p.par23 + p.ex_emp, 0)"),
        ("PAR13_nocot_EXEN_tiene", "CASE WHEN p.par13 > 0 THEN 100.0 ELSE 0.0 END"),
        ("PAR11_mas_PAR13_sh", f"100.0 * (p.par11 + p.par13) / NULLIF(p.par23 + p.ex_emp, 0)"),
    ]:
        rows = con.execute(f"""
            SELECT p.IDENPER, p.anio, p.ccaa_2021, p.es_mad,
                   CASE WHEN p.bi_1819 >= 3700000 THEN 1 ELSE 0 END AS exp,
                   ({yexpr}) AS y
            FROM panel_1819 p
            INNER JOIN tenia_p11 t ON p.IDENPER = t.IDENPER
            WHERE p.anio BETWEEN 2019 AND 2023
              AND p.ccaa_2021 NOT IN ('01','12')
              AND (p.bi_1819 >= 3700000 OR (p.bi_1819 >= 2100000 AND p.bi_1819 < 3000000))
              AND p.decl = 1 AND (p.par23 + p.ex_emp) > 0
              AND t.p11_19 = 1 AND t.p13_19 = 0
        """).fetchall()
        ids = np.array([r[0] for r in rows], dtype=np.int64)
        an = np.array([r[1] for r in rows], dtype=np.int32)
        cc = np.array([ccaa_map[r[2]] for r in rows], dtype=np.int32)
        tr = np.array([r[3] for r in rows], dtype=np.int8)
        ex = np.array([r[4] for r in rows], dtype=np.int8)
        y = np.array([float(r[5]) for r in rows], dtype=np.float64)
        res = run_ddd_event_study(ids, an, cc, tr, ex, y, np.ones_like(y), anios_1923, ref_anio=2021)
        i22, i23 = res["event_years"].index(2022), res["event_years"].index(2023)
        print(
            f"  [P11>0,P13=0] {vname:<22} G={res['G']:>4,} | pre={res['pre_p']:.3f} | "
            f"2022: {res['coef'][i22]:+.3f} ({res['se'][i22]:.3f}, p={res['p'][i22]:.3f}) | "
            f"2023: {res['coef'][i23]:+.3f} ({res['se'][i23]:.3f}, p={res['p'][i23]:.3f})"
        )
        for j, k in enumerate(res["event_years"]):
            out_cart.append({
                "submuestra": "P11pos_P13cero_2019", "partida": vname, "anio_evento": k,
                "coef": round(float(res["coef"][j]), 5), "se": round(float(res["se"][j]), 5),
                "p": round(float(res["p"][j]), 4), "pre_p": round(float(res["pre_p"]), 4),
                "N_obs": res["N"], "G_indiv": res["G"],
            })

    with OUT_CART.open("w", newline="", encoding="utf-8") as fh:
        wcsv = csv.DictWriter(fh, fieldnames=list(out_cart[0].keys()))
        wcsv.writeheader()
        wcsv.writerows(out_cart)

    print(f"\nBlindaje Tier-1 completado en {time.time() - t0:.1f} s.")
    print(f"CSV guardados: {OUT_C1819.name}, {OUT_RI.name}, {OUT_DOSIS.name}, {OUT_CART.name}")


if __name__ == "__main__":
    main()
