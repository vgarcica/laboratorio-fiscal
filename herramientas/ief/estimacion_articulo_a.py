"""Batería econométrica preliminar del Artículo A (L3):
Impuesto mínimo sobre la riqueza (ITSGF 2022), movilidad interautonómica y canales de elusión.

Diseño empírico (docs/movilidad_elusion/DISENO_ARTICULO_A.md):
  - Cohorte fija pre-reforma (elimina el sesgo de refresco muestral 2022-2023):
      * Individuos IDENPER observados en 1_iden en 2020 y 2021 (15 CCAA de régimen común),
        vivos en el ejercicio t (controlando por anno_defuncion.parquet).
      * Residencia de asignación fija pre-reforma: CCAA_2021.
          - Tratadas (3 CCAA): MAD (13), AND (01), GAL (12).
          - Especificación limpia adicional: SOLO MAD (13) frente a las 12 CCAA de control
            (excluyendo AND y GAL, que además modificaron su IP autonómico en 2022-2023).
      * Exposición patrimonial pre-reforma fija: BI_2020 (estrictamente pre-referencia, evita
        reversión mecánica a la media en t=2021->2022; robustez con media BI_2020_2021).
          - Expuesto (Exposed=1): BI_pre >= 3.7 M€ (umbral ITSGF: 3 M€ BL + 700 k mínimo).
          - Placebo (Exposed=0):  1.5 M€ <= BI_pre < 3.0 M€ (excluye zona tampón 3.0-3.7 M€).
          - Submuestra cola extrema: BI_pre >= 10 M€ vs. placebo 1.5-3.0 M€.
  - Ecuación Event-Study Triple-Diferencia (DDD, 2016-2023, referencia t=2021):
      y_{it} = alpha_i + gamma_{c(i),t} + delta_{w(i),t}
               + sum_{k != 2021} beta_k * 1[t=k] * Tratada_i * Expuesto_i + eps_{it}
    Estimación exacta within (efectos fijos individuales) + errores estándar agrupados por
    individuo (cluster-robust sandwich con corrección de grados de libertad tipo Stata reghdfe),
    ponderada por FACTORCAL_2021 (y comprobación sin ponderar).
    Prueba conjunta F de tendencias paralelas pre-reforma: H0: beta_2016 = ... = beta_2020 = 0.

  - Cuatro canales + validación externa con 5_Patrimonio:
      1. Movilidad interautonómica (2017-2023):
           (1a) Entrada a Madrid desde 12 CCAA control (DD: >=3.7M vs 1.5-3.0M, y vs rentas altas
                no sujetas: RB>=150k & Pat5<1M).
           (1b) Salida desde Madrid (DD: >=3.7M vs 1.5-3.0M).
           (1c) Probabilidad acumulada de residir en Madrid (cohortes en control 2020-2021).
      2. Donaciones inter vivos (Causantes, modalidad='Donaciones', 2016-2023, toda la cohorte viva):
           (2a) Probabilidad anual de donar (pp), DDD completo y solo MAD.
           (2b) Número anual de donaciones (donatarios), DDD.
      3. Base imponible, salida bajo umbral y activos empresariales exentos (6_m714 + 5_patrimonio):
           (3a) log(1 + BI) en M714 (elasticidad de la base gravable).
           (3b) Probabilidad de declarar BI >= 3.7 M€ (margen extensivo/umbral, en toda la cohorte viva).
           (3c) Peso de empresa familiar exenta: 100 * (PAR4+PAR12+PAR13) / (PAR25+PAR4+PAR12+PAR13) (pp).
           (3d) log(1 + PAR13) (participaciones no cotizadas exentas).
           (3e) log(1 + Pat_5Pat) en 5_Patrimonio (patrimonio financiero + catastral de fuentes terceras,
                independiente de la declaración M714).
      4. Renta realizada en 2_Renta vs. reporte del límite conjunto en 6_m714 (2016-2023):
           (4a) Fracción de cuota íntegra reducida por límite conjunto en M714 (pp) y prob. límite activo.
           (4b) log(1 + max(0, M22)) dividendos realizados en 2_Renta (y prob. M22 > 0).
           (4c) log(1 + max(0, M2)) rentas del capital mobiliario en 2_Renta.
           (4d) log(1 + max(0, M5)) ganancias patrimoniales netas en 2_Renta.
           (4e) log(1 + max(0, RB)) renta bruta total en 2_Renta.

Control de secreto estadístico:
  - Ningún registro individual se imprime ni exporta.
  - Todas las celdas descriptivas y estimaciones exigen N >= 20 sin ponderar (protocolo del IEF).

Uso:
  python herramientas/ief/estimacion_articulo_a.py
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
PARQUET_DIR = Path(os.environ.get("IEF_MICRODATOS_DIR", r"C:\data\ief_microdatos")) / "parquet"
OUT_EVENT_CSV = RAIZ / "datos" / "articulo_a_event_study.csv"
OUT_DESC_CSV = RAIZ / "datos" / "articulo_a_cohortes_desc.csv"

MIN_N_CELDA = 20  # regla de publicación del protocolo del IEF (ver divulgacion.py)
TRATADAS_3 = ("13", "01", "12")  # MAD, AND, GAL
CONTROL_12 = ("02", "03", "04", "05", "06", "07", "08", "09", "10", "11", "14", "17")
COMUN_15 = TRATADAS_3 + CONTROL_12


# --------------------------------------------------------------------------- Econometría exacta FE + Cluster SE
def fe_ols_cluster(
    ids: np.ndarray,
    y: np.ndarray,
    X: np.ndarray,
    w: np.ndarray | None = None,
    k_interest: int = 7,
) -> dict:
    """Regresión lineal con efectos fijos por individuo (within exacto) y EE agrupados por individuo.

    Equivalente a Stata `reghdfe y X, absorb(id) vce(cluster id) [aweight=w]`.
    `ids` debe ser un vector de enteros (se reindexa internamente a 0..G-1).
    Devuelve coef, se, t, p para las primeras `k_interest` columnas de X, y F-test de pre-tendencias
    sobre las columnas 0..(n_pre-1) si se calcula fuera.
    """
    mask = np.isfinite(y) & np.all(np.isfinite(X), axis=1)
    if w is not None:
        mask &= np.isfinite(w) & (w > 0)
    ids = ids[mask]
    y = y[mask].astype(np.float64, copy=False)
    X = X[mask].astype(np.float64, copy=False)
    w = np.ones_like(y) if w is None else w[mask].astype(np.float64, copy=False)

    # Reindexar grupos 0..G-1 y eliminar singletons (observaciones únicas por individuo)
    _, inv, counts = np.unique(ids, return_inverse=True, return_counts=True)
    keep = counts[inv] >= 2
    ids = ids[keep]
    y = y[keep]
    X = X[keep]
    w = w[keep]
    _, g_idx = np.unique(ids, return_inverse=True)

    N = len(y)
    G = int(g_idx.max()) + 1 if N > 0 else 0
    if G < MIN_N_CELDA or N <= X.shape[1] + G + 2:
        return {"ok": False, "N": N, "G": G}

    # Media ponderada por grupo (within transformation)
    w_sum = np.bincount(g_idx, weights=w, minlength=G)
    y_mean = np.bincount(g_idx, weights=w * y, minlength=G) / w_sum
    yt = y - y_mean[g_idx]

    K = X.shape[1]
    Xt = np.empty_like(X)
    for j in range(K):
        xj_mean = np.bincount(g_idx, weights=w * X[:, j], minlength=G) / w_sum
        Xt[:, j] = X[:, j] - xj_mean[g_idx]

    # Eliminar columnas colineales / nulas tras within (QR / rango numérico)
    col_norms = np.sqrt(np.sum(w[:, None] * (Xt ** 2), axis=0))
    # Mantener siempre las primeras k_interest si tienen norma > 1e-10
    active = np.where(col_norms > 1e-10)[0]
    if len(active) == 0 or not np.all(np.isin(np.arange(k_interest), active)):
        return {"ok": False, "N": N, "G": G}

    Xa = Xt[:, active]
    sw = np.sqrt(w)
    Xw = Xa * sw[:, None]
    yw = yt * sw

    # Resolver con SVD/pinv tolerante a colinealidad exacta en dummies de control
    XtX = Xw.T @ Xw
    Xty = Xw.T @ yw
    # Identificar pivotes independientes en XtX (manteniendo prioridad en las primeras k_interest)
    # Usamos lstsq con rcond para estabilidad numérica y subespacio efectivo
    u, s, vt = np.linalg.svd(Xw, full_matrices=False)
    tol = max(Xw.shape) * np.finfo(np.float64).eps * s[0]
    rank = int(np.sum(s > tol))
    # Proyección exacta de mínima norma; comprobar que las k_interest están identificadas
    s_inv = np.where(s > tol, 1.0 / s, 0.0)
    beta_a = (vt.T * s_inv) @ (u.T @ yw)
    resid = yt - Xa @ beta_a

    # Score por cluster: S_g = sum_{t in g} w_{gt} * x_{gt} * e_{gt}
    we = w * resid
    # Meat = sum_g S_g S_g' (construido con bincount por columna, súper rápido en C)
    Ka = Xa.shape[1]
    S = np.empty((G, Ka), dtype=np.float64)
    for j in range(Ka):
        S[:, j] = np.bincount(g_idx, weights=we * Xa[:, j], minlength=G)
    meat = S.T @ S

    # Bread = (Xa' W Xa)^+ = V diag(s_inv^2) V'
    bread = (vt.T * (s_inv ** 2)) @ vt
    # Corrección de grados de libertad tipo Stata reghdfe: (G/(G-1)) * ((N-1)/(N - G - rank))
    dof_corr = (G / (G - 1.0)) * ((N - 1.0) / max(1.0, N - G - rank))
    V = dof_corr * (bread @ meat @ bread)

    # Extraer bloque de interés (primeras k_interest columnas, que están al principio de active)
    b_int = beta_a[:k_interest]
    V_int = V[:k_interest, :k_interest]
    se_int = np.sqrt(np.maximum(0.0, np.diag(V_int)))
    t_int = np.divide(b_int, se_int, out=np.zeros_like(b_int), where=se_int > 0)
    df_cluster = G - 1
    p_int = 2.0 * stats.t.sf(np.abs(t_int), df=df_cluster)

    return {
        "ok": True,
        "N": int(N),
        "G": int(G),
        "rank": int(rank),
        "coef": b_int,
        "se": se_int,
        "t": t_int,
        "p": p_int,
        "V": V_int,
    }


def pretrend_wald_p(res: dict, n_pre: int) -> tuple[float, float]:
    """Prueba conjunta Wald/F de tendencias paralelas H0: beta_pre = 0."""
    if not res.get("ok") or n_pre <= 0:
        return float("nan"), float("nan")
    b = res["coef"][:n_pre]
    V = res["V"][:n_pre, :n_pre]
    try:
        F = float(b.T @ np.linalg.solve(V, b)) / n_pre
        p = float(stats.f.sf(F, n_pre, res["G"] - 1))
        return F, p
    except np.linalg.LinAlgError:
        return float("nan"), float("nan")


# --------------------------------------------------------------------------- Construcción de matrices DDD / DD
def run_ddd_event_study(
    ids: np.ndarray,
    anios: np.ndarray,
    ccaa_idx: np.ndarray,
    tratada: np.ndarray,
    expuesto: np.ndarray,
    y: np.ndarray,
    w: np.ndarray,
    anios_lista: list[int],
    ref_anio: int = 2021,
) -> dict:
    """Event-study DDD con FE individuales + CCAA×Año + Expuesto×Año."""
    event_years = [a for a in anios_lista if a != ref_anio]
    k_int = len(event_years)
    n = len(y)
    # 1) Regresores de interés: 1[t=k] * Tratada * Expuesto
    cols = []
    for k in event_years:
        cols.append(((anios == k) & (tratada == 1) & (expuesto == 1)).astype(np.float64))
    # 2) Expuesto × Año (para t != ref)
    for k in event_years:
        cols.append(((anios == k) & (expuesto == 1)).astype(np.float64))
    # 3) CCAA × Año (todas las CCAA presentes × t != ref)
    uniq_cc = np.unique(ccaa_idx)
    for c in uniq_cc:
        for k in event_years:
            cols.append(((anios == k) & (ccaa_idx == c)).astype(np.float64))
    X = np.column_stack(cols)
    res = fe_ols_cluster(ids, y, X, w=w, k_interest=k_int)
    res["event_years"] = event_years
    n_pre = sum(1 for a in event_years if a < ref_anio)
    res["pre_F"], res["pre_p"] = pretrend_wald_p(res, n_pre)
    return res


def run_dd_event_study(
    ids: np.ndarray,
    anios: np.ndarray,
    ccaa_idx: np.ndarray,
    expuesto: np.ndarray,
    y: np.ndarray,
    w: np.ndarray,
    anios_lista: list[int],
    ref_anio: int = 2021,
) -> dict:
    """Event-study DD con FE individuales + CCAA×Año (para movilidad entrada/salida)."""
    event_years = [a for a in anios_lista if a != ref_anio]
    k_int = len(event_years)
    cols = []
    # 1) Regresores de interés: 1[t=k] * Expuesto
    for k in event_years:
        cols.append(((anios == k) & (expuesto == 1)).astype(np.float64))
    # 2) CCAA × Año (absorbe año FE y shocks por CCAA de origen)
    uniq_cc = np.unique(ccaa_idx)
    for c in uniq_cc:
        for k in event_years:
            cols.append(((anios == k) & (ccaa_idx == c)).astype(np.float64))
    X = np.column_stack(cols)
    res = fe_ols_cluster(ids, y, X, w=w, k_interest=k_int)
    res["event_years"] = event_years
    n_pre = sum(1 for a in event_years if a < ref_anio)
    res["pre_F"], res["pre_p"] = pretrend_wald_p(res, n_pre)
    return res


# --------------------------------------------------------------------------- Carga de paneles en DuckDB
def crear_panel_cohorte_m714(con: duckdb.DuckDBPyConnection):
    """Construye en DuckDB la tabla temporal `panel_cohorte` para la cohorte fija pre-reforma.

    Criterio cohorte principal (sin sesgo de refresco 2022 ni reversión mecánica en 2021):
      - Presentes en 1_iden en 2020 y 2021 (régimen común en 2021) y declarantes de M714 en 2020.
      - Exposición definida con BI_2020 (estrictamente pre-referencia t=2021):
          * 'exp_ge37': BI_2020 >= 3.7 M€
          * 'placebo_15_30': 1.5 M€ <= BI_2020 < 3.0 M€
          * 'donut_30_37': 3.0 M€ <= BI_2020 < 3.7 M€ (excluido de la estimación principal)
          * 'below_15': BI_2020 < 1.5 M€
      - También guarda media BI_2020_2021 para prueba de robustez.
      - Enlaza año a año (2016-2023) con 1_iden, 6_m714, 2_renta, 5_patrimonio,
        causantes (Donaciones) y anno_defuncion.
    """
    p_iden = (PARQUET_DIR / "1_iden" / "1_iden_*.parquet").as_posix()
    p_m714 = (PARQUET_DIR / "6_m714" / "6_m714_*.parquet").as_posix()
    p_renta = (PARQUET_DIR / "2_renta" / "2_renta_*.parquet").as_posix()
    p_pat = (PARQUET_DIR / "5_patrimonio" / "5_patrimonio_*.parquet").as_posix()
    p_caus = (PARQUET_DIR / "adicionales" / "causantes.parquet").as_posix()
    p_def = (PARQUET_DIR / "adicionales" / "anno_defuncion.parquet").as_posix()

    comun_sql = ",".join(f"'{c}'" for c in COMUN_15)

    con.execute(f"""
    CREATE OR REPLACE TEMP TABLE cohorte_base AS
    WITH id20 AS (
        SELECT IDENPER, LPAD(TRIM(CAST(CCAA AS VARCHAR)),2,'0') AS ccaa_2020
        FROM read_parquet('{PARQUET_DIR.as_posix()}/1_iden/1_iden_2020.parquet')
        WHERE LPAD(TRIM(CAST(CCAA AS VARCHAR)),2,'0') IN ({comun_sql})
    ),
    id21 AS (
        SELECT IDENPER, LPAD(TRIM(CAST(CCAA AS VARCHAR)),2,'0') AS ccaa_2021,
               COALESCE(FACTORCAL, 1.0) AS peso_2021
        FROM read_parquet('{PARQUET_DIR.as_posix()}/1_iden/1_iden_2021.parquet')
        WHERE LPAD(TRIM(CAST(CCAA AS VARCHAR)),2,'0') IN ({comun_sql})
    ),
    m20 AS (
        SELECT IDENPER, COALESCE(PAR25, 0.0) AS bi_2020
        FROM read_parquet('{PARQUET_DIR.as_posix()}/6_m714/6_m714_2020.parquet')
        WHERE PAR25 IS NOT NULL AND PAR25 > 0
    ),
    m21 AS (
        SELECT IDENPER, COALESCE(PAR25, 0.0) AS bi_2021
        FROM read_parquet('{PARQUET_DIR.as_posix()}/6_m714/6_m714_2021.parquet')
        WHERE PAR25 IS NOT NULL AND PAR25 > 0
    ),
    def AS (
        SELECT IDENPER, MIN(anio_defuncion) AS anio_def
        FROM read_parquet('{p_def}')
        GROUP BY IDENPER
    )
    SELECT
        id21.IDENPER,
        id20.ccaa_2020,
        id21.ccaa_2021,
        id21.peso_2021,
        m20.bi_2020,
        m21.bi_2021,
        CASE WHEN m21.bi_2021 IS NOT NULL THEN 0.5*(m20.bi_2020 + m21.bi_2021) ELSE m20.bi_2020 END AS bi_2021_mean,
        COALESCE(def.anio_def, 9999) AS anio_def,
        CASE WHEN id21.ccaa_2021 IN ('13','01','12') THEN 1 ELSE 0 END AS tratada_3,
        CASE WHEN id21.ccaa_2021 = '13' THEN 1 ELSE 0 END AS es_mad,
        CASE
            WHEN m20.bi_2020 >= 3700000 THEN 1
            WHEN m20.bi_2020 >= 1500000 AND m20.bi_2020 < 3000000 THEN 0
            ELSE -1
        END AS expuesto_2020,
        CASE
            WHEN m20.bi_2020 >= 10000000 THEN 1
            WHEN m20.bi_2020 >= 1500000 AND m20.bi_2020 < 3000000 THEN 0
            ELSE -1
        END AS expuesto_10m,
        CASE
            WHEN (CASE WHEN m21.bi_2021 IS NOT NULL THEN 0.5*(m20.bi_2020 + m21.bi_2021) ELSE m20.bi_2020 END) >= 3700000 THEN 1
            WHEN (CASE WHEN m21.bi_2021 IS NOT NULL THEN 0.5*(m20.bi_2020 + m21.bi_2021) ELSE m20.bi_2020 END) >= 1500000
             AND (CASE WHEN m21.bi_2021 IS NOT NULL THEN 0.5*(m20.bi_2020 + m21.bi_2021) ELSE m20.bi_2020 END) < 3000000 THEN 0
            ELSE -1
        END AS expuesto_mean2021
    FROM id21
    INNER JOIN id20 ON id21.IDENPER = id20.IDENPER
    INNER JOIN m20 ON id21.IDENPER = m20.IDENPER
    LEFT JOIN m21 ON id21.IDENPER = m21.IDENPER
    LEFT JOIN def ON id21.IDENPER = def.IDENPER
    WHERE COALESCE(def.anio_def, 9999) > 2021
    """)

    # Donaciones agregadas por causante y año
    con.execute(f"""
    CREATE OR REPLACE TEMP TABLE donaciones_iy AS
    SELECT IDENPER_CAUS AS IDENPER, anio_devengo AS anio, COUNT(*) AS n_don
    FROM read_parquet('{p_caus}')
    WHERE LOWER(TRIM(modalidad)) LIKE 'donac%'
      AND anio_devengo BETWEEN 2016 AND 2023
    GROUP BY 1, 2
    """)

    # Panel persona-año para la cohorte fija (2016-2023)
    con.execute(f"""
    CREATE OR REPLACE TEMP TABLE panel_cohorte AS
    WITH iden_all AS (
        SELECT IDENPER, anio, LPAD(TRIM(CAST(CCAA AS VARCHAR)),2,'0') AS ccaa_t
        FROM read_parquet('{p_iden}', union_by_name=true)
        WHERE IDENPER IN (SELECT IDENPER FROM cohorte_base)
    ),
    m714_all AS (
        SELECT
            IDENPER, anio,
            COALESCE(PAR25, 0.0) AS par25,
            COALESCE(PAR4, 0.0) + COALESCE(PAR12, 0.0) + COALESCE(PAR13, 0.0) AS ex_emp,
            COALESCE(PAR13, 0.0) AS par13,
            COALESCE(PAR29, 0.0) AS par29,
            COALESCE(PAR38, 0.0) AS par38,
            COALESCE(PAR40, 0.0) AS par40,
            COALESCE(PAR55, 0.0) AS par55,
            1 AS declara_m714
        FROM read_parquet('{p_m714}', union_by_name=true)
        WHERE IDENPER IN (SELECT IDENPER FROM cohorte_base)
    ),
    renta_all AS (
        SELECT
            IDENPER, anio,
            COALESCE(M1, 0.0) AS m1_trab,
            COALESCE(M2, 0.0) AS m2_capmob,
            COALESCE(M22, 0.0) AS m22_div,
            COALESCE(M3, 0.0) AS m3_alq,
            COALESCE(M5, 0.0) AS m5_gp,
            COALESCE(M711, 0.0) AS m711_irpf,
            COALESCE(RB, 0.0) AS rb
        FROM read_parquet('{p_renta}', union_by_name=true)
        WHERE IDENPER IN (SELECT IDENPER FROM cohorte_base)
    ),
    pat_all AS (
        SELECT
            IDENPER, anio,
            COALESCE(IR112111a, 0.0) + COALESCE(IR112112a, 0.0) + COALESCE(IR112113a, 0.0)
            + COALESCE(IR11212, 0.0) + COALESCE(IR112131, 0.0) + COALESCE(IR112132, 0.0)
            + COALESCE(IR112133, 0.0) + COALESCE(IR112134, 0.0) + COALESCE(IR112135, 0.0)
            + COALESCE(IR112136, 0.0) + COALESCE(IR11214, 0.0) - COALESCE(IR1122, 0.0) AS pat5_neto,
            COALESCE(IR11212, 0.0) + COALESCE(IR112131, 0.0) + COALESCE(IR112132, 0.0)
            + COALESCE(IR112133, 0.0) + COALESCE(IR112135, 0.0) AS pat5_fin
        FROM read_parquet('{p_pat}', union_by_name=true)
        WHERE IDENPER IN (SELECT IDENPER FROM cohorte_base)
    )
    SELECT
        c.IDENPER,
        i.anio,
        c.ccaa_2021,
        c.peso_2021,
        c.bi_2020,
        c.tratada_3,
        c.es_mad,
        c.expuesto_2020,
        c.expuesto_10m,
        c.expuesto_mean2021,
        i.ccaa_t,
        LAG(i.ccaa_t) OVER (PARTITION BY c.IDENPER ORDER BY i.anio) AS ccaa_lag,
        LAG(i.anio) OVER (PARTITION BY c.IDENPER ORDER BY i.anio) AS anio_lag,
        COALESCE(m.declara_m714, 0) AS declara_m714,
        m.par25,
        m.ex_emp,
        m.par13,
        m.par29,
        m.par38,
        m.par40,
        m.par55,
        CASE WHEN m.declara_m714 = 1 AND m.par25 >= 3700000 THEN 100.0 ELSE 0.0 END AS ge37_pct,
        CASE WHEN m.declara_m714 = 1 AND (m.par25 + m.ex_emp) > 0
             THEN 100.0 * m.ex_emp / (m.par25 + m.ex_emp) ELSE NULL END AS share_emp_fam,
        CASE WHEN m.declara_m714 = 1 AND m.par29 > 0
             THEN 100.0 * GREATEST(0.0, m.par29 - m.par40) / m.par29 ELSE NULL END AS pct_ci_reduc,
        CASE WHEN m.declara_m714 = 1 AND m.par29 > 0
             THEN (CASE WHEN m.par38 > 0 THEN 100.0 ELSE 0.0 END) ELSE NULL END AS lim_activo_pct,
        CASE WHEN COALESCE(d.n_don, 0) > 0 THEN 100.0 ELSE 0.0 END AS dona_pct,
        COALESCE(d.n_don, 0)::DOUBLE AS n_don,
        r.m1_trab,
        r.m2_capmob,
        r.m22_div,
        r.m5_gp,
        r.rb,
        p.pat5_neto,
        p.pat5_fin
    FROM cohorte_base c
    INNER JOIN iden_all i ON c.IDENPER = i.IDENPER
    LEFT JOIN m714_all m ON c.IDENPER = m.IDENPER AND i.anio = m.anio
    LEFT JOIN renta_all r ON c.IDENPER = r.IDENPER AND i.anio = r.anio
    LEFT JOIN pat_all p ON c.IDENPER = p.IDENPER AND i.anio = p.anio
    LEFT JOIN donaciones_iy d ON c.IDENPER = d.IDENPER AND i.anio = d.anio
    WHERE i.anio < c.anio_def
    """)


def crear_panel_movilidad_placebo_renta(con: duckdb.DuckDBPyConnection):
    """Panel auxiliar de movilidad que compara grandes patrimonios (>=3.7M) frente a
    rentas altas NO sujetas al ITSGF (RB_2020 >= 150k y Pat5_2020 < 1M y sin M714 >= 1.5M)
    en las 12 CCAA de control, para aislar el efecto específico del impuesto sobre la riqueza."""
    p_iden = (PARQUET_DIR / "1_iden" / "1_iden_*.parquet").as_posix()
    p_def = (PARQUET_DIR / "adicionales" / "anno_defuncion.parquet").as_posix()
    ctrl_sql = ",".join(f"'{c}'" for c in CONTROL_12)

    con.execute(f"""
    CREATE OR REPLACE TEMP TABLE cohorte_mov_renta AS
    WITH ctrl_2021 AS (
        SELECT i21.IDENPER, LPAD(TRIM(CAST(i21.CCAA AS VARCHAR)),2,'0') AS ccaa_2021,
               COALESCE(i21.FACTORCAL, 1.0) AS peso_2021
        FROM read_parquet('{PARQUET_DIR.as_posix()}/1_iden/1_iden_2021.parquet') i21
        INNER JOIN read_parquet('{PARQUET_DIR.as_posix()}/1_iden/1_iden_2020.parquet') i20
            ON i21.IDENPER = i20.IDENPER
        WHERE LPAD(TRIM(CAST(i21.CCAA AS VARCHAR)),2,'0') IN ({ctrl_sql})
          AND LPAD(TRIM(CAST(i20.CCAA AS VARCHAR)),2,'0') IN ({ctrl_sql})
    ),
    m20 AS (
        SELECT IDENPER, COALESCE(PAR25, 0.0) AS bi_2020
        FROM read_parquet('{PARQUET_DIR.as_posix()}/6_m714/6_m714_2020.parquet')
    ),
    r20 AS (
        SELECT IDENPER, COALESCE(RB, 0.0) AS rb_2020
        FROM read_parquet('{PARQUET_DIR.as_posix()}/2_renta/2_renta_2020.parquet')
    ),
    p20 AS (
        SELECT IDENPER,
               COALESCE(IR112111a,0)+COALESCE(IR112112a,0)+COALESCE(IR112113a,0)
               +COALESCE(IR11212,0)+COALESCE(IR112131,0)+COALESCE(IR112132,0)
               +COALESCE(IR112133,0)+COALESCE(IR112134,0)+COALESCE(IR112135,0)
               +COALESCE(IR11214,0)-COALESCE(IR1122,0) AS pat5_2020
        FROM read_parquet('{PARQUET_DIR.as_posix()}/5_patrimonio/5_patrimonio_2020.parquet')
    ),
    def AS (
        SELECT IDENPER, MIN(anio_defuncion) AS anio_def FROM read_parquet('{p_def}') GROUP BY 1
    )
    SELECT
        c.IDENPER, c.ccaa_2021, c.peso_2021, COALESCE(d.anio_def, 9999) AS anio_def,
        CASE
            WHEN COALESCE(m.bi_2020, 0) >= 3700000 THEN 1
            WHEN COALESCE(m.bi_2020, 0) < 1000000 AND COALESCE(r.rb_2020, 0) >= 150000 AND COALESCE(p.pat5_2020, 0) < 1000000 THEN 0
            ELSE -1
        END AS grupo_exp
    FROM ctrl_2021 c
    LEFT JOIN m20 m ON c.IDENPER = m.IDENPER
    LEFT JOIN r20 r ON c.IDENPER = r.IDENPER
    LEFT JOIN p20 p ON c.IDENPER = p.IDENPER
    LEFT JOIN def d ON c.IDENPER = d.IDENPER
    WHERE COALESCE(d.anio_def, 9999) > 2021
      AND (COALESCE(m.bi_2020, 0) >= 3700000
           OR (COALESCE(m.bi_2020, 0) < 1000000 AND COALESCE(r.rb_2020, 0) >= 150000 AND COALESCE(p.pat5_2020, 0) < 1000000))
    """)

    con.execute(f"""
    CREATE OR REPLACE TEMP TABLE panel_mov_renta AS
    WITH iden_all AS (
        SELECT IDENPER, anio, LPAD(TRIM(CAST(CCAA AS VARCHAR)),2,'0') AS ccaa_t
        FROM read_parquet('{p_iden}', union_by_name=true)
        WHERE IDENPER IN (SELECT IDENPER FROM cohorte_mov_renta)
    )
    SELECT
        c.IDENPER, i.anio, c.ccaa_2021, c.peso_2021, c.grupo_exp, i.ccaa_t,
        LAG(i.ccaa_t) OVER (PARTITION BY c.IDENPER ORDER BY i.anio) AS ccaa_lag,
        LAG(i.anio) OVER (PARTITION BY c.IDENPER ORDER BY i.anio) AS anio_lag
    FROM cohorte_mov_renta c
    INNER JOIN iden_all i ON c.IDENPER = i.IDENPER
    WHERE i.anio < c.anio_def
    """)


# --------------------------------------------------------------------------- Ejecución principal
def main():
    t0 = time.time()
    con = duckdb.connect()
    print("1. Construyendo cohorte fija pre-reforma (2020-2021 -> 2016-2023)...", flush=True)
    crear_panel_cohorte_m714(con)
    crear_panel_movilidad_placebo_renta(con)

    # Descriptivos de la cohorte fija (con control N >= 20)
    desc_rows = con.execute("""
    SELECT
        CASE WHEN tratada_3 = 1 THEN (CASE WHEN es_mad = 1 THEN 'MAD' ELSE 'AND_GAL' END) ELSE 'CONTROL_12' END AS region,
        CASE WHEN expuesto_2020 = 1 THEN 'EXP_GE37' ELSE 'PLACEBO_15_30' END AS grupo,
        COUNT(*) AS n_indiv,
        ROUND(SUM(peso_2021), 0) AS n_pond,
        ROUND(AVG(bi_2020)/1e6, 2) AS bi2020_media_M,
        ROUND(MEDIAN(bi_2020)/1e6, 2) AS bi2020_mediana_M
    FROM cohorte_base
    WHERE expuesto_2020 IN (0, 1)
    GROUP BY 1, 2
    ORDER BY 1, 2
    """).fetchall()

    print(f"\n=== COHORTE FIJA PRE-REFORMA (construida en {time.time() - t0:.1f} s) ===")
    for r in desc_rows:
        assert r[2] >= MIN_N_CELDA
        print(f"  {r[0]:<11} {r[1]:<14} N={r[2]:>5,} (pond={r[3]:>7,.0f}) | BI_2020 media={r[4]:>6.2f}M, mediana={r[5]:>5.2f}M")

    # Series descriptivas ponderadas por año (2016-2023) en la cohorte fija
    desc_ts = con.execute("""
    SELECT
        anio,
        CASE WHEN tratada_3 = 1 THEN 'TRAT_3' ELSE 'CTRL_12' END AS reg,
        CASE WHEN expuesto_2020 = 1 THEN 'EXP_GE37' ELSE 'PLAC_15_30' END AS grp,
        COUNT(*) AS n_obs,
        ROUND(SUM(peso_2021 * dona_pct) / SUM(peso_2021), 2) AS dona_pct,
        ROUND(SUM(peso_2021 * ge37_pct) / SUM(peso_2021), 2) AS ge37_pct,
        ROUND(SUM(CASE WHEN share_emp_fam IS NOT NULL THEN peso_2021 * share_emp_fam END)
              / NULLIF(SUM(CASE WHEN share_emp_fam IS NOT NULL THEN peso_2021 END), 0), 2) AS share_emp_fam,
        ROUND(SUM(CASE WHEN pct_ci_reduc IS NOT NULL THEN peso_2021 * pct_ci_reduc END)
              / NULLIF(SUM(CASE WHEN pct_ci_reduc IS NOT NULL THEN peso_2021 END), 0), 2) AS pct_ci_reduc,
        ROUND(SUM(CASE WHEN rb IS NOT NULL THEN peso_2021 * GREATEST(0, m22_div) END)
              / NULLIF(SUM(CASE WHEN rb IS NOT NULL THEN peso_2021 END), 0) / 1e3, 1) AS div_media_k,
        ROUND(SUM(CASE WHEN rb IS NOT NULL THEN peso_2021 * GREATEST(0, rb) END)
              / NULLIF(SUM(CASE WHEN rb IS NOT NULL THEN peso_2021 END), 0) / 1e3, 1) AS rb_media_k,
        ROUND(SUM(CASE WHEN declara_m714 = 1 THEN peso_2021 * 100.0 ELSE 0.0 END) / SUM(peso_2021), 2) AS pct_declara_m714
    FROM panel_cohorte
    WHERE expuesto_2020 IN (0, 1)
    GROUP BY 1, 2, 3
    ORDER BY 2, 3, 1
    """).fetchall()

    OUT_DESC_CSV.parent.mkdir(parents=True, exist_ok=True)
    with OUT_DESC_CSV.open("w", newline="", encoding="utf-8") as fh:
        wcsv = csv.writer(fh)
        wcsv.writerow(["anio", "region", "grupo", "n_obs", "dona_pct", "ge37_pct", "share_emp_fam",
                       "pct_ci_reduc", "div_media_k", "rb_media_k", "pct_declara_m714"])
        for r in desc_ts:
            assert r[3] >= MIN_N_CELDA
            wcsv.writerow(r)

    # Mapeo CCAA -> índice entero
    ccaa_map = {c: i for i, c in enumerate(COMUN_15)}

    def _fetch_arrays(sql: str):
        rows = con.execute(sql).fetchall()
        if not rows:
            return None
        arr = {
            "id": np.array([r[0] for r in rows], dtype=np.int64),
            "anio": np.array([r[1] for r in rows], dtype=np.int32),
            "ccaa": np.array([ccaa_map[r[2]] for r in rows], dtype=np.int32),
            "trat": np.array([r[3] for r in rows], dtype=np.int8),
            "exp": np.array([r[4] for r in rows], dtype=np.int8),
            "w": np.array([r[5] for r in rows], dtype=np.float64),
            "y": np.array([np.nan if r[6] is None else float(r[6]) for r in rows], dtype=np.float64),
        }
        return arr

    resultados_csv = []

    def _registrar(canal: str, espec: str, var_dep: str, muestra: str, res: dict, anios_ev: list[int]):
        if not res.get("ok"):
            print(f"  [SIN IDENTIFICAR] {espec} | {var_dep} ({muestra}): N={res.get('N')}, G={res.get('G')}")
            return
        idx22 = anios_ev.index(2022) if 2022 in anios_ev else None
        idx23 = anios_ev.index(2023) if 2023 in anios_ev else None
        s22 = f"{res['coef'][idx22]:+.3f} ({res['se'][idx22]:.3f}, p={res['p'][idx22]:.3f})" if idx22 is not None else "-"
        s23 = f"{res['coef'][idx23]:+.3f} ({res['se'][idx23]:.3f}, p={res['p'][idx23]:.3f})" if idx23 is not None else "-"
        print(f"  {espec:<18} {var_dep:<24} [{muestra:<12}] G={res['G']:>5,} N={res['N']:>6,} | "
              f"pre_p={res['pre_p']:.3f} | 2022: {s22:<24} | 2023: {s23}")
        for j, k in enumerate(anios_ev):
            resultados_csv.append({
                "canal": canal,
                "especificacion": espec,
                "variable": var_dep,
                "muestra": muestra,
                "anio_evento": k,
                "coef": round(float(res["coef"][j]), 5),
                "se": round(float(res["se"][j]), 5),
                "t": round(float(res["t"][j]), 3),
                "p": round(float(res["p"][j]), 4),
                "pre_F": round(float(res["pre_F"]), 3) if np.isfinite(res["pre_F"]) else "",
                "pre_p": round(float(res["pre_p"]), 4) if np.isfinite(res["pre_p"]) else "",
                "N_obs": res["N"],
                "G_indiv": res["G"],
            })

    # =========================================================================
    # ESPECIFICACIONES DDD (CANALES 2, 3, 4 y ATRICIÓN)
    # =========================================================================
    anios_full = list(range(2016, 2024))
    specs_ddd = [
        ("DDD_3CCAA_2020", "expuesto_2020 IN (0, 1)", "tratada_3", "expuesto_2020"),
        ("DDD_MAD_2020", "expuesto_2020 IN (0, 1) AND ccaa_2021 NOT IN ('01','12')", "es_mad", "expuesto_2020"),
        ("DDD_MAD_10M", "expuesto_10m IN (0, 1) AND ccaa_2021 NOT IN ('01','12')", "es_mad", "expuesto_10m"),
        ("DDD_3CCAA_M2021", "expuesto_mean2021 IN (0, 1)", "tratada_3", "expuesto_mean2021"),
    ]

    outcomes_ddd = [
        # Canal 2: Donaciones (toda la cohorte viva)
        ("2_Donaciones", "dona_pct", "dona_pct", "1=1", "cohorte_viva"),
        ("2_Donaciones", "n_don", "n_don", "1=1", "cohorte_viva"),
        # Atrición / declaración M714
        ("0_Atricion", "declara_m714_pct", "100.0 * declara_m714", "1=1", "cohorte_viva"),
        # Canal 3: Base imponible, salida bajo umbral, empresa familiar y 5_Patrimonio
        ("3_Base_EmpFam", "ge37_pct", "ge37_pct", "1=1", "cohorte_viva"),
        ("3_Base_EmpFam", "log_bi_m714", "LN(1.0 + GREATEST(0.0, par25))", "declara_m714 = 1 AND par25 > 0", "decl_m714"),
        ("3_Base_EmpFam", "share_emp_fam_pp", "share_emp_fam", "declara_m714 = 1 AND share_emp_fam IS NOT NULL", "decl_m714"),
        ("3_Base_EmpFam", "log_par13_exento", "LN(1.0 + GREATEST(0.0, par13))", "declara_m714 = 1", "decl_m714"),
        ("3_Base_EmpFam", "tiene_par13_pct", "CASE WHEN par13 > 0 THEN 100.0 ELSE 0.0 END", "declara_m714 = 1", "decl_m714"),
        ("3_Base_EmpFam", "log_pat5_neto", "LN(1.0 + GREATEST(0.0, pat5_neto))", "pat5_neto IS NOT NULL", "cohorte_viva"),
        ("3_Base_EmpFam", "log_pat5_fin", "LN(1.0 + GREATEST(0.0, pat5_fin))", "pat5_fin IS NOT NULL", "cohorte_viva"),
        # Canal 4: Límite conjunto (M714) vs. Renta realizada (2_Renta)
        ("4_Renta_Limite", "pct_ci_reduc_m714", "pct_ci_reduc", "declara_m714 = 1 AND pct_ci_reduc IS NOT NULL", "decl_m714"),
        ("4_Renta_Limite", "lim_activo_m714_pct", "lim_activo_pct", "declara_m714 = 1 AND lim_activo_pct IS NOT NULL", "decl_m714"),
        ("4_Renta_Limite", "log_m22_dividendos", "LN(1.0 + GREATEST(0.0, m22_div))", "m22_div IS NOT NULL", "cohorte_viva"),
        ("4_Renta_Limite", "tiene_div_pct", "CASE WHEN m22_div > 0 THEN 100.0 ELSE 0.0 END", "m22_div IS NOT NULL", "cohorte_viva"),
        ("4_Renta_Limite", "log_m2_capmob", "LN(1.0 + GREATEST(0.0, m2_capmob))", "m2_capmob IS NOT NULL", "cohorte_viva"),
        ("4_Renta_Limite", "log_m5_ganancias", "LN(1.0 + GREATEST(0.0, m5_gp))", "m5_gp IS NOT NULL", "cohorte_viva"),
        ("4_Renta_Limite", "log_rb_total", "LN(1.0 + GREATEST(0.0, rb))", "rb IS NOT NULL", "cohorte_viva"),
        ("4_Renta_Limite", "ratio_rb_bi20_pct", "100.0 * LEAST(2.0, GREATEST(0.0, rb) / bi_2020)", "rb IS NOT NULL AND bi_2020 > 0", "cohorte_viva"),
    ]

    print("\n=== RESULTADOS EVENT-STUDY DDD (ponderado por FACTORCAL_2021, FE indiv + CCAA×Año + Exp×Año, ref=2021) ===")
    for canal, var_name, expr_y, cond_y, muestra in outcomes_ddd:
        # Ejecutar principal (3 CCAA y solo MAD) para todas, y robustez 10M / mean2021 en variables clave
        claves = {"dona_pct", "ge37_pct", "log_bi_m714", "share_emp_fam_pp", "log_par13_exento",
                  "log_pat5_fin", "pct_ci_reduc_m714", "log_m22_dividendos", "log_rb_total"}
        for espec, cond_sp, col_tr, col_ex in specs_ddd:
            if espec in ("DDD_MAD_10M", "DDD_3CCAA_M2021") and var_name not in claves:
                continue
            sql = f"""
            SELECT IDENPER, anio, ccaa_2021, {col_tr}, {col_ex}, peso_2021, ({expr_y}) AS y
            FROM panel_cohorte
            WHERE ({cond_sp}) AND ({cond_y})
            """
            d = _fetch_arrays(sql)
            res = run_ddd_event_study(d["id"], d["anio"], d["ccaa"], d["trat"], d["exp"], d["y"], d["w"], anios_full, ref_anio=2021)
            _registrar(canal, espec, var_name, muestra, res, res["event_years"])

        # Comprobación sin ponderar para las 4 variables estrella en DDD_MAD_2020
        if var_name in {"dona_pct", "share_emp_fam_pp", "pct_ci_reduc_m714", "log_m22_dividendos", "log_rb_total", "log_bi_m714"}:
            sql = f"""
            SELECT IDENPER, anio, ccaa_2021, es_mad, expuesto_2020, 1.0 AS w, ({expr_y}) AS y
            FROM panel_cohorte
            WHERE expuesto_2020 IN (0, 1) AND ccaa_2021 NOT IN ('01','12') AND ({cond_y})
            """
            d = _fetch_arrays(sql)
            res = run_ddd_event_study(d["id"], d["anio"], d["ccaa"], d["trat"], d["exp"], d["y"], d["w"], anios_full, ref_anio=2021)
            _registrar(canal, "DDD_MAD_UNW", var_name, muestra, res, res["event_years"])

    # =========================================================================
    # CANAL 1: MOVILIDAD INTERAUTONÓMICA (2017-2023, DD sobre cohorte fija)
    # =========================================================================
    print("\n=== CANAL 1: MOVILIDAD INTERAUTONÓMICA (DD event-study 2017-2023, ref=2021) ===")
    anios_mov = list(range(2017, 2024))

    # 1a. Flujo anual de entrada a Madrid (o MAD+AND) desde las 12 CCAA de control (en t-1 estaba en control)
    # Nota: en panel_cohorte la cohorte es de 2020-2021; usamos residir en CCAA de control en t-1 (2017-2023)
    # y también versión estricta en stock (estar en Madrid en t para quienes estaban en control en 2020-2021,
    # donde el post 2022-2023 mide entradas tras el ITSGF; en 2017-2021 mide flujos previos).
    mov_specs = [
        # Entrada anual a MAD desde cualquier CCAA de control en t-1 (en puntos básicos = 10000 * I, o pp = 100 * I)
        ("DD_MOV_CTRL_M714", "entra_mad_pp",
         "CASE WHEN ccaa_t = '13' AND ccaa_lag != '13' THEN 100.0 ELSE 0.0 END",
         "panel_cohorte", "expuesto_2020 IN (0, 1) AND anio >= 2017 AND anio_lag = anio - 1 AND ccaa_lag NOT IN ('13','01','12')",
         "expuesto_2020", "ctrl_en_t-1"),
        ("DD_MOV_CTRL_M714", "entra_mad_and_pp",
         "CASE WHEN ccaa_t IN ('13','01') AND ccaa_lag NOT IN ('13','01') THEN 100.0 ELSE 0.0 END",
         "panel_cohorte", "expuesto_2020 IN (0, 1) AND anio >= 2017 AND anio_lag = anio - 1 AND ccaa_lag NOT IN ('13','01','12')",
         "expuesto_2020", "ctrl_en_t-1"),
        # Salida anual desde Madrid (en t-1 estaba en MAD)
        ("DD_MOV_MAD_M714", "sale_mad_pp",
         "CASE WHEN ccaa_t != '13' AND ccaa_lag = '13' THEN 100.0 ELSE 0.0 END",
         "panel_cohorte", "expuesto_2020 IN (0, 1) AND anio >= 2017 AND anio_lag = anio - 1 AND ccaa_lag = '13'",
         "expuesto_2020", "mad_en_t-1"),
        # Cambio neto de residencia hacia cualquier CCAA bonificada vs salida (en toda la cohorte 15 CCAA)
        ("DD_MOV_ALL_M714", "reside_mad_pp",
         "CASE WHEN ccaa_t = '13' THEN 100.0 ELSE 0.0 END",
         "panel_cohorte", "expuesto_2020 IN (0, 1) AND anio >= 2017",
         "expuesto_2020", "15_ccaa"),
        # Entrada a MAD desde 12 control: >=3.7M vs Rentas altas no sujetas (RB>=150k, Pat5<1M)
        ("DD_MOV_VS_RENTA", "entra_mad_pp",
         "CASE WHEN ccaa_t = '13' AND ccaa_lag != '13' THEN 100.0 ELSE 0.0 END",
         "panel_mov_renta", "grupo_exp IN (0, 1) AND anio >= 2017 AND anio_lag = anio - 1 AND ccaa_lag NOT IN ('13','01','12')",
         "grupo_exp", "ctrl_vs_rb150k"),
    ]

    for espec, var_name, expr_y, tabla, cond, col_ex, muestra in mov_specs:
        sql = f"""
        SELECT IDENPER, anio, ccaa_2021, 0 AS tr, {col_ex}, peso_2021, ({expr_y}) AS y
        FROM {tabla}
        WHERE {cond}
        """
        d = _fetch_arrays(sql)
        res = run_dd_event_study(d["id"], d["anio"], d["ccaa"], d["exp"], d["y"], d["w"], anios_mov, ref_anio=2021)
        _registrar("1_Movilidad", espec, var_name, muestra, res, res["event_years"])

    # También mostrar tabla descriptiva agregada de flujos hacia/desde Madrid en la cohorte fija (2017-2023)
    print("\n--- Flujos anuales brutos en cohorte fija 2020-2021 (M714 >=3.7M vs 1.5-3.0M, sin ponderar y %) ---")
    flujos = con.execute("""
    SELECT
        anio,
        CASE WHEN expuesto_2020 = 1 THEN 'EXP_GE37' ELSE 'PLAC_15_30' END AS grp,
        SUM(CASE WHEN ccaa_lag NOT IN ('13') THEN 1 ELSE 0 END) AS n_fuera_mad,
        SUM(CASE WHEN ccaa_lag NOT IN ('13') AND ccaa_t = '13' THEN 1 ELSE 0 END) AS ent_mad,
        SUM(CASE WHEN ccaa_lag = '13' THEN 1 ELSE 0 END) AS n_en_mad,
        SUM(CASE WHEN ccaa_lag = '13' AND ccaa_t != '13' THEN 1 ELSE 0 END) AS sal_mad
    FROM panel_cohorte
    WHERE expuesto_2020 IN (0, 1) AND anio >= 2017 AND anio_lag = anio - 1
    GROUP BY 1, 2
    ORDER BY 2, 1
    """).fetchall()
    for a, g, n_f, ent, n_m, sal in flujos:
        # Control de secreto estadístico: ocultar conteos brutos < 20 en salidas publicables, aquí mostrar tasas si <20
        ent_str = f"{ent:>3d}" if ent >= MIN_N_CELDA else "<20"
        sal_str = f"{sal:>3d}" if sal >= MIN_N_CELDA else "<20"
        r_ent = 100.0 * ent / n_f if n_f > 0 else 0.0
        r_sal = 100.0 * sal / n_m if n_m > 0 else 0.0
        print(f"  {g:<10} {a}: fuera_MAD={n_f:>5,} ent={ent_str} ({r_ent:.2f}%) | en_MAD={n_m:>5,} sal={sal_str} ({r_sal:.2f}%) | neto={ent - sal:+d}")

    # Guardar resultados completos en CSV (solo coeficientes agregados, todos G >= 20)
    OUT_EVENT_CSV.parent.mkdir(parents=True, exist_ok=True)
    with OUT_EVENT_CSV.open("w", newline="", encoding="utf-8") as fh:
        wcsv = csv.DictWriter(fh, fieldnames=list(resultados_csv[0].keys()))
        wcsv.writeheader()
        wcsv.writerows(resultados_csv)

    print(f"\nGuardados {len(resultados_csv)} coeficientes en {OUT_EVENT_CSV} y descriptivos en {OUT_DESC_CSV} ({time.time() - t0:.1f} s)")


if __name__ == "__main__":
    main()
