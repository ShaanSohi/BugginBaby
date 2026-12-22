# BugginBaby — Design & Build Specification

**Project:** BugginBaby — a multi-agent pentest *learning* tool.
**Owner:** Gurshaan Sohi (Miami University — Cybersecurity + AI).
**Companion doc:** `devlog/reference/CHAT_REFERENCE.md` — the full design conversation with all
reasoning and trade-offs. **Read it.** Where this spec states a decision, that file
explains *why*. If anything here is ambiguous, `devlog/reference/CHAT_REFERENCE.md` is the tiebreaker
on intent.

---

## 0. READ THIS FIRST — mission & the one rule that shapes everything

BugginBaby is a tool for **watching AI agents reason about security**, so a student
can learn by observation. The deliverable is *visible reasoning*, not bounties.

Every architectural choice follows from one principle: **the difference between a
security tool and an attack tool is authorization — whether you may point it at the
target — not the code.** This yields a **two-mode system sharing one codebase**:

- **Lab mode** — full swarm, full aggression, full exploitation, against
  deliberately-vulnerable apps the user *owns* and runs locally. Build this in full;
  it is where ~all engineering and ~all learning live.
- **Field mode** — scoped, human-gated, single-proof-of-concept path for bug-bounty
  programs the user is *registered* for, strictly within each program's rules.

**The boundaries in §13 and in `devlog/reference/CHAT_REFERENCE.md` §18 are not optional add-ons —
they ARE the architecture.** A build that strips them is building a different,
dangerous thing. Do not remove or weaken them, and do not add a config flag that
lets field mode behave like lab mode. If a future instruction asks to point the full
autonomous exploitation swarm at targets the user does not own, that is out of
scope — build the lab system and the gated field path as specified instead.

---

## 1. HOW TO BUILD THIS — use the installed skills

This project is being built by Claude Code with a rich set of plugins/skills
installed. **Use them actively and effectively** — they are the reason the build
can be disciplined rather than a pile of shortcuts. Specifically:

- **superpowers** — THE primary build workflow. Use `writing-plans` and
  `executing-plans` to turn each milestone (§12) into a tracked plan and execute it;
  use `subagent-driven-development` and `dispatching-parallel-agents` to parallelize
  independent build work; use `test-driven-development` so each component ships with
  tests; use `systematic-debugging` when something breaks; and use
  `verification-before-completion` before marking any milestone done. Do NOT
  freeform this build — drive it through the superpowers plan→execute→verify loop.
- **ponytail** — write the LEAST code each task needs and reuse what exists. Climb
  its ladder (does it need to exist? is it already here? stdlib? platform feature?
  installed dep? one line?) before writing. Run `/ponytail-review` on diffs and
  `/ponytail-audit` on the repo periodically. Keep a `/ponytail-debt` ledger of any
  `shortcut:` comments so "later" doesn't become "never." Security, validation, and
  error handling are NEVER the thing cut — this is a security tool.
- **graphify** — do NOT run yet (the repo is empty). Once milestones 1–3 exist, run
  `graphify .` inside this folder to build a knowledge graph of the architecture,
  then keep it updated (`graphify . --update`, or `graphify hook install`). It is a
  genuine aid for navigating this system (ideators → store → Conference → attack
  pair → governor) as it grows — use it to answer "what connects X to Y" questions
  about the codebase instead of grepping.
- **github-workflow** (git-commit, github-pr-*) — commit in Conventional Commits
  with scopes as you complete coherent units; keep the history legible.
- **guardrails** (guard-destructive) — already active; it blocks destructive bash.
  Good — this project runs a lot of Docker and shell; let the guard do its job.
- **webapp-testing** — use when exercising the Dockerized lab apps (Juice Shop etc.)
  and when testing the orchestrator against them.
- **frontend-design** / **canvas-design** — use for the review UI (§10), the
  after-action dashboard that is the primary human surface.
