"""Bright-line evidence-dossier generator (FH9 9_010). READ-ONLY over the stored confirm bar + corpus;
it changes nothing.

The LOAD-BEARING part of a dossier is the empirical scan: for every stored CONFIRMED verdict, its bar PATH
(corroboration vs grounding), so a proposed bright-line candidate's TP-LOSS CEILING is explicit BEFORE it
lands. This is exactly what made Lever-B's 0-TP-loss provable -- 0 of 10 confirms were `corroborated=True`,
so a corroboration-scoping wrapper could flip none of them. The synthetic-repro / shadow-flip / fuzz sections
of a dossier are per-candidate and written against this scan.

A fail-safe (stricter-only) candidate can only DEMOTE a verdict, so the count of confirms on the path it
touches is the MOST true-positives it could cost -- the ceiling. A class with a 0 ceiling is a pure forward
safeguard (0 TP-loss guaranteed), like Lever-B.

Usage: python -m tools.dossier [--db data/bugginbaby.db]
"""
from __future__ import annotations

import argparse
import json
import sqlite3

DB = "data/bugginbaby.db"
_STATE = {True: "corroborated", None: "uncorroborated", False: "contradicted"}


def scan(confirmed_payloads) -> dict:
    """Classify stored CONFIRMED verdict payloads by bar path + compute each candidate class's TP-loss ceiling."""
    by = {"corroborated": 0, "uncorroborated": 0, "contradicted": 0}
    for p in confirmed_payloads:
        d = json.loads(p) if isinstance(p, (str, bytes)) else p
        by[_STATE.get(d.get("corroborated"), "uncorroborated")] += 1
    ceilings = {
        # a corroboration-scoping candidate (Lever-B class) demotes a corroborated True -> None, so it can
        # flip at most the confirms that stand on the high-confidence corroboration path.
        "corroboration-scoping": by["corroborated"],
        # a grounding-tightening candidate (8_001 / F2 class) can only affect uncorroborated (grounding-path) confirms.
        "grounding-tightening": by["uncorroborated"],
    }
    return {
        "total_confirmed": sum(by.values()),
        "by_corroboration": by,
        "ceilings": ceilings,
        "forward_safeguard_classes": sorted(cls for cls, n in ceilings.items() if n == 0),
    }


def _load(db: str) -> list[str]:
    con = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    try:
        return [r[0] for r in con.execute("SELECT payload FROM events WHERE kind='confirmed'")]
    finally:
        con.close()


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="tools.dossier", description="bright-line evidence-dossier scan")
    ap.add_argument("--db", default=DB)
    a = ap.parse_args(argv)
    result = scan(_load(a.db))
    print(json.dumps(result, indent=2))
    for cls, ceiling in result["ceilings"].items():
        verdict = ("0-TP-loss forward safeguard" if ceiling == 0
                   else f"TP-loss ceiling {ceiling} -- classify each flip as FP-removal (desired) or TP-loss (abort)")
        print(f"  {cls}: {verdict}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
