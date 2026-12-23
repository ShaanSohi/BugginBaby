"""The Conference (DESIGN §7, M4): a fresh deliberative panel reads one swarm run's ideator
reports and produces a ranked, planned shortlist.

Shape: cluster -> falsify -> (deliberate loop) -> plan -> weak-pile gate -> record. It reads
the store and calls the local model only; it opens NO network path (the structural allowlist
test enforces this) and never bypasses the governor/LabClient — it reasons over already-stored
findings and emits ranked PLANS; execution is M5.

The load-bearing safety invariant is in code, not prompts: `clamp_likelihood` maps the panel's
evidence-support verdict to a fixed likelihood band, so a falsified claim (support="no") is
floored below any amount of cross-persona agreement, and a verdict ("yes"/"partial") that does
not cite real evidence (`cites_real_evidence`) is downgraded — a rubber-stamp cannot clamp high.
The panel is 7B; prompts cannot be trusted, so the floor lives where it can be proven. See the
plan's Hardening + Step-1 notes.
"""
import asyncio
import re
import secrets
from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field

from bugginbaby.llm import LLMError, complete
from bugginbaby.store import Store

CONFERENCE_YAML = Path(__file__).resolve().parent.parent / "config" / "conference.yaml"

Support = Literal["yes", "no", "partial"]

# The keystone bands (in code, never the prompt). partial's ceiling is 0.59 so a partial can
# never reach the yes floor (0.60) — the half-open [0.30, 0.60) of the plan, made concrete.
_BANDS: dict[str, tuple[float, float]] = {"no": (0.0, 0.15), "partial": (0.30, 0.59), "yes": (0.60, 0.90)}
_CONVERGENCE_BONUS = 0.10


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


# =============================== config + inputs =================================

class ConferenceConfig(_Strict):
    prioritizers: int = Field(ge=2, le=3)
    consensus_top_n: int = Field(ge=1)
    consensus_repeat: int = Field(ge=2)
    round_cap: int = Field(ge=1)
    weak_pile_keep: int = Field(ge=1)
    weak_pile_min_score: float = Field(ge=0, le=1)


class Finding(_Strict):
    """One ideator report, normalized for the panel. `confidence` is carried for display/context
    only — it is NEVER an input to clustering or ranking, and never reaches the prioritizer."""
    report_id: str
    agent: str
    vuln_class: str
    persona: str
    hypothesis: str
    reasoning: str
    confidence: float
    observed_evidence: list[str]
    affected_endpoints: list[str]


def load_conference_config(path: Path = CONFERENCE_YAML) -> ConferenceConfig:
    return ConferenceConfig.model_validate(yaml.safe_load(Path(path).read_text(encoding="utf-8")))  # ValueError


async def load_findings(store: Store, run_id: str) -> list[Finding]:
    """Read the run's stored reports into Findings. report_id = agent = "<vuln_class>.<persona>"
    (unique within a run). A run with no reports yields []."""
    out = []
    for r in await store.reports(run_id):
        if not r.get("vuln_class"):   # skip non-ideator reports (a saved Conference report has none)
            continue
        agent = f"{r['vuln_class']}.{r['persona']}"
        out.append(Finding(report_id=agent, agent=agent, vuln_class=r["vuln_class"], persona=r["persona"],
                           hypothesis=r["hypothesis"], reasoning=r["reasoning"], confidence=float(r.get("confidence", 0.0)),
                           observed_evidence=list(r.get("observed_evidence") or []),
                           affected_endpoints=list(r.get("affected_endpoints") or [])))
    return out


# =============================== panel schemas ==================================

class Cluster(_Strict):
    """A merged hypothesis across personas. No confidence field: self-reported confidence is
    never aggregated. `cross_persona` and `personas`/`evidence` are DERIVED from real members,
    not asserted by the model."""
    cluster_id: str
    hypothesis: str
    member_report_ids: list[str]
    vuln_class: str
    personas: list[str]
    evidence: list[str]
    rationale: str
    cross_persona: bool


class Rebuttal(_Strict):
    cluster_id: str
    strongest_counter: str
    benign_explanations: list[str]
    assumptions_required: list[str]
    reasoning: str


class EvidenceJudgment(_Strict):
    support: Support
    rebuttal_answer: str
    what_would_make_it_real: str
    basis: list[str]


