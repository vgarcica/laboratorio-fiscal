"""Figuras y cuadro de validación del artículo (docs/figuras)."""
import csv, sys, statistics as st
sys.path.insert(0, ".")
from collections import defaultdict
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 9, "axes.spines.top": False, "axes.spines.right": False,
                     "axes.grid": True, "grid.color": "#dddddd", "grid.linewidth": .6, "figure.dpi": 200})
from motor import ip as _ip
CC15 = set(_ip.NOMBRES)
R = lambda f: list(csv.DictReader(open(f"datos/{f}", encoding="utf-8")))
OUT = "docs/figuras/"
NOM = dict(MAD="Madrid", CAT="Cataluña", VAL="C. Valenciana", AND="Andalucía", BAL="Baleares", EXT="Extremadura", GAL="Galicia", MUR="Murcia")
COL = dict(MAD="#17212b", CAT="#0c6b6b", VAL="#b8730a", AND="#5b4b9a", BAL="#c0392b", EXT="#2c6fb7", GAL="#8a8f98", MUR="#3f8f4f")

# Figura 1: tipo simulado con límite (IP + ITSGF) a distribución fija de 2012
d = defaultdict(dict)
for r in R("tipo_simulado_ccaa.csv"):
    d[r["ccaa"]][int(r["anio"])] = float(r["tipo_con_limite"])
fig, ax = plt.subplots(figsize=(6.3, 3.3))
for cc in ("MAD", "CAT", "VAL", "AND", "BAL", "EXT"):
    a = sorted(d[cc]); ax.plot(a, [d[cc][x] for x in a], color=COL[cc], lw=1.6, label=NOM[cc])
ax.axvline(2022, color="#999999", lw=.8, ls="--"); ax.text(2022.1, ax.get_ylim()[1] * .95, "ITSGF", fontsize=8, color="#666666")
ax.set_ylabel("Tipo medio simulado (% del patrimonio)"); ax.legend(ncol=3, frameon=False, fontsize=8, loc="upper left", bbox_to_anchor=(0, 1.2))
fig.tight_layout(); fig.savefig(OUT + "fig1_tipo_simulado.png"); plt.close(fig)

# Figura 2: peso de Madrid en IRPF > 601.000 € y en la base imponible del IP
n = defaultdict(dict)
for r in R("movilidad_irpf_panel.csv"):
    n[int(r["anio"])][r["ccaa"]] = float(r["n601"])
bi = defaultdict(dict)
for r in R("ip_ccaa.csv"):
    if r["variable"] == "bi" and r["ccaa"] in CC15:
        bi[int(r["anio"])][r["ccaa"]] = float(r["importe_meur"])
fig, ax = plt.subplots(figsize=(6.3, 3.1))
a1 = sorted(n); ax.plot(a1, [100 * n[a]["MAD"] / sum(n[a].values()) for a in a1], color="#17212b", lw=1.8, label="Declaraciones de IRPF con más de 601.000 €")
a2 = [a for a in sorted(bi) if "MAD" in bi[a] and a >= 2012]; ax.plot(a2, [100 * bi[a]["MAD"] / sum(bi[a].values()) for a in a2], color="#b8730a", lw=1.8, label="Base imponible declarada del IP")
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
ax.scatter([p[0] for p in pts if not p[3]], [p[1] for p in pts if not p[3]], s=18, color="#0c6b6b", zorder=3,
           label="Incluidas en las sumas")
ax.scatter([p[0] for p in pts if p[3]], [p[1] for p in pts if p[3]], s=22, facecolors="none", edgecolors="#0c6b6b",
           linewidths=1.0, zorder=3, label="Excluidas")
ax.legend(frameon=False, fontsize=7, loc="upper left")
for m, o, t, _ in pts:
    if abs(m) > 12: ax.annotate(t, (m, o), textcoords="offset points", xytext=(4, 3), fontsize=7)
ax.set_xlabel("Efecto mecánico (M€)"); ax.set_ylabel("Variación observada neta del crecimiento común (M€)")
fig.tight_layout(); fig.savefig(OUT + "fig3_reformas.png"); plt.close(fig); print("reformas en fig 3:", len(pts), "de ellas excluidas:", sum(p[3] for p in pts))

