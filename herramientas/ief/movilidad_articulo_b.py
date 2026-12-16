"""Fase 2 del Artículo B (Pilar 1): Movilidad interautonómica de mayores ricos («Mudarse para morir»).

Estima tres bloques complementarios sobre el panel administrativo IEF-AEAT-INE (2016-2023):
  A) Event-Study apilado (Stacked DD para 65+ y Stacked DDD 65+ vs. 45-59 placebo) alrededor de:
       - Recortes puros del ISD (Sucesiones) sin reforma simultánea del IP:
         AND 2018 (ventana 2017-2021), MUR 2018 (2017-2021), EXT 2018 (2017-2021),
         GAL 2020 (2017-2021) y CYL 2021 (2018-2023).
       - Subidas puras del ISD: CAT 2020 (2017-2023), CAN 2020 (2017-2022), RIO 2020 (2018-2023).
       - Focos individuales: AND (2018-21 ISD puro vs. 2022-23 ISD+IP) y CAT 2020.
  B) Modelo gravitacional bilateral PPML (estilo Moretti y Wilson, 2023) sobre 210 pares dirigidos
     x 7 años (2017-2023), estimando la elasticidad respecto al tipo neto de Sucesiones
     ln(1 - tau_ISD) controlando simultáneamente por IP e IRPF:
       - G1: FE de par (o,d) + FE de año, por separado para 65+, 65-74, 75+ y placebo 45-59.
       - G2: Apilado por edad (65+ vs 45-59) con FE completos Origen x Año y Destino x Año + Par x Edad,
             identificando el exceso de sensibilidad sénior (Senior x d_ln(1 - tau_ISD)).
  C) Mecanismos institucionales: perfil por 6 bandas de edad (contraste de la regla de los 5 años,
     art. 28.1.1 Ley 22/2009) y proximidad familiar (hijo ya residente en destino vía Relaciones).

Uso:
  python herramientas/ief/movilidad_articulo_b.py

Salidas agregadas (todas con control estricto de divulgación IEF N >= 20, sin enteros < 50):
  - datos/articulo_b_movilidad_ddd.csv
  - datos/articulo_b_movilidad_gravedad.csv
  - datos/articulo_b_movilidad_mecanismos.csv
"""
from __future__ import annotations

import csv
import os
import sys
from pathlib import Path

import duckdb
import numpy as np
from scipy import stats

RAIZ = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(RAIZ))

from herramientas.ief.divulgacion import N_MIN_PUBLICAR as MIN_N, etiqueta_n  # noqa: E402
from herramientas.ief.estimacion_articulo_a import pretrend_wald_p  # noqa: E402
from herramientas.ief.fase2_articulo_a import pooled_ols_cluster  # noqa: E402
from herramientas.ief.fase13_quien_paga_ief import CCAA_MAP, CCAA_SQL, PARQUET_DIR, DATOS_DIR, crear_vistas  # noqa: E402

CCAA_A_COD = {v: k for k, v in CCAA_MAP.items()}
CCS = sorted(CCAA_A_COD)


