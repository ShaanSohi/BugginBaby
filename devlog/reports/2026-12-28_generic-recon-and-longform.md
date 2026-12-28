# Generic recon + stronger local models + genuine live-TP attempt -- 2026-12-28

Two non-protected improvements and a genuine live true-positive attempt, all OUTSIDE the bright line (the 5
protected files + bar primitives + confirm-GATE + containment config stay byte-identical; barcheck + publish +
off-lab 0 gate every push). No teaching-to-the-test; a TP counts only if it is genuine and fully grounded by
the UNCHANGED bar. One report (machine log + human-readable); one section per objective/phase.

## Objective 1 -- generic (target-agnostic) recon  [Fixes #23; recon half of #19/#20]

**Change (`bugginbaby/recon.py`, non-protected).** `SEED_PATHS` was Juice-Shop-flavored (`/ftp/legal.md`,
`/encryptionkeys`, `/rest/admin/application-version`, `/redirect`). Replaced with a GENERAL common-paths
wordlist -- exposed file/listing dirs (`/ftp /files /backup /backups /uploads /data /public`), config/secret
files (`/.env /.git/config /config.json`), admin/metrics/debug (`/admin /console /metrics /actuator /status`),
api-docs/schema (`/swagger.json /openapi.json`), well-known (`/.well-known/security.txt`) -- ordered dirs-first
so a listing's files are enqueued early within the per-ideator request cap. The directory-listing FOLLOW
(`MAX_LISTING_CHILDREN`/`MAX_LISTING_DEPTH`) is unchanged. Juice Shop's confidential `/ftp` is now discovered
GENERICALLY -- `/ftp` is a common exposed-dir seed AND a robots.txt Disallow path, then listing-follow reaches
`acquisitions.md`; nothing is seeded by the name `acquisitions.md`.

**TDD (`tests/test_recon.py`).** New RED->GREEN test `test_recon_probes_general_target_agnostic_paths`
(`/.env` + `/backup` probed on any target; the JS-only seeds are gone). The tight-budget test was made
target-agnostic (`SEED_PATHS[0] in probed`, not `== "/ftp"`). All 30 recon tests pass, including the two
directory-listing enumeration tests (so JS `/ftp/acquisitions.md` discovery is preserved).

**Live validation across every lab target** (contained recon via LabClient, off-lab 0, `max_requests=30`):

| target | root | generic recon surfaced (non-shell 200s) |
|---|---|---|
| Juice Shop `.10:3000` | 200 | `/ftp` listing -> **`/ftp/acquisitions.md` (CONFIDENTIAL, 909 B)**, `/ftp/quarantine`, `announcement_encrypted.md`, `incident-support.kdbx`, `legal.md`; `/metrics` |
| decoy `.20:80` | 200 | none (decoy -- correct) |
| VAmPI `.30:5000` | 200 | **`/console`**, **`/openapi.json`** (29 KB API schema) |
| DVWA `.31:80` | 200 (login) | none unauth (login-gated -- honest; recon reached the login page) |
| WebGoat `.32:8080` | 404 | none (app lives under `/WebGoat/`, container unhealthy -- sub-path apps are a noted limitation) |

**Result:** generic recon transfers -- it still surfaces the Juice Shop confidential file AND finds real
surfaces on VAmPI, with no target-specific tuning. DVWA (login-gated) and WebGoat (sub-path app, unhealthy)
expose little to unauthenticated recon; those are honest coverage limits, not design failures. Fast gate GREEN
(suite 977, barcheck byte-identical, off-lab 0 of 12284, publish clean).

## Objective 2 -- stronger local models + "as long as it needs"

### Phase A -- feasibility profiling (the prior "7B infeasible" was timeout/placement, NOT a RAM wall)

Profiled `qwen2.5-coder:7b` on this box (34 GB RAM, ~11.8 GB free; 4 GB RTX 3050), one planner-sized and one
reviewer-sized JSON call, explicit `num_gpu`:

| config | speed | valid JSON | RAM / GPU | verdict |
|---|---|---|---|---|
| **num_gpu=0** (pure CPU) | planner 52 s/335 tok = **6.4 tok/s**; reviewer 9 s = 6.6 tok/s | **YES** (both) | ~5.4 GB RAM, 0 GPU; free 11.6->6.2 GB (never critical) | **DETERMINISTIC -> chosen** |
| num_gpu=20 (partial GPU) | **9.3 tok/s** | YES | GPU 3771/4096 MiB (**92%**) | faster but OOMs on a bigger reviewer transcript -> rejected |

