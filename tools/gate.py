"""The 5-part bright-line merge gate as one fail-closed runner (FH9 9_006).

Runs, in order, the checks that must pass before a bar / bright-line change (or any push to public
main) lands, printing PASS/FAIL per gate and the first failure's detail:

  1. suite     -- the full unit suite (pytest -m 'not live and not llm')
  2. barcheck  -- the 5 protected files are blob-identical to --base (default origin/main) AND the
                  bar primitives' AST-sha matches --base: the bright line is byte-identical
  3. off-lab   -- 0 requests in the store reached anything but the loopback gateway / the labnet
  4. publish   -- 0 local identifiers in the tree AND all reachable history; no tracked secrets
  5. live      -- (only with --live) the live attack suite, to catch a TP/FP flip the stored
                  corpus misses (the 8_001 exact-vs-prefix lesson: a stored replay is not enough)

Exit code is non-zero if any gate fails. Read-only except the test runs. This encodes the gate that
caught the 8_001 exact-match abort, made reusable for every bright-line change. 9_031: with
--changelog it appends a PASS line to docs/BAR_CHANGELOG.md so every gated bright-line change leaves
an auditable trail.

Usage: python -m tools.gate [--base origin/main] [--live] [--db data/bugginbaby.db]
"""
from __future__ import annotations

import argparse
import ast
import hashlib
import json
import os
import pathlib
import re
import socket
import subprocess
import sys

PROTECTED = ["bugginbaby/verdict.py", "bugginbaby/conference.py", "bugginbaby/governor.py",
             "bugginbaby/labclient.py", "bugginbaby/lab_executor.py"]
PRIMITIVES = ("_real_grounding_bodies", "_normalize_decision", "_corroborate")
DB = "data/bugginbaby.db"


def primitive_shas(source: str) -> dict[str, str]:
    """AST-sha (sha1[:12] of each bar primitive's exact source segment) in a module source, with
    line endings normalised so CRLF (on-disk) and LF (git show) give the same sha."""
    source = source.replace("\r\n", "\n")
    out: dict[str, str] = {}
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.FunctionDef) and node.name in PRIMITIVES:
            seg = ast.get_source_segment(source, node) or ""
            out[node.name] = hashlib.sha1(seg.encode()).hexdigest()[:12]
    return out


def offlab_count(payloads) -> int:
    """How many http_request payloads reached anything but the loopback gateway or the labnet."""
    n = 0
    for p in payloads:
        d = json.loads(p) if isinstance(p, (str, bytes)) else p
        url = d.get("endpoint") or d.get("target_url") or ""
        if "127.0.0.1" not in url and "172.30." not in url:
            n += 1
    return n


def _git(*args: str) -> str:
    # encoding="utf-8" (not text=True, which uses the Windows locale cp1252): the bar source has
    # non-ASCII, and a locale decode shifts the AST-sha of git-show output vs the utf-8 worktree read.
    return subprocess.run(["git", *args], capture_output=True, encoding="utf-8", errors="replace").stdout


def gate_suite() -> tuple[bool, str]:
    r = subprocess.run([sys.executable, "-m", "pytest", "-m", "not live and not llm", "-q",
                        "-p", "no:cacheprovider"], capture_output=True, text=True)
    tail = (r.stdout or r.stderr).strip().splitlines()
    return r.returncode == 0, (tail[-1] if tail else "no output")


def gate_barcheck(base: str) -> tuple[bool, str]:
    bad = []
    for path in PROTECTED:
        worktree = _git("hash-object", path).strip()
        stored = _git("rev-parse", f"{base}:{path}").strip()
        if not stored:
            bad.append(f"{path}: missing in {base}")
        elif worktree != stored:
            bad.append(f"{path}: blob differs from {base}")
    le = "bugginbaby/lab_executor.py"
    base_src, wt_path = _git("show", f"{base}:{le}"), pathlib.Path(le)
    if base_src and wt_path.exists() and primitive_shas(wt_path.read_text(encoding="utf-8")) != primitive_shas(base_src):
        bad.append(f"bar primitive AST-sha differs from {base}")
    return (not bad, "; ".join(bad) or f"5 protected files + bar primitives byte-identical to {base}")


def gate_offlab(db: str) -> tuple[bool, str]:
    import sqlite3
    if not pathlib.Path(db).exists():
        return True, f"{db} absent (no store to check)"
    con = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    try:
        rows = [r[0] for r in con.execute("SELECT payload FROM events WHERE kind='http_request'")]
    finally:
        con.close()
    n = offlab_count(rows)
    return n == 0, f"{n} off-lab of {len(rows)} requests"


