"""Fase 1.2: matriz empírica de incidencia distributiva de Sucesiones («Quién lo paga» sin
«Sin asignar») y perfiles regionales reales del Panel de Hogares IEF-AEAT-INE (2019-2024).

Uso:
  python herramientas/ief/fase12_sucesiones_ief.py

Lee exclusivamente los Parquet locales en C:/data/ief_microdatos/parquet/ (1_iden, personas_10_iden,
5_patrimonio, 6_m714, inmobiliario/{vivhab,inm_pr}_2023 y adicionales/{causantes,herederos}) y
escribe 3 CSV agregados en datos/, todos sometidos al protocolo de divulgación del IEF (04/12/2024,
herramientas/ief/divulgacion.py: N >= 20 sin ponderar en toda celda publicada; nunca enteros < 50):

  1. datos/ief_sucesiones_quien_paga.csv -- matriz empírica P(grupo_riqueza_13 | tramo_herencia)
                                            sobre pares reales Causante-Heredero (2019-2023)
  2. datos/ief_sucesiones_resumen.csv    -- métricas de cobertura, concentración de la masa heredada
                                            y correlación de rangos herencia x riqueza adulta
  3. datos/ief_sucesiones_ccaa.csv       -- perfil empírico de causantes, herederos por causante,
                                            grupos de parentesco y patrimonio por las 15 CCAA (2022-2024)
"""
from __future__ import annotations

import csv
import os
import sys
from pathlib import Path

import duckdb

RAIZ = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(RAIZ))

from herramientas.ief.divulgacion import N_MIN_PUBLICAR as MIN_PUBLICO, N_NOTA as UMBRAL_NOTA, etiqueta_n  # noqa: E402
from herramientas.ief.fase13_quien_paga_ief import (  # noqa: E402
    CCAA_MAP,
    CCAA_SQL,
    GRUPOS_ATOMICOS,
    PARQUET_DIR,
    DATOS_DIR,
    _escribir_csv,
    _validar_n,
    crear_vistas,
)

# Base imponible oficial de Sucesiones en Cataluña 2023 (ATC, datos/isd_cat_2023_grupos.csv)
BI_CAT_ATC_2023_EUR = 18_059_400_000.0

# Tramos de base imponible estimada de la herencia (en euros, escala ISD calibrada a ATC Cataluña)
TRAMOS_HERENCIA = [
    (0.0, 25_000.0),
    (25_000.0, 50_000.0),
    (50_000.0, 100_000.0),
    (100_000.0, 200_000.0),
    (200_000.0, 400_000.0),
    (400_000.0, 800_000.0),
    (800_000.0, 2_000_000.0),
    (2_000_000.0, None),
]


def _crear_panel_patrimonio(con: duckdb.DuckDBPyConnection, anios: tuple[int, ...]):
    """Materializa patrimonio neto estimado por persona-año para los ejercicios requeridos."""
    p = PARQUET_DIR.as_posix()
    uniones = []
    for a in anios:
        cols_p5 = {r[0] for r in con.sql(f"DESCRIBE SELECT * FROM '{p}/5_patrimonio/5_patrimonio_{a}.parquet'").fetchall()}
        extra_36 = "+COALESCE(p5.IR112136,0.0)" if "IR112136" in cols_p5 else ""
        w_p5 = (
            "mc.m_lt2m * (COALESCE(p5.IR112111a,0.0)+COALESCE(p5.IR112112a,0.0)+COALESCE(p5.IR112113a,0.0))"
            " + COALESCE(p5.IR11212,0.0)+COALESCE(p5.IR112131,0.0)+COALESCE(p5.IR112132,0.0)"
            f" + COALESCE(p5.IR112133,0.0)+COALESCE(p5.IR112134,0.0)+COALESCE(p5.IR112135,0.0){extra_36}"
            " + COALESCE(p5.IR11214,0.0) - COALESCE(p5.IR1122,0.0)"
        )
        uniones.append(f"""
        SELECT
            {a}::SMALLINT AS anio,
            i.IDENPER,
            i.CCAA,
            i.FACTORCAL AS w,
            CASE WHEN m.IDENPER IS NOT NULL THEN
                GREATEST(
                    COALESCE(m.PAR25,0.0)+COALESCE(m.PAR4,0.0)+COALESCE(m.PAR12,0.0)
                      +COALESCE(m.PAR13,0.0)+COALESCE(m.PAR60,0.0),
                    {w_p5}
                )
            ELSE {w_p5} END AS w_est
        FROM '{p}/1_iden/1_iden_{a}.parquet' i
        JOIN mult_ccaa mc USING (CCAA)
        LEFT JOIN '{p}/5_patrimonio/5_patrimonio_{a}.parquet' p5 USING (IDENPER)
        LEFT JOIN '{p}/6_m714/6_m714_{a}.parquet' m USING (IDENPER)
        WHERE i.CCAA IN {CCAA_SQL}
        """)
    con.sql("CREATE OR REPLACE TEMP TABLE panel_w12 AS " + " UNION ALL ".join(uniones))