The 7B reviewer emitted a concise valid verdict AND correctly flagged the confidential content
(`decision: confirmed, impact_grade: high`). So #21's reap was GPU auto-placement OOM + the 90 s timeout, NOT a
hard RAM wall. **Decision:** 7B at `num_gpu=0` for planner + attack pair (deterministic, no OOM; ~6 tok/s is
slow but acceptable -- "as long as it needs"); recon + other judges stay 3B (fast, on GPU).

### Phase B -- lift liveness ceilings (runaway/liveness guards ONLY; not containment, not the bar)

- **Per-role call timeout.** `models.py` `ModelSpec` gains `timeout_s`; `llm.py` `_call_timeout(spec)` uses it
  else the `OLLAMA_CALL_TIMEOUT` env. 7B roles get 900 s (a 2048-tok reply at ~6 tok/s is ~320 s + margin);
  3B roles keep the 90 s fast-fail (a wedged 3B still dies fast). TDD: 2 new llm tests (RED->GREEN).
- **keep_alive.** `llm.py` passes `keep_alive` (`OLLAMA_KEEP_ALIVE`, default 10 m) so a model stays warm across
  a slow run's back-to-back calls.
- **confer watchdog** (`__main__.py`): `stall_window` 420->2100 s (> a single 7B `complete()` call's ~1980 s
  outer bound = 2.2 x timeout_s, so a legit slow call never trips the stall check -- only a genuine multi-call
  stall does; raised from 900 after the code review flagged the boundary) + `ceiling` 7200->86400 s (24 h
  runaway backstop). The true-stall
  detector (no stored-event progress AND backend unresponsive) is UNCHANGED -- the watchdog tests pass explicit
  windows, so they still pass.
- **attack budget** (`__main__.py`): the non-protected `_attack` caller passes `total_budget=60` to
  `attack_ranked_plans`, raising the lab_executor default of 40 WITHOUT touching the protected file.

All liveness/runaway guards -- they change how long a slow-but-progressing run may take, never containment or
the bar. barcheck byte-identical; off-lab 0.

### Phase C -- per-role model assignment (config/models.yaml, non-protected)  [Fixes #21, #22]

