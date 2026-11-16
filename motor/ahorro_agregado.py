"""Agregado del IRPF del ahorro por comunidad: distribución calibrada a la cuota declarada y escenarios de escala.

  python -m motor.ahorro_agregado                 calibra 2024, valida y escribe datos/ahorro_calibracion.csv
  python -m motor.ahorro_agregado --anio 2023

Datos (AEAT, Estadística de los declarantes del IRPF, por tramos de rendimientos e imputaciones y comunidad;
los baja `herramientas/descargar_aeat_irpf_cuotas.py`): base liquidable del ahorro y cuota íntegra del ahorro
(parte estatal y parte autonómica). Este módulo los lee directamente de `fuentes/` y deja la extracción en
`datos/irpf_cuotas_tramos.csv`.

Método, análogo al del Patrimonio. La estadística ordena a los declarantes por su renta total, no por su base
del ahorro: de cada tramo de renta y comunidad se conocen el número de declarantes con base del ahorro, la base
total y la cuota total, pero no cómo se reparte la base dentro del tramo. Como la escala es progresiva, la cuota
de la base media se queda corta. Se supone una lognormal de media igual a la base media observada y se calibra
su dispersión (sigma) para que la escala vigente reproduzca la cuota declarada del tramo. Donde la cuota declarada
es menor que la de la base media (rentas bajas, en las que el mínimo personal cubre parte de la base del ahorro)
no hay dispersión que ajustar: se usa un factor kappa < 1 que se mantiene en los escenarios.

Validación fuera de muestra: se calibran sigma y kappa solo con el total nacional y se predice la cuota de cada
comunidad con sus propios declarantes y bases. Ese error mide cuánto se parece cada comunidad a la forma nacional.
La calibración final usa los datos de cada comunidad y reproduce su cuota por construcción.

Escenarios: una escala nueva [(desde €, tipo total)] se aplica a la misma distribución. Efecto mecánico, sin
respuesta de comportamiento. La base liquidable no cambia (las ganancias patrimoniales son muy sensibles al tipo:
la cifra es un máximo razonable para subidas).
"""
from __future__ import annotations

import argparse
import csv
import html as H
import math
import re
from statistics import NormalDist

from . import irpf
from .extraer_estadisticas import DATOS, FUENTES
from .ip import CCAA_REGIMEN_COMUN

RAIZ_HTML = FUENTES / "irpf_ccaa" / "irpf_ccaa"
TABLAS = ("bl_ahorro", "ci_ahorro_est", "ci_ahorro_aut", "bl_general", "ci_general_est", "ci_general_aut",
          "ci_estatal", "ci_autonomica", "cuota_resultante")
TRAMOS = ["0", "1.5", "6", "12", "21", "30", "60", "150", "601"]       # límite inferior, miles de € de renta
SIGMA_MAX = 4.0
# Cuantiles de la lognormal: malla más fina en la cola, donde la escala progresiva pesa más
_CORTES = ([i / 10 for i in range(10)] + [0.9 + i * 0.018 for i in range(5)] + [0.99 + i * 0.0018 for i in range(5)]
           + [0.999, 0.99925, 0.9995, 0.99975, 1.0])
PESOS = [b - a for a, b in zip(_CORTES, _CORTES[1:])]
Z = [NormalDist().inv_cdf((a + b) / 2) for a, b in zip(_CORTES, _CORTES[1:])]


class FaltanDatos(FileNotFoundError):
    pass


# --------------------------------------------------------------------------- lectura
SECRETO = []        # celdas en secreto estadístico («SE») encontradas al leer: (territorio/tabla, tramo)


def _num(s):
    s = s.strip().replace(".", "").replace(",", ".")
    if s in ("", "-"):
        return 0.0
    try:
        return float(s)
    except ValueError:      # «SE»: secreto estadístico (pocas declaraciones). Se trata como dato ausente
        return float("nan")


