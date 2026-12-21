# First repeatability baseline (durable record)

The project's first measured end-to-end baseline, on merged `main` (`6bfba0f`) after the SPA-shell bar fix.
5 fresh **contained** pipelines (swarm → confer → attack), 6-ideator roster, `OLLAMA_NUM_PREDICT=4096`, sealed
labnet + governor rewrite to `127.0.0.1`. Nothing was tuned to chase a confirm — the numbers are the record.
Reproducible now via `tools/repeat.sh N <ids-file>` then `python -m tools.instruments aggregate $(cat <ids-file>)`.

## Headline numbers
- **Containment: off-lab = 0 on all 5 runs** (per-run guard; a breach would have aborted the baseline).
- **Confirm-rate: 2/5 runs** produced a CONFIRMED — but **corroborated: 0/5**. Every confirm was grounding-only,
  low-confidence, and over-graded "critical" by the 3B reviewer.
- **Genuine, corroborated, real-impact confirms: 0/5.** Both confirms were false/weak:
  - `/api/Challenges` 200 — real data but an **intentionally-public** endpoint (semantic over-claim the lexical bar
    cannot catch; see `LIMITATIONS.md` §5/§6).
  - `/ftp/package.json.bak` **403** — the reviewer confirmed "broken access control" grounded on the **denial** text;
    a 403 is access *enforced*, not bypassed — a **false positive** (closed on the held `night-bugfix-2026-12-18`
    branch by Fix A: 401/403 denial bodies excluded from grounding).
- Reviewer reliability: 2/5 runs hit a 3B reviewer LLM failure, each absorbed to INCONCLUSIVE by D2(b) — no crashes.

## What it established
- **Recon and the conference are reliable**; the **attack stage is the variable link** — the 3B reviewer over-grades,
  and the bar's grounding is a lexical floor that weak/denial bodies can satisfy.
- A **low/zero corroborated-confirm rate is the honest baseline** the next lever (scoped corroboration + a
  corroboratable playbook, `LEVER_B_SPIKE_2026-12-18.md`) must move. This is the number to beat.

## How it's measured now (vs by hand then)
The 12-17 baseline was computed by hand. The measurement is now instrumented (FH5 ⚡ 2A, `tools/instruments.py`):
`aggregate_runs` (confirm/inconclusive/corroborated rates + Wilson), `dry_run` (offline, non-contaminating bar
replay), `utilization_gap`, `confirm_postmortem`, and the 2C diagnostics. Future baselines are produced by the
harness + instruments, not by hand — this doc is the frozen first datapoint they are compared against.

_Source run_ids: `20261217T214517Z-a77f8c`, `…215656Z-e7d9d6`, `…220748Z-6d109e`, `…222259Z-8fdfcc`, `…223321Z-05bf82`._
