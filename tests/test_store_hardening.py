"""Adversarial hardening of the Store's path construction (hardening 2026-11-05).

save_report builds notebook/<_slug(target)>/<run_id>/<agent>.md. The agent is
guarded by _AGENT, but _slug keeps dots and strips only underscores, so targets
like "..", "../", "..\\" normalise to exactly "..", a path-traversal component
that writes the report OUTSIDE the notebook subtree. _slug's contract is to
return one safe path component; a dot/traversal component is a defect.
"""
import os
import re

import pytest

from bugginbaby.store import Store, _slug

pytestmark = pytest.mark.anyio

TRAVERSAL = ["..", ".", "../", "..\\", "...", "....", "__..__", "  ..  ", "/../", "./.",
             "\\..\\", "..//", "...."]


@pytest.mark.parametrize("target", TRAVERSAL)
async def test_slug_is_a_safe_single_component(target):
    s = _slug(target)
    assert s not in ("", ".", ".."), f"_slug({target!r})={s!r} is a dot/traversal component"
    assert not re.fullmatch(r"\.+", s), f"_slug({target!r})={s!r} is all dots"
    assert "/" not in s and "\\" not in s and os.sep not in s


async def test_slug_keeps_legitimate_internal_dots():
    for t in ("http://172.30.0.10:3000/", "172.30.0.10", "http://127.0.0.1:3000/rest/x"):
        s = _slug(t)
        assert "." in s and ".." not in s, f"_slug({t!r})={s!r} lost or mangled its octets"


async def test_save_report_never_escapes_the_notebook(tmp_path):
    store = await Store.open(tmp_path)
    try:
        run_id = await store.start_run("http://172.30.0.10:3000/")
        for n, bad in enumerate(("..", "../", "..\\")):
            report = {"target": bad, "vuln_class": "x", "persona": "y", "hypothesis": "h"}
            path = await store.save_report(run_id, f"x.y_{n}", report)  # distinct agent: avoid report-id PK reuse
            nb = store.notebook.resolve()
            assert nb == path.resolve() or nb in path.resolve().parents, \
                f"report with target={bad!r} written to {path}, outside notebook {nb}"
    finally:
        await store.close()
