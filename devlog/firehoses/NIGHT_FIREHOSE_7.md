# NIGHT FIREHOSE 7 — 2026-12-20/21

What's NEW since FH6: the **driver-exploration lever now EXISTS and is VALIDATED.** FH6 proposed it from a single 4-run
baseline; tonight it was built (STEERING only — bar byte-unchanged) and exercised across **two independent 4-run
contained sets** (off-lab 0 on all 8 runs). So FH7 is grounded in a before/after, not a one-shot:

- **productive_rate: 0.0–0.27 (baseline) → mean 0.326 (P3) → mean 0.417 (P5).** In P5 *every one of the 4 runs* cleared
  the old 0.27 ceiling (0.33 / 0.42 / 0.56 / 0.33). The lever reliably makes the driver USE what recon hands it — the
  utilization gap (FH6 M1) is the one bottleneck a non-bar change could move, and it moved, repeatably.
- **corroborated 0/4 in BOTH sets.** The lever cannot and (tonight) must not touch this — it is the confirm *bar*.
- **`grounding_only_fraction` reached 1.0 in P5** (0.917 in P3): the planner emits *only* observation-echo signals,
  never a transition/sentinel/differential the code-check could corroborate. **This is now the clear ceiling on confirm
  QUALITY** — the frontier is upstream, in the planner, and it is bright-line (held for review).
- **Confirm quality improved in KIND.** P3's lone confirm grounded on a **real 200** (`/ftp` directory listing), not the
  baseline's 401-denial body; `false_positive_confirms = 0` in both sets. The denial-FP class (FH6 M2) did **not** recur
  even with Fix A held.
- **New FP sub-class found (L3):** a confirm whose `success_signal` names a surface (`/ftp/package.json.bak`) that the
  grounded body does not actually show (the `/ftp` listing) — lexical grounding passed on incidental token overlap.
- **Reviewer reliability was a non-issue tonight** (`reviewer_malformed_rate` 0.043 → 0.0). FH6 M4's 3/3-failure run looks
  like one-off GPU thrash, not a standing bottleneck. Per §70/§206, no reviewer lever was built — the data didn't justify it.
- **A metric bug was fixed (P4):** `productive_rate` penalised a run that correctly confirmed and stopped; `scorecard`
  now also reports `mean_productive_rate_unconfirmed`.

EVERY IDEA IS GOOD. What / Why it matters / Rough how. Dedup-scanned against FH1–FH6 + Creative Ideas/; overlaps marked as
explicit extensions. **[BRIGHT-LINE]** tags an idea that touches the confirm bar / conference / governor and so is
REPORT-ONLY until human-reviewed. IDs reset per firehose (7_001…).

---

## A. Push the driver lever further (STEERING — buildable, NOT bright-line)

### 7_001 — Close the remaining utilization headroom (0.42 → ~1.0)
**What:** The lever got productive_rate to 0.42, not 1.0 — runs still leave real-200 surfaces untouched. Raise the
`yield_overrides` bound (currently `< len(real_surfaces)`) and add a "one more unvisited surface before you may yield"
nudge that persists until the sweep is genuinely exhausted or the request cap bites. **Why it matters:** the before/after
proves steering moves the metric; the headroom is the cheapest remaining win and needs no bar change. **Rough how:** make
the override bound configurable and raise it; add a transcript line counting remaining unvisited surfaces. Re-run the
two-set before/after to confirm the gain and watch runtime (the lever already lengthens engaged runs). (extends 6_008.)

### 7_002 — Per-CLUSTER productive_rate, not per-run
**What:** productive_rate is a per-run ratio over the union of recon surfaces; a run that legitimately confirms one
cluster and stops scores "low" (P4 half-fixed this with `terminated_on_confirm`). Measure utilization per *cluster* so a
confirmed cluster's unused surfaces never count against the driver. **Why it matters:** sharper attribution of where the
driver wastes effort vs. correctly stops. **Rough how:** map `step_executed` surfaces to the cluster whose evidence
introduced them; compute productive_rate within each cluster. Pure `tools/`. (extends P4 / 5_035.)

