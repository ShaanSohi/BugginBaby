# NIGHT TEST AUDIT — 2026-11-14

Consolidated, severity-ranked findings from a parallel REPORT-ONLY audit. Four Opus auditors (each structurally
unable to edit code) covered the eight subsystems in pairs; CC consolidated. **No code was changed. No safeguard was
edited. No live lab run was started.** Every finding is: where · why it matters · suggested fix (DESCRIBED, not
applied). Scratch / untracked.

**Suite status at audit time:** `.venv/Scripts/python.exe -m pytest -q` → **572 passed, 37 deselected**. Each auditor
re-ran its subsystem's tests offline; all green.

## Headline posture — the load-bearing safeguards were independently verified intact
These were actively probed for a break and held:
- **No verdict-upgrade path.** `verdict.adjudicate` is strictly downgrade-only; outcome becomes `confirmed` ONLY when
  the reviewer said `confirmed`, for every `code_corroborated` value. `_enforce_verdict`'s citation cascade only ever
  downgrades. `conference._merge` takes the most-skeptical verdict and re-clamps into that band.
- **No off-lab executor.** Selection is `govern()`-driven, default FieldExecutor; LabExecutor binding re-governs, so an
  external/unknown/unbindable target yields INCONCLUSIVE, never traffic. No cross-target pivot (every request re-governed).
- **Field executor inert by capability-absence.** `executor.py` is not on the network/asyncio import allowlist, so it
  structurally cannot import httpx/socket; `FieldExecutor.execute` just returns refused.
- **Request cap is a true backstop** (`attempts` increments on refused steps too; cap→INCONCLUSIVE, never REFUTED).
- **`clamp_likelihood` band ceilings/floors hold**, including the +0.10 convergence bonus (`min(val+bonus, hi)`-capped);
  no path raises a likelihood above its band ceiling or resurrects a falsified claim.
- **Review layer is read-only + loopback.** sqlite opened `mode=ro` (INSERT raises), binds 127.0.0.1 only, all SQL
  parameterized, no path traversal, StaticFiles mounted after `/api`.
- **Trainer math is correct.** The read-layer auditor independently re-derived every asserted metric value on the #56
  fixture (Wilson, ECE 0.2767, Brier 0.2932, yes false-rate 0.60, funnel 20→18→16→5); no formula is wrong. The
  conclusive-join never folds inconclusive into refuted. calibrate.py conforms to the default-deny import allowlist.

The findings below are therefore **robustness / correctness / coverage gaps, not invariant breaches.** The most
conservative-direction bugs (false INCONCLUSIVE) are preferred by the project's own bias over the alternative.

---

## Findings (severity-ranked across all subsystems)

### HIGH

**H1 · Chokepoint AST walker misses `from asyncio import <netfn>` bare-call egress.** `tests/test_labclient.py`
(`_violations_src`, ~L263/277). The walker enforces `BANNED_ATTRS` only on attribute-form calls
(`asyncio.open_connection(...)`) and constant `getattr`; it never inspects the *symbols* a `from X import …` binds.
Since `asyncio` is allowlisted in six modules, `from asyncio import open_connection` + a bare `open_connection(host,port)`
(or `create_subprocess_exec`, or `import … as oc`, or `*`) returns **no violation** (verified). *Why it matters:* this is
exactly the "second network path slips past the AST walk" the invariant exists to prevent — today's code is clean, so
this is a **regression-detection gap in a load-bearing safeguard**, not a live hole. *Suggested fix (SAFEGUARD — human
approval required, do NOT auto-apply):* in the `ImportFrom` branch, flag any imported symbol whose name is in
`BANNED_ATTRS`/`BANNED_OS`, and bind those local names (as `banned_bare` already does for `os`) so bare-Name calls are
caught. Add the from-import structural test (missing coverage) alongside.

### MEDIUM

**M1 · `_check_loopback` over-refuses `@`/space/control chars anywhere in the endpoint, silently refusing legitimate lab
URLs.** `bugginbaby/labclient.py:60`. The guard scans the *whole* endpoint string for `\@ \t\r\n`, but the netloc is
already exact-matched on L59, so this only rejects valid *paths/queries* — e.g. a governor-approved
`http://127.0.0.1:3000/reset?email=admin@juice-sh.op` is refused (reproduced). The governor's own path regex *allows*
`@`, so the two components disagree. The refused step is logged and the driver loop continues, masking real coverage with
no error. Fail-safe direction (refuses, never over-allows) → MEDIUM. *Fix:* restrict the forbidden-char scan to the
authority component (already exact-matched), or drop it — the exact-netloc check subsumes its security purpose.

