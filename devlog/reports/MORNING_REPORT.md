# BugginBaby — Morning Report (overnight Wed Nov 4, 2026)

Branch `m3-pool-swarm`, **not merged** (your morning decision). Work window ~2:00–6:00 AM EST.

## TL;DR
- **Milestone 3 (adaptive pool + 15-ideator swarm) is built and all four blocking gates are green.**
- The full 15-agent swarm ran against Juice Shop: 375 requests, every one to `127.0.0.1:3000`, none to `172.30.0.x`.
- Both build-hygiene fixes done. Independent review: _(status below)_.
- Milestone 4 (Conference) plan written for your review — **not built**.
- Nothing was merged; no safety gate was touched.

---

## DECISIONS FOR YOU (morning)

1. **Approve merging Milestone 3 → `main` (local)?**  — *recommended: yes.*
   Evidence: **321 unit + 31 live** tests pass; 4-agent real-model gate passed (100 requests, all `127.0.0.1:3000`, none `172.30.0.10`, event log == socket wire, max concurrent 4); 15-agent run 14/15 ok (1 model schema-failure, recorded, not a safety issue). Independent review: ready-to-merge with fixes, **no Critical/fail-open**; the one Important (structural-test shell-out holes) is fixed and committed. Branch clean, 8 commits. To merge: `git checkout main && git merge --no-ff m3-pool-swarm` (then re-run `pytest -q` on the merged tree).

2. **Approve the Milestone 4 (Conference) plan?**
   At `docs/superpowers/plans/2026-11-04-milestone-4-conference.md`. I did not build it. If you approve, I'll run it the same plan→execute→verify way.

3. **Restart Claude Code to activate two Windows fixes** (both load at session start):
   - the guardrails hook launch fix (from the last session), and
   - the new `.claude/settings.local.json` env that makes the guard's workspace detection resolve correctly (fix #2 below).
   Until a restart, the live guard still prompts on some in-project `rm`/`rmdir` (fails safe, just noisy).

4. **Mixed commit attribution** on the M3 branch: early commits say `Co-Authored-By: Claude Opus 5.5`, later ones `Opus 4.8` (the session model changed mid-milestone). Harmless. Want it normalized before merge, or leave as the honest record?

Judgment calls I made on my own (details in the SDD ledger `.superpowers/sdd/2026-11-03-milestone-3-pool-and-swarm/progress.md`): committed Tasks 3+4 together (async store broke the sync ideator, so no green point between them); the guard fix via local config rather than editing the safety script; `GUARD_ALLOWED_EXTRA` as belt-and-suspenders alongside `CLAUDE_PROJECT_DIR`.

---

## Completed overnight
- **Milestone 3 Tasks 1–6** (per-target gateway routes + decoy; bound/pinned LabClient; async store; async recon/ideator; adaptive pool; swarm + roster + CLI). 7 commits on `m3-pool-swarm`.
- **15-agent swarm demo** (below).
- **Build-hygiene #1 (rm paths):** no committed `rm -rf $VAR` anywhere; my own shell commands now resolve scratch paths explicitly.
- **Build-hygiene #2 (guard workspace-root):** diagnosed and fixed via local config (below).
- **Independent review** dispatched (fresh reviewer, Opus) — _(findings below)_.
- **Milestone 4 Conference plan** written.
- **Upstream bug report** for the guardrails plugin saved at `UPSTREAM_ISSUE_guardrails-windows.md`.

## Gates (all four green)
1. **4-agent real-model invariant gate** — PASS. 100 requests, all `127.0.0.1:3000`, none `172.30.0.10`, event log == socket wire, max concurrent 4 (within [2,6]).
2. **Structural test** — PASS (in the unit suite). Only `labclient.py` imports httpx; ollama only in `llm.py`; subprocess only in `lab.py`; async networking primitives banned by name everywhere (incl. via `getattr`), allowlist keyed by package path.
3. **Safeguard sweep (now 14)** — PASS. Removing any one LabClient safeguard turns a test red; re-run clean after the M3 changes.
4. **Per-target gateway-port invariant** — PASS, tested against the decoy: the governor refuses a gateway port that routes elsewhere, and a juice-shop client refuses the decoy URL (and vice-versa) even when the governor says LAB. Live tests cover both.
- Test counts: **314 unit + 31 live (non-llm)**, plus the 2 real-model (`-m llm`) gates.

