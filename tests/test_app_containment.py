"""The lab-mode app process must stay inbound + loopback-only — the standing guarantee behind the app's
import-allowlist entries. Every bugginbaby/app file imports no target-reaching capability (LabClient,
governor, httpx, socket, ...); `subprocess` is confined to the one launcher (app/launch.py); nothing binds
0.0.0.0. AST/source based (so a docstring mentioning a name is not a false positive); no server runs.
"""
import ast
from pathlib import Path

APP = Path(__file__).resolve().parents[1] / "bugginbaby" / "app"
FILES = sorted(APP.glob("*.py"))

BANNED_IMPORTS = ("httpx", "requests", "socket", "ssl", "http.client", "urllib.request")


def _tree(p):
    return ast.parse(p.read_text(encoding="utf-8"))


def _imports(tree):
    names = set()
    for n in ast.walk(tree):
        if isinstance(n, ast.Import):
            names |= {a.name for a in n.names}
        elif isinstance(n, ast.ImportFrom) and not n.level:
            names.add(n.module or "")
    return names


def test_no_app_file_imports_a_target_reaching_capability():
    for p in FILES:
        imp = _imports(_tree(p))
        for banned in BANNED_IMPORTS:
            assert banned not in imp, f"{p.name} imports {banned} — the UI process must make no outbound request"
        assert not any(m.startswith("bugginbaby.labclient") or m.startswith("bugginbaby.governor") for m in imp), \
            f"{p.name} imports a target-reaching module (labclient/governor)"


def test_no_app_file_references_labclient_or_govern():
    for p in FILES:
        assert not any(isinstance(n, ast.Name) and n.id in ("LabClient", "govern")
                       for n in ast.walk(_tree(p))), f"{p.name} references a target-reaching capability in code"


def test_subprocess_is_confined_to_the_launcher():
    for p in FILES:
        if "subprocess" in _imports(_tree(p)):
            assert p.name == "launch.py", f"subprocess must be confined to launch.py, found in {p.name}"


def test_nothing_binds_0_0_0_0_and_entrypoint_is_loopback():
    assert '"127.0.0.1"' in (APP / "__main__.py").read_text(encoding="utf-8")
    for p in FILES:
        assert "0.0.0.0" not in p.read_text(encoding="utf-8"), f"{p.name} must never bind 0.0.0.0"