**M2 · Attack-reviewer `confirmed` on a non-mechanically-checkable success_signal becomes CONFIRMED with no grounding
check of the reviewer's basis.** `bugginbaby/lab_executor.py:289-290` + `verdict.py:82-84`. When `_corroborate` can't
parse the signal (`corroborated is None`), adjudicate returns `(confirmed, grade, low_confidence=True)` — and unlike the
judging side (`cites_real_evidence`), the reviewer's `basis` citations are never checked against the captured responses.
*Why it matters:* a hallucinated confirm on a non-checkable signal survives as CONFIRMED (merely flagged low-confidence),
and the module's own stated hazard is that a false CONFIRMED poisons the eval set worse than a miss. *Fix:* gate the
uncorroborated-confirmed path through a token-overlap grounding check of `verdict.basis` against the response snippets
(reuse `cites_real_evidence`); if it cites nothing real, downgrade to INCONCLUSIVE. (Touches adjudication semantics →
treat as a reviewed change, not an autonomous one.)

**M3 · `clamp_likelihood` raises on `None`/unknown-support instead of flooring.** `bugginbaby/conference.py:162-172`.
`clamp_likelihood('no', None, False)` → TypeError; `clamp_likelihood('maybe', 0.5, False)` → KeyError (reproduced). The
sibling hardening module states the standard that this guarantee "must hold on its own, not only because a caller
validated first." Live callers (`_ItemOut` Field(ge=0,le=1), the `Support` Literal) keep bad input out today, so not a
live exploit — but it's a defense-in-depth gap in the keystone. *Fix:* coerce `support not in _BANDS`→`"no"` (most
conservative) or raise a typed ValueError; fold `proposed is None`/non-finite into the existing NaN→floor branch.

**M4 · `_corroborate` only checks ADJACENT status-transition pairs and returns `False` (not `None`) when it can't
evaluate, spuriously downgrading legitimate confirmations to INCONCLUSIVE.** `bugginbaby/lab_executor.py:127-131`. A
one-request confirm whose signal names e.g. "401->200" has no adjacent pair → `any()==False` → confirmed dropped to
inconclusive; a real transition with a non-matching step between is also missed. Conservative (recall loss, not a false
confirm). *Fix:* treat the transition as observed anywhere in the sequence (any earlier `from` later followed by `to`),
and return `None` when the sequence is too short, so the reviewer stands (low-confidence) rather than being contradicted.

**M5 · `store.reports()` has no `ORDER BY`, yet callers depend on row order.** `bugginbaby/store.py:123-124`. `_attack`
uses `confs[-1]` and `_ideate` uses `reports[-1]` (newest-last assumption); others take the first report with a target.
SQLite returns rowid order in practice (no index on `reports.run_id`), so it works today but is unguaranteed; after a
re-confer, `confs[-1]` could attack a stale plan set. *Fix:* add `ORDER BY rowid` (or `created_at`) and make "latest
conference report" explicit.

**M6 · `store.open()` sets no `PRAGMA busy_timeout` under WAL.** `bugginbaby/store.py:61-69`. One shared connection
serializes writes within a process (fine), but two concurrent OS processes against the same data dir get immediate
SQLITE_BUSY on the single WAL writer. *Fix:* set `PRAGMA busy_timeout=<ms>` at open so cross-process writers wait.

### LOW

**L1 · `governor.decide()` raises TypeError on `None`/non-str/bytes targets instead of refusing.**
`bugginbaby/governor.py:59-73`. `_BARE.fullmatch` is guarded only by `except ValueError`. The public `govern()` wraps
`except Exception` (fails safe), but a default-deny gate should fail safe on its own and `decide()` is called directly by
tests. *Fix:* validate `isinstance(target, str)` at the top of `decide`/`_parse`, return a refusal; or broaden the except.

