# NIGHT FIREHOSE 6 — 2026-12-19/20

What's NEW since FH5: the **measurement instruments now EXIST** (`tools/instruments.py` + `tools/repeat.sh`, FH5 ⚡ 2A:
aggregate/Wilson, offline `dry_run`, utilization gap, signal-contract, recon-stability, malformed-rate, …) and were
**exercised on a fresh 4-run contained set tonight**. So FH6 is grounded in the numbers those instruments produced, not
in speculation:
- **confirm 1/4, corroborated 0/4** (Wilson 0.05–0.70); mean 6.8 req/run; off-lab 0/4.
- **The one "confirm" is a 401-denial FALSE POSITIVE** — the planner's success_signal literally was "a 401 Unauthorized
  response", the reviewer confirmed on `/api/BasketItems` 401, grounded on the denial body. (Exactly the class Fix A, held,
  excludes.) The `dry_run` reproduced it offline on main's bar.
- **Utilization gap is the measured bottleneck**: productive_rate 0.0–0.27 — the driver used 2–3 of ~10 real-200 surfaces
  recon found; the confirm run **never reached a real 200 at all** (confirmed on a wall instead).
- **12/12 plan signals are grounding-only** (signal-contract) → the pipeline structurally cannot earn a corroborated
  confirm with current signals. **Recon is stable** (Jaccard 0.939) → the variance is all downstream of recon.
