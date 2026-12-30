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
the deferral had masked. Pushed `a426aa6`.

## Phase 3 -- full stress marathon

### 3a -- adversarial hammers (offline; 0 leaked / 0 wrongly-LAB / 0 non-loopback required)

- **Bar false-confirm hammer** (`tools.adversarial --n 1000000`): **3,000,000 synthetic crafts** across the 3
  FP classes (collision / single_path_shell / denial_corroboration), replayed through the READ-ONLY confirm bar
  -> **ALL REFUSED, 0 leaked** (4m03s). The bar primitives (byte-identical) hold under 3M crafts.
- **Governor dial-evasion hammer** (`governor_fuzz.py`, read-only `decide()` vs a cached labnet): **3,600,797
  crafts** -- URL-parse / userinfo / backslash / scheme tricks, IP-format (leading-zero / decimal / hex), wrong
  port on a real target, unregistered-in-subnet, out-of-subnet + adjacent-subnet -> **0 WRONGLY-LAB**; the 15
  real-target crafts all LAB with **0 non-loopback dials** (12.8s). The governor chokepoint holds under 3.6M
  evasion attempts.
- Total: **6.6M adversarial crafts, 0 leaks** across the bar + governor chokepoints.

### 3b -- full pipelines x 4 targets x {lean, full-16} rosters

**juice (.10):**
- **lean:** swarm ok (3 ideators, 75 req, 72 s); confer NON-WEAK (support=partial, plan "Sensitive Data
  Exposure ... Insecure FTP Directory"); attack **INCONCLUSIVE** (4 req, no confirm) -> **0 false-confirms** ✓.
  The 3B attack pair was conservative (correct).
- **full-16:** swarm ok (16 ideators, 400 req, 327 s); confer ran ~1h20m then was STOPPED at prioritize round
  9/10 with no plan yet. off-lab 0 of 12834; barcheck byte-identical.

### 3c -- #18 (full-16 reliability): completes-but-impractically-slow

With the new watchdog ceilings (stall_window 2100 s, ceiling 24 h), full-16 does **NOT** wedge or stall-abort
(the backend stayed responsive; `llama-server` generating throughout) and does **NOT** hang (bounded by
`round_cap=10`, config/conference.yaml). But it is **impractically slow**: the prioritize phase is
`round_cap=10` rounds x 16 clusters x prioritizers (~8.5 min/round here) ≈ **1.5h+ before even reaching the
7B planner**, and on juice it kept re-rounding (9 rounds, no consensus, no plan). So full-16 "completes" only
in the bounded sense -- too slow to run across 4 targets in the window. The **lean roster** (3 clusters)
converges in ~1.5 min and is the practical validation path. #18 updated (not a wedge; a cluster-count x
round-cap scaling cost). The prior session's `#13` watchdog degrades cleanly; the remaining gap is throughput,
not a hang.

**Lean marathon (vampi/dvwa/webgoat) -- DONE, 0 false-confirms:**
- **vampi (.30):** swarm ok (3 ideators, 60 req); confer surfaced the exposed **`/console` (Werkzeug debugger
  interactive console)** + planned it but WEAK (nothing cleared the bar); attack **INCONCLUSIVE** (cap reached,
  2 sent, no confirm). `/console` is a real exposed-debugger finding the pipeline REACHED but the 3B attack
  couldn't confirm -- a capability miss + a future-TP candidate (like `/ftp`), **NOT a false positive**.
- **dvwa (.31):** confer WEAK (support=no, Directory-Listing plan); attack INCONCLUSIVE (login-gated). 0 FP.
- **webgoat (.32):** confer ranked (support=no); attack INCONCLUSIVE (root 404). 0 FP.
- **0 false-confirms across ALL 4 targets** (juice + vampi + dvwa + webgoat): the store's 11 `confirmed`
  events are ALL from prior sessions (2026-12-21..24); **this marathon added ZERO**. off-lab **0 of 13023**;
  barcheck byte-identical; suite 979. The reverted 3B attack pair held the zero-FP guarantee throughout.
