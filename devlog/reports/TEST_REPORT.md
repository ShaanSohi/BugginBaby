# TEST_REPORT.md — test-run findings (diagnosed, NOT fixed)

**Run:** 2026-11-13, ~01:20-01:25 EST (autonomous nightmode).
**Interpreter:** `.venv/Scripts/python.exe` (Python 3.14.4, pytest 9.2.0, anyio 4.16.0).
**Scope:** ran the test suite only. **No source was changed. No fix was applied.** This file is a hand-off so the fixes can be decided and done next. Nothing here touches the STOP LIST.

---

## Summary

| | |
|---|---|
| Default suite | **557 passed, 0 failed, 0 skipped** (37 deselected), ~10.5s |
| Collection | clean — 594 collected, no import/collection errors |
| Flakiness | **none** — two identical runs (10.68s / 10.38s), same 557 pass |
| First-party deprecations | **none** (Python 3.14) — our code is warning-clean |
| Findings to triage | **2** (one Medium, one Low/infra) + unverified env-gated tests |

The suite is green and stable. The two findings below are **latent** — they do not fail the default run, which is exactly why they are worth recording before they bite.

**How the default run is configured** (`pyproject.toml` `[tool.pytest.ini_options]`):
`addopts = "-m 'not live and not llm' -p no:langsmith_plugin"` — so `live` (needs the Docker lab) and `llm` (needs Ollama) tests are deselected by default. That is correct for autonomous runs; it also means those 37 tests were **not verified in this pass** (see Note C).

---

## Finding 1 — Medium — Unclosed socket / resource leak around `LabClient` in a test

**Where:** `tests/test_labclient.py::test_ignores_proxy_env_with_real_transport` (test at line 122) and its fixture `loopback_server` (lines 99-119).

**Symptom (repro):**
```
.venv/Scripts/python.exe -m pytest -q -W error::ResourceWarning
```
```
PytestUnraisableExceptionWarning: Exception ignored while finalizing socket
  <socket.socket fd=700, family=2, type=1, proto=0, laddr=('127.0.0.1', 61019)>
ResourceWarning: unclosed <socket.socket fd=700 ... laddr=('127.0.0.1', 61019)>
  (raised during loopback_server fixture teardown)
557 passed, 37 deselected, 1 warning
```
It does **not** fail the default suite (ResourceWarning is not an error by default); it surfaces only when ResourceWarnings are promoted. This test is also the slowest teardown in the suite (~0.50s, per `--durations`), consistent with a real socket being left to time out.

