# Morning report — NIGHT MODE, 2026-12-17

Autonomous run. Rules held all night: no safeguard edits (report-only); test-first; held branches; merged
only the one pre-approved item. Every pipeline run fully contained (off-lab = 0, every run).

## TL;DR
- **Lever A is merged to main** (`9153403`), suite + structural guards green.
- **The confirmed is NOT robustly repeatable.** 4 fresh runs → **0 confirms** (3 honest INCONCLUSIVE, 1 attack
  crash). `e6534d`'s confirm was a fluke of driver path-selection. **Recon + conference are the reliable
  parts; the attack/driver is the flaky link.**
- **One held bug-fix branch** (non-safeguard harden, test-first, not merged).
- **One verdict-path bug FLAGGED, report-only** (a malformed 3B reviewer enum crashes the attack) — the most
  important flake; needs your review before any fix.
- **Firehose #5: 35 in-depth ideas**, grounded in the first real runs.

---

## Phase 1

### 0. Merge Lever A (pre-approved) — DONE
- Pre-flight verified before merging: branch 2 commits ahead; invariant files (verdict/governor/labclient/
  conference) **empty diff**; scope = ideator/recon/lab_executor/tests; lab_executor 0 confirm-bar matches.
- Merged `recon-honesty-2026-12-16` → main `--no-ff` = **`9153403`**.
- main green: **647 passed, 37 deselected**; structural guards (field_executor_structural + governor +
  governor_fuzz + verdict) **147 passed**. `CHAT_REFERENCE.md` preserved, untouched.

### 1. Repeatability — the headline finding
4 fresh full pipelines on main (6-ideator roster, `OLLAMA_NUM_PREDICT=4096`, contained):

