"""Contabilidad limpia de fugas recaudatorias del ITSGF (sin distorsión por valores extremos en la cola).

Compara dos enfoques transparentes sobre la cohorte fija de MAD+AND+GAL (BI_2020 >= 3,7 M€):
  1) Enfoque paramétrico DDD (principal): aplica a cada contribuyente de 2021 los efectos causales
     estimados en DDD balanceado sobre log(BI) (-9,5 % en 2022, -12,3 % en 2023 en MAD; -7,5 % / -10,1 % en 3 CCAA)
     y sobre el límite conjunto (2022: efecto reporte PAR36; 2023: compresión real de capital mobiliario en 2_Renta),
     evaluando la cuota exacta IP+ITSGF con motor/ip.py.
  2) Enfoque no paramétrico recortado (p99): usa el crecimiento mediano de BI en las 12 CCAA de control
     como contrafactual para 2021->2022 y 2021->2023 (evitando que 2-3 centimillonarios distorsionen la media).

Actualiza datos/articulo_a_fugas_limpias.csv (solo agregados, N >= 20).
"""
from __future__ import annotations
import csv, os, sys
from pathlib import Path
import duckdb
import numpy as np

RAIZ = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(RAIZ))
from motor import ip  # noqa: E402
from herramientas.ief.estimacion_articulo_a import MIN_N_CELDA, crear_panel_cohorte_m714  # noqa: E402

IEF_A_CCAA = {
    "01": "AND", "02": "ARA", "03": "AST", "04": "BAL", "05": "CAN",
    "06": "CNT", "07": "CYL", "08": "CLM", "09": "CAT", "10": "VAL",
    "11": "EXT", "12": "GAL", "13": "MAD", "14": "MUR", "17": "RIO",
}
OUT_CSV = RAIZ / "datos" / "articulo_a_fugas_limpias.csv"


