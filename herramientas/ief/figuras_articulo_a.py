"""Figuras event-study y descomposición de fugas del Artículo A (L3, microdatos IEF 2016-2023).

Lee exclusivamente los CSV agregados (N >= 20) en datos/:
  - datos/articulo_a_event_study.csv
  - datos/articulo_a_mecanismos.csv
  - datos/articulo_a_movilidad_pooled.csv
  - datos/articulo_a_elasticidad_fugas.csv
  - datos/articulo_a_fugas_limpias.csv

Genera 4 figuras a 300 ppp en español y/o inglés:
  docs/movilidad_elusion/figuras/es/fig1_base_y_pat5.png ... fig4_movilidad_y_fugas.png
  docs/movilidad_elusion/figuras/en/fig1_base_y_pat5.png ... fig4_movilidad_y_fugas.png

Uso:
  python herramientas/ief/figuras_articulo_a.py --idioma ambos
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
OUT_BASE = RAIZ / "docs" / "movilidad_elusion" / "figuras"

plt.rcParams.update({
    "font.family": "DejaVu Sans",
    "font.size": 8.8,
    "axes.titlesize": 9.5,
    "axes.titleweight": "bold",
    "axes.spines.top": False,
    "axes.spines.right": False,
    "axes.grid": True,
    "grid.color": "#e2e6ea",
    "grid.linewidth": 0.6,
    "figure.dpi": 300,
    "savefig.dpi": 300,
})

C_NAVY = "#172b4d"
C_TEAL = "#0c7b7b"
C_AMBER = "#c27803"
C_RED = "#b83227"
C_SLATE = "#6b778c"
C_GREEN = "#2d7d46"


def _leer_csv(nombre: str) -> list[dict]:
    with (DATOS / nombre).open(encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def _serie_evento(rows: list[dict], filt: dict, col_y: str = "coef", col_se: str = "se",
                  col_a: str = "anio_evento", ref_anio: int = 2021):
    pts = {}
    pre_p = None
    for r in rows:
        if all(str(r.get(k, "")) == str(v) for k, v in filt.items()):
            a = int(r[col_a])
            pts[a] = (float(r[col_y]), float(r[col_se]))
            if r.get("pre_p"):
                pre_p = float(r["pre_p"])
    pts[ref_anio] = (0.0, 0.0)
    anios = sorted(pts)
    ys = np.array([pts[a][0] for a in anios])
    ses = np.array([pts[a][1] for a in anios])
    return np.array(anios), ys, ses, pre_p


def _plot_es(ax, anios, ys, ses, color, label, marker="o", ls="-", offset=0.0, mfc=None):
    x = anios + offset
    ax.plot(x, ys, color=color, lw=1.6, ls=ls, zorder=3)
    ax.errorbar(
        x, ys, yerr=1.96 * ses, fmt=marker, color=color,
        mfc=color if mfc is None else mfc, mec=color,
        ms=4.5, elinewidth=1.1, capsize=2.8, label=label, zorder=4,
    )


def _decorar_es(ax, ref_x=2021.5, tag_itsgf=None, abajo=False):
    # Etiqueta de la reforma en la lengua de la figura (sin códigos internos, 01/12/2026).
    # abajo=True la pone al pie de la línea cuando la leyenda ocupa la parte superior.
    if tag_itsgf is None:
        tag_itsgf = TAG_REFORMA
    ax.axhline(0.0, color="#444444", lw=0.85, ls="-", zorder=1)
    ax.axvline(ref_x, color=C_RED, lw=1.0, ls="--", alpha=0.85, zorder=2)
    ymin, ymax = ax.get_ylim()
    if abajo:
        ax.text(ref_x + 0.08, ymin + 0.03 * (ymax - ymin), tag_itsgf,
                color=C_RED, fontsize=7.8, fontweight="bold", va="bottom")
    else:
        ax.text(ref_x + 0.08, ymax - 0.04 * (ymax - ymin), tag_itsgf,
                color=C_RED, fontsize=7.8, fontweight="bold", va="top")


TAG_REFORMA = "ITSGF"


def generar_figuras(idioma: str):
    """Genera las cinco figuras. Desde el 01/12/2026, sin códigos internos (PAR11, 5_Patrimonio,
    2_Renta...) en títulos y leyendas, y en español con punto decimal (regla del proyecto)."""
    global TAG_REFORMA
    es = idioma == "es"
    TAG_REFORMA = "ITSGF" if es else "Solidarity Tax"
    out_dir = OUT_BASE / idioma
    out_dir.mkdir(parents=True, exist_ok=True)

    r_ev = _leer_csv("articulo_a_event_study.csv")
    r_mec = _leer_csv("articulo_a_mecanismos.csv")
    r_mov = _leer_csv("articulo_a_movilidad_pooled.csv")
    r_ela = _leer_csv("articulo_a_elasticidad_fugas.csv")
    r_fug = _leer_csv("articulo_a_fugas_limpias.csv")
    r_c18 = _leer_csv("articulo_a_tier1_cohorte1819.csv")
    r_dos = _leer_csv("articulo_a_tier1_dosis_placebo.csv")
    r_car = _leer_csv("articulo_a_tier1_cartera_m714.csv")

    # ------------------------------------------------------------------ FIG 1: Base imponible vs Patrimonio 3ª parte
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(9.4, 3.6))

    a1, y1, s1, p1 = _serie_evento(r_mec, {"bloque": "B1_Balanceado", "especificacion": "log_bi_m714 (MAD)"})
    a2, y2, s2, p2 = _serie_evento(r_mec, {"bloque": "B1_Balanceado", "especificacion": "log_bi_mas_exentos (MAD)"})
    _plot_es(ax1, a1, 100 * y1, 100 * s1, C_NAVY,
             "Base imponible" if es else "Taxable wealth", marker="o", offset=-0.07)
    _plot_es(ax1, a2, 100 * y2, 100 * s2, C_TEAL,
             "Base + participaciones exentas" if es else "Taxable + exempt business shares", marker="s", ls="--", offset=0.07, mfc="white")
    ax1.set_title("A. Patrimonio declarado, cohorte equilibrada (Madrid)" if es else "A. Reported wealth, balanced cohort (Madrid)")
    ax1.set_ylabel("Triple diferencia (puntos log × 100, IC 95 %)" if es else "Triple difference (log points × 100, 95% CI)")
    ax1.set_xticks(range(2018, 2024))
    ax1.set_ylim(-19, 8)
    _decorar_es(ax1)
    ax1.legend(frameon=False, fontsize=7.8, loc="lower left")

    a3, y3, s3, p3 = _serie_evento(r_c18, {"especificacion": "MAD_UNW", "variable": "log_pat5_fin"})
    a4, y4, s4, p4 = _serie_evento(r_c18, {"especificacion": "3CCAA_UNW", "variable": "log_pat5_fin"})
    _plot_es(ax2, a3, 100 * y3, 100 * s3, C_AMBER,
             "Madrid (cohorte BI 2018–19)" if es else "Madrid (2018–19 wealth cohort)", marker="o", offset=-0.07)
    _plot_es(ax2, a4, 100 * y4, 100 * s4, C_SLATE,
             "Tres CCAA tratadas (cohorte 2018–19)" if es else "Three treated regions (2018–19 cohort)", marker="D", ls="--", offset=0.07, mfc="white")
    ax2.set_title("B. Riqueza financiera declarada por terceros" if es else "B. Third-party financial wealth")
    ax2.set_ylabel("Triple diferencia (puntos log × 100, IC 95 %)" if es else "Triple difference (log points × 100, 95% CI)")
    ax2.set_xticks(range(2019, 2024))
    ax2.set_ylim(-15, 15)
    _decorar_es(ax2)
    ax2.legend(frameon=False, fontsize=7.8, loc="upper left")

    fig.tight_layout()
    fig.savefig(out_dir / "fig1_base_y_pat5.png")
    plt.close(fig)

    # ------------------------------------------------------------------ FIG 2: Tres canales de elusión in situ
    fig, axes = plt.subplots(1, 3, figsize=(11.4, 3.5))

    # Panel A: Empresa familiar (margen extensivo + peso)
    ax = axes[0]
    a1, y1, s1, _ = _serie_evento(r_mec, {"bloque": "B2_EmpFam", "especificacion": "tiene_par13_pct (sin PAR13 en 20)"})
    a2, y2, s2, _ = _serie_evento(r_mec, {"bloque": "B2_EmpFam", "especificacion": "share_emp_fam_pp (sin PAR13 20)"})
    _plot_es(ax, a1, y1, s1, C_NAVY, "Declara participaciones exentas (pp)" if es else "Reports exempt business shares (pp)", marker="o", offset=-0.08)
    _plot_es(ax, a2, y2, s2, C_TEAL, "Peso exento en el patrimonio bruto (pp)" if es else "Exempt share of gross wealth (pp)", marker="s", ls="--", offset=0.08, mfc="white")
    ax.set_title("A. Empresa familiar (sin exentas en 2020)" if es else "A. Family business (none exempt in 2020)")
    ax.set_ylabel("Puntos porcentuales (IC 95 %)" if es else "Percentage points (95% CI)")
    ax.set_xticks(range(2016, 2024))
    ax.tick_params(axis="x", labelsize=7.5)
    ax.set_ylim(-3.5, 11.5)
    _decorar_es(ax, abajo=True)
    ax.legend(frameon=False, fontsize=7.3, loc="upper left")

    # Panel B: Renta capital mobiliario y dividendos en 2_Renta vs placebo ganancias patrimoniales
    ax = axes[1]
    a1, y1, s1, _ = _serie_evento(r_mec, {"bloque": "B4_Limite", "especificacion": "log_m2_capmob (RB/BI < 5%)"})
    a2, y2, s2, _ = _serie_evento(r_ev, {"especificacion": "DDD_MAD_UNW", "variable": "log_m22_dividendos"})
    a3, y3, s3, _ = _serie_evento(r_ev, {"especificacion": "DDD_MAD_2020", "variable": "log_m5_ganancias"})
    _plot_es(ax, a1, y1, s1, C_NAVY, "Capital mobiliario (renta < 5 % del patrim.)" if es else "Capital income (income < 5% of wealth)", marker="o", offset=-0.10)
    _plot_es(ax, a2, y2, s2, C_AMBER, "Dividendos" if es else "Dividends", marker="s", ls="--", offset=0.0)
    _plot_es(ax, a3, y3, s3, C_SLATE, "Ganancias > 1 año (fuera del límite)" if es else "Long-term gains (outside ceiling)", marker="^", ls=":", offset=0.10, mfc="white")
    ax.set_title("B. Rentas del capital en el IRPF" if es else "B. Capital income in the income-tax return")
    ax.set_ylabel("Efecto en log(1 + renta)" if es else "Effect on log(1 + income)")
    ax.set_xticks(range(2016, 2024))
    ax.tick_params(axis="x", labelsize=7.5)
    ax.set_ylim(-1.3, 1.8)
    _decorar_es(ax, abajo=True)
    ax.legend(frameon=False, fontsize=7.1, loc="upper left")

    # Panel C: Donaciones Grupo I-II (99 % bonif) vs Grupo III-IV (placebo)
    ax = axes[2]
    a1, y1, s1, _ = _serie_evento(r_mec, {"bloque": "B3_Donaciones", "especificacion": "dona_G12_hijos (MAD, bonif 99%)"})
    a2, y2, s2, _ = _serie_evento(r_mec, {"bloque": "B3_Donaciones", "especificacion": "dona_G34_colat (MAD, placebo)"})
    _plot_es(ax, a1, y1, s1, C_NAVY, "Hijos o cónyuge (bonificación 99 %)" if es else "Children or spouse (99% credit)", marker="o", offset=-0.08)
    _plot_es(ax, a2, y2, s2, C_SLATE, "Colaterales (placebo)" if es else "Collateral relatives (placebo)", marker="s", ls="--", offset=0.08, mfc="white")
    ax.set_title("C. Donaciones en vida" if es else "C. Gifts")
    ax.set_ylabel("Probabilidad anual de donar (pp)" if es else "Annual gifting probability (pp)")
    ax.set_xticks(range(2016, 2024))
    ax.tick_params(axis="x", labelsize=7.5)
    ax.set_ylim(-4.5, 9.0)
    _decorar_es(ax)
    ax.legend(frameon=False, fontsize=7.2, loc="upper left")

    fig.tight_layout()
    fig.savefig(out_dir / "fig2_canales_elusion.png")
    plt.close(fig)

    # ------------------------------------------------------------------ FIG 3: Elasticidad estructural + Mecanismo límite
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(9.4, 3.6))

    a1, y1, s1, _ = _serie_evento(r_ela, {"bloque": "elasticidad", "especificacion": "eps_net_of_tax_STAT (MAD+12ctrl, bal18)"},
                                  col_y="valor", col_se="se", col_a="anio")
    a2, y2, s2, _ = _serie_evento(r_ela, {"bloque": "elasticidad", "especificacion": "eps_net_of_tax_STAT (15 CCAA, unw)"},
                                  col_y="valor", col_se="se", col_a="anio")
    m2 = a2 >= 2018
    _plot_es(ax1, a1, y1, s1, C_NAVY, "Madrid y 12 de control (equilibrada)" if es else "Madrid and 12 controls (balanced)", marker="o", offset=-0.08)
    _plot_es(ax1, a2[m2], y2[m2], s2[m2], C_TEAL, "Las 15 CCAA de régimen común" if es else "All 15 common-regime regions", marker="s", ls="--", offset=0.08, mfc="white")
    ax1.set_title("A. Elasticidad de la base respecto a 1 − τ" if es else "A. Elasticity of taxable wealth to 1 − τ")
    ax1.set_ylabel("Elasticidad (IC 95 %)" if es else "Elasticity (95% CI)")
    ax1.set_xticks(range(2018, 2024))
    ax1.set_ylim(-3.2, 6.0)
    _decorar_es(ax1)
    ax1.legend(frameon=False, fontsize=7.8, loc="upper left")

    a1, y1, s1, _ = _serie_evento(r_mec, {"bloque": "B4_Limite", "especificacion": "log_m22_div (lim_activo_2021=1)"})
    a2, y2, s2, _ = _serie_evento(r_mec, {"bloque": "B4_Limite", "especificacion": "log_m22_div (lim_activo_2021=0)"})
    _plot_es(ax2, a1, y1, s1, C_RED, "En el límite conjunto en 2021" if es else "Ceiling binding in 2021", marker="o", offset=-0.08)
    _plot_es(ax2, a2, y2, s2, C_SLATE, "Fuera del límite en 2021" if es else "Ceiling not binding in 2021", marker="s", ls="--", offset=0.08, mfc="white")
    ax2.set_title("B. Dividendos según el límite conjunto" if es else "B. Dividends by exposure to the joint ceiling")
    ax2.set_ylabel("Efecto en log(1 + dividendos)" if es else "Effect on log(1 + dividends)")
    ax2.set_xticks(range(2016, 2024))
    ax2.set_ylim(-1.4, 1.1)
    _decorar_es(ax2)
    ax2.legend(frameon=False, fontsize=7.8, loc="lower left")

    fig.tight_layout()
    fig.savefig(out_dir / "fig3_limite_y_elasticidad.png")
    plt.close(fig)

    # ------------------------------------------------------------------ FIG 4: Movilidad pooled + Contabilidad de fugas
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(9.6, 3.7))

    a1, y1, s1, _ = _serie_evento(r_mov, {"especificacion": "ENT_MAD_vs_15_30", "modelo": "event_ref2021"})
    a2, y2, s2, _ = _serie_evento(r_mov, {"especificacion": "ENT_MAD_AND_vs_15_30", "modelo": "event_ref2021"})
    a3, y3, s3, _ = _serie_evento(r_mov, {"especificacion": "SAL_MAD_vs_15_30", "modelo": "event_ref2021"})
    _plot_es(ax1, a1, y1, s1, C_NAVY, "Entradas a Madrid (desde 12 de control)" if es else "Into Madrid (from 12 controls)", marker="o", offset=-0.10)
    _plot_es(ax1, a2, y2, s2, C_AMBER, "Entradas a Madrid o Andalucía" if es else "Into Madrid or Andalusia", marker="s", ls="--", offset=0.0, mfc="white")
    _plot_es(ax1, a3, y3, s3, C_TEAL, "Salidas de Madrid" if es else "Out of Madrid", marker="^", ls=":", offset=0.10)
    ax1.set_title("A. Cambios de residencia (≥ 3.7 M€ frente a 1.5–3.0 M€)" if es else "A. Moves between regions (≥ €3.7M vs €1.5–3.0M)")
    ax1.set_ylabel("Efecto en la tasa anual (pp, IC 95 %)" if es else "Effect on annual move rate (pp, 95% CI)")
    ax1.set_xticks(range(2017, 2024))
    ax1.set_ylim(-1.15, 1.35)
    _decorar_es(ax1)
    ax1.legend(frameon=False, fontsize=7.4, loc="upper left")

    # Panel B: Descomposición de fugas recaudatorias (% del efecto mecánico) en 2022 y 2023 (MAD y 3 CCAA)
    def _val_fug(reg, anio, comp):
        for r in r_fug:
            if r["enfoque"] == "DDD_parametrico" and r["region"] == reg and int(r["anio"]) == anio and r["componente"] == comp:
                return abs(float(r["pct_mecanico"]))
        return 0.0

    etiquetas = [
        ("Madrid\n2022" if es else "Madrid\n2022"),
        ("Madrid\n2023" if es else "Madrid\n2023"),
        ("Tres CCAA\n2022" if es else "Three regions\n2022"),
        ("Tres CCAA\n2023" if es else "Three regions\n2023"),
    ]
    pares = [("MAD", 2022), ("MAD", 2023), ("TRAT_3", 2022), ("TRAT_3", 2023)]
    v_emp = np.array([_val_fug(reg, a, "fuga_emp_fam") for reg, a in pares])
    v_don = np.array([_val_fug(reg, a, "fuga_donac_otros") for reg, a in pares])
    v_ren = np.array([_val_fug(reg, a, "fuga_compresion_renta") for reg, a in pares])
    v_tot = v_emp + v_don + v_ren
    xs = np.arange(len(etiquetas))
    w_bar = 0.54

    ax2.bar(xs, v_emp, width=w_bar, color=C_NAVY, label="Exención de empresa familiar" if es else "Family-business exemption")
    ax2.bar(xs, v_don, width=w_bar, bottom=v_emp, color=C_AMBER, label="Donaciones y resto de la base" if es else "Gifts and rest of the base")
    ax2.bar(xs, v_ren, width=w_bar, bottom=v_emp + v_don, color=C_RED, label="Rentas del capital (límite conjunto)" if es else "Capital income (joint ceiling)")
    for i, tot in enumerate(v_tot):
        ax2.text(xs[i], tot + 0.5, (f"−{tot:.1f} %" if es else f"−{tot:.1f}%"), ha="center", va="bottom", fontsize=8.2, fontweight="bold", color="#222222")
    ax2.set_xticks(xs)
    ax2.set_xticklabels(etiquetas)
    ax2.set_ylim(0, 26)
    ax2.set_ylabel("Recaudación perdida (% de la mecánica)" if es else "Revenue lost (% of mechanical revenue)")
    ax2.set_title("B. Recaudación perdida por canal" if es else "B. Revenue lost by channel")
    ax2.legend(frameon=False, fontsize=7.5, loc="upper left")

    fig.tight_layout()
    fig.savefig(out_dir / "fig4_movilidad_y_fugas.png")
    plt.close(fig)

    # ------------------------------------------------------------------ FIG 5 (Tier-1): Falsificación/dosis + Frontera PAR11->PAR13
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(9.8, 3.7))

    tramos_ord = [
        ("0_Placebo_22_30_vs_12_20", "Falsificación\n0.0 %" if es else "Falsification\n0.0%"),
        ("1_Tramo_37_60_17pct", "3.7–6.0 M€\n1.7 %" if es else "€3.7–6.0M\n1.7%"),
        ("2_Tramo_60_114_21pct", "6.0–11.4 M€\n2.1 %" if es else "€6.0–11.4M\n2.1%"),
        ("3_Tramo_ge114_35pct", "≥ 11.4 M€\n3.5 %" if es else "≥ €11.4M\n3.5%"),
    ]
    xs = np.arange(len(tramos_ord))
    for anio_d, off, col, mk, mfc, lbl in [
        (2022, -0.10, C_TEAL, "s", "white", "Efecto 2022" if es else "2022 effect"),
        (2023, +0.10, C_NAVY, "o", C_NAVY, "Efecto 2023" if es else "2023 effect"),
    ]:
        ys_d, ses_d = [], []
        for tid, _ in tramos_ord:
            row = next(r for r in r_dos if r["variable"] == "log_bi_m714" and r["tramo"] == tid and int(r["anio_evento"]) == anio_d)
            ys_d.append(100.0 * float(row["coef"]))
            ses_d.append(100.0 * float(row["se"]))
        ax1.errorbar(xs + off, ys_d, yerr=1.96 * np.array(ses_d), fmt=mk, color=col, mfc=mfc,
                     ms=5.2, elinewidth=1.3, capsize=3.2, label=lbl, zorder=4)
    ax1.axhline(0.0, color="#444444", lw=0.85, zorder=1)
    ax1.axvline(0.5, color=C_RED, lw=1.0, ls="--", alpha=0.85, zorder=2)
    ax1.text(0.56, 7.2, "Umbral (3.7 M€)" if es else "Threshold (€3.7M)", color=C_RED, fontsize=7.6, fontweight="bold")
    ax1.set_xticks(xs)
    ax1.set_xticklabels([t[1] for t in tramos_ord])
    ax1.set_ylim(-18, 9)
    ax1.set_ylabel("Efecto en log de la base × 100 (IC 95 %)" if es else "Effect on log taxable wealth × 100 (95% CI)")
    ax1.set_title("A. Falsificación bajo el umbral y respuesta por tramo" if es else "A. Falsification below the threshold and response by bracket")
    ax1.legend(frameon=False, fontsize=7.8, loc="lower left")

    a1, y1, s1, _ = _serie_evento(r_car, {"submuestra": "P11pos_P13cero_2019", "partida": "PAR11_nocot_GRAV_sh"})
    a2, y2, s2, _ = _serie_evento(r_car, {"submuestra": "P11pos_P13cero_2019", "partida": "PAR13_nocot_EXEN_sh"})
    a3, y3, s3, _ = _serie_evento(r_car, {"submuestra": "P11pos_P13cero_2019", "partida": "PAR11_mas_PAR13_sh"})
    _plot_es(ax2, a1, y1, s1, C_RED, "Acciones no cotizadas gravadas (pp)" if es else "Taxable unlisted shares (pp)", marker="o", offset=-0.09)
    _plot_es(ax2, a2, y2, s2, C_GREEN, "Participaciones exentas de empresa familiar (pp)" if es else "Exempt family-business shares (pp)", marker="s", offset=0.0)
    _plot_es(ax2, a3, y3, s3, C_SLATE, "Suma de ambas (pp)" if es else "Sum of both (pp)", marker="D", ls="--", offset=0.09, mfc="white")
    ax2.set_title("B. Acciones no cotizadas de sus titulares en 2019" if es else "B. Unlisted equity of 2019 holders")
    ax2.set_ylabel("Cambio del peso en el patrimonio bruto (pp)" if es else "Change in share of gross wealth (pp)")
    ax2.set_xticks(range(2019, 2024))
    ax2.set_ylim(-6.8, 6.8)
    _decorar_es(ax2)
    ax2.legend(frameon=False, fontsize=7.3, loc="lower left")

    fig.tight_layout()
    fig.savefig(out_dir / "fig5_blindaje_tier1.png")
    plt.close(fig)
    print(f"OK 5 figuras ({idioma}) guardadas en {out_dir}")


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--idioma", choices=("es", "en", "ambos"), default="ambos")
    args = ap.parse_args()
    idiomas = ("es", "en") if args.idioma == "ambos" else (args.idioma,)
    for idi in idiomas:
        generar_figuras(idi)


if __name__ == "__main__":
    main()