def leer_tabla(ruta):
    """{tramo: (declaraciones del tramo, declaraciones con la partida, importe en €)}."""
    h = ruta.read_text(encoding="utf-8", errors="ignore")
    m = re.search(r"<table.*?</table>", h, re.S | re.I)
    out = {}
    for tr in re.findall(r"<tr.*?</tr>", m.group(0) if m else "", re.S | re.I):
        c = [re.sub(r"\s+", " ", H.unescape(re.sub(r"<[^>]+>", "", x))).strip()
             for x in re.findall(r"<t[dh][^>]*>(.*?)</t[dh]>", tr, re.S | re.I)]
        if len(c) < 8:
            continue
        lab = c[0].lower()
        if lab.startswith("negativo"):
            k = "neg"
        elif lab.startswith("mayor"):
            k = "601"
        elif lab.startswith("total"):
            k = "total"
        else:
            mm = re.match(r"\(?\s*([\d.,]+)\s*-", c[0])
            if not mm:
                continue
            k = mm.group(1).replace(",", ".")
        v = [_num(c[1]), _num(c[3]), _num(c[5])]
        if any(x != x for x in v):
            SECRETO.append((f"{ruta.parent.name}/{ruta.stem}", k))
            v = [0.0 if v[0] != v[0] else v[0], 0.0, 0.0]       # el tramo queda sin partida
            out.setdefault("_se", set()).add(k)
        out[k] = (int(v[0]), int(v[1]), v[2])
    return out


ALTOS = ("60", "150", "601")       # tramos que se fusionan si alguno está en secreto estadístico


def fusionar(t):
    """Resuelve el secreto estadístico de un grupo de tablas de un territorio (base y cuotas), en el sitio.

    La AEAT oculta celdas con pocas declaraciones: casi siempre el tramo de más de 601.000 € y, para que no se
    pueda deducir, otro (el de 0 a 1.500 € o el de 150.000 a 601.000 €). El total del territorio sí se publica.
    Regla: si alguna tabla del grupo tiene oculto un tramo alto, todos los tramos altos ocultos (en cualquiera de
    las tablas) se funden en uno, el más alto, cuyo valor es la suma de lo publicado más el resto hasta el total.
    Así la base y las cuotas del tramo fundido se refieren siempre a los mismos declarantes. Los tramos bajos
    ocultos quedan a cero: su importe es ínfimo y va con el resto. Cada tabla guarda en `_resto` lo recuperado por
    diferencia y en `_fusion` los tramos fundidos."""
    se = set().union(*(x.get("_se", set()) for x in t.values()))
    altos = [k for k in ALTOS if k in se]
    for x in t.values():
        se_x, tot = x.get("_se", set()), x.get("total")
        x["_resto"], x["_fusion"] = 0.0, altos
        if not altos or tot is None:
            continue
        conocidos = [k for k in TRAMOS + ["neg"] if k in x and k not in se_x]
        resto_n = max(0, tot[1] - sum(x[k][1] for k in conocidos)) if se_x & set(altos) else 0
        resto_imp = max(0.0, tot[2] - sum(x[k][2] for k in conocidos)) if se_x & set(altos) else 0.0
        vistos = [k for k in altos if k in x and k not in se_x]
        grupo = (sum(x.get(k, (0, 0, 0.0))[0] for k in altos), sum(x[k][1] for k in vistos) + resto_n,
                 sum(x[k][2] for k in vistos) + resto_imp)
        for k in altos:
            x[k] = (x.get(k, (0, 0, 0.0))[0], 0, 0.0)
        x[altos[-1]] = grupo
        x["_resto"], x["_se"] = resto_imp, se_x - set(altos)
    return t


