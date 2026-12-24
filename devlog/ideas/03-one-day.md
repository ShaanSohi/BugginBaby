# 💭 03 — One day (discretionary / someday / moonshot)

Needs infra we don't have, or low enough value to defer indefinitely. By firehose (FH2 keeps its thematic sub-groups).

## Status — 2026-12-24 (night run)

- **9_030 adversarial bar-hardening — LANDED** on main (`tools/adversarial.py` + test) as a STANDING
  bar-regression guard in the DEFAULT suite: it crafts synthetic false-confirms in the 3 known FP classes
  (collision / single-path shell / denial-corroboration) and replays each through the READ-ONLY bar; the
  suite goes RED if the bar ever admits one. Current: all crafted false-confirms refused (0 leaks).
- **Economist persona (FH1 H/AZ) — HELD (not landed).** The definition is sound and injects into the ideator
  prompt, but adding it to the matrix WITHOUT a roster entry fails the roster-covers-matrix invariant
  (`tests/test_swarm.py::test_default_roster_covers_matrix`): the default roster must cover every matrix
  persona, and it pins `len(roster) == 15`. Landing it needs a roster entry for the economist + bumping that
  count (15 -> 16) -- i.e. EXPANDING the default swarm by one ideator (a per-run cost/behavior change). Left
  for a maintainer-approved follow-up; the feature stays on `hopeful/economist-persona`.

## FH1
- **FH1 §F3/§AB** — Live cockpit: read-only subscribe to an in-flight run. Safe by the same AST proof, but future.
- **FH1 §H/§AZ** — New personas: the "economist" (business-logic, richest findings) first.
- **FH1 §N/§U/§AQ** — Moonshots: teaching/sparring mode (§N), multi-lab DVWA/WebGoat (§U), calibration leaderboard (§N), run-diff regression view (§N), export-run-as-teaching-artifact (§AQ), M9 flywheel / M11 teaching surface.
- **FH1 §X/§AI** — UI nice-to-haves: verdict minimap, copy-as-evidence, read-only·loopback badge, vim-ish keyboard nav.
- **FH1 §AR** — Judge-model fine-tuning: last-resort even within the trainer; prefer transparent rubric+Platt.
- **FH1 §AS** — Seeded / deterministic runs.
- **FH1 §I** — Mutation-test canary for the chokepoint: legit hardening of the load-bearing structural test, but safeguard-adjacent and effortful.

## FH2
- **FH2** — M7 slices: §199 human semantic search (the un-gated half), §102 cross-run dedup (poor-man's M7), §9 promotion CLI, §31 negative-KB/anti-tactics, §45 cold-start, §71 walking-skeleton, §42 KB schema-versioning.
- **FH2** — Multi-lab & teaching: §160 lab-abstraction layer, §19/§161 multi-lab generalization + transfer, §22 teaching/sparring, §114 calibrate-the-human, §181 hint ladders, §224 measuring operator learning, §90 human-taste corpus, §195 human-verification loop.
- **FH2** — Generation-side tuning: §135 lone-wolf confirms, §177 staleness, §183 specificity-vs-confirm, §98 divergence, §119 error-budget, §91 persona-versioning, §127 prompt-unit-tests, §156 shadow-runs, §191 pool-knee, §201 tiered-model-routing.
- **FH2** — Economy & prioritization: §89 cost-X-ray, §124 phase-split, §133 cost-aware, §219 serendipity budget, §196 explore/exploit dial, §84 EV ranking, §101 value-curve, §111 next-experiments, §110 empirical difficulty, §152 surprise, §151 adaptive budget, §15/§23/§39/§46 inconclusive taxonomy + retry + per-class budget.
- **FH2** — Judgment forensics: §107 confidence-provenance, §150 confidence-ledger, §167 judgment-ablation, §204 conference-minutes, §132 pairwise, §155 order-effects, §208 context-drift, §86 cost-of-over-skepticism.
- **FH2** — Speculative / study-only: §113 multi-model panel, §148 red-team persona, §165 balanced-panel tension (study, don't build), §194 confidence budget, §175 canary hypotheses, §205 practice-lab gen, §189 trust-ladder.
- **FH2** — Standards / interop / infra: §146 ATT&CK, §172 portable runs, §157 glossary/ontology, §197 rationale doc, §203 confidence contract, §211 UI-perf watch, §207 run-as-experiment, §171 confidence heatmap, §178 confidence-of-absence, §209 surface-budget, §210 devil-you-know, §223 disclosure-norms, §190 alert-fatigue.

## FH3
- **FH3 §237** — reviewer-fatigue instrumentation. Real, but personal-data-sensitive (local-only, off by default) and lower-signal than §235/§238.
- **FH3 §252** — the dual-control primitive (design-only; the structural pattern for promotion / field actions as the tool gets more capable — M8-era).
- **FH3 §257** — debate-format ablation (falsifier-first vs alternatives). A thesis-level question, but fully answering it needs re-run infrastructure; frame the design, defer the build.
- **FH3 §269** — time-to-verdict as a quality signal (snap vs hard-won confirms). Speculative but pure-read and falsifiable — a free lever if the correlation shows, once a corpus exists.

## FH5 — 2026-12-18
- **5_013** — pluggable driver interface + A/B (LLM vs larger-model vs scripted driver) on the 5_004 harness. The A/B infra is premature until there's more than one driver worth comparing; 5_004 (the harness) is the piece to build now — this is its later refinement.
- **5_014** — bounded gobuster-style content-discovery inside containment. Recon already finds the real surfaces (`/ftp`, `/encryptionkeys`, `/rest/admin/application-version`) and the baseline proved recon is NOT the bottleneck (the driver's use of what recon found is) — so scaling discovery doesn't pay until the driver can exploit what's already surfaced. Defer per the spine discipline (don't build until data demands it).

## FH6 — 2026-12-19/20
- None. FH6 is entirely near-term — ⚡ instrument tooling or 🔜 driver/presentation work; nothing needs infra we don't have.

## FH7 — 2026-12-20/21
- None. FH7 is all near-term — ⚡ tooling, 🔜 driver-steering extensions, or the 🔜 bright-line corroboration frontier. Nothing needs absent infra.

## FH8 — 2026-12-21/22
- None. Every FH8 idea is the ⚡ evidence layer, a 🔜 bright-line bar/planner fix, or 🔜 anti-collision steering — all near-term or frontier.

## FH4 — 2026-11-16
- **4_008** break-even vs a human pentester-hour — needs an external human-baseline rate we don't have; a market-positioning exercise for later.
- **4_009** content-addressed cache of the deterministic spine — an iteration-speed optimization; the calibration loop isn't the current bottleneck (pairs with the 5_015 cassette if ever needed).
- **4_018** guided add-a-persona/vuln-class contributor path — contributor scaffolding; discretionary until there are contributors.
- **4_033** aleatoric vs epistemic uncertainty in the confidence number — a deeper rubric; needs a labeled corpus, sits behind the nearer calibration work.

## FH9 — 2026-12-23
- **9_030** adversarial bar-hardening loop (wild) — a sandboxed model CRAFTS false-confirms (collision / single-path shell / denial-corroboration); each one it finds becomes a shadow-sim test case fed to `tools/dossier.py`. Continuous generative bar hardening; never touches the live bar. Depends on 9_010; ambitious.
- **9_032** confidence-calibration public dashboard (wild) — surface the trainer's ECE / Brier / reliability over the live store as a public page. The project's calibration thesis shown publicly; needs enough live-run calibration data first.
