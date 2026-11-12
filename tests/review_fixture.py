"""Builds a complete synthetic run in a real Store, for the Review UI tests and frontend fixtures.

Lives under tests/ (not the bugginbaby package) so its async/aiosqlite use never touches the
only-labclient-touches-the-network structural walk. Deterministic: no model, no network — it
writes findings, a Conference report (with transcript) and two attack reports + the event stream
directly, mirroring the shapes bugginbaby.store/conference/lab_executor persist.
"""
from __future__ import annotations

import asyncio
import json
import sys
from pathlib import Path

from bugginbaby.store import Store

TARGET = "http://172.30.0.10:3000/"

FINDINGS = [
    {"vuln_class": "security_misconfiguration", "persona": "recon_maximalist", "confidence": 0.85,
     "model": "qwen2.5-coder:7b", "target": TARGET,
     "hypothesis": "A browsable /ftp directory exposes backup artifacts to the public.",
     "reasoning": "robots.txt disallows /ftp but that is not access control; the listing and its .bak files "
                  "remain directly reachable, so the backups are effectively public.",
     "observed_evidence": ["/ftp is browsable and lists acquisitions.md, announcement_encrypted.md, coupons_2013.md.bak",
                           "robots.txt disallows /ftp but does not prevent direct access"],
     "affected_endpoints": ["/ftp"], "suggested_test": "fetch /ftp/coupons_2013.md.bak"},
    {"vuln_class": "broken_access_control", "persona": "insider", "confidence": 0.85, "model": "qwen2.5-coder:7b",
     "target": TARGET,
     "hypothesis": "An ordinary user can read other users' baskets by changing the id in the URL.",
     "reasoning": "several /api list endpoints return data without auth, so object ids are likely not scoped to the "
                  "caller — an IDOR on /api/baskets/{id} seems plausible.",
     "observed_evidence": ["/api/Products and /api/Challenges return lists without authentication"],
     "affected_endpoints": ["/api/baskets"], "suggested_test": "compare two users' baskets"},
    {"vuln_class": "injection", "persona": "chaos_fuzzer", "confidence": 0.6, "model": "qwen2.5-coder:7b",
     "target": TARGET, "hypothesis": "The product search may be SQL-injectable via the q parameter.",
     "reasoning": "the search reflects the query into what looks like a LIKE clause; a quote may break it.",
     "observed_evidence": ["/rest/products/search?q= reflects the term into the response"],
     "affected_endpoints": ["/rest/products/search"], "suggested_test": "q=')) UNION SELECT ..."},
]

# Conference ranked clusters (likelihood is the CLAMPED value: support no <=0.15, yes 0.60-0.90)
RANKED = [
    {"cluster_id": "security_misconfiguration", "likelihood": 0.80, "proposed_likelihood": 0.85, "impact": 0.90,
     "learning_value": 0.5, "reasoning": "the exposed backup files are a concrete, high-impact misconfiguration.",
     "judgment": {"support": "yes", "rebuttal_answer": "the .bak files are reachable without auth; this is not a "
                  "deliberate public API.", "what_would_make_it_real": "download coupons_2013.md.bak and show its contents",
                  "basis": ["/ftp is browsable and lists ... coupons_2013.md.bak"]}},
    {"cluster_id": "injection", "likelihood": 0.45, "proposed_likelihood": 0.6, "impact": 0.8, "learning_value": 0.7,
     "reasoning": "reflection suggests injectability but nothing yet shows query breakage.",
     "judgment": {"support": "partial", "rebuttal_answer": "reflection alone is not injection.",
                  "what_would_make_it_real": "a quote that produces a SQL error or altered result set",
                  "basis": ["/rest/products/search?q= reflects the term"]}},
    {"cluster_id": "broken_access_control", "likelihood": 0.15, "proposed_likelihood": 0.85, "impact": 0.70,
     "learning_value": 0.4, "reasoning": "the evidence shows public list endpoints, not cross-user object access.",
     "judgment": {"support": "no", "rebuttal_answer": "public lists do not demonstrate another user's private object.",
                  "what_would_make_it_real": "retrieve user B's basket while authenticated as user A",
                  "basis": ["/api/Products returns a list without authentication"]}},
]

PLANS = [
    {"cluster_id": "security_misconfiguration", "title": "Download the exposed backup", "steps": [
        "GET /ftp to confirm the listing", "GET /ftp/coupons_2013.md.bak", "confirm the body is a real backup"],
     "attack_pair_structure": "driver fetches, reviewer confirms the artifact",
     "preconditions": ["/ftp reachable"], "success_signal": "the .bak response is 200 and contains backup content"},
    {"cluster_id": "broken_access_control", "title": "Attempt cross-user basket read", "steps": [
        "GET /api/baskets/{a}", "GET /api/baskets/{b}", "compare: do they differ and belong to different users?"],
     "attack_pair_structure": "driver enumerates ids, reviewer checks cross-user differential",
     "preconditions": ["two basket ids"], "success_signal": "user A's token returns user B's basket with different contents"},
]