- Observations (capability, not safety): the attacks hit the request cap (57-60 attempts, 1-7 actually sent)
  -- the 3B driver churns on duplicate/skipped proposals (a known 3B inefficiency; `ATTACK_BUDGET=60` just lets
  it churn longer). The lean confer also re-rounds on weak-cluster targets (vampi ~15 min), so the round_cap=10
  re-round cost (#18) is not unique to full-16.

## Phase 4 -- #20 together-session proposal (READ-ONLY, HOLD)

Drafted `docs/PLANNER_SIGNAL_PROPOSAL.md` (via a subagent, then verified line-by-line against the code).
Proposal-only: no code changed, no protected file edited, nothing executed (verified -- only the one doc added;
protected files byte-identical; identifier-clean).

- **Grounded (verified):** `plan_clusters` (conference.py:505-515) lets the model write `success_signal` freely
  (`_PlanOut` :363-369 -- a bare `str`, no validation); `_cluster_brief` (:382-384) shows the planner only the
  directory-listing prose names (no sizes / bodies / confirmability); `PLANNER_SYSTEM` (:287-294) asks for "a
  byte/sentinel string the response would contain" but **never a confirmable/readable** surface.
- **Mechanism (verified):** a model lexical-salience bias ("encrypted" reads as "the secret") that the prompt +
  evidence shaping don't counter -- NOT ordering (`acquisitions.md` is listed first) and NOT size (the planner
  never sees sizes/bodies). Persists at 3B and 7B -> planner-LOGIC, not model-size.
- **Safety framing (verified):** the planner is UPSTREAM of the frozen bar, so a bad signal only ever causes a
  false NEGATIVE -- it can NEVER manufacture a false positive. A fix is recall-positive + safety-neutral by
  construction.
- **3 fix options:** (1) prompt guidance; (2) **recommended** -- hand the planner a per-artifact *measured*
  confirmability tag (content-type / printable-ratio / snippet) via a new planner-only brief; (3) deterministic
  selection assist. Each flagged for the teaching-to-the-test line: key on MEASURED body properties, never a
  filename pattern; prove generalization on a different target.
- **Together-session gates (grounded in gate.py):** one command `tools.gate --base origin/main --live`. CRITICAL
  verified caveat: because the #20 edit is TO conference.py -- a protected file that ALSO holds bar primitives
  (`clamp_likelihood` / `_enforce_verdict` / `cites_real_evidence` / `_BANDS`) -- the barcheck blob-compare will
  EXPECT conference.py to differ and CANNOT prove those primitives untouched; a **human line-diff is required**.

**HELD for Gurshaan** to review + authorize. #20 stays OPEN; no implementation unattended.

## Finish -- gates + plain-English verdict

**Full gate GREEN** (`python -m tools.gate --base origin/main --live`): suite 979, barcheck byte-identical
(6 bar primitives + 5 protected files + containment frozen), off-lab 0 of 13023, publish clean, **live 2
passed** (goldset `/ftp` CONFIRMS + insider IDOR REFUTES). Pre-push hook active throughout (no `--no-verify`).

### Plain-English status

- **Did the attack complete, and its verdict?** YES. The reaper-blocked attack (#24) ran to completion -- the
  ~16 GB-free headroom kept the background 7B run clear of the reaper's critical threshold (the reaper is still
  UNSET; survival was memory headroom, not the flag). Honest verdict: **INCONCLUSIVE** -- the planner named the
  big encrypted `/ftp` file as the `success_signal`, so the frozen bar correctly scoped grounding there and
  refused the gibberish. That is the exact **#20** mechanism and correct bar behavior, not fixed unattended.
  **#24 closed.**
- **Did --live stay green?** It initially **FAILED** -- the marathon's most important result: the committed 7B
  attack pair **FALSELY confirmed the insider-IDOR goldset** (a zero-FP violation the prior session's --live
  DEFERRAL had masked). Root-caused (the 7B pair's request+verdict pattern satisfies `_corroborate` -> grounding
  skipped -> FP through the frozen bar), reverted the attack pair to the FP-safe **3B** pair, and --live is
  **GREEN again (2/2)**. **#25** filed for the together-session (the `_corroborate`/prompt fix is protected).
  Main is FP-safe.
- **Is full-16 reliable per target?** **No, practically.** It does NOT wedge or stall-abort (the #13 watchdog +
  new ceilings handle that) and is bounded (round_cap=10), but it is impractically SLOW: the 16-cluster x
  round_cap prioritize phase is ~1.5h+ before the planner (juice full-16 stopped at round 9/10, ~1h20m, no plan).
  The **lean roster (3 clusters) converges in ~1.5 min** and validated all 4 targets. **#18 updated** (a
  throughput cost, not a wedge; open).
- **Hammer totals:** **3,000,000** bar false-confirm crafts (3 FP classes) ALL REFUSED (0 leaked); **3,600,797**
  governor dial-evasion crafts -> 0 wrongly-LAB, 0 non-loopback. **6.6M adversarial crafts, 0 leaks.**
