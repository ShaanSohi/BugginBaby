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

## Gate-PASS log (auto-appended by tools/gate.py --changelog)
