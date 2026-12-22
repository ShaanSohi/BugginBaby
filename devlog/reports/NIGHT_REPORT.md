# NIGHT_REPORT — Milestone 6: the Review UI (nightmode)

**Started:** Thu Nov 12, 2026 ~00:33 EST. **Stop at:** 4:00 AM EST. **Branch:** `m6-review-ui` (held, merge nothing).
**Mode:** autonomous nightmode; executive authority on small details (layout, styling, data-shaping, test org).

## Executive calls (notable)
- **Branch base = `m5-attack-pair` (HEAD 53e6134), not `main`.** M6 must visualize the attack-pair execution
  (CONFIRMED/REFUTED/INCONCLUSIVE + impact grade, target-space request/response, telemetry) per DESIGN §10 and the
  night brief. Those data shapes (the `attack.<cluster_id>` reports + events) only exist on M5, which is held and
  unmerged. Branching from main would leave the Review UI unable to show attack replay. Both M5 and M6 stay held.

## THE ONE HARD STOP (held for morning approval)
A FastAPI/uvicorn server binds a socket, so importing the server module trips `test_only_labclient_touches_the_network`.
Per the brief I am NOT modifying that allowlist tonight. I build everything up to the server bind (read/data layer on
sqlite3/json — already allowlisted; all view-shaping logic; the complete frontend; all their tests) and leave the
"start uvicorn" glue as the single held item. Exact allowlist entry + containment argument are written at the bottom
of this report for morning approval.

## Still-hard rules honored
Read-only over the store (display/replay only — never triggers a run, attacks, or mutates run data); 127.0.0.1 only;
no outbound to any target; no governor/LabClient/clamp_likelihood/safeguard touched; no field mode. Any OTHER
safeguard/structural/mutation-test change STOPS and waits.

## Progress log

### Grounding — what's available to visualize (read-only store API)
- `Store.runs(target) -> [{run_id, target, started_at, finished_at, status}]` (per target).
- `Store.events(run_id) -> [{id, ts, kind, agent, payload{}}]` — the ordered event stream (replay spine).
- `Store.reports(run_id) -> [report JSON bodies]` — ideator findings, the Conference report, the `attack.<cluster_id>` reports.
- Event kinds across the pipeline: run_started/run_finished, governor_decision, recon_complete, report_saved,
  llm_call/llm_error/http_request (telemetry), conference_started, cluster_formed, rebuttal_posted, conference_round,
  ranking_posted, consensus_reached, weak_pile_flagged, plan_developed, deepen_started/finished, conference_finished,
  attack_started, step_executed, request_refused, and the terminal verdict kind = the outcome (confirmed|refuted|inconclusive).
- Conference report body: {how, weak, ranked:[{cluster_id, judgment{support,rebuttal_answer,what_would_make_it_real,basis},
  likelihood, proposed_likelihood, impact, learning_value, reasoning}], plans:[...], transcript:[{round,role,kind,reasoning,...}]}.
- Attack report body (agent=attack.<cluster_id>): {outcome, impact_grade, success_signal, evidence:[target-space req/resp],
  telemetry:{requests,total_ms,model_ms,time_to_verdict_ms}}.

### Architecture (keeps the HARD STOP clean)
- `bugginbaby/review/data.py` — read-only store access via **sqlite3** (`mode=ro`), already allowlisted, NO fastapi.
- `bugginbaby/review/views.py` — pure view-shaping; the exact JSON the future API will return. NO fastapi.
- Frontend: static `index.html` + CSS + vanilla JS under `bugginbaby/review/static/`, driven tonight by **fixture JSON**
  dumped from views.py (same shapes the server will serve). Verified by opening in a headless browser + screenshot.