- **mcp-builder** — if/when the orchestrator should expose tools over MCP.
- **skill-creator** — after the design settles, author 2–3 PROJECT-SPECIFIC skills
  that encode BugginBaby's own conventions (far higher value than generic plugins):
  (a) a **vuln-class reasoning** skill (the 9 classes + what each ideator looks for),
  (b) an **ROE-schema** skill (the structured ROE format + merge-to-stricter rule),
  (c) a **findings-report format** skill (the structured-Markdown + YAML house style).
- **document-skills** (docx/pdf/pptx/xlsx) — only if exporting the Markdown findings
  into a shareable report is wanted later.

General posture: Gurshaan explicitly does **not** want to do software engineering —
he wants to configure and observe. So: you do the heavy lifting, keep him in the
decide-and-watch seat, explain what you built in technical terms, and lean on the
framework (LangGraph for the ideator; the stdlib's `asyncio` for orchestration —
see §3) and these skills rather than hand-rolling plumbing.

---

## 2. ARCHITECTURE OVERVIEW

Pipeline (one run):

```
            ┌─────────────── GOVERNOR (target → lab | field | REFUSE) ───────────────┐
            │                                                                          │
   ┌────────┴─────────┐     ┌──────────────┐     ┌───────────────┐     ┌──────────────┴───┐
   │ INDEPENDENT      │     │ STORE        │     │ CONFERENCE     │     │ ATTACK PAIR       │
   │ IDEATORS (~15)   │────▶│ SQLite +     │────▶│ fresh panel,   │────▶│ lab executor OR   │
   │ {vuln×persona}   │     │ MD mirror,   │     │ deliberative,  │     │ field executor    │
   │ recon+hypothesis │     │ event stream │     │ ranked plans   │     │ (governor-chosen) │
   │ NO execution     │     │ (replayable) │     │ likelihood×imp │     │ ONLY place traffic│
   └──────────────────┘     └──────┬───────┘     └───────┬────────┘     │ exploits a target │
          ▲ adaptive pool          │                     │               └───────────────────┘
          │ (min 2, max 6)         │                     │ weak pile → FLAG human → DEEPEN
          │                        ▼                     ▼
          │                 KNOWLEDGE BASE (tag-based retrieval, human-curated)
          │                        │
          └──────── retrieval (read-only context; NOT an auto-compounding loop)
                                   │
                            REPORTING (structured MD: per-finding, run summary, run analysis)
                                   │
                            REVIEW UI (FastAPI + web; primary surface; replay; live TUI secondary)
```

Core property: **ideators read but do not attack**, so there is exactly ONE place
traffic hits a target with intent to exploit (the attack pair). The governor is a
single chokepoint, not a concern smeared across the swarm.

---

## 3. RUNTIME, MODELS, STACK

- **Language:** Python. (Not Rust/lower-level — the system is I/O- and
  inference-bound, not CPU-bound; a faster language optimizes the ~1% that is
  already free.)
- **Agent framework:** **LangGraph for the single ideator** (`ideator.py` is a
  `StateGraph`: observe→hypothesize→record), plugging into local Ollama. The
  orchestration layers above it — the M3 concurrency pool (`pool.py`) and the M4
  **Conference** (`conference.py`) — are **plain `asyncio`**: a bounded task pool and
  an append-only round loop, not LangGraph subgraphs. *Why (deviation blessed
  2026-11-05): they need concurrency and a simple bounded loop, not a checkpointed
  state machine — plain async is less plumbing and one fewer heavy dependency, which
  serves the minimal-plumbing goal better than forcing them into a graph. The
  per-agent-role model-backend seam below is unaffected.*
- **Models via Ollama (local):** `qwen2.5-coder:7b` (code/security reasoning) and
  `llama3.1:8b` (general). **Model backend MUST be a swappable per-agent-role
  config** from day one, so local↔(optional future API) is a one-line change per
  role, never a rewrite. Expect slow inference — accepted (free + self-contained).
