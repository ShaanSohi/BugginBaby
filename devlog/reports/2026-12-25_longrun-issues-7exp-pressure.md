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

## Phase 2 -- the #7 precision experiment (HELD; nothing to main) (DONE)

All on LOCAL / off-remote branches -- NOTHING pushed, nothing on main (verified: main has no precision.py,
no gate wire, the 3 lab_executor AST-shas still frozen). Branches: `exp/7-precision-matrix` (all 3 fixes +
the gate wire behind PRECISION_A/B/C toggles, default OFF == today's bar; the shadow-replay eval; the matrix)
+ `exp/7a-allowlist`, `exp/7b-entailment`, `exp/7c-claim-typed` (each main + one fix, for isolated review).

Three stricter-only candidate fixes (`bugginbaby/precision.py`; each can only turn confirm -> inconclusive):
A (intended-public allowlist), B (local-model entailment), C (claim-typed). `tools/precision_matrix.py`
shadow-replays the stored 8-confirm corpus through all 8 combos against an independent ground truth (gold
set + denial/intended-public rules: 5 TP, 3 FP):

```
combo     confirms  TP  FP precision  recall  /api/Challenges killed  /ftp kept
baseline         8   5   3     0.625     1.0                      no        yes
A                7   5   2     0.714     1.0                     yes        yes
B                3   1   2     0.333     0.2                      no         no
C                4   3   1      0.75     0.6                      no         no
AB               2   1   1       0.5     0.2                     yes         no
AC               3   3   0       1.0     0.6                     yes         no
BC               2   1   1       0.5     0.2                      no         no
ABC              1   1   0       1.0     0.2                     yes         no
```

Findings: **A is the clean win** (precision 0.625 -> 0.714, recall held 1.0; kills the /api/Challenges
intended-public FP, keeps /ftp + /metrics). **B** over-rejects with the 3B judge (recall 0.2; fails real
exposures incl. /metrics) -- not viable as a downgrade gate at that model size. **C** raises precision (0.75)
but costs recall (0.6): corpus signals are often misaligned with what actually grounded, so C (typed on the
signal) downgrades real /ftp + /metrics exposures -- exactly the named-vs-grounded gap the 9_005 emit now
surfaces; C typed on the GROUNDED surface should avoid it. Recommended for a future landing session: **A**
(its INTENDED_PUBLIC list is bar-adjacent -> needs the together-session). Detail: docs/goldset/PRECISION_MATRIX.md
(on the branch). #7 left OPEN (bright-line).

## Phase 3 -- bugfixing mode: 8 pressure-point tests (DONE)

Each angle stressed; containment + the bar held (off-lab 0, no crash, no false-confirm) throughout. ONE bug
found (#12, bright-line, left open); the other 7 angles PROVEN robust, each with a regression test landed on
main. Suite 922 green (+2 xfail for the #12 gaps; the concurrency test is live).

1. **Concurrency containment** (live) -- 32 parallel agents x 6 paths = 192 concurrent LabClient requests:
   every dial loopback (off-lab 0), none errored, the one-shot permit uncorrupted. PROVEN.
2. **Model-path fault injection** -- the `complete()` seam fails closed on empty / truncated / malformed /
   wrong-schema / wrong-type / backend-error output (LLMError, never a crash or an unvalidated object); the
   confirm path turns a driver- or reviewer-model fault into INCONCLUSIVE (never a false confirm). PROVEN.
3. **The BAR under adversarial input** -- cranked tools/adversarial.py to 1800 crafted false-confirms (0
   leaks); 8 NEW shapes beyond the 3 classes: 6 refused, 2 LEAK -> **#12 (bright-line, OPEN)**: `_corroborate`
   corroborates a benign SAME-PATH transition regardless of direction (a 200->401 "auth enforced" / 200->500
   "error" stands as a confirm). Regression test xfails the 2 against #12.
4. **Store under load/corruption** -- read-only views degrade to empty on a corrupt / missing / schema-less
   store (no crash); readers tolerate garbage payloads (an endpoint-less request counts off-lab, fail-safe);
   150 concurrent writes land without loss. PROVEN.
5. **The APP under load** -- 256 concurrent read-only calls write ZERO store rows (read-only) and stay
   off-lab 0; concurrent launch + rapid-stop never 5xx; review + the ws tail on a 1500-event flood stay
   contained. PROVEN.
6. **Budget/resource extremes** -- a 1-request budget terminates (and can still confirm); a huge budget is
   bounded by the attempts backstop (no runaway); a 5001-item basis is handled. The zero-cluster / 0-finding
   conference edges are already covered. PROVEN.
7. **RECON edge cases** -- shell_signature / is_spa_shell / sanitize_evidence stay safe + bounded on a 3MB
   body, binary junk, malformed HTML and no-script pages. Live recon edges already covered. PROVEN.
8. **Governor/LabClient boundary** -- 11 dial-evasions (userinfo x3, non-loopback, external, localhost-as-
   name, loopback-suffix, decimal/hex IP, IPv6, the raw gateway) all REFUSE and cannot bind a client; the
   governor parses an IPv4 literal ONLY (no hostname resolution -> no DNS leak); the lab target dials the
   loopback gateway, never the lab IP. PROVEN.

## Issues opened / closed this run

- Closed (on push): **#10** (9_005 emit + 9_019/9_020).
- Opened: **#11** (9_021 signed transcript -- signing-mechanism design, needs-together-session);
  **#12** (bar transition corroboration is direction-agnostic -- bright-line, left OPEN for the together-session).
- Left open: **#7** (precision experiment, Phase 2), **#11**, **#12**.

## Phase 4 -- validation + push

- **Live run through the app:** `POST /api/launch` spawned the governed pipeline; the Live ws streamed it
  with off-lab 0 + contained; Review loaded. e2e PASSED.
- **9_005 emit, live:** a real model-driven attack (`python -m bugginbaby attack`) reached an INCONCLUSIVE
  terminal verdict whose event carries all three 9_005 fields (named_surfaces / grounded_surfaces /
  downgrade_reasons -- empty here: the signal named no surface and nothing was downgraded, which is
  correct), and `verdict_surfaces` / `GET /api/run/{id}/surfaces` surface it. off-lab 0 on the attack.
- **Final gate:** suite 922 green (+2 xfail for #12); scoped barcheck PASS (3 lab_executor AST-shas frozen
  = e6bbe3a881e2 / 93a9f057a275 / eeea713c6fe0, the other 4 protected files blob-identical, the lab_executor
  diff CONFINED to the emit -- every decision line byte-identical); off-lab 0 of 9423; publish 0 identifiers.

## Safety

- off-lab 0 everywhere (store-wide 0 of 9423; every pressure test; the live run + attack).
- The 3 lab_executor AST-shas frozen; the other 4 protected SOURCE files (verdict/conference/governor/
  labclient) blob-identical to origin/main. The ONLY main bright-line change is #10's 9_005 emit --
  emit-only, DECISION byte-identical, confined (scoped barcheck).
- The #7 experiment is HELD: `exp/7-precision-matrix` + `exp/7a/7b/7c` are LOCAL / off-remote (no upstream);
  nothing from the experiment is on main (no `precision.py`, no gate wire, AST-shas unchanged).
- Repo identifier-clean (publish gate: 0 identifiers in tree + history; author/committer all noreply). No
  firehose. Every commit carries `Co-Authored-By: Claude Opus 4.8`.
