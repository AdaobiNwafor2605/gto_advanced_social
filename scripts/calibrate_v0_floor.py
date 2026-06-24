#!/usr/bin/env python3
"""Run V0 gate per platform and print v0_floor dict for a client profile."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from clients import load_client  # noqa: E402
from src.evaluation import run_gate  # noqa: E402


def main() -> None:
    parser = argparse.ArgumentParser(description="Calibrate v0_floor for a client profile.")
    parser.add_argument(
        "--client",
        default="simulated",
        help="Client profile name (clients/<name>.py). Default: simulated",
    )
    args = parser.parse_args()

    client = load_client(args.client)
    data_file = ROOT / "notebooks" / client.data_path
    if not data_file.exists():
        # data_path may already be relative to project root
        alt = ROOT / client.data_path.lstrip("../")
        if alt.exists():
            data_file = alt
        else:
            raise SystemExit(
                f"Data file not found for client {args.client!r}.\n"
                f"  Tried: {ROOT / 'notebooks' / client.data_path}\n"
                f"  Tried: {alt}\n"
                f"Generate simulated data: python scripts/generate_simulated_client_data.py"
            )

    cfg = client.config
    df = pd.read_csv(data_file)
    df[cfg.date_col] = pd.to_datetime(df[cfg.date_col], dayfirst=True)

    platforms = sorted(df[cfg.platform_col].unique())
    floor: dict = {}

    print(f"V0 gate — client={args.client!r}  data={data_file.name}\n")
    for platform in platforms:
        gr = run_gate(
            df,
            platform=platform,
            platform_col=cfg.platform_col,
            events=cfg.events,
            include_dow=cfg.include_dow,
            lag_days=cfg.lag_days,
            platform_lag_days=cfg.platform_lag_days,
            date_col=cfg.date_col,
            spend_col=cfg.spend_col,
            target_col=cfg.target_col,
            cutoffs=client.cv_cutoffs,
        )
        if gr.v0_mean_MAPE_CPI is None:
            print(f"  {platform}: no valid folds — omit from v0_floor")
            continue
        floor[platform] = {
            "MAPE_CPI_%": round(gr.v0_mean_MAPE_CPI, 2),
            "MAE_CPI_£": round(gr.v0_mean_MAE_CPI, 4),
        }
        print(
            f"  {platform}: V0 MAPE={gr.v0_mean_MAPE_CPI:.2f}%  "
            f"MAE=£{gr.v0_mean_MAE_CPI:.4f}  "
            f"V1 MAPE={gr.v1_mean_MAPE_CPI:.2f}%  gate={gr.passes_gate}"
        )

    print(f"\nPaste into clients/{args.client}.py → profile.v0_floor:\n")
    print("v0_floor = {")
    for p, v in floor.items():
        print(f'    "{p}": {{"MAPE_CPI_%": {v["MAPE_CPI_%"]}, "MAE_CPI_£": {v["MAE_CPI_£"]}}},')
    print("}")


if __name__ == "__main__":
    main()