def cargar(anio, tablas=("bl_ahorro", "ci_ahorro_est", "ci_ahorro_aut"), bruto=False):
    """{territorio: {tabla: {tramo: (n, n_partida, importe)}}}. Lanza FaltanDatos si no están descargadas.
    Salvo con `bruto`, el secreto estadístico se resuelve con `fusionar`."""
    d = RAIZ_HTML / str(anio)
    out = {}
    for sub in sorted(d.glob("*")) if d.exists() else []:
        fs = {t: sub / f"{t}_0.html" for t in tablas}
        if all(f.exists() for f in fs.values()):
            out[sub.name] = {t: leer_tabla(f) for t, f in fs.items()}
            if not bruto:
                fusionar(out[sub.name])
    falta = [cc for cc in CCAA_REGIMEN_COMUN if cc not in out]
    if falta:
        raise FaltanDatos(f"IRPF {anio}: faltan las tablas de base liquidable y cuota íntegra del ahorro por tramos de "
                          f"{', '.join(falta)}. Descargar con: python herramientas/descargar_aeat_irpf_cuotas.py --anio {anio}")
    return out


def exportar(anio):
    """Escribe en datos/irpf_cuotas_tramos.csv todas las tablas descargadas de ese ejercicio."""
    todo = cargar(anio, TABLAS, bruto=True)       # tal como se publica: las celdas ocultas quedan vacías
    ruta = DATOS / "irpf_cuotas_tramos.csv"
    previas = []
    if ruta.exists():
        previas = [r for r in csv.DictReader(open(ruta, encoding="utf-8")) if int(r["anio"]) != anio]
    with open(ruta, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["anio", "ccaa", "tabla", "tramo", "liquidaciones", "liquidaciones_partida",
                                          "importe_eur"], lineterminator="\n")
        w.writeheader()
        w.writerows(previas)
        for cc, ts in sorted(todo.items()):
            for t, filas in ts.items():
                for k, v in filas.items():
                    if k.startswith("_"):
                        continue
                    oculto = k in filas.get("_se", ())       # secreto estadístico: celda vacía, no cero
                    w.writerow(dict(anio=anio, ccaa=cc, tabla=t, tramo=k, liquidaciones=v[0],
                                    liquidaciones_partida="" if oculto else v[1], importe_eur="" if oculto else round(v[2])))
    return ruta


# --------------------------------------------------------------------------- distribución dentro del tramo
def puntos_lognormal(media, sigma):
    """[(peso, base)] de una lognormal discretizada con media exactamente `media`."""
    if sigma <= 0 or media <= 0:
        return [(1.0, media)]
    b = [math.exp(sigma * z) for z in Z]
    esc = media / sum(p * x for p, x in zip(PESOS, b))
    return [(p, x * esc) for p, x in zip(PESOS, b)]


def escala_total(anio):
    """Escala total del ahorro (estatal más autonómica) como [(desde, tipo)]."""
    e, a = irpf.escala_ahorro(anio)
    umb = sorted({f[0] for f in e.filas} | {f[0] for f in a.filas})        # 2012-2014: la estatal tiene un tramo más
    return [(u, e.marginal(u) + a.marginal(u)) for u in umb]


def cuota(tramos, base):
    q = 0.0
    for i, (desde, tipo) in enumerate(tramos):
        hasta = tramos[i + 1][0] if i + 1 < len(tramos) else float("inf")
        if base > desde:
            q += (min(base, hasta) - desde) * tipo
    return q


def cuota_media(tramos, media, sigma):
    return sum(p * cuota(tramos, x) for p, x in puntos_lognormal(media, sigma))


def calibrar_tramo(tramos, media, cuota_obs_media):
    """(sigma, kappa) tales que kappa × E[cuota(B)] = cuota media observada."""
    c0 = cuota(tramos, media)
    if media <= 0 or c0 <= 0:
        return 0.0, 0.0
    if cuota_obs_media <= c0:
        return 0.0, cuota_obs_media / c0
    if cuota_media(tramos, media, SIGMA_MAX) < cuota_obs_media:
        return SIGMA_MAX, cuota_obs_media / cuota_media(tramos, media, SIGMA_MAX)
    lo, hi = 0.0, SIGMA_MAX
    for _ in range(60):
        mid = (lo + hi) / 2
        if cuota_media(tramos, media, mid) < cuota_obs_media:
            lo = mid
        else:
            hi = mid
    return (lo + hi) / 2, 1.0


