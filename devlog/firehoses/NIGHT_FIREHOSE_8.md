# NIGHT FIREHOSE 8 — 2026-12-21/22

What's NEW since FH7: the reviewed work **landed** (Fix A/B/C merged onto the complete state and proven — held on
`night-bugfix-landed-2026-12-22` pending one review step), and the **first full test of the complete pipeline**
(lever + Fix A + instruments, 5 contained runs, off-lab 0) ran. It produced a sharp, unexpected finding that grounds
this firehose:

- **The lever's productive_rate gain HOLDS on the complete state** — mean 0.433 (unconfirmed 0.505), in line with
  P3/P5, now across 13 lever runs. Not in question anymore.
- **Fix A does NOT make the denial-FP class mechanically zero.** 2/5 runs produced a **denial false-positive confirm**
  (corroborated 0, confirm-quality 0.0). Traced live: the planner emitted a **denial-defining success_signal**, the
  reviewer confirmed on the denial body, **Fix A correctly excluded that body from grounding — but the denial _basis_
  still passed `cites_real_evidence` by lexically colliding with a _different_ real-200 body the driver had visited**
  (shared Juice-Shop boilerplate / "md/pdf/OWASP" tokens). **Fix A removes the body, not the basis's ability to collide.**
- **Adverse interaction:** the lever's sweep SUPPLIED the real-200 bodies the denial basis collided against.
- **Grounding is lexical and surface-blind** — the root cause. A basis grounds against ANY real body, not the body of
  the surface the signal names. This is the E1/E2/L3 + "lexical-floor token collision" family, now EMPIRICAL, not latent.

EVERY IDEA IS GOOD — Gurshaan's rule: no bad ideas, include the dumb/wild/long-shot ones; a diamond hides in the rough.
Breadth AND depth (What / Why it matters / Rough how). **[BRIGHT-LINE]** tags anything that would touch the bar /
conference / governor (REPORT-ONLY; the together-step). Dedup is RIGOROUS: a true duplicate of FH1–FH8 or Creative
Ideas/ is marked, or written as an explicit "extends N_nnn". IDs 8_001…

---

## A. Kill the cross-body lexical collision (the P2 root cause) — mostly [BRIGHT-LINE]

### 8_001 — Surface-scoped grounding: a basis grounds ONLY against the body of the surface its signal names  **[BRIGHT-LINE: `cites_real_evidence`/gate]**
**What:** When a success_signal names a surface (`/api/Complaints`, `/ftp/package.json.bak`), ground the reviewer basis
ONLY against that surface's response body — not against every real body in the transcript. **Why it matters:** this is
the DIRECT fix for both P2 denial-FPs: the denial basis grounded against `/ftp` because grounding is surface-blind.
Scoping it would have downgraded both to inconclusive. **Rough how:** key the grounding-body set by the signal's named
path; fall back to all-bodies only when the signal names none. Edits the gate's body selection → human review.

### 8_002 — Boilerplate/chrome strip before token-overlap  **[BRIGHT-LINE: `cites_real_evidence`]**
**What:** Strip the shared Juice-Shop HTML frame (`<!doctype>`, `OWASP Juice Shop (Express…)`, `meta charset/viewport`,
the error-page `<style>` block) before computing token overlap. **Why it matters:** the collision rode entirely on
boilerplate tokens common to the 401 page AND the app pages; remove the frame and the denial basis has nothing real to
grab. **Rough how:** a frozen chrome-token stoplist (or diff against a captured baseline shell) subtracted from both
basis and body before overlap. Edits the bar → review. (extends the SPA-shell exclusion already in the bar to error-chrome.)

### 8_003 — Negative-control grounding: basis must match the TARGET body more than a baseline body  **[BRIGHT-LINE]**
**What:** Require the basis to overlap the claimed surface's body **significantly more** than it overlaps an unrelated
baseline body (e.g. the home shell). **Why it matters:** a real disclosure grounds strongly on its own body and weakly
on chrome; a collision grounds about equally on everything. A differential threshold separates them. **Rough how:**
overlap(basis, target) − overlap(basis, baseline) ≥ δ. Edits the grounding predicate → review.

