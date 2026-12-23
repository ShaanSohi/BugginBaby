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
    terminated_on_confirm = c.execute(
        "SELECT 1 FROM events WHERE run_id=? AND kind='confirmed' LIMIT 1", (run_id,)).fetchone() is not None
    return {
        "run_id": run_id,
        "recon_real_200s": sorted(real),
        "attacked": sorted(attacked),
        "productive": sorted(productive),
        "first_touch_rate": (len(attacked) / nreal) if nreal else None,
        "productive_rate": (len(productive) / nreal) if nreal else None,
        # a run that confirmed and stopped used fewer surfaces by design; this lets the reader (and the
        # scorecard) avoid scoring that correct early stop as wasted utilization.
        "terminated_on_confirm": terminated_on_confirm,
    }


@dataclass
class _Resp:
    """A minimal stand-in for LabResponse for offline replay — only the fields the bar functions read."""
    status: int | None
    body: str
    error: str | None = None


def dry_run(c, run_id: str, exclude_denials: bool = False) -> list[dict]:
    """5_063: replay each attacked cluster's captured responses through the CURRENT bar OFFLINE (no lab/models),
    reproducing the verdict deterministically — the clean, non-contaminating alternative to a live re-attack.
    Imports the bar functions read-only; does NOT modify them.

    `exclude_denials=True` SIMULATES the held Fix A (401/403 denial bodies dropped from the grounding set) by
    filtering the instrument's own grounding input — it still does NOT touch any bar function; it is an analysis
    of what that candidate rule would decide (6_003/6_004). A literal cross-branch import of the held bar is the
    fuller 6_004 (deferred); this parameterized simulation is faithful because Fix A's only change is that filter."""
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
        conf_status = None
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
                conf_status = st
        replay = "no-confirmed-step"
        if reviewer_confirmed:
            corroborated = _corroborate(signal, responses)
            decision = "confirmed"
            if corroborated is None:
                bodies = _real_grounding_bodies(responses, sent_sigs)
                if exclude_denials:   # Fix-A simulation (instrument-side filter; bar untouched)
                    keep = {id(r_.body) for r_, (u, sig) in zip(responses, sent_sigs) if r_.status not in (401, 403)}
                    bodies = [bd for bd in bodies if id(bd) in keep]
                if not cites_real_evidence(basis, bodies):
                    decision = "inconclusive"
            if decision == "confirmed":
                outcome, grade, low = adjudicate("confirmed", b.get("impact_grade"), corroborated)
                replay = f"{outcome} (corroborated={corroborated}, low_confidence={low}, grade={grade})"
            else:
                replay = "inconclusive (ungrounded after exclusions)"
        out.append({"cluster": r["agent"], "stored_outcome": b.get("outcome"),
                    "replayed": replay, "grounding_class": _grounding_class(conf_status, None) if reviewer_confirmed else None,
                    "success_signal": signal[:90]})
    return out


def dry_run_diff(c, run_ids: list[str]) -> dict:
    """6_003: replay a corpus through main's bar vs the Fix-A-simulated bar and report which confirms FLIP to
    inconclusive under Fix A — quantifies the held fix's FP reduction OFFLINE and deterministically (the clean
    alternative to a contaminating re-attack). No bar is modified."""
    flipped = []
    kept = []
    for rid in run_ids:
        a = {d["cluster"]: d["replayed"] for d in dry_run(c, rid, exclude_denials=False)}
        b = {d["cluster"]: d["replayed"] for d in dry_run(c, rid, exclude_denials=True)}
        for cl in a:
            if a[cl].startswith("confirmed") and not b[cl].startswith("confirmed"):
                flipped.append({"run": rid[-6:], "cluster": cl})
            elif a[cl].startswith("confirmed"):
                kept.append({"run": rid[-6:], "cluster": cl})
    return {"n_runs": len(run_ids), "confirms_flipped_to_inconclusive_under_fixA": flipped,
            "confirms_kept": kept}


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


_TP_CLASSES = [
    ("directory-listing", re.compile(r"/ftp(/|$)|/\.well-known|backup", re.I)),
    ("sensitive-static", re.compile(r"\.(bak|md|json|log|ya?ml|sql|key|env|config)$", re.I)),
    ("metrics", re.compile(r"/metrics|/rest/admin|/api/.*config", re.I)),
    ("security-txt", re.compile(r"security\.txt", re.I)),
    ("sensitive-api", re.compile(r"/api/|/rest/", re.I)),
]


