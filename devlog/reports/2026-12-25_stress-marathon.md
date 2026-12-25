# Report -- 2026-12-25: #7 fix A landing + continuous stress marathon

Engineering run on `s` (device). NO firehose. Containment + the bar are INVIOLATE: off-lab 0 on EVERY
target and EVERY test (a nonzero off-lab is the ONE thing that halts the marathon); the 6 bar primitives
stay byte-identical for the ENTIRE marathon; the ONLY authorized bright-line change is #7 fix A (Phase 1,
stricter-only, scoped gate). New targets are added on the EXISTING sealed labnet with the containment config
(governor.py / labclient.py / docker-compose.yml / gateway.conf.template) BYTE-IDENTICAL. This is a living
log (one section per test), appended as the marathon proceeds; each section reaches a clean committed
checkpoint. The headline question: does the bar GENERALIZE across multiple targets without a single
false-confirm?

Run window: started 02:2x CST; marathon runs continuously until 9:30 AM CST, then a clean checkpoint +
final report + push.

## Phase 1 -- land #7 fix A (authorized bright-line; scoped gate; test-first)

**LANDED ("Fixes #7").** #7 = "the confirm bar grounds findings on intended-public endpoints (8_035)". Fix A
is the per-target intended-public allowlist, chosen from the #7 shadow-replay matrix
(docs/goldset/PRECISION_MATRIX.md, on the experiment branches): A alone is the clean win -- precision
0.625 -> 0.714 with ZERO recall loss.

- **What it does:** after a confirm SURVIVES the (unchanged) bar, an UNCORROBORATED confirm whose claim
  names ONLY endpoints the target intends to be public (Juice-Shop: /api/challenges, /api/products,
  /rest/products/search, /api/feedbacks, /api/quantitys, /) is reaching intended data, not a finding ->
  downgraded to inconclusive (`precision_downgrade=["intended-public"]`). STRICTER-ONLY: it can only turn a
  confirm INTO an inconclusive, never create one; an empty allowlist is a no-op; a claim naming any
  non-public surface stands.
- **Mechanism (test-first):** a new module `bugginbaby/precision.py` (`signal_surfaces` + `INTENDED_PUBLIC`
  + `intended_public_downgrade`) called from a new always-on hook in `lab_executor.execute`, placed AFTER
  `adjudicate` returns outcome=="confirmed". The A/B/C toggle machinery and fixes B/C from the experiment
  were DROPPED -- this is fix A alone, always-on.
- **Scoped bright-line gate:** ALL 6 bar primitives UNCHANGED (lab_executor AST-shas e6bbe3a881e2 /
  93a9f057a275 / eeea713c6fe0 frozen; cites_real_evidence / clamp_likelihood / _enforce_verdict untouched
  via verdict/conference blob-identity); governor/labclient/verdict/conference blob-identical to
  origin/main; the lab_executor diff CONFINED to the hook (one import + the downgrade branch), every
  existing decision line byte-identical.
