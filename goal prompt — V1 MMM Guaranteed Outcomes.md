goal prompt — V1 MMM Guaranteed Outcomes pipeline

Copy everything below the line into Claude Code's `/goal`. It is written to be
self-contained: it carries the decisions, the justifications, and the build
order so the agent doesn't re-derive or silently revisit settled choices.

---

Build the V1 Media Mix Modelling pipeline for the Advanced Social Guaranteed
Outcomes (GTO) product. The goal is a production-ready, commercially defensible
pipeline that turns planned media spend into a risk-adjusted performance
guarantee, where the model output is the commercial anchor and any override is
documented with an audit trail.

## How I want you to work

- **Engine in Python modules, notebook as the driver.** Put all modelling logic
  in importable, testable `.py` modules under `src/`. Use ONE Jupyter notebook
  (`notebooks/v1_pipeline.ipynb`) purely as a thin driver: import the modules,
  point at the data, run the pipeline, and render the plots and tables for
  visual QA and stakeholder review. Do NOT put model logic in the notebook —
  reproducibility and a clean audit trail are core to this product, and a
  monolithic notebook undermines both (out-of-order execution, hidden state,
  un-reviewable diffs). The notebook must run top-to-bottom cleanly.
- **Maintain a decision log.** Keep `docs/DECISION_LOG.md` up to date as you
  make or change decisions. For every non-trivial choice, record the decision,
  its justification, and its implementation status. I will ask to review it. If
  a decision changes, log the change and why — do not silently overwrite.
- **Write tests.** Each module gets unit tests. Verify behaviour on synthetic
  data where the ground truth is known, before touching real data.
- **Be honest over flattering.** If something can't be estimated reliably, say
  so and choose the conservative option. The defensible number wins.
- **Ask before assuming** on anything that materially shapes the design —
  especially the open items listed at the end.

## Confirmed facts (carry as given, don't re-litigate)

- Data: Subway paid-social only — Meta, TikTok, Snapchat. Google EXCLUDED, so
  outputs are *social response*, not total media. Daily, ~12 months (one cycle).
- Outcome: installs, in the "conversions" column. KPI = installs, cost = CPI.
- Data quality is uneven and matters: Meta well-populated (n≈316), TikTok
  sparse/intermittent (n≈262), Snapchat only ~74 days from Jan 2026.
- KPI must be PARAMETERISED (target column, KPI label, cost label) so the
  framework serves any client KPI (signups/CPA, leads/CPL...). But each fitted
  model is KPI-specific: a different KPI is a different model, not a retrain.

## Locked decisions (do not silently revisit)

- **Per-platform curves, one model per platform**, blended by spend share — NOT
  a single aggregate curve. Platform "fixed effects" are realised as model
  SEPARATION (each platform its own slope and intercept), not pooled dummies.
  Per-platform independence: dropping/adding a platform never disturbs others.
- **Negative Binomial GLM** (not Gaussian OLS): NB mean = exp(linear predictor)
  → strictly positive predictions, fixing V0's negative-at-low-spend artefact
  at source, and handling count over-dispersion. Estimate dispersion (alpha)
  via a Poisson first-pass on Pearson residuals, then NB refit.
- **ln(spend)** as the spend term (log-linear, matching EMC).
- **Guarantee logic is P20** (~80% delivery confidence), configurable per client.
- **Prediction interval, not CI on the mean.** EMC's interval (the `1+` term)
  is a genuine prediction interval. (Provenance: it was developed for BP/JLR,
  not Subway's original point-only model; V1's bootstrap extends that approach.)
- **Sparse platforms → propagate uncertainty into the guarantee, do NOT dampen
  the point estimate.** Wider interval on a thin platform → more conservative
  P20 → higher guaranteed CPI. This "lower confidence → higher CPI" falls out of
  the maths. The point-estimate fitter stays honest; ALL dampening lives in the
  interval engine. Spend-share blending and dampening are DISTINCT operations —
  never conflate them.
- **Day-of-week is optional, off by default** — A/B it on the gate, don't assume
  it helps (limited data, sparse platforms).

## Known-event handling (already designed — replicate this shape)

- A model is configured with a GENERAL list of known events (zero or more), each
  with a type, date span, and handling mode. There is NO hardcoded "pause". A
  model with no events passes an empty list and the design matrix is untouched.
