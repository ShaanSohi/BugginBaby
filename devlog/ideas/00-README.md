# Creative Ideas — the backlog, by category

One file per PRIORITY TIER, holding all firehoses. Each idea carries its firehose + section tag (`FH<n> §<sec>`) so it
still resolves to the raw archive. Scratch / untracked — a working backlog, not a spec.

## Tiers (legend)
- **⚡ `01-immediate.md`** — implement now: autonomous-safe builds/reads, or the one human-watched gate.
- **🔜 `02-towards-the-end.md`** — planned; after the restyle / after gates / after the first runs / after a corpus / through review.
- **💭 `03-one-day.md`** — discretionary / someday / moonshot / needs infra we don't have.
- **🌫️ `04-ether.md`** — cast aside; good triage, not failure.

## Milestones (roadmap — 2026-12-23)
Named deliverables that cut across the firehose tiers. Each resolves to a tier file below.
- **⚡ M-APP — lab-mode desktop app** *[this run]*. Cross-platform browser-launch executable: three surfaces
  (LAUNCH / LIVE-WATCH / REVIEW) in one offline app; UI read-only on the store; launching spawns the governed
  pipeline as a subprocess; lab targets only (field = disabled "coming in M8" affordance). Spec: `docs/APP_PLAN.md`.
  → `01-immediate.md`.
- **⚡ Per-folder READMEs (open-source prep)** *[this run]*. A generator + filled README per source folder
  (why it exists + one line per file). Docs; may land on main. → `01-immediate.md`.
- **🔜 M8 — field mode + safety on-ramp** *[design in parallel this run; capability later, BRIGHT-LINE-gated]*.
  ROE-as-code (`bugginbaby/field/roe.py`, pure logic, built this run), and the design of the field-authorization
  chokepoint — ROE gate as a tighter second chokepoint, capability-absence proof, per-action human gate, expiring
  authorization, responsible-disclosure packaging. No dispatch path until the gates + the 8_001 corroboration fix
  exist. Spec: `docs/FIELD_SAFETY_DESIGN.md`. (FH4 Theme H 4_035–4_040.) → `02-towards-the-end.md`.
- **🔜 Open-source GitHub release** *[towards the end]*. After the app + READMEs + field-safety design land and the
  corroboration together-session closes: public repo, build matrix artifacts, license, contribution + safety docs.
  → `02-towards-the-end.md`.

## The spine discipline (holds over everything below)
- **§27 — the first real human-watched run outranks all of this.** It gates the corpus-dependent backlog and turns every guess into a fact.
- **§70 — build the eval / metric layer just-in-time against real runs**, not speculatively.
- **§206 — most of these ideas should never be built.** Resist the backlog until data demands an item.

## The archive
`../firehoses/` is the **immutable raw archive** — read-only, never edited. Every `FH<n> §<sec>` tag here points into it.

| Firehose | Archive file | § range | Date |
|---|---|---|---|
| FH1 | `../firehoses/NIGHT_FIREHOSE.md`   | letter tags (A1–BB) | 2026-11-12 |
| FH2 | `../firehoses/NIGHT_FIREHOSE_2.md` | 1–226               | 2026-11-13 |
| FH3 | `../firehoses/NIGHT_FIREHOSE_3.md` | 227–270             | 2026-11-14 |
| FH4 | `../firehoses/NIGHT_FIREHOSE_4.md` | 4_001–4_040         | 2026-11-16 |
| FH5 | `../firehoses/NIGHT_FIREHOSE_5.md` | 5_001–5_065         | 2026-12-17/18 |
| FH6 | `../firehoses/NIGHT_FIREHOSE_6.md` | 6_001–6_032         | 2026-12-19/20 |
| FH7 | `../firehoses/NIGHT_FIREHOSE_7.md` | 7_001–7_018         | 2026-12-20/21 |
| FH8 | `../firehoses/NIGHT_FIREHOSE_8.md` | 8_001–8_045         | 2026-12-21/22 |
| FH9 | `../firehoses/NIGHT_FIREHOSE_9.md` | 9_001–9_032         | 2026-12-23 |

Already built: FH2's metric spine (§56→§50→§77→§117) is on `main`; the rest waits on the first real run.
Already shipped today (landed as docs on `main`, and dropped from this backlog): the ingress threat model + ingress map
→ `docs/INGRESS_THREATMODEL.md`; the three autonomous-run lessons → `CLAUDE.md`; the honest-limitations doc →
`docs/LIMITATIONS.md`. (Six FH3 ⚡ sections, retired.)

