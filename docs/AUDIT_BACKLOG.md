# Audit backlog — from NIGHT_TEST_AUDIT_2026-11-14.md

Triage of every finding from the night-shift #3 parallel audit into a tracked, actionable backlog. Triage only —
**no code changes were made in writing this file.** H1 and the two trainer nits are already fixed (test-first) on the
HELD branch `chokepoint-hardening-2026-11-14`, pending your review of its AST diff.

**Do NOT fix safeguard/adjudication-adjacent findings on an unreviewed branch.** Those are marked `adjacent = yes`
and routed to a reviewed branch; a human reads the diff before it lands. Pure-robustness LOW/NIT items are grouped onto
one `robustness-batch` branch that can land together after a single review.

## Proposed branches (pick the next one to open)
| branch | findings | nature |
|---|---|---|
| `chokepoint-hardening-2026-11-14` **(HELD, done — review next)** | H1, L6, L8 | egress-proof strengthening + 2 trainer nits; test-first |
| `verdict-corroboration-review` | M2, M4, M5, L10 | adjudication grounding + corroboration + attack-path selection — **reviewed** |
| `conference-clamp-review` | M3, L2, L3, L5 | clamp/judgment defense-in-depth + anchoring — **reviewed** |
| `governor-labclient-review` | M1, L1, N1, N2, N7 | governor fail-safe + loopback-guard consistency + stub coverage — **reviewed** |
| `robustness-batch` | M6, L4, L7, L9, L11, L12, N3, N4, N6 | pure robustness/correctness, no safeguard surface — **batch** |
| (none) | N5 | definitional note, defensible as-is — likely won't-fix |

