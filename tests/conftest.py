import collections

import pytest

from sqlite_guard import ConnLeakGuard


@pytest.fixture
def anyio_backend():
    """Async tests (@pytest.mark.anyio) run on asyncio only — the backend the pool uses."""
    return "asyncio"


# Connection-hygiene guard (9_022 / issue #1): fail the suite if any sqlite3 connection is
# garbage-collected without close(). One guard for the whole session.
_conn_guard = ConnLeakGuard()


def pytest_configure(config):
    _conn_guard.install()


def pytest_sessionfinish(session, exitstatus):
    _conn_guard.uninstall()
    leaks = _conn_guard.leaks()
    if not leaks:
        return
    groups = collections.Counter(leaks)
    lines = [f"\n[sqlite-leak-guard] {len(leaks)} sqlite connection(s) gc'd without close():"]
    for tb, n in groups.most_common(12):
        lines.append(f"  ---- x{n} ----\n{tb}")
    print("\n".join(lines))
    if session.exitstatus == 0:
        session.exitstatus = 1
