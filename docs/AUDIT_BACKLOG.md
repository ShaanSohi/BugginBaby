# Audit backlog — from NIGHT_TEST_AUDIT_2026-11-14.md

Triage of every finding from the night-shift #3 parallel audit into a tracked, actionable backlog. Triage only —
**no code changes were made in writing this file.** H1 and the two trainer nits are already fixed (test-first) on the
HELD branch `chokepoint-hardening-2026-11-14`, pending your review of its AST diff.

**Do NOT fix safeguard/adjudication-adjacent findings on an unreviewed branch.** Those are marked `adjacent = yes`
and routed to a reviewed branch; a human reads the diff before it lands. Pure-robustness LOW/NIT items are grouped onto
one `robustness-batch` branch that can land together after a single review.

## Proposed branches (pick the next one to open)
| branch | findings | nature |
|---|---|---|
| `chokepoint-hardening-2026-11-14` **(HELD, done — review next)** | H1, L6, L8 | egress-proof strengthening + 2 trainer nits; test-first |
| `verdict-corroboration-review` | M2, M4, M5, L10 | adjudication grounding + corroboration + attack-path selection — **reviewed** |
| `conference-clamp-review` | M3, L2, L3, L5 | clamp/judgment defense-in-depth + anchoring — **reviewed** |
| `governor-labclient-review` | M1, L1, N1, N2, N7 | governor fail-safe + loopback-guard consistency + stub coverage — **reviewed** |
| `robustness-batch` | M6, L4, L7, L9, L11, L12, N3, N4, N6 | pure robustness/correctness, no safeguard surface — **batch** |
| (none) | N5 | definitional note, defensible as-is — likely won't-fix |

