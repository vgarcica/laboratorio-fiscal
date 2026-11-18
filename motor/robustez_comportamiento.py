"""Pruebas de robustez de la parte de comportamiento (decisión b del artículo, apartados 4.4, 5.4, 5.5 y 6).

  python -m motor.robustez_comportamiento

Ninguno de estos supuestos toca el efecto mecánico. Se cambia uno cada vez y se repiten las cifras que cita el borrador:

1. Distribución fija de 2012 en euros reales en lugar de nominales. El tipo simulado de cada año se calcula sobre la
   distribución de 2012 escalada por el IPC de diciembre (INE, `datos/ipc_diciembre.csv`; el IP se devenga el 31/12).
   Afecta al tipo simulado (figura 1) y a las regresiones que lo usan: base del IP (5.5) y declarantes de renta alta
   del IRPF (6). No afecta a la descomposición de reformas (5.4), que usa la distribución del año anterior.
2. Umbral de «reforma»: cambio mecánico de más del 2 %, 5 % (central) o 10 % de la cuota previa. Afecta a las reformas
   de 5.4 (número, compensación y semielasticidad), a la columna del cuadro 2 y a los donantes del control sintético
   de Andalucía (5.5), que excluyen a las comunidades con reforma en 2022-2024.
3. Donantes del control sintético. Central: comunidades sin reformas en 2022-2024 (siete en el apartado 6). Alternativa:
   todas salvo Madrid y Andalucía con series completas. Con k donantes el p-valor por placebos no puede bajar de 1/(k + 1).

Salida: `datos/robustez_comportamiento.csv` (prueba, variante, indicador, valor).
"""
from __future__ import annotations

import csv
import math
import statistics as st

import numpy as np

from . import comportamiento as C
from . import ip
from . import movilidad_irpf as M
from . import ponderar as P
from .extraer_estadisticas import DATOS

CCAA = ip.CCAA_REGIMEN_COMUN
UMBRALES = (0.02, 0.05, 0.10)
CENTRAL = 0.05
EXCLUIDAS = {("AND", 2022), ("GAL", 2022), ("GAL", 2023)}      # las mismas que en motor.comportamiento
PRE = np.array([a <= 2021 for a in C.ANIOS])


def ipc():
    return {int(r["anio"]): float(r["indice"]) for r in csv.DictReader(open(DATOS / "ipc_diciembre.csv", encoding="utf-8"))}


def calibrar_mu(tramos, obs):
    """MU del ITSGF con Madrid 2022, como en motor.comportamiento.main."""
    pr = P.preparar(tramos, obs, 2022, "MAD")
    lo, hi = 1.0, 3.0
    for _ in range(40):
        P.MU = (lo + hi) / 2
        if P.simular(pr["reg"], 2022, pr["n"], pr["pts"], pr["w"])["itsgf"] > P.ITSGF_MAD_2022:
            lo = P.MU
        else:
            hi = P.MU


def tipos(tramos, obs, real=False):
    """{(anio, cc): tipo con límite (%)}. real=True: la distribución de 2012 se escala cada año por el IPC de diciembre."""
    I = ipc()
    out = {}
    for cc in CCAA:
        pr = P.preparar(tramos, obs, C.ANIO_DIST, cc)
        if pr is None:
            continue
        bi_tot = pr["n"] * sum(w * m for w, (_, m, _) in zip(pr["w"], pr["pts"])) / 1e6
        for anio in C.ANIOS:
            k = I[anio] / I[C.ANIO_DIST] if real else 1.0
            pts = [(n, m * k, f) for n, m, f in pr["pts"]]
            s = P.simular(ip.regimen(cc, anio), anio, pr["n"], pts, pr["w"])
            out[(anio, cc)] = 100 * (s["cuota"] + s["itsgf"]) / (bi_tot * k)
    return out


def panel_ip(obs):
    filas = []
    for cc in CCAA:
        for an in C.ANIOS:
            o = obs.get((an, cc), {})
            if "bi" in o:
                n_bi, bi = o["bi"]
                filas.append(dict(anio=an, ccaa=cc, lbi=math.log(bi), ln=math.log(o["bl"][0]), lmedia=math.log(bi / n_bi)))
    return filas


