"""
intervals.py — Parametric bootstrap interval engine for the V1 pipeline.

Decisions implemented:
  5.3  Sparse platforms: propagate uncertainty into the guarantee (wider interval
       → more conservative P20 → higher guaranteed CPI).  Point estimate stays honest.
       quality_factor (from quality.py) scales cov_params: lower quality → wider draws.
  5.4  Blending and dampening are distinct operations.  Dampening lives here.
  3.7  Guarantee logic is P20 (~80% delivery confidence), configurable.
  4.1  CPI upper is "undefined" when the PI includes ≤ 0 installs.  Handle in
       the DISPLAY layer — never inside the core predict function.
  4.2  CPI error metrics only over days where predicted installs > 0.

Bootstrap methodology
---------------------
For each spend value:
  1. Draw N coefficient vectors from N(model.params, cov_scaled).
     cov_scaled = model.cov_params * quality_factor^2.
     quality_factor IS the sd_multiplier (from quality.py, Task 1 fix).
     Squaring is required because cov is in variance units — this correctly
     widens the SD of the sampling distribution by exactly quality_factor.
     quality_factor = 1.0 (default) → standard bootstrap, no widening.
     quality_factor > 1.0 (low-quality platform) → wider draws → wider PI.
  2. For each draw: compute mu = exp(x @ beta_draw).
  3. Draw one NB(mu, alpha) observation from that mu.
  4. The result is a sample of N plausible "actual" install counts.

This gives a genuine prediction interval (not a CI on the mean): it captures
both parameter uncertainty (step 1-2) and observation noise (step 3).
The P20 of the sample is the install count we expect to beat ~80% of the time.

Lag models (lag_days > 0)
--------------------------
When the model was trained with a rolling spend feature, pass spend as the
rolling spend signal (daily_spend * lag_days under steady-state) so that the
ln(spend) value matches the training distribution.  campaign_bootstrap_predict
handles this automatically via the lag_days parameter.
"""

from __future__ import annotations

from typing import Dict, Optional

import numpy as np
import pandas as pd
from scipy.stats import nbinom

from .nb_glm import PlatformModel, _build_x_vector


def bootstrap_predict(
    model:            PlatformModel,
    spend:            float | np.ndarray,
    n_samples:        int   = 5_000,
    rng:              np.random.Generator | None = None,
    event_indicators: Dict[str, int] | None = None,
    dow:              int | None = None,
    quality_factor:   float = 1.0,
    guarantee_pct:    int   = 20,
) -> pd.DataFrame:
    """
    Parametric bootstrap prediction for one or more spend values.

    For each spend value returns summary statistics over the N bootstrap draws:
    point estimate, P5/P10/P20/P50/P80/P90/P95, and whether the PI includes
    zero (relevant for the CPI upper display rule — decision 4.1).

    Parameters
    ----------
    model            : fitted PlatformModel.
    spend            : scalar or 1-D array of spend values (£).
                       For lag models pass daily_spend * lag_days (steady-state).
    n_samples        : bootstrap draws (decision: N=5,000).
    rng              : optional NumPy random Generator for reproducibility.
    event_indicators : {event_col_name: 0 or 1} for any INDICATOR columns.
    dow              : day-of-week (0=Mon … 6=Sun) or None.
    quality_factor   : cov scaling factor from quality.py (default 1.0 = no
                       widening).  Pass QualityScore.widening_factor to apply
                       data-quality-driven interval widening (decision 5.3).
    guarantee_pct    : risk percentile for the guarantee (default 20 → P20 →
                       ~80% delivery confidence).  Pass cfg.guarantee_pct.
                       Diagnostic percentiles p05/p10/p20/p50/p80/p90/p95 are
                       always output.  The guarantee key and 'p_guarantee' reflect
                       this value.

    Returns
    -------
    DataFrame — one row per spend value, columns include:
      spend, pred_<kpi_label> (point), p05, p10, p20, p50, p80, p90, p95,
      pi_includes_zero, pred_<cost_label>_point, p_guarantee,
      guarantee_<cost_label>_P{guarantee_pct}.
    """
    if rng is None:
        rng = np.random.default_rng()

    spend_arr = np.atleast_1d(np.asarray(spend, dtype=float))
    event_indicators = event_indicators or {}

    # quality_factor IS the sd_multiplier (Task 1 fix — quality.py).
    # Cov is in variance units, so multiply by sd_multiplier² to widen SD by sd_multiplier.
    cov_scaled = model.cov_params * (quality_factor ** 2)

    # Draw N coefficient vectors once for all spend values
    # (same draws → consistent interval width comparison across spend)
    beta_samples = rng.multivariate_normal(
        mean=model.params,
        cov=cov_scaled,
        size=n_samples,
    )  # shape: (n_samples, n_params)

    rows = []
    for s in spend_arr:
        ln_s  = np.log(s)
        x_vec = _build_x_vector(model, ln_s, event_indicators, dow)

        # Point estimate (NB mean at fitted params)
        pred_point = float(np.exp(x_vec @ model.params))

        # Bootstrap: mu for each coefficient draw
        mu_samples = np.exp(beta_samples @ x_vec)  # shape: (n_samples,)

        # Draw one NB observation per mu sample
        # NB parameterisation: mean=mu, dispersion=alpha
        # Variance = mu + alpha * mu^2  (statsmodels NB2 convention)
        # scipy.stats.nbinom uses (n, p) where n=1/alpha, p=n/(n+mu)
        #   (p is the probability of success in each trial)
        inv_alpha = 1.0 / max(model.alpha, 1e-9)
        # p_samples = inv_alpha / (inv_alpha + mu_samples)
        p_samples = np.clip(inv_alpha / (inv_alpha + mu_samples), 1e-9, 1 - 1e-9)
        obs_samples = nbinom.rvs(n=inv_alpha, p=p_samples, random_state=rng)
        # obs_samples shape: (n_samples,)

        percentiles = np.percentile(obs_samples, [5, 10, 20, 50, 80, 90, 95])
        pi_includes_zero = bool(percentiles[0] <= 0)  # p05 check

        p20    = float(percentiles[2])
        p_guar = float(np.percentile(obs_samples, guarantee_pct))  # configured risk level

        rows.append({
            "spend":               s,
            model.pred_col:        pred_point,
            "p05":                 float(percentiles[0]),
            "p10":                 float(percentiles[1]),
            "p20":                 float(percentiles[2]),
            "p50":                 float(percentiles[3]),
            "p80":                 float(percentiles[4]),
            "p90":                 float(percentiles[5]),
            "p95":                 float(percentiles[6]),
            "pi_includes_zero":    pi_includes_zero,
            "p_guarantee":         p_guar,
            f"pred_{model.cost_label}_point":             pred_point / s if s > 0 else np.nan,
            f"guarantee_{model.cost_label}_P{guarantee_pct}": s / p_guar if p_guar > 0 else np.nan,
        })

    return pd.DataFrame(rows)


