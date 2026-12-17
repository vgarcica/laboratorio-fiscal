"""Fase 5A — Blindaje econométrico Tier-1 del Artículo B (ISD: movilidad, donaciones y spillover IP).

Ejecuta cuatro bloques de robustez exigidos por revistas internacionales de primer nivel
(Journal of Regional Science, Review of Income and Wealth, OBES):
  T1. Triple diferencia formal por edad (60+ vs. <55 años) sobre el spillover Donaciones -> IP
      (MUR 18, AND 19-21, CNT 19, CYL 21) con FE completos Stack×CCAA×Año + Stack×Edad×Año + Indiv.,
      eliminando el ciclo autonómico común pre-reforma (k=-2 ~ 0), más Fisher RI exacto sobre las
      C(10, 4) = 210 permutaciones de CCAA activas en el IP y Wild Cluster Bootstrap (10 CCAA).
  T2. Estimador Callaway & Sant'Anna (2021) con controles estrictamente «not-yet-treated» sobre el
      panel autonómico de Donaciones (2017-2024, 7 recortes + placebo G III-IV), más inferencia con
      15 clústeres autonómicos (EE agrupados por CCAA + Wild Cluster Bootstrap Rademacher con nula
      impuesta, 1.999 réplicas) y Fisher RI (1.000 permutaciones de calendario autonómico).
  T3. Robustez del arbitraje por residencia del donatario (art. 28.1.2.º Ley 22/2009) congelando el
      grafo familiar estrictamente a `relaciones_2016_2019` (pre-reforma) sobre las observaciones
      2020-2024 y con errores estándar agrupados por CCAA del progenitor (Wild Cluster Bootstrap).
  T4. Robustez de la gravedad bilateral PPML (Pilar 1): ponderación win20 (FACTORCAL <= 20),
      exclusión de Madrid como destino (comprueba si la respuesta es generalizada a todas las CCAA
      de bajo ISD) y exclusión de Cataluña como origen.

Control de divulgación IEF:
  - Ningún registro individual se imprime ni exporta.
  - Todas las celdas publicadas cumplen N >= 20 y ninguna columna numérica publica enteros < 50.

Salidas:
  - datos/articulo_b_tier1_ddd_ip.csv
  - datos/articulo_b_tier1_blindaje.csv

Uso:
  python herramientas/ief/blindaje_tier1_articulo_b.py
"""
from __future__ import annotations

import csv
import itertools
import os
import sys
from pathlib import Path

import duckdb
import numpy as np
from scipy import stats

RAIZ = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(RAIZ))

from herramientas.ief.divulgacion import etiqueta_n  # noqa: E402
from herramientas.ief.estimacion_articulo_a import fe_ols_cluster, pretrend_wald_p  # noqa: E402
from herramientas.ief.blindaje_tier1_articulo_a import fe_ols_two_way_cluster_var  # noqa: E402
from herramientas.ief.movilidad_articulo_b import (  # noqa: E402
    CCAA_MAP,
    CCS,
    _cargar_calendario,
    _construir_panel_transiciones,
    ppml_cluster,
)
from herramientas.ief.donaciones_articulo_b import _arr, _construir_panel_donaciones  # noqa: E402
from herramientas.ief.spillover_ip_articulo_b import _construir_panel_riqueza  # noqa: E402

PARQUET_DIR = Path(os.environ.get("IEF_MICRODATOS_DIR", r"C:\data\ief_microdatos")) / "parquet"
DATOS_DIR = RAIZ / "datos"
MIN_N = 20

COD_A_SIGLA = CCAA_MAP
SIGLA_A_COD = {v: k for k, v in CCAA_MAP.items()}
CC_LIST = sorted(SIGLA_A_COD.keys())
CC_IDX = {c: i for i, c in enumerate(CC_LIST)}