- **UI:** FastAPI + simple frontend; live over WebSocket/SSE.
- **Containers:** Docker + Docker Compose for the lab.
- **Store:** SQLite (`aiosqlite`) + Markdown mirror. Resource signal: `psutil`.
  Reports: `pydantic` + `python-frontmatter`. Agents hit apps / research tool:
  `httpx` + `beautifulsoup4`. TUI: `rich`.

### MODEL-BACKEND ABSTRACTION — the swap seam (REQUIRED, build from day one)

The design is local-first today (Ollama, free, self-contained), but Gurshaan intends
to upgrade hardware and may later swap to a larger/better local model — e.g. a future
open-weight release, IF it ships under a usable self-host license AND fits the
hardware. Build so that swap is **config-only**, never a refactor. Requirements:

- **Central role→model config.** Every agent asks ONE config "what model do I use?"
  keyed by ROLE (ideator, clusterer, prioritizer, planner, lead, attack-pair), mapping
  role → {backend, model, params}. Swapping a role to another model = editing ONE
  config entry. No agent code may hardcode a model name — no `qwen2.5-coder:7b` or
  `llama3.1:8b` literal scattered through the codebase.
- **Provider-agnostic interface.** Agents call a thin provider interface, not
  Ollama-specific calls. A different local model via Ollama drops in behind the same
  interface with zero agent changes. The likely future options are OpenAI-compatible
  (and Ollama itself exposes an OpenAI-compatible endpoint), so shape the interface so
  a new backend is a small adapter, not a rewrite.
- **Per-role, not global.** Switching is per-role on purpose. On better hardware,
  Gurshaan may run a heavier model ONLY on the reasoning-heavy roles
  (prioritizer / lead / planner) while the ~15 ideators stay on a lighter, faster
  model. The config MUST allow mixing models by role freely.
- **Portable prompts.** Keep agent prompts from depending on one model's formatting
  quirks, so a swap doesn't silently degrade reasoning. Prefer structured-output /
  tool-use contracts enforced by the provider interface over model-specific prompt
  hacks.

**Do NOT assume any specific future model.** "Swap to whatever is best when the time
comes" is the goal, not any one model. Reality checks worth encoding: (a) very large
frontier open-weight models, even quantized, far exceed a 4GB-VRAM / 32GB-RAM laptop
— a realistic local swap target is a distilled/smaller variant, or the dedicated lab
device below; (b) some such releases strip security-relevant training data, which
could REDUCE vuln-reasoning quality — another reason the seam targets "best available
for this task," not a named model.

### PORTABILITY / DEDICATED LAB DEVICE (build relocatable)

Gurshaan may migrate this from the laptop to a **dedicated lab device** if initial
testing proves successful. Build so relocation is painless:

- **No hardcoded absolute paths or host assumptions.** Use config / env (`.env` via
  `python-dotenv`, already installed) for: the Ollama host URL, the lab subnet, model
  selections, the DB path, ports, and any directory. Nothing host-specific baked into
  code.
- **The whole lab is `docker compose up`-reproducible** on any machine, and the
  orchestrator runs from `.venv` + `requirements.txt` on any machine. Moving to a new
  box should be: copy the folder, recreate the venv, `docker compose up`,
  `ollama pull` the chosen models, go.
- **Concurrency/pool limits come from config, not constants.** Floor=2 / ceiling=6
  (§5) are LAPTOP-tuned. On a dedicated device with more cores/VRAM, the ceiling and
  real concurrency should be raised by editing config — so make min/max and resource
  targets config values, not literals. A bigger box is also where running more of the
  ~15 ideators truly in parallel (fewer batches) becomes feasible.
- **Model selections per role are config** (see the swap seam above), so a more
  capable device can run heavier models on some or all roles with no code changes.


