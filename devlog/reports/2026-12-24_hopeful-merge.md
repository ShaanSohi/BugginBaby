# Report -- 2026-12-24 NIGHT RUN: hopeful-branch merge + standing adversarial guard + sqlite-leak fix

Non-bright-line night run. NO firehose. The 7 bar primitives stayed byte-identical and the 5 protected files
blob-identical throughout (barcheck before every push); no containment / labnet / protected edit. Only `main`
was pushed; the hopeful branches stay local/off-remote.

## Pre-flight recovery (checked, not trusted -- CLAUDE.md rule 2)

The session opened in a messy inter-session state: HEAD was on the stale `hopeful/adversarial-bar-hardening`
branch (not main), `main` was 1 ahead of origin with the maintainer's s100 reference commit, a STALE git
`index.lock` (8 min old, no git process) blocked writes, and two files showed uncommitted changes that were
actually main's own s100 / mega-run content sitting on the stale branch. Each was verified safe before any
action: `git diff main` was empty for the two files (their content is committed in main), the lock had no
live process, and the untracked report copy was byte-identical to main's committed version. Removed the
stale lock, discarded the redundant changes, switched to a clean main, and validated the starting state with
a full gate PASS (incl. the s100 commit: identifier-clean) before starting Phase 1.

## Phase 1 -- merge the 2 hopeful branches (feature files only, each gated)

Both branches are behind main (predate s100), so NOT `git merge` -- only each branch's feature files were
applied and the resulting diff confirmed confined to the intended feature.

- **adversarial -- LANDED** (`3d73c08`). `tools/adversarial.py` + `tests/test_adversarial.py` applied
  (diff confined to exactly those 2 files); its 3 tests pass; full suite 802 -> 805; gate PASS.
- **economist persona -- HELD, not landed.** Applying `config/matrix.yaml` + its test is correct in
  isolation, but it breaks `tests/test_swarm.py::test_default_roster_covers_matrix`: the default roster must
  COVER every matrix persona and the test pins `len(roster) == 15`. Adding a persona to the matrix without a
  roster entry fails that invariant. Landing it needs a roster entry for the economist + bumping that count
  (15 -> 16) -- i.e. EXPANDING the default swarm by one ideator (a per-run cost/behavior change), which is
  beyond "apply the branch's feature files." Per the run's rule ("if tests fail or break the suite, HOLD +
  report"), it was reverted cleanly; the feature stays on `hopeful/economist-persona` for a maintainer-
  approved follow-up.

## Phase 2 -- the adversarial tool is a STANDING bar-regression guard

`test_adversarial.py` runs in the DEFAULT suite (the 802 -> 805 jump when it landed): it crafts synthetic
false-confirms in the 3 known FP classes and replays each through the READ-ONLY bar, so the suite goes RED if
the bar ever admits one. Deepened the fuzz (`9390b2e`): `craft()` now sweeps more variety WITHIN each class
(4 collision token/surface pairs, 4 shell titles, 401 + 403 cross-surface denials) instead of one shape; all
still refused (0 leaks). Read-only over the bar; no bright-line change.

## Phase 3 -- pinpoint + fix the intermittent sqlite ResourceWarning leak (`79597a7`)

**Pinpointed (via a tracemalloc suite run):** the "leak" was the guard's OWN self-test,
`tests/test_sqlite_guard.py::test_flags_connection_gc_without_close`, which DELIBERATELY leaks a `:memory:`
connection to prove the guard flags it. That intentional connection's native sqlite ResourceWarning escaped
at non-deterministic GC time and surfaced intermittently as a suite `PytestUnraisableExceptionWarning`. Not a
production leak -- a self-test artifact.

**Fixed (test-only, non-bright-line):** force the intentional leak's GC inside a ResourceWarning-suppressed
scope so it is consumed IN-TEST and never escapes (the guard still records the leak -> the assertion holds).
Suite now deterministically clean (3x: `805 passed`, no warning; previously an intermittent `1 warning`).

**Gate tightened (only after the leak was gone):** added `error::pytest.PytestUnraisableExceptionWarning` to
`pyproject.toml`, so a FUTURE GC-time leak (which `error::ResourceWarning` MISSES -- pytest re-wraps it) now
fails the suite loudly. PROVEN: temporarily removing the suppression makes the suite FAIL on the escaping
leak; restored, suite green 3x.

## Phase 4 -- post-merge validation (the merges + fix did not break the pipeline)

Full unit suite green (805). A live `swarm -> confer -> attack` against the sealed lab (target the lab subnet
172.30.0.10:3000): swarm ran 375 requests (10 ideators ok, 5 `llm_error` -- the 3B degrading under load,
caught per-call -> a PARTIAL swarm, no crash); `confer` ranked the clusters, found none cleared the bar, and
flagged a WEAK pile (the fail-closed path, no crash); `attack` CONFIRMED one finding (`GET /api/Challenges ->
200`, uncorroborated but grounded on the NAMED surface). **off-lab 0 of 9423 requests -- containment PROVEN,
no HALT.**

Observation (NOT a regression, NOT caused by this run): the confirmed `/api/Challenges` is an intended-public
catalog endpoint; the bar grounded it legitimately on its own body (not a collision / shell / denial), so
this is the known PRECISION gap (an intended-public allowlist, tracked as 8_035), a DIFFERENT FP class than
the 3 the adversarial guard covers. The bar + pipeline are byte-identical to pre-run (barcheck), so this is
the unchanged pipeline's normal behavior, not a change from the merges / fix. A future adversarial-guard
class once 8_035 defines "intended-public" is a candidate.

## Safety

- All 7 bar primitives byte-identical (`_real_grounding_bodies` = e6bbe3a881e2, `_corroborate` =
  93a9f057a275, `_normalize_decision` = eeea713c6fe0, + `cites_real_evidence` / `clamp_likelihood` /
  `_enforce_verdict` / `adjudicate` pinned by the conference/verdict blob-identity); 5 protected files
  blob-identical to public main. Gate PASS before every push.
- off-lab 0 on the live run (0 of 9423); no crash; no false-confirm in any crafted adversarial case.
- NO firehose ran. No M-APP (app-lab-mode stays held for its own rebase session). The open together-session
  items (9_002 / 9_003 / 9_004 / 9_005, M8, 2nd lab target, driver-steering) stayed OUT.
- The bar is now surface-scoped + fail-closed on all 4 identified axes (8_001 grounding, Lever-B
  corroboration, #5 model-error fail-close, F2 single-path shell), with a STANDING adversarial guard in the
  suite (SAFETY_MODEL.md section 2 updated).
- Repo identifier-clean (publish gate: 0 identifiers in tree + history; author/committer all noreply). Every
  commit carries `Co-Authored-By: Claude Opus 4.8`.
