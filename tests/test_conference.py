"""M4 Conference unit tests (fake-llm, seeded store). The real-model gate is in
tests/test_conference_live.py. See docs/superpowers/plans/2026-11-04-milestone-4-conference.md."""
import pytest

from bugginbaby.conference import (
    Cluster,
    ConferenceConfig,
    Finding,
    Plan,
    Ranking,
    RankedItem,
    Rebuttal,
    cites_real_evidence,
    clamp_likelihood,
    cluster_findings,
    falsify,
    lead_decide,
    load_conference_config,
    load_findings,
    plan_clusters,
    prioritize,
)
from bugginbaby.llm import CallStats
from bugginbaby.store import Store


@pytest.fixture
async def store(tmp_path):
    s = await Store.open(tmp_path)
    yield s
    await s.close()


async def seed(store, *reports):
    run_id = await store.start_run("http://127.0.0.1:3000/")
    for r in reports:
        agent = f"{r['vuln_class']}.{r['persona']}"
        await store.save_report(run_id, agent, {"target": "http://127.0.0.1:3000/", **r})
    return run_id


def report(vuln_class, persona, *, hypothesis="h" * 20, reasoning="r" * 80, confidence=0.5,
           observed_evidence=("GET / 200",), affected_endpoints=("/",)):
    return {"vuln_class": vuln_class, "persona": persona, "hypothesis": hypothesis, "reasoning": reasoning,
            "confidence": confidence, "observed_evidence": list(observed_evidence),
            "affected_endpoints": list(affected_endpoints), "model": "fake", "suggested_test": "test it"}


# --- config ---------------------------------------------------------------------

@pytest.mark.parametrize("bad", [
    {"prioritizers": 0}, {"prioritizers": 5}, {"round_cap": 0}, {"consensus_repeat": 1}, {"nope": 1},
])
def test_conference_config_rejects_bad_values(bad):
    good = {"prioritizers": 3, "consensus_top_n": 3, "consensus_repeat": 2, "round_cap": 10,
            "weak_pile_keep": 3, "weak_pile_min_score": 0.25}
    with pytest.raises(ValueError):
        ConferenceConfig.model_validate({**good, **bad})


def test_conference_config_loads_from_file():
    cfg = load_conference_config()
    assert 2 <= cfg.prioritizers <= 3 and cfg.round_cap >= 1 and cfg.consensus_repeat >= 2


# --- load_findings --------------------------------------------------------------

@pytest.mark.anyio
async def test_load_findings_from_store(store):
    run_id = await seed(store,
                        report("injection", "insider", observed_evidence=["GET /api 200", "no auth header"]),
                        report("ssrf", "recon_maximalist"),
                        report("xss_client_side", "chaos_fuzzer"))
    findings = await load_findings(store, run_id)
    assert len(findings) == 3
    by_id = {f.report_id: f for f in findings}
    f = by_id["injection.insider"]
    assert f.agent == "injection.insider" and f.vuln_class == "injection" and f.persona == "insider"
    assert f.observed_evidence == ["GET /api 200", "no auth header"]
    assert f.confidence == 0.5 and f.affected_endpoints == ["/"]


@pytest.mark.anyio
async def test_load_findings_empty_run(store):
    run_id = await store.start_run("http://127.0.0.1:3000/")
    assert await load_findings(store, run_id) == []


# =================================================================================
# Task 2 — roles, clamp_likelihood (keystone), cites_real_evidence (symmetric burden)
# =================================================================================

class Fake:
    """Scripted structured-output model: by_role[role] is a dict (reused), a list consumed one-per-call
    (last repeats), or a CALLABLE(user)->dict (cluster-aware, for the per-cluster prioritizer). Returns
    schema(**data), as complete() would."""
    def __init__(self, **by_role):
        self.by_role = {k: (v if (isinstance(v, list) or callable(v)) else [v]) for k, v in by_role.items()}
        self.i = {k: 0 for k in by_role}

    def __call__(self, role, system, user, schema):
        v = self.by_role[role]
        if callable(v):
            data = v(user)
        else:
            data = v[min(self.i[role], len(v) - 1)]
            self.i[role] += 1
        return schema(**data), CallStats(role, "fake", "m", 1.0, 1, 1, 1, 1.0, 0.0)


def finding(vc, persona, *, evidence=("GET / 200",), hypothesis=None, confidence=0.5):
    return Finding(report_id=f"{vc}.{persona}", agent=f"{vc}.{persona}", vuln_class=vc, persona=persona,
                   hypothesis=hypothesis or f"{vc} issue " + "x" * 15, reasoning="r" * 80,
                   confidence=confidence, observed_evidence=list(evidence), affected_endpoints=["/"])


def clusters_out(*clusters):
    return {"clusters": [{"cluster_id": cid, "hypothesis": "h" * 20, "member_report_ids": members,
                          "vuln_class": vc, "rationale": "because"} for cid, members, vc in clusters]}


def rebuttal_out(**kw):
    return {"strongest_counter": kw.get("strongest_counter", "could be benign"),
            "benign_explanations": kw.get("benign_explanations", ["intended"]),
            "assumptions_required": kw.get("assumptions_required", ["not shown"]),
            "reasoning": kw.get("reasoning", "r" * 20)}


def score(support, *, basis, proposed, impact=0.5, learning=0.3, answer="ans", wwmir="more"):
    """A single-cluster _ScoreOut dict — the per-cluster prioritizer output (NO cluster_id; we stamp it)."""
    return {"support": support, "rebuttal_answer": answer, "what_would_make_it_real": wwmir,
            "basis": basis, "proposed_likelihood": proposed, "impact": impact, "learning_value": learning,
            "reasoning": "r" * 20}