def main():
    con = duckdb.connect()
    crear_panel_cohorte_m714(con)

    # 1) Crecimiento mediano (robusto a cola Pareto) de BI en Control vs Tratadas (cohorte fija >= 3.7M)
    meds = con.execute("""
    WITH b AS (
        SELECT p21.IDENPER, p21.tratada_3, p21.es_mad, p21.par25 AS bi21,
               p22.par25 AS bi22, p23.par25 AS bi23
        FROM panel_cohorte p21
        LEFT JOIN panel_cohorte p22 ON p21.IDENPER = p22.IDENPER AND p22.anio = 2022 AND p22.declara_m714 = 1
        LEFT JOIN panel_cohorte p23 ON p21.IDENPER = p23.IDENPER AND p23.anio = 2023 AND p23.declara_m714 = 1
        WHERE p21.anio = 2021 AND p21.expuesto_2020 = 1 AND p21.declara_m714 = 1 AND p21.par25 > 0
    )
    SELECT
        CASE WHEN es_mad = 1 THEN 'MAD' WHEN tratada_3 = 1 THEN 'AND_GAL' ELSE 'CTRL_12' END AS reg,
        COUNT(*) AS n,
        ROUND(100.0 * (MEDIAN(bi22 / bi21) - 1.0), 2) AS med_g22_pct,
        ROUND(100.0 * (MEDIAN(bi23 / bi21) - 1.0), 2) AS med_g23_pct,
        ROUND(100.0 * (EXP(AVG(LN(bi22 / bi21))) - 1.0), 2) AS geom_g22_pct,
        ROUND(100.0 * (EXP(AVG(LN(bi23 / bi21))) - 1.0), 2) AS geom_g23_pct
    FROM b
    WHERE bi22 > 0 AND bi23 > 0
    GROUP BY 1 ORDER BY 1
    """).fetchall()
    print("=== Crecimiento mediano y geométrico de BI (2021->2022 y 2021->2023, cohorte fija >=3,7M) ===")
    g_ctrl_med = {}
    for r in meds:
        assert r[1] >= MIN_N_CELDA
        print(f"  {r[0]:<8} (N={r[1]:>4,}): mediano 21->22={r[2]:>+6.2f}%, 21->23={r[3]:>+6.2f}% | geom 21->22={r[4]:>+6.2f}%, 21->23={r[5]:>+6.2f}%")
        if r[0] == "CTRL_12":
            g_ctrl_med = {2022: 1.0 + r[2] / 100.0, 2023: 1.0 + r[3] / 100.0}

    # 2) Descomposición microsimulada con motor/ip.py sobre TODOS los declarantes >=3,7M de MAD+AND+GAL en 2021
    #    Usando (a) contrafactual DDD exacto (efecto causal sobre BI y sobre el límite) y
    #           (b) contrafactual no paramétrico con crecimiento mediano de Control y base recortada a p99 (<= 100 M€)
    rows = con.execute("""
    WITH m_all AS (
        SELECT IDENPER, anio,
               COALESCE(PAR25,0) AS bi, COALESCE(PAR29,0) AS p29,
               COALESCE(PAR30,0) AS p30, COALESCE(PAR32,0) AS p32, COALESCE(PAR33,0) AS p33,
               COALESCE(PAR34,0) AS p34, COALESCE(PAR35,0) AS p35, COALESCE(PAR36,0) AS p36,
               COALESCE(PAR4,0)+COALESCE(PAR12,0)+COALESCE(PAR13,0) AS ex_emp
        FROM read_parquet('C:/data/ief_microdatos/parquet/6_m714/6_m714_*.parquet', union_by_name=true)
        WHERE anio IN (2021, 2022, 2023)
          AND IDENPER IN (SELECT IDENPER FROM cohorte_base WHERE tratada_3 = 1 AND expuesto_2020 = 1)
    ),
    r_all AS (
        SELECT IDENPER, anio, COALESCE(M2, 0.0) AS m2, COALESCE(RB, 0.0) AS rb
        FROM read_parquet('C:/data/ief_microdatos/parquet/2_renta/2_renta_*.parquet', union_by_name=true)
        WHERE anio IN (2021, 2022, 2023)
          AND IDENPER IN (SELECT IDENPER FROM cohorte_base WHERE tratada_3 = 1 AND expuesto_2020 = 1)
    )
    SELECT
        c.IDENPER, c.ccaa_2021, c.peso_2021, c.anio_def,
        m21.bi, m21.p29, m21.p30, m21.p32, m21.p33, m21.p34, m21.p35, m21.p36, m21.ex_emp,
        m22.bi, m22.p29, m22.p30, m22.p32, m22.p33, m22.p34, m22.p35, m22.p36,
        m23.bi, m23.p29, m23.p30, m23.p32, m23.p33, m23.p34, m23.p35, m23.p36,
        COALESCE(r21.m2, 0.0) AS m2_21, COALESCE(r23.m2, 0.0) AS m2_23
    FROM cohorte_base c
    INNER JOIN m_all m21 ON c.IDENPER = m21.IDENPER AND m21.anio = 2021
    LEFT JOIN m_all m22 ON c.IDENPER = m22.IDENPER AND m22.anio = 2022
    LEFT JOIN m_all m23 ON c.IDENPER = m23.IDENPER AND m23.anio = 2023
    LEFT JOIN r_all r21 ON c.IDENPER = r21.IDENPER AND r21.anio = 2021
    LEFT JOIN r_all r23 ON c.IDENPER = r23.IDENPER AND r23.anio = 2023
    WHERE c.tratada_3 = 1 AND c.expuesto_2020 = 1 AND m21.bi > 0
    """).fetchall()

    reg_cache = {(cc, a): ip.regimen(cc, a) for cc in ip.CCAA_REGIMEN_COMUN for a in (2022, 2023)}

    def _irpf_tuple(p29, p30, p32, p33, p34, p35, p36, escala=1.0, forzar_prod=False):
        tiene = (p33 > 0.0) or (p30 > 0.0) or (p34 > 0.0)
        if not tiene:
            return None, None, 0.0
        bi_i = ((p33 / 0.6) if p33 > 0.0 else max(0.0, p30 - p32)) * escala
        cu_i = max(0.0, p34 - p35) * escala
        if forzar_prod:
            fnp = 0.0
        else:
            fnp = max(0.0, min(1.0, 1.0 - p36 / p29)) if (p29 > 0.0 and 0.0 < p36 <= p29 + 1.0) else 0.0
        return bi_i, cu_i, fnp

    def _liq_tot(bi_v, ir_b, ir_c, fnp_v, ccaa_v, anio_t):
        l = ip.liquidar(ip.Contribuyente(bi_v, ir_b, ir_c, fnp_v), ccaa_v, anio_t, regimen_override=reg_cache[(ccaa_v, anio_t)])
        if ccaa_v == "GAL" and anio_t == 2023:
            itsgf_p = max(0.0, l.itsgf_tras_limite - 0.5 * l.ip_tras_limite)
            bon = max(0.0, 0.5 * l.ip_tras_limite - itsgf_p)
            ip_p = max(0.0, l.ip_tras_limite - bon)
            return ip_p + max(0.0, l.itsgf_tras_limite - ip_p)
        return l.total

    out = []
    print("\n=== CONTABILIDAD LIMPIA DE FUGAS RECAUDATORIAS ITSGF (M€, ponderado) ===")
    # A) Enfoque DDD paramétrico sobre la base real de 2021 en MAD (N=3,072) y 3 CCAA (N=3,425):
    #    - Mecánico puro (con límite real de 2021): T_mec
    #    - Tras caída causal de BI por elusión in situ (DDD balanceado: MAD -9.5% en 2022, -12.3% en 2023;
    #      3CCAA -7.5% en 2022, -10.1% en 2023; mitad atribuible a empresa familiar PAR13 y mitad a donaciones/otros)
    #    - Tras caída adicional por compresión real de rentas del capital mobiliario en 2023 (DDD: -43% en M2 = exp(-0.567)-1,
    #      restado de BI_IRPF y 23% de cuota ahorro) y efecto reporte de casillas del límite en 2022-2023
    ddd_params = {
        ("MAD", 2022): (-0.095, -0.045, 0.0),       # d_ln_bi total, d_ln_bi sin emp_fam (resto=emp_fam), d_m2_frac
        ("MAD", 2023): (-0.123, -0.066, -0.433),    # exp(-0.567)-1 = -43.3% en M2 en 2023
        ("TRAT_3", 2022): (-0.075, -0.035, 0.0),
        ("TRAT_3", 2023): (-0.101, -0.052, -0.407), # exp(-0.522)-1 = -40.7% en M2 en 2023
    }

    for sub_lbl, filtro_cc in [("MAD", {"13"}), ("TRAT_3", {"13", "01", "12"})]:
        for anio_t in (2022, 2023):
            d_bi, d_otros, d_m2 = ddd_params[(sub_lbl, anio_t)]
            f_emp = np.exp(d_bi - d_otros)    # caída atribuible a reclasificación en empresa familiar
            f_bi_tot = np.exp(d_bi)           # caída total de BI (empresa familiar + donaciones/otros)

            t_mec = t_post_emp = t_post_bi = t_post_m2 = 0.0
            n_u = 0
            for r in rows:
                if r[1] not in filtro_cc or r[3] <= anio_t:
                    continue
                n_u += 1
                w = r[2]
                cc = IEF_A_CCAA[r[1]]
                bi21 = r[4]
                # Usamos IRPF 2021 (con frac_np=0 si PAR36 estaba vacío para aislar el límite real,
                # porque en 2021 muchos madrileños dejaban PAR36=0)
                ir_b, ir_c, fnp = _irpf_tuple(r[5], r[6], r[7], r[8], r[9], r[10], r[11], escala=1.0, forzar_prod=False)
                m2_21 = r[29]

                v_mec = _liq_tot(bi21, ir_b, ir_c, fnp, cc, anio_t)
                v_emp = _liq_tot(bi21 * f_emp, ir_b, ir_c, fnp, cc, anio_t)
                v_bi = _liq_tot(bi21 * f_bi_tot, ir_b, ir_c, fnp, cc, anio_t)
                # Compresión real de M2 (2_Renta) en 2023: reduce BI_IRPF en |d_m2|*M2 y cuota IRPF en ~0.23*|d_m2|*M2
                if ir_b is not None and d_m2 < 0 and m2_21 > 0:
                    delta_m2 = (-d_m2) * m2_21
                    ir_b2 = max(0.0, ir_b - delta_m2)
                    ir_c2 = max(0.0, ir_c - 0.23 * delta_m2)
                else:
                    ir_b2, ir_c2 = ir_b, ir_c
                v_m2 = _liq_tot(bi21 * f_bi_tot, ir_b2, ir_c2, fnp, cc, anio_t)

                t_mec += w * v_mec / 1e6
                t_post_emp += w * v_emp / 1e6
                t_post_bi += w * v_bi / 1e6
                t_post_m2 += w * v_m2 / 1e6

            assert n_u >= MIN_N_CELDA
            l_emp = t_post_emp - t_mec
            l_don = t_post_bi - t_post_emp
            l_m2 = t_post_m2 - t_post_bi
            l_tot = t_post_m2 - t_mec
            p_emp, p_don, p_m2, p_tot = [100.0 * x / t_mec for x in (l_emp, l_don, l_m2, l_tot)]
            print(
                f"  [DDD] {sub_lbl:<6} {anio_t} (N={n_u:>4,}): Mecánico={t_mec:>6.1f}M -> Neto={t_post_m2:>6.1f}M | "
                f"Fuga total={l_tot:>+6.1f}M ({p_tot:>+5.1f}%) = EmpFam:{l_emp:>+5.1f}M ({p_emp:>+5.1f}%) "
                f"+ Donac/Otros:{l_don:>+5.1f}M ({p_don:>+5.1f}%) + CompresRenta:{l_m2:>+5.1f}M ({p_m2:>+5.1f}%)"
            )
            for comp, m_val, pct_val in [
                ("mecanico", t_mec, 100.0), ("fuga_emp_fam", l_emp, p_emp),
                ("fuga_donac_otros", l_don, p_don), ("fuga_compresion_renta", l_m2, p_m2),
                ("fuga_total", l_tot, p_tot), ("recaudacion_neta", t_post_m2, 100.0 + p_tot),
            ]:
                out.append({"enfoque": "DDD_parametrico", "region": sub_lbl, "anio": anio_t,
                            "componente": comp, "millones_eur": round(m_val, 2), "pct_mecanico": round(pct_val, 2), "N": n_u})

        # B) Enfoque no paramétrico recortado a BI_2021 <= 100 M€ (p99) usando crecimiento mediano de Control
        for anio_t, off in [(2022, 13), (2023, 21)]:
            g_m = g_ctrl_med[anio_t]
            s0 = s1 = s2 = 0.0
            n_u = 0
            for r in rows:
                if r[1] not in filtro_cc or r[3] <= anio_t or r[4] > 100_000_000:
                    continue
                bi_t = r[off]
                if bi_t is None or bi_t <= 0 or bi_t > 100_000_000:
                    continue
                n_u += 1
                w = r[2]
                cc = IEF_A_CCAA[r[1]]
                ir_bm, ir_cm, fnpm = _irpf_tuple(r[5], r[6], r[7], r[8], r[9], r[10], r[11], escala=g_m)
                ir_br, ir_cr, fnpr = _irpf_tuple(r[off+1], r[off+2], r[off+3], r[off+4], r[off+5], r[off+6], r[off+7], escala=1.0)
                s0 += w * _liq_tot(r[4] * g_m, ir_bm, ir_cm, fnpm, cc, anio_t) / 1e6
                s1 += w * _liq_tot(bi_t, ir_bm, ir_cm, fnpm, cc, anio_t) / 1e6
                s2 += w * _liq_tot(bi_t, ir_br, ir_cr, fnpr, cc, anio_t) / 1e6
            assert n_u >= MIN_N_CELDA
            fb, fl, ft = s1 - s0, s2 - s1, s2 - s0
            pb, pl, pt = [100.0 * x / s0 for x in (fb, fl, ft)]
            print(
                f"  [p99] {sub_lbl:<6} {anio_t} (N={n_u:>4,}): Mecánico={s0:>6.1f}M -> Real={s2:>6.1f}M | "
                f"Total={ft:>+6.1f}M ({pt:>+5.1f}%) = Base:{fb:>+5.1f}M ({pb:>+5.1f}%) + Límite(rep+real):{fl:>+5.1f}M ({pl:>+5.1f}%)"
            )
            for comp, m_val, pct_val in [
                ("mecanico", s0, 100.0), ("fuga_base", fb, pb), ("fuga_limite_total", fl, pl),
                ("fuga_total", ft, pt), ("recaudacion_real", s2, 100.0 + pt),
            ]:
                out.append({"enfoque": "no_param_p99", "region": sub_lbl, "anio": anio_t,
                            "componente": comp, "millones_eur": round(m_val, 2), "pct_mecanico": round(pct_val, 2), "N": n_u})

    with OUT_CSV.open("w", newline="", encoding="utf-8") as fh:
        wcsv = csv.DictWriter(fh, fieldnames=list(out[0].keys()))
        wcsv.writeheader()
        wcsv.writerows(out)
    print(f"Guardado en {OUT_CSV}")


if __name__ == "__main__":
    main()
