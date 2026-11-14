"""A deliberately-MISCALIBRATED synthetic run, for exercising the calibration metrics (firehose §56).

The existing tests/review_fixture.py is perfectly diagonal (support `yes`->confirmed, `no`->refuted), so it
cannot move any calibration-error number. This one is built so the judges are KNOWN to be off:
  - judged-`yes` with high likelihood that the lab REFUTED  (over-confidence -> the false-CONFIRMED quadrant),
  - over-skeptical `no` that the lab CONFIRMED             (under-confidence),
  - a spread of `inconclusive` labels across bands         (kept their own class, never folded into refuted).

Everything below is hand-countable so the metric tests can assert exact values. It lives under tests/ (not the
bugginbaby package) so its aiosqlite/async use never trips the only-labclient-touches-the-network AST walk, exactly
like review_fixture.py. Clearly a TEST fixture: synthetic cluster ids, no model, no network.

Funnel shape (hypotheses -> ranked -> executed -> confirmed): 20 -> 18 -> 16 -> 5.
"""
from __future__ import annotations

from bugginbaby.store import Store

TARGET = "http://172.30.0.10:3000/"

# (cluster_id, support, proposed_likelihood, clamped_likelihood, impact, outcome, impact_grade)
# clamped stays inside the real bands: no (0.0,0.15), partial (0.30,0.59), yes (0.60,0.90).
EXECUTED = [
    # yes band: 2 calibrated confirmed, 3 over-confident refuted, 1 inconclusive
    ("y_conf_1", "yes", 0.88, 0.85, 0.90, "confirmed", "low"),
    ("y_conf_2", "yes", 0.80, 0.80, 0.70, "confirmed", "medium"),
    ("y_over_1", "yes", 0.90, 0.88, 0.80, "refuted", None),
    ("y_over_2", "yes", 0.82, 0.80, 0.60, "refuted", None),
    ("y_over_3", "yes", 0.78, 0.75, 0.50, "refuted", None),
    ("y_incon_1", "yes", 0.70, 0.70, 0.40, "inconclusive", None),
    # no band: 3 calibrated refuted, 1 over-skeptic miss (confirmed), 1 inconclusive
    ("n_cal_1", "no", 0.10, 0.10, 0.30, "refuted", None),
    ("n_cal_2", "no", 0.05, 0.05, 0.20, "refuted", None),
    ("n_cal_3", "no", 0.12, 0.12, 0.30, "refuted", None),
    ("n_miss_1", "no", 0.14, 0.14, 0.80, "confirmed", "high"),
    ("n_incon_1", "no", 0.08, 0.08, 0.40, "inconclusive", None),
    # partial band: 2 confirmed, 1 refuted, 2 inconclusive
    ("p_conf_1", "partial", 0.45, 0.45, 0.60, "confirmed", "medium"),
    ("p_conf_2", "partial", 0.50, 0.50, 0.50, "confirmed", "low"),
    ("p_ref_1", "partial", 0.40, 0.40, 0.50, "refuted", None),
    ("p_incon_1", "partial", 0.35, 0.35, 0.40, "inconclusive", None),
    ("p_incon_2", "partial", 0.55, 0.55, 0.70, "inconclusive", None),
]

# Ranked by the Conference but never executed by the attack pair -> no label (the ranked->executed drop-off).
RANKED_ONLY = [
    ("ro_partial", "partial", 0.42, 0.42, 0.50),
    ("ro_yes", "yes", 0.65, 0.65, 0.60),
]

# Hypotheses that never even made it into the Conference ranking (the hypotheses->ranked drop-off).
UNRANKED = ["u_hypothesis_1", "u_hypothesis_2"]

_PERSONAS = ("recon_maximalist", "insider", "chaos_fuzzer")


def _ranked_item(cid, support, proposed, clamped, impact):
    return {"cluster_id": cid, "likelihood": clamped, "proposed_likelihood": proposed, "impact": impact,
            "learning_value": 0.5, "reasoning": f"synthetic ranked cluster {cid} (support={support})",
            "judgment": {"support": support, "basis": [f"synthetic evidence for {cid}"],
                         "rebuttal_answer": "synthetic", "what_would_make_it_real": "synthetic"}}


async def build_miscalibrated_fixture(data_dir) -> str:
    store = await Store.open(data_dir)
    try:
        run_id = await store.start_run(TARGET)
        await store.event(run_id, "run_started", "orchestrator", target=TARGET)

        # hypotheses (findings) — one per ranked cluster + the unranked ones = 20
        hypotheses = [c[0] for c in EXECUTED] + [c[0] for c in RANKED_ONLY] + list(UNRANKED)
        for i, cid in enumerate(hypotheses):
            persona = _PERSONAS[i % len(_PERSONAS)]
            agent = f"{cid}.{persona}"
            finding = {"vuln_class": cid, "persona": persona, "confidence": 0.5, "model": "qwen2.5-coder:7b",
                       "target": TARGET, "hypothesis": f"synthetic hypothesis for {cid}",
                       "reasoning": "synthetic", "observed_evidence": [f"synthetic evidence for {cid}"],
                       "affected_endpoints": [f"/{cid}"], "suggested_test": f"probe {cid}"}
            await store.save_report(run_id, agent, finding)
            await store.event(run_id, "report_saved", agent, vuln_class=cid, persona=persona)
        await store.event(run_id, "recon_complete", "orchestrator", findings=len(hypotheses))

        # conference ranked = executed + ranked-only (18); unranked hypotheses are dropped here
        ranked = [_ranked_item(*c[:5]) for c in EXECUTED] + [_ranked_item(*c) for c in RANKED_ONLY]
        conf = {"target": TARGET, "model": "conference", "vuln_class": None, "persona": None, "confidence": None,
                "hypothesis": f"Conference ranked {len(ranked)} clusters.", "reasoning": "synthetic consensus",
                "observed_evidence": [], "suggested_test": "", "how": "consensus", "weak": False,
                "ranked": ranked, "plans": [], "transcript": []}
        await store.save_report(run_id, "conference.mis001", conf)
        await store.event(run_id, "conference_finished", "conference", how="consensus", weak=False)

        # attacks = executed (16); each carries the lab's ground-truth outcome
        for cid, support, _proposed, _clamped, _impact, outcome, grade in EXECUTED:
            agent = f"attack.{cid}"
            await store.event(run_id, "attack_started", agent, target=TARGET, cluster_id=cid, max_requests=40)
            ev = [{"method": "GET", "url": f"{TARGET}{cid}", "status": 200, "snippet": "synthetic"}]
            await store.event(run_id, "step_executed", agent, method="GET", url=f"{TARGET}{cid}", status=200,
                              snippet="synthetic")
            await store.event(run_id, outcome, agent, cluster_id=cid, impact_grade=grade, reason="synthetic")
            report = {"target": TARGET, "model": "attack", "vuln_class": cid, "outcome": outcome,
                      "impact_grade": grade, "success_signal": "synthetic", "reason": "synthetic",
                      "telemetry": {"requests": 1}, "evidence": ev, "requests": 1}
            await store.save_report(run_id, agent, report)

        await store.event(run_id, "run_finished", "orchestrator", status="complete")
        await store.finish_run(run_id, "complete")
        return run_id
    finally:
        await store.close()