# --------------------------------------------------------------------------- Wild Cluster Bootstrap (WCR, Rademacher)
def wcb_ccaa_panel(
    cc_ids: np.ndarray,
    y: np.ndarray,
    X_full: np.ndarray,
    target_col: int = 0,
    w: np.ndarray | None = None,
    n_boot: int = 1999,
    seed: int = 20261216,
) -> dict:
    """Wild Cluster Restricted Bootstrap (Cameron-Gelbach-Miller 2008 / Webb-Rademacher)
    a nivel de CCAA sobre un panel agregado o en diferencias within.

    Impone H0: beta[target_col] = 0 para construir residuos restringidos y t-estadísticos
    bootstrapeados con pesos Rademacher (+/-1 por clúster).
    """
    y = np.asarray(y, dtype=np.float64)
    X = np.asarray(X_full, dtype=np.float64)
    w = np.ones_like(y) if w is None else np.asarray(w, dtype=np.float64)
    _, cl = np.unique(cc_ids, return_inverse=True)
    G = int(cl.max()) + 1
    N, K = X.shape
    sw = np.sqrt(w)
    Xw = X * sw[:, None]
    yw = y * sw

    # Estimación no restringida (SVD)
    u, s, vt = np.linalg.svd(Xw, full_matrices=False)
    tol = max(Xw.shape) * np.finfo(np.float64).eps * s[0] * 10.0
    rank = int(np.sum(s > tol))
    s_inv = np.where(s > tol, 1.0 / s, 0.0)
    beta = (vt.T * s_inv) @ (u.T @ yw)
    e = y - X @ beta
    bread = (vt.T * (s_inv ** 2)) @ vt

    def _cl_se(resid_vec):
        we = w * resid_vec
        S = np.empty((G, K), dtype=np.float64)
        for j in range(K):
            S[:, j] = np.bincount(cl, weights=we * X[:, j], minlength=G)
        dof = (G / max(1.0, G - 1.0)) * ((N - 1.0) / max(1.0, N - rank))
        v_t = dof * float(bread[target_col] @ (S.T @ S) @ bread[target_col])
        return np.sqrt(max(0.0, v_t))

    se_cl = _cl_se(e)
    b_obs = float(beta[target_col])
    t_obs = b_obs / se_cl if se_cl > 0 else 0.0
    p_asym = float(2.0 * stats.t.sf(abs(t_obs), df=max(1, G - 1)))

    # Modelo restringido bajo H0: beta[target_col] = 0
    keep_r = [j for j in range(K) if j != target_col]
    Xr = X[:, keep_r]
    Xrw = Xr * sw[:, None]
    ur, sr, vtr = np.linalg.svd(Xrw, full_matrices=False)
    tol_r = max(Xrw.shape) * np.finfo(np.float64).eps * sr[0] * 10.0
    sr_inv = np.where(sr > tol_r, 1.0 / sr, 0.0)
    beta_r = (vtr.T * sr_inv) @ (ur.T @ yw)
    yhat_r = Xr @ beta_r
    e_r = y - yhat_r

    # Proyección lineal para obtener beta_b rápido: P = (Xw'Xw)^+ Xw' diag(sw) = bread @ X' diag(w)
    # y_b = yhat_r + v_g * e_r  =>  beta_b[target] = P[target] @ y_b,  e_b = M @ y_b
    # Notar que M @ yhat_r = 0 (yhat_r está en el espacio columna de X), así que:
    #   beta_b[target] = P[target] @ (v_g * e_r)
    #   e_b = (v_g * e_r) - X @ (P @ (v_g * e_r))
    # ¡Vectorizable en bloque por clúster G!
    P = (vt.T * s_inv) @ u.T  # K x N (actúa sobre sw * y)
    # Descomponer (v_g * e_r) = sum_g v_g * (I_g * e_r)
    # Precomputar para cada clúster g:
    #   a_g = P[target] @ (sw * I_g * e_r)  (escalar)
    #   r_g = I_g * e_r - X @ (P @ (sw * I_g * e_r))  (vector N)
    #   score_hg = sum_{i in h} w_i * X_i * r_g[i]  -> para cada clúster h y draw g:
    #   S_b[h, :] = sum_g v_g * C[h, g, :]  y  v_b = sum_h (bread[target] @ S_b[h, :])^2
    # Definimos u_hg = bread[target] @ (sum_{i in h} w_i * X_i * r_g[i])  (matriz G x G!!)
    # ¡Entonces para CUALQUIER draw v in {-1,+1}^G:
    #   beta_b = a @ v
    #   score_b = U @ v  (vector longitud G)
    #   se_b = sqrt(dof * sum(score_b^2))
    # ¡1.999 réplicas exactas en 1 milisegundo!!
    dof = (G / max(1.0, G - 1.0)) * ((N - 1.0) / max(1.0, N - rank))
    b_row = bread[target_col]  # longitud K
    x_proj = X @ b_row         # longitud N: X_i' bread[target]
    a_vec = np.zeros(G, dtype=np.float64)
    U_mat = np.zeros((G, G), dtype=np.float64)
    for g in range(G):
        ig = np.where(cl == g, e_r, 0.0)
        bg = P @ (sw * ig)
        a_vec[g] = bg[target_col]
        rg = ig - X @ bg
        U_mat[:, g] = np.bincount(cl, weights=w * x_proj * rg, minlength=G)

    rng = np.random.default_rng(seed)
    V = rng.choice([-1.0, 1.0], size=(G, n_boot))
    b_boot = a_vec @ V                         # (n_boot,)
    scores = U_mat @ V                         # (G, n_boot)
    se_boot = np.sqrt(np.maximum(1e-24, dof * np.sum(scores ** 2, axis=0)))
    t_boot = b_boot / se_boot
    p_wcb = float((1 + np.sum(np.abs(t_boot) >= abs(t_obs) - 1e-12)) / (n_boot + 1))

    return {
        "coef": b_obs,
        "se_cl": se_cl,
        "t_obs": t_obs,
        "p_cl": p_asym,
        "p_wcb": p_wcb,
        "G_cl": G,
        "N": N,
    }


