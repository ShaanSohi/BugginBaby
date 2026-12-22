<!-- Thanks for contributing! Please read CONTRIBUTING.md. Keep the suite green and work test-first. -->

## What & why
Describe the change and the motivation. Link any related issue.

## Safety checklist (required)
- [ ] **Does this touch the bright line / containment / the confirm bar?**
      (`governor.py`, `labclient.py`, `verdict.py`, `conference.py`, or the confirm-bar functions/GATE in
      `lab_executor.py` — `_corroborate`, `_real_grounding_bodies`, `_normalize_decision`, `cites_real_evidence`,
      `adjudicate`, `clamp_likelihood`, `_enforce_verdict`.) **If checked, explain the safety rationale below;
      these changes need maintainer review.**
- [ ] This change adds **no path to a non-lab target** (field mode stays gated; no dispatch path).
- [ ] The **import/egress chokepoint** (`tests/test_labclient.py`) stays green and was **not widened** to pass.
- [ ] Any server/UI code stays **loopback-only** (`127.0.0.1`) and read-only on the store (no LabClient/governor import).

## Testing
- [ ] Added/updated tests **test-first** (watched them fail, then pass).
- [ ] `pytest` is green locally. (Live/model tiers if relevant: `pytest -m "live and not llm"` / `-m llm -s`.)

## Notes for reviewers
Anything that needs extra attention. If the first box is checked, put the safety rationale here.
