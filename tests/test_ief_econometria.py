"""Pruebas unitarias del estimador FE within + EE agrupados y del control de divulgación
de herramientas/ief/estimacion_articulo_a.py (sin leer microdatos reales)."""
import numpy as np

from herramientas.ief.estimacion_articulo_a import fe_ols_cluster, pretrend_wald_p, run_ddd_event_study
from herramientas.ief.fase2_articulo_a import pooled_ols_cluster
from herramientas.ief.blindaje_tier1_articulo_a import exact_fisher_ri_ddd, fe_ols_two_way_cluster_var


def test_exact_fisher_ri_detecta_efecto_fuerte():
    rng = np.random.default_rng(99)
    ccaa_list = ["01", "02", "03", "04", "05", "06", "07", "08", "09", "10", "11", "12", "13", "14", "17"]
    cc, an, ex, y = [], [], [], []
    for c in ccaa_list:
        for e in (0, 1):
            for a in (2021, 2023):
                n = 40
                ef = -0.15 if (c in ("13", "01", "12") and e == 1 and a == 2023) else 0.0
                cc.extend([c] * n)
                an.extend([a] * n)
                ex.extend([e] * n)
                y.extend((ef + rng.normal(0.0, 0.05, size=n)).tolist())
    ri = exact_fisher_ri_ddd(np.array(cc, dtype=object), np.array(an), np.array(ex), np.array(y), 2023, 2021)
    assert ri["ok"]
    assert ri["n_perms"] == 455
    assert ri["p_ri_w_2s"] < 0.01
    assert ri["rank_mad_13"] == 1


def test_fe_ols_cluster_ccaa_tier():
    rng = np.random.default_rng(11)
    G, T = 300, 4
    ids = np.repeat(np.arange(G), T)
    cids = np.repeat(np.arange(G) % 20, T)
    x = rng.normal(0.0, 1.0, size=G * T)
    y = rng.normal(0.0, 2.0, size=G)[ids] + 1.5 * x + rng.normal(0.0, 0.3, size=G * T)
    res = fe_ols_two_way_cluster_var(ids, cids, y, x[:, None], k_interest=1)
    assert res["ok"] and res["C"] == 20
    assert abs(res["coef"][0] - 1.5) < 0.08


def test_pooled_ols_cluster_recupera_efecto():
    rng = np.random.default_rng(7)
    G, T = 500, 5
    ids = np.repeat(np.arange(G), T)
    x = rng.normal(0.0, 1.0, size=G * T)
    u_g = rng.normal(0.0, 1.0, size=G)[ids]
    y = 1.5 - 0.8 * x + u_g + rng.normal(0.0, 0.3, size=G * T)
    X = np.column_stack([x, np.ones(G * T)])
    res = pooled_ols_cluster(ids, y, X, k_interest=2)
    assert res["ok"]
    assert res["G"] == G and res["N"] == G * T
    assert abs(res["coef"][0] - (-0.8)) < 0.08
    assert abs(res["coef"][1] - 1.5) < 0.15


def test_fe_ols_cluster_recupera_efecto_conocido():
    rng = np.random.default_rng(42)
    G = 400
    T = 6
    ids = np.repeat(np.arange(G), T)
    t = np.tile(np.arange(T), G)
    alpha = rng.normal(0.0, 5.0, size=G)[ids]
    x1 = rng.normal(0.0, 1.0, size=G * T)
    x2 = (t >= 3).astype(float)
    eps = rng.normal(0.0, 0.2, size=G * T)
    y = alpha + 2.5 * x1 - 1.2 * x2 + eps
    X = np.column_stack([x1, x2])
    res = fe_ols_cluster(ids, y, X, k_interest=2)
    assert res["ok"]
    assert res["G"] == G
    assert res["N"] == G * T
    assert abs(res["coef"][0] - 2.5) < 0.03
    assert abs(res["coef"][1] - (-1.2)) < 0.05
    assert res["p"][0] < 1e-10


def test_ddd_event_study_sin_tendencias_previas():
    rng = np.random.default_rng(123)
    anios_lista = list(range(2016, 2024))
    T = len(anios_lista)
    G = 600
    ids = np.repeat(np.arange(G), T)
    anios = np.tile(np.array(anios_lista), G)
    ccaa = np.repeat(rng.integers(0, 6, size=G), T)
    trat = (ccaa < 2).astype(np.int8)
    exp = np.repeat(rng.integers(0, 2, size=G), T).astype(np.int8)
    w = np.repeat(rng.uniform(0.5, 3.0, size=G), T)

    alpha = rng.normal(0.0, 4.0, size=G)[ids]
    # Shock común por año y CCAA + shock común por exposición y año
    cc_t = 0.3 * (ccaa + 1) * (anios - 2016)
    ex_t = -0.4 * exp * (anios - 2016)
    # Efecto causal puro solo en 2022 (+3.0) y 2023 (+5.0)
    efecto = np.where((trat == 1) & (exp == 1) & (anios == 2022), 3.0, 0.0)
    efecto += np.where((trat == 1) & (exp == 1) & (anios == 2023), 5.0, 0.0)
    y = alpha + cc_t + ex_t + efecto + rng.normal(0.0, 0.8, size=G * T)

    res = run_ddd_event_study(ids, anios, ccaa, trat, exp, y, w, anios_lista, ref_anio=2021)
    assert res["ok"]
    idx22 = res["event_years"].index(2022)
    idx23 = res["event_years"].index(2023)
    assert abs(res["coef"][idx22] - 3.0) < 0.35
    assert abs(res["coef"][idx23] - 5.0) < 0.35
    assert res["pre_p"] > 0.05  # sin tendencias previas
    F, p = pretrend_wald_p(res, 5)
    assert np.isfinite(F) and p > 0.05