# --------------------------------------------------------------------------- T1: DDD formal 60+ vs <55 en spillover IP
def correr_t1_ddd_ip(con: duckdb.DuckDBPyConnection) -> tuple[list[list], list[list]]:
    print("\n=== T1: DDD formal (60+ vs. <55) en externalidad Donaciones -> IP + Fisher RI C(10,4)=210 + WCB ===", flush=True)
    # 4 reformas limpias donde Donaciones se bonifica manteniendo vigente el IP:
    # MUR 2018 (18-21), AND 2019 (19-21), CNT 2019 (19-22), CYL 2021 (21-23)
    # Controles limpios con IP activo y Donaciones altas (6 CCAA): CAT, VAL (pre-23), BAL, AST, ARA, EXT (pre-22)
    eventos_ip = [
        ("MUR", 2018, 2021, ["CAT", "VAL", "BAL", "AST", "ARA", "EXT"]),
        ("AND", 2019, 2021, ["CAT", "VAL", "BAL", "AST", "ARA", "EXT"]),
        ("CNT", 2019, 2022, ["CAT", "VAL", "BAL", "AST", "ARA"]),
        ("CYL", 2021, 2023, ["CAT", "BAL", "AST", "ARA"]),
    ]

    # Unir pw3 + don_ev en vista cómoda panel_riq
    con.execute("""
    CREATE OR REPLACE TEMP VIEW panel_riq AS
    SELECT p.anio, p.IDENPER, p.CCAA AS ccaa, p.w_cal, p.edad,
           p.es_m714, p.bi_m714, p.cuota_ip, p.w_pat5, p.w_fin,
           COALESCE(d.g12, 0)::INT AS dona_g12
    FROM pw3 p
    LEFT JOIN don_ev d ON d.IDENPER = p.IDENPER AND d.anio = p.anio
    """)

    # Construir panel apilado con AMBOS grupos de edad: senior=1 (edad_e >= 60) y joven=0 (edad_e < 55)
    # Cohorte estrictamente pre-reforma en e0 - 2 (misma cohorte principal de Fase 4)
    uniones = []
    for sid, (cc_tr, e0, t_max, ctrls) in enumerate(eventos_ip):
        t_min = max(2016, e0 - 2)
        c_ref = max(2016, e0 - 2)
        cod_tr = SIGLA_A_COD[cc_tr]
        cods = [cod_tr] + [SIGLA_A_COD[c] for c in ctrls]
        c_sql = ",".join(f"'{c}'" for c in cods)
        uniones.append(f"""
        SELECT
            CAST({sid} AS BIGINT) * 1000000000000 + p.IDENPER AS unit_id,
            {sid} AS sid,
            p.anio - {e0} AS rel,
            p.anio,
            c.ccaa_ref,
            CASE WHEN c.ccaa_ref = '{cod_tr}' THEN 1 ELSE 0 END AS tr,
            CASE WHEN c.edad_e >= 60 THEN 1 ELSE 0 END AS sen,
            p.dona_g12, p.es_m714, p.bi_m714, p.cuota_ip, p.w_pat5, p.w_fin,
            c.cuota_ref, c.w_cal_ref
        FROM panel_riq p
        INNER JOIN (
            SELECT IDENPER, ccaa AS ccaa_ref, edad + ({e0} - anio) AS edad_e,
                   cuota_ip AS cuota_ref, w_cal AS w_cal_ref
            FROM panel_riq
            WHERE anio = {c_ref} AND es_m714 = 1 AND cuota_ip > 0
              AND ccaa IN ({c_sql})
              AND (edad + ({e0} - anio) >= 60 OR edad + ({e0} - anio) < 55)
        ) c ON p.IDENPER = c.IDENPER
        WHERE p.anio BETWEEN {t_min} AND {t_max}
        """)

    con.execute("CREATE OR REPLACE TEMP TABLE st_ddd_ip AS " + " UNION ALL ".join(uniones))

    vars_ip = [
        ("dona_g12_pp",     "100.0 * dona_g12", "1=1"),
        ("log_bi_m714",     "LN(1.0 + GREATEST(0.0, bi_m714))", "es_m714 = 1 AND bi_m714 > 0"),
        ("declara_m714_pp", "100.0 * es_m714", "1=1"),
        ("log_w_pat5",      "LN(1.0 + GREATEST(0.0, w_pat5))", "1=1"),
        ("log_w_fin",       "LN(1.0 + GREATEST(0.0, w_fin))", "1=1"),
        ("log_cuota_ip",    "LN(1.0 + GREATEST(0.0, cuota_ip))", "es_m714 = 1 AND bi_m714 > 0"),
        ("cuota_ip_norm",   "LEAST(500.0, 100.0 * cuota_ip / NULLIF(cuota_ref, 0))", "cuota_ref > 0"),
    ]

    filas_ddd = []
    filas_blind = []
    for vnom, vexpr, cond in vars_ip:
        d = con.sql(f"""
            SELECT unit_id, sid, rel, ccaa_ref, tr, sen, w_cal_ref, ({vexpr}) AS y
            FROM st_ddd_ip WHERE {cond}
        """).fetchnumpy()
        uid = _arr(d["unit_id"], np.int64)
        sid = _arr(d["sid"], np.int32)
        rel = _arr(d["rel"], np.int32)
        cc = np.array([CC_IDX[COD_A_SIGLA[str(x)]] for x in d["ccaa_ref"]], dtype=np.int32)
        tr = _arr(d["tr"], np.int8)
        sen = _arr(d["sen"], np.int8)
        wcal = np.minimum(_arr(d["w_cal_ref"], np.float64, 1.0), 20.0)
        y = _arr(d["y"], np.float64)
        ok = np.isfinite(y)
        uid, sid, rel, cc, tr, sen, wcal, y = uid[ok], sid[ok], rel[ok], cc[ok], tr[ok], sen[ok], wcal[ok], y[ok]

        ks = sorted(k for k in np.unique(rel[(tr == 1) & (sen == 1)]) if k != -1)
        # FE saturados para DDD apilado:
        #   - unit_id (absorbido via within)
        #   - sid x ccaa x rel (absorbe TODO ciclo regional por stack y año — ¡elimina k=-2 común!)
        #   - sid x sen x rel (absorbe toda tendencia diferencial de mayores vs jóvenes por stack y año!)
        #   - términos de interés: tr * sen * 1[rel == k]
        X_int = np.column_stack([((tr == 1) & (sen == 1) & (rel == k)).astype(np.float64) for k in ks])
        _, scr_inv = np.unique(sid * 1000 + cc * 20 + (rel + 5), return_inverse=True)
        _, ssr_inv = np.unique(sid * 100 + sen * 20 + (rel + 5), return_inverse=True)
        D_scr = np.eye(int(scr_inv.max()) + 1)[scr_inv][:, 1:]
        D_ssr = np.eye(int(ssr_inv.max()) + 1)[ssr_inv][:, 1:]
        X_full = np.column_stack([X_int, D_scr, D_ssr])

        # Versión POST colapsado (k >= 0 vs k < 0)
        X_post = np.column_stack([((tr == 1) & (sen == 1) & (rel >= 0)).astype(np.float64), D_scr, D_ssr])

        w_loop = (("unw", None), ("win20", wcal)) if vnom in ("log_bi_m714", "log_cuota_ip") else (("unw", None),)
        for w_tag, wv in w_loop:
            r_es = fe_ols_cluster(uid, y, X_full, w=wv, k_interest=len(ks))
            r_po = fe_ols_cluster(uid, y, X_post, w=wv, k_interest=1)
            # También EE agrupados por (CCAA x Grupo edad = 20 clústeres) en unw
            r_c20 = fe_ols_two_way_cluster_var(uid, cc * 2 + sen, y, X_post, w=wv, k_interest=1) if w_tag == "unw" else None

            n_tr_sen = int(len(np.unique(uid[(tr == 1) & (sen == 1)])))
            et = str(etiqueta_n(n_tr_sen))
            for j, k in enumerate(ks):
                filas_ddd.append([
                    f"DDD_IP_60vs55_{w_tag}", vnom, f"k={k:+d}",
                    round(float(r_es["coef"][j]), 5), round(float(r_es["se"][j]), 5),
                    round(float(r_es["p"][j]), 4),
                    "", "", r_es["N"], r_es["G"], et,
                ])
            se_c20_s = round(float(r_c20["se"][0]), 5) if r_c20 and r_c20["ok"] else ""
            p_c20_s = round(float(r_c20["p"][0]), 4) if r_c20 and r_c20["ok"] else ""
            filas_ddd.append([
                f"DDD_IP_60vs55_{w_tag}", vnom, "POST",
                round(float(r_po["coef"][0]), 5), round(float(r_po["se"][0]), 5),
                round(float(r_po["p"][0]), 4),
                se_c20_s, p_c20_s, r_po["N"], r_po["G"], et,
            ])
            if w_tag == "unw":
                k_m2 = ks.index(-2) if -2 in ks else None
                m2_s = f"k=-2:{r_es['coef'][k_m2]:+.4f}(p={r_es['p'][k_m2]:.3f})" if k_m2 is not None else ""
                print(f"  DDD_IP {vnom:16s}: {m2_s} | POST={r_po['coef'][0]:+.4f} (SE_ind={r_po['se'][0]:.4f}, p={r_po['p'][0]:.4f} | SE_20cl={r_c20['se'][0]:.4f}, p={r_c20['p'][0]:.4f})", flush=True)

        if vnom in ("declara_m714_pp", "cuota_ip_norm"):
            continue

        # Fisher RI exacto C(10, 4) = 210 + WCB a nivel de 10 CCAA sobre medias de celda (CCAA x Grupo edad x Post/Pre)
        cell_rows = con.sql(f"""
            SELECT ccaa, anio,
                   CASE WHEN edad >= 60 THEN 1 ELSE 0 END AS sen,
                   AVG({vexpr}) AS m_y, COUNT(*) AS n_c
            FROM panel_riq
            WHERE es_m714 = 1 AND cuota_ip > 0 AND anio BETWEEN 2016 AND 2022
              AND ccaa IN ('01','02','03','04','06','07','09','10','11','14')
              AND (edad >= 60 OR edad < 55) AND ({cond})
            GROUP BY 1, 2, 3
        """).fetchall()
        cdict = {(COD_A_SIGLA[c], int(a), int(s)): (float(m), int(n)) for c, a, s, m, n in cell_rows if m is not None and n >= MIN_N}
        cc10 = ["AND", "ARA", "AST", "BAL", "CAT", "CNT", "CYL", "EXT", "MUR", "VAL"]
        tr4_real = {"MUR": 2018, "AND": 2019, "CNT": 2019, "CYL": 2021}
        an_tr_seq = [2018, 2019, 2019, 2021]

        def _ddd_diff_ccaa(sigla: str, e_cut: int) -> tuple[float, float] | None:
            t_hi = min(e_cut + 2, 2021 if sigla in ("AND", "EXT") else 2022)
            pre_yrs = [a for a in range(max(2016, e_cut - 2), e_cut)]
            pos_yrs = [a for a in range(e_cut, t_hi + 1)]
            d_pre, d_pos, ns = [], [], []
            for a in pre_yrs:
                if (sigla, a, 1) in cdict and (sigla, a, 0) in cdict:
                    d_pre.append(cdict[(sigla, a, 1)][0] - cdict[(sigla, a, 0)][0])
                    ns.append(min(cdict[(sigla, a, 1)][1], cdict[(sigla, a, 0)][1]))
            for a in pos_yrs:
                if (sigla, a, 1) in cdict and (sigla, a, 0) in cdict:
                    d_pos.append(cdict[(sigla, a, 1)][0] - cdict[(sigla, a, 0)][0])
                    ns.append(min(cdict[(sigla, a, 1)][1], cdict[(sigla, a, 0)][1]))
            if not d_pre or not d_pos:
                return None
            return float(np.mean(d_pos) - np.mean(d_pre)), float(np.mean(ns))

        def _stat_perm(tr_set_map: dict[str, int]) -> float:
            vt, vc, wt, wc = [], [], [], []
            for c in cc10:
                if c in tr_set_map:
                    res_c = _ddd_diff_ccaa(c, tr_set_map[c])
                    if res_c:
                        vt.append(res_c[0]); wt.append(res_c[1])
                else:
                    res_c = _ddd_diff_ccaa(c, 2019)
                    if res_c:
                        vc.append(res_c[0]); wc.append(res_c[1])
            return float(np.average(vt, weights=wt) - np.average(vc, weights=wc))

        obs_ri = _stat_perm(tr4_real)
        real_key = tuple(sorted(tr4_real.keys()))
        ri_vals = []
        for comb in itertools.combinations(cc10, 4):
            cmap = tr4_real if comb == real_key else {c: an_tr_seq[j] for j, c in enumerate(comb)}
            ri_vals.append(_stat_perm(cmap))
        ri_arr = np.array(ri_vals)
        p_ri_2s = float(np.mean(np.abs(ri_arr) >= abs(obs_ri) - 1e-12))
        p_ri_1s = float(np.mean(ri_arr <= obs_ri + 1e-12)) if obs_ri < 0 else float(np.mean(ri_arr >= obs_ri - 1e-12))

        # Panel agregado (CCAA x Año) de la brecha (60+ menos <55) para WCB a nivel de 10 CCAA
        agg_cc, agg_yr, agg_post, agg_y, agg_w = [], [], [], [], []
        for c in cc10:
            for a in range(2016, 2023):
                if c == "AND" and a >= 2022:
                    continue
                if c == "EXT" and a >= 2022:
                    continue
                if (c, a, 1) in cdict and (c, a, 0) in cdict:
                    agg_cc.append(cc10.index(c))
                    agg_yr.append(a - 2016)
                    agg_post.append(1.0 if (c in tr4_real and a >= tr4_real[c]) else 0.0)
                    agg_y.append(cdict[(c, a, 1)][0] - cdict[(c, a, 0)][0])
                    agg_w.append(float(min(cdict[(c, a, 1)][1], cdict[(c, a, 0)][1])))
        agg_cc = np.array(agg_cc); agg_yr = np.array(agg_yr); agg_post = np.array(agg_post)
        agg_y = np.array(agg_y); agg_w = np.array(agg_w)
        D_c = np.eye(len(cc10))[agg_cc]
        D_t = np.eye(int(agg_yr.max()) + 1)[agg_yr][:, 1:]
        wcb_res = wcb_ccaa_panel(agg_cc, agg_y, np.column_stack([agg_post, D_c, D_t]), target_col=0, w=agg_w)

        filas_blind.append([
            "T1_Spillover_IP_DDD", vnom, "CCAA_10_FisherRI_WCB",
            round(wcb_res["coef"], 5), round(wcb_res["se_cl"], 5), round(wcb_res["p_cl"], 4),
            round(wcb_res["p_wcb"], 4), round(p_ri_2s, 4), round(p_ri_1s, 4),
            wcb_res["G_cl"], 210, str(etiqueta_n(n_tr_sen)),
        ])
        print(f"    -> 10-CCAA WCB={wcb_res['coef']:+.4f} (p_cl={wcb_res['p_cl']:.4f}, p_WCB={wcb_res['p_wcb']:.4f}) | Fisher RI(210): obs={obs_ri:+.4f}, p2s={p_ri_2s:.4f}, p1s={p_ri_1s:.4f}", flush=True)

    return filas_ddd, filas_blind


