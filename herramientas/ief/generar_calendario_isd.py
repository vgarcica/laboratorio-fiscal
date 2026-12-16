"""Fase 0 del Artículo B: calendario normativo completo del ISD (Sucesiones y Donaciones),
IP+ITSGF e IRPF en las 15 CCAA de régimen común (2016-2025).

Uso:
  python herramientas/ief/generar_calendario_isd.py

No lee microdatos: usa exclusivamente motor/isd.py, motor/ip.py, motor/irpf.py y las fechas de
vigor del Capítulo IV de Hacienda / BOE. Genera datos/isd_reformas_calendario.csv.
"""
from __future__ import annotations

import csv
import datetime as dt
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(RAIZ))

from motor import ip, irpf, isd  # noqa: E402

CCS = sorted(ip.CCAA_REGIMEN_COMUN)
ANIOS = list(range(2016, 2026))

# Fechas intranuales verificadas en Cap. IV de Hacienda / BOE para reformas mayores del ISD (2017-2025).
# Si un cambio rige desde el 1 de enero, se toma YYYY-01-01 (f_anio = 1.0).
FECHAS_SUC: dict[tuple[str, int], tuple[str, str]] = {
    ("AND", 2018): ("2018-01-01", "Ley 5/2017: reduccion 1 M EUR G I-II"),
    ("AND", 2019): ("2019-04-11", "DL 1/2019: bonificacion 99% G I-II"),
    ("ARA", 2018): ("2018-11-01", "Ley 10/2018: reduccion hasta 500k EUR"),
    ("AST", 2017): ("2017-06-01", "Ley 1/2017: reduccion hasta 300k EUR"),
    ("BAL", 2023): ("2023-07-18", "DL 4/2023: bonificacion 100% G I-II"),
    ("CAN", 2020): ("2020-01-01", "Ley 19/2019: recorte bonif. 99.9% G II >55k"),
    ("CAN", 2023): ("2023-09-06", "DL 5/2023: restauracion bonif. 99.9% sin tope"),
    ("CAT", 2020): ("2020-05-01", "Ley 5/2020: recorte bonif. G II y coeficientes"),
    ("CNT", 2018): ("2018-01-01", "Ley 9/2017: recorte bonif. >100k a 90%"),
    ("CNT", 2019): ("2019-01-01", "Ley 11/2018: bonificacion 100% G I-II"),
    ("CYL", 2017): ("2017-01-01", "Ley 2/2016: reduccion hasta 300k EUR"),
    ("CYL", 2018): ("2018-01-01", "Ley 7/2017: reduccion hasta 400k EUR"),
    ("CYL", 2021): ("2021-05-09", "Ley 3/2021: bonificacion 99% G I-II"),
    ("EXT", 2018): ("2018-01-25", "Ley 1/2018: bonificacion 99% G I-II"),
    ("GAL", 2020): ("2020-01-01", "Ley 7/2019: reduccion 1 M EUR G II"),
    ("MUR", 2017): ("2017-01-12", "Ley 1/2017: bonificacion 60% G I-II"),
    ("MUR", 2018): ("2018-01-01", "Ley 7/2017: bonificacion 99% G I-II"),
    ("RIO", 2020): ("2020-02-01", "Ley 1/2020: recorte bonif. >400k al 50%"),
    ("RIO", 2024): ("2024-01-01", "Ley 12/2023: restauracion bonif. 99%"),
    ("VAL", 2017): ("2017-01-01", "Ley 13/2016: recorte bonif. G II 75%->50%"),
    ("VAL", 2023): ("2023-05-28", "Ley 6/2023: bonificacion 99% G I-II (retroact. 28-5)"),
}

FECHAS_DON: dict[tuple[str, int], tuple[str, str]] = {
    ("AND", 2019): ("2019-04-11", "DL 1/2019: bonificacion 99% Donaciones G I-II"),
    ("AST", 2018): ("2018-01-01", "Tarifa propia Donaciones G I-II (2%-36.5%)"),
    ("BAL", 2025): ("2025-07-01", "Ley 6/2025: deduccion 100% Donaciones G I-II"),
    ("CAN", 2020): ("2020-01-01", "Ley 19/2019: recorte bonif. Donaciones G II"),
    ("CAN", 2023): ("2023-09-06", "DL 5/2023: restauracion bonif. 99.9% Donaciones"),
    ("CNT", 2019): ("2019-01-01", "Ley 11/2018: bonificacion 100% Donaciones G I-II"),
    ("CYL", 2021): ("2021-05-09", "Ley 3/2021: bonificacion 99% Donaciones G I-II"),
    ("EXT", 2022): ("2022-05-19", "DL 2/2022: bonif. Donaciones 99%<=300k / 50%<=600k"),
    ("MUR", 2017): ("2017-01-12", "Ley 1/2017: bonificacion 60% Donaciones G I-II"),
    ("MUR", 2018): ("2018-01-01", "Ley 7/2017: bonificacion 99% Donaciones G I-II"),
    ("RIO", 2018): ("2018-02-01", "Ley 2/2018: bonificacion 99%/98% Donaciones G I-II"),
    ("RIO", 2020): ("2020-02-01", "Ley 1/2020: recorte bonif. Donaciones >400k al 50%"),
    ("RIO", 2024): ("2024-01-01", "Ley 12/2023: restauracion bonif. 99% Donaciones"),
    ("VAL", 2017): ("2017-01-01", "Ley 13/2016: supresion bonif. 75% Donaciones"),
    ("VAL", 2023): ("2023-05-28", "Ley 6/2023: bonificacion 99% Donaciones G I-II"),
}