def _fusionar_bloques_riqueza(d: dict[int, tuple[int, float, float]], objetivo: int = UMBRAL_NOTA):
    """Agrupa bloques adyacentes de los 13 tramos atómicos de riqueza hasta que cada bloque
    tenga N >= objetivo (o al menos >= MIN_PUBLICO=20), preservando al máximo la resolución
    de la cúspide (0-0.01%, 0.01-0.1%, 0.1-1%, 1-10%)."""
    # Representación como lista mutable de [t0, t1, [indices]]
    bloques = [[GRUPOS_ATOMICOS[k][1], GRUPOS_ATOMICOS[k][2], [k]] for k in range(len(GRUPOS_ATOMICOS))]

    def n_blk(b):
        return sum(d.get(k, (0, 0.0, 0.0))[0] for k in b[2])

    for umbral in (MIN_PUBLICO, objetivo):
        # Mientras exista algún bloque con n < umbral y haya más de 1 bloque, fusionar el más pequeño
        # con el vecino que tenga menor n (dando prioridad a fusionar dentro de la cola baja 50-100% / 10-50%)
        while len(bloques) > 1 and min(n_blk(b) for b in bloques) < umbral:
            # Elegimos el bloque con menor n (en empate, el de mayor t1 -> cola baja primero)
            idx = min(range(len(bloques)), key=lambda i: (n_blk(bloques[i]), -bloques[i][1]))
            if idx == 0:
                vec = 1
            elif idx == len(bloques) - 1:
                vec = idx - 1
            else:
                # Preferir fusionar hacia abajo si ambos están en la mitad inferior o si el vecino inferior es menor
                n_izq, n_der = n_blk(bloques[idx - 1]), n_blk(bloques[idx + 1])
                vec = idx + 1 if (bloques[idx][0] >= 0.1 and n_der <= n_izq * 1.5) or n_der < n_izq else idx - 1
            a, b = (idx, vec) if idx < vec else (vec, idx)
            bloques[a] = [bloques[a][0], bloques[b][1], bloques[a][2] + bloques[b][2]]
            bloques.pop(b)
    return bloques


def _etiqueta_intervalo(t0: float, t1: float) -> str:
    def f(x: float) -> str:
        p = x * 100.0
        if abs(p - round(p)) < 1e-6:
            return f"{int(round(p))}"
        return f"{p:g}"
    return f"{f(t0)}-{f(t1)}%"


