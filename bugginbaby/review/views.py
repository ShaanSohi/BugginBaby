"""View-shaping for the Review UI — pure functions from raw store data to display models.

These produce the exact JSON shapes the (held) FastAPI server will return, so the frontend can
be built tonight against fixtures dumped from here. No I/O, no network, no fastapi.
"""
from collections import Counter, defaultdict

# --- report classification ------------------------------------------------------
# A run holds three report kinds: ideator findings (carry a vuln_class + persona), the one
# Conference report (carries a transcript / ranked list), and attack reports (agent "attack.*").


def split_reports(reports: list[dict]) -> tuple[list[dict], dict | None, list[dict]]:
    findings, conference, attacks = [], None, []
    for r in reports:
        agent = r.get("agent", "")
        if agent.startswith("attack.") or r.get("model") == "attack" or "outcome" in r:
            attacks.append(r)
        elif "transcript" in r or r.get("model") == "conference" or "ranked" in r:
            conference = r
        elif r.get("vuln_class"):
            findings.append(r)
    return findings, conference, attacks


# --- phase + label vocabulary ---------------------------------------------------
_PHASE = {
    "run_started": "recon", "governor_decision": "recon", "recon_complete": "recon", "report_saved": "recon",
    "conference_started": "conference", "cluster_formed": "conference", "rebuttal_posted": "conference",
    "ranking_posted": "conference", "conference_round": "conference", "consensus_reached": "conference",
    "lead_decided": "conference", "weak_pile_flagged": "conference", "plan_developed": "conference",
    "deepen_started": "conference", "deepen_finished": "conference", "conference_finished": "conference",
    "attack_started": "attack", "step_executed": "attack", "request_refused": "attack",
    "confirmed": "attack", "refuted": "attack", "inconclusive": "attack", "run_finished": "attack",
}
# low-level telemetry: kept out of the reasoning replay, surfaced in Analysis instead
_TELEMETRY = {"llm_call", "llm_error", "http_request"}
_VERDICT = {"confirmed", "refuted", "inconclusive"}

_TITLE = {
    "run_started": "Run started", "governor_decision": "Governor decision", "recon_complete": "Recon complete",
    "report_saved": "Finding recorded", "conference_started": "Conference convened",
    "cluster_formed": "Cluster formed", "rebuttal_posted": "Falsifier rebuttal", "ranking_posted": "Prioritizer judged",
    "conference_round": "Round aggregate", "consensus_reached": "Consensus reached", "lead_decided": "Lead decided",
    "weak_pile_flagged": "Weak pile flagged", "plan_developed": "Plan developed",
    "deepen_started": "Deepen started", "deepen_finished": "Deepen finished",  # match _PHASE
    "conference_finished": "Conference finished", "attack_started": "Attack started", "step_executed": "Request",
    "request_refused": "Request refused", "confirmed": "Confirmed", "refuted": "Refuted",
    "inconclusive": "Inconclusive", "run_finished": "Run finished",
}


