"""Figuras y cuadro de validación del artículo (docs/figuras).

Cuatro modos (estilo × modelo):
  python herramientas/figuras_articulo.py                                # color + legacy (por defecto), docs/figuras/
  python herramientas/figuras_articulo.py --estilo gris                  # gris 300 ppp + legacy, docs/figuras/gris/
  python herramientas/figuras_articulo.py --modelo ief                   # color + microdatos IEF -> docs/figuras/fig_ip_*_ief.png
  python herramientas/figuras_articulo.py --estilo gris --modelo ief     # gris 300 ppp + IEF -> docs/figuras/gris/fig_ip_*_ief.png

En gris, las series se distinguen sin color: tramas en las barras, estilos de línea y marcadores en las líneas, y los
marcadores huecos de las reformas excluidas. El modo --modelo ief no sobrescribe ninguna figura legacy: escribe solo
fig_ip_margen_ief.png y fig_ip_quien_paga_ief.png desde datos/zucman_escenarios_ief.csv y datos/quien_paga_ief.csv.
"""
import argparse, csv, os, sys, statistics as st
sys.path.insert(0, ".")
from collections import defaultdict
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 9, "axes.spines.top": False, "axes.spines.right": False,
                     "axes.grid": True, "grid.color": "#dddddd", "grid.linewidth": .6, "figure.dpi": 200})
from motor import ip as _ip
sys.path.insert(0, "herramientas")
from formato_cuadros import agrupar as _agrupar   # punto decimal; millares sin separador (4 cifras) o con espacio duro
_n = lambda x: _agrupar(f"{abs(x):.0f}") if x >= 0 else "−" + _agrupar(f"{abs(x):.0f}")   # noqa: E731
CC15 = set(_ip.NOMBRES)
R = lambda f: list(csv.DictReader(open(f"datos/{f}", encoding="utf-8")))
_ap = argparse.ArgumentParser()
_ap.add_argument("--estilo", choices=("color", "gris"), default="color")
_ap.add_argument("--modelo", choices=("legacy", "ief"), default="legacy")
_args = _ap.parse_args()
GRIS = _args.estilo == "gris"
IEF = _args.modelo == "ief"
OUT = "docs/figuras/gris/" if GRIS else "docs/figuras/"
if GRIS:
    os.makedirs(OUT, exist_ok=True); plt.rcParams["savefig.dpi"] = 300
G = lambda color, gris: gris if GRIS else color   # noqa: E731  (estilo de cada elemento: color o gris)
# Figura 1 en gris: (tono, línea, marcador) por comunidad
LIN_G = dict(MAD=("#000000", "-", None), CAT=("#000000", "--", None), VAL=("#555555", "-", "o"), AND=("#555555", ":", "s"),
             BAL=("#8c8c8c", "-", "^"), EXT=("#8c8c8c", "--", "D"))
NOM = dict(MAD="Madrid", CAT="Cataluña", VAL="C. Valenciana", AND="Andalucía", BAL="Baleares", EXT="Extremadura", GAL="Galicia", MUR="Murcia")
COL = dict(MAD="#17212b", CAT="#0c6b6b", VAL="#b8730a", AND="#5b4b9a", BAL="#c0392b", EXT="#2c6fb7", GAL="#8a8f98", MUR="#3f8f4f")