# Figura 3, versión ancha: a) todas las reformas; b) ampliación sin las dos mayores, con todas las etiquetas
DESPL = {"AND 21": (3, 5), "GAL 19": (-32, 4), "GAL 22": (5, -2), "ARA 23": (5, 3), "MUR 23": (-12, -10),
         "CNT 24": (5, -4), "GAL 13": (-16, 9), "RIO 20": (4, 4), "ARA 15": (-30, 0), "VAL 21": (4, -9),
         "BAL 15": (5, 2), "GAL 23": (5, -3), "VAL 16": (-14, 6), "RIO 15": (5, -9), "ARA 16": (4, -9)}
ETQ = {"RIO 15": "RIO 15 · EXT 23", "EXT 23": None}
fig, (a1, a2) = plt.subplots(1, 2, figsize=(6.6, 3.4), gridspec_kw=dict(width_ratios=[1, 1.25]))
for ax, (lo, hi) in ((a1, (-lim, lim)), (a2, (-30, 45))):
    ax.plot([lo, hi], [lo, hi], color="#999999", lw=.8, ls="--")
    for exc, kw in ((False, dict(s=16, color="#0c6b6b")), (True, dict(s=20, facecolors="none", edgecolors="#0c6b6b", linewidths=1.0))):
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
b1.bar(an, ipv, color="#0c6b6b", width=.6, label="Patrimonio (comunidades)")
b1.bar(an, itv, bottom=ipv, color="#b8730a", width=.6, label="Grandes Fortunas (Estado)")
b1.scatter(list(esp), list(esp.values()), marker="D", s=22, color="#17212b", zorder=3, label="Esperado (efecto mecánico\ny crecimiento común)")
for a, i, t in zip(an, ipv, itv): b1.text(a, max(i + t, esp.get(a, 0)) + 50, f"{i + t:,.0f}".replace(",", "."), ha="center", fontsize=7)
b1.set_ylim(0, 2400); b1.set_axisbelow(True); b2.set_axisbelow(True); b1.set_xticks(an); b1.set_ylabel("M€", fontsize=8); b1.tick_params(labelsize=7)
b1.set_title("a) Las 15 comunidades", fontsize=8.5)
mi = [obs[a]["MAD"][0] for a in an]; mt = [obs[a]["MAD"][1] for a in an]
b2.bar(an, mi, color="#0c6b6b", width=.6); b2.bar(an, mt, bottom=mi, color="#b8730a", width=.6)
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
Z = {(r["fuente"], r["tipo"], r["limite"]): r for r in R("zucman_escenarios.csv") if r["escenario"].startswith("minimo_")}
zv, zs = Z[("micro", "0.02", "vig")], Z[("micro", "0.02", "sin")]
za = next(r for r in R("zucman_escenarios.csv") if r["escenario"] == "armonizacion_minimo_2pc_100M")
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
ax.barh(y, [hoy] * len(barras), color="#0c6b6b", height=.6, label="Recaudación con la norma vigente (simulada; la observada es de 2.104 M€)")
ax.barh(y, [b[1] - b[2] for b in barras], left=hoy, color="#b8730a", height=.6, label="Recaudación adicional: efecto mecánico, con el modelo de este artículo")
_k = [i for i, b in enumerate(barras) if b[2] > 0]
ax.barh([y[i] for i in _k], [barras[i][2] for i in _k], left=[hoy + barras[i][1] - barras[i][2] for i in _k], color="#f3dfb8",
        edgecolor="#b8730a", hatch="////", lw=.8, height=.6,
        label="Impuesto mínimo: 2 % de todo el patrimonio, incluidos los exentos, de los microdatos de la AEAT\n(Alcázar et al., 2026), menos lo que ya se paga de IRPF, IP e ITSGF")
for yy, (t, d, _) in zip(y, barras):
    ax.text(hoy + d + 80, yy, (f"+{d:,.0f}".replace(",", ".") if d else f"{hoy:,.0f}".replace(",", ".")) + " M€", va="center", fontsize=7.5)
ax.set_yticks(y); ax.set_yticklabels([b[0] for b in barras], fontsize=7.5); ax.tick_params(axis="x", labelsize=7)
ax.set_xlim(0, 8700); ax.set_xlabel("M€ (2024)", fontsize=8); ax.set_axisbelow(True)
fig.legend(*ax.get_legend_handles_labels(), loc="lower center", ncol=1, frameon=False, fontsize=6.5)
fig.tight_layout(rect=(0, 0.15, 1, 1)); fig.savefig(OUT + "fig_margen.png"); plt.close(fig)
print("margen 2024:", round(hoy), [round(b[1]) for b in barras], "cotas límite", round(lim_i), round(lim_s))

