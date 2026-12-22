# HARDENING_REPORT — overnight run, 2026-11-05

**Branch:** `hardening-2026-11-05` (4 commits, **not merged**, held for your review)
**Window:** ~03:00–03:40 AM EST (stopped before the 4:00 AM cutoff)
**Method:** adversarial TDD — write a test that should expose a defect; red ⇒ real bug, fix + commit; green ⇒ no bug there, keep the test as coverage, change nothing.
**Baseline → final test count:** 383 → **443 passed** (35 deselected), full suite green at every commit.
**Nothing weakened:** no safeguard, test, `clamp_likelihood`, LabClient, governor, or structural/mutation test was loosened, skipped, or deleted. Field mode untouched. Milestone 5 not started, planned, or stubbed. Untracked `LUNCH_REPORT.md` / `MORNING_REPORT.md` / `graphify-out/` / `talk/` left alone. The guard-destructive hook did not prompt.

---

## Real defects found and fixed (2)

### 1. `clamp_likelihood` let a NaN proposal escape every band — `a3a6294`
- **What:** the keystone's docstring promises `support="no"` can never exceed 0.15 "whatever the model proposed", but `min(max(nan, lo), hi)` returns `nan`, and `nan <= 0.15` is `False` — so a NaN likelihood escapes the band *and* would dodge the weak-flag (`nan < threshold` is also `False`).
- **Failure case:** `clamp_likelihood("no", float("nan"), True)` → `nan` (should be ≤ 0.15).
- **Fix:** a non-finite proposal floors to the band's low end. Strengthens the floor; weakens nothing.
- **Honest severity — defense-in-depth, not a live exploit:** the model-output schema `_ItemOut` already rejects NaN/inf via `Field(ge=0, le=1)` (test included and green), so NaN cannot reach `clamp_likelihood` through the normal LLM path today. But `clamp_likelihood` is public, directly tested, and the load-bearing safety primitive — its own guarantee should not depend on a caller validating first. Fixed on that basis.
- **Verification:** 6 RED cases → GREEN; full suite 423.

