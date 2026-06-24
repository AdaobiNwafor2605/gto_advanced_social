#!/usr/bin/env python3
"""
Generate a synthetic daily paid-social dataset for playbook / pipeline testing.

Output CSV columns (non-Subway names — proves config generality):
  channel, session_date, ad_spend, store_visits

Designed events (configure in ``clients/simulated.py`` — must match generator constants):
  - Hard-stop pause Aug 5–20 2025 on Alpha + Beta (spend = 0)
  - Regime boundary 2026-01-01 on Alpha (lower install efficiency post-boundary)
  - Gamma launches 2026-01-15 (thin / late-start platform — triggers quality + cap paths)

Usage:
  python scripts/generate_simulated_client_data.py
  python scripts/generate_simulated_client_data.py --out data/my_sim.csv --seed 99
"""

from __future__ import annotations

import argparse
from pathlib import Path

import numpy as np
import pandas as pd

# Platform DGP parameters: (intercept, ln_spend slope, base daily spend £, spend noise)
_PLATFORMS = {
    "Alpha": {"intercept": 2.0, "slope": 0.55, "base_spend": 500.0, "spend_sd": 120.0, "lag": 0},
    "Beta":  {"intercept": 1.8, "slope": 0.50, "base_spend": 350.0, "spend_sd": 90.0,  "lag": 7},
    "Gamma": {"intercept": 2.2, "slope": 0.48, "base_spend": 280.0, "spend_sd": 70.0,  "lag": 7},
}

DATE_START = "2024-04-01"
DATE_END   = "2026-05-31"
GAMMA_START = "2026-01-15"   # late start → thin platform, no gate folds

# Events embedded in the data generator (must match clients/simulated.py)
PAUSE_START = "2025-08-05"
PAUSE_END   = "2025-09-20"
PAUSE_PLATFORMS = {"Alpha", "Beta"}
REGIME_BOUNDARY = pd.Timestamp("2026-01-01")
REGIME_PLATFORM = "Alpha"
REGIME_LOG_DROP = 0.12   # ~11% fewer store_visits post-boundary at same spend


def _rolling_spend(spend: np.ndarray, lag: int) -> np.ndarray:
    if lag <= 0:
        return spend.copy()
    s = pd.Series(spend)
    return s.rolling(lag, min_periods=1).sum().values


def generate_platform(
    platform: str,
    dates: pd.DatetimeIndex,
    rng: np.random.Generator,
) -> pd.DataFrame:
    p = _PLATFORMS[platform]
    n = len(dates)
    spend = np.maximum(rng.normal(p["base_spend"], p["spend_sd"], n), 0.0)

    # Late-start platform
    if platform == "Gamma":
        spend[dates < pd.Timestamp(GAMMA_START)] = 0.0

    # Hard-stop pause
    if platform in PAUSE_PLATFORMS:
        mask_pause = (dates >= pd.Timestamp(PAUSE_START)) & (dates <= pd.Timestamp(PAUSE_END))
        spend[mask_pause] = 0.0

    signal = _rolling_spend(spend, p["lag"])
    mu = np.exp(p["intercept"] + p["slope"] * np.log(np.maximum(signal, 1.0)))

  # Regime level shift (Alpha only, post-boundary)
    if platform == REGIME_PLATFORM:
        mu[dates >= REGIME_BOUNDARY] *= np.exp(-REGIME_LOG_DROP)

    # Over-dispersed counts (NB-like)
    alpha_od = 25.0
    store_visits = rng.negative_binomial(n=alpha_od, p=alpha_od / (alpha_od + mu))

    # Zero-spend / positive-install tail (lag attribution) on Beta/Gamma
    if p["lag"] > 0:
        for i in range(1, n):
            if spend[i] == 0 and signal[i] > 0 and rng.random() < 0.08:
                store_visits[i] = max(store_visits[i], rng.poisson(mu[i] * 0.3))

    # Pause days: no spend, no store_visits
    if platform in PAUSE_PLATFORMS:
        mask_pause = (dates >= pd.Timestamp(PAUSE_START)) & (dates <= pd.Timestamp(PAUSE_END))
        store_visits[mask_pause] = 0

    return pd.DataFrame({
        "channel": platform,
        "session_date": dates,
        "ad_spend": np.round(spend, 2),
        "store_visits": store_visits.astype(int),
    })


def generate(seed: int = 42) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    dates = pd.date_range(DATE_START, DATE_END, freq="D")
    frames = [generate_platform(p, dates, rng) for p in _PLATFORMS]
    df = pd.concat(frames, ignore_index=True)
    df["session_date"] = df["session_date"].dt.strftime("%d/%m/%Y")  # dayfirst-friendly
    return df.sort_values(["channel", "session_date"]).reset_index(drop=True)


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate simulated client CSV for V1 playbook.")
    parser.add_argument(
        "--out",
        default=str(Path(__file__).resolve().parents[1] / "data" / "simulated_demo_client.csv"),
        help="Output CSV path",
    )
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()

    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    df = generate(seed=args.seed)
    df.to_csv(out, index=False)

    print(f"Wrote {len(df):,} rows → {out}")
    print(f"Platforms: {sorted(df['channel'].unique())}")
    print(f"Date range: {df['session_date'].min()} → {df['session_date'].max()}")
    print()
    print("Event windows baked into data (match clients/simulated.py):")
    print(f"  Pause (hard stop): {PAUSE_START} → {PAUSE_END}  platforms={sorted(PAUSE_PLATFORMS)}")
    print(f"  Regime boundary:   {REGIME_BOUNDARY.date()}  platform={REGIME_PLATFORM}")
    print(f"  Gamma start:       {GAMMA_START}")
    print()
    for ch, sub in df.groupby("channel"):
        active = sub[(sub["ad_spend"] > 0) & (sub["store_visits"] > 0)]
        print(f"  {ch:<6} rows={len(sub):>4}  active+install={len(active):>4}")


if __name__ == "__main__":
    main()
