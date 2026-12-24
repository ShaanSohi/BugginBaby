"""Tests for the sqlite connection-leak guard (9_022, issue #1)."""
import gc
import sqlite3
import warnings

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
