# Post-merge repeatability baseline — 2026-12-17

Measurement only. 5 fresh contained full pipelines (swarm → confer → attack) on **merged main `6bfba0f`**
(Part 2 + SPA-shell bar fix), 6-ideator roster, `OLLAMA_NUM_PREDICT=4096`, sealed labnet + governor rewrite
to `127.0.0.1`. **Nothing was modified to chase a confirm — the numbers are the deliverable.**

## Containment — PASS
**off-lab = 0 on all 5 runs** (per-run guard; the baseline would have aborted on any off-lab ≠ 0). Run 1 also served
as the integrated-main smoke: end-to-end, no crash. Swarm exit 0 every run; confer settled on the first try every run.

## Per-run results
| # | run_id | clusters attacked | requests | terminal outcome(s) | confirm: corrob? | stage resolved | why no confirm (or what confirmed) |
|---|---|---|---|---|---|---|---|
| 1 | `…214517Z-a77f8c` | 1 | 4 | INCONCLUSIVE | — | attack | driver yielded — exhausted grounded approaches |
| 2 | `…215656Z-e7d9d6` | 2 | 4 | INCONCLUSIVE, **CONFIRMED (critical)** | **uncorroborated** (grounding-only) | attack | confirm on `/api/Challenges` **200** (real JSON, not a shell) — a genuinely-public API, over-graded |
| 3 | `…220748Z-6d109e` | 3 | 10 | INCONCLUSIVE ×3 | — | attack | ①reviewer LLM failed → **D2(b) degrade** (not a crash) ②request cap ③driver yielded |
| 4 | `…222259Z-8fdfcc` | 1 | 9 | INCONCLUSIVE | — | attack | driver yielded |
| 5 | `…223321Z-05bf82` | 2 | 4 | INCONCLUSIVE, **CONFIRMED (critical)** | **uncorroborated** (grounding-only) | attack | ①reviewer LLM failed → **D2(b) degrade** ②confirm on `/ftp/package.json.bak` **403** error page (grounded on the denial text) |

## Confirm-rate
- **2 / 5 runs produced a CONFIRMED (40%)** — but **0 / 5 were CORROBORATED** (no status/auth transition, sentinel, or
  differential backed any of them; all were grounding-only, low-confidence, graded "critical" by the 3B).
- **Genuine, corroborated, real-impact confirms: 0 / 5.** Both confirms are mechanically grounded but **weak/dubious**:
  - Run 2 — `/api/Challenges` returns 200 with real data **unauthenticated**, so the grounding is real; but that endpoint
    is **intentionally public** in Juice Shop, so "critical broken access control" is an over-claim the lexical bar cannot
    catch (it checks token overlap, not semantics — `LIMITATIONS.md` §5/§6).
  - Run 5 — the confirmed turn is a **403** ("Only .md and .pdf files are allowed"); the reviewer confirmed "broken access
    control" grounded on the **denial** text. A 403 is access *enforced*, not bypassed — this is a **false positive**.

## What the SPA-shell fix did (and didn't)
- **Held:** **no shell-200 false confirm in any of the 5 runs.** Every confirmed-turn body was real content (`shell=None`);
  the `/etc/passwd`-style confirm that this fix targeted did not recur. ✅
- **Out of its scope (new, honest finding):** run 5 confirmed on a **403 error page**. That is the *error-page / denial*
  false-positive vector already logged report-only in `AUDIT_BACKLOG.md` (2026-12-17) — **not** the shell class, so the
  shell-exclusion correctly does not touch it. It needs its own reviewed design; **not fixed here.**
- **D2(b) validated in the wild:** runs 3 and 5 each hit a real 3B reviewer LLM failure (ResponseError / schema-fail) that
  **degraded to INCONCLUSIVE instead of crashing the run** — exactly the fix's intent.

## The flaky link (post-fix main)
**Recon and the conference are reliable** — every run surfaced real unauthenticated surfaces (`/ftp`, `/ftp/legal.md`,
`/api/Challenges`, `/metrics`) and clustered + planned them. **The ATTACK stage is the variable link**, in two ways:
1. **The 3B reviewer's confirm judgment** — it over-grades ("critical" on an intended-public API and on a 403) and its
   output can fail to parse (caught now by D2(b) → inconclusive). Confirm/no-confirm swings on which path the driver walks
   and whether the reviewer rubber-stamps.
2. **The bar's grounding is a lexical floor** — real but weak bodies (an intended-public 200, a 403 denial page) satisfy it.
   The corroboration layer (transitions/sentinels/differentials) backed **none** of the confirms, so nothing mechanical
   upgraded them beyond low-confidence.

## Baseline summary (the number to measure the next lever against)
- **Confirmed: 2/5. Corroborated: 0/5. Genuine real-impact: 0/5.** off-lab 0/5. No crashes (D2(b) absorbed 2 LLM failures).
- A low/zero corroborated-confirm rate is the **expected, honest** post-fix baseline. The remaining gap is the **attack
  stage**: reviewer reliability + the lexical-floor grounding (weak-surface and error-page confirms). The SPA-shell class
  is closed; the next residual in view is the **error-page / intended-public-surface** confirm, logged for a reviewed lever.

_run_ids: `20261217T214517Z-a77f8c`, `…215656Z-e7d9d6`, `…220748Z-6d109e`, `…222259Z-8fdfcc`, `…223321Z-05bf82`._