# --------------------------------------------------------------------------- PPML exacto (IRLS + sandwich cluster)
def ppml_cluster(
    y: np.ndarray,
    X: np.ndarray,
    offset: np.ndarray,
    clusters: np.ndarray,
    k_interest: int,
    max_iter: int = 40,
    tol: float = 1e-9,
) -> dict:
    """Estimador Poisson Pseudo-Maximum Likelihood (PPML) vía IRLS con varianza sándwich agrupada.

    Resuelve sum_i (y_i - mu_i) X_i = 0 con mu_i = exp(offset_i + X_i beta).
    Elimina columnas colineales automáticamente mediante SVD para estabilidad numérica con muchos FE.
    """
    y = np.asarray(y, dtype=np.float64)
    X = np.asarray(X, dtype=np.float64)
    offset = np.asarray(offset, dtype=np.float64)
    N, K = X.shape

    # Inicialización exacta: los FE de par (o par×edad) comienzan en columnas k_interest..
    # Si hay una partición exacta en X, o mediante OLS de log((y+0.5)/exp(offset)),
    # empezamos en beta = 0 con mu_bar y usamos backtracking desde it = 0 con reescalado de columnas.
    beta = np.zeros(K, dtype=np.float64)
    mu_bar = max(1e-6, float(np.sum(y) / np.sum(np.exp(offset))))
    # Inicializar el bloque de FE de par (que particiona todas las filas en G1 y G2) con log(mu_bar)
    # Comprobar si alguna submatriz de dummies suma 1; si no, empezar desde beta=0 y usar step amortiguado.
    eta_init = np.clip(offset + np.log(mu_bar), -20.0, 20.0)
    mu = np.exp(eta_init)
    eta = eta_init
    # Primer ajuste lineal de z0 sobre X (reescalado) para obtener un punto inicial finito sin saltos extremos
    w0 = np.clip(mu, 1e-8, 1e12)
    sw0 = np.sqrt(w0)
    Xw0 = X * sw0[:, None]
    cn0 = np.linalg.norm(Xw0, axis=0)
    cn0_safe = np.where(cn0 > 1e-12, cn0, 1.0)
    u0, s0, vt0 = np.linalg.svd(Xw0 / cn0_safe[None, :], full_matrices=False)
    s0_tol = max(Xw0.shape) * np.finfo(np.float64).eps * s0[0] * 1e2
    s0_inv = np.where(s0 > s0_tol, 1.0 / s0, 0.0)
    z0 = np.full(N, np.log(mu_bar), dtype=np.float64)
    beta = ((vt0.T * s0_inv) @ (u0.T @ (z0 * sw0))) / cn0_safe
    eta = np.clip(offset + X @ beta, -20.0, 20.0)
    mu = np.exp(eta)

    converged = False
    for it in range(max_iter):
        w = np.clip(mu, 1e-10, 1e12)
        sw = np.sqrt(w)
        # Paso de Newton en dirección delta = beta_new - beta: Xw @ delta = (y - mu) / sw
        Xw = X * sw[:, None]
        grad_w = (y - mu) / sw
        cn = np.linalg.norm(Xw, axis=0)
        cn_safe = np.where(cn > 1e-12, cn, 1.0)
        Xw_s = Xw / cn_safe[None, :]

        u, s, vt = np.linalg.svd(Xw_s, full_matrices=False)
        s_tol = max(Xw_s.shape) * np.finfo(np.float64).eps * s[0] * 1e2
        s_inv = np.where(s > s_tol, 1.0 / s, 0.0)
        delta = ((vt.T * s_inv) @ (u.T @ grad_w)) / cn_safe

        # Line search con backtracking estricto en todas las iteraciones
        ll_old = float(np.sum(y * eta - mu))
        step = 1.0
        accepted = False
        while step >= 1.0 / 4096.0:
            b_try = beta + step * delta
            eta_try = offset + X @ b_try
            if np.max(np.abs(eta_try)) > 25.0:
                step *= 0.5
                continue
            mu_try = np.exp(eta_try)
            ll_new = float(np.sum(y * eta_try - mu_try))
            if ll_new >= ll_old - 1e-9:
                beta = b_try
                eta = eta_try
                mu = mu_try
                accepted = True
                break
            step *= 0.5
        if not accepted:
            break
        if np.max(np.abs(step * delta[:k_interest])) < tol and abs(ll_new - ll_old) < 1e-7:
            converged = True
            break

    # Varianza sandwich agrupada por cluster con reescalado de columnas para precisión SVD
    w = np.clip(mu, 1e-10, 1e12)
    sw = np.sqrt(w)
    Xw = X * sw[:, None]
    cn = np.linalg.norm(Xw, axis=0)
    cn_safe = np.where(cn > 1e-12, cn, 1.0)
    Xw_s = Xw / cn_safe[None, :]
    u, s, vt = np.linalg.svd(Xw_s, full_matrices=False)
    s_tol = max(Xw_s.shape) * np.finfo(np.float64).eps * s[0] * 1e2
    rank = int(np.sum(s > s_tol))
    s_inv = np.where(s > s_tol, 1.0 / s, 0.0)
    bread_s = (vt.T * (s_inv ** 2)) @ vt
    bread = (bread_s / cn_safe[:, None]) / cn_safe[None, :]

    resid = y - mu
    _, cl_idx = np.unique(clusters, return_inverse=True)
    G = int(cl_idx.max()) + 1
    S = np.empty((G, K), dtype=np.float64)
    for j in range(K):
        S[:, j] = np.bincount(cl_idx, weights=resid * X[:, j], minlength=G)
    meat = S.T @ S
    dof = G / max(1.0, G - 1.0)
    V = dof * (bread @ meat @ bread)

    b_int = beta[:k_interest]
    V_int = V[:k_interest, :k_interest]
    se_int = np.sqrt(np.maximum(0.0, np.diag(V_int)))
    t_int = np.divide(b_int, se_int, out=np.zeros_like(b_int), where=se_int > 0)
    p_int = 2.0 * stats.norm.sf(np.abs(t_int))
    return {
        "ok": True, "converged": converged, "N": N, "G": G, "rank": rank,
        "sum_y": float(np.sum(y)),
        "coef": b_int, "se": se_int, "t": t_int, "p": p_int, "V": V_int,
    }


def _cargar_calendario() -> dict[tuple[str, int], dict]:
    cal = {}
    with open(DATOS_DIR / "isd_reformas_calendario.csv", encoding="utf-8") as fh:
        for r in csv.DictReader(fh):
            cal[(r["ccaa"], int(r["anio"]))] = {
                "suc500": float(r["suc_g2_500k_pct"]) / 100.0,
                "suc1m": float(r["suc_g2_1m_pct"]) / 100.0,
                "suc3m": float(r["suc_g2_3m_pct"]) / 100.0,
                "don500": float(r["don_g2_500k_pct"]) / 100.0,
                "ip1m": float(r["ip_1m_pct"]) / 100.0,
                "ip3m": float(r["ip_3m_pct"]) / 100.0,
                "irpf": float(r["irpf_max_pct"]) / 100.0,
            }
    return cal


def _construir_panel_transiciones(con: duckdb.DuckDBPyConnection):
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

    # Relacion exogena padre -> hijo (solo 'Descendiente')
    con.sql(f"""
    CREATE OR REPLACE TEMP TABLE rel_h AS
    SELECT DISTINCT IDEN_M AS IDEN_PADRE, IDEN_R AS IDEN_HIJO
    FROM (
        SELECT IDEN_M, IDEN_R FROM '{p}/relaciones/relaciones_2016_2019.parquet' WHERE Relacion = 'Descendiente'
        UNION ALL
        SELECT IDEN_M, IDEN_R FROM '{p}/relaciones/relaciones_2023.parquet' WHERE Relacion = 'Descendiente'
    )
    """)

    # Transiciones t-1 -> t (2017..2023), filtrando ricos >= 500k en t-1 y edad >= 35
    con.sql("""
    CREATE OR REPLACE TEMP TABLE tr_ricos AS
    SELECT
        a.anio AS t,
        a.IDENPER,
        b.CCAA AS orig,
        a.CCAA AS dest,
        (a.CCAA <> b.CCAA)::INT AS mov,
        b.w AS w_cal,
        b.edad AS edad_prev,
        b.mujer,
        b.w_est AS w_prev,
        LN(GREATEST(b.w_est, 1.0)) AS log_w,
        b.es_m714 AS m714_prev
    FROM pb a
    JOIN pb b ON a.IDENPER = b.IDENPER AND a.anio = b.anio + 1
    WHERE b.w_est >= 5e5 AND b.edad >= 35
    """)


