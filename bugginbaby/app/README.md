# `bugginbaby.app` — the lab-mode desktop app (M-APP)

One offline, loopback-only app that puts the three operator surfaces — **Launch** a run, **Live-watch** it,
**Review** finished runs — in a browser, without widening the outbound-to-target containment story.

> **Held for review.** This package lives on the `app-lab-mode` branch and is **not merged**. The one new
> web-triggerable authority surface — `POST /api/launch` — is flagged below for the reviewer.

## What it is

A FastAPI server bound to `127.0.0.1`, wrapped by PyInstaller into one executable per OS. The UI process is
**read-only on the store and imports no `LabClient`/`governor`**. Launching a run **spawns the existing
governed pipeline (`python -m bugginbaby swarm …`) as a separate subprocess** — all outbound-to-target traffic
stays behind the governor + `LabClient` in that child, never in the UI. There is **no field-target dispatch
path**.

## The three surfaces (the loop: launch → live-watch → findings)

1. **Launch** — pick a registered **lab** target, a **roster**, and a **request budget** (recon dials per
   ideator). `POST /api/launch` validates the target is a lab target and the roster is a registered one,
   clamps the budget, then spawns `python -m bugginbaby swarm <target> --roster <r> --max-requests <n>`.
   A disabled, **gated** "Field mode" affordance makes the M8-only status explicit (no dispatch path).
2. **Live-watch** — a read-only websocket (`/ws/live`) tails the active run's events and streams the stage
   bar, the agent-action feed (the same `watch_live` rendering), and the **off-lab containment guard as a
   first-class element — green at 0, red otherwise**. It auto-reconnects. Recent runs show live status and a
   **Stop** control (terminates only a child this app spawned). When a run finishes, a **View findings** CTA
   closes the loop.
3. **Review** — the existing read-only review SPA, embedded and deep-linked (`/review/?run=<id>&view=findings`)
   so a finished run's confirmed findings open in place.

## Containment (what keeps this safe)

- The UI process imports **no** `governor`/`LabClient` and makes **no** outbound-to-target request. Asserted by
  `tests/test_app_containment.py` (AST).
- `POST /api/launch` only **spawns** the governed pipeline; the **governor in the child is the real gate**. The
  launcher re-validates the target is a lab target (defense in depth) and rejects anything else before spawning.
- **Stop/list add no authority**: `terminate_run` reaches only a child this app started (`Popen.terminate`,
  no extra import); `/api/stop` returns 404 for any run it did not launch.
- Every server binds `127.0.0.1` only.

## Files

| File | Role | Import-allowlist entry (`tests/test_labclient.py`) |
|---|---|---|
| `__main__.py` | entrypoint: uvicorn on loopback + open browser (skippable via `BUGGINBABY_APP_NO_BROWSER=1`) | `uvicorn`, `webbrowser` |
| `server.py` | the FastAPI app: review API reuse, launch, lifecycle, `/ws/live`, static mounts | `fastapi`, `fastapi.staticfiles`, `uvicorn` |
| `launch.py` | lab-target validation + `subprocess.Popen` of the governed pipeline — **the flagged surface** | `subprocess` |
| `live.py` | read-only live tail (stdlib `sqlite3`) | — |
| `static/` | the apple-design shell (`index.html`, `app.css`, `app.js`) | — |

The allowlist entries above are the **minimal** per-file set; run config (roster/budget) and the run lifecycle
(status/stop/findings) added **no** new entries.

## Run it

```bash
# dev (from the repo root, lab + Ollama up for a real run):
python -m bugginbaby.app                     # boots 127.0.0.1:8000, opens the browser

# packaged (one file, per OS):
pip install -r requirements.txt -r requirements-build.txt
pyinstaller bugginbaby/app.spec              # -> dist/bugginbaby-app[.exe]
./dist/bugginbaby-app                        # double-click it; BUGGINBABY_APP_NO_BROWSER=1 boots headless
```

The GitHub Actions matrix in `.github/workflows/build.yml` builds the one-file artifact on
windows/macos/ubuntu.

## For the reviewer

- **`POST /api/launch`** — the one new web-triggerable authority. Verify it rejects every non-lab target and
  every unregistered roster, clamps the budget, spawns only `python -m bugginbaby swarm …`, and imports no
  governor/LabClient (the governor in the child stays the real gate).
- **Import-allowlist** — confirm each `PER_FILE` entry above is the minimal one for its file.
- **No LabClient/governor import in the UI** — `tests/test_app_containment.py`.
