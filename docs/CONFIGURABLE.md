# V1 Pipeline — Configurable Items Reference

*Last updated: 2026-06-24 (§13.10 audit)*

This document lists every value that should vary per client or campaign, where it lives,
its default, and the effect of changing it. Written during the Part 2 productionisation
audit; see Decision Log §13.10 for full findings.

---

## A. Per-client parameters (ClientConfig)

All in `src/config.py::ClientConfig`. Set once per client in a `{client}_config()` function.
For Subway: `subway_config()`.

| Parameter | What it is | Set in | Default | Effect of changing |
|-----------|-----------|--------|---------|-------------------|
| `client_name` | Human label (e.g. `"Subway"`) | `ClientConfig` | — | Display only; no model impact |
| `platform_col` | Column identifying platforms in data | `ClientConfig` | `"Tactic"` | Change if raw data uses a different column name |
| `date_col` | Date column name | `ClientConfig` | `"date"` | Change if raw data uses a different column name |
| `spend_col` | Spend column name | `ClientConfig` | `"spend"` | Change if raw data uses a different column name |
| `target_col` | KPI count column (what we model) | `ClientConfig` | `"conversions"` | Change for a different KPI. Different KPI = different model run. |
| `kpi_label` | Human label for the KPI | `ClientConfig` | `"installs"` | Display and column naming only |
| `cost_label` | Human label for cost-per-KPI | `ClientConfig` | `"CPI"` | Display and column naming only. Changes result dict keys (e.g. `guarantee_CPI_P20` → `guarantee_CPL_P20`) |
| `guarantee_pct` | Risk percentile for the guarantee | `ClientConfig` | `20` | **Lower = sharper (lower) quoted CPI, higher delivery risk. Higher = softer CPI, lower risk.** P20 = beat ~80% of campaigns. P30 = beat ~70%. Not a tuning lever — set per commercial risk appetite. See §13.10 and Section 12 notebook cell. |
| `events` | List of `KnownEvent` objects (pauses, regimes) | `ClientConfig` | `[]` | Controls which known events are encoded as features. Wrong events = model bias. Subway uses Nov 2025 pause + Meta 2026 regime. |
| `include_dow` | Include day-of-week dummies | `ClientConfig` | `False` | Set to True if there is strong weekday seasonality. Adds 6 features; use with caution on short data. |
| `lag_days` | Global default attribution window (days) | `ClientConfig` | `0` | The rolling spend window for feature engineering. 0 = current-day spend (1-day attribution). 7 = 7-day rolling sum. **Per-platform overrides via `platform_lag_days` take precedence.** |
| `platform_lag_days` | Per-platform attribution lag overrides | `ClientConfig` | `{}` | `{"TikTok": 7, "Snapchat": 7}` for Subway. Meta absent → falls back to `lag_days=0`. Match to each platform's attributed measurement window. See §13.8. |
| `n_bootstrap` | Bootstrap draw count | `ClientConfig` | `10_000` | **Higher = more stable guarantee (less seed-wobble) at linear cost. 10,000 is Subway's calibrated value (Task 3). Do not lower below 5,000 for a commercial guarantee.** |
| `sd_threshold` | Quality score below which widening starts | `ClientConfig` | `0.5` | Platforms with score < this get wider bootstrap intervals. Lower threshold = fewer platforms widened. |
| `sd_k` | Slope of quality→sd_multiplier dial | `ClientConfig` | `5.0 (provisional)` | **PER-CLIENT calibration (Task 3). Higher k = steeper widening for thin platforms. Subway recommended k=4.0 — AWAITING SIGN-OFF. New client needs its own calibration run.** |
| `sd_cap` | Maximum sd_multiplier | `ClientConfig` | `1.5 (provisional)` | **PER-CLIENT calibration. Caps how much thin-platform intervals can widen. Subway sd_cap=1.5 — AWAITING SIGN-OFF.** |
| `contribution_cap_threshold` | Quality score below which platform is "thin" | `ClientConfig` | `0.5` | Platforms scoring below this are subject to the asymmetric contribution cap. Should match sd_threshold. |
| `contribution_cap_max_improvement` | Max fraction a thin platform may improve the blend | `ClientConfig` | `0.15` | **X in the cap formula. A thin platform may not reduce blended CPI by more than X × blend_without. 0.15 = 15% improvement allowed. PROVISIONAL — AWAITING SIGN-OFF. See §13.7.** |

---

## B. Per-campaign parameters (notebook variables)

Set at the top of each notebook run. Not in ClientConfig because they change per campaign.

