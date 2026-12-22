# Together-session report — review queue, 2026-12-17

Gurshaan present + authorizing. Test-first where a clean test isolates the fix; the confirm bar byte-untouched.
Part 1 merged; Part 2 **held for your review** (not merged).

## TL;DR
- **Part 1 merged to main** (`d5c9191`): judge-input-robustness + D3 + D4 + D5. Suite + structural guards green.
- **Part 2 held** on `attack-robustness-2026-12-17` (`4b1cb6e`, off main): D2(b) crash fix + SPA-shell oracle +
  driver dedup/steer. Invariant files empty diff; bar primitives byte-untouched; suite + guards green.
- **Validation (2 fresh contained runs): no crash (D2 holds), off-lab=0 both, dedup + shell-flag demonstrably work.**
- **🚩 Headline finding (report-only, safeguard):** driver steering alone does NOT stop the SPA-shell false-confirm.
  **Run 1 produced a FALSE CONFIRMED (critical) on `/etc/passwd` (a 200 SPA shell).** The real fix must be MECHANICAL
  and IN THE CONFIRM BAR (consume the shell flag my code already attaches) — a safeguard change, so **your call**.
  **Recommendation: land that bar-side fix (reviewed) BEFORE merging Part 2**, or the better exploration can surface
  *more* shell-200 false-confirms.

---

## PART 1 — merged (`d5c9191`), green
Pre-flight: invariant files (verdict/governor/labclient/conference) EMPTY diff; scope = ideator.py, recon.py + tests.
Merged `--no-ff`. **main green: 656 passed, 37 deselected + 229 structural guards** (incl. labclient chokepoint/allowlist).

| item | what | test (RED→GREEN) |
|---|---|---|
| judge-input-robustness | sanitize all model-authored judge input (pre-built) | 3 tests (prior) |
| **D3** | `recon.evidence_line` `.get()` fallbacks — no KeyError on a malformed probe entry | `test_evidence_line_tolerates_missing_keys` (KeyError → pass) |
| **D4** | probe SEED_PATHS **before** robots-Disallow — no sensitive-seed starvation on a tight budget | `test_seed_paths_probed_before_disallow_on_a_tight_budget` |
| **D5** | TEST-ONLY characterization of the bar's SPA-shell behaviour (bar byte-untouched) | `test_spa_shell_200_is_a_citation_floor_not_an_entailment_check` |