**L2 · Convergence bonus is applied to falsified (`no`) verdicts.** `bugginbaby/conference.py:170-171`.
`clamp_likelihood('no', 0.0, cross_persona=True)` → 0.10 (reproduced). Band ceiling (0.15) still holds and score stays
weak-flagged, so no invariant breach — but semantically rewarding cross-persona "agreement" on a non-vulnerability muddies
the "convergence is not evidence" story. *Fix:* gate the bonus on `support != "no"`.

**L3 · `_priority_brief` feeds the previous round's aggregate top to every prioritizer.** `bugginbaby/conference.py:363-366`.
An anchoring channel that can manufacture consensus faster than genuine independent agreement, weakening the signal that
consensus is meaningful. No safety breach (the clamp still governs). *Fix:* drop the aggregate-top feedback, or give each
prioritizer only its OWN prior ranking.

**L4 · Cluster evidence concatenated across members without dedup.** `bugginbaby/conference.py:395`. Duplicates bloat the
prompt text and stored evidence; harmless to matching. *Fix:* `dict.fromkeys(...)` to dedupe order-preserving.

**L5 · `_norm` underscore-stripping can collide distinct cluster ids.** `bugginbaby/conference.py:215` (used 223/235).
`"a_b"`→`"ab"` could collide with a sibling `"ab"`; fails closed (spurious round rejection → retry → raise), never
mis-maps. Unreachable with current fixed slugs. *Fix:* case-fold only (keep `_`), or detect collisions explicitly.

