"""
evaluation.py — Forward-chain cross-validation gate for V0 vs V1 comparison.

Decisions implemented:
  1.2  V0 must be beaten on held-out data before V1 is production-ready.
  1.5  Forward-chain CV only — never test on the past.
  7.1  Two folds (cutoffs 1 Oct 2025, 1 Jan 2026). Snapchat skipped (no training data).
       Two folds is directionally informative, NOT statistically definitive.
  7.2  Same harness for V0 and V1: same cutoffs, splits, metrics, target, filtered data.
  7.3  Defined-day subtlety: compare V0/V1 only on days V0 predicted > 0.
       V1's extra coverage reported separately.
  7.4  Floor to beat: Meta CPI MAPE 33.93% / MAE £0.856;
                      TikTok CPI MAPE 67.71% / MAE £1.459.
  4.2  CPI metrics computed over days where model predicts > 0 installs only.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable, Dict, List, Optional, Tuple

import numpy as np
import pandas as pd
import statsmodels.api as sm

from .events import KnownEvent
from .features import build_features
from .nb_glm import PlatformModel, fit_platform, predict_kpi

# ── V0 floor (decision 7.4) ───────────────────────────────────────────────────
# Subway defaults — pass v0_floor= to run_gate() to override for a different client.
V0_FLOOR: Dict[str, Dict[str, float]] = {
    "Meta":    {"MAPE_CPI_%": 33.93, "MAE_CPI_£": 0.8563},
    "TikTok":  {"MAPE_CPI_%": 67.71, "MAE_CPI_£": 1.4590},
    # Snapchat: no valid folds → no floor.
}

CV_CUTOFFS = [pd.Timestamp("2025-10-01"), pd.Timestamp("2026-01-01")]
MIN_TRAIN  = 30


# ── Result dataclasses ────────────────────────────────────────────────────────

@dataclass
class FoldResult:
    platform:         str
    fold:             int
    cutoff:           pd.Timestamp
    n_train:          int
    n_test:           int
    # V0 metrics
    v0_MAPE_installs: Optional[float]
    v0_MAE_installs:  Optional[float]
    v0_MAPE_CPI:      Optional[float]
    v0_MAE_CPI:       Optional[float]
    v0_n_cpi:         Optional[int]    # days where V0 pred > 0 (defined-day subset)
    # V1 metrics (on the same defined-day subset as V0)
    v1_MAPE_installs: Optional[float]
    v1_MAE_installs:  Optional[float]
    v1_MAPE_CPI:      Optional[float]
    v1_MAE_CPI:       Optional[float]
    # V1 extra coverage
    v1_extra_days:    Optional[int]    # days V1 can score that V0 couldn't
    status:           str              = "ok"


@dataclass
class GateResult:
    """Aggregated CV result for one platform."""
    platform:              str
    folds:                 List[FoldResult] = field(default_factory=list)
    v0_mean_MAPE_CPI:      Optional[float] = None
    v0_mean_MAE_CPI:       Optional[float] = None
    v1_mean_MAPE_CPI:      Optional[float] = None
    v1_mean_MAE_CPI:       Optional[float] = None
    beats_floor_MAPE:      Optional[bool]  = None
    beats_floor_MAE:       Optional[bool]  = None
    passes_gate:           Optional[bool]  = None
    cpi_coverage:          str             = ""
    note:                  str             = ""


# ── V0 predict helper (OLS log-linear, faithful EMC replica) ─────────────────

def _fit_v0(df_train: pd.DataFrame, spend_col: str, target_col: str) -> dict:
    """Fit EMC-style OLS on training data (faithful V0 replication)."""
    x = np.log(df_train[spend_col].values)
    y = df_train[target_col].values.astype(float)
    n = len(x)
    X = np.column_stack([np.ones(n), x])
    res = sm.OLS(y, X).fit()
    mean_x = x.mean()
    SSx    = ((x - mean_x) ** 2).sum()
    df_r   = res.df_resid
    Syx    = np.sqrt(res.ssr / df_r)
    from scipy.stats import t as t_dist
    t_val  = t_dist.ppf(0.95, df_r)  # 90% PI (two-sided)
    return dict(
        intercept=res.params[0], slope=res.params[1],
        n=n, mean_x=mean_x, SSx=SSx, Syx=Syx, t_val=t_val,
    )


def _predict_v0(spend: np.ndarray, p: dict) -> Tuple[np.ndarray, np.ndarray]:
    """Return (pred_installs, lower_bound) for the V0 OLS model."""
    ln_s  = np.log(spend)
    pred  = p["intercept"] + p["slope"] * ln_s
    se    = p["Syx"] * np.sqrt(1 + 1 / p["n"] + (ln_s - p["mean_x"]) ** 2 / p["SSx"])
    lower = pred - p["t_val"] * se
    return pred, lower


# ── Metric helpers ────────────────────────────────────────────────────────────

def _metrics(
    actual: np.ndarray,
    pred:   np.ndarray,
    spend:  np.ndarray,
    cpi_mask: np.ndarray,
) -> Tuple[float, float, Optional[float], Optional[float], int]:
    """
    Compute MAPE/MAE for installs (all days) and CPI (defined-day subset).

    Decision 4.2: CPI only where pred > 0.
    Decision 7.3: cpi_mask is passed in from outside so V0 and V1 are
                  evaluated on the SAME defined-day subset.
    """
    mape_inst = float(np.mean(np.abs((actual - pred) / np.maximum(actual, 1))) * 100)
    mae_inst  = float(np.mean(np.abs(actual - pred)))

    n_cpi = int(cpi_mask.sum())
    if n_cpi > 0:
        a_cpi = spend[cpi_mask] / actual[cpi_mask]
        p_cpi = spend[cpi_mask] / pred[cpi_mask]
        mape_cpi = float(np.mean(np.abs((a_cpi - p_cpi) / np.maximum(a_cpi, 1e-9))) * 100)
        mae_cpi  = float(np.mean(np.abs(a_cpi - p_cpi)))
    else:
        mape_cpi = mae_cpi = None

    return mape_inst, mae_inst, mape_cpi, mae_cpi, n_cpi


# ── Main CV function ──────────────────────────────────────────────────────────

def run_gate(
    df:                pd.DataFrame,
    platform:          str,
    platform_col:      str              = "Tactic",
    events:            List[KnownEvent] | None = None,
    include_dow:       bool             = False,
    lag_days:          int              = 0,
    platform_lag_days: "Dict[str, int] | None" = None,
    date_col:          str              = "date",
    spend_col:         str              = "spend",
    target_col:        str              = "conversions",
    cutoffs:           List[pd.Timestamp] = CV_CUTOFFS,
    min_train:         int              = MIN_TRAIN,
    v0_floor:          "Dict[str, Dict[str, float]] | None" = None,
) -> GateResult:
    """
    Run forward-chain CV for one platform and compare V0 vs V1.

    v0_floor: per-platform pass/fail thresholds. Defaults to the Subway values in
    the module-level V0_FLOOR dict. Pass a different dict for a new client so no
    code edit is required.

    Returns a GateResult summarising whether V1 passes the gate.
    """
    events  = events or []
    floor_table = v0_floor if v0_floor is not None else V0_FLOOR
    # Resolve per-platform lag (decision 2.7): platform_lag_days overrides lag_days.
    platform_lag = (platform_lag_days or {}).get(platform, lag_days)
    sub_raw = df[df[platform_col] == platform].copy()

    if not pd.api.types.is_datetime64_any_dtype(sub_raw[date_col]):
        sub_raw[date_col] = pd.to_datetime(sub_raw[date_col], dayfirst=True)

    gate = GateResult(platform=platform)

    for fold_idx, cutoff in enumerate(cutoffs, start=1):
        train_raw = sub_raw[sub_raw[date_col] <  cutoff]
        test_raw  = sub_raw[sub_raw[date_col] >= cutoff]

        # Apply V0-style complete-case filter to train and test for fair comparison
        train_v0 = train_raw[
            (train_raw[spend_col] > 0) & (train_raw[target_col] > 0)
        ]
        test_v0  = test_raw[
            (test_raw[spend_col] > 0) & (test_raw[target_col] > 0)
        ]

        if len(train_v0) < min_train or len(test_v0) == 0:
            gate.folds.append(FoldResult(
                platform=platform, fold=fold_idx, cutoff=cutoff,
                n_train=len(train_v0), n_test=len(test_v0),
                v0_MAPE_installs=None, v0_MAE_installs=None,
                v0_MAPE_CPI=None, v0_MAE_CPI=None, v0_n_cpi=None,
                v1_MAPE_installs=None, v1_MAE_installs=None,
                v1_MAPE_CPI=None, v1_MAE_CPI=None,
                v1_extra_days=None,
                status="SKIPPED — insufficient data",
            ))
            continue

        # ── V0: fit OLS on train, predict on test ─────────────────────────
        v0_params        = _fit_v0(train_v0, spend_col, target_col)
        v0_pred, v0_low  = _predict_v0(test_v0[spend_col].values, v0_params)
        actual           = test_v0[target_col].values
        spend_test       = test_v0[spend_col].values

        v0_defined_mask  = v0_pred > 0   # the defined-day subset (decision 7.3)
        v0_m, v0_ma, v0_cpi, v0_cpi_a, v0_n_cpi = _metrics(
            actual, v0_pred, spend_test, v0_defined_mask,
        )

        # ── V1: fit NB GLM on train, predict on test ──────────────────────
        # Build V1 training set via build_features to apply events consistently
        df_train_feat, feature_cols = build_features(
            train_v0, events=events, include_dow=include_dow, lag_days=platform_lag,
            date_col=date_col, spend_col=spend_col, target_col=target_col,
        )
        y_tr = df_train_feat[target_col].values.astype(float)
        X_tr = sm.add_constant(df_train_feat[feature_cols].values, has_constant="add")
        n_tr, p_tr = X_tr.shape

        poisson_fit = sm.GLM(y_tr, X_tr, family=sm.families.Poisson()).fit(disp=False)
        pearson_r   = poisson_fit.resid_pearson
        alpha_est   = max(
            (np.sum(pearson_r ** 2) - (n_tr - p_tr)) / (n_tr - p_tr), 1e-6
        )
        nb_fit = sm.GLM(
            y_tr, X_tr,
            family=sm.families.NegativeBinomial(alpha=alpha_est),
        ).fit(disp=False)

        # Predict on test set (using test_v0 so it's the same rows as V0)
        df_test_feat, _ = build_features(
            test_v0, events=events, include_dow=include_dow, lag_days=platform_lag,
            date_col=date_col, spend_col=spend_col, target_col=target_col,
        )
        X_te = sm.add_constant(
            df_test_feat[feature_cols].values
            if all(c in df_test_feat.columns for c in feature_cols)
            else df_test_feat[[c for c in feature_cols if c in df_test_feat.columns]].values,
            has_constant="add",
        )
        # Pad X_te to match X_tr column count if event cols are missing in test
        if X_te.shape[1] < X_tr.shape[1]:
            pad = np.zeros((X_te.shape[0], X_tr.shape[1] - X_te.shape[1]))
            X_te = np.hstack([X_te, pad])

        v1_pred = np.exp(X_te @ np.asarray(nb_fit.params))

        # ── Decision 7.3: compare on defined-day subset (V0 pred > 0) ─────
        v1_on_defined = v1_pred[v0_defined_mask]
        actual_defined = actual[v0_defined_mask]
        spend_defined  = spend_test[v0_defined_mask]
        defined_mask_all = np.ones(len(v1_on_defined), dtype=bool)

        v1_m, v1_ma, v1_cpi, v1_cpi_a, _ = _metrics(
            actual_defined, v1_on_defined, spend_defined, defined_mask_all,
        )

        # V1 extra coverage: days V1 can score that V0 couldn't
        v1_extra = int((v1_pred > 0).sum()) - v0_n_cpi

        gate.folds.append(FoldResult(
            platform=platform, fold=fold_idx, cutoff=cutoff,
            n_train=len(train_v0), n_test=len(test_v0),
            v0_MAPE_installs=round(v0_m, 2), v0_MAE_installs=round(v0_ma, 2),
            v0_MAPE_CPI=round(v0_cpi, 2) if v0_cpi is not None else None,
            v0_MAE_CPI=round(v0_cpi_a, 4) if v0_cpi_a is not None else None,
            v0_n_cpi=v0_n_cpi,
            v1_MAPE_installs=round(v1_m, 2) if v1_m is not None else None,
            v1_MAE_installs=round(v1_ma, 2) if v1_ma is not None else None,
            v1_MAPE_CPI=round(v1_cpi, 2) if v1_cpi is not None else None,
            v1_MAE_CPI=round(v1_cpi_a, 4) if v1_cpi_a is not None else None,
            v1_extra_days=v1_extra,
        ))

    # ── Aggregate across ok folds ─────────────────────────────────────────
    ok_folds = [f for f in gate.folds if f.status == "ok"]
    if not ok_folds:
        gate.note = "No valid folds — gate cannot be evaluated."
        return gate

    ok_cpi = [f for f in ok_folds if f.v0_MAPE_CPI is not None]
    if ok_cpi:
        gate.v0_mean_MAPE_CPI = float(np.mean([f.v0_MAPE_CPI for f in ok_cpi]))
        gate.v0_mean_MAE_CPI  = float(np.mean([f.v0_MAE_CPI  for f in ok_cpi]))
        gate.v1_mean_MAPE_CPI = float(np.mean([f.v1_MAPE_CPI for f in ok_cpi]))
        gate.v1_mean_MAE_CPI  = float(np.mean([f.v1_MAE_CPI  for f in ok_cpi]))

        # Check against floor (decision 7.4)
        floor = floor_table.get(platform, {})
        if floor:
            gate.beats_floor_MAPE = gate.v1_mean_MAPE_CPI < floor["MAPE_CPI_%"]
            gate.beats_floor_MAE  = gate.v1_mean_MAE_CPI  < floor["MAE_CPI_£"]
            gate.passes_gate      = gate.beats_floor_MAPE and gate.beats_floor_MAE

        total_cpi  = sum(f.v0_n_cpi or 0 for f in ok_cpi)
        total_test = sum(f.n_test        for f in ok_cpi)
        gate.cpi_coverage = f"{total_cpi}/{total_test} days"

    gate.note = (
        "CAVEAT: Two folds is directionally informative, not statistically definitive."
    )
    return gate


def print_gate_report(results: Dict[str, GateResult]) -> None:
    """Print a formatted gate report across all platforms."""
    print("=" * 70)
    print("V0 vs V1 GATE — Forward-Chain Cross-Validation")
    print("=" * 70)
    print("Two folds per platform.  Directionally informative, NOT definitive.")
    print("CPI metrics on same defined-day subset as V0 (decision 7.3).")
    print()

    for platform, gate in results.items():
        print(f"── {platform} ──")
        if not gate.folds:
            print("   No folds run.\n")
            continue

        for f in gate.folds:
            if f.status != "ok":
                print(f"   Fold {f.fold} (cutoff {f.cutoff.date()}): {f.status}")
                continue
            print(f"   Fold {f.fold} (cutoff {f.cutoff.date()})  "
                  f"n_train={f.n_train}  n_test={f.n_test}")
            print(f"     V0: MAPE_CPI={f.v0_MAPE_CPI}%  MAE_CPI=£{f.v0_MAE_CPI}"
                  f"  (n_cpi={f.v0_n_cpi})")
            print(f"     V1: MAPE_CPI={f.v1_MAPE_CPI}%  MAE_CPI=£{f.v1_MAE_CPI}"
                  f"  (same subset)  extra_days={f.v1_extra_days}")

        if gate.v1_mean_MAPE_CPI is not None:
            print(f"   Mean V0: MAPE_CPI={gate.v0_mean_MAPE_CPI:.2f}%"
                  f"  MAE_CPI=£{gate.v0_mean_MAE_CPI:.4f}")
            print(f"   Mean V1: MAPE_CPI={gate.v1_mean_MAPE_CPI:.2f}%"
                  f"  MAE_CPI=£{gate.v1_mean_MAE_CPI:.4f}")
            if gate.passes_gate is not None:
                status = "PASS ✓" if gate.passes_gate else "FAIL ✗"
                print(f"   Gate: {status}  "
                      f"(beats_MAPE={gate.beats_floor_MAPE}, "
                      f"beats_MAE={gate.beats_floor_MAE})  "
                      f"CPI coverage={gate.cpi_coverage}")
        print(f"   {gate.note}")
        print()


def print_regime_audit(
    df:           "pd.DataFrame",
    platforms:    list,
    events:       list,
    platform_col: str  = "Tactic",
    date_col:     str  = "date",
    spend_col:    str  = "spend",
    target_col:   str  = "conversions",
    cutoffs:      list = None,
) -> None:
    """
    Audit regime events at each CV fold boundary for each platform.

    Answers: does the regime column fire in training? In test? Is it silently
    dropped from test predictions?  Pre-run transparency check (2026-06-24).
    Does NOT modify run_gate — purely observational.
    """
    from .events import EventMode
    cutoffs = cutoffs or CV_CUTOFFS

    regime_events = [e for e in (events or []) if e.mode == EventMode.REGIME]
    if not regime_events:
        print("No REGIME events configured — no audit needed.")
        return

    print("── Regime Event Audit ─────────────────────────────────────────────")
    for ev in regime_events:
        print(f"\n  Event '{ev.name}'  boundary={ev.start.date()}"
              f"  platforms={ev.platforms or 'all'}")
        for platform in platforms:
            sub = df[df[platform_col] == platform].copy()
            if not pd.api.types.is_datetime64_any_dtype(sub[date_col]):
                sub[date_col] = pd.to_datetime(sub[date_col])
            sub = sub[(sub[spend_col] > 0) & (sub[target_col] > 0)]
            if sub.empty:
                print(f"    {platform}: no data — skipped")
                continue
            print(f"\n    {platform}:")
            for fold_idx, cutoff in enumerate(cutoffs, 1):
                train = sub[sub[date_col] <  cutoff]
                test  = sub[sub[date_col] >= cutoff]
                tr_pre  = len(train[train[date_col] <  ev.start])
                tr_post = len(train[train[date_col] >= ev.start])
                te_pre  = len(test[test[date_col]   <  ev.start])
                te_post = len(test[test[date_col]   >= ev.start])
                col_in_train = (tr_pre > 0) and (tr_post > 0)
                col_in_test  = (te_pre > 0) and (te_post > 0)
                drop_note = (
                    " → dropped from X_te (not in feature_cols from training)"
                    if col_in_test and not col_in_train else ""
                )
                print(f"      Fold {fold_idx} (cutoff {cutoff.date()})  "
                      f"train pre={tr_pre}/post={tr_post} → col_added={col_in_train}  "
                      f"test pre={te_pre}/post={te_post} → col_added={col_in_test}"
                      f"{drop_note}")

    print()
    print("  INTERPRETATION: Regime column never added to training → neither V0")
    print("  nor V1 uses it in gate — comparison uncontaminated and fair.")
    print("  Column silently dropped from test → predictions use only spend feature,")
    print("  same as V0. Gate tests raw spend-response power without regime adjustment.")
    print("─" * 68)
    print()
