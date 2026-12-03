"""Validación individual (persona a persona) de motor/ip.py frente a las declaraciones reales
del Modelo 714 en el Panel de Hogares IEF-AEAT-INE (2016-2023).

Fase 1.1.
Compara, para cada declarante de régimen común (15 CCAA, 2016-2023):
  - Base liquidable: simulada vs. PAR27
  - Cuota íntegra: simulada vs. PAR29
  - Cuota tras límite conjunto: simulada vs. PAR40 (desglosando IRPF individual vs. conjunta)
  - Bonificación autonómica: simulada vs. PAR50
  - Cuota a ingresar IP: simulada vs. PAR55 (ajustando/sin ajustar por deducciones extranjeras PAR43-44 y autonómicas PAR48-49)
  - Cuota simulada del ITSGF (2022-2023)

Control de secreto estadístico:
  - Nunca se exportan ni imprimen registros individuales.
  - datos/ief_validacion_ip_individual.csv es de uso interno (celdas con N >= 20 sin ponderar, subceldas sin
    filtrar) y está fuera de git. Lo publicable es datos/ief_validacion_ip_individual_publico.csv, con la regla del
    protocolo del IEF (menos de 20 suprimido, 20-49 con nota; ver herramientas/ief/divulgacion.py).

Uso:
  python herramientas/ief/validar_ip_individual.py
"""
from __future__ import annotations

import csv
import os
import sys
import time
from collections import defaultdict
from pathlib import Path

import duckdb
import numpy as np

RAIZ = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(RAIZ))

from motor import ip  # noqa: E402

PARQUET_DIR = Path(os.environ.get("IEF_MICRODATOS_DIR", r"C:\data\ief_microdatos")) / "parquet"
OUT_CSV = RAIZ / "datos" / "ief_validacion_ip_individual.csv"

MIN_N_CELDA = 20  # regla de publicación del protocolo del IEF (ver divulgacion.py)

IEF_A_CCAA = {
    "01": "AND", "02": "ARA", "03": "AST", "04": "BAL", "05": "CAN",
    "06": "CNT", "07": "CYL", "08": "CLM", "09": "CAT", "10": "VAL",
    "11": "EXT", "12": "GAL", "13": "MAD", "14": "MUR", "17": "RIO",
}


def _cargar_declaraciones(con: duckdb.DuckDBPyConnection):
    p_m714 = (PARQUET_DIR / "6_m714" / "6_m714_*.parquet").as_posix()
    p_iden = (PARQUET_DIR / "1_iden" / "1_iden_*.parquet").as_posix()
    q = f"""
    SELECT
        m.anio,
        LPAD(TRIM(CAST(i.CCAA AS VARCHAR)), 2, '0') AS ccaa_cod,
        COALESCE(i.FACTORCAL, 0.0) AS peso,
        COALESCE(m.PAR25, 0.0) AS par25,
        COALESCE(m.PAR26, 0.0) AS par26,
        COALESCE(m.PAR27, 0.0) AS par27,
        COALESCE(m.PAR28, 0.0) AS par28,
        COALESCE(m.PAR29, 0.0) AS par29,
        COALESCE(m.PAR30, 0.0) AS par30,
        COALESCE(m.PAR31, 0.0) AS par31,
        COALESCE(m.PAR32, 0.0) AS par32,
        COALESCE(m.PAR33, 0.0) AS par33,
        COALESCE(m.PAR34, 0.0) AS par34,
        COALESCE(m.PAR35, 0.0) AS par35,
        COALESCE(m.PAR36, 0.0) AS par36,
        COALESCE(m.PAR37, 0.0) AS par37,
        COALESCE(m.PAR38, 0.0) AS par38,
        COALESCE(m.PAR39, 0.0) AS par39,
        COALESCE(m.PAR40, 0.0) AS par40,
        COALESCE(m.PAR43, 0.0) AS par43,
        COALESCE(m.PAR44, 0.0) AS par44,
        COALESCE(m.PAR45, 0.0) AS par45,
        COALESCE(m.PAR48, 0.0) AS par48,
        COALESCE(m.PAR49, 0.0) AS par49,
        COALESCE(m.PAR50, 0.0) AS par50,
        COALESCE(m.PAR55, 0.0) AS par55
    FROM read_parquet('{p_m714}', union_by_name=true) m
    INNER JOIN read_parquet('{p_iden}', union_by_name=true) i
        ON m.IDENPER = i.IDENPER AND m.anio = i.anio
    WHERE LPAD(TRIM(CAST(i.CCAA AS VARCHAR)), 2, '0') IN (
        '01','02','03','04','05','06','07','08','09','10','11','12','13','14','17'
    )
    """
    return con.execute(q).fetchall()


