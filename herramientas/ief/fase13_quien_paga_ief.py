"""Fase 1.3: agregados distributivos reales del Panel de Hogares IEF-AEAT-INE 2023 para el laboratorio web.

Uso:
  python herramientas/ief/fase13_quien_paga_ief.py

Lee exclusivamente los Parquet locales en C:/data/ief_microdatos/parquet/ (2023: 1_iden, personas_10_iden,
2_renta, 5_patrimonio, 6_m714 e inmobiliario/{vivhab,inm_pr}) y escribe 5 CSV agregados en datos/, todos
sometidos al protocolo de divulgación del IEF (04/12/2024, herramientas/ief/divulgacion.py: N >= 20 sin
ponderar en toda celda publicada; objetivo N >= 50 en todas las celdas de producción):

  1. datos/ief_renta_riqueza_matriz.csv   -- matriz empírica P(grupo_riqueza | base, tramo_renta) y parte M714
  2. datos/ief_renta_riqueza_resumen.csv  -- cuotas de renta de la cúspide (0,01 %, 0,1 %, 1 %, 10 %, 50 %) y rho
  3. datos/ief_pat_no_declarantes.csv     -- no declarantes de IP por CCAA y franja de 50k [0..700k €] (con VIVHAB)
  4. datos/ief_pat_no_declarantes_meta.csv -- multiplicador fiscal/catastral por CCAA y validación [0,7-2 M€]
  5. datos/ief_irpf_tramos_ip.csv         -- perfil real de IRPF de declarantes M714 por tramo de BI y umbrales Zucman
"""
from __future__ import annotations

import csv
import math
import os
import sys
from pathlib import Path

import duckdb

RAIZ = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(RAIZ))
from herramientas.ief.divulgacion import N_MIN_PUBLICAR as MIN_PUBLICO, N_NOTA as UMBRAL_NOTA, etiqueta_n  # noqa: E402

PARQUET_DIR = Path(os.environ.get("IEF_MICRODATOS_DIR", r"C:\data\ief_microdatos")) / "parquet"
DATOS_DIR = RAIZ / "datos"

# 15 comunidades de régimen común (código INE/IEF de 2 dígitos -> código del motor)
CCAA_MAP = {
    "01": "AND", "02": "ARA", "03": "AST", "04": "BAL", "05": "CAN",
    "06": "CNT", "07": "CYL", "08": "CLM", "09": "CAT", "10": "VAL",
    "11": "EXT", "12": "GAL", "13": "MAD", "14": "MUR", "17": "RIO",
}
CCAA_SQL = "(" + ",".join(f"'{k}'" for k in CCAA_MAP) + ")"
# 8 comunidades sin bonificación general y con mínimo 400k-700k en 2023 (validación limpia de no declarantes)
CCAA_SIN_BONIF_2023 = {"ARA", "AST", "CAN", "CAT", "CLM", "CYL", "RIO", "VAL"}

# 13 grupos atómicos de riqueza de los adultos (suman exactamente a cuspide, piketty y deciles)
GRUPOS_ATOMICOS = [
    ("0-0.01%", 0.0, 1e-4),
    ("0.01-0.1%", 1e-4, 1e-3),
    ("0.1-1%", 1e-3, 1e-2),
    ("1-10%", 1e-2, 0.1),
    ("10-20%", 0.1, 0.2),
    ("20-30%", 0.2, 0.3),
    ("30-40%", 0.3, 0.4),
    ("40-50%", 0.4, 0.5),
    ("50-60%", 0.5, 0.6),
    ("60-70%", 0.6, 0.7),
    ("70-80%", 0.7, 0.8),
    ("80-90%", 0.8, 0.9),
    ("90-100%", 0.9, 1.0),
]

TRAMOS_RENTA = {
    "general": [0.0, 0.20, 0.40, 0.60, 0.80, 0.90, 0.95, 0.99, 0.999, 1.0],
    "ahorro":  [0.0, 0.25, 0.50, 0.75, 0.90, 0.95, 0.99, 0.999, 1.0],
}

TRAMOS_BI_M714 = [
    (0, 700_000, "0-0.7M"),
    (700_000, 1_000_000, "0.7-1M"),
    (1_000_000, 1_500_000, "1-1.5M"),
    (1_500_000, 2_000_000, "1.5-2M"),
    (2_000_000, 3_000_000, "2-3M"),
    (3_000_000, 4_000_000, "3-4M"),
    (4_000_000, 6_000_000, "4-6M"),
    (6_000_000, 10_000_000, "6-10M"),
    (10_000_000, 20_000_000, "10-20M"),
    (20_000_000, 30_000_000, "20-30M"),
    (30_000_000, None, ">=30M"),
]

