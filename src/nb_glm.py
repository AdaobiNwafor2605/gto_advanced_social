"""
nb_glm.py — Per-platform Negative Binomial GLM fitter for the V1 pipeline.

Decisions implemented:
  5.1  NB GLM, model separation (one model per platform, not pooled dummies).
  5.2  Alpha estimated via Poisson first-pass on Pearson residuals, then NB refit.
  5.6  KPI parameterised throughout.
  8.2  Missing trained platform → caller simply doesn't call; independence preserved.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Optional, Union

import numpy as np
import pandas as pd
import statsmodels.api as sm

from .events import EventMode, KnownEvent
from .features import build_features


# ── Data classes ──────────────────────────────────────────────────────────────

@dataclass
class PlatformModel:
    """
    Everything needed for prediction and bootstrapping for one platform.

    Attributes
    ----------
    platform    : platform name (e.g. 'Meta').
    params      : fitted NB coefficient vector (intercept first).
    cov_params  : covariance matrix of params (used by the interval engine).
    alpha       : NB dispersion parameter (estimated from data).
    feature_cols: ordered list of feature column names (without intercept).
    n_obs       : number of training observations.
    ll          : log-likelihood of the fitted model.
    kpi_col     : target column name in the raw data.
    kpi_label   : human label for the KPI (e.g. 'installs').
    cost_label  : human label for the cost metric (e.g. 'CPI').
    spend_col   : spend column name in the raw data.
    events      : KnownEvent list used at fit time (needed for predict).
    include_dow : whether day-of-week dummies were included at fit time.
    """
    platform:    str
    params:      np.ndarray
    cov_params:  np.ndarray
    alpha:       float
    feature_cols: List[str]
    n_obs:       int
    ll:          float
    kpi_col:     str         = "conversions"
    kpi_label:   str         = "installs"
    cost_label:  str         = "CPI"
    spend_col:   str         = "spend"
    events:           List[KnownEvent] = field(default_factory=list)
    include_dow:      bool             = False
    lag_days:         int              = 0
    forecast_defaults: Dict[str, int]  = field(default_factory=dict)
    # forecast_defaults: {event_col: value to use when predicting without explicit
    # event_indicators}.  0 for pause/indicator cols (predict into baseline);
    # 1 for REGIME cols (predict into go-forward regime, per Task 2 decision).

    @property
    def pred_col(self) -> str:
        """Output column for point KPI predictions (decision 5.6)."""
        return f"pred_{self.kpi_label}"

    @property
    def pred_campaign_key(self) -> str:
        """Dict key for campaign-level point KPI total."""
        return f"pred_{self.kpi_label}_campaign"


# ── Fitting ───────────────────────────────────────────────────────────────────

def fit_platform(
    df:           pd.DataFrame,
    platform:     str,
    platform_col: str              = "Tactic",
    events:       List[KnownEvent] | None = None,
    include_dow:  bool             = False,
    lag_days:     int              = 0,
    date_col:     str              = "date",
    spend_col:    str              = "spend",
    target_col:   str              = "conversions",
    kpi_label:    str              = "installs",
    cost_label:   str              = "CPI",
) -> PlatformModel:
    """
    Fit a Negative Binomial GLM for a single platform.

    Dispersion alpha is estimated from data (decision 5.2):
      1. Fit Poisson GLM.
      2. Compute Pearson residuals.
      3. Estimate alpha = (sum(r²) − df) / df, floored at 1e-6.
      4. Refit NB GLM with that alpha.

    Parameters
    ----------
    df           : full multi-platform DataFrame (filtered to platform internally).
    platform     : platform name to fit.
    platform_col : column identifying platform.
    events       : list of KnownEvent objects for this run.
    include_dow  : whether to add day-of-week dummies.
    lag_days     : attribution window (0 = V0 stub, 7 = standard mobile).
    date_col / spend_col / target_col : column name config.
    kpi_label / cost_label : human labels stored in the returned model.

    Returns
    -------
    PlatformModel
    """
    events = events or []
    sub    = df[df[platform_col] == platform].copy()

    df_feat, feature_cols = build_features(
        sub, events=events, include_dow=include_dow, lag_days=lag_days,
        date_col=date_col, spend_col=spend_col, target_col=target_col,
        platform=platform,
    )

    # Build forecast defaults for event columns.
    # REGIME cols default to 1 (predict into go-forward regime).
    # All other event cols default to 0 (predict into baseline).
    forecast_defaults: Dict[str, int] = {}
    for event in events:
        col = f"event_{event.name}"
        if col in feature_cols:
            forecast_defaults[col] = event.forecast_default

    y = df_feat[target_col].values.astype(float)
    X = sm.add_constant(df_feat[feature_cols].values, has_constant="add")
    n, p = X.shape

    # ── Step 1: Poisson first-pass ─────────────────────────────────────────
    poisson_fit  = sm.GLM(y, X, family=sm.families.Poisson()).fit(disp=False)
    pearson_r    = poisson_fit.resid_pearson
    df_resid     = n - p
    alpha_est    = max((np.sum(pearson_r ** 2) - df_resid) / df_resid, 1e-6)

    # ── Step 2: NB refit ──────────────────────────────────────────────────
    nb_fit = sm.GLM(
        y, X,
        family=sm.families.NegativeBinomial(alpha=alpha_est),
    ).fit(disp=False)

    return PlatformModel(
        platform=platform,
        params=np.asarray(nb_fit.params),
        cov_params=np.asarray(nb_fit.cov_params()),
        alpha=alpha_est,
        feature_cols=feature_cols,
        n_obs=n,
        ll=float(nb_fit.llf),
        kpi_col=target_col,
        kpi_label=kpi_label,
        cost_label=cost_label,
        spend_col=spend_col,
        events=events,
        include_dow=include_dow,
        lag_days=lag_days,
        forecast_defaults=forecast_defaults,
    )


def fit_all_platforms(
    df:                 pd.DataFrame,
    platform_col:       str              = "Tactic",
    events:             List[KnownEvent] | None = None,
    include_dow:        bool             = False,
    lag_days:           int              = 0,
    platform_lag_days:  Dict[str, int]  | None = None,
    date_col:           str              = "date",
    spend_col:          str              = "spend",
    target_col:         str              = "conversions",
    kpi_label:          str              = "installs",
    cost_label:         str              = "CPI",
) -> Dict[str, PlatformModel]:
    """
    Fit one NB GLM per platform.  Returns {platform_name: PlatformModel}.

    platform_lag_days overrides lag_days per platform (decision 2.7).
    Platforms absent from platform_lag_days use lag_days as the global default.
    """
    events = events or []
    platform_lag_days = platform_lag_days or {}
    return {
        platform: fit_platform(
            df, platform=platform, platform_col=platform_col,
            events=events, include_dow=include_dow,
            lag_days=platform_lag_days.get(platform, lag_days),
            date_col=date_col, spend_col=spend_col, target_col=target_col,
            kpi_label=kpi_label, cost_label=cost_label,
        )
        for platform in df[platform_col].unique()
    }


# ── Prediction ────────────────────────────────────────────────────────────────

def _build_x_vector(
    model:            PlatformModel,
    ln_spend:         float,
    event_indicators: Dict[str, int] | None = None,
    dow:              int | None = None,
) -> np.ndarray:
    """
    Build a single-row design vector [1, ln_spend_signal, …] matching fit-time order.

    The spend feature column may be 'ln_spend' (lag_days=0) or
    'ln_spend_roll_Nd' (lag_days=N).  Both are detected by the 'ln_spend' prefix.
    The caller is responsible for passing the correct ln_spend value — for lag
    models that means log(spend_signal) where spend_signal = daily_spend * lag_days
    (steady-state assumption; see features.py docstring).
    """
    event_indicators = event_indicators or {}
    dow_map = {"dow_Tue": 1, "dow_Wed": 2, "dow_Thu": 3,
               "dow_Fri": 4, "dow_Sat": 5, "dow_Sun": 6}

    x = []
    for col in model.feature_cols:
        if col.startswith("ln_spend"):   # covers ln_spend and ln_spend_roll_Nd
            x.append(ln_spend)
        elif col.startswith("event_"):
            # Use model's forecast_default when caller doesn't supply a value.
            # REGIME cols default to 1; pause/indicator cols default to 0.
            default = model.forecast_defaults.get(col, 0)
            x.append(float(event_indicators.get(col, default)))
        elif col.startswith("dow_"):
            x.append(1.0 if dow == dow_map.get(col) else 0.0)
        else:
            x.append(0.0)

    return np.array([1.0] + x)  # prepend intercept


def predict_kpi(
    model:            PlatformModel,
    spend:            float | np.ndarray,
    event_indicators: Dict[str, int] | None = None,
    dow:              int | None = None,
) -> pd.DataFrame:
    """
    Point-estimate predictions for one or more spend values.

    NB mean = exp(X @ beta) → always strictly positive (fixes V0's negative
    prediction artefact at source — decision 5.1).

    For lag models (feature col = ln_spend_roll_Nd), pass spend as the rolling
    spend signal, i.e. daily_spend * lag_days under the steady-state assumption.
    The returned 'spend' column always holds the raw value passed in.

    Parameters
    ----------
    model            : fitted PlatformModel.
    spend            : scalar or 1-D array of spend values (£).
    event_indicators : {event_col_name: 0 or 1} for any INDICATOR columns.
    dow              : day-of-week (0=Mon … 6=Sun) or None.

    Returns
    -------
    DataFrame with columns: spend, ln_spend, pred_<kpi_label>, pred_<cost_label>.
    """
    spend_arr = np.atleast_1d(np.asarray(spend, dtype=float))
    rows = []

    for s in spend_arr:
        ln_s  = np.log(s)
        x_vec = _build_x_vector(model, ln_s, event_indicators, dow)
        pred  = float(np.exp(x_vec @ model.params))
        cpi   = s / pred  # always defined — NB mean > 0

        rows.append({
            "spend":                    s,
            "ln_spend":                 ln_s,
            model.pred_col:             pred,
            f"pred_{model.cost_label}": cpi,
        })

    return pd.DataFrame(rows)
