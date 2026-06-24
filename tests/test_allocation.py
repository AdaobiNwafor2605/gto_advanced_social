"""
Tests for the spend-allocation hierarchy (src/allocation.py).

Coverage:
  - PlannerPlan / Scenario validation
  - Tier 1: absolute daily spend
  - Tier 1: share-based input
  - Tier 1: share-sum warning (prints, does not raise)
  - Tier 2: multiple scenarios
  - Tier 3: historical fallback (active-day mean, normalised to budget)
  - Range guardrail: below range, above range, in range
  - Tier priority: planner > scenarios > historical
  - print_allocation_table smoke test
"""

import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

import numpy as np
import pandas as pd
import pytest

from src.allocation import (
    PlannerPlan,
    Scenario,
    GuardrailFlag,
    SpendAllocation,
    resolve_allocation,
    print_allocation_table,
    _active_day_means,
    _obs_ranges,
)


# ── Helpers ───────────────────────────────────────────────────────────────────

def make_df(
    meta_days: int = 50,
    tiktok_days: int = 40,
    snapchat_days: int = 20,
    meta_spend: float = 700.0,
    tiktok_spend: float = 500.0,
    snapchat_spend: float = 400.0,
) -> pd.DataFrame:
    """Synthetic three-platform daily spend DataFrame."""
    rows = []
    base = pd.Timestamp("2025-01-01")
    for i in range(meta_days):
        rows.append({"date": base + pd.Timedelta(days=i),
                     "Tactic": "Meta", "spend": meta_spend})
    for i in range(tiktok_days):
        rows.append({"date": base + pd.Timedelta(days=i),
                     "Tactic": "TikTok", "spend": tiktok_spend})
    for i in range(snapchat_days):
        rows.append({"date": base + pd.Timedelta(days=i),
                     "Tactic": "Snapchat", "spend": snapchat_spend})
    return pd.DataFrame(rows)


PLATFORMS = ["Meta", "TikTok", "Snapchat"]
BUDGET    = 75_000.0
DAYS      = 84


# ── PlannerPlan / Scenario validation ─────────────────────────────────────────

class TestInputValidation:

    def test_planner_plan_empty_raises(self):
        with pytest.raises(ValueError, match="requires either"):
            PlannerPlan()

    def test_scenario_empty_raises(self):
        with pytest.raises(ValueError, match="requires either"):
            Scenario(name="test")

    def test_planner_plan_daily_spend_ok(self):
        p = PlannerPlan(daily_spend={"Meta": 500})
        assert p.daily_spend == {"Meta": 500}

    def test_planner_plan_shares_ok(self):
        p = PlannerPlan(shares={"Meta": 0.5, "TikTok": 0.5})
        assert p.shares["Meta"] == 0.5

    def test_scenario_ok(self):
        s = Scenario(name="x", daily_spend={"Meta": 600})
        assert s.name == "x"


# ── Tier 1: Planner plan ──────────────────────────────────────────────────────

