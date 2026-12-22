# M8 Field-Safety Design (REPORT-ONLY)

**Status:** design only. **Nothing here is implemented, and nothing here may dispatch at a real target.** The
only thing built this run is the inert ROE-as-code parser (`bugginbaby/field/roe.py`, HELD on
`field-safety-design`); it holds no capability to reach anything. Every governor/LabClient change named below
is a **[BRIGHT-LINE]** item for the together-session — it does not land autonomously. Today there is no field
tier: the governor is default-deny and `Mode` is `{LAB, REFUSE}` only.

## The principle
Field mode is the deliberately-last milestone, and it does not open until **three things are simultaneously
true, each proven structurally before any capability exists**:
1. A **two-source rules-of-engagement** authorization (ROE-as-code), merged to the stricter, is present and
   non-empty (built, inert: `bugginbaby/field/roe.py`).
2. A **per-action human gate** stands between the planner and any field request.
3. The **corroboration fix (8_001 surface-scoped grounding)** has landed — a field confirm must be
   trustworthy, and today it is not (the P2 cross-body collision). Field mode must not inherit a bar that
   false-confirms.

Until all three hold, the app shows field mode as a **disabled "coming in M8" affordance** with no dispatch
path (see `docs/APP_PLAN.md`).

## The two-chokepoint model (4_038)

```mermaid
flowchart LR
  P["planner / executor (M8)"] --> RG{{"ROE gate\n(roe.authorize + merge_strict)\nNEW, tighter SECOND chokepoint"}}
  RG -->|"in ROE scope + window + caps"| HG{{"per-action human gate (4_037)\nexplicit approve per request"}}
  RG -->|"outside ROE / empty / expired"| X1["REFUSE (fail closed)"]
  HG -->|"approved"| GOV{{"governor.decide\n(the EXISTING chokepoint, unchanged)"}}
  HG -->|"denied / timeout"| X2["REFUSE"]
  GOV -->|"FIELD + authorized"| LC["LabClient (single egress)"]
  GOV -->|"anything else"| X3["REFUSE (default-deny)"]
  LC --> T[["authorized field target"]]
  classDef gate fill:#fff4e5,stroke:#b26a00; classDef deny fill:#ffebee,stroke:#c62828;
  class RG,HG,GOV gate; class X1,X2,X3 deny;
```

The ROE gate is a **tighter second chokepoint in front of the governor, never a replacement for it.** A field
request must pass the ROE gate AND the per-action human gate AND the governor. Each only ever *narrows*
authorization (stricter-only); none can widen another. The governor stays the final default-deny gate.

## Components (each a [BRIGHT-LINE] together-session item — DESIGN ONLY)

### 4_035 — ROE-as-code (BUILT, inert) `bugginbaby/field/roe.py`
Load an ROE (allowed hosts/paths, time window, rate caps); `merge_strict` two ROEs to the stricter (scope
intersection, min limits, tightest window); refuse on empty intersection or absent ROE. Property-tested: every
merge ≤ both inputs; disjoint hosts always refuse; absent/invalid always refuses. **Two-source** means a field
op requires at least two independent ROEs (e.g. the target owner's and the operator's), merged — so neither
party alone can authorize. Pure logic, no network, no governor import. **Integration (not built):** feed the
merged ROE into the gate below.

### 4_038 — the ROE gate as a tighter second chokepoint **[BRIGHT-LINE: governor]**
A `Mode.FIELD` would be added to the governor, reachable ONLY when a validated merged ROE authorizes the exact
(host, path, time) of the request and the human gate approved it. **Governor change (do NOT implement):** add
`FIELD` to `Mode`; in `decide`, a field target is REFUSE unless `roe.authorize(merged, host, path, now)` is
true AND a signed approval token for this action is present. The ROE check runs *before* the existing lab
logic and can only subtract. Needs the governor near-miss fuzz (FH2 §7) extended to the field boundary.

### 4_036 — capability-absence proof for a field executor **[BRIGHT-LINE: labclient / chokepoint walk]**
Before a field executor exists, prove (structurally, like `test_labclient.py`'s AST allowlist) that **no code
path can reach a field target except through the governor+LabClient chokepoint**, and that the field executor
module holds no socket/httpx/subprocess of its own. The proof is the admission ticket: the executor is written
only after the walk is extended to cover it and is green. **Change (do NOT implement):** extend the chokepoint
AST walk + the LabClient allowlist to the field executor's file, default-deny.

### 4_037 — per-action human gate **[BRIGHT-LINE: governor / executor loop]**
Every field request pauses for an explicit human approval of *that specific action* (method, URL, intent) —
not a session-wide "go". Approval yields a short-lived, single-use token the governor requires. No batching,
no "approve all". **Change (do NOT implement):** an approval broker between planner and governor; the governor
requires a valid unused token per field request. The app's UI would surface the pending action and the
approve/deny control (the one human-in-the-loop surface).

### 4_039 — expiring authorization **[BRIGHT-LINE: governor]**
Authorization is time-boxed by the ROE window AND the approval token's short TTL; both expire. A run that
outlives its window halts. `roe.authorize` already enforces the window; **the governor change (do NOT
implement)** is to re-check expiry on every request (never cache a Decision — it already doesn't) and to refuse
once the window closes or the token's TTL lapses.

### 4_040 — responsible-disclosure packaging (no bright-line code)
On a confirmed field finding, auto-assemble a disclosure package: the signed containment transcript (FH3 §250),
the ROE + approvals that authorized it, the evidence, and a vendor-ready writeup — and **withhold public
exposure** behind a disclosure workflow. Docs/tooling only (read-only over the store, like the instruments); no
governor/LabClient change. The first step toward this is the accountability surface (FH3 §249–§251).

## What this run did and did not do
- **Did:** built the inert ROE parser + property tests (held); wrote this design; added the disabled field
  affordance to the app.
- **Did NOT:** touch `governor.py` / `labclient.py`; add any `Mode.FIELD`; create any path that reaches a
  non-lab target. There is no field dispatch anywhere.
- **Gating on the corroboration fix:** field mode must wait for 8_001 (surface-scoped grounding) so a field
  confirm is trustworthy. That fix is itself a bright-line together-session item (see `docs/AUDIT_BACKLOG.md`).