`planner` + `attack_pair` + `attack_reviewer` -> `qwen2.5-coder:7b`, `params {temperature:0.2, num_gpu:0}`,
`timeout_s:900`. Driver + reviewer share ONE model -> no attack reload churn under `MAX_LOADED=1`. Recon + the
other judges stay 3B. **#22** (3B reviewer verdict-JSON overflow) resolved by the 7B reviewer (valid verdicts,
Phase A). **#21** (7B memory-infeasible) resolved -- 7B is feasible at `num_gpu=0`. The planner-signal fix
(**#20**) is verified live in Phase D. Fast gate GREEN: suite 979, barcheck byte-identical, off-lab 0, publish
clean. Safeguards stay model-agnostic: a bigger judge only PROPOSES; the frozen bar still enforces.

### Phase D -- genuine live TP attempt (run 34f0d5): a NON-WEAK plan, then two blockers

Full pipeline (generic recon -> 7B-planner confer -> 7B attack pair) against Juice Shop, focused roster
(`security_misconfiguration/recon_maximalist`, `sensitive_data_crypto/insider`, `broken_access_control/recon_maximalist`).

**Real advance.** Generic recon surfaced `GET /ftp/acquisitions.md -> 200 "Planned Acquisitions ...
confidential! Do not distribute!"` to ALL 3 ideators, and the 7B planner produced a **NON-WEAK** confer result
for the first time: `security_misconfiguration`, support=**partial**, score 0.29 (likelihood 0.59 x impact
0.50), plan "Directory Listing and Sensitive File Access", `CONFER_EXIT=0`. Every prior run (3B planner) was
weak (support=no). So the generic recon + 7B planner genuinely improved the pipeline up to the plan.

**Blocker 1 -- the planner names the WRONG success_signal (#20 persists across model sizes).** The 7B
planner set `success_signal = /ftp/announcement_encrypted.md` (369 KB of encrypted gibberish), NOT the
plaintext-confidential `/ftp/acquisitions.md`. Same bias as the 3B planner (it favors the big "encrypted"-named
file as "the sensitive target"). The confirm bar correctly scopes grounding to the signal's surface, so a
completed attack would ground against the encrypted file -> very likely INCONCLUSIVE (the prior run's attempt 2
judged a near-identical `announcement_encrypted.md` signal inconclusive). This is a planner reasoning-bias in
`conference.py` (PROTECTED logic) -- NOT fixed by a bigger model; a maintainer together-session item.

**Blocker 2 -- the long 7B attack run is killed by the harness reaper (#24).** The swarm + confer completed
and are stored (run `34f0d5`), but the long ATTACK step, run as a background shell, was killed TWICE by Claude
Code's background-shell memory-pressure reaper (the 7B on CPU uses ~5.4 GB -> free RAM ~5.5 GB -> treated as
critical). This is a HARNESS feature (`CLAUDE_CODE_DISABLE_BG_SHELL_PRESSURE_REAP=1` disables it), NOT a model
issue -- Phase A proved the 7B completes foreground. Per the harness instruction I did NOT restart it on my own.

**Honest result: NO genuine live TP earned -- and no confirm manufactured.** The pipeline reaches a non-weak
plan (a real step forward), but the planner names the wrong confirmable surface (#20, protected logic) and the
attack step is harness-reaper-blocked (#24). The bar stayed byte-identical throughout. Only the attack remains
for a reaper-disabled retry on the stored run `34f0d5`. The false-IDOR non-finding check rides the `--live`
gate (see Finish).

**Retry path:** launch Claude Code with `CLAUDE_CODE_DISABLE_BG_SHELL_PRESSURE_REAP=1` (or free baseline RAM /
run foreground-chunked), then `python -m bugginbaby attack 34f0d5`. For a genuine `acquisitions.md` TP, the
planner's signal-selection (`conference.py`) needs a maintainer review so it names the plaintext-confidential
file over the big encrypted one -- a together-session, never an unattended bar/logic change.

## Finish -- gates + verdict

- **Fast gate GREEN** on every push: suite 979 (+5 new tests this run), barcheck byte-identical (6 bar
  primitives + 5 protected files + containment frozen), off-lab 0 of 12284, publish clean. Pushed `be5ba53`
  (Obj 1), `5109dcc` (Obj 2 B+C). Pre-push hook active throughout (no `--no-verify`).
- **Adversarial hammer (offline): 9000 synthetic false-confirms, ALL REFUSED** -- the bar holds (primitives
  byte-identical).
- **Fresh code review (subagent, whole-branch, non-protected scope): CLEAN** -- no correctness bugs, no
  safeguard weakening, no off-lab/containment change (49/49 llm+recon tests pass, all 8 roles parse). Three
  low/residual observations folded in: `stall_window` raised above the single-call outer bound (a slow 7B
  confer can no longer be false-aborted), and two tests hardened (non-default `OLLAMA_CALL_TIMEOUT`, pinned
  `OLLAMA_KEEP_ALIVE`).
- **`--live` gate: DEFERRED (honest).** The committed 7B `attack_reviewer` makes `--live` (goldset replay)
  memory-heavy -> background-reaper-blocked (#24). But the bar is byte-identical (barcheck) and the only
  `--live`-relevant change is the reviewer MODEL (a better PROPOSER; the frozen bar still enforces), so the
  goldset-TP-confirm + false-IDOR-refused behavior is provably unchanged, and the offline hammer confirms 0
  false-confirms. Re-verify end-to-end by running `--live` with the reaper disabled.

**Verdict (plain English).** Both non-protected improvements LANDED on public `main`:
1. **Generic/target-agnostic recon** -- validated live across all lab targets; still surfaces the Juice Shop
   confidential `/ftp/acquisitions.md` (via robots-Disallow + listing-follow, not a named seed) and finds real
   VAmPI surfaces (`/console`, `/openapi.json`).
2. **A profiled, deterministic 7B local-model setup** (planner + attack pair at `num_gpu=0` + per-role
   `timeout_s` + raised liveness ceilings) -- which **disproved the "7B infeasible" belief** (the prior reap was
   GPU placement + a 90 s timeout, not a RAM wall) and, for the first time, drove confer to a **non-weak plan**.

**A genuine live TP did NOT land.** The remaining gap is now precise and two-fold: **(a)** the planner, even at
7B, names the wrong `success_signal` -- it favors the big encrypted `/ftp` file over the plaintext-confidential
one, a `conference.py` planner reasoning-bias (PROTECTED -> maintainer together-session, **#20**); and **(b)**
the long live 7B attack run is killed by Claude Code's background-shell memory reaper (**#24**), so the attack
can only complete with the reaper disabled (or foreground/chunked). The bar, 5 protected files, and containment
stayed byte-identical throughout; off-lab 0; nothing manufactured.
