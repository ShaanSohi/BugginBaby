# Night log — conference robustness + model rework (2026-11-16, autonomous)

Branch **`conf-robustness-model-rework-2026-11-16`** — HELD, nothing merged, no attack fired, no safeguard touched.
Commits (main..HEAD): `f6f6f08` (fix+tests), `ea4e4eb` (models). Scope: `conference.py`, `config/models.yaml`,
`tests/test_conference.py` only. No `verdict.py` / clamp / adjudicate / `_enforce_verdict` / governor / LabClient / review.

## Task 2 — single-cluster degenerate fix (headline) — `f6f6f08`, test-first
- **Bug:** a lone cluster's prioritizer emits one ranking item PER MEMBER FINDING (over-coverage); `_resolve_ids`
  refused the ambiguous coverage; `deliberate()`'s trivial-consensus shortcut sits AFTER the ranking so it never
  fired → crash (`ValueError: prioritizer ranked ['c1','c1','c1'], expected ['c1']`) or hang.
- **Fix (`_resolve_ids`):** a lone cluster is unambiguous (no sibling to have omitted) → take the first item that
  references it (norm-exact OR token-overlap drift), ignore the rest; fail CLOSED (None) if nothing references it.
  Multi-cluster duplicate-coverage guard, collision-safety and drift tolerance are UNTOUCHED.
- **Tests (RED→GREEN):** `test_deliberate_single_cluster_overcoverage_completes`,
  `test_resolve_single_cluster_overcoverage_takes_first`, plus fail-closed locks (drifted id resolves; unreferenced /
  under-coverage / empty → None). **Full suite: 614 passed, 37 deselected.**

## Task 1 — model rework for the 4 GB RTX 3050 — `ea4e4eb` (config-only)
Benchmark (num_ctx 4096, measured tok/s + GPU placement via /api/ps):

| model | tok/s | GPU placement |
|---|---|---|
| qwen2.5:3b (judges) | 54.1 | **100% GPU** (2.31/2.31 GB) |
| qwen2.5-coder:3b (generators) | 54.2 | **100% GPU** (2.31/2.31 GB) |
| llama3.2:3b | 49.5 | 68% GPU — spills at 4k ctx → REJECTED |
| llama3.1:8b (old) | 13.9 | 36% GPU (spilled) |
| qwen2.5-coder:7b (old) | 16.6 | 44% GPU (spilled) |

Split in `models.yaml`: generators (ideator, clusterer, attack driver) → `qwen2.5-coder:3b`; judges (falsifier,
prioritizer, planner, lead, reviewer) → `qwen2.5:3b`. ~18× the ~3 tok/s loaded baseline. Ollama kept at
`OLLAMA_NUM_PARALLEL=2`, `OLLAMA_MAX_LOADED_MODELS=1` (two 3B contexts won't both fit 4 GB).

## Task 3 — validation: the conference COMPLETES now (GATE B; NO attack)
- **Small BAC slice** (`run 20261117T002414Z-a33a1e`) → 1 merged cross-persona cluster → **COMPLETED in ~81s**:
  `ranking_posted`×3 appeared (the thing that failed all night), consensus_reached, verdict **partial** (likelihood
  0.59 × impact 0.27 = 0.157), weak-pile FLAG. Basis cites real observed evidence (`/api/Challenges` password-hash
  challenge reachable without auth). Conservatism intact — no false `yes`.
- **Full roster** (`run 20261117T002817Z-92e99b`) → 4 DISTINCT clusters (broken_access_control, injection,
  auth_session, business_logic) → **COMPLETED via consensus**: BAC partial (0.19); injection `no` (floored 0.15, 0.08);
  auth_session `no` (floored 0.15, 0.03); per-cluster plans generated; weak-pile FLAG. Proves the heavy multi-cluster
  case now finishes too (it hung for 15+ min before).

## Findings for the user (needs your call — NOT applied, out of the config-only / conference scope)
1. **ideator schema adherence on `qwen2.5-coder:3b`:** full-roster recon dropped **11/15 findings** on the recurring
   `confidence>1` schema rejection (vs 1/15 on the 7B). `confidence` is self-reported and NEVER aggregated, so a finding
   dies over an unused field. Candidate fixes: coerce `confidence` into [0,1] on parse (recovers findings, safe — it's
   ignored downstream), or run the ideator on `qwen2.5:3b` (instruct).
2. **high-concurrency VRAM contention:** at pool max-concurrent 6, recon throughput fell to 16 tok/s (multiple 3B
   contexts pressure the 4 GB). Candidate: lower pool concurrency, or accept it (small scopes are fine — 41 tok/s).
3. **clusterer over-merge (Task 2.3):** scope-dependent, NOT universal — convergent findings (all `/ftp`) merge to 1
   cluster; genuinely distinct findings (the full roster) stayed 4 distinct clusters. The single-cluster fix makes a
   merge non-blocking. Candidate if wanted: a vuln_class-distinctness instruction in the clusterer prompt.

## Open for the human at 9 PM
- Review the held branch diff (conference `_resolve_ids` + models.yaml).
- Decide on finding #1 (ideator confidence coercion).
- The live-fire GATE B (`attack`) still awaits an explicit human "go" — NOT run this session.
