"""The Review UI server must stay inbound and loopback-only — the standing guarantee behind the one
approved allowlist entry for review/app.py. It binds 127.0.0.1 and imports no target-reaching
capability (LabClient, governor, httpx, socket). Checks are AST-based over the source (so the
docstring's own mention of those names is not a false positive) and need neither fastapi installed
nor the server running."""
import ast
from pathlib import Path

APP = Path(__file__).resolve().parents[1] / "bugginbaby" / "review" / "app.py"
TREE = ast.parse(APP.read_text(encoding="utf-8"))


def _imports():
    names = set()
    for n in ast.walk(TREE):
        if isinstance(n, ast.Import):
            names |= {a.name for a in n.names}
        elif isinstance(n, ast.ImportFrom) and not n.level:
            names.add(n.module or "")
    return names


def _name_used(name):
    return any(isinstance(n, ast.Name) and n.id == name for n in ast.walk(TREE))


def test_server_imports_no_target_reaching_capability():
    imp = _imports()
    for banned in ("httpx", "requests", "socket", "ssl", "http.client", "urllib.request"):
        assert banned not in imp, f"review/app.py imports {banned} — it must make no outbound request"
    assert not any(m.startswith("bugginbaby.labclient") or m.startswith("bugginbaby.governor") for m in imp), \
        "review/app.py imports a target-reaching module (labclient/governor)"
    assert not _name_used("LabClient") and not _name_used("govern"), \
        "review/app.py references a target-reaching capability in code"


def test_server_binds_loopback_only():
    runs = [n for n in ast.walk(TREE) if isinstance(n, ast.Call)
            and isinstance(n.func, ast.Attribute) and n.func.attr == "run"]
    assert runs, "no uvicorn.run(...) call found in review/app.py"
    hosts = [kw.value.value for r in runs for kw in r.keywords
             if kw.arg == "host" and isinstance(kw.value, ast.Constant)]
    assert hosts == ["127.0.0.1"], f"uvicorn.run must bind host='127.0.0.1' (never 0.0.0.0); got {hosts}"


def test_server_reads_through_readonly_review_data():
    # it reads the store through ReviewData (sqlite3 mode=ro) and never writes
    assert _name_used("ReviewData")