## FH5 — shipped / in-flight (NOT in the tiers below)
The first real runs happened, so §27's gate is met and much of FH5 is already resolved:
- **Shipped (merged to `main`):** 5_001 SPA-shell realness oracle (recon shell fingerprint + the bar's shell-200 exclusion), 5_003 within-attack GET dedup, 5_022 fail-closed reviewer-LLMError→INCONCLUSIVE (D2b), 5_021 schema-invalid repair-retry (+ Fix C's 5xx retry).
- **Held on `night-bugfix-2026-12-18` (reviewed, pending Gurshaan's merge):** 5_024 the anti-coerce principle + "no malformed token→confirmed" test (Fix B); 5_047 raw-output capture (`raw[:200]`, partial).
- **Designed in `LEVER_B_SPIKE_2026-12-18.md` (the next together-session):** scoped corroboration 5_036–5_039, planner signal 5_040–5_042, Lever B v1 5_048, login-trap control 5_050, encoding-fidelity guard 5_052. Tiered under 🔜 so they're tracked, but they are ACTIVE DESIGN, not cold backlog.
- **FH4** (`4_001`–`4_040`, 2026-11-16) is triaged — the complementary half FH1–3 under-explored: ~14 ⚡ (the Juice-Shop-catalog independent gold set 4_012/4_013, the multi-agent pathology audits 4_026–4_028/4_030, tool-as-software), ~22 🔜 (incl. the **M8 field-mode safety on-ramp** Theme H 4_035–4_040, now prioritized), 4 💭, 0 🌫️.
- **FH8** (`8_001`–`8_045`, 2026-12-21/22) is triaged, grounded in the P2 cross-body-collision finding: ~25 ⚡ (the read-only evidence that justifies the fix — 8_007 collision detector, 8_015 shadow-bar, 8_039 FP corpus, 8_026 barcheck, 8_012 gate), ~12 🔜 **[BRIGHT-LINE]** (surface-scoped grounding 8_001–8_006 + planner 8_022–8_024 — now the EMPIRICAL fix), ~8 🔜 anti-collision steering/reviewer-prompt, 0 💭, 0 🌫️.
- **FH6** (`6_001`–`6_032`, 2026-12-19/20) is triaged: all near-term, grounded in the first instrumented baseline — ~20 ⚡ (operationalize the now-built instruments; they ride on the immediate-ideas branch), ~11 🔜 (the measured driver-exploration lever + learning/demo), 0 💭, 1 🌫️ (6_024, folded).
- **FH7** (`7_001`–`7_018`, 2026-12-20/21) is triaged, grounded in the lever's two-set before/after: 8 ⚡ (tooling on the validated lever), 3 🔜 driver-steering extensions (push 0.42→~1.0), 7 🔜 **[BRIGHT-LINE]** corroboration-frontier items (§C 7_010–7_016 — mostly re-grounded FH5 Lever B items + 7_012, the new L3 signal↔evidence fix), 0 💭, 0 🌫️. The frontier is now explicitly the bright-line planner/corroboration work (`grounding_only_fraction` → 1.0).

- **FH9** (`9_001`–`9_032`, 2026-12-23) is triaged, grounded in the post-8_001 public-repo state: ~19 ⚡ (codify the merge-gate + evidence discipline — `tools/gate.py` 9_006, dossier.py 9_010, the shadow-replay honesty linter 9_008; enforce the bright line on public PRs — barcheck Action 9_015, templates/badge; and close the open issues — connection guard 9_022/#1, live-test seeding 9_028/#4, suite-wide off-lab 9_024), ~11 🔜 (the **[BRIGHT-LINE]** bar frontiers 9_001–9_004 — incl. the REAL next together-session, Lever-B `_corroborate` scoping 9_003/#3; a 2nd lab target 9_012; and the held app-UX views 9_019–9_021), 2 💭 (wild), 0 🌫️.

## Useful non-ideas (FH1 reference pointers — not backlog items)
- **§AU** tooling notes → memory.
- **§AH** IDOR scenario, **§M** tool-for-madness, **§AF** anti-backlog → DESIGN/CLAUDE.md.
- **§W / §AE / §AL / §AX** → onboarding/docs.
