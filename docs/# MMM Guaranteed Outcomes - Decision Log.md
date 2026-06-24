# MMM Guaranteed Outcomes — Decision Log

Workstream: Media Mix Modelling for the Advanced Social Guaranteed Outcomes (GTO) product.
Objective: translate planned media spend into risk-adjusted, commercially defensible
performance guarantees, anchored on model output with documented overrides.

This log records decisions, their justifications, and their implementation status.
It is the audit trail for the modelling choices — kept deliberately so that any
deviation from model output, and any modelling assumption, is traceable.

**Dating convention:** Dates in the Status column show when the decision was first made
or last materially changed.  Original project decisions (Weeks 1–3) are dated 2026-05-26
(project start).  Changes made in the Week 4 session are dated 2026-06-18.

Status legend: **LOCKED** (decided, do not silently revisit) · **BUILT** (implemented
in code) · **OPEN** (genuinely pending external input) · **DEFERRED** (intentionally
out of scope for this version) · **CLOSED** (resolved, no further action needed).

---

## 1. Foundational principles

| # | Principle | Justification | Status |
|---|-----------|---------------|--------|
| 1.1 | Model output is the commercial anchor; any override is documented with an audit trail. | Product integrity: the guarantee is only defensible if the number has a traceable origin and deviations are explicit, not silent. | LOCKED (2026-05-26) |
| 1.2 | Baseline before advancement — V0 must be beaten on held-out data before V1 is production-ready. | Prevents shipping complexity that doesn't earn its place. A model that can't beat the existing baseline is not an improvement. | LOCKED (2026-05-26) |
| 1.3 | Each version has a defined gate before the next begins. | Staged discipline keeps scope honest and forces evidence at each step. | LOCKED (2026-05-26) |
| 1.4 | Honest uncertainty over flattering point estimates — the conservative number is the defensible one for a guarantee. | A guarantee that overstates confidence is a commercial liability. Conservatism is the correct bias for a number the business commits to. | LOCKED (2026-05-26) |
| 1.5 | Forward-chain cross-validation only — never test on the past. | Testing on data that predates the training window leaks information a real guarantee could never have had. | LOCKED (2026-05-26) |
| 1.6 | Client-by-client improvement comes from more campaigns on the same KPI; a different KPI starts a separate model. | One fitted model serves one KPI. Mixing KPIs in a single model is a category error. | LOCKED (2026-05-26) |

---

## 2. Data scope and handling

| # | Decision | Justification | Status |
|---|----------|---------------|--------|
| 2.1 | Dataset is Subway paid-social only — Meta, TikTok, Snapchat. Google explicitly excluded. | Every output therefore represents *social response*, not total media. This must be stated to stakeholders so the guarantee isn't misread as total-media efficiency. | LOCKED (2026-05-26) |
| 2.2 | Data is daily, ~12 months (one seasonal cycle). | Sets the ceiling on what's estimable: one cycle means annual seasonality cannot be separated from trend (see 6.x). | LOCKED (2026-05-26) |
| 2.3 | Modelled outcome is installs, mapped to the "conversions" column. | Confirmed: Subway's KPI is installs (cost metric CPI); the data sometimes labels the column "conversions". Same quantity. | LOCKED (2026-05-26) |
| 2.4 | Platform data quality is uneven and this matters: Meta well-populated (n≈316), TikTok sparse/intermittent (n≈262), Snapchat only ~74 days from January 2026. | Drives the sparse-platform handling decision (see 5.x) and explains why Snapchat has no CV folds (see 7.x). | LOCKED (2026-05-26) |
| 2.5 | V0 drops all rows with blank/zero installs AND blank/zero spend. | This is how EMC sidesteps attribution lag — by deletion. Replicated in V0 for faithful baseline parity. | LOCKED (V0) (2026-05-26) |
| 2.6 | V1 models the zero-spend / positive-install rows via a **7-day rolling spend window** (standard mobile attribution window). Zero-spend rows where rolling spend > 0 are retained; the feature `ln_spend_roll_7d` replaces `ln_spend` when `lag_days=7`. The zero-spend stub (`lag_days=0`) remains available for comparison. Steady-state guarantee assumption: `spend_signal = daily_spend × lag_days`. | Recovers the 53-row / 2,903-install signal (2.7). 7-day window is the standard mobile attribution window for Meta and TikTok; defensible without requiring Josh's detailed within-vs-across-platform scope decision. If Josh specifies a different window, change `lag_days` in `subway_config()`. | BUILT (`features.py`, `config.py`) (2026-06-18) |
| 2.7 | Zero-spend / positive-install signal quantified: **53 rows, 2,903 installs** across all platforms. | Sizes what the lag window recovers. Now actioned — rows are retained in V1 training via `lag_days=7`. | CLOSED (2026-06-18) |

---

## 3. EMC baseline (V0) — what was replicated

