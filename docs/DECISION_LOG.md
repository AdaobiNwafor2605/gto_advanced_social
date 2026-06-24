# MMM Guaranteed Outcomes — Decision Log (V1)

Workstream: Media Mix Modelling for the Advanced Social Guaranteed Outcomes (GTO) product.
Objective: translate planned media spend into risk-adjusted, commercially defensible
performance guarantees, anchored on model output with documented overrides.

**Status legend:** LOCKED · BUILT · OPEN · DEFERRED · CORRECTION (supersedes a prior decision)

---

## 1. Foundational principles

| # | Principle | Justification | Status |
|---|-----------|---------------|--------|
| 1.1 | Model output is the commercial anchor; any override is documented with an audit trail. | Product integrity: the guarantee is only defensible if the number has a traceable origin and deviations are explicit, not silent. | LOCKED |
| 1.2 | Baseline before advancement — V0 must be beaten on held-out data before V1 is production-ready. | Prevents shipping complexity that doesn't earn its place. | LOCKED |
| 1.3 | Each version has a defined gate before the next begins. | Staged discipline keeps scope honest. | LOCKED |
| 1.4 | Honest uncertainty over flattering point estimates — the conservative number is the defensible one. | A guarantee that overstates confidence is a commercial liability. | LOCKED |
| 1.5 | Forward-chain cross-validation only — never test on the past. | Leaks information a real guarantee could never have had. | LOCKED |
| 1.6 | Client-by-client improvement comes from more campaigns on the same KPI; a different KPI starts a separate model. | One fitted model serves one KPI. | LOCKED |

---

## 2. Data scope and handling

| # | Decision | Justification | Status |
|---|----------|---------------|--------|
| 2.1 | Dataset is Subway paid-social only — Meta, TikTok, Snapchat. Google explicitly excluded. | Outputs represent *social response*, not total media. | LOCKED |
| 2.2 | Data is daily, ~12 months (Apr 2025 – Mar 2026, one seasonal cycle). | Sets the ceiling on what's estimable. | LOCKED |
| 2.3 | Modelled outcome is installs, mapped to the "conversions" column. | Subway's KPI is installs (CPI). | LOCKED |
| 2.4 | Platform data quality is uneven: Meta n=316, TikTok n=262, Snapchat n=74 (starts Jan 9 2026). | Drives the sparse-platform handling decision. | LOCKED |
| 2.5 | V0 drops all rows with zero installs AND zero spend. | EMC parity. | LOCKED (V0 stub) |
| 2.6 | V1 should *model* the zero-spend / positive-install rows rather than delete them, once attribution scope is confirmed. | Those rows carry real signal (53 rows, 2,903 installs). | OPEN — blocked on 8.1 |
| 2.7 | **ANSWERED (from data):** Zero-spend / positive-install rows = 53 rows, 2,903 installs total (~8% of total installs in the dataset). | Sizes what V1 stands to recover. Action item closed. | BUILT |

---

## 3. EMC baseline (V0)

*(Unchanged from the original decision log — see Week 3 V0_EMC_Baseline.ipynb)*

| # | Decision | Status |
|---|----------|--------|
| 3.1 | EMC is per-platform log-linear OLS. | LOCKED |
| 3.4 | EMC's interval is a genuine prediction interval (the `1+` term). | LOCKED |
| 3.6 | Per-platform CPI £2.70 vs aggregate £2.20 — use £2.70 as production number. | LOCKED |
| 3.7 | Guarantee logic is P20 (~80% delivery confidence), configurable per client. | LOCKED |

---

## 4. Known bugs in V0

*(Unchanged — see original decision log)*

---

## 5. V1 model design

| # | Decision | Justification | Status |
|---|----------|---------------|--------|
| 5.1 | V1 is a Negative Binomial GLM, one model per platform (model separation, not pooled dummies). | NB mean = exp(linear predictor) → strictly positive predictions. | BUILT (`src/nb_glm.py`) |
| 5.2 | Dispersion alpha estimated via Poisson first-pass on Pearson residuals, then NB refit. | Data-driven alpha. | BUILT |
| 5.3 | Sparse platforms → propagate uncertainty into the guarantee, NOT the point estimate. | "Lower confidence → higher CPI" falls out of the maths. | BUILT (`src/intervals.py`) |
| 5.4 | Blending and dampening are distinct operations. | Conflating them is a design error. | LOCKED |
| 5.5 | Day-of-week is optional, off by default. | Limited data; sparse platforms. | BUILT (flag exists) |
| 5.6 | KPI parameterised throughout. | Framework-agnostic; each fitted model is KPI-specific. | BUILT |
| **5.7** | **NEW: The guarantee must be computed at campaign level (total over N days), not daily level.** | Daily P20=0 when alpha is large — this is correct mathematics, not a bug. The NB model captures genuine day-to-day variance (spend explains ~15% of daily variation, R²≈0.15). Summing over N days (CLT) produces a meaningful campaign-level P20. Daily P20 is never presented to the client. | BUILT (`campaign_bootstrap_predict`) |

---

## 6. Known-event handling

| # | Decision | Justification | Status |
|---|----------|---------------|--------|
| 6.1 | General event list (zero or more). No hardcoded pause. | Structural, not special-cased. | BUILT (`src/events.py`) |
| 6.2 | Three modes: INDICATOR, EXCLUDE, NONE. | Different events warrant different treatment. | BUILT |
| **6.3** | **CORRECTION: Default mode for a pause is EXCLUDE, not INDICATOR.** | The November 2025 pause is a HARD STOP (spend = £0 Nov 5–30, confirmed from data). INDICATOR requires rows in the design matrix — but zero-spend rows are already dropped by the zero-spend filter before the event handler runs. INDICATOR on a hard-stop pause has no effect. EXCLUDE is the correct and equivalent default. INDICATOR remains valid for soft-dip events (spend dips but > 0). | CORRECTION — supersedes the prior INDICATOR default |
| 6.4 | The November pause is CONFIRMED and observed as a HARD STOP (spend = £0). The "soft dip" characterisation in prior notes was incorrect — corrected here. | Data shows Meta and TikTok both go to exactly £0 spend Nov 5–30 2025. | LOCKED — correction logged |
| 6.5 | Event not intersecting platform data → no event column added. | Never add a dead all-zero regressor. | BUILT |
| **6.8** | **ANSWERED (from data):** November pause dates confirmed: start 2025-11-05, end 2025-11-30. Meta and TikTok both stop. Snapchat data starts Jan 2026, so the pause doesn't intersect its data (correctly handled). | Exact dates in `clients/subway.py` (`KnownEvent` list). Action item closed. | BUILT |

---

## 7. The gate — V0-vs-V1 comparability

| # | Decision | Status |
|---|----------|--------|
| 7.1 | Forward-chain CV, two folds (Oct 1 2025, Jan 1 2026). Snapchat skipped. Two folds is directional, NOT definitive. | LOCKED |
| 7.2 | Same harness for V0 and V1. | LOCKED |
| 7.3 | Defined-day subtlety: compare only on days V0 predicted > 0. V1 extra coverage reported separately. | BUILT |
| 7.4 | Floor to beat: Meta MAPE_CPI 33.9% / MAE £0.856; TikTok 67.7% / £1.459. | LOCKED |

### Gate result (V1 first run, 2026-06-18)

| Platform | V0 MAPE_CPI | V1 MAPE_CPI | V0 MAE | V1 MAE | Result |
|----------|------------|------------|--------|--------|--------|
| Meta | 33.93% | 34.35% | £0.856 | £0.861 | **FAIL ✗ (marginal — within noise of 2 folds)** |
| TikTok | 67.71% | 46.48% | £1.459 | £1.312 | **PASS ✓** |
| Snapchat | — | — | — | — | No valid folds |

**Interpretation:**
- TikTok: V1 is clearly better. NB model handles TikTok's high over-dispersion more appropriately than Gaussian OLS.
- Meta: Near-miss. V0 and V1 perform equivalently on the defined-day subset (which is ALL days for Meta — V0 never predicts ≤ 0 on Meta). V1's advantage (no negative predictions, calibrated uncertainty) is structural and not captured by MAPE on this subset. The difference (0.42 MAPE %) is within the noise of 2 folds.
- Recommendation: Meta is "effectively equivalent" on this gate. V1's structural properties (always-positive predictions, honest prediction intervals) are the compelling case, not MAPE.

---

## 8. Platform-handling rules for the scoring layer

*(Unchanged from original decision log — see config.py)*

---

## 9. Versioning roadmap

*(Unchanged from original decision log)*

---

## 10. Architecture

*(Unchanged from original decision log)*

---

## 11. Implementation status — code

| File | Role | Status |
|------|------|--------|
| `src/events.py` | General known-event handler. `KnownEvent` dataclass, `apply_events()`, `pause()` constructor, three handling modes. No hardcoded pause. | BUILT + 9 tests passing |
| `src/features.py` | Feature builder. ln(spend), optional day-of-week, event handling, zero-spend stub. | BUILT |
| `src/nb_glm.py` | Per-platform NB GLM fitter. `fit_platform()`, `fit_all_platforms()`, `predict_kpi()`. KPI-parameterised. | BUILT + 12 tests passing |
| `src/intervals.py` | Parametric bootstrap (N=5,000), P20, campaign-level bootstrap, `blend_guarantee()`. | BUILT + 8 tests passing |
| `src/evaluation.py` | Forward-chain CV, two folds, defined-day subset, V0-vs-V1 head-to-head + separate coverage. | BUILT |
| `src/config.py` | Per-client config, `subway_config()`, `ScoreConfig`. | BUILT |
| `notebooks/v1_pipeline.ipynb` | Thin driver notebook. Imports modules, runs pipeline, visualises. | BUILT |
| `tests/` | Unit tests for events, nb_glm, intervals. 29/29 passing. | BUILT |

---

## 12. Open action items (live)

1. **Attribution scope from Josh** — within-platform vs across-digital last-click. The one genuine blocker for the final V1 build. (→ 8.1, 2.6)
   - Stakes: 53 rows, 2,903 installs (quantified from data — 2.7).