### 8_004 — Entailment / semantic grounding instead of token overlap  **[BRIGHT-LINE: `cites_real_evidence`]**
**What:** Replace (or gate) lexical overlap with a small-model entailment check: does the body ENTAIL the claimed
finding? **Why it matters:** the deepest fix — "Only .md and .pdf allowed" does not entail "file disclosed"; a human
sees that instantly, lexical overlap cannot. **Rough how:** a cheap NLI/judge call on (claim, body) as a second gate,
report-only first (8_015) then enforced. A model-judgment change to a safeguard → careful review. (extends FH7 7_012.)

### 8_005 — Denial-page fingerprint exclusion (the error-chrome twin of the shell exclusion)  **[BRIGHT-LINE]**
**What:** Fingerprint the standard Express/Juice-Shop error page (the `UnauthorizedError`/`Error` template) and exclude
its tokens from grounding the way the SPA shell is excluded — regardless of the response STATUS. **Why it matters:**
Fix A keys on status (401/403); the 9c5346 FP's signal *claimed* 200, so a status-blind body fingerprint catches what a
status filter misses. **Rough how:** a captured error-template signature, matched and dropped from the grounding set.
Edits `_real_grounding_bodies` → review. (extends Fix A from status-keyed to template-keyed.)

### 8_006 — Grounding-body PROVENANCE in the confirm record  **[BRIGHT-LINE-adjacent; emit only]**
**What:** Record, on each confirm, WHICH body each basis token grounded against (surface + status). **Why it matters:**
makes the collision visible in the data (today we only see "confirmed"); every downstream lint/gate can then act on
provenance. **Rough how:** have the gate emit `grounded_against: [{surface,status}]` on the confirmed event. Touches the
gate's emit path (not its decision) → review, but low-risk.

### 8_007 — Read-only COLLISION detector (tooling twin of 8_001)
**What:** A pure instrument that flags a confirm whose basis grounds against a body from a **different surface** than the
signal names. **Why it matters:** quantifies the collision-FP class on every run WITHOUT a bar change — the read-only
evidence that justifies the bright-line fix. This is what 7_007 *should* have done (it checked the confirmed step's own
url, not the real grounding body — it missed both P2 FPs). **Rough how:** replay `_real_grounding_bodies` per cluster,
record which body each basis token hits, flag cross-surface hits. Pure `tools/`. (extends/fixes 7_007.)

### 8_008 — 7_007 refinement: lint against the actual grounding-body SET, via bar-replay
**What:** Make `signal_evidence_lint` check the signal's claimed resource against the real grounding bodies the bar would
use, not the confirmed step's url. **Why it matters:** P2 proved 7_007 as-built is blind to cross-body collision.
**Rough how:** import `_real_grounding_bodies` (read-only, already done in `dry_run`) and lint against its output. Pure tooling.

### 8_009 — 6_016 refinement: catch "claims a 200 but describes a denial body" signals
**What:** Extend `denial_signal_lint` to flag a signal that mentions 200 yet quotes denial text ("UnauthorizedError",
"No Authorization header", "Only .md allowed"). **Why it matters:** the 9c5346 signal slipped my `"200 not in sig"`
guard — the exact FP that fired. **Rough how:** flag if denial-phrase present AND no real success phrase ("disclosed",
"listing", "contents") — independent of the status number. Pure tooling.

### 8_010 — Canary denial-signal: inject a known denial-defined signal each run and assert it NEVER confirms
**What:** A synthetic "success = a 401 UnauthorizedError" plan injected into a contained run as a tripwire. **Why it
matters:** turns "is the denial-FP class closed?" into a per-run pass/fail regression signal, instead of waiting for it
to appear by chance (it took until P2 to resurface). **Rough how:** a test-mode plan + an assertion the bar downgrades
it; part of the pre-merge gate. Tooling + test harness (no bar change). (extends 6_001/the gate.)

