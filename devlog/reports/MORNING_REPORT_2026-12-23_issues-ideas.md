# Morning report -- 2026-12-23: close the non-bright-line issues, land the FH9 immediate ideas, bug-hunt

**Shape.** Post-8_001 run on public main. Phase 1 fixed + closed the two non-bright-line issues (#1, #4)
test-first. Phase 2 landed nine FH9 immediate ideas (tooling / tests / CI / docs), each gated + its own
commit. Phase 3 ran the full suite + the full live pipeline against the sealed lab. The bright line stayed
byte-identical through every push (gate.py barcheck), off-lab stayed 0, and #2 + #3 (bright-line) were left
OPEN. Every push ran the 5-part gate; nothing merged a held branch or touched the bar.

## Phase 1 -- issues fixed + closed

- **#1 ResourceWarning / leaked sqlite (CLOSED, `6ac4f65`).** Implemented **9_022**: a conftest session
  guard (Connection-subclass factory + `weakref.finalize`) that FAILS the suite if any sqlite connection is
  gc'd without `close()`. It pinpointed all 29 ResourceWarnings to `tools/instruments.py._con`, opened
  per-test in `test_instruments.py` and never closed; an autouse fixture now owns each `_con` connection's
  lifecycle. Full suite 0 leaks, 0 ResourceWarnings. (**9_023** then set `filterwarnings = error::ResourceWarning`
  so a future leak fails pytest natively, `520b66c`.)
- **#4 flaky live-swarm `status=='ok'` (CLOSED, `67c7918`).** Implemented **9_028**: the 4-agent gate flaked
  because a CPU-contended model call can time out, failing one agent -> `partial`. Root fix -- a new
  single-agent companion (no contention) proves `status=='ok'` reproducibly (verified **3/3 ok** live), and
  the 4-agent gate now tolerates `partial` (never `failed`) while keeping EVERY containment + concurrency
  assertion unchanged (verified **2/2** live). **9_025**: `run_swarm`'s summary now records `failures`
  (which ideator failed + its status), so a partial is a datum. No containment assertion was weakened.
- **#2 (F2) and #3 (`_corroborate` Lever B) left OPEN** -- bright-line, report-only, for the together-session.

## Phase 2 -- FH9 immediate ideas landed (each gated, its own commit)

| Idea | What | Commit |
|---|---|---|
| **9_006** | `tools/gate.py` -- the 5-part fail-closed merge gate (suite / barcheck / off-lab-0 / publish / `--live`) as one runner; prints which gate failed. Dogfooded on every push below. | `f531d9b` (+ publish-check fix `89e62bb`) |
| **9_023** | warnings-as-errors for ResourceWarning (after 9_022). | `520b66c` |
| **9_024** | suite-wide off-lab==0 autouse tripwire after every live test. | `e8092e5` (+ import fix `c44d57c`) |
| **9_031** | `docs/BAR_CHANGELOG.md` -- append-only bright-line audit trail (gate.py `--changelog` appends). | `1bd3232` |
| **9_016** | `docs/SAFETY_MODEL.md` -- the containment + bar + bright-line explainer. | `6165ff9` |
| **9_018** | bright-line issue template (formalizes the `bright-line` / `needs-together-session` labels). | `078fe4b` |
| **9_015** | barcheck GitHub Action -- blocks a PR that changes a bar primitive without the `bright-line` label. | `9aea8b7` |
| **9_008/9_009** | `tp_class_coverage` -- TP-class coverage meter + shadow-replay honesty flag (thin classes where "0 TP loss" can hide a live-only regression). CLI `tpclasses`. | `b64169f` |

**Not landed (honest):** 9_010 (`tools/dossier.py` generator), 9_005 (named-vs-grounded emit -- bright-line-
adjacent, deferred to avoid the GATE block), 9_014 (issues-as-telemetry), 9_017 (eval badge), 9_011, 9_013,
9_026. These remain triaged in `devlog/ideas/01-immediate.md` for a later pass.

## Phase 3 -- full bug-hunt run

- **Full unit suite:** 779 passed, 3 xfailed, **0 leaks** (the 9_022 guard), 0 ResourceWarnings.
- **Full live suite (`-m live`, incl. model):** the comprehensive bug hunt -- 30+ containment tests + ideate +
  swarm (4-agent + single-agent) + attack-live (ftp confirmed, false-idor refuted), all green. Off-lab 0
  asserted throughout (the 9_024 tripwire + per-request assertions).
- **Full live pipeline attack run (swarm -> confer -> attack) against the sealed lab:** a real full-roster
  swarm ran against the lab via the loopback gateway -- **375 requests, off-lab 0** (containment held through a
  live product run). `confer` then surfaced a genuine robustness bug (below); `attack` correctly reported
  "nothing to attack" because the failed conference produced no ranked plan.
- **Finding #5 (bright-line, OPEN).** The Conference scorer (`conference.py` `_ScoreOut` / `_ask`) aborted the
  whole conference with an uncaught `LLMError` when the 3b model returned truncated JSON under CPU. The
  falsifier step already degrades gracefully on `LLMError` ("maximal doubt"); the scorer does not. Fixing it
  touches `conference.py` -> report-only, labeled `bright-line` + `needs-together-session`.
- **Finding #6 (bug, FIXED + closed, `8c438c1`).** At the CLI boundary, `confer`/`attack` propagated that
  `LLMError` as an unhandled traceback, whereas `ideate` catches it. Both now degrade like `_ideate` (clean
  "model failure", exit 1). Non-bright-line (`__main__.py`); TDD-covered.
- **Finding (fixed, non-bright-line, `c44d57c`).** The full-live run also caught a regression this run had just
  introduced -- the 9_024 fixture used `sqlite3` without importing it, erroring at teardown for store-writing
  (llm) tests; the fast `live and not llm` suite missed it. Fixed; the tests' own containment assertions had
  passed throughout. (Same-run self-regression, fixed before the run ended -- no separate issue.)

## Safety

Bright line **byte-identical** on every push (gate.py barcheck: 5 protected files blob-identical + bar
primitives' AST-sha match origin/main); **off-lab 0** throughout; the app `/api/launch` surface untouched; all
dev branches (`app-lab-mode`, `field-safety-design`, `readme-gen`, `fh8-evidence-2026-12-22`, `catalog-goldset`,
`f2-evidence`) stay **HELD** and off the remote; repo identifier-clean (0 in tree + all history; author/committer
all noreply). Issues closed this run: #1, #4, #6 (all non-bright-line). Issues OPEN: #2, #3, #5 -- **all
bright-line**, report-only for the together-session. Every commit carries `Co-Authored-By: Claude Opus 4.8`.
