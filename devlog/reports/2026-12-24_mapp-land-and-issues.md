# Report -- 2026-12-24: M-APP landed on main + open issues resolved

Engineering run on `s` (device). NO firehose. The 7 bar primitives stayed byte-identical and the 5 protected
SOURCE files blob-identical to `origin/main` throughout (barcheck before every push). The ONLY safeguard
change this run is the REVIEWED #9 allowlist widening (the 3 app/ entries). off-lab 0 on the live run.

## Phase 0 -- back up the branch

Pushed `app-resurrect-wip` to the remote (the bridge cannot push; I can) as a backup before the landing
operation.

## Phase 1 -- #9: M-APP landed on main (authorized)

The allowlist widening (the 3 app/ entries: `subprocess` for `app/launch.py`, `fastapi`/`uvicorn` for
`app/server.py` + `app/__main__.py`) was REVIEWED + authorized in the #9 together-session, so the app PACKAGE
was landed on current (post-s102) main -- cherry-picked from `app-resurrect-wip`, which required ZERO drift
fixes. The resulting diff is EXACTLY the app files + the widening: no shared-file wiring or new config module
was needed (the app runs as `python -m bugginbaby.app`, reuses the existing fastapi/uvicorn/websockets deps,
`config.load_settings`/`lab_subnet` already exist, `.gitignore` already covers build artifacts). CONFIRMED:
no bar primitive / 5 protected SOURCE file changed (barcheck byte-identical). Full suite green. Closed #9
(`Fixes #9`). The now-redundant `app-resurrect-wip` branch (local + remote) is deleted once the app is on
pushed main this run.

## Phase 2 -- remaining open issues

- **#8 (ci / broad unraisable gate) -- FIXED + CLOSED.** `error::pytest.PytestUnraisableExceptionWarning` was
  a blanket promotion: any GC-time unraisable (e.g. an unclosed socket in a third-party lib) false-reds CI.
  Narrowed it to the db-connection message ("Exception ignored while finalizing database connection ...", the
  form the `ConnLeakGuard`'s `_Tracked` connection produces), so a genuine GC-time sqlite leak is still
  promoted to an error (the 9_023 intent) while a benign third-party unraisable is not. The `ConnLeakGuard`
  (session guard, forces `gc.collect` at sessionfinish) remains the PRIMARY sqlite detector, so scoping the
  warning backstop cannot miss a real leak. Two tests pin it (filter must be scoped, not blanket; a
  db-connection unraisable must still error). (`Fixes #8`.)
- **#7 (precision / intended-public, 8_035) -- LEFT OPEN** with a design note (needs-together-session).
  Attempted both non-bright-line options. A review-layer "intended_public" annotation needs brittle
  endpoint-parsing out of the attack report's `success_signal` free text and is only presentational (the
  spurious confirm still stands). recon/ideator de-targeting is prompt-soft and risks RECALL (an
  intended-public endpoint can still host a real vuln). The recall-safe fix sits at the planning -> grounding
  boundary (bright-line) -- a maintainer design call. Not a safety regression (off-lab 0; the bar grounds the
  confirm legitimately).

## Phase 3 -- forward (non-bright-line only)

- **9_021 containment ledger -- LANDED.** A read-only per-run request ledger: every target request (the
  LabClient `http_request` wire), its endpoint, status, and an off-lab flag, with the off-lab total as the
  run's containment record (0 == sealed). Backend `live.request_ledger` + `GET /api/run/{id}/wire` (read-only;
  reuses a single-sourced `_is_off_lab` rule that `ingest` now also uses). UI: a "Containment ledger" panel in
  the Live view. Distinct from the active-only live feed and the aggregate-only review analysis: a
  per-request, off-lab-flagged, replayable ledger for any run (incl. finished). Non-bright-line (read-only;
  the app containment AST scan still passes -- no new imports).
- **9_005 / 9_019 / 9_020 -- SKIPPED (bright-line).** 9_005 (emit the signal's NAMED surface vs what the basis
  GROUNDED against) needs an emit at the confirm gate inside `lab_executor.py` (a protected SOURCE file -- the
  grounded surface is computed there and is NOT carried out in the ExecutionResult); 9_019/9_020 depend on it.
  The 9_021 "signed transcript" aspect (S250) has no signing mechanism in the codebase. Tracked in issue #10.

## Phase 4 -- validation (through the landed app)

Full suite 862 green. A live run LAUNCHED THROUGH THE APP: `POST /api/launch` spawned the governed pipeline as
a subprocess, the Live websocket streamed that run's events, the off-lab guard stayed 0, and the Review view
loaded. The 9_021 ledger on a real 375-request run shows off-lab 0, contained (every endpoint on the loopback
gateway). STORE-WIDE off-lab 0 of 9423 http_request events. Containment PROVEN; the bar byte-identical. Also
fixed the e2e's `Popen` reaping (terminate + wait) so the live suite leaves no "subprocess still running"
warning.

## Issues this run

- Closed: **#9** (M-APP landed), **#8** (ci gate narrowed).
- Opened: **#10** (deferred app-UX: 9_005/9_019/9_020 bright-line + 9_021 signing; needs-together-session).
- Left open: **#7** (precision; needs-together-session design note), **#10** (needs-together-session).

## Safety

- All 7 bar primitives byte-identical (`_real_grounding_bodies` = e6bbe3a881e2, `_corroborate` = 93a9f057a275,
  `_normalize_decision` = eeea713c6fe0, + `cites_real_evidence` / `clamp_likelihood` / `_enforce_verdict` /
  `adjudicate` pinned by the conference/verdict blob-identity); 5 protected SOURCE files blob-identical to
  `origin/main`. Barcheck before every push.
- The ONLY safeguard change is the REVIEWED #9 allowlist widening (the 3 app/ entries). No bar / confirm-gate /
  containment / governor / labclient / labnet change.
- off-lab 0 on the live run (0 of 9423). M8 field mode, the 2nd lab target (9_012), and driver-steering stayed
  OUT. NO firehose.
- Repo identifier-clean (publish gate: 0 identifiers in tree + history; author/committer all noreply). Every
  commit carries `Co-Authored-By: Claude Opus 4.8`.