## Full triage (every finding)
| ID | Sev | Subsystem | Safeguard/adjud-adjacent? | One-line proposed fix | Proposed branch | Disposition |
|---|---|---|---|---|---|---|
| **H1** | HIGH | chokepoint AST walker | yes (safeguard) | flag bare-imported `BANNED_ATTRS` names (map local→primitive); detection-only | `chokepoint-hardening-2026-11-14` | **fixed — pending review** |
| **M1** | MED | LabClient `_check_loopback` | yes (loopback guard) | restrict the forbidden-char scan to the authority (netloc already exact-matched) so legit `@`/space in path/query reach the wire | `governor-labclient-review` | do-together-reviewed |
| **M2** | MED | verdict / lab_executor | yes (adjudication) | gate an uncorroborated reviewer-`confirmed` through a token-overlap grounding check of `verdict.basis` vs captured snippets; downgrade to INCONCLUSIVE if it cites nothing real | `verdict-corroboration-review` | do-together-reviewed |
| **M3** | MED | conference `clamp_likelihood` | yes (safeguard) | coerce unknown support→`"no"` (or typed ValueError); fold `proposed is None`/non-finite into the NaN→floor branch | `conference-clamp-review` | do-together-reviewed |
| **M4** | MED | lab_executor `_corroborate` | yes (adjudication) | treat a status transition as observed anywhere in the sequence; return `None` (reviewer stands) when too short, not `False` (spurious downgrade) | `verdict-corroboration-review` | do-together-reviewed |
| **M5** | MED | store `reports()` | no (attack-path correctness) | add `ORDER BY rowid`/`created_at`; make "latest conference report" (`confs[-1]`) explicit so a re-confer can't attack a stale plan | `verdict-corroboration-review` | do-together-reviewed |
| **M6** | MED | store `open()` | no | set `PRAGMA busy_timeout` under WAL so cross-process writers wait instead of SQLITE_BUSY | `robustness-batch` | safe-to-batch-later |
| **L1** | LOW | governor `decide()` | yes (governor) | validate `isinstance(target, str)` at entry → refusal (fail safe on its own, not only via `govern`'s `except`) | `governor-labclient-review` | do-together-reviewed |
| **L2** | LOW | conference clamp | yes (safeguard) | gate the +0.10 convergence bonus on `support != "no"` (don't reward convergence on a falsified claim) | `conference-clamp-review` | do-together-reviewed |
| **L3** | LOW | conference `_priority_brief` | yes (judgment) | drop the prior-round aggregate-top feedback (or give each prioritizer only its own prior ranking) to remove the anchoring channel | `conference-clamp-review` | do-together-reviewed |
| **L4** | LOW | conference `cluster_findings` | no | `dict.fromkeys(...)` to dedupe concatenated cluster evidence (prompt/store bloat) | `robustness-batch` | safe-to-batch-later |
| **L5** | LOW | conference `_norm` | yes (id resolution) | case-fold only (keep `_`) or detect collisions explicitly, so distinct ids can't canonicalise together (fails closed today) | `conference-clamp-review` | do-together-reviewed |
| **L6** | LOW | trainer `wilson()` | no | clamp `k` into `[0,n]` so k>n can't crash the sqrt | `chokepoint-hardening-2026-11-14` | **fixed — pending review** |
| **L7** | LOW | review `views._span_ms` | no | broaden `except ValueError` → `(ValueError, TypeError)` (non-string `ts` would 500 `/api`) | `robustness-batch` | safe-to-batch-later |
| **L8** | LOW | trainer funnel `_with_drops` | no | clamp each stage drop at `max(0, …)` so an off-roster attack can't print a negative drop | `chokepoint-hardening-2026-11-14` | **fixed — pending review** |
| **L9** | LOW | store `save_report` | no | `INSERT OR REPLACE` (or an "already attacked" guard) and write the DB row transactionally with the `.md` so a re-run of `attack` doesn't crash on the duplicate PK after overwriting the mirror | `robustness-batch` | safe-to-batch-later |
| **L10** | LOW | lab_executor / verdict | yes (adjudication) | wire `responses_differ` into `_corroborate` for differential (IDOR) signals so the one IDOR code-check isn't dead | `verdict-corroboration-review` | do-together-reviewed |
| **L11** | LOW | verdict `_ReviewVerdict.impact_grade` | no | validate reviewer `impact_grade` against the `ImpactGrade` literal; coerce/default unknowns | `robustness-batch` | safe-to-batch-later |
| **L12** | LOW | test `loopback_server` fixture | no (test-only) | `yield` in `try`; `finally`: `shutdown()` then `server_close()` (close the leaked FD) | `robustness-batch` | safe-to-batch-later |
| **N1** | NIT | LabClient bind | yes (labclient) | wrap the bind-time `urlsplit(...).port` parse and raise `Refused` on a malformed endpoint | `governor-labclient-review` | do-together-reviewed |
| **N2** | NIT | LabClient `_Guard` | yes (labclient) | optionally forbid *extra* unpinned headers (not exploitable; one-shot permit) | `governor-labclient-review` | do-together-reviewed |
| **N3** | NIT | trainer `ece` | no | annotate/rename as band-ECE (vs literature confidence-binned ECE) or expose bin edges | `robustness-batch` | safe-to-batch-later |
| **N4** | NIT | review `app.py` | no | return 404 (not 200 `{"error"}`) for an unknown `run_id` | `robustness-batch` | safe-to-batch-later |
| **N5** | NIT | trainer `_band_stats` | no | (note only) `mean_likelihood` averages conclusive-only — consistent with the gap denominator; defensible | (none) | likely won't-fix |
| **N6** | NIT | test `test_conference.py:156` | no (test) | tighten the band-edge row to the real 0.59 ceiling (exact boundary already pinned in `test_conference_hardening.py`) | `robustness-batch` | safe-to-batch-later |
| **N7** | NIT | executor field-stub test | yes (safeguard test) | optionally also assert `execute` calls no banned module-level helper (backstopped by the import allowlist today) | `governor-labclient-review` | do-together-reviewed |

## Notes
- **Nothing touching a safeguard or adjudication was changed by this triage.** M2/M3 and every `adjacent = yes` row are
  routed to a reviewed branch and left unimplemented here, per the forward-step constraints.
- The `robustness-batch` group (M6, L4, L7, L9, L11, L12, N3, N4, N6) is pure robustness/correctness with no safeguard
  surface; it can land as one branch after a single review. Each item is test-first.
- H1/L6/L8 are already implemented (test-first) on `chokepoint-hardening-2026-11-14`; review that branch's diff next and,
  if approved, merge it before opening the reviewed branches above.

---

## 2026-12-17 (NIGHT MODE pass — first-real-runs audit)

Appended, not replacing the above. Suite is healthy: 42 test files, 650 passing on the held
`judge-input-robustness` branch; no `assert True`, no assert-less tests, **zero mock-only assertions**
(`assert_called`/`call_count`) — tests assert real behaviour. The three `is not None` asserts
(conference.py:802, lab_executor.py:186, lab_live.py:44) are preconditions before stronger assertions, not
vacuous. Findings below are latent/robustness surfaced by the first repeatability runs, not active test gaps.

| ID | Sev | Subsystem | Safeguard/adjud-adjacent? | One-line proposed fix | Disposition |
|---|---|---|---|---|---|
| **D1** | MED | attack/driver | no (but confirm-adjacent) | No regression guard on driver exploration quality — the driver re-GETs identical URLs (6× /ftp, 8× /api/Challenges) and chases SPA-shell 200s (/etc/passwd, /legal.md) the bar correctly refuses. Add dedup + SPA-shell recognition + tests. | **triage — driver-playbook lever, decide together; do NOT auto-apply** |
| **D2** | HIGH | lab_executor / llm (reviewer verdict parse) | yes (verdict path) | A malformed 3B reviewer enum (`decision='inconcise'`) raised a pydantic ValidationError that propagated uncaught and CRASHED the whole attack (run 6f0939). Fail-closed: retry once on invalid JSON (llm.py), then degrade a persistent reviewer error to INCONCLUSIVE (never confirmed) with a recorded event. | **REPORT-ONLY — reviewed branch / together-session; not fixed tonight** |
| **D3** | LOW | recon `evidence_line` | no | Indexes `p['path']`/`p['status']` directly while other fields use `.get()`; a probed entry missing either key would KeyError. Latent (recon always sets both). Add `.get()` fallback or a contract test. | safe-to-batch-later |
| **D4** | LOW | recon probe order | no | SEED_PATHS probed AFTER robots-Disallow, so a many-Disallow target / tight `--max-requests` could starve the sensitive-seed discovery Lever A relies on. Latent on Juice Shop (1 Disallow, itself a seed). Probe seeds first; add a tight-budget starvation test. | safe-to-batch-later |
| **D5** | INFO | conference / adjudication | yes (safeguard) | The bar's rejection of "200-but-not-real-evidence" (SPA-shell) surfaces is verified only implicitly via live runs. A unit test (200 whose body is the app shell → NOT corroborated) would make the guarantee explicit. | triage — do not modify the bar |

Grounded in run_ids d6fff5 / 03c70b / bef323 / 6f0939 (see `MORNING_REPORT_2026-12-17.md`). D2 is the
highest-priority item — it's why one of the four runs produced no verdict at all.

---

## 2026-12-17 (together-session — SPA-shell bar fix + residual false-positive vectors)

**CLOSED this session (bar-side fix, held on `attack-robustness-2026-12-17`):** the SPA-shell false-CONFIRMED class
(D5/run-1 `/etc/passwd`). The confirm gate now excludes SPA-shell echo bodies from the grounding set
(`lab_executor._real_grounding_bodies`), so a confirm resting only on shell-200s downgrades to INCONCLUSIVE. Bar
primitives byte-untouched. See `LIMITATIONS.md` §5.

**REPORT-ONLY — other potential false-positive vectors to weigh later (NOT fixed; do NOT touch the bar for these now).**
The root cause is general: `cites_real_evidence` is a lexical FLOOR (token overlap), so any response whose body shares
incidental tokens with a plausible-sounding basis can ground a reviewer confirm. Classes worth weighing:
| vector | why it can false-ground | rough direction (later, reviewed) |
|---|---|---|
| **200 soft-error / "not found" pages** | an app that returns 200 with an HTML/JSON error body (not 404) looks like a hit; the error text can share tokens with a basis | treat a known soft-error signature like the shell echo (fingerprint/marker exclusion) |
| **redirect landing pages** | a 3xx followed to a generic 200 (login/home) grounds against that page, not the intended resource | exclude bodies reached via an off-target or auth redirect |
| **empty / generic bodies** | a tiny or boilerplate 200 (health check, placeholder) shares common tokens | require a minimum distinct-token body, or exclude known-generic bodies |
| **lexical-floor token collision (general)** | the floor can be gamed by any single incidental shared token (e.g. `root` ↔ `<app-root>`) | a semantic/entailment check is the real fix, but it is a model-judgment change to a safeguard — design + review first |

These are triage notes only. Each would touch the confirm path and needs a human-reviewed design before any change —
exactly like this session's shell fix (which was explicitly authorized). Do not fix autonomously.

---

## 2026-12-19/20 (first instrumented baseline — report-only measurement findings)

Measured by the new `tools/instruments.py` (FH5 ⚡ 2A) on a fresh 4-run contained set (off-lab 0/4).

| ID | Sev | Subsystem | Finding | Disposition |
|---|---|---|---|---|
| **M1** | HIGH | attack/driver | **Utilization gap is the measured bottleneck.** productive_rate 0.0–0.27: the driver used 2–3 of ~10 real-200 surfaces recon found; the one confirm run **never reached a real 200** (first_real_200 = None), confirming on a wall instead. Recon is stable (Jaccard 0.939) → the variance is downstream, in the driver's USE of recon. | **Build driver levers next (FH6 6_006–6_010, 6_026); NOT more recon (data-driven, §70/§206).** |
| **M2** | HIGH | confirm path (main) | **A 401-denial false confirm reproduced live on main's bar** (run a95a90, cluster broken_access_control): planner signal = "a 401 Unauthorized response"; reviewer confirmed on `/api/BasketItems` 401; grounded on the denial body; `dry_run` reproduced it offline. Exactly the FP-B class **Fix A (held, `night-bugfix-2026-12-18`) excludes.** | **Argues for merging the held branch. Report-only here; the fix is held + reviewed.** |
| **M3** | MED | conference planner | **12/12 plan signals were grounding-only** (signal_contract: 0 transition/differential/sentinel) → the pipeline structurally cannot earn a corroborated confirm with current signals (corroborated 0/4). Corroborates E2 (observation-echo signals). | **Report-only; planner fix is 🔜 (Lever B). Surface the grounding-only fraction per run (6_005/6_016).** |
| **M4** | MED | 3B reviewer reliability | One of four runs hit **3/3 reviewer-LLM failures** (100%) → all-inconclusive via D2b. On main (Fix C's 5xx retry is held). Possibly GPU model-swap/OOM thrash. | **Report-only; root-cause (FH6 6_012); keep-alive/ordering is a reviewed tweak (6_013).** |
| **N1** | INFO | metric methodology | confirm-rate at N=4 is noise (Wilson 0.05–0.70) AND counts false positives as "confirms" — misleading as a headline. Use corroborated-count + productive_rate. | note (FH6 6_024) |

All measured read-only; no pipeline/bar change made. Instruments: `tools/instruments.py` (held on `immediate-ideas-2026-12-19`).

---

## 2026-12-20/21 (night run — lever validated; bright-line 🔜 design notes, REPORT-ONLY)

Two 4-run contained harnesses on `driver-lever-2026-12-20` (off-lab 0 on all 8 runs). Full numbers in
`MORNING_REPORT_2026-12-20.md`. The confirm bar was byte-unchanged tonight by instruction.

### Empirical (updates the baseline above)
| ID | Finding | Disposition |
|---|---|---|
| **L1** | **The driver lever (6_006–6_010) is a repeatable win.** productive_rate moved 0.0–0.27 (baseline) → mean 0.326 (P3) → **0.417 (P5)**; *every* P5 run cleared the old 0.27 ceiling (0.33–0.56). Confirms M1: the bottleneck was the driver's *use* of recon, and steering fixes it. | **Lever built + held on `driver-lever`. Merge is Gurshaan's call (it edits `lab_executor` steering only — bar untouched).** |
| **L2** | **M3 hardened: `grounding_only_fraction` reached 1.0 in P5** (0.917 in P3). The planner emits *only* grounding-class signals, so the code-check can never corroborate (corroborated 0/4 in both sets). This, not the driver, is now the ceiling on confirm *quality*. | **Report-only — the planner/corroboration frontier below.** |
| **L3** | **Signal↔evidence over-claim.** P3's lone confirm cited `GET /ftp/package.json.bak -> 200` but grounded on the `/ftp` directory-listing body; lexical grounding (`cites_real_evidence`) passed on "ftp"/"200" overlap. A confirm's signal can name a surface the evidence body does not actually show. | **REPORT-ONLY (touches `cites_real_evidence`) — see design note below.** |

### Bright-line 🔜 design notes (DO NOT build autonomously — all touch bar/conference/governor → human-reviewed)
| item | sketch | why held |
|---|---|---|
| **scoped corroboration 5_036–5_039** | let `_corroborate` accept a scoped transition/sentinel/differential keyed to the *specific* claimed surface, not any 200 | edits `_corroborate` (bar) |
| **planner-signal 5_040–5_042** | have the planner emit falsifiable transition/sentinel/differential signals (not observation echoes) so a confirm *can* corroborate — the real fix for L2/M3 | edits `conference.py` planner |
| **require-corroboration** | flip the gate so an uncorroborated reviewer-confirm downgrades to inconclusive by default | edits the confirm-GATE block |
| **signal↔evidence correspondence (L3)** | require the grounded body to contain the specific resource the signal names, not just shared tokens | edits `cites_real_evidence` (bar) |
| **/ftp corroboration half 5_048 + login-trap 5_050** | corroborate the `%2500` bypass disclosure; trap credentialed-login false grounds | edits `_corroborate` / grounding |
| **proof-of-seal 5_019** | emit a signed containment-seal proof per run | governor/containment |
| **mid-run containment 5_034** | re-assert the seal mid-run, not only at boot | governor config |
| **second-lab 5_017** | a 2nd lab target to generalize beyond Juice Shop | labnet/containment config |

NB tonight: driver STEERING that tries the `/ftp %2500` bypass **was** in scope and is in the lever; the verdict still
comes from the unchanged bar, so it does not corroborate yet — correct, and exactly what L2/the scoped-corroboration
note above would later close. No bar function was touched.
---
## 2026-12-18 (night bugfix + Lever-B spike — report-only findings)

Context: baseline FPs closed/investigated on `night-bugfix-2026-12-18` (HELD). Fix A (401/403 denial exclusion),
Fix B (reviewer decision normalization), Fix C (5xx retry) landed test-first; the deeper causes below are REPORT-ONLY.

| ID | Sev | Subsystem | Safeguard-adjacent? | Finding | Disposition |
|---|---|---|---|---|---|
| **E1** | HIGH | lab_executor `_corroborate` | yes (bar primitive) | **UNSCOPED corroboration.** Transition matches a from-status and to-status on DIFFERENT endpoints; the differential matches ANY two differing responses (not a same-route object pair); the sentinel substring-matches ALL bodies incl. the SPA shell. AND a non-None corroboration SKIPS the grounding gate → HIGH-confidence. Latent (0/5 corroborated so far) but means "require corroboration" is unsafe until scoped. Proven by 3 strict-xfail tests (`66437f3`). | **REPORT-ONLY — reviewed together-session (Lever B Q4-i). Scope first; see LEVER_B_SPIKE_2026-12-18.md §Q1.** |
| **E2** | HIGH | conference `PLANNER_SYSTEM` / `success_signal` | yes (judgment-adjacent) | **Observation-echo success_signals.** 5/14 baseline plans' success_signals are verbatim recon evidence-lines (`GET <path> -> <status>`), several restate a bare status, and some define a **401/403 denial as the success condition** — so any re-fetch "meets" the signal. Upstream origin of FP-A and FP-B. | **REPORT-ONLY — reviewed together-session (Lever B Q4-ii/§Q2). Do NOT change conference.py now.** |
| **E3** | MED | lab_executor confirm gate / conference | yes (semantic) | **FP-A intended-public.** `/api/Challenges` returns a real unauthenticated 200, so recon (correctly) does not demote and Fix A does not exclude it; "critical broken access control" is a semantic over-claim the lexical bar cannot catch (grounded on one incidental token "application"). | **REPORT-ONLY — semantic; needs a per-target intended-public allowlist or a stronger (entailment) grounding. Not fixed.** |
| **E4** | MED | future auth-bypass corroboration | yes (bar) | **The login trap.** A 401→200 after a LEGITIMATE login is normal auth, not a finding. Any auth-bypass check must compare the attack payload against an equivalent INVALID-credentials baseline on the same endpoint. | **REPORT-ONLY — design requirement for Lever B auth playbooks (Q4 §login trap). Not built.** |
| **N1** | INFO | validation methodology | no | **Re-attacking a stored run_id APPENDS events to it**, so `analyze.py` mixes old+new (observed re-attacking 05bf82/e7d9d6). Prefer an offline replay (FH5 5_063) or fresh run_ids for bar-change validation. | note only |

Fix B is verdict-path-adjacent (an exactly-canonical "Confirmed" now reaches the bar instead of ending INCONCLUSIVE) —
HELD for line-by-line review. Fixes A/B/C + the Q1 xfail suite are on `night-bugfix-2026-12-18`; nothing merged to main.

---
## 2026-12-23 (forward build — lab-mode app + field-safety design + READMEs; all code HELD)

Context: a forward build (no clock). Only docs/config landed on main; all code is HELD on branches. The
bright line was not touched anywhere; no pipeline ran; no field dispatch path exists.

| ID | Sev | Subsystem | Safeguard-adjacent? | Finding / item | Disposition |
|---|---|---|---|---|---|
| **A1** | — (feature) | `bugginbaby/app` (HELD app-lab-mode) | yes (new web surface) | **Lab-mode desktop app (M-APP).** Loopback-only FastAPI app: LAUNCH / LIVE-WATCH / REVIEW. UI read-only, imports no LabClient/governor; `POST /api/launch` validates a lab target (defense in depth) and spawns the governed pipeline as a subprocess (the governor is the real gate), rejecting non-lab targets. PyInstaller + GH Actions build matrix. | **HELD for review. FLAGGED: `/api/launch` + the PER_FILE allowlist widening (subprocess in launch.py, fastapi/uvicorn/webbrowser in the app files). Not merged.** |
| **A2** | LOW | `tests/test_labclient.py` PER_FILE | yes (import allowlist) | The app adds minimal allowlist entries (held on the branch): `app/launch.py:{subprocess}`, `app/server.py:{fastapi,...}`, `app/__main__.py:{uvicorn,webbrowser}`. subprocess is confined to the one launcher; the UI process imports no governor/LabClient (asserted by `test_app_containment.py`). | **REPORT-ONLY — the one safeguard widening; held for review with A1.** |
| **B1** | — (design) | `bugginbaby/field/roe.py` (HELD field-safety-design) | no (pure/inert) | **ROE-as-code (4_035).** Load/merge-to-stricter/refuse; property-tested (merge ≤ both; disjoint refuses; absent refuses). No network, no governor import, no dispatch. The inert building block for M8. | **HELD. Pure logic; not wired to anything.** |
| **B2** | — (design) | governor / labclient (M8) | yes (BRIGHT-LINE) | **Field-authorization design** (`docs/FIELD_SAFETY_DESIGN.md`, on main): ROE gate as a tighter SECOND chokepoint (4_038), capability-absence proof (4_036), per-action human gate (4_037), expiring authorization (4_039), responsible-disclosure packaging (4_040). | **REPORT-ONLY — every governor/LabClient change is BRIGHT-LINE, together-session; gates on the 8_001 corroboration fix. NOT implemented.** |
| **C1** | — (docs) | source tree | no | **Per-folder READMEs (OSS prep).** A generator (`tools/gen_readmes.py`, HELD readme-gen) + 10 filled READMEs on main (overviews from each file's own docstring). | **Docs landed on main. Generator held.** |

Branches: main 16ba9c3 (docs/config only) · app-lab-mode f9e89cd (797) · field-safety-design dccfbd3 (778) ·
readme-gen 4f515d9 (769). off-lab 0 (no pipeline run). All commits Co-Authored-By Claude Opus 4.8.

---
## 2026-12-23 (OSS-readiness + docs pass — docs only to main; nothing deleted/licensed)

Context: an OSS-readiness docs pass. Only docs/config landed on main; no code changed, no code branch
merged, bright line untouched, off-lab 0 (no pipeline run). License and internal-docs disposition were
REPORTED, not acted on.

| ID | Sev | Area | Finding / item | Disposition |
|---|---|---|---|---|
| **O1** | — (audit) | pre-publish scrub | `docs/OSS_SCRUB_AUDIT.md`: secrets CLEAN (only .env.example tracked); no non-lab IPs; local identifiers (username/home/device) confined to CHAT_REFERENCE.md; tracked internal docs (CHAT_REFERENCE.md, AUDIT_BACKLOG.md, NIGHT_LOG_2026-11-16) inventoried with keep/private/curate options. | **Read-only. DECISIONS for Gurshaan (license, docs disposition, git-history, contacts, leak-guard). Acted on none.** |
| **O2** | — (docs) | OSS scaffolding | README safety-model banner + sections; RESPONSIBLE_USE / SECURITY / CONTRIBUTING / CODE_OF_CONDUCT; .github issue + PR templates (bright-line checkbox); LICENSE **placeholder** (not chosen); .gitignore tightened. | **Docs landed on main. LICENSE awaits Gurshaan's choice.** |
| **O3** | — (docs) | per-folder READMEs | 10 source folders covered (overviews from each file's docstring); generator improved to preserve hand-written whys (HELD on readme-gen). | **Docs on main; generator held.** |
| **O4** | — (docs) | architecture graph | graphify (AST, directed): 597 nodes / 1218 edges / 21 communities / no import cycles → `docs/ARCHITECTURE/` (Mermaid module graph from graphify's graph.json + GRAPH_REPORT.md). SVG needs matplotlib (absent) → Mermaid is the committed visual; graph.json/graphml stay in the gitignored graphify-out/. | **Docs on main.** |

main 1720e36 (docs/config only). Held/unmerged: app-lab-mode f9e89cd · field-safety-design dccfbd3 ·
readme-gen f7d92a2 · fh8-evidence-2026-12-22 c8db571. All commits Co-Authored-By Claude Opus 4.8.

---
## 2026-12-23 (GitHub publish prep + forward build — PUSH HALTED, fail-closed on gh)

Context: the authorized public-publish flow (GPL-3.0; publish devlog; email scrubbed from history;
ShaanSohi/BugginBaby public). The content-safety gates passed, but the push was fail-closed-blocked because
`gh` is not installed (can't verify auth as ShaanSohi; its login is interactive). The repo is publish-ready;
the push awaits `gh`. Bright line untouched; no field dispatch; nothing pushed.

| ID | Sev | Area | Finding / item | Disposition |
|---|---|---|---|---|
| **P1** | — (publish) | GitHub publish | License GPL-3.0 (canonical, fetched via curl); devlog/ reorg (publish-all, foldered); identifier scrub (0 remain); **email history rewritten** (git-filter-repo mailmap -> noreply, name kept, trailers preserved, all SHAs changed; bar byte-identical). Gate (a)-(d) PASS. | **Gate (e) gh-auth FAILED (gh absent) -> HALTED, did NOT push. Finish: install gh, `gh auth login` as ShaanSohi, `gh repo create ShaanSohi/BugginBaby --public --source=. --push` (main only).** |
| **P2** | — (eval) | independent evaluation | `tools/goldset_eval.py` scores confirmed findings vs the Juice Shop v20.3.0 catalog (no self-adjudication). **Precision 0.143 (1 TP, 6 FP incl. the P2 collisions, honest), recall 0.25.** docs/EVALUATION.md on `catalog-goldset`. | **HELD on catalog-goldset (c6fbb28). Corroborates F1 (confirm-bar FP class) with independent ground truth.** |

New HEADs after the history rewrite (all SHAs changed): main 07ccd0d · app-lab-mode 35082c7 ·
field-safety-design 38c628b · readme-gen cb11925 · fh8-evidence-2026-12-22 01999d1 · catalog-goldset c6fbb28.
All HELD except main; nothing pushed. Author identity = the noreply; Co-Authored-By trailers preserved.

---
## 2026-12-22 (history-content identifier scrub + lab-mode app increments)

Context: closed the gap the publish review caught — the tree + email metadata were clean, but pre-scrub
commits still carried the local-identifier STRINGS in their blobs. Scrubbed history content, strengthened
the gate, and continued the app (held). Nothing pushed; no remote.

| ID | Sev | Area | Finding / item | Disposition |
|---|---|---|---|---|
| **S1** | — (publish) | history scrub | `git filter-repo --replace-text` over ALL 248 commits: username / device / home-paths -> placeholders, old email -> noreply (rules file derived + kept OUTSIDE the repo, never committed). Re-verify: **0** identifiers across every reachable blob+message AND the tree; `git log --all` = noreply only; bar byte-identical. | **Done on main (d39a7d0).** |
| **S2** | — (gate) | pre-publish gate | Added **check (f) = 0 identifiers across ALL history** to a durable template (`docs/PUBLISH_GATE.md`) with the derive-don't-commit method — the exact gap a tree-only check missed. | **Done on main.** |
| **S3** | — (app) | lab-mode app | B1 e2e (launch→governed subprocess→live ws→review, off-lab 0; ran live PASS). B2 run lifecycle (recent-runs + status + STOP of our own child; allowlist NOT widened). B3 live-view reconnect de-dup + faithful watch_live counts. B5 gated Field-mode affordance. B4 build-verify (one-file ≈29 MB, headless smoke PASS; spec path bug fixed → CI matrix hardened). | **HELD on app-lab-mode (468324c). 0 bright-line; off-lab 0; no field dispatch.** |

Current HEADs (after Part A's content scrub, all SHAs changed again): main d39a7d0 · app-lab-mode 468324c ·
field-safety-design 9cc9dbe · readme-gen 21e8f01 · fh8-evidence-2026-12-22 9c2dc58 · catalog-goldset 150b7bb.
All HELD except main; nothing pushed. Gate (a)-(d)+(f) GREEN, (e) gh pending. Co-Authored-By trailers preserved.

---
## 2026-12-22 (post-publish: app increments + full live test run + executable demo)

Context: repo now public (main only). Confirmed publish health, advanced the app (held), ran the complete
suite (live+e2e) on both branches, and drove a live LAB run through the packaged exe. Report + docs pushed to
main; app stays held.

| ID | Sev | Area | Finding / item | Disposition |
|---|---|---|---|---|
| **D1** | — (app) | run config + findings loop | Launch config (roster + request budget, both validated: registered-roster-only, budget clamped [1,50]; `--roster/--max-requests` passthrough, no core change). In-app findings via deep-linked review (launch→live→findings). `bugginbaby/app/README.md`. Allowlist NOT widened. | **HELD on app-lab-mode (68790f9). 0 bright-line; off-lab 0.** |
| **D2** | **P2** | llm reliability (env) | `test_lab_live.py::test_swarm_real_model_dials_only_each_targets_gateway` fails `status=="ok"` (returns `partial`) on BOTH branches — consistent under 4-way concurrent CPU inference (one ideator doesn't finish). **All containment assertions in it PASS** (loopback-only, wire==log). Not a breach, not from app changes; test left untouched. | **Known env limit (CPU inference). Would pass with inference headroom. Not a code defect.** |
| **D3** | — (demo) | executable demo | Built `dist/bugginbaby-app.exe` (~29 MB), ran packaged/headless, drove a live LAB run: Launch config → Live (off-lab guard green) → Findings (Broken Access Control · Confirmed · high). 3 screenshots in gitignored `demo-shots/` (no title/path/username in frame); not committed. Demo run off-lab 0. | **Done. exe path reported to Gurshaan (double-click to run).** |

Full test run: app-lab-mode 850 passed / 1 failed (D2) / 3 xfailed; main 800 / 1 / 3. Containment off-lab 0
(store 7539 requests, 0 off-lab; per-test containment all passed). Current HEADs: main \<this report commit\> ·
app-lab-mode 68790f9 · field-safety-design 9cc9dbe · readme-gen 21e8f01 · fh8-evidence-2026-12-22 9c2dc58 ·
catalog-goldset 150b7bb. Pushed main only; the four other branches HELD. Bright line intact; Co-Authored-By preserved.

---
## 2026-12-22 (M8 field-safety design advanced — INERT, design-only)

Context: moved the field on-ramp forward as design only; adds NO capability to reach any target. All field
work HELD on field-safety-design; only the report lands on main. Nothing dispatches.

| ID | Sev | Area | Finding / item | Disposition |
|---|---|---|---|---|
| **F_036** | — (safety proof) | capability-absence | `tests/test_field_inert.py`: default-deny AST scan of `bugginbaby/field/**` — fails on any reach-capable (network/subprocess) import, any governor/LabClient/executor import, or any `__import__`/`exec`/`eval`/`compile`. **Non-vacuous** (catches injected `import socket`/`LabClient`). PASSES. | **HELD on field-safety-design (6346d91). The field path is proven to hold no reach.** |
| **F_039** | — (field design) | time-box | `roe.within_window(window, at)` — pure, fail-closed, property-tested (refuses outside window AND when absent); `authorize` delegates to it. No dispatch. | **HELD. Inert predicate.** |
| **F_037/F_040** | — (field design) | human-gate + disclosure | `docs/field/HUMAN_GATE.md` (per-action human gate, no autonomous loop) + `docs/field/DISCLOSURE.md` (coordinated-disclosure packaging, read-only, never auto-notify). Design only. | **HELD. `docs/FIELD_SAFETY_DESIGN.md` updated; bright-line items tagged, not implemented.** |

Field CAPABILITY stays gated on (1) the 8_001 surface-scoped-grounding together-session and (2) Gurshaan's
review of the [BRIGHT-LINE] governor/LabClient field changes (Mode.FIELD, approval token/broker, field executor
+ chokepoint-walk extension, per-request expiry re-check) — none implemented. Suite 794 green on
field-safety-design; bright line byte-identical; off-lab 0 (no runs). Pushed main only (report + §91); field
work HELD on field-safety-design (6346d91).

---
## 2026-12-22 (8_001 surface-scoped grounding — APPROVED bright-line confirm-bar change, HELD)

Context: implemented the together-session-approved confirm-bar change EXACTLY (surface-scoped grounding).
Resolves the P2 cross-body-collision FP class (AUDIT_BACKLOG F1 / the 44283e-era precision problem). HELD on
corroboration-8001 for Gurshaan's final merge go; not merged, not pushed.

| ID | Sev | Area | Finding / item | Disposition |
|---|---|---|---|---|
| **F1-FIX** | — (bar) | confirm bar | At the gate, an uncorroborated confirm grounds only on bodies from the surface its success_signal NAMES. New helpers `_signal_surfaces` + `_scoped_grounding_bodies` (subset of `_real_grounding_bodies`, property-tested stricter-only); ONE gate line changed. Primitives byte-identical; verdict/conference/governor/labclient unchanged. | **HELD on corroboration-8001 (c6bc75a). For final merge go.** |
| **F1-VERIFY** | — (evidence) | live-bar re-check | Extraction reproduces the FP-corpus named_surface (3/3). LIVE-bar replay: 4/4 collision confirms flip to inconclusive (the 2 corpus FPs 9c5346/a2805b + 2 same-class collisions 830e1c/e1c0e5), **0 TPs flipped** (44283e + e6534d stay confirmed), 0 pathless flips. off-lab 0 (smoke run). | **Verified. Precision class resolved; ≥2 FPs removed, 0 TP loss.** |
| **F1-TESTS** | — (test realism) | bar tests | Existing bar tests with synthetic path-less success_signals adapted to name their surface (default a_plan + 5 confirm tests) — realistic, preserves intent. Inconclusive/corroborated tests unchanged. | **For merge review (flagged in the report).** |

Suite 771 green on corroboration-8001; 3 xfails (separate `_corroborate` Lever-B gap, untouched). Field
capability remains gated on this fix merging + the [BRIGHT-LINE] governor/LabClient field changes. Pushed main
only (report + §92); fix HELD on corroboration-8001.

---
## 2026-12-23 (8_001 keystone: exact-match aborted, prefix-corrected, MERGED to public main)

Context: the first merge attempt (exact-match) was ABORTED by the gate for a directory->file TP loss (the live
/ftp listing). The architect approved exact->prefix; this run applied it, re-gated, and merged the keystone to
public main. Only corroboration-8001 merged; all other dev branches HELD.

| ID | Sev | Area | Finding / item | Disposition |
|---|---|---|---|---|
| **F1-MERGED** | — (bar) | confirm bar | Surface-scoped grounding is on public main (prefix-matched: a request path matches a named surface if it equals it OR is under it). One predicate line exact->prefix + 3 tests; primitives byte-identical; stricter-only (subset of _real). | **DONE on main 385ec11. Corroboration frontier closed.** |
| **F1-GATE** | — (evidence) | 5-part gate | (a) 811 passed/3 xfailed/0 failed (test_ftp_finding PASSES; D2 passed); (b) primitives byte-identical, 4 protected files blob-identical; (c) 4 collisions -> inconclusive, 0 TPs flipped (incl. /ftp dir->file + /metrics); (d) off-lab 0; (e) 0 identifiers tree+history, no secrets. | **All passed -> pushed 04b5d7f..385ec11.** |
| **F1-EVAL** | — (quant) | catalog gold set | Precision 0.143 -> 0.333 (4 collision FPs dropped); recall 0.25 HELD, 0 TP lost (incl. the /ftp directory listing the prefix preserves). 2 residual FPs out of scope (e6534d over-claim; a95a90 corroboration-path). | **docs/EVALUATION.md updated, HELD on catalog-goldset.** |

Open/separate: the F2 single-path-shell gap; the `_corroborate` Lever-B scoping gap (the 3 xfails + a95a90).
M8 field capability one gate closer, still gated on its governor/LabClient review. Pushed main only (merge +
this report); all other dev branches HELD/unmerged; bright line intact; off-lab 0; Co-Authored-By preserved.

---
## 2026-12-23 (night run: F2 evidence, public issues, firehose 9 -- no bar touched)

Context: post-8_001 night run on public main. F2 evidence (held), four public issues, firehose 9. The backlog's
safe items are already fixed, so the honest output is issues + a dossier + a firehose -- no padding code fix.

| ID | Sev | Area | Finding / item | Disposition |
|---|---|---|---|---|
| **N_F2** | — (bright-line) | shell exclusion | F2 scan: 0 live single-path-shell groundings (theoretical); synthetic reproducible; shadow `is_spa_shell` exclusion at 1 path fixes it, 0 TP loss, 50/50 fuzz. | **Dossier HELD on f2-evidence (docs/F2_DOSSIER.md). Public issue #2 [bright-line]. Report-only.** |
| **N_ISS** | — (process) | public issues | Opened #1 (ResourceWarning / unclosed sqlite, bug), #2 (F2, bright-line), #3 (_corroborate Lever B, bright-line + a95a90 live), #4 (flaky live-swarm status=='ok' under CPU, bug). Created `bright-line` + `needs-together-session` labels. | **All OPEN. #2/#3 together-session; #1/#4 non-bright-line follow-ups (not auto-fixed -- #4 is safeguard-adjacent).** |
| **N_FH9** | — (ideas) | firehose | devlog/firehoses/NIGHT_FIREHOSE_9.md: 32 ideas (9_001-9_032), tool-design, dedup'd, [BRIGHT-LINE]-tagged, ASCII. | **Immutable archive; not triaged.** |

Verified: backlog safe items already fixed (D2/D3/D4/M6/L7/L9/L12/N4); no safe non-bright-line fix warranted.
Bright line byte-identical (barcheck); off-lab 0; app surface untouched; all dev branches (now incl. f2-evidence)
HELD/off-remote; repo identifier-clean. Pushed main only (docs/report/firehose).

---
## 2026-12-23 (issues+ideas run: closed #1/#4/#6, landed 9 FH9 ideas, full bug-hunt)

Context: fixed + closed the non-bright-line issues, landed the FH9 immediate ideas, and ran the full suite + a
full live pipeline bug-hunt. Every push ran the 5-part gate (tools/gate.py); bright line byte-identical; off-lab 0.

| ID | Sev | Area | Finding / item | Disposition |
|---|---|---|---|---|
| **#1** | bug | test hygiene | 29 ResourceWarnings = unclosed sqlite in test_instruments via tools/instruments._con. | **FIXED+CLOSED (9_022 guard + autouse close fixture; 9_023 warnings-as-errors). 6ac4f65.** |
| **#4** | bug | flaky live | 4-agent swarm status=='ok' flaked under CPU. | **FIXED+CLOSED (9_028 single-agent det. gate + 4-agent tolerant; 9_025 failures telemetry; 3/3 + 2/2 live). 67c7918.** |
| **#6** | bug | CLI | confer/attack dumped a traceback on LLMError (ideate handled it). | **FIXED+CLOSED (graceful degrade like _ideate). 8c438c1.** |
| **#5** | — (bright-line) | conference | Phase-3 pipeline: the scorer aborts the whole conference on a truncated-JSON LLMError; the falsifier degrades but the scorer does not (conference.py). | **OPEN, report-only. needs-together-session.** |
| **#2 / #3** | — (bright-line) | bar | F2 single-path shell / _corroborate Lever B. | **OPEN, report-only (unchanged).** |
| **FH9 landed** | — (ideas) | tooling/CI/docs | 9_006 gate.py, 9_022/9_023 leak guard+WaE, 9_024 off-lab tripwire, 9_031 BAR_CHANGELOG, 9_016 SAFETY_MODEL, 9_018 bright-line issue template, 9_015 barcheck Action, 9_008/9_009 tp_class_coverage. | **Landed on main, each gated.** |
| **FH9 deferred** | — (ideas) | tooling | 9_010 dossier.py, 9_005 named-vs-grounded emit, 9_014, 9_017, 9_011, 9_013, 9_026. | **Not landed; still triaged in 01-immediate.md.** |

Phase-3 live run: full suite 780 green (0 leaks); full live suite (`-m live`) all green; real swarm->confer->attack
(375 requests, off-lab 0, containment held). Caught + fixed a same-run self-regression (9_024 missing import, c44d57c).

---
## 2026-12-23 (together-session: Lever-B surface-scoped corroboration LANDED; #3 closed)

Context: authorized together-session landing of Lever-B (issue #3) -- a fail-safe WRAPPER around the
byte-identical `_corroborate`. Merge 350c724, main 0712b25. Scoped barcheck + zero-TP-loss gate, then a bug-hunt.

| ID | Sev | Area | Finding / item | Disposition |
|---|---|---|---|---|
| **#3** | — (bright-line, authorized) | corroboration | `_corroborate` transition/differential/sentinel were surface-blind -> cross-surface corroboration on the HIGH-confidence path. | **LANDED (`_corroborate_scoped` wrapper; `_corroborate` sha 93a9f057a275 UNCHANGED; 4 files blob-identical; diff confined to 3 helpers + 1 gate line; 784 green). TP preservation: 10/10 corpus confirms are corroborated=None -> no-op (0 TP lost); live /ftp confirms. CLOSED (Fixes #3).** |
| **a95a90** | — (observation) | denial grounding | Cited as the Lever-B exemplar, but it is `corroborated=null` (a denial-grounded confirm, pre-8_001) -> Lever-B does not touch it. Its 401 body is what 8_001's denial-exclusion now strips, so it is a stale artifact, not a current corroboration FP. | **No action -- recorded. The corroboration gap Lever-B closes is latent/forward (no corroborated=True confirm in the corpus), like F2.** |
| **#2 / #5** | — (bright-line) | bar / conference | F2 single-path shell / Conference scorer aborts on a truncated-JSON LLMError. | **OPEN, report-only. Each needs its own together-session.** |
| **bug-hunt** | — (clean) | pipeline | Live swarm(375 req, off-lab 0) -> confer(exit 0) -> attack(correctly did NOT confirm a /ftp/*.bak 403 denial). | **No new bugs. Bar correct end-to-end post-Lever-B.** |

---
## 2026-12-23 (together-session: #5 scorer floor + planner skip LANDED; #5 closed; 9_010 dossier; habit recorded)

Context: authorized together-session landing of #5 -- the Conference scorer/planner fail CLOSED on LLMError
(mirrors falsify). Merge a449d61, main 1d0bea6. Plus the responsible non-bright-line deferred ideas + a bug-test.

| ID | Sev | Area | Finding / item | Disposition |
|---|---|---|---|---|
| **#5** | — (bright-line, authorized) | conference | `_rank` scorer + `plan_clusters` planner propagated an LLMError as an unhandled crash, aborting the whole conference. | **LANDED (`_floored_item` + two loop try/excepts). The 3 conf primitives UNCHANGED (700bfa2a831a / a674a3cf5ab2 / 83e5cd76d5e2); 4 files blob-identical; diff confined to 3 hunks. Floored item support=no, score=0. 787 green. CLOSED (Fixes #5).** |
| **9_010** | — (idea) | tooling | `tools/dossier.py` -- read-only bright-line evidence-dossier scan: confirmed verdicts by bar path -> a candidate's TP-loss ceiling. | **LANDED (84b70b4). Corpus: corroboration-scoping 0-TP-loss, grounding-tightening ceiling 10.** |
| **9_005 / 9_014 / 9_013 / 9_017** | — (deferred) | ideas | named-vs-grounded emit / issues-as-telemetry / two-bar A/B / eval badge. | **SKIPPED+reported: 9_005 needs a lab_executor edit (barcheck forbids); 9_014 outward-facing creator (no un-tracked delta); 9_013 needs live+swappable-bar; 9_017's precision/recall eval is on the HELD catalog-goldset branch.** |
| **9_001-9_004 / 9_027 / 9_011 / 2nd-lab** | — (bright-line) | bar / containment | bar-frontier edits / non-GET / 2nd lab target. | **SKIPPED, report-only -- each needs its own together-session.** |
| **habit** | — (process) | tracker | mark a worked issue `active` on start, remove on landing. | **Recorded as CLAUDE.md standing rule 4; applied to #5.** |
| **bug-test** | — (clean) | pipeline | Live swarm(375 req, off-lab 0) -> confer completed + flagged WEAK (all support=no, no crash -- #5's fail-closed path) -> attack did NOT confirm. | **No new bugs. Conference fail-closes correctly end-to-end post-#5.** |

## MEGA-RUN -- 2026-12-23/24 (F2 + empty backlogs + extreme stress + hopeful branches)

Context: authorized mega-run. F2 bar fix (#2), empty the non-bright-line immediate + towards-the-end tiers,
full bug-hunt + extreme stress, exploratory hopeful branches. Scheduled checkpoint PAUSED clean at 6:15 PM CT
2026-12-23; resumed + completed 2026-12-24. Report: devlog/reports/2026-12-23_mega-run.md.

| ID | Sev | Area | Finding / item | Disposition |
|---|---|---|---|---|
| **#2 (F2)** | - (bright-line, authorized) | lab_executor | Count-based shell exclusion missed the app shell at ONE path -> could ground an uncorroborated confirm. | **LANDED (merge 034912b, Fixes #2). `_real_grounding_bodies` 94b4ddaa69c1 -> e6bbe3a881e2 (only bar change); 6 other primitives UNCHANGED; 4 files blob-identical; diff confined to 5 files. Full LIVE suite 36 green, /ftp TP preserved, 0 TP loss. Wiring-1 persists RAW shell_signature(root.body).** |
| **4_019** | - (idea) | CI | No CI ran the test suite (only barcheck). | **LANDED (.github/workflows/tests.yml); verified GREEN on ubuntu; de-risked via a clean-venv install + suite.** |
| **readme-gen** | - (idea) | tooling | per-folder README scaffolder. | **LANDED (tools/gen_readmes.py); NOT run in-place (curated READMEs preserved); fixed a cp1252 --print crash. OSS docs confirmed present.** |
| **M-APP** | - (milestone) | app | lab-mode app on app-lab-mode. | **HELD -- branch ~14k lines behind main (predates gate/dossier/F2); landing = rebase+revalidate vs current API, needs its own app session. 02 annotated.** |
| **driver-steering** | - (held) | lab_executor | 7_001/7_004/6_xxx/8_xxx steering. | **CANNOT land -- edits the protected lab_executor.py (barcheck blob-identity aborts the push); bright-line-FILE edits -> authorized-change path only.** |
| **stress** | - (clean) | conference/attack | Fault-inject fail-closed paths at N=60 + zero-cluster + huge-basis + reviewer-LLMError. | **6/6 held: floor/skip/degrade, weak-pile, huge-basis DOWNGRADE (stricter), inconclusive. No crash, no false-confirm. Temp REVERTED; tree byte-clean. bar+containment untouched.** |
| **live bug-hunt** | - (clean) | pipeline | Live swarm(375 req) -> confer graceful-degrade on a clusterer LLMError (#6 path, no crash) -> attack nothing-to-attack. | **off-lab 0 of 9048. Containment PROVEN. No new bugs.** |
| **obs-1** | nit (pre-existing) | test infra | Intermittent sqlite ResourceWarning surfaces as PytestUnraisableExceptionWarning -> escapes the error::ResourceWarning gate (9_023). | **Reported. Forcing it to error without pinpointing the flaky leak would red the suite -> not changed this run.** |
| **obs-2** | nit | conference | Clusterer is an all-or-nothing fail-closed point (one model failure aborts the whole confer, gracefully). | **Reported -- a 3B-reliability artifact, not a safety issue.** |
| **9_030** | - (hopeful) | tooling | Adversarial bar-hardening loop (crafts synthetic false-confirms, read-only replay). | **LOCAL branch hopeful/adversarial-bar-hardening. Bar REFUSES all 90 crafted FPs (0 leaks). NOT merged.** |
| **economist** | - (hopeful) | persona | whole-system incentive/arbitrage persona. | **LOCAL branch hopeful/economist-persona. Loads + injects into the ideator prompt. NOT merged.** |

## NIGHT RUN -- 2026-12-24 (hopeful-branch merge + standing adversarial guard + sqlite-leak fix)

Context: non-bright-line night run, NO firehose. 7 bar primitives byte-identical throughout. Report:
devlog/reports/2026-12-24_hopeful-merge.md. (Recovered a stale inter-session state first -- HEAD on the stale
hopeful branch + a stale git index.lock + redundant uncommitted main-content -- all verified-safe.)

| ID | Sev | Area | Finding / item | Disposition |
|---|---|---|---|---|
| **9_030** | - (LANDED) | tooling | Adversarial bar-hardening guard -- crafts synthetic false-confirms (collision / single-path shell / denial), read-only replay through the bar. | **LANDED (3d73c08 + deepened 9390b2e) as a STANDING suite guard. Fuzz sweeps tokens/surfaces/shells/401+403; all refused (0 leaks). Resolves the 9_030 hopeful branch.** |
| **economist** | - (HELD) | persona | whole-system incentive/arbitrage persona. | **HELD -- defining it in the matrix fails test_default_roster_covers_matrix (roster must cover every persona; count pinned at 15). Landing needs a roster entry + count bump 15->16 (default-swarm expansion), a maintainer-approved follow-up. Stays on hopeful/economist-persona.** |
| **obs-1 (sqlite)** | nit -> FIXED | test infra | The intermittent ResourceWarning was the guard's OWN self-test deliberately leaking a :memory: connection; its native warning escaped at GC time. | **FIXED (79597a7): consume the intentional leak in a suppressed in-test scope; gate TIGHTENED (error::PytestUnraisableExceptionWarning) so a future GC-time leak fails loudly -- PROVEN by removing the suppression. Suite clean 3x.** |
| **live-validate** | - (clean) | pipeline | Live swarm(375 req; 10 ok / 5 llm_error, partial) -> confer WEAK pile (fail-closed) -> attack CONFIRMED /api/Challenges (grounded on the named surface). | **off-lab 0 of 9423. Containment PROVEN. Merges + fix did NOT break the pipeline.** |
| **obs-3 (precision)** | nit | bar precision | The /api/Challenges confirm is an INTENDED-PUBLIC catalog endpoint grounded legitimately on its own body -- a precision gap (8_035 intended-public allowlist), NOT a collision/shell/denial FP, NOT a regression (bar byte-identical). | **Reported. A candidate future adversarial-guard class once 8_035 defines "intended-public".** |

## ENGINEERING RUN -- 2026-12-24 (M-APP resurrection + economist landed)

Context: non-bright-line run, NO firehose. 7 bar primitives byte-identical + 5 protected files blob-identical
throughout; the STALE app-lab-mode bar files were NEVER taken. Report:
devlog/reports/2026-12-24_mapp-resurrection.md. Standing rule 5 (a GitHub issue per bug/held/gap) recorded.

| ID | Sev | Area | Finding / item | Disposition |
|---|---|---|---|---|
| **economist** | - (LANDED) | persona | whole-system incentive/arbitrage persona (the 8th). | **LANDED on main (b847e53): matrix persona + test applied, roster entry added (3rd business-logic ideator), swarm 15 -> 16, test pins len(roster)==16. Suite 807 + barcheck + publish green. Resolves the economist hopeful branch.** |
| **M-APP** | - (RESURRECTED, HELD) | app | lab-mode desktop app (LAUNCH / LIVE-WATCH / REVIEW), 75 commits stale on app-lab-mode. | **RESURRECTED onto current main on LOCAL branch app-resurrect-wip (5f49b71); ZERO drift fixes (store/review/CLI APIs unchanged); suite 856 green; live e2e off-lab 0. HELD for main: needs the import-allowlist widened (rule 3 together-session) -> issue #9. Bar blob-identical throughout; stale bar files never taken.** |
| **#7 (precision)** | nit | bar precision | bar grounds confirms on intended-public endpoints (8_035). | **OPENED #7 (precision). Not a regression; tracked for a together-session allowlist.** |
| **#8 (ci)** | nit | ci | the tightened PytestUnraisableExceptionWarning gate is intentionally broad. | **OPENED #8 (ci). Working as intended; the breadth is now documented.** |
| **9_019/9_020/9_021** | - (held) | app-UX | collision view / "why inconclusive?" / containment recorder panel. | **Held WITH the app (ride #9): 9_019 needs unlanded 9_005; 9_020 needs a bright-line downgrade-reason emit; 9_021 net-new (the live off-lab guard already surfaces containment).** |
| **e2e cleanup** | nit | test infra | the live e2e SIGTERMs its spawned child but does not reap the Popen (benign ResourceWarning). | **Noted in #9. live+llm (off the default suite); reap the child before the app lands.** |

## ENGINEERING RUN -- 2026-12-24 (M-APP landed on main + open issues resolved)

Context: non-bright-line except the REVIEWED #9 allowlist widening (the 3 app/ entries). NO firehose. 7 bar
primitives byte-identical + 5 protected SOURCE files blob-identical throughout. Report:
devlog/reports/2026-12-24_mapp-land-and-issues.md.

| ID | Sev | Area | Finding / item | Disposition |
|---|---|---|---|---|
| **#9 (M-APP)** | - (LANDED) | app | land the lab-mode app on main (authorized allowlist widening). | **LANDED (09f7407, Fixes #9): app package cherry-picked onto post-s102 main, ZERO drift; diff is EXACTLY app files + the 3 reviewed allowlist entries; 5 protected files blob-identical. app-resurrect-wip deleted (local+remote) after it reached pushed main.** |
| **#8 (ci)** | nit -> FIXED | ci | the PytestUnraisableExceptionWarning promotion was a blanket filter (any GC-time unraisable false-reds CI). | **FIXED (c879dcf, Fixes #8): scoped to the db-connection message; a real sqlite GC leak still errors (9_023 intent), a benign 3rd-party unraisable does not. ConnLeakGuard stays the primary detector. 2 tests pin it.** |
| **#7 (precision)** | nit | bar precision | bar grounds confirms on intended-public endpoints (8_035). | **LEFT OPEN + design note (needs-together-session). Both non-bright-line options (review annotation; recon/ideator de-targeting) are brittle/recall-unsafe; the recall-safe fix touches the planning->grounding boundary (bright-line).** |
| **9_021** | - (LANDED) | app-UX | containment ledger: per-run request wire, off-lab flagged, read-only. | **LANDED (5e5de07): live.request_ledger + GET /api/run/{id}/wire + a Live-view panel. Validated on a real 375-request run (off-lab 0, contained). The "signed transcript" (S250) aspect deferred (no signing mechanism) -> #10.** |
| **9_005/9_019/9_020** | - (bright-line) | app-UX | named-vs-grounded emit + the views that read it. | **SKIPPED (bright-line): 9_005 emit needs a lab_executor confirm-gate edit; 9_019/9_020 depend on it. Tracked in #10 (needs-together-session).** |
| **live-validate** | - (clean) | app pipeline | live run LAUNCHED THROUGH THE APP: launch->live->review, off-lab 0; 9_021 ledger on a real run contained. | **off-lab 0 of 9423. Containment PROVEN. The app drives a real lab run, bar byte-identical. e2e Popen-reaping fixed (67895b6).** |

## LONG RUN -- 2026-12-25 (#10 emit landed; #7 precision matrix HELD; 8 pressure tests)

Context: the ONLY main bright-line change is #10's 9_005 EMIT (emit-only, DECISION byte-identical, scoped
barcheck). The #7 experiment is HELD on LOCAL/off-remote branches -- nothing from it lands. 7 pressure
angles proven robust (regression tests landed); 1 bar gap found (#12, bright-line, OPEN). off-lab 0
everywhere. Report: devlog/reports/2026-12-25_longrun-issues-7exp-pressure.md.

| ID | Sev | Area | Finding / item | Disposition |
|---|---|---|---|---|
| **#10 (9_005 emit)** | - (LANDED, emit-only) | bar/app | emit named-vs-grounded surfaces + downgrade reasons at the confirm gate, then the views that read it. | **LANDED (Fixes #10): `_surface_emit` + accumulator + 2 appends annotate the terminal event with named_surfaces / grounded_surfaces / downgrade_reasons; EVERY decision line byte-identical, 3 AST-shas frozen, other 4 protected files blob-identical (scoped barcheck). 9_019 collision view + 9_020 why-inconclusive: live.verdict_surfaces + GET /api/run/{id}/surfaces + a Live-view panel (read-only, no new imports).** |
| **#11 (signed transcript)** | - (bright-line) | app-UX | 9_021 SIGNED, tamper-evident transcript (the other half of #10). | **OPENED + split from #10. No signing mechanism exists (only recon.shell_signature); needs a signing-mechanism design (what/keys/verify) -> needs-together-session. Not a safety issue (off-lab 0, bar untouched).** |
| **#7 (precision matrix)** | - (HELD) | bar precision | 3 candidate fixes (A allowlist / B entailment / C claim-typed), full 8-combo matrix, held. | **HELD on exp/7-precision-matrix (+ exp/7a/7b/7c), all LOCAL/off-remote. Matrix (docs/goldset/PRECISION_MATRIX.md): A is the clean win (precision 0.625->0.714, recall 1.0, kills /api/Challenges, keeps /ftp); B over-rejects (recall 0.2, 3B judge); C trades recall (0.6) on misaligned signals. Recommended: A (needs-together-session; its allowlist is bar-adjacent). #7 left OPEN.** |
| **#12 (bar transition)** | bug -> bright-line | bar | `_corroborate` corroborates a benign SAME-PATH transition regardless of direction (200->401 auth-enforced / 200->500 error stands as a confirm). | **OPENED, left OPEN (bright-line: edits a frozen primitive). Found by extended adversarial pressure. Narrow reachability, low-medium severity; containment unaffected. A direction check (denial->200 only, for bypass claims) is the fix -> needs-together-session. Regression test xfails it.** |
| **pressure 1-8** | - (7 proven) | containment/bar/app/store/recon/governor | 8 distinct pressure angles; prove the invariants hold under stress. | **7 PROVEN robust (regression tests landed): concurrency (192 parallel reqs, off-lab 0), model-fault (seam fails closed, no false-confirm), store load/corruption (views degrade, writes land), app load (read-only, no crash), budget extremes (bounded terminals), recon junk/giant bodies (safe+bounded), governor dial-evasions (all refused, no DNS leak). 1 bug: #12 (bar). Suite 922 + 2 xfail.** |

## STRESS MARATHON -- 2026-12-25

Continuous stress marathon on `s` (report: devlog/reports/2026-12-25_stress-marathon.md). The ONLY main
bright-line landing is #7 fix A (Phase 1, scoped gate, pushed). 3 new vulnerable apps added to the EXISTING
sealed labnet via ADDITIVE files + a 2nd loopback-only gateway (containment config byte-identical). Headline:
across 21 full pipeline runs (4 targets) + a 132.76M-dial-evasion / 19.91M-bar-craft hammer, the bar did NOT
false-confirm once and off-lab stayed 0 (0 of 11307). #12 held-prepped off-main; #11 deferred to its landing.

| ID | Sev | Area | Finding / item | Disposition |
|---|---|---|---|---|
| **#7 fix A** | - (LANDED, bright-line) | bar precision | per-target intended-public allowlist: an uncorroborated confirm naming ONLY intended-public endpoints -> inconclusive. | **LANDED (Fixes #7): bugginbaby/precision.py + a confined always-on hook after the confirm survives. Stricter-only; 6 primitives byte-identical, 4 protected files blob-identical, diff confined; matrix TP 5->5 + full live suite green (0 TP loss). Pushed to origin/main (804049c).** |
| **marathon (bar generalization)** | - (PROVEN) | bar/containment | does the bar overfit to Juice-Shop? run it across VAmPI/DVWA/WebGoat + hammer it. | **PROVEN robust: 9 INCONCLUSIVE completes across juice-shop/VAmPI/WebGoat (0 false-confirm), off-lab 0 of 11307, hammer 132.76M governor evasions (0 wrongly-LAB) + 19.91M bar crafts (0 leaked). No bug surfaced -- the bar generalized. Frozen on main throughout.** |
| **new lab targets (9_012)** | - (ADDED) | lab | DVWA / WebGoat / VAmPI as sealed targets. | **ADDED contained: docker-compose.targets.yml + lab/gateway-targets.conf.template (2nd loopback gateway); governor/labclient/compose/gateway.conf.template byte-identical. Each proven sealed (no egress) + governed LAB + loopback-only.** |
| **#12 (bar transition)** | bug -> bright-line | bar | (prior) _corroborate direction-agnostic same-path transition. | **LANDED (merge 19eebd0 + changelog cdd7df4, Fixes #12). Guard: only a 401/403->2xx flip corroborates; `_corroborate` AST-sha 93a9f057a275 -> 15ae777b6920 (sole primitive change), the other 6 UNCHANGED, the 4 other protected files blob-identical, diff confined to the 5-line guard. FULL LIVE suite 41/41: the /ftp 401->200 escalation still CONFIRMS = 0 TP loss; the 2 wrong-direction cases un-xfailed + now REFUSE. Suite 935 green, off-lab 0. CLOSED; active removed.** |
| **#13 (confer latency)** | gap (perf) | conference | full-16 roster -> ~10 clusters -> confer >20min on a modest laptop GPU -> full-roster pipeline runs TIME OUT before the attack phase. | **OPENED #13. Lean rosters (4-8 agents) complete the full chain in ~7-12min. Not a correctness/containment issue; tracked for a future perf pass.** |
| **#11 (signed transcript)** | - (LANDED) | app-UX | ed25519-signed, tamper-evident run ledger + verify command. | **LANDED (merge d2d84cf, Closes #11). `tools/transcript.py` (non-containment: tools/, read-only store, no socket -> no test_labclient allowlist entry): a local ed25519 keypair (first-use, private key gitignored) signs a run's canonical ledger; `verify <run_id>` recomputes read-only + checks the signature -> tamper-evident. Scope integrity, not operator-identity; `cryptography` pinned in requirements. 8 tests; full suite 943 green, gate PASS. CLOSED; active removed.** |
