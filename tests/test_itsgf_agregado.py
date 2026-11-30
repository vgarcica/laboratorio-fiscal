"""Apartado 5.2: lo que recaudó el ITSGF frente al efecto mecánico (motor.itsgf_agregado). Las cifras del borrador
salen del módulo."""
from pathlib import Path

import pytest

from motor import itsgf_agregado as I

RAIZ = Path(__file__).resolve().parent.parent


def m(x):
    """Formato del artículo: sin separador de millares en cuatro cifras, espacio duro en cinco o más."""
    d = f"{x:.0f}"
    return d if len(d) <= 4 else f"{x:,.0f}".replace(",", " ")


def test_serie_y_desviacion_del_itsgf():
    tot, filas, itsgf_mec = I.analizar()
    assert [round(tot[a]) for a in I.ANIOS] == [1285, 1784, 1869, 2104]
    f22 = filas[0]
    assert round(f22["delta_obs"]) == 500 and round(f22["delta_mecanico"]) == 502
    assert round(f22["itsgf"]) == 597 and round(itsgf_mec) == 612
    assert round(100 * (f22["itsgf"] / itsgf_mec - 1)) == -2
    resto = sum(f["resto"] for f in filas)
    assert round(-resto) == 70 and round(-100 * resto / tot[2024]) == 3
    mad = {f["anio"]: f for f in filas}
    assert round(100 * (mad[2023]["crec_comun"] - (mad[2023]["mad"] / mad[2023]["mad_prev"] - 1))) == 5
    assert round(100 * (mad[2024]["crec_comun"] - (mad[2024]["mad"] / mad[2024]["mad_prev"] - 1))) == 6
    # el ITSGF de 2022 por comunidad suma lo publicado (623,6 M€ con Ceuta, Melilla y no residentes)
    obs = I.observado()
    assert sum(v[1] for v in obs[2022].values()) + 26.2 == pytest.approx(623.6, abs=0.3)


@pytest.mark.skipif(not (RAIZ / "docs" / "patrimonio" / "borrador_articulo_IP.md").exists(), reason="borrador privado: no está en el repositorio")
def test_el_borrador_lleva_las_cifras():
    texto = (RAIZ / "docs" / "patrimonio" / "borrador_articulo_IP.md").read_text(encoding="utf-8")
    tot, filas, itsgf_mec = I.analizar()
    for a in I.ANIOS:
        assert f"{m(tot[a])} M€" in texto
    assert f"aportó {filas[0]['itsgf']:.0f} M€, frente a {itsgf_mec:.0f} M€" in texto
    assert "(597 frente a 612 M€)" in texto and "70 M€ por debajo de lo esperado" in texto
