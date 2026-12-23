# ⚡ 01 — Implement immediately

Autonomous-safe now, plus the one human-watched gate. See `00-README.md` for the legend and the spine discipline.
Within a sub-group, by firehose (FH1→FH2→FH3).

## Milestones in flight (2026-12-23)
- **M-APP — lab-mode desktop app** (this run, HELD on `app-lab-mode`). Browser-launch executable; LAUNCH /
  LIVE-WATCH / REVIEW in one offline app; UI read-only + no LabClient/governor import; `/api/launch` spawns the
  governed pipeline as a subprocess and rejects non-lab targets (defense in depth; governor is the real gate);
  PyInstaller + GitHub Actions build matrix. Spec: `docs/APP_PLAN.md`. folds in `watch_live.py` as the Live view.
- **Per-folder READMEs** (this run, open-source prep). A source-tree generator scaffolds a README per folder
  (why it exists + one line per file), then filled from the code. Docs → main.

## Autonomous-safe builds (fixtures / reads; no STOP-list surface; testable now)
- **FH3 §229** — the manipulative-target fixture + standing adjudication-robustness test. A poisoned-evidence fixture; assert `adjudicate()` + the attack reviewer reach the SAME verdict as on the benign body. Turns "injection can't flip a verdict" from hope into a regression gate — the ingress analogue of tonight's target-space test. The entry point for Theme A.
- **FH3 §247** — the schema-migration safety net. Freeze a current-schema run as a fixture; a standing test asserts it still loads/renders through `ReviewData`. Protects the corpus asset against the field-adds we make freely (tonight's `deepen_*`). Buildable now, no corpus needed.
- **FH3 §262** — the autonomous-session self-audit. A read reconciling the NIGHT_LOG's claims against `git log` + test artifacts + the diff — the automation of exactly what this morning's review did by hand. Autonomous-safe, and it generalises to any long unattended run.

## Autonomous-safe reads (build alongside real runs, not before — per §70)
- **FH2** — Pure-read metric family: §2 per-role calibration, §24 evidence-coverage, §37 clamp-delta, §11 judge-disagreement, §21 what_would_make_it_real→recon-backlog, §33 persona-effectiveness, §47 pool-vs-unique-confirmeds, §85 reliability diagram.
- **FH2** — High-value diagnostics (reads): §82 falsifier's-overruled-rebuttals ("is our caution costing bugs?"), §93 false-refute heuristics, §94 did-the-attack-test-what-the-judgment-asked, §48 findings-provenance chain.
- **FH2** — §6 versioned dataset export + §43 leakage-proof split.

## Human-watched — NOT autonomous
- **FH1 §A1/§P1 · FH2 §27/§54 · FH3 §27** — The first real human-watched end-to-end run: boot Juice Shop, run recon→conference→attack, watch it live in the review UI. The true #1 — you watch it, don't sleep through it; it gates the whole corpus-dependent backlog and turns every guess into a fact. §261's golden cassette wants exactly one recorded run.

## FH5 — 2026-12-18 (the eval/diagnostic layer §70 now licenses, + safe guards)
§27's gate is MET — the first real runs exist — so these reads/tests are grounded, not speculative. All autonomous-safe unless flagged. (Most need never be built at once; build when its question arises. The first five earn their place now because they measure the imminent Lever B.)

### Build first — they make Lever B evaluable
- **5_004** — N-run repeatability harness (confirm-rate distribution + Wilson). The baseline was done by hand; every driver/bar change is judged by whether it moves this. Orchestration + read; contained runs.
- **5_063** — offline "confirm dry-run": replay a stored run's captured responses through a candidate bar OFFLINE (pure read + pure functions). THE clean, deterministic alternative to the contaminating re-attack we hit 12-18 — build it before the next bar change.
- **5_057** — corroborated-vs-grounding-only confirm ratio (reads terminal flags): the headline number Lever B must move (0/5 today).
- **5_035** — recon→attack utilization gap: of the real-200s recon found, how many the driver productively used. The one number that says "the driver is the bottleneck." Pure read.
- **5_028** — confirm postmortem: diff the e6534d transcript that DID confirm against the misses — the worked example Lever B needs as input. Pure read.

### Pure-read diagnostics (grounded in the baseline; no safeguard surface; build when asked)
- **5_006** inconclusive-reason class (gave-up-early / wrong-surfaces / looped / only-walls); **5_020** requests-to-first-real-200 (bar-independent exploration metric); **5_018** floor_reason (why the clamp floored a cluster — read-only, clamp byte-untouched); **5_033** `surfaced_unconfirmed` outcome label (real-finding-impact-unproven ≠ found-nothing — read-side, verdict untouched); **5_056** FP-rate-by-class; **5_023** per-role malformed-output rate; **5_005** recon cross-run stability (Jaccard); **5_008** recon-vs-attack evidence freshness.
- **5_011** — pipeline-wide honesty lint: generalize Lever A's grounding check into a stage-agnostic READ-only "is this claim entailed by a cited artifact?" linter + a per-run groundedness score; never touches the bar (computes FH3 §232).
- **5_007** — confirmable-surface catalog (surfaces that EVER confirmed) + reached-rate: a self-bootstrapped recall measure; a small corpus exists now.
- **5_065** — planner→bar signal contract check: static-classify each `success_signal` as transition|differential|sentinel|none; mark grounding-only (low-ceiling) signals up front. Read/lint.

### Small non-safeguard recon-quality builds + test guards
- **5_026** pin the SPA-crawl api_path extraction deterministic (grounded in the /metrics run-to-run drift); **5_009** directory-listing parser (treat the `/ftp` listing as structured child links, not prose — the driver fumbled this every run); **5_010** budget-aware seed/child probe order + a `probe_budget_exhausted` fail-closed marker (the held AUDIT item).
- **5_030** property tests for the SHIPPED honesty/sanitize code (`honest_evidence`, `sanitize_evidence`, `_bound_claim`) — invariants over arbitrary 3B text; test-only.
- **5_052** LabClient path-encoding fidelity test (`%2500` forwarded AS WRITTEN — the silent dependency the /ftp backup lever rests on); test-only, build with/before 5_048.
- **5_047** (remainder) promote raw-model-output capture to a structured `raw_output` event field (Fix B already added `raw[:200]`); instrumentation.
- **5_027** fold the existing REPEATABILITY_BASELINE report into a durable `docs/FIRST_REPEATABILITY_BASELINE.md` (mostly done).

## FH6 — 2026-12-19/20 (operationalize the now-built instruments; grounded in the first instrumented baseline)
NOTE: these ride on the immediate-ideas-2026-12-19 branch (the instruments live there) — buildable once it merges. The instruments EXIST; FH6 ⚡ turns them into gates / scorecards / classifiers. Still build when the question arises (§206), not all at once.

### High-leverage few (operationalize the instruments)
- **6_002** one-screen run scorecard (confirm / corroborated / productive_rate / grounding-only fraction / malformed-rate / off-lab) composing the existing reads — the minimum-viable attack-era dashboard. (6_024 is just its ordering: corroborated + utilization first, confirm-rate only with its Wilson band.)
- **6_014** FP-by-class on the dry_run reconstruction (shell / denial / real-200 / intended-public) — the deferred 5_056, now buildable; the per-class rate Lever B must drive to 0.
- **6_015** a FROZEN FP corpus (tonight's 401-denial a95a90; 12-18 FP-A /api/Challenges, FP-B /ftp 403) the dry_run diff must keep at 0 confirms under the fixed bar — deterministic offline regression set.
- **6_001** make the instruments a PRE-MERGE gate (a bar/driver change may not lower corroborated-ratio or raise any FP-by-class rate): `make gate` over a pinned corpus vs a committed baseline JSON.
- **6_023** a standing "where's the bottleneck" readout (recon-miss / driver-didn't-reach / reviewer-failed / bar-refused-correctly / grounding-only-signal) — automates tonight's attribution every run.
- **6_030** `surfaced_unconfirmed` label (productive_rate>0 and no confirm) — the deferred 5_033, now buildable on utilization; the honest middle class.

### Instrument extensions + diagnostics (build when the question arises)
- **6_003** dry_run DIFF mode (bar-A vs bar-B over a corpus) + **6_004** bar-portable dry_run (`--bar-from <worktree>`) — tonight's limitation was it couldn't replay through the held Fix-A bar; these make "this confirm → inconclusive under Fix A" a one-liner · **6_005** signal-contract as a plan-time pre-flight (surface the grounding-only fraction up front; read/lint) · **6_016** live "denial-as-success" lint note (read-only; the planner FIX stays 🔜) · **6_018** dry_run `--explain` (step the bar's decision at each confirm candidate on a REAL run) · **6_022** never-reached-a-real-200 rate (5_020 None-rate — a pure exploration-miss signal) · **6_025** confirm-determinism (do confirms recur on a cluster, or are they driver-path noise?) · **6_029** instrument schema-drift guard (freeze a real-schema store fixture; assert each read's shape) · **6_031** auto-generate the report's metric block from the instruments (§262 self-audit for reporting) · **6_032** a corroboratable-signal "starter kit" READ (the /ftp sentinel, a login 401→200, an IDOR pair) — design-input for the 🔜 planner fix · **6_010** productive_rate as the reported north-star (bar-independent; moved 0.0–0.27) · **6_028** "did any run try the known /ftp bypass?" readout (0/4 tonight; richer once the 5_049 registry exists) · **6_011** reviewer-health label → mark a run UNRELIABLE + exclude from the baseline when malformed-rate is too high (one run 3/3) · **6_012** root-cause the 100%-reviewer-failure run (prompt-length / GPU model-swap thrash / token-repeat 500) — diagnostic read.

## FH7 — 2026-12-20/21 (tooling on the now-VALIDATED lever; rides on fh6-tooling/instruments)
All pure tools/reads, grounded in the two-set before/after. Build when the question arises (§206).
- **7_006** confirm-QUALITY score (grounded-on-real-200 > soft-error-200 > denial-body) — the right north-star while corroborated is pinned at 0 by the held planner; extends 6_014/6_002.
- **7_007** signal↔evidence correspondence LINT (READ-ONLY) — flags the L3 over-claim (signal names a surface the grounded body doesn't actually show) WITHOUT touching the bar; the read-only precursor to the bright-line 7_012.
- **7_002** per-CLUSTER productive_rate (a confirmed cluster's unused surfaces never count against the driver) — sharper than P4's per-run terminated_on_confirm; extends 5_035/P4.
- **7_003** denial-pivot EFFICACY readout (did the pivot reach an unvisited real-200, or hit another wall?) — measures whether the lever's steer pays off, not just fires.
- **7_008** cross-night scorecard LEDGER + trend (`--emit docs/SCORECARD_LEDGER.jsonl`) — makes "did the lever hold over weeks" answerable; feeds the 6_001 pre-merge gate a real baseline.
- **7_009** recon-stability watch at larger N (Jaccard dropped 0.939→0.763; recon-only N≥8) — is recon a second variance source?
- **7_017** scorecard SPREAD (min/max/stdev of productive_rate), not just the mean — keeps the headline honest (P3's gain was bimodal 0.10–0.73; a lucky high run mustn't masquerade as uniform).
- **7_018** "what the clock cut" ledger auto-section — generate the protect-order/end-state from branch+commit state (the §262/6_031 self-audit, for resumability).

## FH8 — 2026-12-21/22 (the read-only EVIDENCE that justifies the bright-line fix — P2's collision root cause)
Through-line: P2 proved the denial-FP re-enters via CROSS-BODY LEXICAL COLLISION (grounding is surface-blind); the fix is bright-line, so the buildable work is the evidence that quantifies it. Build on the merged instruments. High-leverage first:
- **8_007** read-only COLLISION detector — flag a confirm whose basis grounds against a DIFFERENT surface than its signal names (replay _real_grounding_bodies, record grounded-against). THE key read; fixes 7_007 (P2 showed it too narrow).
- **8_015** "shadow bar" — replay every confirm through the candidate bright-line fixes (surface-scoped / chrome-strip / entailment) REPORT-ONLY; report what WOULD change, so the together-session reviews EVIDENCE not a proposal (extends 6_003).
- **8_039** labeled FP/TP corpus from stored runs (the 2 P2 denial-FPs + P3's real confirm as seed) → docs/FP_CORPUS.jsonl — the regression ground-truth the gate + shadow-bar replay against (realizes 6_015).
- **8_026** promote `barcheck` (the AST-sha bar byte-identity check used to verify tonight's merge) to tools/ — every future bar merge needs it.
- **8_012** make `check_gate` FAIL on FP-by-class↑ or mean_quality↓ vs the ledger baseline (the 2 P2 FPs would've been a loud gate failure) (extends 6_001+7_008); **8_011** quality-weighted confirm-rate as THE headline (2/5 confirmed reads as success; quality 0.0 is the truth).
- Plus: **8_008** fix 7_007 (lint vs the actual grounding-body set via bar-replay) · **8_009** fix 6_016 ("claims 200 but quotes denial text") · **8_010** canary denial-signal tripwire · **8_020** measure the lever↔FP interaction · **8_013** collision-FP trend · **8_014** per-confirm dossier · **8_016** recon-stability band N≥8 · **8_025** gate distinguishes "bar regression" vs "stale tooling test" (tonight's abort lesson) · **8_027** auto-gen end-state from git+ledger · **8_029** differential-fuzz the bar (hunt the collision class) · **8_030** nightly "FP-closed-%" scoreboard · **8_033** inject a known TRUE-positive tripwire (false-NEGATIVE guard — fixes must not over-correct) · **8_035** per-target intended-public allowlist (the E3/FP-A mitigation, data-side) · **8_036** auto-learn each target's chrome (portable 8_002) · **8_038** per-run containment_ok digest · **8_040** night-demo generator · **8_042** mutation-test the bar fixes (flip ≥1 FP, 0 TPs) · **8_043** grounding heat-map · **8_045** adversarial-planner red-team (report-only stress test).

## FH4 — 2026-11-16 (the "other half" FH5–8 didn't mine: attack-craft/panel audits, independent ground truth, tool-as-software)
- **4_012 + 4_013** — use Juice Shop's PUBLISHED challenge catalog as an INDEPENDENT gold set + report precision AND recall vs it (confusion matrix over REAL bugs). The one way to escape "label = our own adjudication" circularity — the most credible evaluation available, costs a mapping table; high value now a corpus exists. (4_012 = the §87 recall-oracle made concrete.)
- Multi-agent pathology AUDITS (pure reads — is the swarm's diversity/skepticism REAL?): **4_026** prioritizer groupthink (disagree or echo?) · **4_027** ideator homogeneity (distinct hypotheses or reworded?) · **4_028** falsifier bite-rate (real adversary or rubber-stamp — audits a safeguard's EFFECT) · **4_030** shared-blind-spot audit (what every persona misses vs the catalog).
- Attack-pair calibration/efficiency: **4_001** calibrate the ATTACK PAIR separately from the judges (the biggest calibration blind spot) · **4_002** ransack-vs-give-up (largely covered by 5_006/productive_rate — delta only) · **4_003** requests-to-verdict (overlaps 5_020).
- **4_006** price of conservatism (what fraction of compute goes to floored/refuted hypotheses — makes the central trade-off measurable).
- Tool-as-software: **4_016** one-command setup + stack smoke test (de-risks the first run; CI health) · **4_019** explicit CI tiers (guarantee the safeguard tests run every commit) · **4_020** structured leveled decision-log (observability floor) · **4_015** benchmark-hygiene stamp (overlaps 6_021).

## FH9 — 2026-12-23 (post-8_001 public-repo era: codify the merge-gate discipline, harden the public bright-line, close the open issues)
The keystone landed and the repo is public, so the ⚡ work is: make the gate/evidence discipline reusable, enforce the bright line on public PRs, and close tonight's open issues. High-leverage first:
- **9_006** `tools/gate.py` — codify the 5-part bright-line merge gate (suite / barcheck / live FP-flip / off-lab-0 / publish) as one fail-closed runner that prints WHICH gate failed. The gate that just caught the exact-match abort, made reusable for every bright-line change.
- **9_015** barcheck as a required PR status check (GitHub Action) — BLOCK any PR that changes a bar primitive without the `bright-line` label + a together-session ref. Mechanically enforces the bright line now that the repo takes public contributions.
- **9_024** suite-wide off-lab assertion (autouse teardown asserts off-lab==0 after every live test) — containment as a test-wide guard, not per-test.
- **9_022** connection-hygiene guard (fail the suite on a leaked sqlite connection; monkeypatch + weakref.finalize) — finds + prevents the ResourceWarning class (**closes issue #1**).
- **9_028** deterministic live-test seeding (model seed + single-ideator variant) — fixes the ROOT of the flaky live-swarm test (**issue #4**) instead of relaxing the assertion; **9_025** partial-swarm telemetry (which ideator failed + why) turns the flake into a datum.
- **9_008** shadow-replay honesty linter (warn when a corpus replay's "0 TP loss" could mask a live-only regression — the exact-vs-prefix lesson) + **9_009** corpus TP-class coverage meter — so no future bar change's recall claim is misleading.
- **9_010** `tools/dossier.py` — auto-generate a bright-line candidate's F2-style evidence dossier (live scan + synthetic repro + shadow flips + fuzz + 0-TP-loss), so every bright-line proposal arrives with its evidence.
- **9_005** emit named-vs-grounded surface(s) per confirm (emit-only, no bar logic) — makes 8_001's win auditable + feeds the review UI (9_019). (extends 8_006.)
- Public-repo robustness: **9_016** a public safety-model explainer page (reuse the graphify graph) · **9_017** reproducible-eval badge (CI posts precision/recall to the README) · **9_018** bright-line vs non-bright-line issue + PR templates (formalize tonight's labels) · **9_014** issues-as-telemetry (auto-open/update issues from backlog deltas; automates tonight's manual #1–#4) · **9_031** a committed append-only public bar-changelog (every bright-line change + its gate evidence; auto-appended by 9_006).
- Plus: **9_023** warnings-as-errors in CI once the leaks (9_022) are fixed · **9_011** catalog-eval honest non-GET headroom (recall denominator = the full catalog) · **9_013** two-bar live A/B harness (swappable shadow grounding fn; live confirm diff) · **9_026** surface budget (cap distinct surfaces probed, not just requests).
