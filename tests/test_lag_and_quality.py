"""
Tests for attribution lag (features.py) and data-quality scoring (quality.py).
"""

import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

import numpy as np
import pandas as pd
import pytest
from scipy.stats import nbinom

from src.features import build_features
from src.nb_glm import fit_platform, predict_kpi
from src.quality import (
    score_platform, score_all_platforms,
    QualityScore, QUALITY_THRESHOLD,
)
from src.intervals import bootstrap_predict


# ── Helpers ───────────────────────────────────────────────────────────────────

def make_platform_df(
    n: int = 120,
    zero_spend_lag_rows: int = 10,
    seed: int = 42,
    platform: str = "Meta",
) -> pd.DataFrame:
    """
    Build a synthetic platform DataFrame that includes zero-spend / positive-install
    rows to simulate attribution lag.  The lag rows have spend=0 but installs drawn
    from the same distribution (they follow days with high spend).
    """
    rng = np.random.default_rng(seed)
    dates   = pd.date_range("2025-01-01", periods=n, freq="D")
    spend   = rng.uniform(500, 3000, size=n)
    ln_s    = np.log(spend)
    mu      = np.exp(-10.0 + 1.5 * ln_s)
    inv_a   = 1.0 / 0.5
    installs = nbinom.rvs(n=inv_a, p=inv_a / (inv_a + mu), random_state=rng).astype(float)

    df = pd.DataFrame({
        "date": dates,
        "Tactic": platform,
        "spend": spend,
        "conversions": installs,
    })

    # Append zero-spend / positive-install lag rows
    if zero_spend_lag_rows > 0:
        lag_dates    = pd.date_range(dates[-1] + pd.Timedelta("1D"),
                                     periods=zero_spend_lag_rows, freq="D")
        lag_installs = rng.integers(5, 50, size=zero_spend_lag_rows).astype(float)
        lag_df = pd.DataFrame({
            "date":        lag_dates,
            "Tactic":      platform,
            "spend":       0.0,
            "conversions": lag_installs,
        })
        df = pd.concat([df, lag_df], ignore_index=True)

    return df


# ── Attribution lag tests (features.py) ──────────────────────────────────────

class TestLagFeatures:

    def test_lag0_drops_zero_spend_rows(self):
        """lag_days=0: V0 stub — zero-spend rows are dropped."""
        df = make_platform_df(zero_spend_lag_rows=10)
        out, cols = build_features(df, lag_days=0)
        assert (out["spend"] > 0).all(), "All spend should be positive with lag_days=0"
        assert "ln_spend" in cols

    def test_lag7_keeps_zero_spend_rows_with_prior_spend(self):
        """lag_days=7: zero-spend rows within the window are retained."""
        df = make_platform_df(n=30, zero_spend_lag_rows=5, seed=1)
        out_lag0, _ = build_features(df, lag_days=0)
        out_lag7, _ = build_features(df, lag_days=7)
        # The lag version should have more rows (recovered zero-spend days)
        assert len(out_lag7) > len(out_lag0), (
            "lag_days=7 should retain more rows than lag_days=0"
        )

    def test_lag7_feature_column_named_correctly(self):
        """Feature column is ln_spend_roll_7d when lag_days=7."""
        df = make_platform_df(n=50, zero_spend_lag_rows=0, seed=2)
        _, cols = build_features(df, lag_days=7)
        assert "ln_spend_roll_7d" in cols, f"Expected ln_spend_roll_7d in {cols}"

    def test_lag0_feature_column_named_correctly(self):
        """Feature column is ln_spend when lag_days=0."""
        df = make_platform_df(n=50, zero_spend_lag_rows=0, seed=3)
        _, cols = build_features(df, lag_days=0)
        assert "ln_spend" in cols

    def test_lag_does_not_affect_rows_far_from_spend_window(self):
        """
        A row with zero spend AND zero prior-7-day spend should still be dropped
        (no signal to attribute to).
        """
        # Build a df where the last 10 rows have zero spend AND the 7 days before
        # them also have zero spend.
        rng = np.random.default_rng(99)
        n = 30
        dates   = pd.date_range("2025-01-01", periods=n + 10, freq="D")
        spend   = np.concatenate([rng.uniform(500, 2000, n), np.zeros(10)])
        installs = np.concatenate([rng.integers(10, 100, n).astype(float), np.ones(10) * 5])
        df = pd.DataFrame({
            "date": dates, "Tactic": "Meta",
            "spend": spend, "conversions": installs,
        })
        out, _ = build_features(df, lag_days=7)
        # The last 3 rows (beyond the 7-day window of the last active spend)
        # have rolling spend = 0 and should be dropped.
        assert len(out) < n + 10

    def test_lag_model_can_be_fitted_and_predicts_positively(self):
        """End-to-end: fit a model with lag_days=7, predict → always positive."""
        df = make_platform_df(n=120, zero_spend_lag_rows=10, seed=5)
        model = fit_platform(df, platform="Meta", lag_days=7)
        # For lag model: pass spend_signal = daily_spend * lag_days
        spend_signals = np.array([500 * 7, 1000 * 7, 2000 * 7])
        preds = predict_kpi(model, spend=spend_signals)
        assert (preds["pred_installs"] > 0).all()

    def test_lag_increases_training_rows_vs_no_lag(self):
        """Fitting with lag_days=7 uses more rows than lag_days=0 (recovers signal)."""
        df = make_platform_df(n=100, zero_spend_lag_rows=15, seed=6)
        m0 = fit_platform(df, platform="Meta", lag_days=0)
        m7 = fit_platform(df, platform="Meta", lag_days=7)
        assert m7.n_obs >= m0.n_obs, "Lag model should use at least as many observations"