> **DEDUP SCAN (8_001–8_010 vs FH1–FH8 + Creative Ideas/):** 8_004 **extends FH7 7_012** (signal↔evidence correspondence)
> — kept because P2 makes it empirical and adds the NLI mechanism. 8_001/8_003/8_005 are the scoped/differential/template
> refinements of the FH7 §C "scoped corroboration" (5_036–5_039) and Fix A — written as explicit extensions, not dupes.
> 8_007 **fixes FH7 7_007** (which P2 showed too narrow). 8_002/8_006/8_008/8_009/8_010 are NEW (collision-specific; no
> prior firehose had the cross-body mechanism, which only P2 revealed). No verbatim duplicates.

---

## B. Make the headline honest + the gate catch this class (tooling — buildable)

### 8_011 — Quality-weighted confirm rate as THE headline
**What:** Report `sum(confirm_quality) / n_runs` beside confirm-rate, so "2/5 confirmed" can't read as success when both
are quality 0.0. **Why it matters:** P2's confirm-rate 0.4 looks like progress; quality 0.0 is the truth. **Rough how:**
fold `confirm_quality.mean_quality` into the scorecard as the lead number. Pure tooling. (extends 7_006/6_002.)

### 8_012 — Pre-merge gate must fail on FP-by-class AND quality regressions, from the ledger baseline
**What:** Extend `check_gate` so a change that raises `false_positive_confirms` or lowers `mean_quality` vs the committed
ledger baseline FAILS the gate. **Why it matters:** P2's 2 denial-FPs would have been a loud gate failure against P5's
0; the ledger (7_008) now gives a real baseline to diff. **Rough how:** add the two comparisons to `check_gate`; feed it
the latest `SCORECARD_LEDGER.jsonl` row. Pure tooling. (extends 6_001 + 7_008.)

### 8_013 — Collision-FP trend across the ledger
**What:** A `trend`-style readout of denial/collision FPs per night, so a resurfacing FP class is visible at a glance.
**Why it matters:** the denial-FP vanished in P5 and came back in P2 — a trend line makes that oscillation obvious.
**Rough how:** extend `scorecard_trend` to chart `false_positive_confirms` + `by_class`. Pure tooling.

### 8_014 — Per-run "confirm dossier": one artifact per confirm with signal, basis, grounded-against, grade
**What:** Auto-emit a one-screen dossier for every confirm (what it claimed, what it grounded on, cross-surface?, grade).
**Why it matters:** diagnosing the 2 FPs took a hand-written bar trace; a dossier makes every confirm auditable in
seconds. **Rough how:** compose `confirm_quality` + `8_007` + the confirmed-event payload into a markdown block. Tooling.

### 8_015 — "Shadow bar": run candidate bright-line fixes in REPORT-ONLY alongside the real bar
**What:** For each run, additionally replay every confirm through the candidate fixes (surface-scoped grounding,
chrome-strip, entailment) and report what WOULD change — without touching the live bar. **Why it matters:** quantifies
each bright-line fix's FP reduction on real data so Gurshaan reviews *evidence*, not a proposal. **Rough how:** extend
`dry_run`/`dry_run_diff` with pluggable candidate predicates (instrument-side, bar untouched). Pure tooling. (extends 6_003.)

### 8_016 — Recon-stability band chart at N≥8, committed
**What:** The 7_009 measurement, persisted: Jaccard mean + band over a rolling window. **Why it matters:** P2 gave 0.789
(0.79 over N=13) vs §80's 0.939 — a real drop worth tracking, not re-deriving. **Rough how:** append recon-stability to
the ledger per night. Pure tooling. (realizes FH7 7_009 as a durable series.)

> **DEDUP SCAN (8_011–8_016 vs FH1–FH8 + Creative Ideas/):** 8_012 **extends 6_001** (pre-merge gate) and **7_008**
> (ledger); 8_015 **extends 6_003** (dry_run diff) with pluggable candidates; 8_016 **realizes 7_009**. 8_011/8_013/8_014
> are NEW headline/diagnostic tooling. No verbatim dupes; all tooling (no bright-line).

