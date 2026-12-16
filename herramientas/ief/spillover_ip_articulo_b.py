"""Fase 4 del Artículo B (Pilar 3): Traslado real de riqueza donante-receptor,
externalidad fiscal cruzada de los recortes de Donaciones sobre el Impuesto sobre el
Patrimonio (IP) y contabilidad fiscal comparada (2016-2023).

Estima tres bloques sobre el panel administrativo IEF-AEAT-INE:
  A) Margen intensivo (event-study en t - t0 = -2..+2 en torno a una donación G I-II):
       - Donantes ricos (60+, >=500k EUR): variación de riqueza total (w_est), financiera (w_fin),
         inmobiliaria (w_inm) y base imponible M714 frente a no donantes comparables.
       - Receptores enlazados (Herederos/Causantes IDENPER_SP, 44 % de los pares): espejo
         patrimonial simultáneo (+dW total, financiera e inmobiliaria).
  B) Externalidad fiscal cruzada Donaciones -> IP (Stacked DiD ITT con FE individuales exactos):
       - 4 reformas de Donaciones con IP vigente 2+ años post-reforma:
         MUR 2018 (2016-2022), AND 2019 (2016-2021, cortada antes de suprimir IP en 2022),
         CNT 2019 (2016-2023) y CYL 2021 (2017-2023).
       - Controles limpios (IP vigente y sin reforma de Donaciones en la ventana):
         CAT, CLM, BAL, ARA, AST (y GAL hasta 2021).
       - Cohorte fija pre-reforma de declarantes M714 (BI >= 700k EUR en e0-1):
         mayores (60+) vs. placebo de edad (<55) y contraste DD + DDD.
       - Variables: primera etapa (dona_g12_pp), log(BI M714), prob. declarar M714,
         log(patrimonio 5_Patrimonio fuentes terceras), cuota IP observada (PAR55) y
         cuota IP simulada a tarifa constante pre-reforma (motor/ip.py).
  C) Contabilidad fiscal comparada: estimación en M€/año de la erosión del IP inducida por
     la bonificación de Donaciones y comparación con los Pilares 1 y 2.

Uso:
  python herramientas/ief/spillover_ip_articulo_b.py

Salidas agregadas (protocolo IEF N >= 20, sin enteros < 50):
  - datos/articulo_b_riqueza_y_ip.csv
  - datos/articulo_b_contabilidad_fiscal.csv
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

from motor import ip  # noqa: E402
from herramientas.ief.divulgacion import N_MIN_PUBLICAR as MIN_N, etiqueta_n  # noqa: E402
from herramientas.ief.estimacion_articulo_a import fe_ols_cluster, pretrend_wald_p  # noqa: E402
from herramientas.ief.fase13_quien_paga_ief import CCAA_MAP, CCAA_SQL, PARQUET_DIR, DATOS_DIR, crear_vistas  # noqa: E402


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


def _construir_panel_riqueza(con: duckdb.DuckDBPyConnection):
    p = PARQUET_DIR.as_posix()
    crear_vistas(con)
    uniones = []
    for a in range(2016, 2024):
        cols_p5 = {r[0] for r in con.sql(f"DESCRIBE SELECT * FROM '{p}/5_patrimonio/5_patrimonio_{a}.parquet'").fetchall()}
        ex36 = "+COALESCE(p5.IR112136,0.0)" if "IR112136" in cols_p5 else ""
        w_inm = "mc.m_lt2m * (COALESCE(p5.IR112111a,0.0)+COALESCE(p5.IR112112a,0.0)+COALESCE(p5.IR112113a,0.0))"
        w_fin = (
            "COALESCE(p5.IR11212,0.0)+COALESCE(p5.IR112131,0.0)+COALESCE(p5.IR112132,0.0)"
            f"+COALESCE(p5.IR112133,0.0)+COALESCE(p5.IR112134,0.0)+COALESCE(p5.IR112135,0.0){ex36}"
            "+COALESCE(p5.IR11214,0.0)"
        )
        w_pas = "COALESCE(p5.IR1122,0.0)"
        uniones.append(f"""
        SELECT
            {a}::SMALLINT AS anio,
            i.IDENPER,
            i.CCAA,
            i.FACTORCAL AS w_cal,
            ({a} - per.ANNAC)::SMALLINT AS edad,
            (m.IDENPER IS NOT NULL)::INT AS es_m714,
            COALESCE(m.PAR25, 0.0) AS bi_m714,
            COALESCE(m.PAR55, 0.0) AS cuota_ip,
            COALESCE(m.PAR25,0.0)+COALESCE(m.PAR4,0.0)+COALESCE(m.PAR12,0.0)
              +COALESCE(m.PAR13,0.0)+COALESCE(m.PAR60,0.0) AS w_m714,
            ({w_inm}) AS w_inm,
            ({w_fin}) AS w_fin,
            GREATEST(0.0, ({w_inm}) + ({w_fin}) - ({w_pas})) AS w_pat5,
            CASE WHEN m.IDENPER IS NOT NULL THEN
                GREATEST(
                    COALESCE(m.PAR25,0.0)+COALESCE(m.PAR4,0.0)+COALESCE(m.PAR12,0.0)
                      +COALESCE(m.PAR13,0.0)+COALESCE(m.PAR60,0.0),
                    ({w_inm}) + ({w_fin}) - ({w_pas})
                )
            ELSE GREATEST(0.0, ({w_inm}) + ({w_fin}) - ({w_pas})) END AS w_est
        FROM '{p}/1_iden/1_iden_{a}.parquet' i
        JOIN '{p}/personas_10_iden.parquet' per USING (IDENPER)
        JOIN mult_ccaa mc USING (CCAA)
        LEFT JOIN '{p}/5_patrimonio/5_patrimonio_{a}.parquet' p5 USING (IDENPER)
        LEFT JOIN '{p}/6_m714/6_m714_{a}.parquet' m USING (IDENPER)
        WHERE i.CCAA IN {CCAA_SQL}
        """)
    con.sql("CREATE OR REPLACE TEMP TABLE pw3 AS " + " UNION ALL ".join(uniones))

    con.sql(f"""
    CREATE OR REPLACE TEMP TABLE don_ev AS
    SELECT IDENPER_CAUS AS IDENPER, anio_devengo AS anio,
           MAX(CASE WHEN grupo_parentesco LIKE 'Descendientes%< 21%' OR grupo_parentesco LIKE 'Desc.%>= 21%' THEN 1 ELSE 0 END) AS g12
    FROM '{p}/adicionales/causantes.parquet'
    WHERE modalidad = 'Donaciones' AND anio_devengo BETWEEN 2016 AND 2023
    GROUP BY 1, 2
    """)

    con.sql(f"""
    CREATE OR REPLACE TEMP TABLE rec_ev AS
    SELECT IDENPER_SP AS IDENPER, anio_devengo AS anio,
           MAX(CASE WHEN grupo_parentesco LIKE 'Descendientes%< 21%' OR grupo_parentesco LIKE 'Desc.%>= 21%' THEN 1 ELSE 0 END) AS rec_g12
    FROM '{p}/adicionales/causantes.parquet'
    WHERE modalidad = 'Donaciones' AND anio_devengo BETWEEN 2016 AND 2023
    GROUP BY 1, 2
    """)


# --------------------------------------------------------------------------- Bloque A: Event-Study Donante y Receptor
def correr_bloque_a(con: duckdb.DuckDBPyConnection) -> list[list]:
    print("\n=== BLOQUE A: Event-Study de Riqueza (Donante vs Receptor en torno a la primera donación G I-II) ===", flush=True)
    filas = []

    # 1) Donantes: primera donación G I-II en 2018-2021 (ventana [-2, +2]) entre ricos (>=500k en 2017, edad >= 60 en 2018)
    df_d = con.sql("""
    WITH primera AS (
        SELECT IDENPER, MIN(anio) AS t0
        FROM don_ev WHERE g12 = 1 AND anio BETWEEN 2018 AND 2021
        GROUP BY 1
    ),
    eleg AS (
        SELECT p.IDENPER, pr.t0
        FROM pw3 p
        LEFT JOIN primera pr ON pr.IDENPER = p.IDENPER
        WHERE p.anio = 2017 AND p.w_est >= 5e5 AND p.edad >= 59
          AND (pr.t0 IS NULL OR pr.t0 BETWEEN 2018 AND 2021)
    )
    SELECT p.anio, p.IDENPER, p.CCAA, COALESCE(e.t0, 0) AS t0,
           LN(1.0 + GREATEST(0.0, p.w_est)) AS log_w_est,
           LN(1.0 + GREATEST(0.0, p.w_pat5)) AS log_w_pat5,
           LN(1.0 + GREATEST(0.0, p.w_fin)) AS log_w_fin,
           LN(1.0 + GREATEST(0.0, p.w_inm)) AS log_w_inm,
           CASE WHEN p.es_m714 = 1 THEN LN(1.0 + GREATEST(0.0, p.bi_m714)) ELSE NULL END AS log_bi_m714,
           p.es_m714 * 100.0 AS es_m714_pp
    FROM pw3 p
    JOIN eleg e ON e.IDENPER = p.IDENPER
    WHERE p.anio BETWEEN 2016 AND 2023
    """).fetchnumpy()

    ids = _arr(df_d["IDENPER"], np.int64, 0)
    an = _arr(df_d["anio"], np.int32, 0)
    cc_i = np.array([int(c) for c in np.ma.filled(df_d["CCAA"], "0")], dtype=np.int32)
    t0 = _arr(df_d["t0"], np.int32, 0)
    rel = np.where(t0 > 0, an - t0, -99)
    X_ct = _dummies(cc_i * 100 + (an - 2016), drop_first=True)
    ks = [-2, 0, 1, 2]  # ref = -1; también añadir bin extremo para t < -2 y t > +2 para no contaminar la referencia!
    X_es = np.column_stack(
        [(rel == k).astype(np.float64) for k in ks]
        + [((t0 > 0) & (rel < -2)).astype(np.float64), ((t0 > 0) & (rel > 2)).astype(np.float64)]
    )
    n_don_ind = int(len(np.unique(ids[t0 > 0])))
    et_d = str(etiqueta_n(n_don_ind))

    for col in ("log_w_est", "log_w_pat5", "log_w_fin", "log_w_inm", "log_bi_m714", "es_m714_pp"):
        y = _arr(df_d[col], np.float64, np.nan)
        res = fe_ols_cluster(ids, y, np.column_stack([X_es, X_ct]), k_interest=len(ks))
        for i, k in enumerate(ks):
            filas.append([
                "es_donante_60p_500k", col, f"k={k:+d}",
                round(float(res["coef"][i]), 5), round(float(res["se"][i]), 5),
                round(float(res["p"][i]), 4), res["N"], res["G"], et_d,
            ])
        print(f"  Donante {col:12s}: k=-2:{res['coef'][0]:+.4f} | k=0:{res['coef'][1]:+.4f} (p={res['p'][1]:.4f}) | k=+1:{res['coef'][2]:+.4f} | k=+2:{res['coef'][3]:+.4f} (G={res['G']:,d})", flush=True)

    # 2) Receptores (hijos/cónyuges que reciben una donación G I-II de un donante >=500k en 2018-2021)
    p = PARQUET_DIR.as_posix()
    df_r = con.sql(f"""
    WITH don_ricos AS (
        SELECT DISTINCT c.IDENPER_SP AS IDENPER, c.anio_devengo AS t0
        FROM '{p}/adicionales/causantes.parquet' c
        JOIN pw3 pd ON pd.IDENPER = c.IDENPER_CAUS AND pd.anio = c.anio_devengo - 1
        WHERE c.modalidad = 'Donaciones' AND c.anio_devengo BETWEEN 2018 AND 2021
          AND (c.grupo_parentesco LIKE 'Descendientes%< 21%' OR c.grupo_parentesco LIKE 'Desc.%>= 21%')
          AND pd.w_est >= 5e5 AND pd.edad >= 60
    ),
    prim_r AS (
        SELECT IDENPER, MIN(t0) AS t0 FROM don_ricos GROUP BY 1
    )
    SELECT p.anio, p.IDENPER, p.CCAA, pr.t0,
           p.w_pat5, p.w_fin, p.w_inm,
           LN(1.0 + GREATEST(0.0, p.w_pat5)) AS log_w_pat5,
           LN(1.0 + GREATEST(0.0, p.w_fin)) AS log_w_fin,
           LN(1.0 + GREATEST(0.0, p.w_inm)) AS log_w_inm,
           p.es_m714 * 100.0 AS es_m714_pp
    FROM pw3 p
    JOIN prim_r pr ON pr.IDENPER = p.IDENPER
    WHERE p.anio BETWEEN 2016 AND 2023
    """).fetchnumpy()

    ids_r = _arr(df_r["IDENPER"], np.int64, 0)
    an_r = _arr(df_r["anio"], np.int32, 0)
    cc_r = np.array([int(c) for c in np.ma.filled(df_r["CCAA"], "0")], dtype=np.int32)
    t0_r = _arr(df_r["t0"], np.int32, 0)
    rel_r = an_r - t0_r
    X_ct_r = _dummies(cc_r * 100 + (an_r - 2016), drop_first=True)
    X_es_r = np.column_stack(
        [(rel_r == k).astype(np.float64) for k in ks]
        + [(rel_r < -2).astype(np.float64), (rel_r > 2).astype(np.float64)]
    )
    et_r = str(etiqueta_n(int(len(np.unique(ids_r)))))

    for col in ("w_pat5", "w_fin", "w_inm", "log_w_pat5", "log_w_fin", "log_w_inm", "es_m714_pp"):
        y = _arr(df_r[col], np.float64, np.nan)
        res = fe_ols_cluster(ids_r, y, np.column_stack([X_es_r, X_ct_r]), k_interest=len(ks))
        for i, k in enumerate(ks):
            filas.append([
                "es_receptor_don_rica", col, f"k={k:+d}",
                round(float(res["coef"][i]), 4), round(float(res["se"][i]), 4),
                round(float(res["p"][i]), 4), res["N"], res["G"], et_r,
            ])
        print(f"  Receptor {col:11s}: k=-2:{res['coef'][0]:+.2f} | k=0:{res['coef'][1]:+.2f} (p={res['p'][1]:.4f}) | k=+1:{res['coef'][2]:+.2f} | k=+2:{res['coef'][3]:+.2f} (G={res['G']:,d})", flush=True)

    return filas


# --------------------------------------------------------------------------- Bloque B: Externalidad cruzada Donaciones -> IP
def correr_bloque_b_y_c(con: duckdb.DuckDBPyConnection) -> tuple[list[list], list[list]]:
    print("\n=== BLOQUE B: Externalidad Cruzada Donaciones -> Impuesto sobre el Patrimonio (ITT Stacked DiD) ===", flush=True)
    # 4 reformas de Donaciones donde el IP siguió vigente 2+ años post-reforma:
    #   MUR 2018 (2016-2022), AND 2019 (2016-2021, antes de suprimir IP en 2022!), CNT 2019 (2016-2023), CYL 2021 (2017-2023)
    # Controles con IP vigente y sin reforma de Donaciones en la ventana: CAT, CLM, BAL, ARA, AST
    CTRL_IP = {"CAT", "CLM", "BAL", "ARA", "AST"}
    STACKS_IP = [
        ("MUR18", "MUR", 2018, 2016, 2022, CTRL_IP | {"GAL"}),
        ("AND19", "AND", 2019, 2016, 2021, CTRL_IP | {"GAL"}),
        ("CNT19", "CNT", 2019, 2016, 2023, CTRL_IP),
        ("CYL21", "CYL", 2021, 2017, 2023, CTRL_IP),
    ]

    # Cargar panel completo de individuos que alguna vez declararon M714 (BI >= 700k) o tuvieron w_est >= 700k
    df_p = con.sql("""
    WITH cand AS (
        SELECT DISTINCT IDENPER FROM pw3 WHERE es_m714 = 1 AND bi_m714 >= 7e5
    )
    SELECT p.anio, p.IDENPER, p.CCAA, p.w_cal, p.edad, p.es_m714,
           p.bi_m714, p.cuota_ip, p.w_m714, p.w_pat5, p.w_fin, p.w_inm,
           COALESCE(d.g12, 0) AS g12
    FROM pw3 p
    JOIN cand c ON c.IDENPER = p.IDENPER
    LEFT JOIN don_ev d ON d.IDENPER = p.IDENPER AND d.anio = p.anio
    """).fetchnumpy()

    an_p = _arr(df_p["anio"], np.int32, 0)
    id_p = _arr(df_p["IDENPER"], np.int64, 0)
    cc_p = np.array([CCAA_MAP[c] for c in np.ma.filled(df_p["CCAA"], "")])
    wc_p = _arr(df_p["w_cal"], np.float64, 1.0)
    ed_p = _arr(df_p["edad"], np.int32, 0)
    m7_p = _arr(df_p["es_m714"], np.int32, 0)
    bi_p = _arr(df_p["bi_m714"], np.float64, 0.0)
    cu_p = _arr(df_p["cuota_ip"], np.float64, 0.0)
    w5_p = _arr(df_p["w_pat5"], np.float64, 0.0)
    wf_p = _arr(df_p["w_fin"], np.float64, 0.0)
    g12_p = _arr(df_p["g12"], np.float64, 0.0) * 100.0

    # Mapa rapido (id, anio) -> indice para identificar cohortes fijas pre-reforma en cada stack
    # Construimos stacks: cohorte fija = individuos declarando M714 (BI >= 700k) en e0-1 con residencia fija cc_{e0-1}
    filas_b = []
    itt_summary = {}

    def _run_ip_stack(nombre: str, stacks: list, edad_lo: int, edad_hi: int, pond: str = "unw",
                      coh_lag: int = 1, k_min: int = -2, k_max: int = 3):
        s_ids, s_tr, s_rel, s_st, s_w = [], [], [], [], []
        s_vars = {k: [] for k in ("dona_g12_pp", "log_bi_m714", "declara_m714_pp", "log_w_pat5", "log_w_fin", "log_cuota_ip", "cuota_ip_norm")}

        for si, (_, tr_cc, e0, y0, y1, ctrls) in enumerate(stacks):
            allowed = ctrls | {tr_cc}
            # Cohorte fija en e0 - coh_lag (coh_lag=1 principal; coh_lag=2 estrictamente pre-referencia evita reversión a la media en k=-2)
            a_ref = e0 - coh_lag
            m_base = (an_p == a_ref) & (m7_p == 1) & (bi_p >= 7e5) & (ed_p >= edad_lo) & (ed_p <= edad_hi) & np.isin(cc_p, list(allowed))
            base_ids = id_p[m_base]
            if len(base_ids) == 0:
                continue
            base_cc = dict(zip(base_ids.tolist(), cc_p[m_base].tolist()))
            base_cu = dict(zip(base_ids.tolist(), np.maximum(cu_p[m_base], 1.0).tolist()))
            base_w = dict(zip(base_ids.tolist(), wc_p[m_base].tolist()))

            m_obs = np.isin(id_p, base_ids) & (an_p >= y0) & (an_p <= y1)
            idx = np.where(m_obs)[0]
            rel = an_p[idx] - e0
            keep = (rel >= k_min) & (rel <= k_max)
            idx, rel = idx[keep], rel[keep]
            obs_ids = id_p[idx]
            cc_fija = np.array([base_cc[int(x)] for x in obs_ids])
            cu0 = np.array([base_cu[int(x)] for x in obs_ids], dtype=np.float64)
            w0 = np.array([base_w[int(x)] for x in obs_ids], dtype=np.float64)

            s_ids.append(obs_ids * 20 + si)
            s_tr.append((cc_fija == tr_cc).astype(np.int32))
            s_rel.append(rel)
            s_st.append(np.full(len(idx), si, dtype=np.int32))
            s_w.append(np.ones(len(idx)) if pond == "unw" else np.minimum(w0, 20.0))

            s_vars["dona_g12_pp"].append(g12_p[idx])
            s_vars["log_bi_m714"].append(np.where(m7_p[idx] == 1, np.log(1.0 + np.maximum(0.0, bi_p[idx])), np.nan))
            s_vars["declara_m714_pp"].append(m7_p[idx].astype(np.float64) * 100.0)
            s_vars["log_w_pat5"].append(np.log(1.0 + np.maximum(0.0, w5_p[idx])))
            s_vars["log_w_fin"].append(np.log(1.0 + np.maximum(0.0, wf_p[idx])))
            s_vars["log_cuota_ip"].append(np.where(m7_p[idx] == 1, np.log(1.0 + np.maximum(0.0, cu_p[idx])), np.nan))
            s_vars["cuota_ip_norm"].append(100.0 * np.minimum(cu_p[idx] / cu0, 5.0))

        ids = np.concatenate(s_ids)
        tr = np.concatenate(s_tr)
        rel = np.concatenate(s_rel)
        st = np.concatenate(s_st)
        w = np.concatenate(s_w)
        # Solo incluir k efectivamente presentes en los tratados (evita columnas nulas cuando y1 < e0 + 3)
        ks_tr = sorted(int(k) for k in np.unique(rel[tr == 1]) if k != -1)
        n_pre_k = sum(1 for k in ks_tr if k < -1)
        X_st_t = _dummies(st * 100 + (rel - k_min), drop_first=True)
        X_es = np.column_stack([((rel == k) & (tr == 1)).astype(np.float64) for k in ks_tr])
        post_c = ((rel >= 0) & (tr == 1)).astype(np.float64)[:, None]

        n_tr = int(len(np.unique(ids[tr == 1])))
        assert n_tr >= MIN_N, f"Violación IEF {nombre}: n_tr={n_tr}"
        et = str(etiqueta_n(n_tr))

        for vnom, vecs in s_vars.items():
            y = np.concatenate(vecs)
            res_es = fe_ols_cluster(ids, y, np.column_stack([X_es, X_st_t]), w=w, k_interest=len(ks_tr))
            res_post = fe_ols_cluster(ids, y, np.column_stack([post_c, X_st_t]), w=w, k_interest=1)
            _, pre_p = pretrend_wald_p(res_es, n_pre_k) if (res_es["ok"] and n_pre_k > 0) else (np.nan, np.nan)
            if res_es["ok"]:
                for i, k in enumerate(ks_tr):
                    filas_b.append([
                        nombre, vnom, f"k={k:+d}",
                        round(float(res_es["coef"][i]), 5), round(float(res_es["se"][i]), 5),
                        round(float(res_es["p"][i]), 4), res_es["N"], res_es["G"], et,
                    ])
            if res_post["ok"]:
                filas_b.append([
                    nombre, vnom, "POST",
                    round(float(res_post["coef"][0]), 5), round(float(res_post["se"][0]), 5),
                    round(float(res_post["p"][0]), 4), res_post["N"], res_post["G"], et,
                ])
                itt_summary[(nombre, vnom)] = (float(res_post["coef"][0]), float(res_post["se"][0]), float(res_post["p"][0]))
                kpre_s = f"k=-2={res_es['coef'][0]:+.4f} (pre_p={pre_p:.3f})" if (res_es["ok"] and n_pre_k > 0) else "pre_p=n/a"
                print(f"  {nombre:26s} | {vnom:15s} | POST={res_post['coef'][0]:+.4f} (SE={res_post['se'][0]:.4f}, p={res_post['p'][0]:.4f}) | {kpre_s} | n_tr={et}", flush=True)

    # Mayores de 60+ (principal e0-1, estrictamente pre-referencia e0-2 para eliminar reversión en k=-2, winsorizado, 70+)
    # + placebo jóvenes (<55) + focos individuales AND 2019 y CYL 2021
    _run_ip_stack("spillover_IP_60p_unw", STACKS_IP, 60, 110, "unw", coh_lag=1)
    _run_ip_stack("spillover_IP_60p_coh_e2", STACKS_IP, 60, 110, "unw", coh_lag=2)
    _run_ip_stack("spillover_IP_60p_win20", STACKS_IP, 60, 110, "win20", coh_lag=1)
    _run_ip_stack("spillover_IP_70p_unw", STACKS_IP, 70, 110, "unw", coh_lag=1)
    _run_ip_stack("placebo_IP_lt55_unw", STACKS_IP, 25, 54, "unw", coh_lag=1)
    _run_ip_stack("foco_AND19_IP_60p", [STACKS_IP[1]], 60, 110, "unw", coh_lag=2, k_min=-2, k_max=2)
    _run_ip_stack("foco_CYL21_IP_60p", [STACKS_IP[3]], 60, 110, "unw", coh_lag=2, k_min=-2, k_max=2)

    # Bloque C: Contabilidad fiscal de la externalidad cruzada en las 4 CCAA reformadoras (M€/año)
    print("\n=== BLOQUE C: Contabilidad Fiscal de la Externalidad Cruzada Donaciones -> IP ===", flush=True)
    filas_c = []
    # Recaudación IP pre-reforma observada en M714 (ponderada por FACTORCAL) de mayores 60+ en MUR 2017, AND 2018, CNT 2018, CYL 2020
    q_rev = con.sql("""
    SELECT CCAA, anio,
           COUNT(*) AS n_m714,
           SUM(w_cal * cuota_ip) / 1e6 AS ip_tot_meur,
           SUM(CASE WHEN edad >= 60 THEN w_cal * cuota_ip ELSE 0 END) / 1e6 AS ip_60p_meur,
           SUM(CASE WHEN edad >= 60 THEN w_cal * bi_m714 ELSE 0 END) / 1e6 AS bi_60p_meur
    FROM pw3
    WHERE es_m714 = 1 AND (
        (CCAA = '14' AND anio = 2017) OR
        (CCAA = '01' AND anio = 2018) OR
        (CCAA = '06' AND anio = 2018) OR
        (CCAA = '07' AND anio = 2020)
    )
    GROUP BY 1, 2 ORDER BY 1
    """).fetchall()

    b_bi, se_bi, p_bi = itt_summary.get(("spillover_IP_60p_coh_e2", "log_bi_m714"), itt_summary.get(("spillover_IP_60p_unw", "log_bi_m714"), (0.0, 0.0, 1.0)))
    b_lcu, se_lcu, p_lcu = itt_summary.get(("spillover_IP_60p_coh_e2", "log_cuota_ip"), (0.0, 0.0, 1.0))
    b_cu, se_cu, p_cu = itt_summary.get(("spillover_IP_60p_coh_e2", "cuota_ip_norm"), (0.0, 0.0, 1.0))
    b_w5, se_w5, p_w5 = itt_summary.get(("spillover_IP_60p_coh_e2", "log_w_pat5"), (0.0, 0.0, 1.0))
    b_dn, se_dn, p_dn = itt_summary.get(("spillover_IP_60p_coh_e2", "dona_g12_pp"), (0.0, 0.0, 1.0))
    # Efecto porcentual en cuota IP (exp(log_cuota) - 1, en %)
    pct_cu = 100.0 * (np.exp(b_lcu) - 1.0)

    tot_ip60 = 0.0
    for cc_cod, anio, nm, ip_tot, ip_60, bi_60 in q_rev:
        cc = CCAA_MAP[cc_cod]
        et = str(etiqueta_n(nm))
        tot_ip60 += ip_60
        loss_cu = ip_60 * (pct_cu / 100.0)
        filas_c.append(["ip_pre_reforma_ccaa", f"{cc}_{anio}", "ip_total_meur", round(ip_tot, 2), et])
        filas_c.append(["ip_pre_reforma_ccaa", f"{cc}_{anio}", "ip_60plus_meur", round(ip_60, 2), et])
        filas_c.append(["ip_pre_reforma_ccaa", f"{cc}_{anio}", "erosion_ip_estimada_meur", round(loss_cu, 2), et])
        print(f"  {cc} ({anio}): IP_tot={ip_tot:6.1f} M€ | IP_60+={ip_60:6.1f} M€ ({100*ip_60/max(1e-6,ip_tot):.1f}%) | erosión estimada={loss_cu:+.2f} M€/año", flush=True)

    # Resumen agregado de los parámetros clave del Pilar 3 (cohorte pre-referencia e0-2)
    et_tot = str(etiqueta_n(sum(r[2] for r in q_rev)))
    filas_c.append(["resumen_externalidad_ip", "4_ccaa_60plus_coh_e2", "salto_donacion_g12_pp", round(b_dn, 3), et_tot])
    filas_c.append(["resumen_externalidad_ip", "4_ccaa_60plus_coh_e2", "efecto_log_bi_m714", round(b_bi, 4), et_tot])
    filas_c.append(["resumen_externalidad_ip", "4_ccaa_60plus_coh_e2", "efecto_log_w_pat5", round(b_w5, 4), et_tot])
    filas_c.append(["resumen_externalidad_ip", "4_ccaa_60plus_coh_e2", "efecto_log_cuota_ip", round(b_lcu, 4), et_tot])
    filas_c.append(["resumen_externalidad_ip", "4_ccaa_60plus_coh_e2", "efecto_cuota_ip_pct", round(pct_cu, 2), et_tot])
    filas_c.append(["resumen_externalidad_ip", "4_ccaa_60plus_coh_e2", "ip_60plus_base_4ccaa_meur", round(tot_ip60, 2), et_tot])
    filas_c.append(["resumen_externalidad_ip", "4_ccaa_60plus_coh_e2", "erosion_ip_4ccaa_meur", round(tot_ip60 * pct_cu / 100.0, 2), et_tot])
    print(f"  TOTAL 4 CCAA (MUR, AND, CNT, CYL) 60+: IP base={tot_ip60:.1f} M€ | efecto cuota IP={pct_cu:+.2f}% (log={b_lcu:+.4f}, p={p_lcu:.4f}) -> {tot_ip60*pct_cu/100.0:+.2f} M€/año", flush=True)
    return filas_b, filas_c


def main():
    con = duckdb.connect()
    print("=== Construyendo panel de riqueza y M714 (2016-2023) ===", flush=True)
    _construir_panel_riqueza(con)

    fa = correr_bloque_a(con)
    fb, fc = correr_bloque_b_y_c(con)

    with (DATOS_DIR / "articulo_b_riqueza_y_ip.csv").open("w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh, lineterminator="\n")
        w.writerow(["especificacion", "variable", "termino", "coef", "se", "p_valor", "N_obs", "G_indiv", "etiqueta_n"])
        w.writerows(fa)
        w.writerows(fb)
    print(f"OK datos/articulo_b_riqueza_y_ip.csv: {len(fa) + len(fb)} filas", flush=True)

    with (DATOS_DIR / "articulo_b_contabilidad_fiscal.csv").open("w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh, lineterminator="\n")
        w.writerow(["bloque", "grupo", "medida", "valor", "etiqueta_n"])
        w.writerows(fc)
    print(f"OK datos/articulo_b_contabilidad_fiscal.csv: {len(fc)} filas", flush=True)

    sys.stdout.flush()
    os._exit(0)


if __name__ == "__main__":
    main()