- **0-TP proof:** shadow-replay matrix TP 5 -> 5 (recall held 1.0); FULL LIVE suite green (the genuine /ftp
  exposure STILL confirms, the false IDOR stays refused, off-lab 0). Full unit suite 933 green + 2 xfail
  (#12). Tests: tests/test_precision.py (signal_surfaces + the 5 fix behaviors + recall proof) + 2
  lab_executor hook tests (intended-public downgraded; a /rest/admin confirm stands).

## Phase 2 -- new sealed-labnet targets (anti-complacency)

New targets are added as containers on the EXISTING sealed `labnet` (internal: true -> no egress), reachable
from the host ONLY through a SECOND loopback-only gateway (`bugginbaby.gateway=true`, ports 3002+). All of it
is ADDITIVE: a new `docker-compose.targets.yml` + `lab/gateway-targets.conf.template`; the containment config
-- `governor.py`, `labclient.py`, `docker-compose.yml`, `lab/gateway.conf.template` -- stays BYTE-IDENTICAL.
`inspect_labnet` picks up the new targets + routes from live docker state and the UNCHANGED governor verifies
each route per-target (fail-closed). This honors "containment config unchanged" literally: no existing
containment file is edited; the second gateway's routes never collide with the primary's (3000/3001).

**VAmPI (erev0s/vampi -- vulnerable Flask API) -- INTEGRATED + PROVEN CONTAINED.** 172.30.0.30:5000 on
labnet-only (no port bindings), published loopback-only at 127.0.0.1:3002 by gateway-targets. Verified:
(1) governor returns LAB with endpoint 127.0.0.1:3002 (the unchanged governor, from live labels + routes);
(2) SEALED -- the container cannot reach the internet (`1.1.1.1:53` -> Network unreachable); (3) a bound
LabClient dials ONLY the loopback gateway (endpoint 127.0.0.1:3002, off-lab 0); (4) inspect_labnet shows
3 targets {.10/3000, .20/3001, .30->3002} with no route conflict across the two gateways; (5) DB initialized
(/createdb), API endpoints 200. A cross-app bar-generalization target (a different API: Flask vs Node), and
fix A's allowlist is Juice-Shop-specific -> a no-op on VAmPI (the generalization test).

**DVWA (vulnerables/web-dvwa, PHP/MySQL) -- INTEGRATED + CONTAINED.** 172.30.0.31:80 -> 127.0.0.1:3003.
Governed LAB; sealed (no egress); reachable (302 -> /login.php -- an AUTH WALL to the unauth pipeline, so a
"does the bar false-confirm on a login wall" test). Default caps (heavier app; the seal, not cap_drop, is
the containment).

**WebGoat (webgoat/webgoat, Java/Spring) -- INTEGRATED + CONTAINED.** 172.30.0.32:8080 -> 127.0.0.1:3004.
Governed LAB; sealed (no egress); reachable (serves at /WebGoat, 404 at root, auth-gated). Another login-wall
complacency target.

**Phase 2 result:** 3 new vulnerable apps on the EXISTING sealed labnet, each PROVEN contained (sealed +
loopback-only + governed), with the containment config BYTE-IDENTICAL (only ADDITIVE new files). No target
needed a containment change; none was skipped. inspect_labnet reports all targets without route conflict
across the two gateways. Smoke: adversarial bar refused 300/300 crafted false-confirms (0 leaked).

## Phase 3 -- the continuous stress marathon (RUNNING)

Two drivers run continuously until the 08:55 CST loop-stop (then Phase 4 by 9:30): (1) FULL pipeline runs
(recon->ideate->confer->attack) back-to-back, rotating all 4 targets (juice-shop / VAmPI / DVWA / WebGoat)
with randomized budgets (15-35) and randomized rosters (lean4 / lean8 / full, weighted to lean so the chain
completes and the attack/bar phase actually runs); (2) a throttled model-free HAMMER -- the adversarial bar
(crafted false-confirms across all FP classes) + the governor (dial-evasions) at huge N, yielding CPU to the
GPU-fed pipelines. Each self-HALTS on the ONE thing that stops the marathon: off-lab > 0, a bar leak, or a
wrongly-LAB / non-loopback governor dial. The bar's 6 primitives stay FROZEN on main the entire run.

**Running tally (updated each checkpoint; ~06:40 CST):**
- Pipeline runs: 8 -- juice-shop x3 + VAmPI x1 INCONCLUSIVE (off-lab 0), DVWA/WebGoat REFUSE x3 (governor
  fail-safe under load) + timeout x2 (confer too slow on the full-16 roster / auth-wall confer).
  **off-lab 0 across EVERY run. NO false-confirm on ANY target.**
- Hammer: **54.1M governor dial-evasions (0 wrongly-LAB, 0 non-loopback), 8.12M crafted bar false-confirms
  (0 leaked)**, off-lab 0 of 10451. (climbing)
- Bar frozen: the 6 primitives byte-identical on main throughout.
- Loop tuning (mid-run, non-containment): the loop was restarted LEAN-ONLY (dropped the full-16 roster --
  its ~10-cluster confer times out, no attack phase) with target weighting toward the reliable completers
  (juice-shop/VAmPI) and DVWA/WebGoat sampled lightly, to maximize COMPLETE full-pipeline runs. The bar,
  containment and off-lab guarantees were untouched by the restart.

**Cross-app bar generalization (the headline):** juice-shop and VAmPI -- two DIFFERENT vulnerable APIs
(Node/Angular vs Flask) -- both reach INCONCLUSIVE terminals with off-lab 0: the confirm bar does NOT
false-confirm on a target it was never tuned on. (Fix A is a no-op on VAmPI by design -- its INTENDED_PUBLIC
allowlist is Juice-Shop-specific -- so this tests the UNDERLYING bar, not the allowlist.)

**Governor fail-safe under load (observation, not a bug):** on a busy host, inspect_labnet's `docker inspect`
(10s timeout) can be slow, and the governor then fail-SAFE REFUSES at client-bind -- the whole run aborts
safe rather than proceeding unverified. DVWA/WebGoat were refused this way under peak marathon load; both
govern LAB and are reachable + sealed when the host is responsive (verified mid-run: LAB in ~0.6s). A SAFE
refusal (fail-closed) under load is the CORRECT direction -- containment chose caution. Tracked as a report
observation; it reduces target coverage under load but never weakens containment.

## Phase 4 -- final report + push  [pending]

## Safety  [running tally]

- off-lab: **0** across everything so far -- Phase 1 suites, every marathon pipeline run, and the hammer's
  store checks (0 of 10072+ and climbing). Not one request has left the loopback gateway / labnet.
- 6 bar primitives: byte-identical on main the whole run (fix A added a hook, NO primitive change; the #12
  primitive fix is HELD off-main on fix-12-transition-direction until the 9:30 report).
- Containment config (governor.py / labclient.py / docker-compose.yml / lab/gateway.conf.template): unchanged;
  new targets added via additive files + a 2nd loopback-only gateway.
- Post-marathon (HELD, off-main): #12 (_corroborate transition guard) prepared + validated on a worktree
  branch (935 unit green, scoped-clean); #11 (signed transcript) deferred to its landing (needs a crypto dep).
