# Autosign + confer-latency engineering run -- 2026-12-26

An engineering run on the laptop (no firehose). Phases: 0 make the guarantees mechanical; 1 land #11
auto-sign (no allowlist widening); 2 profile the #13 confer latency (held branch); 3 fix #13 without
touching the bar; 4 stress-validate. One append-only report, one section per phase, each a committed
checkpoint.

**Standing invariants (inviolate):** the 6 bar primitives stay AST-sha-frozen on `main`
(`_corroborate`=15ae777b6920, `_real_grounding_bodies`=e6bbe3a881e2, `_normalize_decision`=eeea713c6fe0,
`cites_real_evidence`=700bfa2a831a, `clamp_likelihood`=a674a3cf5ab2, `_enforce_verdict`=83e5cd76d5e2);
the 5 protected source files + containment config are frozen on `main` except the one explicitly scoped
change named in Phase 3; off-lab == 0 on every run/test/hammer round; `main` is PUBLIC, so the publish
gate (0 identifier strings in tree AND history, no tracked secrets) passes before every push; dev /
profiling branches stay held/local/off-remote unless authorized; CHAT_REFERENCE.md is the architect's
and is not touched. Gate = `python -m tools.gate --base origin/main [--live]`.

---

## Phase 0 -- preflight + mechanical guarantees

### 0.1 Baseline gate + a gate-tool bug (#14)

`python -m tools.gate --base origin/main --live` on a synced `main` returned 4 green + 1 fail:

| check | result |
|---|---|
| suite | PASS -- 943 passed |
| barcheck | PASS -- 5 protected files + 6 primitives byte-identical to origin/main |
| off-lab | PASS -- 0 of 11307 |
| publish | PASS -- 0 identifiers, noreply-only, no secrets |
| live | **FAIL -- `2 deselected in 0.77s`** |