# Figuras 1–3 y 5.2 (no cambian con el modo IEF; en --modelo ief se omiten para no tocar las figuras legacy)
if not IEF:
    # Figura 1: tipo simulado con límite (IP + ITSGF) a distribución fija de 2012
    d = defaultdict(dict)
    for r in R("tipo_simulado_ccaa.csv"):
        d[r["ccaa"]][int(r["anio"])] = float(r["tipo_con_limite"])
    fig, ax = plt.subplots(figsize=(6.3, 3.3))
    for cc in ("MAD", "CAT", "VAL", "AND", "BAL", "EXT"):
        a = sorted(d[cc])
        if GRIS:
            t, ls, mk = LIN_G[cc]
            ax.plot(a, [d[cc][x] for x in a], color=t, lw=1.4, ls=ls, marker=mk, ms=3.2, markevery=2, label=NOM[cc])
        else:
            ax.plot(a, [d[cc][x] for x in a], color=COL[cc], lw=1.6, label=NOM[cc])
    ax.axvline(2022, color="#999999", lw=.8, ls="--"); ax.text(2022.1, ax.get_ylim()[1] * .95, "ITSGF", fontsize=8, color="#666666")
    ax.set_ylabel("Tipo medio simulado (% del patrimonio)"); ax.legend(ncol=3, frameon=False, fontsize=8, loc="upper left", bbox_to_anchor=(0, 1.2))
    fig.tight_layout(); fig.savefig(OUT + "fig1_tipo_simulado.png"); plt.close(fig)

    # Figura 2: peso de Madrid en IRPF > 601 000 € y en la base imponible del IP
    n = defaultdict(dict)
    for r in R("movilidad_irpf_panel.csv"):
        n[int(r["anio"])][r["ccaa"]] = float(r["n601"])
    bi = defaultdict(dict)
    for r in R("ip_ccaa.csv"):
        if r["variable"] == "bi" and r["ccaa"] in CC15:
            bi[int(r["anio"])][r["ccaa"]] = float(r["importe_meur"])
    fig, ax = plt.subplots(figsize=(6.3, 3.1))
    a1 = sorted(n); ax.plot(a1, [100 * n[a]["MAD"] / sum(n[a].values()) for a in a1], color=G("#17212b", "#000000"), lw=1.8, label="Declaraciones de IRPF con más de 601 000 €")
    a2 = [a for a in sorted(bi) if "MAD" in bi[a] and a >= 2012]; ax.plot(a2, [100 * bi[a]["MAD"] / sum(bi[a].values()) for a in a2], color=G("#b8730a", "#6e6e6e"), lw=1.8, label="Base imponible declarada del IP",
                                        **(dict(ls="--", marker="o", ms=3.5, mfc="white") if GRIS else {}))
    ax.set_ylabel("Peso de Madrid en las 15 CCAA (%)"); ax.set_ylim(0, 60); ax.legend(frameon=False, fontsize=8, loc="lower left")
    fig.tight_layout(); fig.savefig(OUT + "fig2_peso_madrid.png"); plt.close(fig)
    print("peso MAD IRPF", {a: round(100 * n[a]["MAD"] / sum(n[a].values()), 1) for a in a1})
    print("peso MAD IP", {a: round(100 * bi[a]["MAD"] / sum(bi[a].values()), 1) for a in a2})

    # Figura 3: reformas, efecto mecánico frente a variación observada neta del crecimiento común
    # Las mismas exclusiones que en motor/comportamiento.py: se dibujan con marcador hueco y no entran en las sumas.
    EXCLUIDAS = {("AND", 2022), ("GAL", 2022), ("GAL", 2023)}
    fig, ax = plt.subplots(figsize=(4.6, 4.0)); pts = []
    for r in R("descomposicion_recaudacion_ip.csv"):
        if r["resto"] not in ("", None) and abs(float(r["delta_mecanico_ip"])) > 0:
            m = float(r["delta_mecanico_ip"]); o = m + float(r["resto"])
            pts.append((m, o, r["ccaa"] + " " + r["anio"][2:], (r["ccaa"], int(r["anio"])) in EXCLUIDAS))
    lim = max(abs(v) for p in pts for v in p[:2]) * 1.1
    ax.plot([-lim, lim], [-lim, lim], color="#999999", lw=.8, ls="--")
    ax.scatter([p[0] for p in pts if not p[3]], [p[1] for p in pts if not p[3]], s=18, color=G("#0c6b6b", "#000000"), zorder=3,
               label="Incluidas en las sumas")
    ax.scatter([p[0] for p in pts if p[3]], [p[1] for p in pts if p[3]], s=22, facecolors="none", edgecolors=G("#0c6b6b", "#000000"),
               linewidths=1.0, zorder=3, label="Excluidas")
    ax.legend(frameon=False, fontsize=7, loc="upper left")
    for m, o, t, _ in pts:
        if abs(m) > 12: ax.annotate(t, (m, o), textcoords="offset points", xytext=(4, 3), fontsize=7)
    ax.set_xlabel("Efecto mecánico (M€)"); ax.set_ylabel("Variación observada neta del crecimiento común (M€)")
    fig.tight_layout(); fig.savefig(OUT + "fig3_reformas.png"); plt.close(fig); print("reformas en fig 3:", len(pts), "de ellas excluidas:", sum(p[3] for p in pts))

    # Figura 3, versión ancha: a) todas las reformas; b) ampliación sin las dos mayores, con todas las etiquetas
    DESPL = {"AND 21": (3, 5), "GAL 19": (-10, -10), "GAL 22": (5, -2), "ARA 23": (5, 3), "MUR 23": (-12, -10),
             "CNT 24": (5, -4), "GAL 13": (-16, 9), "RIO 20": (4, 4), "ARA 15": (-30, 0), "VAL 21": (4, -9),
             "BAL 15": (5, 2), "GAL 23": (-32, 4), "VAL 16": (-14, 6), "RIO 15": (5, -9), "ARA 16": (4, -9)}
    ETQ = {"RIO 15": "RIO 15 · EXT 23", "EXT 23": None}
    fig, (a1, a2) = plt.subplots(1, 2, figsize=(6.6, 3.4), gridspec_kw=dict(width_ratios=[1, 1.25]))
    for ax, (lo, hi) in ((a1, (-lim, lim)), (a2, (-30, 45))):
        ax.plot([lo, hi], [lo, hi], color="#999999", lw=.8, ls="--")
        for exc, kw in ((False, dict(s=16, color=G("#0c6b6b", "#000000"))), (True, dict(s=20, facecolors="none", edgecolors=G("#0c6b6b", "#000000"), linewidths=1.0))):
            q = [p for p in pts if p[3] == exc and lo <= p[0] <= hi and lo <= p[1] <= hi]
            ax.scatter([p[0] for p in q], [p[1] for p in q], zorder=3, label="Excluidas" if exc else "Incluidas en las sumas", **kw)
        ax.set_xlim(lo, hi); ax.set_ylim(lo, hi); ax.tick_params(labelsize=7); ax.set_xlabel("Efecto mecánico (M€)", fontsize=8)
    for m, o, t, _ in pts:
        if abs(m) > 40: a1.annotate(t, (m, o), textcoords="offset points", xytext=(4, 3), fontsize=6.5)
        if -30 <= m <= 45 and -30 <= o <= 45 and abs(m) > 5 and ETQ.get(t, t): a2.annotate(ETQ.get(t, t), (m, o), textcoords="offset points", xytext=DESPL.get(t, (4, 3)), fontsize=6.5)
    a2.add_patch(plt.Rectangle((-30, -30), 75, 75, fill=False, lw=0)); a1.add_patch(plt.Rectangle((-30, -30), 75, 75, fill=False, lw=.7, ls=":", color="#777777"))
    a1.set_ylabel("Variación observada neta del\ncrecimiento común (M€)", fontsize=8); a1.legend(frameon=False, fontsize=6.5, loc="upper left")
    a1.set_title("a) Todas las reformas", fontsize=8.5); a2.set_title("b) Ampliación (recuadro de a)", fontsize=8.5)
    fig.tight_layout(); fig.savefig(OUT + "fig3_reformas_v2.png"); plt.close(fig)

    # Figura propuesta para 5.2: IP + ITSGF en las 15 comunidades frente a lo esperado, y el traspaso de Madrid
    import sys as _s; _s.path.insert(0, "."); from motor import itsgf_agregado as IA
    obs = IA.observado(); _, filas_it, _ = IA.analizar()
    esp = {f["anio"]: f["total_prev"] + f["delta_esperado"] for f in filas_it}
    an = list(IA.ANIOS)
    ipv = [sum(v[0] for v in obs[a].values()) for a in an]; itv = [sum(v[1] for v in obs[a].values()) for a in an]
    fig, (b1, b2) = plt.subplots(1, 2, figsize=(6.6, 3.0), gridspec_kw=dict(width_ratios=[1.3, 1]))
    _ip_kw = dict(color="#0c6b6b") if not GRIS else dict(color="#595959", edgecolor="#000000", lw=.5)
    _it_kw = dict(color="#b8730a") if not GRIS else dict(color="#d9d9d9", edgecolor="#000000", lw=.5, hatch="...")
    b1.bar(an, ipv, width=.6, label="Patrimonio (comunidades)", **_ip_kw)
    b1.bar(an, itv, bottom=ipv, width=.6, label="Grandes Fortunas (Estado)", **_it_kw)
    b1.scatter(list(esp), list(esp.values()), marker="D", s=22, color=G("#17212b", "#000000"), zorder=3, label="Esperado (efecto mecánico\ny crecimiento común)")
    for a, i, t in zip(an, ipv, itv): b1.text(a, max(i + t, esp.get(a, 0)) + 50, _n(i + t), ha="center", fontsize=7)
    b1.set_ylim(0, 2400); b1.set_axisbelow(True); b2.set_axisbelow(True); b1.set_xticks(an); b1.set_ylabel("M€", fontsize=8); b1.tick_params(labelsize=7)
    b1.set_title("a) Las 15 comunidades", fontsize=8.5)
    mi = [obs[a]["MAD"][0] for a in an]; mt = [obs[a]["MAD"][1] for a in an]
    b2.bar(an, mi, width=.6, **_ip_kw); b2.bar(an, mt, bottom=mi, width=.6, **_it_kw)
    b2.set_xticks(an); b2.set_ylim(0, 800); b2.tick_params(labelsize=7); b2.set_title("b) Madrid", fontsize=8.5)
    fig.legend(*b1.get_legend_handles_labels(), loc="lower center", ncol=3, frameon=False, fontsize=7)
    fig.tight_layout(rect=(0, 0.1, 1, 1)); fig.savefig(OUT + "fig_itsgf_agregado.png"); plt.close(fig)