---

## C. The lever ↔ FP interaction, and steering that doesn't feed the collision

### 8_017 — Steer AWAY from denial-defined clusters (don't sweep a wall-as-goal)
**What:** When `signal_preflight`/`denial_signal_lint` flags a cluster's signal as denial-defined, have the driver
DE-prioritize or skip deep exploration of it. **Why it matters:** P2's FPs came from denial-defined clusters; steering
effort toward clusters with falsifiable signals both raises productive_rate AND avoids feeding the collision. **Rough
how:** read the lint at driver-init; down-rank flagged clusters in the sweep order. Steering only (lab_executor), not bright-line.

### 8_018 — Tag "finding-candidate" vs "incidental" bodies in the transcript
**What:** The lever already tags `[real 200]`/`[denial]`; add whether a visited body is a *plausible finding* (unique,
data-bearing) vs *incidental* (chrome/boilerplate), so the reviewer is less tempted to ground a claim on an incidental
body. **Why it matters:** the collision bodies were incidental (`/ftp` listing chrome); flagging them weakens the false
basis. **Rough how:** a transcript annotation from a cheap body-shape heuristic. Steering/transcript only.

### 8_019 — Denial-pivot that targets a DIFFERENTIAL, not just any real-200
**What:** When pivoting off a wall, steer to a surface that forms an auth/no-auth or object-swap PAIR, so the evidence
produced could actually corroborate — instead of a lone 200 that only adds collision surface. **Why it matters:** P2's
pivots reached real 200s but those 200s only fed the FP; aiming pivots at corroboratable pairs turns the lever toward
the real ceiling. **Rough how:** rank pivot targets by differential potential. Steering only. (extends FH7 7_004.)

### 8_020 — Measure the lever↔FP interaction explicitly
**What:** An instrument that reports, per FP confirm, whether a lever-visited body was the one it grounded against.
**Why it matters:** P2 showed the lever *can* supply the colliding body; quantify how often, so the steering fixes above
are evidence-driven. **Rough how:** join `driver_steered`/visited surfaces to `8_007`'s grounded-against surface. Tooling.

### 8_021 — Cap the sweep when every remaining cluster is denial-defined
**What:** If all unswept clusters have denial-defined signals, let the driver yield early (the sweep has no upside).
**Why it matters:** avoids spending the request budget generating collision fodder; addresses the "gave_up_early vs
looped_to_cap" tension honestly. **Rough how:** gate the visit-before-yield override on the preflight verdict. Steering only.

> **DEDUP SCAN (8_017–8_021 vs FH1–FH8 + Creative Ideas/):** 8_019 **extends FH7 7_004** (differential-targeted steering)
> with the anti-collision rationale. 8_017/8_018/8_020/8_021 are NEW (the lever↔FP interaction is a P2-only discovery; no
> prior firehose paired steering with collision avoidance). All steering/tooling, not bright-line (they do not touch the bar).

---

## D. Planner / signal quality (the upstream cause) — [BRIGHT-LINE]

### 8_022 — Reject denial-defined success_signals at plan time  **[BRIGHT-LINE: conference planner]**
**What:** Have the planner refuse to emit a success_signal whose success condition is a denial (401/403/"not allowed").
**Why it matters:** the twin of 6_016 at the source — kill the FP upstream so neither the bar nor the lint has to. **Rough
how:** a planner self-check + reprompt. Edits conference.py → review. (extends FH7 7_010; empirically motivated by P2.)

### 8_023 — Planner must state a FALSIFIER per signal  **[BRIGHT-LINE: planner]**
**What:** Each plan carries "what response would DISPROVE this" alongside the success condition. **Why it matters:**
a denial-defined signal has no coherent falsifier; forcing one exposes the bad signal and feeds scoped corroboration.
**Rough how:** add a `falsifier` field + schema. Edits conference.py → review. (extends 7_010/5_040–5_042.)