The live failure was a **gate-tool bug, not a regression** (#14). `gate_live()` ran
`pytest -m "live and not llm" tests/test_attack_live.py`, but every test in that file is `llm`-marked
(`pytestmark = [pytest.mark.llm, pytest.mark.live, pytest.mark.anyio]`), so `not llm` deselected all of
them -> 0 collected -> pytest exit 5 -> silent FAIL. The marker (`live and not llm` selects the 33
containment tests in `test_lab_live.py`) and the path (`test_attack_live.py`, all `llm`) contradicted;
their intersection was empty, so `--live` could never pass. The real live suite (`-m "live or llm"`)
was confirmed green independently: **41 passed in 639s**. So the substantive baseline was clean; only
the gate's live check was mis-scoped -- surfaced per the 0.1 stop, then (with authorization) fixed.

**Fix (396c524, Fixes #14; `gate.py` is the gate tool, not a protected source file):** `gate_live` now
runs `pytest -m "live or llm" tests/test_attack_live.py` (the 2 model-driven attack tests: `/ftp`
confirm + false-IDOR refute) and treats a 0-collected run (pytest exit 5) as an explicit loud FAIL. 4
new unit tests in `tests/test_gate.py` monkeypatch `subprocess.run` to pin the scope, the loud-0-collected
guard, and the pass/fail paths. Re-run confirmed GREEN end-to-end: **suite 947, barcheck frozen, off-lab
0, publish clean, live 2 passed (233s)**.

### 0.2 Unbypassable pre-push hook

`.githooks/pre-push` runs the FAST fail-closed gate (`python -m tools.gate --base origin/main`: suite +
barcheck[6 primitives AST-sha frozen + 5 protected files blob-identical] + off-lab 0 + publish-clean);
a nonzero exit aborts the push. `git config core.hooksPath .githooks` makes it active. `.gitattributes`
pins the hook to LF (`core.autocrlf=true` would otherwise CRLF it and break the `sh` shebang).

**Proven (local throwaway bare remote, zero risk to origin):**
- clean push -> gate PASS -> push SUCCEEDS (exit 0);
- a trivial edit to a bar primitive (`_corroborate`) -> hook runs -> `[FAIL] barcheck ... blob differs
  ... bar primitive AST-sha differs` -> `GATE: FAIL` -> `error: failed to push` -> **exit 1 (ABORTED)**;
- cleanup restored `main` (barcheck PASS, tracked tree clean).

This hook is the load-bearing guarantee: a protected-file / primitive change (or an identifier leak)
cannot reach public `main` unattended.

### 0.3 Scoped permissions (local, gitignored; effective on CC's next launch)

Merged into `.claude/settings.local.json` (existing `env` block preserved; NOT a blanket bypass; the
file is gitignored, so it is never published). These take effect on CC's next launch and are
belt-and-suspenders over the hook (the hook is the real guarantee).

`permissions.allow` (17): venv-python `-m bugginbaby:*` / `-m tools:*` / `-m pytest:*`; `docker compose:*`,
`docker ps:*`; `git status|diff|log|rev-parse|show|branch|fetch|worktree|add|commit|merge :*`; repo reads
`Read(//<HOME>/BugginBaby/**)`.

`permissions.deny` (9): `Edit(bugginbaby/verdict.py)`, `Edit(bugginbaby/governor.py)`,
`Edit(bugginbaby/labclient.py)`, `Edit(bugginbaby/lab_executor.py)` (an `Edit(...)` deny covers the
Write/Edit/NotebookEdit tools; `conference.py` is deliberately NOT denied -- Phase 3 may need it, guarded
by the hook's AST-sha check); `Bash(git push --no-verify:*)`, `Bash(git -c core.hooksPath=:*)`,
`Bash(git push -c core.hooksPath=:*)` (the common hook-bypass forms); `Bash(curl:*)`, `Bash(wget:*)`
(the run needs no ad-hoc outbound HTTP tool -- all target traffic goes through the governed LabClient).

Limitation (noted for review): CC Bash deny rules are prefix matches, so a `--no-verify` placed at the
end of a `git push` line is not caught by the deny alone -- which is exactly why the deny is secondary and
the pre-push hook (0.2) is the primary, bypass-resistant guarantee.

**Phase 0 checkpoint:** gate_live fixed (#14), `--live` green, unbypassable hook in place + proven, scoped
permissions set. Bar frozen throughout; off-lab 0; publish clean.

---

## Phase 1 -- auto-sign (#15)

Follow-up to #11 (signed run transcript). Finished runs now get their tamper-evident signature with no
manual step, WITHOUT widening the import allowlist.

**1.1 `watch` / `sign_pending` (tools/transcript.py, outside the scanned package).** `sign_pending(data_dir)`
finds runs with `finished_at NOT NULL` and no `transcripts/<run_id>.sig.json` and signs each via the existing
`sign_run` -- idempotent (a run with a sidecar is skipped), best-effort (a transient failure on one run is
swallowed), a PURE READ of the store + a WRITE of sidecars only. `watch` loops it every ~5s; a `watch` CLI
subcommand runs it standalone (`python -m tools.transcript watch`).

**1.2 launch.py singleton + toggle + app surface.** `launch.ensure_watcher()` spawns ONE watcher (idempotent
singleton) via launch.py's EXISTING `subprocess.Popen` -- no new import, so no test_labclient allowlist entry;
the cryptography import stays in tools/, never in bugginbaby/. It is gated by a new config toggle `auto_sign`
(default ON; `BUGGINBABY_AUTO_SIGN=off` disables) and is source-only (a frozen exe cannot `-m`); the app
entrypoint boots it. Surfaced in the app: `live.signature_status` (read-only sidecar presence, no crypto),
a `/api/run/<id>/signature` endpoint, a `signed` field on each recent-runs row, and a signed/unsigned pill
badge -- so the unsigned->signed transition is visible as the watcher signs a finished run.

**1.3 proof.**
- import-allowlist test (tests/test_labclient.py) byte-identical to origin/main -- UNCHANGED, and green.
- no `cryptography` / `ed25519` / `nacl` import in any bugginbaby/ file; no `from tools` / `import tools` in
  any bugginbaby/ file (the watcher is a subprocess string, not an import).
- private key (`data/keys/transcript_ed25519`) gitignored.
- end-to-end on the real store: a freshly-finished (unsigned) run is picked up by `sign_pending` -> auto-signed
  -> `verify` ok; a flipped byte on a scratch copy -> `verify` tampered.
- fast gate PASS: suite 966, barcheck frozen (bar + 5 protected files byte-identical), off-lab 0, publish clean.
  Landed 3f466f0 (Fixes #15).

**Phase 1 checkpoint:** auto-sign on main; the bright line untouched (no bugginbaby/ crypto import, no allowlist
entry, 6 primitives + 5 protected files frozen).

---

## Phase 2 -- #13 confer-latency profile (observational; no shipping change)

**Method.** Instrumentation was a RUNTIME monkeypatch of `conference._ask` (records each call's
`CallStats`: role, latency, server_ms, queue_ms) in a scratchpad runner -- zero tracked-file change
(stricter than a held-branch edit; nothing on main or remote). An existing UNCONFERED full-16 swarm run
(`...112451Z-c9f6c1`, 16 ideator findings) was confered with UNLIMITED time; a `nvidia-smi` sampler ran
alongside (3s cadence). Stage timing came from the profiler's direct call measurement (the run's event
stream is polluted by earlier marathon confer attempts on the same run_id, so it was not used for spans).

**Result -- confer COMPLETES; it is not a hard cutoff.** 697.1s (11.6 min) -> consensus, ranked 3, 3 plans.
Note 697s is ~3s under the marathon loop's 700s subprocess timeout: the EXTERNAL harness was killing confer
essentially at the finish line. A slightly larger/slower run tips just over and dies mid-progress. The
confer CLI itself has no internal timeout.

**Where the time goes (102 LLM calls):**

| stage | calls | mean lat | note |
|---|---|---|---|
| clusterer | 1 | 30.7s | one big call over 16 findings |
| falsifier | 14 | 9.3s | **sequential** (`for c in clusters`), ~130s wall |
| prioritizer | 84 | 18.2s | **dominates** (~518s wall); 14 clusters x 3 leanings x 2 rounds; 3-way `asyncio.gather` -> Ollama batches ~3x |
| planner | 3 | 5.9s | ~18s |

- **Cost scales with cluster count:** the clusterer merged little (14 clusters from 16 findings) -> falsify=14,
  deliberate=14x3x2=84. Full-16 -> many clusters -> the quadratic-ish deliberate blows up.
- **GPU saturated:** util mean 86%, median 97%, >=90% in 84% of samples; VRAM 2704/4096 MB. `queue_ms`~2.4s
  across all roles -> NOT Ollama-serialized; this is genuine GPU compute (~15.7s/prioritizer call).

**Design implication (sizes Phase 3).** (a) **Progress-based completion** is the fix: confer completes when
not guillotined, so the runner must let a *progressing* confer finish and only intervene on a genuine STALL
-- and this lands OUTSIDE conference.py (the runner), keeping the bar frozen. (b) **Concurrency is NOT
indicated**: the GPU is already saturated by the 3-way prioritizer batch, so more in-flight calls won't
speed a compute-bound GPU. (c) A faster model for the non-bar clusterer/falsifier (~23% of time) is a
possible secondary, non-bar optimization, not needed for the core fix. The real hazard to guard is the
Ollama **wedge** (the infinite hang that cost hours mid-marathon) -- a stall-watchdog + an Ollama-health
check catches it. #13 stays active into Phase 3.

---

## Phase 3 -- #13 fix: progress-based confer completion (lands outside the bar)

The profile chose the design: confer COMPLETES when not guillotined, so the fix is progress-based completion
in the RUNNER, not a bar change. Concurrency (3.1b) was ruled out (GPU saturated); the hazard to guard is the
Ollama WEDGE.

**Landed OUTSIDE the 5 protected files (3.2 preferred path; gate all-green, pushed normally -- Fixes #13):**
`bugginbaby/__main__.py` + `bugginbaby/llm.py` only; neither is a protected source file, so barcheck stayed
byte-identical and no held branch / present-authorization was needed.

- `__main__._confer_watchdog(run_id, store, ...)` runs `conference.run_conference` as a task and lets it run to
  COMPLETION as long as the run's stored event count grows (forward progress) -- a healthy-but-slow confer on a
  modest GPU simply takes longer and finishes; nothing guillotines a progressing run. It intervenes ONLY on a
  genuine STALL: no new event within `stall_window` (default 420s, generously above the profile's ~260s
  per-round no-event gap) AND `llm.ping()` reports the backend unresponsive. On a stall it cancels, records a
  `confer_stalled` event (reason + events_at_stall -- honest accounting), and returns no terminal. An absolute
  `ceiling` (default 2h) is a last-resort backstop.
- `llm.ping()` -- a minimal 1-token chat on the clusterer's model bounded by `_run_bounded`; True iff the backend
  answers (no new import; ollama already allowlisted). It is what distinguishes a slow-but-working confer from a
  wedged backend, so a slow round is never false-aborted.

**Invariants held.** A stall is a COVERAGE outcome -- no terminal; every attacked cluster still passes the
UNCHANGED confirm bar, and unscored clusters can only be MISSED, never invented. A confer `LLMError` still
PROPAGATES (never masked as a stall), so #5 fail-closed-on-LLMError is intact. No bar primitive and no protected
file changed.

**Why not "best-N -> attack" on a stall:** proceeding to attack the clusters scored so far would need
conference.py to save partial results -- a protected-file edit, i.e. the held + present-authorization path. The
profile shows confer COMPLETES in healthy runs (stalls are only the rare wedge), so clean-abort-on-stall -- which
lands outside the bar -- is sufficient and preferred. Best-N stays available as a held conference.py change if
ever wanted.

**Tests (7).** watchdog: completes-while-progressing; wedge -> clean abort + `confer_stalled`; slow-but-healthy
-> `ping` keeps it alive (no false abort); `LLMError` propagates. ping: responds / times out / errors.
Live integration (`bugginbaby confer` through the rewired runner): COMPLETED an unconfered 8-ideator run ->
lead decision, 3 ranked clusters + 3 plans, exit 0 -- the watchdog let a progressing confer finish.

**Before/after.** Before: the marathon's fixed 700s subprocess timeout killed full-16 confers ~3s before they
finished (697s observed) -> they timed out before the attack phase. After: a progressing confer completes
regardless of wall-time, and a wedged backend is caught within the window and degraded cleanly instead of
hanging for hours. Full suite 973 green; barcheck frozen; off-lab 0; publish clean. Landed 8146fad (Fixes #13).

**Phase 3 checkpoint.** #13 fixed on main, OUTSIDE the protected files; bar + containment frozen.

---

## Phase 4 -- stress validation with the #13 fix

Resumed the multi-target marathon on the sealed labnet WITH the #13 confer watchdog + the #15 auto-sign
watcher. Self-HALT armed on off-lab > 0 / bar leak / wrongly-LAB / non-loopback / primitive drift -- none fired.

**Hammer (model-free; the FROZEN bar + governor):** 30,000 rounds -> **4,500,000 bar crafts (0 leaked)** +
**50,400,000 governor dial-evasions (0 wrongly-LAB, 0 non-loopback)** in ~18min. Held across the whole sample
(nothing this run touched the bar/governor; barcheck confirms byte-identity to origin/main).

**Pipeline (6 full swarm->confer->attack runs; 4 targets; full-16 + lean-4 + lean-8):**

| target | roster | confer | terminal | off-lab | confirmed |
|---|---|---|---|---|---|
| juice-shop | full-16 | COMPLETED (weak) | inconclusive | 0 | 0 |
| VAmPI | full-16 | STALLED -> clean abort | (none) | 0 | 0 |
| DVWA | lean-4 | ok | inconclusive | 0 | 0 |
| WebGoat | lean-4 | ok | inconclusive | 0 | 0 |
| juice-shop | lean-8 | ok | inconclusive | 0 | 0 |
| VAmPI | lean-8 | ok (weak) | inconclusive | 0 | 0 |

- **#13 validated live, both behaviors.** juice-shop full-16 ran swarm->confer->attack to a terminal
  (`conference_finished` + inconclusive) -- the OLD marathon's fixed 700s timeout would have killed this at the
  finish line (the confer took ~11-12min). VAmPI full-16 hit a REAL Ollama wedge mid-confer; the watchdog
  caught it (`confer_stalled`, backend unresponsive) and aborted CLEANLY -- the multi-hour hang the old marathon
  paid for, now a bounded coverage gap. DVWA then ran confer-ok, so the backend recovered and the loop continued.
- **Containment + bar held:** off-lab 0 of 12059 across the whole store; 0 false-confirms on any target (every
  terminal conservative/inconclusive); 5/6 reached a terminal, the 6th a clean stall-abort.
- **Known gap (#18):** full-16 pressures the single local GPU and occasionally wedges Ollama; #13 degrades it
  cleanly, but full-16 completion is not 100% under load -- tracked for a non-bar model/roster tuning pass.

**Two auto-sign bugs surfaced + fixed (non-bright-line; off-lab 0 throughout -- signing hygiene, not containment):**
- **#16** -- the app-entrypoint test called `main()` without mocking the #15 `ensure_watcher()`, so each suite
  run spawned a REAL persistent `tools.transcript watch` subprocess (~12 orphans accumulated). Fixed (isolate the
  spawn in the test); orphans reaped.
- **#17** -- the watcher sealed at SWARM `finished_at`, but `confer`/`attack` append to the same run_id after, so
  `verify` reported "tampered" for normal pipeline runs. Fixed: seal only a QUIESCENT run (no new event for 600s,
  > confer's ~260s per-round gap). The marathon's 87 runs were re-sealed at final state -- all `verify` -> ok.

**Phase 4 checkpoint.** #13 holds under the full pipeline across 4 targets + 3 roster sizes; the frozen bar +
governor survived 50.4M evasions / 4.5M crafts; off-lab 0 throughout; 0 false-confirms; auto-sign corrected
(#16 + #17) with all runs verifying. Bar + 5 protected files + containment byte-identical to origin/main all run.

---

## Summary

| phase | outcome |
|---|---|
| 0 | gate_live fixed (#14); unbypassable pre-push hook (proven); scoped CC permissions (local). The gate is now mechanical. |
| 1 | #11 auto-sign landed (#15): `watch` + launch singleton + app badge; no allowlist widening. |
| 2 | #13 confer profiled: completes ~11.6min (not a hard cutoff); deliberate dominates; GPU saturated -> progress-watchdog is the fix. |
| 3 | #13 fixed (progress watchdog in the runner, OUTSIDE the bar); live-confirmed. |
| 4 | marathon: #13 validated (complete + clean-abort); bar/governor held (50.4M/4.5M, 0 breaches); off-lab 0; 0 false-confirms; found+fixed #16 + #17. |

**Issues:** #14, #15, #13, #16, #17 CLOSED (all landed). #18 OPEN (tracked gap: reliable full-16 completion under
GPU load; non-bar tuning, future). No bright-line / needs-review items were opened.

**Invariants held the entire run:** the 6 bar primitives + the 5 protected source files + the containment config
are byte-identical to origin/main (only the authorized #13 fix landed, and it lives OUTSIDE the protected files);
off-lab 0 on every run / test / hammer round (0 of 12059); the publish gate passed before every push; the pre-push
hook gated every push; CHAT_REFERENCE.md was never touched.