def regresion_base(filas, T):
    """5.5: log(base), log(declarantes) y log(base media) del IP sobre el tipo simulado, todas las CCAA."""
    xs = [r for r in filas if (r["anio"], r["ccaa"]) in T]
    cc_, an_ = np.array([r["ccaa"] for r in xs]), np.array([r["anio"] for r in xs])
    x = np.array([T[(r["anio"], r["ccaa"])] for r in xs])
    return {yv: C.fe_ols(np.array([r[yv] for r in xs]), x, cc_, an_) for yv in ("lbi", "ln", "lmedia")}


def regresion_movilidad(T):
    """6: log(declaraciones del IRPF > 601.000 € y de 150.000-601.000 €) sobre el tipo simulado del IP y el tipo
    máximo autonómico del IRPF, todas las CCAA (como motor.movilidad_irpf)."""
    irpf, _, tirpf = M.cargar()
    out = {}
    for yv, tr in (("n601", "601"), ("n150", "150")):
        xs = []
        for cc in CCAA:
            for a in C.ANIOS:
                d = irpf.get((a, cc), {})
                if "601" in d and (a, cc) in T and tirpf.get((a, cc)) is not None and d.get(tr, (0, 0))[0] > 0:
                    xs.append((a, cc, d[tr][0], T[(a, cc)], tirpf[(a, cc)]))
        y = np.log(np.array([r[2] for r in xs], float))
        X = np.array([[r[3], r[4]] for r in xs], float)
        b, se, p = M.fe_multi(y, X, np.array([r[1] for r in xs]), np.array([r[0] for r in xs]))
        out[yv] = (b[0], se[0], p[0])
    return out


# ------------------------------------------------------------------ 2. umbral de reforma
def descomposicion():
    return [dict(anio=int(r["anio"]), ccaa=r["ccaa"], prev=float(r["cuota_prev_obs"]), obs=float(r["delta_obs"]),
                 mec=float(r["delta_mecanico_ip"]))
            for r in csv.DictReader(open(DATOS / "descomposicion_recaudacion_ip.csv", encoding="utf-8"))]


def reformas(u, desc=None):
    """Reformas con |Δ mecánico| > u × cuota previa, con su resto (observado − mecánico − crecimiento común)."""
    desc = desc or descomposicion()
    out = []
    for an in sorted({d["anio"] for d in desc}):
        xs = [d for d in desc if d["anio"] == an]
        sin = [d["obs"] / d["prev"] for d in xs if d["prev"] > 1 and abs(d["mec"]) < 0.02 * d["prev"]]
        g = float(np.median(sin)) if sin else 0.0
        for d in xs:
            if d["prev"] > 1 and abs(d["mec"]) > u * d["prev"] and (d["ccaa"], an) not in EXCLUIDAS and d["mec"] != 0:
                esp = d["mec"] + g * (d["prev"] + d["mec"])
                out.append(dict(d, esp=esp, resto=round(d["obs"] - esp, 2)))
    return out


def compensacion(u, T, desc=None):
    """Como banda_conductual.compensacion, con umbral u; más la semielasticidad de 5.4 (% por punto de tipo medio)."""
    ev = reformas(u, desc)
    out = {}
    for nombre, signo in (("subidas", 1), ("bajadas", -1)):
        xs = [(d["mec"], d["resto"]) for d in ev if signo * d["mec"] > 0]
        rat = sorted(b / a for a, b in xs)
        q = st.quantiles(rat, n=4)
        from .banda_conductual import bootstrap
        b_lo, b_hi = bootstrap(xs)
        out[nombre] = dict(n=len(xs), mecanico=sum(a for a, _ in xs), agregada=sum(b for _, b in xs) / sum(a for a, _ in xs),
                           q1=q[0], q3=q[2], b_lo=b_lo, b_hi=b_hi, max_mec=max(abs(a) for a, _ in xs))
    dx, dy = [], []
    for d in ev:
        dt = T[(d["anio"], d["ccaa"])] - T[(d["anio"] - 1, d["ccaa"])]
        e = d["prev"] + d["esp"]
        if abs(dt) > 1e-6 and e > 1:
            dx.append(dt); dy.append(d["resto"] / e)
    dx, dy = np.array(dx), np.array(dy)
    out["semielasticidad"] = float(dx @ dy / (dx @ dx))
    return out


def con_reforma(u, desc=None):
    desc = desc or descomposicion()
    return {d["ccaa"] for d in desc if d["anio"] >= 2022 and d["prev"] > 0 and abs(d["mec"]) > u * d["prev"]}


