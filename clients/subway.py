"""Subway paid-social — production client profile."""

from __future__ import annotations

import pandas as pd

from src.config import ClientConfig
from src.events import EventMode, KnownEvent

from .profile import ClientProfile

# Pause dates confirmed from data (2026-06-18): hard stop Nov 5–30 2025.
# Meta regime boundary 2026-01-01 (attribution window tightened for Activation).
_EVENTS = [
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

profile = ClientProfile(
    name="subway",
    config=ClientConfig(
        client_name="Subway",
        platform_col="Tactic",
        date_col="date",
        spend_col="spend",
        target_col="conversions",
        kpi_label="installs",
        cost_label="CPI",
        guarantee_pct=20,
        events=_EVENTS,
        include_dow=False,
        lag_days=0,
        platform_lag_days={"TikTok": 7, "Snapchat": 7},
        n_bootstrap=10_000,
        sd_threshold=0.5,
        sd_k=4.0,
        sd_cap=1.5,
        contribution_cap_threshold=0.5,
        contribution_cap_max_improvement=0.15,
    ),
    data_path="../../Data/Subway Daily Install data_no Google.csv",
    v0_floor={
        "Meta": {"MAPE_CPI_%": 33.93, "MAE_CPI_£": 0.856},
        "TikTok": {"MAPE_CPI_%": 67.71, "MAE_CPI_£": 1.459},
    },
    cv_cutoffs=[
        pd.Timestamp("2025-10-01"),
        pd.Timestamp("2026-01-01"),
    ],
    budget=75_000,
    days=84,
    attribution_windows={
        "Meta": "1-day click",
        "TikTok": "7-day click + SKAdNetwork",
        "Snapchat": "7-day click + 1-day view",
    },
)
