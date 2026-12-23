# Bar changelog

Append-only record of every **bright-line** change -- the confirm bar / governor / `LabClient` / the
confirm-bar functions + GATE in `lab_executor.py` -- and the gate evidence that let it land. A
bright-line change lands ONLY through the maintainer together-session **and** a green fail-closed
gate; this file is the public audit trail that it did.

New PASS lines are auto-appended by `python -m tools.gate --changelog` (9_006 / 9_031) after a full
gate run (suite / barcheck / off-lab-0 / publish [/ live]). The barcheck proves the 5 protected
files are blob-identical and the bar primitives' AST-sha matches the base, so a line here means the
bright line was verified byte-identical at that commit (or, for a deliberate change, reviewed).

## History

- **8_001 surface-scoped grounding** (merged into `main`) -- the confirm gate grounds an
  uncorroborated confirm only on a body from the surface its `success_signal` names, matched by
  PREFIX (`p == s or p.startswith(s + "/")`). Catalog precision 0.143 -> 0.333, recall 0.25 held,
  0 TP lost. The earlier EXACT-match attempt was gate-ABORTED (a `/ftp` directory->file TP loss the
  live suite caught, which the stored-corpus replay missed) -- which is why the live attack suite is
  part of `tools/gate.py --live`.

- **Lever-B surface-scoped corroboration** (merged into `main`, authorized together-session
  2026-12-23; issue #3). `_corroborate`'s transition/differential/sentinel checks saw only a flat
  status list, so they could corroborate across UNRELATED responses (401 on one surface + 200 on
  another "confirming" a claim; any two differing endpoints an "IDOR"; a sentinel only in the SPA
  shell). The corroborated path is HIGH-confidence (a `True` skips the grounding gate), so these were
  the most dangerous latent false-confirms. Fix: a fail-safe WRAPPER `_corroborate_scoped` that keeps
  a `True` only when the corroboration is coherent on ONE resource/route (transition on the same path,
  differential within the same collection, sentinel in a non-shell grounded body) and otherwise
  DEMOTES `True -> None` (defer to the 8_001 grounding gate); `False`/`None` pass through unchanged
  (a monotonicity property test pins this). **sha-unchanged proof:** `_corroborate` = `93a9f057a275`,
  `_real_grounding_bodies` = `94b4ddaa69c1`, `_normalize_decision` = `eeea713c6fe0` -- ALL unchanged;
  `verdict`/`conference`/`governor`/`labclient` blob-identical; the `lab_executor.py` diff is confined
  to the 3 new helpers + the single gate-caller swap. **TP preservation:** the stored corpus has 10
  confirmed verdicts, ALL `corroborated=None` -> Lever-B is a no-op on every one (10 before = 10
  after, 0 TP lost); the live `/ftp` TP still confirms; full suite 784 green.

## Gate-PASS log (auto-appended by tools/gate.py --changelog)
