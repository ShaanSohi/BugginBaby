# 🔜 02 — Towards the end (planned)

After the restyle / after gates / after the first runs / after a corpus / through review. Within a sub-group, by
firehose (FH1→FH2→FH3). The STOP-for-approval / gated flags are safety-relevant — kept verbatim.

## Status — 2026-12-24

This tier is, by design, the NOT-NOW work: STOP-for-approval / reviewed (judgment + safeguard-adjacent),
bright-line (together-session), corpus / first-run-dependent (build just-in-time per s70), and
presentation-after-the-restyle. It stays. What CHANGED this run:

- **Open-source release prep is substantially DONE on `main`:** `LICENSE`, `CONTRIBUTING.md`, `SECURITY.md`,
  `CODE_OF_CONDUCT.md`, `RESPONSIBLE_USE.md`, the bright-line + PR templates, the barcheck + tests CI
  (4_019), and the per-folder READMEs + `tools/gen_readmes.py` scaffolder (readme-gen) all landed. The
  release itself (tag + build-matrix artifacts) remains the owner's call.
- **M-APP -- RESURRECTED onto post-s101 `main` on branch `app-resurrect-wip`; HELD for an allowlist-review
  together-session (issue #9).** The old `app-lab-mode` branch is ~75 commits behind (stale bar), so the app
  PACKAGE was brought onto current `main` and revalidated against today's APIs -- NOT merged. The revalidation
  needed ZERO drift fixes: the store schema (`runs`/`events`/`reports`), the review API (`ReviewData`/`views`),
  and the swarm CLI (`--roster`/`--max-requests`) are all unchanged, so `server.py`/`live.py`/`launch.py` work
  as-is (full suite 856 green; the live e2e LAUNCH -> LIVE-WATCH -> REVIEW through the app passes, off-lab 0).
  It does NOT land on `main` this run: the package needs the import-allowlist safeguard widened (subprocess for
  `app/launch.py`, fastapi/uvicorn for the server + entrypoint), which is a maintainer together-session per
  rule 3 (the chokepoint AST walk needs human review) -- the widening is applied on the branch only. The 5
  protected files stayed blob-identical throughout; the stale branch's bar files were NEVER taken. The app-UX
  reads (9_019-9_021) ride that landing and stay held with it.
- **Driver-steering extensions** (7_001 / 7_004 / 7_005, 6_006-6_009 / 6_026 / 6_027, 8_017-8_021 / 8_044) edit
  `lab_executor.py`, a PROTECTED file -> they cannot land autonomously: the barcheck blob-identity invariant
  aborts any push that changes a protected file. They are NOT bright-line to the bar primitives, but they are
  bright-line-FILE edits, so they need a maintainer together-session (the authorized-change path F2 used) to
  land. Correctly reviewed / held on `driver-lever-2026-12-20`.
- Everything else below is unchanged -- build each when its gate opens (a real corpus, the restyle, or the
  together-session).

## Milestones (roadmap — gated / late)
- **M8 — field mode + safety on-ramp** (design in parallel this run; capability later, BRIGHT-LINE-gated). ROE-as-code
  `bugginbaby/field/roe.py` is BUILT this run (pure logic: load/merge-to-stricter/refuse; property-tested, no network,
  no governor) on `field-safety-design` (HELD). The field-authorization integration is DESIGN-ONLY in
  `docs/FIELD_SAFETY_DESIGN.md`: ROE gate as a tighter SECOND chokepoint (4_038), capability-absence proof for a field
  executor (4_036), per-action human gate (4_037), expiring authorization (4_039), responsible-disclosure packaging
  (4_040). No dispatch path exists until those gates + the 8_001 surface-scoped-grounding fix land. (FH4 Theme H.)
- **Open-source GitHub release** (towards the end). After M-APP + READMEs + the field-safety design + the corroboration
  together-session: public repo with the build-matrix artifacts, a license, and contribution + safety/responsible-use
  docs. The per-folder READMEs (this run) are the first step.

## Gated / own reviewed branch — STOP-for-approval (touches judgment or safeguards)
- **FH1 §BC** — Conference early-stop "governor": good, but changes conference.py judgment timing → STOP-for-approval. Needs: read existing consensus logic first, ranking/evidence-based convergence (not text-similarity), a provably-additive flag-off test, default-to-continue. Own branch, tests-first.
- **FH1 §E3** — Trainer calibration: rubric → Platt/temperature-before-the-clamp — only after the confusion matrix shows the judges are actually off. (Platt sits before the clamp → safeguard-adjacent.)
- **FH1 §D** — M8 field mode: the deliberately-last milestone; refusing stub until inert-code + two-source ROE + per-action human gate are all three true, structural proof first.
- **FH1 §I/§AQ** — Governor near-miss fuzz test: adversarial boundary test of default-deny. Safe (only exercises the governor) but governor-adjacent → review.
- **FH2** — §4 early-stop convergence governor (ranking/evidence, provably-additive test first), §13 Platt/temperature before the clamp, §7 governor near-miss fuzz (highest-value safety test), §26 chokepoint mutation canary, §100 panel-injection audit + canary, §140 runtime tripwires, §159 judgment self-consistency (llm-marked; the precondition for any calibration), §180 confidence smell-test, §147 lazy-falsifier-on-consensus.
- **FH3 §228** — response-provenance fencing (wrap target bytes as UNTRUSTED in-prompt; mirror M7's fenced-guidance discipline). Modifies live prompt assembly → reviewed branch, test-first, with §229 as its proof it doesn't move verdicts.
- **FH3 §260** — the chokepoint-walker mutation-canary ("who tests the test": deliberately break `_violations`, assert the suite goes red). The meta-guarantee under the egress story — do it with / right after the current H1 chokepoint-hardening branch.
- **FH3 §259** — property-based tests for the clamp (invariants: within-band, never above ceiling, monotonic, floors held — not examples). Test-only, but it's the safety-critical heart → careful / reviewed.
- **FH3 §248** — append-only hash chain over the label store (a `store.py` write-path change; verify-on-read). Corpus integrity; reviewed.
- **FH3 §249/§250/§251** — the accountability surface (governor-adjacent): §249 per-run authorization-provenance stamp, §250 containment transcript as a signed exportable artifact, §251 the refusal ledger. "Safety made showable" — build the lab-only patterns now so they exist before M8; each is governor/field-adjacent → reviewed.
- **FH3 §267** — adversarial external review as a standing pre-milestone ritual (a template per subsystem; institutionalise tonight's parallel-auditor stance). Write the template soon; run it at milestones.

## After the first runs / a corpus (reads + baselines — build just-in-time)
- **FH1 §C/§AD** — M7 retrieval KB + promotion surface: after a corpus of confirmed runs exists. The promotion UI/CLI is the real product (§C1); fenced "guidance-only" injection is mandatory (§AD).
- **FH1 §A2** — Run-store prune CLI: once runs accumulate.
- **FH2** — §5 calibration regression gate, §20 leaderboard, §142 held-out validation, §164 pre-registration, §96 flaky-confirms, §102 cross-run dedup, §137 temporal validity, §169 findings lifecycle, §99 manifest + §174 model-identity-drift stamp, §125 state-drift detector + §193 lab-diff.
- **FH2** — Oracle-hardening: §121 evidence-sufficiency, §163 proof-obligations, §198 sufficiency-by-impact, §134 closest-misses, §149 minimal-repro, §158 attack-replay, §87 recall-oracle (the lab catalog = the one independent ground truth), §123 missed-bug post-mortem, §179 recon-quality.
- **FH2** — Corpus durability: §109 tamper-evidence, §129 store-schema-versioning, §154 stdlib tracing.
- **FH3** — Reasoning-vs-recall (the thesis-validity cluster): §232 evidence-grounding score — the priority to build first once runs exist (it measures "does the swarm reason?"); §231 overfitting / "recited-vs-observed" rate; §234 the moved-bug canary (`/ftp`→`/backup`: reasoning finds the new path) — §234 needs a mutated lab + a watched run.
- **FH3** — Operator-as-system: §235 cross-run triage queue, §236 calibrate-the-human (hide the verdict, measure human-vs-lab), §238 disagreement-digest-as-homepage. All read-only; need accumulated runs (and ride on the restyled UI).
- **FH3** — Reproducible-instrument rigor: §239 enforced pre-registration, §240 power / effect-size on the honest number (extends tonight's `wilson()`), §241 the experiment ledger, §242 the refuted-hypotheses catalog. The bundle to stand up when batch experiments begin.
- **FH3** — Failure-mode observability: §243 the failure taxonomy + detectors; §244 the hallucinated-endpoint detector (attack path never in recon) — the most buildable-now of the two, a pure two-join read.
- **FH3** — Corpus governance: §245 model-drift as a corpus-invalidator (refuse to aggregate calibration across a model-identity boundary); §246 corpus half-life / label decay by lab version.
- **FH3** — Novel evaluation axes: §253 calibrating INCONCLUSIVE (warranted vs quit-too-soon — the virtue-check on §77); §254 a proper scoring rule pricing humility; §255 the conservatism counterfactual — the evidence base that must exist before touching §13 (Platt).
- **FH3** — Swarm topology (reads): §256 the marginal-persona question (how big should the swarm be); §258 deepen-budget yield (measure the knob added tonight).
- **FH3 §261** — the golden-run cassette snapshot (freeze one recorded run; assert the whole review+trainer stack reproduces it). §176 VCR made concrete; the single highest-leverage regression anchor — waits on the first run.
- **FH3 §270** — the evidence-reuse graph (which recon observations drive the most confirmed bugs); feeds §232's grounding.
- **FH3 §266** — the skeptic's packet (containment proof + one golden transcript + the scorecard-with-§131 + the honest-number stats). Assembly, not computation — once its pieces exist.

## Presentation-only (after the restyle, no new deps)
- **FH1 §F6** — 2D likelihood×impact findings field: the confusion matrix made visual; pairs with the extractor.
- **FH2** — §3/§52 2D likelihood×impact field, §16/§53 run-diff posture oracle, §18 cost card, §92 the run narrator, §108 disagreement-first routing, §120 readable-debate render, §128 explain-this-verdict, §28 provenance ribbon, §41 dignified refusal, §143 critical headline, §170 honest empty state, §12 export-as-teaching-HTML, §35 screen-reader narration, §36 TUI→PR comment, §76 verdict-minimap + copy-as-evidence, §138 colorblind-safe verdicts, §186 uncertainty-first display, §202/§212 progressive disclosure.

## Design now, build later
- **FH3 §233** — the novel-lab transfer harness (a second, un-memorised lab). Sketch the lab-abstraction seam + label-provenance + mutation recipe now; it de-risks §160 and is the credible-to-a-skeptic experiment.

## The thesis-tests (need real runs + a baseline mode) — FH2
- **FH2** — §105 swarm-vs-single-model ablation, §216 swarm-vs-scanner + §221 the one honest number (unique bugs/run, with §162 cost), §215 the honest positioning.

## Safety-made-showable + product deliverables — FH2
- **FH2** — §97 containment transcript, §173 self-audit, §182 governor metrics, §69 skeptic script; §192 pentest-report, §187 remediation guidance, §188 CWE/CVE, §126 SARIF export.
- **FH2** — Safety ops for autonomous runs: §217 cost circuit-breaker, §220 graceful shutdown.
- **FH2 §176** — VCR cassettes — record/replay a whole run deterministically; highest-leverage *testing* idea, the fix for the end-to-end gap. Build when real runs exist to record.

## FH5 — 2026-12-18

### The Lever B together-session — confirm-path INVARIANT, STOP-for-approval (designed in `LEVER_B_SPIKE_2026-12-18.md`)
The designated next work; all touch the bar/conference → reviewed, test-first, Gurshaan's call. Sequence: scope corroboration → Lever B v1 → then consider requiring corroboration.
- **5_036** resource-scoped transition corroboration (thread per-response path into `_corroborate`; match a transition within ONE resource). The #1 prerequisite before the bar can "require corroboration"; the Q1 xfail flips green. INVARIANT.
- **5_037** same-route object-pair differential (real IDOR: `/api/X/{a}` vs `/api/X/{b}`), replacing the loose "any two differing responses." INVARIANT.
- **5_038** distinguishing-sentinel vs a per-target NEGATIVE corpus (shell + denial bodies) — the `/ftp` sentinel (`"juice-shop"`, `6.2.0-SNAPSHOT`) is absent from both. INVARIANT.
- **5_039** corroborated confirms must ALSO pass grounding (remove the `if corroborated is None:` grounding-skip so a corroboration bug can't mint a high-confidence FP). Strictly-stricter. INVARIANT, design-first.
- **5_040** `success_signal` lint: reject observation-echo and denial-as-success (5/14 baseline signals were echoes — the FP origin). conference INVARIANT.
- **5_041** schematize `success_signal` into {impact, check_type, marker, resource} so the bar can verify it by construction. conference + bar-contract INVARIANT.
- **5_042** split the plan into "already observed" vs "to be proven" (closes the FP-B re-fetch loop). INVARIANT-adjacent.
- **5_048** Lever B v1: the `/ftp` backup null-byte playbook (`X.bak` 403 → propose `X.bak%2500.md` → 200 + manifest sentinel). PROVEN reachable 12-18; the FIRST genuinely corroboratable confirm (GET-only, no login trap). Steering non-invariant + corroboration INVARIANT.
- **5_050** the invalid-credentials baseline (the login trap): any auth-bypass must compare vs bad-creds on the same endpoint. INVARIANT new corroboration, design-first — required before ANY auth lever.

### Reviewer reliability (the 3B over-grades — make confirming HARDER; strictly-stricter)
- **5_043** two-model reviewer agreement before a confirm; **5_044** reviewer self-consistency sampling (majority of k); **5_045** a first-class ABSTENTION token (relieves the forced four-way choice); **5_046** generalize Fix B's normalizer to ALL 3B enums (display fields non-invariant; judgment fields reviewed); **5_025** grammar/JSON-schema-constrained decoding so an invalid enum is physically impossible (llm.py request assembly, verdict-path → reviewed) — kills the `inconcile` class at the source.

### Driver steering + the playbook family (non-invariant steering; the corroboration piece reviewed)
- **5_002** recon-confirmed real-200 shortlist handed to the driver as priority surfaces (surfaced, never forced) — confirm-adjacent → propose+review; **5_049** challenge-class playbook registry (signature → {baseline, attack, corroboration recipe}); **5_051** encoding-variant fuzz ladder (`%2500`/`%00`/double-dot/trailing `.md`); **5_064** "stop re-selling a denial" steer (pivot to the bypass variant, not a re-request); **5_059** reachable-but-untried near-miss tracker (the `/ftp` backup was reachable yet 0/5 tried it).

### The learning-tool / credibility surface (presentation; after the restyle)
- **5_053** "why was this confirm refused?" explainer (the exact gate: shell/denial/ungrounded/uncorroborated/normalized) — the teaching heart; **5_054** per-step evidence-class annotation (shell/denial/real-200/5xx/redirect); **5_055** a "false-positive museum" seeded with FP-A/FP-B; **5_061** a one-page "how the bar refuses junk" explainer (resume); **5_012** the honest-negative run artifact (restraint-as-product); **5_029** the watch_live honesty panel (KEPT/demoted, promoted/floored, off-lab=0 live beside the mascot); **5_032** batch-review UI for an N-run repeatability set; **5_060** the single "earned confirm" demo reel (after Lever B lands).

### Containment-showable + corpus plumbing (reviewed where governor-adjacent)
- **5_019** proof-of-seal pre-flight (affirmatively prove the refusal, not just observe off-lab=0) — governor-adjacent → reviewed; **5_034** mid-run containment re-assertion + halt-on-nonzero (M8 precursor) — governor-adjacent → reviewed; **5_031**/**5_062** the per-lab known-non-evidence / negative corpus (shell sig + denial bodies), persisted — feeds 5_038; **5_058** utilization-gap trend over the corpus; **5_017** a second vuln lab to prove recon-honesty isn't Juice-Shop-shaped (down-payment on §233); **5_015** the golden-run cassette — its §261/§176 precondition (a real run worth recording) is finally MET; promotable to ⚡.

## FH6 — 2026-12-19/20

### THE DRIVER-EXPLORATION LEVER — the MEASURED next build (data-backed; steering, confirm-adjacent → reviewed, test-first, held)
The instrumented baseline localized the bottleneck to the driver: it used only 2–3 of ~10 real-200s and the one "confirm" was on a 401 wall it never should have reached. These close that gap; all modify the driver steering in lab_executor (non-invariant to the bar, but confirm-adjacent → propose+review).
- **6_006** explicit recon→driver handoff checklist (inject the real-200 set as "visit these," tracked visited/unvisited) — extends 5_002/5_035 into a driver input.
- **6_007** cap consecutive denials → force a pivot to an unvisited real-200 (the confirm run spent both requests on 401 walls) — extends 5_064.
- **6_008** "visit before yield" — no done=true while recon real-200s are unvisited (premature yield was the dominant inconclusive cause).
- **6_009** decouple the exploration target from the (often denial-shaped) success_signal — a denial signal steers the driver AT the wall it then falsely confirms; chase real surfaces regardless.
- **6_026** two-phase driver: sweep recon's real-200s (breadth) THEN escalate (depth) — directly targets productive_rate 0.0–0.27.
- **6_027** per-step evidence-class in the driver's OWN context (denial / real-200 / shell / error) — it confirmed on a wall partly because the transcript doesn't distinguish a 401 from a real 200; extends 5_054.
Pairs with the Lever B bar half (FH5 5_036–5_042 scoped corroboration + planner signal): the driver reaches the real surface; the bar + a corroboratable signal prove it.

### Reviewer reliability (reviewed / config)
- **6_013** keep-alive / role-ordering to avoid the driver↔reviewer model swap on the 4GB GPU (the hypothesis for 6_012's 100%-failure run) — changes call ordering/config → reviewed, don't auto-apply; contingent on 6_012.

### Learning / demo surface (presentation, on REAL numbers now; after the restyle)
- **6_017** "watch the instruments live" review-UI panel (scorecard + why-refused as the attack runs) — extends 5_053/5_029 onto the measured era · **6_019** the utilization gap as a teaching VISUAL ("found the door, didn't open it") — the clearest picture of the bottleneck + a portfolio visual · **6_020** a "measured honesty" resume page (the instruments + the first baseline: 0 corroborated, 1 denial-FP the bar-fix refuses — instrumented refusal as the differentiator).

### Pipeline reproducibility (small, held)
- **6_021** pin the roster hash + OLLAMA_NUM_PREDICT + model ids in the run record so a baseline is byte-reproducible (touches run-recording in bugginbaby/ → small held commit, not a pure tools/ read).

## FH7 — 2026-12-20/21

### Push the driver lever FURTHER (STEERING — buildable, NOT bright-line; the lever is now validated)
Extends the proven driver-exploration lever (driver-lever-2026-12-20). Steering in lab_executor; confirm-adjacent → reviewed/held; must NOT touch the bar.
- **7_001** close the utilization headroom (0.42 → ~1.0): raise the `yield_overrides` bound + a "one more unvisited surface before you may yield" nudge until the sweep is exhausted or the cap bites (watch runtime — the lever already lengthens runs); extends 6_008.
- **7_004** steer toward DIFFERENTIAL surfaces (schedule auth/unauth variants of the same path adjacently) — the driver produces raw material a later (bright-line) corroboration change could consume, without touching the bar; extends 6_007.
- **7_005** request-budget-aware sweep (prioritise highest-value unvisited surfaces as the cap nears) — keeps the thoroughness win without the runtime blowup.

### The CORROBORATION FRONTIER — [BRIGHT-LINE], REPORT-ONLY (the together-session; Gurshaan's call) — now the CLEAR ceiling
FH7 re-grounds the together-session set in tonight's evidence: productive_rate moved (driver half DONE), but corroborated stays 0 because `grounding_only_fraction = 1.0` — the planner emits only observation-echo signals. These are the FH5 Lever B items, re-stated with the WHY:
- **7_010** planner emits FALSIFIABLE signals, not observation echoes [conference.py] — THE highest-value change; = 5_040–5_042.
- **7_011** scoped corroboration keyed to the claimed surface [_corroborate] — = 5_036–5_039.
- **7_012** signal↔evidence correspondence IN THE BAR [cites_real_evidence] — **NEW**: require the grounded body to contain the resource the signal names (token-overlap → claimed-resource presence), closing the L3 over-claim found this run. Read-only precursor = 7_007.
- **7_013** require-corroboration default [confirm-GATE] — flip the gate so an uncorroborated reviewer-confirm downgrades to inconclusive; a precision/recall policy call, best AFTER 7_010 lands.
- **7_014** /ftp %2500 bypass corroboration + login-trap [_corroborate/grounding] — = 5_048/5_050; the driver already TRIES the bypass (steering shipped), this is the reviewed bar half that turns it into a corroborated confirm.
- **7_015** containment proof-of-seal + mid-run re-assert [governor] — = 5_019/5_034.
- **7_016** second lab target [labnet/containment config] — = 5_017.

## FH8 — 2026-12-21/22

### The BRIGHT-LINE corroboration frontier — now EMPIRICALLY the fix (surface-scoped grounding kills the P2 collision)
REPORT-ONLY, the together-session; all touch the bar/conference → reviewed, test-first, Gurshaan's call. The read-only evidence for each lives in ⚡ (8_007/8_015/8_039).
- **8_001** surface-scoped grounding: a basis grounds ONLY against the body of the surface its signal names — the DIRECT fix for both P2 FPs [cites_real_evidence/gate].
- **8_002** strip shared Juice-Shop chrome/boilerplate before token-overlap (the collision rode on frame tokens) · **8_005** denial-page fingerprint exclusion, STATUS-BLIND (the error-chrome twin of the shell exclusion; catches what Fix A's status filter misses) [_real_grounding_bodies].
- **8_003** negative-control grounding (basis must match the target body MORE than a baseline by δ) · **8_004** entailment/semantic grounding instead of token overlap (deepest fix — "only .md/.pdf allowed" does not ENTAIL "file disclosed"; extends 7_012).
- **8_006** emit grounding-body PROVENANCE per confirm (gate emit path; low-risk; enables every lint/gate) · **8_032** confirm-budget (≤1 high-confidence confirm/run; report-only ranking first) [if it gates].
- Planner/signal (the upstream cause) [conference]: **8_022** reject denial-defined success_signals at plan time · **8_023** planner states a FALSIFIER per signal · **8_024** signal typing + refuse observation-only plans — all extend 7_010/5_040–5_042, now empirical.
- **8_034** a second contained target + per-target metrics (separates "the bar is surface-blind" from "Juice-Shop chrome collides") [labnet config] (extends 7_016/5_017) · **8_028** a second small model as an independent grounding juror, confirm only on agreement (report-only first; extends 8_004).

### Anti-collision driver steering + reviewer prompt (buildable/held, NOT bright-line)
- **8_017** steer AWAY from denial-defined clusters · **8_018** tag finding-candidate vs incidental bodies · **8_019** denial-pivot targets a DIFFERENTIAL not any real-200 (extends 7_004) · **8_021** cap the sweep when every remaining cluster is denial-defined · **8_044** time-box the lever per cluster (extends 7_005) · **8_031** teach the reviewer the denial-page look (few-shot the Express error template as a NON-finding; reviewer prompt) · **8_041** feed labeled-FP patterns into the reviewer few-shots (learning loop; reviewer prompt, report-only first) · **8_037** egress canary with a POSITIVE control (assert a known-blocked off-lab request is refused; harness, containment-adjacent → review; complements 7_015).

## FH4 — 2026-11-16

### M8 FIELD-MODE SAFETY ON-RAMP (Theme H) — design-first, reviewed; now PRIORITIZED (field mode is the confirmed goal, §83)
All DESIGN + tests, NO attack capability — the concrete safety scaffolding M8 is gated on. [BRIGHT-LINE where governor/authorization].
- **4_035** ROE-as-code parser: two sources → merge-to-STRICTER → empty-intersection STOPS → no-ROE refuses (the load-bearing field-safety component; property-test "every merge ≤ both inputs in scope").
- **4_036** automated capability-ABSENCE proof for the field executor (strengthen the shallow AST check into a call-graph proof, like the network-chokepoint walk).
- **4_038** field scope as a tighter SECOND chokepoint (per-ACTION ROE scope-check, finer than the lab's per-target) [governor].
- **4_037** per-action human-gate UX (propose ONE action, show request + expected evidence, human confirms — no loop; the inverse of the lab's autonomous driver).
- **4_039** time-boxed engagements (authorization that EXPIRES; governor refuses outside the window) · **4_040** responsible-disclosure packaging + timeline (the workflow a human drives).

### Attack-craft, economics, collaboration, epistemics (reviewed / corpus-dependent)
- **4_005** driver request-template library as an auditable, non-portable asset (attack-adjacent → reviewed; overlaps the 5_049 playbook registry) · **4_004** "grade the driver's craft" review surface.
- **4_007** mid-run budget reallocation toward high-likelihood clusters (moves BUDGET only, never a floor; policy, test-first) · **4_010** token-budget as a first-class run input + projected-vs-actual.
- **4_011** reproducible swarm-vs-scanner benchmark harness (ZAP/nuclei) + **4_014** the symmetric-difference artifact (what each tool found the other missed — honest positioning).
- **4_017** one typed validated config object (safety-relevant settings fail-closed → review) · **4_029** controlled conference anchoring/order probe (a positive result → STOP-for-approval conference fix).
- Human-AI collaboration (corpus/UI, rides the restyle): **4_021** operator-as-swarm-member (inject a hypothesis / veto a plan — still passes the governor + caps) · **4_022** active learning (label the one most-informative case) · **4_023** correction propagation (overturned verdict → labeled example, text not weights) · **4_024** progressive "why did it rule that?" chains (overlaps 5_053) · **4_025** show the system's track record before the operator leans on a verdict.
- Epistemics (design docs / corpus): **4_031** an explicit "what makes a bug REAL" rubric (reachable × impactful × authz-relevant — scaffolds impact-grounding) · **4_032** the ranked oracle hierarchy (code-check > catalog > adjudication > bare opinion) · **4_034** confidence-of-ABSENCE vs the catalog.

## FH9 — 2026-12-23

### Post-8_001 bar frontiers (report-only; the together-sessions) [BRIGHT-LINE]
- **9_003** `_corroborate` same-resource scoping (Lever B) — scope the transition / IDOR-differential / sentinel checks to a designated same-resource pair. The REAL next bright-line frontier: the 3 strict-xfail tests + the LIVE run a95a90 (a denial confirmed via the corroboration path, which SKIPS the 8_001 grounding gate). **Issue #3**; extends M4/L10. [BRIGHT-LINE: `_corroborate`]
- **9_004** route corroborated denial-confirms through the grounding gate too — require even a corroborated confirm to have ≥1 non-denial grounding body; closes the a95a90 class faster than the full Lever-B rework. [BRIGHT-LINE: gate]
- **9_001** F2 structural single-path SPA-shell exclusion — `recon.is_spa_shell(body, root)` in the grounding input so a 1-path shell is dropped structurally. Theoretical today (0 live, per tonight's dossier) but synthetically reproducible; the shadow fix is held on `f2-evidence`. **Issue #2**. [BRIGHT-LINE: `_real_grounding_bodies` input]
- **9_002** one shared `_path_under(path, surface)` predicate across the bar scope, the ROE gate, and `collide` — so "the surface a signal names" means one thing everywhere (the exact-vs-prefix bug's root). The pure helper is pre-factorable; wiring it into the bar is the bright-line part. [BRIGHT-LINE-adjacent]

### Infra / lab / eval (near-term, gated on setup)
- **9_007** live-suite-as-the-gate CI for bright-line PRs — a self-hosted runner with the sealed lab runs the FULL live suite (not just units), since the exact-vs-prefix TP loss was live-only.
- **9_012** a second sealed lab target (DVWA/WebGoat) + per-app gold set, to test whether the bar's FP classes generalize beyond Juice-Shop shape (containment model unchanged, but it edits the labnet/lab setup — handle with care). **9_027** multi-shell oracle (learn >1 shell per app) rides this; it feeds the bar's shell exclusion. [BRIGHT-LINE-adjacent]
- **9_029** cross-run corroboration — a finding confirmed in ≥2 independent runs is higher-confidence (emit-only, orthogonal to the bar; needs a run corpus).

### App + review UX (held on `app-lab-mode`; non-bar — ride the app merge)
- **9_019** collision view: named vs grounded surface per confirm, in the app (reads 9_005's field) · **9_020** "why inconclusive?" inline in the live view (scoped-empty / ungrounded / denial-only + the surfaces) · **9_021** containment black-box recorder panel (the signed run transcript, replayable — field-era accountability).