def generar_ccaa_y_kval(con: duckdb.DuckDBPyConnection) -> float:
    """Genera datos/ief_sucesiones_ccaa.csv (devengos 2022-2024) y devuelve k_val de Cataluña."""
    print("=== 1. Perfiles regionales reales de Sucesiones por las 15 CCAA (2022-2024) ===")
    p = PARQUET_DIR.as_posix()
    filas_sql = con.sql(f"""
    WITH caus_dedup AS (
        SELECT DISTINCT IDENPER_CAUS, IDENPER_SP, anio_devengo, grupo_parentesco
        FROM '{p}/adicionales/causantes.parquet'
        WHERE modalidad = 'Sucesiones' AND anio_devengo IN (2022, 2023, 2024)
    ),
    caus_ag AS (
        SELECT
            IDENPER_CAUS,
            anio_devengo,
            GREATEST(1, COUNT(*)) AS n_her,
            SUM(CASE WHEN grupo_parentesco LIKE 'Descendientes%< 21%'
                      OR grupo_parentesco LIKE 'Desc.%>= 21%' THEN 1 ELSE 0 END) AS n_g12,
            SUM(CASE WHEN grupo_parentesco LIKE '%segundo y tercer%' THEN 1 ELSE 0 END) AS n_g3,
            SUM(CASE WHEN grupo_parentesco LIKE '%cuarto%' THEN 1 ELSE 0 END) AS n_g4
        FROM caus_dedup
        GROUP BY 1, 2
    )
    SELECT
        pw.CCAA,
        COUNT(*) AS n_caus_m,
        SUM(c.n_g12) AS n_g12_m,
        SUM(c.n_g3 + c.n_g4) AS n_g34_m,
        SUM(c.n_her) AS n_her_m,
        SUM(pw.w) / 3.0 AS caus_anual,
        SUM(pw.w * c.n_her) / 3.0 AS her_anual,
        SUM(pw.w * c.n_her) / SUM(pw.w) AS her_x_caus,
        100.0 * SUM(pw.w * c.n_g12) / NULLIF(SUM(pw.w * (c.n_g12 + c.n_g3 + c.n_g4)), 0) AS pct_g12,
        100.0 * SUM(pw.w * (c.n_g3 + c.n_g4)) / NULLIF(SUM(pw.w * (c.n_g12 + c.n_g3 + c.n_g4)), 0) AS pct_colaterales,
        SUM(pw.w * GREATEST(0.0, pw.w_est)) / SUM(pw.w) AS w_caus_med,
        SUM(pw.w * GREATEST(0.0, pw.w_est)) / SUM(pw.w * c.n_her) AS base_her_med,
        SUM(pw.w * GREATEST(0.0, pw.w_est)) / 3.0 AS bi_anual_raw
    FROM caus_ag c
    JOIN panel_w12 pw ON pw.IDENPER = c.IDENPER_CAUS AND pw.anio = c.anio_devengo - 1
    GROUP BY 1 ORDER BY 1
    """).fetchall()

    por_cc = {CCAA_MAP[r[0]]: r for r in filas_sql}
    base_cat = por_cc["CAT"][11]
    bi_cat_raw = por_cc["CAT"][12]
    k_val = BI_CAT_ATC_2023_EUR / bi_cat_raw
    print(f"  CAT BI_raw={bi_cat_raw/1e6:,.1f} M€ vs ATC 2023={BI_CAT_ATC_2023_EUR/1e6:,.1f} M€ -> k_val={k_val:.4f}")

    out_filas = []
    for cc in sorted(por_cc):
        _, n_m, n_g12_m, n_g34_m, n_her_m, c_a, h_a, h_c, pg12, pg34, wc, bh, _ = por_cc[cc]
        et = _validar_n(n_m, f"sucesiones_ccaa_{cc}", minimo=UMBRAL_NOTA)
        # Solo publicar composición por parentesco cuando el campo esté informado (>= 50 % de herederos)
        # y tanto G1+G2 como colaterales (G3+G4) cumplan estrictamente N >= 50.
        cob_par = (n_g12_m + n_g34_m) / max(1, n_her_m)
        if cob_par >= 0.50 and n_g12_m >= UMBRAL_NOTA and n_g34_m >= UMBRAL_NOTA:
            s_g12, s_g34, et_par = round(pg12, 2), round(pg34, 2), etiqueta_n(n_g34_m)
        else:
            s_g12, s_g34, et_par = "", "", "suprimido"
        out_filas.append([
            cc, round(c_a, 1), round(h_a, 1), round(h_c, 3),
            s_g12, s_g34, round(wc, 1), round(bh, 1), round(bh / base_cat, 4),
            et, et_par,
        ])
    _escribir_csv(
        DATOS_DIR / "ief_sucesiones_ccaa.csv",
        ["ccaa", "causantes_anual", "herederos_anual", "her_por_causante",
         "pct_g12", "pct_colaterales", "w_caus_media_eur", "base_her_media_eur",
         "ratio_base_cat", "etiqueta_n", "etiqueta_n_colaterales"],
        out_filas,
    )
    return k_val


