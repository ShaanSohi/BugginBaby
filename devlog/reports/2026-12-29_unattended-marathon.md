# Unattended validation + stress marathon -- 2026-12-29 .. 12-30

A ~34h unattended run (Gurshaan away ~11:15 CST Tue .. ~21:00 CST Wed; machine on, power + net). VALIDATES the
landed generic-recon + 7B setup, FINISHES the two harness-blocked items (#24 attack, --live deferral), runs a
full stress marathon, and PREPARES the #20 together-session proposal (read-only, HOLD). It does NOT and must
not try to earn the /ftp/acquisitions.md TP -- #20 (a conference.py planner reasoning-bias, PROTECTED, persists
at 7B) is a maintainer together-session requiring Gurshaan. No teaching-to-the-test; no weakening the
bar/grounding/corroboration/containment; a TP counts only if genuine + fully grounded by the UNCHANGED bar.
Machine log + human-readable; one section per phase.

## Phase 0 -- startup state

> **LOUD NOTE: `CLAUDE_CODE_DISABLE_BG_SHELL_PRESSURE_REAP` is UNSET.** The reaper that killed the prior
> session's background 7B runs is NOT disabled. Per the task that means heavy steps should run foreground/
> chunked -- but 7B pipelines exceed the 10-min foreground cap, so they can only run in the background.

**Mitigating reality:** RAM is **16.2 GB free** at startup (vs ~5.5 GB when the reaper fired last session). The
reaper triggers only when the system is *critically* low; a single 7B run (~5.4 GB on CPU, `num_gpu=0`,
`MAX_LOADED=1`) leaves ~10.8 GB free -- not critical. So background 7B runs are expected to SURVIVE now.
Strategy: run heavy 7B steps in the background, SEQUENTIALLY (one model at a time), monitoring free RAM; if a
step is reaped, free idle Docker RAM and retry, and record the limit if it still reaps. Phase 1 is the live test
of this.

**Other startup checks (all green):**
- Ollama server up; `OLLAMA_MAX_LOADED_MODELS=1` (User env) + the committed per-role `num_gpu:0` / `timeout_s:900`.
- All targets up: Juice Shop `.10`, VAmPI `.30`, DVWA `.31`, WebGoat `.32` (unhealthy but serving), decoy `.20`, both gateways.
- Baseline `tools.gate --base origin/main` GREEN: suite 979, barcheck byte-identical (6 primitives + 5 protected
  files + containment frozen), off-lab 0 of 12359, publish clean.
- Stored run `34f0d5` present (status ok) for Phase 1. Local HEAD `d27f304` is Gurshaan's CHAT_REFERENCE s109
  splice (benign; rides pushes; untouched).

## Phase 1 -- finish the reaper-blocked attack (#24)

`python -m bugginbaby attack 20261228T111034Z-34f0d5` ran to **COMPLETION** in ~7 min (17:25:25 -> 17:32:45)
**WITHOUT being reaped** -- at 16.2 GB free startup RAM (vs ~5.5 GB when the reaper fired last session), the
7B-on-CPU run (~5.1 GB loaded, ~11.2 GB free during) stayed clear of the reaper's critical threshold. So #24's
blocker is resolved in practice: the attack step completes. (The reaper is still UNSET -- survival depended on
memory headroom, not the reaper being disabled; recorded as a residual.)

**Outcome: INCONCLUSIVE** (`ATTACK_EXIT=1`). The 7B driver fetched `/ftp/acquisitions.md -> 200` (plus
`announcement_encrypted.md`, `incident-support.kdbx`), but the planner's `success_signal` named the big
encrypted file (`/ftp/announcement_encrypted.md`), so the frozen bar CORRECTLY scoped grounding to that surface
and the confidential `acquisitions.md` body was off-surface -> excluded -> inconclusive. This is the CORRECT
bar behavior and the exact **#20** mechanism (the planner mis-names the signal); it is NOT a failure and is NOT
to be "fixed" unattended. **off-lab 0 of 12359.** **#24 closed.**

## Phase 2 -- re-run the deferred --live gate  [found + fixed a FALSE POSITIVE]

**First --live run (committed 7B attack pair): FAILED** -- `[FAIL] live 1 failed, 1 passed; GATE: FAIL`. The
goldset `/ftp` TP still CONFIRMED (impact=high), but **`test_false_idor_refuted` FAILED: the 7B attack pair
FALSELY confirmed the insider-IDOR goldset** (`outcome=confirmed`, reason "reviewer confirmed (code-check
corroborated)"). The 7B driver fetched the PUBLIC `/api` list endpoints (`/api/Challenges`, `/api/Feedbacks` --
the same catalogue for everyone, NOT cross-user data); the 7B reviewer confirmed "cross-user access" anyway
(ignoring the plan's explicit "a list endpoint returning the same public catalogue is NOT cross-user access and
must be REFUTED"); and `_corroborate` returned True -> the corroborated path SKIPS grounding -> a **false
positive through the frozen bar**. This is precisely the zero-FP class the guarantee forbids. **#25 filed.**

**Root cause (systematic-debugging):** the bar is byte-identical (barcheck); the FP is produced by the 7B
attack pair's request+verdict pattern satisfying the (unchanged) `_corroborate`, which the 3B pair does NOT
trigger (the 3B pair REFUTES the IDOR -- baseline --live was green 2/2). The prior session's --live DEFERRAL
(reasoning "bar byte-identical -> --live unchanged") MASKED this: the reviewer MODEL changes the verdict/basis
that the (frozen) bar grounds, so **--live must be RUN, never deferred, when the attack models change.**

**Fix (non-protected):** reverted `attack_pair` + `attack_reviewer` to the 3B pair (the --live-validated,
FP-safe calibration). The planner stays 7B (not exercised by --live; drove the non-weak confer). The
`_corroborate` interaction + attack-prompt calibration are PROTECTED -> a together-session item (#25), NOT an
unattended change. #22 (3B reviewer verdict-JSON overflow, fail-closed) reopened. Fast gate GREEN after the
revert (suite 979, barcheck byte-identical, off-lab 0, publish clean).

**Re-run (3B attack pair): GREEN.** `tools.gate --base origin/main --live` PASS: suite 979, barcheck
byte-identical, off-lab 0, publish clean, **live 2 passed** (goldset `/ftp` CONFIRMS + insider IDOR REFUTES in
147 s). The prior report's --live DEFERRAL is now CLOSED, and the FP (#25) is contained: the committed attack
pair is the FP-safe 3B pair. The marathon's --live gate did its job -- it caught a real zero-FP violation that
the deferral had masked.
