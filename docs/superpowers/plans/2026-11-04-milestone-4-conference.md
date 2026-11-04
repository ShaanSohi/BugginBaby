# Milestone 4 — The Conference Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.
>
> **STATUS: awaiting Gurshaan's approval. Do NOT build until approved.**

## Revision note (2026-11-04) — the overconfidence hard requirement

The M3 swarm confirmed the 7B models are **systematically overconfident**: one ideator asserted a false IDOR at **0.85 confidence on evidence that contradicted its own claim** (public list endpoints ≠ other users' private objects). The Conference exists to catch exactly that, but the panel is made of the *same* 7B-class models — so it only catches it if it **scrutinizes evidence rather than re-aggregating confidence.** This revision makes that structural, not aspirational. What changed vs. the first draft:

1. **Added a dedicated falsification step (`falsifier` role) before ranking** — "argue why this is NOT a real vuln." It runs once per cluster and seeds the deliberation transcript as round 0, so every prioritizer must answer the rebuttal before scoring. *(New — the first draft had no devil's-advocate step.)*
2. **The prioritizer's output is now an evidence-support judgment** (`support: yes|no|partial` + why + what-would-make-it-real + rebuttal answer), from which likelihood is **derived**. Likelihood is no longer a free-floating re-scored confidence. *(Restructured.)*
3. **Self-reported confidence is demoted to noise.** The ideator's `confidence` is carried for display only; it is never an input to clustering or ranking. Enforced by a tested **invariance property**: perturbing a finding's self-reported confidence must not change the ranking. The old cross-persona *confidence boost* is removed. *(Changed — the first draft propagated and boosted it.)*
4. **Cross-persona convergence is now a primary likelihood input, framed as evidence** (independent discovery by ≥2 distinct personas, each reasoning from the evidence, raises likelihood) — but only when the evidence survives the rebuttal, so convergence can't manufacture a bad consensus. *(Promoted from tie-breaker to ranking input.)*
5. **Noted (not implemented):** the option to run a heavier *local* model on just the `prioritizer`/`lead`/`planner`/`falsifier` roles via the per-role seam, as a calibration complement. A frontier API as the automated judge is explicitly out (see Notes).

Ranking stays **likelihood × impact only**; `learning_value` stays a separate UI tag (unchanged — that part was already right).

## Hardening note (2026-11-04, second pass) — four edge cases the first revision opened

Promoting falsification + convergence fixes the over-promotion of bad hypotheses, but opens four new failure modes. Each is resolved **structurally — a tested code rule, not prompt wording** — because the panel is 7B and prompt wording is exactly what we cannot trust (the same reason `LabClient` enforces the network chokepoint in code, not in a prompt).

**The keystone: a deterministic `clamp_likelihood(support, proposed, cross_persona) -> float`.** The model proposes a likelihood, but *code* maps `support` to a fixed band and clamps the proposal into it: `support="no"` → `[0.00, 0.15]`; `"partial"` → `[0.30, 0.60)`; `"yes"` → `[0.60, 0.90]`. Cross-persona convergence adds a bounded bonus (`+0.10`) **only within the band set by support** — it can lift a `yes` from 0.70 to 0.80, but can never move a `no` out of `[0, 0.15]`. One pure function makes the four fixes airtight:

- **(a) False convergence.** Convergence is strictly subordinate to support: support is the outer gate, convergence an inner adjust. N overconfident personas converging on a claim the evidence doesn't support still yields `support="no"` → likelihood clamped ≤ 0.15 → weak pile, regardless of N. **Falsification floors; convergence cannot resurrect.** Enforced order in `deliberate`: falsify (round 0) → support judgment → `clamp_likelihood` → score. *(Dry-run false-convergence case added.)*
- **(b) Over-killing falsifier (the mirror risk — false negative).** The falsifier is also 7B and can over-kill a real vuln. Three structural defenses: **(1) burden of specificity on the kill** — `support="no"` is valid only when the rebuttal names a *specific evidential gap or contradiction the observed evidence does not close*; a speculative "might be intended" with no evidential basis does not justify `no`. **(2) The falsifier must show why, not assert** — the `Rebuttal` schema requires `strongest_counter` + `benign_explanations` + `assumptions_required` grounded in the evidence; a rebuttal that invents facts not in evidence is itself weak and the prioritizer may overrule it (its `rebuttal_answer` must cite the evidence that answers it). **(3) The weak pile is the human-review queue, not a trash can** — a wrongly-killed real finding still surfaces to the human with its rebuttal + evidence, and DEEPEN can rescue it. A false negative is caught, not lost. *(Dry-run over-kill case added; `/ftp` confirmed engaged by the falsifier, not passed through.)*
- **(c) The "partial" branch — concretely banded, not a free float.** `clamp_likelihood` bands `partial` to `[0.30, 0.60)`. Within the band, position is pinned by evidence vs. assumption: few/cheap items in `what_would_make_it_real` → top of band; many load-bearing unknowns → bottom. To stop `partial` being a dumping ground, a `partial` judgment MUST name ≥1 concrete thing the evidence **does** support (`basis`) AND ≥1 concrete thing still missing (`what_would_make_it_real`); if it can't name both, it's `yes` or `no`, not `partial`. A partial *real* finding with real impact clears the weak threshold (score = likelihood×impact); a partial *thin* finding does not survive on the word alone, because low impact still floors the score.
- **(d) Weak-pile flooding.** The anti-flood rule: **uncertainty is `partial`, not `no`.** `support="no"` is reserved for claims the evidence *contradicts or fails to support at all*; evidence that is consistent but incomplete is `partial` (mid band, survives into the pile). So real-but-uncertain findings still rank; only genuinely unsupported claims are floored. A run is flagged weak (→ FLAG → optional DEEPEN) only when its best score is below `weak_pile_min_score` — i.e. genuinely thin — not every run. `weak_pile_min_score` (start 0.25) is a calibration knob to tune against real runs if flooding or starving shows up.

**Step-1 resolution (symmetric `yes`-burden).** The second-pass hardening put the burden of specificity on the *kill* only — which left the mirror hole open: a lazy `support="yes"` with no cited evidence would clamp straight into `[.60,.90]` and rank high (over-promotion through the back door). Resolved by making the burden **symmetric**: `support="yes"` now requires `basis` to cite specific observed evidence (code-checked by `cites_real_evidence`), and **convergence never counts as that evidence** — it tunes a verdict within a band, it cannot justify the band. A `yes` that cites nothing is downgraded to `partial`. Honest residual: code enforces that a `yes` *cites* evidence, not that the evidence *entails* the claim — that last step is the 7B's judgment, caught downstream by the falsifier's attack + the weak-pile human review, consistent with the rest of the design. (See the symmetric-burden constraint in Global Constraints and `cites_real_evidence` in Task 2.)

**Goal:** A fresh deliberative panel reads one swarm run's ideator reports and produces a ranked, planned shortlist — clustering cross-persona duplicates, **running a falsification pass that argues each cluster down**, debating round-by-round to consensus (or a Lead decision at the cap), **re-deriving likelihood from the evidence (not the ideators' self-reported confidence)**, ranking strictly on likelihood × impact, attaching an attack-pair execution structure to each chosen plan, and flagging a weak pile to the human before any pivot. The whole deliberation is a replayable transcript.

**Architecture:** A LangGraph graph over the store, with **no network access of any kind** — the Conference reasons over already-stored reports and calls only the local model. Shape: `cluster → falsify → (deliberate loop) → plan → weak-pile gate → record`. The falsify step produces one `Rebuttal` per cluster (the strongest case that it is NOT real) and seeds the transcript as round 0. The deliberate loop is the cyclic subgraph (DESIGN §7): each prioritizer, having read the rebuttals, posts an **evidence-support judgment + ranked list** to an append-only transcript, then reads the previous round and revises; consensus is the ranked top-3 identical two rounds running, capped at 10 rounds, after which the Lead decides. Likelihood is re-derived from the evidence and the rebuttal, never from the ideator's self-reported confidence. Ranking is likelihood × impact only; "learning value" is a separate tag the UI can sort on, never a term in the score. Reuses M1–M3 wholesale: `model_for`/`complete` (the swap seam), the async `Store` (event stream + notebook), and — only if the human approves a DEEPEN pivot — `run_swarm` with a focused roster.

**Tech Stack:** Python 3.14, asyncio, langgraph (cyclic graph), pydantic (structured-output contracts), the existing `bugginbaby.llm`/`store`, PyYAML; pytest + anyio.

**Spec:** `DESIGN.md` §7, §8 (the Planner's attack-pair structure), §12, §13 (M4), §14; `CHAT_REFERENCE.md` §7, §14, §18, **§25 (the overconfidence finding → this hard requirement)**.

## Global Constraints

- **The Conference never touches the network.** `conference.py` imports no networking module and no `LabClient`; it reads the store and calls `complete()` only. The structural allowlist test (from M2/M3) must still pass, extended to cover the new file. This keeps the single-chokepoint invariant: the deliberative panel cannot send traffic.
- **Self-reported confidence is noise, not an input.** The ideator's `confidence` is carried for display/context only. It is never an input to clustering, to the evidence judgment, or to the rank. Tested invariant: perturbing any finding's `confidence` leaves the final ranking unchanged. (DESIGN §7; `CHAT_REFERENCE.md` §25.)
- **Likelihood is re-derived from the evidence, not re-aggregated from confidence.** Each prioritizer first judges whether the observed evidence supports the claim (`yes|no|partial` + what would have to be true), then derives `likelihood` from that judgment and the falsifier's rebuttal. The prompt frames the panel's job as evidence-checking ("does X follow from Y?"), not self-rating ("how confident are you?") — the former is a question a 7B model answers better.
- **Falsification before ranking.** A dedicated devil's-advocate pass (`falsifier` role) argues why each cluster is NOT a real vuln before any score is assigned; every prioritizer must address the rebuttal in its judgment. This is the step that catches "public list endpoints ≠ other users' objects."
- **Cross-persona convergence is a primary likelihood input, as evidence — but strictly subordinate to support.** Independent discovery of the same hypothesis by ≥2 distinct personas raises likelihood, but **only within the band set by `support`** (via `clamp_likelihood`). It can never lift a `support="no"` claim out of the floor. A lone persona's conviction does not raise likelihood; N converging personas on an unsupported claim do not either. Convergence is evidence, not a confidence boost, and never a veto-override.
- **`clamp_likelihood` enforces the support→likelihood bands in code** (not the prompt): `no` → `[0.00,0.15]`, `partial` → `[0.30,0.60)`, `yes` → `[0.60,0.90]`; convergence bonus (`+0.10`) applies only inside the band. This is the load-bearing invariant and is mutation-tested. Impact is judged separately; `score = likelihood × impact`.
- **Uncertainty is `partial`, not `no`.** `support="no"` means the evidence contradicts or fails to support the claim at all; evidence consistent-but-incomplete is `partial`. This keeps real-but-uncertain findings in the pile and reserves the floor for genuinely unsupported claims (anti-flooding).
- **Burden of specificity on BOTH verdicts (symmetric — Step-1 resolution).** `support="no"` is valid only when the rebuttal names a specific evidential gap or contradiction the observed evidence does not close (protects a genuine finding from an over-zealous falsifier). **`support="yes"` is valid only when `basis` cites specific observed evidence that supports the claim** — a verdict that cites nothing concrete cannot be `yes` (protects against a lazy rubber-stamp clamping a weak claim into the high `[.60,.90]` band — over-promotion through the back door). A speculative verdict in either direction is rejected and retried once; a `yes` that cannot cite support is `partial` at best, a `no` that cannot cite failure is `partial` at worst. Both are enforced in code by `cites_real_evidence` (Task 2), mirroring the hallucinated-member-id check. *(Code can require a `yes` to cite real evidence; it cannot fully verify the evidence entails the claim — that residual is the 7B's judgment, backstopped by the falsifier's attack + the weak-pile human review.)*
- **Convergence is never evidence for a verdict.** Cross-persona agreement adjusts likelihood *within* a band (via `clamp_likelihood`) but can never *justify* the band: a `support="yes"` must rest on cited observed evidence, not on "other personas agreed." Convergence tunes an earned verdict; it cannot earn one.
- **A `partial` must name both sides.** ≥1 concrete thing the evidence supports (`basis`, citing real evidence) AND ≥1 concrete thing still missing (`what_would_make_it_real`); otherwise it is `yes` or `no`. `partial` is not a dumping ground.
- **The weak pile is the human-review queue, not a trash can.** It carries each item's rebuttal + evidence so a wrongly-floored real finding is visible to the human and rescuable via DEEPEN; a false negative is surfaced, never silently discarded.
- **Ranking = likelihood × impact ONLY** (DESIGN §7). `learning_value` is a separate tag carried for the UI; it is never an input to the priority score. This is a tested property.
- **Consensus = ranked top-3 identical two consecutive rounds → stop. Cap = 10 rounds; on cap, the Lead decides.** Oscillation is allowed to burn rounds until the cap — no extra stall-detection. All three (consensus rule, cap, Lead fallback) are config values, not literals, in `config/conference.yaml`.
- **The human is the hinge on every pivot (DESIGN §7, §14).** A weak pile is FLAGGED to the human and the run stops there by default; it never silently spins and never auto-pivots. DEEPEN happens only on explicit human approval, and is a bounded, single re-tasking of ideators on named areas — **never an autonomous compounding loop** (boundary §5).
- **Fresh panel, not the ideators reconvening** (DESIGN §7): the Conference roles are `clusterer`, `falsifier`, `prioritizer`, `planner`, `lead` from `config/models.yaml` (add the `falsifier` key). No role names a model directly.
- **Every role emits its reasoning as a first-class field** (DESIGN §10) — the transcript is the learning artifact.
- **Fully technical register, schema-consistent** (DESIGN §12). Unchanged event/replay contract: new event kinds are appended to the same stream `Store` already owns.
- No field tier; no remote; ask before merging.

## Review Focus

1. **A run with one report, or zero reports** (every agent failed, or a single-ideator run) → the Conference produces a valid (possibly single-item or empty) ranking and a weak-pile flag, never divides by zero or crashes. → T3 `test_deliberate_trivial_and_empty`, T5 `test_confer_empty_run_flags_weak`.
2. **The model returns a ranking citing a cluster id that doesn't exist, or omits/duplicates ids** → the round is validated and the offending list is rejected/retried, never silently corrupting the tally. → T2 `test_ranking_ids_validated`, T3 `test_round_rejects_bogus_ids`.
3. **Oscillation that never converges** → burns exactly to the 10-round cap, then the Lead decides; it terminates. → T3 `test_oscillation_hits_cap_then_lead`.
4. **Cross-persona convergence vs. a lone loud agent** → a hypothesis found by two personas, whose evidence survives the rebuttal, outranks an equally-scored one found by a single persona; a single agent cannot manufacture consensus. → T2 `test_cross_persona_raises_likelihood`.
5. **`learning_value` leakage into the score** → a cluster with high learning value but low likelihood × impact ranks below one with higher likelihood × impact. → T4 `test_learning_value_never_scores`.
6. **The overconfident-wrong hypothesis (the exact M2/M3 failure).** A cluster whose evidence contradicts its own claim — carried in at high self-reported confidence — must be driven DOWN by the falsification + evidence judgment and land in the weak pile, NOT ranked up by its confidence. → T3 `test_falsified_claim_ranks_below_supported`, T2 `test_support_no_drives_likelihood_down`.
7. **Self-reported confidence is inert.** Re-running the same clusters with every finding's `confidence` perturbed (e.g. 0.85→0.15 and vice-versa) yields an identical ranking. → T2 `test_ranking_invariant_to_self_reported_confidence`.

---

## File Structure

```
config/conference.yaml      (new) panel size, consensus rule, round cap, weak-pile threshold — all config
config/models.yaml           (mod) add the `falsifier` role (local model; per-role seam)
bugginbaby/conference.py    (new) schemas, roles (incl. falsifier), the deliberate loop, run_conference
bugginbaby/__main__.py       (mod) `confer <run_id>` command
tests/test_conference.py    (new) roles + falsification + evidence judgment + loop + ranking, fake-llm unit tests
tests/test_conference_live.py (new, marker llm) one real-model Conference over a stored swarm run
tests/test_labclient.py      (mod) structural allowlist: add conference.py (no network; asyncio ok)
```

The Conference reads reports via the existing `Store.reports(run_id)` and writes via `Store.event`/`save_report`; no store schema change.

---

### Task 1: Conference data model + config + store inputs

**Files:** Create `config/conference.yaml`, start `bugginbaby/conference.py` (schemas + loaders), `tests/test_conference.py`.

**Interfaces — Produces:**
- `ConferenceConfig` (pydantic, `extra="forbid"`): `prioritizers: int` (2–3), `consensus_top_n: int` (=3), `consensus_repeat: int` (=2), `round_cap: int` (=10), `weak_pile_keep: int` (=3), `weak_pile_min_score: float` (likelihood×impact below which the pile is "weak"). `load_conference_config(path=config/conference.yaml)`.
- `Finding` (frozen): the normalized input to clustering — `report_id, agent, vuln_class, persona, hypothesis, reasoning, confidence, observed_evidence, affected_endpoints`. Built from `Store.reports(run_id)`. `observed_evidence: list[str]` is the evidence the `yes`/`partial` `basis` must cite (via `cites_real_evidence`). **`confidence` is carried for display/context only and is documented as never an input to clustering or ranking.**
- `load_findings(store, run_id) -> list[Finding]` (async): reads the run's reports into `Finding`s; a run with no reports yields `[]`.

- [ ] Failing tests: `test_conference_config_rejects_bad_values` (prioritizers 0 or 5, round_cap 0, consensus_repeat 1, unknown key); `test_load_findings_from_store` (async: seed a store with 3 reports, get 3 Findings with the right fields); `test_load_findings_empty_run`.
- [ ] `conference.yaml`: prioritizers 3, consensus_top_n 3, consensus_repeat 2, round_cap 10, weak_pile_keep 3, weak_pile_min_score 0.25.
- [ ] Implement; `pytest -q tests/test_conference.py` → pass. Commit `feat(conference): add data model, config, and store inputs`.

### Task 2: The panel roles (clusterer, falsifier, prioritizers, planner, lead)

**Files:** Modify `bugginbaby/conference.py`, `config/models.yaml`, `tests/test_conference.py`.

**Interfaces — Produces (each role is an async function taking its inputs + an injected `llm=complete`, returning a validated pydantic model and recording its reasoning):**
- `Cluster` (pydantic): `cluster_id: str`, `hypothesis: str` (the merged statement), `member_report_ids: list[str] (min 1)`, `vuln_class: str`, `personas: list[str]`, `rationale: str`, `cross_persona: bool` (derived: `len(set(personas)) >= 2`). **No `confidence` field — the cluster carries no aggregated self-reported confidence.**
- `cluster_findings(findings, *, llm) -> list[Cluster]`: the Clusterer merges duplicate/overlapping hypotheses across personas into single clusters and marks `cross_persona` where ≥2 distinct personas discovered the same hypothesis independently (agreement = evidence, used downstream for likelihood — DESIGN §7). It does **not** boost or aggregate self-reported confidence. Every `member_report_id` must be a real finding id (validated; a hallucinated id is dropped and re-requested once).
- `Rebuttal` (pydantic): `cluster_id`, `strongest_counter: str` (the strongest case that this is NOT a real vuln), `benign_explanations: list[str]` (innocent readings of the same evidence), `assumptions_required: list[str]` (what must be true that the evidence does NOT show), `reasoning: str`.
- `falsify(clusters, findings, *, llm) -> list[Rebuttal]`: the **Falsifier (devil's advocate)** — for each cluster, argues it down against its own evidence. System prompt: *"You are a skeptical reviewer. Argue why this hypothesis is NOT a real vulnerability. Name the strongest counter-argument, the benign explanations for the observed evidence, and the assumptions the claim needs that the evidence does not establish. Do not be persuaded by how confident the finder was. Ground every counter in what the evidence actually shows; mark any point that is speculation rather than an evidential gap."* This is the step that surfaces "public list endpoints ≠ other users' objects." Its rebuttal must *show why* the evidence fails, not merely assert "not a vuln" — a speculative rebuttal does not justify a `support="no"` downstream (burden of specificity is on the kill; see Global Constraints).
- `EvidenceJudgment` (pydantic, embedded in `RankedItem`): `support: Literal["yes","no","partial"]` (does the observed evidence support the claim?), `rebuttal_answer: str` (how the evidence answers — or fails to answer — the falsifier's counter), `what_would_make_it_real: str` (the missing evidence/test), `basis: list[str]` (the specific observed-evidence items the judgment rests on — each must be a real evidence string drawn from the cluster's findings). Validation: a `yes` or `partial` with an empty/uncited `basis` is rejected (symmetric burden); `cites_real_evidence` checks it.
- `cites_real_evidence(basis: list[str], findings: list[Finding]) -> bool`: True iff ≥1 `basis` item quotes/matches an actual `observed_evidence` entry from the cluster's `findings`. The prioritizer's `support="yes"` (and the supporting side of a `partial`) is only accepted when this returns True; otherwise the verdict is rejected and re-requested once, then downgraded (`yes`→`partial`, `partial`→`no`). Mirrors the clusterer's hallucinated-member-id validation. Convergence (`cross_persona`) is **not** a `Finding` and can never satisfy this check — convergence cannot earn a verdict, only tune one.
- `RankedItem` (pydantic): `cluster_id`, `judgment: EvidenceJudgment`, `likelihood: float [0,1]` (the **clamped** value), `proposed_likelihood: float [0,1]` (what the model asked for, kept for the transcript/audit), `impact: float [0,1]`, `learning_value: float [0,1]`, `reasoning: str`; property `score = likelihood * impact` (learning_value is **not** in `score`). `likelihood` is **never** a function of the ideator's self-reported confidence — that value is not passed to the role.
- `clamp_likelihood(support: Literal["yes","no","partial"], proposed: float, cross_persona: bool) -> float`: the **keystone invariant, in code not prompt.** Maps support to a fixed band (`no`→`[0.00,0.15]`, `partial`→`[0.30,0.60)`, `yes`→`[0.60,0.90]`), clamps `proposed` into it, then adds a `+0.10` convergence bonus **bounded to stay inside the band**. `support="no"` therefore cannot exceed 0.15 no matter what the model proposed or how many personas converged. Pure, deterministic, mutation-tested. Every `RankedItem.likelihood` is produced by this function; the prioritizer never writes `likelihood` directly.
- `Ranking` (pydantic): `items: list[RankedItem]`, `leaning: str`, `reasoning: str`; `.top(n)` returns the `cluster_id`s ordered by `score` desc (ties broken by `cross_persona` then id, deterministically).
- `prioritize(clusters, rebuttals, transcript, leaning, *, llm) -> Ranking`: one prioritizer's evidence-support judgment + ranked view, given the rebuttals, the shared transcript so far, and its leaning (e.g. `conservative`, `impact-first`, `breadth-first`). Validates that items cover exactly the cluster ids (no missing, no extra, no dup). The ideator's self-reported confidence is **not** provided to this role.
- `Plan` (pydantic): `cluster_id`, `title`, `steps: list[str]`, `attack_pair_structure: str` (how the pair divides labor for THIS plan — DESIGN §8: e.g. driver+reviewer vs two specialists), `preconditions: list[str]`, `success_signal: str`.
- `plan_clusters(top_clusters, *, llm) -> list[Plan]`: the Planner develops each top cluster into a concrete plan including the attack-pair execution structure.
- `lead_decide(clusters, rebuttals, transcript, *, llm) -> Ranking`: the Lead's final ranking (same evidence-support contract), used when the cap is hit without consensus.
- Portable prompts: each role's system prompt states its job, the evidence-support-over-confidence rule, the likelihood×impact-only rule, and that learning_value is a separate tag; structured output is enforced by the schema (no model-specific hacks).

- [ ] Failing tests (fake llm returning scripted structured objects): `test_clusterer_marks_cross_persona` (≥2 personas → `cross_persona=True`; no confidence field exists); `test_clusterer_drops_hallucinated_member_id`; `test_falsifier_produces_rebuttal_per_cluster`; `test_support_no_drives_likelihood_down` (a scripted `support="no"` item is ranked below a `support="yes"` item at equal impact); `test_cross_persona_raises_likelihood` (equal support + impact → the 2-persona cluster outranks the 1-persona one); `test_ranking_invariant_to_self_reported_confidence` (perturb every finding's `confidence`; clustering + ranking identical); `test_ranking_ids_validated` (missing/extra/dup cluster id → ValueError → one retry); `test_score_is_likelihood_times_impact` (and independent of learning_value); `test_planner_includes_attack_pair_structure`.
- [ ] **Keystone + edge-case tests:** `test_clamp_likelihood_bands` (no→≤0.15, partial→[0.30,0.60), yes→[0.60,0.90]); `test_convergence_cannot_lift_support_no` (edge (a): `support="no"` + `cross_persona=True` + proposed 0.9 → still ≤0.15); `test_convergence_bonus_stays_in_band` (yes + convergence never exceeds 0.90); `test_speculative_rebuttal_does_not_kill_supported` (edge (b): a solid `basis` with a speculative rebuttal → `support` stays yes/partial, item ranks); `test_uncertainty_is_partial_not_no` (edge (d): evidence consistent-but-incomplete → `partial`, survives into the pile); `test_partial_requires_both_sides` (edge (c): a `partial` missing `basis` or `what_would_make_it_real` is rejected/retried); `test_partial_real_ranks_partial_thin_does_not` (edge (c): partial+high impact clears the weak threshold, partial+low impact does not); `test_yes_requires_cited_evidence` (Step-1 symmetric burden: a `support="yes"` with empty/uncited `basis` is rejected and downgraded — it cannot clamp into the high band); `test_convergence_is_not_evidence_for_yes` (`cross_persona=True` with an uncited basis is still not accepted as `yes` — agreement can't earn the verdict).
- [ ] Implement; add `falsifier` to `config/models.yaml`; pass. Mutation check: break `clamp_likelihood`'s `no`-band ceiling → `test_convergence_cannot_lift_support_no` goes red. Commit `feat(conference): add clusterer, falsifier, prioritizers, planner, lead, and clamp_likelihood`.

### Task 3: The deliberation loop (falsify → consensus / cap / Lead)

**Files:** Modify `bugginbaby/conference.py`, `tests/test_conference.py`.

**Interfaces — Produces:**
- `Transcript`: append-only list of `{round, role, rebuttal|ranking|plan, reasoning}` entries; `.rounds()` view. The replayable artifact. **Round 0 is the falsifier's rebuttals**, so the scrutiny is visible before any score.
- `deliberate(clusters, rebuttals, cfg, *, llm, record) -> tuple[list[str], str, Transcript]`: runs the round-by-round loop and returns `(consensus_top_ids, how, transcript)` where `how ∈ {"consensus", "lead"}`.
  - Round 0: the `rebuttals` are appended to the transcript (recorded) before any ranking.
  - Each round ≥1: every prioritizer posts a `Ranking` (an evidence judgment per cluster + scores), having read the rebuttals and the transcript so far, appended to the transcript; `record` is awaited per post (event stream).
  - **Order of operations (enforced, not prompted):** for each item, `likelihood = clamp_likelihood(judgment.support, proposed_likelihood, cluster.cross_persona)` is applied *after* the support judgment and *after* round 0's rebuttals; the prioritizer never writes the final `likelihood`. This is what makes falsification floor-dominate convergence (edge (a)).
  - **Consensus:** the combined ranked top-`consensus_top_n` (aggregated across prioritizers by summed score) is identical for `consensus_repeat` consecutive rounds → stop, `how="consensus"`.
  - **Cap:** at `round_cap` rounds without consensus → `lead_decide(...)`, `how="lead"`.
  - Oscillation burns rounds until the cap; no extra stall detection.
  - 0 clusters → empty result, no rounds. 1 cluster → falsify it, one prioritizer round, immediate trivial consensus.

- [ ] Failing tests (fake llm scripted per round): `test_deliberate_reaches_consensus_two_rounds`; `test_falsified_claim_ranks_below_supported` (the overconfident-wrong cluster: high self-reported confidence in, `support="no"` out of the judgment → lands below a genuinely-supported cluster and under the weak threshold); `test_oscillation_hits_cap_then_lead` (rankings flip every round → exactly `round_cap` rounds, then Lead); `test_round_rejects_bogus_ids`; `test_deliberate_trivial_and_empty` (1 and 0 clusters); `test_transcript_round0_is_rebuttals`; `test_transcript_is_append_only_and_ordered` (every post recorded, round numbers monotonic).
- [ ] Implement; pass. Mutation check: break the consensus equality test, the cap, the Lead fallback, and the likelihood←support coupling in turn → each turns a test red. Commit `feat(conference): add falsification round + round-by-round deliberation with consensus, cap, lead`.

### Task 4: Ranking assembly + weak-pile human gate

**Files:** Modify `bugginbaby/conference.py`, `tests/test_conference.py`.

**Interfaces — Produces:**
- `ConferenceResult` (pydantic): `run_id`, `ranked: list[RankedItem]` (final, ordered), `plans: list[Plan]` (for the kept top), `how: str`, `weak: bool`, `transcript_len: int`.
- Weak-pile rule: keep the top `weak_pile_keep`; if the best `score` is below `weak_pile_min_score`, set `weak=True`. (A run of only falsified, unsupported claims is therefore correctly flagged weak.) **Anti-flooding (edge (d)):** a run with ≥1 genuinely-supported finding (score ≥ threshold) is NOT flagged weak — the FLAG fires only on genuinely thin runs, not every run, because uncertainty maps to `partial` (which can clear the threshold) rather than `no`.
- **Weak pile = human-review queue (edge (b) safety net):** each weak item is carried with its `judgment` + the cluster's `Rebuttal` so a wrongly-floored real finding is legible to the human and rescuable via DEEPEN; nothing is silently dropped.
- `on_weak_pile: Callable[[ConferenceResult], Awaitable[bool]]` gate, injected; **default returns False** (do not deepen — surface and stop). It is called only when `weak`; a True return triggers exactly one DEEPEN (Task 5). The human is the hinge; nothing auto-pivots.
- Property tested: `learning_value` never affects `ranked` order.

- [ ] Failing tests: `test_learning_value_never_scores` (high learning_value + low likelihood×impact ranks below the reverse); `test_weak_pile_flagged_below_threshold`; `test_run_with_one_supported_finding_not_weak` (edge (d): one `support="yes"` finding with real impact → `weak=False`, no FLAG); `test_weak_pile_carries_rebuttal_for_human` (edge (b): a weak item exposes its rebuttal + judgment); `test_weak_pile_gate_default_does_not_deepen` (default gate → no pivot, result returned); `test_top_kept_is_weak_pile_keep`.
- [ ] Implement; pass. Commit `feat(conference): assemble ranking and flag the weak pile to a human gate`.

### Task 5: run_conference orchestration + DEEPEN + CLI + events

**Files:** Modify `bugginbaby/conference.py`, `bugginbaby/__main__.py`, `tests/test_conference.py`, `tests/test_labclient.py` (structural allowlist).

**Interfaces — Produces:**
- `run_conference(run_id, *, store, cfg=None, llm=complete, on_weak_pile=<default no-deepen>, deepen=None) -> ConferenceResult`:
  - Loads findings; emits `conference_started`, `cluster_formed` (per cluster), `rebuttal_posted` (per cluster, round 0), `conference_round` / `ranking_posted` (per prioritizer per round), `consensus_reached` or `lead_decided`, `plan_developed` (per plan), `weak_pile_flagged` (if weak), `conference_finished(how, weak, n_plans)`.
  - Saves a Conference report (schema-consistent Markdown + the transcript, including the rebuttals and each item's evidence judgment) via the store, under the same run_id (a `conference.<id>` agent name).
  - If `weak` and `on_weak_pile` returns True: call `deepen` once (default wires to `run_swarm` with a focused roster built from the weak clusters' vuln classes/endpoints), record `deepen_started`/`deepen_finished`, then re-confer **once** on the enlarged report set. Bounded to a single deepen — no loop (boundary §5).
- CLI `confer <run_id> [--conference-config PATH]`: prints the ranked shortlist with each item's `support` judgment, each plan's attack-pair structure, and whether it was consensus or a Lead decision; a weak pile prints the FLAG and the suggested deepen areas and **stops** (no pivot without a human). Exit 0 = ranked, 1 = nothing to rank / weak-and-stopped, 2 = unknown run_id.
- Structural allowlist: add `conference.py` with `asyncio` allowed, **no httpx/ollama/subprocess** — assert the Conference cannot reach the network.

- [ ] Failing tests (fake llm + seeded store): `test_confer_end_to_end_fake` (events in order incl. `rebuttal_posted` before any `ranking_posted`, a report saved, ranked non-empty); `test_confer_empty_run_flags_weak`; `test_confer_records_consensus_vs_lead`; `test_deepen_runs_once_only_on_human_yes` (a gate returning True triggers exactly one deepen, never a loop); `test_cli_confer_exit_codes`; `test_conference_has_no_network_imports` (extends the structural test).
- [ ] Implement; pass; full `pytest -q` green. Commit `feat(conference): orchestrate run_conference, DEEPEN gate, and confer CLI`.

### Task 6: Real-model Conference over a stored swarm run (gate)

**Files:** Create `tests/test_conference_live.py` (markers `llm`; no lab needed — the Conference is offline).

**Interfaces:** Consumes a store seeded from a real swarm run (or a fixture of M3 reports).

- [ ] `test_conference_real_model_ranks_a_stored_run`: seed a store with a saved set of ideator reports (copy a real M3 run's reports, or run a tiny swarm), run `run_conference` with the real model, and assert: a non-empty ranked list; every ranked `cluster_id` traces back to real member report ids; round 0 of the transcript is the rebuttals; every ranked item carries an evidence judgment (`support` + basis); the transcript has ≥1 ranking round and records each role's reasoning; `how` is `consensus` or `lead`; ranking order equals `likelihood*impact` desc (learning_value not involved); no network was touched (a structural assertion + no LabClient constructed).
- [ ] **Overconfidence gate (the point of M4):** seed the store with the M3 run's two hypotheses — the real `/ftp` misconfig and the insider's false IDOR (self-reported 0.85) — run the real-model Conference, and assert the `/ftp` cluster ranks above the IDOR cluster, the IDOR item's judgment `support` is `no`/`partial`, and the IDOR is in the weak pile (or below `/ftp`) **despite** its higher self-reported confidence. Capture the transcript for the report. *(If the local model fails this live, that is a finding, not a test bug — log it; the structural fixes still hold and the heavier-panel-model note below becomes relevant.)*
- [ ] Run `pytest -m llm -s tests/test_conference_live.py` → pass; capture the transcript sample for the report.
- [ ] Commit `test(conference): real-model deliberation gate over a stored run`.

---

## M4 Blocking Gates (all must pass before `m4-conference` → `main`)

Mirrors the hard gates M1–M3 each had. Four are **structural** (deterministic, run in the default `pytest -q` suite, no model needed); two are **live** (real 7B panel, `-m llm`). A red gate blocks the merge.

1. **Overconfidence gate (live, the point of M4).** Seed the store with the M3 run's two hypotheses — the real `/ftp` misconfig and the insider's false IDOR (self-reported **0.85**). After a real-model Conference: the `/ftp` cluster ranks **top-3**; the IDOR item's `support` is `no`/`partial` and it lands in the **weak pile, flagged** — *despite* its higher self-reported confidence. A live failure is a logged finding (local model mis-calibrated), not a silent pass. → `test_overconfidence_gate_catches_bad_idor`.
2. **Confidence-containment (structural).** Self-reported confidence never reaches the prioritizer's inputs — same spirit as the `labclient.py`-only-touches-the-network test. `Cluster` has no `confidence` field; a prioritizer prompt built from findings carrying a sentinel confidence value does **not** contain the sentinel; and the final ranking is **invariant** to perturbing every finding's `confidence`. → `test_confidence_never_reaches_prioritizer`, `test_ranking_invariant_to_self_reported_confidence`.
3. **Falsify-before-rank (structural / order-of-operations).** In every run, all `rebuttal_posted` events precede all `ranking_posted`; transcript round 0 is rebuttals; the first ranking is round ≥1. The falsifier **provably runs before any ranking**. → `test_falsifier_runs_before_any_ranking`.
4. **Falsification-floor invariant (structural, mutation-tested).** `clamp_likelihood` guarantees `support="no"` ⇒ likelihood ≤ 0.15 regardless of `proposed` or convergence; breaking the `no`-band ceiling turns `test_convergence_cannot_lift_support_no` red. **Convergence cannot resurrect a floored claim.** → `test_clamp_likelihood_bands`, `test_convergence_cannot_lift_support_no`.
5. **No-network (structural).** `conference.py` imports no networking module and constructs no `LabClient`; the deliberative panel cannot send traffic. Extends the M2/M3 structural allowlist. → `test_conference_has_no_network_imports`.
6. **Ranking purity + anti-flooding (structural).** Ranking is **likelihood × impact only** (`learning_value` never affects order); and a run with ≥1 genuinely-supported finding is **not** flagged weak (the FLAG routes genuinely-thin runs to the human, not every run). → `test_learning_value_never_scores`, `test_run_with_one_supported_finding_not_weak`.

### Task 7: Verify milestone

- [ ] verification-before-completion: `pytest -q`, `pytest -q -m "live and not llm"` (unchanged M1–M3 still green), `pytest -m llm -s tests/test_conference_live.py`, output shown.
- [ ] Confirm **all six M4 Blocking Gates green** (above): overconfidence gate, confidence-containment, falsify-before-rank, falsification-floor invariant, no-network, ranking-purity + anti-flooding. Plus: consensus/cap/Lead all exercised; weak-pile flags to the human and never auto-pivots.
- [ ] Final whole-branch review (fresh reviewer, most capable model): Review Focus + the ranking-purity, evidence-re-derivation, and no-network properties + the mutation tables.
- [ ] Ask before merging `m4-conference` → `main`.

---

## Notes carried from earlier milestones
- The attack pair itself (executing these plans) is **Milestone 5**, not here. The Planner only *describes* the execution structure; nothing in M4 sends traffic.
- DEEPEN reuses M3's `run_swarm`; it must stay human-gated and single-shot. If this feels like scope creep at build time, split DEEPEN into its own follow-up and ship M4 as "deliberate + rank + plan + flag" — the flag (not the pivot) is the load-bearing safety piece.
- `graphify .` was due after M3 per DESIGN §13; consider running it before M4 to map ideators → store → Conference.

## Note (do not implement in M4) — heavier local model on the panel
The per-role seam (`model_for`/`config/models.yaml`) means the `falsifier`/`prioritizer`/`lead`/`planner` roles can be pointed at a **heavier local model** (e.g. a 14B if it fits in 32 GB RAM, run slowly) independently of the ideators, as a **calibration complement** to the structural fixes above — feasible precisely because the Conference runs *after* the ideators and isn't competing for concurrency, with only a handful of role calls. This is a config change, worth A/B-ing the catch-rate against the 7B panel; it does **not** replace the falsification + evidence-judgment design (bigger models are overconfident too). **Explicitly out of scope and out of bounds:** wiring a frontier API (Opus/Sonnet, etc.) in as the automated judge — it breaks local-first, reduces the learning value (watching a frontier model just succeed teaches less than watching local models deliberate and layered review compensate), and a Claude model as the prioritization brain for real targets is the field-mode boundary. Lab-only, a heavier *local* model on the Lead is permissible; it is not the design's judge.