**L6 · `wilson(k, n)` raises on k>n instead of returning a clamped interval.** `bugginbaby/trainer/calibrate.py` (wilson).
For k/n>1 the radicand goes negative, `**0.5` returns complex, and `max()` throws TypeError (reproduced `wilson(3,2)`).
**Unreachable** — callers always pass `k=len(conf) ≤ n=n_conclusive` — so defensive only. *(Tonight's trainer code.)*
*Fix:* clamp `k = max(0, min(k, n))` at entry, or guard the radicand with `max(0.0, …)`.

**L7 · `views._span_ms` catches only `ValueError`, not `TypeError`.** `bugginbaby/review/views.py:228-237`. A non-string
truthy `ts` (int epoch) would reach `fromisoformat` and raise TypeError, 500-ing `/api/run/{id}`. **Not reachable from the
real store** (schema `ts TEXT NOT NULL`, always isoformat) — a completeness gap in the helper just hardened tonight.
*Fix:* broaden to `except (ValueError, TypeError)`.

**L8 · Funnel drops can go negative and `executed`/`confirmed` use a different population than the scorecard.**
`bugginbaby/trainer/calibrate.py` (`_with_drops`, funnel). An off-roster attack (ranked∉ or finding∉) yields a negative
drop and funnel counts (all attacks) diverge from the scorecard (ranked∩executed). Masked in the nested fixture.
*(Tonight's trainer code.)* *Fix:* `max(0, …)` on each drop and/or document that the funnel counts all attacks while the
scorecard counts only the join.

**L9 · Re-running `attack` on the same run_id crashes on a duplicate `report_id` PK after overwriting the `.md` mirror.**
`bugginbaby/store.py:108,119`. `report_id = f"{run_id}-{agent}"` is deterministic; the `.md` is overwritten (L118)
*before* the failing INSERT (L119), leaving the notebook updated but the DB row stale, then an unhandled traceback. *Fix:*
`INSERT OR REPLACE` (or an "already attacked" guard) and write the DB row transactionally with / before the file.

**L10 · `responses_differ` (the IDOR code-check) is defined but never wired into `_corroborate`.**
`bugginbaby/lab_executor.py:117-135` / `verdict.py:31-35`. Every IDOR-style confirm falls to the `None` path
(low-confidence, never mechanically corroborated) even when two captured responses materially differ. Conservative, but
the one available IDOR primitive is dead code. *Fix:* when the signal denotes a differential, call `responses_differ`
across the relevant captured pair.

**L11 · Reviewer `impact_grade` is an unvalidated str passed through verbatim on CONFIRMED.**
`bugginbaby/lab_executor.py:64-70` / `verdict.py:28,81`. `_ReviewVerdict.impact_grade: str | None` isn't constrained to
the `ImpactGrade` Literal; `"sev1"`/`"HIGH"`/garbage is stored as-is. Data-quality only. *Fix:* validate against
`{low,medium,high,critical}`, coerce/default unknowns.

**L12 · `loopback_server` test fixture leaks its listening socket (the KNOWN item).** `tests/test_labclient.py:99-119`.
Teardown calls `srv.shutdown()` but never `srv.server_close()`; no `try/finally`, so an assertion failure skips teardown.
Test-only, no production impact. *Fix:* `yield` inside `try`; in `finally` call `shutdown()` then `server_close()`.

### NIT
- **N1** `labclient.py:112` — bind-time `urlsplit(...).port` can raise ValueError (not `Refused`) on a malformed governor
  endpoint; only reachable via a governor bug, bind doesn't dial. *Fix:* wrap and raise `Refused`.
- **N2** `labclient.py:93` — `_Guard` pins permitted headers present+equal but doesn't forbid *extra* unpinned headers;
  not exploitable (one-shot permit, reentrancy refused). Noted for completeness.
- **N3** `calibrate.py` (ece) — it's a support-band-binned ECE, not literature confidence-binned ECE; internally
  consistent and docstringed. *Fix:* annotate as "band-ECE" / expose bin edges. *(Tonight's trainer code.)*
- **N4** `review/app.py:45-47` — unknown `run_id` returns HTTP 200 `{"error":"unknown run"}`; a 404 would be conventional.
- **N5** `calibrate.py` (`_band_stats`) — `mean_likelihood` averages conclusive only (consistent with the gap denominator);
  a defensible definitional choice worth noting.
- **N6** `tests/test_conference.py:156` — band-edge row asserts partial `≤ 0.60` (real ceiling 0.59); too loose to guard
  (the exact 0.59 boundary IS pinned in `test_conference_hardening.py:18`).
- **N7** `executor.py:52-74` — the field-stub structural test inspects only the class body; a future module-level helper
  would pass it. Adequately backstopped by the import allowlist. *Fix (optional):* keep the allowlist test as primary.

---

## Missing test coverage (consolidated — to add later, all autonomous-safe fixtures/reads)
1. **from-import egress** structural case (`from asyncio import open_connection` + bare call) — would catch **H1**.
2. **`@`/space in a lab URL path/query** reaching the wire (or a conscious refusal) — would catch **M1**.
3. **`clamp_likelihood(None, …)` / unknown support** flooring — would catch **M3**.
4. **`_corroborate`** on a single-response confirm / non-adjacent transition / the sentinel & `responses_differ` branches /
   empty responses — would catch **M4**, **L10**.
5. **uncorroborated/non-checkable `confirmed`** asserting whether basis grounding is enforced — **M2**.
6. **`governor.decide()` on `None`/non-str** returns a refusal, not raises — **L1**.
7. **`store.reports()` ordering** + two conference reports in one run (`confs[-1]` after re-confer) — **M5**.
8. **two-process write** (busy_timeout) — **M6**; **re-run `attack`** duplicate PK — **L9**.
9. **`wilson(k>n)`** — **L6**; **`_span_ms` non-string ts** — **L7**; **funnel negative drop / funnel-vs-scorecard count
   agreement** — **L8**.
10. **`/api/run/{id}` unknown id**, and `/api` when `BUGGINBABY_DATA` has no `bugginbaby.db` (FileNotFoundError→500).
11. **convergence-bonus semantics on `no`** (**L2**); **`_merge` mixing partial+yes** (the conservative pull-down);
    **cluster-evidence dedup** (**L4**).

## Recommended triage for the morning (CC's read, not applied)
- **H1** and **M2/M3** touch safeguards / adjudication → own reviewed branch, STOP-for-approval, test-first (do not
  auto-apply). **H1** is the highest-value *safety test* to add (it hardens the walker that the whole egress story rests on).
- **M4, M5, M6, L9** are plain correctness/robustness in the attack/persistence path → safe, own small branch, test-first.
- **L6, L7, L8, N3** are trivial defensive hardening in tonight's trainer/review code and are **candidate follow-ups on the
  held `trainer-calibration-2026-11-14` branch** before any merge — all unreachable today, none urgent.
- **L1, L2, L3, L4, L5, L10, L11, L12, N1–N7** — nice-to-have; batch when touching the relevant module.
