# Morning report — 8_001 surface-scoped grounding (the approved confirm-bar change), HELD for merge

**Context.** Implemented the bright-line confirm-bar change Gurshaan reviewed and approved in the
together-session — **exactly** the approved design, strictly scoped. It is **HELD** on `corroboration-8001`;
**not merged, not pushed**. Only this report lands on public `main`.

## The change (exactly the approved design)

At the confirm gate, an uncorroborated `confirmed` now grounds only on bodies from the **surface its
success_signal names**.

- **New helpers** in `lab_executor.py` (self-contained, pure):
  - `_signal_surfaces(success_signal)` — ports the `collide` detector's named-surface extraction (first
    url-path token, normalized), returning every named surface (union).
  - `_scoped_grounding_bodies(success_signal, responses, sent_sigs)` — takes `_real_grounding_bodies`' output
    and keeps only the bodies whose request URL path matches a named surface (case-insensitive; union when
    several are named). Approved fallback → empty set when the signal names no surface, or no kept body is on
    a named one.
- **One gate line** changed: `bodies = _real_grounding_bodies(...)` → `bodies = _scoped_grounding_bodies(success_signal, ...)`. Everything else in the `confirmed` block is identical.

## Stricter-only (the safety guarantee)

`_scoped_grounding_bodies` output is always a **SUBSET** of `_real_grounding_bodies` — property-tested over 400
randomized cases. So the change can only turn a confirm **into** an inconclusive, never create one.

## Extraction reproduces the corpus

The ported extraction reproduces the FP-corpus's `named_surface` for all three entries: **9c5346 →
/api/complaints, a2805b → /ftp/package.json.bak, 44283e → /metrics** (verified against the per-cluster stored
`success_signal`). 44283e names two surfaces (/metrics + /encryptionkeys); the union keeps /metrics.

## LIVE-bar re-check (not just shadow)

Replayed every confirmed cluster in the store through the **new** bar, cross-checked with the `collide`
detector (7 confirms, 4 collisions):

- **The 2 corpus FPs flip to inconclusive** (9c5346, a2805b). ✅
- **The TP (44283e /metrics) stays confirmed**; the other grounded TP (e6534d, grounds on its own
  /rest/admin/application-version) also stays confirmed. **0 TPs flipped.** ✅
- **0 pathless-signal flips** — no real confirm was downgraded for lacking a named surface (production signals
  name their surface).
- **2 additional collisions also flip** (830e1c, e1c0e5) — same denial-collision class as the corpus FPs (the
  signal names a 403-denied surface, the basis grounds on an unrelated /ftp 200). These are **further correct
  FP reductions, not TP losses**. One corroborated confirm (a95a90) is unaffected (the grounding gate is
  skipped for corroborated confirms).

Net on the live bar: **4/4 collision confirms → inconclusive, 0 TPs flipped.**

## barcheck (primitives untouched)

`git diff` against `main` shows `lab_executor.py` changed in exactly two ways: the three new helpers, and the
one gate line. **No bar primitive was edited** — `_corroborate`, `_real_grounding_bodies`,
`_normalize_decision`, `adjudicate`, and `cites_real_evidence` are byte-identical to `main`; and
`verdict.py` / `conference.py` / `governor.py` / `labclient.py` are **blob-identical** to `main`.

## Test adaptations (for the merge reviewer)

The approved stricter bar made a few **existing** bar tests red because they used synthetic, **path-less**
success_signals (the old bar ignored the surface). To keep the suite green while preserving each test's intent
("a real on-surface body grounds a confirm"), their signals now **name the surface** the body is on — realistic,
matching production signals (per the corpus). Specifically: the default `a_plan` signal in the two bar-test
files, plus five confirm-expecting tests. Inconclusive-expecting and corroborated tests are unchanged. This is a
test-realism adaptation, not a change to the fix; flagged here for review.

## Verification summary

- Full suite **green: 771 passed, 37 deselected, 3 xfailed** on `corroboration-8001` (the 3 xfails are the
  separate `_corroborate`-scoping Lever-B characterizations — untouched here).
- LIVE-bar re-check: **2/2 corpus FPs → inconclusive, 0 TPs flipped** (+2 same-class collisions, correct).
- barcheck: only the gate line + new helpers; primitives + the four protected files byte-identical.
- **off-lab 0** on a smoke pipeline run (3 requests; store 7,542 total, 0 off-lab).

## Status

**HELD on `corroboration-8001` — not merged, not pushed.** For Gurshaan's **final merge go**. The fix is the
last gate before M8 field capability (a field confirm must be trustworthy). Every commit carries the noreply
identity + `Co-Authored-By: Claude Opus 4.8`.
