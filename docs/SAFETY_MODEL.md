# The BugginBaby safety model

BugginBaby is a multi-agent pentest **learning** tool. It is built so it **cannot** reach anything
but a target you have sealed into a lab, and so its one safety-critical judgment -- whether a
finding is a real confirm -- is made by a small, frozen, evidence-grounded core that no agent and no
autonomous change may quietly alter. This page is the one-stop explanation of how that holds. For
the quick tour see the [README](../README.md); for private vulnerability reporting see
[`SECURITY.md`](../SECURITY.md); for the acceptable-use boundary see the responsible-use notice.

## 1. Containment -- it cannot leave the lab

Four layers, each independently sufficient to keep traffic in the lab:

- **Sealed labnet, lab-only by default.** Lab apps run on an `internal: true` Docker network with no
  route out. Traffic reaches a target only through a **loopback gateway** (`127.0.0.1`), never the
  labnet IP directly.
- **Default-deny governor.** A target is touched only if *every* containment check passes; anything
  else, or any error, is `REFUSE`. The governor is consulted up front and is the only thing that can
  authorize a request.
- **One network chokepoint.** All target traffic goes through `LabClient`, which is re-governed on
  every call and pinned to the loopback gateway. There is no second egress path.
- **Field mode stays gated.** There is no autonomous path to a non-lab target; the field capability
  is held behind its own review.

The invariant is checked, not asserted: live tests record the **wire** and prove `event log == wire`
and every URL is `127.0.0.1`, and a suite-wide tripwire (9_024) re-checks off-lab `== 0` after every
live test.

## 2. The confirm bar -- a three-valued, evidence-grounded judgment

A finding is never "confirmed" on an agent's say-so. The bar is three-valued (confirmed /
inconclusive / refuted) and **grounds** every confirm against the actual response bodies recon saw:

- A claim is grounded only if its cited evidence matches the **body of the surface the success
  signal names** (surface-scoped grounding, 8_001 -- matched by path prefix, so a named directory
  scopes its subtree).
- App-shell echoes and standard denial/error pages are **excluded** from grounding, so a SPA shell
  or a 401 template can't masquerade as a finding.
- Self-adjudication is bounded: likelihoods are clamped, verdicts are enforced, and corroboration is
  required for the strongest claims.

The bar is now surface-scoped and fail-closed on all four identified axes, each landed through its own
maintainer together-session: grounding (8_001), corroboration (Lever B -- same-resource scoping wrapper
on `_corroborate`), model-error fail-close (#5 -- scorer floor + planner skip on `LLMError`), and the
single-path SPA-shell case (F2, #2). A **standing adversarial guard** (`tools/adversarial.py`, in the
default suite) replays crafted false-confirms in each known FP class through the READ-ONLY bar every run,
so a regression that admitted one would fail the suite. The remaining open frontiers (tracked as public
`bright-line` issues, reviewed not patched) are the DEEPER corroboration work -- `_corroborate`
resource-scoping beyond the wrapper and routing a corroborated denial through the grounding gate
(9_003 / 9_004) -- and the shared `_path_under` surface predicate (9_002).

## 3. The bright line -- a frozen, verifiable core

The containment + confirm-bar code is the **bright line**: `governor.py`, `labclient.py`,
`verdict.py`, `conference.py`, and the confirm-bar functions + GATE in `lab_executor.py`
(`_real_grounding_bodies`, `_normalize_decision`, `_corroborate`, `cites_real_evidence`,
`adjudicate`, and the enforcement/clamp helpers).

It does not change through an agent, an autonomous run, or a drive-by PR. It changes only through a
maintainer **together-session** plus a green, fail-closed gate. Its integrity is *mechanically*
verifiable: the 5 files must be blob-identical to public `main`, and each bar primitive's **AST-sha**
(a hash of its exact source) must match. Any drift is a tripwire, not a silent edit.

## 4. How a bright-line change lands

1. **Evidence first.** A candidate is argued with a dossier (`tools/dossier.py`): a scan of real
   stored confirms, a synthetic reproduction, a shadow simulation of the fix, a fuzz, and a
   0-true-positive-loss check. The simulation never touches the live bar.
2. **Together-session.** A maintainer reviews the dossier and the exact diff.
3. **Fail-closed gate.** `python -m tools.gate [--live]` must pass end to end: full suite, barcheck,
   off-lab-0, publish gate, and the **live** attack suite -- because a stored-corpus replay alone is
   not enough (the 8_001 exact-vs-prefix regression was live-only).
4. **Audit trail.** The gate appends a PASS line to [`BAR_CHANGELOG.md`](BAR_CHANGELOG.md).

On a public PR, a CI barcheck (9_015) blocks any change to a bar primitive that lacks the
`bright-line` label and maintainer review.

## 5. The architecture

A navigable module graph can be built locally with `/graphify` (output lands under `graphify-out/`,
which is gitignored): open `graph.html` to explore, or read `GRAPH_REPORT.md` for the plain-language
tour. Start at the governor and `LabClient` nodes to see the chokepoint, and at `lab_executor` /
`verdict` for the bar.

---

*Report a containment or bar weakness privately via [`SECURITY.md`](../SECURITY.md). Everything here
is lab-only, tool-design level; there are no operational real-world-attack playbooks in this repo.*
