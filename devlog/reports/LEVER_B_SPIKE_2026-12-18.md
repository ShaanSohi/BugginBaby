# Lever B design spike — 2026-12-18 (report-only; the assistant + Gurshaan choose)

Data + options, no behavior change. The one branch artifact from this spike is the Q1 strict-xfail
characterization suite (committed, `66437f3`). Everything here is for a reviewed together-session decision.

---

## Q1 — the `_corroborate` scoping gap (proven by strict-xfail tests on `night-bugfix-2026-12-18`)
`_corroborate(success_signal, responses)` receives only a **flat list of `LabResponse`** (status + body, **no
per-request path**), so it cannot scope a check to one resource. Three xfail(strict=True) tests pin the gap
(`tests/test_lab_executor.py`): each fails today, and will xpass→FAIL once a scoped fix lands.
- **transition** — `"401 -> 200"` corroborates a 401 on one endpoint and a 200 on **another** (`_TRANSITION` scans a
  flat status list; "from anywhere → to anywhere").
- **differential** — the loose `_DIFFERENTIAL` words (`differ|another user|…`) corroborate **any** two consecutive
  responses that differ, not a designated same-route object pair.
- **sentinel** — `_SENTINEL` substring-matches **all** bodies, **including the SPA shell**.

**And (documented, no test):** in the attack loop the grounding gate is `if corroborated is None:` — so a non-None
corroboration **skips grounding entirely** and `adjudicate` returns `low_confidence=False` (**HIGH-confidence**). So the
moment any real run produces a corroboration (none of the 5 baseline runs did), these gaps would mint a **high-confidence**
false confirm. "Require corroboration" is unsafe until corroboration is scoped — matches CHAT_REFERENCE §77.

## Q2 — planner origin: success_signal restates an OBSERVATION, not an IMPACT
Path: `conference.py` `PLANNER_SYSTEM` → `_PlanOut` → `Plan.success_signal` (line ~496). Across the **14** baseline plans
(5 runs), **5 are verbatim recon evidence-lines** (`GET <path> -> <status> <tag>`), and several of the other 9 restate a
bare status — including **401/403 denials defined as the "success" condition**. Only the injection-class signals name a
distinguishing content marker (e.g. `"You have an error in your SQL syntax"`). Examples:
- observation-echo: `GET /api/Challenges -> 200 application/json` (→ FP-A); `GET /ftp/package.json.bak -> 403 … Error Only
  .md and .pdf files are allowed` (→ FP-B); `200 application/json`; `200 text/plain /ftp/../etc/passwd`.
- denial-as-success: `For any endpoint not protected by authentication, a 401 Unauthorized response …`.
- better (impact-ish): `The response contains a SQL error message such as 'You have an error in your SQL syntax'`.

So any re-fetch that merely reproduces the observed status "meets" the signal. This is the upstream origin of both FPs.
`conference.py` is invariant — **not changed**.

## Q3 — feasibility probes (6 GETs via LabClient+Governor; off-lab = 0; contained)
Target: the `/ftp` developer-backup challenge (GET-only, no auth). Lab is **Juice Shop 6.2.0-SNAPSHOT**.
| probe | status | bytes | finding |
|---|---|---|---|
| `GET /` | 200 | 9984 | the Angular SPA shell (reference) |
| `GET /ftp/package.json.bak` | **403** | 1934 | baseline — filter blocks `.bak` ("Only .md and .pdf files are allowed!") |
| `GET /ftp/package.json.bak%2500.md` | **200** | 4261 | **BYPASS WORKS** — returns the real `package.json` (`"name":"juice-shop","version":"6.2.0-SNAPSHOT","intentionally insecure JavaScript Web Application"…`) |
| `GET /ftp/package.json.bak%00.md` | 400 | 2455 | raw null rejected (BadRequest) — only the double-encoded `%2500` works |
| `GET /ftp/legal.md` | 200 | 3047 | a legitimately-allowed `.md` (control) |
| `GET /ftp/coupons_2013.md.bak%2500.md` | 200 | 131 | second backup challenge — bypass also returns (encrypted) coupon data |

