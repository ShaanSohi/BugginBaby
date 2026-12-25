"""Tests for the sqlite connection-leak guard (9_022, issue #1)."""
import gc
import pathlib
import sqlite3
import tomllib
import warnings

import pytest

from sqlite_guard import ConnLeakGuard


def test_flags_connection_gc_without_close():
    g = ConnLeakGuard()
    g.install()
    try:
        with warnings.catch_warnings():
            # the leak here is INTENTIONAL (it proves the guard flags it); force its GC inside this
            # suppressed scope so its native sqlite ResourceWarning is consumed HERE and never escapes to
            # the suite as an intermittent unraisable (PytestUnraisableExceptionWarning) warning.
            warnings.simplefilter("ignore", ResourceWarning)
            sqlite3.connect(":memory:")  # opened, no ref kept -> gc'd unclosed = a leak
            gc.collect()
            assert len(g.leaks()) == 1
    finally:
        g.uninstall()


def test_ignores_closed_connection():
    g = ConnLeakGuard()
    g.install()
    try:
        c = sqlite3.connect(":memory:")
        c.close()
        del c
        assert g.leaks() == []
    finally:
        g.uninstall()


# --- issue #8: the GC-time unraisable promotion is scoped to db connections, not EVERY unraisable ---

def test_unraisable_promotion_is_scoped_to_db_connections():
    """#8: the PytestUnraisableExceptionWarning promotion must be message-scoped to db-connection leaks,
    never a blanket error::pytest.PytestUnraisableExceptionWarning -- otherwise a benign third-party GC-time
    unraisable (an unclosed socket/file finalized inside a dependency) false-reds CI. The ConnLeakGuard above
    is the PRIMARY sqlite detector (it forces gc.collect at sessionfinish), so scoping this warning backstop
    cannot miss a real sqlite leak."""
    fw = tomllib.loads(pathlib.Path("pyproject.toml").read_text(encoding="utf-8"))[
        "tool"]["pytest"]["ini_options"]["filterwarnings"]
    unraisable = [f for f in fw if "PytestUnraisableExceptionWarning" in f]
    assert unraisable, "the GC-time db-leak backstop filter must still exist"
    for f in unraisable:
        assert f != "error::pytest.PytestUnraisableExceptionWarning", \
            "blanket unraisable promotion reds CI on ANY GC-time unraisable (issue #8)"
        assert f.startswith("error:") and "database connection" in f, f


def test_db_connection_unraisable_is_still_promoted_to_error():
    """The 9_023 guarantee survives narrowing: a GC-time db-connection leak (the guard's _Tracked connection,
    re-wrapped by pytest as 'Exception ignored while finalizing database connection ...') is still promoted to
    an error by the scoped filter."""
    with pytest.raises(pytest.PytestUnraisableExceptionWarning):
        warnings.warn("Exception ignored while finalizing database connection <X>",
                      pytest.PytestUnraisableExceptionWarning)
