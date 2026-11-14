"""Sucesiones: de la herencia tipo a la recaudación por CCAA (2011-2023).

  python3 -m motor.sucesiones_agregado            (usa datos/defunciones_ccaa.csv y datos/eff_riqueza_edad.csv)
  python3 -m motor.sucesiones_agregado --extraer  (los regenera desde fuentes/estadisticas/suc/)

No existe estadística oficial del ISD por tramos, así que la base se construye:
1. Causantes: defunciones del INE por CCAA de residencia, edad y estado civil (MNP, resultados detallados).
2. Caudal: riqueza neta del hogar por edad del cabeza de familia (EFF, Banco de España, cuadro 1.B: mediana y
   media por oleada, pasadas a euros corrientes e interpoladas entre oleadas). Distribución lognormal por grupo
   de edad con esa mediana y esa media. Casados: el caudal es la mitad de la riqueza del hogar.
   Nivel regional: riqueza del hogar × (base imponible general media del IRPF de la CCAA / media nacional).
3. Herederos (supuestos, ver SUPUESTOS): casados, viudos y separados dejan 2 hijos a partes iguales (grupo II;
   grupo I si el causante tiene menos de 50 años); solteros dejan 2 colaterales (grupo III). La vivienda
   habitual es el 40 % del caudal y solo reduce en los grupos I y II.
4. Cuota de cada heredero con el motor (motor.isd) y la norma de la CCAA y el año → cuota devengada simulada.
5. Caja: la recaudación del año t se compara con la media de lo devengado en t y t-1 (plazo de 6 meses).
   La recaudación observada incluye donaciones, que el modelo no simula.
Escala: un factor por CCAA (observado/simulado en todo el periodo) absorbe el nivel (cola alta de la riqueza,
donaciones, composición real de herederos). La validación está en la evolución temporal: si las reformas
simuladas reproducen los saltos de la recaudación observada.

Escenarios (M€ de caja equivalente, efecto mecánico): norma estatal supletoria (sin beneficios autonómicos),
tarifa +10 %, y sin bonificaciones en cuota.
"""
from __future__ import annotations

import argparse
import copy
import csv
import math
import re
from statistics import NormalDist

from . import ip, isd
from .extraer_estadisticas import DATOS, FUENTES, codigo_ccaa

CCAA = ip.CCAA_REGIMEN_COMUN
SUC = FUENTES / "suc" / "sucesiones_datos"
GRUPOS_EDAD = [(25, 34), (35, 44), (45, 54), (55, 64), (65, 74), (75, 200)]
ETIQ_EFF = ["Menor de 35", "Entre 35 y 44", "Entre 45 y 54", "Entre 55 y 64", "Entre 65 y 74", "Mayor de 74"]
# IPC medio anual (base 2016 = 100), aproximado; solo se usa para pasar los cuadros de la EFF a euros corrientes.
IPC = {2008: 94.4, 2011: 97.1, 2014: 100.7, 2017: 102.0, 2020: 104.1, 2022: 116.3, 2024: 123.8}
SUPUESTOS = dict(n_herederos=2, frac_vivienda=0.40, edad_hijos_grupo_i=50)
# cuantiles (punto medio, peso): más densos en la cola alta, que concentra la cuota
_CORTES = ([i / 10 for i in range(6)] + [0.5 + 0.02 * i for i in range(1, 21)] + [0.9 + 0.003 * i for i in range(1, 31)]
           + [0.99 + 0.00045 * i for i in range(1, 21)] + [1 - 0.001 * 10 ** (-i / 5) for i in range(1, 16)])
_CORTES = sorted(set(round(c, 9) for c in _CORTES if c < 1)) + [1.0]
CUANTILES = [((a + b) / 2, b - a) for a, b in zip(_CORTES[:-1], _CORTES[1:])]
_N = NormalDist()


def _cc(nombre):
    import unicodedata
    k = unicodedata.normalize("NFKD", nombre).encode("ascii", "ignore").decode().lower()
    for pat, c in (("andaluc", "AND"), ("arag", "ARA"), ("asturias", "AST"), ("balear", "BAL"), ("canarias", "CAN"),
                   ("cantabria", "CNT"), ("mancha", "CLM"), ("leon", "CYL"), ("catalu", "CAT"), ("extremadura", "EXT"),
                   ("galicia", "GAL"), ("madrid", "MAD"), ("murcia", "MUR"), ("rioja", "RIO"), ("valencia", "VAL")):
        if pat in k:
            return c
    return None


