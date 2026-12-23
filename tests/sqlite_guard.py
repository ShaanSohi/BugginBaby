"""Connection-hygiene guard: detect a sqlite3 connection gc'd without close().

FH9 9_022 / issue #1. Each guard installs a Connection subclass factory that records every open
and its close; a weakref.finalize fires when a connection is garbage-collected and reports a leak
if close() never popped it. conftest runs one session guard and fails the suite if any connection
leaked. Guards call the real connect directly, so a nested guard (the self-test) never pollutes
the session guard's tally.
"""
import gc
import sqlite3
import traceback
import weakref

_REAL_CONNECT = sqlite3.connect  # captured once, before any guard installs


class ConnLeakGuard:
    def __init__(self) -> None:
        self._open: dict[int, str] = {}
        self._leaks: list[str] = []
        self._saved = None
        guard = self

        class _Tracked(sqlite3.Connection):
            def close(self):
                guard._open.pop(id(self), None)
                super().close()

        self._factory = _Tracked

    def _connect(self, *args, **kwargs):
        kwargs.setdefault("factory", self._factory)
        con = _REAL_CONNECT(*args, **kwargs)
        if isinstance(con, self._factory):
            tb = "".join(traceback.format_stack()[-6:-1])
            self._open[id(con)] = tb
            weakref.finalize(con, self._on_final, id(con), tb)
        return con

    def _on_final(self, con_id: int, tb: str) -> None:
        if self._open.pop(con_id, None) is not None:
            self._leaks.append(tb)

    def install(self) -> None:
        self._saved = sqlite3.connect
        sqlite3.connect = self._connect

    def uninstall(self) -> None:
        if self._saved is not None:
            sqlite3.connect = self._saved
            self._saved = None

    def leaks(self) -> list[str]:
        for _ in range(2):
            gc.collect()
        return list(self._leaks)
