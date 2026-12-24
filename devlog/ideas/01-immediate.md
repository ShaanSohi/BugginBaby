# ⚡ 01 — Implement immediately

Autonomous-safe now, plus the one human-watched gate. See `00-README.md` for the legend and the spine discipline.

## Status — 2026-12-24 (this tier is now DRAINED)

The autonomous-safe ⚡ work landed across the 2026-12-21..24 runs. What remains is (a) the ONE human-watched
gate (not autonomous), (b) two Phase-3 milestones (M-APP, per-folder READMEs), (c) the §70/§206-deferred
speculative reads (build when a real run demands them, not before), and (d) the bright-line frontier
(together-session only). The raw firehose archive (`../firehoses/`) still holds every item's detail.

### LANDED on `main` (dropped from the backlog)

- **The read / diagnostic layer** — `tools/instruments.py` (~40 reads: scorecard, dry_run (+ diff),
  fp_by_class, confirm_quality, signal_contract / preflight / evidence lint, tp_class_coverage,
  utilization_gap, bottleneck_readout, recon_stability, confirmable_surface_catalog, inconclusive_reasons,
  requests_to_first_real_200, malformed_output_rate, denial_pivot_efficacy, groundedness_lint, floor_reason,
  surfaced_unconfirmed, scorecard_ledger / trend, check_gate, ...). This covers the FH2 / FH5 / FH6 / FH7 /
  FH8 ⚡ reads as one module. Build further reads JUST-IN-TIME (§70), not speculatively.
- **The merge-gate + evidence discipline** — `tools/gate.py` (9_006, the 5-part fail-closed gate),
  `tools/dossier.py` (9_010, bright-line evidence dossier), TP-class coverage + shadow-replay honesty flag
  (9_009 / 9_008), barcheck PR Action (9_015), bright-line + PR templates (9_018), `docs/BAR_CHANGELOG.md`
  with auto-append (9_031).
- **The guards** — sqlite-leak guard (9_022, closed #1), suite-wide off-lab fixture (9_024), honesty /
  sanitize property tests (`test_honesty_properties.py`, 5_030), judge-input robustness (§229 class, via
  `test_judge_input_robustness.py` + the `cites_real_evidence` floor tests).
- **CI** — the unit safeguard suite now runs on push + PR (4_019, `.github/workflows/tests.yml`) [this run],
  complementing barcheck.yml (bright line). Verified green on a clean `requirements.txt` install.
- **Closed issues** — #1 (leak), #4 (live-seed), #6 (CLI LLMError degrade), #3 (Lever-B corroboration), #5
  (scorer / planner fail-closed), #2 (F2 single-path app-shell exclusion) [this run].

### Human-watched — NOT autonomous (stays)

- **FH1 §A1/§P1 · FH2 §27/§54 · FH3 §27** — the first real human-watched end-to-end run: boot Juice Shop, run
  recon→conference→attack, watch it live in the review UI. The true #1 — a human must watch it; it gates the
  whole corpus-dependent backlog and turns every guess into a fact.

### Phase-3 milestones (tracked here; land / assess in the app + open-source run)

- **M-APP — lab-mode desktop app.** HELD on `app-lab-mode` (now far behind `main`). See `02-towards-the-end.md`
  for the land-vs-hold assessment: `bugginbaby/app/` already exists on `main`; the held branch's remaining
  app work has diverged (predates gate / dossier / F2), so landing is a cherry-pick, not a merge.
- **Per-folder READMEs** — open-source prep; a source-tree generator scaffolds a README per folder (why it
  exists + one line per file), then filled from the code. Docs → `main`. → Phase 3.

### Deferred by the spine discipline (§70 build-just-in-time / §206 resist)

- The remaining FH2 calibration reads (per-role calibration, reliability diagram, leakage-proof split,
  persona-effectiveness, ...) — build against a real calibration corpus when one exists, not before.
- **4_012 / 4_013** Juice-Shop catalog gold set (precision + recall vs the published challenge catalog) — HELD
  on `catalog-goldset` (its own session; the 9_017 README badge waits on it).
- The schema-migration / schema-drift guard (§247 / 6_029) — build when a store-schema migration is actually
  in flight; the 14 `ReviewData` load/render tests already cover the current schema.
- The §262 full self-audit (reconcile a run log vs `git log` + tests) — partially covered by
  `instruments.clock_cut_section` (7_018); build the rest when an unattended run needs it.

### Bright-line — NOT autonomous (together-session only; report-only here)

- **9_005** named-vs-grounded surface emit (edits the protected `lab_executor.py`), the **8_001 /
  corroboration frontier**, **9_001–9_004**, a 2nd lab target (9_012, containment). Each needs a maintainer
  together-session + a green fail-closed gate. See `docs/SAFETY_MODEL.md` and `02-towards-the-end.md`.
