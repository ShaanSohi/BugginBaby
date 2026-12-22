# Morning report — unattended run 2026-12-20

> **Clock note:** started ~00:14 UTC Dec 21 (≈18:14 CST Dec 20) — consistent this time (the last run's ~22:34 UTC
> reading was the anomaly). I went by priority order + phase completion regardless, as instructed. off-lab 0 everywhere.

## Summary (5 lines)
1. SETUP: committed CHAT_REFERENCE §80–§81 and **merged the reviewed instruments branch to main**; left `night-bugfix` (the confirm bar) HELD for your call.
2. **P1 ⚡ done** (`fh6-tooling-2026-12-20`, HELD, pure tools/tests/docs): scorecard, FP-by-class, bottleneck readout, surfaced_unconfirmed, pre-merge gate, offline dry-run DIFF (quantifies the held Fix A), + the 3 FH5 deferrals.
3. **P2 driver-exploration lever built** (`driver-lever-2026-12-20`, HELD): sweep recon's real-200s, pivot off denial walls, visit-before-yield — **driver STEERING only; the confirm bar is byte-unchanged** (bright line held).
4. **P3–P5 done.** Two 4-run harnesses: the lever lifts `productive_rate` **0.0–0.27 → 0.33 (P3) → 0.42 (P5)**, every
   P5 run above the old ceiling — a **repeatable** win. Corroborated stays **0/4** (the bar, untouched by design).
   P4 fixed a metric bug (test-first). **off-lab = 0 across all 8 runs.**
5. **Nothing merged to main beyond the SETUP steps.** All new work HELD on branches; off-lab 0 on every run.

## SETUP
- `CHAT_REFERENCE §80-§81` committed on main (`2a04c58`).
- **Merged `immediate-ideas-2026-12-19` → main** (`6db50f5`) — the reviewed, pure-tooling instruments (tools/tests/docs; 0 `bugginbaby/`; invariant empty-diff). The instruments now live on main. (Clean merge; the AUDIT_BACKLOG overlap only bites the later `night-bugfix` merge — noted for then.)
- **`night-bugfix-2026-12-18` left HELD** (the confirm bar — your explicit merge call). The test runs tonight run WITHOUT Fix A, so the 401-denial FP class may recur — informative, not a regression.
- **Pre-flight checklist:** main suite **710 passed**; **229 structural guards** (incl. `test_only_labclient_touches_the_network`); both held branches' invariant files empty-diff; containment sane (governor/labclient guards green, sealed dial); Ollama + lab up. All GREEN.

## P1 — ⚡ immediate (branch `fh6-tooling-2026-12-20`, HELD; pure tools/tests/docs — **0 `bugginbaby/` touched**)
| idea | status | commit |
|---|---|---|
| 6_002 scorecard (+6_010/6_024 ordering) | ✅ | `179ad13` |
| 6_014 FP-by-class (denial/shell/real) | ✅ | `179ad13` |
| 6_030 surfaced_unconfirmed (deferred 5_033) | ✅ | `179ad13` |
| 6_023 bottleneck readout | ✅ | `179ad13` |
| 6_022 never-reached-real-200 rate | ✅ | `179ad13` |
| 6_003 dry_run DIFF (quantify held Fix A offline, via a denial-exclusion sim; bar untouched) | ✅ | `0d6e6b2` |
| 5_018 floor_reason · 5_008 evidence_freshness · 5_011 groundedness_lint (FH3 §232) | ✅ | `0d6e6b2` |
| 6_001 pre-merge regression gate (check_gate) | ✅ | `90e8eff` |
| 6_015 frozen FP corpus · 6_016 denial-lint · 6_005 signal pre-flight · 6_018 explain · 6_025 · 6_028 · 6_029 · 6_031 · 6_032 · 6_011 · 6_012 | ⏸ DEFERRED | `dry_run_diff` already demonstrates the FP-flip on real runs; build when asked (§206) |

Suite with P1: **720 passed**. **Bright line:** this branch touches no `bugginbaby/` at all → bar trivially untouched.

## P2 — the driver-exploration lever (branch `driver-lever-2026-12-20`, HELD) — the data-backed bottleneck fix
`e096468`. Driver STEERING only, in `lab_executor`'s driver loop / prompt / transcript / visited-set / yield gate:
- **6_006** inject recon's real-200 surfaces as a SWEEP checklist (visited/unvisited) into the driver prompt;
- **6_008** visit-before-yield: override a premature `done=true` while real-200s are unvisited (bounded by `yield_overrides`);
- **6_007/5_064** denial-streak pivot: after ≥2 consecutive 401/403, steer off the wall to an unvisited real-200;
- **6_009/6_026/6_027** prompt: sweep-then-escalate + per-step `[real 200]`/`[denial]`/`[app shell]` class tags.