# Figura 4: Sucesiones, recaudación observada y simulada (escalada)
v = defaultdict(dict)
for r in R("validacion_agregada_isd.csv"):
    v[r["ccaa"]][int(r["anio"])] = (float(r["recaudacion_obs_meur"]), float(r["caja_sim_escalada_meur"]))
fig, axs = plt.subplots(1, 4, figsize=(6.6, 2.1), sharex=True)
for ax, cc in zip(axs, ("CAT", "AND", "VAL", "GAL")):
    a = sorted(v[cc]); ax.plot(a, [v[cc][x][0] for x in a], color="#17212b", lw=1.5, label="Observada"); ax.plot(a, [v[cc][x][1] for x in a], color="#b8730a", lw=1.5, ls="--", label="Simulada")
    ax.set_title(NOM[cc], fontsize=8.5); ax.set_ylim(0); ax.tick_params(labelsize=7); ax.set_xticks([2012, 2017, 2022])
axs[0].set_ylabel("M€"); axs[0].legend(frameon=False, fontsize=7)
fig.tight_layout(); fig.savefig(OUT + "fig4_sucesiones.png"); plt.close(fig)

# Figura 4, modelo v2 (motor.sucesiones_plantilla): recaudación observada y caja simulada de las herencias, sin ajuste
v = defaultdict(dict)
for r in R("serie_isd_v2.csv"):
    v[r["ccaa"]][int(r["anio"])] = (float(r["recaudacion_obs_meur"]), float(r["caja_sim_meur"]))
fig, axs = plt.subplots(1, 4, figsize=(6.6, 2.1), sharex=True)
for ax, cc in zip(axs, ("CAT", "MAD", "AND", "VAL")):
    a = sorted(v[cc]); ax.plot(a, [v[cc][x][0] for x in a], color="#17212b", lw=1.5, label="Observada"); ax.plot(a, [v[cc][x][1] for x in a], color="#b8730a", lw=1.5, ls="--", label="Simulada")
    ax.set_title(NOM[cc], fontsize=8.5); ax.set_ylim(0); ax.tick_params(labelsize=7); ax.set_xticks([2012, 2017, 2022])
axs[0].set_ylabel("M€"); axs[0].legend(frameon=False, fontsize=7)
fig.tight_layout(); fig.savefig(OUT + "fig4_sucesiones_v2.png"); plt.close(fig)

# Cuadro A1: error de la ponderación por año
va = R("validacion_agregada_ip.csv"); print("| Año | CCAA con dato | Error mediano base liquidable (%) | Error mediano cuota (%) | Error máximo cuota (%) |\n|---|---|---|---|---|")
for a in sorted({r["anio"] for r in va}):
    f = [r for r in va if r["anio"] == a]
    e = lambda k: [abs(float(r[k + "_sim"]) / float(r[k + "_obs"]) - 1) * 100 for r in f if float(r[k + "_obs"]) > 1]
    print(f"| {a} | {len(f)} | {st.median(e('bl')):.1f} | {st.median(e('cuota')):.1f} | {max(e('cuota')):.1f} |".replace(".", ","))



_NOM_CORTO = {"AND": "Andalucía", "ARA": "Aragón", "AST": "Asturias", "BAL": "Baleares", "CAN": "Canarias", "CNT": "Cantabria",
              "CYL": "Castilla y León", "CLM": "Castilla-La Mancha", "CAT": "Cataluña", "VAL": "C. Valenciana", "EXT": "Extremadura",
              "GAL": "Galicia", "MAD": "Madrid", "MUR": "Murcia", "RIO": "La Rioja"}
# Figura del apartado 5.3: supresión del límite conjunto por comunidad (2024), con las cotas contables
L = [r for r in R("limite_conjunto_cotas.csv") if r["anio"] == "2024"]
L.sort(key=lambda r: -float(r["delta_central"]))
fig, ax = plt.subplots(figsize=(6.6, 3.4))
x = range(len(L)); v = [float(r["delta_central"]) for r in L]
lo = [float(r["delta_central"]) - float(r["cota_inf"]) for r in L]; hi = [float(r["cota_sup"]) - float(r["delta_central"]) for r in L]
ax.bar(x, v, color="#0c6b6b", width=.65)
ax.errorbar(x, v, yerr=[[max(0, a) for a in lo], [max(0, b) for b in hi]], fmt="none", ecolor="#17212b", lw=.8, capsize=2.5)
for i, val in enumerate(v):
    ax.text(i, val + max(hi[i], 0) + 40, f"{val:,.0f}".replace(",", "."), ha="center", va="bottom", fontsize=6.5)