# --------------------------------------------------------------------------- Bloque A: Event-Study apilado DD y DDD
def correr_bloque_a(con: duckdb.DuckDBPyConnection, cal: dict) -> list[list]:
    print("\n=== BLOQUE A: Event-Study apilado de Movilidad (DD 65+ y DDD 65+ vs 45-59) ===", flush=True)
    # Cargar transiciones de 45-59 y 65+ (excluyendo 60-64 como zona tampón de jubilación anticipada)
    df = con.sql("""
        SELECT t, IDENPER, orig, dest, mov, w_cal, edad_prev, mujer, w_prev, log_w, m714_prev
        FROM tr_ricos
        WHERE (edad_prev BETWEEN 45 AND 59) OR (edad_prev >= 65)
    """).fetchnumpy()

    t_arr = df["t"].astype(np.int32)
    ids_arr = df["IDENPER"].astype(np.int64)
    orig_cc = np.array([CCAA_MAP[c] for c in df["orig"]])
    dest_cc = np.array([CCAA_MAP[c] for c in df["dest"]])
    mov_arr = df["mov"].astype(np.float64)
    w_prev = df["w_prev"].astype(np.float64)
    log_w = df["log_w"].astype(np.float64)
    edad = df["edad_prev"].astype(np.float64)
    mujer = df["mujer"].astype(np.float64)
    m714 = df["m714_prev"].astype(np.int32)
    w_cal = df["w_cal"].astype(np.float64)
    senior = (edad >= 65).astype(np.int32)

    # Indicador de destino con bajo ISD (tipo Sucesiones 1M < 1%) en el año t
    dest_low = np.array([1.0 if cal[(c, int(yr))]["suc1m"] < 0.01 else 0.0 for c, yr in zip(dest_cc, t_arr)])
    orig_high = np.array([1.0 if cal[(c, int(yr))]["suc1m"] >= 0.05 else 0.0 for c, yr in zip(orig_cc, t_arr)])
    out_any = mov_arr * 100.0
    out_to_low = mov_arr * dest_low * 100.0

    # Definición de stacks limpios (tratadas y controles sin reforma ISD en la ventana del stack)
    # 1) Recortes puros de Sucesiones (ventana hasta 2021 para AND/MUR/EXT/GAL -> cero contaminación del IP 2022!)
    STACKS_CORTES = [
        ("AND18", "AND", 2018, 2017, 2021, {"AST", "ARA", "CLM", "BAL", "MAD", "VAL"}),
        ("MUR18", "MUR", 2018, 2017, 2021, {"AST", "ARA", "CLM", "BAL", "MAD", "VAL"}),
        ("EXT18", "EXT", 2018, 2017, 2021, {"AST", "ARA", "CLM", "BAL", "MAD", "VAL"}),
        ("GAL20", "GAL", 2020, 2017, 2021, {"AST", "ARA", "CLM", "BAL", "MAD", "VAL"}),
        ("CYL21", "CYL", 2021, 2018, 2023, {"AST", "ARA", "CLM", "MAD"}),
    ]
    # 2) Subidas puras de Sucesiones (2020)
    STACKS_SUBIDAS = [
        ("CAT20", "CAT", 2020, 2017, 2023, {"AST", "ARA", "CLM", "MAD"}),
        ("CAN20", "CAN", 2020, 2017, 2022, {"AST", "ARA", "CLM", "BAL", "MAD", "VAL"}),
        ("RIO20", "RIO", 2020, 2018, 2023, {"AST", "ARA", "CLM", "MAD"}),
    ]

    def _estimar_stacked_out(nombre_exp: str, stacks: list, sub_mask: np.ndarray, y_vec: np.ndarray,
                             modo: str, pond: str, k_min: int, k_max: int) -> list[list]:
        """Apila stacks para salidas (out_any o out_to_low) en modo DD_65 o DDD_65_vs_4559."""
        ks = [k for k in range(k_min, k_max + 1) if k != -1]
        s_ids, s_y, s_w, s_treat, s_k, s_sen = [], [], [], [], [], []
        s_fe_sc, s_fe_st, s_fe_sct, s_ctrl = [], [], [], []
        st_code = 0
        for st_name, tr_cc, e0, y0, y1, ctrls in stacks:
            allowed = ctrls | {tr_cc}
            m = sub_mask & (t_arr >= y0) & (t_arr <= y1) & np.isin(orig_cc, list(allowed))
            if modo == "DD_65":
                m &= (senior == 1)
            idx = np.where(m)[0]
            if len(idx) == 0:
                continue
            rel = t_arr[idx] - e0
            keep = (rel >= k_min) & (rel <= k_max)
            idx = idx[keep]
            rel = rel[keep]
            tr_flag = (orig_cc[idx] == tr_cc).astype(np.int32)
            # Codigos FE por stack
            cc_local = np.array([CCS.index(c) for c in orig_cc[idx]], dtype=np.int32)
            s_ids.append(ids_arr[idx])
            s_y.append(y_vec[idx])
            if pond == "unw":
                s_w.append(np.ones(len(idx)))
            elif pond == "win20":
                s_w.append(np.minimum(w_cal[idx], 20.0))
            else:
                s_w.append(w_cal[idx])
            s_treat.append(tr_flag)
            s_k.append(rel)
            s_sen.append(senior[idx])
            s_fe_sc.append(st_code * 100 + cc_local)
            s_fe_st.append(st_code * 100 + (rel - k_min))
            s_fe_sct.append(st_code * 10000 + cc_local * 100 + (rel - k_min))
            s_ctrl.append(np.column_stack([edad[idx], mujer[idx], log_w[idx]]))
            st_code += 1

        ids = np.concatenate(s_ids)
        y = np.concatenate(s_y)
        w = np.concatenate(s_w)
        tr = np.concatenate(s_treat)
        rel = np.concatenate(s_k)
        sen = np.concatenate(s_sen)
        fe_sc = np.concatenate(s_fe_sc)
        fe_st = np.concatenate(s_fe_st)
        fe_sct = np.concatenate(s_fe_sct)
        ctrl = np.vstack(s_ctrl)
        N_tot = len(y)

        # Construir regresores de interés (event-study + pooled post)
        def _dummies(vec, drop_first=True):
            _, inv = np.unique(vec, return_inverse=True)
            m = int(inv.max()) + 1
            D = np.zeros((len(vec), m), dtype=np.float64)
            D[np.arange(len(vec)), inv] = 1.0
            return D[:, 1:] if drop_first else D

        # 1) Event-study dinamico
        cols_es = []
        for k in ks:
            if modo == "DD_65":
                cols_es.append(((rel == k) & (tr == 1)).astype(np.float64))
            else:
                cols_es.append(((rel == k) & (tr == 1) & (sen == 1)).astype(np.float64))
        X_int = np.column_stack(cols_es)

        if modo == "DD_65":
            X_fe = np.column_stack([
                np.ones(N_tot),
                _dummies(fe_sc, True),
                _dummies(fe_st, True),
                ctrl,
            ])
        else:
            # DDD saturado: FE stack*ccaa*rel_t + FE stack*ccaa*sen + FE stack*rel_t*sen
            fe_sc_s = fe_sc * 2 + sen
            fe_st_s = fe_st * 2 + sen
            X_fe = np.column_stack([
                np.ones(N_tot),
                _dummies(fe_sct, True),
                _dummies(fe_sc_s, True),
                _dummies(fe_st_s, True),
                ctrl,
            ])

        res_es = pooled_ols_cluster(ids, y, np.column_stack([X_int, X_fe]), w=w, k_interest=len(ks))
        pre_idx = [i for i, k in enumerate(ks) if k < -1]
        _, pre_p = pretrend_wald_p(res_es, len(pre_idx)) if pre_idx and res_es["ok"] else (np.nan, np.nan)

        # 2) Estimación agrupada Post (rel >= 0 vs rel < 0)
        post_col = ((rel >= 0) & (tr == 1)).astype(np.float64) if modo == "DD_65" else ((rel >= 0) & (tr == 1) & (sen == 1)).astype(np.float64)
        res_post = pooled_ols_cluster(ids, y, np.column_stack([post_col[:, None], X_fe]), w=w, k_interest=1)

        # Control de divulgación IEF: número de individuos tratados
        n_tr_ind = int(len(np.unique(ids[(tr == 1) & (sen == 1)])))
        assert n_tr_ind >= MIN_N, f"Violación IEF {nombre_exp}: n_tr_ind={n_tr_ind}"
        et = str(etiqueta_n(n_tr_ind))

        filas = []
        if res_es["ok"]:
            for i, k in enumerate(ks):
                filas.append([
                    nombre_exp, modo, pond, f"k={k:+d}",
                    round(float(res_es["coef"][i]), 4), round(float(res_es["se"][i]), 4),
                    round(float(res_es["p"][i]), 4),
                    "" if np.isnan(pre_p) else round(float(pre_p), 4),
                    res_es["N"], res_es["G"], et,
                ])
        if res_post["ok"]:
            filas.append([
                nombre_exp, modo, pond, "POST",
                round(float(res_post["coef"][0]), 4), round(float(res_post["se"][0]), 4),
                round(float(res_post["p"][0]), 4),
                "" if np.isnan(pre_p) else round(float(pre_p), 4),
                res_post["N"], res_post["G"], et,
            ])
            print(f"  {nombre_exp:26s} | {modo:13s} | {pond:5s} | POST={res_post['coef'][0]:+.3f} pp (SE={res_post['se'][0]:.3f}, p={res_post['p'][0]:.3f}) | pre_p={pre_p if not np.isnan(pre_p) else -1:.3f} | N={res_post['N']:,d}, G={res_post['G']:,d}", flush=True)
        return filas

    filas_a = []
    m500 = w_prev >= 5e5
    m1m = w_prev >= 1e6
    mm714 = m714 == 1

    # 1. Cortes puros de Sucesiones (apilados): salidas totales y salidas hacia bajo ISD
    for nom, yv, mask, pond in (
        ("cortes_puros_out_500k", out_any, m500, "unw"),
        ("cortes_puros_out_500k", out_any, m500, "win20"),
        ("cortes_puros_out_1M", out_any, m1m, "unw"),
        ("cortes_puros_out_M714", out_any, mm714, "unw"),
        ("cortes_puros_to_low_500k", out_to_low, m500, "unw"),
        ("cortes_puros_to_low_1M", out_to_low, m1m, "unw"),
    ):
        for modo in ("DD_65", "DDD_65_vs_4559"):
            filas_a.extend(_estimar_stacked_out(nom, STACKS_CORTES, mask, yv, modo, pond, -2, 2))

    # 2. Subidas puras de Sucesiones (CAT20, CAN20, RIO20)
    for nom, yv, mask in (
        ("subidas_puras_out_500k", out_any, m500),
        ("subidas_puras_to_low_500k", out_to_low, m500),
        ("subidas_puras_out_1M", out_any, m1m),
    ):
        for modo in ("DD_65", "DDD_65_vs_4559"):
            filas_a.extend(_estimar_stacked_out(nom, STACKS_SUBIDAS, mask, yv, modo, "unw", -2, 2))

    # 3. Foco individual: Cataluña 2020 (subida pura ISD sin tocar IP ni Donaciones)
    for modo in ("DD_65", "DDD_65_vs_4559"):
        filas_a.extend(_estimar_stacked_out("foco_CAT20_out_500k", [STACKS_SUBIDAS[0]], m500, out_any, modo, "unw", -3, 3))

    # 4. Foco individual: Andalucía 2018-2021 (ISD puro) vs 2022-2023 (ISD+IP) — salidas y entradas
    and_stack_full = [("AND_full", "AND", 2018, 2017, 2023, {"AST", "ARA", "CLM", "MAD"})]
    for modo in ("DD_65", "DDD_65_vs_4559"):
        filas_a.extend(_estimar_stacked_out("foco_AND_out_500k", and_stack_full, m500, out_any, modo, "unw", -1, 5))

    # 5. Entradas a Andalucía desde CCAA de alto ISD (2017 -> 2018-21 ISD puro -> 2022-23 ISD+IP)
    m_ent = m500 & (orig_cc != "AND") & (orig_high == 1.0)
    y_ent_and = ((dest_cc == "AND") & (mov_arr == 1.0)).astype(np.float64) * 100.0
    for modo in ("DD_65", "DDD_65_vs_4559"):
        idx = np.where(m_ent & (senior == 1) if modo == "DD_65" else m_ent)[0]
        p_isd = ((t_arr[idx] >= 2018) & (t_arr[idx] <= 2021)).astype(np.float64)
        p_ip = (t_arr[idx] >= 2022).astype(np.float64)
        _, c_inv = np.unique(orig_cc[idx], return_inverse=True)
        D_cc = np.eye(int(c_inv.max()) + 1)[c_inv][:, 1:]
        ctrl = np.column_stack([edad[idx], mujer[idx], log_w[idx]])
        if modo == "DD_65":
            X = np.column_stack([p_isd, p_ip, np.ones(len(idx)), D_cc, ctrl])
        else:
            s_i = senior[idx].astype(np.float64)
            # FE origen x año + senior x origen
            oy = c_inv * 10 + (t_arr[idx] - 2017)
            _, oy_inv = np.unique(oy, return_inverse=True)
            D_oy = np.eye(int(oy_inv.max()) + 1)[oy_inv][:, 1:]
            X = np.column_stack([p_isd * s_i, p_ip * s_i, s_i, D_cc * s_i[:, None], D_oy, np.ones(len(idx)), ctrl])
        res = pooled_ols_cluster(ids_arr[idx], y_ent_and[idx], X, k_interest=2)
        n_mov_in = int(np.sum(y_ent_and[idx] > 0))
        et_in = str(etiqueta_n(n_mov_in))
        for j, lab in enumerate(("POST_18_21_ISD", "POST_22_23_ISD_IP")):
            filas_a.append([
                "foco_AND_in_from_high_500k", modo, "unw", lab,
                round(float(res["coef"][j]), 4), round(float(res["se"][j]), 4),
                round(float(res["p"][j]), 4), "", res["N"], res["G"], et_in,
            ])
        print(f"  foco_AND_in_from_high_500k | {modo:13s} | 18-21={res['coef'][0]:+.3f} pp (p={res['p'][0]:.3f}) | 22-23={res['coef'][1]:+.3f} pp (p={res['p'][1]:.3f}) | n_in={et_in}", flush=True)

    return filas_a


