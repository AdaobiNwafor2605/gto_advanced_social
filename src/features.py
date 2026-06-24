"""
features.py — Feature builder for the V1 NB GLM pipeline.

Decisions implemented:
  2.5  Zero-spend / zero-install rows dropped (V0 stub, lag_days=0 default).
  2.6  With lag_days > 0: attribution-lag rows recovered via rolling spend window.
       Zero-spend rows are kept when the rolling spend over the prior lag window
       is positive, recovering the 53 zero-spend / 2,903 install rows.
  5.5  Day-of-week is an optional flag, off by default.
  5.6  KPI is parameterised (target_col, spend_col).
  6.x  Known-event handling delegated to events.apply_events().
"""

from __future__ import annotations

from typing import List, Tuple

import numpy as np
import pandas as pd

from .events import KnownEvent, apply_events


def build_features(
    df:                pd.DataFrame,
    events:            List[KnownEvent] | None = None,
    include_dow:       bool = False,
    lag_days:          int  = 0,
    date_col:          str  = "date",
    spend_col:         str  = "spend",
    target_col:        str  = "conversions",
    platform:          str  = "",
) -> Tuple[pd.DataFrame, List[str]]:
    """
    Build the design matrix for one platform's DataFrame.

    Steps
    -----
    1. Compute the spend signal (V0: current spend; lag_days>0: rolling window).
    2. Filter rows: keep where spend_signal > 0 AND installs > 0.
    3. Apply known events (EXCLUDE / INDICATOR / NONE — decision 6.x).
    4. Add ln(spend_signal) as the core spend feature.
    5. Optionally add day-of-week dummies, Monday as reference (decision 5.5).

    Attribution lag (lag_days > 0)
    --------------------------------
    When lag_days > 0, spend is replaced by a rolling sum over the lag window
    (current day + prior lag_days-1 days).  This recovers zero-current-spend rows
    where installs are attributable to prior-period activity — the 53-row / 2,903-
    install signal identified as action item 2.7.

    Steady-state assumption for guarantee scoring: when predicting a future
    campaign at constant daily_spend, caller should pass
      spend = daily_spend * lag_days
    to match the training distribution (documented in intervals.py).

    Parameters
    ----------
    df          : raw platform DataFrame (dates should be parseable as Timestamp).
                  Must be single-platform; rolling is computed within this df.
    events      : list of KnownEvent objects; None or [] means no events.
    include_dow : if True, add day-of-week dummies (Tue–Sun; Mon is reference).
    lag_days    : attribution window in days.  0 = V0 stub (current spend only).
                  Subway default = 7 (standard mobile attribution window).
    date_col    : column name for dates.
    spend_col   : column name for spend.
    target_col  : column name for the KPI count (installs / signups / …).
    platform    : platform name; passed to apply_events for platform-level
                  event filtering (e.g. regime events scoped to one platform).

    Returns
    -------
    df_out      : filtered, feature-enriched copy of df.
    feature_cols: ordered list of feature column names (without intercept).
    """
    events = events or []
    df_out = df.copy()

    # Ensure dates are Timestamps for event intersection checks
    if not pd.api.types.is_datetime64_any_dtype(df_out[date_col]):
        df_out[date_col] = pd.to_datetime(df_out[date_col], dayfirst=True)

    # ── Step 1: compute spend signal ──────────────────────────────────────
    if lag_days > 0:
        # Sort chronologically so rolling runs in the right direction, then
        # restore the original order afterward.
        df_out = df_out.sort_values(date_col).copy()
        df_out["_spend_signal"] = (
            df_out[spend_col]
            .rolling(window=lag_days, min_periods=1)
            .sum()
        )
        spend_signal_col = "_spend_signal"
    else:
        spend_signal_col = spend_col

    # ── Step 2: row filter ────────────────────────────────────────────────
    df_out = df_out[
        (df_out[spend_signal_col] > 0) & (df_out[target_col] > 0)
    ].copy()

    # ── Step 3: known-event handling (decision 6.x) ────────────────────────
    df_out, event_cols = apply_events(df_out, events, date_col=date_col, platform=platform)

    # ── Step 4: ln(spend_signal) ──────────────────────────────────────────
    if lag_days > 0:
        spend_feat_col = f"ln_spend_roll_{lag_days}d"
        df_out[spend_feat_col] = np.log(df_out[spend_signal_col])
        df_out = df_out.drop(columns=["_spend_signal"])
    else:
        spend_feat_col = "ln_spend"
        df_out[spend_feat_col] = np.log(df_out[spend_col])

    feature_cols: List[str] = [spend_feat_col]

    # ── Step 5: day-of-week dummies (optional, default off) ───────────────
    if include_dow:
        dow = pd.to_datetime(df_out[date_col]).dt.dayofweek  # 0=Mon … 6=Sun
        dow_names = {1: "Tue", 2: "Wed", 3: "Thu", 4: "Fri", 5: "Sat", 6: "Sun"}
        for d, name in dow_names.items():
            col = f"dow_{name}"
            df_out[col] = (dow == d).astype(int)
            feature_cols.append(col)

    feature_cols.extend(event_cols)

    return df_out.reset_index(drop=True), feature_cols
