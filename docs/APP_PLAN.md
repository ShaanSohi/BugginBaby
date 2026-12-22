# BugginBaby Lab-Mode App — Plan & Spec (M-APP)

**Goal:** A cross-platform, browser-launch desktop app that puts the three operator surfaces — LAUNCH a run,
LIVE-WATCH it, REVIEW finished runs — in one offline application, without widening the outbound-to-target
containment story.

**Architecture:** A FastAPI server bound to `127.0.0.1` (reusing the existing `fastapi`/`uvicorn`/`websockets`
runtime deps + stdlib `webbrowser`), wrapped by PyInstaller into one executable per OS. The UI process is
**read-only on the store and imports no LabClient/governor**. Launching a run **spawns the existing governed
pipeline (`python -m bugginbaby swarm …`) as a separate subprocess**; all outbound-to-target traffic stays
behind the governor + LabClient in that child, never in the UI. No field-target dispatch path exists.

**Tech stack:** Python, FastAPI, uvicorn, Starlette WebSocket (via `fastapi`), SQLite (read-only), stdlib
`webbrowser`/`subprocess`/`threading`; PyInstaller (build-only) + GitHub Actions build matrix.

**Spec source:** the 2026-12-23 forward-build task; this doc is the agreed spec the branch `app-lab-mode` builds
against. Status tracked in `Creative Ideas/01-immediate.md` (M-APP).

---

## Global Constraints (every task inherits these)
- **Bright line:** do not modify `verdict.py`, `conference.py`, `governor.py`, `labclient.py`, the bar functions,
  or the confirm-GATE block. The app imports **none** of governor/LabClient in the UI process.
- **Containment:** off-lab request count MUST stay 0. The UI makes no outbound-to-target request. Launching only
  spawns the governed pipeline as a subprocess; the governor is the real gate; `/api/launch` additionally rejects
  any non-lab target (defense in depth). No field dispatch anywhere.
- **No new runtime deps:** reuse `fastapi==0.162.0`, `uvicorn==0.54.0`, `websockets==17.4`, stdlib. `pyinstaller`
  is a **build-only** dependency.
- **Loopback only:** every server binds `host="127.0.0.1"`, never `0.0.0.0`.
- **Import allowlist (safeguard):** `tests/test_labclient.py` scans every `bugginbaby/**.py` against a per-file
  allowlist. The new app files add minimal entries (`fastapi`/`uvicorn` for the server, `webbrowser` for the
  entrypoint, `subprocess` for the launcher). This widening is **held on the branch for review** — it never
  lands on main — and is flagged in the report alongside `/api/launch`.
- **Test-first; full suite green before every commit. All app code HELD on `app-lab-mode` (nothing to main).**

## Containment architecture

```mermaid
flowchart LR
  subgraph UIP["UI process (python -m bugginbaby.app) — 127.0.0.1, READ-ONLY"]
    BR["operator browser\n(webbrowser.open)"]
    SRV["FastAPI server\n(fastapi + uvicorn)"]
    LIVE["live.py\n(sqlite3 read-only tail)"]
    LAUNCH["launch.py\n(validate lab target + subprocess.Popen)"]
    RO["review.data.ReviewData\n(sqlite3 mode=ro)"]
  end
  STORE[("data/bugginbaby.db\n(SQLite)")]
  subgraph CHILD["governed pipeline (separate subprocess)"]
    SWARM["python -m bugginbaby swarm <lab target>"]
    GOV["governor.decide\n(the REAL gate: default-deny)"]
    LC["LabClient\n(single outbound chokepoint)"]
  end
  TGT[["lab target\n(sealed labnet, via loopback gateway)"]]

  BR <-->|"HTTP + WebSocket (loopback)"| SRV
  SRV --> LIVE --> |read| STORE
  SRV --> RO --> |read| STORE
  SRV --> LAUNCH -->|"spawn (no authority of its own)"| SWARM
  SWARM --> GOV --> LC -->|"only if LAB"| TGT
  SWARM -->|write events/reports| STORE

  classDef ro fill:#e8f5e9,stroke:#2e7d32;
  classDef danger fill:#ffebee,stroke:#c62828;
  class LIVE,RO,SRV ro;
  class LC,GOV danger;
```

The UI process has **no edge to the target** — the only outbound-to-target arrow originates in the child
subprocess, behind the governor and LabClient. `launch.py` can start a child but adds no authority: the child
re-governs every request. (The codebase dependency graph is generated separately via graphify for the OSS prep.)

## Launch flow (defense in depth)

