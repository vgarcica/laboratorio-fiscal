"""Genera los 6 cuadros principales del Artículo A (en español e inglés) directamente
desde los CSV agregados con control de divulgación en datos/.

Salidas:
  - docs/movilidad_elusion/cuadros_articulo_a_es.md
  - docs/movilidad_elusion/cuadros_articulo_a_en.md

Uso:
  python herramientas/ief/cuadros_articulo_a.py
"""
from __future__ import annotations

import csv
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent.parent
DATOS = RAIZ / "datos"
OUT_DIR = RAIZ / "docs" / "movilidad_elusion"


def _csv(nombre: str) -> list[dict]:
    with (DATOS / nombre).open(encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def _stars(p_str) -> str:
    if p_str in ("", None):
        return ""
    p = float(p_str)
    if p < 0.01:
        return "***"
    if p < 0.05:
        return "**"
    if p < 0.10:
        return "*"
    return ""


def _fmt_coef(row: dict | None, scale: float = 1.0, dec: int = 3) -> str:
    if row is None:
        return "—"
    c = float(row.get("coef", row.get("valor"))) * scale
    se = float(row["se"]) * scale
    st = _stars(row.get("p"))
    return f"{c:+.{dec}f}{st} ({se:.{dec}f})"


def _find(rows: list[dict], **cond) -> dict | None:
    for r in rows:
        if all(str(r.get(k, "")) == str(v) for k, v in cond.items()):
            return r
    return None


def generar(idioma: str) -> str:
    es = idioma == "es"
    r_val = _csv("ief_validacion_ip_individual_publico.csv")  # versión con la regla del IEF (divulgacion.py)
    r_mec = _csv("articulo_a_mecanismos.csv")
    r_c18 = _csv("articulo_a_tier1_cohorte1819.csv")
    r_ri = _csv("articulo_a_tier1_ri_clusters.csv")
    r_dos = _csv("articulo_a_tier1_dosis_placebo.csv")
    r_car = _csv("articulo_a_tier1_cartera_m714.csv")
    r_mov = _csv("articulo_a_movilidad_pooled.csv")
    r_ela = _csv("articulo_a_elasticidad_fugas.csv")
    r_fug = _csv("articulo_a_fugas_limpias.csv")

    L = []
    L.append("# Cuadros del Artículo A (generados automáticamente desde `datos/`)" if es
             else "# Tables for Article A (auto-generated from `datos/`)")
    L.append("")
    L.append("*Todas las celdas cumplen control de secreto estadístico (`N >= 64` sin ponderar). "
             "Errores estándar agrupados por individuo entre paréntesis salvo indicación contraria; "
             "`* p < 0.10`, `** p < 0.05`, `*** p < 0.01`.*" if es else
             "*All cells satisfy statistical disclosure control (`unweighted N >= 64`). "
             "Individual-clustered standard errors in parentheses unless noted otherwise; "
             "`* p < 0.10`, `** p < 0.05`, `*** p < 0.01`.*")
    L.append("")

    # ------------------------------------------------------------------ CUADRO 1: Validación Fase 1.1
    L.append("## Cuadro 1. Validación persona a persona de `motor/ip.py` frente al Modelo 714 (2016–2023)" if es
             else "## Table 1. Individual-level validation of `motor/ip.py` against Form 714 returns (2016–2023)")
    L.append("")
    L.append("| Ejercicio | N muestra | Exactitud BL (%) | Exactitud CI (%) | Exactitud cuota (%) | CI obs. (M€) | CI sim. (M€) | Error CI (%) | Cuota obs. (M€) | Cuota sim. (M€) | Error cuota (%) | ITSGF sim. (M€) |" if es
             else "| Tax year | Sample N | BL match (%) | Gross tax match (%) | Tax due match (%) | Obs. gross (€M) | Sim. gross (€M) | Gross err. (%) | Obs. due (€M) | Sim. due (€M) | Due err. (%) | Sim. ITSGF (€M) |")
    L.append("|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|")
    for r in r_val:
        if r["nivel"] in ("anio", "global"):
            clave = f"**{r['clave']}**" if r["nivel"] == "global" else r["clave"]
            L.append(
                f"| {clave} | {int(r['n_muestra']):,} | {float(r['pct_ok_bl']):.1f} | {float(r['pct_ok_ci']):.1f} | "
                f"{float(r['pct_ok_pagar']):.1f} | {float(r['ci_obs_M']):.1f} | {float(r['ci_sim_M']):.1f} | "
                f"{float(r['err_ci_pct']):+.2f} | {float(r['pagar_obs_M']):.1f} | {float(r['pagar_sim_M']):.1f} | "
                f"{float(r['err_pagar_pct']):+.2f} | {float(r['itsgf_sim_M']):.1f} |"
            )
    L.append("")

    # ------------------------------------------------------------------ CUADRO 2: Efecto principal + RI 364 + 30 clústeres
    L.append("## Cuadro 2. Efecto causal DDD del ITSGF sobre patrimonio gravable, patrimonio total declarado y riqueza de terceros" if es
             else "## Table 2. Main DDD causal effects of the ITSGF on taxable wealth, total declared wealth, and third-party financial wealth")
    L.append("")
    L.append("| Variable y especificación | G indiv. | `pre_p` | Efecto 2022 (EE indiv.) | Efecto 2023 (EE indiv.) | EE 30 cl. (2023) | Fisher RI 364 `p1s` (2023) | Rango MAD/12 |" if es
             else "| Outcome & specification | Indiv. G | `pre_p` | 2022 effect (indiv. SE) | 2023 effect (indiv. SE) | 30-cl. SE (2023) | Fisher RI 364 `p1s` (2023) | MAD rank/12 |")
    L.append("|---|---:|---:|---|---|---|---|---|")
    filas_c2 = [
        ("log(BI M714) — Panel balanceado MAD (2018–23)" if es else "log(Taxable BI) — Balanced panel, Madrid (2018–23)", "mec", {"bloque": "B1_Balanceado", "especificacion": "log_bi_m714 (MAD)"}, None),
        ("log(BI M714) — Cohorte BI 2018–19 (MAD)" if es else "log(Taxable BI) — 2018–19 cohort, Madrid", "c18", {"especificacion": "MAD_UNW", "variable": "log_bi_m714"}, None),
        ("log(BI M714) — Cohorte BI 2018–19 (3 CCAA)" if es else "log(Taxable BI) — 2018–19 cohort, 3 treated regions", "c18", {"especificacion": "3CCAA_UNW", "variable": "log_bi_m714"}, "log_bi_m714"),
        ("log(BI + exentos emp.) — Cohorte 2018–19 (3 CCAA)" if es else "log(BI + exempt business) — 2018–19 cohort, 3 regions", "c18", {"especificacion": "3CCAA_UNW", "variable": "log_bi_mas_exentos"}, "log_bi_mas_exentos"),
        ("log(5_Patrimonio fin.) — Cohorte 2018–19 (MAD)" if es else "log(Third-party fin. wealth) — 2018–19 cohort, Madrid", "c18", {"especificacion": "MAD_UNW", "variable": "log_pat5_fin"}, None),
        ("log(5_Patrimonio fin.) — Cohorte 2018–19 (3 CCAA)" if es else "log(Third-party fin. wealth) — 2018–19 cohort, 3 regions", "c18", {"especificacion": "3CCAA_UNW", "variable": "log_pat5_fin"}, "log_pat5_fin"),
    ]
    for etiq, src, filt, ri_var in filas_c2:
        tab = r_mec if src == "mec" else r_c18
        r22 = _find(tab, anio_evento=2022, **filt)
        r23 = _find(tab, anio_evento=2023, **filt)
        ri23 = _find(r_ri, variable=ri_var, anio=2023) if ri_var else None
        se30 = f"{float(ri23['se_ccaa_tier']):.3f}{_stars(ri23['p_ccaa_tier'])}" if ri23 else "—"
        p_ri = f"{float(ri23['p_ri_w_1s']):.4f} (2s: {float(ri23['p_ri_w_2s']):.4f})" if ri23 else "—"
        rk = f"#{ri23['mad_rank']}/{ri23['n_ccaa_13']}" if ri23 else "—"
        L.append(
            f"| {etiq} | {int(r23['G_indiv']):,} | {float(r23['pre_p']):.3f} | "
            f"{_fmt_coef(r22)} | {_fmt_coef(r23)} | {se30} | {p_ri} | {rk} |"
        )
    L.append("")

    # ------------------------------------------------------------------ CUADRO 3: Falsificación bajo umbral y dosis-respuesta
    L.append("## Cuadro 3. Falsificación bajo umbral (< 3,7 M€) y dosis-respuesta por tramos del ITSGF (Madrid, cohorte 2018–2019)" if es
             else "## Table 3. Below-threshold falsification (< €3.7M) and dose-response across ITSGF brackets (Madrid, 2018–2019 cohort)")
    L.append("")
    L.append("| Tramo de BI 2018–19 | Tipo marginal ITSGF | G indiv. | `log(BI)` 2022 | `log(BI)` 2023 (`pre_p`) | Peso emp. fam. 2023 (pp) | `log(M2)` 2023 | Donac. G I–II 2022 (pp) |" if es
             else "| 2018–19 wealth bracket | ITSGF marginal rate | Indiv. G | `log(BI)` 2022 | `log(BI)` 2023 (`pre_p`) | Exempt bus. share 2023 (pp) | `log(M2)` 2023 | Gifts G I–II 2022 (pp) |")
    L.append("|---|---|---:|---|---|---|---|---|")
    tramos = [
        ("0_Placebo_22_30_vs_12_20", "Placebo 2,2–3,0 vs 1,2–2,0 M€" if es else "Placebo €2.2–3.0M vs €1.2–2.0M", "0.0 %"),
        ("1_Tramo_37_60_17pct", "3,7–6,05 M€" if es else "€3.7–6.05M", "1.7 %"),
        ("2_Tramo_60_114_21pct", "6,05–11,40 M€" if es else "€6.05–11.40M", "2.1 %"),
        ("3_Tramo_ge114_35pct", ">= 11,40 M€" if es else ">= €11.40M", "3.5 %"),
    ]
    for tid, lbl, tasa in tramos:
        b22 = _find(r_dos, variable="log_bi_m714", tramo=tid, anio_evento=2022)
        b23 = _find(r_dos, variable="log_bi_m714", tramo=tid, anio_evento=2023)
        e23 = _find(r_dos, variable="share_emp_fam_pp", tramo=tid, anio_evento=2023)
        m23 = _find(r_dos, variable="log_m2_capmob", tramo=tid, anio_evento=2023)
        d22 = _find(r_dos, variable="dona_G12_hijos", tramo=tid, anio_evento=2022)
        L.append(
            f"| {lbl} | {tasa} | {int(b23['G_indiv']):,} | {_fmt_coef(b22)} | "
            f"{_fmt_coef(b23)} (`{float(b23['pre_p']):.2f}`) | {_fmt_coef(e23, dec=2)} | "
            f"{_fmt_coef(m23)} | {_fmt_coef(d22, dec=2)} |"
        )
    L.append("")

    # ------------------------------------------------------------------ CUADRO 4: Mecanismos, frontera PAR11->PAR13 y placebos internos
    L.append("## Cuadro 4. Mecanismos de elusión *in situ*, reclasificación fronteriza `PAR11 → PAR13` y placebos internos" if es
             else "## Table 4. In-situ avoidance mechanisms, `PAR11 → PAR13` border reclassification, and internal placebos")
    L.append("")
    L.append("| Canal y contraste | G indiv. | `pre_p` | 2022 (EE) | 2023 (EE) | RI 364 `p1s` |" if es
             else "| Channel & test | Indiv. G | `pre_p` | 2022 (SE) | 2023 (SE) | RI 364 `p1s` |")
    L.append("|---|---:|---:|---|---|---|")
    filas_c4 = [
        ("A. Empresa familiar: adopción `PAR13 > 0` (sin `PAR13` en 2018–19, MAD)" if es else "A. Family business: adopts `PAR13 > 0` (zero in 2018–19, Madrid, pp)", r_c18, {"especificacion": "MAD_UNW", "variable": "tiene_par13_pct_ext"}, "tiene_par13_pct_ext", 2023),
        ("A. Frontera `PAR11 -> PAR13` (tenedores `PAR11>0, PAR13=0` en 2019): peso `PAR11` gravable (pp)" if es else "A. Border `PAR11 -> PAR13` (`PAR11>0, PAR13=0` in 2019): taxable `PAR11` share (pp)", r_car, {"submuestra": "P11pos_P13cero_2019", "partida": "PAR11_nocot_GRAV_sh"}, None, 2023),
        ("A. Frontera `PAR11 -> PAR13`: peso `PAR13` exento (pp)" if es else "A. Border `PAR11 -> PAR13`: exempt `PAR13` share (pp)", r_car, {"submuestra": "P11pos_P13cero_2019", "partida": "PAR13_nocot_EXEN_sh"}, None, 2023),
        ("A. Frontera `PAR11 -> PAR13`: suma `PAR11 + PAR13` (pp, conservación)" if es else "A. Border `PAR11 -> PAR13`: sum `PAR11 + PAR13` (pp, conservation test)", r_car, {"submuestra": "P11pos_P13cero_2019", "partida": "PAR11_mas_PAR13_sh"}, None, 2023),
        ("A. Deudas deducibles en M714 `log(1 + PAR24)` (MAD)" if es else "A. Deductible debts on Form 714 `log(1 + PAR24)` (Madrid)", r_car, {"submuestra": "MAD_coh1819", "partida": "PAR24_deudas_log"}, None, 2023),
        ("B. Renta `2_Renta`: `log(M2 capital mob.)` (3 CCAA, cohorte 2018–19)" if es else "B. Income (`2_Renta`): `log(M2 movable capital)` (3 regions, 2018–19 cohort)", r_c18, {"especificacion": "3CCAA_UNW", "variable": "log_m2_capmob"}, "log_m2_capmob", 2023),
        ("B. Renta `2_Renta`: `log(M2)` en renta baja `RB/BI < 5 %` (MAD)" if es else "B. Income (`2_Renta`): `log(M2)` for low income/wealth `RB/BI < 5%` (Madrid)", r_mec, {"bloque": "B4_Limite", "especificacion": "log_m2_capmob (RB/BI < 5%)"}, None, 2023),
        ("B. Dividendos `2_Renta`: contribuyentes en límite 2021 (`lim_activo=1`)" if es else "B. Dividends (`2_Renta`): joint-cap bound in 2021 (`lim_activo=1`)", r_mec, {"bloque": "B4_Limite", "especificacion": "log_m22_div (lim_activo_2021=1)"}, None, 2023),
        ("B. Dividendos `2_Renta`: contribuyentes fuera del límite 2021 (`lim_activo=0`, placebo)" if es else "B. Dividends (`2_Renta`): unbound in 2021 (`lim_activo=0`, placebo)", r_mec, {"bloque": "B4_Limite", "especificacion": "log_m22_div (lim_activo_2021=0)"}, None, 2023),
        ("B. Ganancias patrimoniales `log(M5)` (excluidas del límite >1 año, placebo)" if es else "B. Capital gains `log(M5)` (excluded >1yr from joint cap, placebo)", r_c18, {"especificacion": "MAD_UNW", "variable": "log_m5_ganancias"}, None, 2023),
        ("C. Donaciones a hijos/cónyuge (Grupos I–II, bonif. 99 % MAD, pp)" if es else "C. Gifts to children/spouse (Groups I–II, 99% rebate, Madrid, pp)", r_mec, {"bloque": "B3_Donaciones", "especificacion": "dona_G12_hijos (MAD, bonif 99%)"}, "dona_G12_hijos", 2022),
        ("C. Donaciones a colaterales (Grupos III–IV, sin bonif. 99 %, placebo, pp)" if es else "C. Gifts to collateral kin (Groups III–IV, no rebate, placebo, pp)", r_mec, {"bloque": "B3_Donaciones", "especificacion": "dona_G34_colat (MAD, placebo)"}, None, 2022),
    ]
    for etiq, tab, filt, ri_var, ri_yr in filas_c4:
        r22 = _find(tab, anio_evento=2022, **filt)
        r23 = _find(tab, anio_evento=2023, **filt)
        ri = _find(r_ri, variable=ri_var, anio=ri_yr) if ri_var else None
        p_ri = f"{float(ri['p_ri_w_1s']):.4f} ({ri_yr})" if ri else "—"
        dec = 2 if "(pp" in etiq or "PAR13 > 0" in etiq else 3
        L.append(
            f"| {etiq} | {int(r23['G_indiv']):,} | {float(r23['pre_p']):.3f} | "
            f"{_fmt_coef(r22, dec=dec)} | {_fmt_coef(r23, dec=dec)} | {p_ri} |"
        )
    L.append("")

    # ------------------------------------------------------------------ CUADRO 5: Movilidad interautonómica pooled
    L.append("## Cuadro 5. Movilidad interautonómica *pooled* (2017–2023, sin FE individuales, controles de edad, sexo y CCAA×Año)" if es
             else "## Table 5. Pooled inter-regional mobility event-study and DD (2017–2023, origin×year FE, age and sex controls)")
    L.append("")
    L.append("| Flujo y grupo de comparación | G indiv. | `pre_p` (ref. 2021) | DD Post 2022–23 (pp) | DD 2023 (pp) | 2022 vs. ref. 2019 (pp) |" if es
             else "| Flow & comparison group | Indiv. G | `pre_p` (ref. 2021) | Post 2022–23 DD (pp) | 2023 DD (pp) | 2022 vs. 2019 ref. (pp) |")
    L.append("|---|---:|---:|---|---|---|")
    mov_specs = [
        ("ENT_MAD_vs_15_30", "Entradas a Madrid desde 12 control (≥3,7 M vs. 1,5–3,0 M)" if es else "Inflows to Madrid from 12 control (≥€3.7M vs €1.5–3.0M)"),
        ("ENT_MAD_vs_RENTA150", "Entradas a Madrid desde 12 control (≥3,7 M vs. renta ≥150k)" if es else "Inflows to Madrid from 12 control (≥€3.7M vs income ≥€150k)"),
        ("ENT_AND_vs_15_30", "Entradas a Andalucía desde 12 control (≥3,7 M vs. 1,5–3,0 M)" if es else "Inflows to Andalusia from 12 control (≥€3.7M vs €1.5–3.0M)"),
        ("ENT_MAD_AND_vs_15_30", "Entradas a Madrid + Andalucía desde 12 control" if es else "Inflows to Madrid + Andalusia from 12 control"),
        ("ENT_MAD_desde_CAT", "Entradas a Madrid desde Cataluña" if es else "Inflows to Madrid from Catalonia"),
        ("ENT_MAD_desde_VAL_BAL", "Entradas a Madrid desde C. Valenciana + Baleares" if es else "Inflows to Madrid from Valencia + Balearic Islands"),
        ("SAL_MAD_vs_15_30", "Salidas desde Madrid (≥3,7 M vs. 1,5–3,0 M)" if es else "Outflows from Madrid (≥€3.7M vs €1.5–3.0M)"),
    ]
    for sp, lbl in mov_specs:
        rp = _find(r_mov, especificacion=sp, modelo="post_2022_2023")
        r23 = _find(r_mov, especificacion=sp, modelo="post_2023")
        r21 = _find(r_mov, especificacion=sp, modelo="event_ref2021", anio_evento=2022)
        r19 = _find(r_mov, especificacion=sp, modelo="event_ref2019", anio_evento=2022)
        L.append(
            f"| {lbl} | {int(rp['G_indiv']):,} | {float(r21['pre_p']):.3f} | "
            f"{_fmt_coef(rp)} | {_fmt_coef(r23)} | {_fmt_coef(r19)} |"
        )
    L.append("")

    # ------------------------------------------------------------------ CUADRO 6: Elasticidad estructural y fugas recaudatorias
    L.append("## Cuadro 6. Elasticidad estructural Gruber-Saez (`motor/ip.py`) y contabilidad de fugas del ITSGF (2022–2023)" if es
             else "## Table 6. Structural Gruber-Saez wealth elasticity (`motor/ip.py`) and ITSGF revenue leakage accounting (2022–2023)")
    L.append("")
    L.append("### Panel A. Elasticidad neta de impuesto $\\varepsilon = \\partial \\ln(BI) / \\partial \\ln(1 - \\tau^{\\text{stat}})$" if es
             else "### Panel A. Net-of-tax taxable wealth elasticity $\\varepsilon = \\partial \\ln(BI) / \\partial \\ln(1 - \\tau^{\\text{stat}})$")
    L.append("")
    L.append("| Especificación | G indiv. | `pre_p` | $\\varepsilon_{2022}$ (EE) | $\\varepsilon_{2023}$ (EE) |" if es
             else "| Specification | Indiv. G | `pre_p` | $\\varepsilon_{2022}$ (SE) | $\\varepsilon_{2023}$ (SE) |")
    L.append("|---|---:|---:|---|---|")
    for lbl, src, sp in [
        ("MAD + 12 ctrl, panel balanceado 2018–2023 (`BI_2020`)" if es else "Madrid + 12 ctrl, balanced panel 2018–2023 (`BI_2020`)", r_ela, "eps_net_of_tax_STAT (MAD+12ctrl, bal18)"),
        ("15 CCAA régimen común, sin ponderar (`BI_2020`)" if es else "All 15 common-regime regions, unweighted (`BI_2020`)", r_ela, "eps_net_of_tax_STAT (15 CCAA, unw)"),
        ("15 CCAA, pesos winsorizados `w <= 20` (`BI_2020`)" if es else "All 15 regions, winsorized weights `w <= 20` (`BI_2020`)", r_ela, "eps_net_of_tax_STAT (15 CCAA, win20)"),
        ("MAD + 12 ctrl, cohorte estricta `BI_2018–2019`" if es else "Madrid + 12 ctrl, strict `BI_2018–2019` cohort", r_c18, "eps_STAT_coh1819 (MAD+12ctrl, unw)"),
        ("15 CCAA, cohorte estricta `BI_2018–2019` (winsor `w <= 20`)" if es else "All 15 regions, strict `BI_2018–2019` cohort (`w <= 20`)", r_c18, "eps_STAT_coh1819 (15 CCAA, win20)"),
    ]:
        if src is r_ela:
            r22 = _find(src, bloque="elasticidad", especificacion=sp, anio=2022)
            r23 = _find(src, bloque="elasticidad", especificacion=sp, anio=2023)
        else:
            r22 = _find(src, especificacion=sp, variable="elasticidad", anio_evento=2022)
            r23 = _find(src, especificacion=sp, variable="elasticidad", anio_evento=2023)
        L.append(f"| {lbl} | {int(r23['G_indiv']):,} | {float(r23['pre_p']):.3f} | {_fmt_coef(r22, dec=2)} | {_fmt_coef(r23, dec=2)} |")
    L.append("")

    L.append("### Panel B. Descomposición de fugas recaudatorias del ITSGF (% del potencial mecánico y M€ ponderados)" if es
             else "### Panel B. ITSGF revenue leakage decomposition (% of mechanical revenue and weighted €M)")
    L.append("")
    L.append("| Región y año | Enfoque | Mecánico (M€) | Empresa familiar | Donaciones y otra base | Compresión renta / límite | Fuga total | Retenido (%) |" if es
             else "| Region & year | Approach | Mechanical (€M) | Family business | Gifts & other base | Income comp. / cap | Total leakage | Retained (%) |")
    L.append("|---|---|---:|---:|---:|---:|---:|---:|")
    for enf, reg, anio in [
        ("DDD_parametrico", "MAD", 2022), ("DDD_parametrico", "MAD", 2023),
        ("no_param_p99", "MAD", 2023),
        ("DDD_parametrico", "TRAT_3", 2022), ("DDD_parametrico", "TRAT_3", 2023),
        ("no_param_p99", "TRAT_3", 2023),
    ]:
        def _g(c):
            return _find(r_fug, enfoque=enf, region=reg, anio=anio, componente=c)
        mec = _g("mecanico")
        tot = _g("fuga_total")
        if enf == "DDD_parametrico":
            emp = _g("fuga_emp_fam")
            don = _g("fuga_donac_otros")
            ren = _g("fuga_compresion_renta")
            ret = _g("recaudacion_neta")
            m_lbl = "DDD paramétrico" if es else "Parametric DDD"
            L.append(
                f"| {reg} {anio} | {m_lbl} | {float(mec['millones_eur']):.1f} | "
                f"{float(emp['pct_mecanico']):+.1f} % ({float(emp['millones_eur']):+.1f} M€) | "
                f"{float(don['pct_mecanico']):+.1f} % ({float(don['millones_eur']):+.1f} M€) | "
                f"{float(ren['pct_mecanico']):+.1f} % ({float(ren['millones_eur']):+.1f} M€) | "
                f"**{float(tot['pct_mecanico']):+.1f} %** | **{float(ret['pct_mecanico']):.1f} %** |"
            )
        else:
            bas = _g("fuga_base")
            lim = _g("fuga_limite_total")
            ret = _g("recaudacion_real")
            m_lbl = "No param. (`p99`)" if es else "Non-param. (`p99`)"
            b_lbl = "Base total" if es else "Total base"
            l_lbl = "Límite total" if es else "Total cap"
            L.append(
                f"| {reg} {anio} | {m_lbl} | {float(mec['millones_eur']):.1f} | "
                f"{b_lbl}: {float(bas['pct_mecanico']):+.1f} % | — | "
                f"{l_lbl}: {float(lim['pct_mecanico']):+.1f} % | "
                f"**{float(tot['pct_mecanico']):+.1f} %** | **{float(ret['pct_mecanico']):.1f} %** |"
            )
    L.append("")
    return "\n".join(L)


def main():
    for idi in ("es", "en"):
        txt = generar(idi)
        out = OUT_DIR / f"cuadros_articulo_a_{idi}.md"
        out.write_text(txt, encoding="utf-8")
        print(f"OK {out} ({len(txt.splitlines())} líneas)")


if __name__ == "__main__":
    main()