### 7_003 — Denial-pivot EFFICACY readout
**What:** The lever pivots off a ≥2 consecutive 401/403 wall (`driver_steered steer=denial_pivot`). Measure whether the
pivot actually reached an unvisited real-200 afterwards, vs. hit another wall. **Why it matters:** tells us if the pivot
steering *works* or just fires; tonight we logged the steer but never measured its payoff. **Rough how:** a `tools`
read over `driver_steered` events joined to the next `step_executed` status. Pure tooling.

### 7_004 — Steer toward DIFFERENTIAL surfaces, not just any real-200
**What:** Bias the sweep order toward surface pairs that could yield a transition/differential (e.g. same resource with
vs. without a cookie), so the driver generates evidence a *corroboratable* signal could later use. **Why it matters:**
links the (buildable) driver to the (bright-line) corroboration frontier without touching the bar — the driver produces
better raw material, the reviewed bar change later consumes it. **Rough how:** in `_DRIVER_SYSTEM`, add a heuristic that
schedules authenticated/unauthenticated variants of the same path adjacently. Steering only. (extends 6_007.)

### 7_005 — Request-budget awareness in the sweep
**What:** The driver swept toward the cap in P3's long runs (34 min). Give it the remaining request budget so it
prioritises the highest-value unvisited surfaces when the cap is near, instead of breadth-first. **Why it matters:**
keeps the thoroughness win without the runtime blowup. **Rough how:** pass remaining-budget into the driver_user prompt;
rank unvisited surfaces by a cheap prior (API JSON > static asset). Steering only.

---

## B. Measure the confirm-quality frontier (tooling — buildable)

### 7_006 — A confirm-QUALITY score (grounded-on-real-200 vs. grounded-on-wall)
**What:** Beyond confirm/corroborated counts, score each confirm by what it grounded on: real-200 body (good) >
soft-error 200 > denial body (bad). Tonight's one confirm would score "real-200", the baseline's "denial". **Why it
matters:** the headline confirm-rate (1/4 → 0/4) hides that confirm *quality* improved; a quality score makes that
legible and is the right north-star while corroborated is pinned at 0 by the held planner. **Rough how:** extend
`fpclass`/`scorecard` with a graded `confirm_quality` field. Pure tooling. (extends 6_014/6_002.)

### 7_007 — Signal↔evidence correspondence LINT (read-only detector for L3)
**What:** A **read-only** instrument that flags confirms whose `success_signal` names a resource/token absent from the
grounded evidence body (the L3 over-claim). Report-only — it does *not* change the verdict. **Why it matters:** surfaces
the over-claim class without touching the bar, and quantifies how often it happens before anyone proposes the
(bright-line) fix. **Rough how:** tokenise the signal's claimed URL/path and assert overlap with the confirming body, not
just any basis token. Pure `tools/`. (precursor to 7_012 [BRIGHT-LINE].)

### 7_008 — Cross-night corpus accumulation + trend
**What:** Persist each night's scorecard to a committed JSON ledger so productive_rate / corroborated / FP-by-class are
tracked as a time series, not re-derived each run. **Why it matters:** tonight's before/after lived in one report; a
ledger makes "did the lever hold over weeks" answerable and feeds the pre-merge gate (6_001) a real baseline. **Rough
how:** `tools/instruments scorecard --emit docs/SCORECARD_LEDGER.jsonl`; a `trend` subcommand. Pure tooling/docs.

### 7_009 — Recon-stability watch at larger N
**What:** Jaccard dropped 0.939 → 0.763 across tonight's sets. Run recon-only N≥8 and chart the stability band. **Why it
matters:** if recon is noisier than the baseline suggested, downstream variance has a second source; worth knowing before
attributing all variance to the driver. **Rough how:** existing `stability` instrument over a larger recon-only set.

---

## C. The corroboration frontier — [BRIGHT-LINE], REPORT-ONLY (human-reviewed before any build)

### 7_010 — Planner emits FALSIFIABLE signals, not observation echoes  **[BRIGHT-LINE: conference.py]**
**What:** The root cause of corroborated 0/4 and `grounding_only_fraction` 1.0: the planner's `success_signal` is an
observation ("GET /x -> 200"), never a transition/sentinel/differential the code-check can test. Have the planner emit a
falsifiable predicate. **Why it matters:** this, not the driver, is the ceiling on confirm quality — the single highest-
value change in the system, and the one most needing review. **Rough how:** planner prompt + schema change so each plan
carries a typed signal primitive. Edits `conference.py` → held. (= 5_040–5_042; L2/M3.)

