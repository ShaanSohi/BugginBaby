# Report -- 2026-12-23: #5 scorer floor + planner skip (authorized landing) + deferred ideas

**Shape.** An authorized together-session landing of issue #5 (the Conference scorer + planner must fail
CLOSED on an `LLMError`, not crash the conference), a new standing habit (mark worked issues `active`), then
the responsible non-bright-line deferred ideas, a conditional bug-test, and this report.

## New standing habit -- recorded

Rule 4 added to `CLAUDE.md`: before working any OPEN GitHub issue, make it visibly `active` (ensure the
`active` label, add it + a `work started on <branch>` comment); remove it on landing (the `Fixes #n`
commit/merge closes it), leave it on a held/aborted fix. Done for #5 this run (added on start, removed on close).

## #5 -- LANDED (merge `a449d61`, main `1d0bea6`; #5 CLOSED)

**The change.** `conference.py`, confined to 3 hunks: a `_floored_item(cluster)` helper, a try/except around the
`_rank` scorer loop (`LLMError -> _floored_item`), and a try/except around the `plan_clusters` planner loop
(`LLMError -> skip the cluster`). Mirrors the falsifier's existing fail-closed degrade.

**Fail-closed.** A wedged scorer no longer crashes the conference -- the cluster is FLOORED: `_floored_item`
builds a `RankedItem` with `support='no'` through the untouched primitives, giving **score = 0.0**
(`likelihood * impact`, `impact=0`), so it can never be prioritized or confirmed and sinks to the weak pile for
the human. A wedged planner skips that cluster (a coverage gap, never a false-confirm).

**Scoped merge gate (the authorized gate) -- all clean:**
- **sha-unchanged:** `cites_real_evidence` = `700bfa2a831a`, `clamp_likelihood` = `a674a3cf5ab2`,
  `_enforce_verdict` = `83e5cd76d5e2` -- ALL unchanged (they are only USED by `_floored_item`, never edited).
- `verdict.py` / `governor.py` / `labclient.py` / `lab_executor.py` -- **blob-identical** to public main.
- The `conference.py` diff is **confined** to exactly 3 hunks (the helper + the two loop try/excepts) -- no
  other hunk.
- Full suite **787 green**, incl. 3 new fail-closed tests mirroring `test_falsify_degrades_..._on_llmerror`;
  publish gate clean.

## Deferred ideas (Phase 2 -- non-bright-line only)

**Landed:**
- **9_010 `tools/dossier.py`** (`84b70b4`) -- a read-only bright-line evidence-dossier scan. It classifies every
  stored CONFIRMED verdict by bar path (corroboration vs grounding) so a candidate's TP-LOSS CEILING is explicit
  before it lands -- exactly the scan that made Lever-B's 0-TP-loss provable. On the live corpus:
  corroboration-scoping = **0-TP-loss forward safeguard** (0 `corroborated=True` confirms), grounding-tightening
  ceiling = 10. Tooling only; the bar is unchanged.

**Skipped (with reasons -- "when in doubt, SKIP + report"):**
- **9_005** named-vs-grounded emit -- the emit belongs in the attack-report ASSEMBLY, which lives in the
  protected `lab_executor.py`; this run's blob-identity barcheck forbids touching it. Needs its own authorized
  session (like Lever-B / #5).
- **9_014** issues-as-telemetry -- an outward-facing issue CREATOR; running it auto-files public issues, and the
  current backlog has no un-tracked delta to file. Needs a dedup/noise design + human-in-loop first.
- **9_013** two-bar A/B harness -- needs live runs + a swappable-bar harness; the lightweight empirical part
  (TP-loss ceiling) is already covered by 9_010.
- **9_017** reproducible-eval badge -- the precision/recall eval (`tools/goldset_eval.py`) is on the HELD
  `catalog-goldset` branch, not on main; the badge needs that eval to land first (its own session).
- **02-towards-the-end:** the cleanest non-bright-line candidate is s244 (hallucinated-endpoint detector, a
  read-only instrument) -- deferred this run to keep the required phases well-attended; a good future win.
- **Bar-frontier / containment:** 9_001-9_004, 9_027 (all bar edits), 9_011 (non-GET -> LabClient/containment),
  2nd-lab-target work (labnet) -- all BRIGHT-LINE, report-only, each needs its own together-session.

## Bug-test (Phase 3 -- triggered: 9_010 landed)

- Full unit suite: **789 passed**, 0 leaks, 0 ResourceWarnings.
- Live `swarm -> confer -> attack` against the sealed lab: a full-roster swarm ran (**375 requests, off-lab
  0** -- no HALT); `confer` completed cleanly (NO crash) and correctly flagged a **WEAK pile** -- all 3 clusters
  `support=no`, low scores, flagged for the human (`weak=True`), with plans generated -- the conservative
  fail-closed path #5 protects; `attack` then did **not** confirm (nothing cleared the bar; signal `200
  application/json` -> inconclusive). **No new bugs surfaced.** The conference fail-closes correctly end-to-end
  on the new (post-#5) main.

## Safety

The 3 Conference primitives **sha-unchanged** (`700bfa2a831a` / `a674a3cf5ab2` / `83e5cd76d5e2`); the 4 other
protected files **blob-identical** to public main; off-lab **0**; the app `/api/launch` surface untouched; the
6 held dev branches (`app-lab-mode`, `field-safety-design`, `readme-gen`, `fh8-evidence-2026-12-22`,
`catalog-goldset`, `f2-evidence`) plus `lever-b-corroborate-scope` and `fix-5-scorer-planner-degrade` stay HELD
and off the remote (only the two authorized merges landed); repo identifier-clean (0 in tree + all history;
author/committer all noreply). Every commit carries `Co-Authored-By: Claude Opus 4.8`.