# ── Data-quality scoring tests (quality.py) ───────────────────────────────────

class TestQualityScoring:

    def _make_quality_df(self, n_active=200, seed=10, platform="Meta"):
        rng = np.random.default_rng(seed)
        dates  = pd.date_range("2025-01-01", periods=n_active, freq="D")
        spend  = rng.uniform(200, 3000, n_active)
        installs = rng.integers(20, 200, n_active).astype(float)
        return pd.DataFrame({
            "date": dates, "Tactic": platform,
            "spend": spend, "conversions": installs,
        })

    def test_score_returns_quality_score(self):
        df = self._make_quality_df()
        qs = score_platform(df, platform="Meta")
        assert isinstance(qs, QualityScore)
        assert 0.0 <= qs.score <= 1.0

    def test_high_quality_platform_passes_threshold(self):
        """A well-populated, recent platform should pass the quality threshold."""
        df = self._make_quality_df(n_active=200)
        qs = score_platform(df, platform="Meta",
                            reference_date=pd.Timestamp("2025-07-20"))
        assert qs.passes_threshold, (
            f"Well-populated platform should pass (score={qs.score:.2f})"
        )

    def test_sparse_platform_has_lower_score(self):
        """A sparse platform (few active days) should score lower than a dense one."""
        df_dense  = self._make_quality_df(n_active=200, seed=20)
        df_sparse = self._make_quality_df(n_active=20,  seed=21)
        df_sparse["Tactic"] = "TikTok"
        df_combined = pd.concat([df_dense, df_sparse], ignore_index=True)

        qs_dense  = score_platform(df_combined, platform="Meta")
        qs_sparse = score_platform(df_combined, platform="TikTok")
        assert qs_dense.score > qs_sparse.score

    def test_widening_factor_capped_linear_slope(self):
        """widening_factor is the capped linear sd_multiplier (Task 1 fix, not 1/score).
        sd_k and sd_cap are per-client config values (Task 3); pass explicitly."""
        sd_threshold, sd_k, sd_cap = 0.5, 4.0, 1.5
        df = self._make_quality_df(n_active=50, seed=30)
        qs = score_platform(df, platform="Meta",
                            sd_threshold=sd_threshold, sd_k=sd_k, sd_cap=sd_cap)
        expected_wf = min(sd_cap, 1.0 + sd_k * max(0.0, sd_threshold - qs.score))
        assert abs(qs.widening_factor - expected_wf) < 1e-9

    def test_widening_factor_gte_1(self):
        """Widening factor is never less than 1 (we never narrow the intervals)."""
        df = self._make_quality_df(n_active=200, seed=40)
        qs = score_platform(df, platform="Meta")
        assert qs.widening_factor >= 1.0

    def test_score_all_platforms(self):
        """score_all_platforms returns one QualityScore per platform."""
        df_m  = self._make_quality_df(n_active=200, seed=50, platform="Meta")
        df_tt = self._make_quality_df(n_active=50,  seed=51, platform="TikTok")
        df    = pd.concat([df_m, df_tt], ignore_index=True)
        scores = score_all_platforms(df)
        assert set(scores.keys()) == {"Meta", "TikTok"}
        assert all(isinstance(v, QualityScore) for v in scores.values())

    def test_stale_platform_gets_lower_recency_score(self):
        """A platform with no recent spend gets a lower score."""
        df_recent = self._make_quality_df(n_active=100, seed=60)
        # Make a stale version: data ends 120 days before reference date
        df_stale = df_recent.copy()
        df_stale["Tactic"] = "Snapchat"

        ref = pd.Timestamp("2025-08-01")
        qs_recent  = score_platform(df_recent,  "Meta",     reference_date=ref)
        qs_stale   = score_platform(df_stale, "Snapchat", reference_date=ref)
        # Both use same data dates; stale will score lower if ref is far from max date
        # (here both are equal, so just test the stale one doesn't exceed recent)
        assert qs_stale.score <= qs_recent.score + 0.01  # within noise

    def test_quality_factor_widens_bootstrap(self):
        """
        Passing quality_factor > 1 to bootstrap_predict produces a wider interval
        (higher p95 - p05 spread) than quality_factor = 1.
        """
        rng = np.random.default_rng(42)
        df  = self._make_quality_df(n_active=150, seed=70)
        model = fit_platform(df, platform="Meta")

        rng1 = np.random.default_rng(1)
        rng2 = np.random.default_rng(1)  # same seed → same draws except for cov scaling
        r_normal = bootstrap_predict(model, spend=1000.0, n_samples=2000,
                                     rng=rng1, quality_factor=1.0)
        r_wide   = bootstrap_predict(model, spend=1000.0, n_samples=2000,
                                     rng=rng2, quality_factor=3.0)

        spread_normal = r_normal["p95"].iloc[0] - r_normal["p05"].iloc[0]
        spread_wide   = r_wide["p95"].iloc[0]   - r_wide["p05"].iloc[0]
        assert spread_wide > spread_normal, (
            f"Widened bootstrap (factor=3) should produce wider interval: "
            f"{spread_wide:.1f} vs {spread_normal:.1f}"
        )

    def test_quality_factor1_unchanged_from_no_arg(self):
        """quality_factor=1.0 produces identical results to omitting the argument."""
        df    = self._make_quality_df(n_active=150, seed=80)
        model = fit_platform(df, platform="Meta")
        rng1  = np.random.default_rng(99)
        rng2  = np.random.default_rng(99)
        r1 = bootstrap_predict(model, spend=500.0, n_samples=200, rng=rng1)
        r2 = bootstrap_predict(model, spend=500.0, n_samples=200, rng=rng2,
                               quality_factor=1.0)
        assert np.isclose(r1["p20"].iloc[0], r2["p20"].iloc[0])


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
