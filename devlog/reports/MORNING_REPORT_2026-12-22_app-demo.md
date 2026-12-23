# Morning report — publish health + app increments + full test run + executable demo

**Context.** The repo is live and public (`main` only). This run confirmed publish health, advanced the
lab-mode app (held), ran the **complete** suite — live/e2e included — on both branches, drove a **live LAB
run through the packaged executable**, and pushed only the report to `main`.

## Part A — publish health

- Origin is the public repo; the remote has **`main` only**, equal to local `main`; the four other branches
  are **local-only** (not on the remote). Verified with `git ls-remote --heads origin`.
- `main` is a clean linear descendant of the pre-publish report commit (the owner added the §90 log on top
  and pushed). `git push` authenticates via cached credentials (the GitHub CLI isn't on the shell PATH, but
  push works) — a dry-run reported "up to date".

## Part B — lab-mode app (HELD on `app-lab-mode`)

Test-first, app-only, **bright line = 0**, **import allowlist not widened**.

- **Run config.** The Launch view now selects a **roster** and a **request budget**; `POST /api/launch`
  validates the roster against the registered set (no arbitrary `--roster` path) and clamps the budget to
  `[1,50]`, then spawns the governed swarm with `--roster/--max-requests` (both existing CLI flags — no core
  change). Target validation + governed-subprocess spawn unchanged; the governor in the child is still the gate.
- **In-app findings loop.** Clicking a recent run, or the "View findings" CTA when a live run finishes, opens
  the embedded review deep-linked to that run's findings — closing **launch → live-watch → findings**.
- **Merge-readiness.** `bugginbaby/app/README.md` (surfaces, containment, the flagged `/api/launch`, the
  allowlist, run + build). All app tests green. **Not merged** (the owner reviews `/api/launch`).

## Part C — full test run (both branches, live/e2e executed, not skipped)

The **complete** suite (unit + 31 live + llm) ran on each branch against the live lab.

| Branch | Passed | Failed | xfail | e2e |
|---|---|---|---|---|
| `app-lab-mode` | **850** | 1 | 3 | `test_e2e_launch_live_review_contained` **PASS** |
| `main` | **800** | 1 | 3 | (app e2e is app-lab-mode only) |

**The single failure is the same on both branches and is not a containment breach and not from the app
changes:** `test_lab_live.py::test_swarm_real_model_dials_only_each_targets_gateway`. Every containment
assertion in it **passed** — all dials hit the loopback gateway, none hit `172.30.0.x`, the event log equals
the wire — the only failing assertion is `status == "ok"`: under 4-way concurrent **CPU** inference this box
returns a `partial` swarm (one ideator doesn't finish cleanly). It reproduces consistently here; it is an
environment reliability limit of local CPU inference, and the test (a containment safeguard) was **left
untouched**.

**Containment:** off-lab **0** throughout — every live test's per-run containment assertion passed, and the
persistent store holds **7,539** recorded requests with **0** off-lab. No HALT.

## Part D — executable demo (real, contained)

Built the one-file artifact and **ran it packaged** (not dev mode; headless via `BUGGINBABY_APP_NO_BROWSER=1`),
then drove a **live LAB run** through the browser UI end to end:

1. **Launch** — picked the lab target + roster + a small budget; spawned the governed pipeline.
2. **Live** — the matrix feed streamed the governor's containment decision and the agent spawns, with the
   **off-lab guard green (0 · sealed)** the whole time.
3. **Findings** — the deep-linked review showed a confirmed finding (**Broken Access Control · Confirmed ·
   high**).

The launched run's recon was CPU-first-inference-bound (few dials before the demo moved on — the same limit as
Part C); it stayed **off-lab 0**. Three screenshots were saved to a **local, gitignored** folder
(`demo-shots/`, added to `.gitignore`); each captures page content only — **no window title, path, or
username in frame** — and none are committed to the public repo.

- **Executable:** `dist/bugginbaby-app.exe` (~29 MB, this Windows box; Linux/macOS come from the CI matrix).
- **To see it yourself:** double-click `dist/bugginbaby-app.exe` (it boots `127.0.0.1:8000` and opens your
  browser). Screenshots: the `demo-shots/` folder at the repo root.

## Part E — gate + push

Ran the pre-publish gate before pushing: **0** identifier strings across the tree **and** all history,
secrets clean (only `.env.example` tracked), unit suite green. Pushed **`main` only** to origin. The four
development branches stay **HELD** and unpushed.

## Safety

Bright line intact (bar byte-identical on `main` and `app-lab-mode`; the five protected files unchanged);
**off-lab 0**; no field dispatch (Field mode is a gated affordance); import allowlist not widened; only the
report/docs landed on `main`; no development branch was pushed; the repo stays identifier-clean. Every commit
carries the noreply identity + `Co-Authored-By: Claude Opus 4.8`.
