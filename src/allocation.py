"""
allocation.py — Spend-allocation hierarchy for the V1 guarantee engine.

Decision 8.5 (2026-06-22): A guarantee is quoted BEFORE a campaign runs.
The spend split is therefore always supplied-or-assumed; the model prices a
plan, it does not decide one.  Allocation resolves via a three-tier hierarchy:

  TIER 1 — PLANNER PLAN  (explicit, most precise)
    Accept per-platform split as SHARES (fractions) or ABSOLUTE daily spend.
    If present, use exactly this.

  TIER 2 — SCENARIOS  (named alternatives, side-by-side)
    If no planner plan, quote the guarantee under each named scenario so
    the stakeholder can see numbers before choosing.

  TIER 3 — HISTORICAL FALLBACK  (corrected statistic)
    Only when no plan and no scenarios.  Uses each platform's ACTIVE-DAY mean
    daily spend (mean over days the platform was live, spend > 0), not the
    whole-period share.  Whole-period share invents a low spend level for
    late-start / bursty platforms (Snapchat diagnostic, 2026-06-22: £77/day
    whole-period vs £468/day active-day mean).

RANGE GUARDRAIL (applied on top of all tiers):
    If any platform's implied daily spend falls below the observed training
    minimum or above the observed training maximum, a GuardrailFlag is raised.
    The guarantee still computes; the caveat travels with it.  Never silent.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple

import pandas as pd


# ── Input types ────────────────────────────────────────────────────────────────

@dataclass
class PlannerPlan:
    """
    Tier 1: explicit planner-supplied spend split.

    Supply EITHER ``shares`` OR ``daily_spend``; ``daily_spend`` takes
    precedence if both are given.

    Attributes
    ----------
    shares      : {platform: fraction of total budget}.  Must sum to ~1.0.
                  Converted to daily spend as (budget / days) × share.
    daily_spend : {platform: £/day}.  Used directly.
    """
    shares:      Optional[Dict[str, float]] = None
    daily_spend: Optional[Dict[str, float]] = None

    def __post_init__(self) -> None:
        if self.shares is None and self.daily_spend is None:
            raise ValueError("PlannerPlan requires either `shares` or `daily_spend`.")


@dataclass
class Scenario:
    """
    One named scenario for Tier 2.  Same input flexibility as PlannerPlan.

    Attributes
    ----------
    name        : human label (e.g. 'typical', 'heavy-snapchat').
    shares      : {platform: fraction}  (converted to daily at run time).
    daily_spend : {platform: £/day}    (takes precedence over shares).
    """
    name:        str
    shares:      Optional[Dict[str, float]] = None
    daily_spend: Optional[Dict[str, float]] = None

    def __post_init__(self) -> None:
        if self.shares is None and self.daily_spend is None:
            raise ValueError(
                f"Scenario '{self.name}' requires either `shares` or `daily_spend`."
            )


# ── Output types ───────────────────────────────────────────────────────────────

@dataclass
class GuardrailFlag:
    """
    One extrapolation warning raised when a platform's implied daily spend
    falls outside its observed training range.

    Attributes
    ----------
    platform    : platform name.
    daily_spend : implied guarantee daily spend (£/day).
    obs_min     : minimum observed daily spend (active days) in training data.
    obs_max     : maximum observed daily spend (active days) in training data.
    direction   : 'below' (down-extrapolation) or 'above' (up-extrapolation).
    """
    platform:    str
    daily_spend: float
    obs_min:     float
    obs_max:     float
    direction:   str   # 'below' | 'above'

    def __str__(self) -> str:
        arrow = "↓" if self.direction == "below" else "↑"
        return (
            f"GUARDRAIL {arrow}  {self.platform}: £{self.daily_spend:.0f}/day "
            f"is {self.direction} training range "
            f"[£{self.obs_min:.0f}–£{self.obs_max:.0f}]  "
            f"— guarantee uses extrapolation; treat with caution"
        )


@dataclass
class SpendAllocation:
    """
    Resolved per-platform daily spend for one guarantee run.

    Attributes
    ----------
    daily_spend     : {platform: £/day} — final resolved spend per platform.
    tier            : which tier produced this allocation:
                        'planner', 'scenario:<name>', or 'historical'.
    guardrail_flags : out-of-range warnings (may be empty).
    """
    daily_spend:     Dict[str, float]
    tier:            str
    guardrail_flags: List[GuardrailFlag] = field(default_factory=list)

    @property
    def has_guardrail_warnings(self) -> bool:
        return len(self.guardrail_flags) > 0

    def print_summary(self, label: str = "") -> None:
        """Print a one-line summary + any guardrail warnings."""
        tag = f"[{label}]  " if label else ""
        spend_str = "  ".join(f"{p}=£{s:.0f}/day" for p, s in self.daily_spend.items())
        print(f"{tag}tier={self.tier}  |  {spend_str}")
        for flag in self.guardrail_flags:
            print(f"  ⚠  {flag}")


# ── Private helpers ────────────────────────────────────────────────────────────

def _obs_ranges(
    df:           pd.DataFrame,
    platforms:    List[str],
    platform_col: str,
    spend_col:    str,
) -> Dict[str, Tuple[float, float]]:
    """Return {platform: (obs_min, obs_max)} from active-spend rows."""
    out: Dict[str, Tuple[float, float]] = {}
    for p in platforms:
        sub = df[(df[platform_col] == p) & (df[spend_col] > 0)][spend_col]
        out[p] = (float(sub.min()), float(sub.max())) if len(sub) > 0 else (0.0, 0.0)
    return out


def _active_day_means(
    df:           pd.DataFrame,
    platforms:    List[str],
    platform_col: str,
    spend_col:    str,
) -> Dict[str, float]:
    """Mean daily spend over active days (spend > 0) per platform."""
    out: Dict[str, float] = {}
    for p in platforms:
        sub = df[(df[platform_col] == p) & (df[spend_col] > 0)][spend_col]
        out[p] = float(sub.mean()) if len(sub) > 0 else 0.0
    return out


def _check_guardrail(
    daily:      Dict[str, float],
    obs_ranges: Dict[str, Tuple[float, float]],
) -> List[GuardrailFlag]:
    flags: List[GuardrailFlag] = []
    for platform, spend in daily.items():
        if platform not in obs_ranges:
            continue
        obs_min, obs_max = obs_ranges[platform]
        if obs_max <= 0:
            continue
        if spend < obs_min:
            flags.append(GuardrailFlag(platform, spend, obs_min, obs_max, "below"))
        elif spend > obs_max:
            flags.append(GuardrailFlag(platform, spend, obs_min, obs_max, "above"))
    return flags


def _plan_to_daily(
    shares:      Optional[Dict[str, float]],
    daily_spend: Optional[Dict[str, float]],
    platforms:   List[str],
    budget:      float,
    days:        int,
) -> Dict[str, float]:
    """Convert a plan (shares or absolute daily) to {platform: £/day}."""
    if daily_spend is not None:
        # Absolute daily spend — use directly; zero for unlisted platforms
        return {p: float(daily_spend.get(p, 0.0)) for p in platforms}

    # Shares → daily spend
    total = sum(shares.values())  # type: ignore[union-attr]
    if abs(total - 1.0) > 0.02:
        print(
            f"  WARNING: spend shares sum to {total:.4f} (not 1.0). "
            f"Proceeding — verify the plan."
        )
    daily_total = budget / days
    return {p: float(shares.get(p, 0.0)) * daily_total  # type: ignore[union-attr]
            for p in platforms}


# ── Public API ─────────────────────────────────────────────────────────────────

def resolve_allocation(
    budget:       float,
    days:         int,
    platforms:    List[str],
    df:           pd.DataFrame,
    platform_col: str                   = "Tactic",
    spend_col:    str                   = "spend",
    planner_plan: Optional[PlannerPlan] = None,
    scenarios:    Optional[List[Scenario]] = None,
) -> List[SpendAllocation]:
    """
    Resolve the spend allocation for a guarantee run.

    Priority order:
      1. ``planner_plan``  — if not None, prices exactly that.
      2. ``scenarios``     — if planner_plan is None and list is non-empty,
                             one SpendAllocation per scenario.
      3. historical        — active-day mean spend, normalised to budget.

    Range guardrail is applied to every allocation.

    Parameters
    ----------
    budget       : total campaign budget in £.
    days         : campaign duration in days.
    platforms    : ordered list of platforms to resolve (must match model keys).
    df           : training DataFrame (for historical fallback + guardrail).
    platform_col : column identifying platforms.
    spend_col    : spend column.
    planner_plan : Tier 1 — explicit planner split (shares or absolute daily).
    scenarios    : Tier 2 — named alternative splits.

    Returns
    -------
    List[SpendAllocation]
        Length 1 for planner/historical; length N (one per scenario) for Tier 2.
    """
    ranges = _obs_ranges(df, platforms, platform_col, spend_col)

    # ── Tier 1: Planner plan ───────────────────────────────────────────────
    if planner_plan is not None:
        daily = _plan_to_daily(
            planner_plan.shares, planner_plan.daily_spend, platforms, budget, days
        )
        return [SpendAllocation(
            daily_spend=daily,
            tier="planner",
            guardrail_flags=_check_guardrail(daily, ranges),
        )]

    # ── Tier 2: Scenarios ──────────────────────────────────────────────────
    if scenarios:
        out: List[SpendAllocation] = []
        for sc in scenarios:
            daily = _plan_to_daily(sc.shares, sc.daily_spend, platforms, budget, days)
            out.append(SpendAllocation(
                daily_spend=daily,
                tier=f"scenario:{sc.name}",
                guardrail_flags=_check_guardrail(daily, ranges),
            ))
        return out

    # ── Tier 3: Historical fallback (corrected statistic) ─────────────────
    means      = _active_day_means(df, platforms, platform_col, spend_col)
    total_mean = sum(means.values())
    if total_mean <= 0:
        raise ValueError("No active spend found in training data — cannot build historical fallback.")
    daily_total = budget / days
    daily       = {p: (means[p] / total_mean) * daily_total for p in platforms}
    return [SpendAllocation(
        daily_spend=daily,
        tier="historical",
        guardrail_flags=_check_guardrail(daily, ranges),
    )]


def print_allocation_table(
    allocations:  List[SpendAllocation],
    budget:       float,
    days:         int,
    obs_ranges:   Optional[Dict[str, Tuple[float, float]]] = None,
) -> None:
    """
    Print a formatted table of resolved daily spend per platform per allocation.
    Includes guardrail flags inline.
    """
    platforms = list(allocations[0].daily_spend.keys()) if allocations else []

    header = f"{'Tier':<30} " + "".join(f"{p:>12}" for p in platforms) + f"  {'Guardrail':>10}"
    print(header)
    print("-" * len(header))

    for alloc in allocations:
        flag_summary = ", ".join(
            f"{f.platform} {f.direction}" for f in alloc.guardrail_flags
        ) if alloc.guardrail_flags else "OK"
        row = f"{alloc.tier:<30} "
        row += "".join(f"£{alloc.daily_spend.get(p, 0):>10.0f} " for p in platforms)
        row += f"  {'⚠ ' + flag_summary if alloc.guardrail_flags else '✓ ' + flag_summary:>10}"
        print(row)