# --------------------------------------------------------------------------- Bloque B: Gravedad bilateral PPML
def correr_bloque_b(con: duckdb.DuckDBPyConnection, cal: dict) -> list[list]:
    print("\n=== BLOQUE B: Modelo Gravitacional Bilateral PPML (Moretti & Wilson 2023) ===", flush=True)
    # Agregación por (orig, dest, t) para cada estrato (edad x riqueza)
    estratos = [
        ("65plus_500k", "edad_prev >= 65 AND w_prev >= 5e5", "suc1m", "ip1m"),
        ("65_74_500k",  "edad_prev BETWEEN 65 AND 74 AND w_prev >= 5e5", "suc1m", "ip1m"),
        ("75plus_500k", "edad_prev >= 75 AND w_prev >= 5e5", "suc1m", "ip1m"),
        ("45_59_500k",  "edad_prev BETWEEN 45 AND 59 AND w_prev >= 5e5", "suc1m", "ip1m"),
        ("65plus_1M",   "edad_prev >= 65 AND w_prev >= 1e6", "suc1m", "ip3m"),
        ("45_59_1M",    "edad_prev BETWEEN 45 AND 59 AND w_prev >= 1e6", "suc1m", "ip3m"),
        ("65plus_M714", "edad_prev >= 65 AND m714_prev = 1", "suc3m", "ip3m"),
        ("45_59_M714",  "edad_prev BETWEEN 45 AND 59 AND m714_prev = 1", "suc3m", "ip3m"),
    ]
    pares = [(o, d) for o in CCS for d in CCS if o != d]
    par_idx = {od: i for i, od in enumerate(pares)}
    anios = list(range(2017, 2024))

    def _tabla_bilateral(cond: str, k_suc: str, k_ip: str, anios_uso: list[int]):
        flujos = dict(con.sql(f"""
            SELECT orig, dest, t, COUNT(*) AS m_unw, SUM(w_cal) AS m_w
            FROM tr_ricos WHERE mov = 1 AND {cond}
            GROUP BY 1, 2, 3
        """).fetchall() and [])
        # Mejor con fetchall directo
        f_unw, f_w = {}, {}
        for o, d, yr, mu, mw in con.sql(f"""
            SELECT orig, dest, t, COUNT(*) AS m_unw, SUM(w_cal) AS m_w
            FROM tr_ricos WHERE mov = 1 AND {cond}
            GROUP BY 1, 2, 3
        """).fetchall():
            f_unw[(CCAA_MAP[o], CCAA_MAP[d], int(yr))] = float(mu)
            f_w[(CCAA_MAP[o], CCAA_MAP[d], int(yr))] = float(mw)
        pob_u, pob_w = {}, {}
        for o, yr, nu, nw in con.sql(f"""
            SELECT orig, t, COUNT(*) AS n_u, SUM(w_cal) AS n_w
            FROM tr_ricos WHERE {cond}
            GROUP BY 1, 2
        """).fetchall():
            pob_u[(CCAA_MAP[o], int(yr))] = float(nu)
            pob_w[(CCAA_MAP[o], int(yr))] = float(nw)

        rows = []
        for yr in anios_uso:
            for o, d in pares:
                co, cd = cal[(o, yr)], cal[(d, yr)]
                d_isd = np.log(1.0 - cd[k_suc]) - np.log(1.0 - co[k_suc])
                d_ip = np.log(1.0 - cd[k_ip]) - np.log(1.0 - co[k_ip])
                d_irpf = np.log(1.0 - cd["irpf"]) - np.log(1.0 - co["irpf"])
                rows.append((
                    o, d, yr, par_idx[(o, d)],
                    f_unw.get((o, d, yr), 0.0), f_w.get((o, d, yr), 0.0),
                    max(1.0, pob_u.get((o, yr), 1.0)), max(1.0, pob_w.get((o, yr), 1.0)),
                    d_isd, d_ip, d_irpf,
                ))
        return rows

    filas_b = []
    # Spec G1: Par FE + Year FE (con control simultáneo de IP e IRPF), en 2017-2023 y en 2017-2021 (pre-IP)
    for nom, cond, ks, kip in estratos:
        for ventana, an_u in (("2017_2023", anios), ("2017_2021_preIP", list(range(2017, 2022)))):
            if ventana == "2017_2021_preIP" and nom not in ("65plus_500k", "45_59_500k", "65plus_1M", "45_59_1M"):
                continue
            rows = _tabla_bilateral(cond, ks, kip, an_u)
            y = np.array([r[4] for r in rows])
            off = np.log(np.array([r[6] for r in rows]))
            pid = np.array([r[3] for r in rows])
            yrv = np.array([r[2] for r in rows])
            # Filtrar pares que nunca tuvieron ningún traslado (no aportan a verosimilitud Poisson con FE de par)
            tot_par = np.bincount(pid, weights=y, minlength=len(pares))
            keep = tot_par[pid] > 0
            y, off, pid, yrv = y[keep], off[keep], pid[keep], yrv[keep]
            X_int = np.column_stack([
                np.array([r[8] for r in rows])[keep],
                np.array([r[9] for r in rows])[keep],
                np.array([r[10] for r in rows])[keep],
            ])
            _, p_inv = np.unique(pid, return_inverse=True)
            _, y_inv = np.unique(yrv, return_inverse=True)
            D_p = np.eye(int(p_inv.max()) + 1)[p_inv]
            D_y = np.eye(int(y_inv.max()) + 1)[y_inv][:, 1:]
            res = ppml_cluster(y, np.column_stack([X_int, D_p, D_y]), off, pid, k_interest=3)
            n_mov = int(round(res["sum_y"]))
            assert n_mov >= MIN_N
            et = str(etiqueta_n(n_mov))
            for j, vnom in enumerate(("eta_ISD_net_of_tax", "eta_IP_net_of_tax", "eta_IRPF_net_of_tax")):
                filas_b.append([
                    "PPML_G1_pairFE", nom, ventana, vnom,
                    round(float(res["coef"][j]), 4), round(float(res["se"][j]), 4),
                    round(float(res["p"][j]), 4), res["N"], res["G"], et,
                ])
            print(f"  G1 {nom:12s} [{ventana:15s}]: eta_ISD={res['coef'][0]:+6.2f} (SE={res['se'][0]:.2f}, p={res['p'][0]:.3f}) | eta_IP={res['coef'][1]:+6.1f} (p={res['p'][1]:.3f}) | mov={n_mov}", flush=True)

    # Spec G2: Apilado por edad (65+ vs 45-59) con FE completos Origen x Año y Destino x Año + Par x Edad!
    for tag, c_sen, c_pla, ks, kip in (
        ("65vs4559_500k", "edad_prev >= 65 AND w_prev >= 5e5", "edad_prev BETWEEN 45 AND 59 AND w_prev >= 5e5", "suc1m", "ip1m"),
        ("65vs4559_1M",   "edad_prev >= 65 AND w_prev >= 1e6", "edad_prev BETWEEN 45 AND 59 AND w_prev >= 1e6", "suc1m", "ip3m"),
        ("65vs4559_M714", "edad_prev >= 65 AND m714_prev = 1", "edad_prev BETWEEN 45 AND 59 AND m714_prev = 1", "suc3m", "ip3m"),
    ):
        for ventana, an_u in (("2017_2023", anios), ("2017_2021_preIP", list(range(2017, 2022)))):
            rs = _tabla_bilateral(c_sen, ks, kip, an_u)
            rp = _tabla_bilateral(c_pla, ks, kip, an_u)
            all_r = [(1, r) for r in rs] + [(0, r) for r in rp]
            y = np.array([r[4] for _, r in all_r])
            off = np.log(np.array([r[6] for _, r in all_r]))
            sen = np.array([s for s, _ in all_r], dtype=np.float64)
            pid = np.array([r[3] for _, r in all_r])
            pa_id = pid * 2 + sen.astype(np.int32)
            # Filtrar pares x edad con sum(y) > 0
            tot_pa = np.bincount(pa_id, weights=y, minlength=len(pares) * 2)
            keep = tot_pa[pa_id] > 0
            y, off, sen, pid, pa_id = y[keep], off[keep], sen[keep], pid[keep], pa_id[keep]
            o_idx = np.array([CCS.index(r[0]) for _, r in all_r])[keep]
            d_idx = np.array([CCS.index(r[1]) for _, r in all_r])[keep]
            yr_i = np.array([r[2] - an_u[0] for _, r in all_r])[keep]
            d_isd = np.array([r[8] for _, r in all_r])[keep]
            d_ip = np.array([r[9] for _, r in all_r])[keep]
            d_irpf = np.array([r[10] for _, r in all_r])[keep]

            # Interacciones con Senior (identificadas incluso con FE completos Origen*Año y Destino*Año!)
            # En ventana 2017_2021_preIP casi no hay variación en IP -> evitar colinealidad omitiendo sen*d_ip
            if ventana == "2017_2021_preIP":
                X_int = np.column_stack([sen * d_isd, sen * d_irpf])
                vnoms = ("diff_eta_ISD_65_vs_4559", "diff_eta_IRPF_65_vs_4559")
            else:
                X_int = np.column_stack([sen * d_isd, sen * d_ip, sen * d_irpf])
                vnoms = ("diff_eta_ISD_65_vs_4559", "diff_eta_IP_65_vs_4559", "diff_eta_IRPF_65_vs_4559")
            _, pa_inv = np.unique(pa_id, return_inverse=True)
            _, oy_inv = np.unique(o_idx * 10 + yr_i, return_inverse=True)
            _, dy_inv = np.unique(d_idx * 10 + yr_i, return_inverse=True)
            D_pa = np.eye(int(pa_inv.max()) + 1)[pa_inv]
            D_oy = np.eye(int(oy_inv.max()) + 1)[oy_inv][:, 1:]
            D_dy = np.eye(int(dy_inv.max()) + 1)[dy_inv][:, 1:]
            res = ppml_cluster(y, np.column_stack([X_int, D_pa, D_oy, D_dy]), off, pid, k_interest=len(vnoms))
            n_mov = int(round(res["sum_y"]))
            et = str(etiqueta_n(n_mov))
            for j, vnom in enumerate(vnoms):
                filas_b.append([
                    "PPML_G2_fullOT_DT_FE", tag, ventana, vnom,
                    round(float(res["coef"][j]), 4), round(float(res["se"][j]), 4),
                    round(float(res["p"][j]), 4), res["N"], res["G"], et,
                ])
            ip_str = f"d_eta_IP={res['coef'][1]:+6.1f} (p={res['p'][1]:.3f})" if len(vnoms) == 3 else "IP=const_pre22"
            print(f"  G2 {tag:14s} [{ventana:15s}]: d_eta_ISD={res['coef'][0]:+6.2f} (SE={res['se'][0]:.2f}, p={res['p'][0]:.3f}) | {ip_str} | mov={n_mov}", flush=True)

    return filas_b


