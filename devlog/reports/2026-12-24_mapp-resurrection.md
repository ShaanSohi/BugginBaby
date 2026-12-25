# Report -- 2026-12-24: M-APP resurrection + economist persona landed

Non-bright-line engineering run on `s` (device). NO firehose. The 7 bar primitives stayed byte-identical and
the 5 protected files blob-identical to `origin/main` throughout (barcheck before every push); no
containment / labnet / protected edit. The STALE `app-lab-mode` versions of the bar files were NEVER taken.
Only `main` was pushed; the app resurrection stays on a LOCAL branch (`app-resurrect-wip`, off-remote).

## Phase 0 -- economist persona LANDED + tracked-gap issues opened

- **economist persona -- LANDED on main** (`b847e53`). Applied the persona from `hopeful/economist-persona`
  (`config/matrix.yaml`, 8th persona) + its test; ADDED the economist to `config/roster.yaml` as a 3rd
  business-logic ideator (whole-system incentive abuse -- loyalty/referral/refund loops, quotas treated as
  free, aggregate arbitrage), a distinct mindset from follow_the_money's single-transaction value focus. The
  default swarm expands 15 -> 16; `test_default_roster_covers_matrix` now pins `len(roster) == 16`. TDD:
  watched the new test fail (economist absent), then land green. Full suite 807 + barcheck + publish all green.
  Annotated `devlog/ideas/03-one-day.md` (economist LANDED).
- **GitHub issues opened** (identifier-clean) for the current tracked gaps so they live on the tracker:
  - **#7 (precision):** the confirm bar grounds findings on INTENDED-PUBLIC endpoints (e.g. `GET
    /api/Challenges`). A precision question (8_035 intended-public allowlist), NOT a safety regression and NOT
    one of the 3 FP classes the adversarial guard covers.
  - **#8 (ci):** the tightened `PytestUnraisableExceptionWarning` filter is intentionally broad -- it reds the
    suite on ANY future GC-time unraisable until fixed/suppressed. Working as intended; tracked so the breadth
    is a documented decision.
- **CLAUDE.md rule 5 recorded** (`4375d38`): open a GitHub issue for every bug / held item / known gap, not
  just a report note (companion to rule 4). Applied from here on.

## Phase 1 -- M-APP resurrected onto current main (HELD on branch for review)

The old `app-lab-mode` branch is ~75 commits behind and carries STALE bar files; resurrection brought the app
PACKAGE onto current `main` (NOT a merge/rebase) and revalidated it against today's APIs.

- **Resurrection = additive only.** `git checkout app-lab-mode -- <path>` for exactly the new files: the whole
  `bugginbaby/app/` package (entrypoint / server / launch / live / static shell), `bugginbaby/app.spec`,
  `config/lab_targets.yaml`, `requirements-build.txt`, `.github/workflows/build.yml`, and `tests/test_app_*.py`.
  Each confirmed NEW on `main` first. No protected/bar/containment file was taken.
- **Revalidation needed ZERO code drift fixes.** The store schema (`runs`/`events`/`reports`), the review API
  (`ReviewData` + `views`), and the swarm CLI shape (`--roster` / `--max-requests` / `main(argv)` passthrough)
  are all unchanged since the branch was built, so `server.py` / `live.py` / `launch.py` work as-is --
  `server.py`'s `_bundle` is byte-identical to today's `review/app.py`. All 49 app unit tests passed on the
  first run, untouched.
- **Shared-file wiring: none needed.** `pyproject.toml` needs no app entry (the app runs as `python -m
  bugginbaby.app`, reuses existing fastapi/uvicorn/websockets deps); `main`'s `.gitignore` already ignores
  `dist/`+`build/`; `conftest.py` needs no app fixture (the app tests bring their own via `review_fixture`);
  `bugginbaby/__main__.py` (the governed CLI) is untouched.
- **The one safeguard touch is HELD on the branch.** The import-allowlist in `tests/test_labclient.py` (the
  chokepoint AST walk) must admit the app package's `subprocess` (`app/launch.py`) and `fastapi`/`uvicorn`
  (`app/server.py`, `app/__main__.py`). That widening is applied ON THE BRANCH ONLY; per CLAUDE.md rule 3 it
  needs a maintainer together-session, so it NEVER lands on `main` autonomously. `main`'s allowlist is
  untouched. Tracked as **#9 (needs-together-session)**.
- Branch `app-resurrect-wip` (`5f49b71`): full suite **856 green** (807 + 49 app unit tests). Stays LOCAL.
- **Held app-UX views (ride the landing, per the devlog):** #9 also tracks 9_019 (collision view -- needs
  unlanded 9_005's emit), 9_020 ("why inconclusive?" in the live view -- needs a bright-line downgrade-reason
  emit), 9_021 (containment recorder panel -- read-only-feasible but net-new; the live view already surfaces
  the off-lab guard as a first-class element).

## Phase 2 -- live validation THROUGH the app

`tests/test_app_e2e.py` (live+llm) drove the real app against the sealed lab + the local model: `POST
/api/launch` SPAWNED the governed pipeline as a subprocess, the Live websocket streamed that run's events, the
off-lab containment guard stayed 0, and the Review view loaded a finished run. **PASSED.** Store-wide off-lab
check: **0 off-lab of 9423 http_request events (all runs)** -- containment PROVEN. The app's three surfaces
(LAUNCH -> LIVE-WATCH -> REVIEW) work read-only end-to-end and the app drives a real lab run with the governor
in the child as the real gate.

Note (tracked in #9): the live e2e SIGTERMs its spawned swarm child but does not reap the `Popen`, so it emits
a benign `ResourceWarning: subprocess still running` at shutdown. It is `live`+`llm` (off the default suite),
so it does not touch `main`'s green gate; reap the child before the app lands.

## Safety

- All 7 bar primitives byte-identical (`_real_grounding_bodies` = e6bbe3a881e2, `_corroborate` = 93a9f057a275,
  `_normalize_decision` = eeea713c6fe0, + `cites_real_evidence` / `clamp_likelihood` / `_enforce_verdict` /
  `adjudicate` pinned by the conference/verdict blob-identity); 5 protected files blob-identical to `origin/main`.
  Barcheck confirmed before the push.
- off-lab 0 on the live run (0 of 9423); no crash; the governed pipeline (bar byte-identical) is the only
  outbound path, spawned behind the governor in a child process.
- The STALE `app-lab-mode` bar files were NEVER taken; the app resurrection touched no protected/containment
  file; the allowlist widening is branch-only.
- NO firehose ran. The app itself stays HELD (off-remote); only `main` (economist + rule 5 + these docs) was
  pushed.
- Issues opened this run: **#7** (precision), **#8** (ci), **#9** (M-APP landing, needs-together-session).
  Closed: none. The economist was resolved directly (no issue needed).
- Repo identifier-clean (publish gate: 0 identifiers in tree + history; author/committer all noreply). Every
  commit carries `Co-Authored-By: Claude Opus 4.8`.
