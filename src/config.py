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

from .events import EventMode, KnownEvent


# ── Default Subway events ─────────────────────────────────────────────────────
# Pause dates confirmed from data (2026-06-18): hard stop Nov 5–30 2025.
# Using EXCLUDE mode — correct for hard-stop pauses (see events.py correction).
#
# Meta regime event (2026-06-22 — Task 2):
#   Attribution window tightened for the 2026 Activation campaign (~1-day click).
#   This credits fewer installs per £ spend vs 2025 EMC Scotland (longer window).
#   Boundary = 2026-01-01 (confirmed from data: last 2025 row 2025-12-29,
#   first 2026 row 2026-01-07, consistent with EMC→Activation handover).
#   Applied to Meta only — TikTok/Snapchat had no equivalent window change.
def subway_events() -> List[KnownEvent]:
    return [
        KnownEvent.pause(
            name="nov_pause_2025",
            start="2025-11-05",
            end="2025-11-30",
            mode=EventMode.EXCLUDE,
        ),
        KnownEvent.regime(
            name="meta_regime_2026",
            boundary="2026-01-01",
            platforms=["Meta"],
        ),
    ]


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


# ── Pre-built configs ─────────────────────────────────────────────────────────

def subway_config() -> ClientConfig:
    """
    Production config for Subway paid-social (Meta, TikTok, Snapchat).
    KPI = installs.  Events = November 2025 pause + Meta regime 2026.
    lag_days = 0 — global default (no lag).  Per-platform lags override this.
    platform_lag_days — per-platform attribution windows (decision 2.7, 2026-06-24):
      Meta:     0  (1-day attribution window — installs credited same day as click;
                    rolling lag models a delay that the measurement says isn't there)
      TikTok:   7  (7-day-click SKAdNetwork tail; installs arrive days after spend)
      Snapchat: 7  (same reasoning as TikTok)
    n_bootstrap = 10,000 — raised 2026-06-22 (Task 3 Step 0) for seed stability.

    sd_threshold / sd_k / sd_cap — Subway calibration (Task 3, 2026-06-22):
      sd_k=4, sd_cap=1.5 — RECOMMENDED, AWAITING SIGN-OFF.
      k=4 is the minimum slope at which cap=1.5 is binding for Snapchat's
      score (0.37); k=5 or 6 are redundant at this cap for this client.
      cap=1.5 (sd_mult 1.5×, variance 2.25×) gives meaningful conservatism
      for a 74-day, 1-campaign-period platform without over-penalising.
      Blended CPI at recommended values: £9.05 (with Snapchat).
      AWAITING SIGN-OFF — do not treat as final without confirmation.

    contribution_cap_threshold / contribution_cap_max_improvement (decision 8.6, 2026-06-22):
      Asymmetric thin-platform contribution cap.  A platform with quality
      score < 0.5 may improve the blended CPI by at most 15% vs the blend
      without it.  Conservative influence (raising the blend) always passes.
      contribution_cap_max_improvement=0.15 — PROVISIONAL, AWAITING SIGN-OFF.
    """
    return ClientConfig(
        client_name="Subway",
        platform_col="Tactic",
        date_col="date",
        spend_col="spend",
        target_col="conversions",
        kpi_label="installs",
        cost_label="CPI",
        guarantee_pct=20,
        events=subway_events(),
        include_dow=False,
        lag_days=0,
        platform_lag_days={"TikTok": 7, "Snapchat": 7},  # Meta: 0 (1-day attribution)
        n_bootstrap=10_000,
        sd_threshold=0.5,
        sd_k=4.0,    # RECOMMENDED — AWAITING SIGN-OFF (see docstring)
        sd_cap=1.5,  # RECOMMENDED — AWAITING SIGN-OFF (see docstring)
        contribution_cap_threshold=0.5,
        contribution_cap_max_improvement=0.15,  # PROVISIONAL — AWAITING SIGN-OFF
    )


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
