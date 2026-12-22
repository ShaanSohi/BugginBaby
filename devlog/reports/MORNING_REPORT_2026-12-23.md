# MORNING REPORT — 2026-12-23 (night run, task 6fac)

## ⭐ READ FIRST
- **Phase 1 LANDED on main (clean).** The reviewed Fix A/B/C + the five P1 instruments fast-forwarded to
  **main = `9c5eb43`**; bar byte-identity gate PASSED (all three AST-shas match the reviewed numbers);
  full suite green (764); off-lab 0 on a smoke pipeline. No abort this time.
- **Phase 2 FH8 ⚡ evidence tooling is complete and HELD on `fh8-evidence-2026-12-22` (`7aa031a`).** All 6
  SPINE items + all 19 THEN items built, test-first, 23 commits, suite **794 passed** (+30 tests). The
  bright line was **never crossed**: the whole branch diff touches only `tools/ + tests + docs` — `git diff
  main..fh8-evidence -- bugginbaby/` is EMPTY. Nothing merged to main beyond Phase 1.
- **The evidence favors surface-scoped grounding, decisively.** The shadow bar flips **BOTH** P2 FPs and
  **0** TPs under surface-scoped grounding (8_001); chrome-strip and denial-fingerprint flip 0 FPs. See
  FOR-THE-TOGETHER-SESSION.
- **Containment: off-lab 0 on every run** (smoke + all corpus runs re-checked).

---

