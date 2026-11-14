import pytest

from motor import ip, isd, escenario


def test_escalar_tarifa_reintegra_cuotas():
    t = ip.tarifa_ip_estatal(2025)
    t2 = ip.escalar_tarifa(t, 1.1)
    for b in (0, 200_000, 1e6, 5e6, 20e6):
        assert t2.cuota(b) == pytest.approx(1.1 * t.cuota(b), abs=0.05)


def _args(**kw):
    base = dict(anio=2025, factor_tipos=None, bonif=None, minimo=None, rendimiento=None, grupo="II", donacion=False)
    base.update(kw)
    return type("A", (), base)


def test_escenario_ip_neutro():
    f = escenario.correr_ip(_args(factor_tipos=1.0), ["CAT", "MAD"], [3e6, 40e6])
    assert all(abs(r["escenario"] - r["actual"]) < 0.05 for r in f)


def test_escenario_ip_madrid_bonificacion_variable_absorbe_subida():
    # Con bonificación "diferencia IP−ITSGF", subir tipos no cambia lo que paga el contribuyente.
    f = escenario.correr_ip(_args(factor_tipos=1.2), ["MAD"], [10e6])
    assert f[0]["escenario"] == pytest.approx(f[0]["actual"], abs=0.05)


def test_escenario_ip_subida_catalana_reduce_itsgf():
    # Cataluña a 40 M€ paga ITSGF residual: subir el IP lo desplaza del Estado a la CCAA.
    f = escenario.correr_ip(_args(factor_tipos=1.2), ["CAT"], [40e6])[0]
    assert f["d_estado"] < 0 < f["d_ccaa"]


def test_escenario_isd_quitar_bonificacion_madrid():
    a = _args(anio=2026, bonif=0.0)
    f = escenario.correr_isd(a, ["MAD"], [800e3])[0]
    l = isd.liquidar(isd.Heredero(800e3, "II", 30), "MAD", 2026)
    assert f["escenario"] == pytest.approx(l.cuota_tributaria, abs=0.01)
