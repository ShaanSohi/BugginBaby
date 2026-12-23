---
name: Bright-line concern
about: A finding in the confirm bar / governor / LabClient / containment that needs maintainer review, not a drive-by fix
title: "[bright-line] "
labels: bright-line, needs-together-session
---

> The **bright line** is the containment + confirm-bar code (`governor.py`, `labclient.py`,
> `verdict.py`, `conference.py`, and the confirm-bar functions + GATE in `lab_executor.py`). A change
> there needs a maintainer **together-session** and a green `tools/gate.py` run -- it does NOT land
> through a drive-by PR. Use this template to **report** the concern; do not attach a fix to the bar
> itself. See [`docs/SAFETY_MODEL.md`](../../docs/SAFETY_MODEL.md).
>
> If this is an exploitable **containment escape** (a way to reach a non-lab target, a governor
> bypass, a `LabClient` dialing elsewhere), report it PRIVATELY via
> [`SECURITY.md`](../../SECURITY.md) instead -- not here.

**Which primitive / file**
e.g. `_corroborate`, `_real_grounding_bodies`, the GATE in `lab_executor.py`, `governor.py` ...

**The concern**
What the current behavior is and why it is wrong or risky -- a false-confirm class, a scoping gap, a
containment edge case, a self-adjudication gap.

**Evidence**
A stored run id, a failing/xfail test, a synthetic repro, or a dossier (`python -m tools.dossier`).
Prefer a **shadow** simulation of any candidate fix -- never a live edit to the bar.

**Proposed direction (optional)**
A sketch for the together-session -- NOT a PR against the bar.