def campaign_bootstrap_predict(
    model:            PlatformModel,
    daily_spend:      float,
    n_days:           int,
    n_samples:        int   = 5_000,
    rng:              np.random.Generator | None = None,
    event_indicators: Dict[str, int] | None = None,
    dow:              int | None = None,
    quality_factor:   float = 1.0,
    lag_days:         int   = 0,
    guarantee_pct:    int   = 20,
) -> dict:
    """
    Campaign-level bootstrap prediction: sum of n_days independent NB draws.

    The guarantee must be at campaign level, not daily level.  Daily P20 is
    near-zero when alpha is large (the model is honest about day-to-day
    uncertainty), but the sum over many days is much better-behaved via CLT.

    For each of n_samples bootstrap draws:
      1. Draw beta from N(model.params, cov_scaled).
      2. Compute daily mu = exp(x @ beta).
      3. Draw n_days independent NB(mu, alpha) observations.
      4. Sum to get campaign total.
    P{guarantee_pct} of the totals is the guaranteed install count.

    Parameters
    ----------
    model          : fitted PlatformModel.
    daily_spend    : daily spend in £ for this platform.
    n_days         : campaign duration in days.
    n_samples      : bootstrap draws.
    rng            : optional NumPy Generator for reproducibility.
    quality_factor : cov scaling factor from quality.py (default 1.0).
    lag_days       : attribution window used at training time.  When > 0,
                     the spend signal passed to the model is
                     daily_spend * lag_days (steady-state assumption).
    guarantee_pct  : risk percentile for the guarantee (default 20 → P20 →
                     ~80% delivery confidence).  Pass cfg.guarantee_pct.
                     Diagnostic p05/p10/p20/p50/p80/p90/p95 always returned.
                     'p_guarantee' and the labeled guarantee key reflect this.

    Returns
    -------
    dict with keys:
      daily_spend, total_spend, n_days,
      pred_<kpi_label>_campaign (point estimate × n_days),
      p05 … p95 (campaign totals), p_guarantee,
      guarantee_{cost_label}_P{guarantee_pct}, point_{cost_label}.
    """
    if rng is None:
        rng = np.random.default_rng()

    event_indicators = event_indicators or {}

    # Under steady-state, the rolling spend signal = daily_spend * lag_days.
    spend_signal = daily_spend * lag_days if lag_days > 0 else daily_spend
    ln_s   = np.log(spend_signal)
    x_vec  = _build_x_vector(model, ln_s, event_indicators, dow)
    mu_pt  = float(np.exp(x_vec @ model.params))
    total_spend = daily_spend * n_days

    # quality_factor IS the sd_multiplier; cov is in variance units (see above).
    cov_scaled = model.cov_params * (quality_factor ** 2)

    # Draw N coefficient vectors
    beta_samples = rng.multivariate_normal(
        mean=model.params,
        cov=cov_scaled,
        size=n_samples,
    )

    inv_alpha = 1.0 / max(model.alpha, 1e-9)
    campaign_totals = []

    for beta in beta_samples:
        mu_b  = float(np.exp(x_vec @ beta))
        mu_b  = max(mu_b, 1e-6)
        p_b   = np.clip(inv_alpha / (inv_alpha + mu_b), 1e-9, 1 - 1e-9)
        daily_obs = nbinom.rvs(n=inv_alpha, p=p_b, size=n_days, random_state=rng)
        campaign_totals.append(int(daily_obs.sum()))

    totals      = np.array(campaign_totals)
    pcts        = np.percentile(totals, [5, 10, 20, 50, 80, 90, 95])
    p20         = float(pcts[2])
    p_guarantee = float(np.percentile(totals, guarantee_pct))  # configured risk level

    return {
        "daily_spend":            daily_spend,
        "total_spend":            total_spend,
        "n_days":                 n_days,
        model.pred_campaign_key:  mu_pt * n_days,
        "p05": float(pcts[0]), "p10": float(pcts[1]),
        "p20": p20,
        "p50": float(pcts[3]), "p80": float(pcts[4]),
        "p90": float(pcts[5]), "p95": float(pcts[6]),
        "p_guarantee":            p_guarantee,
        f"point_{model.cost_label}":                       total_spend / (mu_pt * n_days) if mu_pt > 0 else np.nan,
        f"guarantee_{model.cost_label}_P{guarantee_pct}": total_spend / p_guarantee if p_guarantee > 0 else np.nan,
    }


