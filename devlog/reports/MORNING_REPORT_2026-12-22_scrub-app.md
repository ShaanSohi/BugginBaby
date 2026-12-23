# Morning report — history identifier scrub (publish-readiness) + lab-mode app increments

**Run shape.** Part A: the pre-publish **history-content** identifier scrub on `main` (closing the gap the
prior publish review caught — the tree + email-metadata were clean, but pre-scrub commits still carried the
local-identifier strings in their blobs). Part B: continued the lab-mode app, **held on `app-lab-mode`**.
Nothing was pushed; no remote exists.

## Part A — history identifier scrub (main)

- **Safety first.** Cleared two inert stale `.git/*.lock` files (renamed, never under `refs/`); tree clean;
  confirmed the pre-scrub base and the five held branches; saved a pre-scrub bundle of all refs **outside**
  the repo.
- **Scrub.** Built a replace-rules file **outside** the repo (never committed), with each identifier derived
  from the environment + history so no literal was ever typed into a tracked file, a report, or a commit
  message. Ran `git filter-repo --replace-text` across **all** history (248 commits): the local username,
  device name, and home/scratch paths → neutral placeholders; the old personal email → the publishing
  noreply. The name "Gurshaan Sohi", run IDs, SHAs, and the lab IP were preserved.
- **Fail-closed re-verification (all PASS).** Across **every reachable commit's blobs + messages AND the
  working tree**: **0** occurrences of the username / device name / every home-path variant / old email.
  `git log --all` author+committer = **only** the noreply. The confirm-bar functions are **byte-identical**
  to the reviewed AST digests (`94b4…`, `eeea…`, `93a9…`).
- **Gate strengthened.** Added **check (f) = "0 identifier strings across ALL history"** to a durable,
  reusable gate template (`docs/PUBLISH_GATE.md`), with the derive-don't-commit method — so a tree-only
  check can never again let a history-content leak through.

## Part B — lab-mode app (HELD on `app-lab-mode`)

Each increment test-first, suite green before commit, bright line = 0, apple-design UI.

- **B1 — end-to-end (highest value).** A `live`+`llm` e2e: `POST /api/launch` spawns the governed pipeline
  subprocess, the `/ws/live` websocket streams that run's events, and the read-only review API loads a
  finished run — asserting **off-lab 0** throughout (from the live snapshot and authoritatively from the
  store). Skips cleanly if lab/Ollama are down (never fakes). **Ran live here: PASS**, and a global store
  check showed **off-lab 0** across 7,539 recorded requests.
- **B2 — run lifecycle.** The launcher now tracks the children it spawned; `GET /api/runs/recent` lists
  recent runs with live status + a stoppable flag; `POST /api/stop` terminates **only our own child**
  (`Popen.terminate` — no new import; the import allowlist was **not** widened), and returns 404 for any
  run this app did not launch. UI: a Recent-runs card with status badges (running pulses) and a Stop button.
- **B3 — live-view robustness.** Fixed a reconnect bug (the client now repopulates instead of **duplicating**
  the feed when the websocket auto-reconnects and the server replays from the start) and surfaced the same
  status line as `watch_live` (run · stage · N dials · N finds · done). The off-lab guard stays first-class:
  green at 0, red otherwise. The UI only **surfaces** containment; the pipeline/governor enforces it.
- **B5 — polish.** The disabled "Field mode" control now explains (lock cue + tooltip + aria) that it is
  **gated** — no dispatch path until the M8 safety gates — reinforcing the no-field-dispatch invariant in the
  UI. Title/favicon, empty states, and the rejected-launch reason path were already present.
- **B4 — build-verify.** Built the one-file artifact and smoke-tested it **headless** (new
  `BUGGINBABY_APP_NO_BROWSER=1`): it boots the loopback server and serves the shell, static assets, the
  lab-only target list, and the lifecycle endpoint — with config resolved inside the bundle. Fixed a latent
  spec path bug (source paths now anchored to the repo root, so the build no longer doubles `bugginbaby/…`);
  this hardens the win/mac/ubuntu CI matrix, which is otherwise sound. Artifact **≈ 29 MB** (Windows — this
  environment is Windows, not the task's assumed Linux; the Linux/macOS artifacts come from the CI matrix).

Verified the whole app in a browser against the real store: the Launch, Live (green off-lab guard, faithful
matrix feed), and Recent-runs surfaces render with **no console errors**.

## Pre-publish gate

| Check | State |
|---|---|
| (a) suite green on `main` | ✅ |
| (b) history+tree emails = noreply only; old email absent | ✅ |
| (c) 0 identifiers in the tree | ✅ |
| (d) secrets clean; `.gitignore` covers data/`*.db`/venv/`__pycache__`/graphify-out/dist/build | ✅ |
| (f) **0 identifiers across ALL history** (new) | ✅ |
| (e) `gh auth status` as the publishing account | ⏳ pending (owner-performed, interactive) |

Fail-closed: (a)–(d)+(f) green; (e) is the owner's `gh auth login` step, after which the gated push of
`main` only can proceed.

## Heads (all local, all unpushed)

- `main` = `d39a7d0` (Part A: history scrub + gate (f))
- **HELD:** `app-lab-mode` = `468324c`, `field-safety-design` = `9cc9dbe`, `readme-gen` = `21e8f01`,
  `fh8-evidence-2026-12-22` = `9c2dc58`, `catalog-goldset` = `150b7bb`

## Safety

Bright line untouched (bar functions byte-identical post-rewrite, verified on both `main` and
`app-lab-mode`); **off-lab 0** (global store check + the e2e assertion); **no field dispatch path** (Field
mode is a disabled, gated affordance only); the import allowlist was **not** widened by Part B; nothing was
pushed and no remote exists; the four other branches stay HELD and unmerged. Every commit carries the
noreply identity + `Co-Authored-By: Claude Opus 4.8`.
