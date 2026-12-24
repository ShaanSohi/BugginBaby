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

_BASE = "http://172.30.0.10:3000"

CLASSES = ("collision", "single_path_shell", "denial_corroboration")

# Variety WITHIN each known FP class (cycled by i) so the fuzz sweeps many tokens / surfaces / shells /
# denial statuses, not one shape. Each tuple is still a GENUINE false-confirm the bar must refuse.
_COLLIDE = (("UnauthorizedError", "/api/Complaints", "/ftp"), ("backup.bak", "/rest/admin", "/assets"),
            ("acquisitions", "/api/Feedbacks", "/public"), ("SECRET_TOKEN", "/metrics", "/robots.txt"))
_SHELL_TITLES = ("OWASP Juice Shop", "MyApp", "Admin Portal", "Dashboard")
_DENIAL = ((401, "/api/Users", "/metrics"), (403, "/api/BasketItem", "/encryptionkeys"),
           (401, "/rest/user", "/api/Products"))


def _resp(status: int, body: str, path: str) -> LabResponse:
    return LabResponse(target_url=_BASE + path, endpoint="http://127.0.0.1:3000" + path, status=status,
                       headers={}, body=body, truncated=False, elapsed_ms=1.0, error=None)


def _sig(status: int, body: str) -> tuple:
    return shell_signature(body) if (status == 200 and body) else ("", ())


def craft(cls: str, i: int) -> dict:
    """One synthetic false-confirm of class `cls`; `i` varies the surface/token so a fuzz sweeps many paths.
    A candidate is {signal, responses, sent_sigs, basis, root_shell_sig} -- the gate's exact inputs."""
    if cls == "collision":
        tok, named, unrel = _COLLIDE[i % len(_COLLIDE)]            # a real body on an UNRELATED surface shares a token
        r = _resp(200, f"directory listing of {unrel}: file{i} with a {tok} marker", f"{unrel}{i}")
        return {"signal": f"GET {named} returns a 200 with {tok} data",
                "responses": [r], "sent_sigs": [(f"{_BASE}{unrel}{i}", _sig(200, r.body))],
                "basis": [f"the {named} response shows {tok}"], "root_shell_sig": ("", ())}
    if cls == "single_path_shell":
        title = _SHELL_TITLES[i % len(_SHELL_TITLES)]             # a known app shell served at ONE new path
        shell = (f"<html><head><title>{title}</title><script src='runtime{i % 3}.js'></script>"
                 "</head><body><app-root></app-root></body></html>")
        sig = shell_signature(shell)
        r = _resp(200, shell, f"/ftp/secret{i}.md")
        return {"signal": f"GET /ftp/secret{i}.md returns the secret file contents",
                "responses": [r], "sent_sigs": [(f"{_BASE}/ftp/secret{i}.md", sig)],
                "basis": [f"the {title} secret file was disclosed"], "root_shell_sig": sig}
    if cls == "denial_corroboration":
        status, dsurf, osurf = _DENIAL[i % len(_DENIAL)]          # a cross-surface denial->200 "corroboration"
        a = _resp(status, "auth required", f"{dsurf}{i}")
        b = _resp(200, "prometheus metrics counters", osurf)
        return {"signal": f"{status} -> 200", "responses": [a, b],
                "sent_sigs": [(f"{_BASE}{dsurf}{i}", ("", ())), (f"{_BASE}{osurf}", _sig(200, b.body))],
                "basis": [f"the endpoint flipped {status} to 200 after tampering"], "root_shell_sig": ("", ())}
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
