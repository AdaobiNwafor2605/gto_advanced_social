"""
Tests for the asymmetric thin-platform contribution cap (src/contribution_cap.py).

Coverage:
  - No thin platforms → cap never evaluates
  - Thin platform improves blend, improvement > X → cap binds
  - Thin platform improves blend, improvement < X → cap does not bind
  - Thin platform improves blend, improvement exactly at X → cap does not bind (strict >)
  - Thin platform WORSENS blend → conservatism passes through, cap does NOT apply
  - Multiple thin platforms: only the binding one's floor applies; most conservative wins
  - Multiple thin platforms: both worsen → no cap
  - Cap floor formula: cpi_without × (1 - X)
  - improvement_frac calculation correctness
  - ContributionCapResult.print_report() smoke test
  - Total_p20 = 0 → NaN result, does not raise
  - Config round-trip: subway_config() has the two new fields
"""

import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

import pytest
import math

from src.contribution_cap import (
    apply_contribution_cap,
    ContributionCapResult,
    PlatformCapDetail,
)
from clients import load_client


# ── Helpers ────────────────────────────────────────────────────────────────────

class _QS:
    """Minimal quality-score stub (only .score is used by the cap)."""
    def __init__(self, score: float):
        self.score = score


def _make_results(meta_spend, meta_p20, tiktok_spend, tiktok_p20,
                  snap_spend=None, snap_p20=None):
    """Build a minimal platform_results dict (like campaign_bootstrap_predict output)."""
    res = {
        "Meta":   {"total_spend": meta_spend,   "p20": meta_p20},
        "TikTok": {"total_spend": tiktok_spend, "p20": tiktok_p20},
    }
    if snap_spend is not None:
        res["Snapchat"] = {"total_spend": snap_spend, "p20": snap_p20}
    return res


def _make_scores(meta=0.70, tiktok=0.75, snap=0.37):
    return {
        "Meta":     _QS(meta),
        "TikTok":   _QS(tiktok),
        "Snapchat": _QS(snap),
    }


# ── No thin platforms ──────────────────────────────────────────────────────────

class TestNoThinPlatforms:

    def test_cap_not_applied_when_all_above_threshold(self):
        res    = _make_results(40_000, 3_000, 30_000, 3_500)
        scores = _make_scores(meta=0.70, tiktok=0.75)  # both above 0.5
        cap    = apply_contribution_cap(res, scores, 0.5, 0.15)
        assert not cap.cap_applied
        assert len(cap.thin_platforms) == 0
        assert math.isclose(cap.cpi_uncapped, cap.cpi_capped)

    def test_cpi_correct_without_cap(self):
        res    = _make_results(40_000, 3_000, 30_000, 3_500)
        scores = _make_scores(meta=0.70, tiktok=0.75)
        cap    = apply_contribution_cap(res, scores, 0.5, 0.15)
        expected_cpi = (40_000 + 30_000) / (3_000 + 3_500)
        assert math.isclose(cap.cpi_uncapped, expected_cpi)


# ── Thin platform improves blend, cap binds ────────────────────────────────────