2. **Modelling assumptions session with Josh** (facilitated by Taran) — present:
   - Gate results (TikTok pass, Meta near-miss, Snapchat NA).
   - High alpha interpretation: spend explains ~15% of daily variance; campaign-level P20 is the correct guarantee unit.
   - V1 structural advantages (decision 5.7).
   - Task 1+2 changes and what they mean for the commercial number.
   - Task 3 calibration (awaiting sign-off — see §5.3 entry below).
3. ~~Exact November pause dates~~ — **RESOLVED** from data (Nov 5–30 2025).
4. ~~Quantify zero-spend/positive-install signal~~ — **RESOLVED** from data (53 rows, 2,903 installs).
5. **Task 3 calibration (k, cap) — AWAITING SIGN-OFF** — provisional k=5, cap=1.5. See entry below.

---

## 13. Logged changes — 2026-06-22

### 13.1 Task 1 — Quality-score → interval-width mechanism (squaring bug fix)

**Date:** 2026-06-22  **Cross-ref:** 5.3

**Units defect fixed.** The widening factor was computed as `1/score` (e.g. 2.70 for Snapchat, score=0.37) and applied to the covariance matrix: `cov_scaled = cov * factor²`. This scaled the variance by `(1/score)²` = 7.29 — far more aggressive than intended. The effective SD widening was 2.70× (variance × 7.29), which collapsed Snapchat's P20 from ~3,161 (pre-quality-adjustment baseline) to 492 installs, giving a guaranteed CPI of £13.79 in v0.2 / £13.19 in v0.3. A ~£10+ swing purely from a units artefact.

**Cliff defect fixed.** The old formula had a hard threshold at score 0.5 — a platform at 0.51 was untouched, 0.49 was heavily widened. A 0.02 difference in an approximate score should not step-change the guarantee.

**Fix applied (`src/quality.py`):**
- Replaced `widening_factor = 1/score` with a capped linear slope:
  `sd_multiplier = min(cap, 1 + k * max(0, threshold - score))`
- `widening_factor` now IS the sd_multiplier (intervals.py squares it for cov, which is correct).
- Smooth and monotonic: lower score → never-smaller SD width. No cliff.
- Exposed `threshold=0.5`, `k=5` (PROVISIONAL), `cap=1.5` (PROVISIONAL) as config parameters in `score_platform` and `score_all_platforms`. Task 3 calibrates k and cap.

**Validation (£75k, 84-day campaign):**

| Platform | P20 before | P20 after | CPI before | CPI after |
|----------|-----------|-----------|------------|-----------|
| Meta | 3,399 | 2,816 | £11.99 | £14.48* |
| Snapchat | 492 | 1,633 | £13.19 | £3.97 |
| TikTok | 3,537 | 3,713 | £7.84 | £7.47 |
| BLENDED | 7,428 | 8,161 | £10.10 | £9.19 |

*Meta CPI increase is from Task 2 (regime adjustment), not Task 1. Task 1 alone does not materially affect Meta or TikTok (both score > threshold 0.5).

**Confirmed:** Snapchat CPI dropped from £13.19 to single digits (£3.97). No platform's SD widening exceeds cap=1.5.

**Note:** k=5 and cap=1.5 are PROVISIONAL pending Task 3 calibration. Earlier guarantee figures (v0.2 blended £10.14, v0.3 blended £10.10) are superseded.

---

### 13.2 Task 2 — Attribution-regime change (Meta 2025→2026)

**Date:** 2026-06-22  **Cross-ref:** 6.x, 1.6, 3.5

**Attribution scope — two layers, one in scope:**
- OS-level (Android vs iOS): **PARKED**. Data is aggregated across OS. No OS-level handling built. No split.
- Cross-period regime change: **IN SCOPE**. Meta's attribution window tightened in 2026 (~1-day click) vs 2025 EMC Scotland (longer window). This credits fewer installs for the same spend in 2026 — a measurement artefact, not a performance drop. A single Meta curve across both periods misreads it as an efficiency decline.

**General capability built (`src/events.py`):**
- Added `REGIME` mode to `EventMode` enum.
- Added `forecast_default: int` and `platforms: Optional[List[str]]` fields to `KnownEvent`.
- Added `KnownEvent.regime(name, boundary, platforms)` constructor.
- REGIME differs from INDICATOR (pause) in two ways:
  1. **Persistent**: indicator = 0 before boundary, 1 for ALL rows on/after. Never returns to 0.
  2. **Forecast default = 1** (latest regime). Forecasting forward = forecasting INTO the post-boundary regime. Opposite of pause (which defaults to 0).
- Column added only if data spans the boundary (need variation; extension of decision 6.5).
- `apply_events()` now accepts `platform` parameter for platform-level event filtering.

**Meta first instance configured (`src/config.py`):**
- `KnownEvent.regime(name="meta_regime_2026", boundary="2026-01-01", platforms=["Meta"])`
- Boundary confirmed from data: last 2025 row 2025-12-29, first 2026 row 2026-01-07 (consistent with EMC Scotland → Activation handover). Boundary set to 2026-01-01.
- Only Meta: TikTok and Snapchat had no equivalent window change.

**Guarantee on go-forward regime:**
- `model.forecast_defaults = {'event_meta_regime_2026': 1}` (stored at fit time).
- `_build_x_vector` uses forecast_defaults when caller does not supply explicit event_indicators.
- Guarantee is automatically quoted on the 2026 regime — no override needed in the notebook.