def blend_guarantee(
    platform_results: Dict[str, pd.DataFrame],
    spend_split:      Dict[str, float],
    cost_label:       str = "CPI",
    guarantee_pct:    int = 20,
    kpi_label:        str = "installs",
) -> pd.DataFrame:
    """
    Blend per-platform P20 guarantees into a single campaign-level guarantee.

    Blending (aggregating across platforms) and dampening (uncertainty → wider
    interval per platform) are separate operations — decision 5.4.  This function
    does blending only.  Dampening already happened inside bootstrap_predict().

    The blended guarantee is:
      total_guaranteed_installs = sum(p20_installs_per_platform)
      guaranteed_CPI = total_spend / total_guaranteed_installs

    Parameters
    ----------
    platform_results : {platform: bootstrap_predict() output DataFrame}.
    spend_split      : {platform: total spend £ for this campaign}.
    cost_label       : cost label (e.g. 'CPI').

    Returns
    -------
    DataFrame with one row per spend point, blended across platforms.
    """
    # Validate all DataFrames have the same number of rows (same spend grid)
    lengths = {p: len(df) for p, df in platform_results.items()}
    if len(set(lengths.values())) > 1:
        raise ValueError(f"Platform DataFrames have different lengths: {lengths}")

    n_rows = next(iter(lengths.values()))
    pred_col = f"pred_{kpi_label}"
    rows = []

    for i in range(n_rows):
        total_spend = 0.0
        total_pguar = 0.0
        total_pred  = 0.0
        missing     = []

        for platform, df in platform_results.items():
            s = spend_split.get(platform, 0.0)
            if s <= 0:
                continue
            row  = df.iloc[i]
            wt   = (s / df["spend"].iloc[i]) if df["spend"].iloc[i] > 0 else 0
            total_spend += s
            total_pred  += row[pred_col] * wt
            pguar        = row.get("p_guarantee", row["p20"])  # configured percentile
            if pguar > 0:
                total_pguar += pguar * wt
            else:
                missing.append(platform)

        guarantee_cpi = total_spend / total_pguar if total_pguar > 0 else np.nan
        point_cpi     = total_spend / total_pred  if total_pred  > 0 else np.nan

        rows.append({
            "total_spend":                            total_spend,
            f"pred_{kpi_label}_blended":              total_pred,
            "p_guarantee_installs_blended":           total_pguar,
            f"point_{cost_label}":                    point_cpi,
            f"guarantee_{cost_label}_P{guarantee_pct}": guarantee_cpi,
            "platforms_missing_p_guarantee":          missing,
        })

    return pd.DataFrame(rows)