def _frame(ev: dict, findings_by_agent: dict, attacks_by_cluster: dict, rank_reasoning: dict) -> dict:
    kind, p = ev["kind"], ev.get("payload") or {}
    phase = _PHASE.get(kind, "conference")
    title = _TITLE.get(kind, kind.replace("_", " ").capitalize())
    summary, reasoning, data = "", "", {}

    if kind == "report_saved":
        f = findings_by_agent.get(ev.get("agent", ""))
        if f:
            title = f"Finding · {f.get('vuln_class', '')}"
            summary = f.get("hypothesis", "")
            reasoning = f.get("reasoning", "")
            data = {"persona": f.get("persona"), "confidence": f.get("confidence"),
                    "evidence": f.get("observed_evidence", []), "endpoints": f.get("affected_endpoints", [])}
    elif kind == "cluster_formed":
        summary = p.get("hypothesis", "")
        data = {"cluster_id": p.get("cluster_id"), "members": p.get("members"), "personas": p.get("personas")}
    elif kind == "rebuttal_posted":
        summary = f"against {p.get('cluster_id', '')}"
        reasoning = p.get("strongest_counter", "")
        data = {"cluster_id": p.get("cluster_id")}
    elif kind == "ranking_posted":
        lean = p.get("leaning", "")
        title = f"Prioritizer · {lean}" if lean else title
        summary = f"round {p.get('round', '?')}"
        reasoning = rank_reasoning.get((p.get("round"), lean), "")  # the actual judgment, from the transcript
        data = {k: v for k, v in p.items() if k not in ("round", "leaning")}
    elif kind == "conference_round":
        summary = f"round {p.get('round', '?')} top: {', '.join(p.get('aggregate_top', []) or [])}"
        data = p
    elif kind in ("consensus_reached", "lead_decided"):
        summary = "top: " + ", ".join(p.get("top", []) or [])
        data = p
    elif kind == "plan_developed":
        summary = p.get("title", "")
        data = {"cluster_id": p.get("cluster_id")}
    elif kind == "weak_pile_flagged":
        summary = f"best score {p.get('best', 0):.2f}; areas: {', '.join(p.get('suggested_areas', []) or [])}"
        data = p
    elif kind == "step_executed":
        title = f"{p.get('method', 'GET')} {_path(p.get('url', ''))}"
        summary = f"→ {p.get('status', '—')}"
        data = {"url": p.get("url"), "status": p.get("status"), "snippet": p.get("snippet")}
    elif kind == "request_refused":
        summary = p.get("reason", "")
        data = {"method": p.get("method"), "url": p.get("url")}
    elif kind in _VERDICT:
        grade = p.get("impact_grade")
        summary = f"impact {grade}" if grade else ""
        reasoning = p.get("reason", "")
        a = attacks_by_cluster.get(p.get("cluster_id", ""))
        data = {"cluster_id": p.get("cluster_id"), "impact_grade": grade,
                "evidence": (a or {}).get("evidence", []), "telemetry": (a or {}).get("telemetry", {})}
    elif kind == "governor_decision":
        summary = p.get("mode", "") or p.get("decision", "")
        data = p
    else:
        summary = ", ".join(f"{k}={v}" for k, v in list(p.items())[:3])
        data = p
    return {"seq": ev["id"], "ts": ev.get("ts"), "phase": phase, "kind": kind, "agent": ev.get("agent", ""),
            "title": title, "summary": summary, "reasoning": reasoning, "data": data}


def _path(url: str) -> str:
    if "://" not in url:
        return url
    rest = url.split("://", 1)[1]
    return "/" + rest.split("/", 1)[1] if "/" in rest else "/"


def replay(events: list[dict], reports: list[dict]) -> dict:
    """The centerpiece: ordered frames off the event stream, telemetry filtered out, each frame
    enriched with the reasoning/data of the moment it records."""
    findings, conf, attacks = split_reports(reports)
    by_agent = {f.get("agent", ""): f for f in findings}
    by_cluster = {a.get("agent", "").split("attack.", 1)[-1]: a for a in attacks}
    # each prioritizer's judgment lives in the transcript; key it by (round, leaning) to enrich the ranking frames
    rank_reasoning = {(e.get("round"), (e.get("role") or "").split(":")[-1]): e.get("reasoning", "")
                      for e in (conf or {}).get("transcript", []) if e.get("kind") == "ranking"}
    frames = [_frame(ev, by_agent, by_cluster, rank_reasoning) for ev in events if ev["kind"] not in _TELEMETRY]
    phases = [p for p in ("recon", "conference", "attack") if any(f["phase"] == p for f in frames)]
    return {"steps": frames, "phases": phases, "count": len(frames)}


def run_overview(run: dict, events: list[dict], reports: list[dict]) -> dict:
    findings, conf, attacks = split_reports(reports)
    verdicts = Counter(a.get("outcome") for a in attacks if a.get("outcome"))
    ranked = (conf or {}).get("ranked", [])
    return {
        "run_id": run.get("run_id"), "target": run.get("target"),
        "started_at": run.get("started_at"), "finished_at": run.get("finished_at"),
        "status": run.get("status") or ("finished" if run.get("finished_at") else "running"),
        "counts": {"findings": len(findings), "clusters": len(ranked),
                   "plans": len((conf or {}).get("plans", [])), "attacks": len(attacks)},
        "verdicts": {"confirmed": verdicts.get("confirmed", 0), "refuted": verdicts.get("refuted", 0),
                     "inconclusive": verdicts.get("inconclusive", 0)},
        "how": (conf or {}).get("how"), "weak": (conf or {}).get("weak"),
        "events": len(events),
    }