class RankedItem(_Strict):
    cluster_id: str
    judgment: EvidenceJudgment
    likelihood: float        # the CLAMPED value (clamp_likelihood of the support verdict)
    proposed_likelihood: float  # what the model asked for, kept for the transcript/audit
    impact: float
    learning_value: float    # a separate UI tag — NEVER in the score
    reasoning: str

    @property
    def score(self) -> float:
        return self.likelihood * self.impact


class Ranking(_Strict):
    items: list[RankedItem]
    leaning: str
    reasoning: str

    def top(self, n: int) -> list[str]:
        # cross_persona already contributed to the score via the clamp bonus, so a secondary
        # cross_persona tiebreak is redundant; (-score, id) is deterministic.
        return [i.cluster_id for i in sorted(self.items, key=lambda i: (-i.score, i.cluster_id))][:n]


class Plan(_Strict):
    cluster_id: str
    title: str
    steps: list[str]
    attack_pair_structure: str
    preconditions: list[str]
    success_signal: str


class ConferenceResult(_Strict):
    run_id: str
    ranked: list[RankedItem]   # the kept top (each carries its evidence judgment for the human)
    plans: list[Plan]
    how: str                   # "consensus" | "lead"
    weak: bool                 # best score below threshold -> FLAG the human
    transcript_len: int


# =============================== keystone functions =============================

def clamp_likelihood(support: str, proposed: float, cross_persona: bool) -> float:
    """Map the evidence-support verdict to a fixed likelihood band and clamp the model's proposal
    into it; cross-persona convergence adds a bounded bonus ONLY within the band. support="no" can
    therefore never exceed 0.15, whatever the model proposed or however many personas agreed."""
    if support not in _BANDS:  # M3: an unknown/malformed verdict fails closed to the most conservative
        support = "no"         # band (never KeyError, never a higher band) before anything else is read
    lo, hi = _BANDS[support]
    # M3: None / NaN / ±inf are non-finite garbage — floor to the band's low end, never escape it.
    if proposed is None or proposed != proposed or proposed in (float("inf"), float("-inf")):
        proposed = lo
    val = min(max(proposed, lo), hi)
    if support != "no" and cross_persona:  # L2: convergence never rewards a claim the evidence falsified ("no")
        val = min(val + _CONVERGENCE_BONUS, hi)
    return val


_STOP = {"the", "and", "for", "not", "was", "via", "get", "put", "api", "any", "all", "this", "that",
         "with", "from", "are", "has", "200", "201", "204", "301", "302", "400", "401", "403", "404", "500"}
_TOKEN = re.compile(r"[a-z0-9]{3,}")


def _tokens(s: str) -> set[str]:
    return {t for t in _TOKEN.findall((s or "").lower()) if t not in _STOP}


def cites_real_evidence(basis: list[str], evidence: list[str]) -> bool:
    """True iff some basis item shares a meaningful token with the cluster's observed evidence.
    Closes the rubber-stamp door (a 'yes' citing nothing real is downgraded). Token-overlap, not
    substring, so a paraphrased citation still matches — the residual (does the evidence ENTAIL
    the claim) is the model's judgment, backstopped by the falsifier + weak-pile human review.
    shortcut: lexical overlap, not semantic; a paraphrase with zero shared tokens under-promotes
    (yes->partial) but never buries (lands in the human-reviewed pile) — upgrade if it bites."""
    ev: set[str] = set().union(*(_tokens(e) for e in evidence)) if evidence else set()
    return any(_tokens(b) & ev for b in basis)


def _enforce_verdict(support: str, basis: list[str], evidence: list[str],
                     what_would_make_it_real: str = "") -> str:
    """Symmetric burden: a 'yes'/'partial' must cite real evidence. Uncited: yes->partial,
    partial->no (the plan's cascade). 'no' is unchanged (the floor needs no citation).
    A 'partial' must also name BOTH sides — the citation above AND the missing test; a
    'partial' with an empty what_would_make_it_real downgrades to 'no' (conservative)."""
    if support == "no":
        return "no"
    if not cites_real_evidence(basis, evidence):
        return "partial" if support == "yes" else "no"
    if support == "partial" and not (what_would_make_it_real or "").strip():
        return "no"
    return support


def _slug_id(s: str) -> str:
    return re.sub(r"[^a-z0-9_]+", "_", (s or "").lower()).strip("_") or "cluster"