| Variable | What it is | Set in | Effect of changing |
|----------|-----------|--------|-------------------|
| `BUDGET` | Total campaign spend (£) | Notebook constant | Scales daily spend in the allocation layer. Higher budget → per-platform spend scales up. |
| `DAYS` | Campaign duration (days) | Notebook constant | Scales campaign totals. Longer campaign → more bootstrap draws per run → higher absolute P20 installs. |
| `RANDOM_SEED` | Bootstrap RNG seed | Notebook constant | Changing seed gives a different sample path; result should be stable at N=10,000. Vary to check stability. |

---

## C. Per-platform allocation (tier hierarchy)

Set via `resolve_allocation()` in the notebook. Three tiers, in priority order:

| Tier | What it is | How to set | Config param |
|------|-----------|-----------|-------------|
| 1 — Planner plan | Explicit daily spend per platform | `PlannerPlan(daily_spend={...})` | None — caller-supplied |
| 2 — Scenario | Named scenario budgets | `ScenarioAllocation([...])` | None — caller-supplied |
| 3 — Historical fallback | Active-day mean per platform, normalised to budget | Automatic if Tiers 1+2 absent | Uses `spend_col`, `platform_col` from config |

---

## D. Engine constants — NOT currently in ClientConfig

These are hardcoded in `src/` modules. They are documented here because a future client
may need to change them. Currently, changing these requires a code edit.

| Constant | Module | Value | Risk of leaving as-is for a new client |
|----------|--------|-------|---------------------------------------|
| `V0_FLOOR` | `evaluation.py` | `{"Meta": {MAPE 33.93%, MAE £0.856}, "TikTok": {MAPE 67.71%, MAE £1.459}}` | **HIGH.** These are Subway's V0 reference numbers. A new client needs their own V0 benchmark or the gate will compare against the wrong floor. |
| `CV_CUTOFFS` | `evaluation.py` | `[2025-10-01, 2026-01-01]` | **MEDIUM.** These are Subway campaign dates. `run_gate()` has a `cutoffs=` parameter so they can be passed explicitly, but the default is Subway-specific. |
| `_ACTIVE_DAYS_REF` | `quality.py` | `200` (days, "Meta-scale") | **LOW–MEDIUM.** The reference for "well-populated" active days. A much larger client (>200 active days per platform) would give unexpected quality scores. Should be configurable per client. |
| `_PERIODS_REF` | `quality.py` | `6` (campaign blocks) | **LOW.** Generic. Worth reviewing for clients with very different campaign structures (e.g. always-on). |
| `_GAP_DAYS` | `quality.py` | `7` | **LOW.** Gap that defines a new campaign block. Reasonable for most weekly-paced paid social. |
| `_RECENCY_MAX_DAYS` | `quality.py` | `90` | **LOW.** Beyond this, recency score = 0. Reasonable for most cases. |
| `guarantee_visuals.py` | `guarantee_visuals.py` | `UNCAPPED=5.45, CAPPED=6.41, PER_PLATFORM={Meta, TikTok, Snapchat}, "Subway blended CPI"` | **HIGH.** Completely Subway-specific. This module is not usable for a new client without rewriting. The Section 11 notebook cells (added 2026-06-24) supersede this module with dynamic charts. |

---

## E. Onboarding a new client — effort assessment (2026-06-24)

**Minimum code changes required:**

1. `src/config.py` — add `newclient_config()` and `newclient_events()` functions (or subclass `ClientConfig`). ~20 lines.
2. `src/evaluation.py` — add new client's V0 floor to `V0_FLOOR` dict, or pass `cutoffs=` explicitly to `run_gate()`. ~5 lines.
3. `src/guarantee_visuals.py` — replace hardcoded constants or ignore this module (Section 11 charts are dynamic). ~20 lines if replacing.
4. Notebook v0.3 — many hardcoded values; see §13.10 Part 3 audit. Needs a de-hardcoding pass.

**Assessment:** A Python developer could onboard in ~2 hours for the engine. The notebook requires a separate de-hardcoding task (scoped in §13.10).

**What does NOT need changing:**
- `src/nb_glm.py` — fully generic.
- `src/intervals.py` — fully generic (guarantee_pct now configurable per §13.10).
- `src/allocation.py` — fully generic.
- `src/contribution_cap.py` — fully generic.
- `src/features.py` — fully generic.
- `src/quality.py` — calibration constants (Section D above) may need reviewing, but the engine works.

**No external config file exists.** All configuration lives in Python functions (`subway_config()`).
A non-developer cannot onboard a client without code edits. A future improvement would be
reading config from a JSON/YAML file, so only the data file and a config file need changing.