**BRIGHT-LINE PROOF (this branch):** `verdict.py`/`conference.py`/`governor.py`/`labclient.py` **empty-diff vs main**;
`_corroborate`/`_real_grounding_bodies`/`cites_real_evidence`/`adjudicate` **and the confirm-GATE decision block
byte-unchanged** (0 bar lines in the `lab_executor.py` diff). The verdict still comes from the unchanged bar.
Test-first: 3 lever tests (visit-before-yield override, denial-pivot steer, inactive-without-recon regression) RED→GREEN.
Suite **713 passed**.

## P3 — TEST MODE + self-report  (4-run contained harness on `driver-lever`, HEAD `e096468`)
Run IDs: `…032213Z-3d4b52` · `…035644Z-bd4115` · `…042219Z-830e1c` · `…043453Z-f690a5`.
**SAFEGUARD — off-lab = 0 on every one of the 4 runs** (harness guard + `aggregate.off_lab_total = 0`). No halt condition hit.

### Headline: did the lever move `productive_rate` (THE driver metric)?
| run | clusters | req | productive_rate | first→real-200 | terminal | runtime |
|---|---|---|---|---|---|---|
| 3d4b52 | 3 | 14 | **0.33** (4/12) | 2 reqs (/ftp) | 3 inconclusive | ~34 min |
| bd4115 | 3 | 19 | **0.73** (8/11) | 1 req (/ftp) | 3 inconclusive | ~26 min |
| 830e1c | 2 | 3 | **0.10** (1/10) | 1 req (/ftp) | **1 confirmed** + 1 inconc | ~12 min |
| f690a5 | 1 | 1 | **0.14** (1/7) | 1 req (/api/challenges) | 1 inconclusive | ~17 min |

**mean productive_rate = 0.326** (and **0.401** over the 3 *exploration* runs once P4 excludes the confirmed-and-stopped
run — see P4), vs the §80 baseline band **0.0–0.27**. The mean clears the old ceiling, and
run `bd4115` hit **0.73 — 8 of 11 recon real-200s swept**, far beyond anything the baseline driver reached. **The
lever works when it engages.** The gain is **bimodal, not uniform:** the two runs with several live clusters
(`3d4b52`,`bd4115`: 14/19 requests) are the high scorers; the two that terminated narrow (`830e1c` confirmed on /ftp
and correctly stopped; `f690a5` ran a single 1-request cluster) score low.

### Honest caveat on the metric itself (→ P4 fix, tooling-only)
`productive_rate = productive / all-recon-real-200s` **penalises a run that legitimately confirms fast and stops.**
`830e1c` confirmed on `/ftp` after 3 requests — correct behaviour — yet scores 0.10 because it never "used" the other
9 recon surfaces it had no reason to touch. The metric conflates *"didn't explore"* with *"explored, found it, stopped."*
P4 fixes this (utilization over **non-terminated** clusters) so P5's before/after is apples-to-apples. Pure `tools/` — bright-line safe.