ax.set_xticks(list(x)); ax.set_xticklabels([_NOM_CORTO.get(r["ccaa"], r["ccaa"]) for r in L], fontsize=6.8, rotation=40, ha="right", rotation_mode="anchor")
ax.set_ylabel("M€ (2024)", fontsize=8); ax.tick_params(axis="y", labelsize=7); ax.set_axisbelow(True)
ax.set_ylim(0, max(a + b for a, b in zip(v, hi)) * 1.12)
fig.tight_layout(); fig.savefig(OUT + "fig_limite_ccaa.png"); plt.close(fig)

# Figura del apartado 5.3: quién paga cada medida, por grupos de riqueza de los adultos (herramientas/quien_paga.js)
Q = R("quien_paga.csv")
MED = [("tarifas_10", "Tarifas +10 %"), ("sin_bonificaciones", "Sin bonificaciones"), ("armonizacion", "Armonización completa"),
       ("sin_limite", "Sin límite conjunto"), ("zucman_2", "Impuesto mínimo del 2 %\ndesde 100 M€"),
       ("sin_limite_y_zucman_2", "Sin límite conjunto e\nimpuesto mínimo del 2 %")]
GR = ["0,01 % más rico", "0,09 % siguiente", "0,9 % siguiente"]
COLG = ["#0c6b6b", "#5aa3a0", "#b9dbd9"]
val = {(r["medida"], r["grupo"]): float(r["meur"]) for r in Q}
fig, (a1, a2) = plt.subplots(1, 2, figsize=(6.6, 3.2), gridspec_kw=dict(width_ratios=[1, 1.55]))
grs = GR + ["99 % restante"]
v = [val[("sin_limite", g)] for g in GR] + [sum(val[("sin_limite", g)] for g in ("9 % siguiente", "40 % siguiente", "50 % más pobre"))]
a1.bar(range(4), v, color=COLG + ["#dddddd"], width=.65)
for i, x_ in enumerate(v):
    a1.text(i, x_ + 40, f"{x_:,.0f}".replace(",", "."), ha="center", fontsize=7)
a1.set_xticks(range(4)); a1.set_xticklabels(["0,01 %", "0,09 %", "0,9 %", "99 %"], fontsize=7)
a1.set_xlabel("Grupo de riqueza (adultos, de más a menos rico)", fontsize=6.8)
a1.set_ylabel("M€ (2024)", fontsize=8); a1.tick_params(axis="y", labelsize=7); a1.set_ylim(0, max(v) * 1.15)
a1.set_title("a) Sin límite conjunto", fontsize=8.5); a1.set_axisbelow(True)
y = list(range(len(MED)))[::-1]
for (m, et), yy in zip(MED, y):
    tot = sum(val[(m, g)] for g in GR + ["9 % siguiente", "40 % siguiente", "50 % más pobre"]); izq = 0
    for g, c in zip(GR, COLG):
        w = 100 * val[(m, g)] / tot if tot else 0
        a2.barh(yy, w, left=izq, color=c, height=.6)
        if w >= 8:
            a2.text(izq + w / 2, yy, f"{w:.0f}", ha="center", va="center", fontsize=6.5, color="white" if c != "#b9dbd9" else "#17212b")
        izq += w
a2.set_yticks(y); a2.set_yticklabels([e for _, e in MED], fontsize=7); a2.set_xlim(0, 100)
a2.set_xlabel("% de la recaudación adicional de cada medida", fontsize=7.5); a2.tick_params(axis="x", labelsize=7)
a2.set_title("b) Reparto de cada medida", fontsize=8.5); a2.set_axisbelow(True)
from matplotlib.patches import Patch
fig.legend([Patch(color=c) for c in COLG], ["0,01 % más rico (unas 4.000 personas)", "0,09 % siguiente (unas 36.000)", "0,9 % siguiente (unas 360.000)"],
           loc="lower center", ncol=3, frameon=False, fontsize=6.5)
fig.tight_layout(rect=(0, 0.08, 1, 1)); fig.savefig(OUT + "fig_quien_paga.png"); plt.close(fig)
print("quién paga (sin límite, M€):", [round(x) for x in v])
