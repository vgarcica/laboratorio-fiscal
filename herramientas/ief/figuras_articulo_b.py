"""Genera las 5 figuras del Artículo B (300 ppp, en inglés y español) directamente
desde los CSV agregados con control de divulgación en datos/.

Sin códigos internos de bases de datos (M714, PAR11, 5_Patrimonio) en títulos ni leyendas;
diseño académico limpio listo para Journal of Regional Science / Review of Income and Wealth
y para el Documento de Trabajo en español.

Salidas:
  docs/sucesiones_movilidad/figuras/en/fig1_...png ... fig5_...png
  docs/sucesiones_movilidad/figuras/es/fig1_...png ... fig5_...png

Uso:
  python herramientas/ief/figuras_articulo_b.py --idioma ambos
"""
from __future__ import annotations

import argparse
import csv
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

RAIZ = Path(__file__).resolve().parent.parent.parent
DATOS = RAIZ / "datos"
OUT_BASE = RAIZ / "docs" / "sucesiones_movilidad" / "figuras"

plt.rcParams.update({
    "font.family": "DejaVu Sans",
    "font.size": 8.6,
    "axes.titlesize": 9.3,
    "axes.titleweight": "bold",
    "axes.spines.top": False,
    "axes.spines.right": False,
    "axes.grid": True,
    "grid.color": "#e3e7ec",
    "grid.linewidth": 0.6,
    "figure.dpi": 300,
    "savefig.dpi": 300,
})

C_NAVY = "#172b4d"
C_TEAL = "#0c7b7b"
C_RED = "#b83227"
C_AMBER = "#c27803"
C_SLATE = "#6b778c"
C_GREEN = "#2d7d46"