def _norm(s: str) -> str:
    return re.sub(r"[^a-z0-9]", "", (s or "").lower())


def _resolve_ids(items: list, ids: set[str]) -> dict | None:
    """Map each model item to a canonical cluster id, tolerating case/format/prefix drift — real
    7B models rename ids (e.g. '1' -> 'id_1'). Normalized-exact first, then a unique token-overlap
    fallback; spurious extra items are ignored. Returns {canonical_id: item} iff every cluster is
    covered exactly once, else None (the round is rejected and retried)."""
    if len(ids) == 1:
        # A lone cluster: the ranking is trivially that one cluster. Real models emit one item PER MEMBER
        # finding (over-coverage) — unambiguous here, since there is no sibling that could have been omitted
        # instead. Take the first item that references the cluster (norm-exact or token-overlap drift) and
        # ignore the rest; fail CLOSED (None) if nothing references it. Never force-maps an unrelated item.
        only = next(iter(ids))
        onorm, otoks = _norm(only), _tokens(only)
        for io in items:
            if _norm(io.cluster_id) == onorm or (_tokens(io.cluster_id) & otoks):
                return {only: io}
        return None
    canon: dict[str, list[str]] = {}
    for cid in ids:
        canon.setdefault(_norm(cid), []).append(cid)  # a list, so a normalized collision is visible, not silently dropped
    resolved: dict = {}
    leftover: list = []
    for io in items:
        cands = canon.get(_norm(io.cluster_id), [])
        # a normalized key shared by >1 distinct cluster id is ambiguous via the fuzzy path: require an
        # EXACT (case-folded) match so two real ids can never be conflated (fail closed: distinct stays distinct).
        hit = cands[0] if len(cands) == 1 else next(
            (c for c in cands if c.lower() == (io.cluster_id or "").lower()), None)
        if hit and hit not in resolved:
            resolved[hit] = io
        else:
            leftover.append(io)
    resolved_norms = {_norm(cid) for cid in resolved}
    remaining = [cid for cid in ids if cid not in resolved]
    for io in leftover:
        if _norm(io.cluster_id) in resolved_norms:   # a duplicate of an already-covered cluster:
            return None                               # ambiguous coverage -> reject and retry, never force-map
        toks = _tokens(io.cluster_id)
        matches = [cid for cid in remaining if _tokens(cid) & toks]
        if len(matches) == 1:
            resolved[matches[0]] = io
            remaining.remove(matches[0])
    return resolved if set(resolved) == set(ids) else None


# =============================== role prompts ===================================

_COMMON_RULES = (
    "Rank on likelihood × impact ONLY. 'learning_value' is a separate UI tag, never part of the "
    "priority. Judge the EVIDENCE, not how confident the finder was — you are never told the "
    "finder's confidence. 'does X follow from the observation?' is your question, not 'how sure "
    "are you?'.")

CLUSTERER_SYSTEM = (
    "You are the Clusterer on a web-security review panel. Merge ideator findings that are the "
    "same underlying hypothesis (same vulnerability on the same surface) into one cluster, even "
    "when different personas phrased them differently. Keep distinct hypotheses separate. For "
    "each cluster give a merged hypothesis, the member report ids it came from (use the exact ids "
    "given), the vuln_class, and a short rationale. Do not invent member ids. " + _COMMON_RULES)

FALSIFIER_SYSTEM = (
    "You are the Falsifier (devil's advocate). For this hypothesis, argue why it is NOT a real "
    "vulnerability: the strongest counter-argument, the benign explanations for the observed "
    "evidence, and the assumptions the claim needs that the evidence does NOT establish. Ground "
    "every counter in what the evidence actually shows; do not invent facts. Do not be persuaded "
    "by how confident the finder was. Your job is to try hard to kill it so a survivor is earned.")

PLANNER_SYSTEM = (
    "You are the Planner. Turn this cluster into a concrete test plan for a later executor: a "
    "title, ordered steps, the attack-pair execution structure (how two agents divide the work "
    "for THIS plan, e.g. driver+reviewer or two specialists), preconditions, and the success "
    "signal that would confirm the vulnerability. Make the success_signal concrete and "
    "mechanically checkable wherever possible — a specific status-code transition, a differential "
    "between two responses, or a byte/sentinel string the response would contain — so a later "
    "code-check can adjudicate it automatically. You describe execution; you never run anything.")