class TestTier1PlannerPlan:

    def test_absolute_daily_spend_passthrough(self):
        """Absolute daily spend is returned as-is for listed platforms."""
        df = make_df()
        plan = PlannerPlan(daily_spend={"Meta": 700, "TikTok": 500, "Snapchat": 400})
        result = resolve_allocation(BUDGET, DAYS, PLATFORMS, df, planner_plan=plan)
        assert len(result) == 1
        alloc = result[0]
        assert alloc.tier == "planner"
        assert alloc.daily_spend["Meta"] == 700.0
        assert alloc.daily_spend["TikTok"] == 500.0
        assert alloc.daily_spend["Snapchat"] == 400.0

    def test_unlisted_platform_gets_zero(self):
        """Platform not in the plan gets 0/day (opted out of campaign)."""
        df = make_df()
        plan = PlannerPlan(daily_spend={"Meta": 900})  # no TikTok or Snapchat
        result = resolve_allocation(BUDGET, DAYS, PLATFORMS, df, planner_plan=plan)
        alloc = result[0]
        assert alloc.daily_spend["TikTok"] == 0.0
        assert alloc.daily_spend["Snapchat"] == 0.0

    def test_shares_converted_to_daily(self):
        """Shares × (budget/days) = daily spend."""
        df = make_df()
        plan = PlannerPlan(shares={"Meta": 0.6, "TikTok": 0.3, "Snapchat": 0.1})
        result = resolve_allocation(BUDGET, DAYS, PLATFORMS, df, planner_plan=plan)
        alloc = result[0]
        daily_total = BUDGET / DAYS
        assert abs(alloc.daily_spend["Meta"] - 0.6 * daily_total) < 0.01
        assert abs(alloc.daily_spend["TikTok"] - 0.3 * daily_total) < 0.01
        assert abs(alloc.daily_spend["Snapchat"] - 0.1 * daily_total) < 0.01

    def test_daily_spend_takes_precedence_over_shares(self):
        """When both daily_spend and shares are given, daily_spend wins."""
        df = make_df()
        plan = PlannerPlan(
            shares={"Meta": 0.99, "TikTok": 0.01},  # would give very different numbers
            daily_spend={"Meta": 700, "TikTok": 500, "Snapchat": 400},
        )
        result = resolve_allocation(BUDGET, DAYS, PLATFORMS, df, planner_plan=plan)
        alloc = result[0]
        assert alloc.daily_spend["Meta"] == 700.0  # daily_spend won

    def test_share_sum_warning_does_not_raise(self, capsys):
        """Shares summing to 0.8 emits a warning but doesn't raise."""
        df = make_df()
        plan = PlannerPlan(shares={"Meta": 0.5, "TikTok": 0.3})  # sums to 0.8
        result = resolve_allocation(BUDGET, DAYS, PLATFORMS, df, planner_plan=plan)
        captured = capsys.readouterr()
        assert "WARNING" in captured.out
        assert len(result) == 1  # still returns a result

    def test_planner_returns_single_allocation(self):
        df = make_df()
        plan = PlannerPlan(daily_spend={"Meta": 600, "TikTok": 400, "Snapchat": 300})
        result = resolve_allocation(BUDGET, DAYS, PLATFORMS, df, planner_plan=plan)
        assert len(result) == 1


# ── Tier 2: Scenarios ─────────────────────────────────────────────────────────

class TestTier2Scenarios:

    def test_scenarios_return_one_alloc_per_scenario(self):
        df = make_df()
        scs = [
            Scenario("light",  daily_spend={"Meta": 500, "TikTok": 400, "Snapchat": 200}),
            Scenario("heavy",  daily_spend={"Meta": 800, "TikTok": 600, "Snapchat": 400}),
            Scenario("skewed", daily_spend={"Meta": 1000, "TikTok": 100, "Snapchat": 100}),
        ]
        result = resolve_allocation(BUDGET, DAYS, PLATFORMS, df, scenarios=scs)
        assert len(result) == 3

    def test_scenario_tiers_labeled_correctly(self):
        df = make_df()
        scs = [
            Scenario("alpha", daily_spend={"Meta": 600, "TikTok": 400, "Snapchat": 300}),
            Scenario("beta",  daily_spend={"Meta": 700, "TikTok": 300, "Snapchat": 200}),
        ]
        result = resolve_allocation(BUDGET, DAYS, PLATFORMS, df, scenarios=scs)
        assert result[0].tier == "scenario:alpha"
        assert result[1].tier == "scenario:beta"

    def test_scenario_shares_converted(self):
        df = make_df()
        scs = [Scenario("even", shares={"Meta": 0.5, "TikTok": 0.3, "Snapchat": 0.2})]
        result = resolve_allocation(BUDGET, DAYS, PLATFORMS, df, scenarios=scs)
        alloc = result[0]
        daily_total = BUDGET / DAYS
        assert abs(alloc.daily_spend["Meta"] - 0.5 * daily_total) < 0.01


# ── Tier 3: Historical fallback ───────────────────────────────────────────────

