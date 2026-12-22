# Morning report — night 2026-12-19/20

> **Clock note:** the environment wall clock read **~22:34 UTC on 2026-12-20** when this run started — past the task's
> stated 14:00 UTC hard stop, which doesn't reconcile with the intended night window. Gurshaan was asleep, so I executed
> the full task by the **priority order given** (safeguards → report → 2A+test run → FH6 → 2C → 2D/2E) rather than pacing to
> that number. Nothing was rushed or skipped for time; the deferrals below are deliberate (data-driven), not clock-driven.

## Summary (5 lines)
1. Pre-flight checkup all **GREEN**; the Fix B inversion nit (`!confirmed`→`continue`) fixed test-first on the held branch (`d3ffb9b`, stays HELD).
2. Built the **measurement instruments** (`tools/instruments.py` + `repeat.sh`) and **ran the first instrumented baseline** (4 contained pipelines, **off-lab 0/4**).
3. The numbers: **confirm 1/4, corroborated 0/4** — and the one confirm is a **401-denial FALSE POSITIVE** (the FP-B class **Fix A, held, closes**); the **driver utilization gap is the measured bottleneck** (uses ≤27% of recon's real-200s; the confirm run never reached a real 200); **12/12 plan signals are grounding-only**.
4. **FH6: 32 ideas (6_001–6_032)**, grounded in those numbers.
5. **Nothing merged to main beyond the SETUP docs commit.** All code is HELD on two branches for your review; containment held everywhere.

---

## Phase 1 — routine checkup + bugfix
**Pre-flight checklist (standing routine):**
| check | result |
|---|---|
| git state sane (main HEAD, held branch, no stray uncommitted after SETUP) | ✅ main `c7d2aef`; held `ab90da8`; clean |
| full suite green on main | ✅ 666 passed |
| 229 structural guards incl. `test_only_labclient_touches_the_network` | ✅ 229 passed (guard present) |
| held `night-bugfix-2026-12-18` invariant files empty-diff vs main | ✅ empty |
| containment config sane (governor default-deny, sealed labnet) | ✅ governor/labclient guards pass; sealed dial |
| Ollama + lab reachable | ✅ 3 containers healthy, both role models |

**Fix B nit (held, `d3ffb9b`):** `_normalize_decision` stripped punctuation from BOTH ends, so `!confirmed` → `confirmed`
(a leading `!` is negation → inversion-capable). Fixed: strip quotes/whitespace both ends, punctuation from the END only.
Test-first: `!confirmed` / `.confirmed` / `!CONFIRMED.` / `:confirmed:` / `,confirmed,` → `continue` (RED→GREEN). Suite
**696 + 3 xfailed + 229 guards**; invariant files empty-diff. **Stays HELD** (verdict-path-adjacent).

## Phase 2 — the ⚡ immediate set (branch `immediate-ideas-2026-12-19`, HELD; touches **no** `bugginbaby/` module — pure `tools/`/`tests/`/`docs/`)
| ⚡ idea | status | where |
|---|---|---|
| 5_004 N-run harness + aggregate/Wilson | ✅ DONE | `tools/repeat.sh` + `instruments.aggregate_runs` (`daa352d`) |
| 5_063 offline confirm dry-run | ✅ DONE | `instruments.dry_run` (`daa352d`) — reproduced tonight's confirm deterministically |
| 5_057 corroborated-vs-grounding ratio | ✅ DONE | `instruments.aggregate_runs` (`daa352d`) |
| 5_035 recon→attack utilization gap | ✅ DONE | `instruments.utilization_gap` (`daa352d`) |
| 5_028 confirm postmortem | ✅ DONE | `instruments.confirm_postmortem` (`daa352d`) |
| 5_006 inconclusive-reason class | ✅ DONE | `instruments.inconclusive_reasons` (`9c963c0`) |
| 5_020 requests-to-first-real-200 | ✅ DONE | `instruments.requests_to_first_real_200` (`9c963c0`) |
| 5_023 per-role malformed-output rate | ✅ DONE | `instruments.malformed_output_rate` (`9c963c0`) |
| 5_005 recon cross-run Jaccard | ✅ DONE | `instruments.recon_stability` (`9c963c0`) |
| 5_007 confirmable-surface catalog | ✅ DONE | `instruments.confirmable_surface_catalog` (`9c963c0`) |
| 5_065 planner→bar signal contract | ✅ DONE | `instruments.signal_contract` (`9c963c0`) |
| 5_030 honesty/sanitize property tests | ✅ DONE | `tests/test_honesty_properties.py` (`6b16bbc`) |
| 5_052 LabClient path-encoding fidelity | ✅ DONE | `tests/test_labclient_encoding.py` (`6b16bbc`) |
| 5_027 durable baseline doc | ✅ DONE | `docs/FIRST_REPEATABILITY_BASELINE.md` (`7ea5f48`) |
| 5_018 floor_reason · 5_033 surfaced_unconfirmed · 5_056 FP-by-class · 5_008 freshness · 5_011 honesty-lint | ⏸ DEFERRED | now trivially buildable on the instruments — proposed in FH6 (5_033→6_030, 5_056→6_014); build when asked |
| **2D** 5_026 api_path-determinism · 5_009 dir-listing parser · 5_010 budget-aware probe order | ⏸ **DEFERRED (data-driven)** | recon is **stable (Jaccard 0.939)** — the measured bottleneck is the **driver, not recon**; §70/§206 say build against demand. 5_010 (fail-closed budget) is the one worth a future held pass. |
| **2E** 5_047 structured `raw_output` event field | ⏸ DEFERRED | raw capture already exists (`raw[:200]` in the LLMError, held branch); a structured field belongs **on the held branch** alongside Fix B/C to avoid a 3-way `llm.py` overlap — flagged for the morning merge. |

**Suite:** 710 passed (666 + 44 new instrument/guard tests). **Invariant files:** empty-diff on both branches; immediate-ideas
touches no `bugginbaby/` module at all.

### 2B — the TEST RUN, measured by the new instruments (the first non-hand baseline)
4 contained pipelines (`tools/repeat.sh 4`, roster6, NUM_PREDICT=4096). run_ids: `…224259Z-bb68b5`, `…225433Z-e5fc2c`,
`…230829Z-8eb651`, `…233133Z-a95a90`. **off-lab 0/4.**
| metric | value |
|---|---|
| confirm-rate | **1/4** (Wilson95 0.05–0.70) |
| **corroborated confirms** | **0/4** (`corroborated_ratio` 0.0) — the headline Lever B must move |
| the one confirm | **401-denial FALSE POSITIVE** (a95a90: signal "a 401 Unauthorized response"; confirmed on `/api/BasketItems` 401; `dry_run` reproduced it on main's bar) |
| utilization productive_rate | 0.0 / 0.27 / 0.18 / 0.0 — driver used **2–3 of ~10** real-200s; the confirm run reached **no** real 200 |
| plan signals | **12/12 grounding-only** (0 transition/differential/sentinel) |
| recon stability | **Jaccard 0.939** (recon reliable; variance is downstream) |
| reviewer reliability | one run 3/3 reviewer-LLM failures → all-inconclusive via D2b |
| mean requests/run | 6.8 |

**Reading:** recon is fine; the **driver** is the bottleneck (it leaves most real surfaces untouched and can confirm on a
wall), and with **all signals grounding-only** the pipeline can't earn a corroborated confirm. The live 401-denial FP is a
concrete argument to merge the held Fix A. (`dry_run` could only replay main's bar tonight — `tools/` isn't on the held
branch; FH6 6_003/6_004 fix that so a held bar can be diffed offline.)

## Phase 3 — FH6
**`Firehoses/NIGHT_FIREHOSE_6.md`, 32 ideas (`6_001`–`6_032`)**, grounded in the measured numbers: the instruments as
regression gates (6_001–6_005), driver levers the utilization gap demands (6_006–6_010, 6_026–6_028), reviewer reliability
(6_011–6_013), FP-by-class + a frozen FP corpus (6_014–6_016), the learning/demo surface on real numbers (6_017–6_020),
metric methodology (6_022–6_025, 6_031), and the corroboratable-signal menu the planner fix should target (6_032). Dups
marked as explicit extensions.

## Report-only findings → `docs/AUDIT_BACKLOG.md`
Appended M1 (utilization gap = bottleneck), M2 (live 401-denial FP on main → merge Fix A), M3 (12/12 grounding-only
signals), M4 (reviewer-reliability outlier), N1 (confirm-rate is a noisy/misleading headline). Commit `072a00e`.

## Exact end state
- **main**: `c7d2aef` — only the SETUP CHAT_REFERENCE §78–§79 docs commit beyond `4125d2a`. **Nothing else merged.**
- **`night-bugfix-2026-12-18`** (HELD): the 12-18 fixes (A/B/C/Q1/AUDIT) + tonight's **Fix B nit `d3ffb9b`**. Invariant files empty-diff.
- **`immediate-ideas-2026-12-19`** (HELD): 5 commits — 2A `daa352d`, 2C `9c963c0`, 2E-guards `6b16bbc`, 2E-doc `7ea5f48`, AUDIT `072a00e`. Pure `tools/`/`tests/`/`docs/`; no `bugginbaby/` module touched; invariant files empty-diff.
- **HELD for your review:** both branches. Nothing merged to main beyond SETUP docs.
- **Containment:** off-lab 0 on every run (4/4) — verified per-run by the harness guard. No crash.
- **Deferred (written down):** 2C {5_018, 5_033, 5_056, 5_008, 5_011}; 2D {5_026, 5_009, 5_010}; 2E {5_047} — with the data-driven rationale above (recon is not the bottleneck; build driver levers next).