def _tramo(t, k):
    n = t["bl_ahorro"].get(k, (0, 0, 0.0))[1]
    base = t["bl_ahorro"].get(k, (0, 0, 0.0))[2]
    c = t["ci_ahorro_est"].get(k, (0, 0, 0.0))[2] + t["ci_ahorro_aut"].get(k, (0, 0, 0.0))[2]
    return n, base, c


def cuotas_observadas(t, T):
    """{tramo: cuota del ahorro declarada}, y la parte recuperada por diferencia con el total del territorio
    (secreto estadístico; ver `fusionar`, que ya ha dejado esa parte en el tramo alto fundido)."""
    obs = {k: _tramo(t, k)[2] for k in TRAMOS}
    return obs, t["ci_ahorro_est"].get("_resto", 0.0) + t["ci_ahorro_aut"].get("_resto", 0.0)


def calibrar(datos, anio, territorio, forma=None):
    """Lista de tramos calibrados de un territorio: dict(tramo, n, media, cuota_obs, sigma, kappa, cuota_sim).
    `forma`: {tramo: (sigma, kappa)} ajenos (los nacionales, para la validación fuera de muestra)."""
    T = escala_total(anio)
    out = []
    obs, _ = cuotas_observadas(datos[territorio], T)
    for k in TRAMOS:
        n, base, _c = _tramo(datos[territorio], k)
        c = obs.get(k, 0.0)
        if n <= 0 or base <= 0:
            continue
        media = base / n
        s, kap = forma[k] if forma else calibrar_tramo(T, media, c / n)
        out.append(dict(tramo=k, n=n, media=media, cuota_obs=c, sigma=s, kappa=kap,
                        cuota_sim=kap * n * cuota_media(T, media, s)))
    return out


def puntos(cal):
    """[(peso, base)] de un territorio calibrado: peso = declarantes × probabilidad × kappa."""
    out = []
    for r in cal:
        for p, x in puntos_lognormal(r["media"], r["sigma"]):
            out.append((r["kappa"] * r["n"] * p, x))
    return out


def recaudacion(pts, tramos):
    """Cuota total en M€ de una lista de puntos con una escala [(desde, tipo)]."""
    return sum(w * cuota(tramos, x) for w, x in pts) / 1e6


# --------------------------------------------------------------------------- análisis
def analizar(anio=2024):
    datos = cargar(anio)
    nac = next((t for t in ("TOT", "TOTAL", "ES", "NAC") if t in datos), None)
    T = escala_total(anio)
    forma = None
    if nac:
        forma = {r["tramo"]: (r["sigma"], r["kappa"]) for r in calibrar(datos, anio, nac)}
    filas, resumen = [], {}
    for cc in CCAA_REGIMEN_COMUN:
        cal = calibrar(datos, anio, cc)
        obs = sum(r["cuota_obs"] for r in cal) / 1e6
        sim = sum(r["cuota_sim"] for r in cal) / 1e6
        base_media = sum(r["n"] * cuota(T, r["media"]) for r in cal) / 1e6        # sin dispersión ni kappa
        fuera = None
        if forma:
            fuera = sum(r["cuota_sim"] for r in calibrar(datos, anio, cc, forma) if r["tramo"] in forma) / 1e6
        resumen[cc] = dict(cuota_obs=obs, cuota_sim=sim, cuota_base_media=base_media, cuota_forma_nacional=fuera,
                           por_diferencia=cuotas_observadas(datos[cc], T)[1] / 1e6,
                           fusion=len(datos[cc]["bl_ahorro"].get("_fusion", [])),
                           base=sum(r["n"] * r["media"] for r in cal) / 1e6, n=sum(r["n"] for r in cal), cal=cal)
        for r in cal:
            filas.append(dict(anio=anio, ccaa=cc, **{k: r[k] for k in ("tramo", "n", "media", "cuota_obs", "sigma", "kappa", "cuota_sim")}))
    return filas, resumen, nac


