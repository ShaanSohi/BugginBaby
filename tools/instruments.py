"""Read-only measurement instruments over the persisted BugginBaby store (FH5 ⚡ 2A).

All functions are PURE READS of `data/bugginbaby.db` except `dry_run`, which additionally IMPORTS and CALLS the
confirm-bar functions (`_real_grounding_bodies`, `cites_real_evidence`, `_corroborate`, `adjudicate`) read-only to
replay a stored run's verdict OFFLINE — no lab, no models. Nothing here changes pipeline behavior or any bar primitive.

CLI: python -m tools.instruments <cmd> [run_id ...]   (cmd: aggregate|ratio|dryrun|utilization|postmortem)
"""
from __future__ import annotations

import argparse
import json
import re
import sqlite3
from dataclasses import dataclass

DB = "data/bugginbaby.db"
_GET_STATUS = re.compile(r"GET\s+(\S+)\s*->\s*(\d{3})", re.I)
# a sensitive 200 that is NOT a legitimately-public surface (mirrors recon's _PUBLIC_OK spirit, read-side only)
_PUBLIC_OK = re.compile(r"(^/$|/products|/api/Products|/rest/products|\.(js|css|png|jpe?g|svg|ico|woff2?|map)$)", re.I)


def _con(db: str = DB) -> sqlite3.Connection:
    c = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    c.row_factory = sqlite3.Row
    return c


def _jl(s):
    try:
        return json.loads(s) if s else {}
    except Exception:
        return {}


def _norm_path(url: str) -> str:
    return re.sub(r"^https?://[^/]+", "", url or "").split("?")[0].rstrip("/").lower() or "/"


def _terminals(c, run_id: str) -> list[dict]:
    """The terminal verdict events of a run (one per attacked cluster)."""
    return [{"kind": r["kind"], **_jl(r["payload"])}
            for r in c.execute("SELECT kind, payload FROM events WHERE run_id=? AND kind IN "
                               "('confirmed','inconclusive','refuted') ORDER BY id", (run_id,))]


def run_summary(c, run_id: str) -> dict:
    """Per-run roll-up used by the aggregates: terminal verdicts, corroboration flags, off-lab, requests."""
    terms = _terminals(c, run_id)
    http = [_jl(r["payload"]) for r in c.execute(
        "SELECT payload FROM events WHERE run_id=? AND kind='http_request'", (run_id,))]
    off_lab = sum(1 for p in http if "127.0.0.1" not in (p.get("endpoint") or p.get("target_url") or "")
                  and "172.30." not in (p.get("endpoint") or p.get("target_url") or ""))
    steps = c.execute("SELECT COUNT(*) n FROM events WHERE run_id=? AND kind='step_executed'", (run_id,)).fetchone()["n"]
    confirmed = [t for t in terms if t["kind"] == "confirmed"]
    return {
        "run_id": run_id,
        "clusters": len(terms),
        "confirmed": len(confirmed),
        "corroborated": sum(1 for t in confirmed if t.get("corroborated") is True),
        "grounding_only": sum(1 for t in confirmed if t.get("corroborated") is None),
        "inconclusive": sum(1 for t in terms if t["kind"] == "inconclusive"),
        "refuted": sum(1 for t in terms if t["kind"] == "refuted"),
        "requests": steps,
        "off_lab": off_lab,
    }


def _wilson(k: int, n: int) -> tuple[float, float]:
    try:
        from bugginbaby.trainer.calibrate import wilson
        return wilson(k, n)
    except Exception:  # keep the instrument usable even if the trainer import path moves
        if n == 0:
            return (0.0, 0.0)
        p = k / n
        return (max(0.0, p - 0.1), min(1.0, p + 0.1))


def aggregate_runs(c, run_ids: list[str]) -> dict:
    """5_004 + 5_057: confirm / inconclusive / corroborated rates across N runs, with a Wilson interval on the
    per-run confirm-rate, plus the corroborated-vs-grounding-only split and mean requests per run."""
    sums = [run_summary(c, r) for r in run_ids]
    n = len(sums)
    confirmed_runs = sum(1 for s in sums if s["confirmed"] > 0)
    total_confirms = sum(s["confirmed"] for s in sums)
    corroborated = sum(s["corroborated"] for s in sums)
    lo, hi = _wilson(confirmed_runs, n)
    return {
        "n_runs": n,
        "confirmed_runs": confirmed_runs,
        "confirm_rate": (confirmed_runs / n) if n else 0.0,
        "confirm_rate_wilson95": [round(lo, 3), round(hi, 3)],
        "inconclusive_runs": sum(1 for s in sums if s["confirmed"] == 0),
        "total_confirms": total_confirms,
        "corroborated_confirms": corroborated,
        "grounding_only_confirms": total_confirms - corroborated,
        "corroborated_ratio": (corroborated / total_confirms) if total_confirms else None,
        "mean_requests_per_run": round(sum(s["requests"] for s in sums) / n, 1) if n else 0.0,
        "off_lab_total": sum(s["off_lab"] for s in sums),
        "per_run": sums,
    }


