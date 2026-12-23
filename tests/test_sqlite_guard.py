"""Tests for the sqlite connection-leak guard (9_022, issue #1)."""
import sqlite3

from sqlite_guard import ConnLeakGuard


def test_flags_connection_gc_without_close():
    g = ConnLeakGuard()
    g.install()
    try:
        sqlite3.connect(":memory:")  # opened, no ref kept -> gc'd unclosed = a leak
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
