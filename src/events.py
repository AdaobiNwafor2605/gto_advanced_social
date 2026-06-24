"""
events.py — General known-event handler for the V1 MMM pipeline.

Decisions implemented:
  6.1  General event list (zero or more), no hardcoded pause.
  6.2  Three first-class modes: INDICATOR, EXCLUDE, NONE.
  6.3  Default mode for a pause is EXCLUDE (see correction below).
  6.5  Event not intersecting a platform's data → no column added.

CORRECTION TO DECISION 6.3 (logged 2026-06-18):
  The data shows the November 2025 pause is a HARD STOP (spend = £0 for
  both Meta and TikTok, Nov 5–30), not a "soft dip" as characterised in
  the decision log.  An INDICATOR regressor requires rows in the design
  matrix — but since those rows have spend = 0 they are already dropped
  by the zero-spend filter before the event handler sees them.  Therefore:
    - INDICATOR mode has no effect on a hard-stop pause.
    - EXCLUDE mode is the correct default (equivalent to V0 behaviour).
  This correction overrides decision 6.3 for hard-stop events.
  INDICATOR remains valid for soft-dip events (spend dips but stays > 0).

NEW: REGIME mode (added 2026-06-22 — Task 2):
  A persistent level-shift event where measurement conditions changed at a
  known date and forecasting always uses the post-change regime.
  Two key differences from INDICATOR (pause):
    1. Persistent (not windowed): indicator = 0 before boundary, 1 for ALL
       rows on/after it.  Never returns to 0.
    2. Forecast default = 1 (latest regime), not 0.  Future campaigns are
       measured under the post-boundary conditions, so we forecast into
       the post-boundary regime.
  Only added to a platform's design matrix if the data SPANS the boundary
  (some rows before AND after) — an all-0 or all-1 column has no variation
  and is useless as a regressor (extension of decision 6.5).

  Meta's 2025→2026 attribution-window change is the first instance (boundary
  2026-01-01).  The event is configured as platform-specific (platforms=['Meta'])
  so it is not applied to TikTok or Snapchat.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import List, Optional, Tuple

import pandas as pd


class EventMode(str, Enum):
    INDICATOR = "INDICATOR"  # binary level-shift within a window (soft-dip pauses)
    EXCLUDE   = "EXCLUDE"    # drop the rows (correct for hard-stop pauses)
    NONE      = "NONE"       # keep rows, no regressor
    REGIME    = "REGIME"     # persistent level-shift; forecast default = 1


@dataclass
class KnownEvent:
    """
    One exogenous event that should not distort the spend–installs slope.

    Attributes
    ----------
    name             : short identifier, used as the column suffix for INDICATOR
                       and REGIME modes.
    start            : first date of the event (inclusive).  For REGIME events
                       this is the boundary date (all rows on/after get indicator=1).
    end              : last date of the event (inclusive).  Not used for REGIME
                       (open-ended).  Set to None for REGIME events.
    mode             : how to handle this event in the design matrix.
    forecast_default : value to use for this event column when predicting into
                       the future (i.e. when the caller does not explicitly pass
                       event_indicators).  0 for pauses (predict into baseline);
                       1 for REGIME events (predict into post-boundary regime).
    platforms        : if set, this event is only applied to platforms in the list.
                       None (default) means the event applies to all platforms.
    """
    name:             str
    start:            pd.Timestamp
    end:              Optional[pd.Timestamp] = None
    mode:             EventMode = EventMode.EXCLUDE
    forecast_default: int = 0
    platforms:        Optional[List[str]] = field(default=None)

    def __post_init__(self) -> None:
        self.start = pd.Timestamp(self.start)
        if self.end is not None:
            self.end = pd.Timestamp(self.end)

    # ── Convenience constructors ───────────────────────────────────────────

    @classmethod
    def pause(
        cls,
        name:  str,
        start,
        end,
        mode:  EventMode = EventMode.EXCLUDE,
        platforms: Optional[List[str]] = None,
    ) -> "KnownEvent":
        """
        Create a KnownEvent for a spend pause.

        Default mode is EXCLUDE — the correct choice for hard-stop pauses
        (spend = £0 during the window) because INDICATOR requires positive-spend
        rows in the design matrix.  Pass mode=EventMode.INDICATOR explicitly for
        soft-dip pauses where spend dips but never reaches zero.
        """
        return cls(name=name, start=start, end=end, mode=mode,
                   forecast_default=0, platforms=platforms)

    @classmethod
    def regime(
        cls,
        name:      str,
        boundary,
        platforms: Optional[List[str]] = None,
    ) -> "KnownEvent":
        """
        Create a persistent level-shift (regime/step) event.

        The indicator = 0 before *boundary*, 1 for all rows on/after it.
        forecast_default = 1: forecasting forward means forecasting INTO the
        post-boundary regime, so the indicator defaults to 1 in predictions
        (opposite of a pause, which defaults to 0).

        Only applied to platforms listed in *platforms* (None = all).
        """
        return cls(
            name=name,
            start=pd.Timestamp(boundary),
            end=None,  # open-ended — never returns to 0
            mode=EventMode.REGIME,
            forecast_default=1,
            platforms=platforms,
        )

    # ── Helpers ────────────────────────────────────────────────────────────

    def intersects(self, dates: pd.Series) -> bool:
        """True if any date in *dates* falls within the event window."""
        if self.end is None:
            return bool((dates >= self.start).any())
        return bool(((dates >= self.start) & (dates <= self.end)).any())


def apply_events(
    df:        pd.DataFrame,
    events:    List[KnownEvent],
    date_col:  str = "date",
    platform:  str = "",
) -> Tuple[pd.DataFrame, List[str]]:
    """
    Apply a list of KnownEvent objects to a DataFrame (for one platform).

    For EXCLUDE events  → rows within the event window are dropped.
    For INDICATOR events → a binary column `event_<name>` (1 inside window,
                           0 outside) is added, BUT ONLY if the event window
                           intersects the platform's dates.  If it doesn't
                           intersect, no column is added and no error is raised
                           (decision 6.5: never add a dead all-zero regressor).
    For REGIME events   → a binary column `event_<name>` (0 before boundary,
                           1 on/after) is added, BUT ONLY if the data spans the
                           boundary (i.e. some rows before AND some after).  If
                           all data is pre- or all post-boundary, no column is
                           added (no variation → useless regressor, per 6.5).
    For NONE events     → rows are kept and no column is added.

    Events with a non-empty `platforms` list are skipped for platforms not
    in that list.

    Parameters
    ----------
    df       : platform DataFrame (dates already parsed to pd.Timestamp).
    events   : list of KnownEvent objects (empty list → df returned unchanged).
    date_col : name of the date column.
    platform : name of the current platform (used for platform-level filtering).

    Returns
    -------
    df_out     : modified copy of df.
    event_cols : list of INDICATOR/REGIME column names that were added.
    """
    if not events:
        return df.copy(), []

    df_out     = df.copy()
    event_cols: List[str] = []

    for event in events:
        # Platform filter — skip events not configured for this platform
        if event.platforms and platform and platform not in event.platforms:
            continue

        if event.mode == EventMode.EXCLUDE:
            mask = (df_out[date_col] >= event.start) & (df_out[date_col] <= event.end)
            df_out = df_out[~mask].copy()

        elif event.mode == EventMode.INDICATOR:
            mask = (df_out[date_col] >= event.start) & (df_out[date_col] <= event.end)
            if mask.any():
                col = f"event_{event.name}"
                df_out[col] = mask.astype(int)
                event_cols.append(col)
            # If no rows intersect, add nothing (decision 6.5).

        elif event.mode == EventMode.REGIME:
            pre_mask  = df_out[date_col] <  event.start
            post_mask = df_out[date_col] >= event.start
            # Only add if data spans the boundary (need variation for a regressor)
            if pre_mask.any() and post_mask.any():
                col = f"event_{event.name}"
                df_out[col] = post_mask.astype(int)
                event_cols.append(col)

        # EventMode.NONE: no structural change to df_out.

    return df_out.reset_index(drop=True), event_cols