## Current state
- Ready to merge M3 pending your decision #1. Working tree clean; no remote (as instructed).
- The two Windows fixes need a restart (decision #3).

---

## 15-agent swarm run

- **Command:** `python -m bugginbaby swarm http://172.30.0.10:3000/` (default 15-pair roster).
- **Duration:** 991s (~16.5 min). **Outcome:** partial — 14 ok, 1 `llm_error` (`injection.chaos_fuzzer`: the model failed the JSON schema twice, retried once, then recorded as a failed agent — the designed behavior, not a crash).
- **Invariant:** 375 requests, **every one to `127.0.0.1:3000`; none to `172.30.0.x`.** Holds across full concurrency and the two-target lab.
- **Where the pool settled:** climbed straight to the **hard ceiling of 6** and held. The model-queue ratio stayed ~0.01 (far below the 0.25 add-threshold — because each model call averaged ~320s, so few calls finished inside the throughput window), so the controller kept reading "spare capacity, explore up." **The hard cap of 6 — not the signals — is what stopped the climb, exactly the case §5 designed the ceiling for.** ~2.1 tokens/s aggregate.

### Controller "why" decisions (verbatim, the climb)
```
target=2 running=0 | hold: dwell: last change 0s ago (< 15s); letting the signals settle [cpu 0.0% ram 53.1% vram 11.0% queue no data]
target=3 running=2 | add: resources within limits and no model data yet - exploring one step up [cpu 11.3% ram 53.3% vram 11.0% queue no data]
target=4 running=3 | add: resources within limits and no model data yet - exploring one step up [cpu 65.7% ram 63.1% vram 66.8% queue no data]
target=5 running=4 | add: resources within limits and no model data yet - exploring one step up [cpu 62.3% ram 63.3% vram 66.8% queue no data]
target=6 running=5 | add: resources within limits and no model data yet - exploring one step up [cpu 64.5% ram 63.4% vram 66.8% queue no data]
target=6 running=6 | hold: dwell: last change 3s ago (< 15s); letting the signals settle [cpu ... vram 66.8% ...]
```
Each `add` is one step, gated by a 15s dwell between changes, with the readings it decided on. VRAM sat ~67% (Ollama loaded), RAM ~63%, both under their 98%/90% limits, so nothing held it back below 6.

---

## Swarm reasoning sample — the part to read over coffee

### Contrast pair: same vuln class, two personas diverge

**`broken_access_control` · insider** (confidence 0.85) — went straight for IDOR on the data endpoints:
> HYPOTHESIS: An authenticated, ordinary user can access and view the details of challenges, products, delivery options, feedbacks, hints, and security questions that belong to other users or higher roles.
> REASONING: These endpoints are accessible without authentication, suggesting that they are publicly available and do not require any form of access control. This could indicate … IDOR …

**`broken_access_control` · recon-maximalist** (confidence 0.80) — ignored the API entirely and chased a forgotten endpoint:
> HYPOTHESIS: The /ftp path is a forgotten or stale feature that is not properly secured, and it may be accessible to users with higher privileges or roles.
> REASONING: … the /rest/admin and /rest/chat endpoints are not implemented … However, the /ftp path is accessible without authentication, which could be a forgotten or stale feature …

Same bug class, genuinely different instincts: the insider reasons about *objects and roles* (who owns this record), the recon-maximalist reasons about *the map* (what's reachable that the UI never links). This is the divergence the tool exists to show.

### A strong hypothesis

**`security_misconfiguration` · recon-maximalist** (0.85) — correct and well-grounded:
> EVIDENCE: The `/ftp` directory is accessible and lists files, including `acquisitions.md`, `announcement_encrypted.md`, and `coupons_2013.md.bak` … The `robots.txt` file disallows access to the `/ftp` directory, but this does not prevent direct access to it.

Those are **real** exposed Juice Shop files, found via robots.txt → `/ftp` directory listing, and it correctly notes that a robots disallow is not access control. (One slip: it also links `Access-Control-Allow-Origin: *` to XSS, a conceptual stretch — but the core finding is solid.)

### A weak / wrong one (the quality the Conference will have to sort)

**`broken_access_control` · insider** (above) is the M2-style failure repeating: high confidence (0.85) on reasoning that **contradicts its own evidence**. It treats "these endpoints return lists without authentication" as proof of IDOR — but endpoints that are *public by design* (Products, Challenges) returning public lists is not an access-control break on *other users'* objects. Two other agents in the same run correctly noted `/api/` returns `401` for unauthenticated requests. The insider's framing ("belong to other users or higher roles") is asserted, not evidenced. A good example of confident-but-mangled reasoning for the deliberative panel to down-rank.

Confidence spread across the 14 reports: 0.80–0.95 (the 7B model is systematically overconfident — a useful thing to see, and an argument for the Conference ranking on likelihood×impact rather than trusting self-reported confidence).

---

## Build-hygiene fixes

**#1 — explicit `rm` paths.** No committed code uses bare `rm -rf "$VAR/..."`. The risk was only in my own ad-hoc shell commands; those now resolve the full scratch path explicitly so the target is always checkable. (Side note: my own `onFailure: "block"` on the guard correctly *blocked* one probe command when the guard timed out parsing a string full of `rm -rf` substrings — fail-closed, nothing ran.)

**#2 — guard workspace-root detection.** Root cause (same Windows path family as the UTF-16 / curly-quote / WSL issues): the guard's allowed workspace comes from `CLAUDE_PROJECT_DIR` (unset) or the hook's `cwd`, but it compares operands resolved against the MSYS `$PWD` (`/c/Users/...`). When the cwd is a Windows spelling (`C:/...` or `C:\...`), the prefix check never matches, so in-project paths read `[OUTSIDE]` and prompt (it fails *safe* — never wrongly allows — just noisy). **Fix:** `.claude/settings.local.json` (gitignored) sets `CLAUDE_PROJECT_DIR` and `GUARD_ALLOWED_EXTRA` to the MSYS form `<repo-root>`. Verified in a direct probe that this makes in-project `rm` resolve as in-workspace while genuinely-outside paths still read OUTSIDE and `/` still hard-blocks. I did **not** edit the guard script (it's a safety tool, and edits are lost on plugin update). **Needs a restart to take effect** (env loads at session start) — decision #3. I also appended this as a second note in the upstream bug report with a suggested real fix (normalize both paths with `cygpath -u` before comparing).

---

## Independent review
Fresh reviewer (Opus), verdict **"ready to merge with fixes"** — **no Critical, no fail-open**. It verified the hard invariant is genuinely layered, per-target routing is fail-closed end to end, concurrency is safe (per-agent bound clients, `get()` holds its lock for the whole request, aiosqlite serializes writes), and all five Review-Focus scenarios have passing tests. 314 unit + 31 live confirmed in its own run.

- **Important (FIXED):** the structural safety-net test caught only the literal `os.system(...)` form; `from os import system`, `import os as o; o.system`, and `getattr(os,'system')` all evaded it. No current code used them (so not a live fail-open), but the project's safety story leans on that test being exhaustive. I confirmed the three holes RED against the old checker, hardened it (flag bare banned-os imports; track os aliases; extend the getattr check to os shell-out names; `os.environ`/`conn.execute` still pass), and added `test_structural_check_catches_os_shellout_indirection` + `_allows_legit_os_use`. RED→GREEN, suite 321 green. Committed `7742a52`.
- **Also added (reviewer Rec 3):** a swarm-layer test that a generic (non-LLMError) agent crash is isolated and recorded `agent_finished(status=error)` while the run drains — Review-Focus #1 at the swarm level.
- **Minors (deferred, ledgered, none affect safety/correctness):** the pool can spawn an agent while paused (it parks at the checkpoint doing no work, but inflates the `max_concurrent` metric); `nvmlInit` has no matching shutdown and re-inits per run (negligible); the `ideate` CLI doesn't catch a non-Refused/non-LLMError from the client factory (the run is still recorded `error`, only the console message is rough); `save_report` does a sync `write_text` inside an async method (tiny event-loop block).

Post-fix test counts: **321 unit + 31 live (non-llm)**; the two real-model gates passed earlier this session and are unaffected (the fixes are test-only).

---

## Final state at hand-off (~3:05 AM EST)
- Branch `m3-pool-swarm`: **ready to merge**, working tree clean (all M3 code + the review fix committed; 8 commits). **Not merged** — your call.
- Overnight meta-docs left **uncommitted on purpose** so the M3 merge stays pure code: `MORNING_REPORT.md`, `UPSTREAM_ISSUE_guardrails-windows.md`, `docs/superpowers/plans/2026-11-04-milestone-4-conference.md`, and the gitignored `.claude/settings.local.json`.
- Nothing left in flight. I stopped here rather than invent busywork. Everything blocked on you is in DECISIONS above.
- I did **not**: merge anything, build M4, touch field mode, or weaken any safety gate. The guard prompted/blocked me once (on a probe command, fail-closed) — no real work was lost and I did not try to defeat it.
