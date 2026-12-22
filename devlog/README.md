# devlog — the open development record

BugginBaby was built in the open with an unusual, deliberately-transparent process. This folder is the raw
record of that process: the narrative, the nightly reports, the idea "firehoses", and the triaged backlog.
It is **development history, not product documentation** — for how to use the tool, start at the top-level
[`README.md`](../README.md) and [`DESIGN.md`](../DESIGN.md).

## How this project was built

- **Architect + builder.** A human architect (Gurshaan Sohi) set direction and reviewed every change; an AI
  builder (Claude) did the implementation, test-first, on held branches. The reports here are the builder's
  self-reports and the architect's review notes.
- **The bright line.** The containment + confirm-bar code (the governor, `LabClient`, the verdict/confirm-bar
  functions) is change-controlled — never edited autonomously, always human-reviewed. You'll see this
  discipline enforced throughout the log, and in [`CONTRIBUTING.md`](../CONTRIBUTING.md).
- **Firehose → triage.** Ideas were generated in bulk ("firehoses"), then triaged into tiers and built only
  when real data demanded them. Most ideas were deliberately never built.
- **Containment first.** Every pipeline run was contained to a sealed lab (off-lab request count must be 0);
  the structural safeguards (`tests/test_labclient.py`) fail the build if any module but `LabClient` can reach
  the network.

## Layout

- [`reference/`](reference/) — `CHAT_REFERENCE.md`, the running design-rationale narrative (the "why" behind
  the decisions).
- [`reports/`](reports/) — dated builder/architect reports (morning reports, night logs, forensics, spikes,
  baselines) in chronological family order.
- [`firehoses/`](firehoses/) — the immutable raw idea archive (FH1–FH8). Never edited; the backlog's tags
  point back into it.
- [`ideas/`](ideas/) — the triaged backlog by priority tier (⚡ immediate → 🌫️ cast-aside).

## A note on reading it

These are working documents: candid, detailed, and occasionally superseded by later entries. Where a report
and a later one disagree, the later one and the committed code win. Curated, current docs live outside
`devlog/` (the top-level README, `DESIGN.md`, `docs/`, and the per-folder READMEs).
