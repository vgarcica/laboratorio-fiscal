"""Pruebas de robustez de la parte de comportamiento (decisión b): el caso central reproduce las cifras del artículo."""
import csv
import subprocess
import sys
from pathlib import Path

import pytest

from motor import banda_conductual as B
from motor import robustez_comportamiento as R
from borradores import BORRADOR_IP, DATOS_BORRADOR  # noqa: E402

RAIZ = Path(__file__).resolve().parent.parent
V = {(r["prueba"], r["variante"], r["indicador"]): float(r["valor"])
     for r in csv.DictReader(open(RAIZ / "datos" / "robustez_comportamiento.csv", encoding="utf-8"))}


def test_ipc_de_diciembre():
    I = R.ipc()
    assert sorted(I) == list(range(2011, 2025)) and I[2024] / I[2012] == pytest.approx(1.235, abs=0.001)


def test_umbral_central_reproduce_la_banda():
    T = {(int(r["anio"]), r["ccaa"]): float(r["tipo_con_limite"])
         for r in csv.DictReader(open(RAIZ / "datos" / "tipo_simulado_ccaa.csv", encoding="utf-8"))}
    c, b = R.compensacion(0.05, T), B.compensacion()
    for k in ("subidas", "bajadas"):
        assert c[k]["n"] == b[k]["n"] and c[k]["agregada"] == pytest.approx(b[k]["agregada"], abs=1e-9)
        assert c[k]["q1"] == pytest.approx(b[k]["q1"]) and c[k]["q3"] == pytest.approx(b[k]["q3"])
    assert 100 * c["semielasticidad"] == pytest.approx(-49.2, abs=0.5)
    assert [R.compensacion(u, T)["subidas"]["n"] for u in R.UMBRALES] == [14, 10, 10]


def test_central_del_csv_coincide_con_los_resultados_publicados():
    base = {(r["muestra"], r["regresor"], r["resultado"]): r for r in
            csv.DictReader(open(RAIZ / "datos" / "respuesta_base_ip.csv", encoding="utf-8"))}
    assert V[("distribucion", "nominal", "base_ip_lbi_beta")] == pytest.approx(
        float(base[("todas", "tipo_con_limite", "lbi")]["beta_pct_por_pp"]), abs=0.01)
    mov = {(r["resultado"], r["muestra"]): r for r in
           csv.DictReader(open(RAIZ / "datos" / "movilidad_irpf_resultados.csv", encoding="utf-8"))}
    assert V[("distribucion", "nominal", "movilidad_n601_beta")] == pytest.approx(float(mov[("n601", "todas")]["beta_ip_pct_pp"]), abs=0.01)
    assert V[("donantes_6", "sin cambios (central)", "k")] == 7 and V[("donantes_5.5", "sin reforma (5 %)", "k")] == 7
    assert V[("donantes_6", "sin cambios (central)", "MAD_bi_ahorro601_p")] == pytest.approx(1 / 8)


def test_anexo_c_se_genera():
    s = subprocess.run([sys.executable, str(RAIZ / "herramientas" / "anexo_c.py")], capture_output=True, check=True,
                       env={"PYTHONIOENCODING": "utf-8", **__import__("os").environ}).stdout.decode("utf-8")
    s = s.replace(" ", " ")                 # espacios duros de los cuadros (formato_cuadros)
    assert "Cuadro C1" in s and s.count("\n| ") == 24 and "+76 % (p = 0.009)" in s
    # cuadro C2: validación de la banda (motor.banda_conductual.validacion)
    assert "Cuadro C2" in s and "| −23 % (−12 a −31) |" in s and "8 de 10 (p = 0.055)" in s and "| −16 % |" in s


@pytest.mark.skipif(not BORRADOR_IP.exists(), reason="borrador privado: no está en el repositorio")
def test_el_borrador_lleva_el_anexo_c_generado():
    """El borrador se compara con los datos con los que se escribió, no con los vigentes."""
    guion = RAIZ / "herramientas" / "anexo_c.py"
    codigo = guion.read_text(encoding="utf-8").replace('RAIZ / "datos"', f"pathlib.Path({str(DATOS_BORRADOR)!r})")
    prologo = (f"import sys, pathlib; sys.path.insert(0, {str(RAIZ)!r}); __file__ = {str(guion)!r}\n"
               f"from motor import banda_conductual as _b; _b.DATOS = pathlib.Path({str(DATOS_BORRADOR)!r})\n")
    s = subprocess.run([sys.executable, "-"], input=(prologo + codigo).encode("utf-8"), capture_output=True, check=True,
                       env={"PYTHONIOENCODING": "utf-8", **__import__("os").environ}).stdout.decode("utf-8")
    texto = BORRADOR_IP.read_text(encoding="utf-8")
    assert s.strip().replace("\r", "") in texto.replace("\r", "")
    for frase in ("+73 % con la distribución en euros reales", "con el 2 % entran cuatro", "no puede bajar de 0.125"):
        assert frase in texto
