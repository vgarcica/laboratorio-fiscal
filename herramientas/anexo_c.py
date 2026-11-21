"""Anexo C del borrador (robustez de los resultados de comportamiento), en Markdown, desde datos/robustez_comportamiento.csv.

  python herramientas/anexo_c.py > anexo_c.md

Las cifras salen de `python -m motor.robustez_comportamiento`; este script solo las da formato.
"""
import csv
import pathlib
import re

RAIZ = pathlib.Path(__file__).resolve().parent.parent
import sys  # noqa: E402
sys.path.insert(0, str(RAIZ))
sys.path.insert(0, str(RAIZ / "herramientas"))
from formato_cuadros import numeros, anchos  # noqa: E402
import contextlib  # noqa: E402
import io  # noqa: E402
_BUF = io.StringIO(); _RED = contextlib.redirect_stdout(_BUF); _RED.__enter__()   # todo pasa por el formato al final
V = {(r["prueba"], r["variante"], r["indicador"]): float(r["valor"])
     for r in csv.DictReader(open(RAIZ / "datos" / "robustez_comportamiento.csv", encoding="utf-8"))}


def n(x, d=0, signo=True):
    s = f"{x:+.{d}f}" if signo else f"{x:.{d}f}"
    return s.replace("-", "−")


def p(x, placebo=False):
    s = f"{x:.3f}" if placebo or x < 0.01 else f"{x:.2f}"
    return "p = " + s


def comp(u):
    g = lambda k: 100 * V[("umbral", u, k)]      # noqa: E731
    return f"{n(g('subidas_agregada'))} % ({n(g('subidas_b_hi'))} a {n(g('subidas_b_lo'))})"


def reg(var, ind):
    return f"{n(V[('distribucion', var, ind + '_beta')])} % ({p(V[('distribucion', var, ind + '_p')])})"


def cs55(var):
    k = lambda i: V[("donantes_5.5", var, i)]    # noqa: E731
    g = " / ".join(n(k(f"AND_{y}_2022_pct")) for y in ("ln", "lbi", "lmedia")) + " %"
    ps = sorted({round(k(f"AND_{y}_p"), 3) for y in ("ln", "lbi", "lmedia")})
    return f"{g} ({p(ps[0], True)})" if len(ps) == 1 else f"{g} (p = " + " / ".join(p(k(f'AND_{y}_p'), True)[4:] for y in ("ln", "lbi", "lmedia")) + ")"


def cs6(var, trat, y):
    return f"{n(V[('donantes_6', var, f'{trat}_{y}_pct')])} % ({p(V[('donantes_6', var, f'{trat}_{y}_p')], True)})"


C6, A6 = "sin cambios (central)", "todas salvo MAD y AND"
k55, k6 = int(V[("donantes_5.5", "todas salvo MAD", "k")]), int(V[("donantes_6", A6, "k")])
u = lambda c, i: V[("umbral", c, i)]             # noqa: E731
filas = [
    ("Subidas: número (5.4)", f"{u('5%', 'subidas_n'):.0f}", "—", f"{u('2%', 'subidas_n'):.0f}", f"{u('10%', 'subidas_n'):.0f}", "—"),
    ("Compensación de las subidas (5.4)", comp("5%"), "—", comp("2%"), comp("10%"), "—"),
    ("Bajadas: número y compensación (5.4)", *[f"{u(c, 'bajadas_n'):.0f}; {n(100 * u(c, 'bajadas_agregada'))} %" if c else "—"
                                              for c in ("5%", None, "2%", "10%", None)]),
    ("Semielasticidad en el año de la reforma (5.4)", *[f"{n(100 * u(c, 'semielasticidad'))} %" if c else "—"
                                                        for c in ("5%", None, "2%", "10%", None)]),
    ("Base del IP sobre el tipo simulado (5.5)", reg("nominal", "base_ip_lbi"), reg("real", "base_ip_lbi"), "—", "—", "—"),
    ("Andalucía 2022: declarantes / base / base media (5.5)", cs55("sin reforma (5 %)"), "—", cs55("sin reforma (2 %)"),
     cs55("sin reforma (10 %)"), cs55("todas salvo MAD")),
    ("Declaraciones de más de 601000 € (6)", reg("nominal", "movilidad_n601"), reg("real", "movilidad_n601"), "—", "—", "—"),
    ("Declaraciones de 150000 a 601000 € (6)", reg("nominal", "movilidad_n150"), reg("real", "movilidad_n150"), "—", "—", "—"),
    ("Madrid 2022–2024: declarantes de renta alta (6)", cs6(C6, "MAD", "n601"), "—", "—", "—", cs6(A6, "MAD", "n601")),
    ("Madrid 2022–2024: base del ahorro (6)", cs6(C6, "MAD", "bi_ahorro601"), "—", "—", "—", cs6(A6, "MAD", "bi_ahorro601")),
    ("Andalucía 2022–2024: declarantes de renta alta (6)", cs6(C6, "AND", "n601"), "—", "—", "—", cs6(A6, "AND", "n601")),
]
print("# Anexo C. Robustez de los resultados de comportamiento\n")
print("El cuadro C1 repite los resultados de comportamiento de los apartados 5.4, 5.5 y 6 cambiando, uno cada vez, tres "
      "supuestos de diseño. Ninguno afecta a los efectos mecánicos.\n")
