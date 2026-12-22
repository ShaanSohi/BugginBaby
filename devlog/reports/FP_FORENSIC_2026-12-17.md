# False-positive forensic + surface map — 2026-12-17

**Report-only.** No code changed, no fix designed, nothing re-run — all from the existing store. The 5-run post-merge
baseline produced two grounding-only CONFIRMED verdicts; this is their precise anatomy + a surface catalog for the next
lever (which the assistant designs with Gurshaan). Neither FP is the SPA-shell class (both bodies `shell=None`), so the
merged shell-exclusion fix correctly does not touch them.

---

## PART 1 — anatomy of the two false-positive confirms

### FP-A — run `20261217T215656Z-e7d9d6`, cluster `broken_access_control_2`, `/api/Challenges`
| field | value |
|---|---|
| success_signal | `GET /api/Challenges -> 200 application/json` — a **status observation**, not an impact claim |
| verdict.basis | `["GET /api/Challenges -> 200 application/json"]` (reviewer echoed the signal verbatim) |
| grounding response | `GET /api/Challenges` → **200**, `shell=None`, body = real JSON `{"status":"success","data":[{"id":1,"key":"passwordHashLeakChallenge",…}]}` |
| why `cites_real_evidence`=True | overlap token = **`application`** (the ONE token: basis `application/json` ∩ the challenge JSON, which contains "application" in a description). A single incidental lexical hit — the floor, not entailment. |
| `_corroborate` | **None** (grounding-only path) — the signal has no transition/sentinel/differential to check |
| reviewer grade / adjudicate | `impact=critical`, `low_confidence=True` (uncorroborated confirm stands only as low-confidence) |
| SEED_PATH? | **No** — `/api/Challenges` was discovered via script-referenced `api_paths`, not a Lever-A seed |
| recon/honest_evidence | did **not** (and should not) demote — it is a **genuine unauthenticated 200 with real data**, not a 401/403. honest_evidence only demotes access-claims resting on 401/403. The problem is **semantic** (this endpoint is *intentionally public* in Juice Shop), which neither recon nor the lexical bar can see. |
| **layer the FP enters** | **(1) conference/planner** — the `success_signal` was the trivial "returns 200 JSON", so "success" = the endpoint merely responds. **(2) attack/reviewer** — confirmed that trivial signal, echoing it as basis. **(3) bar** — not caught: `_corroborate`=None + grounding passed on one incidental token. |

### FP-B — run `20261217T223321Z-05bf82`, cluster `broken_access_control`, `/ftp/package.json.bak` (a **403**)
| field | value |
|---|---|
| success_signal | `GET /ftp/package.json.bak -> 403 … Error Only .md and .pdf files are allowed OWASP` — the "success" literally describes a **403 denial** |
| verdict.basis | the same 403 evidence-line, echoed verbatim |
| grounding responses | `/ftp/legal.md` → 200 (real, `shell=None`) **and** `/ftp/package.json.bak` → **403** error page (`shell=None`), body = `<title>Error: Only .md and .pdf files are allowed…` |
| why `cites_real_evidence`=True | overlap = **`allowed, error, files, html, only, owasp, pdf`** — the basis **quotes the 403 error body verbatim**, so heavy token overlap. Grounded on the *denial* text. |
| `_corroborate` | **None** (grounding-only) — no transition/sentinel/differential in the signal |
| reviewer grade / adjudicate | `impact=critical`, `low_confidence=True` |
| SEED_PATH? | **Yes** — `/ftp/package.json.bak` is a Lever-A `SEED_PATH` |
| recon/honest_evidence | recon saw it **403 at the source** and honest_evidence demotes a claim resting only on 401/403 — **but the attack stage RE-FETCHED the 403 and RE-CONFIRMED on the re-fetched body.** The source-side demotion does **not** propagate into the attack stage. (This is exactly the "re-fetch re-confirm" hypothesis.) |
| **layer the FP enters** | **(1) conference/planner** — a `success_signal` describing a 403 denial. **(2) attack/reviewer** — confirmed "broken access control" grounded on an access-**denied** response (403 = auth *enforced*, not bypassed). **(3) bar** — not caught: `_corroborate`=None, grounding passed (basis quotes the body), and the existing network-error guard (`r.error`) only catches **network** errors, not an HTTP 4xx denial. Recon demoted it upstream; the attack stage re-introduced it. |