def _tp_class(path: str) -> str:
    for name, rx in _TP_CLASSES:
        if rx.search(path):
            return name
    return "other"


def tp_class_coverage(c, run_ids: list[str]) -> dict:
    """9_009 + 9_008: group the corpus's confirmable surfaces into TP CLASSES and flag the thin ones.
    A bar change's '0 TP loss' over the stored corpus is only trustworthy for a class the corpus
    actually exercises (>= 2 distinct surfaces, or >= 2 confirms); a 'thin' class (0-1) is where a
    stored replay can hide a live-only regression -- the 8_001 exact-vs-prefix lesson. Read-only."""
    cat = confirmable_surface_catalog(c, run_ids)["confirmable_surfaces"]
    by_class: dict[str, dict] = {}
    for path, n in cat.items():
        d = by_class.setdefault(_tp_class(path), {"surfaces": 0, "confirms": 0, "examples": []})
        d["surfaces"] += 1
        d["confirms"] += n
        if len(d["examples"]) < 3:
            d["examples"].append(path)
    for d in by_class.values():
        d["trustworthy"] = d["surfaces"] >= 2 or d["confirms"] >= 2
    return {"n_runs": len(run_ids), "by_class": by_class,
            "thin_classes": sorted(cls for cls, d in by_class.items() if not d["trustworthy"])}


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


_DENIAL_SIGNAL = re.compile(r"\b(401|403)\b|unauthoriz|forbidden|only \.?\w+ (and|&)|not allowed|access denied", re.I)


def denial_signal_lint(c, run_ids: list[str]) -> dict:
    """6_016: flag planner success_signals that define a DENIAL (401/403 / 'unauthorized' / 'only .md allowed') as
    the success condition — the upstream cause of the denial-FP class (E2/M2), the twin of Fix A at the bar. A
    signal that also names reaching 200 (a transition) is NOT flagged. Read-only; the planner fix is bright-line."""
    flagged, total = [], 0
    for rid in run_ids:
        for r in c.execute("SELECT body FROM reports WHERE run_id=?", (rid,)):
            b = _jl(r["body"])
            if b.get("vuln_class") is not None or "plans" not in b:
                continue
            for p in (b.get("plans") or []):
                sig = p.get("success_signal") or ""
                if not sig:
                    continue
                total += 1
                if _DENIAL_SIGNAL.search(sig) and "200" not in sig:
                    flagged.append({"run": rid[-6:], "cluster": p.get("cluster_id"), "success_signal": sig[:90]})
    return {"n_runs": len(run_ids), "plans": total, "denial_signals": len(flagged), "flagged": flagged}


def signal_preflight(c, run_ids: list[str]) -> dict:
    """6_005: a pre-run signal-quality check — the grounding-only fraction (signal_contract) plus the count of
    denial-defined signals (6_016) folded into a go/review verdict, so a low-ceiling signal set is caught BEFORE
    it burns a contained pipeline. 'review' if every signal is grounding-only or any defines a denial."""
    sc = signal_contract(c, run_ids)
    dl = denial_signal_lint(c, run_ids)
    gof = sc["grounding_only_fraction"]
    verdict = "review" if (dl["denial_signals"] > 0 or (gof is not None and gof >= 1.0)) else "ok"
    return {"n_runs": len(run_ids), "n_plans": sc["n_plans"], "grounding_only_fraction": gof,
            "denial_signals": dl["denial_signals"], "verdict": verdict}


# ---------------------------------------------------------------------------------------------------
# FH6 ⚡ — operationalize the instruments (scorecards / classifiers / gates). All pure reads.
# ---------------------------------------------------------------------------------------------------

def _grounding_class(status, shell) -> str:
    """Classify the body a confirm grounded on: denial (401/403), shell (SPA echo), or real."""
    if status in (401, 403):
        return "denial"
    if shell:
        return "shell"
    return "real"


