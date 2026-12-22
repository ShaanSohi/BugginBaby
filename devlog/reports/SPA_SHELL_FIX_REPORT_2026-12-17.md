# SPA-shell false-confirm fix + good-use items — report, 2026-12-17

Together-session. Everything **HELD** on `attack-robustness-2026-12-17` for your line-by-line confirm-path review.
Nothing merged. Every run contained (off-lab 0).

## TL;DR
- **Bar-side SPA-shell fix landed (held, `3ebfecd`):** the confirm gate now drops SPA-shell echo bodies from the
  grounding set, so a confirm resting only on shell-200s downgrades to INCONCLUSIVE via the **existing** rule.
- **Bar primitives byte-untouched** — `verdict.py` / `conference.py` / `governor.py` / `labclient.py` EMPTY diff.
  **Stricter-only** (grounding set can only shrink → can only turn a confirm into an inconclusive).
- **Test-first, all green:** shell-only→INCONCLUSIVE (RED→GREEN), real-200→stays CONFIRMED, mixed→CONFIRMED via real body.
  **Full suite 666 + 229 structural guards.**
- Docs + branch hygiene done. Validation: re-attack of the false-confirm run → INCONCLUSIVE; 2 fresh runs clean (off-lab 0,
  no crash, honest inconclusive).

## TASK 1 — the bar-side fix (`3ebfecd`)
**Root cause (confirmed from run 79352a):** at the confirm gate, `bodies` was built from ALL captured responses, so a
'confirmed' resting only on an SPA-shell 200 grounded against the shell body; `cites_real_evidence` (a lexical floor)
matched on `OWASP Juice Shop`/`<app-root>` and `adjudicate` returned confirmed (critical) on `/etc/passwd`.

**Fix — gate INPUT only, primitives untouched.** `lab_executor._real_grounding_bodies(responses, sent_sigs)` excludes
SPA-shell echoes before the (unchanged) `cites_real_evidence` call. A confirm grounded only on shells then has no real
body → `cites_real_evidence` returns False → the existing *ungrounded → INCONCLUSIVE* downgrade fires.

**The design point for your review:** a shell is classified as **an HTML fingerprint (title + `<script src>`) served at
≥2 distinct paths in one attack**, computed across *all* captured sends — **not** the per-step `shell` flag alone. In
run 1, `GET /` was the shell's *first* (unflagged) occurrence and `/etc/passwd` the flagged repeat; excluding only the
flagged one would have **left `/`'s shell body in the grounding set and not closed the bug**. The ≥2-paths rule drops both.
Non-HTML bodies (empty fingerprint) are never excluded, so real JSON/text 200s (e.g. `/metrics`) are unaffected.

**Tests (test_lab_executor.py):**
- `test_confirm_grounded_only_on_spa_shell_is_downgraded_to_inconclusive` — the run-1 case. **RED→GREEN.**
- `test_confirm_grounded_on_a_real_non_shell_200_stays_confirmed` — the `/metrics` case must not regress.
- `test_confirm_on_mixed_shell_and_real_stays_confirmed_via_the_real_body` — shells dropped, real body grounds.
- All existing bar / lab_executor tests stay green. **Suite 666 passed + 229 structural guards.**

## TASK 1 — validation (contained, off-lab 0, no crash)
- **Re-attack of run `79352a`** (the false-confirm run) → **INCONCLUSIVE**. Caveat: the 3B driver picked a *different*
  cluster (`sensitive_data_crypto`) this time, not the `/etc/passwd` path, so it is **not a byte-for-byte reproduction** —
  the deterministic unit tests are the real proof; the live re-run only confirms no new false-confirm appeared.
- **2 fresh full runs:** `20261217T203458Z-cb0b72`, `20261217T205620Z-5dabf9`. Both **off-lab = 0, no crash**, pipeline
  end-to-end OK, dedup heavily active (e.g. 40 attempts / 2 real sends). Both resolved **all-INCONCLUSIVE** (honest — not
  forced; no shell-200 false confirm). Neither earned a genuine confirmed this time; the "real-200 still confirms"
  guarantee is held by the unit test above + the earlier genuine `/metrics` confirm (run `44283e`).
- 0 tracebacks / LLMError in the whole run log. (Attack CLI exits nonzero on a non-confirmed verdict — convention, not a crash.)

## TASK 2 — integrity docs (`36239c2`, report-only, no code)
- **`LIMITATIONS.md` §5:** the bar's grounding is a lexical FLOOR, not semantic entailment; the SPA-shell false-positive
  class and the mechanical shell-exclusion that now closes it. **§6:** the 3B `impact_grade` is indicative, not a
  guarantee (it labelled an app-shell echo "critical") — the verdict is load-bearing, the grade is a hint.
- **`AUDIT_BACKLOG.md`:** a short REPORT-ONLY note of other false-positive vectors to weigh later — 200 soft-error/"not
  found" pages, redirect landing pages, empty/generic bodies, and the general "lexical-floor grounding can be gamed by
  token collision." Triage only; each touches the confirm path and needs a reviewed design. Not fixed.

## TASK 3 — branch hygiene
Deleted **17** fully-merged stale working/review branches with `git branch -d` (safe — refuses anything not fully merged,
so nothing was lost): attack-grounding-2026-11-24, chokepoint-hardening-2026-11-14, conf-robustness-model-rework-2026-11-16,
conference-clamp-review, hardening-2026-11-05, hardening-followup-2026-11-08, judge-input-robustness-2026-12-17,
llm-robustness-2026-11-17, night-build-2026-11-12, night-tidy-2026-11-12, prioritizer-percluster-2026-11-17,
recon-honesty-2026-12-16, robustness-batch, run-robustness-2026-11-17, trainer-calibration-2026-11-14, ui-restyle-2026-11-13,
verdict-corroboration-review.
**Kept:** `main`, the m3–m6 milestone branches (`m3-pool-swarm`, `m4-conference`, `m5-attack-pair`, `m6-review-ui`), and the
held `attack-robustness-2026-12-17`. (Note: `robustness-batch` was the one non-dated/non-review working branch — deleted as
a stale fully-merged working branch; recreatable from main if ever needed.)

## The combined held diff for your review (`attack-robustness-2026-12-17`, 5 commits off main)
| commit | what | confirm-path? |
|---|---|---|
| `c49ec95` | D2(b): reviewer LLMError → INCONCLUSIVE (never confirmed) | fail-closed, attack loop only |
| `343bf4d` | SPA-shell oracle in recon + honest_evidence demotion | source-side (Lever A) |
| `4b1cb6e` | driver dedup + shell steering + steer prompt | exploration only |
| **`3ebfecd`** | **bar-side shell exclusion at the gate input** | **the one deliberate confirm-path edit** |
| `36239c2` | integrity docs | none |

**Invariant check:** `verdict.py` / `conference.py` / `governor.py` / `labclient.py` EMPTY diff vs main; the bar primitives
(`_corroborate` / `cites_real_evidence` / `adjudicate`) are byte-untouched — only the gate's `bodies` input is filtered.

## Status
`main` at `d5c9191` (unchanged). Held branch `attack-robustness-2026-12-17` at `36239c2`: **666 + 229 guards green**,
invariant files empty diff, **not merged**. `CHAT_REFERENCE.md` untouched. run_ids: re-attack `79352a` (INCONCLUSIVE);
fresh `cb0b72`, `5dabf9` (both clean, off-lab 0).