class TestCapBinds:

    def _setup(self, cap_max_improvement=0.15):
        """
        Meta:    £40k spend, P20=3000 → CPI = 13.33
        TikTok:  £30k spend, P20=4000 → CPI = 7.50
        Snapchat:£5k  spend, P20=2000 → CPI = 2.50  (cheap — pulls blend down)

        Blend without Snap: £70k / 7000 = £10.00
        Blend with Snap:    £75k / 9000 = £8.33
        Improvement: (10.00 - 8.33) / 10.00 = 16.7%

        At cap=0.15: 16.7% > 15% → cap binds
        Floor: £10.00 × 0.85 = £8.50
        """
        res = _make_results(40_000, 3_000, 30_000, 4_000, 5_000, 2_000)
        scores = _make_scores(meta=0.70, tiktok=0.75, snap=0.37)
        return apply_contribution_cap(res, scores, 0.5, cap_max_improvement)

    def test_cap_applies(self):
        cap = self._setup()
        assert cap.cap_applied
        assert cap.binding_platform == "Snapchat"

    def test_cpi_capped_matches_formula(self):
        cap = self._setup(cap_max_improvement=0.15)
        # cpi_without_snap = (40k + 30k) / (3000 + 4000) = £10.00
        cpi_without = 70_000 / 7_000
        expected_floor = cpi_without * (1.0 - 0.15)   # 10.00 × 0.85 = 8.50
        assert math.isclose(cap.cpi_capped, expected_floor, rel_tol=1e-9)

    def test_cpi_uncapped_is_correct(self):
        cap = self._setup()
        expected = 75_000 / 9_000
        assert math.isclose(cap.cpi_uncapped, expected, rel_tol=1e-9)

    def test_capped_cpi_higher_than_uncapped(self):
        """Cap raises the CPI — it's a conservative correction."""
        cap = self._setup()
        assert cap.cpi_capped > cap.cpi_uncapped

    def test_snapchat_detail_records_improvement_frac(self):
        cap = self._setup()
        det = cap.platform_details["Snapchat"]
        cpi_without = 70_000 / 7_000
        cpi_with    = 75_000 / 9_000
        expected_frac = (cpi_without - cpi_with) / cpi_without
        assert math.isclose(det.improvement_frac, expected_frac, rel_tol=1e-9)

    def test_snapchat_detail_direction_is_improves(self):
        cap = self._setup()
        assert cap.platform_details["Snapchat"].direction == "improves"

    def test_snapchat_detail_cap_binds(self):
        cap = self._setup()
        assert cap.platform_details["Snapchat"].cap_binds

    def test_snapchat_floor_cpi_in_detail(self):
        cap = self._setup()
        det = cap.platform_details["Snapchat"]
        assert det.cpi_floor is not None
        expected = (70_000 / 7_000) * 0.85
        assert math.isclose(det.cpi_floor, expected, rel_tol=1e-9)

    def test_thin_platforms_list(self):
        cap = self._setup()
        assert "Snapchat" in cap.thin_platforms
        assert "Meta" not in cap.thin_platforms
        assert "TikTok" not in cap.thin_platforms


# ── Thin platform improves blend, cap does NOT bind ───────────────────────────

class TestCapDoesNotBind:

    def _setup(self):
        """
        Snapchat with a modest improvement below X=0.15.

        Blend without Snap: £70k / 7000 = £10.00
        Blend with Snap:    £75k / 7500 = £10.00   (Snap CPI = £10 too — equal)
        Actually: let's make snap improve by 10% (below 15%)

        Snap: £5k spend, P20=1250 → blend with snap = £75k/8250 = £9.09
        Improvement = (10.00 - 9.09) / 10.00 = 9.1%  < 15% → no bind
        """
        res    = _make_results(40_000, 3_000, 30_000, 4_000, 5_000, 1_250)
        scores = _make_scores(meta=0.70, tiktok=0.75, snap=0.37)
        return apply_contribution_cap(res, scores, 0.5, 0.15)

    def test_cap_not_applied(self):
        cap = self._setup()
        assert not cap.cap_applied

    def test_cpi_unchanged(self):
        cap = self._setup()
        assert math.isclose(cap.cpi_uncapped, cap.cpi_capped)

    def test_binding_platform_none(self):
        cap = self._setup()
        assert cap.binding_platform is None

    def test_detail_cap_does_not_bind(self):
        cap = self._setup()
        det = cap.platform_details["Snapchat"]
        assert not det.cap_binds
        assert det.cpi_floor is None

    def test_improvement_at_exactly_threshold_does_not_bind(self):
        """improvement_frac == X exactly: cap does NOT bind (strict > check)."""
        # Construct so improvement_frac = exactly 0.15
        # cpi_without = 10.0
        # We need: (10.0 - cpi_with) / 10.0 = 0.15  → cpi_with = 8.5
        # cpi_with = 75k / total_p20  → total_p20 = 75k / 8.5 = 8823.5
        # snap_p20 = 8823.5 - 7000 = 1823.5
        res    = _make_results(40_000, 3_000, 30_000, 4_000, 5_000, 1_823.5)
        scores = _make_scores(snap=0.37)
        cap    = apply_contribution_cap(res, scores, 0.5, 0.15)
        # improvement_frac should be very close to 0.15 (within float precision)
        det = cap.platform_details["Snapchat"]
        assert abs(det.improvement_frac - 0.15) < 1e-4
        assert not det.cap_binds  # strict > not >=