# ------------------------------------------------------------------ 3. control sintético
def sintetico(Y, trat, don):
    """Brecha (log) por año y p-valor por placebos en el espacio, como en motor.comportamiento."""
    Yn = {c: v - v[0] for c, v in Y.items()}
    _, sint = C.control_sintetico(Yn, trat, don, PRE)
    gap = Yn[trat] - sint
    ratio = math.sqrt((gap[~PRE] ** 2).mean()) / max(1e-9, math.sqrt((gap[PRE] ** 2).mean()))
    ratios = []
    for pl in don:
        _, s2 = C.control_sintetico(Yn, pl, [c for c in don if c != pl], PRE)
        g2 = Yn[pl] - s2
        ratios.append(math.sqrt((g2[~PRE] ** 2).mean()) / max(1e-9, math.sqrt((g2[PRE] ** 2).mean())))
    return gap, (1 + sum(r >= ratio for r in ratios)) / (len(don) + 1)


def donantes_movilidad():
    """Donantes del apartado 6 (motor.movilidad_irpf): sin cambios en el tipo simulado del IP ni en el tipo máximo
    del IRPF en 2022-2024."""
    irpf, tip, tirpf = M.cargar()
    def estable(cc):
        return (max(abs(tip[(a, cc)] - tip[(2021, cc)]) for a in (2022, 2023, 2024)) < 0.05
                and max(abs((tirpf.get((a, cc)) or 0) - (tirpf.get((2021, cc)) or 0)) for a in (2022, 2023, 2024)) < 0.6)
    return [c for c in CCAA if c not in ("MAD", "AND") and estable(c)]


def series_movilidad():
    irpf, _, _ = M.cargar()
    with np.errstate(divide="ignore"):
        return {yv: {cc: np.log(np.array([irpf[(a, cc)]["601"][i] for a in C.ANIOS], float)) for cc in CCAA}
                for yv, i in (("n601", 0), ("bi_ahorro601", 1))}


pct = lambda x: 100 * (math.exp(x) - 1)       # noqa: E731  brecha en log → %