def _priority_system(leaning: str) -> str:
    return (
        f"You are a Prioritizer on a web-security review panel (leaning: {leaning}). For THIS cluster, "
        "judge whether the observed evidence SUPPORTS the claim: 'yes', 'no', or 'partial', and answer "
        "the Falsifier's rebuttal. Cite the specific observed evidence your judgment rests on in 'basis' "
        "(quote the evidence lines) — a 'yes' with no cited evidence is not a 'yes'. Convergence between "
        "personas is NOT evidence; only the observation is. Give what_would_make_it_real (the missing "
        "test), then propose a likelihood and an impact in [0,1] and a separate learning_value. "
        + _COMMON_RULES)


# =============================== model-output schemas ===========================

class _ClusterOut(BaseModel):
    cluster_id: str
    hypothesis: str
    member_report_ids: list[str]
    vuln_class: str
    rationale: str


class _ClusterList(BaseModel):
    clusters: list[_ClusterOut]


class _RebuttalOut(BaseModel):
    strongest_counter: str
    benign_explanations: list[str]
    assumptions_required: list[str]
    reasoning: str


class _ItemOut(BaseModel):
    cluster_id: str
    support: Support
    basis: list[str]
    proposed_likelihood: float = Field(ge=0, le=1)
    impact: float = Field(ge=0, le=1)
    learning_value: float = Field(ge=0, le=1)
    # Descriptive / fail-closed-on-absence fields are OPTIONAL so a 3B judge omitting free-text in
    # json-mode does not drop an otherwise-valid judgment (meaning unchanged). An empty
    # what_would_make_it_real safely downgrades a 'partial' to 'no' via _enforce_verdict; the decision
    # fields above (cluster_id, support, basis, the floats) stay REQUIRED.
    rebuttal_answer: str = ""
    what_would_make_it_real: str = ""
    reasoning: str = ""


class _ScoreOut(BaseModel):
    """One prioritizer's judgment of a SINGLE cluster — the _ItemOut fields MINUS cluster_id. WE stamp the
    id from the known cluster (like falsify()), so an unknown or duplicate cluster can never be invented;
    no list and no distinct-enumeration, which is the one thing a 3B in json-mode could not do reliably.
    Decision fields (support, basis, the floats) stay required; descriptive fields default to empty."""
    support: Support
    basis: list[str]
    proposed_likelihood: float = Field(ge=0, le=1)
    impact: float = Field(ge=0, le=1)
    # learning_value is a SEPARATE UI tag (never part of the priority/score), and the rest are free-text —
    # all optional so a 3B omitting them does not drop a valid judgment. support/basis/the two score floats
    # (proposed_likelihood, impact) above stay REQUIRED.
    learning_value: float = Field(default=0.0, ge=0, le=1)
    rebuttal_answer: str = ""
    what_would_make_it_real: str = ""
    reasoning: str = ""


class _PlanOut(BaseModel):
    title: str
    steps: list[str]
    attack_pair_structure: str
    preconditions: list[str]
    success_signal: str


# =============================== briefs (user prompts) ==========================
# NOTE: none of these include a finding's self-reported confidence — the containment invariant.

def _findings_brief(findings: list[Finding]) -> str:
    out = ["The ideator findings to cluster (id | vuln_class | persona | hypothesis | evidence):"]
    for f in findings:
        out.append(f"- {f.report_id} | {f.vuln_class} | {f.persona} | {f.hypothesis} | "
                   f"evidence: {'; '.join(f.observed_evidence)}")
    return "\n".join(out)


def _cluster_brief(c: Cluster) -> str:
    return (f"Cluster {c.cluster_id} ({c.vuln_class}); personas: {', '.join(c.personas)}\n"
            f"Hypothesis: {c.hypothesis}\nObserved evidence:\n" + "\n".join(f"- {e}" for e in c.evidence))


def _score_brief(cluster: Cluster, rebuttal: "Rebuttal | None", leaning: str) -> str:
    # ONE cluster per call (the prioritizer scores each cluster independently; scores are per-cluster
    # ABSOLUTE values, so nothing comparative is lost vs. ranking them together). No shared prior-round
    # feedback exists, so the L3 anchoring/groupthink concern is structurally eliminated.
    out = [f"Leaning: {leaning}. Judge the evidence for THIS cluster.\n", _cluster_brief(cluster)]
    if rebuttal:
        out.append(f"Falsifier rebuttal: {rebuttal.strongest_counter} | benign: {'; '.join(rebuttal.benign_explanations)} | "
                   f"needs-but-unshown: {'; '.join(rebuttal.assumptions_required)}")
    return "\n".join(out)