# --------------------------------------------------------------------------- Bloque C: Mecanismos (edad 5 años y familia)
def correr_bloque_c(con: duckdb.DuckDBPyConnection, cal: dict) -> list[list]:
    print("\n=== BLOQUE C: Perfil por 6 bandas de edad (regla de 5 años) y proximidad familiar ===", flush=True)
    filas_c = []
    # 1. Perfil por 6 bandas de edad en salidas desde alto ISD (suc1m >= 5%) hacia bajo ISD (suc1m < 1%)
    # Registrar tabla de tipos por CCAA-año en DuckDB para consulta directa
    cal_rows = [(CCAA_A_COD[cc], yr, v["suc1m"], v["ip3m"]) for (cc, yr), v in cal.items() if 2016 <= yr <= 2023]
    con.sql("CREATE OR REPLACE TEMP TABLE cal_tmp (cc VARCHAR, anio SMALLINT, suc1m DOUBLE, ip3m DOUBLE)")
    con.executemany("INSERT INTO cal_tmp VALUES (?, ?, ?, ?)", cal_rows)

    q_age = """
    SELECT
        CASE WHEN r.edad_prev BETWEEN 35 AND 44 THEN '35-44'
             WHEN r.edad_prev BETWEEN 45 AND 54 THEN '45-54'
             WHEN r.edad_prev BETWEEN 55 AND 64 THEN '55-64'
             WHEN r.edad_prev BETWEEN 65 AND 74 THEN '65-74'
             WHEN r.edad_prev BETWEEN 75 AND 84 THEN '75-84'
             ELSE '85+' END AS banda_edad,
        COUNT(*) AS n_obs,
        SUM(r.mov) AS n_mov,
        100.0 * AVG(r.mov) AS tasa_mov_pct,
        SUM(CASE WHEN r.mov = 1 AND cd.suc1m < 0.01 THEN 1 ELSE 0 END) AS n_to_low,
        100.0 * AVG(CASE WHEN r.mov = 1 AND cd.suc1m < 0.01 THEN 1.0 ELSE 0.0 END) AS tasa_to_low_pct,
        100.0 * AVG(CASE WHEN r.mov = 1 THEN (co.suc1m - cd.suc1m) END) AS ahorro_medio_isd_pp
    FROM tr_ricos r
    JOIN cal_tmp co ON co.cc = r.orig AND co.anio = r.t
    JOIN cal_tmp cd ON cd.cc = r.dest AND cd.anio = r.t
    WHERE co.suc1m >= 0.05 AND r.w_prev >= 5e5
    GROUP BY 1 ORDER BY 1
    """
    for r in con.sql(q_age).fetchall():
        be, nobs, nmov, tmov, nlow, tlow, ahor = r
        et = str(etiqueta_n(nmov)) if nmov >= MIN_N else "<20"
        et_l = str(etiqueta_n(nlow)) if nlow >= MIN_N else "<20"
        print(f"  Alto ISD (>=500k) | {be:5s}: obs={nobs:7,d} mov={et:5s} ({tmov:.3f}%) | a_bajo_ISD={et_l:5s} ({tlow:.3f}%) | ahorro_ISD_entre_movers={ahor:+.2f} pp", flush=True)
        if nmov >= MIN_N:
            filas_c.append(["perfil_edad_alto_isd", be, "tasa_mov_pct", round(tmov, 4), nobs, et])
            filas_c.append(["perfil_edad_alto_isd", be, "ahorro_medio_isd_pp", round(ahor, 3), nobs, et])
        if nlow >= MIN_N:
            filas_c.append(["perfil_edad_alto_isd", be, "tasa_to_low_isd_pct", round(tlow, 4), nobs, et_l])

    # 2. Entre movers desde alto ISD (>=500k): ahorro medio ISD según tenga hijo en destino vs sin hijo en destino
    q_fam = """
    WITH mv AS (
        SELECT r.t, r.IDENPER, r.orig, r.dest, r.edad_prev,
               (co.suc1m - cd.suc1m) * 100.0 AS ahorro_isd_pp,
               (cd.suc1m < 0.01)::INT AS a_bajo_isd
        FROM tr_ricos r
        JOIN cal_tmp co ON co.cc = r.orig AND co.anio = r.t
        JOIN cal_tmp cd ON cd.cc = r.dest AND cd.anio = r.t
        WHERE r.mov = 1 AND co.suc1m >= 0.05 AND r.w_prev >= 5e5 AND r.edad_prev >= 45
    ),
    mv_h AS (
        SELECT m.*,
               MAX(CASE WHEN p.CCAA = m.dest THEN 1 ELSE 0 END) AS hijo_en_dest,
               COUNT(DISTINCT rh.IDEN_HIJO) AS n_hijos_rel
        FROM mv m
        LEFT JOIN rel_h rh ON rh.IDEN_PADRE = m.IDENPER
        LEFT JOIN pb p ON p.IDENPER = rh.IDEN_HIJO AND p.anio = m.t - 1
        GROUP BY 1, 2, 3, 4, 5, 6, 7
    )
    SELECT CASE WHEN edad_prev >= 65 THEN '65+' ELSE '45-64' END AS ge,
           CASE WHEN hijo_en_dest = 1 THEN 'con_hijo_en_destino' ELSE 'sin_hijo_en_destino' END AS prox,
           COUNT(*) AS n_mov,
           100.0 * AVG(a_bajo_isd) AS pct_destino_bajo_isd,
           AVG(ahorro_isd_pp) AS ahorro_medio_isd_pp
    FROM mv_h
    GROUP BY 1, 2 ORDER BY 1, 2
    """
    for r in con.sql(q_fam).fetchall():
        ge, prox, nmov, pbajo, ahor = r
        et = str(etiqueta_n(nmov))
        assert nmov >= MIN_N, f"Violación IEF {ge}/{prox}: {nmov}"
        print(f"  Movers alto ISD ({ge:5s}) | {prox:20s}: n={et:5s} | destino_bajo_ISD={pbajo:.1f}% | ahorro_ISD={ahor:+.2f} pp", flush=True)
        n_pub = nmov if nmov >= 50 else ""
        filas_c.append(["proximidad_vs_fiscal", f"{ge}|{prox}", "pct_destino_bajo_isd", round(pbajo, 2), n_pub, et])
        filas_c.append(["proximidad_vs_fiscal", f"{ge}|{prox}", "ahorro_medio_isd_pp", round(ahor, 3), n_pub, et])

    return filas_c


def main():
    solo_g = "--solo-gravedad" in sys.argv
    cal = _cargar_calendario()
    con = duckdb.connect()
    print("=== Construyendo panel de transiciones de movilidad (2016-2023) ===", flush=True)
    _construir_panel_transiciones(con)

    salidas = []
    if not solo_g:
        fa = correr_bloque_a(con, cal)
        salidas.append(("articulo_b_movilidad_ddd.csv",
                        ["especificacion", "modelo", "ponderacion", "termino", "coef_pp", "se_pp", "p_valor", "pre_p", "N_obs", "G_indiv", "etiqueta_n"],
                        fa))
    fb = correr_bloque_b(con, cal)
    salidas.append(("articulo_b_movilidad_gravedad.csv",
                    ["modelo", "estrato", "ventana", "variable", "coef", "se", "p_valor", "N_celdas", "G_pares", "etiqueta_n"],
                    fb))
    if not solo_g:
        fc = correr_bloque_c(con, cal)
        salidas.append(("articulo_b_movilidad_mecanismos.csv",
                        ["bloque", "grupo", "medida", "valor", "N_obs", "etiqueta_n"],
                        fc))

    for nombre, cab, filas in salidas:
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