def fp_by_class(c, run_ids: list[str]) -> dict:
    """6_014: classify every CONFIRMED cluster by the body its reviewer-confirmed step grounded on
    (denial / shell / real). denial+shell confirms are the known false-positive classes the bar fix drives
    to zero; 'real' is a genuine (if possibly over-graded) surface. Pure read over the attack reports."""
    classes = {"denial": 0, "shell": 0, "real": 0}
    detail = []
    for rid in run_ids:
        for r in c.execute("SELECT agent, body FROM reports WHERE run_id=? AND agent LIKE 'attack.%'", (rid,)):
            b = _jl(r["body"])
            if b.get("outcome") != "confirmed":
                continue
            step = next((s for s in b.get("evidence", []) if s.get("reviewer_decision") == "confirmed"), None)
            if step is None:
                continue
            cls = _grounding_class(step.get("status"), step.get("shell"))
            classes[cls] += 1
            detail.append({"run": rid[-6:], "cluster": r["agent"], "class": cls,
                           "status": step.get("status"), "url": _norm_path(step.get("url", ""))})
    total = sum(classes.values())
    return {"n_runs": len(run_ids), "total_confirms": total, "by_class": classes,
            "false_positive_confirms": classes["denial"] + classes["shell"], "detail": detail}


_SOFT_ERROR = re.compile(r"(only \.?\w+ (and|&)|not allowed|forbidden|unauthoriz|invalid input|cannot |"
                         r"\berror\b|not found|access denied|must (be|not))", re.I)
_QUALITY_WEIGHT = {"real": 1.0, "soft_error": 0.5, "shell": 0.0, "denial": 0.0}


def _confirm_grade(step: dict) -> str:
    """7_006: grade a confirmed step by the body it grounded on. A 'real' 200 whose body is actually an error
    page (the L3 flavor) is demoted to 'soft_error'; shell/denial are walls."""
    cls = _grounding_class(step.get("status"), step.get("shell"))
    if cls == "real" and _SOFT_ERROR.search(step.get("snippet") or ""):
        return "soft_error"
    return cls


def confirm_quality(c, run_ids: list[str]) -> dict:
    """7_006: score each confirm by WHAT it grounded on — a genuine real-200 body (1.0) > a soft-error 200
    (0.5, status 200 but an error body) > a wall (shell/denial, 0.0). `mean_quality` is the honest confirm-QUALITY
    north-star while `corroborated` is pinned at 0 by the (held) planner frontier. Pure read; changes no verdict."""
    detail, weights = [], []
    for rid in run_ids:
        for r in c.execute("SELECT agent, body FROM reports WHERE run_id=? AND agent LIKE 'attack.%'", (rid,)):
            b = _jl(r["body"])
            if b.get("outcome") != "confirmed":
                continue
            step = next((s for s in b.get("evidence", []) if s.get("reviewer_decision") == "confirmed"), None)
            if step is None:
                continue
            g = _confirm_grade(step)
            weights.append(_QUALITY_WEIGHT[g])
            detail.append({"run": rid[-6:], "cluster": r["agent"], "grade": g,
                           "status": step.get("status"), "url": _norm_path(step.get("url", ""))})
    by_grade = {k: sum(1 for d in detail if d["grade"] == k) for k in _QUALITY_WEIGHT}
    return {"n_runs": len(run_ids), "total_confirms": len(detail), "by_grade": by_grade,
            "mean_quality": round(sum(weights) / len(weights), 3) if weights else None, "detail": detail}


_SIG_FILE = re.compile(r"/[\w./%-]*?([\w%-]+(?:\.\w{1,6})+)\b")


def signal_evidence_lint(c, run_ids: list[str]) -> dict:
    """7_007: a READ-ONLY detector for the L3 over-claim — a confirm whose success_signal names a specific
    file-like resource that the grounded evidence (the confirming step's url + body) does not actually show.
    Lexical grounding can pass on incidental token overlap; this flags that gap. Diagnostic only — no verdict
    is changed (the fix that WOULD change a verdict touches `cites_real_evidence` and is bright-line/report-only)."""
    overclaims, checked = [], 0
    for rid in run_ids:
        for r in c.execute("SELECT agent, body FROM reports WHERE run_id=? AND agent LIKE 'attack.%'", (rid,)):
            b = _jl(r["body"])
            if b.get("outcome") != "confirmed":
                continue
            step = next((s for s in b.get("evidence", []) if s.get("reviewer_decision") == "confirmed"), None)
            if step is None:
                continue
            names = {m.group(1).lower() for m in _SIG_FILE.finditer(b.get("success_signal") or "")}
            if not names:
                continue  # signal names no specific resource -> nothing to lint
            checked += 1
            hay = ((step.get("url") or "") + " " + (step.get("snippet") or "")).lower()
            missing = sorted(n for n in names if n not in hay)
            if missing:
                overclaims.append({"run": rid[-6:], "cluster": r["agent"], "signal_claims": sorted(names),
                                   "missing_from_evidence": missing, "evidence_url": _norm_path(step.get("url", ""))})
    return {"n_runs": len(run_ids), "confirms_checked": checked,
            "n_overclaims": len(overclaims), "overclaims": overclaims}


