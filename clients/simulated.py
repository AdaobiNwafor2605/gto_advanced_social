"""
Simulated DemoCo client — synthetic data for playbook dry-runs.

Data: ``data/simulated_demo_client.csv`` (``scripts/generate_simulated_client_data.py``).
Event dates here must stay in sync with that generator script.
"""

from __future__ import annotations

import pandas as pd

from src.config import ClientConfig
from src.events import EventMode, KnownEvent

from .profile import ClientProfile

_EVENTS = [
    KnownEvent.pause(
        name="summer_pause_2025",
        start="2025-08-05",
        end="2025-09-20",
        mode=EventMode.EXCLUDE,
        platforms=["Alpha", "Beta"],
    ),
    KnownEvent.regime(
        name="alpha_regime_2026",
        boundary="2026-01-01",
        platforms=["Alpha"],
    ),
]

profile = ClientProfile(
    name="simulated",
    config=ClientConfig(
        client_name="DemoCo (simulated)",
        platform_col="channel",
        date_col="session_date",
        spend_col="ad_spend",
        target_col="store_visits",
        kpi_label="store_visits",
        cost_label="CPI",
        guarantee_pct=20,
        events=_EVENTS,
        include_dow=False,
        lag_days=0,
        platform_lag_days={"Beta": 7, "Gamma": 7},
        n_bootstrap=5_000,
        sd_threshold=0.5,
        sd_k=4.0,
        sd_cap=1.5,
        contribution_cap_threshold=0.5,
        contribution_cap_max_improvement=0.15,
    ),
    data_path="../data/simulated_demo_client.csv",
    v0_floor={
        "Alpha": {"MAPE_CPI_%": 18.34, "MAE_CPI_£": 0.5326},
        "Beta": {"MAPE_CPI_%": 16.91, "MAE_CPI_£": 0.207},
        # Gamma: no valid CV folds (late start) — omit; triggers thin-platform path
    },
    cv_cutoffs=[
        pd.Timestamp("2025-10-01"),
        pd.Timestamp("2026-01-01"),
    ],
    budget=50_000,
    days=60,
    attribution_windows={
        "Alpha": "1-day click",
        "Beta": "7-day click",
        "Gamma": "7-day click",
    },
    notes="Re-run scripts/calibrate_v0_floor.py --client simulated after regenerating data.",
)