def generar_matriz_y_resumen(con: duckdb.DuckDBPyConnection, k_val: float):
    """Genera datos/ief_sucesiones_quien_paga.csv y datos/ief_sucesiones_resumen.csv."""
    print("=== 2. Matriz empírica P(grupo_riqueza_13 | tramo_herencia) sobre pares Causante-Heredero (2019-2023) ===")
    p = PARQUET_DIR.as_posix()

    # Construir tabla de pares Causante-Heredero (devengos 2019-2023) donde:
    #  - el heredero está en adultos_rank (riqueza real 2023 en 15 CCAA)
    #  - el causante está en panel_w12 en t-1 (2018-2022), dando base_est = k_val * w_caus / n_her
    # Nota: para el número de herederos del causante usamos causantes.parquet (tiene TODOS los herederos del causante)
    con.sql(f"""
    CREATE OR REPLACE TEMP TABLE pares_ch AS
    WITH caus_n AS (
        SELECT IDENPER_CAUS, anio_devengo, GREATEST(1, COUNT(DISTINCT IDENPER_SP)) AS n_her
        FROM '{p}/adicionales/causantes.parquet'
        WHERE modalidad = 'Sucesiones' AND anio_devengo BETWEEN 2019 AND 2023
        GROUP BY 1, 2
    ),
    her_dedup AS (
        SELECT DISTINCT IDENPER_SP, IDENPER_CAUS, anio_devengo
        FROM '{p}/adicionales/herederos.parquet'
        WHERE modalidad = 'Sucesiones' AND anio_devengo BETWEEN 2019 AND 2023
    ),
    her_n_fallback AS (
        SELECT IDENPER_CAUS, anio_devengo, GREATEST(1, COUNT(*)) AS n_her_fb
        FROM her_dedup GROUP BY 1, 2
    )
    SELECT
        h.IDENPER_SP,
        h.anio_devengo,
        ar.w AS w_her,
        ar.w_total AS w23_her,
        ar.top_w,
        GREATEST(0.0, pw.w_est) * {k_val} / COALESCE(cn.n_her, hfb.n_her_fb) AS base_her_est
    FROM her_dedup h
    JOIN adultos_rank ar ON ar.IDENPER = h.IDENPER_SP
    JOIN panel_w12 pw ON pw.IDENPER = h.IDENPER_CAUS AND pw.anio = h.anio_devengo - 1
    LEFT JOIN caus_n cn ON cn.IDENPER_CAUS = h.IDENPER_CAUS AND cn.anio_devengo = h.anio_devengo
    LEFT JOIN her_n_fallback hfb ON hfb.IDENPER_CAUS = h.IDENPER_CAUS AND hfb.anio_devengo = h.anio_devengo
    WHERE pw.w_est > 0
    """)

    # Asignar cada par a su tramo de herencia y a su grupo atómico de riqueza (0..12)
    nb = len(TRAMOS_HERENCIA)
    case_tr = "CASE " + " ".join(
        f"WHEN base_her_est < {hi} THEN {i}"
        for i, (_, hi) in enumerate(TRAMOS_HERENCIA) if hi is not None
    ) + f" ELSE {nb - 1} END"
    case_wt = "CASE " + " ".join(
        f"WHEN top_w <= {g[2]} THEN {k}"
        for k, g in enumerate(GRUPOS_ATOMICOS[:-1])
    ) + f" ELSE {len(GRUPOS_ATOMICOS) - 1} END"

    celdas = con.sql(f"""
    WITH b AS (
        SELECT {case_tr} AS ib, {case_wt} AS wt, w_her, base_her_est
        FROM pares_ch
    )
    SELECT ib, wt, COUNT(*) AS n_c, SUM(w_her) AS w_c, SUM(w_her * base_her_est) AS m_c
    FROM b GROUP BY 1, 2 ORDER BY 1, 2
    """).fetchall()

    por_ib = {ib: {} for ib in range(nb)}
    for ib, wt, n_c, w_c, m_c in celdas:
        por_ib[ib][wt] = (n_c, w_c, m_c)

    matriz_filas = []
    for ib, (lo, hi) in enumerate(TRAMOS_HERENCIA):
        d = por_ib[ib]
        n_tot = sum(v[0] for v in d.values())
        w_tot = sum(v[1] for v in d.values())
        m_tot = sum(v[2] for v in d.values())
        b_med = m_tot / w_tot if w_tot > 0 else 0.0
        _validar_n(n_tot, f"tramo_her_{ib}", minimo=UMBRAL_NOTA)

        bloques = _fusionar_bloques_riqueza(d, objetivo=UMBRAL_NOTA)
        print(f"  Tramo {ib} [{lo/1e3:.0f}k, {('inf' if hi is None else f'{hi/1e3:.0f}k')}): N={n_tot:,}, base_med={b_med/1e3:.1f}k€, {len(bloques)} bloques")
        suma_p = 0.0
        for t0, t1, ks in bloques:
            n_b = sum(d.get(k, (0, 0.0, 0.0))[0] for k in ks)
            w_b = sum(d.get(k, (0, 0.0, 0.0))[1] for k in ks)
            m_b = sum(d.get(k, (0, 0.0, 0.0))[2] for k in ks)
            et = _validar_n(n_b, f"suc_mat_ib{ib}_{t0}_{t1}", minimo=MIN_PUBLICO)
            pm = m_b / m_tot if m_tot > 0 else 0.0
            pn = w_b / w_tot if w_tot > 0 else 0.0
            suma_p += pm
            matriz_filas.append([
                ib, int(lo), "" if hi is None else int(hi), round(b_med, 1),
                _etiqueta_intervalo(t0, t1), t0, t1,
                round(pm, 6), round(pn, 6), et,
            ])
        assert abs(suma_p - 1.0) < 1e-4, f"Suma != 1 en tramo {ib}: {suma_p}"

    _escribir_csv(
        DATOS_DIR / "ief_sucesiones_quien_paga.csv",
        ["tramo_id", "base_desde_eur", "base_hasta_eur", "base_media_eur",
         "grupo_riqueza", "w_desde", "w_hasta", "prob_masa", "prob_herederos", "etiqueta_n"],
        matriz_filas,
    )

    # Resumen agregado: cobertura de herederos 2021-2023, cuotas de masa heredada (pares y dW+) y rho
    print("=== 3. Resumen distributivo de Sucesiones (IEF 2019-2023) ===")
    r_par = con.sql("""
    WITH d AS (
        SELECT w_her AS w, base_her_est AS b, 1.0 - top_w AS rk_w, top_w,
               (SUM(w_her) OVER (ORDER BY base_her_est ASC, IDENPER_SP, anio_devengo) - 0.5 * w_her)
                 / SUM(w_her) OVER () AS rk_b
        FROM pares_ch
    ),
    st AS (
        SELECT SUM(w * rk_w) / SUM(w) AS mw, SUM(w * rk_b) / SUM(w) AS mb FROM d
    )
    SELECT
        COUNT(*) AS n_pares,
        SUM(w * b) FILTER (WHERE top_w <= 0.0001) / SUM(w * b) AS m0001,
        SUM(w * b) FILTER (WHERE top_w <= 0.001)  / SUM(w * b) AS m001,
        SUM(w * b) FILTER (WHERE top_w <= 0.01)   / SUM(w * b) AS m01,
        SUM(w * b) FILTER (WHERE top_w <= 0.10)   / SUM(w * b) AS m10,
        SUM(w * b) FILTER (WHERE top_w <= 0.50)   / SUM(w * b) AS m50,
        SUM(w) FILTER (WHERE top_w <= 0.0001) / SUM(w) AS n0001,
        SUM(w) FILTER (WHERE top_w <= 0.001)  / SUM(w) AS n001,
        SUM(w) FILTER (WHERE top_w <= 0.01)   / SUM(w) AS n01,
        SUM(w) FILTER (WHERE top_w <= 0.10)   / SUM(w) AS n10,
        SUM(w) FILTER (WHERE top_w <= 0.50)   / SUM(w) AS n50,
        SUM(d.w * (d.rk_w - st.mw) * (d.rk_b - st.mb))
          / NULLIF(SQRT(SUM(d.w * POWER(d.rk_w - st.mw, 2)) * SUM(d.w * POWER(d.rk_b - st.mb, 2))), 0) AS rho
    FROM d CROSS JOIN st
    """).fetchall()[0]

    # Cobertura sobre todos los herederos 2021-2023 en adultos_rank
    r_cob = con.sql(f"""
    WITH h2123 AS (
        SELECT DISTINCT IDENPER_SP, anio_devengo
        FROM '{p}/adicionales/herederos.parquet'
        WHERE modalidad = 'Sucesiones' AND anio_devengo IN (2021, 2022, 2023)
    )
    SELECT COUNT(*) AS tot, COUNT(ar.IDENPER) AS en_ad23
    FROM h2123 LEFT JOIN adultos_rank ar ON ar.IDENPER = h2123.IDENPER_SP
    """).fetchall()[0]

    et_p = _validar_n(r_par[0], "resumen_pares", minimo=UMBRAL_NOTA)
    et_c = _validar_n(r_cob[1], "resumen_cob", minimo=UMBRAL_NOTA)
    res_filas = [
        ["cobertura", "herederos_2021_2023_en_adultos_pct", round(100.0 * r_cob[1] / r_cob[0], 2), et_c],
        ["cobertura", "pares_causante_heredero_2019_2023", r_par[0], et_p],
        ["cobertura", "factor_valoracion_cat_atc", round(k_val, 4), et_p],
        ["pares_masa", "parte_top_0.0001", round(r_par[1], 4), et_p],
        ["pares_masa", "parte_top_0.001", round(r_par[2], 4), et_p],
        ["pares_masa", "parte_top_0.01", round(r_par[3], 4), et_p],
        ["pares_masa", "parte_top_0.1", round(r_par[4], 4), et_p],
        ["pares_masa", "parte_top_0.5", round(r_par[5], 4), et_p],
        ["pares_masa", "rho_rangos", round(r_par[11], 4), et_p],
        ["pares_herederos", "parte_top_0.0001", round(r_par[6], 4), et_p],
        ["pares_herederos", "parte_top_0.001", round(r_par[7], 4), et_p],
        ["pares_herederos", "parte_top_0.01", round(r_par[8], 4), et_p],
        ["pares_herederos", "parte_top_0.1", round(r_par[9], 4), et_p],
        ["pares_herederos", "parte_top_0.5", round(r_par[10], 4), et_p],
    ]
    _escribir_csv(
        DATOS_DIR / "ief_sucesiones_resumen.csv",
        ["bloque", "medida", "valor", "etiqueta_n"],
        res_filas,
    )
    print(f"  Pares Causante-Heredero (2019-2023): N={r_par[0]:,} | rho={r_par[11]:.4f}")
    print(f"  Masa heredada -> top0.01%={100*r_par[1]:.2f}%, top0.1%={100*r_par[2]:.2f}%, top1%={100*r_par[3]:.2f}%, top10%={100*r_par[4]:.2f}%, top50%={100*r_par[5]:.2f}%")


def main():
    con = duckdb.connect()
    crear_vistas(con)
    _crear_panel_patrimonio(con, (2018, 2019, 2020, 2021, 2022, 2023))
    k_val = generar_ccaa_y_kval(con)
    generar_matriz_y_resumen(con, k_val)
    print("Fase 1.2 completada con éxito.")
    sys.stdout.flush()
    os._exit(0)


if __name__ == "__main__":
    main()