UMBRALES_ZUCMAN = [10_000_000, 30_000_000, 50_000_000, 100_000_000]


def _escribir_csv(ruta: Path, cabeceras: list[str], filas: list[list]):
    ruta.parent.mkdir(parents=True, exist_ok=True)
    with open(ruta, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(cabeceras)
        w.writerows(filas)
    print(f"  OK {ruta.relative_to(RAIZ)}: {len(filas)} filas")


def _validar_n(n: int, contexto: str, minimo: int = MIN_PUBLICO) -> str:
    assert n >= minimo, f"Violación protocolo IEF ({contexto}): N={n} < {minimo}"
    return etiqueta_n(n)


def crear_vistas(con: duckdb.DuckDBPyConnection):
    """Construye la vista unificada de adultos (18+) en las 15 CCAA de régimen común (2023)."""
    p = PARQUET_DIR
    con.sql(f"""
    CREATE OR REPLACE TEMP VIEW mult_ccaa AS
    SELECT
      i.CCAA,
      COUNT(*) AS n_m714_all,
      COUNT(*) FILTER (WHERE m.PAR25 < 2e6) AS n_m714_lt2m,
      SUM(i.FACTORCAL * (COALESCE(m.PAR1,0) + COALESCE(m.PAR60,0)))
        / NULLIF(SUM(i.FACTORCAL * (COALESCE(p5.IR112111a,0)+COALESCE(p5.IR112112a,0)+COALESCE(p5.IR112113a,0))), 0) AS m_all,
      SUM(i.FACTORCAL * (COALESCE(m.PAR1,0) + COALESCE(m.PAR60,0))) FILTER (WHERE m.PAR25 < 2e6)
        / NULLIF(SUM(i.FACTORCAL * (COALESCE(p5.IR112111a,0)+COALESCE(p5.IR112112a,0)+COALESCE(p5.IR112113a,0))) FILTER (WHERE m.PAR25 < 2e6), 0) AS m_lt2m
    FROM '{p}/6_m714/6_m714_2023.parquet' m
    JOIN '{p}/1_iden/1_iden_2023.parquet' i USING (IDENPER)
    LEFT JOIN '{p}/5_patrimonio/5_patrimonio_2023.parquet' p5 USING (IDENPER)
    WHERE i.CCAA IN {CCAA_SQL}
    GROUP BY 1
    """)

    # Vivienda habitual en propiedad/usufructo identificada por (IDENHOG, RC_ANONIMA) a 31/12/2023
    con.sql(f"""
    CREATE OR REPLACE TEMP VIEW adultos_2023 AS
    WITH vh_hog AS (
      SELECT DISTINCT i.IDENHOG, v.RC_ANONIMA
      FROM '{p}/inmobiliario/vivhab_2023.parquet' v
      JOIN '{p}/1_iden/1_iden_2023.parquet' i USING (IDENPER)
      WHERE v.TIPO = 'PR' AND v.RC_ANONIMA IS NOT NULL
    ),
    vh_val AS (
      SELECT m.IDENPER,
             SUM(m.URBAVALORC * m.URBAPORBIN / 100.0) AS vivhab_cat_raw
      FROM '{p}/inmobiliario/inm_pr_2023.parquet' m
      JOIN '{p}/1_iden/1_iden_2023.parquet' i USING (IDENPER)
      INNER JOIN vh_hog h ON i.IDENHOG = h.IDENHOG AND m.RC_ANONIMA = h.RC_ANONIMA
      WHERE m.URBAFECHFI = 20231231 AND m.URBACODERE IN ('PR','US')
      GROUP BY 1
    ),
    base AS (
      SELECT
        i.IDENPER,
        i.CCAA,
        i.FACTORCAL AS w,
        i.TIPCONTRIB,
        (m.IDENPER IS NOT NULL) AS es_m714,
        mc.m_lt2m,
        mc.m_all,
        COALESCE(p5.IR112111a, 0.0) AS urb_cat,
        COALESCE(p5.IR112112a, 0.0) + COALESCE(p5.IR112113a, 0.0) AS rust_bice_cat,
        LEAST(COALESCE(v.vivhab_cat_raw, 0.0), COALESCE(p5.IR112111a, 0.0)) AS vivhab_cat,
        COALESCE(p5.IR11212,0.0) + COALESCE(p5.IR112131,0.0) + COALESCE(p5.IR112132,0.0)
          + COALESCE(p5.IR112133,0.0) + COALESCE(p5.IR112135,0.0) + COALESCE(p5.IR112136,0.0)
          + COALESCE(p5.IR11214,0.0) AS fin_suj,
        COALESCE(p5.IR112134, 0.0) AS pensiones,
        COALESCE(p5.IR1122, 0.0) AS pasivos,
        COALESCE(m.PAR25, 0.0) AS m714_bi,
        COALESCE(m.PAR25,0.0) + COALESCE(m.PAR4,0.0) + COALESCE(m.PAR12,0.0)
          + COALESCE(m.PAR13,0.0) + COALESCE(m.PAR60,0.0) AS m714_wtot,
        COALESCE(m.PAR40, 0.0) AS m714_cuota,
        GREATEST(0.0, COALESCE(r.M11,0.0)+COALESCE(r.M12,0.0)+COALESCE(r.M13,0.0)+COALESCE(r.M14,0.0)
                      +COALESCE(r.M3,0.0)+COALESCE(r.M4,0.0)+COALESCE(r.M61,0.0)) AS bgen,
        GREATEST(0.0, COALESCE(r.M2,0.0)+COALESCE(r.M5,0.0)) AS baho,
        COALESCE(r.M711, 0.0) AS cuota_irpf
      FROM '{p}/1_iden/1_iden_2023.parquet' i
      JOIN '{p}/personas_10_iden.parquet' per USING (IDENPER)
      JOIN mult_ccaa mc USING (CCAA)
      LEFT JOIN '{p}/5_patrimonio/5_patrimonio_2023.parquet' p5 USING (IDENPER)
      LEFT JOIN '{p}/2_renta/2_renta_2023.parquet' r USING (IDENPER)
      LEFT JOIN '{p}/6_m714/6_m714_2023.parquet' m USING (IDENPER)
      LEFT JOIN vh_val v USING (IDENPER)
      WHERE 2023 - per.ANNAC >= 18 AND i.CCAA IN {CCAA_SQL}
    )
    SELECT
      *,
      -- Base imponible aproximada del IP (para no declarantes y validación):
      -- vivienda habitual valorada con m_lt2m exenta hasta 300.000 € (art. 4.Nueve LIP),
      -- planes de pensiones exentos (art. 4.Cinco LIP), pasivos proporcionales a activos no exentos (art. 25 LIP).
      GREATEST(0.0,
        GREATEST(0.0, m_lt2m * vivhab_cat - 300000.0)
        + m_lt2m * (GREATEST(0.0, urb_cat - vivhab_cat) + rust_bice_cat)
        + fin_suj
        - pasivos * (
            1.0 - LEAST(1.0,
              LEAST(m_lt2m * vivhab_cat, 300000.0)
              / NULLIF(m_lt2m * (urb_cat + rust_bice_cat) + fin_suj + pensiones, 0.0)
            )
          )
      ) AS bi_ip_est,
      -- Riqueza neta total (para ordenar «Quién lo paga»): M714 total (BI + exentos) o 5_Patrimonio valorado
      CASE WHEN es_m714 THEN
        GREATEST(m714_wtot, m_lt2m * (urb_cat + rust_bice_cat) + fin_suj + pensiones - pasivos)
      ELSE
        m_lt2m * (urb_cat + rust_bice_cat) + fin_suj + pensiones - pasivos
      END AS w_total
    FROM base
    """)

    # Materializa ranking de riqueza (una sola pasada ordenada sobre 2,81M adultos)
    con.sql("""
    CREATE OR REPLACE TEMP TABLE adultos_rank AS
    SELECT
      *,
      (SUM(w) OVER (ORDER BY w_total DESC, IDENPER) - w / 2.0) / SUM(w) OVER () AS top_w
    FROM adultos_2023
    """)


def generar_matriz_y_resumen(con: duckdb.DuckDBPyConnection):
    """Pilares 2: matriz empírica P(grupo_riqueza | base, tramo_renta), parte M714 y resumen de cúspide."""
    print("=== Pilar 2: Matriz empírica renta x riqueza (IEF 2023) ===")

    # Resumen de cuotas de la cúspide y correlación de rangos (declarantes IRPF y todos los adultos)
    tot_adultos, n_adultos = con.sql("SELECT SUM(w), COUNT(*) FROM adultos_rank").fetchall()[0]
    n_ip_pond, n_ip_m = con.sql("SELECT SUM(w), COUNT(*) FROM adultos_rank WHERE es_m714").fetchall()[0]
    resumen_filas = [
        ["poblacion", "adultos_15ccaa", round(tot_adultos, 1), _validar_n(n_adultos, "adultos")],
        ["poblacion", "declarantes_m714", round(n_ip_pond, 1), _validar_n(n_ip_m, "m714")],
    ]

    matriz_filas = []
    for base, col in (("general", "bgen"), ("ahorro", "baho")):
        # Cuotas directas sobre declarantes IRPF (TIPCONTRIB != 'ND') y correlación ponderada de rangos
        cuts_q = (0.0001, 0.001, 0.01, 0.1, 0.5)
        r = con.sql(f"""
        WITH d AS (
          SELECT w, {col} AS val, 1.0 - top_w AS rk_w, top_w, es_m714,
                 (SUM(w) OVER (ORDER BY {col} ASC, IDENPER) - w / 2.0) / SUM(w) OVER () AS rk_y
          FROM adultos_rank
          WHERE TIPCONTRIB != 'ND'
        ),
        st AS (
          SELECT
            SUM(w) AS sw,
            SUM(w * rk_w) / SUM(w) AS mw,
            SUM(w * rk_y) / SUM(w) AS my
          FROM d
        )
        SELECT
          COUNT(*) AS n_decl,
          SUM(w * val) AS tot_val,
          SUM(w * val) FILTER (WHERE top_w <= 0.0001) / NULLIF(SUM(w * val), 0) AS q0001,
          SUM(w * val) FILTER (WHERE top_w <= 0.001)  / NULLIF(SUM(w * val), 0) AS q001,
          SUM(w * val) FILTER (WHERE top_w <= 0.01)   / NULLIF(SUM(w * val), 0) AS q01,
          SUM(w * val) FILTER (WHERE top_w <= 0.1)    / NULLIF(SUM(w * val), 0) AS q10,
          SUM(w * val) FILTER (WHERE top_w <= 0.5)    / NULLIF(SUM(w * val), 0) AS q50,
          SUM(w * val) FILTER (WHERE es_m714)         / NULLIF(SUM(w * val), 0) AS q_m714,
          (SUM(d.w * (d.rk_w - st.mw) * (d.rk_y - st.my)))
            / NULLIF(SQRT(SUM(d.w * POWER(d.rk_w - st.mw, 2)) * SUM(d.w * POWER(d.rk_y - st.my, 2))), 0) AS rho
        FROM d CROSS JOIN st
        """).fetchall()[0]
        et_d = _validar_n(r[0], f"resumen_{base}")
        resumen_filas.append([base, "base_declarantes_meur", round(r[1] / 1e6, 1), et_d])
        for qq, val in zip(cuts_q, r[2:7]):
            resumen_filas.append([base, f"parte_top_{qq:g}", round(val, 4), et_d])
        resumen_filas.append([base, "parte_declarantes_m714", round(r[7], 4), et_d])
        resumen_filas.append([base, "rho_rangos", round(r[8], 4), et_d])
        print(f"  {base}: top0.01%={100*r[2]:.2f}%  top0.1%={100*r[3]:.2f}%  top1%={100*r[4]:.2f}%  "
              f"top10%={100*r[5]:.2f}%  top50%={100*r[6]:.2f}%  M714={100*r[7]:.2f}%  rho={r[8]:.4f}")

        # Matriz de transición por tramos cuantílicos de declarantes con base > 0
        edges = TRAMOS_RENTA[base]
        nb = len(edges) - 1
        case_ib = "CASE " + " ".join(f"WHEN u < {edges[i + 1]} THEN {i}" for i in range(nb - 1)) + f" ELSE {nb - 1} END"
        case_wt = "CASE " + " ".join(f"WHEN top_w <= {g[2]} THEN {k}" for k, g in enumerate(GRUPOS_ATOMICOS[:-1])) + f" ELSE {len(GRUPOS_ATOMICOS) - 1} END"

        celdas = con.sql(f"""
        WITH pos AS (
          SELECT
            {case_wt} AS wt,
            es_m714, w, {col} AS val,
            (SUM(w) OVER (ORDER BY {col} ASC, IDENPER) - w / 2.0) / SUM(w) OVER () AS u
          FROM adultos_rank
          WHERE TIPCONTRIB != 'ND' AND {col} > 0
        ),
        b AS (
          SELECT {case_ib} AS ib, wt, es_m714, w, val FROM pos
        )
        SELECT
          ib, wt,
          COUNT(*) AS n_celda,
          SUM(w) AS w_celda,
          SUM(w * val) AS mass_celda
        FROM b GROUP BY 1, 2 ORDER BY 1, 2
        """).fetchall()

        m714_tramo = {
            row[0]: (row[1], row[2], row[3], row[4])
            for row in con.sql(f"""
            WITH pos AS (
              SELECT es_m714, w, {col} AS val,
                     (SUM(w) OVER (ORDER BY {col} ASC, IDENPER) - w / 2.0) / SUM(w) OVER () AS u
              FROM adultos_rank
              WHERE TIPCONTRIB != 'ND' AND {col} > 0
            )
            SELECT {case_ib} AS ib,
                   COUNT(*) FILTER (WHERE es_m714) AS n_m714,
                   SUM(w * val) FILTER (WHERE es_m714) / NULLIF(SUM(w * val), 0) AS parte_m714_mass,
                   SUM(w) FILTER (WHERE es_m714) / NULLIF(SUM(w), 0) AS parte_m714_n,
                   SUM(w * val) / NULLIF(SUM(w), 0) AS base_media
            FROM pos GROUP BY 1 ORDER BY 1
            """).fetchall()
        }

        por_ib = {ib: {} for ib in range(nb)}
        for ib, wt, n_c, w_c, m_c in celdas:
            por_ib[ib][wt] = (n_c, w_c, m_c)

        # Control de divulgación: en cada tramo de renta, garantizamos N >= 50 en todas las celdas publicadas
        # (y nunca < 20). Si algún decil inferior tiene N < 50 en la cola superior de renta, agrupamos primero
        # el 50-100 % (wt 8..12) y, si hiciera falta, el 10-100 % (wt 4..12) — así el 0,01/0,09/0,9/9 % queda intacto.
        for ib in range(nb):
            d = por_ib[ib]
            n_m7, pm_mass, pm_n, b_med = m714_tramo[ib]
            _validar_n(n_m7, f"m714_{base}_ib{ib}", minimo=UMBRAL_NOTA)
            tot_mass = sum(v[2] for v in d.values())
            tot_w = sum(v[1] for v in d.values())

            # Decide nivel de agrupación en la cola inferior de riqueza para garantizar N >= 20 (objetivo >= 50)
            ns_all = [d.get(k, (0, 0.0, 0.0))[0] for k in range(13)]
            ns_p50 = [d.get(k, (0, 0.0, 0.0))[0] for k in range(8)] + [sum(d.get(k, (0, 0.0, 0.0))[0] for k in range(8, 13))]
            ns_p10 = [d.get(k, (0, 0.0, 0.0))[0] for k in range(4)] + [sum(d.get(k, (0, 0.0, 0.0))[0] for k in range(4, 13))]
            ns_top1 = [sum(d.get(k, (0, 0.0, 0.0))[0] for k in range(3))] + [d.get(k, (0, 0.0, 0.0))[0] for k in range(3, 13)]

            if min(ns_all) >= UMBRAL_NOTA:
                bloques = [(GRUPOS_ATOMICOS[k][0], GRUPOS_ATOMICOS[k][1], GRUPOS_ATOMICOS[k][2], [k]) for k in range(13)]
            elif min(ns_p50) >= UMBRAL_NOTA:
                bloques = [(GRUPOS_ATOMICOS[k][0], GRUPOS_ATOMICOS[k][1], GRUPOS_ATOMICOS[k][2], [k]) for k in range(8)] + [
                    ("50-100%", 0.5, 1.0, list(range(8, 13)))
                ]
            elif min(ns_p10) >= UMBRAL_NOTA:
                bloques = [(GRUPOS_ATOMICOS[k][0], GRUPOS_ATOMICOS[k][1], GRUPOS_ATOMICOS[k][2], [k]) for k in range(4)] + [
                    ("10-100%", 0.1, 1.0, list(range(4, 13)))
                ]
            elif min(ns_all) >= MIN_PUBLICO:
                bloques = [(GRUPOS_ATOMICOS[k][0], GRUPOS_ATOMICOS[k][1], GRUPOS_ATOMICOS[k][2], [k]) for k in range(13)]
            elif min(ns_p50) >= MIN_PUBLICO:
                bloques = [(GRUPOS_ATOMICOS[k][0], GRUPOS_ATOMICOS[k][1], GRUPOS_ATOMICOS[k][2], [k]) for k in range(8)] + [
                    ("50-100%", 0.5, 1.0, list(range(8, 13)))
                ]
            elif min(ns_p10) >= MIN_PUBLICO:
                bloques = [(GRUPOS_ATOMICOS[k][0], GRUPOS_ATOMICOS[k][1], GRUPOS_ATOMICOS[k][2], [k]) for k in range(4)] + [
                    ("10-100%", 0.1, 1.0, list(range(4, 13)))
                ]
            else:
                # último recurso: agrupa 0-1% si el 0-0.01% tuviera < 20 en tramos bajos de renta
                assert min(ns_top1) >= MIN_PUBLICO, f"Celdas <20 en {base} ib={ib}: {ns_all}"
                bloques = [("0-1%", 0.0, 0.01, [0, 1, 2])] + [
                    (GRUPOS_ATOMICOS[k][0], GRUPOS_ATOMICOS[k][1], GRUPOS_ATOMICOS[k][2], [k]) for k in range(3, 13)
                ]

            suma_p = 0.0
            for nom_g, t0, t1, ks in bloques:
                n_b = sum(d.get(k, (0, 0.0, 0.0))[0] for k in ks)
                w_b = sum(d.get(k, (0, 0.0, 0.0))[1] for k in ks)
                m_b = sum(d.get(k, (0, 0.0, 0.0))[2] for k in ks)
                et = _validar_n(n_b, f"matriz_{base}_ib{ib}_{nom_g}")
                p_mass = m_b / tot_mass if tot_mass > 0 else 0.0
                p_n = w_b / tot_w if tot_w > 0 else 0.0
                suma_p += p_mass
                matriz_filas.append([
                    base, ib, edges[ib], edges[ib + 1], round(b_med, 1),
                    nom_g, t0, t1, round(p_mass, 6), round(p_n, 6),
                    round(pm_mass, 6), round(pm_n, 6), et,
                ])
            assert abs(suma_p - 1.0) < 1e-6, f"Suma != 1 en {base} ib={ib}: {suma_p}"

    _escribir_csv(
        DATOS_DIR / "ief_renta_riqueza_matriz.csv",
        ["base", "tramo_id", "u_desde", "u_hasta", "base_media_eur",
         "grupo_riqueza", "w_desde", "w_hasta", "prob_masa", "prob_personas",
         "parte_m714_masa", "parte_m714_personas", "etiqueta_n"],
        matriz_filas,
    )
    _escribir_csv(
        DATOS_DIR / "ief_renta_riqueza_resumen.csv",
        ["base", "medida", "valor", "etiqueta_n"],
        resumen_filas,
    )


def generar_no_declarantes(con: duckdb.DuckDBPyConnection):
    """Pilar 1: no declarantes de IP por CCAA y franja de 50k [0..700k €] con VIVHAB2023 + INM_PR2023."""
    print("=== Pilar 1: No declarantes de IP por CCAA (IEF 2023 + Módulo Inmobiliario) ===")

    # Metadatos por CCAA: m_lt2m, m_all, población adulta 2023 y validación [0,7-1M] / [1-2M]
    meta_rows = con.sql("""
    SELECT
      a.CCAA,
      mc.n_m714_all,
      mc.n_m714_lt2m,
      mc.m_all,
      mc.m_lt2m,
      COUNT(*) AS n_adultos_muestra,
      SUM(a.w) AS adultos_ief_2023,
      SUM(a.w) FILTER (WHERE a.es_m714 AND a.m714_bi >= 7e5 AND a.m714_bi < 1e6) AS m714_07_1,
      SUM(a.w) FILTER (WHERE a.bi_ip_est >= 7e5 AND a.bi_ip_est < 1e6) AS est_07_1,
      SUM(a.w) FILTER (WHERE a.es_m714 AND a.m714_bi >= 1e6 AND a.m714_bi < 2e6) AS m714_1_2,
      SUM(a.w) FILTER (WHERE a.bi_ip_est >= 1e6 AND a.bi_ip_est < 2e6) AS est_1_2,
      COUNT(*) FILTER (WHERE a.bi_ip_est >= 7e5 AND a.bi_ip_est < 1e6) AS n_est_07_1,
      COUNT(*) FILTER (WHERE a.bi_ip_est >= 1e6 AND a.bi_ip_est < 2e6) AS n_est_1_2
    FROM adultos_rank a
    JOIN mult_ccaa mc USING (CCAA)
    GROUP BY 1, 2, 3, 4, 5
    ORDER BY 1
    """).fetchall()

    meta_out = []
    tot_m7_12_sb = tot_est_12_sb = tot_m7_07_sb = tot_est_07_sb = 0.0
    for r in meta_rows:
        cc = CCAA_MAP[r[0]]
        et_lt2m = _validar_n(r[2], f"m_lt2m_{cc}", minimo=UMBRAL_NOTA)
        _validar_n(r[11], f"est_07_1_{cc}", minimo=MIN_PUBLICO)
        _validar_n(r[12], f"est_1_2_{cc}", minimo=MIN_PUBLICO)
        if cc in CCAA_SIN_BONIF_2023:
            tot_m7_07_sb += r[7] or 0.0
            tot_est_07_sb += r[8] or 0.0
            tot_m7_12_sb += r[9] or 0.0
            tot_est_12_sb += r[10] or 0.0
        meta_out.append([
            cc, round(r[4], 4), round(r[3], 4), round(r[6], 1),
            round(r[7] or 0.0, 1), round(r[8] or 0.0, 1),
            round(r[9] or 0.0, 1), round(r[10] or 0.0, 1),
            et_lt2m,
        ])
    print(f"  Validación 8 CCAA sin bonificación (2023): [1-2 M€] est={tot_est_12_sb:,.0f} vs M714={tot_m7_12_sb:,.0f} "
          f"(ratio={tot_est_12_sb / tot_m7_12_sb:.3f}); [0,7-1 M€] est={tot_est_07_sb:,.0f} vs M714={tot_m7_07_sb:,.0f}")

    # Franjas de 50.000 € de 0 a 700.000 € por CCAA (solo no declarantes de M714)
    bandas = con.sql("""
    SELECT
      CCAA,
      CAST(FLOOR(bi_ip_est / 50000.0) AS INT) AS banda,
      COUNT(*) AS n_muestra,
      SUM(w) AS adultos,
      SUM(w * bi_ip_est) / NULLIF(SUM(w), 0) AS base_media
    FROM adultos_rank
    WHERE NOT es_m714 AND bi_ip_est >= 0 AND bi_ip_est < 700000.0
    GROUP BY 1, 2
    ORDER BY 1, 2
    """).fetchall()

    # Verifica cobertura completa 15 x 14 = 210 celdas y N >= 50 en todas
    nd_out = []
    min_n = 10**9
    for cc_cod, b, n_m, w_sum, b_med in bandas:
        cc = CCAA_MAP[cc_cod]
        min_n = min(min_n, n_m)
        et = _validar_n(n_m, f"pat_nd_{cc}_b{b}", minimo=UMBRAL_NOTA)
        nd_out.append([cc, b * 50_000, (b + 1) * 50_000, round(w_sum, 1), round(b_med, 1), et])
    assert len(nd_out) == 15 * 14, f"Esperadas 210 celdas, obtenidas {len(nd_out)}"
    print(f"  No declarantes 15 CCAA x 14 franjas = 210 celdas; min(N)={min_n} (>= 50 en todas!)")

    _escribir_csv(
        DATOS_DIR / "ief_pat_no_declarantes.csv",
        ["ccaa", "desde_eur", "hasta_eur", "adultos_ief_2023", "base_media_eur", "etiqueta_n"],
        nd_out,
    )
    _escribir_csv(
        DATOS_DIR / "ief_pat_no_declarantes_meta.csv",
        ["ccaa", "mult_inm_lt2m", "mult_inm_all", "adultos_ief_2023",
         "m714_07_1", "est_07_1", "m714_1_2", "est_1_2", "etiqueta_n_mult"],
        meta_out,
    )


def generar_irpf_declarantes_ip(con: duckdb.DuckDBPyConnection):
    """Pilar 3: perfil real de IRPF de los declarantes M714 por tramo de BI y por umbrales Zucman."""
    print("=== Pilar 3: Perfil IRPF de declarantes M714 y umbrales Zucman (IEF 2023) ===")
    filas = []

    # Parte A: 11 tramos de base imponible (PAR25)
    for lo, hi, etq in TRAMOS_BI_M714:
        cond = f"m714_bi >= {lo}" + (f" AND m714_bi < {hi}" if hi is not None else "")
        r = con.sql(f"""
        SELECT
          COUNT(*) AS n_m,
          SUM(w) AS declarantes,
          SUM(w * m714_bi) / NULLIF(SUM(w), 0) AS bi_media,
          SUM(w * m714_wtot) / NULLIF(SUM(w), 0) AS wtot_media,
          SUM(w * cuota_irpf) / NULLIF(SUM(w), 0) AS irpf_medio,
          SUM(w * cuota_irpf) / NULLIF(SUM(w * m714_bi), 0) AS irpf_sobre_bi,
          SUM(w * cuota_irpf) / NULLIF(SUM(w * m714_wtot), 0) AS irpf_sobre_wtot,
          SUM(w * bgen) / NULLIF(SUM(w), 0) AS bgen_media,
          SUM(w * baho) / NULLIF(SUM(w), 0) AS baho_media
        FROM adultos_rank
        WHERE es_m714 AND {cond}
        """).fetchall()[0]
        et = _validar_n(r[0], f"irpf_ip_{etq}", minimo=UMBRAL_NOTA)
        filas.append([
            "tramo_bi", etq, lo, hi if hi is not None else "",
            round(r[1], 1), round(r[2], 1), round(r[3], 1),
            round(r[4], 1), round(r[5], 6), round(r[6], 6),
            round(r[7], 1), round(r[8], 1), et,
        ])
        print(f"  BI {etq:8s}: N={r[0]:5d}  decl={r[1]:7.0f}  IRPF medio={r[4]:9,.0f} €  IRPF/BI={100*r[5]:.2f}%")

    # Parte B: 4 umbrales Zucman sobre patrimonio total declarado (BI + exentos)
    for u in UMBRALES_ZUCMAN:
        r = con.sql(f"""
        SELECT
          COUNT(*) AS n_m,
          SUM(w) AS declarantes,
          SUM(w * m714_bi) / NULLIF(SUM(w), 0) AS bi_media,
          SUM(w * m714_wtot) / NULLIF(SUM(w), 0) AS wtot_media,
          SUM(w * cuota_irpf) / NULLIF(SUM(w), 0) AS irpf_medio,
          SUM(w * cuota_irpf) / NULLIF(SUM(w * m714_bi), 0) AS irpf_sobre_bi,
          SUM(w * cuota_irpf) / NULLIF(SUM(w * m714_wtot), 0) AS irpf_sobre_wtot,
          SUM(w * bgen) / NULLIF(SUM(w), 0) AS bgen_media,
          SUM(w * baho) / NULLIF(SUM(w), 0) AS baho_media
        FROM adultos_rank
        WHERE es_m714 AND m714_wtot >= {u}
        """).fetchall()[0]
        etq = f">={int(u // 1_000_000)}M"
        et = _validar_n(r[0], f"zucman_{etq}", minimo=UMBRAL_NOTA)
        filas.append([
            "umbral_zucman", etq, u, "",
            round(r[1], 1), round(r[2], 1), round(r[3], 1),
            round(r[4], 1), round(r[5], 6), round(r[6], 6),
            round(r[7], 1), round(r[8], 1), et,
        ])
        print(f"  Zucman {etq:6s}: N={r[0]:5d}  decl={r[1]:6.0f}  Wtot medio={r[3]/1e6:6.2f} M€  "
              f"IRPF medio={r[4]:10,.0f} €  IRPF/W={100*r[6]:.4f}%")

    _escribir_csv(
        DATOS_DIR / "ief_irpf_tramos_ip.csv",
        ["tipo", "tramo", "desde_eur", "hasta_eur", "declarantes_ief_2023",
         "bi_media_eur", "wtot_media_eur", "irpf_medio_eur", "irpf_sobre_bi",
         "irpf_sobre_wtot", "bgen_media_eur", "baho_media_eur", "etiqueta_n"],
        filas,
    )


def main():
    con = duckdb.connect()
    crear_vistas(con)
    generar_matriz_y_resumen(con)
    generar_no_declarantes(con)
    generar_irpf_declarantes_ip(con)
    print("\nFase 1.3 completada: todos los CSV verificados con protocolo IEF (N >= 20).")


if __name__ == "__main__":
    main()