**D5 surfaced a real finding** (why it's a characterization, not a guarantee): the confirm bar does **not** mechanically
reject every SPA-shell 200. `cites_real_evidence` is a lexical **floor**; an incidental token collision (`root` in a
`/etc/passwd` claim vs the shell's `<app-root>`) passes it. The SPA-shell rejection seen in the night runs came from the
**3B reviewer's judgment, not the bar** — my morning-report wording ("the bar refuses SPA-200s") was imprecise.

## PART 2 — held (`attack-robustness-2026-12-17`, off `d5c9191`)
Invariant files EMPTY diff vs main; confirm-bar primitives (`_corroborate` / `cites_real_evidence` / `adjudicate`)
**byte-untouched** (only a comment references them). **Suite 663 passed + 229 structural guards green.**

- **D2(b) — `c49ec95`** (the top-priority crash). A persistent reviewer `LLMError` now ends THAT attack **INCONCLUSIVE
  (never confirmed)** with a recorded `llm_error` event — mirroring `run_swarm`'s per-worker catch. Touches the attack
  loop only. Test-first (RED = uncaught crash → GREEN).
  - **Finding: D2(a) was already done.** `llm.py` already does the repair-retry on a `ValidationError` and raises
    `LLMError` on persistent failure (`test_llm::test_retry_then_fail` covers the schema-valid-JSON / invalid-value case —
    the same mechanism as the invalid enum). So **I did not touch `llm.py`**; the only real gap was the loop's catch.
- **SPA-shell oracle — `343bf4d`.** `recon.is_spa_shell`/`shell_signature` (title + `<script src>` fingerprint vs the root
  page). `observe()` flags shell-200 probes (`shell=True`). `honest_evidence` no longer counts a shell-200 as a real
  unauth-200 → demotes a claim resting only on one (tightens Lever A). Tests: oracle classification, recon flagging,
  honest_evidence demotion (all RED→GREEN).
- **Driver exploration — `4b1cb6e`.** (i) dedup `(method,url)` — no re-GET of a visited path; (ii) shell-echo flag in the
  transcript (same fingerprint at a different path); (iii) steer prompt → SPA-shell + dedup + prefer recon real surfaces.
  `lab_executor` now imports `bugginbaby.recon` (allowlist-exempt). Dedup + shell-flag unit-tested; two existing cap tests
  updated to distinct paths (a repeating driver now dedups) + a new repeat-driver-via-backstop test.

## VALIDATION — 2 fresh contained runs (branch code, 6-ideator roster, NUM_PREDICT=4096)
`run_ids`: **20261217T192142Z-79352a** (run 1), **20261217T193430Z-44283e** (run 2). **off-lab = 0 both. No crash both.**

**(a) D2(b) holds** — neither run crashed (both `attack_exit=0`).

**(b) Dedup + shell-flag work (mechanically):**
- Run 1: the driver re-proposed `GET /` nine times → **8 caught by dedup** (`dup=True`, not sent); `/etc/passwd` correctly
  flagged `shell=True` (echo of `/`).
- Run 2: auth_session cluster = **40 attempts / 4 real sends** (36 dedup'd); exploration reached **real** surfaces
  (`/api/Products`, `/api/Feedbacks`, `/metrics`).

**(c) Confirmed — mixed, and this is the crux:**
- Run 2 → **CONFIRMED (high) on `/metrics`** (200, ~26 KB of real Prometheus metrics) = a **genuine grounded** confirmed on
  a real unauthenticated exposure (low-confidence, uncorroborated; over-graded but the finding is real) + 2 honest
  INCONCLUSIVE. **This is the honest win the exploration was meant to earn.**
- Run 1 → **CONFIRMED (critical) on `/etc/passwd` — a FALSE POSITIVE on a SPA-shell 200.**

### 🚩 The critical finding (report-only — NOT fixed)
My oracle **correctly flagged** `/etc/passwd` `shell=True` and the transcript showed `[app shell]`, but:
1. the 3B **reviewer confirmed it anyway** (ignored the annotation), and
2. the **confirm bar has no SPA-shell oracle**: `_corroborate`→None, then `cites_real_evidence(basis, [shell_body])`→True
   (the basis literally quotes the shell body), so `adjudicate` returned confirmed (low-confidence).

**Driver steering is advisory to a 3B and cannot prevent the SPA-shell false-confirm.** The fix must be **mechanical and in
the confirm path**: consume the `shell` flag that Part 2 already attaches to each step — e.g. exclude shell-200 bodies from
the grounding set, or downgrade a confirmed resting only on shell-200 responses to INCONCLUSIVE. That only ever **hardens**
(lowers false-confirm rate), but it touches the confirm path → CLAUDE.md rule 3 + the hard invariant → **report-only, your
decision. Not applied.**

## What needs your review
1. **The SPA-shell bar fix (above)** — top priority; the single thing that closes the false-confirm run 1 demonstrates.
   Proposal is surgical + fail-closed; it edits the confirm path, so it's yours to approve. Recommend: **before** merging Part 2.
2. **Merge decision on `attack-robustness-2026-12-17` (`4b1cb6e`)** — D2(b) + exploration, green, held. Note the caveat in (1).
3. **Part 1 is already on main** (`d5c9191`) — no action unless you want to revisit D5's characterization.

## Status
- main: **656 + 229 guards green** at `d5c9191`.
- held `attack-robustness-2026-12-17`: **663 + 229 guards green** at `4b1cb6e`; invariant files empty diff; bar byte-untouched; **NOT merged**.
- Nothing uncommitted of mine; `CHAT_REFERENCE.md` untouched. run_ids to keep: `79352a` (false-confirm demo), `44283e` (genuine /metrics confirmed + dedup working).
