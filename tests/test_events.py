"""Tests for src/events.py — verified on synthetic data with known ground truth."""

import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

import pandas as pd
import pytest
from src.events import EventMode, KnownEvent, apply_events


def make_df(n=30, start="2025-10-01"):
    dates = pd.date_range(start, periods=n, freq="D")
    return pd.DataFrame({"date": dates, "spend": 100.0, "conversions": 50.0})


# ── KnownEvent ────────────────────────────────────────────────────────────────

def test_pause_constructor_defaults_exclude():
    e = KnownEvent.pause("test", "2025-11-05", "2025-11-30")
    assert e.mode == EventMode.EXCLUDE
    assert e.name == "test"
    assert e.start == pd.Timestamp("2025-11-05")
    assert e.end   == pd.Timestamp("2025-11-30")


def test_intersects_true():
    e = KnownEvent.pause("p", "2025-10-10", "2025-10-20")
    df = make_df(n=30, start="2025-10-01")
    assert e.intersects(df["date"]) is True


def test_intersects_false():
    e = KnownEvent.pause("p", "2025-12-01", "2025-12-10")
    df = make_df(n=30, start="2025-10-01")
    assert e.intersects(df["date"]) is False


# ── apply_events: EXCLUDE ─────────────────────────────────────────────────────

def test_exclude_drops_correct_rows():
    df = make_df(n=30, start="2025-10-01")
    event = KnownEvent("nov_pause", pd.Timestamp("2025-10-10"), pd.Timestamp("2025-10-15"),
                        mode=EventMode.EXCLUDE)
    df_out, cols = apply_events(df, [event])
    # Oct 10–15 = 6 days removed
    assert len(df_out) == 30 - 6
    assert cols == []
    assert not any((df_out["date"] >= event.start) & (df_out["date"] <= event.end))


def test_exclude_empty_events_returns_unchanged():
    df = make_df(n=10)
    df_out, cols = apply_events(df, [])
    assert len(df_out) == 10
    assert cols == []


# ── apply_events: INDICATOR ───────────────────────────────────────────────────

def test_indicator_adds_binary_column():
    df = make_df(n=30, start="2025-10-01")
    event = KnownEvent("soft_dip", pd.Timestamp("2025-10-10"), pd.Timestamp("2025-10-15"),
                        mode=EventMode.INDICATOR)
    df_out, cols = apply_events(df, [event])
    assert "event_soft_dip" in df_out.columns
    assert "event_soft_dip" in cols
    assert len(df_out) == 30  # no rows dropped
    inside = (df_out["date"] >= event.start) & (df_out["date"] <= event.end)
    assert df_out.loc[inside, "event_soft_dip"].all()
    assert not df_out.loc[~inside, "event_soft_dip"].any()


def test_indicator_no_column_if_no_intersection():
    """Decision 6.5: no dead all-zero regressor when event is outside platform data."""
    df = make_df(n=30, start="2026-01-01")  # platform starts Jan 2026
    event = KnownEvent("nov_pause", pd.Timestamp("2025-11-05"), pd.Timestamp("2025-11-30"),
                        mode=EventMode.INDICATOR)
    df_out, cols = apply_events(df, [event])
    assert cols == []
    assert "event_nov_pause" not in df_out.columns
    assert len(df_out) == 30


# ── apply_events: NONE ────────────────────────────────────────────────────────

def test_none_keeps_rows_and_adds_nothing():
    df = make_df(n=20)
    event = KnownEvent("silent", pd.Timestamp("2025-10-05"), pd.Timestamp("2025-10-10"),
                        mode=EventMode.NONE)
    df_out, cols = apply_events(df, [event])
    assert len(df_out) == 20
    assert cols == []


# ── Multiple events ───────────────────────────────────────────────────────────

def test_multiple_events():
    df = make_df(n=60, start="2025-10-01")
    events = [
        KnownEvent("pause", pd.Timestamp("2025-10-10"), pd.Timestamp("2025-10-15"),
                   mode=EventMode.EXCLUDE),
        KnownEvent("dip", pd.Timestamp("2025-11-01"), pd.Timestamp("2025-11-05"),
                   mode=EventMode.INDICATOR),
    ]
    df_out, cols = apply_events(df, events)
    assert len(df_out) == 60 - 6   # Oct 10–15 removed
    assert "event_dip" in cols
    assert "event_pause" not in cols  # EXCLUDE doesn't add a column


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
