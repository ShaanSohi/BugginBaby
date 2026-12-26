"""#11: signed, tamper-evident run transcript (integrity, NOT operator-identity).

A LOCAL ed25519 keypair (generated first-use; the private key is gitignored) signs the *canonical
ledger* of a finished run -- the run row + its ordered event stream (the containment wire included) +
its report bodies, serialized deterministically. `verify <run_id>` recomputes that ledger READ-ONLY
from the store and checks the signature, so any post-hoc change to the stored record is detectable
(tamper-evident). The scope is integrity: the keypair is a per-install artifact, not an operator
identity.

NON-CONTAINMENT, by design. This module lives in tools/ (outside the scanned bugginbaby/ package),
imports no LabClient / governor, reaches the store strictly READ-ONLY, and opens no socket -- so it
needs no test_labclient import-allowlist entry and can never widen the containment surface. "Sign at
run-end" is the `sign <run_id>` command, run when a run finishes (symmetric with `verify <run_id>`);
keeping it a standalone command -- rather than wiring the cryptography import into the governed
pipeline -- is what keeps signing off the bright line.

  python -m tools.transcript sign   <run_id> [--data DIR]        # exit 0 signed, 2 unknown run
  python -m tools.transcript verify <run_id> [--data DIR]        # exit 0 ok, 1 tampered/unsigned, 2 unknown
  python -m tools.transcript watch  [--data DIR] [--interval S]  # auto-sign finished runs as they land

Auto-sign (#15): `watch` polls the store and signs each finished-but-unsigned run, so a run gets its
signature with no manual step. bugginbaby/app/launch.py spawns ONE watcher via its existing subprocess
(no new import -> no allowlist entry), so the cryptography import still never enters the bugginbaby/
package or the governed pipeline.
"""
import argparse
import hashlib
import json
import os
import sqlite3
import sys
import time
from datetime import UTC, datetime
from pathlib import Path

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey

ALG = "ed25519"
_RAW = serialization.Encoding.Raw
# #17: a finished run must be event-quiet this long before it is sealed -- longer than confer's ~260s
# per-round no-event gap, so a swarm->confer->attack pipeline fully settles before the signature is taken.
_QUIESCENCE = 600.0


def _db_path(data_dir) -> Path:
    return Path(data_dir) / "bugginbaby.db"


def keypair_paths(data_dir) -> tuple[str, str]:
    """(private, public) key file paths under {data_dir}/keys. {data_dir} defaults to a gitignored
    `data/`, and the private key name is also gitignored by pattern (belt and braces)."""
    k = Path(data_dir) / "keys"
    return str(k / "transcript_ed25519"), str(k / "transcript_ed25519.pub")


def load_or_create_keypair(data_dir):
    """Load the local ed25519 keypair, generating it on FIRST use (raw 32-byte key files; the private
    key is chmod 0600 best-effort). Returns (private_key, public_key)."""
    priv_p, pub_p = (Path(p) for p in keypair_paths(data_dir))
    if priv_p.exists():
        priv = Ed25519PrivateKey.from_private_bytes(priv_p.read_bytes())
        return priv, priv.public_key()
    priv = Ed25519PrivateKey.generate()
    priv_p.parent.mkdir(parents=True, exist_ok=True)
    priv_p.write_bytes(priv.private_bytes(_RAW, serialization.PrivateFormat.Raw, serialization.NoEncryption()))
    pub_p.write_bytes(priv.public_key().public_bytes(_RAW, serialization.PublicFormat.Raw))
    try:
        os.chmod(priv_p, 0o600)
    except OSError:
        pass
    return priv, priv.public_key()