def _acumulador_vacio():
    return {
        "n": 0,
        "n_pos_bl": 0,
        "n_indiv_lim": 0,
        "n_conj_irpf": 0,
        "n_sin_lim_declarado": 0,
        "peso_sum": 0.0,
        # Exactitud (tolerancia max(5 €, 0.5 %))
        "ok_bl": 0,
        "ok_ci": 0,
        "ok_tl_todos": 0,
        "ok_tl_indiv": 0,
        "ok_bonif": 0,
        "ok_pagar_bruto": 0,
        "ok_pagar_neto_ded": 0,  # ajustando por deducción extranjera PAR43-44 y autonómica PAR48-49
        # Sumas ponderadas (EUR)
        "w_bi_obs": 0.0,
        "w_bl_obs": 0.0, "w_bl_sim": 0.0,
        "w_ci_obs": 0.0, "w_ci_sim": 0.0,
        "w_tl_obs": 0.0, "w_tl_sim": 0.0,
        "w_bonif_obs": 0.0, "w_bonif_sim": 0.0,
        "w_pagar_obs": 0.0, "w_pagar_sim": 0.0, "w_pagar_sim_neto": 0.0,
        "w_itsgf_sim": 0.0,
        # Errores absolutos (no ponderados, para mediana y MAE)
        "err_ci": [],
        "err_tl_indiv": [],
        "err_pagar": [],
    }


def _cerca(sim: float, obs: float, abs_tol: float = 5.0, rel_tol: float = 0.005) -> bool:
    return abs(sim - obs) <= max(abs_tol, rel_tol * max(abs(obs), abs(sim)))