# Figura del margen recaudatorio (2024): IP + ITSGF de las 15 comunidades con la norma vigente y lo que añadirían la
# supresión de las bonificaciones, la armonización completa, la supresión del límite conjunto y ambas (cuadro 2)
A = R("armonizacion_ip.csv"); L = [r for r in R("limite_conjunto_cotas.csv") if r["anio"] == "2024"]
sm = lambda k: sum(float(r[k]) for r in A)                     # noqa: E731
hoy = sm("hoy_ccaa") + sm("hoy_estado")
lim = sum(float(r["delta_central"]) for r in L); lim_i = sum(float(r["cota_inf"]) for r in L); lim_s = sum(float(r["cota_sup"]) for r in L)
# tasa Zucman (herramientas/zucman_cifras.js): mínimo del 2 % desde 100 M€ con el patrimonio de los microdatos de la AEAT
_f_zuc = "zucman_escenarios_ief.csv" if IEF else "zucman_escenarios.csv"
_Zrows = R(_f_zuc)
Z = {(r["fuente"], r["tipo"], r["limite"]): r for r in _Zrows if r["escenario"].startswith("minimo_")}
zv, zs = Z[("micro", "0.02", "vig")], Z[("micro", "0.02", "sin")]
za = next(r for r in _Zrows if r["escenario"] == "armonizacion_minimo_2pc_100M")
arm = sm("arm_ccaa") + sm("arm_estado") - hoy
# (etiqueta, efecto total, parte del impuesto mínimo): de menor a mayor efecto, la mayor abajo. Sin bandas: las
# combinaciones no tienen intervalo propio; los de la supresión del límite y del mínimo solo están en el texto.
barras = [("Norma vigente", 0, 0),
          ("Sin bonificaciones", sm("sinbon_ccaa") + sm("sinbon_estado") - hoy, 0),
          ("Armonización completa\n(tarifa y mínimo estatales\ncomo suelo, sin bonificaciones)", arm, 0),
          ("Impuesto mínimo del 2 %\ndesde 100 M€ (Zucman)", float(zv["zucman_meur"]), float(zv["zucman_meur"])),
          ("Sin límite conjunto", lim, 0),
          ("Armonización completa e impuesto\nmínimo del 2 % desde 100 M€", float(za["total_meur"]), float(za["total_meur"]) - arm),
          ("Armonización completa\ny sin límite conjunto", sm("arm_sin_ccaa") + sm("arm_sin_estado") - hoy, 0),
          ("Sin límite conjunto e impuesto\nmínimo del 2 % desde 100 M€", float(zs["total_meur"]), float(zs["total_meur"]) - lim)]