# =============================== roles ==========================================

async def _ask(llm, role: str, system: str, user: str, schema):
    out, _stats = await asyncio.to_thread(llm, role, system, user, schema)
    return out


async def cluster_findings(findings: list[Finding], *, llm=complete) -> list[Cluster]:
    by_id = {f.report_id: f for f in findings}
    out = await _ask(llm, "clusterer", CLUSTERER_SYSTEM, _findings_brief(findings), _ClusterList)
    clusters, used = [], {}

    def new_id(vuln_class: str) -> str:
        # WE assign the id (a vuln_class slug), never the model: a meaningful id is echoed back
        # faithfully by a 7B prioritizer; an opaque "1" gets renamed to "id_1" and breaks coverage.
        base = _slug_id(vuln_class)
        cid = base if base not in used else f"{base}_{used[base] + 1}"
        used[base] = used.get(base, 0) + 1
        return cid

    for c in out.clusters:
        members = [m for m in c.member_report_ids if m in by_id]   # drop hallucinated ids
        if not members:
            continue
        mf = [by_id[m] for m in members]
        personas = sorted({f.persona for f in mf})
        evidence = list(dict.fromkeys(e for f in mf for e in f.observed_evidence))  # dedupe, preserve order
        clusters.append(Cluster(cluster_id=new_id(c.vuln_class), hypothesis=c.hypothesis, member_report_ids=members,
                                vuln_class=c.vuln_class, personas=personas, evidence=evidence,
                                rationale=c.rationale, cross_persona=len(personas) >= 2))
    # No finding is silently lost: any the clusterer did not place gets its own singleton cluster,
    # so it still reaches the falsifier + panel and is floored if unsupported (nothing vanishes).
    covered = {m for c in clusters for m in c.member_report_ids}
    for f in findings:
        if f.report_id not in covered:
            clusters.append(Cluster(cluster_id=new_id(f.vuln_class), hypothesis=f.hypothesis,
                                    member_report_ids=[f.report_id], vuln_class=f.vuln_class, personas=[f.persona],
                                    evidence=list(f.observed_evidence), rationale="(singleton: not merged by the clusterer)",
                                    cross_persona=False))
    return clusters


async def falsify(clusters: list[Cluster], *, llm=complete) -> list[Rebuttal]:
    rebuttals = []
    for c in clusters:
        try:
            out = await _ask(llm, "falsifier", FALSIFIER_SYSTEM, _cluster_brief(c), _RebuttalOut)
            rebuttals.append(Rebuttal(cluster_id=c.cluster_id, **out.model_dump()))  # we stamp the id, not the model
        except LLMError:
            # Fail-closed (Task 3): the skepticism check could not run for this cluster. Rather than crash
            # the whole conference, stand in the STRONGEST possible doubt so the panel cannot wave an
            # UN-SCRUTINISED claim through on the confident path. (A guaranteed weak-pile/held route that
            # forces the score down needs cross-cutting plumbing — flagged for a separate reviewed change.)
            rebuttals.append(Rebuttal(
                cluster_id=c.cluster_id,
                strongest_counter="The falsifier could not run for this cluster; the claim is UNSCRUTINISED and must not be trusted.",
                benign_explanations=["The observation may be entirely benign — no skeptical check was completed."],
                assumptions_required=["Every assumption the claim needs is UNVERIFIED (the falsifier did not run)."],
                reasoning="Falsifier unavailable (LLMError); standing in maximal doubt so an unscrutinised claim is not confirmed."))
    return rebuttals


def _build_item(io: _ItemOut, cluster: Cluster) -> RankedItem:
    support = _enforce_verdict(io.support, io.basis, cluster.evidence, io.what_would_make_it_real)
    likelihood = clamp_likelihood(support, io.proposed_likelihood, cluster.cross_persona)
    judgment = EvidenceJudgment(support=support, rebuttal_answer=io.rebuttal_answer,
                                what_would_make_it_real=io.what_would_make_it_real, basis=list(io.basis))
    return RankedItem(cluster_id=cluster.cluster_id, judgment=judgment, likelihood=likelihood,
                      proposed_likelihood=io.proposed_likelihood, impact=io.impact,
                      learning_value=io.learning_value, reasoning=io.reasoning)