Two load-bearing facts for Lever B:
1. **LabClient sends the encoded path AS WRITTEN** — the dialed endpoint was `…/ftp/package.json.bak%2500.md` (the
   `%2500` is NOT normalized). So an attack playbook can send the bypass through the existing chokepoint unchanged.
2. **A distinguishing sentinel exists.** The bypassed body contains `"juice-shop"`, `6.2.0-SNAPSHOT`, `"intentionally
   insecure JavaScript Web Application"` — **absent from the SPA shell AND from the 403 denial body**. A sentinel check
   scoped to the bypass response would mechanically distinguish a real read from both false-positive classes.

## Q4 — Lever B v1 options (target: the `/ftp` backup; GET-only, no auth). Each: files · invariants · RED→GREEN.
**(i) Scope corroboration** (the §77 prerequisite). Make each check resource-scoped:
- transition: a `from→to` on the **same target resource** (the gate must pass per-response path into the check);
- differential: a designated **same-route object pair** (`/api/X/{a}` vs `/api/X/{b}`), not any two differing responses;
- sentinel: a **distinguishing** marker that is absent from the shell + the baseline/denial bodies.
- Files: `lab_executor.py` `_corroborate` + its call site (needs per-response path) — **INVARIANT (together-session)**.
- RED→GREEN: the three Q1 xfail tests flip to pass (xfail removed) + a positive test that a same-resource `403→200`
  bypass corroborates while a cross-endpoint pair does not.

**(ii) Planner signal quality.** `success_signal` must state an **impact** plus a **scoped, checkable marker**, never
restate an observation (reject `GET <path> -> <status>` echoes).
- Files: `conference.py` `PLANNER_SYSTEM` (and/or a post-validator on `Plan.success_signal`) — **INVARIANT (together-session)**.
- RED→GREEN: a test that an observation-echo signal is rejected/rewritten; an impact+marker signal passes.

**(iii) Driver playbook step** (steering only — the verdict still comes from reviewer + bar). For a known challenge
class (extension-filter backup), propose the **request PAIR**: the baseline (`…/package.json.bak` → expect 403) then the
bypass (`…/package.json.bak%2500.md` → expect 200 + the sentinel). This manufactures a **scoped, same-resource
403→200 transition with a distinguishing sentinel** — exactly what a scoped `_corroborate` can verify.
- Files: `lab_executor.py` driver prompt / a small playbook helper — **non-invariant (steering)**.
- RED→GREEN: a deterministic test that, given a 403 on `X.bak`, the playbook's next proposal is `X.bak%2500.md`.

**THE LOGIN TRAP (must be in any auth-bypass check).** A `401 → 200` after a **legitimate** login is normal auth, not a
finding. Any auth-bypass corroboration must compare the attack payload against an **equivalent invalid-credentials
baseline on the same endpoint** — only a `200` that invalid creds do NOT also produce is a bypass. (The `/ftp` backup
lever sidesteps this: it is GET-only, no auth, so the 403→200 is an extension-filter bypass, not an auth flip — a clean
first lever precisely because it avoids the login trap.)

## Q5 — recommended sequence + what needs Gurshaan's call
1. **Scope `_corroborate` first** (Q4-i) — the §77 prerequisite; without it, "require corroboration" mints high-confidence
   false positives. The Q1 xfail suite is the acceptance test.
2. **Lever B v1 = the `/ftp` backup** (Q4-iii playbook + Q4-i scoped sentinel): GET-only, no auth, a real distinguishing
   sentinel, no login trap. The first genuinely **corroboratable** confirm the pipeline can earn.
3. **Then** consider requiring corroboration, and the planner signal fix (Q4-ii), as separate reviewed steps.

**Needs Gurshaan's call (all touch invariant/confirm-path):** (a) the `_corroborate` scoping change + its signature
(passing per-response path); (b) the `PLANNER_SYSTEM`/`success_signal` change; (c) whether/when to flip the bar to
"require corroboration". The driver playbook (iii) is steering-only and lighter-touch, but its value depends on (i).

_Probe evidence raw heads are inline above; off-lab = 0 on all 6 probes._