### 2. `_slug` could emit a path-traversal component — `a94f543`
- **What:** `save_report` writes `notebook/<_slug(target)>/<run_id>/<agent>.md`. `_slug` replaced non-`[A-Za-z0-9.]` with `_` but **kept dots** and stripped only underscores, so targets `".."`, `"../"`, `"..\"`, `"  ..  "`, `"__..__"`, `"/../"` all normalised to exactly `".."` — a traversal component. The report (and its DB `path` row) was then written to `notebook/../<run_id>/<agent>.md`, i.e. **one level above the notebook subtree**, into `data_dir/`.
- **Failure case:** `_slug("..") == ".."`; `save_report(run_id, "x.y", {"target": "..", ...})` wrote outside `store.notebook`.
- **Fix:** `.strip("_.")` instead of `.strip("_")`, so any dots-and-separators target collapses to the `"target"` fallback, while legitimate internal dots (IP octets like `172.30.0.10`) survive.
- **Honest severity — containment break, bounded:** `_slug` returns a single path component, so `/` and `\` both become `_` and can't chain; the worst case is **one** level up (into `data_dir`, not outside it), and it requires a report whose `target` field is attacker-influenced or malformed (normally a lab URL). Still a real defect — `_slug`'s whole job is to produce a safe component.
- **Verification:** 13 RED cases (incl. the integration test) → GREEN; full suite 438.

---

## Proven solid — hardened, no defect (2)

### 3. Governor target parser — adversarial fuzz — `f72911f`
30 new tests, all green: C0 control bytes and the classic newline/CR `$`-before-newline bypass, NUL-byte splicing, Unicode and fullwidth digits (`re.ASCII` refuses them), a deterministic junk-wrapped-labnet-IP sweep, and a 200k-octet ReDoS/latency guard (< 2 s). Every malicious form is refused; the canonical forms still classify LAB. **The gate holds** — this is on top of the existing `test_refuse_malformed_and_tricky_targets` (userinfo/decimal/octal/hex/`\`/`%40`/tab).

### 4. Clusterer completeness — degenerate inputs — `176a688`
5 new tests, all green: empty findings, all-hallucinated member ids, partial coverage, and duplicate `vuln_class` slugs. In every case **every input finding still reaches a cluster** (the "nothing vanishes before the panel" invariant) and cluster ids stay unique. No code change needed.

---

## Needs your judgment
- **One test-setup correction, disclosed:** my *own* just-written integration test (`test_save_report_never_escapes_the_notebook`) first reused the agent `"x.y"` across three iterations in one run and hit an `IntegrityError` — correct product behaviour (the report-id primary key dedups). I fixed **my test's setup** (distinct agents per iteration), not the traversal assertion and not any product code. No pre-existing test was altered; no assertion was loosened.
- **Both fixes are hardening, not emergency patches** (defense-in-depth + a bounded containment break, as detailed above). If you'd rather treat `_slug`'s one-level escape as out-of-scope "works in practice," the commit is isolated and easy to drop — but I judged a traversal component from a path-sanitiser a real defect.
- **No test I believe to be wrong was left for you** — the only one I touched was my own, this session.

## Productive targets remaining (not reached before cutoff)
Seed list items I did **not** get to: the deferred ledger minors (#5 lexical `cites_real_evidence`, #6 `partial` both-sides), and a broader Windows reserved-name audit (`CON`/`NUL`/`AUX` as an `agent` or `_slug` output — low likelihood, since those names come from a controlled `vuln_class.persona` vocabulary, but untested). Flagging, not claiming done.

## Decision awaiting you
Review `hardening-2026-11-05` (4 commits) and decide whether to merge. I have **not** merged.

---

# Follow-up — 2026-11-08

`hardening-2026-11-05` merged to main (full suite 443 green at merge). Then the three flagged items, on branch **`hardening-followup-2026-11-08`** (3 commits, **not merged**, held for review). Same TDD discipline. Full suite **468 passed**, 35 deselected.

### 1. Windows reserved-name audit on `_slug` — REAL defect, fixed — `337a476`
- **Demonstrated on this machine:** a report whose target slugs to `NUL` breaks `save_report` — `mkdir(notebook/NUL/<run_id>)` fails with `WinError 3` (NUL is the null device, not a directory that can hold children). RED proven via the real `save_report`→`reports()` path.
- **Fix:** `_slug` mangles any slug whose stem is a Windows device name (`CON/PRN/AUX/NUL/COM1-9/LPT1-9`) with a leading `_`. Extends the earlier `_slug` traversal fix.
- **Scope note (honest):** other reserved names (`CON`, `AUX`, `PRN`, `LPT1`, …) and reserved-stem *agent* filenames (`con.md`) round-tripped fine on this machine — only `NUL` broke here — but all are the same device-name class, so the guard covers the whole set. Reserved-name **agents** are left unmangled (kept as green coverage) to preserve `report_id` integrity, since none broke.

### 2. Deferred #5 (`cites_real_evidence` is lexical) — LEFT as-is, with proof — `23234d7`
- I can construct a single-token "false positive" (a wrong conclusion that names one real evidence noun), **but multi-token tightening is the wrong fix:** a legitimate terse citation (sharing only `.bak`) is indistinguishable from the fabricated one by token count, so `>=2` tokens rejects both — under-promoting real findings (a recall regression) to catch something the falsifier + most-skeptical merge already floor.
- `cites_real_evidence` is a citation **floor**, not entailment (a stated `shortcut:`). **Left unchanged.** Coverage test pins the real safety property (pure fabrication IS downgraded; a terse legit citation IS honored) and demonstrates why multi-token would hurt. The live overconfidence gate is untouched (no change to this code path).

### 3. Deferred #6 (`partial` must name both sides) — conservative cleanup, fixed — `4bfc569`
- A `partial` is meant to name both the supporting side (cite evidence — already enforced) and the missing side (`what_would_make_it_real`). Code enforced only the citation, so a partial with an empty `what_would_make_it_real` was honored (spec deviation).
- **Fix:** `_enforce_verdict` downgrades such a partial to `no`. Only ever downgrades (conservative, no safety impact); scoped to `partial`; a cited `yes` with empty `wwmir` is unaffected.

### Live gate
Not re-run (~10 min, `llm`-marked). Reasoning: #5 unchanged; #6 affects only `partial` verdicts, and the live findings are `yes` (/ftp) and `no` (IDOR), so the live overconfidence gate behaviour is unaffected. Say the word and I'll run it to confirm.

### Decision awaiting you
Review `hardening-followup-2026-11-08` (3 commits) and decide whether to merge. **Not merged.** Field mode untouched; M5 not started.
