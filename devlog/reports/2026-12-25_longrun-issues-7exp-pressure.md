# Report -- 2026-12-25: long run (open issues + #7 precision experiment + 8 pressure tests)

Engineering long run on `s` (device). NO firehose. Containment + the bar are INVIOLATE: off-lab 0 across
every test; the 7 bar primitives stay byte-identical; the ONLY bright-line change that lands on main is
#10's 9_005 EMIT (emit-only, DECISION byte-identical, scoped barcheck). The #7 experiment's 3 fixes live
ONLY on local / off-remote branches -- nothing from the experiment lands on main. This report is updated
as the run proceeds (multi-day, resumable): each phase + each pressure test reaches a clean committed
checkpoint.

## Phase 1 -- fix the open issues (DONE)

- **#10 (app-UX) -- LANDED** (closes on push). Two parts:
  - **9_005 EMIT-ONLY at the confirm gate.** The terminal verdict event now carries `named_surfaces` (the
    surfaces the success_signal CLAIMED), `grounded_surfaces` (the surfaces whose bodies passed the scoped
    grounding gate), and `downgrade_reasons` (why each 'confirmed' was downgraded this run: error-no-body /
    ungrounded-scoped). Implemented as a pure `_surface_emit` helper + an accumulator + two appends AFTER
    the existing downgrade lines + the terminate-event annotation. EVERY decision line is byte-identical
    (`decision = ...`, _corroborate_scoped, _scoped_grounding_bodies, cites_real_evidence, adjudicate); the
    3 lab_executor AST-shas stay frozen (e6bbe3a881e2 / 93a9f057a275 / eeea713c6fe0) and the other 4
    protected files are blob-identical to origin/main. Scoped barcheck PASS.
  - **9_019 (named-vs-grounded collision view) + 9_020 (why-inconclusive inline).** Read-only app views
    over the emit: `live.verdict_surfaces` + `GET /api/run/{id}/surfaces` + a "Verdict surfaces" panel in
    the Live view that flags surfaces NAMED but not GROUNDED (the weak claims) and shows why a run reads
    inconclusive. Loopback, read-only, NO new imports (the app containment AST scan still passes).
  - Gate: suite 869 green; off-lab 0 of 9423; publish 0 identifiers.
- **#11 (OPENED):** the 9_021 SIGNED transcript (the other half of #10) needs a signing-mechanism design --
  bright-line / needs-together-session. The read-only per-request containment ledger core already landed.
- **#7** is the Phase-2 experiment -- left OPEN.

Checkpoint: commits `feat(lab-executor) 9_005 emit` + `feat(app) 9_019/9_020 (Fixes #10)`; tree clean.

## Phase 2 -- the #7 precision experiment (HELD; nothing to main)

_in progress_

## Phase 3 -- bugfixing mode: 8 pressure-point tests

_pending_

## Issues opened / closed this run

- Closed (on push): **#10** (9_005 emit + 9_019/9_020).
- Opened: **#11** (9_021 signed transcript -- signing-mechanism design, needs-together-session).
- Left open: **#7** (precision experiment, Phase 2).

## Safety

_running tally; finalized in the last section before push._
- off-lab 0 everywhere so far. The 3 lab_executor AST-shas frozen; the other 4 protected files
  blob-identical to origin/main; the only main bright-line change is #10's 9_005 emit (emit-only).
