"""
Tests for src/nb_glm.py — verified on synthetic data with known ground truth.

Synthetic setup: installs ~ NB(mu=exp(a + b*ln(spend)), alpha)
with known a, b so we can check the fitter recovers reasonable estimates.
"""

import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

import numpy as np
import pandas as pd
import pytest
from scipy.stats import nbinom

from src.nb_glm import fit_platform, fit_all_platforms, predict_kpi, PlatformModel


# ── Synthetic data helpers ────────────────────────────────────────────────────

def make_synthetic(
    n: int = 200,
    intercept: float = -5.0,
    slope: float = 2.0,
    alpha: float = 0.5,
    seed: int = 42,
    platform: str = "Meta",
    spend_range: tuple = (100, 3000),
) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    dates = pd.date_range("2025-04-01", periods=n, freq="D")
    spend = rng.uniform(*spend_range, size=n)
    ln_s  = np.log(spend)
    mu    = np.exp(intercept + slope * ln_s)
    # NB: n_param=1/alpha, p=n_param/(n_param+mu)
    inv_a = 1.0 / alpha
    p_nb  = inv_a / (inv_a + mu)
    installs = nbinom.rvs(n=inv_a, p=p_nb, random_state=rng)
    return pd.DataFrame({
        "date": dates,
        "Tactic": platform,
        "spend": spend,
        "conversions": installs.astype(float),
    })


# ── fit_platform tests ────────────────────────────────────────────────────────

def test_fit_platform_returns_platform_model():
    df = make_synthetic()
    model = fit_platform(df, platform="Meta")
    assert isinstance(model, PlatformModel)
    assert model.platform == "Meta"
    assert model.n_obs > 0
    assert model.alpha > 0


def test_fit_platform_recovers_slope_direction():
    """Higher spend → more installs (positive slope)."""
    df = make_synthetic(n=300, slope=2.0, seed=1)
    model = fit_platform(df, platform="Meta")
    # Slope is the second param (after intercept)
    assert model.params[1] > 0, "Slope should be positive"


def test_fit_platform_predictions_always_positive():
    """NB mean = exp(linear predictor) → never negative (decision 5.1)."""
    df = make_synthetic(n=200, seed=2)
    model = fit_platform(df, platform="Meta")
    preds = predict_kpi(model, spend=np.array([50, 100, 500, 2000, 5000]))
    assert (preds["pred_installs"] > 0).all()


def test_fit_platform_cpi_always_defined():
    """CPI = spend / pred_installs — always defined since pred > 0 (V0 fix)."""
    df = make_synthetic(n=200, seed=3)
    model = fit_platform(df, platform="Meta")
    preds = predict_kpi(model, spend=np.array([10, 50, 100, 500, 5000]))
    assert preds["pred_CPI"].notna().all()
    assert (preds["pred_CPI"] > 0).all()


def test_fit_all_platforms_returns_all():
    dfs = [make_synthetic(n=150, platform=p, seed=i)
           for i, p in enumerate(["Meta", "TikTok", "Snapchat"])]
    df = pd.concat(dfs, ignore_index=True)
    models = fit_all_platforms(df)
    assert set(models.keys()) == {"Meta", "TikTok", "Snapchat"}


def test_platform_separation():
    """Each platform gets its own slope — model separation, not pooled dummies."""
    df_meta = make_synthetic(n=200, platform="Meta",   slope=2.0, intercept=-5.0, seed=10)
    df_tt   = make_synthetic(n=200, platform="TikTok", slope=3.0, intercept=-8.0, seed=11)
    df = pd.concat([df_meta, df_tt], ignore_index=True)
    models = fit_all_platforms(df)
    # Slopes should differ (different ground truth)
    meta_slope   = models["Meta"].params[1]
    tiktok_slope = models["TikTok"].params[1]
    # They may not be exactly 2 and 3, but they should differ
    assert abs(meta_slope - tiktok_slope) > 0.1


def test_kpi_parameterisation():
    """target_col and cost_label are carried through correctly."""
    df = make_synthetic(n=150, seed=20)
    df = df.rename(columns={"conversions": "signups"})
    model = fit_platform(
        df, platform="Meta",
        target_col="signups", kpi_label="signups", cost_label="CPA",
    )
    assert model.kpi_col == "signups"
    assert model.cost_label == "CPA"
    preds = predict_kpi(model, spend=500.0)
    assert "pred_CPA" in preds.columns


def test_day_of_week_flag_adds_features():
    df = make_synthetic(n=200, seed=30)
    model_no_dow = fit_platform(df, platform="Meta", include_dow=False)
    model_dow    = fit_platform(df, platform="Meta", include_dow=True)
    # DOW model has more features (ln_spend + 6 dow dummies)
    assert len(model_dow.feature_cols) > len(model_no_dow.feature_cols)
    assert model_dow.include_dow is True


# ── predict_kpi tests ─────────────────────────────────────────────────────────

def test_predict_kpi_scalar():
    df = make_synthetic(n=150, seed=40)
    model = fit_platform(df, platform="Meta")
    result = predict_kpi(model, spend=500.0)
    assert len(result) == 1
    assert result["spend"].iloc[0] == 500.0


def test_predict_kpi_array():
    df = make_synthetic(n=150, seed=41)
    model = fit_platform(df, platform="Meta")
    spend = np.array([100, 500, 1000, 2000])
    result = predict_kpi(model, spend=spend)
    assert len(result) == 4


def test_predict_kpi_monotone_installs():
    """Higher spend → more predicted installs (log-linear, positive slope)."""
    df = make_synthetic(n=300, slope=2.0, seed=50)
    model = fit_platform(df, platform="Meta")
    spend = np.array([100, 500, 1000, 2000])
    result = predict_kpi(model, spend=spend)
    assert (result["pred_installs"].diff().dropna() > 0).all()


def test_predict_kpi_monotone_cpi():
    """Higher spend → lower CPI (diminishing returns, log-linear)."""
    df = make_synthetic(n=300, slope=2.0, seed=51)
    model = fit_platform(df, platform="Meta")
    spend = np.array([100, 500, 1000, 2000])
    result = predict_kpi(model, spend=spend)
    assert (result["pred_CPI"].diff().dropna() < 0).all()


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
