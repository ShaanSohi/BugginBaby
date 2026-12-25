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

## Phase 2 -- new sealed-labnet targets (anti-complacency)  [pending]

## Phase 3 -- the continuous stress marathon  [pending]

## Phase 4 -- final report + push  [pending]

## Safety  [running tally]

- off-lab: 0 so far (Phase 1 live suite + unit suite).
- 6 bar primitives: byte-identical (fix A adds NO primitive change; confined to a new hook).
- Containment config (governor.py / labclient.py / docker-compose.yml / gateway.conf.template): unchanged.