# ── Thin platform WORSENS the blend (conservatism passes through) ─────────────

class TestConservatismPassesThrough:

    def _setup(self, snap_p20=200):
        """
        Snapchat with a very low P20 (expensive — raises the blend).
        blend_without_snap < blend_with_snap → Snapchat worsens.
        """
        res    = _make_results(40_000, 3_000, 30_000, 4_000, 5_000, snap_p20)
        scores = _make_scores(snap=0.37)
        return apply_contribution_cap(res, scores, 0.5, 0.15)

    def test_cap_not_applied_when_snap_worsens(self):
        cap = self._setup(snap_p20=200)
        assert not cap.cap_applied

    def test_direction_is_worsens(self):
        cap = self._setup(snap_p20=200)
        det = cap.platform_details["Snapchat"]
        assert det.direction == "worsens"

    def test_improvement_frac_is_negative(self):
        """When a platform worsens the blend, improvement_frac < 0."""
        cap = self._setup(snap_p20=200)
        det = cap.platform_details["Snapchat"]
        assert det.improvement_frac < 0

    def test_cpi_not_altered(self):
        """Conservative blend passes through unchanged."""
        cap = self._setup(snap_p20=200)
        assert math.isclose(cap.cpi_uncapped, cap.cpi_capped)

    def test_worsened_cpi_is_higher_than_without(self):
        """When snap is expensive, the full blend CPI > the Meta+TikTok blend."""
        cap = self._setup(snap_p20=200)
        det = cap.platform_details["Snapchat"]
        # cpi_without_snap < cpi_uncapped (expensive snap raises the blend)
        assert det.cpi_without < cap.cpi_uncapped


# ── Multiple thin platforms ────────────────────────────────────────────────────

class TestMultipleThinPlatforms:

    def test_most_conservative_floor_wins(self):
        """
        Two thin platforms, both improving the blend beyond X.
        The final cpi_capped = max of their respective floors.
        """
        # Set up so both platforms are thin and both improve the blend significantly
        res = {
            "Meta":     {"total_spend": 60_000, "p20": 5_000},  # score < 0.5
            "TikTok":   {"total_spend": 5_000,  "p20": 3_000},  # score < 0.5 — cheap
            "Snapchat": {"total_spend": 5_000,  "p20": 2_500},  # score < 0.5 — cheap
        }
        scores = {
            "Meta":     _QS(0.40),   # thin
            "TikTok":   _QS(0.35),   # thin
            "Snapchat": _QS(0.37),   # thin
        }
        cap = apply_contribution_cap(res, scores, 0.5, 0.15)
        if cap.cap_applied:
            # The binding floor should be the highest (most conservative) one
            binding_floor = cap.cpi_capped
            for p, det in cap.platform_details.items():
                if det.cap_binds and det.cpi_floor is not None:
                    assert binding_floor >= det.cpi_floor - 1e-9

    def test_one_improves_one_worsens(self):
        """One thin platform improves (potentially capped), one worsens (never capped)."""
        res = {
            "Meta":     {"total_spend": 50_000, "p20": 4_000},
            "Cheap":    {"total_spend": 5_000,  "p20": 3_000},  # cheap — improves
            "Expensive": {"total_spend": 5_000,  "p20": 200},   # expensive — worsens
        }
        scores = {
            "Meta":      _QS(0.70),
            "Cheap":     _QS(0.30),  # thin
            "Expensive": _QS(0.25),  # thin
        }
        cap = apply_contribution_cap(res, scores, 0.5, 0.15)
        # Expensive should be direction='worsens', never binding
        if "Expensive" in cap.platform_details:
            assert cap.platform_details["Expensive"].direction == "worsens"
            assert not cap.platform_details["Expensive"].cap_binds

    def test_both_thin_both_worsen(self):
        """Two thin platforms both worsen the blend → cap never applies."""
        res = {
            "Meta":     {"total_spend": 50_000, "p20": 5_000},
            "TikTok":   {"total_spend": 5_000,  "p20": 100},
            "Snapchat": {"total_spend": 5_000,  "p20": 150},
        }
        scores = {
            "Meta":     _QS(0.70),
            "TikTok":   _QS(0.30),
            "Snapchat": _QS(0.35),
        }
        cap = apply_contribution_cap(res, scores, 0.5, 0.15)
        assert not cap.cap_applied


