"""
quality.py — Platform data-quality scoring for the V1 pipeline.

Decisions implemented:
  5.3  Sparse platforms: uncertainty propagated into the guarantee via a
       data-quality score that widens the bootstrap sampling distribution.
       The score is automated and rule-based — no human judgment call per run.

Quality score
-------------
Five objective rules, each scored 0–1, combined as a weighted average.
A score of 1.0 = no widening (bootstrap unchanged).
A score below the QUALITY_THRESHOLD triggers the output flag.

Widening mechanism (CORRECTED 2026-06-22 — Task 1 fix)
-------------------------------------------------------
widening_factor is now an SD multiplier, not 1/score.  The formula is a
capped linear slope (passed in as sd_threshold, sd_k, sd_cap — PER-CLIENT
config values stored in ClientConfig, not module-level constants):
    sd_multiplier = min(sd_cap, 1 + sd_k * max(0, sd_threshold - score))
This is smooth and monotonic (lower score → never-smaller width) with no
hard cliff at the threshold.  sd_multiplier = 1.0 when score >= threshold.

intervals.py applies: cov_widened = cov_params * sd_multiplier**2
This correctly widens the SD of the sampling distribution by exactly
sd_multiplier (variance units require squaring — see intervals.py).

sd_k and sd_cap are PER-CLIENT config values (Task 3, 2026-06-22).
Different clients calibrate their own — a client where Meta is thin needs
different values than Subway (where Snapchat is thin).  Never hardcode them
here.

Previous behaviour (1/score applied directly to cov) was wrong: it widened
the variance by (1/score)^2 — e.g. 7.29× for Snapchat instead of the
intended 2.7×.  Replaced by this mechanism on 2026-06-22.

Rules
-----
1. active_days   : n days with spend > 0.  Reference = 200 days (Meta-scale).
2. periods       : n distinct active-spend blocks (gaps > 7 days = new block).
                   More blocks = better coverage of different campaign contexts.
3. spend_range   : coefficient of variation of daily spend.  High CV = model
                   has seen diverse spend levels; flat spend = low information.
4. recency       : days since last active spend relative to reference_date.
                   Stale platforms get lower weight in the guarantee.
5. anomaly       : 1 - (proportion of rows that are statistical outliers).
                   Outlier = spend or installs more than 3 SD from the mean.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import List, Optional

import numpy as np
import pandas as pd


QUALITY_THRESHOLD: float = 0.5   # below this → flag + widening

# sd_threshold, sd_k, sd_cap are PER-CLIENT config values (Task 3, 2026-06-22).
# They live in ClientConfig, not here.  Pass them explicitly from the client config
# at every call site.  The function-signature defaults below are fallbacks for
# direct testing only; canonical values come from ClientConfig.

# Rule weights (unchanged — quality score itself is not Task 1's target)
_WEIGHTS = {
    "active_days":  0.30,
    "periods":      0.25,
    "spend_range":  0.20,
    "recency":      0.15,
    "anomaly":      0.10,
}

# Calibration constants
_ACTIVE_DAYS_REF  = 200   # days — Meta-scale "well-populated"
_PERIODS_REF      = 6     # distinct campaign blocks
_GAP_DAYS         = 7     # gap in spend that defines a new campaign period
_RECENCY_MAX_DAYS = 90    # days — beyond this, recency score = 0
_N_SD             = 3.0   # outlier threshold in standard deviations


@dataclass
class QualityScore:
    """
    Data-quality assessment for one platform.

    Attributes
    ----------
    platform         : platform name.
    score            : overall quality score, 0–1.
    widening_factor  : 1 / score (≥ 1).  Multiply cov SD by this in bootstrap.
    passes_threshold : True if score ≥ QUALITY_THRESHOLD.
    active_days      : n days with spend > 0.
    n_periods        : n distinct active-spend campaign blocks.
    spend_cv         : coefficient of variation of daily spend.
    recency_days     : days since last active spend.
    anomaly_fraction : proportion of rows that are statistical outliers.
    sub_scores       : {rule_name: sub_score} for auditability.
    flags            : list of human-readable warnings.
    """
    platform:         str
    score:            float
    widening_factor:  float
    passes_threshold: bool
    active_days:      int
    n_periods:        int
    spend_cv:         float
    recency_days:     int
    anomaly_fraction: float
    sub_scores:       dict  = field(default_factory=dict)
    flags:            List[str] = field(default_factory=list)


def score_platform(
    df:             pd.DataFrame,
    platform:       str,
    platform_col:   str = "Tactic",
    spend_col:      str = "spend",
    target_col:     str = "conversions",
    date_col:       str = "date",
    reference_date: Optional[pd.Timestamp] = None,
    sd_threshold:   float = 0.5,   # pass from ClientConfig.sd_threshold
    sd_k:           float = 5.0,   # pass from ClientConfig.sd_k
    sd_cap:         float = 1.5,   # pass from ClientConfig.sd_cap
) -> QualityScore:
    """
    Compute a data-quality score for one platform.

    Parameters
    ----------
    df             : full multi-platform DataFrame.
    platform       : platform to score.
    platform_col   : column identifying platform.
    spend_col      : spend column.
    target_col     : KPI count column.
    date_col       : date column.
    reference_date : anchor for recency calculation.  Defaults to today.

    Returns
    -------
    QualityScore
    """
    if reference_date is None:
        reference_date = pd.Timestamp.today().normalize()

    sub = df[df[platform_col] == platform].copy()
    if not pd.api.types.is_datetime64_any_dtype(sub[date_col]):
        sub[date_col] = pd.to_datetime(sub[date_col], dayfirst=True)

    sub = sub.sort_values(date_col).reset_index(drop=True)
    active = sub[sub[spend_col] > 0]

    flags: List[str] = []

    # ── Rule 1: active days ────────────────────────────────────────────────
    n_active = len(active)
    active_days_score = min(n_active / _ACTIVE_DAYS_REF, 1.0)
    if n_active < 30:
        flags.append(f"Very few active-spend days ({n_active}); model fit unreliable.")

    # ── Rule 2: distinct campaign periods ─────────────────────────────────
    n_periods = _count_periods(active[date_col], gap_days=_GAP_DAYS)
    periods_score = min(n_periods / _PERIODS_REF, 1.0)
    if n_periods < 2:
        flags.append(f"Only {n_periods} distinct spend period(s); limited campaign context.")

    # ── Rule 3: spend range / variability ─────────────────────────────────
    if n_active >= 2:
        spend_vals = active[spend_col].values
        spend_cv   = float(spend_vals.std() / spend_vals.mean()) if spend_vals.mean() > 0 else 0.0
        spend_range_score = min(spend_cv / 1.0, 1.0)  # CV ≥ 1 = perfect score
    else:
        spend_cv          = 0.0
        spend_range_score = 0.0
    if spend_cv < 0.2:
        flags.append(f"Low spend variability (CV={spend_cv:.2f}); model may not learn diminishing returns.")

    # ── Rule 4: recency ───────────────────────────────────────────────────
    if n_active > 0:
        last_active = active[date_col].max()
        recency_days = int((reference_date - last_active).days)
        recency_score = max(0.0, 1.0 - recency_days / _RECENCY_MAX_DAYS)
    else:
        recency_days  = int((reference_date - sub[date_col].min()).days)
        recency_score = 0.0
    if recency_days > 30:
        flags.append(f"Last active spend was {recency_days} days ago.")

    # ── Rule 5: anomaly fraction ──────────────────────────────────────────
    anomaly_fraction = _anomaly_fraction(active, spend_col, target_col, n_sd=_N_SD)
    anomaly_score    = 1.0 - anomaly_fraction
    if anomaly_fraction > 0.05:
        flags.append(f"{anomaly_fraction:.1%} of rows are statistical outliers.")

    # ── Combine ────────────────────────────────────────────────────────────
    sub_scores = {
        "active_days":  active_days_score,
        "periods":      periods_score,
        "spend_range":  spend_range_score,
        "recency":      recency_score,
        "anomaly":      anomaly_score,
    }
    overall = sum(_WEIGHTS[k] * v for k, v in sub_scores.items())
    overall = float(np.clip(overall, 0.0, 1.0))

    # CORRECTED (2026-06-22): capped linear slope replaces 1/score.
    # sd_multiplier is the factor by which the bootstrap SD widens.
    # intervals.py squares it: cov_widened = cov * sd_multiplier**2.
    widening_factor = min(sd_cap, 1.0 + sd_k * max(0.0, sd_threshold - overall))
    passes          = overall >= QUALITY_THRESHOLD

    if not passes:
        flags.append(
            f"Quality score {overall:.2f} < threshold {QUALITY_THRESHOLD}. "
            f"SD multiplier {widening_factor:.2f}× (PROVISIONAL k={sd_k}, cap={sd_cap})."
        )

    return QualityScore(
        platform=platform,
        score=overall,
        widening_factor=widening_factor,
        passes_threshold=passes,
        active_days=n_active,
        n_periods=n_periods,
        spend_cv=spend_cv,
        recency_days=recency_days,
        anomaly_fraction=anomaly_fraction,
        sub_scores=sub_scores,
        flags=flags,
    )


def score_all_platforms(
    df:             pd.DataFrame,
    platform_col:   str = "Tactic",
    spend_col:      str = "spend",
    target_col:     str = "conversions",
    date_col:       str = "date",
    reference_date: Optional[pd.Timestamp] = None,
    sd_threshold:   float = 0.5,   # pass from ClientConfig.sd_threshold
    sd_k:           float = 5.0,   # pass from ClientConfig.sd_k
    sd_cap:         float = 1.5,   # pass from ClientConfig.sd_cap
) -> dict[str, QualityScore]:
    """Score all platforms in df.  Returns {platform_name: QualityScore}."""
    return {
        platform: score_platform(
            df, platform=platform,
            platform_col=platform_col, spend_col=spend_col,
            target_col=target_col, date_col=date_col,
            reference_date=reference_date,
            sd_threshold=sd_threshold, sd_k=sd_k, sd_cap=sd_cap,
        )
        for platform in df[platform_col].unique()
    }


def print_quality_report(scores: dict[str, QualityScore]) -> None:
    """Print a formatted quality report across all platforms."""
    print("=" * 70)
    print("Platform Data-Quality Report")
    print("=" * 70)
    print(f"{'Platform':<12} {'Score':>6}  {'SD mult':>8}  {'Active':>7}  "
          f"{'Periods':>8}  {'CV':>6}  {'Recency':>8}  {'Passes'}")
    print("-" * 70)
    for platform, qs in scores.items():
        status = "✓" if qs.passes_threshold else "⚠ WIDE"
        print(
            f"{platform:<12} {qs.score:>6.2f}  {qs.widening_factor:>7.2f}×  "
            f"{qs.active_days:>7}  {qs.n_periods:>8}  {qs.spend_cv:>6.2f}  "
            f"{qs.recency_days:>6}d  {status}"
        )
    print()
    for platform, qs in scores.items():
        if qs.flags:
            print(f"{platform} flags:")
            for f in qs.flags:
                print(f"  • {f}")
    print()


# ── Private helpers ────────────────────────────────────────────────────────────

def _count_periods(dates: pd.Series, gap_days: int = 7) -> int:
    """Count distinct active-spend periods (runs separated by > gap_days)."""
    if len(dates) == 0:
        return 0
    sorted_dates = dates.sort_values().reset_index(drop=True)
    gaps  = sorted_dates.diff().dt.days.fillna(0)
    breaks = (gaps > gap_days).sum()
    return int(breaks) + 1


def _anomaly_fraction(
    df:         pd.DataFrame,
    spend_col:  str,
    target_col: str,
    n_sd:       float = 3.0,
) -> float:
    """Proportion of rows where spend or installs exceed mean ± n_sd * std."""
    if len(df) < 4:
        return 0.0

    def _flag(series: pd.Series) -> pd.Series:
        m, s = series.mean(), series.std()
        if s == 0:
            return pd.Series(False, index=series.index)
        return (series - m).abs() > n_sd * s

    is_anomaly = _flag(df[spend_col]) | _flag(df[target_col])
    return float(is_anomaly.mean())