class TestTier3HistoricalFallback:

    def test_fallback_used_when_no_plan_or_scenarios(self):
        df = make_df()
        result = resolve_allocation(BUDGET, DAYS, PLATFORMS, df)
        assert len(result) == 1
        assert result[0].tier == "historical"

    def test_fallback_daily_spend_sums_to_budget_per_day(self):
        """Active-day means normalised to budget/days — total should equal budget/days."""
        df = make_df(meta_spend=700, tiktok_spend=500, snapchat_spend=400)
        result = resolve_allocation(BUDGET, DAYS, PLATFORMS, df)
        alloc = result[0]
        total = sum(alloc.daily_spend.values())
        assert abs(total - BUDGET / DAYS) < 0.01

    def test_fallback_preserves_relative_proportions(self):
        """Active-day mean proportions should be preserved in the normalised fallback."""
        df = make_df(meta_spend=700, tiktok_spend=500, snapchat_spend=400)
        result = resolve_allocation(BUDGET, DAYS, PLATFORMS, df)
        alloc = result[0]
        # Proportions: Meta=700/1600, TikTok=500/1600, Snapchat=400/1600
        total_active_mean = 700 + 500 + 400
        expected_meta_share = 700 / total_active_mean
        actual_meta_share = alloc.daily_spend["Meta"] / sum(alloc.daily_spend.values())
        assert abs(actual_meta_share - expected_meta_share) < 0.001

    def test_fallback_corrected_vs_whole_period_share(self):
        """
        A late-start platform (Snapchat, 20 active days vs Meta's 50) should get
        a higher fallback allocation than whole-period share would give.

        Whole-period share: Snapchat spend = 20×400 = 8,000 vs total = 50×700+40×500+20×400
                            = 55,000.  Whole-period share = 14.5%, giving £128.7/day.
        Active-day mean:  Snapchat mean = £400/day → normalised share = 400/(700+500+400)
                          = 25%, giving £222/day.
        """
        df = make_df(meta_days=50, tiktok_days=40, snapchat_days=20,
                     meta_spend=700, tiktok_spend=500, snapchat_spend=400)
        result = resolve_allocation(BUDGET, DAYS, PLATFORMS, df)
        fallback_snapchat = result[0].daily_spend["Snapchat"]

        # Whole-period share (the WRONG approach — for comparison only)
        total_spend_whole = 50 * 700 + 40 * 500 + 20 * 400
        snapchat_whole = 20 * 400
        wrong_snapchat_daily = (snapchat_whole / total_spend_whole) * (BUDGET / DAYS)

        assert fallback_snapchat > wrong_snapchat_daily, (
            f"Active-day fallback (£{fallback_snapchat:.0f}) should be higher than "
            f"whole-period share (£{wrong_snapchat_daily:.0f}) for a late-start platform"
        )

    def test_active_day_means_helper(self):
        df = make_df(meta_spend=700, tiktok_spend=500, snapchat_spend=400)
        means = _active_day_means(df, PLATFORMS, platform_col="Tactic", spend_col="spend")
        assert abs(means["Meta"] - 700) < 0.01
        assert abs(means["TikTok"] - 500) < 0.01
        assert abs(means["Snapchat"] - 400) < 0.01

    def test_no_active_spend_raises(self):
        """Empty training data for all platforms raises ValueError."""
        df = pd.DataFrame({"date": [], "Tactic": [], "spend": []})
        with pytest.raises(ValueError, match="No active spend"):
            resolve_allocation(BUDGET, DAYS, PLATFORMS, df)


# ── Tier priority ─────────────────────────────────────────────────────────────

class TestTierPriority:

    def test_planner_beats_scenarios(self):
        df = make_df()
        plan = PlannerPlan(daily_spend={"Meta": 800, "TikTok": 600, "Snapchat": 200})
        scs  = [Scenario("x", daily_spend={"Meta": 100, "TikTok": 100, "Snapchat": 100})]
        result = resolve_allocation(BUDGET, DAYS, PLATFORMS, df,
                                    planner_plan=plan, scenarios=scs)
        assert result[0].tier == "planner"
        assert result[0].daily_spend["Meta"] == 800.0

    def test_scenarios_beat_historical(self):
        df = make_df()
        scs = [Scenario("x", daily_spend={"Meta": 999, "TikTok": 1, "Snapchat": 1})]
        result = resolve_allocation(BUDGET, DAYS, PLATFORMS, df, scenarios=scs)
        assert result[0].tier == "scenario:x"
        assert result[0].daily_spend["Meta"] == 999.0

    def test_empty_scenarios_falls_through_to_historical(self):
        """Passing an empty list of scenarios falls through to historical fallback."""
        df = make_df()
        result = resolve_allocation(BUDGET, DAYS, PLATFORMS, df, scenarios=[])
        assert result[0].tier == "historical"


# ── Range guardrail ───────────────────────────────────────────────────────────