def canonical_ledger(db_path, run_id) -> dict | None:
    """The run's canonical, replayable record, READ-ONLY from the store: the run row + every event
    (ordered by id -- the append-only stream, http_request wire included) + every report body
    (ordered). Returns None if the DB or the run is absent. The reports' local filesystem `path`
    column is deliberately EXCLUDED (it is a host path, not run-integrity data)."""
    p = Path(db_path)
    if not p.exists():
        return None
    con = sqlite3.connect(f"file:{p.as_posix()}?mode=ro", uri=True)
    con.row_factory = sqlite3.Row
    try:
        run = con.execute("SELECT run_id, target, started_at, finished_at, status FROM runs WHERE run_id=?",
                          (run_id,)).fetchone()
        if run is None:
            return None
        events = con.execute("SELECT id, ts, kind, agent, payload FROM events WHERE run_id=? ORDER BY id",
                            (run_id,)).fetchall()
        reports = con.execute("SELECT report_id, agent, created_at, body FROM reports WHERE run_id=? ORDER BY rowid",
                            (run_id,)).fetchall()
    finally:
        con.close()
    return {"run": dict(run), "events": [dict(e) for e in events], "reports": [dict(r) for r in reports]}


def canonical_bytes(ledger: dict) -> bytes:
    """Deterministic serialization of a canonical ledger -- sorted keys, no insignificant whitespace --
    so sign-time and verify-time bytes are identical for an unchanged store."""
    return json.dumps(ledger, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def _sig_path(data_dir, run_id) -> Path:
    return Path(data_dir) / "transcripts" / f"{run_id}.sig.json"


def sign_run(data_dir, run_id) -> dict | None:
    """Sign the run's canonical ledger with the local private key; write {data}/transcripts/<run_id>.sig.json.
    Returns the signature record, or None for an unknown run."""
    led = canonical_ledger(_db_path(data_dir), run_id)
    if led is None:
        return None
    priv, pub = load_or_create_keypair(data_dir)
    body = canonical_bytes(led)
    record = {
        "run_id": run_id, "alg": ALG,
        "pubkey": pub.public_bytes(_RAW, serialization.PublicFormat.Raw).hex(),
        "sig": priv.sign(body).hex(),
        "digest": hashlib.sha256(body).hexdigest(),
        "signed_at": datetime.now(UTC).isoformat(timespec="seconds"),
    }
    sp = _sig_path(data_dir, run_id)
    sp.parent.mkdir(parents=True, exist_ok=True)
    sp.write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
    return record


def verify_run(data_dir, run_id) -> dict:
    """Recompute the canonical ledger and verify the stored signature against the TRUSTED local public
    key (not the key embedded in the signature file). status: ok | tampered | unsigned | no-key | unknown."""
    led = canonical_ledger(_db_path(data_dir), run_id)
    if led is None:
        return {"run_id": run_id, "status": "unknown"}
    sp = _sig_path(data_dir, run_id)
    if not sp.exists():
        return {"run_id": run_id, "status": "unsigned"}
    _priv_p, pub_p = (Path(p) for p in keypair_paths(data_dir))
    if not pub_p.exists():
        return {"run_id": run_id, "status": "no-key"}
    record = json.loads(sp.read_text(encoding="utf-8"))
    body = canonical_bytes(led)
    pub = Ed25519PublicKey.from_public_bytes(pub_p.read_bytes())
    try:
        pub.verify(bytes.fromhex(record["sig"]), body)
        status = "ok"
    except (InvalidSignature, ValueError, KeyError):
        status = "tampered"
    return {"run_id": run_id, "status": status, "digest": hashlib.sha256(body).hexdigest(),
            "signed_digest": record.get("digest"), "signed_at": record.get("signed_at")}


def _pending_runs(data_dir, quiescence: float = _QUIESCENCE) -> list[str]:
    """Finished runs (finished_at NOT NULL) with no sidecar AND QUIESCENT -- no new event for `quiescence`
    seconds (#17), so a swarm->confer->attack pipeline has fully settled before we seal it (finished_at is
    set at SWARM end, but confer/attack append events to the same run_id later). Read-only; [] if no store."""
    db = _db_path(data_dir)
    if not db.exists():
        return []
    now = datetime.now(UTC)
    con = sqlite3.connect(f"file:{db.as_posix()}?mode=ro", uri=True)
    try:
        rows = con.execute("SELECT run_id FROM runs WHERE finished_at IS NOT NULL ORDER BY rowid").fetchall()
        out = []
        for (rid,) in rows:
            if _sig_path(data_dir, rid).exists():
                continue
            last = con.execute("SELECT MAX(ts) FROM events WHERE run_id=?", (rid,)).fetchone()[0]
            if last is None or (now - datetime.fromisoformat(last)).total_seconds() >= quiescence:
                out.append(rid)
        return out
    finally:
        con.close()


def sign_pending(data_dir, quiescence: float = _QUIESCENCE) -> list[str]:
    """Sign every finished, QUIESCENT, unsigned run; return the run_ids signed. Idempotent (a run with a
    sidecar is skipped) and best-effort (a transient failure on one run is swallowed, so it never kills
    the pass)."""
    signed = []
    for rid in _pending_runs(data_dir, quiescence):
        try:
            if sign_run(data_dir, rid) is not None:
                signed.append(rid)
        except Exception:
            pass
    return signed


def watch(data_dir, interval: float = 5.0, once: bool = False, quiescence: float = _QUIESCENCE) -> None:
    """Auto-sign finished runs as they SETTLE: poll every `interval` s and sign any finished run that has
    had no new event for `quiescence` s (so confer/attack have finished extending it -- #17). Best-effort
    and idempotent; a PURE READ of the store + a WRITE of signature sidecars only (it never writes the
    store, and bugginbaby/ never imports it)."""
    while True:
        for rid in sign_pending(data_dir, quiescence):
            print(f"auto-signed {rid}", flush=True)
        if once:
            return
        time.sleep(interval)


def main(argv=None) -> int:
    parent = argparse.ArgumentParser(add_help=False)
    parent.add_argument("--data", default=os.environ.get("BUGGINBABY_DATA", "data"),
                        help="data dir holding bugginbaby.db (default: $BUGGINBABY_DATA or ./data)")
    ap = argparse.ArgumentParser(prog="tools.transcript",
                                 description="sign / verify a run's canonical ledger (tamper-evident; local ed25519)")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("sign", parents=[parent], help="sign a finished run's canonical ledger").add_argument("run_id")
    sub.add_parser("verify", parents=[parent], help="recompute + verify a run's signature").add_argument("run_id")
    w = sub.add_parser("watch", parents=[parent], help="auto-sign finished runs as they settle (polls the store)")
    w.add_argument("--interval", type=float, default=5.0, help="poll interval in seconds (default 5)")
    w.add_argument("--quiescence", type=float, default=_QUIESCENCE,
                   help="seconds a finished run must be event-quiet before sealing (default 600; #17)")
    args = ap.parse_args(argv)

    if args.cmd == "watch":
        print(f"watching {_db_path(args.data)} to auto-sign settled runs "
              f"(every {args.interval}s, quiescence {args.quiescence}s)", flush=True)
        watch(args.data, interval=args.interval, quiescence=args.quiescence)
        return 0
    if args.cmd == "sign":
        rec = sign_run(args.data, args.run_id)
        if rec is None:
            print(f"unknown run {args.run_id}")
            return 2
        print(f"signed  {args.run_id}  alg={rec['alg']}  digest={rec['digest'][:16]}..  key={rec['pubkey'][:16]}..")
        return 0

    res = verify_run(args.data, args.run_id)
    msg = {
        "ok": f"OK  {args.run_id} verified (digest {res.get('digest', '')[:16]}.., signed {res.get('signed_at', '')})",
        "tampered": f"TAMPERED  {args.run_id}: the canonical ledger no longer matches its signature",
        "unsigned": f"unsigned  {args.run_id}: no signature -- run `sign {args.run_id}` at run-end",
        "no-key": f"no-key  {args.run_id}: a signature exists but the local public key is missing",
        "unknown": f"unknown run {args.run_id}",
    }[res["status"]]
    print(msg)
    return {"ok": 0, "tampered": 1, "unsigned": 1, "no-key": 1, "unknown": 2}[res["status"]]


if __name__ == "__main__":
    sys.exit(main())
