# MORNING REPORT — 2026-12-23 (forward build: lab-mode app + field-safety design + READMEs)

## ⭐ READ FIRST
- **All code is HELD on branches; only docs/config landed on main.** main = `16ba9c3`.
- **The one new web-triggerable surface is `POST /api/launch`** (app-lab-mode) — flagged below for your
  specific review. It rejects every non-lab target before spawning and imports no governor/LabClient; the
  governor in the spawned child is the real gate.
- **Bright line untouched everywhere; no field dispatch path exists; nothing reached a real target.** No
  pipeline was run this task (the launcher is tested with a stubbed spawn), so off-lab is trivially 0; the
  app UI is read-only and made no outbound request (verified by boot + the AST containment test).

## Skills + plan changes (landed on main)
- **Global skills rule** → `~/.claude/CLAUDE.md` (applies to all projects) + echoed in the repo `./CLAUDE.md`
  (commit `f48c143`): "Standard skills to use where they apply: superpowers, graphify, ponytail, apple-design."
- **Creative Ideas/ roadmap** (untracked) — added milestones: **M-APP** (this run), **per-folder READMEs**
  (this run) under ⚡; **M8 field mode** + **open-source release** under 🔜. Tier/format conventions kept.
- **`docs/APP_PLAN.md`** (`7de75e7`) — the app spec: surfaces, containment architecture (Mermaid), launch flow,
  packaging. Used the superpowers writing-plans discipline (saved to the user's path); the architecture
  diagram is Mermaid (renders on GitHub); graphify is noted for the codebase dependency graph in OSS prep.
- **`docs/FIELD_SAFETY_DESIGN.md`** (`8be44d8`) — the M8 two-chokepoint design (below).
- **Per-folder READMEs** (`16ba9c3`) — below.

## Phase 2 — lab-mode app (HELD on `app-lab-mode` = `f9e89cd`, suite 797)
Six commits, test-first, `tools/ + tests + a one-line allowlist widening` — **0 bright-line files** (`git diff
main..app-lab-mode -- verdict/conference/governor/labclient/lab_executor.py` is EMPTY).

| Piece | File(s) | Notes |
|---|---|---|
| LIVE-WATCH core | `bugginbaby/app/live.py` | watch_live.py folded in: read-only `safe_query`/`events_after`/`fmt_event` + a per-run state (stage, http, **off-lab guard**, finds). Stdlib only. |
| LAUNCH | `bugginbaby/app/launch.py` | `validate_lab_target` (strict http(s)://IPv4 on `Settings.lab_subnet`, no hostnames/userinfo) + `build_command` (`python -m bugginbaby swarm`, frozen-aware) + `launch_run` (rejects non-lab **before** spawn; no governor/LabClient import). `subprocess` confined here. |
| Server | `bugginbaby/app/server.py` | one loopback FastAPI app: reuses the read-only review API, `/api/launch/targets` (lab-only), `POST /api/launch`, client-driven `/ws/live`; review SPA mounted at `/review`. No asyncio/LabClient/governor import. |
| Entrypoint | `bugginbaby/app/__main__.py` | `python -m bugginbaby.app`: uvicorn on 127.0.0.1 + `webbrowser.open` when ready; frozen pipeline-passthrough (lazy import, so the UI never imports the pipeline). |
| UI | `bugginbaby/app/static/*` | apple-design shell (Launch/Live/Review tabs), system font (offline), translucent chrome, the **off-lab containment guard as a first-class element** (green at 0 / red otherwise), light/dark + reduced-motion. |
| Packaging | `bugginbaby/app.spec`, `.github/workflows/build.yml`, `requirements-build.txt` | PyInstaller one-file (bundles static + config) + windows/macos/ubuntu build matrix → per-OS artifacts. `pyinstaller` is build-only. |
| Config | `config/lab_targets.yaml` | the lab target(s) offered in Launch (validated in-subnet). |
| Containment test | `tests/test_app_containment.py` | AST (like `test_review_server.py`): no app file imports LabClient/governor/httpx/socket; `subprocess` only in launch.py; nothing binds 0.0.0.0. |

**Visual smoke (verified by booting the server read-only + chrome-devtools):** the Launch view renders (dark
mode, translucent chrome, the lab target loaded from `/api/launch/targets` with the disabled "Field mode (M8)"
affordance); the Review tab embeds the existing `/review` SPA (53 runs, replay timeline, "read-only · loopback"
badge). No pipeline launched; no outbound request.

### ⚠️ FLAGGED FOR YOUR REVIEW — `POST /api/launch` + the allowlist widening
- `/api/launch` (server.py → launch.py) is the one new web-triggerable authority surface. It validates the
  target is a lab target (defense in depth, `Settings.lab_subnet`, no governor import), rejects any non-lab
  target with 400 **before** spawning, and spawns only `python -m bugginbaby swarm <target>` as a separate
  subprocess. Tested: rejects public IP / private-out-of-subnet / hostname / userinfo-trick / non-http / bare.
- The import-allowlist widening in `tests/test_labclient.py` PER_FILE: `app/launch.py:{subprocess}`,
  `app/server.py:{fastapi,fastapi.staticfiles,uvicorn}`, `app/__main__.py:{uvicorn,webbrowser}`. Held on the
  branch; each is the minimal entry for its file; `subprocess` is confined to the launcher.

## Phase 3 — field-safety design (HELD on `field-safety-design` = `dccfbd3`, suite 778; DESIGN-ONLY)
- **`bugginbaby/field/roe.py` (4_035, BUILT, inert):** load an ROE (hosts/paths/window/rate-caps),
  `merge_strict` two to the stricter (scope intersection, min limits, tightest window), refuse on empty
  intersection or absent ROE. **Property-tested:** every merge ≤ both inputs in every dimension; disjoint hosts
  always refuse; absent/invalid always refuses. Pure stdlib — no network, no governor/LabClient import, no
  dispatch path (allowlist-clean, no widening).
- **`docs/FIELD_SAFETY_DESIGN.md` (REPORT-ONLY, on main):** the two-chokepoint on-ramp — ROE gate as a tighter
  SECOND chokepoint in front of the governor (4_038), capability-absence proof for a field executor (4_036),
  per-action human gate (4_037), expiring authorization (4_039), responsible-disclosure packaging (4_040).
  Every governor/LabClient change is tagged **[BRIGHT-LINE]** and NOT implemented; field mode gates on the
  8_001 corroboration fix.

## Phase 4 — per-folder READMEs (open-source prep)
- **`tools/gen_readmes.py` (HELD on `readme-gen` = `4f515d9`, suite 769):** walks the source tree, scaffolds a
  README per folder with per-file overviews taken from each file's **own docstring** (accurate, not guessed),
  skipping VCS/venv/data/build/cache/static dirs and folders with no source. Pure stdlib.
- **10 READMEs landed on main** (`16ba9c3`): `bugginbaby/`, `bugginbaby/review/`, `bugginbaby/trainer/`,
  `tools/`, `lab/`, `lab/decoy/`, `config/`, `tests/`, `docs/`, `docs/superpowers/plans/`. Each has a filled
  "Why this exists" + accurate per-file overviews. The held `app/` and `field/` folders are not on main, so
  they are not documented there (generated against main's tree deliberately).

## Suites (green on every branch)
| Branch | HEAD | Suite |
|---|---|---|
| main (docs/config only) | `16ba9c3` | 764 passed, 3 xfailed |
| app-lab-mode (HELD) | `f9e89cd` | 797 passed, 3 xfailed |
| field-safety-design (HELD) | `dccfbd3` | 778 passed, 3 xfailed |
| readme-gen (HELD) | `4f515d9` | 769 passed, 3 xfailed |

## Safety confirmation
- **Bright line untouched:** `git diff main..app-lab-mode -- bugginbaby/{verdict,conference,governor,labclient,
  lab_executor}.py` is EMPTY; field-safety-design + readme-gen add only new files (roe.py / gen_readmes.py) and
  import no governor/LabClient.
- **No field dispatch path:** `roe.py` is pure/inert; the app offers only lab targets and a disabled field
  affordance; no code reaches a non-lab target.
- **off-lab 0:** no pipeline was run; the UI is read-only and made no outbound request.
- **Only docs/config merged to main:** CLAUDE.md skills line, APP_PLAN.md, FIELD_SAFETY_DESIGN.md, the READMEs.
  All code HELD. Every commit `Co-Authored-By: Claude Opus 4.8`.
- Note: `CHAT_REFERENCE.md` carries an uncommitted §86 (your narrative) — left untouched (not asked to commit).