def _frac_anio(fecha_iso: str) -> float:
    d = dt.date.fromisoformat(fecha_iso)
    fin = dt.date(d.year, 12, 31)
    ini = dt.date(d.year, 1, 1)
    total = (fin - ini).days + 1
    restantes = (fin - d).days + 1
    return round(restantes / total, 4)


def _tipo_isd(base: float, grupo: str, cc: str, anio: int, mod: str) -> float:
    edad = 30 if grupo == "II" else 45
    q = isd.liquidar(isd.Heredero(base, grupo, edad), cc, anio, modalidad=mod).a_ingresar
    return round(100.0 * q / base, 4)


def _tipo_ip(base: float, cc: str, anio: int) -> float:
    l = ip.liquidar(ip.Contribuyente.tipo(base, anio, None), cc, anio)
    return round(100.0 * (l.ip_a_ingresar + l.itsgf_a_ingresar) / base, 4)


def _tipo_irpf_max(cc: str, anio: int) -> float:
    te = irpf.escala_general_estatal(anio).filas[-1][2]
    ta = irpf.escala_general_autonomica(cc, anio).filas[-1][2]
    return round(100.0 * (te + ta), 2)


def main():
    filas = []
    prev = {}
    for cc in CCS:
        for a in ANIOS:
            s500 = _tipo_isd(500_000, "II", cc, a, "sucesion")
            s1m = _tipo_isd(1_000_000, "II", cc, a, "sucesion")
            s3m = _tipo_isd(3_000_000, "II", cc, a, "sucesion")
            sg3 = _tipo_isd(500_000, "III", cc, a, "sucesion")
            d250 = _tipo_isd(250_000, "II", cc, a, "donacion")
            d500 = _tipo_isd(500_000, "II", cc, a, "donacion")
            d1m = _tipo_isd(1_000_000, "II", cc, a, "donacion")
            dg3 = _tipo_isd(500_000, "III", cc, a, "donacion")
            ip1 = _tipo_ip(1_000_000, cc, a)
            ip3 = _tipo_ip(3_000_000, cc, a)
            ip10 = _tipo_ip(10_000_000, cc, a)
            irpf_m = _tipo_irpf_max(cc, a)

            # Detectar direccion de cambios respecto a a-1
            ref_suc = ref_don = ref_ip = ""
            if (cc, a - 1) in prev:
                ps1m, pd500, pip3, pip10 = prev[(cc, a - 1)]
                if s1m - ps1m <= -1.0:
                    ref_suc = "corte"
                elif s1m - ps1m >= 1.0:
                    ref_suc = "subida"
                if d500 - pd500 <= -1.0:
                    ref_don = "corte"
                elif d500 - pd500 >= 1.0:
                    ref_don = "subida"
                if (cc, a) == ("AND", 2019) and not ref_suc:
                    ref_suc = "corte_bonif"
                if ip3 - pip3 <= -0.10:
                    ref_ip = "corte"
                elif ip3 - pip3 >= 0.10:
                    ref_ip = "subida"
                elif ip10 - pip10 >= 0.25 and a == 2022:
                    ref_ip = "itsgf"

            f_suc, nota_suc = FECHAS_SUC.get((cc, a), ("", ""))
            f_don, nota_don = FECHAS_DON.get((cc, a), ("", ""))
            fa_suc = _frac_anio(f_suc) if f_suc else (1.0 if not ref_suc else 1.0)
            fa_don = _frac_anio(f_don) if f_don else (1.0 if not ref_don else 1.0)
            prev[(cc, a)] = (s1m, d500, ip3, ip10)

            filas.append([
                cc, a,
                s500, s1m, s3m, sg3,
                d250, d500, d1m, dg3,
                ip1, ip3, ip10, irpf_m,
                ref_suc, f_suc, fa_suc if f_suc else "",
                ref_don, f_don, fa_don if f_don else "",
                ref_ip, nota_suc or nota_don,
            ])

    out = RAIZ / "datos" / "isd_reformas_calendario.csv"
    cab = [
        "ccaa", "anio",
        "suc_g2_500k_pct", "suc_g2_1m_pct", "suc_g2_3m_pct", "suc_g3_500k_pct",
        "don_g2_250k_pct", "don_g2_500k_pct", "don_g2_1m_pct", "don_g3_500k_pct",
        "ip_1m_pct", "ip_3m_pct", "ip_10m_pct", "irpf_max_pct",
        "reforma_suc", "fecha_suc", "f_anio_suc",
        "reforma_don", "fecha_don", "f_anio_don",
        "reforma_ip", "norma_resumen",
    ]
    with out.open("w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh, lineterminator="\n")
        w.writerow(cab)
        w.writerows(filas)
    print(f"OK {out.relative_to(RAIZ)}: {len(filas)} filas")
    print("Reformas ISD detectadas (2017-2025):")
    for r in filas:
        if r[14] or r[17]:
            print(f"  {r[0]} {r[1]}: suc={r[14] or '-':11s} ({r[15] or '          '}) | don={r[17] or '-':6s} ({r[18] or '          '}) | ip={r[20] or '-':6s} | {r[21]}")


if __name__ == "__main__":
    main()