def recon_real_200s(c, run_id: str) -> set[str]:
    """Sensitive (non-public) paths recon observed returning 200 — from the ideator findings' evidence lines.
    Excludes SPA-shell 200s (lines recon tagged 'shell'/that honest_evidence would not count)."""
    found: set[str] = set()
    for r in c.execute("SELECT body FROM reports WHERE run_id=?", (run_id,)):
        b = _jl(r["body"])
        if b.get("vuln_class") is None:
            continue
        for ln in (b.get("observed_evidence") or []):
            m = _GET_STATUS.search(ln)
            if m and m.group(2) == "200" and "shell" not in ln.lower() and not _PUBLIC_OK.search(m.group(1)):
                found.add(_norm_path(m.group(1)))
    return found


def utilization_gap(c, run_id: str) -> dict:
    """5_035: of the real-200 surfaces recon found, how many did the attack GET at all (first-touch) and how
    many productively (a non-repeat 200). The one number that says whether the driver uses what recon hands it."""
    real = recon_real_200s(c, run_id)
    steps = [_jl(r["payload"]) for r in c.execute(
        "SELECT payload FROM events WHERE run_id=? AND kind='step_executed' ORDER BY id", (run_id,))]
    attacked: set[str] = set()
    productive: set[str] = set()
    seen_counts: dict[str, int] = {}
    for s in steps:
        p = _norm_path(s.get("url", ""))
        seen_counts[p] = seen_counts.get(p, 0) + 1
        if p in real:
            attacked.add(p)
            if s.get("status") == 200 and seen_counts[p] == 1:
                productive.add(p)
    nreal = len(real)
    return {
        "run_id": run_id,
        "recon_real_200s": sorted(real),
        "attacked": sorted(attacked),
        "productive": sorted(productive),
        "first_touch_rate": (len(attacked) / nreal) if nreal else None,
        "productive_rate": (len(productive) / nreal) if nreal else None,
    }


@dataclass
class _Resp:
    """A minimal stand-in for LabResponse for offline replay — only the fields the bar functions read."""
    status: int | None
    body: str
    error: str | None = None


def dry_run(c, run_id: str) -> list[dict]:
    """5_063: replay each attacked cluster's captured responses through the CURRENT bar OFFLINE (no lab/models),
    reproducing the verdict deterministically — the clean, non-contaminating alternative to a live re-attack.
    Imports the bar functions read-only; does NOT modify them."""
    from bugginbaby.conference import cites_real_evidence
    from bugginbaby.lab_executor import _corroborate, _real_grounding_bodies
    from bugginbaby.recon import shell_signature
    from bugginbaby.verdict import adjudicate

    out = []
    for r in c.execute("SELECT agent, body FROM reports WHERE run_id=? AND agent LIKE 'attack.%' ORDER BY rowid",
                       (run_id,)):
        b = _jl(r["body"])
        signal = b.get("success_signal") or ""
        responses: list[_Resp] = []
        sent_sigs: list[tuple] = []
        basis: list[str] = []
        reviewer_confirmed = False
        for s in b.get("evidence", []):
            if s.get("refused") or s.get("duplicate"):
                continue
            st, url, body = s.get("status"), s.get("url", ""), (s.get("snippet") or "")
            responses.append(_Resp(st, body, s.get("error")))
            sent_sigs.append((url, shell_signature(body) if (st == 200 and body) else ("", ())))
            if s.get("reviewer_decision") == "confirmed":
                reviewer_confirmed = True
                basis = list(s.get("basis") or [])
        # replay the gate exactly as lab_executor.execute does it (current working-tree bar)
        replay = "no-confirmed-step"
        if reviewer_confirmed:
            corroborated = _corroborate(signal, responses)
            decision = "confirmed"
            if corroborated is None:
                bodies = _real_grounding_bodies(responses, sent_sigs)
                if not cites_real_evidence(basis, bodies):
                    decision = "inconclusive"
            if decision == "confirmed":
                outcome, grade, low = adjudicate("confirmed", b.get("impact_grade"), corroborated)
                replay = f"{outcome} (corroborated={corroborated}, low_confidence={low}, grade={grade})"
            else:
                replay = "inconclusive (ungrounded after exclusions)"
        out.append({"cluster": r["agent"], "stored_outcome": b.get("outcome"),
                    "replayed": replay, "success_signal": signal[:90]})
    return out