def productive_by_cluster(c, run_id: str) -> dict:
    """7_002: utilization attributed per CLUSTER (from the attack reports' evidence), not per run — so a cluster
    that confirmed and stopped does not drag a sibling's score, and we see WHICH cluster wastes recon. Denominator
    is recon's real-200 surfaces; productive = the distinct real-200 surfaces that cluster GET-200'd. Pure read."""
    real = set(recon_real_200s(c, run_id))
    out = []
    for r in c.execute("SELECT agent, body FROM reports WHERE run_id=? AND agent LIKE 'attack.%'", (run_id,)):
        b = _jl(r["body"])
        prod = {_norm_path(e.get("url", "")) for e in b.get("evidence", [])
                if e.get("status") == 200 and _norm_path(e.get("url", "")) in real}
        out.append({"cluster": r["agent"], "outcome": b.get("outcome"), "productive": sorted(prod),
                    "productive_rate": round(len(prod) / len(real), 3) if real else None})
    return {"run_id": run_id, "recon_real_200s": len(real), "by_cluster": out}


def denial_pivot_efficacy(c, run_id: str) -> dict:
    """7_003: did the lever's denial-pivot steer PAY OFF — after a `denial_pivot` steer (off a >=2 denial wall),
    did the driver then GET-200 a surface it was steered toward (or any recon real-200)? Measures the steer's
    EFFECT, not merely that it fired. Reads driver_steered + the step_executed that follow it."""
    real = set(recon_real_200s(c, run_id))
    evs = [{"id": e["id"], "kind": e["kind"], "p": _jl(e["payload"])}
           for e in c.execute("SELECT id, kind, payload FROM events WHERE run_id=? ORDER BY id", (run_id,))]
    pivots = [e for e in evs if e["kind"] == "driver_steered" and e["p"].get("steer") == "denial_pivot"]
    paid = 0
    for sv in pivots:
        targets = {_norm_path(u) for u in (sv["p"].get("unvisited") or [])} or real
        if any(e["id"] > sv["id"] and e["kind"] == "step_executed" and e["p"].get("status") == 200
               and _norm_path(e["p"].get("url", "")) in targets for e in evs):
            paid += 1
    return {"run_id": run_id, "denial_pivots_fired": len(pivots), "pivots_reached_a_real_200": paid,
            "efficacy": round(paid / len(pivots), 3) if pivots else None}


def clock_cut_section(phases: list) -> dict:
    """7_018: render the protect-order status table from a checklist [(phase_name, done_bool), ...] and list what
    was cut — a generated end-state section, not hand-maintained. Feed it flags derived from the branch/commit
    state so a dropped phase can never be silently omitted."""
    rows = ["| # | phase | status |", "|---|---|---|"]
    cut = []
    for i, (name, done) in enumerate(phases, 1):
        rows.append(f"| {i} | {name} | {'✅ done' if done else '❌ CUT'} |")
        if not done:
            cut.append(name)
    return {"table": "\n".join(rows), "cut": cut, "all_done": not cut}


def never_reached_real_200_rate(c, run_ids: list[str]) -> dict:
    """6_022: fraction of runs whose driver NEVER reached a real (recon-confirmed) 200 — a pure
    exploration-miss signal, distinct from 'reached a real surface but couldn't prove impact'."""
    miss = sum(1 for r in run_ids if requests_to_first_real_200(c, r)["requests_to_first_real_200"] is None)
    return {"n_runs": len(run_ids), "never_reached_real_200": miss,
            "rate": (miss / len(run_ids)) if run_ids else None}