class TestGuardrail:

    def _df_with_range(self):
        """DataFrame where Meta spend is always in [500, 1000]."""
        rng = np.random.default_rng(42)
        n = 50
        rows = []
        for i in range(n):
            rows.append({
                "date": pd.Timestamp("2025-01-01") + pd.Timedelta(days=i),
                "Tactic": "Meta",
                "spend": float(rng.integers(500, 1001)),
            })
        return pd.DataFrame(rows)

    def test_in_range_no_flag(self):
        df = self._df_with_range()
        plan = PlannerPlan(daily_spend={"Meta": 750})
        result = resolve_allocation(BUDGET, DAYS, ["Meta"], df, planner_plan=plan)
        assert not result[0].has_guardrail_warnings

    def test_below_range_flag(self):
        df = self._df_with_range()
        plan = PlannerPlan(daily_spend={"Meta": 100})  # below min=500
        result = resolve_allocation(BUDGET, DAYS, ["Meta"], df, planner_plan=plan)
        assert result[0].has_guardrail_warnings
        flags = result[0].guardrail_flags
        assert flags[0].direction == "below"
        assert flags[0].platform == "Meta"
        assert flags[0].daily_spend == 100.0

    def test_above_range_flag(self):
        df = self._df_with_range()
        plan = PlannerPlan(daily_spend={"Meta": 5000})  # above max=1000
        result = resolve_allocation(BUDGET, DAYS, ["Meta"], df, planner_plan=plan)
        assert result[0].has_guardrail_warnings
        flags = result[0].guardrail_flags
        assert flags[0].direction == "above"
        assert flags[0].platform == "Meta"

    def test_guardrail_in_all_tiers(self):
        """Guardrail fires regardless of which tier was used."""
        df = self._df_with_range()

        # Tier 1: planner
        plan = PlannerPlan(daily_spend={"Meta": 2000})
        assert resolve_allocation(BUDGET, DAYS, ["Meta"], df, planner_plan=plan)[0].has_guardrail_warnings

        # Tier 2: scenario
        sc = [Scenario("out", daily_spend={"Meta": 2000})]
        assert resolve_allocation(BUDGET, DAYS, ["Meta"], df, scenarios=sc)[0].has_guardrail_warnings

    def test_guardrail_flag_str_contains_platform(self):
        df = self._df_with_range()
        flag = GuardrailFlag("Meta", 100.0, 500.0, 1000.0, "below")
        assert "Meta" in str(flag)
        assert "below" in str(flag)
        assert "£100" in str(flag)

    def test_obs_ranges_helper(self):
        df = self._df_with_range()
        ranges = _obs_ranges(df, ["Meta"], platform_col="Tactic", spend_col="spend")
        obs_min, obs_max = ranges["Meta"]
        assert obs_min >= 500
        assert obs_max <= 1000

    def test_guardrail_allows_guarantee_to_proceed(self):
        """Guardrail raises a flag but does NOT block the result."""
        df = self._df_with_range()
        plan = PlannerPlan(daily_spend={"Meta": 50_000})  # absurdly high
        result = resolve_allocation(BUDGET, DAYS, ["Meta"], df, planner_plan=plan)
        # Should return a result (not raise), with guardrail flag
        assert len(result) == 1
        assert result[0].has_guardrail_warnings
        assert result[0].daily_spend["Meta"] == 50_000.0


# ── Print utilities ───────────────────────────────────────────────────────────

class TestPrintUtilities:

    def test_print_allocation_table_smoke(self, capsys):
        df = make_df()
        result = resolve_allocation(BUDGET, DAYS, PLATFORMS, df)
        print_allocation_table(result, BUDGET, DAYS)
        captured = capsys.readouterr()
        assert "historical" in captured.out
        assert "Meta" in captured.out

    def test_print_summary_smoke(self, capsys):
        alloc = SpendAllocation(
            daily_spend={"Meta": 500, "TikTok": 300},
            tier="planner",
            guardrail_flags=[],
        )
        alloc.print_summary()
        captured = capsys.readouterr()
        assert "planner" in captured.out

    def test_print_summary_shows_guardrail(self, capsys):
        flag = GuardrailFlag("Meta", 50.0, 500.0, 1000.0, "below")
        alloc = SpendAllocation(
            daily_spend={"Meta": 50},
            tier="planner",
            guardrail_flags=[flag],
        )
        alloc.print_summary()
        captured = capsys.readouterr()
        assert "GUARDRAIL" in captured.out


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
