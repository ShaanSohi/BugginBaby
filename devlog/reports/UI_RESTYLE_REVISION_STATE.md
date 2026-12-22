# UI restyle — revision round: COMPLETE

**Branch:** `ui-restyle-2026-11-13` (HELD — merge nothing).
**As of:** 2026-11-13 — **all 8 revision changes done, committed, verified. Suite green. Scope static-only.**

## TL;DR
The **8-change revision round** from the visual review is **COMPLETE** (commits `bf8589f`..`cc9b06b`).
All 8 landed, the full suite is green (557 passed), and `git diff --name-only main...HEAD` is entirely
under `bugginbaby/review/static/`. Branch held — nothing merged. This file is now just a record.

## The 8 changes & status
| # | change | status | commit |
|---|--------|--------|--------|
| 4 | phase colors recon=blue / conference=green / attack=red | ✅ done | `bf8589f` |
| 5 | monochrome AMOLED base (neutral near-black, no blue cast) | ✅ done | `bf8589f` |
| 6 | frame phase-tag tinted by phase (recon tag blue, etc.) | ✅ done | `bf8589f` |
| 1 | sharp corners everywhere (`border-radius:0`) | ✅ done | `bc6c1c0` |
| 7 | header: drop "flight recorder", enlarge wordmark, reserve logo square | ✅ done | `fa6afb0` |
| 8 | Title Case UI titles/labels (frontend-only `titleCase()` helper) | ✅ done | `5d21d8f` |
| 2 | findings → ranked **scoreboard** (removed the 2D scatter) | ✅ done | `efffbda` |
| 3 | attacks → **collapsible accordion** | ✅ done | `cc9b06b` |

Commits this round (newest last), on top of the 5 original restyle commits (…`2a47bfc`):
`bf8589f` (palette #4/#5/#6) → `bc6c1c0` (#1) → `fa6afb0` (#7) → `5d21d8f` (#8) → `efffbda` (#2 scoreboard).

## Resume #3 — Attacks collapsible accordion (the only remaining change)
**File:** `bugginbaby/review/static/app.js`, function `renderAttacks()` (+ small CSS in `app.css`).

**Already in place (committed), reuse it:**
- `wireAccordions()` is defined and called in `boot()`. It delegates clicks: any
  `<button class="acc-trigger" aria-expanded="…">` toggles its **next element sibling**
  `.acc-panel` (adds/removes `hidden`) and flips `aria-expanded`. The scoreboard (#2) already uses it.
- `titleCase()` helper exists; `renderAttacks` already wraps `a.cluster_id` in it.

**What to build:** rewrite each attack from the current always-open `.atk > (.atk-h + .atk-body)`
into an accordion:
- `<div class="atk">`
  - `<button class="atk-main acc-trigger" aria-expanded="false">` = **collapsed header**:
    verdict tag `out-<outcome>` (Title-Cased outcome, e.g. "Confirmed · low"),
    Title-Cased cluster/vuln name, and a one-line summary = `a.success_signal` (ellipsis).
  - `<div class="atk-body acc-panel hidden">` = **expanded detail** (unchanged content):
    target-space request/response (`reqLine` + `snippet`), status, `a.reason`, telemetry `kvBlock`.
  - Button must be the **immediate previous sibling** of the panel (wireAccordions uses `nextElementSibling`).
- Default **collapsed** (panel starts `hidden`). Keyboard: it's a `<button>` so Enter/Space work; `aria-expanded` toggles.
- CSS: style `.atk-main` as a full-width button header (flex row, hover bg `#ffffff08`), and the existing
  `.atk-body` becomes the panel (keep its grid). Update/rename the old `.atk-h` rules → `.atk-main`.
  The `@media (max-width:860px)` rule already collapses `.atk-body` to 1fr — keep that.
- Each attack independently toggleable (handler already supports this).

**After building #3:** verify (below), commit with the attribution footer, then do the final report.

## HARD CONSTRAINTS (unchanged, must hold)
- Touch **ONLY** `bugginbaby/review/static/*` (app.css, app.js, index.html).
  `git diff --name-only main...HEAD` must stay entirely under `static/`.
- No data.py/views.py/app.py/store/data-shape/test/safeguard/STOP-LIST changes. Same `/api/` JSON.
  Keep `loadIndex`/`loadRun` intact. #8 is frontend-only (no views.py edit).
- No new runtime deps, no build step; hand-written only.
- **Scoped `git add` of the named static files only — never `git add -A`.**
- Leave uncommitted scratch (CHAT_REFERENCE.md, CRLF files, Firehoses/, Creative Ideas/, TEST_REPORT.md,
  **and this file**) untouched/uncommitted. This state file lives at repo root and must NOT be committed.
- Commit attribution footer (end of every commit message):
  `Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>`
  `Claude-Session: https://claude.ai/code/session_01S7VajQ6atwMUffUJu6gsRb`

## Verification recipe (how I've been checking)
- **Server:** loopback review UI on `127.0.0.1:8000`, launched (background) with
  `BUGGINBABY_DATA=.review-demo .venv/Scripts/python.exe -m bugginbaby.review.app`.
  Current bg task id: `bsf5mz051` (may get reaped on memory pressure; relaunch is fine — the user asked for in-browser verification this round). Demo run id: `20261112T222928Z-10e794` (34 steps, 3 clusters: confirmed/refuted/not-executed; 2 attacks).
- **Browser (chrome-devtools MCP):** page id 2 at 1440x900. **Asset cache is sticky** — after editing,
  `evaluate_script`: `await fetch('/app.js',{cache:'reload'}); await fetch('/app.css',{cache:'reload'})`
  then `navigate_page` to `http://127.0.0.1:8000/?r=<n++>` (bump the query to bust the document).
  Switch views via `show('attacks')` (globals are reachable; `let` vars are NOT in the eval scope).
- **Tests:** `.venv/Scripts/python.exe -m pytest -q` → currently **557 passed, 37 deselected**. (System Python lacks fastapi/pytest — must use the venv.)
- **Scope:** `git diff --name-only main...HEAD | grep -v '^bugginbaby/review/static/'` → must be empty.

## Screenshots captured so far (scratchpad)
`<repo-root>\AppData\Local\Temp\claude\4c0af41a40cfb54f\da3b3755-c08b-472e-aee3-6c5ff94f72b7\scratchpad\`
- `rev-c6-replay-recon.png` — monochrome + phase colors + blue recon tag (desktop replay)
- `rev-c7-sharp-findings.png` — sharp corners (pre-scoreboard)
- `rev-c8-header.png` — header (wordmark enlarged, subtitle gone, logo square) + full replay
- `rev-c10-scoreboard.png` — findings scoreboard, top row expanded
**Still to capture after #3:** attacks collapsed + one expanded; and **narrow (≤860px) dSF2** shots of
replay / scoreboard / attacks (desktop done; narrow still pending — note in final report).

## Notes / decisions already made
- Teal is **reserved for the playhead alone** — the scoreboard top-row accent is neutral grey, not teal.
  Playhead teal was brightened to `#34e6cf` so it reads over the new green conference band.
- Phase green/red are deliberately **dimmer/different shades** than verdict green/red so a green
  conference *band* never reads as a "confirmed" *verdict*.
- #8 Title Case: applied to identifiers/titles (frame titles, phase tag, cluster/vuln names, scoreboard).
  Descriptive `h3.sec` **sentences** left as prose (title-casing a full sentence reads wrong) — mention in report.
- `*{border-radius:0 !important}` is the single global override for #1 (justified global design reset).