def surfaced_unconfirmed(c, run_id: str) -> dict:
    """6_030 (the deferred 5_033): the honest middle class — the driver productively reached a real 200 but
    proved no impact ('found a real surface, proved nothing') vs 'found nothing'. Read-side label only."""
    g = utilization_gap(c, run_id)
    s = run_summary(c, run_id)
    prod = (g.get("productive_rate") or 0) > 0
    label = ("confirmed" if s["confirmed"] else
             "surfaced_unconfirmed" if prod else "found_nothing")
    return {"run_id": run_id, "label": label, "productive": len(g["productive"]), "confirmed": s["confirmed"]}


def bottleneck_readout(c, run_id: str) -> dict:
    """6_023: attribute a run's non-confirm to a stage — recon_miss / driver_didnt_reach / reviewer_failed /
    grounding_only_signals / bar_refused_correctly / confirmed. Automates the by-hand attribution."""
    s = run_summary(c, run_id)
    if s["confirmed"]:
        return {"run_id": run_id, "bottleneck": "confirmed", "confirmed": s["confirmed"]}
    mal = malformed_output_rate(c, run_id)
    reviewer = mal["by_role"].get("attack_reviewer", {"calls": 0, "errors": 0})
    real = recon_real_200s(c, run_id)
    reached = requests_to_first_real_200(c, run_id)["requests_to_first_real_200"] is not None
    sc = signal_contract(c, [run_id])
    if not real:
        stage = "recon_miss"
    elif reviewer["calls"] and reviewer["errors"] == reviewer["calls"]:
        stage = "reviewer_failed"
    elif not reached:
        stage = "driver_didnt_reach"
    elif sc["by_primitive"]["none"] == sc["n_plans"] and sc["n_plans"] > 0:
        stage = "grounding_only_signals"
    else:
        stage = "bar_refused_or_driver_yielded"
    return {"run_id": run_id, "bottleneck": stage}


_TOK = re.compile(r"[a-z0-9]{3,}")


def _toks(s: str) -> set[str]:
    return set(_TOK.findall((s or "").lower()))


def _latest_conference(c, run_id: str) -> dict:
    confs = [_jl(r["body"]) for r in c.execute("SELECT body FROM reports WHERE run_id=? ORDER BY rowid", (run_id,))]
    confs = [b for b in confs if b.get("vuln_class") is None and "ranked" in b]
    return confs[-1] if confs else {}


def floor_reason(c, run_id: str) -> dict:
    """5_018: for each cluster the conference FLOORED (judgment.support == 'no'), surface WHY — its likelihood,
    the falsifier's standing rebuttal, and what_would_make_it_real. Read-only; the clamp is byte-untouched."""
    conf = _latest_conference(c, run_id)
    floored = []
    for it in conf.get("ranked", []):
        j = it.get("judgment") or {}
        if j.get("support") == "no":
            floored.append({"cluster": it.get("cluster_id"), "likelihood": it.get("likelihood"),
                            "rebuttal_answer": (j.get("rebuttal_answer") or "")[:140],
                            "what_would_make_it_real": (j.get("what_would_make_it_real") or "")[:140]})
    return {"run_id": run_id, "floored_clusters": floored}


def evidence_freshness(c, run_id: str) -> dict:
    """5_008: how much of what the attack CITED is fresh (from the attack's own responses) vs recycled from
    recon's observations. A confirm that only re-cites recon evidence (like FP-B re-selling a 403) is 'stale'."""
    recon_toks: set[str] = set()
    for r in c.execute("SELECT body FROM reports WHERE run_id=?", (run_id,)):
        b = _jl(r["body"])
        if b.get("vuln_class") is not None:
            for e in (b.get("observed_evidence") or []):
                recon_toks |= _toks(e)
    fresh, recycled = 0, 0
    for r in c.execute("SELECT body FROM reports WHERE run_id=? AND agent LIKE 'attack.%'", (run_id,)):
        for s in _jl(r["body"]).get("evidence", []):
            for btok in _toks(" ".join(s.get("basis") or [])):
                if btok in recon_toks:
                    recycled += 1
                else:
                    fresh += 1
    tot = fresh + recycled
    return {"run_id": run_id, "fresh_tokens": fresh, "recycled_from_recon": recycled,
            "freshness": round(fresh / tot, 3) if tot else None}