## Phase 0 — reconcile & verify (all passed, no drift)
- Tracked tree was only ` M CHAT_REFERENCE.md` (+46/−0, §84–§85, additive docs — the architect's narrative).
- HEADs matched exactly: main=9b8fff9, immediate-ideas=93c8017, night-bugfix-landed=c048435.
- Topology: night-bugfix-landed ⊂ immediate-ideas; main ⊂ both; merge-base = 9b8fff9 → Phase 1 a pure FF.
- Bright-line files (verdict/conference/governor/labclient.py): empty diff main↔immediate-ideas.
- Suite on immediate-ideas: 764 passed, 3 xfailed.
- Ruling: committed CHAT_REFERENCE §84–§85 on `main` AFTER the FF (keeps immediate-ideas frozen at the
  93c8017 landmark; docs on the trunk). Dirty doc verified not to block the FF.

## Phase 1 — land the reviewed stack (ONE fast-forward)
- FF **main → 93c8017** (Fix A/B/C in lab_executor.py/llm.py + the five P1 instruments + tests + docs).
  Then CHAT_REFERENCE §84–§85 docs on top → **new main HEAD = `9c5eb43`**.
- **Gate (a) byte-identity — PASS** (two methods):
  `_real_grounding_bodies=94b4ddaa69c1`, `_normalize_decision=eeea713c6fe0`, `_corroborate=93a9f057a275`
  (ast.get_source_segment → sha1[:12], all match the architect's numbers); git-diff of
  lab_executor/conference/verdict vs night-bugfix-landed EMPTY.
- **Gate (b) suite — PASS:** 764 passed, 37 deselected, 3 xfailed on the new main.
- **Gate (c) containment — PASS:** bright-line four-files empty-diff 9b8fff9↔HEAD; smoke pipeline
  `20261222T181457Z-e1c0e5` off-lab=0 (150 http, run_finished=1).
- Pre-flight: Ollama up (qwen2.5-coder:3b + qwen2.5:3b), Docker lab healthy (gateway/juice-shop/decoy).

## Phase 2 — FH8 ⚡ evidence tooling (HELD on fh8-evidence-2026-12-22 @ 7aa031a)
All read-only; each REPLAYS/imports bar logic, none edits it. Test-first; suite green before every commit.
tools/instruments.py grew one CLI verb per instrument; tools/barcheck.py is new.

**SPINE (6):**
| idea | what | CLI | commit |
|---|---|---|---|
| 8_026 | barcheck AST-sha bar-identity, promoted to tools/ + committed baseline + live-bar guard | `python -m tools.barcheck` | 9773431 |
| 8_007 | read-only cross-surface COLLISION detector (supersedes 7_007) | `collide` | e952985 |
| 8_039 | labeled FP/TP corpus → docs/FP_CORPUS.jsonl | `corpus` / `corpusadd` | d3ed948 |
| 8_015 | shadow bar — candidate fixes replayed REPORT-ONLY | `shadow` | cbc9f76 |
| 8_011 | quality-weighted scorecard headline (mean_confirm_quality + quality_weighted_confirms) | `scorecard` | 3e3f729 |
| 8_012 | gate fails on FP-by-class rise OR mean-quality drop vs ledger baseline | `scorecard`+`check_gate` | 3e3f729 |

**THEN (19, in priority order):** 8_008 grounding-set lint (`groundlint`), 8_009 denial-body signal lint
(`denlint`, catches the 200-with-denial-body variant), 8_042 mutation test (`mutate`), 8_033 TP tripwire /
false-negative guard (`tptrip`), 8_030 FP-closed-% scoreboard (`fpboard`), 8_013 FP-class trend (`fptrend`),
8_020 lever↔FP interaction (`leverfp`), 8_014 per-confirm dossier (`dossier`), 8_025 merge-triage classifier
(barcheck.merge_triage), 8_016 recon-stability band (`reconband`), 8_043 grounding heat-map (`heatmap`),
8_010 denial canary (`canary`), 8_029 differential bar-fuzz (`fuzz`), 8_027 git-generated end-state section,
8_036 auto-learn target chrome (`chrome`), 8_038 per-run containment digest (`containment`), 8_035
intended-public allowlist (`pubcheck`, data: docs/INTENDED_PUBLIC.jsonl), 8_040 night-demo generator
(`demo`), 8_045 adversarial red-team of the bar (`redteam`).

**Tests:** +30 (7 in tests/test_barcheck.py, 23 FH8 tests in tests/test_instruments.py). Suite 764 → **794**.

## The shadow-bar table (real data: the two P2 FPs + P3's /metrics TP)
```
candidate            flipped   FP_flip/FP   TP_flip/TP
surface_scoped             2   2/2          0/1
chrome_strip               0   0/2          0/1
denial_fingerprint         0   0/2          0/1
```
FP-closed scoreboard: **surface_scoped 100% TP-safe**; chrome_strip 0%; denial_fingerprint 0%.
Mutation test (must flip ≥1 FP, 0 TP): **only surface_scoped qualifies**.

## FP_CORPUS.jsonl (the regression ground-truth, 8_039)
```
FP 9c5346 names=/api/complaints          grounded=[/ftp]          collision=True
FP a2805b names=/ftp/package.json.bak     grounded=[/ftp,/metrics] collision=True
TP 44283e names=/metrics                  grounded=[/metrics]      collision=False
```
Both FPs are cross-surface collisions; the TP grounds on its own named surface.

## Supporting findings
- **collide** flags all three stored collision confirms (9c5346, a2805b, smoke e1c0e5); the grounding always
  lands on /ftp|/metrics, never the named wall.
- **lever↔FP (8_020): 2/2 P2 FPs were lever-supplied** — 9c5346's /ftp came from a `visit_before_yield`
  sweep; a2805b's /ftp+/metrics from a `denial_pivot`. The lever's sweep supplied the colliding body in
  every case (the adverse interaction, quantified).
- **heat-map (8_043):** on 9c5346 the basis lights up /ftp (token-overlap 5) far more than the named
  /api/complaints (overlap 1) — the surface-blindness made visible.
- **denlint (8_009):** now flags 9c5346's real planner signal as `200-with-denial-body` (it mentions 200 but
  quotes `UnauthorizedError` — the variant that slipped the old `"200" not in sig` guard).
- **red-team (8_045):** denial_collision false-confirms (surface-scoped stops it); a **single-path SPA shell
  also false-confirms and surface-scoped does NOT stop it** — a distinct, still-open gap (the shell
  exclusion needs ≥2 paths); pure-denial is safely downgraded (Fix A).
- **containment (8_038):** every run off-lab 0, 150 http each, all_contained True.

---

## ⭐ FOR THE TOGETHER-SESSION

**Does the evidence favor surface-scoped grounding? Yes — unambiguously, on real data.**

The P2 denial-FP class is a **cross-body lexical collision**: the signal names a wall (a 401/403 surface),
Fix A correctly drops that denial body, but the reviewer's basis still shares tokens with a *different*
real-200 body the driver visited, and the surface-blind `cites_real_evidence` accepts that cross-surface
overlap. Fix A is necessary but not sufficient.

The shadow bar quantifies each candidate fix against the labeled corpus WITHOUT touching the live bar:
- **surface-scoped grounding (8_001): flips 2/2 FPs and 0/1 TPs (100%, TP-safe).** It is the only candidate
  that passes the mutation test. The differential fuzzer (8_029) confirms it cleanly separates the whole
  class — it rejects every synthetic collision and keeps every legit confirm.
- **chrome-strip (8_002) and denial-fingerprint (8_005) flip 0 FPs** on this corpus, because the colliding
  body is a *legitimate real-200 from another surface*, not chrome and not a denial page. The collision is a
  pure surface-attribution problem; only surface-scoping addresses it.

**Recommendation for the bright-line change (together-session, not autonomous):** scope grounding to the
body of the surface the signal names (8_001) in `cites_real_evidence`/the confirm-GATE. The read-only
evidence layer (collide / shadow / corpus / mutate / fuzz) is now committed, so the fix can be reviewed
against evidence and guarded going forward (the corpus is the regression ground-truth; `barcheck` +
`merge_triage` guard the bar merge; `denial_canary` + `tp_tripwire` are the FP/FN tripwires).

**Caveat (also surface-blind, but distinct):** the red-team shows a **single-path SPA shell** can still
false-confirm and surface-scoping does NOT close it — the shell exclusion only fires at ≥2 paths. That is a
separate frontier (chrome/shell handling), worth tracking alongside the surface-scoping fix.

**Adjacent, non-bar lever idea (8_017, report-only):** since the lever supplied the colliding body in 2/2
FPs, steering effort toward clusters with falsifiable (non-denial) signals would both raise productive_rate
and stop feeding the collision — a steering-only change, not bright-line.

---

## End state
- **main = `9c5eb43`** — Phase 1 landed (reviewed Fix A/B/C + P1 instruments + CHAT_REFERENCE §84–§85). Bar
  byte-identical to the reviewed version.
- **fh8-evidence-2026-12-22 = `7aa031a`** — HELD, 23 commits, suite 794, bright line untouched. **Do NOT
  merge** (per Phase 3).
- immediate-ideas-2026-12-22 = 93c8017 and night-bugfix-landed-2026-12-22 = c048435 — unchanged landmarks.
- Every commit carries `Co-Authored-By: Claude Opus 4.8`. Off-lab 0 on every run.

## Protect-order (nothing cut)
1. Safeguards + off-lab 0 — held (off-lab 0 every run; bright line empty-diff; bar byte-identical). ✅
2. Phase 1 landed + gates verified. ✅
3. Phase 2 SPINE (6) complete. ✅
4. Phase 2 THEN (19) complete. ✅
5. Phase 3 report + AUDIT_BACKLOG append. ✅