## Full triage (every finding)
| ID | Sev | Subsystem | Safeguard/adjud-adjacent? | One-line proposed fix | Proposed branch | Disposition |
|---|---|---|---|---|---|---|
| **H1** | HIGH | chokepoint AST walker | yes (safeguard) | flag bare-imported `BANNED_ATTRS` names (map local→primitive); detection-only | `chokepoint-hardening-2026-11-14` | **fixed — pending review** |
| **M1** | MED | LabClient `_check_loopback` | yes (loopback guard) | restrict the forbidden-char scan to the authority (netloc already exact-matched) so legit `@`/space in path/query reach the wire | `governor-labclient-review` | do-together-reviewed |
| **M2** | MED | verdict / lab_executor | yes (adjudication) | gate an uncorroborated reviewer-`confirmed` through a token-overlap grounding check of `verdict.basis` vs captured snippets; downgrade to INCONCLUSIVE if it cites nothing real | `verdict-corroboration-review` | do-together-reviewed |
| **M3** | MED | conference `clamp_likelihood` | yes (safeguard) | coerce unknown support→`"no"` (or typed ValueError); fold `proposed is None`/non-finite into the NaN→floor branch | `conference-clamp-review` | do-together-reviewed |
| **M4** | MED | lab_executor `_corroborate` | yes (adjudication) | treat a status transition as observed anywhere in the sequence; return `None` (reviewer stands) when too short, not `False` (spurious downgrade) | `verdict-corroboration-review` | do-together-reviewed |
| **M5** | MED | store `reports()` | no (attack-path correctness) | add `ORDER BY rowid`/`created_at`; make "latest conference report" (`confs[-1]`) explicit so a re-confer can't attack a stale plan | `verdict-corroboration-review` | do-together-reviewed |
| **M6** | MED | store `open()` | no | set `PRAGMA busy_timeout` under WAL so cross-process writers wait instead of SQLITE_BUSY | `robustness-batch` | safe-to-batch-later |
| **L1** | LOW | governor `decide()` | yes (governor) | validate `isinstance(target, str)` at entry → refusal (fail safe on its own, not only via `govern`'s `except`) | `governor-labclient-review` | do-together-reviewed |
| **L2** | LOW | conference clamp | yes (safeguard) | gate the +0.10 convergence bonus on `support != "no"` (don't reward convergence on a falsified claim) | `conference-clamp-review` | do-together-reviewed |
| **L3** | LOW | conference `_priority_brief` | yes (judgment) | drop the prior-round aggregate-top feedback (or give each prioritizer only its own prior ranking) to remove the anchoring channel | `conference-clamp-review` | do-together-reviewed |
| **L4** | LOW | conference `cluster_findings` | no | `dict.fromkeys(...)` to dedupe concatenated cluster evidence (prompt/store bloat) | `robustness-batch` | safe-to-batch-later |
| **L5** | LOW | conference `_norm` | yes (id resolution) | case-fold only (keep `_`) or detect collisions explicitly, so distinct ids can't canonicalise together (fails closed today) | `conference-clamp-review` | do-together-reviewed |
| **L6** | LOW | trainer `wilson()` | no | clamp `k` into `[0,n]` so k>n can't crash the sqrt | `chokepoint-hardening-2026-11-14` | **fixed — pending review** |
| **L7** | LOW | review `views._span_ms` | no | broaden `except ValueError` → `(ValueError, TypeError)` (non-string `ts` would 500 `/api`) | `robustness-batch` | safe-to-batch-later |
| **L8** | LOW | trainer funnel `_with_drops` | no | clamp each stage drop at `max(0, …)` so an off-roster attack can't print a negative drop | `chokepoint-hardening-2026-11-14` | **fixed — pending review** |
| **L9** | LOW | store `save_report` | no | `INSERT OR REPLACE` (or an "already attacked" guard) and write the DB row transactionally with the `.md` so a re-run of `attack` doesn't crash on the duplicate PK after overwriting the mirror | `robustness-batch` | safe-to-batch-later |
| **L10** | LOW | lab_executor / verdict | yes (adjudication) | wire `responses_differ` into `_corroborate` for differential (IDOR) signals so the one IDOR code-check isn't dead | `verdict-corroboration-review` | do-together-reviewed |
| **L11** | LOW | verdict `_ReviewVerdict.impact_grade` | no | validate reviewer `impact_grade` against the `ImpactGrade` literal; coerce/default unknowns | `robustness-batch` | safe-to-batch-later |
| **L12** | LOW | test `loopback_server` fixture | no (test-only) | `yield` in `try`; `finally`: `shutdown()` then `server_close()` (close the leaked FD) | `robustness-batch` | safe-to-batch-later |
| **N1** | NIT | LabClient bind | yes (labclient) | wrap the bind-time `urlsplit(...).port` parse and raise `Refused` on a malformed endpoint | `governor-labclient-review` | do-together-reviewed |
| **N2** | NIT | LabClient `_Guard` | yes (labclient) | optionally forbid *extra* unpinned headers (not exploitable; one-shot permit) | `governor-labclient-review` | do-together-reviewed |
| **N3** | NIT | trainer `ece` | no | annotate/rename as band-ECE (vs literature confidence-binned ECE) or expose bin edges | `robustness-batch` | safe-to-batch-later |
| **N4** | NIT | review `app.py` | no | return 404 (not 200 `{"error"}`) for an unknown `run_id` | `robustness-batch` | safe-to-batch-later |
| **N5** | NIT | trainer `_band_stats` | no | (note only) `mean_likelihood` averages conclusive-only — consistent with the gap denominator; defensible | (none) | likely won't-fix |
| **N6** | NIT | test `test_conference.py:156` | no (test) | tighten the band-edge row to the real 0.59 ceiling (exact boundary already pinned in `test_conference_hardening.py`) | `robustness-batch` | safe-to-batch-later |
| **N7** | NIT | executor field-stub test | yes (safeguard test) | optionally also assert `execute` calls no banned module-level helper (backstopped by the import allowlist today) | `governor-labclient-review` | do-together-reviewed |

## Notes
- **Nothing touching a safeguard or adjudication was changed by this triage.** M2/M3 and every `adjacent = yes` row are
  routed to a reviewed branch and left unimplemented here, per the forward-step constraints.
- The `robustness-batch` group (M6, L4, L7, L9, L11, L12, N3, N4, N6) is pure robustness/correctness with no safeguard
  surface; it can land as one branch after a single review. Each item is test-first.
- H1/L6/L8 are already implemented (test-first) on `chokepoint-hardening-2026-11-14`; review that branch's diff next and,
  if approved, merge it before opening the reviewed branches above.