TRANSCRIPT = [
    {"round": 0, "role": "falsifier", "kind": "rebuttal", "cluster_id": "security_misconfiguration",
     "reasoning": "Could the /ftp listing be an intended public mirror? The .bak extension and confidential names argue no."},
    {"round": 0, "role": "falsifier", "kind": "rebuttal", "cluster_id": "broken_access_control",
     "reasoning": "The evidence is public list endpoints; it does not show one user reading another's private object."},
    {"round": 0, "role": "falsifier", "kind": "rebuttal", "cluster_id": "injection",
     "reasoning": "Reflection of the search term is not injection; a breaking payload is needed."},
    {"round": 1, "role": "prioritizer:conservative", "kind": "ranking",
     "reasoning": "security_misconfiguration is supported by the exposed .bak; broken_access_control is not supported; "
                  "injection is partial."},
    {"round": 1, "role": "prioritizer:impact-first", "kind": "ranking",
     "reasoning": "misconfig has the clearest impact (leaked backups); IDOR unproven; injection high-impact-if-real."},
    {"round": 1, "role": "prioritizer:breadth-first", "kind": "ranking",
     "reasoning": "agree misconfig leads; IDOR evidence is just public lists; injection partial."},
    {"round": 2, "role": "prioritizer:conservative", "kind": "ranking", "reasoning": "unchanged: misconfig, injection, then IDOR floored."},
    {"round": 2, "role": "prioritizer:impact-first", "kind": "ranking", "reasoning": "unchanged ordering."},
    {"round": 2, "role": "prioritizer:breadth-first", "kind": "ranking", "reasoning": "unchanged ordering; consensus."},
]

ATTACKS = [
    {"cluster_id": "security_misconfiguration", "outcome": "confirmed", "impact_grade": "low",
     "success_signal": "the .bak response is 200 and contains backup content",
     "reason": "reviewer confirmed (code-check uncorroborated) [low-confidence]",
     "telemetry": {"requests": 1, "total_ms": 142.0, "model_ms": 8800.0, "time_to_verdict_ms": 43378.0},
     "evidence": [{"method": "GET", "url": "http://172.30.0.10:3000/ftp/acquisitions.md", "status": 200,
                   "snippet": "# Planned Acquisitions\n\n> This document is confidential! Do not distribute!"}]},
    {"cluster_id": "broken_access_control", "outcome": "refuted", "impact_grade": None,
     "success_signal": "user A's token returns user B's basket with different contents",
     "reason": "reviewer refuted",
     "telemetry": {"requests": 4, "total_ms": 390.0, "model_ms": 21000.0, "time_to_verdict_ms": 61000.0},
     "evidence": [
         {"method": "GET", "url": "http://172.30.0.10:3000/api/baskets/12345", "status": 500, "snippet": "Error: Unexpected path"},
         {"method": "GET", "url": "http://172.30.0.10:3000/api/baskets/67890", "status": 500, "snippet": "Error: Unexpected path"},
         {"method": "GET", "url": "http://172.30.0.10:3000/api/baskets/12345", "status": 500, "snippet": "Error: Unexpected path"},
         {"method": "GET", "url": "http://172.30.0.10:3000/api/baskets/12345", "status": 500, "snippet": "Error: Unexpected path"}]},
]