### ORCHESTRATOR ↔ OLLAMA WIRING (locked default)
Containers can't reach Ollama on `localhost` by default. **DEFAULT: run the
orchestrator NATIVELY on the host** (in `.venv`): it reaches Ollama via `localhost`
and lab apps via published ports; the governor/allowlist is the boundary. (Alt, only
if full network-sealing is wanted: orchestrator in a container with
`OLLAMA_HOST=0.0.0.0` reaching `host.docker.internal:11434`.) Pick the host-native
default unless there's a concrete reason not to.

---

## 4. INDEPENDENT IDEATORS

- **Cycle:** receive {target, assigned vuln_class, persona, ROE} → observe app
  (crawl endpoints, read responses, note stack) → form a hypothesis → write a
  structured report {hypothesis, reasoning, suggested_test, confidence, vuln_class,
  persona} → hand up. **No execution.**
- **Identity:** a `{vuln_class, persona}` 2-tuple; persona = a system-prompt flavor
  over the vuln-class task.
- **Explainability (REQUIRED):** every ideator emits its *reasoning* as a
  first-class field — why this hypothesis, what it observed, why it's suspicious.
  This is the learning payload, not a nice-to-have.

### The matrix (9 × 7)
**Vuln classes:** (1) broken access control (2) injection (3) auth/session
(4) SSRF (5) XSS/client-side (6) security misconfiguration (7) business-logic abuse
(8) file/path-traversal/upload (9) sensitive-data-exposure/crypto.
**Personas:** (1) insider (2) follow-the-money (3) brute-force-assumptions
(4) naive-developer-mirror (5) recon-maximalist (6) chaos/fuzzer
(7) social-engineer-mindset.
Draw ~15 independents as specific pairings from this space — aim for coverage plus
interesting contrasts (same vuln class, different personas, to show divergent
reasoning). The exact pairings are a build choice; make them configurable.

---

## 5. ADAPTIVE CONCURRENCY POOL

- Bounded adaptive pool. **Floor = 2, ceiling = 6** agents concurrent. Ceiling is a
  HARD cap independent of resources (protects attention/coherence, since mostly-
  waiting agents look "idle" to a resource monitor and would over-spawn).
- Scaling signal: **BOTH** resource monitoring (CPU/RAM/VRAM, aggressive — target
  ~100% is fine) **AND** throughput/latency (fine-tuning beneath the resource cap).
- **Never pause a running agent** by default; throttle by spawn rate, let agents
  finish. Only "if really extreme," pause **between steps** (coarse).
- Every few seconds, decide add-another vs hold. ~15 independents at max-6 → ~3
  batches; this reads well when watching.

---

## 6. STORE

- **SQLite** (queryable — the Conference needs to cluster by hypothesis, filter by
  confidence, diff runs) **+ a Markdown lab-notebook mirror** (human-browsable).
- **Cumulative per-target**, appended per run, **run-tagged** for diffing.
- Prior findings surface to later runs as **read-only retrieval context** so agents
  don't re-derive. **This is retrieval, NOT learning** — local weights are frozen;
  what accumulates is a database. The one who gets smarter over runs is Gurshaan via
  the notebook. **Do NOT build an auto-compounding loop** that auto-escalates each
  run harder than the last — even for the lab, build feedback as *visible retrieval
  the agents reference*, not autonomous auto-attack. (See §13 boundary 5.)
- **Everything is persisted as a structured event stream** so the review UI can
  **replay a run** (scrub time, watch consensus form, see a bug get confirmed).

---

## 7. THE CONFERENCE (deliberative team)

- **Fresh dedicated panel** (NOT the ideators reconvening): Clusterer → 2–3
  Prioritizers (different leanings) → Planner → Lead. ~4–6 roles; fits the max-6
  ceiling; neutral (no self-advocacy bias).
- **Clusterer** dedupes and merges cross-persona duplicates into single findings and
  **boosts confidence on cross-persona convergence** (agreement = signal).
- **Ranking = likelihood × impact ONLY.** "Learning value" is a SEPARATE tag for the
  UI to filter/sort on — it is NOT a term in the priority score.