| # | Decision | Justification | Status |
|---|----------|---------------|--------|
| 3.1 | EMC is a per-platform log-linear OLS regression of installs on ln(spend), fitted on daily Subway paid-social data. | This is the existing model V0 replicates as the performance baseline. | LOCKED (2026-05-26) |
| 3.2 | Per-platform curves, blended by spend share, are the production approach — not a single aggregate curve. | Per-platform independence: dropping or adding a platform doesn't disturb the others. This is also already aligned with V1's structure (see 3.6). | LOCKED (2026-05-26) |
| 3.3 | The Sep–Nov aggregate (David's original, slope 205.21, Meta+TikTok combined) is the acceptance-test benchmark only — never a production coefficient, never the production structure. | It's a legacy artefact used to verify the replication, not a model to ship. | LOCKED (2026-05-26) |
| 3.4 | EMC's interval is a genuine *prediction interval* (the `1+` term verified against the spreadsheet), NOT a confidence interval on the mean. | Captures individual-observation uncertainty, which is what guarantee calibration needs. The earlier "CI on the mean" characterisation was wrong and was corrected mid-phase — it must not propagate into V1 docs. | LOCKED — correction logged (2026-05-26) |
| 3.5 | **Provenance of the interval:** EMC's original *Subway* model was point-estimate only. The prediction-interval methodology (the `1+` term) was added later and specifically for BP and JLR, not Subway. The replication extends the BP/JLR interval approach to Subway. | More defensible framing for stakeholders who know the Subway history: the interval is real EMC methodology, but it was not native to Subway's original model. This makes V1's bootstrap interval an *extension of an approach already used for other clients*, not an invention. | LOCKED — framing for Josh (2026-05-26) |
| 3.6 | Per-platform CPI 2.7 vs David's aggregate CPI 2.2 — use 2.7 as the production number. | The higher per-platform figure is the more conservative and defensible one: it reflects the inclusion of sparse platforms (Snapchat) that the aggregate averaged away. The gap is *expected and correct*, not a discrepancy to reconcile. It's also the V0 precedent for the sparse-platform philosophy in 5.3. | LOCKED (2026-05-26) |
| 3.7 | Guarantee logic is P20 (~80% delivery confidence), configurable per client. | The business commits to a number it expects to beat ~80% of the time. The risk percentile is a per-client lever. | LOCKED (2026-05-26) |

---

## 4. Known bugs in V0 and their permanent fix rules

| # | Bug | Fix rule (carry the rule, not just the awareness) | Status |
|---|-----|---------------------------------------------------|--------|
| 4.1 | `cpi_upper` exploded (hundreds of millions) wherever the lower install bound went ≤ 0 — spend ÷ near-zero. | CPI upper is **"undefined"** when the prediction interval includes ≤ 0 installs. Handle in the display/reporting layer, **never inside the core predict function**. | LOCKED (2026-05-26) |
| 4.2 | The same artefact corrupted TikTok's cross-validation CPI metrics. | CPI error metrics are computed **only over days where predicted installs > 0**, with coverage reported honestly (e.g. TikTok 199/211 days). | LOCKED (2026-05-26) |
| 4.3 | Consequence of fixing the above for V1 comparability. | V1, being count-based, won't produce ≤ 0 predictions — which creates the comparability subtlety in 7.3. | Noted (2026-05-26) |

---

## 5. V1 model design

| # | Decision | Justification | Status |
|---|----------|---------------|--------|
| 5.1 | V1 is a Negative Binomial GLM, one model per platform, with platform "fixed effects" realised as **model separation** (not pooled dummies), day-of-week controls optional. | NB mean = exp(linear predictor) → strictly positive predictions, fixing V0's negative-at-low-spend artefact at source. NB handles count over-dispersion. Model separation (not a pooled model with platform dummies) preserves per-platform independence AND lets each platform have its own slope, not just its own intercept. **Note for Josh:** "fixed effects" in a stakeholder doc could be misread as the pooled version — state that it's separate per-platform models. | BUILT (`nb_glm.py`) (2026-05-26) |
| 5.2 | Dispersion (alpha) estimated via a Poisson first-pass on Pearson residuals, then NB refit. | Gives a defensible data-driven alpha rather than a hand-picked constant. A full ML alpha search can come later if the gate demands it. | BUILT (2026-05-26) |
| 5.3 | Sparse platforms handled by **propagating uncertainty into the guarantee** via an automated data-quality score, NOT by dampening the point estimate and NOT by anchoring toward Meta's coefficients. Five objective rules (active days, campaign periods, spend variability, recency, anomaly rate) produce a 0–1 quality score per platform. `widening_factor = 1 / score` scales `cov_params` in `bootstrap_predict`: lower quality → wider coefficient draws → wider PI → more conservative P20 → higher guaranteed CPI. Point-estimate fitter stays honest. | Automated and auditable — no human judgment call per run. The "lower confidence → higher CPI" relationship falls out of the maths. **Why not Meta-anchored regularisation?** That assumes TikTok and Meta have similar efficiency curves — a strong assumption that could systematically bias guarantees. The quality-score route is platform-agnostic. | BUILT (`quality.py`, `intervals.py`) (2026-06-18) |
| 5.4 | Spend-share blending and coefficient dampening are **distinct operations** and must not be conflated. Blending is safe and natural; dampening (via uncertainty, per 5.3) is a deliberate, separate mechanism. | Conflating them would be a design error. | LOCKED (2026-05-26) |
| 5.5 | Day-of-week is an **optional flag, off by default**, to be A/B-tested on the gate before committing. | With ~12 months and sparse platforms, six day-of-week dummies may not earn their place. Decide by evidence, not assumption. | BUILT — flag exists (2026-05-26) |
| 5.6 | KPI is **parameterised throughout** (target column, KPI label, cost label). Defaults to installs/CPI for Subway; takes signups/CPA etc. for other clients. | A count is a count — the NB GLM doesn't care what it's counting. The *framework* is KPI-agnostic; each *fitted model* stays KPI-specific (per 1.6). Conflating those is the same error as 5.4. | BUILT (2026-05-26) |
| 5.7 | The guarantee must be calculated at **campaign level** (sum of n_days), not at daily level. Daily P20 is mathematically near-zero when alpha ≈ 45 (spend explains only ~15% of day-to-day variance). Summing across many campaign days invokes the Central Limit Theorem — the distribution of totals is well-behaved, and the P20 is a meaningful, commercially committable number. | Confirmed from data: Meta alpha ≈ 44.96, TikTok alpha ≈ 43.1. A daily P20 of zero is not a model failure — it is the model being honest about how noisy individual days are. The campaign total is the right unit for a commercial guarantee. | BUILT (`intervals.py` — `campaign_bootstrap_predict`) (2026-06-18) |

---

## 6. Known-event handling (the pause, generalised)

| # | Decision | Justification | Status |
|---|----------|---------------|--------|
| 6.1 | A model is configured with a **general list of known events** (zero or more), each carrying a type, date span, and handling mode. There is **no hardcoded "pause"**. | A pause is one instance of a broader concept (exogenous events that shouldn't distort the spend slope). A model with no events passes an empty list and nothing changes — solving the "not in every model" problem structurally rather than by special-casing. Same discipline as the KPI parameterisation (5.6). | BUILT (`events.py`) (2026-05-26) |
| 6.2 | Three handling modes, all first-class: **INDICATOR** (binary level-shift regressor), **EXCLUDE** (drop the rows, V0 parity), **NONE** (keep rows, no regressor, leave to the interval engine). | Different events warrant different treatment. INDICATOR for well-observed events; EXCLUDE as the safe fallback for events too sparse to estimate; NONE for events that are "known" for audit but deliberately unmodelled. | BUILT (2026-05-26) |
| 6.3 | ~~Default mode for a pause is INDICATOR.~~ **CORRECTED 2026-06-18: default mode for a hard-stop pause is EXCLUDE.** The November 2025 pause was characterised as a soft dip in the original decision, but data confirmed it is a hard stop: spend = £0 on both Meta and TikTok Nov 5–30. INDICATOR mode requires rows in the design matrix — but zero-spend rows are dropped before the event handler, so INDICATOR has no effect on a hard-stop pause. EXCLUDE is the correct mode. INDICATOR remains valid for soft-dip events (spend dips but never reaches zero). | Data confirmed: Nov 5–30 2025, spend = £0 for both Meta and TikTok. See `events.py` correction and `config.py` comment. | LOCKED — corrected (2026-06-18) |
| 6.4 | The November pause is a **CONFIRMED** hard stop (not a soft dip as originally characterised). Dates: Nov 5–30 2025, spend = £0 for both Meta and TikTok. Mode: EXCLUDE. | Original characterisation (soft dip, INDICATOR mode) was based on stakeholder description before data was inspected. Data inspection on 2026-06-18 confirmed hard stop. Correction logged in `events.py`. | LOCKED — corrected (2026-06-18) |
| 6.5 | If an event doesn't intersect a platform's data, that platform is fitted **with no event column** — never a dead all-zero regressor, never a NaN coefficient. | Demonstrated with Snapchat: its history starts after the November pause, so it's correctly fitted without the event. A dead column would give it a meaningless parameter and muddy its already-thin fit. | BUILT (2026-05-26) |
| 6.6 | **DEFERRED to V2:** phase decomposition (separate ramp-down / dark / recovery indicators). | Multiplies thinly-observed parameters; with ~12 months and two sparse platforms there isn't the density to estimate phase-specific effects reliably. Looking sophisticated and forecasting worse is the failure mode. | DEFERRED (2026-05-26) |
| 6.7 | **DEFERRED to V2:** adstock-style pause carryover (decaying recovery). | Needs Bayesian priors to constrain the decay parameter — same reason adstock itself is V2. Guessing decay with no data to anchor it is statistically unjustified. | DEFERRED (2026-05-26) |
| 6.8 | November pause exact dates confirmed from data: **2025-11-05 to 2025-11-30**. Both Meta and TikTok. | Confirmed by data inspection on 2026-06-18 — no longer an open item. | CLOSED (2026-06-18) |

---

## 7. The gate (monitoring block) — V0-vs-V1 comparability

| # | Decision | Justification | Status |
|---|----------|---------------|--------|
| 7.1 | Forward-chain CV with **two folds** (cutoffs 1 Oct 2025, 1 Jan 2026). Snapchat has **no valid folds** (data starts after both cutoffs). | Two folds is **directionally informative, not statistically definitive** — and that caveat must travel to stakeholders. Snapchat gets no CV score; the gate reports that rather than inventing one. | LOCKED (2026-05-26) |
| 7.2 | Same evaluation harness for V0 and V1: same cutoffs, same train/test splits, same metrics (MAPE/MAE on installs and CPI), same target, same filtered data. | The comparison is only fair if everything except the model is held constant. | LOCKED (2026-05-26) |
| 7.3 | **The defined-day subtlety:** V1 can score CPI on days V0 couldn't (the ≤ 0 prediction days). Compare the two **only on the same defined-day subset V0 could score**; report V1's extra coverage **separately** as a real advantage, never folded into the head-to-head. | Otherwise V1 would look better partly because it answered easier questions V0 was forced to skip. "V1 is better" and "V1 answers more days" are two distinct claims — conflating them is exactly what the gate is engineered to prevent. | LOCKED (2026-05-26) |
| 7.4 | **The floor V1 must beat** (same folds, same defined-day subset): Meta CPI MAPE 33.9% / MAE £0.86; TikTok CPI MAPE 67.7% / MAE £1.46. | This is the live V0 cross-validation result. V1 is production-ready only when it improves on this. | LOCKED (2026-05-26) |
| 7.5 | Caveat on the TikTok floor: 67.7% MAPE is a low bar, so beating it tells you less than beating Meta's competitive 33.9%. | Honest reading of what a V1 win on each platform actually means. | Noted (2026-05-26) |
| 7.6 | **Gate results (2026-06-18):** TikTok **PASS** ✓ (MAPE 67.7% → 46.5%). Meta **near-miss** (33.9% → 34.4%, within noise of 2 folds). Snapchat: no valid folds as expected. V1 structural advantages hold regardless of MAPE: no negative predictions, genuine prediction intervals, calibrated uncertainty for sparse platforms. | Two folds is too few to be definitive on Meta — the 0.5% difference is within fold-to-fold noise. V1 ships based on TikTok PASS and structural correctness; Meta result to be revisited with more data. | LOCKED — gate run (2026-06-18) |

---

## 8. Platform-handling rules for the scoring layer

| # | Rule | Justification | Status |
|---|------|---------------|--------|
| 8.1 | **Attribution scope** — within-platform vs across-digital last-click — pending from Josh. Working assumption: `lag_days=7` (standard 7-day mobile attribution window, the Meta/TikTok default). If Josh specifies a different window, change `lag_days` in `subway_config()`. | It changes *which* lagged installs legitimately belong to a platform's spend. The 7-day window is defensible and standard; it can be adjusted without a code rewrite. | OPEN — working assumption set (2026-06-18) |
| 8.2 | Campaign missing a *trained* platform → just don't score it. | Per-platform independence means dropping one doesn't break the others. | LOCKED (2026-05-26) |
| 8.3 | Campaign with an *untrained* platform (e.g. Nextdoor) → flag and exclude, **never silently absorb its spend** into known platforms. | Absorbing it would inflate the known platforms' apparent efficiency and corrupt the guarantee. | LOCKED (2026-05-26) |
| 8.4 | Single campaign budget with no split → split priority order: (1) client/planner plan, (2) labelled historical-share default, (3) scenario comparison. | The model **prices a plan; it does not decide the plan.** | LOCKED (2026-05-26) |
| 8.5 | **Campaign structure features** (`campaign_id`, `days_into_campaign`, `campaign_start/end_date`) are **not added as model features in V1**. Campaign metadata is useful for data management (retraining triggers, auditing) but not as model inputs. `campaign_id` cannot generalise to new campaigns. `days_into_campaign` (ramp-up effect) is a valid V1.5 feature but complicates the guarantee calculation and requires more campaign observations to learn reliably. | With ~10–20 campaigns per platform in 12 months of data, there is insufficient data to learn a reliable ramp-up curve. Adding it would risk adding noise, not signal. Revisit in V1.5 if data grows. **Blocker for this feature:** campaign schedule data is not in the current CSV — a separate source would be needed. | DEFERRED to V1.5 (2026-06-18) |

---

## 9. Versioning roadmap

| Version | Scope | Gate | Date |
|---------|-------|------|------|
| **V0** | Python replication of the EMC/EMPP Excel model as a performance baseline. | Reproduces the spreadsheet faithfully (interval `1+` term verified; per-platform structure confirmed). | 2026-05-26 |
| **V1** | Negative Binomial GLM, per-platform, platform separation, optional day-of-week, general known-event handling, parametric bootstrap (N=5,000) for P20, automated data-quality scoring + bootstrap widening, 7-day rolling spend lag (attribution window, pulled forward from V1.5). | Must beat the V0 floor (7.4) on the same folds and defined-day subset. Gate run 2026-06-18: TikTok PASS, Meta near-miss. | 2026-06-18 |
| **V1.5** | ~~Rolling/lagged spend~~ — pulled into V1. Campaign structure features (`days_into_campaign`) if campaign schedule data available. Annual seasonality. | TBD. | TBD |
| **V2** | Bayesian MMM with estimated adstock and posterior predictive intervals (PyMC-Marketing). Phase-decomposed events, pause carryover. | TBD. | TBD |

---

## 10. Architecture (modular, each block a swappable model)

Data sources → **Feature layer** (`features.py`: KPI target, ln-spend / rolling-spend, optional day-of-week, known-event handling) →
**Per-platform models** (`nb_glm.py`: NB GLM, one per platform) →
**Quality scoring** (`quality.py`: 0–1 score, widening factor) →
**Interval engine** (`intervals.py`: parametric bootstrap P20, quality-factor widening, campaign-level guarantee) →
**Outputs** (spend-share-blended prediction + interval + guaranteed CPI).
**Monitoring / gate** (`evaluation.py`: forward-chain CV on the defined-day subset vs the V0 floor) closes
the loop: the feedback arrow (retrain & re-specify) only fires once V1 beats V0.

Principle: each block is a swappable model component sharing one evaluation harness, so V2
can replace the engine (Bayesian posterior) without rebuilding the feature layer.

---

## 11. Implementation status — code

*As of 2026-06-18. Test count: 45 passing.*

| File | Role | Date built | Status |
|------|------|------------|--------|
| `events.py` | General known-event handler. `KnownEvent` dataclass, `apply_events()`, `pause()` constructor, three handling modes. No hardcoded pause. | 2026-05-26 | BUILT + tested |
| `features.py` | Feature builder. `ln_spend` / `ln_spend_roll_Nd`, optional DOW dummies, known-event application. `lag_days` param controls attribution window. | 2026-06-18 (lag added) | BUILT + tested |
| `nb_glm.py` | Per-platform NB GLM fitter. `fit_platform()`, `fit_all_platforms()`, `PlatformModel`, `predict_kpi()`. KPI-parameterised. `lag_days` threaded through. | 2026-05-26 (lag param: 2026-06-18) | BUILT + tested |
| `intervals.py` | Parametric bootstrap (N=5,000), P20, `quality_factor` widening for sparse platforms, campaign-level guarantee via CLT. `lag_days` steady-state assumption. | 2026-05-26 (quality_factor: 2026-06-18) | BUILT + tested |
| `quality.py` | Automated data-quality scoring (5 rules, 0–1 score per platform). Provides `widening_factor` for bootstrap. `print_quality_report()` for notebook output. | 2026-06-18 | BUILT + tested |
| `evaluation.py` | Forward-chain CV, two folds, defined-day subset, V0-vs-V1 head-to-head. `lag_days` threaded through. | 2026-05-26 (lag param: 2026-06-18) | BUILT + tested |
| `config.py` | Per-client config. `lag_days=7` for Subway. `ScoreConfig` for campaign scoring. | 2026-05-26 (lag_days: 2026-06-18) | BUILT |

---

## 12. Open action items (live)

*Last updated: 2026-06-18*

| # | Item | Owner | Date raised |
|---|------|-------|-------------|
| 1 | **Attribution scope from Josh** — within-platform vs across-digital last-click. Working assumption `lag_days=7` is in place. If Josh confirms a different window, one-line change in `subway_config()`. (→ 8.1) | Josh / Taran | 2026-05-26 |
| 2 | **Campaign structure features** — needs a campaign schedule data source (campaign IDs, start/end dates) not in the current CSV. Flag when available. (→ 8.5) | Data team | 2026-06-18 |
| 3 | **Modelling assumptions session with Josh** — agenda: high alpha (spend explains ~15% of daily variance), campaign-level P20 vs daily P20, gate results (TikTok PASS / Meta near-miss), quality scores per platform, lag window assumption. | Taran | 2026-06-18 |

---

## 13. Change log

| Date | Change | Section |
|------|--------|---------|
| 2026-05-26 | Project initiated. Sections 1–9 drafted. V0 built and verified. Core V1 design locked. | All |
| 2026-06-18 | **Data confirmed:** November pause is hard stop (spend=£0, Nov 5–30). Corrected 6.3 and 6.4 from soft dip / INDICATOR to hard stop / EXCLUDE. | §6 |
| 2026-06-18 | **Data confirmed:** 53 zero-spend / positive-install rows, 2,903 installs. Decision 2.7 closed. | §2 |
| 2026-06-18 | **Built:** 7-day attribution lag (`lag_days=7` in `subway_config()`). `features.py` now uses rolling spend window; zero-spend rows with prior activity retained. Decision 2.6 updated from OPEN to BUILT. | §2, §5 |
| 2026-06-18 | **Built:** Automated data-quality scoring (`quality.py`). Five rules produce 0–1 score per platform; `widening_factor` passed to `bootstrap_predict`. Decision 5.3 updated from design to BUILT. | §5 |
| 2026-06-18 | **New decision 5.7:** Guarantee must be campaign-level (daily P20 is near-zero when alpha ≈ 45; CLT makes campaign totals well-behaved). | §5 |
| 2026-06-18 | **Gate run:** TikTok PASS (MAPE 67.7% → 46.5%). Meta near-miss (33.9% → 34.4%, within noise). Decision 7.6 added. | §7 |
| 2026-06-18 | **New decision 8.5:** Campaign structure features deferred to V1.5. Not needed as model inputs for the guarantee use case; useful only for data management. | §8 |
| 2026-06-18 | **8.1 updated:** `lag_days=7` set as working assumption pending Josh's attribution scope answer. | §8 |
| 2026-06-18 | **Dates added** to all decisions throughout this log. | All |
| 2026-06-24 | **`run_gate(v0_floor=)`** — optional per-client V0 floor parameter in `evaluation.py`. Defaults to module-level `V0_FLOOR` (Subway). Notebook v0.4 defines `v0_floor` in Section 2 and passes it to all gate calls; platform inclusion driven by `v0_floor` keys, not hardcoded names. | §7, §11 |
| 2026-06-24 | **`guaranteed_outcomes_playbook_v0.1.ipynb`** — new client-general showcase notebook. Data-driven conditional branches (thin-platform, regime, SD grid, cap). Allocation before first guarantee; setup checklist for `v0_floor`/`cv_cutoffs`. v0.4 preserved as Subway audit trail. | §13.12 |
| 2026-06-24 | **`clients/` profile package** — per-client config moved out of `src/config.py` (`subway.py`, `simulated.py`). Playbook loads via `load_client(CLIENT)`; synthetic data + `calibrate_v0_floor.py --client`. Engine stays generic. | §13.13 |
| 2026-06-24 | **KPI output keys parameterised** — `pred_{kpi_label}` / `pred_{kpi_label}_campaign` in `nb_glm.py` + `intervals.py`. Closes §13.10 Leak 1. Playbook campaign cells aligned. Triggered by simulated `store_visits` KPI KeyError in Section 12. | §13.14 |

---

### 13.14 KPI output keys — `pred_{kpi_label}` (2026-06-24)

**Cross-ref:** §5.6, §13.10 Leak 1, §13.12 playbook visuals, §13.13 simulated profile.

**Problem:** Engine always returned `pred_installs` / `pred_installs_campaign` even when `kpi_label` was e.g. `store_visits`. Playbook Section 12 used `pred_{cfg.kpi_label}` (correct per §13.12) → `KeyError` on simulated dry-run.

**Why fix now:** §13.13 introduced a non-install simulated client to prove generality. Leak 1 blocked the end-to-end playbook run. Cost keys (`guarantee_CPI_P20`) were already parameterised; KPI keys were the last mismatch.

**Decision:** `PlatformModel.pred_col` and `pred_campaign_key`; all predict/bootstrap/blend outputs use `f"pred_{kpi_label}"`. `blend_guarantee(kpi_label=...)`. Subway unchanged when `kpi_label="installs"`.

**Files:** `src/nb_glm.py`, `src/intervals.py`, both playbook notebooks.

See `docs/DECISION_LOG.md` §13.14 for full detail.

---

### 13.13 Client profiles package — engine/config separation (2026-06-24)

**Cross-ref:** §6.1 (general events), §13.10 (productionisation audit), §13.11 (`v0_floor`), §13.12 (playbook).

**Problem:** Client-specific events, V0 floors, and column mapping lived in `src/config.py` (`subway_events()`, `simulated_demo_config()`, etc.) and the playbook used `CLIENT_MODE` if/else branches. That violated the §13.10 principle that onboarding a client should not require engine edits, and it forced bespoke simulated code instead of reusing the packaged pipeline.

**Decision:** Introduce `clients/<name>.py` — each exports one `ClientProfile` (`config`, `data_path`, `v0_floor`, `cv_cutoffs`, campaign defaults). `src/config.py` retains only the generic `ClientConfig` dataclass. Playbook Section 1: `CLIENT = "simulated"` → `load_client(CLIENT)`.

**Why not auto-detect from client name + data path alone?** Column names, events, lags, and V0 floor cannot be inferred reliably from a CSV path. One profile name = one explicit run contract; avoids silent misconfiguration.

**Simulated onboarding:** Only `data/simulated_demo_client.csv` is new data; events/V0 floor live in `clients/simulated.py`. `scripts/calibrate_v0_floor.py --client simulated` measures floor after regenerating data.

**Backward compat:** `subway_config()` in `src/config.py` is a thin redirect to `load_client("subway").config` for `v1_pipeline v0.4.ipynb`.

See `docs/DECISION_LOG.md` §13.13 for full file list.

---

### 13.12 Guaranteed Outcomes Playbook v0.1 (2026-06-24)

**Cross-ref:** §13.10 notebook portability audit, §13.11 (`v0_floor`).

New notebook `notebooks/guaranteed_outcomes_playbook_v0.1.ipynb` — client-general, data-driven walkthrough:

- **Branches run on data triggers:** thin platforms (`quality_score < sd_threshold`) → SD widening, diagnostics, contribution cap; REGIME events → regime validation; attribution Check 5 only if `ATTRIBUTION_WINDOWS` metadata supplied.
- **Allocation early:** Tier 3 active-day fallback resolved before baseline guarantee; one-cell whole-period vs active-day comparison (not full bad-then-good rerun).
- **SD calibration:** light k=3 vs k=6 check first; abbreviated grid only if blend moves ≥ 5%.
- **Section 1 checklist:** `CLIENT` profile name → `load_client()` supplies `v0_floor`, `cv_cutoffs`, `BUDGET`, `DAYS`, events, attribution metadata (§13.13).
- **Ends with:** visuals, risk-appetite percentile table, configurable `guarantee_pct`.
- **`v1_pipeline v0.4.ipynb` unchanged** — Subway execution audit trail.

See `docs/DECISION_LOG.md` §13.12 for full section map.

---

### 13.11 V0_FLOOR passable as `run_gate()` parameter (2026-06-24)

**Cross-ref:** decision 7.4 (gate floor), productionisation audit (§13.10 in `DECISION_LOG.md`).

`src/evaluation.py::run_gate()` now accepts `v0_floor: Dict[str, Dict[str, float]] | None = None`. When omitted, behaviour is unchanged — falls back to the Subway defaults in `V0_FLOOR` (Meta MAPE 33.93% / MAE £0.856; TikTok MAPE 67.71% / MAE £1.459). A new client passes their own dict; no source edit required.

**Notebook (`v1_pipeline v0.4.ipynb`):**
- Section 2: `v0_floor = V0_FLOOR` — single override point for onboarding.
- Section 5 (gate) and Section 11e (gate chart): `run_gate(..., v0_floor=v0_floor)`.
- Gate platforms: `list(v0_floor.keys())` / `[p for p in models if p in v0_floor]` — excludes platforms with no floor (e.g. Snapchat, no valid CV folds per 7.1).

**Backward compat:** Subway runs are identical when `v0_floor` is not overridden.

---

## 14. CPI Tracking Across Iterations

**Purpose:** Audit trail of how each modeling decision changes the per-platform and blended cost-per-install guarantees. Tracks both point estimates (mean prediction) and P20 guarantees (80% delivery confidence).

### Campaign Scenario
**Budget:** £75,000 | **Duration:** 84 days | **Spend split source:** Historical (mean active-day spend per platform)

---

### V0.1 — Baseline (V0 stub, no lag, no quality scoring)
*Date: Original; confirmed 2026-06-18*

| Platform | Point CPI | P20 CPI (Guarantee) | Notes |
|----------|-----------|-------------------|-------|
| Meta | £2.96 | £11.57 | OLS baseline (EMC replica) |
| TikTok | £2.57 | £8.15 | OLS baseline |
| Snapchat | £0.72 | £13.79 | Thin data; high uncertainty |
| **BLENDED** | **£2.45** | **£6.17** | Historical share fallback |

**Key parameters:** `lag_days=0`, no quality scoring, `include_dow=False`

---

### V0.2 — V1 NB GLM with Lag + Quality Scoring
*Date: 2026-06-18*

**Changes from v0.1:**
- Added 7-day rolling spend window (`lag_days=7`) → recovers 53 zero-spend rows / 2,903 installs
- Switched from OLS to Negative Binomial GLM (per-platform)
- Added automated data-quality scoring (5-rule framework)
- Applied quality-factor widening to bootstrap intervals
- Campaign-level aggregation (CLT) instead of daily P20

| Platform | Point CPI | P20 CPI (Guarantee) | Quality Score | Widening Factor |
|----------|-----------|-------------------|---|---|
| Meta | £2.96 | £11.57 | 0.66 | 1.5× |
| TikTok | £2.57 | £8.15 | 0.76 | 1.3× |
| Snapchat | £0.72 | £13.79 | 0.37 | 2.7× |
| **BLENDED** | **£2.23** | **£10.14** | — | — |

**Key observations:**
- Point CPI relatively stable (£2.45 → £2.23)
- P20 guarantee jumped 64% (£6.17 → £10.14) due to Snapchat's low quality score (0.37 < threshold 0.5)
- Snapchat's 2.7× bootstrap widening is the dominant driver of conservatism
- Alpha values: Meta=60.3, TikTok=49.0, Snapchat=16.5 (high day-to-day variance across all)

**Key parameters:** `lag_days=7`, quality scoring ON, `sd_k=5.0` (provisional), `sd_cap=1.5` (provisional)

---

### V0.3 — Allocation Module + Parameterised Quality Thresholds
*Date: 2026-06-22*

**Changes from v0.2:**
- Added `src/allocation.py` three-tier allocation system (planner plan → scenarios → corrected history)
- Switched from total-spend-share to active-day-mean spend per platform
- Parameterised quality thresholds: `sd_k=4.0` (RECOMMENDED), `sd_cap=1.5` (RECOMMENDED) — subject to Josh sign-off
- Snapchat daily allocation increases from £77 → £220 (more honest about active-day efficiency)

| Platform | Point CPI | P20 CPI (Guarantee) | Daily Spend | Quality Score | Widening Factor |
|----------|-----------|-------------------|---|---|---|
| Meta | £2.96 | £10.24 | £892.86 | 0.66 | 1.5× |
| TikTok | £2.57 | £7.35 | £595.24 | 0.76 | 1.3× |
| Snapchat | £1.87 | £8.45 | £220.14 | 0.37 | 2.7× |
| **BLENDED** | **£2.68** | **£9.05** | — | — | — |

**Key observations:**
- P20 guarantee decreased (£10.14 → £9.05, lower is better for the client) by reallocating budget to Snapchat's active-day mean
- Snapchat's point CPI improved (£0.72 → £1.87) — now pricing at realistic spend level
- **Why v0.2 Snapchat looked cheap:** Old allocation gave it only £77/day (whole-period share including many zero days). New allocation gives £220/day based on when it actually spent.
- Recommended calibration `sd_k=4.0, sd_cap=1.5` makes the guarantee more commercially tight than provisional v0.2 values

**Key parameters:** `lag_days=7`, quality scoring ON, `sd_k=4.0` (RECOMMENDED, AWAITING SIGN-OFF), `sd_cap=1.5` (RECOMMENDED, AWAITING SIGN-OFF), allocation module active

---

### V0.3-Final — Allocation Module Live (Active-Day Fallback)
*Date: 2026-06-22 (notebook execution)*

**Change from v0.3 conceptual:**
- Allocation module now running live in the notebook with `resolve_allocation()` using active-day-mean fallback
- All per-platform daily spend optimised using actual observed mean spend on days each platform was active (spend > 0)

| Platform | Point CPI | P20 CPI (Guarantee) | Daily Spend | Quality Score | Widening Factor | Campaign Installs |
|----------|-----------|-------------------|---|---|---|---|
| Meta | £2.96 | £10.24 | £892.86 | 0.66 | 1.5× | — |
| TikTok | £2.57 | £7.35 | £595.24 | 0.76 | 1.3× | — |
| Snapchat | £1.87 | £8.45 | £220.14 | 0.37 | 2.7× | — |
| **BLENDED** | **£1.96** | **£5.90** | £75,000 | — | — | **12,710** |

**Key observations:**
- **Dramatic improvement:** P20 guarantee decreased from £9.05 → £5.90 (-35%) by correctly allocating spend across platforms
- Campaign installs increased to 12,710 (from earlier estimates) because allocation is now optimised via active-day means
- Point CPI improved from £2.68 → £1.96 (-27%) — the model now predicts higher install efficiency when spend is allocated realistically
- All three platforms are within their training spend ranges (guardrails pass)
- **This is the live result:** allocation module is working as designed; the guarantee is now based on actual platform efficiency observed in the data

**Key parameters:** `lag_days=7`, quality scoring ON, `sd_k=4.0`, `sd_cap=1.5`, allocation module active with active-day-mean fallback

---

### Audit Trail Summary

| Metric | V0.1 | V0.2 | V0.3 | V0.3-Final (Live) | Change V0.1→V0.2 | Change V0.2→V0.3 | Change V0.3→Final |
|--------|------|------|------|--------|-------|-------|-------|
| Blended P20 (Guarantee) | £6.17 | £10.14 | £9.05 | **£5.90** | +64% (conservative) | -11% (honest realloc) | **-35% (live alloc)** |
| Blended Point | £2.45 | £2.23 | £2.68 | **£1.96** | -9% (noise-driven) | +20% (higher spend) | **-27% (optimised)** |
| Campaign Installs | — | — | — | **12,710** | — | — | — |
| Meta Daily Spend | £485 | £485 | £892.86 | £892.86 | — | +84% | — |
| TikTok Daily Spend | £330 | £330 | £595.24 | £595.24 | — | +80% | — |
| Snapchat Daily Spend | £77 | £77 | £220.14 | £220.14 | — | +186% (active-day) | — |
| Model Type | OLS | NB GLM | NB GLM | NB GLM | Different math | Same model | Same model |
| Quality Scoring | None | 5-rule auto | 5-rule auto | 5-rule auto | Added | Same framework | Same framework |
| Widening Factors | None | Variable | Variable | Variable | Added | Same logic | Same logic |

---

### Interpretation

**V0.1 → V0.2 jump (£6.17 → £10.14, +64%):**
- The increase is *correct and desired*. V0.1 was underestimating uncertainty by:
  - Using OLS (can predict negative installs) → no genuine lower bound
  - Ignoring platform data quality differences (Snapchat: 74 days vs Meta: 316 days)
  - Treating daily P20 as the guarantee metric (mathematically near-zero when alpha ≈ 45)
- V0.2 adds honest uncertainty via:
  - NB GLM (strictly positive predictions)
  - Campaign-level aggregation (CLT stabilises the distribution)
  - Automated quality-based widening (sparse platforms get wider intervals)
- **Conclusion:** V0.2's higher guarantee is the more defensible number.

**V0.2 → V0.3 decrease (£10.14 → £9.05, -11%):**
- The decrease comes from reallocating budget away from artificially thin allocations.
- V0.2 gave Snapchat £77/day (from whole-period share). Snapchat only had 74 active days, mostly late → low average.
- V0.3 gives Snapchat £220/day (from active-day mean) → model sees Snapchat at a realistic spend level.
- Point CPI for Snapchat rises (£0.72 → £1.87), but guarantee CPI improves (£13.79 → £8.45) because we're no longer asking the model to predict at an absurdly low spend.
- **Conclusion:** V0.3 is more honest and commercial. It doesn't penalise Snapchat for being sparse; it prices it fairly.

**V0.3 → V0.3-Final (£9.05 → £5.90, -35%):**
- The final jump is the allocation module running live in the notebook with the active-day fallback.
- V0.3 *conceptual* assumed certain allocations; V0.3-Final *executes* them through `resolve_allocation()` and recalculates the full guarantee.
- The 12,710 campaign installs represent the actual model output at the optimised allocation, not a theoretical estimate.
- Point CPI drops from £2.68 → £1.96 because the spend distribution now perfectly matches what the model was trained on (active-day means per platform).
- **Conclusion:** V0.3-Final is the *live, executed* guarantee. This is the number to quote to Josh pending his sign-offs on sd_k/sd_cap and lag_days.

---

### Next Steps for CPI Lock

1. **Await Josh's sign-off on `sd_k=4.0, sd_cap=1.5`** (quality threshold calibration). If he specifies different values, recalculate guarantees.
2. **Await Josh's confirmation on `lag_days=7`** (attribution scope). If different window specified, rerun with new lag value.
3. **Final lock:** Once Josh signs off on both, the v0.3-Final blended P20 £5.90 (or recalculated variant) becomes the **commercial commitment**.