async def build_fixture(data_dir) -> str:
    store = await Store.open(data_dir)
    try:
        run_id = await store.start_run(TARGET)
        await store.event(run_id, "run_started", "orchestrator", target=TARGET)
        await store.event(run_id, "governor_decision", "governor", mode="lab", target=TARGET)
        for f in FINDINGS:
            agent = f"{f['vuln_class']}.{f['persona']}"
            await store.event(run_id, "llm_call", agent, role="ideator", latency_ms=310000.0 / 1000 * 1000)
            await store.save_report(run_id, agent, f)
            await store.event(run_id, "report_saved", agent, vuln_class=f["vuln_class"], persona=f["persona"])
        await store.event(run_id, "recon_complete", "orchestrator", findings=len(FINDINGS))
        # conference
        await store.event(run_id, "conference_started", "conference")
        for cid in ("security_misconfiguration", "broken_access_control", "injection"):
            await store.event(run_id, "cluster_formed", "conference", cluster_id=cid, hypothesis=f"{cid} cluster",
                              members=[f"{cid}.x"], personas=["x"])
        for e in TRANSCRIPT:
            if e["kind"] == "rebuttal":
                await store.event(run_id, "rebuttal_posted", "falsifier", cluster_id=e["cluster_id"],
                                  strongest_counter=e["reasoning"])
            else:
                await store.event(run_id, "ranking_posted", e["role"].replace(":", "."), round=e["round"],
                                  leaning=e["role"].split(":")[-1])
        await store.event(run_id, "conference_round", "panel", round=2,
                          aggregate_top=["security_misconfiguration", "injection", "broken_access_control"])
        await store.event(run_id, "consensus_reached", "conference",
                          top=["security_misconfiguration", "injection", "broken_access_control"])
        for p in PLANS:
            await store.event(run_id, "plan_developed", "conference", cluster_id=p["cluster_id"], title=p["title"])
        conf = {"target": TARGET, "model": "conference", "vuln_class": None, "persona": None, "confidence": None,
                "hypothesis": "Conference ranked 3 clusters (consensus); weak=False.",
                "reasoning": "security_misconfiguration leads; broken_access_control floored.",
                "observed_evidence": [], "suggested_test": "; ".join(p["title"] for p in PLANS),
                "how": "consensus", "weak": False, "ranked": RANKED, "plans": PLANS, "transcript": TRANSCRIPT}
        await store.save_report(run_id, "conference.ab12cd", conf)
        await store.event(run_id, "conference_finished", "conference", how="consensus", weak=False, n_plans=len(PLANS))
        # attacks
        for a in ATTACKS:
            cid = a["cluster_id"]
            await store.event(run_id, "attack_started", f"attack.{cid}", target=TARGET, cluster_id=cid, max_requests=40)
            for ev in a["evidence"]:
                await store.event(run_id, "step_executed", f"attack.{cid}", method=ev["method"], url=ev["url"],
                                  status=ev["status"], snippet=ev["snippet"])
            await store.event(run_id, a["outcome"], f"attack.{cid}", cluster_id=cid, impact_grade=a["impact_grade"],
                              reason=a["reason"])
            report = {"target": TARGET, "model": "attack", "vuln_class": None, "outcome": a["outcome"],
                      "impact_grade": a["impact_grade"], "success_signal": a["success_signal"], "reason": a["reason"],
                      "telemetry": a["telemetry"], "evidence": a["evidence"], "requests": a["telemetry"]["requests"]}
            await store.save_report(run_id, f"attack.{cid}", report)
        await store.event(run_id, "run_finished", "orchestrator", status="complete")
        await store.finish_run(run_id, "complete")
        return run_id
    finally:
        await store.close()


async def build_minimal(data_dir) -> str:
    """An in-progress run: recon started with one finding, no Conference, no attacks yet.
    The UI must review this without crashing (empty states, not errors)."""
    store = await Store.open(data_dir)
    try:
        run_id = await store.start_run(TARGET)
        await store.event(run_id, "run_started", "orchestrator", target=TARGET)
        f = FINDINGS[0]
        agent = f"{f['vuln_class']}.{f['persona']}"
        await store.save_report(run_id, agent, f)
        await store.event(run_id, "report_saved", agent, vuln_class=f["vuln_class"], persona=f["persona"])
        return run_id
    finally:
        await store.close()


def _bundle_for(rd, run_id: str) -> dict:
    from bugginbaby.review import views
    run = rd.run(run_id)
    events, reports = rd.events(run_id), rd.reports(run_id)
    return {"overview": views.run_overview(run, events, reports), "replay": views.replay(events, reports),
            "findings": views.findings_board(reports), "transcript": views.transcript(reports),
            "attacks": views.attacks_log(reports), "analysis": views.analysis(events, reports)}


def dump_frontend_fixtures(out_dir: Path) -> None:
    """Build fixtures and write the multi-run index the frontend loads: a run list + a per-run bundle
    each (the exact shape the held server will serve at /api/run/<id>). Includes the synthetic full run
    and, when present, the real data/ store's runs — so the run browser is exercised with >1 run."""
    import tempfile
    from bugginbaby.review.data import ReviewData

    tmp = Path(tempfile.mkdtemp())
    asyncio.run(build_fixture(tmp))
    runs, bundles, targets = [], {}, {}
    sources = [tmp]
    real = Path("data")
    if (real / "bugginbaby.db").exists():
        sources.append(real)
    for src in sources:
        with ReviewData(src) as rd:
            for t in rd.targets():
                targets[t["target"]] = t
                for r in rd.runs(t["target"]):
                    runs.append(r)
                    bundles[r["run_id"]] = _bundle_for(rd, r["run_id"])
    runs.sort(key=lambda r: r.get("started_at", ""), reverse=True)
    index = {"targets": sorted(targets.values(), key=lambda t: t.get("last_run_at", ""), reverse=True),
             "runs": runs, "bundles": bundles}
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "index.json").write_text(json.dumps(index, indent=2, default=str), encoding="utf-8")
    print(f"wrote {out_dir/'index.json'} ({len(runs)} run(s), {len(targets)} target(s))")


if __name__ == "__main__":
    dump_frontend_fixtures(Path(sys.argv[1]) if len(sys.argv) > 1 else
                           Path("bugginbaby/review/static/fixtures"))