def confirm_postmortem(c, confirm_run_id: str, miss_run_ids: list[str]) -> dict:
    """5_028: contrast the transcript that DID confirm against the misses — what the confirming run reached that
    the misses did not (the worked example the next driver lever needs)."""
    def surfaces(rid):
        s = set()
        for r in c.execute("SELECT payload FROM events WHERE run_id=? AND kind='step_executed'", (rid,)):
            p = _jl(r["payload"])
            s.add((_norm_path(p.get("url", "")), p.get("status")))
        return s
    win = surfaces(confirm_run_id)
    miss = set().union(*(surfaces(m) for m in miss_run_ids)) if miss_run_ids else set()
    winner_terms = [t for t in _terminals(c, confirm_run_id) if t["kind"] == "confirmed"]
    return {
        "confirm_run": confirm_run_id,
        "confirm_reason": winner_terms[0].get("reason") if winner_terms else None,
        "surfaces_only_the_confirm_reached": sorted(f"{p} -> {st}" for p, st in (win - miss)),
        "surfaces_shared": len(win & miss),
        "miss_runs": miss_run_ids,
    }


# ---------------------------------------------------------------------------------------------------
# 2C — pure-read diagnostics (grounded in the baseline; no safeguard surface)
# ---------------------------------------------------------------------------------------------------

_TRANSITION = re.compile(r"\d{3}\s*(?:->|→|to)\s*\d{3}")
_SENTINEL = re.compile(r"sentinel\s*[=:]", re.I)
_DIFFERENTIAL = re.compile(r"differ|another user|other user|cross-user|user\s+b\b", re.I)


def inconclusive_reasons(c, run_id: str) -> dict:
    """5_006: classify a run's inconclusive verdicts by cause — gave_up_early (driver yielded),
    looped_to_cap (request cap), only_walls (every send a 401/403), or other."""
    steps = [_jl(r["payload"]) for r in c.execute(
        "SELECT payload FROM events WHERE run_id=? AND kind='step_executed' ORDER BY id", (run_id,))]
    only_walls = bool(steps) and all(s.get("status") in (401, 403) for s in steps)
    out = {"gave_up_early": 0, "looped_to_cap": 0, "only_walls": 0, "other": 0}
    for t in _terminals(c, run_id):
        if t["kind"] != "inconclusive":
            continue
        reason = (t.get("reason") or "").lower()
        if only_walls:
            out["only_walls"] += 1
        elif "yielded" in reason:
            out["gave_up_early"] += 1
        elif "cap reached" in reason or "cap" in reason:
            out["looped_to_cap"] += 1
        else:
            out["other"] += 1
    return {"run_id": run_id, **out}


def requests_to_first_real_200(c, run_id: str) -> dict:
    """5_020: how many attack requests until the driver first hit a real (recon-confirmed, non-public) 200 —
    a bar-independent measure of exploration efficiency. None if it never reached one."""
    real = recon_real_200s(c, run_id)
    steps = [_jl(r["payload"]) for r in c.execute(
        "SELECT payload FROM events WHERE run_id=? AND kind='step_executed' ORDER BY id", (run_id,))]
    for i, s in enumerate(steps, 1):
        if s.get("status") == 200 and _norm_path(s.get("url", "")) in real:
            return {"run_id": run_id, "requests_to_first_real_200": i, "path": _norm_path(s.get("url", ""))}
    return {"run_id": run_id, "requests_to_first_real_200": None, "total_requests": len(steps)}


def malformed_output_rate(c, run_id: str) -> dict:
    """5_023: per-role rate of malformed-model-output (llm_error) vs total llm calls — a 3B reliability signal."""
    calls: dict[str, int] = {}
    errs: dict[str, int] = {}
    for r in c.execute("SELECT agent FROM events WHERE run_id=? AND kind='llm_call'", (run_id,)):
        calls[r["agent"]] = calls.get(r["agent"], 0) + 1
    for r in c.execute("SELECT agent FROM events WHERE run_id=? AND kind='llm_error'", (run_id,)):
        errs[r["agent"]] = errs.get(r["agent"], 0) + 1
    roles = sorted(set(calls) | set(errs))
    return {"run_id": run_id, "total_calls": sum(calls.values()), "total_errors": sum(errs.values()),
            "by_role": {a: {"calls": calls.get(a, 0), "errors": errs.get(a, 0)} for a in roles}}