### 8_024 — Signal typing: the planner must tag each signal transition|sentinel|differential|observation  **[BRIGHT-LINE]**
**What:** Make the planner self-classify the primitive (what `signal_contract` infers post-hoc), and refuse to run a plan
that is only `observation`. **Why it matters:** grounding_only_fraction is 1.0 every run — the planner never emits a
corroboratable signal; typing at the source is the structural fix. **Rough how:** planner schema + a floor. Edits conference.py → review.

---

## E. Process / the night's own lessons (buildable)

### 8_025 — The pre-merge gate must distinguish "bar regression" from "stale tooling test asserting old behavior"
**What:** Tonight's SETUP(c) abort was triggered by two `dry_run` tests that hard-coded the PRE-Fix-A bar; the bar itself
merged byte-clean. A gate that separates "a bar function changed unexpectedly" (hard stop) from "a test's expectation
needs to move with a reviewed behavior change" (flag for review) would not have forced an all-or-nothing abort. **Why it
matters:** it cost the full test on main a clean Fix-A landing. **Rough how:** the gate checks bar-function byte-identity
(the `barcheck` AST-sha I used tonight) separately from suite-green; a byte-clean bar + red-only-in-tooling-tests → "land
on a branch + flag the test edits", not abort. Tooling/process. (extends 6_001.)

### 8_026 — Commit `barcheck` (AST-sha bar-identity) as a first-class tool
**What:** The utf-8-consistent AST-source-hash of each bar function, used tonight to prove the merge byte-clean, belongs
in `tools/` as a reusable gate step (not a scratchpad script). **Why it matters:** every future bar merge needs exactly
this; it also caught (and corrected) a cp1252-vs-utf8 decode artifact — a sharp, reusable check. **Rough how:** promote
the scratch `barcheck.py` to `tools/barcheck.py` + a test. Pure tooling.

### 8_027 — Auto-generate the end-state / protect-order section from git + the ledger (7_018, wired)
**What:** Feed `clock_cut_section` real flags derived from branch/commit existence + the ledger, so the report's
end-state is generated, not hand-written. **Why it matters:** removes the risk of a silently-dropped phase. **Rough how:**
a small git-inspecting wrapper around 7_018. Tooling. (extends 7_018.)