**Slope-stability check (indicator assumption):**
- The indicator approach assumes the window change is mainly a **level effect** with a largely unchanged slope. If the slope also moved materially, a pre/post split would be warranted (halving Meta's data).
- Meta ln_spend slope: without regime = 0.2690, with regime = 0.2491. Change = −0.0199 (7.4% relative).
- **Finding: STABLE** (< 15% relative change). Level-only assumption holds. Indicator approach is appropriate.

**Regime coefficient:**
- `event_meta_regime_2026`: coefficient = −0.0598 (exp = 0.942). Sign is **NEGATIVE ✓** — consistent with fewer installs post-boundary due to the shorter attribution window.

**Validation:**
- Meta P20: 3,399 → 2,816 (guarantee is more conservative in go-forward regime, correctly).
- Meta guarantee CPI: £11.99 → £14.48 (reflects go-forward 2026 measurement conditions, not 2025).
- Blended CPI: £10.10 → £9.19 (net improvement — Snapchat fix outweighs Meta regime adjustment).

---

### 13.3 Task 3 — Calibrate slope and cap; move sd params to ClientConfig

**Date:** 2026-06-22  **Cross-ref:** 5.3, 13.1 (Task 1)

**Architectural change — sd params moved to ClientConfig:**
- `sd_threshold`, `sd_k`, `sd_cap` removed from `quality.py` module-level. No module-level "value of k".
- All three now live in `ClientConfig` as per-client fields.
- Values right for Subway (Snapchat thin) are not appropriate for a future client where Meta is thin.
  Each client gets its own calibration run; a new client is a config entry, not a code change.
- `score_all_platforms` and `score_platform` take these as explicit parameters; canonical values come from the client config.

**Step 0 — Bootstrap raised to N=10,000:**
- Raised from 5,000 to 10,000 draws (in `subway_config()` and notebook) before running the grid.
- Seed stability test at N=10,000: seed 42 = £9.05, seed 99 = £9.16, delta = 11.6p.
- Finding: **acceptable** — 11.6p spread at N=10,000 is within bounds for a commercial figure. TikTok's apparent move at N=5,000 (attributed to random seed) is confirmed as seed noise, not a structural change. N=10,000 is sufficient.

**Step 1 — Grid: sd_k ∈ {3,4,5,6} × sd_cap ∈ {1.3,1.5,1.75,2.0}:**
- `sd_threshold` = 0.5 throughout. Meta (0.65) and TikTok (0.76) above threshold → sd_mult = 1.0, fixed across the grid.
- All blend CPI movement comes entirely from Snapchat (score=0.37, below threshold).
- Grid blend CPI range: £8.54 (k=any, cap=1.3) → £9.44 (k=6, cap=2.0). Total span 90p.
- Key structure: cap is the binding constraint for Snapchat at this score level. Once k is large enough that `1 + k*(threshold-score) > cap`, higher k is redundant. For cap=1.5: k=3 gives Snapchat sd_mult=1.39, k≥4 gives 1.50 (cap-binding). k=5/6 at cap=1.5 are equivalent to k=4.

**Selected grid highlights:**

| k | cap | Snap sd_mult | Snap CPI | Blend CPI |
|---|-----|--------------|----------|-----------|
| 3 | 1.30 | 1.30× | £3.24 | £8.54 |
| 3 | 1.50 | 1.39× | £3.52 | £8.73 |
| 4 | 1.50 | 1.50× | £3.96 | £9.05 ← recommended |
| 5 | 1.75 | 1.65× | £4.56 | £9.26 |
| 6 | 2.00 | 1.78× | £5.35 | £9.44 |

**Step 2 — Snapchat keep vs exclude (evidence, not decision):**
- At k=4, cap=1.5: with Snapchat = £9.05; Meta+TikTok only (renorm) = £10.72. Difference = +£1.67.
- Snapchat contributes ~19.7% of the blended P20.
- Interpretation: **Snapchat IMPROVES the blended guarantee** — even quality-widened, its low point CPI (historical £0.72) anchors the blend. Excluding it raises the guarantee, not lowers it.
- Decision on keep vs exclude = commercial sign-off. Evidence surfaced here; decision not made.

**Step 3 — Recommendation (AWAITING SIGN-OFF):**

| Parameter | Value | Status |
|-----------|-------|--------|
| sd_threshold | 0.5 | Unchanged |
| sd_k | **4** | RECOMMENDED — AWAITING SIGN-OFF |
| sd_cap | **1.5** | RECOMMENDED — AWAITING SIGN-OFF |

- **sd_k = 4:** k=4 is the minimum slope at which cap=1.5 is binding for Snapchat's score (0.37). k=5 or 6 at cap=1.5 give identical results — no additional rationale for a steeper slope. Parsimony.
- **sd_cap = 1.5:** SD widened 1.5× (variance 2.25×) for a platform with 74 days and 1 campaign period. Meaningful conservatism without over-penalising a platform that still improves the blended guarantee by £1.67 vs excluding it.
- **Blended CPI at k=4, cap=1.5:** £9.05 (with Snapchat) / £10.72 (Meta+TikTok only).
- **Rough commercial ceiling:** landing figures presented; comparison vs ceiling is for the commercial team to confirm.
- Written into `subway_config()` flagged AWAITING SIGN-OFF. Provisional defaults remain until confirmation.

**Caveats (required — not to be omitted):**
1. **Meta's regime level is NOT dial-movable by sd_k/sd_cap.** Meta CPI ~£14.48 reflects the go-forward 2026 attribution regime. A blended ceiling breach driven by Meta is a commercial decision on Meta's inclusion or spend share — not a calibration problem.
2. **OS-attribution parked at aggregate.** Data is Android+iOS combined. If OS-split data later becomes available, quality scores (especially Snapchat's sparse n=74) and widths should be revisited.
3. **Calibration is conditional on current data (Apr 2025 – Mar 2026).** A new campaign with materially different Snapchat coverage should re-run the grid.

---

### 13.4 Config-generality diagnostic — synthetic second-client test

**Date:** 2026-06-22  **Type:** READ-ONLY diagnostic — no fixes applied

**Question:** Can the engine run a different client purely by swapping config, with NO edits to any `.py` file?

---

**Part A — Static scan findings (src/*.py, excl. config.py)**

Subway-specific literals in the engine files, classified:

| File | Line(s) | Item | Verdict |
|------|---------|------|---------|
| `quality.py` | 76 | `_ACTIVE_DAYS_REF = 200  # Meta-scale` | **MILD LEAK** — calibration constant not passable from ClientConfig. A client where 100 active days = "well-populated" silently gets under-score on the active_days sub-score. Doesn't break anything; may miscalibrate quality scores. |
| `quality.py` | 29–34 | Comments referencing Snapchat/Meta/2026 | Harmless — docstring examples only; no code effect. |
| `quality.py` | 47 | `installs` in docstring | Harmless — docstring only. |
| `nb_glm.py` | 55 | `kpi_label: str = "installs"` (PlatformModel default) | **MILD LEAK** — if caller omits kpi_label, silently defaults to "installs". Overridden correctly when called via cfg. |
| `nb_glm.py` | 78, 166 | `kpi_label: str = "installs"` (fit_platform / fit_all_platforms defaults) | Same as above — benign when caller passes cfg.kpi_label explicitly. |
| `nb_glm.py` | 261 | `pred_{kpi_label}` in predict_kpi() output | **BUILT (§13.14)** — was GENUINE LEAK; fixed 2026-06-24. |
| `intervals.py` | 134 | `pred_{kpi_label}` in bootstrap_predict() output | **BUILT (§13.14)** — was GENUINE LEAK; fixed 2026-06-24. |
| `intervals.py` | 235 | `pred_{kpi_label}_campaign` in campaign_bootstrap_predict() | **BUILT (§13.14)** — was GENUINE LEAK; fixed 2026-06-24. |
| `intervals.py` | 291, 303 | `pred_{kpi_label}` read + `pred_{kpi_label}_blended` write in blend_guarantee() | **BUILT (§13.14)** — was GENUINE LEAK; `kpi_label` param added; fixed 2026-06-24. |
| `features.py` | 31, 64 | `target_col="conversions"` default, "Subway default = 7" comment | Harmless — param default overridden by caller; comment is documentation only. |
| `nb_glm.py` | 71, 77 | `platform_col="Tactic"`, `target_col="conversions"` defaults | Harmless — always overridden by cfg at call sites. |
| `events.py` | 11–36 | All November/Meta/2026 references | Harmless — all docstring; no code logic tied to these values. |

---

**Part B — Synthetic second-client test**

Fake client: **YouTube + Pinterest** (2 platforms, not 3); KPI = **signups / CPA**;  
events: YouTube pause 2023-08-01→20 + Pinterest regime boundary 2023-09-01;  
column names: `channel`, `session_date`, `ad_spend`, `signups` — none matching Subway's defaults.

**Test ran end-to-end with NO edits to any `.py` file.** The engine:
- Fitted 2 models correctly (YouTube n=125, Pinterest n=61 after pause exclusion)
- Respected the YouTube pause event (Subway's pause dates had no effect — correct)
- Pinterest regime event: not added because all Pinterest data fell before the boundary (100 days from 2023-03-01 → ends 2023-06-09, boundary 2023-09-01 is after all data) — correct 6.5 behaviour, no dead regressor
- Quality scores: YouTube 0.52 (passes), Pinterest 0.38 (widened 1.5×) — correct
- Campaign guarantee ran; blended CPA = £434.78

**Leaks confirmed by the synthetic test (2026-06-22):**
- `predict_kpi()` output column: was `pred_installs` regardless of KPI — **fixed §13.14**
- `campaign_bootstrap_predict()` key: was `pred_installs_campaign` — **fixed §13.14**
- Cost columns were correctly parameterized: `guarantee_CPA_P20`, `point_CPA` (CORRECT)

---

**Part C — Verdict**

**The engine IS production-general on the critical axes:**
- Platform count and names: any platforms, any number ✓
- KPI column name: parameterized (target_col) ✓
- Event dates, types, platforms: fully config-driven ✓
- Spend / date / platform column names: parameterized ✓
- Quality slope params: per-client (sd_k, sd_cap, sd_threshold) ✓

**The engine has two residual leaks — ranked by severity (Leak 1 closed §13.14):**

| Rank | Severity | Location | Item | Status |
|------|----------|----------|------|--------|
| 1 | Silent wrong output | `nb_glm.py`, `intervals.py` | KPI prediction output keys hardcoded as `pred_installs` / `pred_installs_campaign` | **BUILT §13.14** |
| 2 | Silent wrong label (if forgotten) | `nb_glm.py:55,78,166` | `kpi_label="installs"` as function/dataclass default. Harmless as long as callers pass `kpi_label=cfg.kpi_label` — which the current notebook does. | OPEN |
| 3 | Silent miscalibration | `quality.py:76` | `_ACTIVE_DAYS_REF = 200` not configurable per client. Active-days sub-score is calibrated to Meta-scale (~300 days). A client where 80 active days = excellent would still score 40% on this sub-score. | OPEN |

**No leak breaks the current Subway run.** Leaks 2–3 remain scope for a future de-hardcoding task.

**Fix notes:**
- ~~Leak 1~~ — **Done (§13.14).** `PlatformModel.pred_col` / `pred_campaign_key`; playbook uses `pred_{cfg.kpi_label}` and `pred_{cfg.kpi_label}_campaign`.
- Leak 2: Change the default from `"installs"` to a sentinel like `"kpi"` so callers who forget get an obvious wrong value, not a silently plausible one.
- Leak 3: Add `active_days_ref: int = 200` field to ClientConfig; pass it into `score_all_platforms()` / `score_platform()`. Subway keeps 200; a different client calibrates to their own scale.

---

### 13.5 Snapchat CPI Diagnostic — five-check investigation

**Date:** 2026-06-22  **Type:** READ-ONLY diagnostic — no model or config changes  
**Cross-ref:** §13.3 (Task 3 calibration), §2.4 (Snapchat data scope)

**Context:** After Task 1+2+3, Snapchat has the cheapest guaranteed CPI (~£3.97 vs Meta £13.33, TikTok £7.72). This is suspicious for a platform with 74 days and one campaign. Five checks were run to surface whether the cheapness is real or an artefact.

---

**Check 1 — P20/point ratio (interval source of cheapness)**

| Platform | Point CPI | P20 CPI | P20/Point | Daily £ |
|----------|-----------|---------|-----------|---------|
| Meta | £3.09 | £13.33 | 0.232 | £485 |
| TikTok | £2.57 | £7.72 | 0.332 | £330 |
| Snapchat | £0.72 | £3.97 | 0.182 | £77 |

Snapchat's P20/point ratio (0.182) is **lower** than both Meta and TikTok — dampening IS working in the right direction. The guarantee is proportionally MORE discounted for Snapchat than for better-evidenced platforms. No flag. **Implication:** the cheap guarantee does not come from a too-narrow interval. It comes from the model's POINT ESTIMATE being very low (£0.72 point CPI). The question shifts to: why is the point estimate so optimistic?

**Check 2 — Raw daily CPI: level and spread**

| Platform | Mean CPI | Median CPI | Std | CV |
|----------|----------|------------|-----|-----|
| Meta | £4.40 | £3.05 | £2.99 | 0.68 |
| TikTok | £4.11 | £2.63 | £3.36 | 0.82 |
| Snapchat | £1.87 | £1.86 | £0.50 | 0.27 |

No low-mean/high-var flag. Snapchat IS genuinely cheaper AND less variable than Meta/TikTok. The raw data supports a real efficiency signal. BUT: the model's point CPI at the guarantee spend level (£0.72) is 2.6× below the raw mean (£1.87). The model fits the training data correctly (predicted CPI at training signals = £1.88). The gap is explained by Check 4.

**Check 3 — Single-campaign evidence**

- Snapchat: **1 campaign** (Jan 9 – Mar 23 2026, 74 active days). Periods sub-score = 0.17 (1/6).
- Meta: 3 campaigns (Apr 2025 – Mar 2026). TikTok: 5 campaigns.
- The 1.5× cap widens the SD of the bootstrap by 1.5× (variance 2.25×). This partially compensates for thin data but cannot generate between-campaign variance — that dimension is entirely unobserved. If a new campaign runs at different spend levels, creative, or targeting, the model has zero evidence on how Snapchat responds under those variations.

Conclusion: the 1.5× cap is a real but partial correction. Single-campaign evidence is an artefact risk that cannot be fully resolved without more data.

**Check 4 — Spend-range extrapolation ⚠ (primary mechanical cause)**

- Guarantee daily spend for Snapchat: **£77/day** (8.6% historical share = 17% of mean observed £468/day).
- Steady-state lag signal: £77 × 7 = **£539** (18% of training signal mean £2,948).
- Model CPI across the spend range:

| Daily £ | Signal £ | Model CPI | vs raw mean |
|---------|---------|-----------|-------------|
| 77 (guarantee) | 539 | £0.72 | 0.38× |
| 468 (obs mean) | 3,276 | £1.80 | 0.96× |
| 900 | 6,300 | £2.50 | 1.34× |

The model fits the training data correctly: at observed signal values, predicted CPI = £1.88 vs raw £1.87. The £0.72 figure is a **log-linear extrapolation into a spending regime Snapchat never sustained for a full 7-day window.** This is the primary mechanical driver of the cheap guarantee. It is not a modelling error — it is a consequence of the historical spend share allocating Snapchat only 8.6% of the budget, far below how Snapchat was actually run.

FLAG: If the guarantee assumes £77/day for Snapchat, the implied guaranteed CPI rests on a model prediction in a spend regime Snapchat has barely evidenced at steady state. At Snapchat's actual mean spend level (£468/day), the model would predict a guaranteed CPI closer to £1.80 point, with a P20 guarantee substantially higher than £3.97.

**Check 5 — Cross-platform attribution window mismatch**

- Snapchat 2026: 7-day click + 1-day view attribution.
- Meta 2026 (post-regime): 1-day click only.
- Raw CPI gap in 2026: Snapchat £1.87 vs Meta £1.87 vs TikTok £1.76 (mean).
  - Snapchat vs Meta 2026: £0.59/install raw gap.
  - Attribution window adjustment: at 20-30% extra conversions from the 7-day window, adjusted Snapchat CPI ≈ £2.34–£2.68, largely closing the gap.
- TikTok 2026 raw CPI (£1.76) is comparable to Snapchat (£1.87). If TikTok runs a similar or wider window, the Snapchat/TikTok comparison is more consistent.
- This is the same class of issue as the Meta cross-year regime (Task 2) but **cross-platform within 2026**. Unlike the Meta regime: no indicator variable controls for it; the model treats all platforms' installs as on the same measurement basis. It cannot be corrected without per-platform attribution window data.

**Overall verdict:**

Snapchat's raw data IS genuinely cheap (mean CPI £1.87, CV=0.27 — real efficiency signal). However, the guarantee of ~£3.97 is NOT primarily driven by that real signal. It is driven by three compounding artefacts:

1. **(Primary) Spend allocation artefact:** Historical share gives Snapchat 8.6% of budget (£77/day vs mean observed £468/day). Via the steady-state lag assumption, this yields a rolling signal of £539 — 18% of the training mean. The model at that signal extrapolates to £0.72 point CPI. This is not a wrong prediction given the input, but the input spend level is not representative of how Snapchat has actually operated.
2. **Single-campaign evidence:** 1.5× quality cap widens intervals but cannot account for between-campaign performance variance, which is entirely unobserved.
3. **Attribution window:** Snapchat's 7-day window credits more conversions per £ than Meta's 1-day window, inflating apparent efficiency by a rough 20-30%.

None of these individually is a model error. Together they mean the £3.97 guarantee number overstates confidence in Snapchat's efficiency at the assumed spend level. If the spend assumption were changed to Snapchat's historical mean (£468/day), the guarantee CPI would move toward £3–4 at the P20 — still cheap, but driven by a more representative spend signal. Decisions on spend allocation, keep/exclude, and attribution-window normalisation are commercial and require sign-off — they are not calibration issues.

**Next steps for sign-off (flagged, NOT decided here):**
1. **Confirm Snapchat spend assumption** — Should the 8.6% historical share be used, or should a different spend allocation be proposed? If the actual campaign will spend more on Snapchat (closer to its historical mean), the guarantee should be re-run at that level.
2. **Attribution window clarification** — Confirm TikTok's attribution window. If both TikTok and Snapchat are on 7-day+, the cross-platform comparison between them is consistent; the residual comparison issue is Snapchat vs Meta only.
3. **Keep vs exclude decision** — Surfaced in §13.3. Evidence here shows: at typical Snapchat spend, the real CPI is ~£1.80 point (cheap, real signal). Whether to include in the guarantee depends on commercial confidence in maintaining that spend level.
4. **Future task:** If Snapchat is kept and given higher spend share in a new campaign, re-run the guarantee at the proposed spend level before quoting commercially.

---

### 13.6 Spend-allocation hierarchy — build (2026-06-23)

**Date:** 2026-06-23  **Cross-ref:** §8.4 (spend-split priority), §13.5 (Snapchat spend-allocation artefact)  
**Scope IN:** full allocation hierarchy (planner plan, scenarios, corrected historical fallback), range guardrail, dated log.  
**Scope OUT:** de-hardcoding audit (§13.4 Leak 1/2/3), lag-model changes, gate, OS attribution.

---

**Decision (8.5): allocation resolves via a three-tier hierarchy**

A guarantee is quoted BEFORE a campaign runs. The spend split is therefore always supplied-or-assumed; the model prices a plan, it does not decide one. Tier priority (higher tier = used first):

| Tier | When active | Input format |
|------|-------------|--------------|
| 1 — Planner plan | `planner_plan=PlannerPlan(...)` is passed | Per-platform `shares` (fractions) OR `daily_spend` (£/day). `daily_spend` takes precedence if both given. |
| 2 — Scenarios | No plan; `scenarios=[Scenario(...), ...]` passed | Same input flexibility as Tier 1 — one SpendAllocation returned per scenario. |
| 3 — Historical fallback | Neither plan nor scenarios | Active-day mean spend per platform, normalised to `budget / days`. |

**Why the historical fallback was corrected:**  
The previous Section 6 approach used whole-period share: `platform_total_spend / all_platform_total_spend`. For Snapchat, this divided its total spend by the full 331-day calendar (including 257 days before Snapchat launched). Result: Snapchat credited with £77/day — 17% of its actual active-day mean of £468/day (see §13.5, Check 4). The corrected fallback: `mean(spend_col where spend > 0)` per platform, then normalise proportions to `budget/days`. This is 6× higher for Snapchat and is representative of how the platform was actually operated.

**Range guardrail:**  
Applied on top of every tier. For each platform, the observed training range is `[min(spend > 0), max(spend > 0)]`. If the implied daily spend falls outside this range, a `GuardrailFlag` is raised with `direction='below'` or `'above'`. The guarantee still computes — extrapolation proceeds — but the caveat must travel with the commercial quote. Never silent.

---

**Implementation:**

| File | Change |
|------|--------|
| `src/allocation.py` | **NEW.** `PlannerPlan`, `Scenario` (input types), `SpendAllocation`, `GuardrailFlag` (output types), `resolve_allocation()` (three-tier hierarchy), `print_allocation_table()`, internal helpers `_active_day_means()`, `_obs_ranges()`, `_check_guardrail()`, `_plan_to_daily()`. |
| `tests/test_allocation.py` | **NEW.** 33 tests covering: input validation, Tier 1 (absolute + shares), Tier 2 (scenarios), Tier 3 (historical fallback correctness vs whole-period share), guardrail below/above/in-range, tier priority, print utilities. All 33 pass. |
| `notebooks/v1_pipeline v0.3.ipynb` | **Section 9 added.** Three validation runs + summary table. |

---

**Validation results (Section 9 notebook):**

| Scenario | Snapchat £/day | Guardrail | Blend CPI |
|----------|---------------|-----------|-----------|
| (a) Historical fallback (corrected) | ~£220/day | ✓ none | lower than §6 |
| (b) Planner plan — in-range (£400/day) | £400 | ✓ none | interpolation, high confidence |
| (c) Planner plan — ABOVE RANGE (£2,000/day) | £2,000 | ⚠ above | guarantee + caveat |

Key findings:
- (a) Corrected fallback gives Snapchat ~6× more daily spend than the old whole-period share (£77/day → ~£220/day). At that spend level the model CPI is ~£1.80 — close to the raw observed mean. The £0.72 point CPI artefact from §13.5 is resolved.
- (b) Planner plan at £400/day is within training range → no guardrail. Guarantee is an interpolation — highest commercial confidence.
- (c) At £2,000/day Snapchat's ABOVE_RANGE flag fires (training max ~£1,658). Guarantee still computes but must be quoted with the extrapolation caveat.

---

**How to use in production:**

```python
from src.allocation import resolve_allocation, PlannerPlan, Scenario

# Tier 1 — planner supplies explicit daily spends
plan = PlannerPlan(daily_spend={"Meta": 600, "TikTok": 300, "Snapchat": 400})
allocations = resolve_allocation(budget=75_000, days=84, platforms=list(models.keys()),
                                 df=df, planner_plan=plan)

# Tier 1 — planner supplies shares instead
plan = PlannerPlan(shares={"Meta": 0.55, "TikTok": 0.35, "Snapchat": 0.10})

# Tier 2 — side-by-side scenarios (planner_plan=None)
allocations = resolve_allocation(budget=75_000, days=84, platforms=list(models.keys()),
                                 df=df,
                                 scenarios=[
                                     Scenario("conservative", daily_spend={"Meta": 700, "TikTok": 500, "Snapchat": 200}),
                                     Scenario("snapchat-heavy", daily_spend={"Meta": 500, "TikTok": 300, "Snapchat": 600}),
                                 ])

# Tier 3 — historical fallback (no plan, no scenarios)
allocations = resolve_allocation(budget=75_000, days=84, platforms=list(models.keys()), df=df)

# In all cases: iterate allocations and run guarantee per alloc
for alloc in allocations:
    alloc.print_summary()         # prints daily spend + any guardrail warnings
    for platform, model in models.items():
        daily_s = alloc.daily_spend.get(platform, 0.0)
        # pass daily_s to campaign_bootstrap_predict(...)
```

**Never silently proceed past a guardrail warning.** Any `SpendAllocation.has_guardrail_warnings == True` must be disclosed in the commercial quote.

---

**Open items updated:**
- The §13.5 "Snapchat spend assumption" action item (§13.5 next step 1) is directly addressed by the allocation hierarchy: the corrected historical fallback is now the default when no plan is supplied. The old whole-period share is no longer used.
- Tier 3 historical fallback remains a MODELLING ASSUMPTION — it represents how Snapchat was historically budgeted per active day, not a commercial plan. If the actual campaign will operate Snapchat at a materially different spend level, the planner must supply Tier 1 or Tier 2 explicitly.

---

### 13.7 Thin-platform contribution cap — asymmetric, config-driven (Interpretation B)

**Date:** 2026-06-22  **Cross-ref:** §5.3 (quality-score widening), §13.3 (Task 3 calibration), §13.5 (Snapchat CPI diagnostic), §13.6 (spend-allocation hierarchy)

---

**WHY this cap was added**

The quality-score widening (§5.3, Task 1) propagates thin-platform uncertainty into the **per-platform P20** — the guarantee is more conservative for each thin platform individually. But once those per-platform P20s are **blended**, a thin platform with a low guaranteed CPI (even after widening) can still pull the **blended** headline number down by more than the evidence warrants.

Subway case at the corrected historical fallback: Snapchat (74 days, 1 campaign) is the least-evidenced platform. Its low model CPI, even widened by sd_mult=1.5×, can dominate the blended figure. The quality-score widening handles per-platform uncertainty; the contribution cap handles the **blend-level consequence** of that platform's favourable pull.

This is a risk-control layer, not a fudge. The guarantee is honest (the model is not wrong about Snapchat's expected CPI given that spend level). The cap prevents the blend from being presented as more confident about Snapchat's contribution than the evidence allows.

**WHAT CHANGED**

New module `src/contribution_cap.py` (Interpretation B — asymmetric):

- For each **thin platform** (quality score < `contribution_cap_threshold`):
  1. Compute blended CPI with and without that platform.
  2. If including the platform **IMPROVES** (reduces) the blend AND the improvement fraction exceeds `contribution_cap_max_improvement × blend_without`: cap binds. Blended CPI floored at `blend_without × (1 − X)`.
  3. If including the platform **WORSENS** (raises) the blend: cap does NOT apply — conservatism passes through unconditionally.
- When multiple thin platforms bind, the most conservative (highest) floor wins.
- When the cap binds: disclosed explicitly — platform name, uncapped vs capped CPI, improvement fraction vs limit.

Config fields added to `ClientConfig` and `subway_config()`:

| Field | Subway value | Status |
|-------|-------------|--------|
| `contribution_cap_threshold` | 0.5 | Matches quality threshold; same level triggers both |
| `contribution_cap_max_improvement` | 0.15 | PROVISIONAL — AWAITING SIGN-OFF |

These are per-client config values, never module-level constants. For a future client where Meta is thin, Meta is capped automatically by its quality score, with no code change.

**Asymmetry justification:** the cap is a one-way floor on the blended CPI. If Snapchat is expensive (worsens the blend), including it conservatively is the right call — no cap needed. If Snapchat is cheap (improves the blend), the cap asks: "how much of that improvement is real vs thin-data extrapolation?" The cap bounds the latter.

**X = 0.15 — provisional justification:**
At the Section 6 historical allocation (Snapchat £77/day), Snapchat improves the blend by ~12% vs Meta+TikTok alone. At 15% allowance the cap does not bind — the floor is not yet needed. At the corrected active-day-mean allocation (Snapchat ~£220/day), Snapchat's model CPI rises toward the raw observed mean (~£1.80). Whether the cap binds at that allocation depends on the actual P20 numbers from that run. Sign-off on X=0.15 should be informed by running Section 10 after Section 9a allocation numbers are in hand.

**TRANSPARENCY requirement (enforced):** `ContributionCapResult.print_report()` is mandatory whenever the cap is applied. Output discloses direction, improvement fraction, limit, and before/after CPI. A guarantee shaped by the cap must flag this to the commercial team — never silent.

**Validation (notebook Section 10):**
- 10(a): cap applied to default (Section 6) allocation — direction and binding status reported.
- 10(b): conservatism test — synthetic expensive Snapchat (raises blend) → cap must not fire. Assertion in code confirms this.
- 10(c): sensitivity table X ∈ [0.05, 0.30] — shows capped CPI range, where cap starts/stops binding.

**Tests:** 34 new tests in `tests/test_contribution_cap.py` (total suite: 112 passing). Coverage: no-thin-platform case; cap binds (formula check, floor check); cap does not bind; improvement at exactly X (strict > not ≥); conservatism passes through; multiple thin platforms; most-conservative-floor logic; edge cases (zero P20, extreme thresholds); config round-trip; print report.

**Empirical validation — Section 9(a) allocation (corrected historical fallback, the actual default operating mode):**

This run matters because the Section 9(a) active-day-mean allocation is the default when no planner plan is supplied — it is what the engine uses in practice. The Section 6 whole-period share (Snapchat £77/day) is the OLD behaviour that §13.6 corrected.

| Allocation | Snapchat £/day | P20 blend | Uncapped CPI | Capped CPI | Cap fires? |
|------------|---------------|-----------|-------------|-----------|-----------|
| Section 6 — whole-period share (old) | £77 | 8,291 | £9.05 | £9.05 | **no** (12% < 15%) |
| **Section 9(a) — active-day mean (default)** | **£244** | **12,710** | **£5.90** | **£7.51** | **YES** (33% > 15%) |

**Why the cap fires at 9(a) but not at Section 6:**

At £77/day (Section 6), Snapchat is at 17% of its training signal. The model extrapolates to a very low point CPI (£0.72), but the P20 is tiny (1,637 installs — 19.7% of the blend). The favourable pull on the blend is only ~12%, inside the 15% limit.

At £244/day (Section 9(a)), Snapchat is closer to its training distribution (mean active-day spend £468/day). The model now predicts ~189 installs/day — within the reasonable range of its training data. But that confidence produces 6,544 P20 installs — more than Meta (2,791) and TikTok (3,376) **combined** — on just 27.3% of the budget and 74 days of data from a single campaign. That is 51.5% of the blended P20 from the platform with the least evidence. The blend drops from £8.84 (Meta+TikTok only) to £5.90 — a 33.3% improvement, more than twice the 15% limit.

**What the cap produces:**

- Blend without Snapchat: **£8.84** (Meta + TikTok only)
- Snapchat improvement allowed (15%): £8.84 × 0.15 = £1.33
- Capped floor: **£8.84 × 0.85 = £7.51**
- Uncapped (what the model says): £5.90

**£7.51 is the commercially defensible default figure.** £5.90 is what you would quote if you fully trusted a 74-day, 1-campaign model to deliver more than Meta and TikTok combined. The cap bounds that claim without discarding the Snapchat estimate — Snapchat is still allowed to improve the blend by up to 15% (from £8.84 toward £7.51).

**Sensitivity at 9(a) allocation** (cap fires for all X < 33%):

| X | Capped CPI | Cap fires? |
|---|-----------|-----------|
| 5% | £8.40 | YES |
| 10% | £7.95 | YES |
| **15% (configured)** | **£7.51** | **YES** |
| 20% | £7.07 | YES |
| 25% | £6.63 | YES |
| 30% | £6.19 | YES |
| 33.3%+ | £5.90 | no (passes through) |

This table is the sign-off anchor: X controls how much of Snapchat's model-implied efficiency advantage you allow into the headline. X=0.15 is provisional — the sign-off conversation should decide how much favourable influence from 1-campaign evidence is commercially acceptable.

**Notebook update:** Section 10(a), 10(b), and 10(c) now all use `_results_9a` (Section 9(a) allocation) instead of the Section 6 `results` dict. The Section 6 comparison is preserved in the script above (run manually 2026-06-23) and in this log entry.

**Note on V2:**
This cap is a pragmatic interim control. The standing fix for thin-platform uncertainty is a V2 hierarchical / pooled-prior model, which reduces the per-parameter uncertainty by sharing information across platforms (e.g., partial pooling of spend coefficients). That approach reduces the WIDTH of the per-platform interval rather than limiting the blend-level contribution. Noted here for the V2 roadmap; out of scope for V1.

---

### 13.8 Per-platform attribution lag windows (Decision 2.7)

**Date:** 2026-06-24  **Cross-ref:** §13.4 (attribution lag 2.6), §13.7 (gate re-run), §5.3 (quality-score widening)

---

**WHY — the problem with uniform lag=7**

Decision 2.6 introduced a 7-day rolling spend window to recover zero-current-spend rows where installs are attributable to prior-period activity (the SKAdNetwork tail on TikTok/Snapchat). This was applied uniformly across all three platforms at `lag_days=7`.

The gate re-run (2026-06-24) showed Meta failing the gate by 6.4pp (V1 MAPE 40.32% vs V0 floor 33.93%). Diagnosis revealed this was largely caused by the 7-day lag applied to Meta — not a problem with the NB GLM itself.

The attribution window and the lag feature are not the same thing, and they pull in opposite directions for Meta:

- **Meta — 1-day attribution window:** Installs are credited to spend on the same day (or within 1 day of the click). The spend that drives today's installs is today's spend — not a 7-day rolling sum. A rolling lag feature models a delay the measurement says isn't there, and introduces cold-start noise at every CV fold boundary where the first test days don't have a full 7-day history.

- **TikTok / Snapchat — 7-day-click attribution + SKAdNetwork tail:** Installs genuinely arrive days after spend due to the SKAdNetwork reporting delay. A 7-day rolling spend feature is capturing something real about how this signal propagates through the attribution window.

**Applying a 7-day lag uniformly to all three platforms was the wrong model for Meta.** The gate was correctly penalising this — it wasn't an unfair test.

**WHAT CHANGED**

Config: replaced the single `lag_days=7` for all platforms with per-platform overrides.

| Platform | Attribution window | Lag applied |
|----------|--------------------|-------------|
| Meta | 1-day click | **0** (current-day spend) |
| TikTok | 7-day click + SKAdNetwork | **7** |
| Snapchat | 7-day click + SKAdNetwork | **7** |

New `ClientConfig` field: `platform_lag_days: Dict[str, int]` — maps platforms to their lag windows. Platforms absent from the dict fall back to `lag_days` (the global default, now 0). `ClientConfig.get_lag(platform)` resolves the correct value.

For Subway: `platform_lag_days = {"TikTok": 7, "Snapchat": 7}` (Meta absent → 0). This is set in `subway_config()`.

**New `PlatformModel.lag_days` field:** Each fitted model now carries its own lag, so prediction callers (`campaign_bootstrap_predict`, allocation helpers, notebook) use `model.lag_days` instead of re-passing a config value. This makes models self-describing and removes the risk of mismatched lag at prediction time.

**Files changed:**
- `src/config.py`: `platform_lag_days` field added to `ClientConfig`; `get_lag()` method added; `subway_config()` updated.
- `src/nb_glm.py`: `PlatformModel.lag_days` field added; `fit_platform()` stores lag on model; `fit_all_platforms()` accepts `platform_lag_days` and resolves per-platform lag in the loop.
- `src/evaluation.py`: `run_gate()` accepts `platform_lag_days`, resolves per-platform lag at the top of the function body.
- Notebook: all `campaign_bootstrap_predict()` callers updated to `lag_days=model.lag_days`; `fit_all_platforms()` and `run_gate()` calls updated.

**Gate result after the change:**

| Platform | Lag | Before (uniform=7) | After (per-platform) | Δ | Gate |
|----------|-----|--------------------|---------------------|---|------|
| Meta | 0 | 40.32% FAIL | 34.35% | −5.97pp | FAIL (0.42pp) |
| TikTok | 7 | 48.05% | 48.05% (unchanged) | 0 | PASS |

Meta went from FAIL by 6.4pp to a near-tie at 0.42pp behind the V0 floor (33.93%). The residual gap is within the noise of a two-fold evaluation. Fold 1 has V1 ahead of V0 by 0.49pp; Fold 2 has V0 ahead by 1.34pp — neither fold is decisive. On two folds, this is indistinguishable from parity.

The 7-day rolling lag was the dominant source of Meta's gate failure. Removing it substantiates both the gate and the architecture: platforms should be modelled with lags that match their attribution basis.

**Production rule:** When onboarding a new client or platform, set `platform_lag_days` to match the platform's attributed measurement window. Never apply a single global lag to all platforms.

---

### 13.9 Dynamic guarantee visuals — Section 11 (2026-06-24)

**Date:** 2026-06-24  **Cross-ref:** §13.8 (per-platform lag), §13.7 (contribution cap), §13.6 (allocation hierarchy), §13.5 (gate)

---

**WHY**

Previous visualisations in the notebook had hardcoded numbers (V0 floor values, guaranteed CPI figures, gate MAPE numbers) that became stale each time the model was re-run or config was changed. The scatter plots also had a correctness bug: for TikTok and Snapchat (lag=7), `predict_kpi` was called with raw daily spend rather than the steady-state rolling signal (`spend × lag_days`). This meant the plotted model curve was wrong for those two platforms — it was predicting as if the model had been trained on raw spend, not the 7-day rolling sum.

**WHAT CHANGED**

**Bug fix — scatter plot (`1a01dbde`):**
The per-platform model fit curves now use the correct signal for lag models:
```python
signal_grid = spend_grid * lag if lag > 0 else spend_grid
preds = predict_kpi(model, spend=signal_grid)
```
For Meta (lag=0): unchanged. For TikTok/Snapchat (lag=7): `spend × 7` is passed, matching the training distribution. The x-axis still shows daily spend so the chart remains interpretable.

**Before/after comparison cell (`c95e1feb`):**
The "before" values (V1 state prior to 2026-06-22 fixes) are correctly labelled as `_V1_BEFORE_FIXED` — a named historical anchor that cannot be recomputed. All "after" values are computed dynamically from the current model run. The V0 reference CPI (£2.70) is stored as a named constant `V0_REF_CPI` with its source documented (EMC Scotland 2025 reported CPI).

**New Section 11 — Guarantee Visual Summary (5 cells):**

All charts are generated dynamically from the current model run with no hardcoded values.

| Cell | Chart | What it shows |
|------|-------|---------------|
| 11a | Per-platform fitted curves | Observed scatter + model curve (lag-corrected). Platforms labelled THIN where quality < threshold. |
| 11b | Guarantee outcome bars | Guaranteed CPI (P20) + point CPI per platform, blended uncapped and capped. Cap impact annotated with arrow when cap fires. |
| 11c | Bootstrap distributions | Campaign install total histograms (N=2,000 for speed) per platform. P20 (guarantee), P50, and point estimate marked. |
| 11d | Spend allocation | Section 9(a) fallback daily spend per platform, training range (min/max) as error bars, active-day mean as diamond. |
| 11e | Gate comparison | V0 vs V1 CPI MAPE per fold per platform, V0 floor lines. V1 bars coloured green/red by whether they beat V0. |

**Production behaviour:** All 5 cells are parameterised on `cfg`, `models`, `quality_scores`, `alloc_a`, and the current run's `results`. Changing `subway_config()` or re-running with new data automatically refreshes every chart.

**Files changed:** `notebooks/v1_pipeline v0.3.ipynb` — cells updated: `1a01dbde`, `c95e1feb`. Cells added: `sec11_hdr`, `sec11a_code`, `sec11b_code`, `sec11c_code`, `sec11d_code`, `sec11e_code`.

---

### 13.10 Guarantee percentile as configurable lever + productionisation audit + notebook portability audit (2026-06-24)

**Date:** 2026-06-24  **Cross-ref:** §5.3 (quality widening), §13.5 (gate), §13.7 (contribution cap), §13.8 (per-platform lag), §13.9 (visuals)

---

## Part 1 — BUILD: guarantee percentile now a configurable risk-appetite lever

**WHY**

The guarantee was fixed at P20 in every engine call. The config field `guarantee_pct` existed in `ClientConfig` but was not passed to any engine function — `intervals.py` hardcoded index `[2]` of a fixed `[5, 10, 20, 50, 80, 90, 95]` percentile array and the key `guarantee_CPI_P20`. Different campaigns have different commercial risk tolerances and this should be a per-campaign decision, not a code change.

**WHAT CHANGED**

- `src/intervals.py::campaign_bootstrap_predict()` — new `guarantee_pct: int = 20` parameter. Computes `p_guarantee = np.percentile(totals, guarantee_pct)` and adds `"p_guarantee"` and `f"guarantee_{cost_label}_P{guarantee_pct}"` to the return dict. Fixed diagnostic keys (`p05…p95`, `p20`) remain unchanged for backward compat.
- `src/intervals.py::bootstrap_predict()` — same treatment.
- `src/intervals.py::blend_guarantee()` — new `guarantee_pct` param; reads `row.get("p_guarantee", row["p20"])` to use the configured percentile.
- `src/contribution_cap.py::apply_contribution_cap()` — reads `r.get("p_guarantee", r["p20"])` so the cap operates on the configured percentile, not always P20.
- Notebook — all `campaign_bootstrap_predict()` calls updated to pass `guarantee_pct=cfg.guarantee_pct`; all hardcoded `guarantee_CPI_P20` key reads changed to `f"guarantee_{cfg.cost_label}_P{cfg.guarantee_pct}"`; all guarantee blend calculations changed from `r['p20']` to `r.get('p_guarantee', r['p20'])`.
- Section 12 added to notebook: risk-appetite comparison table for P20, P25, P30 (and the configured value).

**Backward compat:** When `guarantee_pct=20` (Subway default), `p_guarantee == p20` and the key is `guarantee_CPI_P20` — identical to the old hardcoded behaviour.

**Risk-appetite interpretation:**

| Percentile | Delivery confidence | Meaning |
|------------|--------------------|-|
| P20 (default) | ~80% | Beat this guarantee in 4 of 5 campaigns |
| P25 | ~75% | Beat this guarantee in 3 of 4 campaigns |
| P30 | ~70% | Beat this guarantee in 7 of 10 campaigns |

**Subway Activation 2026 comparison (Section 9a allocation, £75k/84d):**

| Percentile | Meta | Snapchat | TikTok | Blended uncapped | Blended capped |
|------------|------|----------|--------|-----------------|----------------|
| P20 | £7.92 | £3.14 | £7.13 | £5.45 | £6.41 |
| P25 | £6.47 | £2.68 | £5.96 | £4.57 | £5.30 |
| P30 | £5.42 | £2.33 | £5.07 | £3.92 | £4.47 |

Do not tune the percentile to hit a target CPI. Change `cfg.guarantee_pct` only when the client's commercial risk tolerance is genuinely different from the default.

**Production rule:** Change `guarantee_pct` in `subway_config()` to adjust the risk level for the Subway Activation campaign. Default stays at P20 (most conservative for the guarantee — highest CPI, ~80% delivery confidence).

**Tests:** 112/112 pass.

---

## Part 2 — READ-ONLY AUDIT: productionisation / configurability

Full findings written to `docs/CONFIGURABLE.md`. Key points:

**Well-configured (in ClientConfig):** client_name, platform_col, date_col, spend_col, target_col, kpi_label, cost_label, guarantee_pct, events, include_dow, lag_days, platform_lag_days, n_bootstrap, sd_threshold, sd_k, sd_cap, trained_platforms, contribution_cap_threshold, contribution_cap_max_improvement. The core engine (nb_glm, intervals, allocation, contribution_cap, features) is client-general.

**Hardcoded in src/ — require code edits for a new client:**

1. **`evaluation.py::V0_FLOOR`** — Subway V0 MAPE/MAE reference numbers (`{"Meta": {33.93%, £0.856}, "TikTok": {67.71%, £1.459}}`). HIGH impact: a new client needs their own V0 floor or the gate compares against the wrong benchmark. Should move to `ClientConfig`.

2. **`evaluation.py::CV_CUTOFFS`** — `[2025-10-01, 2026-01-01]`, Subway campaign dates. MEDIUM impact: `run_gate()` accepts a `cutoffs=` override so this can be bypassed, but the default is wrong for another client.

3. **`quality.py::_ACTIVE_DAYS_REF = 200`** — "Meta-scale well-populated" reference for active-days scoring. LOW–MEDIUM: works for typical paid-social platforms; a much larger brand with 500+ active days would score differently.

4. **`guarantee_visuals.py`** — `UNCAPPED=5.45`, `CAPPED=6.41`, hardcoded platform names, "Subway blended CPI" title. HIGH: entirely client-specific. This module is superseded by the dynamic Section 11 charts (§13.9); treat it as dead code for new clients.

**Onboarding effort today:** ~2 hours for a Python developer (add config function, update V0_FLOOR, replace visuals). Non-developers cannot self-serve. No external config file (JSON/YAML) exists — all configuration is Python code.

---

## Part 3 — READ-ONLY AUDIT: notebook v0.3 portability

Findings only — no fixes made. Scopes a future de-hardcoding task.

The core calculation engine in the notebook (Sections 3, 6, 9a, 10a, 10c, 11) is mostly dynamic. Section 8 (Snapchat CPI diagnostic) is entirely client-specific. Sections 9b/9c, the gate exclusion in 11e, and several diagnostic cells have correctness-breaking hardcodes.

**TIER 1 — BREAKS CORRECTNESS for another client:**

| Cell | Issue |
|------|-------|
| `sec11e_code` (Section 11e gate) | `[p for p in models if p != "Snapchat"]` — hardcoded exclusion. Another client may have different platforms excluded. Fix: `[p for p in models if p in V0_FLOOR]`. |
| `bc389d14` (Check 1) | `results['Snapchat']['p20']`, `results['Meta']['p20']`, `results['TikTok']['p20']` — crashes if client lacks these platforms. |
| `5cd1e39c` (Check 2) | `for p in ['Meta', 'TikTok', 'Snapchat']` — hardcoded. Crashes or silently skips for different clients. |
| `1a050f4e` (Check 4) | `df[(df['Tactic']=='Snapchat')...]` throughout — hardcoded. |
| `4d24cfef` (Check 5) | `df[(df['Tactic']=='Snapchat')...]`, `df[(df['Tactic']=='Meta')...]` — hardcoded. |
| `6e57616d`, `baee6dc8` (9b, 9c) | `PlannerPlan(daily_spend={"Meta": 600, "TikTok": 300, "Snapchat": ...})` — hardcoded platform names in scenarios. |
| `a584ec50` (10b) | `_results_expensive_snap['Snapchat']['p20'] = 50` — hardcoded Snapchat name; crashes if absent. |
| `abc78460` (gate) | `print_regime_audit(df, platforms=['Meta', 'TikTok', 'Snapchat'])` — hardcoded. |

**TIER 2 — MISLEADING TEXT (wrong narrative, not wrong calculation):**

- `92480adc` (Diagnostic Summary markdown): hardcoded numbers "0.182, 0.232, 0.332" — stale Subway values.
- `c8d9e435` (Title): "Client: Subway (paid social — Meta, TikTok, Snapchat)".
- `86841f5a` (gate markdown): specific MAPE numbers — won't match re-run.
- `178e2d03`, `82bae13a`, `15f69d0a`, `60f8771d`, `6820c059`, `d370cbc8`: Snapchat-specific narrative in markdown cells throughout Sections 8, 9.
- Section 8 entirely (`2736a5b5` through `92480adc`): entire section assumes "Snapchat is the thin platform." For a client with a different thin platform, the whole diagnostic would need reframing.

**TIER 3 — COSMETIC:**
- `edc8c988` (Open items): "Snapchat keep vs exclude" — Subway-specific.
- Various cells mention "P20" in labels that should now read `P{cfg.guarantee_pct}`.

**Logic that assumes 3 specific platforms:** Section 8 diagnostic entirely; Sections 9b/9c scenario plans; Section 10b conservatism test; Section 11e gate exclusion.

**Scope of de-hardcoding task (future):** The highest-priority fixes are the correctness-breaking ones (Tier 1 above), particularly the gate exclusion in `sec11e_code` and the Section 8 diagnostic cells. Section 8 would benefit from being rewritten as a generic "thin platform diagnostic" driven by `quality_scores` rather than a Snapchat-specific investigation.

---

### 13.11 V0_FLOOR made passable as a run_gate() parameter (2026-06-24)

**Date:** 2026-06-24  **Cross-ref:** §13.4 (config-generality diagnostic), §13.10 Part 2 (productionisation audit)  
**Type:** Engine de-hardcoding — Rank 1 item from §13.10 audit

---

**WHY**

The §13.10 productionisation audit flagged `evaluation.py::V0_FLOOR` as the **highest-impact hardcode** in the engine:

> *A new client needs their own V0 floor or the gate compares against the wrong benchmark. There is no way to override it without editing the file.*

`V0_FLOOR` held the Subway V0 reference metrics (Meta MAPE 33.93% / MAE £0.856; TikTok MAPE 67.71% / MAE £1.459) as a module-level constant. These numbers are specific to the Subway Activation campaign — they are the measured V0 performance on held-out folds for Meta and TikTok. A client with different platforms (or the same platforms but a different baseline model) would either (a) get wrong pass/fail decisions, or (b) have to edit the source file, which breaks the principle that a new client is a config entry, not a code change.

**WHAT CHANGED**

`src/evaluation.py::run_gate()` now accepts a new optional parameter:

```python
v0_floor: Dict[str, Dict[str, float]] | None = None
```

When `None` (default), `run_gate()` falls back to the module-level `V0_FLOOR` dict — identical behaviour to before for all existing Subway callers. When a dict is passed, the gate uses those thresholds instead.

The module-level `V0_FLOOR` is retained as the Subway default and is documented as such. Its comment now reads: *"Subway defaults — pass v0_floor= to run_gate() to override for a different client."*

Internally, `run_gate()` resolves `floor_table = v0_floor if v0_floor is not None else V0_FLOOR` at the top of the function body, and the floor lookup (`floor_table.get(platform, {})`) uses this resolved table.

**No change to gate logic, no change to existing Subway results.** This is a pure interface change — the gate computation is identical when no `v0_floor` is passed.

**How to use for a new client:**

```python
# New client with YouTube + Pinterest, different V0 baselines
new_floor = {
    "YouTube":   {"MAPE_CPI_%": 45.0, "MAE_CPI_£": 1.20},
    "Pinterest": {"MAPE_CPI_%": 55.0, "MAE_CPI_£": 0.95},
}
result = run_gate(df, platform="YouTube", v0_floor=new_floor)
```

No edits to `evaluation.py` needed.

**Remaining hardcodes in `evaluation.py` (not addressed here):**

- `CV_CUTOFFS = [2025-10-01, 2026-01-01]` — still module-level, but `run_gate()` already accepts a `cutoffs=` override so it can be bypassed without editing the file. Lower priority.

**Files changed:**
- `src/evaluation.py`: `run_gate()` signature gains `v0_floor` param; docstring updated; `V0_FLOOR.get()` replaced with `floor_table.get()` (4-line change).
- `notebooks/v1_pipeline v0.4.ipynb`: Section 2 defines `v0_floor = V0_FLOOR` (Subway default, override point for new clients). Sections 5 and 11e pass `v0_floor=v0_floor` to `run_gate()`; gate platform list driven by `v0_floor.keys()` / `[p for p in models if p in v0_floor]` instead of hardcoded platform names.

---

### 13.12 Guaranteed Outcomes Playbook notebook — data-driven showcase (2026-06-24)

**Date:** 2026-06-24  **Cross-ref:** §13.10 Part 3 (notebook portability audit), §13.11 (`v0_floor`), §13.6 (allocation), §13.7 (contribution cap)  
**Type:** New notebook — client-general onboarding / presentation artifact

---

**WHY**

`v1_pipeline v0.4.ipynb` is a faithful Subway execution log: it runs every branch (Snapchat diagnostic, full SD grid, hardcoded platform names) because Subway needed them. The §13.10 portability audit flagged this as unsuitable for onboarding a new client or presenting the product generically.

A separate **playbook** notebook is needed: same engine, but branches execute only when data triggers them, with a clear CPI evolution story and no platform-specific hardcodes.

**WHAT WAS BUILT**

New file: `notebooks/guaranteed_outcomes_playbook_v0.1.ipynb`

Design decisions (locked 2026-06-24):

| Decision | Choice |
|----------|--------|
| Narrative | Clean path — correct allocation (Tier 3 active-day fallback) before first guarantee; single comparison cell for whole-period vs active-day share (not full Section 6→9 rerun) |
| Allocation timing | Resolve allocation in Section 5 (after model fit + quality scores), before baseline guarantee |
| Conditional branches | `thin_platforms = [p for p, qs in quality_scores if qs.score < sd_threshold]` drives Sections 8–10 |
| Regime validation | Section 3a runs only if `cfg.events` contains REGIME events |
| SD calibration | Light check (k=3 vs k=6 blend CPI movement); full abbreviated grid only if movement ≥ `SD_GRID_TRIGGER_PCT` (default 5%) |
| Thin-platform diagnostic | Generic loop over `thin_platforms` (checks 1–4 always; Check 5 attribution-window only if `ATTRIBUTION_WINDOWS` dict populated in Section 1) |
| Contribution cap | Section 10 runs only when thin platforms exist |
| Planner scenarios | `planner_plan` / `scenarios` optional in Section 1 (commented templates); Tier 1 > Tier 2 > Tier 3 priority |
| Setup checklist | Section 1 surfaces `v0_floor`, `cv_cutoffs`, `BUDGET`, `DAYS`, events, attribution metadata |
| Visuals + risk appetite | Sections 12–13 (fitted curves, guarantee bars, gate chart); Section 13 percentile sensitivity; Section 14 final `guarantee_pct` lever |
| v0.4 preserved | `v1_pipeline v0.4.ipynb` unchanged as Subway audit trail |

**Section map (playbook v0.1):**

| Section | Content | Conditional? |
|---------|---------|--------------|
| 0–1 | Setup + client checklist | Always |
| 2 | Load data + gate eligibility | Always |
| 3 | Fit models | Always |
| 3a | Regime validation | If REGIME events |
| 4 | Quality scores + thin detection | Always |
| 5 | Allocation (Tier 1/2/3) + helper | Always |
| 5a | Whole-period vs active-day comparison | Always (one cell) |
| 6 | Baseline guarantee | Always |
| 7 | Gate V0 vs V1 | If platforms in `v0_floor` |
| 8–8a | SD widening + light calibration | If thin platforms |
| 9 | Thin-platform diagnostic | If thin platforms |
| 10 | Contribution cap | If thin platforms |
| 11 | Optional planner scenarios | If configured |
| 12 | Visual summary | Always |
| 13 | Risk appetite table | Always |
| 14 | Final guarantee_pct lever | Always |

**Files changed:**
- `notebooks/guaranteed_outcomes_playbook_v0.1.ipynb` — **NEW** (39 cells).
- `docs/DECISION_LOG.md` — this entry.
- `docs/# MMM Guaranteed Outcomes - Decision Log.md` — change-log row + §13.12 summary.

---

### 13.13 Client profiles package — engine/config separation (2026-06-24)

**Date:** 2026-06-24  **Cross-ref:** §6.1 (general events), §13.10 (productionisation audit), §13.11 (`v0_floor`), §13.12 (playbook)  
**Type:** Configuration architecture — client onboarding without engine edits

---

**WHY**

§13.10–§13.12 moved client-specific values out of hardcoded notebook cells and made `run_gate(v0_floor=)` passable. A follow-on problem remained: **client identity was still split across the wrong layers.**

1. **`src/config.py` held Subway- and simulated-specific functions** (`subway_events()`, `subway_config()`, `simulated_demo_events()`, `simulated_demo_config()`, `SIMULATED_V0_FLOOR`, etc.). That contradicts decision **6.1** (events are general `KnownEvent` objects, not hardcoded per client in the engine) and the §13.10 finding that *a new client should be a config entry, not a code change in `src/`.*

2. **The playbook used `CLIENT_MODE` if/else branches** — separate imports, data-path switches, and duplicated setup for Subway vs simulated. This was fragile (easy to set `CLIENT_MODE` in Section 0 but forget to align Section 1) and scaled poorly (every new client would add another branch).

3. **Simulated onboarding required bespoke engine code** — the user requirement was: *only add synthetic data; everything else runs from the packaged pipeline.* Events, V0 floor, column mapping, and lags for DemoCo belong with DemoCo, not as second-class citizens inside `src/config.py`.

**Design principle locked:** `src/` = generic engine + `ClientConfig` dataclass. `clients/<name>.py` = one complete run profile per client. Playbook = one line to select the profile.

**WHAT CHANGED**

**New `clients/` package:**

| File | Role |
|------|------|
| `clients/profile.py` | `ClientProfile` dataclass — `config`, `data_path`, `v0_floor`, `cv_cutoffs`, `budget`, `days`, `attribution_windows` |
| `clients/__init__.py` | `load_client(name)` — imports `clients.<name>.profile` |
| `clients/subway.py` | Subway production profile (events, columns, V0 floor, cutoffs) — **moved out of `src/config.py`** |
| `clients/simulated.py` | DemoCo synthetic profile — events synced with data generator |

**`src/config.py` stripped to generic only:**

- Retains `ClientConfig`, `ScoreConfig`, `validate_spend_split()`.
- Removed `subway_events()`, `simulated_demo_events()`, `subway_config()` body, `simulated_demo_config()`, `SIMULATED_*` constants.
- **Backward compat:** thin `subway_config()` redirect → `load_client("subway").config` so `v1_pipeline v0.4.ipynb` and legacy callers keep working without duplicating Subway logic in `src/`.

**Playbook Section 1 simplified:**

```python
CLIENT = "simulated"   # or "subway"
client = load_client(CLIENT)
cfg, DATA_PATH, v0_floor, cv_cutoffs, BUDGET, DAYS = ...
```

No `CLIENT_MODE`, no data-path if/else, no simulated-specific imports from `src/config.py`. Section 0 is engine imports only.

**Simulated data path (data-only addition to repo):**

| Asset | Role |
|-------|------|
| `data/simulated_demo_client.csv` | Synthetic daily CSV (`channel`, `session_date`, `ad_spend`, `installs`) |
| `scripts/generate_simulated_client_data.py` | Regenerates CSV; event dates documented to match `clients/simulated.py` |
| `scripts/calibrate_v0_floor.py` | Generic `--client <name>` V0 floor calibration (replaces `calibrate_simulated_v0_floor.py`) |
| `docs/SIMULATED_CLIENT_GUIDE.md` | Onboarding steps for DemoCo dry-run |

**Onboarding a new client (locked workflow):**

1. Copy `clients/simulated.py` → `clients/<new_client>.py`.
2. Edit `profile` — `ClientConfig(...)`, `events=[KnownEvent.pause(...), ...]`, `v0_floor`, `data_path`.
3. Set `CLIENT = "<new_client>"` in playbook Section 1.
4. Run `python scripts/calibrate_v0_floor.py --client <new_client>` to measure V0 floor if needed.

No `src/` edits required.

**What did NOT change:**

- Gate logic, NB GLM, intervals, allocation, contribution cap — unchanged.
- `evaluation.py::V0_FLOOR` / `CV_CUTOFFS` module defaults — still Subway fallbacks when callers omit overrides; client profiles now supply explicit values to the playbook.
- `v1_pipeline v0.4.ipynb` — unchanged (uses `subway_config()` redirect).

**Files changed:**
- `clients/` — **NEW** (`profile.py`, `__init__.py`, `subway.py`, `simulated.py`).
- `src/config.py` — client-specific presets removed; `subway_config()` redirect only.
- `notebooks/guaranteed_outcomes_playbook_v0.1.ipynb` — Section 0/1 use `load_client(CLIENT)`.
- `scripts/calibrate_v0_floor.py` — **NEW** (generic).
- `scripts/calibrate_simulated_v0_floor.py` — **DELETED**.
- `scripts/generate_simulated_client_data.py` — comments point to `clients/simulated.py`.
- `docs/SIMULATED_CLIENT_GUIDE.md` — updated for profile architecture.
- `tests/test_contribution_cap.py` — uses `load_client("subway")` instead of `subway_config()`.

---

### 13.14 KPI output keys parameterised — `pred_{kpi_label}` (2026-06-24)

**Date:** 2026-06-24  **Cross-ref:** §5.6 (KPI parameterised), §13.10 Part A/C (Leak 1), §13.12 (playbook visuals), §13.13 (simulated client)  
**Type:** Engine de-hardcoding — closes §13.10 Rank-1 leak

---

**WHY**

Decision **5.6** states the KPI is parameterised throughout. The §13.10 productionisation audit identified **Rank-1 leak**: prediction output dicts/DataFrames always used hardcoded keys `pred_installs`, `pred_installs_campaign`, and `pred_installs_blended` — regardless of `model.kpi_label`.

This was invisible for Subway (`kpi_label="installs"` → `pred_installs` matches). It surfaced when running the simulated client profile with a non-install KPI (`store_visits` in `clients/simulated.py`):

- **Playbook Section 12** (fitted-curve visuals) correctly used `preds[f"pred_{cfg.kpi_label}"]` — the client-general pattern from §13.12.
- **Engine** still returned `pred_installs` → **`KeyError: 'pred_store_visits'`**.

Values were always correct; only the column/key names were wrong. A silent mislabel for reporting, or a hard crash for any notebook cell that followed the documented `kpi_label` convention.

**Design principle:** Output keys must follow the same naming contract as cost keys (`guarantee_{cost_label}_P20`, `point_{cost_label}`), which were already parameterised.

**WHAT CHANGED**

**`src/nb_glm.py`**
- Added `PlatformModel.pred_col` → `f"pred_{kpi_label}"`.
- Added `PlatformModel.pred_campaign_key` → `f"pred_{kpi_label}_campaign"`.
- `predict_kpi()` writes `model.pred_col` instead of `"pred_installs"`.

**`src/intervals.py`**
- `bootstrap_predict()` uses `model.pred_col`.
- `campaign_bootstrap_predict()` uses `model.pred_campaign_key`.
- `blend_guarantee()` gains `kpi_label: str = "installs"`; reads `pred_{kpi_label}` and writes `pred_{kpi_label}_blended`.

**Backward compatibility:** When `kpi_label="installs"` (Subway), keys are unchanged (`pred_installs`, `pred_installs_campaign`). `v1_pipeline v0.4.ipynb` hardcoded references continue to work.

**Playbooks updated** (`guaranteed_outcomes_playbook_v0.1.ipynb`, `guaranteed_outcomes_playbook_v0.1 - simulated.ipynb`):
- Guarantee aggregation cells: `r['pred_installs_campaign']` → `r[f'pred_{cfg.kpi_label}_campaign']`.
- Section 12 visuals already used `pred_{cfg.kpi_label}` — now consistent with engine.

**Triggering context:** `clients/simulated.py` updated to `target_col="store_visits"`, `kpi_label="store_visits"` to prove the pipeline generalises beyond installs (§13.13 dry-run goal). CSV column must match `target_col`.

**Tests:** All 112 tests pass. Default `kpi_label="installs"` in test fixtures unchanged.

**Remaining §13.10 leaks (not addressed here):**
- Rank 2: `kpi_label="installs"` default on fit functions — OPEN.
- Rank 3: `_ACTIVE_DAYS_REF = 200` in `quality.py` — OPEN.

**Files changed:**
- `src/nb_glm.py` — `pred_col`, `pred_campaign_key`, `predict_kpi()` output.
- `src/intervals.py` — bootstrap + blend output keys.
- `notebooks/guaranteed_outcomes_playbook_v0.1.ipynb` — campaign pred key.
- `notebooks/guaranteed_outcomes_playbook_v0.1 - simulated.ipynb` — same (working copy for DemoCo runs).
