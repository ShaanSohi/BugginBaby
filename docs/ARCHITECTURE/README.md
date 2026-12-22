# Architecture — module dependency graph

The `bugginbaby` package's module dependency graph, generated from the code with
[graphify](https://github.com/safishamsi/graphify) (AST extraction, directed). **597 nodes · 1218 edges ·
21 communities · no import cycles** (90% of edges directly extracted, 10% inferred).

The diagram below is the **module-level** view — directed edges are "module A references module B", labelled
with how many call/import edges connect them (≥2 shown for legibility). It is derived from graphify's own
`graph.json`; the full function-level report is in [`GRAPH_REPORT.md`](GRAPH_REPORT.md).

```mermaid
flowchart LR
  __main__["__main__"]
  conference["conference"]
  config["config"]
  executor["executor"]
  governor["governor"]
  ideator["ideator"]
  lab["lab"]
  lab_executor["lab_executor"]
  labclient["labclient"]
  llm["llm"]
  models["models"]
  pool["pool"]
  recon["recon"]
  resources["resources"]
  review["review"]
  store["store"]
  trainer["trainer"]
  verdict["verdict"]
  __main__ -->|8| store
  executor -->|8| conference
  ideator -->|7| labclient
  lab_executor -->|6| conference
  lab_executor -->|5| labclient
  ideator -->|5| recon
  ideator -->|5| llm
  ideator -->|5| store
  recon -->|4| labclient
  trainer -->|4| review
  labclient -->|3| governor
  lab_executor -->|3| executor
  pool -->|3| resources
  ideator -->|3| pool
  lab_executor -->|3| verdict
  pool -->|2| llm
  governor -->|2| config
  governor -->|2| lab
  ideator -->|2| resources
  labclient -->|2| lab
  llm -->|2| models
  __main__ -->|2| governor
  pool -->|2| ideator
  lab_executor -->|2| store
  executor -->|2| governor
  conference -->|2| store
  verdict -->|2| labclient
  ideator -->|2| governor
  __main__ -->|2| conference
  __main__ -->|2| labclient
```

## How to read it (the safety-relevant edges)

- **`labclient → governor`** — the single egress chokepoint **re-runs the governor on every call** (it never
  caches a decision). This is the edge the containment model rests on.
- **`governor → config`, `governor → lab`** — the governor decides LAB/REFUSE from config (`LAB_SUBNET`) and
  live Docker state only.
- **`ideator → labclient`, `recon → labclient`, `lab_executor → labclient`, `verdict → labclient`** — every
  module that reaches the target does so **through `LabClient`**, never directly. A structural test
  (`tests/test_labclient.py`) fails the build if any other module imports networking.
- **`__main__ → {store, governor, conference, labclient}`** — the CLI wires the governed pipeline together.
- **`trainer → review`** — the offline calibration trainer reuses the **read-only** `review` data layer to
  read persisted runs (it has no target-reaching capability).

## Core abstractions (graphify "god nodes" — most connected)

`Store` (25) · `ReviewData` (21) · `run_swarm()` (17) · `LabClient` (16) · `Refused` (14) · `_confer()` (13)
· `RankedItem` / `Plan` / `deliberate()` (12). The store and the LabClient chokepoint are, correctly, the
most connected nodes.

## Regenerating

```bash
graphify bugginbaby --directed --svg          # full graph.json + GRAPH_REPORT.md (+ SVG if matplotlib is installed)
```

This artifact was produced with graphify's **AST** extraction (deterministic, no LLM, no API key). The raw
`graph.json` / `graph.graphml` live under the git-ignored `graphify-out/` (regenerate as above). A raster
**SVG** needs `matplotlib` (not installed in this environment), so the committed visual is the Mermaid diagram
above, derived from the same `graph.json` — it renders directly on GitHub.