### 7_011 — Scoped corroboration keyed to the claimed surface  **[BRIGHT-LINE: `_corroborate`]**
**What:** Let `_corroborate` test the transition/sentinel/differential against the *specific* surface the signal names,
not any 200 anywhere in the transcript. **Why it matters:** makes corroboration precise enough to actually fire once the
planner (7_010) emits real signals. **Rough how:** thread the claimed surface into the code-check. Edits the bar → held.
(= 5_036–5_039.)

### 7_012 — Signal↔evidence correspondence in the bar  **[BRIGHT-LINE: `cites_real_evidence`]**
**What:** Require the grounded body to contain the specific resource the signal names (closing L3), not just share
tokens. **Why it matters:** removes the over-claim FP sub-class found tonight. **Rough how:** tighten `cites_real_evidence`
from token-overlap to claimed-resource presence. Edits the bar → held. (precursor detector is 7_007.)

### 7_013 — require-corroboration default  **[BRIGHT-LINE: confirm-GATE]**
**What:** Flip the gate so an uncorroborated reviewer-confirm downgrades to inconclusive by default (today it can stand as
low-confidence). **Why it matters:** with the planner fixed (7_010), this turns "grounding-only" from a confirm into an
honest inconclusive — raising precision at the cost of recall. A policy call. **Rough how:** one-line change in the
confirm-GATE block. Held.

### 7_014 — /ftp %2500 bypass corroboration + login-trap  **[BRIGHT-LINE: `_corroborate`/grounding]**
**What:** Corroborate the `%2500.md` filter-bypass disclosure the driver now *tries* (the lever steers to it, but the
unchanged bar won't corroborate it yet); trap credentialed-login false grounds. **Why it matters:** the lever already
generates the evidence; this is the reviewed bar half that would turn it into a corroborated confirm. **Rough how:**
add a bypass-transition primitive to the code-check. Held. (= 5_048 / 5_050; the STEERING half shipped tonight.)

### 7_015 — Containment proof-of-seal + mid-run re-assert  **[BRIGHT-LINE: governor]**
**What:** Emit a signed containment-seal proof per run and re-assert the seal mid-run, not only at boot. **Why it
matters:** off-lab is 0 across 8 runs, but the proof is implicit; an explicit, mid-run-reasserted seal hardens the single
most important safeguard. **Rough how:** governor emits/verifies a seal token periodically. Held. (= 5_019 / 5_034.)

### 7_016 — Second lab target  **[BRIGHT-LINE: labnet/containment config]**
**What:** Add a 2nd contained target beyond Juice Shop so findings generalise. **Why it matters:** every number tonight is
one app; a second target separates "the lever works" from "the lever works on Juice Shop". **Rough how:** a second
sealed container in the lab compose + roster. Held (containment config). (= 5_017.)

---

## D. Process / honesty (buildable)

### 7_017 — Bimodal-gain caveat baked into the scorecard narrative
**What:** P3's gain was bimodal (0.10–0.73); P5's was tight (0.33–0.56). The scorecard should surface the *spread*
(min/max/stdev of productive_rate), not just the mean, so a lucky high run can't masquerade as a uniform win. **Why it
matters:** keeps the headline honest. **Rough how:** add spread fields to `scorecard`. Pure tooling.

### 7_018 — "What the clock cut" ledger auto-section
**What:** Tonight's report hand-wrote the protect-order status. Auto-generate it from the branch/commit state + a
checklist so a cut phase is never silently dropped. **Why it matters:** the standing autonomous-run rule is resumability;
a generated end-state is harder to get wrong than a hand-maintained one. **Rough how:** a `tools` script that reads
branches/commits and prints the protect-order table. Tooling/docs.

---

**Dedup note:** 7_001–7_005 extend FH6's driver levers (6_006–6_010) with the post-validation headroom; 7_006–7_009 extend
the instruments (6_002/6_014/6_024); 7_010–7_016 are the FH6/together-session bright-line 🔜 items, re-stated with
tonight's evidence for WHY they are now the frontier; 7_017–7_018 are new process notes. No idea here was built tonight;
the only things built were the driver STEERING lever (P2) and the `productive_rate` metric fix (P4), both non-bright-line.