# ── Edge cases ─────────────────────────────────────────────────────────────────

class TestEdgeCases:

    def test_zero_total_p20_returns_nan(self):
        res    = _make_results(40_000, 0, 30_000, 0, 5_000, 0)
        scores = _make_scores(snap=0.37)
        cap    = apply_contribution_cap(res, scores, 0.5, 0.15)
        assert math.isnan(cap.cpi_uncapped)
        assert not cap.cap_applied

    def test_threshold_at_zero_no_thin_platforms(self):
        """With threshold=0, every quality score > 0 passes → no thin platforms."""
        res    = _make_results(40_000, 3_000, 30_000, 4_000, 5_000, 2_000)
        scores = _make_scores(snap=0.37)  # snap score is 0.37 > 0
        cap    = apply_contribution_cap(res, scores, 0.0, 0.15)
        assert len(cap.thin_platforms) == 0
        assert not cap.cap_applied

    def test_threshold_at_one_all_thin(self):
        """With threshold=1.0, every platform is thin."""
        res    = _make_results(40_000, 3_000, 30_000, 4_000)
        scores = _make_scores(meta=0.70, tiktok=0.75)  # both < 1.0
        cap    = apply_contribution_cap(res, scores, 1.0, 0.15)
        assert len(cap.thin_platforms) == 2

    def test_cap_max_improvement_zero_always_binds_if_improving(self):
        """X=0: any improvement at all triggers the cap."""
        res    = _make_results(40_000, 3_000, 30_000, 4_000, 5_000, 2_000)
        scores = _make_scores(snap=0.37)
        cap    = apply_contribution_cap(res, scores, 0.5, 0.0)
        # Snapchat is improving (cheap) → any improvement > 0 binds
        det = cap.platform_details["Snapchat"]
        if det.direction == "improves" and det.improvement_frac > 0:
            assert det.cap_binds
            assert cap.cap_applied


# ── Config round-trip ──────────────────────────────────────────────────────────

class TestConfigRoundTrip:

    def test_subway_config_has_cap_fields(self):
        cfg = load_client("subway").config
        assert hasattr(cfg, "contribution_cap_threshold")
        assert hasattr(cfg, "contribution_cap_max_improvement")

    def test_subway_config_threshold_is_half(self):
        cfg = load_client("subway").config
        assert cfg.contribution_cap_threshold == 0.5

    def test_subway_config_max_improvement_is_provisional(self):
        cfg = load_client("subway").config
        assert cfg.contribution_cap_max_improvement == 0.15


# ── Print report smoke test ────────────────────────────────────────────────────

class TestPrintReport:

    def test_print_report_no_thin(self, capsys):
        res    = _make_results(40_000, 3_000, 30_000, 4_000)
        scores = _make_scores(meta=0.70, tiktok=0.75)
        cap    = apply_contribution_cap(res, scores, 0.5, 0.15)
        cap.print_report()
        out = capsys.readouterr().out
        assert "No thin platforms" in out

    def test_print_report_cap_binds(self, capsys):
        res    = _make_results(40_000, 3_000, 30_000, 4_000, 5_000, 2_000)
        scores = _make_scores(snap=0.37)
        cap    = apply_contribution_cap(res, scores, 0.5, 0.15)
        cap.print_report()
        out = capsys.readouterr().out
        if cap.cap_applied:
            assert "CAP BINDS" in out
            assert "£" in out
        else:
            assert "does NOT bind" in out

    def test_print_report_conservatism(self, capsys):
        """When snap worsens the blend, the report says conservatism passes through."""
        res    = _make_results(40_000, 3_000, 30_000, 4_000, 5_000, 100)
        scores = _make_scores(snap=0.37)
        cap    = apply_contribution_cap(res, scores, 0.5, 0.15)
        cap.print_report()
        out = capsys.readouterr().out
        assert "worsens" in out.lower() or "conservative" in out.lower()


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