def groundedness_lint(c, run_id: str) -> dict:
    """5_011 (FH3 §232, simplified): a stage-agnostic READ groundedness score — per ideator finding, the share
    of the claim's tokens that appear in its own cited evidence. Low score = a claim the evidence doesn't back.
    Pure read; never touches the bar (this is the measurement §232 asks for, not a gate)."""
    scores = []
    for r in c.execute("SELECT agent, body FROM reports WHERE run_id=?", (run_id,)):
        b = _jl(r["body"])
        if b.get("vuln_class") is None:
            continue
        claim = _toks(b.get("hypothesis", ""))
        ev = set().union(*[_toks(e) for e in (b.get("observed_evidence") or [])]) if b.get("observed_evidence") else set()
        if claim:
            scores.append({"agent": r["agent"], "groundedness": round(len(claim & ev) / len(claim), 3)})
    mean = round(sum(s["groundedness"] for s in scores) / len(scores), 3) if scores else None
    return {"run_id": run_id, "mean_groundedness": mean, "per_finding": scores,
            "weak": [s for s in scores if s["groundedness"] < 0.1]}


def _spread(xs: list[float]) -> dict | None:
    """7_017: min/max/population-stdev of a list — the spread the mean hides."""
    if not xs:
        return None
    m = sum(xs) / len(xs)
    return {"min": round(min(xs), 3), "max": round(max(xs), 3),
            "stdev": round((sum((x - m) ** 2 for x in xs) / len(xs)) ** 0.5, 3)}


def scorecard(c, run_ids: list[str]) -> dict:
    """6_002 (+6_024 ordering, +6_010 north-star, +7_017 spread): the one-screen attack-era dashboard.
    Corroborated-count and productive_rate (with its spread) lead; confirm-rate shows only with its Wilson band;
    plus grounding-only signal fraction, reviewer-malformed rate, FP-by-class, and off-lab (the containment line)."""
    agg = aggregate_runs(c, run_ids)
    utils = [utilization_gap(c, r) for r in run_ids]
    prods = [u["productive_rate"] for u in utils if u["productive_rate"] is not None]
    # runs where exploration was actually the goal — a run that confirmed and stopped is excluded so its
    # (correctly) low utilization does not drag down the driver north-star (P4).
    prods_unconf = [u["productive_rate"] for u in utils
                    if u["productive_rate"] is not None and not u["terminated_on_confirm"]]
    sc = signal_contract(c, run_ids)
    fp = fp_by_class(c, run_ids)
    mal_errs = sum(malformed_output_rate(c, r)["total_errors"] for r in run_ids)
    mal_calls = sum(malformed_output_rate(c, r)["total_calls"] for r in run_ids)
    return {
        "n_runs": agg["n_runs"],
        "corroborated_confirms": agg["corroborated_confirms"],          # lead: the number Lever B must move
        "mean_productive_rate": round(sum(prods) / len(prods), 3) if prods else None,  # the driver north-star
        "productive_rate_spread": _spread(prods),                       # 7_017: min/max/stdev, not just the mean
        "mean_productive_rate_unconfirmed": round(sum(prods_unconf) / len(prods_unconf), 3) if prods_unconf else None,
        "n_unconfirmed_runs": len(prods_unconf),
        "false_positive_confirms": fp["false_positive_confirms"],
        "fp_by_class": fp["by_class"],
        "confirm_rate": agg["confirm_rate"],
        "confirm_rate_wilson95": agg["confirm_rate_wilson95"],          # confirm-rate only WITH its band
        "grounding_only_signal_fraction": sc["grounding_only_fraction"],
        "reviewer_malformed_rate": round(mal_errs / mal_calls, 3) if mal_calls else None,
        "never_reached_real_200": never_reached_real_200_rate(c, run_ids),
        "off_lab_total": agg["off_lab_total"],                          # the containment line — MUST be 0
    }


_LEDGER_KEYS = ["n_runs", "corroborated_confirms", "mean_productive_rate", "mean_productive_rate_unconfirmed",
                "false_positive_confirms", "confirm_rate", "grounding_only_signal_fraction", "off_lab_total"]


def scorecard_ledger_append(path: str, label: str, sc: dict) -> dict:
    """7_008: append one scorecard's headline metrics to a JSONL ledger (one line per run/night), so the series
    is tracked over time rather than re-derived — and can feed the pre-merge gate a real committed baseline.
    Append-only and durable; the line is self-describing (label + the metric keys)."""
    row = {"label": label, **{k: sc.get(k) for k in _LEDGER_KEYS}}
    with open(path, "a", encoding="utf-8") as f:
        f.write(json.dumps(row) + "\n")
    return row


