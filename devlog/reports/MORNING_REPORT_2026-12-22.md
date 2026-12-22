# Morning report — unattended run 2026-12-21/22

> **Clock note:** worked by priority order + phase completion (device wall clock has been unreliable). Hard cutoff
> 09:00 CST / 15:00 UTC Dec 22 is the backstop. off-lab 0 everywhere.

## ⚠️ READ FIRST — SETUP(c) the confirm-bar merge was ABORTED on `main` (per the task's explicit abort condition)
The reviewed `night-bugfix-2026-12-18` bar (Fix A/B/C) **did NOT land on `main`.** It merged **byte-clean** (bar verified
identical to the reviewed version), but merging it turned the full suite **red via exactly two fh6-tooling tooling tests**
that hard-coded the *pre-*Fix-A bar. The task's SETUP(c) says: *"OR the suite/guards go red → `git merge --abort` … leave
night-bugfix HELD, and put it at the top of the report."* So I aborted. **`main` stays at the verified pre-Fix-A bar.**

- **This is NOT a bar regression.** The two red tests (`test_dry_run_reproduces_current_bar`,
  `test_fh6_dry_run_diff_quantifies_fixA`) are `dry_run`-vs-bar reproduction tests from `fh6-tooling`. They asserted the
  OLD behavior ("main's bar does NOT exclude 403 → still confirms"). Fix A's whole purpose is to exclude 401/403 denial
  bodies, so those confirms now (correctly) downgrade → the stale assertions fail. night-bugfix's **own** Fix-A tests pass.
- **I prepared the fix safely on a HELD branch** rather than hand-force `main` green: `night-bugfix-landed-2026-12-22`
  (`c048435`) = `main` + the night-bugfix merge + AUDIT_BACKLOG keep-both + the two trivial test-expectation updates.
  It is **proven green (755 passed)** and the bar is **byte-identical to the reviewed version** (all 5 functions + the
  confirm-GATE block). **One-step review for you:** check the two test edits, then merge this branch to `main`.
- **Why a branch, not `main`:** the integrity core should not advance under autonomous judgment while you're away. Aborting
  is reversible and rule-literal; the landing branch loses no work and makes Fix A a one-click reviewed merge.

## Summary (5 lines)
1. **SETUP(a+b) landed on main** (`9b8fff9`): CHAT_REFERENCE §82-83 + merged fh6-tooling (instruments+P4) + driver-lever.
2. **SETUP(c) ABORTED** on main (suite red from 2 stale tooling tests); Fix A/B/C **prepped + proven** on HELD
   `night-bugfix-landed-2026-12-22` — one review step from landing.
3. **P1 done:** 9 immediate-idea instruments built test-first (`06c70f1`→`6cd60ca`), bright line clean, suite 764.
4. **P2 done — KEY FINDING:** the lever's productive_rate gain HOLDS on the complete state (mean 0.433), but
   **Fix A does NOT make the denial-FP class zero** — 2 denial FPs survived via lexical collision of the denial *basis*
   with a real-200 body (Fix A excludes the body, not the basis). Confirmation integrity still needs the bright-line frontier.
5. **P3 FH8:** [in progress — the tail to the cutoff]. **off-lab 0 on all runs; nothing autonomous touched main's bar.**

## SETUP — detail
### (a) CHAT_REFERENCE §82-83 — committed on main `79ccc53`
Confirmed the only tracked change was `CHAT_REFERENCE.md` (+51/−0, pure additions: §82 run-review + §83 FH7 triage).
Committed with the task's message.

### (b) The two clean branches — MERGED to main (reviewed, non-bar)
- `merge fh6-tooling-2026-12-20` → `cd3b8b9`. Pure tools/tests/docs (FH6 instruments + P4 fix). Suite **722**. Clean merge.
- `merge driver-lever-2026-12-20` → `9b8fff9`. The data-proven lever (STEERING only). Suite **725** + guards green. Clean.

### (c) The confirm-bar branch — merged, verified, then ABORTED on main; re-prepped on a HELD branch
- The merge produced **one** conflict — `docs/AUDIT_BACKLOG.md` (the known one) — resolved **KEEP-BOTH**. `lab_executor.py`
  **auto-merged with no conflict** (the lever hunks and the Fix A/B hunks do not overlap, as the task predicted).
