"""LIVE-WATCH: the read-only live tail, folded from watch_live.py into the app (M-APP step 6).

Reuses watch_live's read-only `safe_query` + the event `fmt`/stage/off-lab logic, but returns plain
JSON-safe dicts (no ANSI/terminal surface) for the web UI to render. Opens the store read-only
(sqlite3 mode=ro / immutable); never writes; imports nothing network-capable (stdlib only).
"""
import json
import sqlite3
from pathlib import Path

# stage + terminal markers (mirrors watch_live.py)
STAGE_MARK = {"run_started": "RECON", "conference_started": "CONFERENCE", "attack_started": "ATTACK"}
TERMINAL = ("confirmed", "inconclusive", "refuted")


def _jload(s):
    try:
        return json.loads(s) if s else {}
    except Exception:
        return {}


def _clip(s, n):
    s = str(s)
    return s if len(s) <= n else s[:max(0, n - 2)] + ".."


def _is_off_lab(endpoint: str) -> bool:
    """A target request is off-lab if its endpoint is neither the loopback gateway nor the sealed lab
    subnet (172.30.*). off-lab == 0 is the containment invariant."""
    ep = endpoint or ""
    return "127.0.0.1" not in ep and "172.30." not in ep


def safe_query(db, sql, args=()):
    """Read-only query: try mode=ro then immutable. Returns (ok, rows). Resilient to a store written live."""
    for uri in (f"file:{db}?mode=ro", f"file:{db}?immutable=1"):
        con = None
        try:
            con = sqlite3.connect(uri, uri=True, timeout=0.4)
            con.row_factory = sqlite3.Row
            return True, con.execute(sql, args).fetchall()
        except sqlite3.Error:
            continue
        finally:
            if con is not None:
                try:
                    con.close()
                except Exception:
                    pass
    return False, []


def latest_run_id(db):
    ok, rows = safe_query(db, "SELECT run_id FROM runs ORDER BY rowid DESC LIMIT 1", ())
    return rows[0]["run_id"] if (ok and rows) else None


def events_after(db, run_id, after_id):
    """The run's events with id > after_id, oldest first; payload parsed to a dict. Read-only."""
    ok, rows = safe_query(db, "SELECT id, ts, kind, agent, payload FROM events WHERE run_id=? AND id>? ORDER BY id",
                          (run_id, after_id))
    out = []
    for r in (rows or []):
        d = dict(r)
        d["payload"] = _jload(d.get("payload"))
        out.append(d)
    return out


def fmt_event(ev) -> dict:
    """Map one event to a JSON-safe feed line {text, sev, kind} — the web-UI twin of watch_live.fmt
    (same classification, no ANSI). sev is one of normal/danger/good/dim."""
    k = ev.get("kind")
    a = ev.get("agent") or "-"
    p = ev.get("payload") or {}
    if not isinstance(p, dict):
        p = _jload(p)

    def line(text, sev="normal"):
        return {"text": text, "sev": sev, "kind": k}

    if k == "http_request":
        url = _clip(p.get("target_url", "?"), 90)
        st = p.get("status")
        if st is None:
            return line(f"{a}@lab:~$ curl -s {url}  x {_clip(p.get('error', 'err'), 24)}", "danger")
        return line(f"{a}@lab:~$ curl -s {url}  {st}", "danger" if (isinstance(st, int) and st >= 500) else "normal")
    if k == "llm_call":
        return line(f"{a}@llm:~$ ollama run qwen2.5 :: reason", "dim")
    if k == "llm_error":
        return line(f"x {a} lost :: {_clip(p.get('error', 'json budget'), 40)}", "danger")
    if k == "governor_decision":
        return line(f"governor:~# {_clip(p.get('reason', p.get('mode', 'lab target')), 90)}", "good")
    if k == "controller_tick":
        return line(f"pool:~$ sched run={p.get('running')} pend={p.get('pending')}", "dim")
    if k == "agent_started":
        return line(f"+ spawn {a}", "normal")
    if k == "agent_finished":
        return line(f"- done  {a}", "dim")
    if k in ("recon_complete", "report_saved"):
        return line(f"* finding :: {a}", "good")
    if k == "cluster_formed":
        return line(f"conf:~$ cluster {p.get('cluster_id', a)}", "normal")
    if k == "rebuttal_posted":
        return line(f"falsifier@panel:~$ rebut {p.get('cluster_id', '?')}", "normal")
    if k == "ranking_posted":
        return line(f"{a}@panel:~$ score {p.get('cluster_id', p.get('cluster', '?'))}", "normal")
    if k == "conference_round":
        return line(f"panel:~$ round {p.get('round', '?')}", "normal")
    if k == "consensus_reached":
        return line("conf:~$ consensus reached", "good")
    if k == "plan_developed":
        return line(f"conf:~$ plan {p.get('cluster_id', a)}", "normal")
    if k == "attack_started":
        return line(f"ATTACK:~# target {p.get('cluster_id', a)}", "danger")
    if k == "step_executed":
        url = _clip(p.get("url") or p.get("target_url", "?"), 84)
        st = p.get("status")
        return line(f"{a}@lab:~# {p.get('method', 'GET')} {url} {st if st is not None else ''}", "danger")
    if k in TERMINAL:
        return line(f"verdict:~$ {k.upper()} {p.get('cluster_id', '')}", "good" if k == "confirmed" else "dim")
    if k in ("run_started", "run_finished", "conference_started", "conference_finished"):
        return line(f"sys:~$ {k}", "dim")
    return line(f"{a}:~$ {k}", "dim")


