"""
config.py — Per-client configuration for the V1 MMM pipeline.

Decisions implemented:
  5.6  KPI parameterised throughout (target column, KPI label, cost label).
  3.7  Guarantee logic is P20 (~80% delivery confidence), configurable per client.
  8.x  Scoring-layer rules baked into ScoreConfig.
  1.6  A different KPI starts a separate model — one ClientConfig per KPI.
  2.6  Attribution lag: lag_days controls the global rolling spend window default
       (0 = V0 stub, 7 = standard mobile attribution window).
  2.7  Per-platform lag windows (2026-06-24): platform_lag_days overrides lag_days
       per platform.  Meta (1-day attribution) gets lag=0; TikTok/Snapchat
       (7-day-click) get lag=7.  Use get_lag(platform) to resolve.

Per-client slope params (Task 3, 2026-06-22):
  sd_threshold, sd_k, sd_cap live here — NOT in quality.py.  Values right
  for Subway (Snapchat thin) won't suit a future client where Meta is thin.
  Each client gets its own calibration run; no code change for a new client.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Optional

from .events import KnownEvent


# ── Config dataclasses ────────────────────────────────────────────────────────

@dataclass
class ClientConfig:
    """
    Per-client model configuration.

    One ClientConfig per KPI (decision 1.6 — different KPI = different model).

    Attributes
    ----------
    client_name   : human label (e.g. 'Subway').
    platform_col  : column identifying platforms in the raw data.
    date_col      : date column name.
    spend_col     : spend column name.
    target_col    : KPI count column name in the raw data.
    kpi_label     : human label for the KPI (e.g. 'installs').
    cost_label    : human label for cost-per-KPI (e.g. 'CPI').
    guarantee_pct : risk percentile for the guarantee (default 20 → P20 → 80%
                    delivery confidence — decision 3.7).
    events        : list of known events to apply.
    include_dow   : whether to include day-of-week dummies (default False — 5.5).
    lag_days      : global default attribution window in days (0 = V0 stub;
                    decision 2.6).  Used for any platform not in platform_lag_days.
                    For Subway, Meta uses 0 (1-day attribution — no lag needed);
                    TikTok/Snapchat use 7 via platform_lag_days (decision 2.7).
    platform_lag_days : per-platform attribution window overrides (decision 2.7).
                    {platform: lag_days}.  Platforms absent from this dict fall
                    back to lag_days.  Use get_lag(platform) to resolve.
    n_bootstrap   : number of bootstrap draws in the interval engine.  10,000
                    chosen (Task 3, 2026-06-22) for better seed stability vs 5,000.
    sd_threshold  : quality-score level below which interval widening starts.
                    PER-CLIENT — pass explicitly to score_all_platforms.
    sd_k          : slope rate for the quality→sd_multiplier dial.  PER-CLIENT.
                    Calibrated per Task 3; AWAITING SIGN-OFF for Subway.
    sd_cap        : maximum sd_multiplier (caps the widening).  PER-CLIENT.
                    Calibrated per Task 3; AWAITING SIGN-OFF for Subway.
    trained_platforms : platforms in the fitted model (populated after fitting).
                        Campaign scoring uses this to flag untrained platforms (8.3).
    """
    client_name:        str
    platform_col:       str            = "Tactic"
    date_col:           str            = "date"
    spend_col:          str            = "spend"
    target_col:         str            = "conversions"
    kpi_label:          str            = "installs"
    cost_label:         str            = "CPI"
    guarantee_pct:      int            = 20
    events:             List[KnownEvent] = field(default_factory=list)
    include_dow:        bool           = False
    lag_days:           int            = 0
    platform_lag_days:  Dict[str, int] = field(default_factory=dict)
    n_bootstrap:        int            = 10_000
    sd_threshold:       float          = 0.5
    sd_k:               float          = 5.0    # provisional default
    sd_cap:             float          = 1.5    # provisional default
    trained_platforms:  List[str]      = field(default_factory=list)

    def get_lag(self, platform: str) -> int:
        """Return the attribution lag window for *platform* (decision 2.7)."""
        return self.platform_lag_days.get(platform, self.lag_days)

    # Thin-platform contribution cap (decision 8.6, 2026-06-22) — AWAITING SIGN-OFF.
    # A platform with quality score < contribution_cap_threshold is "thin".
    # Its favourable (CPI-improving) influence on the blend is capped at
    # contribution_cap_max_improvement × (blend CPI without that platform).
    # Conservative influence (platform raises the blend) always passes through.
    contribution_cap_threshold:       float = 0.5   # matches quality threshold
    contribution_cap_max_improvement: float = 0.15  # X — PROVISIONAL, AWAITING SIGN-OFF


@dataclass
class ScoreConfig:
    """
    Rules for scoring a new campaign through the fitted models.

    Attributes
    ----------
    campaign_budget : total campaign spend in £.
    campaign_days   : campaign duration in days.
    spend_split     : {platform: fraction of budget}.  If empty, historical
                      share is used (decision 8.4 priority 2).
    split_source    : 'client_plan', 'historical', or 'scenario' (8.4).
    """
    campaign_budget: float
    campaign_days:   int
    spend_split:     dict  = field(default_factory=dict)
    split_source:    str   = "historical"

    def daily_spend(self) -> float:
        return self.campaign_budget / self.campaign_days

    def platform_spend(self, platform: str) -> float:
        """Daily spend for one platform, or 0 if platform not in split."""
        return self.daily_spend() * self.spend_split.get(platform, 0.0)


# ── Spend-split validation ────────────────────────────────────────────────────

def validate_spend_split(
    split: dict,
    config: ClientConfig,
    untrained_platforms: Optional[List[str]] = None,
) -> None:
    """
    Validate a campaign spend split against scoring rules (8.2, 8.3, 8.4).

    Raises ValueError for violations that would corrupt the guarantee.
    Prints warnings for non-fatal issues.
    """
    untrained_platforms = untrained_platforms or []
    trained = set(config.trained_platforms)

    for platform, frac in split.items():
        if platform in untrained_platforms or platform not in trained:
            raise ValueError(
                f"Platform '{platform}' is not in the trained model and cannot be scored. "
                f"Do NOT absorb its spend into other platforms (decision 8.3)."
            )

    total = sum(split.values())
    if abs(total - 1.0) > 1e-4:
        print(f"WARNING: spend split sums to {total:.4f}, not 1.0.  Check the split.")


def subway_config() -> ClientConfig:
    """Backward compat for v1_pipeline notebooks — use ``clients.load_client('subway')``."""
    from clients import load_client
    return load_client("subway").config
