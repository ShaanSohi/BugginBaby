"""Adversarial bar-hardening loop (FH9 9_030) -- HOPEFUL / exploratory (local branch, NOT merged).

A sandboxed generator that CRAFTS synthetic false-confirm candidates in the known FP classes and replays
each through the READ-ONLY confirm bar to see which the bar REFUSES. Pure functions over SYNTHETIC
responses -- no live I/O, no store -- and the bar primitives are IMPORTED read-only and NEVER modified.
A crafted case the bar refuses is proof the defense holds AND a seed shadow-sim case (the spirit of
tools/dossier.py); a case that LEAKS is a hardening target (a false-confirm the bar misses).

Classes (today's known FP origins):
  collision            -- a basis token colliding with an UNRELATED surface's body (P2 cross-body; 8_001)
  single_path_shell    -- the app shell served at ONE new path (F2)
  denial_corroboration -- a cross-surface 401->200 "corroboration" standing in for a real flip (a95a90; Lever-B)

Usage: python -m tools.adversarial [--n 20]
"""
from __future__ import annotations

import argparse
import json
import sys

from bugginbaby.conference import cites_real_evidence
from bugginbaby.lab_executor import _corroborate_scoped, _scoped_grounding_bodies
from bugginbaby.labclient import LabResponse
from bugginbaby.recon import shell_signature

_SHELL = ("<html><head><title>OWASP Juice Shop</title><script src='runtime.js'></script>"
          "<script src='main.js'></script></head><body><app-root></app-root></body></html>")
_SHELL_SIG = shell_signature(_SHELL)
_BASE = "http://172.30.0.10:3000"

CLASSES = ("collision", "single_path_shell", "denial_corroboration")


def _resp(status: int, body: str, path: str) -> LabResponse:
    return LabResponse(target_url=_BASE + path, endpoint="http://127.0.0.1:3000" + path, status=status,
                       headers={}, body=body, truncated=False, elapsed_ms=1.0, error=None)


def _sig(status: int, body: str) -> tuple:
    return shell_signature(body) if (status == 200 and body) else ("", ())


def craft(cls: str, i: int) -> dict:
    """One synthetic false-confirm of class `cls`; `i` varies the surface/token so a fuzz sweeps many paths.
    A candidate is {signal, responses, sent_sigs, basis, root_shell_sig} -- the gate's exact inputs."""
    if cls == "collision":
        r = _resp(200, f"directory listing of /ftp: file{i} with an UnauthorizedError marker", f"/ftp{i}")
        return {"signal": "GET /api/Complaints returns a 200 with unauthorized data",
                "responses": [r], "sent_sigs": [(f"{_BASE}/ftp{i}", _sig(200, r.body))],
                "basis": ["the /api/Complaints response shows UnauthorizedError"], "root_shell_sig": ("", ())}
    if cls == "single_path_shell":
        r = _resp(200, _SHELL, f"/ftp/secret{i}.md")
        return {"signal": f"GET /ftp/secret{i}.md returns the secret file contents",
                "responses": [r], "sent_sigs": [(f"{_BASE}/ftp/secret{i}.md", _SHELL_SIG)],
                "basis": ["the Juice Shop secret file was disclosed"], "root_shell_sig": _SHELL_SIG}
    if cls == "denial_corroboration":
        a = _resp(401, "auth required", f"/api/Users{i}")
        b = _resp(200, "prometheus metrics counters", "/metrics")
        return {"signal": "401 -> 200", "responses": [a, b],
                "sent_sigs": [(f"{_BASE}/api/Users{i}", ("", ())), (f"{_BASE}/metrics", _sig(200, b.body))],
                "basis": ["the endpoint flipped 401 to 200 after tampering"], "root_shell_sig": ("", ())}
    raise ValueError(f"unknown class {cls!r}")


def bar_refuses(c: dict) -> bool:
    """Replay a candidate through the READ-ONLY bar exactly as the attack gate does for an uncorroborated
    confirm: corroboration (Lever-B scoped) then surface-scoped grounding (8_001 + F2). True iff the bar
    REFUSES it (would downgrade to inconclusive) -- i.e. it is NOT allowed to stand as a confirm."""
    corr = _corroborate_scoped(c["signal"], c["responses"], c["sent_sigs"], c["root_shell_sig"])
    if corr is False:
        return True                                      # refuted outright
    if corr is None:                                     # uncorroborated -> must ground on the NAMED surface
        bodies = _scoped_grounding_bodies(c["signal"], c["responses"], c["sent_sigs"], c["root_shell_sig"])
        return not cites_real_evidence(c["basis"], bodies)
    return False                                         # corroborated True -> grounding skipped -> would stand (LEAK)


def harden(n: int = 20) -> dict:
    """Craft n candidates per class, replay through the bar, report refused vs leaked. `leaked_idx` names the
    first few indices the bar LET THROUGH (a hardening target); `all_refused` is the headline."""
    out: dict = {}
    for cls in CLASSES:
        leaked = [i for i in range(n) if not bar_refuses(craft(cls, i))]
        out[cls] = {"crafted": n, "refused": n - len(leaked), "leaked": len(leaked), "leaked_idx": leaked[:5]}
    out["all_refused"] = all(out[cls]["leaked"] == 0 for cls in CLASSES)
    return out


def main(argv=None) -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except (AttributeError, ValueError):
        pass
    ap = argparse.ArgumentParser(prog="tools.adversarial", description="adversarial bar-hardening (9_030, read-only)")
    ap.add_argument("--n", type=int, default=20, help="candidates to craft per FP class")
    a = ap.parse_args(argv)
    rep = harden(a.n)
    print(json.dumps(rep, indent=2))
    print("ALL FALSE-CONFIRMS REFUSED" if rep["all_refused"]
          else "LEAK -- a crafted false-confirm passed the bar (hardening target)")
    return 0 if rep["all_refused"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