def findings_board(reports: list[dict]) -> dict:
    """Clusters with their evidence judgment and likelihood×impact, joined to the attack outcome."""
    _findings, conf, attacks = split_reports(reports)
    outcome_by_cluster = {a.get("agent", "").split("attack.", 1)[-1]:
                          {"outcome": a.get("outcome"), "impact_grade": a.get("impact_grade")} for a in attacks}
    rows = []
    for it in (conf or {}).get("ranked", []):
        j = it.get("judgment", {})
        cid = it.get("cluster_id")
        o = outcome_by_cluster.get(cid, {})
        like, imp = it.get("likelihood", 0), it.get("impact", 0)
        rows.append({
            "cluster_id": cid, "support": j.get("support"), "likelihood": like, "impact": imp,
            "score": round(like * imp, 3), "learning_value": it.get("learning_value"),
            "basis": j.get("basis", []), "rebuttal_answer": j.get("rebuttal_answer"),
            "what_would_make_it_real": j.get("what_would_make_it_real"), "reasoning": it.get("reasoning"),
            "outcome": o.get("outcome"), "impact_grade": o.get("impact_grade"),
        })
    rows.sort(key=lambda r: r["score"], reverse=True)
    return {"clusters": rows, "how": (conf or {}).get("how"), "weak": (conf or {}).get("weak")}


def transcript(reports: list[dict]) -> dict:
    """The Conference deliberation, grouped by round for a readable replay of the thinking."""
    _f, conf, _a = split_reports(reports)
    by_round: dict = defaultdict(list)
    for e in (conf or {}).get("transcript", []):
        by_round[e.get("round", 0)].append({
            "role": e.get("role"), "kind": e.get("kind"), "reasoning": e.get("reasoning", ""),
            "extra": {k: v for k, v in e.items() if k not in ("round", "role", "kind", "reasoning")}})
    rounds = [{"round": r, "entries": by_round[r]} for r in sorted(by_round)]
    return {"how": (conf or {}).get("how"), "weak": (conf or {}).get("weak"), "rounds": rounds}


def attacks_log(reports: list[dict]) -> dict:
    """The attack pair's execution: target-space request/response, verdict, evidence, telemetry."""
    _f, _c, attacks = split_reports(reports)
    out = []
    for a in attacks:
        out.append({
            "cluster_id": a.get("agent", "").split("attack.", 1)[-1], "outcome": a.get("outcome"),
            "impact_grade": a.get("impact_grade"), "success_signal": a.get("success_signal"),
            "reason": a.get("reason") or a.get("reasoning"), "telemetry": a.get("telemetry", {}),
            "evidence": a.get("evidence", []), "requests": a.get("requests") or len(a.get("evidence", [])),
        })
    return {"attacks": out}


def analysis(events: list[dict], reports: list[dict]) -> dict:
    """Run-level technical analysis: phase timing, model throughput, request statistics."""
    phase_count = Counter(_PHASE.get(e["kind"], "other") for e in events)
    llm = [e for e in events if e["kind"] == "llm_call"]
    llm_ms = [float((e.get("payload") or {}).get("latency_ms", 0) or 0) for e in llm]
    by_role = defaultdict(lambda: {"calls": 0, "ms": 0.0})
    for e in llm:
        role = (e.get("payload") or {}).get("role", e.get("agent", "?"))
        by_role[role]["calls"] += 1
        by_role[role]["ms"] += float((e.get("payload") or {}).get("latency_ms", 0) or 0)
    reqs = [e for e in events if e["kind"] in ("step_executed", "http_request")]
    statuses = Counter((e.get("payload") or {}).get("status") for e in reqs if (e.get("payload") or {}).get("status"))
    _f, _c, attacks = split_reports(reports)
    attack_ms = sum(float((a.get("telemetry") or {}).get("total_ms", 0) or 0) for a in attacks)
    dur = _span_ms(events)
    return {
        "duration_ms": dur, "event_count": len(events),
        "phases": {k: phase_count.get(k, 0) for k in ("recon", "conference", "attack")},
        "llm": {"calls": len(llm), "total_ms": round(sum(llm_ms), 1),
                "mean_ms": round(sum(llm_ms) / len(llm), 1) if llm else 0,
                "by_role": {k: {"calls": v["calls"], "ms": round(v["ms"], 1)} for k, v in sorted(by_role.items())}},
        "requests": {"count": len(reqs), "attack_ms": round(attack_ms, 1),
                     "statuses": {str(k): v for k, v in sorted(statuses.items())}},
    }


def _span_ms(events: list[dict]) -> float | None:
    ts = [e.get("ts") for e in events if e.get("ts")]
    if len(ts) < 2:
        return None
    from datetime import datetime
    try:
        a, b = datetime.fromisoformat(ts[0]), datetime.fromisoformat(ts[-1])
        return round((b - a).total_seconds() * 1000, 1)
    except (ValueError, TypeError):   # unparseable string OR a non-string ts: degrade to None, never 500
        return None