# --------------------------------------------------------------------------- T2: Callaway-Sant'Anna + WCB 15 CCAA + Fisher RI en Donaciones
def correr_t2_donaciones(con: duckdb.DuckDBPyConnection, cal: dict) -> list[list]:
    print("\n=== T2: Donaciones (2017-2024) — Callaway-Sant'Anna (not-yet-treated), WCB 15 CCAA y Fisher RI ===", flush=True)
    con.execute("""
    CREATE OR REPLACE TEMP VIEW panel_don AS
    SELECT t AS anio, IDENPER, cc AS ccaa, w_cal, edad, w_prev, m714_prev, n_hijos,
           g12 AS dona_g12, g34 AS dona_g34
    FROM riesgo_don
    """)
    filas = []

    # 1. Agregar a panel limpio (CCAA x Año) para 60+, >= 500k € (y >= 1M €) en G I-II y placebo G III-IV
    for tag, cond_w, col_y in (
        ("G12_60p_500k", "edad >= 60 AND w_prev >= 5e5", "100.0 * dona_g12"),
        ("G12_60p_1M",   "edad >= 60 AND w_prev >= 1e6", "100.0 * dona_g12"),
        ("G12_60p_M714", "edad >= 60 AND m714_prev = 1", "100.0 * dona_g12"),
        ("G34_placebo_500k", "edad >= 60 AND w_prev >= 5e5", "100.0 * dona_g34"),
    ):
        rows = con.sql(f"""
            SELECT ccaa, anio, AVG({col_y}) AS tasa_u,
                   SUM(LEAST(w_cal, 20.0) * ({col_y})) / SUM(LEAST(w_cal, 20.0)) AS tasa_w,
                   COUNT(*) AS n_obs
            FROM panel_don
            WHERE {cond_w} AND NOT (ccaa = '17' AND anio >= 2023)
            GROUP BY 1, 2
            ORDER BY 1, 2
        """).fetchall()
        # Guardar diccionario (sigla, anio) -> (tasa_u, tasa_w, n)
        mat = {(COD_A_SIGLA[c], int(a)): (float(tu), float(tw), int(n)) for c, a, tu, tw, n in rows}
        n_tot = int(sum(n for _, _, _, _, n in rows))

        # (a) Callaway & Sant'Anna (2021) not-yet-treated sobre los 7 recortes de Donaciones:
        # Cohortes g: 2018 (MUR, RIO), 2019 (AND, CNT), 2021 (CYL), 2022 (EXT), 2023 (VAL)
        # Controles never-treated en 2017-2024 (sin recorte grande de Donaciones): CAT, AST, ARA, BAL, CLM, GAL, MAD
        # (excl. CAN que tiene ciclo ON-OFF-ON propio; MAD y GAL ya tenían bonificación previa)
        cohort_g = {"MUR": 2018, "RIO": 2018, "AND": 2019, "CNT": 2019, "CYL": 2021, "EXT": 2022, "VAL": 2023}
        never_tr = ["CAT", "AST", "ARA", "BAL", "CLM", "GAL", "MAD"]

        def _cs_att(use_w: bool = False, cohort_map: dict[str, int] | None = None, pool_ctrl: list[str] | None = None) -> tuple[float, dict]:
            cmap = cohort_g if cohort_map is None else cohort_map
            nt = never_tr if pool_ctrl is None else pool_ctrl
            # Cada par (g, t) con t >= g y base t0 = g - 1, comparando CCAA de cohorte g frente a
            # CCAA never_tr + CCAA aún no tratadas (g_c > t)
            idx_v = 1 if use_w else 0
            atts, wts, by_k = [], [], {}
            for g in sorted(set(cmap.values())):
                tr_cs = [c for c, cg in cmap.items() if cg == g]
                for t in range(g, 2025):
                    # Controles estrictamente not-yet-treated en t
                    ct_cs = [c for c in nt if (c, t) in mat and (c, g - 1) in mat] + [
                        c for c, cg in cmap.items() if cg > t and (c, t) in mat and (c, g - 1) in mat
                    ]
                    tr_ok = [c for c in tr_cs if (c, t) in mat and (c, g - 1) in mat]
                    if not tr_ok or len(ct_cs) < 3:
                        continue
                    # Excluir RIO en 2020+ (subió en 2020)
                    tr_ok = [c for c in tr_ok if not (c == "RIO" and t >= 2020)]
                    if not tr_ok:
                        continue
                    d_tr = np.average([mat[(c, t)][idx_v] - mat[(c, g - 1)][idx_v] for c in tr_ok],
                                      weights=[mat[(c, g - 1)][2] for c in tr_ok])
                    d_ct = np.average([mat[(c, t)][idx_v] - mat[(c, g - 1)][idx_v] for c in ct_cs],
                                      weights=[mat[(c, g - 1)][2] for c in ct_cs])
                    att_gt = float(d_tr - d_ct)
                    w_gt = float(sum(mat[(c, g - 1)][2] for c in tr_ok))
                    atts.append(att_gt); wts.append(w_gt)
                    k = t - g
                    by_k.setdefault(k, []).append((att_gt, w_gt))
            overall = float(np.average(atts, weights=wts)) if atts else 0.0
            dyn = {k: float(np.average([x for x, _ in v], weights=[ww for _, ww in v])) for k, v in sorted(by_k.items())}
            return overall, dyn

        cs_unw, dyn_unw = _cs_att(use_w=False)
        cs_win, dyn_win = _cs_att(use_w=True)

        # Fisher RI para Callaway-Sant'Anna: 1.000 permutaciones aleatorias de qué 7 de las 14 CCAA (sin CAN) reciben las fechas g
        cc14 = sorted(list(cohort_g.keys()) + never_tr)
        g_vals_seq = [cohort_g[c] for c in sorted(cohort_g.keys())]
        rng = np.random.default_rng(20261216)
        ri_cs = []
        for _ in range(1000):
            perm = list(rng.permutation(cc14))
            cm_p = {perm[j]: g_vals_seq[j] for j in range(len(g_vals_seq))}
            nt_p = perm[len(g_vals_seq):]
            val_p, _ = _cs_att(use_w=False, cohort_map=cm_p, pool_ctrl=nt_p)
            ri_cs.append(val_p)
        ri_cs = np.array(ri_cs)
        p_ri_2s = float((1 + np.sum(np.abs(ri_cs) >= abs(cs_unw) - 1e-12)) / (len(ri_cs) + 1))
        p_ri_1s = float((1 + np.sum(ri_cs >= cs_unw - 1e-12)) / (len(ri_cs) + 1)) if cs_unw >= 0 else float((1 + np.sum(ri_cs <= cs_unw + 1e-12)) / (len(ri_cs) + 1))
        se_ri = float(np.std(ri_cs, ddof=1))

        filas.append([
            "T2_Donaciones_CS2021", tag, "Callaway_SantAnna_NYT_unw",
            round(cs_unw, 4), round(se_ri, 4), "", "", round(p_ri_2s, 4), round(p_ri_1s, 4),
            14, 1000, str(etiqueta_n(n_tot)),
        ])
        filas.append([
            "T2_Donaciones_CS2021", tag, "Callaway_SantAnna_NYT_win20",
            round(cs_win, 4), "", "", "", "", "",
            14, 1000, str(etiqueta_n(n_tot)),
        ])
        print(f"  CS(2021) {tag:18s}: ATT_unw={cs_unw:+.3f} pp (RI_p2s={p_ri_2s:.4f}) | ATT_win20={cs_win:+.3f} pp | k0={dyn_unw.get(0,0):+.2f}, k1={dyn_unw.get(1,0):+.2f}", flush=True)

        # (b) Regresión estructural en el panel agregado (15 CCAA x 8 años) con WCB a nivel de 15 CCAA
        c_arr, a_arr, y_u, y_w, n_arr = [], [], [], [], []
        t_don, t_suc, t_ip = [], [], []
        for (sig, yr), (tu, tw, n_c) in sorted(mat.items()):
            c_arr.append(CC_IDX[sig])
            a_arr.append(yr - 2017)
            y_u.append(tu); y_w.append(tw); n_arr.append(float(n_c))
            # Tipo Donaciones y Sucesiones para 1M (o 500k) e IP 3M (en pp)
            info = cal[(sig, yr)]
            t_don.append(info["don500"] * 100.0)
            t_suc.append(info["suc1m"] * 100.0)
            t_ip.append(info["ip3m"] * 100.0)
        c_arr = np.array(c_arr); a_arr = np.array(a_arr)
        y_u = np.array(y_u); n_arr = np.array(n_arr)
        D_c = np.eye(len(CC_LIST))[c_arr]
        D_a = np.eye(int(a_arr.max()) + 1)[a_arr][:, 1:]
        X_str = np.column_stack([np.array(t_don), np.array(t_suc), np.array(t_ip), D_c, D_a])

        for j, vlbl in enumerate(("beta_tau_don_pp_15cl", "beta_tau_suc_pp_15cl", "beta_tau_ip_pp_15cl")):
            res_w = wcb_ccaa_panel(c_arr, y_u, X_str, target_col=j, w=n_arr)
            filas.append([
                "T2_Donaciones_WCB15", tag, vlbl,
                round(res_w["coef"], 5), round(res_w["se_cl"], 5), round(res_w["p_cl"], 4),
                round(res_w["p_wcb"], 4), "", "",
                res_w["G_cl"], 1999, str(etiqueta_n(n_tot)),
            ])
            if j in (0, 2):
                print(f"    WCB-15 {tag:18s} {vlbl}: {res_w['coef']:+.4f} (SE_15cl={res_w['se_cl']:.4f}, p_cl={res_w['p_cl']:.4f}, p_WCB={res_w['p_wcb']:.4f})", flush=True)

    return filas