def recon_stability(c, run_ids: list[str]) -> dict:
    """5_005: cross-run stability of recon's real-200 surface set (mean pairwise Jaccard). 1.0 = recon is
    deterministic across runs; lower = run-to-run drift (e.g. the /metrics api_path flakiness)."""
    sets = [recon_real_200s(c, r) for r in run_ids]
    pairs = [(i, j) for i in range(len(sets)) for j in range(i + 1, len(sets))]
    jac = []
    for i, j in pairs:
        u = sets[i] | sets[j]
        jac.append((len(sets[i] & sets[j]) / len(u)) if u else 1.0)
    return {"n_runs": len(sets), "mean_pairwise_jaccard": round(sum(jac) / len(jac), 3) if jac else None,
            "union": sorted(set().union(*sets)) if sets else []}


def confirmable_surface_catalog(c, run_ids: list[str]) -> dict:
    """5_007: surfaces that EVER produced a confirmed verdict across the corpus, and how many runs reached each
    (a self-bootstrapped recall proxy). Reads the confirmed attack reports' confirming step."""
    catalog: dict[str, int] = {}
    for rid in run_ids:
        for r in c.execute("SELECT body FROM reports WHERE run_id=? AND agent LIKE 'attack.%'", (rid,)):
            b = _jl(r["body"])
            if b.get("outcome") != "confirmed":
                continue
            for s in b.get("evidence", []):
                if s.get("reviewer_decision") == "confirmed":
                    p = _norm_path(s.get("url", ""))
                    catalog[p] = catalog.get(p, 0) + 1
    return {"n_runs": len(run_ids), "confirmable_surfaces": catalog}


def signal_contract(c, run_ids: list[str]) -> dict:
    """5_065: static-classify each plan's success_signal by which corroboration primitive could ever verify it
    (transition|differential|sentinel|none). 'none' = a grounding-only, low-ceiling signal that can never earn
    a corroborated confirm — flagged up front, read/lint only."""
    counts = {"transition": 0, "differential": 0, "sentinel": 0, "none": 0}
    examples = {"none": []}
    for rid in run_ids:
        for r in c.execute("SELECT body FROM reports WHERE run_id=?", (rid,)):
            b = _jl(r["body"])
            if b.get("vuln_class") is not None or "plans" not in b:
                continue
            for p in (b.get("plans") or []):
                sig = p.get("success_signal") or ""
                if _TRANSITION.search(sig):
                    counts["transition"] += 1
                elif _SENTINEL.search(sig):
                    counts["sentinel"] += 1
                elif _DIFFERENTIAL.search(sig):
                    counts["differential"] += 1
                else:
                    counts["none"] += 1
                    if len(examples["none"]) < 6:
                        examples["none"].append(sig[:90])
    total = sum(counts.values())
    return {"n_plans": total, "by_primitive": counts,
            "grounding_only_fraction": round(counts["none"] / total, 3) if total else None,
            "none_examples": examples["none"]}


def _print(obj):
    print(json.dumps(obj, indent=2, default=str))


def main(argv=None):
    ap = argparse.ArgumentParser(prog="tools.instruments")
    ap.add_argument("cmd", choices=["aggregate", "ratio", "dryrun", "utilization", "postmortem",
                                    "inconclusive", "first200", "malformed", "stability", "catalog", "contract"])
    ap.add_argument("run_ids", nargs="*")
    ap.add_argument("--db", default=DB)
    a = ap.parse_args(argv)
    c = _con(a.db)
    per_run = {"dryrun": lambda r: {"run_id": r, "dry_run": dry_run(c, r)}, "utilization": lambda r: utilization_gap(c, r),
               "inconclusive": lambda r: inconclusive_reasons(c, r), "first200": lambda r: requests_to_first_real_200(c, r),
               "malformed": lambda r: malformed_output_rate(c, r)}
    if a.cmd in ("aggregate", "ratio"):
        _print(aggregate_runs(c, a.run_ids))
    elif a.cmd == "postmortem":
        _print(confirm_postmortem(c, a.run_ids[0], a.run_ids[1:]))
    elif a.cmd == "stability":
        _print(recon_stability(c, a.run_ids))
    elif a.cmd == "catalog":
        _print(confirmable_surface_catalog(c, a.run_ids))
    elif a.cmd == "contract":
        _print(signal_contract(c, a.run_ids))
    elif a.cmd in per_run:
        for rid in a.run_ids:
            _print(per_run[a.cmd](rid))
    c.close()


if __name__ == "__main__":
    main()