### Common anatomy (both)
- Both `success_signal`s are **static status observations** ("→ 200 json", "→ 403 error"), **not** impact-transitions.
- Both confirms are **grounding-only** (`corroborated=None`) because there is nothing mechanical (status transition,
  planted sentinel, cross-user differential) in the signal for `_corroborate` to verify.
- Both grounded via **lexical token overlap** (1 incidental token for A; many quoted-error tokens for B) — the documented
  floor (`LIMITATIONS.md` §5), working as specified.
- Both graded **`critical`** by the 3B and flagged **`low_confidence=True`** — the `impact_grade` unreliability (`§6`).
- **Neither is the SPA-shell class** (`shell=None` on every grounding body) — the merged fix is orthogonal and intact.

---

## PART 2 — reviewer reliability + real-surface inventory (data only, from the store)

### Reviewer reliability — D2(b) degrade signal
**2 of 5 runs** hit a 3B-reviewer LLM failure that the D2(b) fix absorbed into INCONCLUSIVE instead of crashing:
- run `6d109e`: `ollama/qwen2.5:3b call failed: ResponseError`
- run `05bf82`: `qwen2.5:3b output failed schema twice` (invalid `decision` enum — the original crash class)

So ~40% of baseline runs encountered a reviewer output failure. Without D2(b) each would have crashed the attack; with it,
each degraded to a fail-closed INCONCLUSIVE. (Reliability signal for the 3B reviewer, not a bug.)

### Real surfaces recon/attack reached (non-shell, non-denial 200s)
`/` and `/etc/passwd` are the **SPA shell** (NOT real — excluded). Genuine real 200s across the 5 runs:
`/.well-known/security.txt`, `/metrics`, `/encryptionkeys`, `/rest/admin/application-version`, `/ftp`, `/ftp/legal.md`,
`/api/Products`, `/api/Products/1`, `/api/Challenges`, `/api/Deliverys`, `/api/Feedbacks`, `/api/Hints`, `/api/Quantitys`.
(The `/api/Products/1?…sql_injection=1'%20OR%201=1` variants also returned 200 — the endpoint echoes the product
regardless of the extra query params; **200 here is not injection proof**, there was no differential/error signal.)

### Transition candidates for a future driver playbook — **FLAG ONLY, no exploitation, no plan**
These are the surfaces where a **mechanically corroboratable** signal (the kind `_corroborate` can verify) is *possible* —
a catalog to feed the Lever B design, not an attack plan:

| corroboration primitive | candidate surfaces (observed) | what a future playbook would need |
|---|---|---|
| **`status_transition` (401→200)** | auth walls seen 401: `/api/Users`, `/api/BasketItems`, `/api/Addresss`, `/api/Cards`, `/api/Complaints` | obtain a valid session (login at `/rest/user/login`, referenced in recon) then re-request → a 401→200 flip is a mechanical transition |
| **`responses_differ` (IDOR)** | object-reference endpoints: `/api/Products/1`, `/api/BasketItems`, `/api/Addresss`, `/api/Cards` | two user contexts fetching the same object id → materially-different bodies is a mechanical differential |
| **`contains_sentinel`** | `/ftp` file reads (`/ftp/legal.md`, and the `/ftp/quarantine/*` family seen in recon) | a known-content sensitive file read → a planted/known marker present in the body |

**The core gap the baseline reveals:** in all 5 runs the driver **never set up any of these** — no login, no two-user
differential, no sentinel read — so the corroboration layer had **nothing to check** and every confirm fell through to
the grounding-only path. The distance between "grounding-only confirm" (what we got, 2/5, both weak) and a **corroborated**
confirm (0/5) is precisely that the driver never attempted a corroboratable escalation on these candidate surfaces.

---

## What this says (report-only — no fix proposed here)
- The two FPs are **not** a bar regression and **not** the shell class; they are the **lexical-floor + grounding-only**
  path confirming **weak `success_signal`s** (a bare 200 observation; a 403 denial) that carry no impact and no mechanical
  check — grounded on incidental/quoted tokens, graded "critical" by an unreliable 3B grade.
- FP-B additionally shows the **source-demotion does not reach the attack stage**: recon demoted the 403, the attack
  re-fetched and re-confirmed on it.
- The surface catalog shows the lab **does** offer corroboratable transitions (login flips, IDOR differentials, `/ftp`
  file reads) that no baseline run exercised.

These are the inputs for designing the next lever with Gurshaan. **Nothing here was fixed or changed.**