barras.sort(key=lambda b: b[1])
fig, ax = plt.subplots(figsize=(6.6, 4.4))
y = list(range(len(barras)))[::-1]
ax.barh(y, [hoy] * len(barras), height=.6, **(dict(color="#0c6b6b") if not GRIS else dict(color="#595959", edgecolor="#000000", lw=.5)), label="Recaudación con la norma vigente (simulada; la observada es de 2104 M€)")
ax.barh(y, [b[1] - b[2] for b in barras], left=hoy, height=.6, **(dict(color="#b8730a") if not GRIS else dict(color="#bfbfbf", edgecolor="#000000", lw=.5)), label="Recaudación adicional: efecto mecánico, con el modelo de este artículo")
_k = [i for i, b in enumerate(barras) if b[2] > 0]
_etq_z = ("Impuesto mínimo: 2 % de todo el patrimonio (microdatos AEAT, Alcázar et al., 2026), menos IRPF\n"
          "(Panel IEF 2023), IP e ITSGF ya pagados" if IEF else
          "Impuesto mínimo: 2 % de todo el patrimonio, incluidos los exentos, de los microdatos de la AEAT\n"
          "(Alcázar et al., 2026), menos lo que ya se paga de IRPF, IP e ITSGF")
ax.barh([y[i] for i in _k], [barras[i][2] for i in _k], left=[hoy + barras[i][1] - barras[i][2] for i in _k], color=G("#f3dfb8", "#ffffff"),
        edgecolor=G("#b8730a", "#000000"), hatch="////", lw=.8, height=.6, label=_etq_z)