def _floored_item(cluster: Cluster) -> RankedItem:
    """Fail-closed RankedItem for a cluster whose scorer LLM call failed: lowest verdict, zero score, so it
    cannot be prioritized or confirmed (mirrors falsify's maximal-doubt stand)."""
    return _build_item(_ItemOut(cluster_id=cluster.cluster_id, support="no", basis=[],
                                proposed_likelihood=0.0, impact=0.0, learning_value=0.0,
                                reasoning="Scorer unavailable (LLMError); floored so an unscored claim "
                                          "cannot be prioritized or confirmed."), cluster)


async def _rank(clusters, rebuttals, leaning, role, llm, transcript) -> Ranking:
    # Score ONE cluster per call and STAMP the id from the known cluster (like falsify): a single flat
    # object a 3B can reliably produce, with no list and no distinct-enumeration -> an unknown or duplicate
    # cluster is structurally impossible (strictly stricter than the old _resolve_ids step). The ranking is
    # the Python sort over these per-cluster ABSOLUTE scores; how scores COMBINE (_merge) and are judged
    # (clamp_likelihood / adjudicate / _enforce_verdict / downgrade-only) is UNCHANGED.
    reb = {r.cluster_id: r for r in rebuttals}
    system = _priority_system(leaning)
    items = []
    for c in clusters:
        try:
            out = await _ask(llm, role, system, _score_brief(c, reb.get(c.cluster_id), leaning), _ScoreOut)
            items.append(_build_item(_ItemOut(cluster_id=c.cluster_id, **out.model_dump()), c))
        except LLMError:
            items.append(_floored_item(c))
    return Ranking(items=items, leaning=leaning, reasoning="per-cluster scored")


async def prioritize(clusters, rebuttals, leaning, *, llm=complete, transcript=None) -> Ranking:
    return await _rank(clusters, rebuttals, leaning, "prioritizer", llm, transcript)


async def lead_decide(clusters, rebuttals, *, llm=complete, transcript=None) -> Ranking:
    return await _rank(clusters, rebuttals, "lead decision", "lead", llm, transcript)


async def plan_clusters(clusters: list[Cluster], *, llm=complete) -> list[Plan]:
    plans = []
    for c in clusters:
        try:
            out = await _ask(llm, "planner", PLANNER_SYSTEM, _cluster_brief(c), _PlanOut)
            plans.append(Plan(cluster_id=c.cluster_id, **out.model_dump()))
        except LLMError:
            # a cluster whose planner wedged gets NO plan (not probed) rather than crashing the conference;
            # it still appears in the ranked/weak pile for the human. Coverage gap, never a false-confirm.
            continue
    return plans


# =============================== the deliberation loop ==========================

_LEANINGS = ["conservative", "impact-first", "breadth-first"]


class Transcript:
    """Append-only record of the deliberation; the replayable learning artifact. Round 0 is the
    falsifier's rebuttals, so the scrutiny is visible before any score."""
    def __init__(self):
        self.entries: list[dict] = []
        self._tops: list[list[str]] = []   # aggregate top per completed ranking round
        self.final: Ranking | None = None  # the panel's final per-cluster ranking (merged / lead)

    def add(self, rnd: int, role: str, kind: str, reasoning: str, **data) -> None:
        self.entries.append({"round": rnd, "role": role, "kind": kind, "reasoning": reasoning, **data})

    def record_round_top(self, top: list[str]) -> None:
        self._tops.append(list(top))

    def rounds(self) -> list[list[str]]:
        return self._tops

    def last_top(self) -> list[str]:
        return self._tops[-1] if self._tops else []


_SEVERITY = {"no": 0, "partial": 1, "yes": 2}


