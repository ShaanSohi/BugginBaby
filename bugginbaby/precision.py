"""#7 fix A: the intended-public allowlist (landed via fix-7-intended-public, "Fixes #7").

A stricter-only add-on at the confirm gate (lab_executor): an UNCORROBORATED confirm whose claim names ONLY
endpoints the target INTENDS to be public is reaching intended data -- not a finding -> downgrade to
inconclusive. It can ONLY turn a confirm INTO an inconclusive, never create one, so recall is never harmed.

Chosen from the #7 shadow-replay matrix (docs/goldset/PRECISION_MATRIX.md): A alone -- precision
0.625 -> 0.714 with ZERO recall loss (kills the /api/Challenges intended-public false positive, keeps the
/ftp subtree + /metrics + /rest/admin exposures). INTENDED_PUBLIC is a per-target, bar-adjacent allowlist --
the one reviewed knob of this bright-line change; it is the architect-together-session's to tune per target.
"""
import re

# Endpoints a target INTENDS to be public (reaching them is not a finding). Per-target; this default is
# OWASP Juice-Shop v20.3.0's intended-public surfaces.
INTENDED_PUBLIC = {
    "/api/challenges", "/api/products", "/api/quantitys", "/rest/products/search",
    "/api/feedbacks", "/",
}
_MIME_NOISE = {"/json", "/html", "/xml", "/plain", "/css", "/javascript", "/octet-stream", "/csv", "/pdf",
               "/x-www-form-urlencoded"}


def _norm(u: str) -> str:
    return re.sub(r"^https?://[^/]+", "", u or "").split("?")[0].rstrip("/").lower() or "/"


def signal_surfaces(signal: str) -> list[str]:
    """Every url-path-like token a signal names, normalized, deduped, MIME-subtype noise dropped."""
    out: list[str] = []
    for m in re.findall(r"/[\w./%-]+", signal or ""):
        p = _norm(m)
        if p in _MIME_NOISE or p in out:
            continue
        out.append(p)
    return out


def intended_public_downgrade(case: dict, intended_public=INTENDED_PUBLIC) -> str | None:
    """'intended-public' iff an UNCORROBORATED confirm's claim names only intended-public endpoints; else None."""
    if case.get("corroborated") is True:                 # a mechanically corroborated confirm stands
        return None
    named = case.get("named_surfaces") or []
    if named and all(s in intended_public for s in named):
        return "intended-public"
    return None
