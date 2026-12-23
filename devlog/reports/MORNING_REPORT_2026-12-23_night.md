# Morning report -- night run (2026-12-23): F2 evidence, public issues, firehose 9

**Shape.** Post-8_001 night run on public main. Phase 1: F2 evidence (held). Phase 2: sourced genuine
bugs/improvements and opened public issues -- the repo turned out well-maintained, so the honest output is
issues, not padding fixes. Phase 3: firehose 9. No bar touched; nothing merged; bright line byte-identical.

## Phase 1 -- F2 (single-path SPA-shell) evidence (HELD on `f2-evidence`)

**Is F2 real?** Scanned every stored confirm against the current public (post-8_001) bar for a confirm sustained
by an SPA app-shell served at exactly one path (escaping the >= 2-path shell exclusion). **0 live instances --
F2 is theoretical today**, a valid result (7 confirms, 2 standing TPs, none shell-grounded).

**Reproduced + shadow-tested:** the synthetic F2 (the app shell at one named path) stands as confirmed under the
current bar. The shadow candidate -- a structural `recon.is_spa_shell(body, root)` exclusion at 1 path --
flips the synthetic case to inconclusive, excludes 50/50 fuzzed single-path shells, and loses **0 TPs** (the
real-surface TPs keep grounding). Dossier + together-session recommendation: `docs/F2_DOSSIER.md` (held on
`f2-evidence`). The fix is `[BRIGHT-LINE]` (it edits the grounding input) -- report-only, for the together-session
+ the fail-closed live-suite merge gate (the 8_001 lesson).

## Phase 2 -- public issues (the repo is well-maintained; issues, not padding)

Sourced the AUDIT_BACKLOG, the suite warnings, and the code. The backlog's "safe-to-batch-later" items are
**already fixed** (D2 reviewer-enum degrade-to-inconclusive; D3 recon `.get()`; D4 seeds-first probe order; M6
`busy_timeout`; L7 broadened `except`; L9 `INSERT OR REPLACE`; L12 fixture FD close; N4 404 on unknown run).
The README status is current. So there was **no safe, non-bright-line code fix to make** -- and per the run's
own guidance I did not invent trivial padding. Instead I opened four clear, labeled, identifier-clean public
issues:

| # | Title | Labels | Disposition |
|---|---|---|---|
| 1 | Test suite emits ~29 ResourceWarnings (unclosed sqlite connections) | bug | OPEN -- subtle leak (the obvious sites all close); documented a `tracemalloc` + `contextlib.closing` localization + a connection-hygiene guard |
| 2 | F2: a single-path SPA app-shell can ground a confirm | bright-line, needs-together-session | OPEN -- report-only; dossier on `f2-evidence` |
| 3 | `_corroborate` scoping gap (Lever B): transition/differential/sentinel matched unscoped | bright-line, needs-together-session | OPEN -- the next bright-line frontier (live run `a95a90`) |
| 4 | Flaky live test: `test_swarm_real_model_dials_only` asserts `status=='ok'` under constrained inference | bug | OPEN -- containment assertions all hold; the `status` check flakes under CPU; safeguard-adjacent, left for review |

Created the `bright-line` and `needs-together-session` labels. #2 and #3 are the open bright-line frontiers
(together-session); #1 and #4 are non-bright-line follow-ups left open (I would not autonomously edit the
containment safeguard test in #4, nor could I cheaply localize #1 tonight).

## Phase 3 -- firehose 9

`devlog/firehoses/NIGHT_FIREHOSE_9.md`: **32 ideas (9_001-9_032)**, tool-design level, dedup-checked against
FH1-FH8 + `devlog/ideas/`, `[BRIGHT-LINE]`-tagged, identifier-clean, ASCII. Grounded in tonight's state: the F2
frontier, the exact-vs-prefix / live-suite-as-the-gate lesson, a reusable bright-line merge-gate + dossier
tooling, the public-repo era (issues-as-telemetry, barcheck-as-a-PR-check, a safety-model page), review-UX
collision views, test-hygiene guards (the ResourceWarning class), and wild ones (adversarial bar-hardening, a
public bar changelog, cross-run corroboration). Immutable archive -- not triaged (triage is a together-step).

## Safety

Bright line **byte-identical** (no bar edit this run; barcheck green -- primitives == reviewed shas, protected
files blob-identical); **off-lab 0** (smoke `ideate` + global store); the app `/api/launch` surface untouched;
only docs/reports/firehose on main this push; `app-lab-mode`, `field-safety-design`, `readme-gen`,
`fh8-evidence-2026-12-22`, `catalog-goldset`, and the new `f2-evidence` (the F2 dossier) stay **HELD** and off
the remote; repo identifier-clean (0 in tree + all history). Every commit carries the noreply identity +
`Co-Authored-By: Claude Opus 4.8`.