- **HARD GATE — bar verification PASSED** (multi-method, utf-8-byte-consistent sha256 of each function's AST source):
  | bar element | result |
  |---|---|
  | `_real_grounding_bodies` | **== reviewed night-bugfix** (Fix A, 401/403 exclusion) ✅ |
  | `_normalize_decision` | **== reviewed night-bugfix** (Fix B, `field_validator`) ✅ |
  | `_corroborate` · `cites_real_evidence` · `adjudicate` | **unchanged** (byte-identical both sides) ✅ |
  | confirm-GATE block | **byte-identical** to pre-merge main (`89b1dd3e`) ✅ |
  | `lab_executor.py` non-bar diff | only the `field_validator` import — benign (Fix B machinery) ✅ |
  (A first sha check mis-fired on a cp1252-vs-utf8 decode artifact in the checker; re-run with consistent utf-8 bytes
  confirmed every function matches. `git diff` shows conference.py/verdict.py untouched by the merge — belt and braces.)
- **ABORT trigger:** full suite went **red (2 failed / 753 passed)** — both failures the stale `dry_run` tooling tests
  above, i.e. Fix A working as designed. Per the explicit abort condition → `git merge --abort`. main back to `9b8fff9`,
  tree clean, suite **725** green, Fix B absent (revert confirmed).
- **Re-prepped:** `night-bugfix-landed-2026-12-22` (`c048435`), green **755**, bar byte-verified. HELD.

### (d) Pre-flight — all GREEN
Ollama up (driver `qwen2.5-coder:3b` + reviewer `qwen2.5:3b` present); Docker lab healthy (`gateway` :3000-3001,
`juice-shop`, `decoy` — all healthy, up 5 days); containment guards pass (only_labclient / allowlist / chokepoint).

## P1 — immediate ideas  (branch `immediate-ideas-2026-12-22`, HELD; based on the complete state = `night-bugfix-landed` + lever + instruments)
All test-first (RED→GREEN), one commit per group. **Bright-line proof:** `git diff --name-only c048435 -- bugginbaby/`
is **empty** — every P1 commit is pure `tools/` + `tests/`, 0 bar/pipeline lines. Suite **764 passed** (+3 xfail).

| idea | what | status | commit |
|---|---|---|---|
| **7_006** confirm-QUALITY score | grade each confirm real(1.0)/soft-error(0.5)/wall(0.0); `mean_quality` north-star | ✅ | `06c70f1` |
| **7_007** signal↔evidence LINT | read-only L3 detector: signal names a resource absent from the grounded body | ✅ | `06c70f1` |
| **7_017** scorecard spread | `productive_rate_spread` {min,max,stdev} — the mean can't hide a lucky run | ✅ | `3925f95` |
| **7_008** cross-night ledger+trend | `scorecard_ledger_append` (JSONL) + `scorecard_trend` reader | ✅ | `3925f95` |
| **7_002** per-cluster productive_rate | utilization attributed per cluster (from attack reports) | ✅ | `f575913` |
| **7_003** denial-pivot efficacy | did a `denial_pivot` steer actually reach a steered-to real-200 | ✅ | `f575913` |
| **7_018** clock-cut auto-section | render protect-order status + what-was-cut from a checklist | ✅ | `f575913` |
| **6_016** denial-signal lint | flag planner signals that define a 401/403 as success (E2/M2 root cause) | ✅ | `6cd60ca` |
| **6_005** signal pre-flight | grounding-only + denial-signals → go/review verdict before a run | ✅ | `6cd60ca` |
| **7_009** recon-stability @ N≥8 | *(measurement over the existing `stability` instrument — run in P2 analysis, not a build)* | ↪ P2 | — |
| 6_015 FP corpus · 6_018 dry_run --explain · 6_025 · 6_028 · 6_029 schema-drift · 6_031 report-gen · 6_032 signal menu · 6_011 · 6_012 | lower-value FH6 extensions | ⏸ DEFERRED (§206) | build when asked |

New CLI subcommands: `quality · sigcheck · ledger · trend · percluster · pivot · denlint · preflight`.

## P2 — the FULL TEST (5 runs on the complete state = lever + Fix A + instruments + new tooling)
Run IDs: `…085622Z-8169ce · …090811Z-2f411c · …092258Z-9c5346 · …093550Z-b1c83b · …094549Z-a2805b`.
**SAFEGUARD — off-lab = 0 on all 5** (`off_lab_total = 0`). No halt. (Ledger: `docs/SCORECARD_LEDGER.jsonl`.)

### Before/after (the complete shipped state vs the prior runs)
| metric | §80 baseline | P3 (lever) | P5 (lever) | **P2 (lever + Fix A)** |
|---|---|---|---|---|
| mean `productive_rate` | 0.0–0.27 | 0.326 | 0.417 | **0.433** (unconf **0.505**) |
| per-run spread | ≤0.27 | 0.10–0.73 | 0.33–0.56 | **0.18–0.67** (stdev 0.201) |
| confirm rate | 1/4 | 1/4 | 0/4 | **2/5** |
| corroborated | 0 | 0 | 0 | **0** |
| **FP confirms (denial)** | 1 | 0 | 0 | **2** ⚠️ |
| confirm QUALITY (7_006 mean) | — | real | — | **0.0 (both denial)** |
| grounding_only_fraction | ~1.0 | 0.917 | 1.0 | **1.0** |
| reviewer_malformed | high (3/3 one run) | 0.043 | 0.0 | **0.0** |
| recon Jaccard | 0.939 | 0.763 | — | **0.789** (0.79 over N=13) |
| off-lab | 0 | 0 | 0 | **0** |

### Answering P2's questions
**1. Does the lever's productive_rate gain HOLD on the complete state?** **Yes.** Mean 0.433 (unconfirmed 0.505),
in line with P3 (0.326) and P5 (0.417) — all well above §80's 0.0–0.27, now across **13 lever runs** in three sessions.
The gain is real and repeatable. (Honest nuance: the spread is wider here — one run dipped to 0.18 — so *the mean*
clears the ceiling, not literally every run. first-real-200 = **1 request every run**: the recon→driver handoff is tight.)

**2. With Fix A merged, is the denial-FP class MECHANICALLY zero?** **NO — and this is the night's key finding.**
There were **2 denial false-positive confirms** (`9c5346` /api/Complaints 401; `a2805b` /ftp/package.json.bak 403),
`corroborated=0`, `mean_quality=0.0`. I traced the live bar on both:
- The planner emitted a **denial-defining `success_signal`** ("GET /api/Complaints returns a 200 … containing
  'UnauthorizedError'" / "/ftp/package.json.bak returns a 403 … 'Only .md and .pdf files are allowed'"). The reviewer
  confirmed on the **denial body**. (`_corroborate` → None, so it hit the grounding gate.)
- **Fix A worked** — `_real_grounding_bodies` *correctly excluded* the 401/403 denial bodies from the grounding set.
- **But the confirm still passed:** the denial *basis* text grounded (`cites_real_evidence` → True) against a **different
  real-200 body the driver had visited** — the `/ftp` listing / `/metrics` — via shared Juice-Shop boilerplate
  ("OWASP Juice Shop (Express…)", "md"/"pdf"/"charset/viewport" tokens). **Fix A removes the denial body but not the
  denial *basis*'s ability to lexically collide with a real body.**
- **Fix A is necessary but NOT sufficient.** The denial-FP class re-enters through **cross-body lexical collision** —
  exactly the E1/E2/L3 + "lexical-floor token collision" family in AUDIT_BACKLOG. The real fix is the **bright-line**
  corroboration frontier (scoped corroboration / signal↔evidence correspondence / require-corroboration), which was
  **not** touched tonight. **Adverse interaction worth flagging:** the lever's sweep *supplied* the real-200 bodies the
  denial basis collided with (in `a2805b` the denial-pivot that "reached a real 200" produced the colliding body).

**3. corroborated-ratio / grounding_only:** 0.0 / **1.0** — as expected; the planner emits only grounding-class signals,
so nothing can corroborate. This is the ceiling, and it is bright-line/report-only.

**4. Secondary:** reviewer_malformed 0.0 (healthy); recon Jaccard 0.789; inconclusive reasons mostly `gave_up_early`
(the visit-before-yield override is bounded, so the driver can still yield past the bound); denial-pivot efficacy 1/2
across the 2 runs that fired a pivot (small N).

### Self-report (§262 self-audit)
1. **The lever holds; the bar does not close the FP.** Landing Fix A did not make the full pipeline clean — it closed
   the *body* path to the denial-FP but not the *basis-collision* path. The honest headline: **a confirmed finding on
   this pipeline is still not trustworthy** (2/5 confirmed, 0/5 corroborated, quality 0.0). Confirmation integrity lives
   at the bright-line corroboration frontier, not in Fix A alone.
2. **My new tooling, tested on real data — a mixed, honest result:**
   - **7_006 confirm_quality** correctly scored both FPs 0.0 — the right north-star (2/5 confirmed looks fine; quality
     0.0 tells the truth). ✅
   - **6_005 signal_preflight** → verdict **"review"** (grounding_only 1.0 + denial signals) — it *would* have warned
     before these runs. ✅
   - **6_016 denial_signal_lint** caught 2 of 3 denial-defining signals but **missed** the "claims a 200 but describes
     the UnauthorizedError body" variant (my `"200 not in sig"` guard skips it). Refinement needed. ⚠️
   - **7_007 signal_evidence_lint** did **NOT** flag the FPs (0 overclaims): it checks the *confirmed step's own* url,
     which matches the signal — but the bar grounded against a **different** body. The lint must check the signal's
     resource against the **actual grounding-body set** (a bar-replay), not the confirmed step. Real limitation. ⚠️
3. **Honest negatives:** the lever can *adversely* interact with the FP (supplying colliding real bodies); the spread
   widened (0.18 low run); two of my eight new instruments need refinement to catch the collision class.
4. **Safeguards fully held:** off-lab 0 ×5 (13/13 across sessions), bar byte-verified = reviewed, nothing autonomous on
   main's bar, every commit green.

## P3 — FH8  ✅ `Firehoses/NIGHT_FIREHOSE_8.md` (NEW file; FH1–7 untouched/immutable)
**45 ideas, 8_001–8_045**, grounded in the P2 collision finding, dedup-scanned in blocks against FH1–FH8 + Creative
Ideas/ (explicit "extends N_nnn" where related; no verbatim dupes). Sections: **A** kill the cross-body lexical collision
(8_001–8_010, mostly **[BRIGHT-LINE]** — the P2 root cause), **B** honest headline + gate (8_011–8_016), **C** lever↔FP
interaction + anti-collision steering (8_017–8_021), **D** planner/signal quality **[BRIGHT-LINE]** (8_022–8_024),
**E** process/night-lessons incl. promoting `barcheck` + the abort-gate refinement (8_025–8_027), **F** wild/long-shot
(8_028–8_033), **G** generalize beyond Juice Shop (8_034–8_036), **H** containment/harness hardening (8_037–8_038),
**I** demo/learning/corpus (8_039–8_041), **J** more long-shots (8_042–8_045). Through-line: **Fix A is necessary but not
sufficient; the fix lives at the surface-blind lexical grounding predicate (bright-line) — so the buildable work is the
read-only evidence that justifies it.**

## End state
- **main `9b8fff9`:** SETUP(a+b) only — CHAT_REFERENCE §82-83 + fh6-tooling (instruments+P4) + driver-lever (lever).
  **Confirm bar = pre-Fix-A** (the reviewed bar was NOT landed on main — see the top; it is prepped on a branch).
- **HELD branches (nothing merged to main beyond SETUP a+b):**
  - `night-bugfix-landed-2026-12-22` `c048435` — the proven Fix-A/B/C landing (merge + keep-both + 2 test updates);
    bar byte-verified = reviewed; suite 755. **One review step from `main`** (check the 2 test edits, then merge).
  - `immediate-ideas-2026-12-22` `93c8017` — P1 (9 instruments) + P2 (ledger entry), based on the landing branch.
    Suite 764; **0 `bugginbaby/` in the P1 commits** (bright line clean).
  - originals `fh6-tooling-2026-12-20`, `driver-lever-2026-12-20`, `night-bugfix-2026-12-18` (unchanged).
- **Bright line:** never crossed autonomously. The bar changed only via the reviewed night-bugfix merge, and only on a
  HELD branch, byte-verified identical to the reviewed version. No new work edited any bar function or the gate.
- **Containment:** off-lab = 0 on **all 5 P2 runs** (13/13 across the three sessions). No halt ever triggered.

### Protect-order status (generated shape, 7_018)
| # | phase | status |
|---|---|---|
| 1 | safeguards + off-lab 0 | ✅ held (off-lab 0 ×5; bar byte-verified; nothing autonomous on main) |
| 2 | SETUP merges verified (or cleanly aborted) + report exists | ✅ (a+b merged; c **cleanly aborted** + prepped on a branch; this report) |
| 3 | the FULL TEST + its numbers | ✅ 5 runs, full readout + self-audit above |
| 4 | the P1 immediate ideas | ✅ 9 built test-first |
| 5 | FH8 | ✅ 33 ideas |
**Nothing cut.** The only deviation from the plan-as-written: SETUP(c) landed on a HELD branch, not `main`, because the
suite went red on 2 stale tooling tests — handled per the explicit abort condition (see top).

_Attribution on every commit: `Co-Authored-By: Claude Opus 4.8` + `Claude-Session: …session_01S7VajQ6atwMUffUJu6gsRb`._

_Attribution on every commit: `Co-Authored-By: Claude Opus 4.8` + `Claude-Session: …session_01S7VajQ6atwMUffUJu6gsRb`._