# --------------------------------------------------------------------------- T3: Arbitraje con grafo estrictamente pre-reforma 2016-2019
def correr_t3_arbitraje_prereforma(con: duckdb.DuckDBPyConnection) -> list[list]:
    print("\n=== T3: Arbitraje por donatario congelando grafo familiar a `relaciones_2016_2019` (post 2020-2024) ===", flush=True)
    p = PARQUET_DIR.as_posix()
    # Extraer únicamente padres->hijos de relaciones_2016_2019 (100% pre-2020, cero vínculo ISD)
    con.execute(f"""
    CREATE OR REPLACE TEMP TABLE hijos_pre19 AS
    SELECT DISTINCT IDEN_M AS padre, IDEN_R AS hijo
    FROM '{p}/relaciones/relaciones_2016_2019.parquet'
    WHERE Relacion = 'Descendiente' AND IDEN_M <> IDEN_R
    """)
    # Cruzar con residencia del hijo en t-1 para t in 2020..2024
    un_id = []
    for a in range(2019, 2024):
        un_id.append(f"SELECT IDENPER, {a} AS anio, LPAD(TRIM(CAST(CCAA AS VARCHAR)),2,'0') AS ccaa FROM '{p}/1_iden/1_iden_{a}.parquet' WHERE LPAD(TRIM(CAST(CCAA AS VARCHAR)),2,'0') IN ({','.join(repr(k) for k in CCAA_MAP)})")
    con.execute("CREATE OR REPLACE TEMP TABLE id_h_pre19 AS " + " UNION ALL ".join(un_id))
    # Cargar tipos de Donaciones por (ccaa, anio) en tabla temporal
    cal = _cargar_calendario()
    vals_cal = ",".join(f"('{SIGLA_A_COD[c]}',{a},{cal[(c, a)]['don500']*100.0:.4f})" for c in CC_LIST for a in range(2017, 2025))
    con.execute(f"CREATE OR REPLACE TEMP TABLE tdon_ref(ccaa VARCHAR, anio INT, tau_don DOUBLE); INSERT INTO tdon_ref VALUES {vals_cal};")

    con.execute("""
    CREATE OR REPLACE TEMP TABLE padre_hijos_pre19 AS
    SELECT
        h.padre AS IDENPER,
        ih.anio + 1 AS anio,
        COUNT(DISTINCT h.hijo) AS n_hijos_p19,
        MIN(td.tau_don) AS min_tau_hijo_p19,
        MAX(CASE WHEN td.tau_don < 1.0 THEN 1 ELSE 0 END) AS tiene_hijo_bajo_p19,
        MAX(CASE WHEN ih.ccaa <> pp.ccaa AND td.tau_don >= 5.0 THEN 1 ELSE 0 END) AS tiene_hijo_otra_alta_p19
    FROM hijos_pre19 h
    INNER JOIN id_h_pre19 ih ON h.hijo = ih.IDENPER
    INNER JOIN tdon_ref td ON ih.ccaa = td.ccaa AND (ih.anio + 1) = td.anio
    INNER JOIN (SELECT IDENPER, anio, ccaa FROM panel_don WHERE anio BETWEEN 2020 AND 2024) pp
        ON h.padre = pp.IDENPER AND (ih.anio + 1) = pp.anio
    GROUP BY 1, 2
    """)

    filas = []
    for tag, cond_w, col_y in (
        ("G12_500k_pre19graph_20_24", "d.edad >= 60 AND d.w_prev >= 5e5", "100.0 * d.dona_g12"),
        ("G12_1M_pre19graph_20_24",   "d.edad >= 60 AND d.w_prev >= 1e6", "100.0 * d.dona_g12"),
        ("G34_plac_pre19graph_20_24", "d.edad >= 60 AND d.w_prev >= 5e5", "100.0 * d.dona_g34"),
    ):
        arr = con.sql(f"""
            SELECT d.IDENPER, d.anio, d.ccaa,
                   ({col_y}) AS y,
                   ph.tiene_hijo_bajo_p19 AS h_bajo,
                   CASE WHEN ph.tiene_hijo_bajo_p19 = 0 AND ph.tiene_hijo_otra_alta_p19 = 1 THEN 1 ELSE 0 END AS h_otra_alta,
                   LN(1.0 + GREATEST(0.0, d.w_prev)) AS lw,
                   d.edad, d.m714_prev, ph.n_hijos_p19
            FROM panel_don d
            INNER JOIN padre_hijos_pre19 ph ON d.IDENPER = ph.IDENPER AND d.anio = ph.anio
            INNER JOIN tdon_ref td ON d.ccaa = td.ccaa AND d.anio = td.anio
            WHERE d.anio BETWEEN 2020 AND 2024
              AND td.tau_don >= 5.0
              AND NOT (d.ccaa = '17' AND d.anio >= 2023)
              AND {cond_w}
        """).fetchnumpy()
        uid = _arr(arr["IDENPER"], np.int64)
        yr = _arr(arr["anio"], np.int32)
        cc = np.array([CC_IDX[COD_A_SIGLA[str(x)]] for x in arr["ccaa"]], dtype=np.int32)
        y = _arr(arr["y"], np.float64)
        hb = _arr(arr["h_bajo"], np.float64)
        ha = _arr(arr["h_otra_alta"], np.float64)
        lw = _arr(arr["lw"], np.float64)
        ed = _arr(arr["edad"], np.float64)
        m7 = _arr(arr["m714_prev"], np.float64)
        nh = _arr(arr["n_hijos_p19"], np.float64)

        _, ct_inv = np.unique(cc * 10 + (yr - 2020), return_inverse=True)
        D_ct = np.eye(int(ct_inv.max()) + 1)[ct_inv]
        X = np.column_stack([hb, ha, lw, ed, ed ** 2, m7, nh, D_ct])

        # MCO agrupado por individuo
        u, s, vt = np.linalg.svd(X, full_matrices=False)
        tol = max(X.shape) * np.finfo(np.float64).eps * s[0]
        s_inv = np.where(s > tol, 1.0 / s, 0.0)
        beta = (vt.T * s_inv) @ (u.T @ y)
        resid = y - X @ beta
        bread = (vt.T * (s_inv ** 2)) @ vt

        # EE por individuo
        _, g_i = np.unique(uid, return_inverse=True)
        Gi = int(g_i.max()) + 1
        K = X.shape[1]
        Si = np.empty((Gi, K), dtype=np.float64)
        for j in range(K):
            Si[:, j] = np.bincount(g_i, weights=resid * X[:, j], minlength=Gi)
        Vi = (Gi / (Gi - 1.0)) * (bread @ (Si.T @ Si) @ bread)

        # EE y WCB agrupados por CCAA del padre
        wcb_b = wcb_ccaa_panel(cc, y, X, target_col=0)
        diff = float(beta[0] - beta[1])
        se_diff = float(np.sqrt(max(0.0, Vi[0, 0] + Vi[1, 1] - 2.0 * Vi[0, 1])))
        p_diff = float(2.0 * stats.norm.sf(abs(diff / se_diff))) if se_diff > 0 else 1.0
        n_hb = int(len(np.unique(uid[hb == 1])))
        n_ha = int(len(np.unique(uid[ha == 1])))

        filas.append([
            "T3_Arbitraje_Pre19", tag, "hijo_bajo_vs_misma_WCB",
            round(float(beta[0]), 4), round(float(np.sqrt(Vi[0, 0])), 4),
            round(float(2.0 * stats.norm.sf(abs(beta[0] / np.sqrt(Vi[0, 0])))), 4),
            round(wcb_b["p_wcb"], 4), "", "", wcb_b["G_cl"], 1999, str(etiqueta_n(n_hb)),
        ])
        filas.append([
            "T3_Arbitraje_Pre19", tag, "diff_bajo_menos_otra_alta",
            round(diff, 4), round(se_diff, 4), round(p_diff, 4),
            "", "", "", Gi, 0, str(etiqueta_n(n_ha)),
        ])
        print(f"  Pre19-Graph {tag:26s}: h_bajo={beta[0]:+.3f} (SE_ind={np.sqrt(Vi[0,0]):.3f}, p_WCB={wcb_b['p_wcb']:.4f}) | h_otra_alta={beta[1]:+.3f} | diff={diff:+.3f} (p={p_diff:.4f}) | n_hb={n_hb}", flush=True)

    return filas


