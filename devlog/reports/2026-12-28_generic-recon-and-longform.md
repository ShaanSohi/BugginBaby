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
- **confer watchdog** (`__main__.py`): `stall_window` 420->900 s (> the slowest 7B planner call, so a healthy
  slow confer is not falsely aborted) + `ceiling` 7200->86400 s (24 h runaway backstop). The true-stall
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