- **`bugginbaby/review/app.py` (the FastAPI/uvicorn server) is NOT created tonight** — it's the single held item, because
  the structural test walks every bugginbaby/*.py and would fail on `import fastapi`. Writing app.py would trip the test
  even without binding. So tonight = everything the server will call, plus the frontend, minus the server file itself.

### Commit 1 — data + view layer (green: 8 review tests + structural)
- `bugginbaby/review/data.py` (sqlite3 read-only), `views.py` (pure shaping). Fixture builder in tests/.
- Replay shaped off the ordered event stream, telemetry (llm_call/http_request) filtered out → Analysis view.
- Exec call: replay frames = reasoning/action events only; full round-by-round deliberation in the Transcript view.
- Structural only-labclient test stays GREEN — review pkg uses only allowlisted imports (removed `from __future__`).

### Commit 2 — the flight-recorder frontend (verified by screenshot)
Vanilla HTML/CSS/JS, no framework. Opened against the dumped fixture in a headless browser and screenshotted
all five views (console clean):
- **Replay (centerpiece):** a phase-banded transport (recon·blue / conference·purple / attack·teal) with a teal
  playhead, ticks per event (verdict ticks coloured), transport controls (start/step/play/end), a `n / N` counter,
  and a rich "frame" panel rendering the current moment — phase pill, agent, title, summary, the agent's **reasoning**
  (readable sans), and the data of the moment (evidence list / request·response / scores). Arrow keys step, space plays.
- **Findings:** cluster cards ranked by likelihood×impact, support tag (yes/partial/no in green/amber/red), the
  attack outcome tag (confirmed·low / refuted), the separate learning-value tag, likelihood+impact meters, big score.
- **Transcript:** the deliberation round-by-round — round 0 falsification, rounds 1–2 prioritizers — reasoning readable.
- **Attacks:** per attack, the target-space request/response (GET /ftp/... 200 + snippet; 4× /api/baskets 500),
  status colour-coded, telemetry, the reviewer's verdict reason. No 127.0.0.1 ever shown (evidence is target-space).
- **Analysis:** duration, event/model-call/request counts, events-per-phase bars, model-time-by-role bars.

Executive calls on cosmetics: dark graphite instrument (#0e1116), colour = verdict information (green/red/amber) with
teal reserved for the live/playhead; Plex Sans for reasoning + Plex Mono only for real data; run-browser selection is
stubbed to the single fixture run tonight (wired to /api/run/{id} in the morning — one small frontend change, below).

### Secondary (deferred per §10): the live TUI cockpit
Not built tonight. §10 marks it "secondary (cheap/best-effort)" and the brief said defer or minimal stub. The
after-action web dashboard (the PRIMARY surface) got the effort. The TUI is a clean follow-up.

### Note: innerHTML / escaping
The frontend renders the operator's OWN persisted run data and escapes `&<>` on every interpolated value (`esc()`).
It is a local, read-only, single-user instrument on 127.0.0.1. For any shared/multi-user deployment, add a sanitizer
(e.g. DOMPurify). Flagged, not blocking for the local tool.

---

## THE HELD SERVER — exact allowlist entry + containment argument (for morning approval)

**What's held:** `bugginbaby/review/app.py` (the FastAPI/uvicorn server). I did NOT create it — writing `import fastapi`
in a package file would immediately trip `test_only_labclient_touches_the_network` (fastapi/uvicorn are not on the
allowlist), and the brief said not to touch that allowlist tonight. Everything the server will call already exists and
is green: the read layer, the views, the frontend, 8 tests.

**The exact allowlist entry you'd approve** (one line, added to `PER_FILE` in `tests/test_labclient.py`, keyed by the
path relative to the package):
```python
    "review/app.py": {"fastapi", "fastapi.staticfiles", "uvicorn"},
```
Nothing else changes in that test — `COMMON`, `BANNED_CALLS`, `BANNED_ATTRS`, `BANNED_OS`, and
`test_async_network_calls_banned...` all stay exactly as they are. The entry whitelists those three imports for the
ONE file whose job is to serve your browser.

**Why this is orthogonal to the containment invariant (the argument):**
- The containment invariant — the governor, LabClient, and `test_only_labclient_touches_the_network` — governs
  **OUTBOUND traffic to targets**: the system may only reach the sealed lab, and only through the single guarded door
  (LabClient). The structural test bans network imports in the package because an outbound socket could smuggle target
  traffic around LabClient.
- The Review UI server is **INBOUND and LOOPBACK-ONLY**. It binds `127.0.0.1` and accepts connections from your own
  browser. It makes **no outbound request to any target** — it reads the local SQLite store (filesystem) and returns
  shaped JSON + static files. It never imports `LabClient`, never calls the governor, never attacks, never mutates a run.
- So `import fastapi/uvicorn` here is a *different capability* — an inbound HTTP listener for the operator — that cannot
  reach a target. Whitelisting it for `review/app.py` does not weaken the outbound-containment guarantee: an inbound
  loopback listener is incapable of egress to a target, and `app.py` imports no target-reaching capability.
- **Defense-in-depth you can require when wiring it:** (a) `uvicorn.run(host="127.0.0.1", ...)` — loopback only, never
  `0.0.0.0`; (b) a small test asserting `app.py` binds `127.0.0.1` and imports no `LabClient`/`httpx`/`socket`; (c) the
  read path is already `sqlite3 mode=ro` so the UI cannot mutate run data even if asked.

**Ready-to-paste `bugginbaby/review/app.py` (so the morning is just: add the allowlist line, paste this, run it):**
```python
"""The Review UI server — inbound, loopback-only. Serves the operator's browser on 127.0.0.1 and
the read-only shaped views of persisted runs. Makes NO outbound request to any target and imports
no LabClient/governor; orthogonal to the outbound-to-target containment invariant (see NIGHT_REPORT)."""
import os
from pathlib import Path

import uvicorn
from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from bugginbaby.review.data import ReviewData
from bugginbaby.review import views

DATA_DIR = Path(os.environ.get("BUGGINBABY_DATA", "data"))
STATIC = Path(__file__).parent / "static"
app = FastAPI(title="BugginBaby review")

def _bundle(run_id: str):
    with ReviewData(DATA_DIR) as rd:
        run = rd.run(run_id)
        if not run:
            return None
        events, reports = rd.events(run_id), rd.reports(run_id)
        return {"targets": rd.targets(), "runs": rd.runs(run["target"]),
                "overview": views.run_overview(run, events, reports),
                "replay": views.replay(events, reports), "findings": views.findings_board(reports),
                "transcript": views.transcript(reports), "attacks": views.attacks_log(reports),
                "analysis": views.analysis(events, reports)}

@app.get("/api/targets")
def api_targets():
    with ReviewData(DATA_DIR) as rd:
        return {"targets": rd.targets()}

@app.get("/api/runs")
def api_runs(target: str):
    with ReviewData(DATA_DIR) as rd:
        return {"runs": rd.runs(target)}

@app.get("/api/run/{run_id}")
def api_run(run_id: str):
    return _bundle(run_id) or {"error": "unknown run"}

app.mount("/", StaticFiles(directory=str(STATIC), html=True), name="static")

def main():
    uvicorn.run(app, host="127.0.0.1", port=8000)  # loopback ONLY — never 0.0.0.0

if __name__ == "__main__":
    main()
```

**The one small frontend change that pairs with it** (in `static/app.js` `boot()`): fetch the live bundle instead of
the fixture — `const run = new URLSearchParams(location.search).get("run"); const url = run ? "/api/run/" + run :
"fixtures/run.json";` and point the run-browser buttons at `?run=<id>`. That's the only remaining frontend glue; the
view code and shapes are identical to the fixture, so nothing else moves.

---

## FINAL — M6 Review UI, nightmode build (finished ~01:05 EST, well before 4 AM)

**Branch `m6-review-ui` (based on the held `m5-attack-pair`, so the UI can review attack executions). Merge nothing.**
**Full suite 547 passed, 37 deselected; 10 review tests; structural `test_only_labclient_touches_the_network` green at
every commit; NO allowlist change made (the server is held).**

### What was built (7 commits, green at each)
1. `feat(review): read-only store access + view-shaping` — `data.py` (sqlite3 `mode=ro`) + `views.py` (pure shaping:
   replay off the event stream, findings board, transcript-by-round, attack log, analysis). 8 tests.
2. `feat(review): the flight-recorder frontend` — vanilla HTML/CSS/JS dashboard; replay transport centerpiece + 5 views.
3. `feat(review): handle partial/in-progress runs; brighten analysis bars` — empty-state robustness + a partial-run test.
4. `feat(review): visible keyboard focus` — accessibility floor.
5. `feat(review): replay enriches each prioritizer frame with its transcript judgment` — the replay now shows each
   prioritizer's actual reasoning round-by-round, not just labels.
6. `feat(review): functional run browser` — multi-target/run `index.json` + client-side selection; `loadIndex`/`loadRun`
   abstract the data source so the server swaps fetch bodies and nothing else moves.
7. `feat(review): minimal read-only TUI cockpit (v1 stub)` — the secondary §10 surface, reusing the same view layer.

### The five requested views — all FUNCTIONAL (verified by headless-browser screenshots, console clean)
- **Run browser:** rail grouped by target; two runs demonstrated — the synthetic full run and the **real** persisted M4
  conference run (`data/`); clicking switches runs.
- **Replay (the centerpiece, most effort):** a phase-banded transport (recon/conference/attack) with a teal playhead,
  per-event ticks (verdict ticks coloured), transport + scrub + keyboard (←/→/space), a `n / N` counter, and a rich
  "frame" rendering each moment's reasoning + data — findings appear, the falsifier rebuts, each prioritizer judges
  (reasoning inline), the attack pair requests → responds → CONFIRMED/REFUTED/INCONCLUSIVE + impact grade.
- **Findings board:** clusters ranked by likelihood×impact, support (yes/partial/no) + outcome (confirmed/refuted) tags
  in semantic colour, likelihood/impact meters, the separate learning-value tag, "would make it real".
- **Transcript** (round-by-round deliberation) and **Attacks** (target-space request/response, status-coloured, verdict,
  telemetry) — both readable.
- **Analysis:** duration, event/model/request counts, events-per-phase + model-time-by-role bars.

### How it looks
A dark graphite instrument ("flight recorder"), colour = verdict information (green/red/amber) with teal reserved for
the live/playhead; IBM Plex Sans for the reasoning, Plex Mono only for real data (URLs, status, IDs, request/response).
Responsive (rail hides and cards stack ≤860px), visible keyboard focus, reduced-motion respected. Screenshots were taken
of all five views at desktop and narrow widths and of several replay frames; all rendered cleanly with a clean console.
Validated against the **real** `data/` store (the Nov-5 conference run shaped through every view without error).

### Executive calls I made (small details)
- Branch base `m5-attack-pair` (to visualize attack executions). Replay frames exclude low-level telemetry
  (llm_call/http_request) → those feed Analysis, so the replay reads as reasoning. Dark instrument palette; semantic
  verdict colour; Plex Sans + Plex Mono. Run-browser selection is client-side over a bundled multi-run index tonight;
  the server slots in via `loadIndex`/`loadRun`. The TUI is ASCII-safe (Windows cp1252 consoles can't encode →/×/·/§-print).

### What's left for the morning (small)
1. **The held server** — paste `bugginbaby/review/app.py` (above), add the one allowlist line
   `"review/app.py": {"fastapi", "fastapi.staticfiles", "uvicorn"}`, run `python -m bugginbaby.review.app`. The exact
   entry + the orthogonality argument (inbound loopback listener ⊥ outbound-to-target containment) are written above for
   your approval. Suggest adding a tiny test asserting `app.py` binds `127.0.0.1` and imports no LabClient/httpx/socket.
2. **One frontend line** — swap `loadIndex`/`loadRun`'s bodies from the bundled `fixtures/index.json` to the API
   (`/api/targets`+`/api/runs`, `/api/run/<id>`). Everything else in the frontend is unchanged.
3. Optional: grow the TUI stub into the full live event-stream cockpit (§10 secondary).

### Flagged for your judgment
- `innerHTML` with `esc()`-escaped values: fine for a local single-user instrument over your own data; add a sanitizer
  (DOMPurify) for any shared deployment.
- `fixtures/index.json` is committed demo data (the synthetic run + a snapshot of the real `data/` run) so the static
  page renders without a server tonight; the server reads live runs from the store instead.
- No safeguard touched: governor/LabClient/clamp_likelihood untouched; UI is read-only (`sqlite3 mode=ro`), 127.0.0.1
  only, no outbound to any target, never triggers/attacks/mutates. No field mode.

I reached genuine completion of the primary (web dashboard) AND the secondary TUI stub, plus the fully-specified held
server, well ahead of 4 AM. Rather than invent busywork or over-polish, I'm holding here. `m6-review-ui` is held for
your review; nothing merged.