- Three first-class handling modes: INDICATOR (binary level-shift regressor),
  EXCLUDE (drop the rows, V0 parity), NONE (keep rows, no regressor — leave to
  the interval engine). Default for a pause is INDICATOR.
- The November pause is CONFIRMED and observed as a SOFT dip (spend dips but
  doesn't stop) — the clean case for an indicator (ln(spend) carries spend
  response, indicator carries the residual level shift, no collinearity).
- If an event doesn't intersect a platform's data, fit that platform with NO
  event column — never a dead all-zero regressor (e.g. Snapchat vs a pre-history
  pause).
- DEFER to V2: phase decomposition (ramp/dark/recovery) and adstock-style pause
  carryover — both need data density or Bayesian priors V1 doesn't have.

## The gate (build this — it decides if V1 ships)

- Forward-chain CV ONLY (never test on the past). Two folds, cutoffs 1 Oct 2025
  and 1 Jan 2026. Snapchat has no valid folds — report that, don't invent one.
  Two folds is directionally informative, NOT definitive — carry that caveat.
- Same harness for V0 and V1: same cutoffs, splits, metrics (MAPE/MAE on installs
  and CPI), target, filtered data.
- **Defined-day subtlety:** V1 (count-based) can score CPI on days V0 couldn't
  (V0's ≤ 0 prediction days). Compare the two ONLY on the same defined-day subset
  V0 could score. Report V1's extra coverage SEPARATELY as a real advantage —
  never fold it into the head-to-head.
- **Floor V1 must beat** (same folds, same defined-day subset): Meta CPI MAPE
  33.9% / MAE £0.86; TikTok CPI MAPE 67.7% / MAE £1.46. V1 is production-ready
  only when it improves on this.

## Bug-fix rules to bake in

- CPI upper is "undefined" when the prediction interval includes ≤ 0 installs.
  Handle in the DISPLAY/REPORTING layer, never inside the core predict function.
- CPI error metrics computed only over days with predicted installs > 0, with
  coverage reported honestly (e.g. TikTok 199/211 days).

## Scoring-layer rules

- Campaign missing a trained platform → don't score it (independence).
- Campaign with an untrained platform (e.g. Nextdoor) → flag and exclude, NEVER
  silently absorb its spend into known platforms (inflates their apparent
  efficiency, corrupts the guarantee).
- Single budget, no split → priority: (1) client/planner plan, (2) labelled
  historical-share default, (3) scenario comparison. The model PRICES a plan;
  it does not DECIDE the plan.

## Build order

1. **Feature layer** (`src/events.py` + a feature-builder): KPI parameterisation,
   ln(spend), optional day-of-week, general known-event handling. Tests.
2. **Per-platform model** (`src/nb_glm.py`): NB GLM, model separation,
   dispersion estimation, `predict_kpi`. Tests on synthetic data with known
   ground truth.
3. **Interval engine** (`src/intervals.py`): parametric bootstrap (N=5,000)
   drawing coefficients from the fitted covariance AND NB observations at each
   draw → genuine prediction interval. P20 guarantee. This is where sparse-
   platform uncertainty propagation lives. Tests.
4. **Comparability harness / gate** (`src/evaluation.py`): forward-chain CV, two
   folds, defined-day subset, V0-vs-V1 head-to-head + separate coverage, against
   the floor above. Tests.
5. **Config / orchestration** (`src/config.py`): per-client config — KPI labels,
   events, platforms, percentile.
6. **Driver notebook** (`notebooks/v1_pipeline.ipynb`): assemble, run, visualise.

## Tech

Python, statsmodels (NB GLM), pandas, numpy, matplotlib. PyMC-Marketing is V2
only — do not introduce it now.

## Open items — ASK ME, don't assume

1. **Attribution scope** (within-platform vs across-digital last-click) — pending
   from Josh. Determines how V1 models the zero-spend/positive-install rows V0
   deleted. Until confirmed, keep V0's DELETION behaviour for those rows as a
   clearly-marked stub. This is the one genuine blocker for the FINAL build.
2. **Exact November pause dates** — start/end, not just the fact.
3. Early analysis worth running: **count the zero-spend/positive-install rows and
   their installs** — sizes what V1 recovers, informs the Josh conversation.

Start with the feature layer and the per-platform model. Confirm the build plan
with me before writing code if anything above is ambiguous.