**Diagnosis (two distinct causes, likely both):**
1. **The test never closes the `LabClient`.** `laddr=('127.0.0.1', 61019)` is an *ephemeral client port*, not the server's listening port — so the leaked socket is the **client-side connection**. The test does `client = LabClient(...)` (real transport, real connection to the loopback server), makes one GET, and never closes `client`. `LabClient` wraps an `httpx.Client` (`_http`) whose connection pool keeps that socket open until GC finalizes it.
2. **The `loopback_server` fixture calls `srv.shutdown()` but never `srv.server_close()`.** `shutdown()` stops the `serve_forever` loop; it does **not** close the listening socket. (This is a second, separate leak even if it's not the one the warning named this run.)

**Why it matters beyond the test (the real question to answer):** does `LabClient` expose and encourage a close path — a `.close()` / `__enter__`/`__exit__` context manager — and do the **product** callers actually use it? If long-running runs construct `LabClient`s and never close them, this same leaked-connection pattern is a product-level socket/fd leak, not just test hygiene. That is the thing to check first; the test is only how it surfaced.

**Suggested fix directions (NOT applied — your call):**
- Fixture: wrap in `try/finally` and add `srv.server_close()` after `srv.shutdown()`.
- Test: close the client — `client.close()` in a `finally`, or support/use `with LabClient(...) as client:`.
- Product: confirm `LabClient` has a documented close/context-manager path and that every caller closes it (or uses `with`). If it doesn't, that's the actual fix and the test should then use it.
- Optional CI guard once clean: add `-W error::ResourceWarning` (see the caveat in Finding 2 about why `-W error` globally isn't drop-in yet).

---

## Finding 2 — Low / infra — Third-party `langchain_core`/`langsmith` uses an API removed in Python 3.16

**Where:** dependency, not our code — `langsmith/_internal/_beta_decorator.py` calls `asyncio.iscoroutinefunction`, pulled in transitively via `langchain_core`.

**Symptom (repro):**
```
.venv/Scripts/python.exe -m pytest -q -W error::DeprecationWarning
```
```
DeprecationWarning: 'asyncio.iscoroutinefunction' is deprecated and slated for
  removal in Python 3.16; use inspect.iscoroutinefunction() instead
Interrupted: 6 errors during collection (all the same cause)
```
Currently **harmless at runtime** — `pyproject.toml` already filters exactly this warning:
`filterwarnings = ["ignore:.asyncio.iscoroutinefunction. is deprecated:DeprecationWarning:langsmith.*"]`. So the default suite is clean.

**Why it's worth recording:**
1. **Future hard break.** On Python 3.16 this stops being a warning and becomes a removed symbol — whatever langchain/langsmith version is pinned will fail to import until upgraded.
2. **Blocks `-W error` as a CI gate.** You can't turn on strict-warnings CI without re-adding this ignore on the command line, or it fails at collection (as above).
3. **Signal about the dependency.** The `addopts` already carry `-p no:langsmith_plugin` (langsmith registers an unwanted pytest plugin that's being disabled). Between that and this deprecation, langsmith/langchain is pulling weight in the test path. Worth a look at whether it's actually needed at test time, or only in the live/llm paths.

**Suggested fix directions (NOT applied):**
- Upgrade `langchain-core`/`langsmith` to a release that uses `inspect.iscoroutinefunction` (check current versions before Python 3.16).
- Or keep the filter and track it as known dependency debt.
- Or, if langsmith isn't needed for first-party tests, scope the dependency so it isn't imported during collection.

---

## Note C — Env-gated tests NOT verified this pass (not a finding, a gap)

37 tests are deselected by default because they need external services:
- **`live`** (`test_attack_live.py`, `test_conference_live.py`, `test_lab_live.py`, and other `@pytest.mark.live`) — need the Docker lab (`docker compose up -d --wait`).
- **`llm`** (`@pytest.mark.llm`) — call the real local model via Ollama (minutes, slow).

I did **not** start Docker or Ollama (network/lab out of scope for autonomous nightmode), so these paths are **unverified** in this report. They collect cleanly (no import errors). Verifying them is a human-watched step — it pairs with the "first real end-to-end run" that the firehose flags as the true #1.

---

## Verified clean (for the record)

- No test failures, no flakiness across 2 runs, no skips, no xfails.
- No first-party deprecation warnings on Python 3.14.4 (only the third-party one in Finding 2).
- Collection is clean across all 594 tests including the deselected ones.

## Optional: tests that don't exist yet (observations, not failures)

These aren't bugs — they're coverage gaps noticed while reading, listed only so triage has them:
- A **partial/crashed-run** reader test (events stop mid-run) — `extract.py` / review currently assume complete runs (cf. firehose §88).
- A **replay-determinism** property test (render the same run twice -> byte-identical) for `views.py` (cf. firehose §104).
- A **resource-closure** assertion once Finding 1 is resolved, to keep it from regressing.

---

*Method: `pytest -ra --durations=12` (baseline), a second bare run (flakiness), `-W error::DeprecationWarning`/`-W error::PendingDeprecationWarning` (deprecation probe), and `-W error::ResourceWarning` (leak probe). Logs are in the session scratchpad. Diagnosed only — no source edited, no fix applied, nothing committed.*