def main():
    tramos, obs = P.cargar()
    calibrar_mu(tramos, obs)
    filas_csv = []
    def anota(prueba, variante, indicador, valor):
        filas_csv.append(dict(prueba=prueba, variante=variante, indicador=indicador, valor=round(float(valor), 4)))

    # 1. euros nominales frente a reales
    print("1. Distribución fija de 2012: euros nominales (central) frente a reales (IPC de diciembre, INE)")
    I = ipc()
    print(f"   IPC dic. 2024 / dic. 2012 = {I[2024] / I[2012]:.3f}")
    Tn, Tr = tipos(tramos, obs), tipos(tramos, obs, real=True)
    filas = panel_ip(obs)
    for nom, T in (("nominal", Tn), ("real", Tr)):
        d24 = {cc: T[(2024, cc)] for cc in CCAA}
        print(f"   {nom:<8} tipo 2024: " + " ".join(f"{cc} {v:.2f}" for cc, v in d24.items()))
        for cc, v in d24.items():
            anota("distribucion", nom, f"tipo_2024_{cc}", v)
        rb = regresion_base(filas, T)
        for yv, (b, se, p) in rb.items():
            print(f"   {nom:<8} 5.5  {yv:<7} {100 * b:+7.1f} % por punto (e.e. {100 * se:.1f}; p = {p:.3f})")
            anota("distribucion", nom, f"base_ip_{yv}_beta", 100 * b); anota("distribucion", nom, f"base_ip_{yv}_p", p)
        rm = regresion_movilidad(T)
        for yv, (b, se, p) in rm.items():
            print(f"   {nom:<8} 6    {yv:<7} {100 * b:+7.1f} % por punto (e.e. {100 * se:.1f}; p = {p:.3f})")
            anota("distribucion", nom, f"movilidad_{yv}_beta", 100 * b); anota("distribucion", nom, f"movilidad_{yv}_p", p)
    dif = max(abs(Tr[k] - Tn[k]) for k in Tn)
    print(f"   mayor diferencia de tipo entre las dos versiones: {dif:.2f} puntos")
    anota("distribucion", "real-nominal", "max_dif_tipo_pp", dif)

    # 2. umbral de reforma
    print("\n2. Umbral de «reforma» (cambio mecánico sobre la cuota previa)")
    desc = descomposicion()
    from .banda_conductual import _sensibilidad
    lo, hi = _sensibilidad(2024, "tipos_+10%")                  # fila «Tarifas +10 %, 2024» del cuadro 2
    for u in UMBRALES:
        c = compensacion(u, Tn, desc)
        s, b = c["subidas"], c["bajadas"]
        tar = (lo * (1 + s["agregada"]), hi * (1 + s["agregada"]), lo * (1 + s["q1"]), hi * (1 + s["q3"]))
        print(f"   {100 * u:>4.0f} %: {s['n']:2d} subidas, compensación {100 * s['agregada']:+.1f} % (cuartiles "
              f"{100 * s['q1']:+.1f} y {100 * s['q3']:+.1f}); {b['n']:2d} bajadas, {100 * b['agregada']:+.1f} %; "
              f"semielasticidad {100 * c['semielasticidad']:+.0f} %; mayor subida {s['max_mec']:.1f} M€; "
              f"tarifas +10 % 2024: +{tar[0]:.0f} a +{tar[1]:.0f} (+{tar[2]:.0f} a +{tar[3]:.0f}); "
              f"comunidades con reforma en 2022-24: {len(con_reforma(u, desc))}")
        v = f"{100 * u:.0f}%"
        for k in ("n", "agregada", "q1", "q3", "b_lo", "b_hi", "max_mec"):
            anota("umbral", v, f"subidas_{k}", s[k])
        for k in ("n", "agregada"):
            anota("umbral", v, f"bajadas_{k}", b[k])
        anota("umbral", v, "semielasticidad", c["semielasticidad"])
        anota("umbral", v, "con_reforma_2022_24", len(con_reforma(u, desc)))

    # 3. donantes
    print("\n3. Donantes del control sintético")
    Y = {yv: {cc: np.array([next(r[yv] for r in filas if r["ccaa"] == cc and r["anio"] == a) for a in C.ANIOS]) for cc in CCAA}
         for yv in ("lbi", "ln", "lmedia")}
    i22 = C.ANIOS.index(2022)
    pools = {f"sin reforma ({100 * u:.0f} %)": [c for c in CCAA if c not in ("AND", "MAD") and c not in con_reforma(u, desc)]
             for u in UMBRALES}
    pools["todas salvo MAD"] = [c for c in CCAA if c not in ("AND", "MAD")]
    for nom, don in pools.items():
        res = {yv: sintetico(Y[yv], "AND", don) for yv in Y}
        print(f"   5.5 AND 2022, {nom}, {len(don)} donantes (p mínimo {1 / (len(don) + 1):.3f}): " +
              "; ".join(f"{yv} {pct(g[i22]):+.0f} % (p = {p:.3f})" for yv, (g, p) in res.items()))
        for yv, (g, p) in res.items():
            anota("donantes_5.5", nom, f"AND_{yv}_2022_pct", pct(g[i22])); anota("donantes_5.5", nom, f"AND_{yv}_p", p)
        anota("donantes_5.5", nom, "k", len(don))
    S = series_movilidad()
    # en la alternativa amplia se quitan las comunidades con algún año sin declaraciones de más de 601.000 € (log de 0)
    finitas = [c for c in CCAA if all(np.isfinite(S[yv][c]).all() for yv in S)]
    print("   sin series completas en el apartado 6: " + ", ".join(c for c in CCAA if c not in finitas))
    pools6 = {"sin cambios (central)": donantes_movilidad(),
              "todas salvo MAD y AND": [c for c in finitas if c not in ("MAD", "AND")]}
    for nom, don in pools6.items():
        for trat in ("MAD", "AND"):
            res = {yv: sintetico(S[yv], trat, don) for yv in S}
            print(f"   6   {trat} 2022-24, {nom}, {len(don)} donantes (p mínimo {1 / (len(don) + 1):.3f}): " +
                  "; ".join(f"{yv} {pct(g[~PRE].mean()):+.0f} % (p = {p:.3f})" for yv, (g, p) in res.items()))
            for yv, (g, p) in res.items():
                anota("donantes_6", nom, f"{trat}_{yv}_pct", pct(g[~PRE].mean())); anota("donantes_6", nom, f"{trat}_{yv}_p", p)
        anota("donantes_6", nom, "k", len(don))

    with open(DATOS / "robustez_comportamiento.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(filas_csv[0]), lineterminator="\n")
        w.writeheader()
        w.writerows(filas_csv)
    print("\nDetalle: datos/robustez_comportamiento.csv")


if __name__ == "__main__":
    main()