for yy, (t, d, _) in zip(y, barras):
    ax.text(hoy + d + 80, yy, ("+" + _n(d) if d else _n(hoy)) + " M€", va="center", fontsize=7.5)
ax.set_yticks(y); ax.set_yticklabels([b[0] for b in barras], fontsize=7.5); ax.tick_params(axis="x", labelsize=7)
ax.set_xlim(0, 9000 if IEF else 8700); ax.set_xlabel("M€ (2024)", fontsize=8); ax.set_axisbelow(True)
fig.legend(*ax.get_legend_handles_labels(), loc="lower center", ncol=1, frameon=False, fontsize=6.5)
_out_margen = "fig_ip_margen_ief.png" if IEF else "fig_margen.png"
fig.tight_layout(rect=(0, 0.15, 1, 1)); fig.savefig(OUT + _out_margen); plt.close(fig)
print(f"margen 2024 ({_args.modelo}, {_args.estilo} -> {OUT + _out_margen}):", round(hoy), [round(b[1]) for b in barras], "cotas límite", round(lim_i), round(lim_s))

if not IEF:
    # Cuadro A1: error de la ponderación por año
    va = R("validacion_agregada_ip.csv"); print("| Año | CCAA con dato | Error mediano base liquidable (%) | Error mediano cuota (%) | Error máximo cuota (%) |\n|---|---|---|---|---|")
    for a in sorted({r["anio"] for r in va}):
        f = [r for r in va if r["anio"] == a]
        e = lambda k: [abs(float(r[k + "_sim"]) / float(r[k + "_obs"]) - 1) * 100 for r in f if float(r[k + "_obs"]) > 1]
        print(f"| {a} | {len(f)} | {st.median(e('bl')):.1f} | {st.median(e('cuota')):.1f} | {max(e('cuota')):.1f} |")

    _NOM_CORTO = {"AND": "Andalucía", "ARA": "Aragón", "AST": "Asturias", "BAL": "Baleares", "CAN": "Canarias", "CNT": "Cantabria",
                  "CYL": "Castilla y León", "CLM": "Castilla-La Mancha", "CAT": "Cataluña", "VAL": "C. Valenciana", "EXT": "Extremadura",
                  "GAL": "Galicia", "MAD": "Madrid", "MUR": "Murcia", "RIO": "La Rioja"}
    # Figura del apartado 5.3: supresión del límite conjunto por comunidad (2024), con las cotas contables
    L = [r for r in R("limite_conjunto_cotas.csv") if r["anio"] == "2024"]
    L.sort(key=lambda r: -float(r["delta_central"]))
    fig, ax = plt.subplots(figsize=(6.6, 3.4))
    x = range(len(L)); v = [float(r["delta_central"]) for r in L]
    lo = [float(r["delta_central"]) - float(r["cota_inf"]) for r in L]; hi = [float(r["cota_sup"]) - float(r["delta_central"]) for r in L]
    ax.bar(x, v, color=G("#0c6b6b", "#7f7f7f"), width=.65)
    ax.errorbar(x, v, yerr=[[max(0, a) for a in lo], [max(0, b) for b in hi]], fmt="none", ecolor=G("#17212b", "#000000"), lw=.8, capsize=2.5)
    for i, val in enumerate(v):
        ax.text(i, val + max(hi[i], 0) + 40, _n(val), ha="center", va="bottom", fontsize=6.5)
    ax.set_xticks(list(x)); ax.set_xticklabels([_NOM_CORTO.get(r["ccaa"], r["ccaa"]) for r in L], fontsize=6.8, rotation=40, ha="right", rotation_mode="anchor")
    ax.set_ylabel("M€ (2024)", fontsize=8); ax.tick_params(axis="y", labelsize=7); ax.set_axisbelow(True)
    ax.set_ylim(0, max(a + b for a, b in zip(v, hi)) * 1.12)
    fig.tight_layout(); fig.savefig(OUT + "fig_limite_ccaa.png"); plt.close(fig)