- One run had **3/3 reviewer-LLM failures** → all-inconclusive via D2b (Fix C's retry is held, not on main).

EVERY IDEA IS GOOD. What / Why it matters / Rough how. Dedup-scanned against FH1–FH6 + Creative Ideas/; overlaps marked as
explicit extensions. IDs reset per firehose (6_001…).

### 6_001 — Make the instruments a pre-merge REGRESSION GATE
**What:** Wire `tools/instruments aggregate` + FP-by-class against a frozen run corpus into a pre-merge check: a
bar/driver change may not lower the corroborated-ratio or raise any FP-by-class rate.
**Why it matters:** the instruments exist now; their whole point is to catch a regression before it ships. Tonight they'd
flag "still 0 corroborated, 1 denial-FP" as the bar to beat. **Rough how:** a `make gate` that runs the aggregate over a
pinned corpus and diffs against a committed baseline JSON. (extends 5_004 from a measurement into a gate.)

### 6_002 — A one-screen run scorecard built on the instruments
**What:** Print, per harness run, a single scorecard: confirm / corroborated / utilization productive_rate /
grounding-only-signal fraction / reviewer-malformed-rate / off-lab. **Why it matters:** the numbers are scattered across
six instrument calls tonight; one screen makes a run legible at a glance and is the minimum-viable attack-era dashboard.
**Rough how:** a `tools/instruments scorecard <ids>` that composes the existing reads. (extends FH2 §77 scorecard to the attack era.)

### 6_003 — `dry_run` DIFF mode (bar-A vs bar-B over a corpus)
**What:** Replay a stored corpus through two bar versions and report the per-cluster verdict delta — quantify an FP
reduction BEFORE merge. **Why it matters:** tonight I could not `dry_run` through the held Fix-A bar (tools/ isn't on that
branch), so I couldn't deterministically show "this confirm → inconclusive under Fix A." Diff mode makes that a one-liner.
**Rough how:** load two sets of bar functions (by import path / branch worktree) and run `dry_run` through each. (extends 5_063.)

### 6_004 — Make the instruments bar-agnostic / portable across branches
**What:** Package `tools/` so `dry_run` can load the confirm-bar functions from ANY candidate branch/worktree, not only the
checked-out tree. **Why it matters:** directly motivated by tonight's limitation — the deterministic replay is only as
useful as its ability to compare the released bar against a held fix. **Rough how:** a `--bar-from <path>` that imports
the bar module from a given worktree; or vendor the bar fns behind a thin adapter.

### 6_005 — signal-contract as a planner pre-flight, with a tracked grounding-only fraction
**What:** Before attacking, classify each cluster's success_signal (transition|differential|sentinel|none) and surface the
grounding-only fraction (12/12 tonight) as a first-class run metric. **Why it matters:** a run made entirely of
grounding-only signals has a zero ceiling on corroborated confirms — knowing that up front reframes every inconclusive as
"expected, given the signals." **Rough how:** run `signal_contract` at plan time; log the fraction. Read/lint only (the
planner FIX is 🔜). (extends 5_065.)

### 6_006 — Explicit recon→driver handoff checklist
**What:** Hand the driver recon's real-200 surface list as an explicit "visit these" checklist, tracked as visited/unvisited.
**Why it matters:** the measured gap is 73–100% of real-200s unused; the driver isn't given the list as a checklist, so it
wanders. **Rough how:** inject the recon real-200 set into the driver context + a visited-set readout. steering, non-safeguard.
(extends 5_002/5_035 from measurement into a driver input.)

### 6_007 — Cap consecutive denial requests; force a pivot to an unvisited real-200
**What:** After K consecutive 401/403 responses, the driver must pivot to a recon-confirmed real-200 it hasn't visited.
**Why it matters:** the confirm run spent BOTH its requests on 401 walls and never reached a real 200 — then confirmed on a
wall. A denial-pivot would have forced it onto a real surface. **Rough how:** track a denial streak in the loop; inject a
"stop hammering walls" steer. steering. (extends 5_064.)

### 6_008 — "Visit before yield" — no done=true while real-200s remain unvisited
**What:** The driver may not yield (done=true) while recon-confirmed real-200 surfaces are unvisited. **Why it matters:**
"gave_up_early (driver yielded)" was the dominant inconclusive cause tonight, with most real surfaces untouched — premature
yield is leaving evidence on the table. **Rough how:** gate done=true on the visited/real-200 set. steering.

### 6_009 — Decouple the exploration target from the (often denial-shaped) success_signal
**What:** Drive first-move selection from recon's real-200s, not from the plan's success_signal (which tonight was often a
401/403 observation). **Why it matters:** a denial-shaped signal actively steers the driver AT the wall it then falsely
confirms. Exploration should chase real surfaces regardless of a weak signal. **Rough how:** order candidate requests by the
recon real-200 list; treat the signal as the verdict target, not the exploration target. steering.

### 6_010 — Adopt utilization (productive_rate) as the driver's north-star metric
**What:** Judge driver changes by productive_rate (recon real-200s productively used), not confirm-rate. **Why it matters:**
confirm-rate at N=4 is noise (Wilson 0.05–0.70) and FP-prone; productive_rate is a dense, bar-independent signal that moved
clearly tonight (0.0–0.27). **Rough how:** the harness reports productive_rate as the headline driver metric. (extends 5_035.)

_(Re-scan after 10: 6_001–6_010 extend existing FH5 instrument/driver ideas (5_002/5_004/5_035/5_063/5_064/5_065) toward
gates, portability, and driver USE of recon; no exact dup — all grounded in tonight's measured gap.)_

### 6_011 — Per-run reviewer-health gate → an UNRELIABLE run class
**What:** If the reviewer's malformed_output_rate exceeds a threshold (one run was 3/3 = 100% tonight), label the whole run
UNRELIABLE and exclude it from the baseline rather than counting its inconclusives. **Why it matters:** a run where the
reviewer never produced valid output isn't evidence about the pipeline's quality — folding it into "3/4 inconclusive"
muddies the number. **Rough how:** `malformed_output_rate` (5_023) thresholded at run classification. read + label.

### 6_012 — Root-cause the 100%-reviewer-failure run
**What:** Diagnose why one run hit 3/3 reviewer failures while the others had 0: prompt-length growth, GPU model-swap
thrash (driver coder:3b ↔ reviewer 3b on 4GB), or the token-repeat 500. **Why it matters:** if it's model-swap/OOM, it's a
systemic reliability tax on every run, not bad luck. **Rough how:** instrument llm_call eval_count/latency + the error
status around failures; correlate with transcript length. diagnostic. (Fix C's 5xx retry is held — note it would mask, not
cure, an OOM cause.)

### 6_013 — keep-alive / role-ordering to avoid driver↔reviewer model swap
**What:** Pin both 3B role models resident (keep_alive) or order calls to minimize swaps on the 4GB GPU. **Why it matters:**
a hypothesis for 6_012; model thrash would explain intermittent 500s/timeouts. **Rough how:** set ollama keep_alive;
measure swap frequency before/after. **Reviewed if it changes call ordering/config** — flag, don't auto-apply.

### 6_014 — Build FP-by-class (5_056) on the dry_run reconstruction
**What:** Classify every confirm's grounding body — shell / denial(401,403) / real-200 / intended-public — using the
`dry_run` reconstruction, and track the rate per class. **Why it matters:** tonight's single confirm is denial-class; the
12-18 FPs were shell and denial and intended-public. A per-class rate turns anecdotes into the metric Lever B must drive to
zero. **Rough how:** extend `dry_run` to emit the grounding class of the confirming body. (builds the deferred 5_056 now
that dry_run exists.)

### 6_015 — A frozen FP corpus as a standing regression set
**What:** Freeze the known false-confirm runs (tonight's 401-denial a95a90; 12-18 FP-A `/api/Challenges`, FP-B `/ftp` 403)
as a corpus the `dry_run` diff must keep at 0 confirms under the fixed bar. **Why it matters:** these are the exact shapes
the bar must refuse; a regression that re-confirms any of them is caught offline, deterministically. **Rough how:** a
pinned list of (run_id, cluster) + expected post-fix verdict. (extends 6_015↔5_063.)

### 6_016 — Surface "denial-as-success" as a live lint finding
**What:** When a plan's success_signal is a 401/403 observation, emit a run-time lint note: "this plan defines a denial as
success; it cannot evidence access." **Why it matters:** the night's FP traces straight to such a signal; surfacing it at
plan time (read-only) makes the weakness visible without touching the planner (whose FIX is 🔜, E2). **Rough how:**
`signal_contract` + a denial-status regex → a logged lint. read-only.

### 6_017 — "Watch the instruments live" review-UI panel
**What:** A review-UI panel that shows the run scorecard (6_002) + why-refused reasons as the attack runs. **Why it
matters:** the teaching heart, now backed by real numbers rather than mock data. **Rough how:** stream the instrument reads
into the existing loopback review server. (extends 5_053/5_029 onto the measured era.)

### 6_018 — Narrated offline replay as a teaching artifact
**What:** Step `dry_run` through a stored run and SHOW the bar's decision at each confirm candidate (shell-excluded /
denial-excluded / ungrounded / confirmed). **Why it matters:** a learner sees the bar reasoning on a REAL run — e.g. "the
reviewer said confirmed on a 401; the bar would downgrade it under Fix A." **Rough how:** a verbose `dry_run --explain`. read.

### 6_019 — The utilization gap as a teaching visual
**What:** Render recon's real-200 surface map vs what the driver actually touched — "the system found the door and didn't
open it." **Why it matters:** the single clearest picture of tonight's bottleneck, and a compelling portfolio visual.
**Rough how:** a small SVG/HTML from `utilization_gap`. read/presentation.

### 6_020 — A "measured honesty" resume page
**What:** A one-page portfolio piece: the instruments + the first instrumented baseline (0 corroborated, 1 denial-FP the
bar-fix refuses) as evidence of a system that MEASURES and REFUSES its own weak findings. **Why it matters:** the honest,
instrumented refusal is the differentiator — more credible than a green confirm count. **Rough how:** distill
FIRST_REPEATABILITY_BASELINE + the scorecard into one page.

_(Re-scan after 20: 6_011–6_020 are new (reviewer-health, FP-by-class on dry_run, teaching/demo on real numbers); 6_014
builds the deferred 5_056, 6_017/6_018 extend 5_053/5_029. No exact dup.)_

### 6_021 — Reproducible baselines: pin roster + NUM_PREDICT in the run record
**What:** Record the roster hash + OLLAMA_NUM_PREDICT (+ model ids) in each run so a baseline is byte-reproducible and
comparable. **Why it matters:** tonight's config matched the 12-17 baseline by hand; pinning it in the record makes
cross-baseline comparison trustworthy. **Rough how:** write the config into the run_started event / run record. (extends 5_004.)

### 6_022 — "Never reached a real 200" as a sharp exploration-failure signal
**What:** Track the rate of runs where requests_to_first_real_200 is None (the confirm run tonight). **Why it matters:** it's
a cleaner failure signal than inconclusive-rate — a run that never even reached a real surface is a pure exploration miss,
distinct from one that reached real surfaces and couldn't prove impact. **Rough how:** aggregate 5_020's None-rate. read.

### 6_023 — A standing "where's the bottleneck" readout
**What:** One readout that attributes each run's non-confirm to a stage: recon-miss / driver-didn't-reach / reviewer-failed
/ bar-refused-correctly / grounding-only-signal. **Why it matters:** tonight the data says recon is fine (Jaccard 0.939) and
the driver is the bottleneck — the readout makes that attribution automatic every run, so effort goes where the data points.
**Rough how:** compose utilization + malformed + signal_contract + outcome into a per-run stage label. read.

### 6_024 — Relegate confirm-rate; promote corroborated-count + utilization
**What:** Make corroborated-count and productive_rate the primary reported metrics; show confirm-rate only with its Wilson
band. **Why it matters:** confirm-rate at N=4 (1/4, Wilson 0.05–0.70) is noise AND, right now, counts false positives as
"confirms" — a misleading headline. **Rough how:** reorder the scorecard. methodology.

### 6_025 — Confirm-determinism metric: does the same cluster confirm across runs?
**What:** Across a corpus, measure whether confirms recur on the same cluster/surface or are random. **Why it matters:**
tonight only one run confirmed, on a wall — if confirms are stochastic noise rather than a reproducible finding, that's the
story, and it argues the confirms are driver-path artifacts. **Rough how:** group confirms by cluster across runs; report
recurrence. read. (extends 5_007.)

### 6_026 — Two-phase driver: sweep (breadth) then escalate (depth)
**What:** Phase 1 the driver MUST sweep recon's real-200s; phase 2 it escalates on the richest. **Why it matters:** directly
targets the measured productive_rate (0.0–0.27) — breadth-first guarantees the real surfaces are touched before depth.
**Rough how:** a two-phase policy in the driver steering; phase 1 bounded by the real-200 count. steering. (extends 6_006/5_013.)

### 6_027 — Per-step evidence-class in the driver's own context
**What:** Tell the driver, in-context, the class of each prior step (denial / real-200 / shell / error) — it confirmed on a
wall partly because the transcript doesn't distinguish a 401 from a real 200. **Why it matters:** cheap context that could
stop wall-confirms at the source. **Rough how:** annotate transcript lines with the class. steering. (extends 5_054.)

### 6_028 — "Did it try the known bypass?" per-run readout
**What:** Flag runs that never attempted a known reachable bypass (the `/ftp` backup `%2500.md`) — tonight 0/4 tried it.
**Why it matters:** the one corroboratable finding in reach was never attempted in any run; a standing readout makes that
near-miss impossible to ignore. **Rough how:** cross the known-bypass registry against sent requests. read. (extends 5_059.)

### 6_029 — Instrument schema-drift guard (real store, not just synthetic)
**What:** A test that runs each instrument against a frozen REAL-schema store fixture, so a store/schema change can't
silently break the reads. **Why it matters:** the instruments are now load-bearing for every baseline; a schema add
(`deepen_*`, new event kind) must not break them unnoticed. **Rough how:** freeze a tiny real run as a fixture; assert each
read returns the expected shape. test. (extends 5_030 spirit + FH3 §247.)

### 6_030 — `surfaced_unconfirmed` run label from utilization + outcome
**What:** Compute the honest middle class — "found a real 200, proved nothing" vs "found nothing" — from utilization +
terminal outcome. **Why it matters:** tonight's inconclusive runs mostly DID reach real surfaces but couldn't prove impact;
calling that "found nothing" is dishonest. The label captures the real state. **Rough how:** productive_rate>0 and no
confirm → surfaced_unconfirmed. read. (builds the deferred 5_033 now that utilization exists.)

### 6_031 — Auto-generate the morning-report numbers from the instruments
**What:** Have the morning report pull its run numbers directly from `tools/instruments` output rather than by hand.
**Why it matters:** tonight's report numbers came from the tools already; formalizing it removes transcription error and is
the §262 self-audit applied to reporting. **Rough how:** a `tools/instruments report <ids>` that emits the report's metric
block. read. (extends FH3 §262.)

### 6_032 — A corroboratable-signal "starter kit" for the planner (measured target)
**What:** Catalog, from the confirmable-surface catalog + the known bypasses, the handful of signals that COULD be
corroborated on this lab (the `/ftp` backup sentinel; a login 401→200; an IDOR pair) — the concrete menu the planner fix
(🔜) should emit toward. **Why it matters:** 12/12 signals were grounding-only; the planner needs a worked target set, not
just "write better signals." **Rough how:** a read producing the menu; input to the Lever B planner work. read/design-input.
(extends 5_041/5_007; the planner FIX itself stays 🔜.)