def _csv(nombre: str) -> list[dict]:
    with (DATOS / nombre).open(encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def _find(rows: list[dict], **cond) -> dict | None:
    for r in rows:
        if all(str(r.get(k, "")) == str(v) for k, v in cond.items()):
            return r
    return None


def _es_series(rows: list[dict], filt: dict, col_y: str = "coef_pp", col_se: str = "se_pp",
               col_t: str = "termino", ref_k: int = -1):
    pts = {}
    for r in rows:
        if all(str(r.get(k, "")) == str(v) for k, v in filt.items()):
            t = str(r[col_t])
            if t.startswith("k="):
                kv = int(t.split("=")[1])
                pts[kv] = (float(r[col_y]), float(r[col_se]))
    pts[ref_k] = (0.0, 0.0)
    ks = sorted(pts)
    return np.array(ks), np.array([pts[k][0] for k in ks]), np.array([pts[k][1] for k in ks])


def _plot_es(ax, x, y, se, color, label, marker="o", ls="-", dx=0.0, mfc=None):
    xp = x + dx
    ax.plot(xp, y, color=color, lw=1.6, ls=ls, zorder=3)
    ax.errorbar(
        xp, y, yerr=1.96 * se, fmt=marker, color=color,
        mfc=color if mfc is None else mfc, mec=color,
        ms=4.5, elinewidth=1.1, capsize=2.8, label=label, zorder=4,
    )


def generar_figuras(idioma: str):
    es = idioma == "es"
    out = OUT_BASE / idioma
    out.mkdir(parents=True, exist_ok=True)

    r_mmec = _csv("articulo_b_movilidad_mecanismos.csv")
    r_grav = _csv("articulo_b_movilidad_gravedad.csv")
    r_des = _csv("articulo_b_donaciones_es.csv")
    r_dpl = _csv("articulo_b_donaciones_placebos.csv")
    r_dar = _csv("articulo_b_donaciones_arbitraje.csv")
    r_rip = _csv("articulo_b_riqueza_y_ip.csv")
    r_cnt = _csv("articulo_b_contabilidad_fiscal.csv")
    r_ddd = _csv("articulo_b_tier1_ddd_ip.csv")
    r_t1 = _csv("articulo_b_tier1_blindaje.csv")

    # ===================================================================== FIG 1: Movilidad + Regla 5 años + Gravedad PPML
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(10.6, 4.1))

    bandas = ["35-44", "45-54", "55-64", "65-74", "75-84", "85+"]
    t_tot = [float(_find(r_mmec, bloque="perfil_edad_alto_isd", grupo=b, medida="tasa_mov_pct")["valor"]) for b in bandas]
    t_low = [float(_find(r_mmec, bloque="perfil_edad_alto_isd", grupo=b, medida="tasa_to_low_isd_pct")["valor"]) for b in bandas]
    xb = np.arange(len(bandas))
    w = 0.37
    ax1.bar(xb - w / 2, t_tot, width=w, color=C_NAVY, alpha=0.90,
            label="Todas las salidas" if es else "All out-migration")
    ax1.bar(xb + w / 2, t_low, width=w, color=C_TEAL, alpha=0.88,
            label="Hacia CCAA de bajo ISD" if es else "To low-IGT regions")
    ax1.axvline(3.5, color=C_RED, ls="--", lw=1.0, alpha=0.8)
    ax1.text(3.58, max(t_tot) * 0.92,
             "Regla de 5 años:\ncaída >40 % desde 75+" if es else "5-year lookback:\n>40% drop past age 75",
             color=C_RED, fontsize=7.6, fontweight="bold", va="top")
    for i, v in enumerate(t_tot):
        ax1.text(i - w / 2, v + 0.03, f"{v:.2f}%", ha="center", va="bottom", fontsize=7.2, color=C_NAVY)
    ax1.set_xticks(xb)
    ax1.set_xticklabels(bandas)
    ax1.set_ylim(0, max(t_tot) * 1.18)
    ax1.set_ylabel("Tasa anual de salida (%)" if es else "Annual out-migration rate (%)")
    ax1.set_xlabel("Banda de edad (patrimonio ≥ 500k €, origen alto ISD)" if es else "Age band (wealth ≥ €500k, high-IGT origin)")
    ax1.set_title("A. Salida anual por edad y freno de los 5 años" if es else "A. Out-migration by age and the 5-year lookback")
    ax1.legend(frameon=False, fontsize=7.8, loc="upper right")

    # Panel B: Elasticidades PPML (G1 y G2 con 95% IC)
    specs_g = [
        ("G1: 65+, ≥1M€" if es else "G1: 65+, ≥€1M",
         _find(r_grav, modelo="PPML_G1_pairFE", estrato="65plus_1M", ventana="2017_2023", variable="eta_ISD_net_of_tax"),
         "coef", "se", C_NAVY),
        ("G1: Placebo 45–59, ≥1M€" if es else "G1: Placebo 45–59, ≥€1M",
         _find(r_grav, modelo="PPML_G1_pairFE", estrato="45_59_1M", ventana="2017_2023", variable="eta_ISD_net_of_tax"),
         "coef", "se", C_SLATE),
        ("G2 Full FE: ≥500k€ (pre-IP)" if es else "G2 Full FE: ≥€500k (pre-WT)",
         _find(r_grav, modelo="PPML_G2_fullOT_DT_FE", estrato="65vs4559_500k", ventana="2017_2021_preIP", variable="diff_eta_ISD_65_vs_4559"),
         "coef", "se", C_TEAL),
        ("G2 Full FE: ≥1M€ (2017–23)" if es else "G2 Full FE: ≥€1M (2017–23)",
         _find(r_grav, modelo="PPML_G2_fullOT_DT_FE", estrato="65vs4559_1M", ventana="2017_2023", variable="diff_eta_ISD_65_vs_4559"),
         "coef", "se", C_TEAL),
        ("G2 Full FE: ≥1M€ (pre-IP)" if es else "G2 Full FE: ≥€1M (pre-WT)",
         _find(r_grav, modelo="PPML_G2_fullOT_DT_FE", estrato="65vs4559_1M", ventana="2017_2021_preIP", variable="diff_eta_ISD_65_vs_4559"),
         "coef", "se", C_AMBER),
        ("G2 Full FE: declarantes IP (pre-IP)" if es else "G2 Full FE: Wealth Tax filers (pre-WT)",
         _find(r_grav, modelo="PPML_G2_fullOT_DT_FE", estrato="65vs4559_M714", ventana="2017_2021_preIP", variable="diff_eta_ISD_65_vs_4559"),
         "coef", "se", C_AMBER),
    ]
    r_nomad = _find(r_t1, bloque="T4_PPML_Robustez", estrato="1M_2017_2021_sin_MAD_dest")
    if r_nomad:
        specs_g.append((
            "G2 Full FE: ≥1M€ sin Madrid" if es else "G2 Full FE: ≥€1M excl. Madrid",
            r_nomad, "coef", "se_cl", C_GREEN,
        ))
    yp = np.arange(len(specs_g))[::-1]
    ax2.axvline(0.0, color="#444444", lw=0.9)
    for idx, (lbl, row, ck, sk, col) in enumerate(specs_g):
        c = float(row[ck]); se = float(row[sk])
        ax2.errorbar(c, yp[idx], xerr=1.96 * se, fmt="o", color=col, ms=5.5, elinewidth=1.4, capsize=3.0)
        ax2.text(c, yp[idx] + 0.22, f"{c:+.2f}", ha="center", va="bottom", fontsize=7.5, color=col, fontweight="bold")
    ax2.set_yticks(yp)
    ax2.set_yticklabels([s[0] for s in specs_g], fontsize=7.8)
    ax2.set_xlabel("Elasticidad neta al ISD (η o Δη, IC 95 %)" if es else "Net-of-tax IGT elasticity (η or Δη, 95% CI)")
    ax2.set_title("B. Gravedad bilateral PPML (controlando por IP e IRPF)" if es else "B. Bilateral PPML gravity (controlling for Wealth & Income Tax)")
    ax2.set_ylim(-0.6, len(specs_g) - 0.3)

    fig.tight_layout(w_pad=2.0)
    fig.savefig(out / "fig1_movilidad_regla_5anios.png", bbox_inches="tight")
    plt.close(fig)

    # ===================================================================== FIG 2: Donaciones Event-Study + Gradiente 20x
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(10.6, 4.1))

    k1, y1, s1 = _es_series(r_des, {"especificacion": "cortes_don_G12_60p_500k", "ponderacion": "unw"})
    k2, y2, s2 = _es_series(r_des, {"especificacion": "cortes_don_G12_60p_500k", "ponderacion": "win20"})
    kp, yp_, sp_ = _es_series(r_dpl, {"especificacion": "placebo_G34_60p_500k", "ponderacion": "unw"})

    ax1.axhline(0.0, color="#444444", lw=0.85)
    ax1.axvline(-0.5, color=C_RED, ls="--", lw=1.0, alpha=0.85)
    _plot_es(ax1, k1, y1, s1, C_NAVY, "Hijos y cónyuge (G I–II, sin pond.)" if es else "Children & spouse (G I–II, unw.)", "o", "-", -0.08)
    _plot_es(ax1, k2, y2, s2, C_TEAL, "Hijos y cónyuge (G I–II, win20)" if es else "Children & spouse (G I–II, win20)", "s", "--", +0.08)
    _plot_es(ax1, kp, yp_, sp_, C_RED, "Placebo colaterales (G III–IV)" if es else "Collateral kin placebo (G III–IV)", "^", ":", 0.0, mfc="white")
    ax1.set_ylim(-0.7, 9.5)
    ax1.text(-0.40, 2.2,
             "Recorte\nDonaciones" if es else "Gift-tax\ncut", color=C_RED, fontsize=7.6, fontweight="bold", va="center")
    ax1.set_xticks(range(-3, 4))
    ax1.set_xlabel("Años relativos al recorte de Donaciones (k)" if es else "Event time relative to gift-tax cut (k)")
    ax1.set_ylabel("Cambio en probabilidad anual de donar (pp)" if es else "Change in annual gift probability (pp)")
    ax1.set_title("A. DiD apilado (7 recortes, 2017–2024) y placebo" if es else "A. Stacked DiD (7 gift-tax cuts, 2017–2024) & placebo")
    ax1.legend(frameon=False, fontsize=7.3, loc="upper left")

    # Panel B: Gradiente 20x por tramos de riqueza
    tramos = [
        ("grad_w_50k_200k_60p", "50–200k"),
        ("grad_w_200k_500k_60p", "200–500k"),
        ("grad_w_500k_1M_60p", "500k–1M"),
        ("grad_w_1M_2M_60p", "1–2M"),
        ("grad_w_2Mp_60p", "≥ 2M €"),
    ]
    gv = [float(_find(r_dpl, especificacion=e, termino="POST")["coef_pp"]) for e, _ in tramos]
    gs = [float(_find(r_dpl, especificacion=e, termino="POST")["se_pp"]) for e, _ in tramos]
    cols_g = ["#9fb3c8", "#627d98", C_TEAL, C_NAVY, C_AMBER]
    xg = np.arange(len(tramos))
    ax2.bar(xg, gv, width=0.58, color=cols_g, alpha=0.92, yerr=1.96 * np.array(gs), capsize=3.2, error_kw={"lw": 1.1})
    for i, (v, se) in enumerate(zip(gv, gs)):
        ax2.text(i, v + 1.96 * se + 0.35, f"+{v:.2f} pp", ha="center", va="bottom", fontsize=7.8, fontweight="bold", color=C_NAVY)
    ax2.set_xticks(xg)
    ax2.set_xticklabels([t[1] for t in tramos])
    ax2.set_ylim(0, max(gv) * 1.24)
    ax2.set_ylabel("Efecto POST en donación G I–II (pp)" if es else "POST effect on G I–II gifting (pp)")
    ax2.set_xlabel("Tramo de patrimonio previo (mayores de 60 años)" if es else "Pre-reform wealth bracket (age 60+)")
    ax2.set_title("B. Gradiente patrimonial 20× de la respuesta" if es else "B. 20× wealth gradient of the gift response")

    fig.tight_layout(w_pad=2.0)
    fig.savefig(out / "fig2_donaciones_event_study_y_gradiente.png", bbox_inches="tight")
    plt.close(fig)

    # ===================================================================== FIG 3: Cuatro reformas emblemáticas (2x2)
    fig, axs = plt.subplots(2, 2, figsize=(10.6, 6.8))

    # A: Canarias ON-OFF-ON (ref=2018 -> k=-2 es 2017, k=-1 es 2018, k=0 es 2019, ..., k=+5 es 2024)
    ax = axs[0, 0]
    kc, yc, sc = _es_series(r_des, {"especificacion": "foco_CAN_anticip_y_reversion"})
    yrs_c = 2019 + kc
    ax.axhline(0.0, color="#444444", lw=0.85)
    ax.axvspan(2019.5, 2022.65, color="#f8d7da", alpha=0.45, label="Subida 2020–22" if es else "Hike 2020–22")
    _plot_es(ax, yrs_c, yc, sc, C_NAVY, "Canarias vs. controles" if es else "Canary Is. vs. controls")
    ax.annotate("Anticipación\n+8,33 pp" if es else "Anticipation\n+8.33 pp",
                xy=(2019, 8.33), xytext=(2017.15, 7.6),
                arrowprops={"arrowstyle": "->", "color": C_AMBER, "lw": 1.0}, fontsize=7.6, fontweight="bold", color=C_AMBER)
    ax.annotate("Restauración\n(sep. 2023)" if es else "Credit restored\n(Sep 2023)",
                xy=(2023, -0.11), xytext=(2021.8, 3.2),
                arrowprops={"arrowstyle": "->", "color": C_GREEN, "lw": 1.0}, fontsize=7.5, fontweight="bold", color=C_GREEN)
    ax.set_xticks(range(2017, 2025))
    ax.set_ylabel("Cambio en donación G I–II (pp)" if es else "Change in G I–II gifting (pp)")
    ax.set_title("A. Canarias: ciclo completo ON–OFF–ON (2017–2024)" if es else "A. Canary Islands: full ON–OFF–ON cycle (2017–2024)")
    ax.legend(frameon=False, fontsize=7.5, loc="lower left")

    # B: Andalucía 2018 (Suc) vs 2019 (Don) vs 2022 (IP)
    ax = axs[0, 1]
    ka, ya, sa = _es_series(r_des, {"especificacion": "foco_AND_18suc_vs_19don"})
    yrs_a = 2019 + ka
    ax.axhline(0.0, color="#444444", lw=0.85)
    ax.axvline(2018.5, color=C_TEAL, ls="--", lw=1.0)
    ax.axvline(2021.7, color=C_AMBER, ls=":", lw=1.2)
    _plot_es(ax, yrs_a, ya, sa, C_TEAL, "Andalucía vs. controles" if es else "Andalusia vs. controls")
    ax.text(2018.58, 10.9, "Bonif. Don.\n(abr. 2019)" if es else "Gift credit\n(Apr 2019)", color=C_TEAL, fontsize=7.4, fontweight="bold", va="top")
    ax.text(2021.78, 10.9, "Bonif. IP\n(sep. 2022)" if es else "WT credit\n(Sep 2022)", color=C_AMBER, fontsize=7.4, fontweight="bold", va="top")
    ax.set_xticks(range(2017, 2024))
    ax.set_ylim(-1.8, 11.4)
    ax.set_title("B. Andalucía: Sucesiones (18), Donaciones (19) e IP (22)" if es else "B. Andalusia: Inheritance (18), Gifts (19), Wealth Tax (22)")

    # C: Castilla y León 2021 y Comunidad Valenciana 2023
    ax = axs[1, 0]
    kl, yl, sl = _es_series(r_des, {"especificacion": "foco_CYL21_puro"})
    kv, yv, sv = _es_series(r_des, {"especificacion": "foco_VAL23_puro"})
    ax.axhline(0.0, color="#444444", lw=0.85)
    ax.axvline(-0.5, color=C_RED, ls="--", lw=1.0)
    _plot_es(ax, kl, yl, sl, C_NAVY, "Castilla y León (mayo 2021)" if es else "Castile & León (May 2021)", "o", "-", -0.06)
    _plot_es(ax, kv, yv, sv, C_GREEN, "C. Valenciana (mayo 2023)" if es else "Valencia (May 2023)", "s", "--", +0.06)
    ax.set_xticks(range(-4, 4))
    ax.set_xlabel("Años relativos al recorte de Donaciones (k)" if es else "Event time relative to gift-tax cut (k)")
    ax.set_ylabel("Cambio en donación G I–II (pp)" if es else "Change in G I–II gifting (pp)")
    ax.set_title("C. Recortes puros recientes: CYL 2021 y VAL 2023" if es else "C. Recent pure cuts: Castile & León 2021 and Valencia 2023")
    ax.legend(frameon=False, fontsize=7.5, loc="upper left")

    # D: Cataluña mayo 2020 (subida solo Sucesiones, Donaciones sin cambios)
    ax = axs[1, 1]
    k5, y5, s5 = _es_series(r_des, {"especificacion": "foco_CAT20_subida_suc_en_don"})
    k1m, y1m, s1m = _es_series(r_des, {"especificacion": "foco_CAT20_subida_suc_1M"})
    ax.axhline(0.0, color="#444444", lw=0.85)
    ax.axvline(-0.5, color=C_RED, ls="--", lw=1.0)
    _plot_es(ax, k5, y5, s5, C_SLATE, "≥ 500k € (POST −0,06 pp)" if es else "≥ €500k (POST −0.06 pp)", "o", "-", -0.07)
    _plot_es(ax, k1m, y1m, s1m, C_RED, "≥ 1 M€ (POST +0,36 pp)" if es else "≥ €1M (POST +0.36 pp)", "s", "--", +0.07)
    ax.set_xticks(range(-3, 5))
    ax.set_ylim(-3.0, 5.0)
    ax.set_xlabel("Años relativos a la subida de Sucesiones (k)" if es else "Event time relative to inheritance hike (k)")
    ax.set_title("D. Cataluña 2020: subida solo en Sucesiones (Donaciones fijas)" if es else "D. Catalonia 2020: inheritance-only hike (gift tax unchanged)")
    ax.legend(frameon=False, fontsize=7.5, loc="upper left")

    fig.tight_layout(h_pad=1.8, w_pad=1.8)
    fig.savefig(out / "fig3_reformas_simetricas_canarias_and_cyl.png", bbox_inches="tight")
    plt.close(fig)

    # ===================================================================== FIG 4: Arbitraje por donatario + Espejo real
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(10.6, 4.1))

    # Panel A: Arbitraje por residencia del donatario
    arb_items = [
        ("≥500k€: hijo en CCAA baja" if es else "≥€500k: child in low-tax",
         _find(r_dar, especificacion="C1_alto_don_G12_500k", variable="hijo_en_ccaa_bajo_don"), "coef_pp", "se_pp", C_NAVY),
        ("≥500k€: placebo otra alta" if es else "≥€500k: placebo other high-tax",
         _find(r_dar, especificacion="C1_alto_don_G12_500k", variable="hijo_en_otra_ccaa_alta_placebo"), "coef_pp", "se_pp", C_SLATE),
        ("≥1M€: hijo en CCAA baja" if es else "≥€1M: child in low-tax",
         _find(r_dar, especificacion="C1_alto_don_G12_1M", variable="hijo_en_ccaa_bajo_don"), "coef_pp", "se_pp", C_TEAL),
        ("≥1M€: placebo otra alta" if es else "≥€1M: placebo other high-tax",
         _find(r_dar, especificacion="C1_alto_don_G12_1M", variable="hijo_en_otra_ccaa_alta_placebo"), "coef_pp", "se_pp", C_SLATE),
        ("Grafo pre-2019 (20–24, ≥500k€)" if es else "Pre-2019 graph (20–24, ≥€500k)",
         _find(r_t1, bloque="T3_Arbitraje_Pre19", estrato="G12_500k_pre19graph_20_24", prueba="hijo_bajo_vs_misma_WCB"), "coef", "se_cl", C_GREEN),
        ("FE indiv. (+10 pp ahorro)" if es else "Indiv. FE (+10 pp saving)",
         _find(r_dar, especificacion="C2_dinamico_FE_G12_500k"), "coef_pp", "se_pp", C_AMBER),
        ("Placebo colaterales (G III–IV)" if es else "Collateral placebo (G III–IV)",
         _find(r_dar, especificacion="C1_alto_don_G34_placebo", variable="hijo_en_ccaa_bajo_don"), "coef_pp", "se_pp", C_RED),
    ]
    ya_ = np.arange(len(arb_items))[::-1]
    ax1.axvline(0.0, color="#444444", lw=0.9)
    for i, (lbl, row, ck, sk, col) in enumerate(arb_items):
        if row is None:
            continue
        c = float(row[ck]); se = float(row[sk])
        ax1.errorbar(c, ya_[i], xerr=1.96 * se, fmt="o", color=col, ms=5.3, elinewidth=1.4, capsize=3.0)
        ax1.text(c, ya_[i] + 0.22, f"{c:+.2f} pp", ha="center", va="bottom", fontsize=7.4, fontweight="bold", color=col)
    ax1.set_yticks(ya_)
    ax1.set_yticklabels([a[0] for a in arb_items], fontsize=7.6)
    ax1.set_xlabel("Prima en probabilidad anual de donar (pp, IC 95 %)" if es else "Annual gift probability premium (pp, 95% CI)")
    ax1.set_title("A. Arbitraje por residencia del hijo (art. 28.1.2.º)" if es else "A. Donee-residence tax arbitrage (Art. 28.1.2.º)")
    ax1.set_ylim(-0.6, len(arb_items) - 0.25)

    # Panel B: Espejo patrimonial real alrededor de la primera donación G I-II
    kd_f, yd_f, sd_f = _es_series(r_rip, {"especificacion": "es_donante_60p_500k", "variable": "log_w_fin"}, "coef", "se")
    kd_i, yd_i, sd_i = _es_series(r_rip, {"especificacion": "es_donante_60p_500k", "variable": "log_w_inm"}, "coef", "se")
    kr_f, yr_f, sr_f = _es_series(r_rip, {"especificacion": "es_receptor_don_rica", "variable": "log_w_fin"}, "coef", "se")
    kr_t, yr_t, sr_t = _es_series(r_rip, {"especificacion": "es_receptor_don_rica", "variable": "log_w_pat5"}, "coef", "se")

    ax2.axhline(0.0, color="#444444", lw=0.85)
    ax2.axvline(-0.5, color=C_RED, ls="--", lw=1.0)
    _plot_es(ax2, kr_t, yr_t, sr_t, C_GREEN, "Hijo receptor: patrimonio total (log)" if es else "Linked child: total wealth (log)", "s", "-", -0.06)
    _plot_es(ax2, kr_f, yr_f, sr_f, C_TEAL, "Hijo receptor: activos financieros (log)" if es else "Linked child: financial wealth (log)", "^", "--", +0.06)
    _plot_es(ax2, kd_f, yd_f, sd_f, C_NAVY, "Donante 60+: activos financieros (log)" if es else "Donor 60+: financial wealth (log)", "o", "-", -0.06)
    _plot_es(ax2, kd_i, yd_i, sd_i, C_RED, "Donante 60+: inmuebles (log)" if es else "Donor 60+: real estate (log)", "D", ":", +0.06)
    ax2.set_xticks(range(-2, 3))
    ax2.set_ylim(-0.20, 0.90)
    ax2.set_xlabel("Años relativos a la primera donación G I–II (k)" if es else "Event time relative to first G I–II gift (k)")
    ax2.set_ylabel("Cambio logarítmico respecto a k = −1" if es else "Log change relative to k = −1")
    ax2.set_title("B. Espejo patrimonial real: donante vs. hijo receptor" if es else "B. Real wealth mirror: donor vs. linked child")
    ax2.legend(frameon=False, fontsize=7.1, loc="upper left")

    fig.tight_layout(w_pad=2.0)
    fig.savefig(out / "fig4_arbitraje_donatario_y_espejo.png", bbox_inches="tight")
    plt.close(fig)

    # ===================================================================== FIG 5: Spillover IP + Contabilidad
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(10.6, 4.1))

    k_bi, y_bi, s_bi = _es_series(r_ddd, {"especificacion": "DDD_IP_60vs55_unw", "variable": "log_bi_m714"}, "coef", "se_ind")
    k_wf, y_wf, s_wf = _es_series(r_rip, {"especificacion": "spillover_IP_60p_coh_e2", "variable": "log_w_fin"}, "coef", "se")
    k_ip, y_ip, s_ip = _es_series(r_rip, {"especificacion": "spillover_IP_60p_coh_e2", "variable": "log_cuota_ip"}, "coef", "se")
    k_pl, y_pl, s_pl = _es_series(r_rip, {"especificacion": "placebo_IP_lt55_unw", "variable": "log_bi_m714"}, "coef", "se")

    ax1.axhline(0.0, color="#444444", lw=0.85)
    ax1.axvline(-0.5, color=C_RED, ls="--", lw=1.0)
    _plot_es(ax1, k_wf, 100.0 * y_wf, 100.0 * s_wf, C_TEAL,
             "60+: riqueza financiera terceros (DD)" if es else "Age 60+: third-party financial wealth (DD)", "s", "-", -0.09)
    _plot_es(ax1, k_bi, 100.0 * y_bi, 100.0 * s_bi, C_NAVY,
             "DDD (60+ vs <55): base imponible IP" if es else "DDD (60+ vs <55): Wealth Tax base", "o", "-", +0.0)
    _plot_es(ax1, k_ip, 100.0 * y_ip, 100.0 * s_ip, C_AMBER,
             "60+: cuota ingresada IP (DD)" if es else "Age 60+: actual Wealth Tax due (DD)", "D", "--", +0.09)
    _plot_es(ax1, k_pl, 100.0 * y_pl, 100.0 * s_pl, C_SLATE,
             "Placebo edad (<55): base imponible IP" if es else "Age placebo (<55): Wealth Tax base", "^", ":", 0.0, mfc="white")
    ax1.set_xticks(range(-2, 4))
    ax1.set_ylim(-18.0, 14.0)
    ax1.set_xlabel("Años relativos a la bonificación de Donaciones (k)" if es else "Event time relative to gift-tax abolition (k)")
    ax1.set_ylabel("Cambio logarítmico (× 100, IC 95 %)" if es else "Log change (× 100, 95% CI)")
    ax1.set_title("A. Externalidad cruzada Donaciones → IP (60+ vs. <55)" if es else "A. Cross-tax spillover: Gift cuts → Wealth Tax (60+ vs. <55)")
    ax1.legend(frameon=False, fontsize=7.0, loc="lower left")

    # Panel B: Contabilidad fiscal (pérdida anual recurrente de IP en M€/año y % del IP total)
    cc_ord = [
        ("AND_2018", "Andalucía" if es else "Andalusia"),
        ("CYL_2020", "Castilla y León" if es else "Castile & León"),
        ("MUR_2017", "Murcia"),
        ("CNT_2018", "Cantabria"),
    ]
    perd = [abs(float(_find(r_cnt, bloque="ip_pre_reforma_ccaa", grupo=g, medida="erosion_ip_estimada_meur")["valor"])) for g, _ in cc_ord]
    tot_r = [float(_find(r_cnt, bloque="ip_pre_reforma_ccaa", grupo=g, medida="ip_total_meur")["valor"]) for g, _ in cc_ord]
    tot_exact = abs(float(_find(r_cnt, bloque="resumen_externalidad_ip", medida="erosion_ip_4ccaa_meur")["valor"]))
    pct_t = [100.0 * p / t for p, t in zip(perd, tot_r)]
    lbls_b = [l for _, l in cc_ord] + ["Total\n(4 CCAA)" if es else "Total\n(4 regions)"]
    vals_b = perd + [tot_exact]
    pcts_b = pct_t + [100.0 * tot_exact / sum(tot_r)]
    cols_b = [C_TEAL, C_TEAL, C_TEAL, C_TEAL, C_RED]
    xc = np.arange(len(vals_b))
    ax2.bar(xc, vals_b, width=0.58, color=cols_b, alpha=0.90)
    for i, (v, pc) in enumerate(zip(vals_b, pcts_b)):
        ax2.text(i, v + 0.18, f"−{v:.2f} M€\n({pc:.1f}% IP)" if es else f"−€{v:.2f}M\n({pc:.1f}% WT)",
                 ha="center", va="bottom", fontsize=7.4, fontweight="bold", color=C_NAVY if i < 4 else C_RED)
    ax2.set_xticks(xc)
    ax2.set_xticklabels(lbls_b, fontsize=8.0)
    ax2.set_ylim(0, max(vals_b) * 1.28)
    ax2.set_ylabel("Pérdida anual recurrente en IP (M€/año)" if es else "Recurring annual Wealth Tax loss (€M/year)")
    ax2.set_title("B. Erosión permanente del IP al bonificar Donaciones" if es else "B. Permanent Wealth Tax erosion from gift-tax cuts")

    fig.tight_layout(w_pad=2.0)
    fig.savefig(out / "fig5_spillover_ip_y_contabilidad.png", bbox_inches="tight")
    plt.close(fig)

    print(f"OK 5 figuras 300 ppp generadas en {out.relative_to(RAIZ)}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--idioma", choices=("en", "es", "ambos"), default="ambos")
    args = ap.parse_args()
    langs = ("en", "es") if args.idioma == "ambos" else (args.idioma,)
    for lg in langs:
        generar_figuras(lg)


if __name__ == "__main__":
    main()