def _merge(rankings: list[Ranking]) -> Ranking:
    """One RankedItem per cluster. The merged verdict is the MOST SKEPTICAL support across the
    prioritizers — a single well-grounded "no" floors the claim, because a majority of the same
    over-confident 7B model must not be able to resurrect a falsified hypothesis by averaging
    (the milestone's whole point). The averaged likelihood is RE-CLAMPED to that verdict's band,
    so the falsification floor survives aggregation and the shown verdict matches the number."""
    by_cluster: dict[str, list[RankedItem]] = {}
    for r in rankings:
        for it in r.items:
            by_cluster.setdefault(it.cluster_id, []).append(it)
    items = []
    for cid, its in by_cluster.items():
        k = len(its)
        verdict = min((i.judgment.support for i in its), key=lambda s: _SEVERITY[s])
        rep = next(i for i in its if i.judgment.support == verdict)   # a judgment matching the verdict shown
        lo, hi = _BANDS[verdict]
        likelihood = min(max(sum(i.likelihood for i in its) / k, lo), hi)   # re-clamp into the band
        items.append(RankedItem(cluster_id=cid, judgment=rep.judgment, likelihood=likelihood,
                                proposed_likelihood=sum(i.proposed_likelihood for i in its) / k,
                                impact=sum(i.impact for i in its) / k,
                                learning_value=sum(i.learning_value for i in its) / k, reasoning=rep.reasoning))
    return Ranking(items=items, leaning="panel", reasoning="merged panel view (most-skeptical verdict, re-clamped)")


async def deliberate(clusters, rebuttals, cfg, *, llm=complete, record):
    """Round 0 = rebuttals; then each round every prioritizer posts an evidence-judged ranking;
    consensus = the aggregate top-N identical for `consensus_repeat` rounds; at `round_cap` the
    Lead decides. Returns (consensus_top_ids, how in {"consensus","lead"}, transcript)."""
    tr = Transcript()
    for r in rebuttals:
        tr.add(0, "falsifier", "rebuttal", r.reasoning, cluster_id=r.cluster_id, strongest_counter=r.strongest_counter)
        await record("rebuttal_posted", "falsifier", cluster_id=r.cluster_id, strongest_counter=r.strongest_counter)
    if not clusters:
        tr.final = Ranking(items=[], leaning="panel", reasoning="no clusters")
        return [], "consensus", tr
    leanings = _LEANINGS[:cfg.prioritizers]
    recent: list[list[str]] = []
    for rnd in range(1, cfg.round_cap + 1):
        rankings = await asyncio.gather(*[prioritize(clusters, rebuttals, lean, llm=llm, transcript=tr)
                                          for lean in leanings])
        for lean, rk in zip(leanings, rankings):
            tr.add(rnd, f"prioritizer:{lean}", "ranking", rk.reasoning, top=rk.top(cfg.consensus_top_n))
            await record("ranking_posted", f"prioritizer.{lean.replace('-', '_')}", round=rnd, leaning=lean,
                         top=rk.top(cfg.consensus_top_n))
        tr.final = _merge(rankings)
        top = tr.final.top(cfg.consensus_top_n)   # consensus + shipped ranking use ONE score formula
        tr.record_round_top(top)
        await record("conference_round", "panel", round=rnd, aggregate_top=top)
        if len(clusters) == 1:                         # nothing to oscillate — trivial consensus
            return top, "consensus", tr
        recent.append(top)
        if len(recent) >= cfg.consensus_repeat and all(t == top for t in recent[-cfg.consensus_repeat:]):
            return top, "consensus", tr
    lead = await lead_decide(clusters, rebuttals, llm=llm, transcript=tr)
    top = lead.top(cfg.consensus_top_n)
    tr.final = lead
    tr.add(cfg.round_cap + 1, "lead", "ranking", lead.reasoning, top=top)
    return top, "lead", tr   # run_conference emits the terminal consensus_reached/lead_decided event


# =============================== assembly + weak pile ===========================

def assemble(run_id: str, ranking: Ranking, plans: list[Plan], how: str, cfg: ConferenceConfig,
             transcript_len: int) -> ConferenceResult:
    """Keep the top `weak_pile_keep`; flag the run weak (FLAG the human) when the best score is
    below `weak_pile_min_score` — i.e. genuinely thin. An empty run is weak. Each kept item carries
    its evidence judgment, so a wrongly-floored finding is legible to the human (DEEPEN-rescuable)."""
    ranked = sorted(ranking.items, key=lambda i: (-i.score, i.cluster_id))
    best = ranked[0].score if ranked else 0.0
    return ConferenceResult(run_id=run_id, ranked=ranked[:cfg.weak_pile_keep], plans=plans, how=how,
                            weak=best < cfg.weak_pile_min_score, transcript_len=transcript_len)


