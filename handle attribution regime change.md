Paste into Claude Code. Read docs/DECISION_LOG.md first; do not re-litigate
settled choices. Do these THREE tasks IN ORDER — each depends on the previous.
Confirm the plan before editing if anything is ambiguous.

The order matters and is deliberate:


Fix the squaring bug — a clear defect, do first regardless of everything.
Handle the attribution-regime change — this changes Meta's predicted
installs and therefore how much interval-widening is even needed.
Calibrate the quality→width slope and cap against the rough commercial
ceiling — only meaningful AFTER 1 and 2, because both change its inputs.


Run them in this sequence in one session, logging each as you go.

================================================================================

TASK 1 — Fix the quality-score → interval-width mechanism (the squaring bug)

================================================================================

Background

The data-quality score (0–1 per platform) widens the bootstrap interval for thin
platforms: wider interval → more conservative P20 → higher guaranteed CPI
(decision 5.3, correct in spirit). The IMPLEMENTATION has two defects:


Units defect (squaring). The widening factor is applied to the COVARIANCE
(variance units). A factor meant to widen the standard deviation by X widens
the VARIANCE by X, i.e. the effective SD moves by X². For Snapchat an intended
~2.7× became an effective ~7.3× on the variance, collapsing its P20 from
~3,161 to ~470 installs and its guaranteed CPI from ~£2 to ~£13.79. The ~£10
swing is a units artefact, not a statement about the data.
Discontinuity defect (cliff). Widening kicks in at a hard threshold of
score 0.5. A platform at 0.51 is untouched; 0.49 is heavily widened. A 0.02
difference in an approximate score must not step-change the guarantee.


Do


Fix units (non-negotiable). Define sd_multiplier explicitly and apply
cov_widened = cov * sd_multiplier**2, so the STANDARD DEVIATIONS (and thus
interval half-widths) scale by exactly sd_multiplier. Add a comment stating
the units so this can never be misread again.
Replace the cliff with a capped linear slope:
sd_multiplier = min(cap, 1 + k * max(0, threshold - score))
Smooth and monotonic (lower score → never-smaller width). Expose threshold
(default 0.5), k (PROVISIONAL default 5), cap (PROVISIONAL default 1.5) as
config. NOTE: k and cap are placeholders here — TASK 3 calibrates them. Do not
tune them to a target in this task.


Validate

Re-run the guarantee section; report per-platform and blended BEFORE vs AFTER
(predicted installs, P20, guaranteed CPI). Confirm Snapchat's guaranteed CPI
drops from ~£13.79 to single digits and no platform's width exceeds the cap.

Log (dated 2026-06-22)

Record the units defect and fix (cov scaled by sd_multiplier²; Snapchat ~£13.79
→ single digits); the cliff→capped-slope change (smooth, monotonic, cap as risk
control); and that k/cap/threshold are PROVISIONAL pending Task 3. Note earlier
guarantee figures (e.g. v0.2 blended £10.14) are superseded. Cross-ref 5.3.

================================================================================

TASK 2 — Attribution-regime change (general step/regime event)

================================================================================

Scope clarification — TWO attribution issues, only ONE in scope


OS-level (Android vs iOS): PARKED. Assume all data is aggregated across
OS. The split isn't reliably present and may not be in future data. Build NO
OS-level handling. Nothing changes here.
Cross-period regime change: IN SCOPE. The measurement basis changed
between 2025 (EMC Scotland) and 2026 (Activation). Meta's attribution window
tightened in 2026 (~1-day click). A shorter window credits fewer installs for
the same spend, so Meta's 2026 installs are under-counted RELATIVE to 2025 —
a measurement artefact, not a performance change. A single Meta curve across
both periods misreads it as an efficiency drop.


Do — a GENERAL capability, not a Meta patch

Build a reusable STEP/REGIME event so it works for any future client/dataset
with a known-date measurement change. Meta's 2025→2026 break is the FIRST
INSTANCE, configured like any other, not hardcoded.

Extend the event mechanism (events.py) with a step/regime event type that
differs from the pause in two ways:


Persistent, not windowed. Indicator is 0 before the boundary and 1 for
ALL rows on/after it — it never returns to 0 (the pause does).
Forecast default = LATEST regime, not baseline. Forecasting forward means
forecasting INTO the post-boundary regime, so the step indicator defaults to
its post-boundary value (1), NOT 0 — the opposite of the pause. Make explicit.


