"""Per-folder README generator (tools/gen_readmes.py, open-source prep).

Walks the source tree and scaffolds one README.md per source folder: a "Why this exists" line plus a
one-line overview per file, taken from each file's own docstring/leading comment (accurate from the code,
not guessed). Skips .git, venvs, data/, node_modules, .review-demo, __pycache__ and build artifacts, and
folders that contain no source files. Read/write of docs only; no network, no bugginbaby import.
"""
from pathlib import Path

from tools import gen_readmes as gr


def test_file_overview_reads_py_docstring(tmp_path):
    p = tmp_path / "m.py"
    p.write_text('"""First line of the docstring.\n\nmore."""\nx = 1\n', encoding="utf-8")
    assert gr.file_overview(p) == "First line of the docstring."


def test_file_overview_blank_without_docstring(tmp_path):
    p = tmp_path / "m.py"
    p.write_text("x = 1\n", encoding="utf-8")
    assert gr.file_overview(p) == ""


def test_file_overview_reads_yaml_comment(tmp_path):
    p = tmp_path / "c.yaml"
    p.write_text("# What this config is for\nkey: value\n", encoding="utf-8")
    assert gr.file_overview(p) == "What this config is for"


def test_folder_readme_has_why_and_a_file_table():
    md = gr.folder_readme("tools", [("instruments.py", "the read-only instruments"), ("x.py", "")])
    assert "# tools" in md and "Why this exists" in md
    assert "`instruments.py`" in md and "the read-only instruments" in md


def test_generate_scaffolds_and_skips_excluded_and_empty(tmp_path):
    (tmp_path / "pkg").mkdir()
    (tmp_path / "pkg" / "a.py").write_text('"""Module A."""\n', encoding="utf-8")
    (tmp_path / "pkg" / "__pycache__").mkdir()
    (tmp_path / "pkg" / "__pycache__" / "a.pyc").write_text("junk", encoding="utf-8")
    (tmp_path / "data").mkdir()
    (tmp_path / "data" / "store.db").write_text("x", encoding="utf-8")
    (tmp_path / "empty").mkdir()                              # no source files
    (tmp_path / "ARCHITECTURE").mkdir()                       # hand-authored docs artifact — must be skipped
    (tmp_path / "ARCHITECTURE" / "GRAPH_REPORT.md").write_text("# graph\n", encoding="utf-8")
    written = gr.generate(tmp_path, roots=["pkg", "data", "empty", "ARCHITECTURE"])
    rels = {Path(w).relative_to(tmp_path).as_posix() for w in written}
    assert "pkg/README.md" in rels                            # has a source file
    assert "data/README.md" not in rels                       # excluded dir
    assert "empty/README.md" not in rels                      # no source files
    assert "pkg/__pycache__/README.md" not in rels            # excluded dir
    assert "ARCHITECTURE/README.md" not in rels               # excluded — don't clobber the hand-authored doc
    body = (tmp_path / "pkg" / "README.md").read_text(encoding="utf-8")
    assert "`a.py`" in body and "Module A." in body


def test_generate_preserves_a_filled_why_but_refreshes_the_table(tmp_path):
    (tmp_path / "pkg").mkdir()
    (tmp_path / "pkg" / "a.py").write_text('"""Module A now."""\n', encoding="utf-8")
    (tmp_path / "pkg" / "README.md").write_text(
        "# pkg\n\n> **Why this exists:** the real reason, written by hand.\n> second line of the reason.\n\n"
        "| File | Overview |\n|---|---|\n| `old.py` | stale row |\n", encoding="utf-8")
    gr.generate(tmp_path, roots=["pkg"])
    body = (tmp_path / "pkg" / "README.md").read_text(encoding="utf-8")
    assert "the real reason, written by hand." in body and "second line of the reason." in body  # why kept
    assert "`a.py`" in body and "Module A now." in body        # table refreshed from current files
    assert "old.py" not in body and "TODO: one line" not in body


def test_generate_uses_placeholder_when_no_existing_filled_why(tmp_path):
    (tmp_path / "pkg").mkdir()
    (tmp_path / "pkg" / "a.py").write_text('"""A."""\n', encoding="utf-8")
    gr.generate(tmp_path, roots=["pkg"])
    assert "TODO: one line" in (tmp_path / "pkg" / "README.md").read_text(encoding="utf-8")