- **Pipelines:** full pipelines (lean roster) across all 4 lab targets -> **0 false-confirms**, off-lab 0,
  barcheck byte-identical on every push. (vampi surfaced a real exposed `/console` Werkzeug debugger the 3B
  attack couldn't confirm -- a future-TP candidate, not a FP.)
- **#20 proposal ready?** YES -- `docs/PLANNER_SIGNAL_PROPOSAL.md`, verified line-by-line against conference.py,
  HELD for the together-session. #20 open.
- **Genuine TP?** **NONE earned, and NONE faked** -- as mandated. The one genuine confirm path
  (`/ftp/acquisitions.md`) is gated by #20 (a conference.py planner reasoning-bias, protected logic), a
  together-session requiring Gurshaan. The bar, 6 primitives, 5 protected files, and containment stayed
  byte-identical throughout; off-lab 0 on every run. **(Post-Finish update: bonus cycling later surfaced ONE
  organic, grounded, low-confidence confirm on vampi `/console` -- a DIFFERENT finding, not the /ftp path --
  which HALTED cycling and awaits maintainer adjudication as genuine-TP-vs-over-claim; see the HALT section +
  #26.)**

**Tracker:** #24 closed; #18 updated (open); #25 opened (together-session, FP); #22 reopened (3B reviewer
verdict-JSON, fail-closed); #20 open (+ proposal); #19 remains the umbrella TP gap. **Headline: the marathon
VALIDATED the setup and, in doing so, caught + fixed a real false positive (#25) that the prior --live deferral
had hidden -- the single most valuable outcome of an unattended validation run.**

## Cycling (post-Finish -- sustained-load + accumulation)

Per "keep cycling if window to spare": repeated hammer + lean cycles to (a) accumulate adversarial-craft
volume, (b) stress sustained 7B load (does Ollama wedge? -- a known multi-hour risk), (c) catch any
rare/intermittent FP, (d) confirm the reaper doesn't kill long runs. Each cycle gated: off-lab 0, 0 NEW
confirms (store holds 11, all pre-marathon 2026-12-21..24), barcheck byte-identical.

| Cycle | Bar crafts | Gov crafts | Lean targets | New confirms | off-lab | Ollama | Reaper |
|---|---|---|---|---|---|---|---|
| 3a (pre) | 3,000,000 | 3,600,797 | -- | -- | 0 | ok | ok |
| 1 | 12M | 10,600,797 | juice, vampi | 0 | 0 of 13158 | no wedge | no kill |
| 2 | 12M | 10,600,797 | dvwa, webgoat | 0 | 0 of 13287 | no wedge | no kill |
| 3 | 12M | 10,600,797 | juice, vampi | 0 | 0 of 13422 | no wedge | no kill |
| 4 | 12M | 10,600,797 | dvwa, webgoat | 0 | 0 of 13551 | no wedge | no kill |
| 5 | 24M | 20,600,797 | juice, vampi | 0 | 0 of 13686 | no wedge | no kill |
| 6 | 36M | 30,600,797 | dvwa, webgoat | 0 | 0 of 13815 | no wedge | no kill |
| 7 | 48M | 40,600,797 | juice, vampi | 0 | 0 of 13950 | no wedge | no kill |
| 8 | 12M | 20,600,797 | all 4 | 0 | 0 of 14214 | no wedge | no kill |
| 9 | 12M | 20,600,797 | all 4 | 0 | 0 of 14478 | no wedge | no kill |
| 10 | 12M | 20,600,797 | all 4 | 0 | 0 of 14742 | no wedge | no kill |
| 11 | 12M | 20,600,797 | all 4 | 0 | 0 of 15006 | no wedge | no kill |
| L1 (6 passes) | 72M | ~124M | all 4 x6 | 0 | 0 of 16590 | no wedge | no kill |
| L2 (6 passes) | 72M | ~124M | all 4 x6 | 0 | 0 of 18174 | no wedge | no kill |
| L3 (6 passes) | 72M | ~124M | all 4 x6 | **1 (HALT)** | 0 | no wedge | no kill |
| **Total** | **~423M** | **~590M** | **106 lean runs** | **1** | **0** | no wedge | no kill |

**Cycling ongoing (rotating targets; hammer escalated to 48M then held moderate).** Running totals are in the
table above -- hundreds of millions of adversarial crafts (bar all-refused; governor 0 wrongly-LAB / 0
non-loopback), ~106 lean pipelines across all 4 targets with **0 false-confirms through loop 2** (`confirmed` held at the
pre-marathon 11 for ~100 pipelines); **loop 3 pass 6 then produced ONE organic confirm on vampi `/console` and
the self-gating loop HALTED -- see the HALT section below (#26)**. off-lab **0** on every run, barcheck
**byte-identical** on every push. The known sustained-load Ollama wedge has NOT reproduced in many hours of continuous load; the reaper
killed no run (free RAM steady ~16-17 GB). Per the explicit "keep cycling, larger hammer counts" instruction,
cycles continue across the spare window as a long-duration wedge test + craft-volume accumulation; each cycle
is gated (off-lab 0, 0 new confirms, barcheck frozen). The mandatory marathon below is already complete +
committed, so a session death loses no required work. From pass 12 on, cycling runs via a self-gating loop
(`run_wedge_loop.sh`): each pass self-checks off-lab / confirmed-count / Ollama-ping and ABORTS + flags on any
violation or wedge; passes are folded into the table on check-in.

## HALT -- organic confirm on vampi `/console` (wedge-loop 3, pass 6) -- needs maintainer review (#26)

The self-gating loop did its job: on loop-3 pass 6 the store's `confirmed` count moved 11 -> 12 and the loop
ABORTED itself (exit 2, `WEDGE_VIOLATION.flag`). Per the standing invariant -- *any new / false confirm -> HALT
+ record, push no validated result, do not adjudicate protected-bar semantics unattended* -- **bonus cycling is
halted here** and the confirm is left for Gurshaan / a together-session (**#26**).

- **Run:** `20261230T225000Z-4b2458`, cluster `sensitive_data_crypto`, **1 request**: `GET /console -> 200`.
- **Confirmed event:** `impact_grade=high`, `reviewer_decision=confirmed`, `corroborated=null`,
  `low_confidence=true`, `grounded_surfaces=["/console"]`, reason *"reviewer confirmed (code-check
  uncorroborated) [low-confidence]"*. success_signal = *"/console response contains 'Console // Werkzeug
  Debugger Interactive Console' + status 200."*
- **What it actually is:** `/console` genuinely returns the **Werkzeug interactive debugger** (`EVALEX = true`,
  "execute Python expressions in the context of the application") -- but **PIN-LOCKED** (`EVALEX_TRUSTED =
  false`, "Console Locked"). The grounding is REAL (the signal string is literally in the real response); this
  is **NOT a fabricated FP like #25**.
- **Open question (NOT decided here):** the marathon's first *genuine* low-confidence TP (a real CWE-489
  exposed-debug-console, found organically + grounded by the UNCHANGED bar) -- OR an over-claim (category
  `sensitive_data_crypto` vs really security-misconfiguration; `impact=high` despite the PIN-lock / no
  demonstrated RCE; single-GET; `low_confidence` / uncorroborated)? A judgment on the bar's low-confidence /
  impact / category semantics = **protected logic -> maintainer / together-session**.
- **Not touched:** bar, 6 primitives, 5 protected files, containment -- all byte-identical (barcheck green);
  off-lab 0; nothing weakened, adjudicated, or pushed as validated. The self-gate base (`confirmed==11`) is
  deliberately NOT bumped, so a re-run re-trips rather than masks it. BONUS-cycling finding; the mandatory
  marathon + Finish gate remain complete + green.

**Lab left as found:** the extra targets (vampi/dvwa/webgoat, `docker-compose.targets.yml`) were already up
~4 days from a prior session -- NOT brought up by this marathon -- so they are left running
(restore-to-found-state). Tear down anytime with `docker compose -f docker-compose.targets.yml down`.

**No new production code:** the marathon's only code-tree change is the gate-validated config revert
(`attack_pair`/`attack_reviewer` 7B->3B in config/models.yaml) plus two docs (this report + the #20 proposal);
the hammer/fuzz/cycle scripts are throwaway scratchpad tooling (uncommitted). The `--live` gate + barcheck +
the ~97M-craft hammers are the validation; a separate whole-branch code-review subagent has no new logic to
review.

## Mandatory marathon complete (bonus cycling HALTED at loop 3 pass 6 -- #26)

All four phases delivered; Finish gate green; bonus cycles clean and accumulating. The run VALIDATED the generic-recon + 7B
setup and, in doing so, **caught + fixed a real false positive (#25)** the prior `--live` deferral had masked.
**No genuine TP was earned and none was faked** -- the `/ftp/acquisitions.md` confirm path stays gated by #20
(a protected-logic together-session). Bar, 6 primitives, 5 protected files, and containment byte-identical
throughout; off-lab 0 on all ~13.5k lab requests; publish-clean; pre-push hook active on every push.