# ------------------------------------------------------------------ extracción
def extraer():
    filas = []
    for f in sorted((SUC / "ine_defunciones").glob("*_ccaa_*.csv")):
        anio = int(f.name[:4])
        acc = {}
        with open(f, encoding="utf-8-sig") as fh:
            r = csv.reader(fh, delimiter=";")
            next(r)
            for cc_n, edad, sexo, ec, val in r:
                if sexo != "Ambos sexos" or ec in ("Total",):
                    continue
                m = re.match(r"\s*(\d+)", edad)
                cc = _cc(cc_n)
                if not m or cc not in CCAA:
                    continue
                e = int(m.group(1))
                g = next((i for i, (a, b) in enumerate(GRUPOS_EDAD) if a <= e <= b), None)
                if g is None:
                    continue
                clase = "casado" if ec.startswith("Casad") else "soltero" if ec.startswith("Solter") else "otros"
                n = int(val.replace(".", "") or 0) if val.strip() not in ("", "..") else 0
                acc[(cc, g, clase)] = acc.get((cc, g, clase), 0) + n
        filas += [dict(anio=anio, ccaa=cc, grupo_edad=g, estado=cl, defunciones=n) for (cc, g, cl), n in sorted(acc.items())]
    with open(DATOS / "defunciones_ccaa.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(filas[0]))
        w.writeheader()
        w.writerows(filas)
    # EFF cuadro 1.B
    eff = []
    for fichero, olas in (("EFF2014_articulo.txt", (2008, 2011, 2014)), ("do2413.txt", (2017, 2020, 2022)),
                          ("do2610.txt", (2020, 2022, 2024))):
        lin = (SUC / "eff" / fichero).read_text(encoding="utf-8", errors="ignore").splitlines()
        i0 = next(i for i, l in enumerate(lin) if re.search(r"CUADRO 1\.B\s*$", l, re.I))
        base = int(re.search(r"euros del año (\d{4})", " ".join(lin[i0:i0 + 8])).group(1))
        i1 = next(i for i in range(i0, len(lin)) if "EDAD DEL CABEZA DE FAMILIA" in lin[i])
        for l in lin[i1 + 1:i1 + 7]:
            g = next(k for k, e in enumerate(ETIQ_EFF) if l.strip().startswith(e))
            nums = [float(x.replace(".", "").replace(",", ".")) for x in re.findall(r"\d[\d.]*,\d", l)]
            for k, ola in enumerate(olas):
                eff.append(dict(ola=ola, grupo_edad=g, mediana_keur=nums[2 * k], media_keur=nums[2 * k + 1],
                                euros_de=base, fuente=fichero))
    # a euros corrientes; las oleadas repetidas (2020, 2022) se toman del documento más reciente
    ult = {}
    for r in eff:
        f = IPC[r["ola"]] / IPC[r["euros_de"]]
        r["mediana_nominal_keur"], r["media_nominal_keur"] = round(r["mediana_keur"] * f, 2), round(r["media_keur"] * f, 2)
        ult[(r["ola"], r["grupo_edad"])] = r
    with open(DATOS / "eff_riqueza_edad.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(eff[0]))
        w.writeheader()
        w.writerows(sorted(ult.values(), key=lambda r: (r["ola"], r["grupo_edad"])))
    print(f"defunciones_ccaa.csv: {len(filas)} filas; eff_riqueza_edad.csv: {len(ult)} filas")


# ------------------------------------------------------------------ carga
def cargar():
    defu = {}
    for r in csv.DictReader(open(DATOS / "defunciones_ccaa.csv", encoding="utf-8")):
        defu[(int(r["anio"]), r["ccaa"], int(r["grupo_edad"]), r["estado"])] = int(r["defunciones"])
    eff = {}
    for r in csv.DictReader(open(DATOS / "eff_riqueza_edad.csv", encoding="utf-8")):
        eff[(int(r["ola"]), int(r["grupo_edad"]))] = (float(r["mediana_nominal_keur"]) * 1e3, float(r["media_nominal_keur"]) * 1e3)
    renta = {}
    for r in csv.DictReader(open(DATOS / "irpf_ccaa_tramos.csv", encoding="utf-8")):
        if r["tabla"] == "bi_general_0" and r["tramo"] == "total" and int(r["liquidaciones"]) > 0:
            renta[(int(r["anio"]), r["ccaa"])] = float(r["importe_eur"]) / int(r["liquidaciones"])
    rec = {(int(r["anio_caja"]), r["ccaa"]): float(r["miles_eur"]) / 1e3
           for r in csv.DictReader(open(DATOS / "recaudacion_ccaa.csv", encoding="utf-8")) if r["impuesto"] == "ISD"}
    return defu, eff, renta, rec


def riqueza(eff, anio, g):
    """(mediana, sigma) del hogar en euros corrientes, interpolando entre oleadas."""
    olas = sorted({o for o, _ in eff})
    a = max([o for o in olas if o <= anio], default=olas[0])
    b = min([o for o in olas if o >= anio], default=olas[-1])
    t = 0.0 if a == b else (anio - a) / (b - a)
    med = (1 - t) * eff[(a, g)][0] + t * eff[(b, g)][0]
    mea = (1 - t) * eff[(a, g)][1] + t * eff[(b, g)][1]
    return med, math.sqrt(2 * math.log(max(1.05, mea / med)))


def cuota_ccaa(anio, cc, defu, eff, renta, reg=None, memo=None):
    """Cuota devengada simulada (M€) de la CCAA en el año, con la norma `reg` (None = vigente)."""
    rel = renta[(anio, cc)] / renta[(anio, "TOT")]
    total = 0.0
    for g in range(len(GRUPOS_EDAD)):
        med, sig = riqueza(eff, anio, g)
        for estado in ("casado", "otros", "soltero"):
            n = defu.get((anio, cc, g, estado), 0)
            if n == 0:
                continue
            grupo = "III" if estado == "soltero" else ("I" if GRUPOS_EDAD[g][1] < SUPUESTOS["edad_hijos_grupo_i"] else "II")
            edad = 40 if grupo == "III" else 18 if grupo == "I" else 45
            esc = rel * (0.5 if estado == "casado" else 1.0)
            for q, w in CUANTILES:
                caudal = esc * med * math.exp(sig * _N.inv_cdf(q))
                base = caudal / SUPUESTOS["n_herederos"]
                if base < 3000:
                    continue
                viv = SUPUESTOS["frac_vivienda"] * base if grupo != "III" else 0.0
                h = isd.Heredero(base, grupo, edad, 0.0, viv)
                l = isd.liquidar(h, cc, anio, permitir_supletorio=True, regimen_override=reg)
                total += n * w * SUPUESTOS["n_herederos"] * l.a_ingresar
    return total / 1e6


def main(argv=None):
    p = argparse.ArgumentParser()
    p.add_argument("--extraer", action="store_true")
    a = p.parse_args(argv)
    if a.extraer:
        extraer()
    defu, eff, renta, rec = cargar()
    anios = list(range(2011, 2024))
    dev = {(an, cc): cuota_ccaa(an, cc, defu, eff, renta) for cc in CCAA for an in anios}
    caja = {(an, cc): 0.5 * (dev[(an, cc)] + dev[(an - 1, cc)]) for cc in CCAA for an in anios[1:]}
    k = {cc: sum(rec[(an, cc)] for an in anios[1:]) / sum(caja[(an, cc)] for an in anios[1:]) for cc in CCAA}

    filas = [dict(anio=an, ccaa=cc, recaudacion_obs_meur=round(rec[(an, cc)], 2), caja_sim_meur=round(caja[(an, cc)], 2),
                  caja_sim_escalada_meur=round(k[cc] * caja[(an, cc)], 2), factor_escala=round(k[cc], 3))
             for cc in CCAA for an in anios[1:]]
    with open(DATOS / "validacion_agregada_isd.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(filas[0]))
        w.writeheader()
        w.writerows(filas)

    print("Factor de escala por CCAA (recaudación observada / simulada, 2012-2023):")
    print("  " + "  ".join(f"{cc} {k[cc]:.2f}" for cc in CCAA))
    tot_o = sum(rec[(an, cc)] for cc in CCAA for an in anios[1:])
    tot_s = sum(caja[(an, cc)] for cc in CCAA for an in anios[1:])
    print(f"  conjunto: observado {tot_o:,.0f} M€, simulado sin escalar {tot_s:,.0f} M€ (cociente {tot_o / tot_s:.2f})")

    # validación temporal: correlación dentro de cada CCAA entre observado y simulado
    print("\nEvolución temporal (correlación observado-simulado dentro de cada CCAA, y perfil 2012→2023 en M€):")
    cors = {}
    for cc in CCAA:
        o = [rec[(an, cc)] for an in anios[1:]]
        s = [k[cc] * caja[(an, cc)] for an in anios[1:]]
        mo, ms = sum(o) / len(o), sum(s) / len(s)
        den = math.sqrt(sum((x - mo) ** 2 for x in o) * sum((x - ms) ** 2 for x in s))
        cors[cc] = sum((x - mo) * (y - ms) for x, y in zip(o, s)) / den if den else float("nan")
        print(f"  {cc} r={cors[cc]:+.2f}  obs " + " ".join(f"{x:5.0f}" for x in o))
        print(f"            sim " + " ".join(f"{x:5.0f}" for x in s))
    v = sorted(c for c in cors.values() if c == c)
    print(f"  correlación mediana {v[len(v) // 2]:.2f}; CCAA con r > 0,5: {sum(c > 0.5 for c in v)} de {len(v)}")

    # escenarios 2023 (devengo), en M€ de caja equivalente (escalados con k)
    an = 2023
    print(f"\nEscenarios {an} (cuota devengada escalada, M€; efecto mecánico):")
    print(f"  {'CCAA':<5}{'vigente':>9}{'norma estatal':>15}{'coste beneficios':>18}{'tarifa +10 %':>14}{'sin bonif. cuota':>18}")
    esc_rows, tot = [], [0.0] * 4
    for cc in CCAA:
        base = k[cc] * dev[(an, cc)]
        estatal = k[cc] * cuota_ccaa(an, cc, defu, eff, renta, reg={})
        reg = copy.deepcopy(isd._regimen_dict(cc, an, False))
        r10 = copy.deepcopy(reg)
        for clave in ("I", "II", "III"):
            pass
        t = r10.get("tarifa", "estatal")
        def esc_t(t_):
            if t_ == "estatal":
                return [list(f) for f in ip.escalar_tarifa(isd.tarifa_isd_estatal(), 1.10).filas]
            if isinstance(t_, dict):
                return {kk: esc_t(vv) for kk, vv in t_.items()}
            return [list(f) for f in ip.escalar_tarifa(ip.Tarifa.desde_filas(t_, "t"), 1.10).filas]
        r10["tarifa"] = esc_t(t)
        mas10 = k[cc] * cuota_ccaa(an, cc, defu, eff, renta, reg=r10)
        rsb = copy.deepcopy(reg)
        rsb["bonificacion"] = {}
        sinb = k[cc] * cuota_ccaa(an, cc, defu, eff, renta, reg=rsb)
        esc_rows.append(dict(anio=an, ccaa=cc, vigente_meur=round(base, 1), norma_estatal_meur=round(estatal, 1),
                             coste_beneficios_meur=round(estatal - base, 1), tarifa_mas10_delta_meur=round(mas10 - base, 1),
                             sin_bonificacion_delta_meur=round(sinb - base, 1)))
        for i, x in enumerate((base, estatal, mas10 - base, sinb - base)):
            tot[i] += x
        print(f"  {cc:<5}{base:9.0f}{estatal:15.0f}{estatal - base:18.0f}{mas10 - base:14.1f}{sinb - base:18.0f}")
    print(f"  {'TOTAL':<5}{tot[0]:9.0f}{tot[1]:15.0f}{tot[1] - tot[0]:18.0f}{tot[2]:14.1f}{tot[3]:18.0f}")
    with open(DATOS / "sensibilidad_mecanica_isd.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(esc_rows[0]))
        w.writeheader()
        w.writerows(esc_rows)


if __name__ == "__main__":
    main()