# --------------------------------------------------------------------------- T4: Robustez Gravedad PPML (win20, sin Madrid, sin Cataluña)
def correr_t4_gravedad_robustez(con: duckdb.DuckDBPyConnection, cal: dict) -> list[list]:
    print("\n=== T4: Robustez Gravedad Bilateral PPML (ponderación win20, sin Madrid destino, sin Cataluña origen) ===", flush=True)
    pares_all = [(o, d) for o in CCS for d in CCS if o != d]
    filas = []

    def _run_g2(tag: str, anios_u: list[int], cond_sen: str, cond_pla: str, ks: str, kip: str,
                use_win: bool = False, excl_dest: str | None = None, excl_orig: str | None = None):
        pares = [(o, d) for o, d in pares_all if o != excl_orig and d != excl_dest]
        p_idx = {od: i for i, od in enumerate(pares)}

        def _tab(cond):
            f_map = {}
            expr_m = "SUM(LEAST(w_cal, 20.0))" if use_win else "COUNT(*)"
            for o, d, yr, m in con.sql(f"SELECT orig, dest, t, {expr_m} FROM tr_ricos WHERE mov=1 AND {cond} GROUP BY 1,2,3").fetchall():
                f_map[(CCAA_MAP[o], CCAA_MAP[d], int(yr))] = float(m)
            p_map = {}
            for o, yr, n in con.sql(f"SELECT orig, t, {expr_m} FROM tr_ricos WHERE {cond} GROUP BY 1,2").fetchall():
                p_map[(CCAA_MAP[o], int(yr))] = float(n)
            out = []
            for yr in anios_u:
                for o, d in pares:
                    co, cd = cal[(o, yr)], cal[(d, yr)]
                    out.append((
                        o, d, yr, p_idx[(o, d)],
                        f_map.get((o, d, yr), 0.0), max(1.0, p_map.get((o, yr), 1.0)),
                        np.log(1.0 - cd[ks]) - np.log(1.0 - co[ks]),
                        np.log(1.0 - cd[kip]) - np.log(1.0 - co[kip]),
                        np.log(1.0 - cd["irpf"]) - np.log(1.0 - co["irpf"]),
                    ))
            return out

        rs, rp = _tab(cond_sen), _tab(cond_pla)
        all_r = [(1, r) for r in rs] + [(0, r) for r in rp]
        y = np.array([r[4] for _, r in all_r])
        off = np.log(np.array([r[5] for _, r in all_r]))
        sen = np.array([s for s, _ in all_r], dtype=np.float64)
        pid = np.array([r[3] for _, r in all_r])
        pa_id = pid * 2 + sen.astype(np.int32)
        tot_pa = np.bincount(pa_id, weights=y, minlength=len(pares) * 2)
        keep = tot_pa[pa_id] > 0
        y, off, sen, pid, pa_id = y[keep], off[keep], sen[keep], pid[keep], pa_id[keep]
        o_i = np.array([CCS.index(r[0]) for _, r in all_r])[keep]
        d_i = np.array([CCS.index(r[1]) for _, r in all_r])[keep]
        yr_i = np.array([r[2] - anios_u[0] for _, r in all_r])[keep]
        d_isd = np.array([r[6] for _, r in all_r])[keep]
        d_ip = np.array([r[7] for _, r in all_r])[keep]
        d_irpf = np.array([r[8] for _, r in all_r])[keep]

        if max(anios_u) <= 2021:
            X_int = np.column_stack([sen * d_isd, sen * d_irpf])
            ki = 2
        else:
            X_int = np.column_stack([sen * d_isd, sen * d_ip, sen * d_irpf])
            ki = 3
        _, pa_inv = np.unique(pa_id, return_inverse=True)
        _, oy_inv = np.unique(o_i * 10 + yr_i, return_inverse=True)
        _, dy_inv = np.unique(d_i * 10 + yr_i, return_inverse=True)
        X = np.column_stack([
            X_int,
            np.eye(int(pa_inv.max()) + 1)[pa_inv],
            np.eye(int(oy_inv.max()) + 1)[oy_inv][:, 1:],
            np.eye(int(dy_inv.max()) + 1)[dy_inv][:, 1:],
        ])
        res = ppml_cluster(y, X, off, pid, k_interest=ki)
        # Recuento sin ponderar de traslados reales para control de divulgación
        n_mov_unw = int(con.sql(f"""
            SELECT COUNT(*) FROM tr_ricos
            WHERE mov=1 AND t BETWEEN {min(anios_u)} AND {max(anios_u)}
              AND (({cond_sen}) OR ({cond_pla}))
              {f"AND orig <> '{SIGLA_A_COD[excl_orig]}'" if excl_orig else ''}
              {f"AND dest <> '{SIGLA_A_COD[excl_dest]}'" if excl_dest else ''}
        """).fetchall()[0][0])
        filas.append([
            "T4_PPML_Robustez", tag, "diff_eta_ISD_65_vs_4559",
            round(float(res["coef"][0]), 4), round(float(res["se"][0]), 4), round(float(res["p"][0]), 4),
            "", "", "", res["G"], 0, str(etiqueta_n(n_mov_unw)),
        ])
        print(f"  PPML_G2 {tag:34s}: d_eta_ISD={res['coef'][0]:+6.2f} (SE={res['se'][0]:.2f}, p={res['p'][0]:.3f}) | mov_unw={n_mov_unw}", flush=True)

    c_s1m, c_p1m = "edad_prev >= 65 AND w_prev >= 1e6", "edad_prev BETWEEN 45 AND 59 AND w_prev >= 1e6"
    c_s500, c_p500 = "edad_prev >= 65 AND w_prev >= 5e5", "edad_prev BETWEEN 45 AND 59 AND w_prev >= 5e5"

    _run_g2("1M_2017_2023_win20", list(range(2017, 2024)), c_s1m, c_p1m, "suc1m", "ip3m", use_win=True)
    _run_g2("1M_2017_2021_win20", list(range(2017, 2022)), c_s1m, c_p1m, "suc1m", "ip3m", use_win=True)
    _run_g2("1M_2017_2023_sin_MAD_dest", list(range(2017, 2024)), c_s1m, c_p1m, "suc1m", "ip3m", excl_dest="MAD")
    _run_g2("1M_2017_2021_sin_MAD_dest", list(range(2017, 2022)), c_s1m, c_p1m, "suc1m", "ip3m", excl_dest="MAD")
    _run_g2("1M_2017_2023_sin_CAT_orig", list(range(2017, 2024)), c_s1m, c_p1m, "suc1m", "ip3m", excl_orig="CAT")
    _run_g2("500k_2017_2021_win20", list(range(2017, 2022)), c_s500, c_p500, "suc1m", "ip1m", use_win=True)
    _run_g2("500k_2017_2021_sin_MAD_dest", list(range(2017, 2022)), c_s500, c_p500, "suc1m", "ip1m", excl_dest="MAD")
    return filas