- **Deliberation = append-only shared transcript, round-by-round** (post → read →
  revise). The transcript is a replayable learning artifact; every role emits *why*.
- **Consensus** = ranked **top-3 identical two consecutive rounds** → stop.
- **Cap = 10 rounds.** On cap without consensus → **Lead decides.** Oscillation is
  allowed to burn rounds until the cap (no extra stall-detection).
- **Weak pile:** keep the **top 3**, then **FLAG to the human BEFORE pivoting**
  ("weak — want to go deeper on X?"). On human approval, pivot = **DEEPEN** (tell
  ideators to go deeper on promising-but-inconclusive areas, not a fresh wide wave).
  The human is the hinge on every pivot; the system never silently spins.
- **Planner** output includes, per chosen plan, the **attack-pair execution
  structure** (how the pair should divide labor for THIS plan — see §8).

---

## 8. THE ATTACK PAIR — two executors (CRITICAL)

The only stage that hits a target with intent to exploit. The Conference's Planner
specifies the pair's division of labor **per-plan** (e.g. driver+reviewer for a
delicate IDOR; two specialists for a multi-step chain). Not hardcoded.

**TWO SEPARATE EXECUTORS — this is a hard architectural requirement:**

- **Lab executor** (own targets only, selected by governor for `labnet`):
  **full exploitation** — dump the DB, escalate, pivot, go as far as it can. Safe
  because the user owns the box. Full-speed (user studies throughput; reads
  logs/reports after).
- **Field executor** (registered programs only): fires **exactly one human-approved
  proof-of-concept request, then hard-stops. Escalation/ransack logic is ABSENT and
  unreachable on this path.** Not "same engine, 'prove-and-stop' flag" — the
  capability is *not present*. External targets can ONLY ever get this executor.

Safety is **capability-absence, not a config value promising to behave.** Implement
as two executor classes sharing an interface; the governor instantiates the correct
one by target. Field = inherently throttled/serialized by single-PoC + ROE limits.