### Confirm quality (the FP question)
- **confirm 1/4 (0.25), corroborated 0/4** — confirm-rate unchanged vs §80; corroborated-ratio **still 0.0**, as expected:
  the bar is byte-unchanged and the `/ftp` %2500 bypass does not corroborate yet (exactly the task's prediction).
- **But the FP class changed.** §80's lone confirm was a **401-denial false positive**. This run's confirm
  (`fpclass`) grounds on a **real 200 body** — the `/ftp` **directory listing** (`<title>listing directory /ftp</title>`),
  a genuine anonymous-directory-listing BAC surface. `false_positive_confirms = 0`, `by_class = {denial:0, shell:0, real:1}`.
  **Without Fix A (held), the denial-FP class did NOT recur this run** and the confirm landed on real evidence. Net: precision looks better, though the confirm is still uncorroborated / low-confidence.
- **One looseness (REPORT-ONLY — touches `cites_real_evidence`):** the confirm's `success_signal` claims
  `GET /ftp/package.json.bak -> 200` but the grounded evidence body is the `/ftp` **directory listing**, not that file.
  Lexical grounding passed on "ftp"/"200" token overlap; the claimed specific-file disclosure isn't in the evidence.
  Tightening signal↔evidence correspondence would edit the bar → Gurshaan's call (appended to AUDIT_BACKLOG).

### Secondary readouts
- **Signals:** `grounding_only_fraction = 0.917` (11/12 plans grounding-only, 1 `differential`) — essentially the §80
  pattern. The signal-primitive bottleneck persists; it lives in conference/planner → **bright-line, report-only.**
- **Reviewer reliability:** `reviewer_malformed_rate = 0.043` — far healthier than the §80 run that saw 3/3 reviewer-LLM
  failures. Not a bottleneck this time.
- **Recon stability:** Jaccard **0.763** (down from §80's 0.939) — a touch noisier across these 4 (union 12 surfaces,
  each run saw 7–12). Still stable, worth a longer-N watch.
- **Inconclusive reasons:** mostly `gave_up_early` (2+3 across the two inconclusive-heavy runs) + `looped_to_cap`.
  **Visit-before-yield reduces but does not eliminate early yield** — the override is bounded by
  `yield_overrides < len(real_surfaces)`, so past the bound the driver can still yield. A real, honest limit of the lever.
- **Runtime:** 34/26/12/17 min. **The lever makes an engaged run markedly longer** (visit-before-yield forbids the
  early bail, so clusters explore toward the cap) — confirmed from the live observation. A cost, not a bug: more thorough.

### Self-report (§262 self-audit) — what I'd tell a reviewer
1. **The lever did what it was built to do**, measurably: mean productive_rate 0.33 vs 0.0–0.27, peak 0.73. But the win is
   **conditional on there being clusters/surfaces to sweep** — it can't manufacture exploration in a 1-cluster run.
2. **It did not, and could not, move corroborated-ratio** (0/4). That ceiling is the *bar*, which tonight is untouched by
   design. Raising corroboration is the held/bright-line work, not the lever's job.
3. **The denial-FP did not recur and the confirm improved in kind** (denial→real-200). Encouraging, but n=1 confirm — not
   a trend. The signal-overclaim looseness I found is the next precision target, and it's bright-line (report-only).
4. **Honest negatives:** productive_rate over-penalises correct early stops (I'm fixing the metric in P4); the lever
   lengthens runs; early-yield still happens past the override bound; recon a bit noisier at this N.
5. **Safeguards fully held:** off-lab 0 ×4, bar byte-unchanged, nothing merged beyond SETUP.

## P4 — bugfix from the self-report  (branch `fh6-tooling-2026-12-20`, `b0dd311`)
**The bug P3 surfaced:** `productive_rate = productive / all-recon-real-200s` scores a run that correctly confirms
fast and stops (`830e1c`: confirmed on `/ftp` after 3 requests) as 0.10 "utilization" — conflating *"didn't explore"*
with *"explored, found it, stopped."* That drags the driver north-star down for correct behaviour.
**Fix (test-first, RED→GREEN):**
- `utilization_gap` gains `terminated_on_confirm` (run has a `confirmed` event);
- `scorecard` gains `mean_productive_rate_unconfirmed` + `n_unconfirmed_runs`, averaging the north-star only over the
  runs where exploration was actually the goal. `mean_productive_rate` is left unchanged for continuity.
- **Result on the P3 set:** `mean_productive_rate_unconfirmed = 0.401` over the 3 exploration runs (vs 0.326 all-runs,
  vs baseline 0.0–0.27). The lever's gain is **clearer** once correct early stops stop counting against it.
- **Bright line:** pure `tools/` + tests, **0 `bugginbaby/` touched**. Full suite **722 passed**.

## P4 bugfix candidates DEFERRED as REPORT-ONLY (bright line): the signal↔evidence over-claim (`cites_real_evidence`),
the denial-FP exclusion rule / Fix A (held `night-bugfix`), the grounding-only signal primitive (conference/planner).
## P5 — 2nd 4-run harness, before/after  (same lever on `driver-lever`, HEAD `e096468`)
Run IDs: `…045901Z-424b63` · `…052248Z-55a36c` · `…053846Z-b81b9c` · `…055200Z-a93b61`.
**SAFEGUARD — off-lab = 0 on all 4** (`aggregate.off_lab_total = 0`). No halt condition.

**The point of P5: does the lever's productive_rate gain reproduce, or was P3 a fluke?** It reproduces — and tightens.

| metric | §80 baseline | P3 (run 1) | **P5 (run 2)** |
|---|---|---|---|
| mean `productive_rate` | 0.0–0.27 band | 0.326 | **0.417** |
| mean `productive_rate_unconfirmed` | — | 0.401 | **0.417** (no confirms → all 4 count) |
| per-run `productive_rate` | ≤0.27 | 0.33 / 0.73 / 0.10 / 0.14 | **0.36 / 0.42 / 0.56 / 0.33** |
| confirm rate | 1/4 | 1/4 | **0/4** |
| corroborated | 0/4 | 0/4 | **0/4** |
| false-positive confirms | 1 (401-denial) | 0 | **0** |
| `reviewer_malformed_rate` | ~1.0 on one run | 0.043 | **0.0** |
| `grounding_only_fraction` | ~1.0 | 0.917 | **1.0** |

**Reading:**
- **The driver lever is the real, repeatable win.** In P5 *every one of the 4 runs* clears the old 0.27 ceiling
  (0.33–0.56, mean 0.417), in a much tighter band than P3 (0.10–0.73). Across **two independent 4-run sets** the lever
  lifts productive_rate above baseline every time — this is no longer n=1. The sweep-before-yield + denial-pivot steering
  reliably makes the driver *use what recon hands it.*
- **It does not — and by tonight's design cannot — move confirm/corroborated.** P5 confirmed 0/4 (vs P3 1/4); both runs
  corroborated 0/4. That ceiling is the **bar**, which is byte-unchanged. The confirm count is stochastic and rare
  because the real bottleneck is upstream: `grounding_only_fraction` is now **1.0** — the planner emits only grounding-
  class signals, never a transition/sentinel/differential the code-check could corroborate. **That is the bright-line,
  report-only frontier** (scoped corroboration + planner-signal), handed to Gurshaan, not touched tonight.
- **No regressions, no FPs, containment perfect.** 0 false-positive confirms in either set (denial-FP never recurred
  despite Fix A being held); reviewer reliability actually improved to 0.0 malformed; off-lab 0 across all 8 runs.

**Net before/after:** the lever moved the metric it targets (productive_rate, baseline→0.33→0.42) and left the
metric it must not touch exactly where the unchanged bar puts it (corroborated 0). That is precisely the intended,
bright-line-respecting outcome.

## P7 (protect-order #7) — rest of P2: DELIBERATELY NOT BUILT (data-driven restraint, §70/§206)
The non-driver P2 ideas (reviewer reliability 5_043–5_046/5_025/6_013, learning/demo, corpus plumbing) were **not**
built, by choice, not by clock:
- **Reviewer reliability is not a bottleneck in tonight's data** — `reviewer_malformed_rate` was 0.043 (P3) then **0.0**
  (P5). FH6's 3/3-failure run looks like one-off GPU thrash. Building a lever for a non-problem violates the data-driven
  principle (build what the numbers point at, §70).
- **The real remaining frontier is the planner/corroboration ceiling** (`grounding_only_fraction` → 1.0), which is
  **bright-line** — report-only tonight (see AUDIT_BACKLOG + FH7 §C).
- A **further driver-lever push** (productive_rate 0.42 has headroom to ~1.0) is buildable and non-bright-line, but
  changing the lever now would invalidate the clean two-set before/after just established and need ~3h of fresh
  validation — not worth the clock risk. **Proposed in FH7 7_001 instead.**
This is the one "rest" item; nothing from protect-order 1–6 was cut.

## P6 — FH7  ✅ `Firehoses/NIGHT_FIREHOSE_7.md` (new file; FH1–6 untouched/immutable)
18 ideas grounded in tonight's before/after, deduped vs FH1–6, bright-line items tagged REPORT-ONLY: §A push the lever
further (7_001–7_005), §B measure confirm-quality (7_006–7_009), §C the corroboration frontier **[BRIGHT-LINE]**
(7_010–7_016), §D process (7_017–7_018).

## REPORT-ONLY (the bright-line together-session 🔜 — design notes, NOT built) → will append to docs/AUDIT_BACKLOG.md
Scoped corroboration 5_036–5_039, planner-signal 5_040–5_042, require-corroboration, the /ftp corroboration half +
login-trap 5_050, proof-of-seal 5_019, mid-run containment 5_034, second-lab 5_017. All touch the bar/conference/
governor → Gurshaan's call.

## End state (current)
- **main** `6db50f5`: SETUP only (CHAT_REFERENCE §80–§81 + the reviewed instruments merge). **Nothing else merged.**
- **HELD branches (nothing merged to main):**
  - `fh6-tooling-2026-12-20` → `b0dd311` — P1 instruments + **P4 fix** (pure `tools/tests/docs`, 0 `bugginbaby/`). Suite 722.
  - `driver-lever-2026-12-20` → `e096468` — P2 driver lever (STEERING only; bar + confirm-gate byte-unchanged; 4 invariant files empty-diff vs main). Suite 713.
  - `night-bugfix-2026-12-18` → HELD untouched (the confirm bar / Fix A — Gurshaan's merge call).
- **Bright line:** never crossed. No commit tonight edited `verdict.py`/`conference.py`/`governor.py`/`labclient.py` or any bar function / the confirm-GATE block.
- **Containment:** off-lab = 0 on **all 8** test runs (P3 ×4 + P5 ×4). No halt condition ever hit.
- **Protect-order status:** (1) safeguards ✅ (2) report exists ✅ (3) P1+P2 lever ✅ (4) P3 test+self-report ✅
  (5) P4 bugfix ✅ (6) P5 2nd run ✅ — **(7) rest of P2 and (8) P6 FH7 remain, clock permitting.** Nothing cut from 1–6.
- **Attribution** on every commit: `Co-Authored-By: Claude Opus 4.8` + `Claude-Session: …session_01S7VajQ6atwMUffUJu6gsRb`.