def main():
    t0 = time.time()
    con = duckdb.connect()
    rows = _cargar_declaraciones(con)
    print(f"Cargadas {len(rows):,} declaraciones M714 de régimen común (2016-2023) en {time.time() - t0:.1f} s")

    por_anio = defaultdict(_acumulador_vacio)
    por_ccaa_anio = defaultdict(_acumulador_vacio)
    por_ccaa_2023 = defaultdict(_acumulador_vacio)
    por_ccaa_total = defaultdict(_acumulador_vacio)
    global_acc = _acumulador_vacio()

    # Pre-cachear regímenes por (ccaa, anio)
    regimenes = {}
    for cc in ip.CCAA_REGIMEN_COMUN:
        for a in range(2016, 2024):
            regimenes[(cc, a)] = ip.regimen(cc, a)

    # Diagnósticos finos (solo agregados):
    #   (a) Galicia 2023 con interpretación literal de DT 3ª (minoración = ITSGF a pagar tras bonif 50%)
    #   (b) Efecto de excluir bienes no productivos de suma_cuotas en el límite conjunto (Art. 31.Uno LIP)
    diag = {
        "gal23_n": 0, "gal23_obs_M": 0.0, "gal23_motor_M": 0.0, "gal23_literal_M": 0.0, "gal23_ok_lit": 0,
        "lim_np_n": 0, "lim_np_ok_motor": 0, "lim_np_ok_art31": 0,
    }

    for row in rows:
        (anio, ccaa_cod, peso, par25, par26, par27, par28, par29,
         par30, par31, par32, par33, par34, par35, par36, par37, par38, par39, par40,
         par43, par44, par45, par48, par49, par50, par55) = row
        ccaa = IEF_A_CCAA[ccaa_cod]
        reg = regimenes[(ccaa, anio)]

        # Detectar si cumplimenta el límite conjunto y si es IRPF individual o conjunto
        tiene_lim_casillas = (par33 > 0.0) or (par30 > 0.0) or (par34 > 0.0) or (par38 > 0.0)
        es_conjunta = (par36 > par29 + 1.0) and (par29 > 0.0)

        if tiene_lim_casillas:
            # Base IRPF computable para el límite: PAR33 = 0.6 * BI_comp (exacto en M714)
            bi_irpf = (par33 / 0.6) if par33 > 0.0 else max(0.0, par30 - par32)
            cuota_irpf = max(0.0, par34 - par35)
            if par29 > 0.0 and 0.0 < par36 <= par29 + 1.0:
                frac_np = max(0.0, min(1.0, 1.0 - par36 / par29))
            elif par29 > 0.0 and par36 == 0.0 and par38 == 0.0:
                # Muchos declarantes sin exceso no rellenan PAR36 (dejan 0): no son bienes no productivos
                frac_np = 0.0
            else:
                frac_np = 0.0
        else:
            bi_irpf = None
            cuota_irpf = None
            frac_np = 0.0

        c = ip.Contribuyente(
            base_imponible_ip=par25,
            bi_irpf=bi_irpf,
            cuota_irpf=cuota_irpf,
            frac_no_productiva=frac_np,
        )
        liq = ip.liquidar(c, ccaa, anio, regimen_override=reg)

        # (a) Diagnóstico Galicia 2023: minoración por ITSGF *a pagar* tras la bonificación del 50 %
        if ccaa == "GAL" and anio == 2023:
            diag["gal23_n"] += 1
            diag["gal23_obs_M"] += peso * par55 / 1e6
            diag["gal23_motor_M"] += peso * liq.ip_a_ingresar / 1e6
            itsgf_pagar_tras_50 = max(0.0, liq.itsgf_tras_limite - 0.5 * liq.ip_tras_limite)
            bon_lit = max(0.0, 0.5 * liq.ip_tras_limite - itsgf_pagar_tras_50)
            pag_lit = max(0.0, liq.ip_tras_limite - bon_lit - par43 - par44 - par48 - par49)
            diag["gal23_literal_M"] += peso * pag_lit / 1e6
            if _cerca(pag_lit, par55):
                diag["gal23_ok_lit"] += 1

        # (b) Diagnóstico Art. 31.Uno LIP: en el límite conjunto, suma_cuotas solo incluye la parte productiva (PAR36)
        if tiene_lim_casillas and not es_conjunta and frac_np > 0.001 and par29 > 0:
            diag["lim_np_n"] += 1
            if _cerca(liq.ip_tras_limite, par40):
                diag["lim_np_ok_motor"] += 1
            ci_prod = liq.ip_cuota_integra * (1.0 - frac_np)
            red_art31 = ip._reduccion_limite(ci_prod, liq.ip_cuota_integra, ci_prod + cuota_irpf, bi_irpf, 0.60, 0.80)
            if _cerca(liq.ip_cuota_integra - red_art31, par40):
                diag["lim_np_ok_art31"] += 1

        # Deducciones exógenas fuera de motor/ip.py (doble imposición internacional PAR43, Ceuta/Melilla PAR44, autonómicas menores PAR48-49)
        ded_extra = par43 + par44 + par48 + par49
        pagar_sim_neto = max(0.0, liq.ip_a_ingresar - ded_extra) if liq.bonificacion_tipo == "ninguna" else max(0.0, liq.ip_tras_limite - ded_extra - liq.ip_bonificacion)
        # Si la bonificación es porcentual, en M714 se aplica sobre PAR45 = PAR40 - PAR43 - PAR44
        if ded_extra > 0 and liq.ip_tras_limite > 0:
            ratio_bon = liq.ip_bonificacion / liq.ip_tras_limite
            base_post_45 = max(0.0, liq.ip_tras_limite - par43 - par44)
            pagar_sim_neto = max(0.0, base_post_45 * (1.0 - ratio_bon) - par48 - par49)
            if liq.bonificacion_tipo in ("diferencia_itsgf", "porcentaje_menos_itsgf"):
                pagar_sim_neto = max(0.0, liq.ip_a_ingresar - par43 - par44 - par48 - par49)

        ok_bl = _cerca(liq.base_liquidable, par27)
        ok_ci = _cerca(liq.ip_cuota_integra, par29)
        ok_tl = _cerca(liq.ip_tras_limite, par40)
        ok_bon = _cerca(liq.ip_bonificacion, par50)
        ok_pag = _cerca(liq.ip_a_ingresar, par55)
        ok_pag_net = _cerca(pagar_sim_neto, par55)

        grupos = [global_acc, por_anio[anio], por_ccaa_anio[(ccaa, anio)], por_ccaa_total[ccaa]]
        if anio == 2023:
            grupos.append(por_ccaa_2023[ccaa])

        for acc in grupos:
            acc["n"] += 1
            acc["peso_sum"] += peso
            if par27 > 0:
                acc["n_pos_bl"] += 1
            if not tiene_lim_casillas:
                acc["n_sin_lim_declarado"] += 1
            elif es_conjunta:
                acc["n_conj_irpf"] += 1
            else:
                acc["n_indiv_lim"] += 1
                if ok_tl:
                    acc["ok_tl_indiv"] += 1
                acc["err_tl_indiv"].append(abs(liq.ip_tras_limite - par40))

            if ok_bl:
                acc["ok_bl"] += 1
            if ok_ci:
                acc["ok_ci"] += 1
            if ok_tl:
                acc["ok_tl_todos"] += 1
            if ok_bon:
                acc["ok_bonif"] += 1
            if ok_pag:
                acc["ok_pagar_bruto"] += 1
            if ok_pag_net:
                acc["ok_pagar_neto_ded"] += 1

            acc["w_bi_obs"] += peso * par25
            acc["w_bl_obs"] += peso * par27
            acc["w_bl_sim"] += peso * liq.base_liquidable
            acc["w_ci_obs"] += peso * par29
            acc["w_ci_sim"] += peso * liq.ip_cuota_integra
            acc["w_tl_obs"] += peso * par40
            acc["w_tl_sim"] += peso * liq.ip_tras_limite
            acc["w_bonif_obs"] += peso * par50
            acc["w_bonif_sim"] += peso * liq.ip_bonificacion
            acc["w_pagar_obs"] += peso * par55
            acc["w_pagar_sim"] += peso * liq.ip_a_ingresar
            acc["w_pagar_sim_neto"] += peso * pagar_sim_neto
            acc["w_itsgf_sim"] += peso * liq.itsgf_a_ingresar
            acc["err_ci"].append(abs(liq.ip_cuota_integra - par29))
            acc["err_pagar"].append(abs(pagar_sim_neto - par55))

    def _resumen_fila(nivel: str, clave: str, acc: dict) -> dict | None:
        n = acc["n"]
        if n < MIN_N_CELDA:
            return None
        n_ind = acc["n_indiv_lim"]
        pct = lambda x, d: round(100.0 * x / d, 2) if d > 0 else 0.0
        rel = lambda s, o: round(100.0 * (s - o) / o, 2) if abs(o) > 1e-6 else 0.0
        return {
            "nivel": nivel,
            "clave": clave,
            "n_muestra": n,
            "declarantes_pond": round(acc["peso_sum"], 0),
            "pct_ok_bl": pct(acc["ok_bl"], n),
            "pct_ok_ci": pct(acc["ok_ci"], n),
            "pct_ok_tl_todos": pct(acc["ok_tl_todos"], n),
            "pct_ok_tl_indiv": pct(acc["ok_tl_indiv"], n_ind),
            "pct_ok_bonif": pct(acc["ok_bonif"], n),
            "pct_ok_pagar": pct(acc["ok_pagar_bruto"], n),
            "pct_ok_pagar_adj": pct(acc["ok_pagar_neto_ded"], n),
            "n_conj_irpf": acc["n_conj_irpf"],
            "n_sin_lim_cas": acc["n_sin_lim_declarado"],
            "ci_obs_M": round(acc["w_ci_obs"] / 1e6, 1),
            "ci_sim_M": round(acc["w_ci_sim"] / 1e6, 1),
            "err_ci_pct": rel(acc["w_ci_sim"], acc["w_ci_obs"]),
            "tl_obs_M": round(acc["w_tl_obs"] / 1e6, 1),
            "tl_sim_M": round(acc["w_tl_sim"] / 1e6, 1),
            "err_tl_pct": rel(acc["w_tl_sim"], acc["w_tl_obs"]),
            "pagar_obs_M": round(acc["w_pagar_obs"] / 1e6, 1),
            "pagar_sim_M": round(acc["w_pagar_sim"] / 1e6, 1),
            "pagar_sim_adj_M": round(acc["w_pagar_sim_neto"] / 1e6, 1),
            "err_pagar_pct": rel(acc["w_pagar_sim"], acc["w_pagar_obs"]),
            "err_pagar_adj_pct": rel(acc["w_pagar_sim_neto"], acc["w_pagar_obs"]),
            "itsgf_sim_M": round(acc["w_itsgf_sim"] / 1e6, 1),
            "med_abs_err_ci_eur": round(float(np.median(acc["err_ci"])), 2),
            "med_abs_err_pagar_eur": round(float(np.median(acc["err_pagar"])), 2),
        }

    filas_csv = []
    filas_csv.append(_resumen_fila("global", "2016-2023", global_acc))
    for a in range(2016, 2024):
        r = _resumen_fila("anio", str(a), por_anio[a])
        if r:
            filas_csv.append(r)
    for cc in sorted(ip.CCAA_REGIMEN_COMUN):
        r = _resumen_fila("ccaa_2023", cc, por_ccaa_2023[cc])
        if r:
            filas_csv.append(r)
    for cc in sorted(ip.CCAA_REGIMEN_COMUN):
        r = _resumen_fila("ccaa_2016_2023", cc, por_ccaa_total[cc])
        if r:
            filas_csv.append(r)
    for a in (2022, 2023):
        for cc in ("MAD", "AND", "GAL", "CAT", "VAL", "BAL"):
            r = _resumen_fila(f"ccaa_{a}", cc, por_ccaa_anio[(cc, a)])
            if r:
                filas_csv.append(r)

    filas_csv = [f for f in filas_csv if f is not None]
    OUT_CSV.parent.mkdir(parents=True, exist_ok=True)
    with OUT_CSV.open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=list(filas_csv[0].keys()))
        w.writeheader()
        w.writerows(filas_csv)

    print(f"\n=== VALIDACIÓN INDIVIDUAL motor/ip.py vs. M714 ({time.time() - t0:.1f} s) ===")
    print(f"Guardado en {OUT_CSV} ({len(filas_csv)} filas agregadas, todas N >= {MIN_N_CELDA}; uso interno)")
    from herramientas.ief.divulgacion import VALIDACION_PUBLICO, escribir_validacion_publica  # noqa: E402
    escribir_validacion_publica(OUT_CSV, VALIDACION_PUBLICO)
    print(f"Copia publicable (regla del IEF) en {VALIDACION_PUBLICO}\n")

    print("--- Por año (15 CCAA régimen común) ---")
    hdr = f"{'Año':<10} {'N':>7} {'OK_BL':>6} {'OK_CI':>6} {'OK_TL':>6} {'OK_TLi':>7} {'OK_Bon':>7} {'OK_Pag':>7} {'OK_Adj':>7} | {'CI obs':>7} {'CI sim':>7} {'Err%':>6} | {'Pag obs':>7} {'Pag sim':>7} {'Err%':>6} {'ITSGF':>6}"
    print(hdr)
    print("-" * len(hdr))
    for r in filas_csv:
        if r["nivel"] in ("global", "anio"):
            print(
                f"{r['clave']:<10} {r['n_muestra']:>7,} {r['pct_ok_bl']:>6.1f} {r['pct_ok_ci']:>6.1f} "
                f"{r['pct_ok_tl_todos']:>6.1f} {r['pct_ok_tl_indiv']:>7.1f} {r['pct_ok_bonif']:>7.1f} "
                f"{r['pct_ok_pagar']:>7.1f} {r['pct_ok_pagar_adj']:>7.1f} | "
                f"{r['ci_obs_M']:>7.1f} {r['ci_sim_M']:>7.1f} {r['err_ci_pct']:>+6.2f} | "
                f"{r['pagar_obs_M']:>7.1f} {r['pagar_sim_M']:>7.1f} {r['err_pagar_pct']:>+6.2f} {r['itsgf_sim_M']:>6.1f}"
            )

    print("\n--- Por CCAA en 2023 ---")
    print(hdr.replace("Año       ", "CCAA      "))
    print("-" * len(hdr))
    for r in filas_csv:
        if r["nivel"] == "ccaa_2023":
            print(
                f"{r['clave']:<10} {r['n_muestra']:>7,} {r['pct_ok_bl']:>6.1f} {r['pct_ok_ci']:>6.1f} "
                f"{r['pct_ok_tl_todos']:>6.1f} {r['pct_ok_tl_indiv']:>7.1f} {r['pct_ok_bonif']:>7.1f} "
                f"{r['pct_ok_pagar']:>7.1f} {r['pct_ok_pagar_adj']:>7.1f} | "
                f"{r['ci_obs_M']:>7.1f} {r['ci_sim_M']:>7.1f} {r['err_ci_pct']:>+6.2f} | "
                f"{r['pagar_obs_M']:>7.1f} {r['pagar_sim_M']:>7.1f} {r['err_pagar_pct']:>+6.2f} {r['itsgf_sim_M']:>6.1f}"
            )

    print("\n--- Foco ITSGF 2022 vs 2023 (MAD, AND, GAL, CAT, VAL, BAL) ---")
    for r in filas_csv:
        if r["nivel"] in ("ccaa_2022", "ccaa_2023"):
            print(
                f"{r['nivel'] + ' ' + r['clave']:<14} N={r['n_muestra']:>5,} | "
                f"OK_CI={r['pct_ok_ci']:>5.1f}% OK_TLi={r['pct_ok_tl_indiv']:>5.1f}% OK_Pag={r['pct_ok_pagar_adj']:>5.1f}% | "
                f"Pag obs={r['pagar_obs_M']:>6.1f}M sim={r['pagar_sim_M']:>6.1f}M ({r['err_pagar_pct']:>+6.2f}%) | ITSGF_sim={r['itsgf_sim_M']:>5.1f}M"
            )


    print("\n--- Hallazgos normativos detectados en la validación individual ---")
    if diag["gal23_n"] >= MIN_N_CELDA:
        err_m = 100.0 * (diag["gal23_motor_M"] - diag["gal23_obs_M"]) / diag["gal23_obs_M"]
        err_l = 100.0 * (diag["gal23_literal_M"] - diag["gal23_obs_M"]) / diag["gal23_obs_M"]
        ok_l = 100.0 * diag["gal23_ok_lit"] / diag["gal23_n"]
        print(
            f"  GAL 2023 (N={diag['gal23_n']:,}): obs={diag['gal23_obs_M']:.1f} M€ | "
            f"motor actual={diag['gal23_motor_M']:.1f} M€ ({err_m:+.2f} %) | "
            f"literal DT 3ª (minoración por ITSGF a pagar)={diag['gal23_literal_M']:.1f} M€ ({err_l:+.2f} %, OK_Pag={ok_l:.1f} %)"
        )
    if diag["lim_np_n"] >= MIN_N_CELDA:
        print(
            f"  Bienes no productivos en límite conjunto (N={diag['lim_np_n']:,}): "
            f"OK motor actual (CI total en suma)={100.0 * diag['lim_np_ok_motor'] / diag['lim_np_n']:.1f} % | "
            f"OK literal Art. 31.Uno (solo CI productiva en suma)={100.0 * diag['lim_np_ok_art31'] / diag['lim_np_n']:.1f} %"
        )


if __name__ == "__main__":
    main()
