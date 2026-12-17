"""Genera los 6 cuadros principales del Artículo B (inglés y español) directamente
desde los CSV agregados con control de divulgación en datos/.

Salidas:
  - docs/sucesiones_movilidad/cuadros_articulo_b_en.md
  - docs/sucesiones_movilidad/cuadros_articulo_b_es.md

Uso:
  python herramientas/ief/cuadros_articulo_b.py
"""
from __future__ import annotations

import csv
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent.parent
DATOS = RAIZ / "datos"
OUT_DIR = RAIZ / "docs" / "sucesiones_movilidad"


def _csv(nombre: str) -> list[dict]:
    with (DATOS / nombre).open(encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def _find(rows: list[dict], **cond) -> dict | None:
    for r in rows:
        if all(str(r.get(k, "")) == str(v) for k, v in cond.items()):
            return r
    return None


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


def _num(x: float, dec: int = 2, es: bool = False, sign: bool = False) -> str:
    fmt = f"{x:+.{dec}f}" if sign else f"{x:.{dec}f}"
    return fmt.replace(".", ",") if es else fmt


def _int(n_str, es: bool = False) -> str:
    if n_str in ("", None):
        return "n.d." if es else "n.a."
    s = str(n_str)
    if not s.replace(".", "", 1).isdigit():
        return s
    val = int(round(float(s)))
    txt = f"{val:,}"
    return txt.replace(",", ".") if es else txt


def _coef_se(r: dict | None, ccol: str, scol: str, pcol: str, dec: int = 2, es: bool = False, mult: float = 1.0) -> str:
    if r is None or r.get(ccol, "") == "":
        return "n.d." if es else "n.a."
    c = float(r[ccol]) * mult
    se = float(r[scol]) * mult if r.get(scol, "") != "" else None
    st = _stars(r.get(pcol, ""))
    if se is None:
        return f"{_num(c, dec, es, sign=True)}{st}"
    return f"{_num(c, dec, es, sign=True)}{st} ({_num(se, dec, es)})"


def generar(idioma: str) -> str:
    es = idioma == "es"
    r_cal = _csv("isd_reformas_calendario.csv")
    r_desc = _csv("articulo_b_descriptivos.csv")
    r_grav = _csv("articulo_b_movilidad_gravedad.csv")
    r_mdd = _csv("articulo_b_movilidad_ddd.csv")
    r_mmec = _csv("articulo_b_movilidad_mecanismos.csv")
    r_des = _csv("articulo_b_donaciones_es.csv")
    r_dpl = _csv("articulo_b_donaciones_placebos.csv")
    r_dar = _csv("articulo_b_donaciones_arbitraje.csv")
    r_rip = _csv("articulo_b_riqueza_y_ip.csv")
    r_cnt = _csv("articulo_b_contabilidad_fiscal.csv")
    r_ddd = _csv("articulo_b_tier1_ddd_ip.csv")
    r_t1 = _csv("articulo_b_tier1_blindaje.csv")

    L = []
    L.append("# Cuadros del Artículo B (generados automáticamente desde `datos/`)" if es
             else "# Tables for Article B (auto-generated from `datos/`)")
    L.append("")
    L.append(
        "*Todas las celdas cumplen el protocolo de divulgación del IEF (`N >= 20`, sin enteros menores de 50). "
        "Errores estándar entre paréntesis; `* p < 0,10`, `** p < 0,05`, `*** p < 0,01`.*" if es else
        "*All cells satisfy the IEF statistical disclosure protocol (`unweighted N >= 20`, no raw integers below 50). "
        "Standard errors in parentheses; `* p < 0.10`, `** p < 0.05`, `*** p < 0.01`.*"
    )
    L.append("")

    # ===================================================================== TABLE 1
    L.append("## Cuadro 1. Calendario de reformas del ISD (2017–2024) y perfil muestral por edad y riqueza" if es
             else "## Table 1. Regional Inheritance and Gift Tax Reform Calendar (2017–2024) and Sample Profile")
    L.append("")
    L.append("### Panel A. Principales reformas autonómicas del ISD (Grupo II, descendientes mayores de 21 años)" if es
             else "### Panel A. Major Regional IGT Reforms (Group II: Adult Children and Spouses)")
    L.append("")
    L.append("| Comunidad | Año (vigor) | Reforma | Tipo Suc. 1 M€ (antes -> después) | Tipo Don. 500k € (antes -> después) | ¿Cambio simultáneo IP? |" if es
             else "| Region | Year (effective) | Reform | Inher. rate €1M (pre -> post) | Gift rate €500k (pre -> post) | Concurrent Wealth Tax change? |")
    L.append("|---|---|---|---|---|---|")

    reformas_sel = [
        ("MUR", 2018, "Bonif. 99 % Suc. y Don." if es else "99% Inheritance & Gift credit"),
        ("AND", 2018, "Reducción 1 M€ solo Suc." if es else "€1M exemption (Inheritance only)"),
        ("EXT", 2018, "Bonif. 99 % solo Suc." if es else "99% credit (Inheritance only)"),
        ("RIO", 2018, "Bonif. 99 %/98 % Don." if es else "99%/98% Gift credit"),
        ("AND", 2019, "Bonif. 99 % Suc. y Don." if es else "99% Inheritance & Gift credit"),
        ("CNT", 2019, "Bonif. 100 % Suc. y Don." if es else "100% Inheritance & Gift credit"),
        ("CAN", 2020, "Subida Suc. y Don. (>55k)" if es else "Inheritance & Gift hike (>€55k)"),
        ("CAT", 2020, "Subida solo Suc. (mayo)" if es else "Inheritance-only hike (May)"),
        ("GAL", 2020, "Reducción 1 M€ solo Suc." if es else "€1M exemption (Inheritance only)"),
        ("RIO", 2020, "Subida Suc. y Don. (>400k)" if es else "Inheritance & Gift hike (>€400k)"),
        ("CYL", 2021, "Bonif. 99 % Suc. y Don." if es else "99% Inheritance & Gift credit"),
        ("EXT", 2022, "Bonif. Don. hasta 600k €" if es else "Gift credit up to €600k"),
        ("VAL", 2023, "Bonif. 99 % Suc. y Don." if es else "99% Inheritance & Gift credit"),
        ("BAL", 2023, "Bonif. 100 % solo Suc." if es else "100% credit (Inheritance only)"),
        ("CAN", 2023, "Restauración bonif. 99,9 %" if es else "99.9% credit restored"),
    ]
    cal_map = {(r["ccaa"], int(r["anio"])): r for r in r_cal}
    for cc, yr, desc in reformas_sel:
        r0 = cal_map[(cc, yr - 1)]
        r1 = cal_map[(cc, yr)]
        fecha = r1["fecha_suc"] or r1["fecha_don"] or str(yr)
        ip_chg = ("Sí" if es else "Yes") if r1["reforma_ip"] else ("No" if es else "No")
        s0, s1 = float(r0["suc_g2_1m_pct"]), float(r1["suc_g2_1m_pct"])
        d0, d1 = float(r0["don_g2_500k_pct"]), float(r1["don_g2_500k_pct"])
        L.append(
            f"| {cc} | {yr} ({fecha}) | {desc} | {_num(s0, 1, es)}% -> {_num(s1, 1, es)}% | "
            f"{_num(d0, 1, es)}% -> {_num(d1, 1, es)}% | {ip_chg} |"
        )
    L.append("")

    L.append("### Panel B. Perfil descriptivo del Panel IEF-AEAT-INE por riqueza y edad (2017–2023)" if es
             else "### Panel B. Descriptive Profile of the IEF-AEAT-INE Panel by Wealth and Age (2017–2023)")
    L.append("")
    L.append("| Estrato riqueza | Banda edad | Personas únicas | Obs. persona-año | Riqueza mediana (€) | Declara M714 (%) | Con hijo en Relaciones (%) | Migración anual (%) | Donación G I–II (%) | Placebo G III–IV (%) |" if es
             else "| Wealth tier | Age band | Unique indiv. | Person-year obs. | Median wealth (€) | Form 714 filer (%) | Adult child linked (%) | Annual move rate (%) | Gift rate G I–II (%) | Placebo G III–IV (%) |")
    L.append("|---|---|---:|---:|---:|---:|---:|---:|---:|---:|")
    for w_lbl in ("500k-1M", ">=1M"):
        for a_lbl in ("45-59", "60-64", "65-74", "75+"):
            g = f"{w_lbl}|{a_lbl}"
            def _gv(m):
                row = _find(r_desc, bloque="balance_panel_completo", grupo=g, medida=m)
                return row["valor"] if row else ""
            row_n = _find(r_desc, bloque="balance_panel_completo", grupo=g, medida="n_obs")
            n_u = row_n["etiqueta_n"] if row_n else ""
            L.append(
                f"| {w_lbl} | {a_lbl} | {_int(n_u, es)} | {_int(_gv('n_obs'), es)} | {_int(_gv('w_mediana_eur'), es)} | "
                f"{_num(float(_gv('pct_m714')), 1, es)} | {_num(float(_gv('pct_tiene_hijos_rel')), 1, es)} | "
                f"{_num(float(_gv('tasa_mov_pct')), 3, es)} | {_num(float(_gv('tasa_don_g12_pct')), 2, es)} | "
                f"{_num(float(_gv('tasa_don_g34_pct')), 2, es)} |"
            )
    L.append("")

    na = "n.d." if es else "n.a."
    # ===================================================================== TABLE 2
    L.append("## Cuadro 2. Pilar 1: movilidad residencial sénior, gravedad bilateral PPML y estudio de evento" if es
             else "## Table 2. Pillar 1: Senior Residential Mobility, Bilateral PPML Gravity, and Event-Study Evidence")
    L.append("")
    L.append("### Panel A. Elasticidad al tipo neto de Sucesiones (`eta_ISD`) en gravedad bilateral PPML" if es
             else "### Panel A. Net-of-Tax Inheritance Elasticity (`eta_ISD`) in Bilateral PPML Gravity Models")
    L.append("")
    L.append("| Especificación y estrato | Ventana | Efectos fijos | `eta_ISD` o `Delta eta_ISD` (EE par) | `eta_IP` o `Delta eta_IP` | Traslados (N) | Pares (G) |" if es
             else "| Specification and sample | Window | Fixed effects | `eta_ISD` or `Delta eta_ISD` (pair SE) | `eta_IP` or `Delta eta_IP` | Moves (N) | Pairs (G) |")
    L.append("|---|---|---|---|---|---:|---:|")

    filas_t2a = [
        ("G1: 65+, >= 500k €", "PPML_G1_pairFE", "65plus_500k", "2017_2023", "Par + Año" if es else "Pair + Year", "eta_ISD_net_of_tax", "eta_IP_net_of_tax"),
        ("G1: 65+, >= 500k € (pre-IP)", "PPML_G1_pairFE", "65plus_500k", "2017_2021_preIP", "Par + Año" if es else "Pair + Year", "eta_ISD_net_of_tax", "eta_IP_net_of_tax"),
        ("G1: 65+, >= 1 M€", "PPML_G1_pairFE", "65plus_1M", "2017_2023", "Par + Año" if es else "Pair + Year", "eta_ISD_net_of_tax", "eta_IP_net_of_tax"),
        ("G1: Placebo 45–59, >= 1 M€" if es else "G1: Placebo 45–59, >= €1M", "PPML_G1_pairFE", "45_59_1M", "2017_2023", "Par + Año" if es else "Pair + Year", "eta_ISD_net_of_tax", "eta_IP_net_of_tax"),
        ("G1: 65+, Modelo 714" if es else "G1: 65+, Form 714", "PPML_G1_pairFE", "65plus_M714", "2017_2023", "Par + Año" if es else "Pair + Year", "eta_ISD_net_of_tax", "eta_IP_net_of_tax"),
        ("G1: Placebo 45–59, Modelo 714" if es else "G1: Placebo 45–59, Form 714", "PPML_G1_pairFE", "45_59_M714", "2017_2023", "Par + Año" if es else "Pair + Year", "eta_ISD_net_of_tax", "eta_IP_net_of_tax"),
        ("G2: DDD 65+ vs 45–59, >= 500k € (pre-IP)", "PPML_G2_fullOT_DT_FE", "65vs4559_500k", "2017_2021_preIP", "O×t + D×t + Par×Edad" if es else "O×t + D×t + Pair×Age", "diff_eta_ISD_65_vs_4559", None),
        ("G2: DDD 65+ vs 45–59, >= 1 M€ (completo)" if es else "G2: DDD 65+ vs 45–59, >= €1M (full)", "PPML_G2_fullOT_DT_FE", "65vs4559_1M", "2017_2023", "O×t + D×t + Par×Edad" if es else "O×t + D×t + Pair×Age", "diff_eta_ISD_65_vs_4559", "diff_eta_IP_65_vs_4559"),
        ("G2: DDD 65+ vs 45–59, >= 1 M€ (pre-IP)" if es else "G2: DDD 65+ vs 45–59, >= €1M (pre-IP)", "PPML_G2_fullOT_DT_FE", "65vs4559_1M", "2017_2021_preIP", "O×t + D×t + Par×Edad" if es else "O×t + D×t + Pair×Age", "diff_eta_ISD_65_vs_4559", None),
        ("G2: DDD 65+ vs 45–59, Modelo 714 (pre-IP)" if es else "G2: DDD 65+ vs 45–59, Form 714 (pre-IP)", "PPML_G2_fullOT_DT_FE", "65vs4559_M714", "2017_2021_preIP", "O×t + D×t + Par×Edad" if es else "O×t + D×t + Pair×Age", "diff_eta_ISD_65_vs_4559", None),
    ]
    for lbl, mod, est, vent, fe_lbl, visd, vip in filas_t2a:
        ri = _find(r_grav, modelo=mod, estrato=est, ventana=vent, variable=visd)
        rp = _find(r_grav, modelo=mod, estrato=est, ventana=vent, variable=vip) if vip else None
        ip_txt = _coef_se(rp, "coef", "se", "p_valor", 1, es) if rp else ("Const. pre-22" if es else "Const. pre-22")
        vent_lbl = "2017–2021" if "2021" in vent else "2017–2023"
        L.append(
            f"| {lbl} | {vent_lbl} | {fe_lbl} | {_coef_se(ri, 'coef', 'se', 'p_valor', 2, es)} | "
            f"{ip_txt} | {_int(ri['etiqueta_n'], es)} | {_int(ri['G_pares'], es)} |"
        )
    # Añadir robustez Tier-1 de PPML (win20, sin Madrid destino, sin Cataluña origen)
    for t4_tag, lbl in (
        ("1M_2017_2023_win20", "G2 robustez: >= 1 M€ ponderado (win20)" if es else "G2 robustness: >= €1M weighted (win20)"),
        ("1M_2017_2021_sin_MAD_dest", "G2 robustez: >= 1 M€ excl. destino Madrid (pre-IP)" if es else "G2 robustness: >= €1M excl. Madrid dest. (pre-IP)"),
        ("1M_2017_2023_sin_CAT_orig", "G2 robustez: >= 1 M€ excl. origen Cataluña" if es else "G2 robustness: >= €1M excl. Catalonia origin"),
    ):
        rt = _find(r_t1, bloque="T4_PPML_Robustez", estrato=t4_tag)
        if rt:
            vent_s = "2017–2021" if "2021" in t4_tag else "2017–2023"
            L.append(
                f"| {lbl} | {vent_s} | {'O×t + D×t + Par×Edad' if es else 'O×t + D×t + Pair×Age'} | "
                f"{_coef_se(rt, 'coef', 'se_cl', 'p_cl', 2, es)} | {na} | {_int(rt['etiqueta_n'], es)} | {_int(rt['G_cl'], es)} |"
            )
    L.append("")

    L.append("### Panel B. Estudios de evento en tasa anual de salida (pp) y freno de la regla de 5 años" if es
             else "### Panel B. Out-Migration Event Studies (pp/year) and the 5-Year Residence Lookback")
    L.append("")
    L.append("| Contraste (65+, >= 500k €) | Modelo | Pond. | `pre_p` | Efecto POST (pp) | Indiv. (G) |" if es
             else "| Experiment (65+, >= €500k) | Model | Weight | `pre_p` | POST effect (pp) | Indiv. (G) |")
    L.append("|---|---|---|---:|---|---:|")
    for esp, mod, pond, lbl in (
        ("cortes_puros_out_500k", "DD_65", "unw", "Recortes puros ISD apilados (7 CCAA)" if es else "Pooled pure IGT cuts (7 regions)"),
        ("cortes_puros_out_500k", "DD_65", "win20", "Recortes puros ISD apilados (win20)" if es else "Pooled pure IGT cuts (win20)"),
        ("cortes_puros_out_500k", "DDD_65_vs_4559", "win20", "Recortes puros ISD (DDD 65+ vs 45–59, win20)" if es else "Pooled pure IGT cuts (DDD 65+ vs 45–59, win20)"),
        ("foco_AND_out_500k", "DD_65", "unw", "Andalucía 2018 (solo Sucesiones, 6 años)" if es else "Andalusia 2018 (Inheritance cut, 6 years)"),
        ("foco_AND_out_500k", "DDD_65_vs_4559", "unw", "Andalucía 2018 (DDD 65+ vs 45–59)" if es else "Andalusia 2018 (DDD 65+ vs 45–59)"),
        ("foco_CAT20_out_500k", "DD_65", "unw", "Cataluña mayo 2020 (subida solo Sucesiones)" if es else "Catalonia May 2020 (Inheritance-only hike)"),
        ("foco_CAT20_out_500k", "DDD_65_vs_4559", "unw", "Cataluña mayo 2020 (DDD 65+ vs 45–59)" if es else "Catalonia May 2020 (DDD 65+ vs 45–59)"),
    ):
        rm = _find(r_mdd, especificacion=esp, modelo=mod, ponderacion=pond, termino="POST")
        if rm:
            pp_s = _num(float(rm["pre_p"]), 3, es) if rm["pre_p"] != "" else na
            L.append(f"| {lbl} | {mod} | {pond} | {pp_s} | {_coef_se(rm, 'coef_pp', 'se_pp', 'p_valor', 3, es)} | {_int(rm['G_indiv'], es)} |")
    L.append("")

    # ===================================================================== TABLE 3
    L.append("## Cuadro 3. Pilar 2: donaciones *inter vivos* (2017–2024), placebo de parentesco y blindaje Tier-1" if es
             else "## Table 3. Pillar 2: Inter-Vivos Gift Response (2017–2024), Kinship Placebo, and Tier-1 Inference")
    L.append("")
    L.append("### Panel A. DiD apilado (7 recortes de Donaciones), Callaway–Sant'Anna (2021) y placebo G III–IV" if es
             else "### Panel A. Stacked DiD (7 Gift-Tax Cuts), Callaway–Sant'Anna (2021), and G III–IV Placebo")
    L.append("")
    L.append("| Especificación (60+) | Pond. | `pre_p` | `k = 0` (pp) | `k = +1` (pp) | POST apilado (pp) | CS (2021) NYT (pp) | Fisher RI `p2s` | Indiv. (G) |" if es
             else "| Specification (60+) | Weight | `pre_p` | `k = 0` (pp) | `k = +1` (pp) | Stacked POST (pp) | CS (2021) NYT (pp) | Fisher RI `p2s` | Indiv. (G) |")
    L.append("|---|---|---:|---|---|---|---|---:|---:|")
    filas_t3a = [
        ("G I–II (tratado), >= 500k €" if es else "G I–II (treated), >= €500k", r_des, "cortes_don_G12_60p_500k", "unw", "G12_60p_500k", "Callaway_SantAnna_NYT_unw"),
        ("G I–II (tratado), >= 500k € (win20)" if es else "G I–II (treated), >= €500k (win20)", r_des, "cortes_don_G12_60p_500k", "win20", "G12_60p_500k", "Callaway_SantAnna_NYT_win20"),
        ("G I–II (tratado), >= 500k € (FACTORCAL)" if es else "G I–II (treated), >= €500k (FACTORCAL)", r_des, "cortes_don_G12_60p_500k", "wcal", None, None),
        ("G I–II (tratado), >= 1 M€" if es else "G I–II (treated), >= €1M", r_des, "cortes_don_G12_60p_1M", "unw", "G12_60p_1M", "Callaway_SantAnna_NYT_unw"),
        ("G I–II (tratado), declarantes M714" if es else "G I–II (treated), Form 714 filers", r_des, "cortes_don_G12_60p_M714", "unw", "G12_60p_M714", "Callaway_SantAnna_NYT_unw"),
        ("**Placebo G III–IV, >= 500k €**" if es else "**Placebo G III–IV, >= €500k**", r_dpl, "placebo_G34_60p_500k", "unw", "G34_placebo_500k", "Callaway_SantAnna_NYT_unw"),
        ("**Placebo G III–IV, >= 1 M€**" if es else "**Placebo G III–IV, >= €1M**", r_dpl, "placebo_G34_60p_1M", "unw", None, None),
    ]
    for lbl, tab, esp, pond, cs_est, cs_pr in filas_t3a:
        r0 = _find(tab, especificacion=esp, ponderacion=pond, termino="k=+0")
        r1 = _find(tab, especificacion=esp, ponderacion=pond, termino="k=+1")
        rp = _find(tab, especificacion=esp, ponderacion=pond, termino="POST")
        rcs = _find(r_t1, bloque="T2_Donaciones_CS2021", estrato=cs_est, prueba=cs_pr) if cs_est else None
        cs_txt = _num(float(rcs["coef"]), 2, es, sign=True) if rcs and rcs["coef"] != "" else na
        ri_txt = _num(float(rcs["p_ri_2s"]), 4, es) if rcs and rcs["p_ri_2s"] != "" else na
        pp_s = _num(float(rp["pre_p"]), 3, es) if rp and rp["pre_p"] != "" else na
        L.append(
            f"| {lbl} | {pond} | {pp_s} | {_coef_se(r0, 'coef_pp', 'se_pp', 'p_valor', 2, es)} | "
            f"{_coef_se(r1, 'coef_pp', 'se_pp', 'p_valor', 2, es)} | {_coef_se(rp, 'coef_pp', 'se_pp', 'p_valor', 2, es)} | "
            f"{cs_txt} | {ri_txt} | {_int(rp['G_indiv'], es)} |"
        )
    L.append("")

    L.append("### Panel B. Gradiente patrimonial 20× y ecuación estructural FE con Wild Cluster Bootstrap (15 CCAA)" if es
             else "### Panel B. 20× Wealth Gradient and Structural FE Equation with 15-Region Wild Cluster Bootstrap")
    L.append("")
    L.append("| Tramo de riqueza (60+) / Parámetro estructural | Efecto / pendiente (EE indiv.) | EE 15 CCAA | `p` WCB (15 cl.) | Indiv. (G) |" if es
             else "| Wealth tier (60+) / Structural parameter | Effect / slope (indiv. SE) | 15-region SE | WCB `p` (15 cl.) | Indiv. (G) |")
    L.append("|---|---|---|---:|---:|")
    for esp, lbl in (
        ("grad_w_50k_200k_60p", "Gradiente riqueza: 50k–200k €" if es else "Wealth gradient: €50k–€200k"),
        ("grad_w_200k_500k_60p", "Gradiente riqueza: 200k–500k €" if es else "Wealth gradient: €200k–€500k"),
        ("grad_w_500k_1M_60p", "Gradiente riqueza: 500k–1 M€" if es else "Wealth gradient: €500k–€1M"),
        ("grad_w_1M_2M_60p", "Gradiente riqueza: 1–2 M€" if es else "Wealth gradient: €1M–€2M"),
        ("grad_w_2Mp_60p", "**Gradiente riqueza: >= 2 M€**" if es else "**Wealth gradient: >= €2M**"),
    ):
        rg = _find(r_dpl, especificacion=esp, termino="POST")
        if rg:
            L.append(f"| {lbl} | {_coef_se(rg, 'coef_pp', 'se_pp', 'p_valor', 2, es)} pp | {na} | {na} | {_int(rg['G_indiv'], es)} |")
    for esp_s, t2_est, var_s, t2_pr, lbl in (
        ("estructural_G12_60p_500k", "G12_60p_500k", "beta_tau_don_pp", "beta_tau_don_pp_15cl", "Estructural G I–II (500k+): tipo Donaciones (`tau_Don`, por +1 pp)" if es else "Structural G I–II (€500k+): Gift rate (`tau_Don`, per +1 pp)"),
        ("estructural_G12_60p_500k", "G12_60p_500k", "beta_tau_ip_pp", "beta_tau_ip_pp_15cl", "Estructural G I–II (500k+): tipo IP (`tau_IP`, por +1 pp)" if es else "Structural G I–II (€500k+): Wealth Tax rate (`tau_IP`, per +1 pp)"),
        ("estructural_G12_60p_M714", "G12_60p_M714", "beta_tau_don_pp", "beta_tau_don_pp_15cl", "Estructural G I–II (M714): tipo Donaciones (`tau_Don`, por +1 pp)" if es else "Structural G I–II (Form 714): Gift rate (`tau_Don`, per +1 pp)"),
        ("estructural_G12_60p_M714", "G12_60p_M714", "beta_tau_ip_pp", "beta_tau_ip_pp_15cl", "Estructural G I–II (M714): tipo IP (`tau_IP`, por +1 pp)" if es else "Structural G I–II (Form 714): Wealth Tax rate (`tau_IP`, per +1 pp)"),
        ("estructural_G34_placebo", "G34_placebo_500k", "beta_tau_don_pp", "beta_tau_don_pp_15cl", "**Placebo estructural G III–IV: `tau_Don`**" if es else "**Structural placebo G III–IV: `tau_Don`**"),
    ):
        rs = _find(r_des, especificacion=esp_s, termino=var_s)
        rw = _find(r_t1, bloque="T2_Donaciones_WCB15", estrato=t2_est, prueba=t2_pr)
        se15 = f"{_num(float(rw['se_cl']), 4, es)}{_stars(rw['p_cl'])}" if rw and rw["se_cl"] != "" else na
        pwcb = _num(float(rw["p_wcb"]), 4, es) if rw and rw["p_wcb"] != "" else na
        L.append(f"| {lbl} | {_coef_se(rs, 'coef_pp', 'se_pp', 'p_valor', 3, es)} | {se15} | {pwcb} | {_int(rs['G_indiv'], es)} |")
    L.append("")

    # ===================================================================== TABLE 4
    L.append("## Cuadro 4. Arbitraje territorial por residencia del donatario (art. 28.1.2.º Ley 22/2009)" if es
             else "## Table 4. Interregional Donee-Residence Tax Arbitrage (Article 28.1.2.º Law 22/2009)")
    L.append("")
    L.append("| Muestra y modelo (padres 60+ en CCAA de alto impuesto a Donaciones) | Hijo en CCAA baja vs. misma CCAA (pp) | Placebo: hijo en otra CCAA alta (pp) | Diferencial neto arbitraje (pp) | `p` WCB CCAA | Padres exp. |" if es
             else "| Sample and specification (parents 60+ in high-gift-tax regions) | Child in low-tax vs. same region (pp) | Placebo: child in other high-tax region (pp) | Net arbitrage premium (pp) | Region WCB `p` | Exposed parents |")
    L.append("|---|---|---|---|---:|---:|")
    for esp, lbl in (
        ("C1_alto_don_G12_500k", "G I–II, >= 500k € (FE CCAA×Año + controles)" if es else "G I–II, >= €500k (Region×Year FE + controls)"),
        ("C1_alto_don_G12_1M", "G I–II, >= 1 M€ (FE CCAA×Año + controles)" if es else "G I–II, >= €1M (Region×Year FE + controls)"),
        ("C1_alto_don_G34_placebo", "Placebo G III–IV, >= 500k €" if es else "Placebo G III–IV, >= €500k"),
    ):
        rb = _find(r_dar, especificacion=esp, variable="hijo_en_ccaa_bajo_don")
        ra = _find(r_dar, especificacion=esp, variable="hijo_en_otra_ccaa_alta_placebo")
        rd = _find(r_dar, especificacion=esp, variable="diff_bajo_menos_alta")
        L.append(
            f"| {lbl} | {_coef_se(rb, 'coef_pp', 'se_pp', 'p_valor', 2, es)} | "
            f"{_coef_se(ra, 'coef_pp', 'se_pp', 'p_valor', 2, es)} | "
            f"**{_coef_se(rd, 'coef_pp', 'se_pp', 'p_valor', 2, es)}** | {na} | {_int(rb['etiqueta_n'], es)} |"
        )
    # Robustez grafo congelado pre-2019 (2020-2024) + WCB CCAA
    for t3_est, lbl in (
        ("G12_500k_pre19graph_20_24", "Robustez grafo pre-2019 (2020–24): G I–II, >= 500k €" if es else "Pre-2019 frozen graph (2020–24): G I–II, >= €500k"),
        ("G12_1M_pre19graph_20_24", "Robustez grafo pre-2019 (2020–24): G I–II, >= 1 M€" if es else "Pre-2019 frozen graph (2020–24): G I–II, >= €1M"),
        ("G34_plac_pre19graph_20_24", "Robustez grafo pre-2019 (2020–24): Placebo G III–IV" if es else "Pre-2019 frozen graph (2020–24): Placebo G III–IV"),
    ):
        rb = _find(r_t1, bloque="T3_Arbitraje_Pre19", estrato=t3_est, prueba="hijo_bajo_vs_misma_WCB")
        rd = _find(r_t1, bloque="T3_Arbitraje_Pre19", estrato=t3_est, prueba="diff_bajo_menos_otra_alta")
        if rb and rd:
            L.append(
                f"| {lbl} | {_coef_se(rb, 'coef', 'se_cl', 'p_cl', 2, es)} | {na} | "
                f"**{_coef_se(rd, 'coef', 'se_cl', 'p_cl', 2, es)}** | {_num(float(rb['p_wcb']), 4, es)} | {_int(rb['etiqueta_n'], es)} |"
            )
    # Dinámico FE individual
    for esp, lbl in (
        ("C2_dinamico_FE_G12_500k", "FE individuo + CCAA×Año (por +10 pp ahorro donatario), >= 500k €" if es else "Individual + Region×Year FE (per +10 pp donee saving), >= €500k"),
        ("C2_dinamico_FE_G34_plac", "FE individuo + CCAA×Año: Placebo G III–IV" if es else "Individual + Region×Year FE: Placebo G III–IV"),
    ):
        rc = _find(r_dar, especificacion=esp)
        if rc:
            L.append(
                f"| {lbl} | {na} | {na} | **{_coef_se(rc, 'coef_pp', 'se_pp', 'p_valor', 2, es)}** | {na} | {_int(rc['etiqueta_n'], es)} |"
            )
    L.append("")

    # ===================================================================== TABLE 5
    L.append("## Cuadro 5. Pilar 3: espejo patrimonial real y externalidad fiscal cruzada Donaciones -> IP" if es
             else "## Table 5. Pillar 3: Real Wealth Mirror and Cross-Tax Spillover from Gift-Tax Cuts to Wealth Tax")
    L.append("")
    L.append("### Panel A. Externalidad cruzada sobre declarantes del Modelo 714 (MUR 18, AND 19–21, CNT 19, CYL 21)" if es
             else "### Panel A. Cross-Tax Spillover on Form 714 Wealth Tax Filers (MUR 18, AND 19–21, CNT 19, CYL 21)")
    L.append("")
    L.append("| Variable | DD 60+ (`coh e0-2`) | Placebo < 55 años | DDD formal `60+ vs <55` (`k = -2`) | DDD formal `60+ vs <55` (POST, EE ind.) | EE 20 cl. (DDD) | WCB 10 CCAA `p` | Fisher RI 210 `p1s` (`p2s`) |" if es
             else "| Outcome | DD 60+ (`e0-2` cohort) | Placebo < 55 yrs | Formal DDD `60+ vs <55` (`k = -2`) | Formal DDD `60+ vs <55` (POST, indiv. SE) | 20-cl. SE (DDD) | 10-region WCB `p` | Fisher RI 210 `p1s` (`p2s`) |")
    L.append("|---|---|---|---|---|---|---:|---:|")
    vars_t5 = [
        ("dona_g12_pp", "Donación G I–II (pp)" if es else "Gift G I–II (pp)", 2),
        ("log_w_fin", "log(Riqueza financiera terceros)" if es else "log(Third-party fin. wealth)", 4),
        ("log_w_pat5", "log(Patrimonio terceros total)" if es else "log(Total third-party wealth)", 4),
        ("log_bi_m714", "log(Base imponible M714)" if es else "log(Form 714 taxable base)", 4),
        ("declara_m714_pp", "Declara Modelo 714 (pp)" if es else "Files Form 714 (pp)", 2),
        ("log_cuota_ip", "**log(Cuota ingresada de IP)**" if es else "**log(Actual Wealth Tax due)**", 4),
        ("cuota_ip_norm", "Cuota IP normalizada (ref=100)" if es else "Normalized IP due (ref=100)", 2),
    ]
    for vnom, lbl, dec in vars_t5:
        r60 = _find(r_rip, especificacion="spillover_IP_60p_coh_e2", variable=vnom, termino="POST")
        r55 = _find(r_rip, especificacion="placebo_IP_lt55_unw", variable=vnom, termino="POST")
        rk2 = _find(r_ddd, especificacion="DDD_IP_60vs55_unw", variable=vnom, termino="k=-2")
        rpo = _find(r_ddd, especificacion="DDD_IP_60vs55_unw", variable=vnom, termino="POST")
        rri = _find(r_t1, bloque="T1_Spillover_IP_DDD", estrato=vnom)
        c20 = f"{_num(float(rpo['se_20cl']), dec, es)}{_stars(rpo['p_20cl'])}" if rpo and rpo["se_20cl"] != "" else na
        pw = _num(float(rri["p_wcb"]), 4, es) if rri and rri["p_wcb"] != "" else na
        pri = f"{_num(float(rri['p_ri_1s']), 4, es)} ({_num(float(rri['p_ri_2s']), 4, es)})" if rri else na
        L.append(
            f"| {lbl} | {_coef_se(r60, 'coef', 'se', 'p_valor', dec, es)} | "
            f"{_coef_se(r55, 'coef', 'se', 'p_valor', dec, es)} | "
            f"{_coef_se(rk2, 'coef', 'se_ind', 'p_ind', dec, es)} | "
            f"{_coef_se(rpo, 'coef', 'se_ind', 'p_ind', dec, es)} | {c20} | {pw} | {pri} |"
        )
    L.append("")

    # ===================================================================== TABLE 6
    L.append("## Cuadro 6. Contabilidad fiscal comparada: erosión recurrente del IP por bonificar Donaciones" if es
             else "## Table 6. Comparative Fiscal Accounting: Recurring Annual Wealth-Tax Erosion from Gift-Tax Abolition")
    L.append("")
    L.append("| Comunidad (año base pre-reforma) | IP total autonómico (M€) | IP declarantes 60+ (M€) | Peso 60+ (%) | Erosión anual estimada en IP (−9,02 %, M€/año) | % del IP total | Declarantes M714 60+ |" if es
             else "| Region (pre-reform base year) | Total regional IP (€M) | IP from 60+ filers (€M) | 60+ share (%) | Estimated annual IP loss (−9.02%, €M/yr) | Share of total IP (%) | 60+ Form 714 filers |")
    L.append("|---|---:|---:|---:|---:|---:|---:|")
    tot_ip, tot_60, tot_er = 0.0, 0.0, 0.0
    for grp, lbl in (
        ("AND_2018", "Andalucía (2018)" if es else "Andalusia (2018)"),
        ("CYL_2020", "Castilla y León (2020)" if es else "Castile and León (2020)"),
        ("MUR_2017", "Murcia (2017)"),
        ("CNT_2018", "Cantabria (2018)"),
    ):
        vt = float(_find(r_cnt, bloque="ip_pre_reforma_ccaa", grupo=grp, medida="ip_total_meur")["valor"])
        v6 = float(_find(r_cnt, bloque="ip_pre_reforma_ccaa", grupo=grp, medida="ip_60plus_meur")["valor"])
        ve = float(_find(r_cnt, bloque="ip_pre_reforma_ccaa", grupo=grp, medida="erosion_ip_estimada_meur")["valor"])
        et = _find(r_cnt, bloque="ip_pre_reforma_ccaa", grupo=grp, medida="ip_total_meur")["etiqueta_n"]
        tot_ip += vt; tot_60 += v6; tot_er += ve
        L.append(
            f"| {lbl} | {_num(vt, 2, es)} | {_num(v6, 2, es)} | {_num(100.0 * v6 / vt, 1, es)}% | "
            f"**{_num(ve, 2, es, sign=True)}** | {_num(100.0 * ve / vt, 2, es, sign=True)}% | {_int(et, es)} |"
        )
    row_tot = _find(r_cnt, bloque="resumen_externalidad_ip", medida="erosion_ip_4ccaa_meur")
    et_tot = row_tot["etiqueta_n"]
    tot_er_exact = float(row_tot["valor"])
    L.append(
        f"| **{'Total 4 CCAA reformadoras' if es else 'Total 4 reforming regions'}** | **{_num(tot_ip, 2, es)}** | "
        f"**{_num(tot_60, 2, es)}** | **{_num(100.0 * tot_60 / tot_ip, 1, es)}%** | "
        f"**{_num(tot_er_exact, 2, es, sign=True)}** | **{_num(100.0 * tot_er_exact / tot_ip, 2, es, sign=True)}%** | **{_int(et_tot, es)}** |"
    )
    L.append("")

    return "\n".join(L) + "\n"


def main():
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    for lang in ("en", "es"):
        out = OUT_DIR / f"cuadros_articulo_b_{lang}.md"
        out.write_text(generar(lang), encoding="utf-8")
        print(f"OK {out.relative_to(RAIZ)}")


if __name__ == "__main__":
    main()
