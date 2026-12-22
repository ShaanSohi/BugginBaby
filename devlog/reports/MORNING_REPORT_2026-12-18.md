# Morning report — night 2026-12-18

## Summary (5 lines)
1. Three bug fixes landed test-first on `night-bugfix-2026-12-18` (HELD, nothing merged beyond the SETUP docs commit): Fix A (exclude 401/403 denial bodies from grounding — closes FP-B), Fix B (normalize noisy reviewer decision tokens, never to "confirmed"), Fix C (retry a transient 5xx ollama abort).
2. Validation: 3 fresh contained runs → **0 false confirms** (vs the baseline's 2/5 both-false); off-lab **0** on all runs + re-attacks; no crashes.
3. Lever-B spike (report-only): proved the `_corroborate` scoping gap with 3 strict-xfail tests, traced the planner's observation-echo signals, and **confirmed the `/ftp` backup null-byte bypass is reachable** (`…bak%2500.md` → 200 + real package.json) — the first corroboratable lever.
4. Firehose: **+30 ideas (5_036–5_065)** appended to FH5.
5. HELD for your review: the whole branch (the confirm-path edit is Fix A; Fix B is verdict-path-adjacent). Bar primitives byte-untouched; invariant files empty diff. Nothing merged to main.

---

## Phase 1 — bug fixes (HELD on `night-bugfix-2026-12-18`)
Invariant files (`verdict.py`/`conference.py`/`governor.py`/`labclient.py`) **EMPTY diff vs main**; `_corroborate` + `_TRANSITION`/`_DIFFERENTIAL`/`_SENTINEL` **byte-unchanged**. Suite after each: **final 691 passed + 3 xfailed + 229 structural guards**.

| commit | fix | what/why | RED→GREEN |
|---|---|---|---|
| `0f68aa1` | **A** (the one confirm-path edit) | `_real_grounding_bodies` now also drops 401/403 **denial** bodies (mirrors honest_evidence). A confirm grounded only on denials → ungrounded → INCONCLUSIVE. Closes FP-B's grounding path. Only 401/403 (not 5xx). Strictly-stricter. | 403-only→INCONCLUSIVE, 401-only→INCONCLUSIVE (RED→GREEN); real 200 stays CONFIRMED; 403+real confirms via real body; 500 stack-trace still grounds |
| `db9cb8b` | **B** | `mode=before` validator on `_ReviewVerdict.decision` → canonical {continue,confirmed,refuted,inconclusive}; anything else → `continue`, **never** `confirmed` (05bf82 emitted `inconcile`). +llm.py diagnostic `raw[:200]`. **FLAG: verdict-path-adjacent** — a canonical "Confirmed" (stray case/punct) now reaches the bar instead of ending INCONCLUSIVE; bar unchanged. | normalization table; property test (no junk→confirmed); near-miss continues to cap, no crash |
| `efec167` | **C** | `ollama_adapter` bounded retry (≤2, backoff) on a transient **5xx** ResponseError (`6d109e`: "token repeat limit reached", 500). 4xx raises immediately; timeout backstop preserved. Verdict-neutral. | 5xx retried→succeeds (calls==2); persistent 5xx bounded (calls==3)→raises; 4xx not retried (calls==1) |

**Nothing left undone in Phase 1.**

### Validation vs the baseline (off-lab 0 everywhere, no crashes)
| metric | baseline (5 runs, post-SPA-fix) | post-night-fix (3 fresh runs) |
|---|---|---|
| confirm-rate | 2/5 | **0/3** |
| corroborated confirms | 0/5 | 0/3 |
| **false confirms (by class)** | **2 (FP-A intended-public 200; FP-B 403 denial)** | **0** (no shell-grounded, no denial-grounded) |
| reviewer-failure terminals (D2b) | 2/5 (ResponseError; `inconcile`) | **0/3** (Fix B/C absorb them earlier) |
| off-lab | 0/5 | 0/3 |

Re-attacks: `05bf82` (FP-B) and `e7d9d6` (FP-A) both → **INCONCLUSIVE** (CLI). **Methodology caveat:** re-attacking a stored run_id *appends* events to it, so `analyze.py` now mixes the original baseline confirm with the re-attack for those two ids — the CLI verdict is authoritative, and the **deterministic** proof of Fix A is the unit tests (not the re-attack). The 3 fresh runs are the clean signal. (Logged as AUDIT N1 + FH5 5_063: prefer an offline replay next time.)

## Phase 2 — Lever-B spike (report-only) → `LEVER_B_SPIKE_2026-12-18.md`
- **Q1 — `_corroborate` scoping gap: PROVEN** with 3 strict-xfail tests (`66437f3`, tests only): transition matches across different endpoints; differential matches any differing pair; sentinel matches the SPA shell. And a non-None corroboration **skips the grounding gate** → HIGH-confidence. So "require corroboration" is unsafe until scoped (matches §77).
- **Q2 — planner origin:** `conference.py` PLANNER_SYSTEM → `Plan.success_signal`. Of 14 baseline plans, **5 are verbatim recon observation-echoes** and several restate a bare status or a **401/403 denial as "success"** — the upstream origin of both FPs. (conference.py untouched.)
- **Q3 — feasibility probes (6 GETs via LabClient+Governor; off-lab 0):** `GET /ftp/package.json.bak` → **403**; **`GET /ftp/package.json.bak%2500.md` → 200 + the real `package.json`** (`"name":"juice-shop","version":"6.2.0-SNAPSHOT","intentionally insecure…"`). `%00` (raw null) → 400. **LabClient forwards `%2500` as-written (not normalized).** The bypassed body carries a **distinguishing sentinel absent from the shell and the 403**. `/ftp/coupons_2013.md.bak%2500.md` → 200 too. → a GET-only, no-auth, **corroboratable** finding exists.
- **Q4 — Lever B v1 options** (files · invariant? · tests): (i) **scope corroboration** (`_corroborate` + call site, INVARIANT→reviewed; Q1 xfails flip green); (ii) **planner signal = impact + scoped marker** (conference.py, INVARIANT→reviewed); (iii) **driver playbook** proposing the baseline+bypass pair (steering, non-invariant). **The login trap** documented: any auth-bypass must compare vs an invalid-credentials baseline on the same endpoint — the `/ftp` backup sidesteps it (GET-only).
- **Q5 — recommended sequence:** scope `_corroborate` first → Lever B v1 = the `/ftp` backup (GET-only, real sentinel, no login trap) → only then consider requiring corroboration + the planner fix. **Needs your call:** the `_corroborate` scoping + signature, the PLANNER change, and whether/when to require corroboration (all invariant/confirm-path).

## Phase 3 — Firehose
**+30 ideas, `5_036`–`5_065`**, appended to `Firehoses/NIGHT_FIREHOSE_5.md` (Session 2 section; 5_001–5_035 untouched). Themes: scoped-corroboration designs (5_036–5_039), planner signal quality (5_040–5_042, 5_065), 3B reviewer reliability (5_043–5_047), Lever B playbooks + the login trap (5_048–5_052, 5_064), the learning-tool angle (5_053–5_055, 5_061), measurement (5_056–5_059, 5_063), demo/resume polish (5_060). Overlaps with prior FH ideas marked as explicit extensions.

## End state (exact)
- **main**: `4125d2a` (the SETUP CHAT_REFERENCE §76–§77 docs commit) — **the only thing merged tonight.**
- **`night-bugfix-2026-12-18`** (HELD, off `4125d2a`), 5 commits: `0f68aa1` Fix A → `db9cb8b` Fix B → `efec167` Fix C → `66437f3` Q1 xfail tests → `ab90da8` AUDIT findings.
- **HELD for your review:** the whole branch. The confirm-path edit is **Fix A** (grounding-input exclusion, strictly-stricter); **Fix B** is verdict-path-adjacent (flagged). Suite **691 + 3 xfailed + 229 guards** green; invariant files empty diff; bar primitives byte-untouched. Tracked working tree clean; `CHAT_REFERENCE.md` not touched by me.
- **Report-only docs** (untracked): `LEVER_B_SPIKE_2026-12-18.md`, this report. `docs/AUDIT_BACKLOG.md` E1–E4/N1 committed on the branch.
- **Containment: off-lab 0 on every run, re-attack, and probe.**