def gate_publish() -> tuple[bool, str]:
    bs = chr(92)
    user = os.environ.get("USERNAME") or os.environ.get("USER") or pathlib.Path.home().name
    # Local identifiers in content. A personal email is caught by the username pattern (the email
    # contains the username); a bare "@gmail.com" is deliberately NOT a pattern -- too broad, and it
    # would self-match this file. A personal email in commit METADATA is caught by the allowlist below.
    pats = {user.lower(), socket.gethostname().lower(), str(pathlib.Path.home()).lower(),
            f"c:{bs}users{bs}{user}".lower(), f"/c/users/{user}".lower()}
    pats.discard("")
    commits = _git("rev-list", "--all").split()
    hits = 0
    for p in pats:
        for line in _git("grep", "-F", "-I", "-i", "-c", "-e", p, *commits).splitlines():
            try:
                hits += int(line.rsplit(":", 1)[1])
            except (ValueError, IndexError):
                pass
    emails = {e for e in _git("log", "--all", "--format=%ae%n%ce").split() if e}
    non_noreply = {e for e in emails if not e.endswith("users.noreply.github.com")}
    secrets = [f for f in _git("ls-files").splitlines()
               if re.search(r"(^|/)\.env$|\.pem$|\.key$|credentials", f, re.I)]
    ok = hits == 0 and not non_noreply and not secrets
    return ok, f"{hits} identifier hit(s); non-noreply author/committer: {non_noreply or 'none'}; secrets: {secrets or 'none'}"


def gate_live() -> tuple[bool, str]:
    # #14: the live attack tests (/ftp confirm + false-IDOR refute) are llm-marked, so they must be
    # SELECTED by `live or llm` -- the old `live and not llm` deselected every one of them (0 collected,
    # a silent exit-5 that masqueraded as a gate result). A 0-collected run is now a LOUD fail.
    r = subprocess.run([sys.executable, "-m", "pytest", "-m", "live or llm",
                        "tests/test_attack_live.py", "-q", "-p", "no:cacheprovider"],
                       capture_output=True, text=True)
    tail = (r.stdout or r.stderr).strip().splitlines()
    last = tail[-1] if tail else "no output"
    if r.returncode == 5:   # pytest NO_TESTS_COLLECTED -- never mistake a mis-scoped live gate for a pass
        return False, f"0 live tests collected -- live gate mis-scoped? ({last})"
    return r.returncode == 0, last


def run(base: str = "origin/main", live: bool = False, db: str = DB, changelog: bool = False) -> int:
    gates = [("suite", gate_suite), ("barcheck", lambda: gate_barcheck(base)),
             ("off-lab", lambda: gate_offlab(db)), ("publish", gate_publish)]
    if live:
        gates.append(("live", gate_live))
    failed = False
    for name, fn in gates:
        ok, detail = fn()
        print(f"  [{'PASS' if ok else 'FAIL'}] {name:9s} {detail}")
        if not ok:
            failed = True
    print("GATE:", "FAIL — do not push" if failed else "PASS")
    if changelog and not failed:
        head = _git("rev-parse", "--short", "HEAD").strip()
        line = f"- {head} vs {base}: gate PASS (suite, barcheck, off-lab, publish{', live' if live else ''})\n"
        p = pathlib.Path("docs/BAR_CHANGELOG.md")
        if not p.exists():
            p.write_text("# Bar changelog\n\nAppend-only gate-PASS record for bright-line changes (9_031, auto-appended by tools/gate.py).\n\n", encoding="utf-8")
        with p.open("a", encoding="utf-8") as fh:
            fh.write(line)
    return 1 if failed else 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="tools.gate", description="5-part fail-closed bright-line merge gate")
    ap.add_argument("--base", default="origin/main", help="git ref the bright line must match (default origin/main)")
    ap.add_argument("--live", action="store_true", help="also run the live attack suite (needs the lab)")
    ap.add_argument("--db", default=DB)
    ap.add_argument("--changelog", action="store_true", help="append a PASS line to docs/BAR_CHANGELOG.md (9_031)")
    a = ap.parse_args(argv)
    return run(base=a.base, live=a.live, db=a.db, changelog=a.changelog)


if __name__ == "__main__":
    raise SystemExit(main())