Reuse sound parts of the existing event machinery; only persistence and forecast
default are new. Configure Meta's regime event at the 2025/2026 boundary
(confirm the exact date from the data; it should align with the source
handover). Only Meta is configured for now; capability stays general.

Guarantee on the GO-FORWARD regime. After the indicator absorbs the level
shift there are two levels (2025 long-window, 2026 tight-window). Compute the
guarantee with Meta's regime indicator set to its POST-boundary value, because
that matches how future campaigns are measured. Do NOT quote on the old or
blended level. Comment this in the guarantee code.

Assumption to surface. Indicator assumes the window change is mainly a LEVEL
effect with a largely unchanged SLOPE (this is why indicator was chosen over a
hard pre/post split, which would halve Meta's data and lose the shared slope).
After fitting, check whether Meta's slope is stable across the boundary; if the
slope ALSO moved materially, flag it — a split may then be warranted. Report the
finding; don't silently assume level-only is adequate.

Validate

Report Meta's regime-indicator coefficient and sign (confirm FEWER installs
post-boundary, consistent with the shorter window); Meta's slope before vs after
adding the indicator (confirm the slope didn't destabilise); the Meta guarantee
on the go-forward regime vs without regime handling (per-platform + blended:
installs / P20 / guaranteed CPI); and the slope-stability check.

Log (dated 2026-06-22)

Record: attribution has two layers — OS-level PARKED at aggregate, cross-period
regime IN SCOPE; the 2025→2026 change (EMC Scotland / Activation; Meta ~1-day in
2026) handled as a general step/regime event (persistent indicator, forecast
default = latest regime), Meta first instance; guarantee quoted on go-forward
regime and why; indicator-over-split as an ASSUMPTION with the slope check as its
test plus the finding. Note guarantee figures that change. Cross-ref 6.x and
1.6 / 3.5.

================================================================================

TASK 3 — Calibrate the slope and cap against the rough ceiling

================================================================================

Do this LAST, after Tasks 1 and 2 have changed the guarantee inputs. This is a
JUDGEMENT step — your job is to PRODUCE THE EVIDENCE AND A RECOMMENDATION for
sign-off, NOT to silently pick final values and move on. Do not tune the numbers
to force a particular guaranteed CPI.

Context

There is a rough commercial ceiling the guarantee should ideally land under —
not a hard target, a sanity bound. The point of calibration is a DEFENSIBLE
slope (k) and cap (cap) for the quality→width mechanism from Task 1, given
the now-corrected widths (Task 1) and the regime-adjusted Meta installs (Task 2).

Do


Sweep a small grid of k and cap values (e.g. k ∈ {3, 4, 5, 6}, cap ∈
{1.3, 1.5, 1.75, 2.0}). For each combination report the blended guaranteed CPI
and each platform's guaranteed CPI and P20.
Present the results as a table so the trade-off is visible: lower k/cap →
tighter guarantee but less conservative on thin platforms; higher → more
conservative but the guarantee drifts up.
Recommend a k and cap with a one-sentence justification each, and state where
the recommended setting lands the blended guaranteed CPI relative to the rough
ceiling. Explicitly note what the recommendation trades off (e.g. how hard
Snapchat is penalised).
Flag any remaining caveats: the calibration is conditional on the current data
and the parked OS-attribution assumption; if OS data later becomes available
the widths may need revisiting.


Do NOT


Do not hardcode the recommended values as final without flagging them as
AWAITING SIGN-OFF. Leave the provisional defaults in place and present the
recommendation separately for me to confirm.


Log (dated 2026-06-22)

Record the calibration grid run, the recommended k and cap with justification,
where it lands vs the rough ceiling, that it AWAITS SIGN-OFF (not yet final), and
the OS-attribution caveat. Cross-ref Task 1's entry and 5.3.

================================================================================

Overall scope guard

================================================================================
In scope: the three tasks above and their dated log entries. OUT of scope: any
OS-level (Android/iOS) handling, and the lag feature itself (the gate has been
re-run with correct values, so do not touch lag or the gate). If you find
yourself wanting to touch those, stop and flag it. Append dated log entries; do
not overwrite existing ones.