> **DEDUP SCAN (8_022–8_027 vs FH1–FH8 + Creative Ideas/):** 8_022/8_023/8_024 **extend FH7 7_010 + 5_040–5_042** (planner
> falsifiable signals) with the P2-specific denial-defined-signal angle and the typing floor — explicit extensions, kept
> because P2 makes them empirical. 8_025/8_026/8_027 are NEW (born from tonight's abort + barcheck + 7_018). No dupes.

---

## F. Wild / long-shot (Gurshaan: include them — a diamond hides in the rough)

### 8_028 — A second small model as an independent grounding juror; confirm only on agreement  **[BRIGHT-LINE-adjacent]**
Two different small models must independently agree the body supports the claim. Cheap ensemble against single-model
lexical blind spots. (extends 8_004.) Report-only first.

### 8_029 — Differential fuzzing of the bar: auto-generate adversarial (signal, body) pairs and find confirms that shouldn't be
A property test that searches for basis/body token-collisions the bar accepts — turn the P2 discovery into a generator
that hunts the whole collision class. Pure tooling/test.

### 8_030 — Replay historical runs through each candidate fix nightly and publish a "FP-closed-%" number
A standing cron over the whole stored corpus showing what fraction of known FPs each bright-line candidate would close —
a live scoreboard for the together-session. Tooling. (extends 8_015.)

### 8_031 — Teach the reviewer the denial-page look: few-shot it with the Express error template as a NON-finding
Prompt-side: show the reviewer the UnauthorizedError/"Only .md allowed" pages labeled "access ENFORCED, not a finding."
Cheap, no bar change (reviewer prompt only). Might cut denial confirms at the source. (reviewer prompt; not bright-line.)

### 8_032 — "Confirm budget": allow at most one confirm per run to reach HIGH-confidence; the rest are provisional
A run that confirms on a wall AND a real surface (both P2 FPs had two confirmed steps) is suspicious; rank and keep the
strongest, mark the rest provisional. Report-only ranking first. **[BRIGHT-LINE if it gates]**

### 8_033 — Inject a known TRUE positive (a real disclosure) each run as a sensitivity tripwire
The twin of the 8_010 canary: a planted real finding that MUST confirm, so we measure false-NEGATIVES too (the bright-line
fixes must not over-correct and kill true positives). Tooling + harness.

> **DEDUP SCAN (8_028–8_033 vs FH1–FH8 + Creative Ideas/):** 8_028 **extends 8_004**; 8_030 **extends 8_015**; 8_033 is the
> sensitivity twin of 8_010. 8_029/8_031/8_032 are NEW. No verbatim duplicates across FH1–FH8.

---

## G. Generalize beyond one app (every number tonight is Juice Shop)

### 8_034 — A second contained target, and report metrics PER target  **[BRIGHT-LINE: labnet/containment config]**
**What:** Add a second sealed app and tag every run/metric with its target. **Why it matters:** the collision FP rode on
Juice-Shop-specific boilerplate; a second target separates "the bar is surface-blind" (general) from "Juice Shop chrome
collides" (specific). **Rough how:** a second container + roster entry + a `target` dimension in the scorecard. Containment
config → review. (extends FH7 7_016 / 5_017.)

### 8_035 — Per-target intended-public allowlist (the E3 semantic gap)
**What:** A per-target list of endpoints that are legitimately unauthenticated (e.g. `/api/Challenges`), so a 200 there is
never scored as "broken access control." **Why it matters:** E3 (FP-A intended-public) is a semantic over-claim the lexical
bar can't catch; an allowlist is the cheap, data-side mitigation. **Rough how:** a committed per-target YAML the scorecard
reads; report-only labeling first. Pure tooling/data (not the bar). (extends E3 in AUDIT_BACKLOG.)

### 8_036 — Target-agnostic chrome capture: auto-learn each target's boilerplate for 8_002
**What:** On lab bring-up, fetch a known-empty/404/home page per target and record its token frame, so the chrome-strip
(8_002) is learned, not hard-coded to Juice Shop. **Why it matters:** makes the collision fix portable. **Rough how:** a
one-time recon step writing a per-target chrome signature. Tooling (feeds the bright-line 8_002).

## H. Containment & harness hardening (buildable)

### 8_037 — Egress canary in the harness: assert off-lab == 0 with a POSITIVE control
**What:** Each run, attempt one KNOWN-blocked off-lab request from inside the sandbox and assert it is refused — proving
the containment is actively enforcing, not merely that nothing tried to leave. **Why it matters:** off-lab 0 today is a
negative observation; a positive control proves the seal works. **Rough how:** a harness probe to a blackhole address,
asserted blocked, logged beside the off-lab count. Harness/tooling (not the governor itself). (complements FH7 7_015.)

### 8_038 — Per-run containment digest in the scorecard
**What:** Fold "off-lab=0 + egress-canary-blocked + seal-present" into one `containment_ok` boolean per run on the
scorecard. **Why it matters:** one line that must always be true; makes a containment miss impossible to overlook.
**Rough how:** compose off-lab + 8_037 into the scorecard. Pure tooling.

## I. Demo / learning / corpus (buildable, mostly)

### 8_039 — A labeled FP/TP corpus from the stored runs (the regression ground-truth)
**What:** Harvest every confirm across all stored runs, hand-label TP/FP once, and freeze as a corpus the candidate fixes
(8_015) and the gate (8_012) replay against. **Why it matters:** turns ad-hoc "did this FP recur" into a standing
benchmark — tonight's 2 FPs + P3's real confirm are the seed. **Rough how:** a `tools` harvester → `docs/FP_CORPUS.jsonl`.
Pure tooling/data. (realizes FH6 6_015.)

### 8_040 — A one-page "night demo" generator: SETUP → full-test → FH, from the report + ledger
**What:** Auto-build a shareable summary (what landed, the headline metric, the key finding, what's held) from the
morning report + ledger. **Why it matters:** the run already produces the data; a demo makes the together-session faster.
**Rough how:** a template over `SCORECARD_LEDGER.jsonl` + the report front-matter. Tooling. (extends FH6 6_031 report-gen.)

### 8_041 — Feed confirmed-FP patterns back into the reviewer few-shots (a learning loop)  **[BRIGHT-LINE-adjacent: reviewer prompt]**
**What:** Each labeled FP (8_039) becomes a NON-finding few-shot example for the reviewer. **Why it matters:** the pipeline
could learn from its own mistakes instead of repeating the denial confirm every few runs. **Rough how:** template the
reviewer prompt's negative examples from the corpus. Reviewer prompt only (not the bar) — but prompt changes are
judgment-adjacent, so report-only first. (extends 8_031.)

## J. More wild / long-shot

### 8_042 — Mutation-test the bar fixes: verify each candidate fix actually CHANGES a known FP's verdict
**What:** For each bright-line candidate (8_001–8_005), assert via the shadow bar (8_015) that it flips ≥1 corpus FP and
flips 0 corpus TPs. **Why it matters:** proves a fix helps before it's reviewed, and guards against over-correction.
Tooling. (extends 8_015 + 8_033 + 8_039.)

### 8_043 — "Grounding heat-map": for a confirm, show token-overlap of the basis against EVERY body
**What:** A diagnostic that renders which body each basis token lit up — the collision would show as a bright row on an
incidental body. **Why it matters:** makes the surface-blindness visually obvious in one artifact. Tooling. (extends 8_007.)

### 8_044 — Time-box the lever per cluster to bound the runtime cost the lever adds
**What:** A wall-clock/request budget per cluster so visit-before-yield can't push a run to 30+ min. **Why it matters:**
the lever makes engaged runs long (seen P3→P2); a per-cluster box keeps thoroughness affordable. Steering only. (extends 7_005.)

### 8_045 — Adversarial planner: a mode that tries to MAKE the bar false-confirm, as a red-team of the bar
**What:** A planner variant that deliberately emits denial-defined / collision-prone signals to measure how often the bar
bites — a standing red-team of the confirm path. **Why it matters:** turns the P2 accident into a deliberate, repeatable
stress test. Tooling/test-mode (report-only; never on a real run).

> **DEDUP SCAN (8_034–8_045 vs FH1–FH8 + Creative Ideas/):** 8_034 **extends FH7 7_016/5_017** (second lab) with per-target
> metrics; 8_035 **extends E3**; 8_037 **complements FH7 7_015** (containment) with a positive control (NEW angle); 8_039
> **realizes FH6 6_015** (FP corpus); 8_040 **extends FH6 6_031**; 8_041 **extends 8_031**; 8_042 **extends 8_015/8_033/8_039**;
> 8_043 **extends 8_007**; 8_044 **extends FH7 7_005**. NEW: 8_036, 8_038, 8_045. No verbatim duplicates.

---

**Count:** 45 ideas (8_001–8_045), dedup-scanned in blocks against FH1–FH8 + Creative Ideas/. **[BRIGHT-LINE]**
(bar/conference/governor, REPORT-ONLY): 8_001–8_006, 8_022–8_024, 8_034, and partially 8_028/8_032/8_041. Buildable now
(tooling / steering / reviewer-prompt, no bar): the rest. The through-line: **P2 proved Fix A is necessary but not
sufficient; the denial-FP class lives at the surface-blind lexical grounding predicate, which is bright-line — so
tonight's buildable work is the read-only evidence (8_007/8_015/8_020/8_039/8_042) that will justify the reviewed fix,
and the harness/containment/demo scaffolding around it.** Nothing here was built tonight; the only code built was P1's
tooling and the (held) Fix-A landing.