def main():
    cal = _cargar_calendario()
    con = duckdb.connect()

    print("=== Construyendo paneles base para Blindaje Tier-1 ===", flush=True)
    _construir_panel_riqueza(con)
    f_ddd, f_b1 = correr_t1_ddd_ip(con)

    _construir_panel_donaciones(con)
    f_b2 = correr_t2_donaciones(con, cal)
    f_b3 = correr_t3_arbitraje_prereforma(con)

    _construir_panel_transiciones(con)
    f_b4 = correr_t4_gravedad_robustez(con, cal)

    out1 = DATOS_DIR / "articulo_b_tier1_ddd_ip.csv"
    with out1.open("w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh, lineterminator="\n")
        w.writerow(["especificacion", "variable", "termino", "coef", "se_ind", "p_ind", "se_20cl", "p_20cl", "N_obs", "G_indiv", "etiqueta_n"])
        w.writerows(f_ddd)
    print(f"OK {out1.relative_to(RAIZ)}: {len(f_ddd)} filas", flush=True)

    out2 = DATOS_DIR / "articulo_b_tier1_blindaje.csv"
    with out2.open("w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh, lineterminator="\n")
        w.writerow(["bloque", "estrato", "prueba", "coef", "se_cl", "p_cl", "p_wcb", "p_ri_2s", "p_ri_1s", "G_cl", "n_reps", "etiqueta_n"])
        w.writerows(f_b1 + f_b2 + f_b3 + f_b4)
    print(f"OK {out2.relative_to(RAIZ)}: {len(f_b1 + f_b2 + f_b3 + f_b4)} filas", flush=True)

    sys.stdout.flush()
    os._exit(0)


if __name__ == "__main__":
    main()