```mermaid
sequenceDiagram
  participant B as Browser (Launch view)
  participant S as FastAPI /api/launch
  participant V as launch.validate_lab_target
  participant P as subprocess (swarm)
  participant G as governor (in child)
  B->>S: POST /api/launch {target}
  S->>V: shape + IPv4-in-LAB_SUBNET check (no governor import)
  alt not a lab target
    V-->>S: reject
    S-->>B: 400 (rejected; never spawned)
  else lab target
    V-->>S: ok
    S->>P: Popen([python, -m, bugginbaby, swarm, target, --roster])
    P->>G: govern(target)  %% the REAL gate
    S-->>B: {launched:true, run_id}
  end
```

## The three surfaces
1. **LAUNCH** — a dropdown of registered LAB targets (read from `config/lab_targets.yaml`, each validated in-subnet)
   plus a **disabled "Field mode (M8)"** affordance (no dispatch path). `POST /api/launch` validates the target is a
   known lab target, spawns `python -m bugginbaby swarm <target> --roster <roster>`, and returns the run_id. The
   endpoint rejects any non-lab target. **This is the one new web-triggerable surface — flagged for review.**
2. **LIVE-WATCH** — `watch_live.py`'s feed folded into the web UI. A read-only WebSocket (`/ws/live`) tails the
   active run's events from the store (reusing watch_live's `safe_query` + `fmt`/stage/off-lab logic) and streams
   them; the frontend renders the stage bar, the agent-action feed, and the **off-lab containment guard as a
   first-class element (green at 0, red otherwise)**.
3. **REVIEW** — the existing finished-run views, reused unchanged: the app serves the current `bugginbaby/review`
   static SPA at `/review/` (it calls the shared read-only `/api/targets|runs|run/{id}` routes), embedded as the
   Review tab.

## Target scope
- **Lab targets selectable now**, through the existing governor (the child subprocess). The launcher's own check
  is defense in depth, matching `Settings.lab_subnet` without importing the governor.
- **Field mode present as a DISABLED "coming in M8" affordance only** — no dispatch path until M8's gates + the
  8_001 corroboration fix exist (see `docs/FIELD_SAFETY_DESIGN.md`).

## File structure (branch `app-lab-mode`, HELD)
- `bugginbaby/app/__init__.py` — package marker.
- `bugginbaby/app/__main__.py` — entrypoint `python -m bugginbaby.app`: start uvicorn on 127.0.0.1 in a thread,
  wait for the server-ready event, `webbrowser.open` the URL. Allowlist: `webbrowser`, `uvicorn`.
- `bugginbaby/app/server.py` — the FastAPI app: the read-only review API (reusing `review.data`/`review.views`),
  `/api/launch/targets`, `POST /api/launch`, `/ws/live`, static mounts (new shell at `/`, review SPA at
  `/review/`). Allowlist: `fastapi`, `uvicorn`.
- `bugginbaby/app/live.py` — read-only live tail (reuses watch_live's `safe_query`/`fmt`/stage/off-lab). Stdlib
  only (no allowlist entry needed).
- `bugginbaby/app/launch.py` — lab-target validation (`Settings.lab_subnet` + http/IPv4 shape, no governor) and
  `subprocess.Popen` of the governed pipeline. Allowlist: `subprocess`. **The flagged surface.**
- `bugginbaby/app/static/` — the new apple-design shell: `index.html` (Launch/Live/Review tabs), `app.css`, `app.js`.
- `config/lab_targets.yaml` — the launchable lab targets (data; held on the branch).
- `bugginbaby/app.spec` — PyInstaller spec bundling server + static assets.
- `.github/workflows/build.yml` — build matrix (windows/macos/ubuntu) → per-OS artifacts.
- Tests: `tests/test_app_live.py`, `tests/test_app_launch.py`, `tests/test_app_entrypoint.py`,
  `tests/test_app_containment.py`.

## Per-OS build (PyInstaller + GitHub Actions)
`pyinstaller bugginbaby/app.spec` on each OS produces a single executable (`--onefile`) that bundles the server
and `bugginbaby/app/static` + the review static. The GitHub Actions matrix runs on `windows-latest`,
`macos-latest`, `ubuntu-latest`, uploading each artifact. All code stays cross-platform (`webbrowser`, `pathlib`;
no OS-specific calls). Running the executable boots the loopback server and opens the default browser — fully
offline.

## Review focus (for the human reviewer)
- **`POST /api/launch`** — the one new web-triggerable authority surface. Verify: it rejects every non-lab target
  (shape, non-IPv4, out-of-subnet, field hosts), spawns only `python -m bugginbaby swarm …`, imports no
  governor/LabClient, and that the governor in the child remains the real gate.
- **Import-allowlist widening** — the new `subprocess`/`webbrowser`/`fastapi`/`uvicorn` PER_FILE entries in
  `tests/test_labclient.py`. Held on the branch; confirm each is the minimal entry for its file.
- **No LabClient/governor import in the UI process** — asserted by `tests/test_app_containment.py` (AST, like
  `test_review_server.py`).