# =============================== orchestration + DEEPEN =========================

async def _default_weak_gate(result: ConferenceResult) -> bool:
    return False   # surface and stop; DEEPEN happens only on explicit human approval


async def _confer(run_id, store, cfg, llm, record) -> tuple[ConferenceResult, Transcript, list[Cluster]]:
    findings = await load_findings(store, run_id)
    clusters = await cluster_findings(findings, llm=llm) if findings else []
    for c in clusters:
        await record("cluster_formed", "conference", cluster_id=c.cluster_id, hypothesis=c.hypothesis,
                     personas=c.personas, cross_persona=c.cross_persona, members=c.member_report_ids)
    rebuttals = await falsify(clusters, llm=llm) if clusters else []
    top, how, tr = await deliberate(clusters, rebuttals, cfg, llm=llm, record=record)
    await record("consensus_reached" if how == "consensus" else "lead_decided", "conference", top=top)
    final = tr.final or Ranking(items=[], leaning="panel", reasoning="none")
    kept = [c for c in clusters if c.cluster_id in final.top(cfg.weak_pile_keep)]
    plans = await plan_clusters(kept, llm=llm) if kept else []
    for p in plans:
        await record("plan_developed", "conference", cluster_id=p.cluster_id, title=p.title)
    return assemble(run_id, final, plans, how, cfg, len(tr.entries)), tr, clusters


async def run_conference(run_id, *, store, cfg=None, llm=complete, on_weak_pile=_default_weak_gate, deepen=None):
    """Read one run's findings, deliberate, rank, plan the kept top, and flag the weak pile to the
    human. DEEPEN runs at most once, only when the run is weak AND the human gate returns True —
    never an autonomous loop. The Conference opens no network path; it emits ranked PLANS only."""
    cfg = cfg or load_conference_config()

    async def record(kind, agent, **payload):
        await store.event(run_id, kind, agent, **payload)

    await record("conference_started", "conference")
    result, tr, clusters = await _confer(run_id, store, cfg, llm, record)
    if result.weak:
        areas = sorted({c.vuln_class for c in clusters})
        await record("weak_pile_flagged", "conference", best=_best(result), suggested_areas=areas)
        if deepen is not None and await on_weak_pile(result):
            await record("deepen_started", "conference", areas=areas)
            await deepen(result)
            await record("deepen_finished", "conference")
            result, tr, clusters = await _confer(run_id, store, cfg, llm, record)   # single re-confer, no further deepen
    await _save_conference_report(store, run_id, result, tr)
    await record("conference_finished", "conference", how=result.how, weak=result.weak, n_plans=len(result.plans))
    return result


def _best(result: ConferenceResult) -> float:
    return result.ranked[0].score if result.ranked else 0.0


async def _save_conference_report(store: Store, run_id: str, result: ConferenceResult, tr: Transcript) -> None:
    raw = await store.reports(run_id)
    target = next((r.get("target", "") for r in raw if r.get("target")), "")
    lines = [f"{i.cluster_id}: support={i.judgment.support}, score={i.score:.2f}, "
             f"likelihood={i.likelihood:.2f}, impact={i.impact:.2f}" for i in result.ranked]
    report = {
        "target": target, "model": "conference", "vuln_class": None, "persona": None, "confidence": None,
        "hypothesis": f"Conference ranked {len(result.ranked)} clusters ({result.how}); weak={result.weak}.",
        "reasoning": "\n".join(lines) or "nothing cleared the evidence bar; weak pile flagged for review.",
        "observed_evidence": [f"{i.cluster_id}: {'; '.join(i.judgment.basis)}" for i in result.ranked],
        "suggested_test": "; ".join(p.title for p in result.plans) or "none",
        "affected_endpoints": [],
        "recon_summary": f"how={result.how}; weak={result.weak}; transcript entries={result.transcript_len}",
        # full fidelity for replay — extra keys are preserved in the stored JSON body:
        "how": result.how, "weak": result.weak,
        "ranked": [i.model_dump() for i in result.ranked],
        "plans": [p.model_dump() for p in result.plans],
        "transcript": tr.entries,
    }
    await store.save_report(run_id, f"conference.{secrets.token_hex(3)}", report)   # unique per run -> re-runnable