def new_state() -> dict:
    """Fresh per-run live state (mirrors watch_live's st): stage, counts, off-lab guard, finds, done."""
    return {"stage": "IDLE", "counts": {}, "off_lab": 0, "finds": 0, "done": False, "last_id": 0}


def ingest(ev, st) -> None:
    """Fold one event into the live state: stage transitions, http/off-lab counts, finds, terminal done.
    off_lab counts http_request events whose endpoint is NOT on loopback or the lab subnet (172.30.*)."""
    k = ev.get("kind")
    st["last_id"] = ev.get("id", st["last_id"])
    if k in STAGE_MARK:
        st["stage"] = STAGE_MARK[k]
    if k in TERMINAL:
        st["done"] = True
    st["counts"][st["stage"]] = st["counts"].get(st["stage"], 0) + 1
    if k == "http_request":
        st["counts"]["_http"] = st["counts"].get("_http", 0) + 1
        p = ev.get("payload") or {}
        ep = p.get("endpoint") or p.get("target_url") or ""
        if _is_off_lab(ep):
            st["off_lab"] += 1
    if k == "report_saved":
        st["finds"] += 1


def snapshot(st, run_id) -> dict:
    """The JSON-safe state the frontend renders: stage, http dials, the off-lab guard, finds, done."""
    return {"run_id": run_id, "stage": "DONE" if st["done"] else st["stage"],
            "http": st["counts"].get("_http", 0), "off_lab": st["off_lab"],
            "contained": st["off_lab"] == 0, "finds": st["finds"], "done": st["done"]}


def request_ledger(db, run_id) -> dict:
    """9_021: the read-only containment ledger for a run -- every target request (the LabClient wire), its
    endpoint, status, and whether it was off-lab. Replayable from the store (read-only); the off-lab total
    is the containment record for the run (0 == sealed)."""
    _ok, rows = safe_query(
        db, "SELECT id, payload FROM events WHERE run_id=? AND kind='http_request' ORDER BY id", (run_id,))
    reqs, off = [], 0
    for r in (rows or []):
        p = _jload(r["payload"])
        ep = p.get("endpoint") or p.get("target_url") or ""
        is_off = _is_off_lab(ep)
        off += 1 if is_off else 0
        reqs.append({"seq": r["id"], "endpoint": ep, "status": p.get("status"), "off_lab": is_off})
    return {"run_id": run_id, "requests": reqs, "off_lab": off, "contained": off == 0}


def signature_status(db, run_id) -> dict:
    """#15: is this run's transcript signed? READ-ONLY sidecar presence -- no crypto, no store write -- so
    the app can show the unsigned->signed transition as the auto-sign watcher signs a finished run. The
    cryptographic check is `python -m tools.transcript verify <run_id>`."""
    sig = Path(db).parent / "transcripts" / f"{run_id}.sig.json"
    if not sig.exists():
        return {"run_id": run_id, "signed": False}
    rec = _jload(sig.read_text(encoding="utf-8"))
    return {"run_id": run_id, "signed": True, "alg": rec.get("alg"),
            "signed_at": rec.get("signed_at"), "digest": (rec.get("digest") or "")[:16]}


def verdict_surfaces(db, run_id) -> dict:
    """9_019/9_020: the named-vs-grounded surface picture for a run's terminal verdict(s), read-only from
    the gate's terminal events (the 9_005 emit). Per verdict: the surfaces the signal NAMED, the surfaces
    whose bodies actually GROUNDED, the collisions (NAMED but NOT grounded -- the weak claims), and the
    downgrade reasons (why a 'confirmed' did not stand -> why a run reads inconclusive). cluster_id is paired
    from the preceding attack_started. Pure read; no write, no network."""
    _ok, rows = safe_query(
        db, "SELECT id, kind, payload FROM events WHERE run_id=? AND kind IN "
            "('attack_started', 'confirmed', 'inconclusive', 'refuted') ORDER BY id", (run_id,))
    verdicts, cluster = [], ""
    for r in (rows or []):
        p = _jload(r["payload"])
        if r["kind"] == "attack_started":
            cluster = p.get("cluster_id") or ""
            continue
        named = list(p.get("named_surfaces") or [])
        grounded = list(p.get("grounded_surfaces") or [])
        gset = set(grounded)
        verdicts.append({"seq": r["id"], "outcome": r["kind"], "cluster_id": cluster,
                         "named_surfaces": named, "grounded_surfaces": grounded,
                         "collisions": [s for s in named if s not in gset],
                         "downgrade_reasons": list(p.get("downgrade_reasons") or [])})
    return {"run_id": run_id, "verdicts": verdicts}