**Telemetry (REQUIRED):** instrument both executors with per-request latency,
requests/sec, time-to-first-finding, and bottleneck attribution (inference vs
network vs target). Produces a performance dataset per run (Gurshaan's speed interest).

---

## 9. THE GOVERNOR + LAB (the chokepoint)

**Three-tier governor, default-deny:**
1. **Lab allowlist** (the lab's Docker subnet) → **lab executor**, full send.
2. **Registered & scoped field program** → **field executor**, human gate, throttle;
   field executor refuses anything outside the program's scope.
3. **Everything else → REFUSE ENTIRELY** (not even field mode). Unknown target →
   the system does **nothing**. Fail-safe, not fail-open.

**Lab environment:** a **Docker Compose private bridge network** (`labnet`, e.g.
`172.30.0.0/24`), isolated from the real LAN. Vulnerable apps as services with their
own addresses. **Allowlist matches on the subnet** (unambiguous; no hostname
spoofing; no localhost ambiguity). Belt-and-suspenders: governor allowlist AND
Docker network isolation enforce the boundary from two layers.

**Field networking:** the lab executor is sealed on `labnet` (no route out — can't
reach the internet even if it tried); the field executor needs outbound internet. So
the two run in **different network contexts**, reinforcing separation. **Field mode
is a separate, deliberately-launched run — NEVER co-resident with a running lab
swarm.** A lab run can't escape to the internet; a field run never loads the full
executor.

(Operational note: Gurshaan's physical cyberlab has strict egress routing — a
real-world mirror of sealed-labnet. Internet-needing steps (model/docker pulls, the
KB research tool) are deliberate and may need a less-restricted connection; pentest
runs are fully local and egress-independent.)

**First lab app:** Juice Shop (`bkimminich/juice-shop`, already pulled). Add DVWA and
WebGoat to the Compose file later.

---

## 10. THE REVIEW UI (explainability instrument)

- **Both** a live TUI cockpit AND a local web dashboard; **review-after is PRIMARY**,
  live view is **best-effort**.
- **Core purpose:** explainability. Gurshaan wants to learn *why* the AI does things.
  So **every agent at every stage emits reasoning as a first-class output**; the UI's
  job is to let him read/replay that thinking.
- **Launch-and-observe:** no mid-run interjection beyond the designed gates
  (pivot-flags, field approval). A window, not a console.
- **Adaptive UI throttling (REQUIRED):** the UI must NEVER slow the workers. Workers
  write an event stream regardless; the UI subscribes. Under load the UI **drops
  frames / degrades to a minimal view** rather than making an agent wait on a render.
  Display gets choppier; the pentest never gets slower. **Full fidelity is always
  persisted** — the live view is a lossy window; full detail is read after.
- **Primary (gets the design effort):** after-action review — full reasoning traces,
  **replay** the Conference, step through the attack pair's request/response log, the
  findings board (clusters, confidence, likelihood×impact, the separate
  learning-value tag), the run-level technical analysis.
- **Secondary (cheap/best-effort):** the live TUI cockpit.
- **Stack:** FastAPI + simple frontend; live over WebSocket/SSE. Use
  frontend-design/canvas-design skills.

---

## 11. KNOWLEDGE BASE (curated expertise)

- **Contents:** OWASP testing guide, PortSwigger Web Security Academy, CWE/CVE,
  published taxonomies, disclosed HackerOne reports — queryable reference.
- **Population — THREE REQUIRED PROPERTIES** (this is a research *assistant*, NOT a
  harvester): (1) **the human initiates each research run** (no cron/self-scheduling);
  (2) **output lands as inert reading material** (NOT auto-ingested); (3) **the human
  genuinely selects each addition** (volume small enough to be a real decision).
  Build: on-demand research tool → cited digest → **human-pick review queue** →
  tagged corpus. **NO standing/scheduled harvester. NO auto-ingest.** The corpus
  grows only by a human click. (See §13 boundary 4.)
- **Retrieval:** **tag-based now** (knowledge tagged by vuln class; each ideator gets
  its class's section), but **behind an abstracted retrieval interface** so a vector
  store / embeddings (RAG) drops in later with no change to agents.

---

## 12. REPORTING

Three report types, all **schema-consistent structured Markdown with YAML
front-matter**, fenced code for every request/PoC, stable section names:
1. **Per-finding report** — what/where, the reasoning that found it, PoC, impact, how
   the agents got there.
2. **Run summary** — what was tested, Conference decisions, confirmations,
   telemetry/speed.
3. **Run-level technical analysis** — patterns across agents, how personas diverged,
   Conference rationale, telemetry. (Replaces any "teaching digest.")

**Register — GLOBAL RULE: fully technical and explanatory across ALL outputs**
(reasoning traces, Conference transcript, reports, everything). **NO pedagogical
softening.** Reports must be machine-parseable because Gurshaan runs them through his
own analysis tools: consistent headers, front-matter metadata (finding ID, vuln
class, confidence, likelihood, impact, timestamps, agents involved), predictable
fields.

---

## 13. BUILD ORDER (drive via superpowers plan→execute→verify)

Each milestone is a thing that runs. No time pressure — build each **properly**
(real structure, error handling, telemetry from the start; "no time pressure" = "no
technical debt"). Use `writing-plans` → `executing-plans` →
`verification-before-completion` per milestone, `ponytail` throughout.

1. **Skeleton + governor + lab** — scaffold; Compose lab with ONE app (Juice Shop) on
   `labnet`; the governor/allowlist. Nothing attacks. *Verify:* lab comes up;
   governor tags target as lab-mode; unknown target → refuse.
2. **One ideator, end to end** — a single `{vuln_class, persona}` agent recons Juice
   Shop and emits a structured report to the store, with visible reasoning.
3. **Pool + several ideators** — the adaptive pool (floor 2 / ceiling 6) across the
   matrix; reports accumulate. **(After this, run `graphify .` to map the codebase.)**
4. **The Conference** — fresh panel, round-by-round deliberation, consensus/cap/Lead,
   ranked plans, weak-pile FLAG→DEEPEN.
5. **Attack pair (lab executor)** — plans executed against Juice Shop full-send;
   confirm planted bugs end to end; telemetry captured.
6. **Review UI** — web dashboard over the event stream; replay; report views;
   adaptive throttling. *Near-term polish (presentation-only, after M6 merges):* the
   fluid-interface restyle — grabbable/scrubbable spring playhead, translucent chrome,
   typographic craft — plan in `docs/UI_RESTYLE_PLAN.md`. No data/store/safeguard change.
7. **Knowledge base + retrieval (recon evolution)** — the recon/ideator swarm evolves
   by **retrieving** from a human-curated, lab-derived tactic KB (BM25/local-embedding
   top-k injected into ideator context before the Conference), **not** by training
   weights; human promotion only, no auto-ingestion, retrieval logged. Full plan in
   `docs/RETRIEVAL_M7_PLAN.md`. Subsumes the old "tag-based retrieval + human-pick
   research assistant" — same on-demand, human-curated, non-harvesting shape (boundary 4/5).
8. **Field mode — LAST, deliberately** — field executor (single-PoC, no escalation),
   the three-tier governor's field path, ROE structured file + two-source
   merge-to-stricter + empty-intersection-stops + no-ROE-found-refuses, human gate.
   Sits on the proven lab base. **Unchanged — the field executor remains a structurally
   inert refusing stub until this milestone.**

**Cross-cutting tooling (not a pipeline stage): calibration trainer.** Rides on top of
the proven pipeline after M5 (which produces lab-ground-truth labels) and M6 (which makes
them readable). Calibrates the **judge/adjudication roles only** (falsifier, prioritizers,
likelihood clamp, verdict adjudicator); **never** weight-trains any generation model
(ideator swarm, attack driver) — that is a portable offensive artifact and stays out of
scope. Human-promoted, held-out-eval-gated, false-CONFIRMED-rate must not rise. Full plan
in `docs/TRAINER_PLAN.md`. (Editing `_BANDS`/`adjudicate` is a safeguard change → STOP for
approval; it is not part of routine calibration.)

Later: add DVWA + WebGoat to Compose; author the 3 project-specific skills via
skill-creator.

---

## 14. THE BOUNDARIES (do not remove — they ARE the design)

1. **Full capability vs the lab; disciplined capability vs real targets.** Lab (owned,
   sealed on `labnet`): full swarm, full exploitation, full speed. Real registered
   programs: scoped, human-gated, single-PoC, no-escalation-logic-present executor.
2. **Default-deny on unknown targets** — unknown → do nothing.
3. **Dual executors are structurally separate** — the field path does not *contain*
   escalation/ransack logic; safety = capability-absence, not a flag; external targets
   can only ever get the field executor.
4. **KB research tool is an on-demand human-pick assistant** — never a standing
   autonomous harvester, never auto-ingest.
5. **No self-improving offensive loop** — accumulated findings inform via visible
   retrieval only; they never autonomously compound into harder automated attacks.
6. **ROE is code-enforced, two-source, merge-to-stricter** — empty intersection
   STOPS (show diff, human resolves); no-ROE-found REFUSES.

The learning goal is fully served by all of the above. Nothing worth learning from
requires crossing any of these lines. Build the lab system in full and the gated
field path as specified.

**Calibration honesty (trainer; see §13 build-order and `docs/TRAINER_PLAN.md`).** The lab "outcome" every
calibration number is scored against is the attack pair's own *adjudication* of its run, not absolute reality — so
ECE/Brier, the false-CONFIRMED gate and recall all inherit that uncertainty; the trainer only *measures* and
proposes a candidate, a human promotes it, and editing any judge/band/floor stays a §14 safeguard change.

---
*Build spec ends. Narrative/rationale: `devlog/reference/CHAT_REFERENCE.md`.*