# Figura del apartado 5.3: quién paga cada medida, por grupos de riqueza de los adultos (herramientas/quien_paga.js)
Q = R("quien_paga_ief.csv" if IEF else "quien_paga.csv")
MED = [("tarifas_10", "Tarifas +10 %"), ("sin_bonificaciones", "Sin bonificaciones"), ("armonizacion", "Armonización completa"),
       ("sin_limite", "Sin límite conjunto"), ("zucman_2", "Impuesto mínimo del 2 %\ndesde 100 M€"),
       ("sin_limite_y_zucman_2", "Sin límite conjunto e\nimpuesto mínimo del 2 %")]
GR = ["0,01 % más rico", "0,09 % siguiente", "0,9 % siguiente"]
COLG = ["#0c6b6b", "#5aa3a0", "#b9dbd9"] if not GRIS else ["#333333", "#8c8c8c", "#d9d9d9"]
TRAMA = ["", "", ""] if not GRIS else ["", "////", "..."]
_borde = {} if not GRIS else dict(edgecolor="#000000", lw=.5)
val = {(r["medida"], r["grupo"]): float(r["meur"]) for r in Q}
fig, (a1, a2) = plt.subplots(1, 2, figsize=(6.6, 3.2), gridspec_kw=dict(width_ratios=[1, 1.55]))
grs = GR + ["99 % restante"]
v = [val[("sin_limite", g)] for g in GR] + [sum(val[("sin_limite", g)] for g in ("9 % siguiente", "40 % siguiente", "50 % más pobre"))]
_b1 = a1.bar(range(4), v, color=COLG + ["#dddddd"], width=.65, **_borde)
if GRIS:
    for _b, _h in zip(_b1, TRAMA + [""]):
        _b.set_hatch(_h)
for i, x_ in enumerate(v):
    a1.text(i, x_ + 40, _n(x_), ha="center", fontsize=7)
a1.set_xticks(range(4)); a1.set_xticklabels(["0.01 %", "0.09 %", "0.9 %", "99 %"], fontsize=7)
a1.set_xlabel("Grupo de riqueza (adultos, de más a menos rico)", fontsize=6.8)
a1.set_ylabel("M€ (2024)", fontsize=8); a1.tick_params(axis="y", labelsize=7); a1.set_ylim(0, max(v) * 1.15)
a1.set_title("a) Sin límite conjunto", fontsize=8.5); a1.set_axisbelow(True)
y = list(range(len(MED)))[::-1]
for (m, et), yy in zip(MED, y):
    tot = sum(val[(m, g)] for g in GR + ["9 % siguiente", "40 % siguiente", "50 % más pobre"]); izq = 0
    for g, c, h in zip(GR, COLG, TRAMA):
        w = 100 * val[(m, g)] / tot if tot else 0
        a2.barh(yy, w, left=izq, color=c, height=.6, hatch=h or None, **_borde)
        if w >= 8:
            _txt = ("white" if c != "#b9dbd9" else "#17212b") if not GRIS else ("white" if c == "#333333" else "#000000")
            a2.text(izq + w / 2, yy, f"{w:.0f}", ha="center", va="center", fontsize=6.5, color=_txt,
                    **(dict(bbox=dict(boxstyle="square,pad=.15", fc=c, ec="none")) if GRIS and h else {}))
        izq += w
a2.set_yticks(y); a2.set_yticklabels([e for _, e in MED], fontsize=7); a2.set_xlim(0, 100)
a2.set_xlabel("% de la recaudación adicional de cada medida", fontsize=7.5); a2.tick_params(axis="x", labelsize=7)
a2.set_title("b) Reparto de cada medida", fontsize=8.5); a2.set_axisbelow(True)
from matplotlib.patches import Patch
fig.legend([Patch(color=c) if not GRIS else Patch(facecolor=c, hatch=h, edgecolor="#000000", lw=.5) for c, h in zip(COLG, TRAMA)], ["0.01 % más rico (unas 4000 personas)", "0.09 % siguiente (unas 36 000)", "0.9 % siguiente (unas 360 000)"],
           loc="lower center", ncol=3, frameon=False, fontsize=6.5)
_out_qp = "fig_ip_quien_paga_ief.png" if IEF else "fig_quien_paga.png"
fig.tight_layout(rect=(0, 0.08, 1, 1)); fig.savefig(OUT + _out_qp); plt.close(fig)
print(f"quién paga ({_args.modelo}, {_args.estilo} -> {OUT + _out_qp}):", [round(x) for x in v])
