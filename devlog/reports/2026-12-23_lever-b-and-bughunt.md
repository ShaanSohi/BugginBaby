# Report -- 2026-12-23: Lever-B surface-scoped corroboration (authorized landing) + bug-hunt

**Shape.** An authorized together-session landing of Lever-B (issue #3): `_corroborate`'s mechanical
transition / differential / sentinel checks were surface-blind, so they could corroborate across UNRELATED
responses -- and the corroborated path is HIGH-confidence (a `True` skips the grounding gate). The fix is a
fail-safe WRAPPER; `_corroborate` stays byte-identical. Landed to public main under a scoped barcheck + a
zero-TP-loss gate. Then a full bug-hunt run.

## Lever-B -- LANDED (merge `350c724`, main `0712b25`; #3 CLOSED)

**The change.** Added 3 module-level helpers (`_collection`, `_same_collection`, `_corroboration_is_grounded`)
plus `_corroborate_scoped` -- a wrapper that re-derives which `_corroborate` branch produced a `True` (same regex
precedence) and keeps it only when the corroboration is coherent on ONE resource/route: a transition on the
SAME path, a differential within the SAME collection, a sentinel in a non-shell grounded body. Otherwise it
DEMOTES `True -> None` (defer to the 8_001 grounding gate). `False`/`None` pass through unchanged. The single
confirm-gate caller swaps `_corroborate` -> `_corroborate_scoped`.

**Fail-safe by construction.** `_corroborate_scoped` can only ever turn a `True` into a `None` -- never create a
`True` from a `False`/`None` base (`if base is not True: return base`). A monotonicity property test pins this
over a sweep of all three branches + edge cases.

**Scoped barcheck (the authorized gate) -- all clean:**
- `sha(_corroborate)` = `93a9f057a275`, `sha(_real_grounding_bodies)` = `94b4ddaa69c1`,
  `sha(_normalize_decision)` = `eeea713c6fe0` -- **ALL unchanged**.
- `verdict.py` / `conference.py` / `governor.py` / `labclient.py` -- **blob-identical** to public main.
- The `lab_executor.py` diff vs pre-change is **confined** to the 3 new helpers + the single gate-caller swap
  (2 hunks, 1 line removed) -- no other hunk.
- Full suite **784 green**; publish gate clean.

**TP preservation -- ZERO real-TP loss:**
- The stored corpus has **10 confirmed verdicts, ALL `corroborated=None`** (grounding-path confirms). Lever-B
  only touches `corroborated=True`, so it is a **no-op on every one**: 10 confirmed before = 10 after.
- The live `/ftp` directory-listing TP still **confirms** (it is uncorroborated / grounding-path, untouched);
  the false-IDOR still does not confirm.
- So Lever-B is a purely FORWARD safeguard: it closes a latent gap (no `corroborated=True` confirm exists in the
  corpus today -- the gap is theoretical in practice, like F2), demonstrated by the 3 rewritten scoped tests
  (each pairs a cross-surface case now demoted with a same-resource companion preserved).

**Honest note on a95a90.** The night-run notes cited live run `a95a90` as the Lever-B exemplar. On inspection
it is `corroborated=null` -- an **uncorroborated, denial-grounded** confirm (its signal is a `401 Unauthorized`),
so it went through the grounding path, NOT corroboration. Lever-B does **not** touch it, and it remains as
recorded. It is a stored run from 2026-12-20, **pre-8_001**; the denial body it rested on is exactly what
8_001's 401/403 grounding-exclusion now strips, so it is a stale artifact rather than a current-code
corroboration FP. The genuine corroboration gap Lever-B closes is the one the 3 scoped tests demonstrate.

## Issues

- **#3** (`_corroborate` Lever-B scoping) -- **CLOSED** by the merge above.
- **#2** (F2 single-path SPA shell) and **#5** (Conference scorer aborts on a truncated-JSON LLMError) -- remain
  **OPEN**: both are BRIGHT-LINE, each needs its own reviewed together-session. No fabricated fixes.

## Bug-hunt

- Full unit suite: **784 passed**, 0 leaks (the 9_022 guard), 0 ResourceWarnings.
- Live `swarm -> confer -> attack` against the sealed lab: a full-roster swarm ran (**375 requests, off-lab
  0** -- no HALT); `confer` succeeded (exit 0, ranked a plan -- #5 did not trigger this run); `attack` correctly
  did **not** confirm -- its top plan probed `/ftp/package.json.bak -> 403` (a denial), which the bar rightly
  refuses to confirm (outcome inconclusive, no false-confirm). **No new bugs surfaced.** The confirm bar behaved
  correctly end-to-end on the new (post-Lever-B) main, including the 8_001 denial exclusion.

## Safety

`sha(_corroborate)` **unchanged** (`93a9f057a275`); the 4 other protected files **blob-identical** to public
main; off-lab **0**; the app `/api/launch` surface untouched; all other dev branches
(`app-lab-mode`, `field-safety-design`, `readme-gen`, `fh8-evidence-2026-12-22`, `catalog-goldset`,
`f2-evidence`, and `lever-b-corroborate-scope` itself) stay **HELD** and off the remote (only the merge landed);
repo identifier-clean (0 in tree + all history; author/committer all noreply). Every commit carries
`Co-Authored-By: Claude Opus 4.8`.