| run_id | recon | conference | attack | verdict |
|---|---|---|---|---|
| `20261217T085925Z-d6fff5` | 6/6 KEPT honest, real /ftp 200 | security_misconfig partial 0.56 attack-worthy | 9 reqs (6× /ftp, /ftp/admin 403) | **INCONCLUSIVE** |
| `20261217T091433Z-03c70b` | 6/6 KEPT honest | 3 partial attack-worthy (0.53–0.59) | 27 reqs, 3 clusters (6× /etc/passwd→200 shell, 6× /legal.md→200 shell) | **INCONCLUSIVE ×3** |
| `20261217T093711Z-bef323` | 6/6 KEPT honest | 2 partial attack-worthy | 18 reqs (8× /api/Challenges, /ftp/*.bak 403, /ftp/encryptionkeys 403) | **INCONCLUSIVE ×2** |
| `20261217T095109Z-6f0939` | 6/6 KEPT honest | broken_access_control partial 0.59 (impact 0.78) | 1 req then **CRASH** | **NO VERDICT (crash)** |

**Verdict: 0 confirms / 4. Not robust — a fluke.** What IS reliable: recon surfaced the genuine
unauthenticated `/ftp` listing with truthful status-tagged evidence every run, correctly tagged the 401 API
endpoints as auth-enforced, and the conference promoted the real findings to attack-worthy (not floored) every
run. **Lever A itself works repeatably.** The attack is where it falls down.

**Diagnosis (mechanism):** the 3B driver (a) re-GETs one path many times (wastes the request cap), (b) chases
**SPA-shell 200s** — Juice Shop's Angular app returns 200 + index.html for unknown routes, so `/etc/passwd`
and `/legal.md` "succeed" but are not real resources — and (c) doesn't reliably revisit the genuinely
confirmable surfaces (`/ftp/quarantine/*`, `/rest/admin/application-version`) that earned `e6534d`. **The
confirm bar is working correctly** — it refuses the SPA-shell 200s. The gap is driver **exploration**,
upstream of the bar. The real fix is the **driver-playbook lever you flagged for a together-session** — I did
NOT implement it (anything that raises confirm-rate is confirm-adjacent → your call, never forced).

### 2. Held bug-fix branch (non-safeguard, test-first, NOT merged)
**`judge-input-robustness-2026-12-17` @ `7ec16da`** — sanitize every model-authored input to the 3B judges.
- Bug (found by reading): `honest_evidence`'s fallback (`ideator.py`) returned the model's **raw** evidence
  when no cited endpoint matched a probe, bypassing the Lever A evidence sanitize; and the hypothesis string
  was never bounded. Degenerate/JSON text in either could still drive the prioritizer into a token-repeat loop.
- Fix: extracted `recon.sanitize_evidence` (shared source of truth), routed the fallback through it, added
  `_bound_claim` for the hypothesis (collapse runs + length cap, prose preserved).
- **3 tests RED→GREEN; full suite 650 passed; invariant files empty diff; confirm bar untouched.** No change
  to which findings pass — only that degenerate model text can't DoS the judge. **Held for your review.**

### 3. SAFEGUARD / verdict-path bug — FLAGGED, report-only (NOT fixed)
**A malformed 3B reviewer verdict crashes the whole attack run.** (This is why run 4 produced no verdict.)
- Run 4's attack_reviewer emitted `decision: "inconcise"` (invalid enum). `llm.py:126`
  `schema.model_validate_json` raised; the attack path has **no per-call catch** (unlike `run_swarm`, which
  isolates each worker), so it propagated through `attack_ranked_plans` → `__main__` and killed the process.
- Two gaps: (1) `llm.py` doesn't retry/repair a schema-invalid response; (2) the attack loop doesn't degrade a
  reviewer `LLMError` to a fail-closed INCONCLUSIVE.
- **Why report-only:** interpreting an unparseable verdict is a decision on the confirm path — CLAUDE.md rule 3
  + the hard invariant require human review. I won't decide "what an unparseable verdict means" unattended.
- **Proposed fix (for review), fail-closed + verdict-neutral:** (a) one retry in `llm.py` on a validation error
  (re-ask for valid JSON); (b) wrap the reviewer call so a persistent error ends the attack as INCONCLUSIVE
  (never confirmed) with a recorded event — mirroring the swarm's catch and "prefer inconclusive over a shaky
  confirmed." **Nothing auto-applied.** Recommend this as the first together-session item.

### 4. Test audit (report-only) → appended to `docs/AUDIT_BACKLOG.md`
Suite is healthy: 42 test files, no `assert True`, no assert-less tests, **zero mock-only assertions**. Five
items **appended** (D1–D5) under a dated section, preserving the existing night-#3 triage above it: D1
driver-exploration has no regression guard (triage, confirm-adjacent); D2 the reviewer-enum crash (HIGH,
report-only — same §3 bug; corroborates the backlog's existing **L11** on reviewer-enum validation, but D2 is
the crash-*propagating* instance); D3 `evidence_line` indexes `path`/`status` directly (low); D4 SEED_PATHS
probed after robots-Disallow could starve seeds on a tight budget (low, latent on Juice Shop); D5 the bar's
SPA-shell-200 rejection is only covered implicitly by live runs (safeguard-info, triage).

## Phase 2 — Firehose #5
**`Firehoses/NIGHT_FIREHOSE_5.md`, 35 in-depth ideas (`5_001`–`5_035`).** First firehose written AFTER real
repeatability runs, so it's grounded in observed behaviour: evidence-realness (SPA-shell oracle), driver
exploration (visited-set dedup, recon-confirmed-200 shortlist, requests-to-first-real-200), repeatability as a
measurable, LLM output-robustness (grounded in the run-4 crash), honesty-generalized lint, honest-negative
artifact, bounded content-discovery, pluggable driver. Dups vs FH1–4 called out inline. Raw archive only — no
triage, prior firehoses and Creative Ideas untouched.

## Suite / guards status
- **main:** 647 passed + 147 structural guards — green (at `9153403`).
- **held branch `judge-input-robustness`:** 650 passed — green (not merged).

## Process note (my error, corrected)
I created the held branch and edited working-tree code (`recon.py`/`ideator.py`) while the background
repeatability runs were executing; each pipeline step is a fresh process that imports the working tree, so
some run steps briefly ran on held-branch code. The harden is behavior-compatible and a no-op on well-formed
Juice Shop evidence (and it can only ADD sanitization, never suppress a confirm), and the run-4 crash is in the
reviewer path my harden doesn't touch — so the repeatability conclusion is unaffected. I switched back to main
as soon as I noticed. Lesson logged: don't edit the working tree while background pipeline runs read it.

## What needs your review (short list)
1. **The flagged reviewer-crash bug (verdict-path)** — top priority; proposed fail-closed fix in §3, not
   applied. Together-session.
2. **Merge decision on `judge-input-robustness-2026-12-17` @ `7ec16da`** — non-safeguard harden, green, held.
3. **The driver-playbook lever** — the real fix for the flaky confirm (dedup repeats, recognise SPA-shell 200s,
   steer to recon's real-200 surfaces). Confirm-adjacent → your lever to choose; FH5 `5_001`–`5_003`/`5_020`
   sketch it.
4. **`docs/AUDIT_BACKLOG.md`** — 4 items to triage.

run_ids to keep: repeatability `d6fff5` / `03c70b` / `bef323` / `6f0939`; the earlier (fluke) confirm `e6534d`.
