# Graph Report - bugginbaby  (2026-12-22)

## Corpus Check
- Corpus is ~33,492 words - fits in a single context window. You may not need a graph.

## Summary
- 597 nodes · 1218 edges · 21 communities (15 shown, 6 thin omitted)
- Extraction: 90% EXTRACTED · 10% INFERRED · 0% AMBIGUOUS · INFERRED: 121 edges (avg confidence: 0.91)
- Token cost: 0 input · 0 output

## Community Hubs (Navigation)
- Conference (panel)
- Review UI
- Attack executor + confirm bar
- Review data
- Store
- LabClient (egress)
- Lab (docker)
- Trainer (calibration)
- Recon
- Adaptive pool 2
- Ideator 2
- LLM seam
- Review views
- Ideator 3
- misc
- Resources
- Adaptive pool
- Ideator

## God Nodes (most connected - your core abstractions)
1. `Store` - 25 edges
2. `ReviewData` - 21 edges
3. `esc()` - 18 edges
4. `run_swarm()` - 17 edges
5. `LabClient` - 16 edges
6. `Refused` - 14 edges
7. `_confer()` - 13 edges
8. `RankedItem` - 12 edges
9. `Plan` - 12 edges
10. `deliberate()` - 12 edges

## Surprising Connections (you probably didn't know these)
- `funnel_from_run()` --uses--> `ReviewData`  [INFERRED]
  trainer/calibrate.py → review/data.py
- `funnel_from_store()` --uses--> `ReviewData`  [INFERRED]
  trainer/calibrate.py → review/data.py
- `examples_from_run()` --uses--> `ReviewData`  [INFERRED]
  trainer/extract.py → review/data.py
- `examples_from_store()` --uses--> `ReviewData`  [INFERRED]
  trainer/extract.py → review/data.py
- `_ideate()` --uses--> `Refused`  [INFERRED]
  __main__.py → labclient.py

## Import Cycles
- None detected.

## Communities (21 total, 6 thin omitted)

### Community 0 - "Conference (panel)"
Cohesion: 0.06
Nodes (46): _ask(), assemble(), _best(), _build_item(), cites_real_evidence(), clamp_likelihood(), Cluster, _cluster_brief() (+38 more)

### Community 1 - "Review UI"
Cohesion: 0.08
Nodes (70): agentInfo(), atkRow(), bar(), block(), boot(), cancelLoop(), clamp(), CONTROL_NAMES (+62 more)

### Community 2 - "Attack executor + confirm bar"
Cohesion: 0.06
Nodes (24): Plan, RankedItem, ExecutionResult, Executor, FieldExecutor, select_executor(), _DriverAction, _evidence_for_cluster() (+16 more)

### Community 3 - "Review data"
Cohesion: 0.05
Nodes (16): api_run(), api_runs(), api_targets(), _bundle(), main(), ReviewData, _c(), main() (+8 more)

### Community 4 - "Store"
Cohesion: 0.07
Nodes (18): attack_ranked_plans(), _is_attack_worthy(), _attack(), run(), _budget(), _confer(), run(), _ideate() (+10 more)

### Community 5 - "LabClient (egress)"
Cohesion: 0.06
Nodes (11): _corroborate(), _check_loopback(), _Guard, LabClient, LabResponse, _Permit, Refused, adjudicate() (+3 more)

### Community 6 - "Lab (docker)"
Cohesion: 0.08
Nodes (20): load_settings(), Settings, decide(), refuse(), Decision, govern(), Mode, _parse() (+12 more)

### Community 7 - "Trainer (calibration)"
Cohesion: 0.09
Nodes (20): _band_stats(), brier(), conclusive(), confirmed_recall(), ece(), ece_bins(), false_confirmed_rate(), _fmt() (+12 more)

### Community 8 - "Recon"
Cohesion: 0.07
Nodes (18): _bound_claim(), observe_node(), record_node(), claims_unauth_access(), honest_evidence(), _norm(), State, evidence_line() (+10 more)

### Community 9 - "Adaptive pool 2"
Cohesion: 0.14
Nodes (10): decide(), tick(), Extreme, Limits, load_pool_config(), _pct(), PoolConfig, Queue (+2 more)

### Community 10 - "Ideator 2"
Cohesion: 0.15
Nodes (9): build_ideator(), make_hypothesize(), hypothesize(), check_ids(), ideate(), load_matrix(), load_roster(), run_ideator() (+1 more)

### Community 11 - "LLM seam"
Cohesion: 0.17
Nodes (6): _call_timeout(), complete(), LLMError, _num_predict(), ollama_adapter(), _run_bounded()

### Community 12 - "Review views"
Cohesion: 0.18
Nodes (10): analysis(), attacks_log(), findings_board(), _frame(), _path(), replay(), run_overview(), _span_ms() (+2 more)

### Community 13 - "Ideator 3"
Cohesion: 0.25
Nodes (8): run_swarm(), on_event(), record(), worker(), _summary(), run_pool(), finish(), tick()

### Community 15 - "Resources"
Cohesion: 0.36
Nodes (6): make_sampler(), sample(), _nvml_reader(), read(), ResourceSample, _safe()

## Knowledge Gaps
- **4 isolated node(s):** `STEPS`, `rHist`, `REDUCE_MOTION`, `CONTROL_NAMES`
  These have ≤1 connection - possible missing edges. (Counts symbols only; 193 node(s) total have ≤1 connection when file, concept and rationale nodes are included.)
- **6 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **Why does `LabExecutor` connect `Attack executor + confirm bar` to `LLM seam`, `LabClient (egress)`?**
  _High betweenness centrality (0.002) - this node is a cross-community bridge._
- **Are the 12 inferred relationships involving `run_swarm()` (e.g. with `Mode` and `on_event()`) actually correct?**
  _`run_swarm()` has 12 INFERRED edges - model-reasoned connections that need verification._
- **What connects `STEPS`, `rHist`, `REDUCE_MOTION` to the rest of the system?**
  _4 weakly-connected nodes found - possible missing edges._
- **Should `Conference (panel)` be split into smaller, more focused modules?**
  _Cohesion score 0.05985915492957746 - nodes in this community are weakly interconnected._
- **Why does `select_executor()` connect `Attack executor + confirm bar` to `Lab (docker)`?**
  _High betweenness centrality (0.002) - this node is a cross-community bridge._
- **Should `Review UI` be split into smaller, more focused modules?**
  _Cohesion score 0.0770735524256651 - nodes in this community are weakly interconnected._
- **Should `Attack executor + confirm bar` be split into smaller, more focused modules?**
  _Cohesion score 0.06140350877192982 - nodes in this community are weakly interconnected._