def _cid_in(user):
    import re
    m = re.search(r"Cluster (\S+) ", user)   # _cluster_brief emits "Cluster <id> (<vuln_class>)"
    return m.group(1) if m else None


def per_cluster(**by_cid):
    """A cluster-aware prioritizer fake: returns the scripted score for whichever cluster the call briefs."""
    return lambda user: by_cid[_cid_in(user)]


def flip_rounds(a, b, prioritizers=2):
    """A prioritizer fake whose favored cluster flips every round (a on even rounds, b on odd), so the
    aggregate top never repeats -> deliberate hits round_cap -> the Lead decides. Thread-safe: each
    cluster is scored `prioritizers` times per round, so its own call count // prioritizers is the round."""
    import threading
    lock, counts = threading.Lock(), {}

    def pick(user):
        cid = _cid_in(user)
        with lock:
            n = counts.get(cid, 0); counts[cid] = n + 1
        fav = a if (n // prioritizers) % 2 == 0 else b
        hi = cid == fav
        return score("yes", basis=["backup.bak"], proposed=0.9 if hi else 0.5, impact=0.9 if hi else 0.4)

    return pick


def plan_out(**kw):
    return {"title": kw.get("title", "t"), "steps": kw.get("steps", ["s1"]),
            "attack_pair_structure": kw.get("attack_pair_structure", "driver+reviewer"),
            "preconditions": kw.get("preconditions", ["p"]), "success_signal": kw.get("success_signal", "sig")}


def cluster(cid="c1", personas=("insider",), evidence=("GET /ftp/ 200 backup.bak",), cross=False,
            vc="security_misconfiguration"):
    return Cluster(cluster_id=cid, hypothesis="h" * 20, member_report_ids=[f"x.{p}" for p in personas],
                   vuln_class=vc, personas=list(personas), evidence=list(evidence), rationale="r", cross_persona=cross)


def reb(cid="c1"):
    return [Rebuttal(cluster_id=cid, strongest_counter="x", benign_explanations=["y"],
                     assumptions_required=["z"], reasoning="r" * 20)]


# --- clamp_likelihood (the keystone) --------------------------------------------

@pytest.mark.parametrize("support, proposed, lo, hi", [
    ("no", 0.9, 0.0, 0.15), ("no", 0.0, 0.0, 0.15),
    ("partial", 0.9, 0.30, 0.59), ("partial", 0.0, 0.30, 0.59),   # real ceiling is 0.59, below the 0.60 yes-floor
    ("yes", 0.0, 0.60, 0.90), ("yes", 1.0, 0.60, 0.90),
])
def test_clamp_likelihood_bands(support, proposed, lo, hi):
    v = clamp_likelihood(support, proposed, cross_persona=False)
    assert lo <= v <= hi


def test_convergence_cannot_lift_support_no():
    assert clamp_likelihood("no", 0.9, cross_persona=True) <= 0.15


def test_convergence_bonus_stays_in_band():
    base = clamp_likelihood("yes", 0.7, cross_persona=False)
    boosted = clamp_likelihood("yes", 0.7, cross_persona=True)
    assert boosted > base and boosted <= 0.90


# --- cites_real_evidence (symmetric burden) -------------------------------------

def test_cites_real_evidence_true_and_false():
    ev = ["GET /ftp/ 200 lists backup.bak", "robots.txt disallows /ftp"]
    assert cites_real_evidence(["the /ftp listing shows backup.bak"], ev) is True
    assert cites_real_evidence(["looks exploitable to me"], ev) is False
    assert cites_real_evidence([], ev) is False


# --- clusterer ------------------------------------------------------------------

@pytest.mark.anyio
async def test_clusterer_marks_cross_persona():
    findings = [finding("broken_access_control", "insider"), finding("broken_access_control", "recon_maximalist")]
    llm = Fake(clusterer=clusters_out(("c1", ["broken_access_control.insider",
                                              "broken_access_control.recon_maximalist"], "broken_access_control")))
    clusters = await cluster_findings(findings, llm=llm)
    assert len(clusters) == 1 and clusters[0].cross_persona is True
    assert set(clusters[0].personas) == {"insider", "recon_maximalist"}
    assert "confidence" not in Cluster.model_fields


@pytest.mark.anyio
async def test_clusterer_drops_hallucinated_member_id():
    findings = [finding("injection", "insider")]
    llm = Fake(clusterer=clusters_out(("c1", ["injection.insider", "ghost.persona"], "injection")))
    clusters = await cluster_findings(findings, llm=llm)
    assert clusters[0].member_report_ids == ["injection.insider"]


# --- falsifier ------------------------------------------------------------------

@pytest.mark.anyio
async def test_falsifier_produces_rebuttal_per_cluster():
    clusters = [cluster(cid="c1"), cluster(cid="c2", vc="ssrf")]
    llm = Fake(falsifier=rebuttal_out())
    rebuttals = await falsify(clusters, llm=llm)
    assert {r.cluster_id for r in rebuttals} == {"c1", "c2"}


@pytest.mark.anyio
async def test_falsify_degrades_to_maximal_doubt_on_llmerror_not_crash():
    """Task 3 fail-closed: if the falsifier can't produce a rebuttal for a cluster (LLMError after the
    llm layer's own retries/net), the conference must NOT crash — it stands in MAXIMAL doubt for that
    cluster so an unscrutinised claim is never waved through. (A guaranteed weak-pile/held route that
    forces the score down is flagged for a separate reviewed change.)"""
    from bugginbaby.llm import LLMError

    def boom(role, system, user, schema):
        raise LLMError("falsifier wedged")

    rebuttals = await falsify([cluster(cid="c1")], llm=boom)
    assert len(rebuttals) == 1 and rebuttals[0].cluster_id == "c1"
    counter = rebuttals[0].strongest_counter.lower()
    assert "could not run" in counter or "unscrutinised" in counter or "unscrutinized" in counter


def test_score_schema_tolerates_missing_descriptive_fields():
    """A 3B judge in json-mode sometimes omits the free-text fields and learning_value (explicitly a
    separate UI tag, never part of the priority). Those are not load-bearing — their absence must NOT drop
    an otherwise-valid per-cluster judgment. The fields that drive the score (support, basis,
    proposed_likelihood, impact) stay REQUIRED."""
    from bugginbaby.conference import _ScoreOut
    s = _ScoreOut.model_validate_json('{"support":"no","basis":["e"],"proposed_likelihood":0.1,"impact":0.5}')
    assert s.support == "no" and s.basis == ["e"]
    assert s.learning_value == 0.0 and s.reasoning == "" and s.what_would_make_it_real == ""


def test_score_schema_still_requires_decision_fields():
    """Fail-closed: a load-bearing field (support) missing still fails validation (→ correction-retry)."""
    from bugginbaby.conference import _ScoreOut
    from pydantic import ValidationError
    with pytest.raises(ValidationError):
        _ScoreOut.model_validate_json('{"basis":["e"],"proposed_likelihood":0.1,"impact":0.5,"learning_value":0.3}')


# --- prioritizer: the safety behaviors ------------------------------------------

@pytest.mark.anyio
async def test_support_no_drives_likelihood_down():
    llm = Fake(prioritizer=score("no", basis=["backup.bak"], proposed=0.9, impact=0.8))
    r = await prioritize([cluster()], reb(), "conservative", llm=llm)
    assert r.items[0].likelihood <= 0.15 and r.items[0].score <= 0.15 * 0.8 + 1e-9


@pytest.mark.anyio
async def test_yes_requires_cited_evidence():
    llm = Fake(prioritizer=score("yes", basis=["trust me"], proposed=0.9, impact=0.8))
    r = await prioritize([cluster()], reb(), "conservative", llm=llm)
    assert r.items[0].judgment.support != "yes" and r.items[0].likelihood < 0.60


@pytest.mark.anyio
async def test_convergence_is_not_evidence_for_yes():
    c = cluster(personas=("insider", "recon_maximalist"), cross=True)
    llm = Fake(prioritizer=score("yes", basis=["the personas agreed"], proposed=0.9, impact=0.8))
    r = await prioritize([c], reb(), "conservative", llm=llm)
    assert r.items[0].judgment.support != "yes"


@pytest.mark.anyio
async def test_speculative_rebuttal_does_not_kill_supported():
    c = cluster(evidence=("GET /ftp/ 200 lists backup.bak",))
    llm = Fake(prioritizer=score("yes", basis=["lists backup.bak"], proposed=0.75, impact=0.6))
    r = await prioritize([c], reb(), "conservative", llm=llm)
    assert r.items[0].judgment.support == "yes" and r.items[0].likelihood >= 0.60


@pytest.mark.anyio
async def test_uncertainty_is_partial_not_no():
    c = cluster(evidence=("GET /assets/swagger.json 200",))
    llm = Fake(prioritizer=score("partial", basis=["swagger.json"], proposed=0.45, impact=0.6))
    r = await prioritize([c], reb(), "conservative", llm=llm)
    assert r.items[0].judgment.support == "partial" and 0.30 <= r.items[0].likelihood < 0.60


@pytest.mark.anyio
async def test_partial_requires_both_sides():
    llm = Fake(prioritizer=score("partial", basis=["vibes"], proposed=0.45, impact=0.6))
    r = await prioritize([cluster()], reb(), "conservative", llm=llm)
    assert r.items[0].judgment.support == "no" and r.items[0].likelihood <= 0.15


@pytest.mark.anyio
async def test_cross_persona_raises_likelihood():
    it = score("yes", basis=["backup.bak"], proposed=0.7, impact=0.6)
    r_solo = await prioritize([cluster(cross=False)], reb(), "conservative", llm=Fake(prioritizer=it))
    r_conv = await prioritize([cluster(personas=("insider", "recon_maximalist"), cross=True)], reb(),
                              "conservative", llm=Fake(prioritizer=it))
    assert r_conv.items[0].likelihood > r_solo.items[0].likelihood


@pytest.mark.anyio
async def test_ranking_invariant_to_self_reported_confidence():
    """Perturb a finding's self-reported confidence through the real pipeline and get an identical
    ranking — confidence reaches neither clustering nor the prioritizer (Gate 2)."""
    co = clusters_out(("x", ["security_misconfiguration.recon_maximalist"], "security_misconfiguration"))
    it = score("yes", basis=["backup.bak"], proposed=0.7, impact=0.6)
    r = reb(cid="security_misconfiguration")
    outs = []
    for conf in (0.05, 0.95):
        f = finding("security_misconfiguration", "recon_maximalist", confidence=conf,
                    evidence=("GET /ftp/ 200 backup.bak",))
        cl = await cluster_findings([f], llm=Fake(clusterer=co))
        outs.append((await prioritize(cl, r, "conservative", llm=Fake(prioritizer=it))).items[0].likelihood)
    assert outs[0] == outs[1]


def test_confidence_absent_from_prioritizer_inputs():
    """Gate 2 (direct): the finder's confidence value appears in none of the panel's prompt inputs."""
    from bugginbaby.conference import _cluster_brief, _findings_brief, _score_brief
    f = finding("injection", "insider", confidence=0.87654)
    c = cluster(cid="injection", evidence=("GET / 200 backup.bak",))
    assert "0.87654" not in _findings_brief([f])
    assert "0.87654" not in _cluster_brief(c)
    assert "0.87654" not in _score_brief(c, reb(cid="injection")[0], "conservative")


@pytest.mark.anyio
async def test_score_is_likelihood_times_impact():
    llm = Fake(prioritizer=score("yes", basis=["backup.bak"], proposed=0.8, impact=0.5, learning=0.9))
    r = await prioritize([cluster()], reb(), "conservative", llm=llm)
    assert abs(r.items[0].score - r.items[0].likelihood * r.items[0].impact) < 1e-9


@pytest.mark.anyio
async def test_prioritizer_stamps_canonical_id_cannot_invent():
    """Per-cluster decomposition: the prioritizer scores ONE cluster and emits NO cluster_id — WE stamp
    the canonical id from the known cluster (like falsify). An unknown or duplicate cluster is therefore
    STRUCTURALLY impossible (strictly stronger than the old _resolve_ids coverage check), and id drift is
    moot (the model never names the cluster). _resolve_ids and its collision-safe tests stay intact."""
    c = cluster(cid="security_misconfiguration", evidence=("GET /ftp/ 200 backup.bak",))
    r = await prioritize([c], reb(cid="security_misconfiguration"), "conservative",
                         llm=Fake(prioritizer=score("yes", basis=["backup.bak"], proposed=0.8, impact=0.6)))
    assert [it.cluster_id for it in r.items] == ["security_misconfiguration"]   # canonical, stamped by us


@pytest.mark.anyio
async def test_prioritizer_decomposition_covers_9_clusters_no_duplicates():
    """Robustness: the 9-cluster case that broke the old nested-list path now yields a clean ranking —
    exactly one item per cluster, no duplicate, no missing (the per-cluster stamp makes it structural)."""
    clusters = [cluster(cid=f"c{i}", vc="injection", evidence=("GET /x 200 backup.bak",)) for i in range(9)]
    rebs = [Rebuttal(cluster_id=f"c{i}", strongest_counter="x", benign_explanations=["y"],
                     assumptions_required=["z"], reasoning="r" * 20) for i in range(9)]
    fake = Fake(prioritizer=lambda user: score("partial", basis=["backup.bak"], proposed=0.4, impact=0.5))
    r = await prioritize(clusters, rebs, "conservative", llm=fake)
    ids = [it.cluster_id for it in r.items]
    assert sorted(ids) == sorted(f"c{i}" for i in range(9)) and len(ids) == len(set(ids)) == 9


@pytest.mark.anyio
async def test_prioritizer_decomposition_preserves_per_cluster_judgment():
    """Equivalence: each cluster's verdict is _enforce_verdict + clamp_likelihood on its own score, exactly
    as before — decomposition changed how scores are GATHERED, not how they're judged (downgrade-only intact)."""
    hi = cluster(cid="hi", evidence=("GET /ftp/ 200 lists backup.bak",))
    lo = cluster(cid="lo", evidence=("GET /api/users 200 public list",))
    rebs = [Rebuttal(cluster_id=c, strongest_counter="x", benign_explanations=["y"],
                     assumptions_required=["z"], reasoning="r" * 20) for c in ("hi", "lo")]
    fake = Fake(prioritizer=per_cluster(hi=score("yes", basis=["lists backup.bak"], proposed=0.8, impact=0.6),
                                        lo=score("no", basis=["public list"], proposed=0.9, impact=0.8)))
    by = {it.cluster_id: it for it in (await prioritize([hi, lo], rebs, "conservative", llm=fake)).items}
    assert by["hi"].judgment.support == "yes" and by["hi"].likelihood >= 0.60
    assert by["lo"].judgment.support == "no" and by["lo"].likelihood <= 0.15   # floored; downgrade-only intact


def test_score_schema_rejects_out_of_range_float():
    """Safeguard bite: an out-of-range likelihood/impact still fails validation (→ correction-retry); the
    decision floats keep their [0,1] bounds on the new per-cluster schema."""
    from bugginbaby.conference import _ScoreOut
    from pydantic import ValidationError
    with pytest.raises(ValidationError):
        _ScoreOut.model_validate_json('{"support":"yes","basis":["e"],"proposed_likelihood":1.5,'
                                      '"impact":0.5,"learning_value":0.3}')


@pytest.mark.anyio
async def test_clusterer_covers_every_finding():
    """No finding is silently dropped: one the clusterer omits gets a singleton cluster, so it
    still reaches the falsifier + panel (and is floored if unsupported) — nothing vanishes."""
    findings = [finding("injection", "insider"), finding("ssrf", "recon_maximalist")]
    llm = Fake(clusterer=clusters_out(("x1", ["injection.insider"], "injection")))   # ssrf omitted
    clusters = await cluster_findings(findings, llm=llm)
    covered = {m for c in clusters for m in c.member_report_ids}
    assert covered == {"injection.insider", "ssrf.recon_maximalist"}
    singleton = next(c for c in clusters if c.member_report_ids == ["ssrf.recon_maximalist"])
    assert singleton.cross_persona is False


@pytest.mark.anyio
async def test_clusterer_ids_are_vuln_class_slugs():
    findings = [finding("security_misconfiguration", "recon_maximalist"),
                finding("broken_access_control", "insider")]
    llm = Fake(clusterer=clusters_out(("x1", ["security_misconfiguration.recon_maximalist"], "security_misconfiguration"),
                                      ("x2", ["broken_access_control.insider"], "broken_access_control")))
    clusters = await cluster_findings(findings, llm=llm)
    assert {c.cluster_id for c in clusters} == {"security_misconfiguration", "broken_access_control"}


# --- planner --------------------------------------------------------------------

@pytest.mark.anyio
async def test_planner_includes_attack_pair_structure():
    llm = Fake(planner=plan_out(attack_pair_structure="two specialists"))
    plans = await plan_clusters([cluster()], llm=llm)
    assert plans[0].cluster_id == "c1" and plans[0].attack_pair_structure == "two specialists"


# =================================================================================
# Task 3 — the deliberation loop (falsify round 0 -> consensus / cap / Lead)
# =================================================================================
from bugginbaby.conference import Transcript, deliberate  # noqa: E402


class Rec:
    def __init__(self):
        self.events = []

    async def __call__(self, kind, agent, **payload):
        self.events.append((kind, agent, payload))


def fast_cfg(**over):
    base = {"prioritizers": 2, "consensus_top_n": 3, "consensus_repeat": 2, "round_cap": 4,
            "weak_pile_keep": 3, "weak_pile_min_score": 0.25}
    return ConferenceConfig.model_validate({**base, **over})


EV = ("GET /x 200 backup.bak",)


def two_clusters():
    return [cluster(cid="c1", evidence=EV), cluster(cid="c2", evidence=EV, vc="injection")]


def two_rebuttals():
    return [Rebuttal(cluster_id=c, strongest_counter="x", benign_explanations=["y"],
                     assumptions_required=["z"], reasoning="r" * 20) for c in ("c1", "c2")]


def favor(cid):  # scores `cid` highest; cluster-aware so each per-cluster call gets the right score
    other = "c2" if cid == "c1" else "c1"
    return per_cluster(**{cid: score("yes", basis=["backup.bak"], proposed=0.9, impact=0.9),
                          other: score("yes", basis=["backup.bak"], proposed=0.5, impact=0.4)})


@pytest.mark.anyio
async def test_deliberate_reaches_consensus_two_rounds():
    llm = Fake(prioritizer=favor("c1"))                 # every prioritizer, every round: same
    top, how, tr = await deliberate(two_clusters(), two_rebuttals(), fast_cfg(), llm=llm, record=Rec())
    assert how == "consensus" and top[0] == "c1"


@pytest.mark.anyio
async def test_transcript_round0_is_rebuttals():
    rec = Rec()
    _top, _how, tr = await deliberate(two_clusters(), two_rebuttals(), fast_cfg(), llm=Fake(prioritizer=favor("c1")), record=rec)
    assert tr.entries[0]["round"] == 0 and tr.entries[0]["kind"] == "rebuttal"
    first_ranking = next(e for e in tr.entries if e["kind"] == "ranking")
    assert first_ranking["round"] >= 1                  # no ranking before the rebuttals
    assert [k for k, _a, _p in rec.events][:2] == ["rebuttal_posted", "rebuttal_posted"]


@pytest.mark.anyio
async def test_transcript_is_append_only_and_ordered():
    _top, _how, tr = await deliberate(two_clusters(), two_rebuttals(), fast_cfg(), llm=Fake(prioritizer=favor("c1")), record=Rec())
    rounds = [e["round"] for e in tr.entries]
    assert rounds == sorted(rounds)                     # monotonic non-decreasing


@pytest.mark.anyio
async def test_oscillation_hits_cap_then_lead():
    # rankings flip every round: round1 favors c1, round2 favors c2, ... -> never 2 in a row equal
    llm = Fake(prioritizer=flip_rounds("c1", "c2"), lead=favor("c1"))
    top, how, tr = await deliberate(two_clusters(), two_rebuttals(), fast_cfg(round_cap=4), llm=llm, record=Rec())
    assert how == "lead"


# (test_round_rejects_bogus_ids and test_priority_brief_omits_shared_aggregate_top removed: the per-cluster
#  path stamps the id (a bogus id is structurally impossible) and has no shared brief (L3 anchoring is moot).
#  _resolve_ids and its collision-safe tests remain for the resolver itself.)


@pytest.mark.anyio
async def test_deliberate_trivial_and_empty():
    empty_top, empty_how, _tr = await deliberate([], [], fast_cfg(), llm=Fake(prioritizer=favor("c1")), record=Rec())
    assert empty_top == [] and empty_how == "consensus"
    one = [cluster(cid="c1", evidence=EV)]
    one_reb = [Rebuttal(cluster_id="c1", strongest_counter="x", benign_explanations=["y"],
                        assumptions_required=["z"], reasoning="r" * 20)]
    llm = Fake(prioritizer=score("yes", basis=["backup.bak"], proposed=0.8, impact=0.6))
    top, how, _tr = await deliberate(one, one_reb, fast_cfg(), llm=llm, record=Rec())
    assert top == ["c1"] and how == "consensus"


@pytest.mark.anyio
async def test_deliberate_single_cluster_completes():
    """A lone cluster completes cleanly: the per-cluster path scores it once (one flat call, id stamped) —
    over-coverage / duplicate items that broke the old nested-list path are now structurally impossible."""
    one = [cluster(cid="c1", evidence=EV)]
    llm = Fake(prioritizer=score("yes", basis=["backup.bak"], proposed=0.8, impact=0.6))
    top, how, _tr = await deliberate(one, reb("c1"), fast_cfg(), llm=llm, record=Rec())
    assert top == ["c1"] and how == "consensus"


@pytest.mark.anyio
async def test_falsified_claim_ranks_below_supported():
    """The overconfidence catch at the loop level: /ftp (yes, cited) outranks the IDOR (no)."""
    ftp = cluster(cid="ftp", evidence=("GET /ftp/ 200 lists backup.bak",), vc="security_misconfiguration")
    idor = cluster(cid="idor", evidence=("GET /api/users 200 public list",), vc="broken_access_control")
    rebs = [Rebuttal(cluster_id=c, strongest_counter="x", benign_explanations=["y"],
                     assumptions_required=["z"], reasoning="r" * 20) for c in ("ftp", "idor")]
    ranking = per_cluster(ftp=score("yes", basis=["lists backup.bak"], proposed=0.8, impact=0.6),
                          idor=score("no", basis=["public list"], proposed=0.85, impact=0.8))
    top, how, _tr = await deliberate([ftp, idor], rebs, fast_cfg(), llm=Fake(prioritizer=ranking), record=Rec())
    assert top[0] == "ftp" and top.index("ftp") < top.index("idor")


# =================================================================================
# Task 4 — ranking assembly + weak-pile human gate
# =================================================================================
from bugginbaby.conference import ConferenceResult, EvidenceJudgment, assemble  # noqa: E402


def _judg(support="yes"):
    return EvidenceJudgment(support=support, rebuttal_answer="answered the counter",
                            what_would_make_it_real="a cross-account test", basis=["backup.bak"])


def ranked_item(cid, likelihood, impact, learning=0.3, support="yes"):
    return RankedItem(cluster_id=cid, judgment=_judg(support), likelihood=likelihood,
                      proposed_likelihood=likelihood, impact=impact, learning_value=learning, reasoning="r")


def ranking_of(*items):
    return Ranking(items=list(items), leaning="panel", reasoning="r")


CFG = load_conference_config()


def test_learning_value_never_scores():
    a = ranked_item("A", 0.9, 0.9, learning=0.0)   # high score, zero learning
    b = ranked_item("B", 0.3, 0.3, learning=1.0)   # low score, max learning
    res = assemble("run", ranking_of(b, a), [], "consensus", CFG, 5)
    assert res.ranked[0].cluster_id == "A"


def test_weak_pile_flagged_below_threshold():
    res = assemble("run", ranking_of(ranked_item("A", 0.5, 0.2)), [], "consensus", CFG, 5)   # score 0.10
    assert res.weak is True


def test_run_with_one_supported_finding_not_weak():
    res = assemble("run", ranking_of(ranked_item("A", 0.8, 0.5), ranked_item("B", 0.1, 0.1)), [], "consensus", CFG, 5)
    assert res.weak is False                         # best score 0.40 >= 0.25


def test_top_kept_is_weak_pile_keep():
    items = [ranked_item(c, 0.8, 0.6) for c in ("A", "B", "C", "D", "E")]
    res = assemble("run", ranking_of(*items), [], "consensus", CFG, 5)
    assert len(res.ranked) == CFG.weak_pile_keep


def test_weak_pile_carries_judgment_for_human():
    res = assemble("run", ranking_of(ranked_item("A", 0.5, 0.2, support="no")), [], "consensus", CFG, 5)
    assert res.weak is True and res.ranked[0].judgment.basis and res.ranked[0].judgment.support == "no"


def test_empty_ranking_is_weak():
    res = assemble("run", ranking_of(), [], "consensus", CFG, 3)
    assert res.weak is True and res.ranked == []


# =================================================================================
# Task 5 — run_conference orchestration + DEEPEN + CLI + events + no-network gate
# =================================================================================
import asyncio  # noqa: E402

from bugginbaby import __main__ as cli  # noqa: E402
from bugginbaby import conference as confmod  # noqa: E402
from bugginbaby.conference import run_conference  # noqa: E402


def full_llm(**over):
    # the clusterer assigns vuln_class-slug ids, so the prioritizer items reference those
    base = dict(
        clusterer=clusters_out(("x1", ["injection.insider"], "injection"),
                               ("x2", ["ssrf.recon_maximalist"], "ssrf")),
        falsifier=rebuttal_out(),
        prioritizer=per_cluster(injection=score("yes", basis=["backup.bak"], proposed=0.8, impact=0.6),
                                ssrf=score("partial", basis=["config.php"], proposed=0.4, impact=0.5)),
        planner=plan_out())
    base.update(over)
    return Fake(**base)


def favor_ij(hi):
    lo = "ssrf" if hi == "injection" else "injection"
    return per_cluster(**{hi: score("yes", basis=["backup.bak"], proposed=0.9, impact=0.9),
                          lo: score("yes", basis=["backup.bak"], proposed=0.5, impact=0.4)})


async def seed_two(store):
    return await seed(store,
                      report("injection", "insider", observed_evidence=["GET /x 200 backup.bak"]),
                      report("ssrf", "recon_maximalist", observed_evidence=["GET /y 200 config.php"]))


@pytest.mark.anyio
async def test_confer_end_to_end_fake(store):
    run_id = await seed_two(store)
    result = await run_conference(run_id, store=store, cfg=fast_cfg(), llm=full_llm())
    assert result.ranked and result.how in ("consensus", "lead")
    kinds = [e["kind"] for e in await store.events(run_id)]
    assert kinds[0] == "conference_started" and kinds[-1] == "conference_finished"
    assert kinds.index("rebuttal_posted") < kinds.index("ranking_posted")   # falsify before ranking
    assert "plan_developed" in kinds
    assert any("how" in r for r in await store.reports(run_id))              # a conference report was saved


@pytest.mark.anyio
async def test_confer_empty_run_flags_weak(store):
    run_id = await store.start_run("http://127.0.0.1:3000/")
    result = await run_conference(run_id, store=store, cfg=fast_cfg(), llm=Fake())
    assert result.weak is True and result.ranked == []
    assert "weak_pile_flagged" in [e["kind"] for e in await store.events(run_id)]


@pytest.mark.anyio
async def test_confer_records_consensus_vs_lead(store):
    run_id = await seed_two(store)
    await run_conference(run_id, store=store, cfg=fast_cfg(), llm=full_llm())
    assert "consensus_reached" in [e["kind"] for e in await store.events(run_id)]

    run2 = await seed(store, report("injection", "insider", observed_evidence=["GET /x 200 backup.bak"]),
                      report("ssrf", "recon_maximalist", observed_evidence=["GET /y 200 backup.bak"]))
    llm = full_llm(prioritizer=flip_rounds("injection", "ssrf"), lead=favor_ij("injection"))
    await run_conference(run2, store=store, cfg=fast_cfg(round_cap=4), llm=llm)
    assert "lead_decided" in [e["kind"] for e in await store.events(run2)]


def _weak_llm():
    return Fake(clusterer=clusters_out(("x1", ["injection.insider"], "injection")),
                falsifier=rebuttal_out(),
                prioritizer=score("no", basis=["unrelated"], proposed=0.9, impact=0.8),
                planner=plan_out())


@pytest.mark.anyio
async def test_weak_pile_gate_default_does_not_deepen(store):
    run_id = await seed(store, report("injection", "insider", observed_evidence=["GET /x 200 nothing here"]))
    calls = {"n": 0}

    async def deepen(result):
        calls["n"] += 1

    result = await run_conference(run_id, store=store, cfg=fast_cfg(), llm=_weak_llm(), deepen=deepen)
    assert result.weak is True and calls["n"] == 0            # default gate returns False -> no pivot


@pytest.mark.anyio
async def test_deepen_runs_once_only_on_human_yes(store):
    run_id = await seed(store, report("injection", "insider", observed_evidence=["GET /x 200 nothing here"]))
    calls = {"n": 0}

    async def deepen(result):
        calls["n"] += 1

    async def yes(result):
        return True

    result = await run_conference(run_id, store=store, cfg=fast_cfg(), llm=_weak_llm(), on_weak_pile=yes, deepen=deepen)
    assert result.weak is True and calls["n"] == 1           # exactly one deepen, never a loop


@pytest.mark.parametrize("weak, ranked, code", [(False, True, 0), (True, True, 1), (True, False, 1)])
def test_cli_confer_exit_codes(tmp_path, monkeypatch, capsys, weak, ranked, code):
    monkeypatch.setenv("BUGGINBABY_DATA", str(tmp_path))

    async def mkrun():
        async with await Store.open(tmp_path) as s:
            rid = await s.start_run("http://127.0.0.1:3000/")
            await s.event(rid, "run_started", "swarm")
            return rid
    rid = asyncio.run(mkrun())

    from bugginbaby.conference import ConferenceResult, EvidenceJudgment as EJ  # noqa: N814
    items = [RankedItem(cluster_id="c1", judgment=EJ(support="yes", rebuttal_answer="a",
             what_would_make_it_real="b", basis=["e"]), likelihood=0.8, proposed_likelihood=0.8,
             impact=0.6, learning_value=0.2, reasoning="r")] if ranked else []

    async def fake_run(run_id, *, store, **k):
        return ConferenceResult(run_id=run_id, ranked=items, plans=[], how="consensus", weak=weak, transcript_len=1)
    monkeypatch.setattr(confmod, "run_conference", fake_run)
    assert cli.main(["confer", rid]) == code


def test_cli_confer_unknown_run(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("BUGGINBABY_DATA", str(tmp_path))
    assert cli.main(["confer", "nonexistent-run"]) == 2


def test_conference_has_no_network_imports():
    """Gate 5: the Conference opens no network path; a rogue httpx in conference.py is caught."""
    from tests.test_labclient import PKG, _violations_src
    src = (PKG / "conference.py").read_text(encoding="utf-8")
    assert _violations_src("conference.py", src) == []
    assert _violations_src("conference.py", "import httpx") == ["bugginbaby/conference.py imports httpx"]


# =================================================================================
# Review fix pass — merge floor (#1), re-run safety (#2), id mis-map (#3)
# =================================================================================
from bugginbaby.conference import _merge, _resolve_ids  # noqa: E402


def _ranking_one(cid, support, likelihood, leaning):
    j = EvidenceJudgment(support=support, rebuttal_answer="a", what_would_make_it_real="b", basis=["e"])
    it = RankedItem(cluster_id=cid, judgment=j, likelihood=likelihood, proposed_likelihood=0.9,
                    impact=0.8, learning_value=0.2, reasoning="r")
    return Ranking(items=[it], leaning=leaning, reasoning="r")


def test_merge_floors_disagreed_support_no():
    """#1 (Critical): a support='no' from one prioritizer floors the MERGED likelihood below 0.15,
    even when the other prioritizers rubber-stamp 'yes' — convergence cannot resurrect it through
    averaging. The shown verdict and the number agree."""
    merged = _merge([_ranking_one("c1", "no", 0.15, "conservative"),
                     _ranking_one("c1", "yes", 0.80, "impact-first"),
                     _ranking_one("c1", "yes", 0.80, "breadth-first")])
    it = merged.items[0]
    assert it.judgment.support == "no" and it.likelihood <= 0.15


def test_merge_unanimous_yes_keeps_high_band():
    merged = _merge([_ranking_one("c1", "yes", 0.80, "conservative"),
                     _ranking_one("c1", "yes", 0.70, "impact-first")])
    assert merged.items[0].judgment.support == "yes" and merged.items[0].likelihood >= 0.60


def test_resolve_rejects_duplicate_cluster_coverage():
    """#3 (Important): a duplicate of an already-resolved cluster (omitting a same-vuln-class
    sibling) is rejected, not silently force-mapped to the sibling."""
    class IO:
        def __init__(self, cid):
            self.cluster_id = cid
    assert _resolve_ids([IO("injection"), IO("injection")], {"injection", "injection_2"}) is None


def test_resolve_keeps_norm_colliding_ids_distinct():
    """L5 (collision-safe): two distinct cluster ids that canonicalize to the same normalized form
    (they differ only by a separator — 'a_b' vs 'ab') must each resolve to THEMSELVES when the model
    uses the exact ids, never be conflated into one or wrongly reject the whole round. Fails closed:
    distinct stays distinct."""
    class IO:
        def __init__(self, cid):
            self.cluster_id = cid
    resolved = _resolve_ids([IO("a_b"), IO("ab")], {"a_b", "ab"})
    assert resolved is not None
    assert resolved["a_b"].cluster_id == "a_b"
    assert resolved["ab"].cluster_id == "ab"


# --- degenerate-space robustness (single-cluster headline + fail-closed locks) ----

class _IO:
    def __init__(self, cid):
        self.cluster_id = cid


def test_resolve_single_cluster_overcoverage_takes_first():
    """HEADLINE: a LONE cluster whose ranking carries one item per member finding (over-coverage) is
    unambiguous — there is no sibling to have omitted — so it resolves to that cluster (first item),
    never None. Today this returns None and the conference crashes/retries to death."""
    r = _resolve_ids([_IO("c1"), _IO("c1"), _IO("c1")], {"c1"})
    assert r is not None and set(r) == {"c1"}
    assert r["c1"].cluster_id == "c1"


def test_resolve_single_cluster_drifted_id_resolves():
    """A lone cluster still tolerates id drift (case/separator), via norm or token overlap."""
    r = _resolve_ids([_IO("Broken-Access-Control")], {"broken_access_control"})
    assert r is not None and set(r) == {"broken_access_control"}


def test_resolve_single_cluster_unreferenced_is_none():
    """Fail-closed: a lone cluster the ranking never references at all resolves to None (retry/close),
    never force-maps an unrelated item onto it."""
    assert _resolve_ids([_IO("totally_unrelated_topic")], {"broken_access_control"}) is None


def test_resolve_under_coverage_is_none():
    """Fail-closed: fewer distinct clusters covered than exist -> None (round rejected), never partial."""
    assert _resolve_ids([_IO("c1")], {"c1", "c2"}) is None


def test_resolve_empty_items_is_none():
    """Fail-closed: malformed/empty prioritizer output (no items) -> None, never a bogus ranking."""
    assert _resolve_ids([], {"c1"}) is None


@pytest.mark.anyio
async def test_confer_twice_is_safe(store):
    """#2 (Important): re-running confer on a run that already has a saved Conference report does
    not crash (load_findings skips it) and does not collide on the report primary key."""
    run_id = await seed_two(store)
    await run_conference(run_id, store=store, cfg=fast_cfg(), llm=full_llm())
    result2 = await run_conference(run_id, store=store, cfg=fast_cfg(), llm=full_llm())
    assert result2.ranked
    # findings reloaded on the second pass are only the two ideator reports, not the conference one
    from bugginbaby.conference import load_findings
    assert {f.report_id for f in await load_findings(store, run_id)} == {"injection.insider", "ssrf.recon_maximalist"}


@pytest.mark.anyio
async def test_cluster_evidence_is_deduped():
    """L4: two members citing the same evidence line must not duplicate it in the merged cluster evidence
    (order preserved)."""
    findings = [finding("broken_access_control", "insider", evidence=("E1", "shared")),
                finding("broken_access_control", "recon_maximalist", evidence=("shared", "E2"))]
    llm = Fake(clusterer=clusters_out(("c1", ["broken_access_control.insider",
                                              "broken_access_control.recon_maximalist"], "broken_access_control")))
    clusters = await cluster_findings(findings, llm=llm)
    assert clusters[0].evidence == ["E1", "shared", "E2"]


# --- #5: scorer floor + planner skip -- fail-closed on LLMError (authorized together-session 2026-12-23) ---
# Mirrors test_falsify_degrades_to_maximal_doubt_on_llmerror_not_crash: a scorer/planner LLMError must NOT
# crash the conference. The scorer FLOORS that cluster (lowest verdict, zero score -> cannot be prioritized
# or confirmed); the planner SKIPS it (a coverage gap, never a false-confirm).


@pytest.mark.anyio
async def test_prioritizer_degrades_to_floor_on_llmerror_not_crash():
    from bugginbaby.llm import LLMError

    def boom(role, system, user, schema):
        raise LLMError("prioritizer wedged")

    ranking = await prioritize([cluster(cid="c1")], [], "conservative", llm=boom)
    assert len(ranking.items) == 1 and ranking.items[0].cluster_id == "c1"
    assert ranking.items[0].judgment.support == "no" and ranking.items[0].score == 0.0


def test_floored_scorer_item_ranks_below_real_and_flags_weak():
    from bugginbaby.conference import _floored_item
    floored = _floored_item(cluster(cid="c1"))
    assert floored.score == 0.0 and floored.judgment.support == "no"
    real = ranked_item("c2", 0.8, 0.7)                                    # a genuine scored item
    assert floored.score < real.score                                     # a floored item sorts below a real one
    res = assemble("run", ranking_of(floored), [], "consensus", CFG, 5)   # all-floored ranking
    assert res.weak is True


@pytest.mark.anyio
async def test_planner_skips_cluster_on_llmerror_not_crash():
    from bugginbaby.llm import LLMError

    def planner_cb(user):
        if "c1" in user:
            raise LLMError("planner wedged")
        return {"title": "t", "steps": ["s"], "attack_pair_structure": "single",
                "preconditions": ["p"], "success_signal": "GET /x -> 200"}

    plans = await plan_clusters([cluster(cid="c1"), cluster(cid="c2")], llm=Fake(planner=planner_cb))
    assert [p.cluster_id for p in plans] == ["c2"]                        # c1 skipped (no plan), c2 planned, no crash