print("**Cuadro C1. Resultados de comportamiento con otros supuestos**\n")
print("| Resultado (apartado) | Central | Euros reales | Umbral del 2 % | Umbral del 10 % | Más donantes |")
print("|---|---|---|---|---|---|")
def fila_cuadro(celdas):
    """Fila de cuadro (el formato de números lo aplica formato_cuadros al final)."""
    return "| " + " | ".join(celdas) + " |"


for f in filas:
    print(fila_cuadro(f))
print(f"\nCentral: distribución fija de 2012 en euros nominales, umbral del 5 % y donantes sin reformas en 2022–2024 (siete). "
      f"Euros reales: la distribución de 2012 se actualiza cada año con el IPC de diciembre (INE); los tipos de 2024 suben "
      f"hasta {n(V[('distribucion', 'real-nominal', 'max_dif_tipo_pp')], 2, False)} puntos. Umbral: efecto mecánico mínimo, "
      f"en porcentaje de la cuota del año anterior, para considerar que hay reforma; define también los donantes del "
      f"apartado 5.5. Más donantes: todas las comunidades salvo Madrid y Andalucía ({k55} en el apartado 5.5 y {k6} en el 6, "
      f"donde se excluye también Extremadura, sin declaraciones de más de 601.000 € algún año). Incluyen comunidades que "
      f"reformaron el IP o el IRPF en 2022–2024, cuyas propias brechas cuentan como placebos. Compensación: entre paréntesis, "
      f"el intervalo del 90 % remuestreando las reformas (10.000 réplicas). Regresiones: % por punto de tipo simulado, con el p-valor del *wild "
      f"bootstrap*. Controles sintéticos: brecha en porcentaje y p-valor por placebos, que con k donantes no puede bajar de "
      f"1/(k + 1). —: el supuesto no interviene en ese resultado.\n")
print("Fuente: elaboración propia.")

# Cuadro C2: validación de la banda de respuesta del cuadro 2 (motor.banda_conductual.validacion)
W = {r["indicador"]: float(r["valor"]) for r in csv.DictReader(open(RAIZ / "datos" / "banda_validacion.csv", encoding="utf-8"))}
from motor import banda_conductual as _B  # noqa: E402
_c = _B.compensacion()
pc = lambda x: n(100 * x)                       # noqa: E731
print("\nEl cuadro C2 pone a prueba la compensación que el cuadro 2 aplica a las tarifas y al mínimo exento. La cifra "
      "central es estable, mejora la predicción de las reformas que no se usan para estimarla y es del mismo orden que la "
      "que implica la literatura con microdatos. Su incertidumbre es grande: el ruido de los años sin reforma podría "
      "moverla por sí solo en torno a diez puntos.\n")