def efecto(resumen, anio, tramos_nuevos):
    """{cc: Δ cuota en M€} al sustituir la escala total del ahorro por `tramos_nuevos` [(desde, tipo)]."""
    T = escala_total(anio)
    out = {}
    for cc, r in resumen.items():
        pts = puntos(r["cal"])
        out[cc] = recaudacion(pts, tramos_nuevos) - recaudacion(pts, T)
    return out


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--anio", type=int, default=2024)
    a = p.parse_args(argv)
    try:
        filas, res, nac = analizar(a.anio)
    except FaltanDatos as e:
        print("EN GRIS:", e)
        return
    exportar(a.anio)
    with open(DATOS / "ahorro_calibracion.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(filas[0]), lineterminator="\n")
        w.writeheader()
        for r in filas:
            w.writerow({k: (round(v, 4) if isinstance(v, float) else v) for k, v in r.items()})
    print(f"IRPF del ahorro {a.anio}: cuota íntegra del ahorro (estatal + autonómica), M€")
    print(f"  {'CCAA':<5}{'declarada':>10}{'calibrada':>10}{'error %':>9}{'con base media':>16}{'%':>7}"
          f"{'forma nacional':>16}{'%':>7}")
    e_cal, e_med, e_nac = [], [], []
    for cc, r in res.items():
        ec = 100 * (r["cuota_sim"] / r["cuota_obs"] - 1)
        em = 100 * (r["cuota_base_media"] / r["cuota_obs"] - 1)
        en = 100 * (r["cuota_forma_nacional"] / r["cuota_obs"] - 1) if r["cuota_forma_nacional"] else float("nan")
        e_cal.append(abs(ec)); e_med.append(abs(em)); e_nac.append(abs(en))
        print(f"  {cc:<5}{r['cuota_obs']:10.1f}{r['cuota_sim']:10.1f}{ec:9.3f}{r['cuota_base_media']:16.1f}{em:7.1f}"
              f"{(r['cuota_forma_nacional'] or float('nan')):16.1f}{en:7.1f}")
    med = lambda xs: sorted(xs)[len(xs) // 2]      # noqa: E731
    tot_o = sum(r["cuota_obs"] for r in res.values())
    print(f"  15   {tot_o:10.1f}{sum(r['cuota_sim'] for r in res.values()):10.1f}")
    print(f"\n  Error absoluto por comunidad (mediana / máximo):")
    print(f"    calibración propia (dentro de muestra): {med(e_cal):.3f} % / {max(e_cal):.3f} %")
    print(f"    sin dispersión (escala sobre la base media): {med(e_med):.1f} % / {max(e_med):.1f} %")
    if nac:
        print(f"    forma nacional ({nac}), fuera de muestra: {med(e_nac):.1f} % / {max(e_nac):.1f} %")
    T = escala_total(a.anio)
    mas1 = efecto(res, a.anio, [(d, t + 0.01) for d, t in T])
    print(f"\n  Comprobación: +1 punto en todos los tramos = {sum(mas1.values()):.1f} M€; "
          f"1 % de la base liquidable del ahorro gravada = {0.01 * sum(r['base'] for r in res.values()):.1f} M€")
    dif = {cc: r["por_diferencia"] for cc, r in res.items() if r["por_diferencia"] > 0}
    print(f"  Secreto estadístico: en {len(dif)} comunidades la cuota del tramo más alto no se publica y se obtiene "
          f"por diferencia con el total ({sum(dif.values()):.1f} M€, el {100 * sum(dif.values()) / tot_o:.1f} % de la cuota): "
          + ", ".join(f"{cc} {v:.0f}" for cc, v in dif.items()))
    print("\nDetalle: datos/ahorro_calibracion.csv y datos/irpf_cuotas_tramos.csv")


if __name__ == "__main__":
    main()
