# NIGHT FIREHOSE 9 -- 2026-12-23

Idea archive (immutable; not triaged -- triage is a together-step). IDs 9_001+. Every idea is kept, including
wild ones. Tool-design level only (agents / bar / UI / lab / evals / workflow) -- NO operational
real-world-attack playbooks (public repo + RESPONSIBLE_USE). `[BRIGHT-LINE]` tags anything that would edit the
confirm bar / governor / LabClient / field capability -- those are report-only, for the together-session.

**Grounded in tonight's state:** 8_001 surface-scoped grounding LANDED on public main (prefix-corrected); the
corroboration frontier is closed. The open frontiers are **F2** (single-path SPA shell) and the `_corroborate`
Lever-B scoping gap. The repo is public, and tonight opened issues #1-#4. Many ideas below extend that work;
dedup-checked against FH1-FH8 + `devlog/ideas/` (novel unless an `(extends N_nnn)` note says otherwise).

## A. Post-8_001 bar frontiers (report-only; grounded in tonight's evidence)

### 9_001 -- F2: structural single-path SPA-shell exclusion  **[BRIGHT-LINE: `_real_grounding_bodies` input]**
**What:** The shell exclusion drops an app-shell echo only at >= 2 paths (count-based); a shell at ONE path
escapes and can ground a confirm. Add `recon.is_spa_shell(body, root_body)` to the grounding-input exclusion so
a single-path shell is dropped structurally. **Why:** tonight's F2 dossier (held on `f2-evidence`) shows it is
theoretical today (0 live) but synthetically reproducible; the shadow sim fixes it with 0 TP loss + 50/50 fuzz.
**How:** mirror the denial/shell filters already inside `_real_grounding_bodies`. Distinct from 8_005
(denial-page fingerprint). Must go through the live-suite merge gate (see 9_006). (issue #2.)

### 9_002 -- One shared path-subtree predicate across bar + ROE + collide  **[BRIGHT-LINE-adjacent]**
**What:** 8_001's exact-match bug (a signal naming `/ftp` missed `/ftp/coupons.bak`) was fixed with prefix
`p == s or p.startswith(s + "/")` -- the SAME rule `roe._path_allowed` already uses. Factor one
`_path_under(path, surface)` helper and use it in the bar scope, the ROE gate, and the `collide` detector, so
"the surface a signal names" means one thing everywhere. **Why:** the exact-vs-prefix underspecification cost a
gate-abort; a single predicate removes the class. **How:** pure helper; the bar edit itself stays bright-line.

### 9_003 -- `_corroborate` same-resource scoping (Lever B)  **[BRIGHT-LINE: `_corroborate`]**
**What:** scope the transition / IDOR-differential / sentinel checks to a designated same-resource pair instead
of matching anywhere in the sequence. **Why:** the 3 strict-xfail tests + live run `a95a90` (a denial confirmed
via the corroboration path, which skips the grounding gate 8_001 tightened). **How:** together-session; the 3
xfails flip to xpass the moment it lands. (issue #3; extends M4 / L10.)

### 9_004 -- Route corroborated denial-confirms through the grounding gate too  **[BRIGHT-LINE: gate]**
**What:** a corroborated confirm currently skips grounding; `a95a90` shows a 401-denial can corroborate +
stand. Require that even a corroborated confirm has at least one non-denial grounding body. **Why:** closes the
`a95a90` class without waiting for the full Lever-B rework. **How:** gate ordering change -- bright-line.

### 9_005 -- Named-vs-grounded surface diff as a first-class confirm field  **[emit-only]**
**What:** on every confirm, record the signal's named surface(s) and the surface(s) the basis actually grounded
against; a mismatch is the collision signature. **Why:** makes 8_001's win auditable per-confirm and feeds the
review UI (9_019). **How:** emit-only in the attack report; no bar-logic change. (extends 8_006.)

## B. The bright-line merge gate, as reusable discipline

### 9_006 -- `tools/gate.py`: the 5-part bright-line merge gate, codified
**What:** one runner for (a) full suite, (b) barcheck primitives + protected-file blob-identity, (c) live
FP-flip re-check, (d) off-lab 0 smoke, (e) publish gate -- fail-closed, prints WHICH gate failed. **Why:**
tonight's gate was run by hand; the exact-match abort proves its value. Codify it so every bright-line change
runs the same gate. **How:** pure `tools/`, read-only except the smoke run.

### 9_007 -- Live-suite-as-the-gate CI for bright-line PRs
**What:** a CI job that runs the FULL live suite (lab + model) -- not just the unit suite -- on any PR touching
`lab_executor.py` / the bar, before merge. **Why:** the exact-vs-prefix TP loss was LIVE-ONLY; the stored-corpus
re-check passed. **How:** self-hosted runner with the sealed lab; gate on the `bright-line` label. (extends the
CI ideas; distinct in requiring the live lab.)

### 9_008 -- Shadow-replay honesty linter
**What:** a tool that warns when a stored-corpus replay's "0 TP loss" could mask a live-only regression -- i.e.
the corpus contains no TP of a class the change could affect (no directory->file TP, no single-path-shell TP).
**Why:** the exact-match attempt's "recall held" was misleading for exactly this reason. **How:** read-only;
cross-reference the change's touched predicate against the corpus's TP classes.

### 9_009 -- Corpus TP-class coverage meter
**What:** measure which TP CLASSES the stored corpus holds (metrics, directory-listing, security.txt, logs) so a
bar change's recall claim is trustworthy. **Why:** complements 9_008. **How:** extend the catalog eval; pure.

## C. Evidence + eval tooling

### 9_010 -- `tools/dossier.py`: auto-generate a bright-line change's evidence dossier
**What:** given a candidate bar predicate (as a shadow function), auto-produce the F2-style dossier: live scan +
synthetic repro + shadow flips + fuzz + 0-TP-loss. **Why:** tonight's F2 dossier was hand-built; a template
makes every bright-line proposal arrive with its evidence. **How:** pure `tools/`, read-only + simulation.
(extends the 2 prior dossier mentions; this is the generator.)

### 9_011 -- Catalog eval: honest non-GET headroom
**What:** list the auth / bypass / POST challenges as `detectable:false` with a "would-need" note, so recall's
denominator is the full catalog and the headroom is visible. **Why:** recall 0.25 is partly scope, partly miss.
**How:** gold-set data + eval annotation.

### 9_012 -- Second lab target (DVWA / WebGoat) for cross-app bar generalization
**What:** add a second sealed lab app; re-run the catalog-style eval. **Why:** the shell oracle + the catalog
eval are Juice-Shop-shaped; a 2nd app tests whether the bar's FP classes generalize. **How:** docker lab +
a per-app gold set; containment unchanged (same governor/LabClient).

### 9_013 -- Two-bar live A/B harness
**What:** run N live attacks with bar-A vs bar-B (via a swappable grounding function), diff the confirms on live
runs (not just the stored replay). **Why:** the live/stored gap is the recurring risk. **How:** a `tools/`
harness that injects a shadow grounding fn; bright-line only if it edits the real bar.

## D. The public-repo era (the repo went public this week)

### 9_014 -- Issues-as-telemetry
**What:** a nightly tool that opens/updates GitHub issues from AUDIT_BACKLOG deltas, suite warnings, and xfail
status. **Why:** tonight's issues #1-#4 were hand-made; automate the backlog -> public-issue flow. **How:**
`gh` + a diff of the backlog; identifier-clean by construction.

### 9_015 -- Barcheck as a required PR status check
**What:** a GitHub Action that runs the primitive ast-sha + protected-file blob-identity check on every PR and
BLOCKS if a bar primitive changed without the `bright-line` label + a together-session reference. **Why:**
enforces the bright-line in the open-contribution era. **How:** the barcheck tool as an Action.

### 9_016 -- Public "safety model" explainer page
**What:** a single page (and a diagram) of the containment + bar + bright-line story for newcomers. **Why:**
public repo; the safety-first posture should be the first thing a visitor understands. **How:** docs; reuse the
graphify architecture graph.

### 9_017 -- Reproducible-eval badge
**What:** CI runs the catalog eval + posts precision/recall to the README as a badge. **Why:** an honest,
public, self-adjudication-free metric that updates as the bar improves. **How:** eval -> JSON -> shields badge.

### 9_018 -- Bright-line vs non-bright-line issue + PR templates
**What:** formalize tonight's `bright-line` / `needs-together-session` labels into issue + PR templates (a
bright-line checkbox, a "touched a primitive?" prompt). **Why:** routes contributions to the right gate. **How:**
`.github/` templates.

## E. App + review UX (held on app-lab-mode; non-bar)

### 9_019 -- Collision view: named vs grounded surface, in the app
**What:** the review/app surfaces, per confirm, the signal's named surface vs what the basis grounded against --
the collision made visible to a human. **Why:** 8_001 closed it in the bar; the UI should make residual cases
(and corroboration-path ones) obvious. **How:** reads 9_005's emitted field; read-only UI.

### 9_020 -- "Why inconclusive?" in the live view
**What:** when a confirm is downgraded (scoped-empty / ungrounded / denial-only), show the reason + the
named-vs-grounded surfaces inline in the live feed. **Why:** the off-lab guard is first-class; the downgrade
reason should be too. **How:** emit the downgrade reason; render it. Non-bar.

### 9_021 -- Containment black-box recorder panel
**What:** surface the signed run transcript (FH3 S250) in the app -- every request, its endpoint, off-lab count,
replayable. **Why:** accountability for the (future) field era; useful for lab runs now. **How:** read-only.

## F. Observability + test hygiene (from tonight)

### 9_022 -- Connection-hygiene guard
**What:** a test fixture / conftest that fails the suite on a leaked sqlite connection (wrap `sqlite3.connect`,
track open/close, report unclosed with a traceback). **Why:** tonight's ~29 ResourceWarnings resisted cheap
localization; a guard both finds them and prevents regressions. **How:** monkeypatch + `weakref.finalize`.
(issue #1.)

### 9_023 -- Warnings-as-errors in CI (once clean)
**What:** `filterwarnings = error` in the pytest config after the connection leaks (9_022) are fixed. **Why:**
a leak or a new DeprecationWarning then fails CI instead of adding noise. **How:** pyproject; staged after 9_022.

### 9_024 -- Suite-wide off-lab assertion
**What:** an autouse teardown that asserts off-lab == 0 in the store after every live test. **Why:** containment
is the top invariant; make it a test-wide guard, not a per-test assertion. **How:** conftest; live marker only.

### 9_025 -- Partial-swarm telemetry
**What:** when a swarm returns `partial`, record WHICH ideator failed and why (timeout / JSON / OOM). **Why:**
the flaky live-swarm test (issue #4) is a `partial` under CPU; the telemetry turns a flake into a datum. **How:**
emit on the swarm summary; read in the test.

## G. Agents, lab, and wild

### 9_026 -- Surface budget (distinct from request budget)
**What:** cap the number of DISTINCT surfaces an ideator probes, not just total requests. **Why:** keeps recon
focused on sensitive seeds under a tight budget (complements the seeds-first order). **How:** recon param + test.

### 9_027 -- Multi-shell oracle
**What:** some apps serve >1 shell (admin vs public); learn each shell per target from its own roots. **Why:**
`is_spa_shell` assumes one root shell; a 2nd-app pass (9_012) would surface this. **How:** recon captures a small
set of shell fingerprints, not one.

### 9_028 -- Deterministic live-test seeding
**What:** seed the model + pin concurrency for the live swarm test so `status` is reproducible. **Why:** fixes
the ROOT of issue #4 (env flake) instead of relaxing the assertion -- the better fix. **How:** model seed +
a single-ideator variant for the containment assertions.

### 9_029 -- Cross-run corroboration
**What:** a finding confirmed in >= 2 INDEPENDENT runs is higher-confidence; a confirm seen once is flagged.
**Why:** anti-flake + anti-false-confirm, orthogonal to the bar. **How:** trainer/eval over the store; emit-only.

### 9_030 -- Adversarial bar-hardening loop (wild)
**What:** a model tries to CRAFT a false-confirm (collision / single-path shell / denial-corroboration); every
one it finds becomes a shadow-sim test case. **Why:** continuous, generative bar hardening -- F2 and P2 were
found by hand. **How:** a sandboxed generator feeding `tools/dossier.py`; never touches the live bar.

### 9_031 -- Public bar changelog / audit trail (wild)
**What:** a committed, append-only log of every bright-line change + its gate evidence (the barcheck, the
live-recheck, the dossier). **Why:** a public, verifiable record that the bar only changed through the gate.
**How:** docs; auto-appended by `tools/gate.py` (9_006).

### 9_032 -- Confidence-calibration public dashboard (wild)
**What:** surface the trainer's ECE / Brier / reliability over the live store as a public page. **Why:** honest
calibration is the project's thesis; show it publicly. **How:** trainer read-only -> a static dashboard; no bar
change.

---

*Archive only. Triage into `devlog/ideas/` is a together-step. `[BRIGHT-LINE]` items are report-only until the
together-session + the fail-closed live-suite merge gate.*