print("**Cuadro C2. Validación de la compensación de las subidas**\n")
print("| Prueba | Resultado |\n|---|---|")
filas2 = [
    ("Compensación agregada de las 10 subidas e intervalo del 90 % por remuestreo de reformas",
     f"{pc(_c['subidas']['agregada'])} % ({pc(_c['subidas']['b_hi'])} a {pc(_c['subidas']['b_lo'])})"),
    ("Ídem, 9 bajadas", f"{pc(_c['bajadas']['agregada'])} % ({pc(_c['bajadas']['b_hi'])} a {pc(_c['bajadas']['b_lo'])})"),
    ("Dejar una fuera: compensación estimada sin cada subida", f"de {pc(W['subidas_loo_max'])} % a {pc(W['subidas_loo_min'])} %"),
    ("Dejar una fuera: error absoluto al predecir cada subida, con la compensación / solo con el efecto mecánico",
     f"{n(W['subidas_loo_error_compensado'], 1, False)} / {n(W['subidas_loo_error_mecanico'], 1, False)} M€"),
    ("Ídem, bajadas", f"{n(W['bajadas_loo_error_compensado'], 1, False)} / {n(W['bajadas_loo_error_mecanico'], 1, False)} M€"),
    ("Subidas que recaudan menos de lo mecánico (prueba de signos, una cola)",
     f"{int(W['subidas_signo_negativo'])} de {int(W['subidas_n'])} (p = {n(W['subidas_signo_p'], 3, False)})"),
    (f"Ruido: desviación del crecimiento común en {int(W['ruido_n'])} comunidades-año sin reforma (mitad central, % de la cuota)",
     f"{n(100 * W['ruido_q1'], 1)} a {n(100 * W['ruido_q3'], 1)} %"),
    ("Ruido: desviación típica de la compensación agregada que daría solo el ruido (robusta / simple)",
     f"{n(100 * W['ruido_compensacion_sd_robusta'], 0, False)} / {n(100 * W['ruido_compensacion_sd_simple'], 0, False)} puntos"),
    (f"Partición temporal: compensación con las {int(W['temporal_n_estima'])} subidas de 2013–2019",
     f"{pc(W['temporal_central'])} % ({pc(W['temporal_b_hi'])} a {pc(W['temporal_b_lo'])})"),
    (f"Partición temporal: las {int(W['temporal_n_prueba'])} subidas de 2020–2024, resto predicho / observado",
     f"{n(W['temporal_resto_predicho'], 1)} / {n(W['temporal_resto_observado'], 1)} M€ ({pc(W['temporal_compensacion_observada'])} %)"),
    ("Literatura: compensación a cuatro años de las tarifas +10 % de 2024 con la semielasticidad de Mas-Montserrat et al. (2025)",
     f"{pc(W['literatura_compensacion_4_anios'])} %"),
]
for f in filas2:
    print(fila_cuadro(f))
print(f"\nDejar una fuera: la compensación se estima con las demás reformas del mismo signo y se aplica al efecto mecánico de "
      f"la que se deja fuera. Ruido: diferencia entre la variación observada de la recaudación y el crecimiento común en las "
      f"comunidades cuyo cambio normativo de ese año no llega al 2 % de la cuota; la desviación típica robusta es el rango "
      f"intercuartílico entre 1,349. Literatura: −3,21 % de riqueza gravable por 0,1 puntos de tipo medio, a cuatro años; el "
      f"aumento del tipo medio de cada comunidad es el efecto mecánico entre su base imponible (tipo medio de partida: "
      f"{n(W['literatura_tipo_medio_pp'], 2, False)} puntos), y la pérdida se aplica a la cuota tras la subida. La compensación "
      f"del cuadro 2 es la del primer año y recoge también el desplazamiento de bases entre comunidades.\n")
print("Fuente: elaboración propia.")
_RED.__exit__(None, None, None)
sys.stdout.write(anchos(numeros(_BUF.getvalue())))   # punto decimal y anchos de columna (formato_cuadros)