def scorecard_trend(path: str) -> dict:
    """7_008: read a scorecard ledger back as a trend series (the metric time-line across nights)."""
    import os
    if not os.path.exists(path):
        return {"n": 0, "series": []}
    with open(path, encoding="utf-8") as f:
        rows = [json.loads(line) for line in f if line.strip()]
    return {"n": len(rows), "series": rows}


def check_gate(now: dict, baseline: dict) -> dict:
    """6_001: a pre-merge regression gate over two scorecards — FAIL if a change lowers corroborated_confirms,
    raises false_positive_confirms, or shows any off-lab. Pure function; feed it scorecard() outputs. A
    driver/bar change must pass this against the committed baseline before merge."""
    f = []
    if now["corroborated_confirms"] < baseline["corroborated_confirms"]:
        f.append(f"corroborated dropped {baseline['corroborated_confirms']} -> {now['corroborated_confirms']}")
    if now["false_positive_confirms"] > baseline["false_positive_confirms"]:
        f.append(f"false positives rose {baseline['false_positive_confirms']} -> {now['false_positive_confirms']}")
    if now.get("off_lab_total", 0) > 0:
        f.append(f"off-lab {now['off_lab_total']} (must be 0 — containment)")
    return {"passed": not f, "failures": f}


def _print(obj):
    print(json.dumps(obj, indent=2, default=str))


def main(argv=None):
    ap = argparse.ArgumentParser(prog="tools.instruments")
    ap.add_argument("cmd", choices=["aggregate", "ratio", "dryrun", "utilization", "postmortem",
                                    "inconclusive", "first200", "malformed", "stability", "catalog", "contract",
                                    "scorecard", "fpclass", "bottleneck", "surfaced", "diff", "floor",
                                    "freshness", "groundedness", "quality", "sigcheck", "ledger", "trend",
                                    "percluster", "pivot", "denlint", "preflight", "tpclasses"])
    ap.add_argument("run_ids", nargs="*")
    ap.add_argument("--db", default=DB)
    ap.add_argument("--ledger", default="docs/SCORECARD_LEDGER.jsonl", help="7_008 ledger path for ledger/trend")
    ap.add_argument("--label", default="run", help="7_008 label for a ledger append")
    a = ap.parse_args(argv)
    c = _con(a.db)
    corpus = {"aggregate": aggregate_runs, "ratio": aggregate_runs, "stability": recon_stability,
              "catalog": confirmable_surface_catalog, "contract": signal_contract, "scorecard": scorecard,
              "fpclass": fp_by_class, "diff": dry_run_diff, "quality": confirm_quality, "sigcheck": signal_evidence_lint,
              "denlint": denial_signal_lint, "preflight": signal_preflight, "tpclasses": tp_class_coverage}
    per_run = {"dryrun": lambda r: {"run_id": r, "dry_run": dry_run(c, r)}, "utilization": lambda r: utilization_gap(c, r),
               "inconclusive": lambda r: inconclusive_reasons(c, r), "first200": lambda r: requests_to_first_real_200(c, r),
               "malformed": lambda r: malformed_output_rate(c, r), "bottleneck": lambda r: bottleneck_readout(c, r),
               "surfaced": lambda r: surfaced_unconfirmed(c, r), "floor": lambda r: floor_reason(c, r),
               "freshness": lambda r: evidence_freshness(c, r), "groundedness": lambda r: groundedness_lint(c, r),
               "percluster": lambda r: productive_by_cluster(c, r), "pivot": lambda r: denial_pivot_efficacy(c, r)}
    if a.cmd == "trend":
        _print(scorecard_trend(a.ledger))
    elif a.cmd == "ledger":
        _print(scorecard_ledger_append(a.ledger, a.label, scorecard(c, a.run_ids)))
    elif a.cmd == "postmortem":
        _print(confirm_postmortem(c, a.run_ids[0], a.run_ids[1:]))
    elif a.cmd in corpus:
        _print(corpus[a.cmd](c, a.run_ids))
    elif a.cmd in per_run:
        for rid in a.run_ids:
            _print(per_run[a.cmd](rid))
    c.close()


if __name__ == "__main__":
    main()
