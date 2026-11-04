# BugginBaby — Full Design Conversation Reference

> This document captures the complete design conversation that produced BugginBaby.
> It is the **narrative companion** to `DESIGN.md`. Where `DESIGN.md` states the
> final decisions as specifications, this file records *how* each decision was
> reached and *why* — the reasoning, the trade-offs considered, and the
> boundaries that shape the architecture. When building, use `DESIGN.md` as the
> authority; use this file to understand intent when a spec seems ambiguous.
>
> Author: Gurshaan Sohi (Miami University — Cybersecurity + AI double major)
> Purpose: A multi-agent pentest **learning** tool. The goal is for Gurshaan to
> *watch AI agents reason about security* and learn by observation, not to
> autonomously earn bounties. This learning motive governs every design choice.

---

## 0. What BugginBaby Is (and Isn't)

**Is:** A system where a swarm of local-model agents reasons about vulnerabilities
against a self-hosted, deliberately-vulnerable Docker lab. The human (Gurshaan)
watches the agents think — their hypotheses, their deliberation, their attack
reasoning — as a way of learning how skilled attackers approach a target. The
value is the *visible reasoning*, not the findings.

**Isn't:** An autonomous bounty-hunting weapon. The system is explicitly **not**
designed to point a self-directing swarm at targets the user doesn't own and let
it find-and-exploit on its own. That capability is deliberately absent from the
build.

### The governing principle: authorization, not capability

Throughout the design, one line was held consistently: **the difference between a
security tool and an attack tool is not the code — it's whether you have
authorization to point it at the target.** Every design decision that touches a
real external target resolves toward: *only act where authorization is verified,
and when in doubt, do nothing.*

This produced a **two-mode architecture**:

- **Lab mode** — full swarm, full aggression, full exploitation, against
  deliberately-vulnerable apps the user runs locally. Safe because the user owns
  the target. This is where ~all the engineering and ~all the learning happens.
- **Field mode** — a disciplined, scoped, human-gated, single-proof-of-concept
  path for registered bug-bounty programs the user is actually enrolled in,
  operating strictly within each program's published rules of engagement.

The two modes share one codebase but are genuinely different executors (see §9).

---

## 1. Runtime & Hardware

**Decision:** Local-first via **Ollama**, model backend abstracted per agent role
(swappable config), with an optional hosted-API tier possible far down the line.

**Hardware (Gurshaan's laptop):**
- CPU: 12th Gen Intel Core i7-12800H (14 cores)
- RAM: ~32 GB DDR5
- GPU: NVIDIA RTX 3050 Laptop (4 GB VRAM — tight; most inference runs on CPU/RAM)
- Disk: ~150 GB free (expandable)
- Ethernet when running (note: often inside a university cyberlab with strict egress routing — see §9 networking)

**Reasoning for local-first:**
- The goal is *observation*, not peak capability. A solid local model produces
  *visible reasoning*, which is the entire learning payload. Frontier intelligence
  isn't required to demonstrate "here's an IDOR, here's why."
- Cost: 30 agents doing multi-step reasoning for hours on a paid API would be
  ruinously expensive. Local is free to run repeatedly, which is the point when
  iterating to learn.
- Self-contained: stays on the laptop, no meter anxiety, run it as much as desired.

**Models pulled:** `qwen2.5-coder:7b` (code/security reasoning) and `llama3.1:8b`
(general reasoning). Both sized for 4 GB VRAM + 32 GB RAM. Expect slow inference —
this is the accepted trade-off (free + self-contained over fast).

**On Claude Pro / Claude Code as a backend — explicitly rejected:**
- Pro subscription and the API are separate products; custom code cannot use the
  Pro login programmatically. Programmatic agent calls would require the paid API.
- Routing agent work through Claude Code to dodge API billing is against how the
  subscription is meant to be used, and CC is an interactive assistant, not a
  backend 30 agents can POST to.
- More fundamentally: the "hard thinking" role in this pipeline is the
  prioritization/planning brain. Wiring any Claude in as that component for real
  external targets is the one thing the design won't do. For the lab, local models
  are more than sufficient and the question is moot.

**On language efficiency (Rust/lower-level) — explicitly rejected:**
- The system is I/O-bound and inference-bound, NOT CPU-bound. ~99% of wall-clock
  time is spent waiting on model token generation and network round-trips. The
  orchestration glue is idle during all of it. A faster language optimizes the ~1%
  that's already free. Python is correct here; the "slowness" is free.

---

## 2. The Agent Unit (one ideator's cycle)

**Decision:** Independent ideation agents are **recon + hypothesis only — no
execution.** One agent's cycle:

1. Receives target info + its assigned focus (vuln class) + persona + the ROE.
2. Observes the app (crawls endpoints, reads responses, notes tech stack).
3. Forms a hypothesis ("this `/api/user/{id}` looks like it might leak other users").
4. Writes a structured report: hypothesis, reasoning, suggested test, confidence,
   plus its `{vuln_class, persona}` tags.
5. Hands the report up to the team layer. **Does not attack.**

**Architectural consequence (important):** Because ideators read-but-don't-attack,
there is exactly **one place** in the whole system where traffic hits the target
with intent to exploit — the attack pair (§8). Everything upstream is observation
and planning. This makes the lab/field governor a *single chokepoint* rather than
a concern smeared across 30 agents.

---

## 3. Agent Differentiation — the {vuln_class × persona} matrix

**Decision:** Independents are differentiated by a **vuln_class × persona** matrix.
Each agent is a 2-tuple `{vuln_class, persona}`. The persona is a system-prompt
flavor layered on top of the vuln-class task. ~9 classes × a selection of personas
yields the ~15 distinct independent agents.

**Reasoning:** The two axes are orthogonal and *multiply* — vuln class is *what*
you hunt, persona is *how* you think. Same vuln lane + different persona genuinely
produces different hypotheses because the persona changes where the agent looks
and what it finds suspicious. This is excellent for learning: you watch how an
"insider" vs a "follow-the-money" mind approach the *same* bug class differently.

**Downstream requirement this creates:** Two personas in the same vuln lane will
sometimes surface the same hypothesis. That convergence is a *signal*, not a bug —
if multiple independent personas flag the same thing, that's a strong finding. The
aggregation/team layer MUST cluster by hypothesis and treat cross-persona
agreement as a **confidence-boosting** signal, deduping rather than triple-logging.

---

## 4. The Menu — 9 vuln classes, 7 personas

**9 Vuln classes:**
1. Broken access control (IDOR, privilege escalation, forced browsing)
2. Injection (SQLi, command injection, NoSQLi)
3. Authentication / session (weak tokens, session fixation, credential handling)
4. SSRF / request forgery
5. XSS / client-side (reflected, stored, DOM)
6. Security misconfiguration (exposed admin, default creds, verbose errors, headers)
7. Business-logic abuse (coupon stacking, negative-quantity carts, step-skipping,
   race conditions on balances) — pure reasoning about how app rules can be bent
8. File handling / path traversal / upload (unrestricted upload, `../` traversal,
   type-check bypass, LFI)
9. Sensitive data exposure / crypto failures (secrets in responses, tokens in URLs,
   weak/missing encryption, predictable identifiers, info leakage)

**7 Personas:**
1. Insider — assumes system knowledge, abuses legitimate access and trust boundaries
2. Follow-the-money — targets payment, billing, privilege, anything with value
3. Brute-force-assumptions — distrusts every validation, tests edges relentlessly
4. Naive-developer-mirror — reasons about what a rushed/junior dev got wrong
5. Recon-maximalist — obsessive mapper; forgotten endpoints, stale features, debug routes
6. Chaos / fuzzer — pokes with unexpected input, follows the weird response not a theory
7. Social-engineer-mindset — the human workflow: password reset, account recovery,
   invite/onboarding logic, anything assuming a trusting user

The ~15 independents are drawn as specific pairings from this 9×7 space (which
exact pairings is a build-time choice; aim for coverage + interesting contrasts).

---

## 5. Concurrency — the adaptive pool

**Decision:** A **bounded, adaptive concurrency pool**, not true-concurrent, not
fixed waves.

- **Signal driving scaling:** BOTH resource monitoring (CPU/RAM/VRAM via psutil)
  AND throughput/latency. Resource ceiling is the hard cap; throughput is the
  fine-tuning signal underneath it.
- **Resource target:** Gurshaan is fine with the laptop at ~100% utilization while
  running. So the resource governor can be *aggressive* — target ~100%, don't panic
  at 80%.
- **Pausing:** Never pause a running agent by default (you can't cleanly freeze
  mid-inference). Throttle by controlling **spawn rate** and letting agents finish.
  Only "if it gets really extreme," pause **between steps** (coarse, let the current
  reasoning step finish, then hold before the next).
- **Floor (min agents):** 2 — never idle to zero.
- **Ceiling (max agents):** 6 — a hard cap independent of resources. This protects
  Gurshaan's *attention and coherence*, not his CPU. (Many tiny agents mostly
  *waiting* on slow models/network look "not busy" to a resource monitor, which
  would keep spawning more; the ceiling stops that.) 6 keeps the number of
  simultaneous reasoning traces low enough to actually follow.
- **Controller behavior:** every few seconds, check whether it can add another agent
  (resources + throughput both favorable) or should hold.

**Consequence:** ~15 independents at max-6-concurrent run in **~3 batches**. This
drains the roster in waves of 6, which reads nicely when watching.

**Note:** The ceiling is the knob to slide DOWN to ~3 when carefully reading every
trace, and UP toward the matrix size for broad coverage.

---

## 6. The Store — shared memory

**Decision:** **SQLite backbone** + a **Markdown lab-notebook mirror**.

- SQLite because the team layer's "cluster by hypothesis, treat cross-persona
  agreement as confidence" *needs* queryability (filter by class, confidence,
  compare runs over time).
- Each report ALSO written as readable structured Markdown for the human
  lab-notebook / learning side. Best of both: machine-queryable + human-browsable.

**Cumulative vs per-run:** **Cumulative per-target**, appended every run,
**run-tagged** so runs can be diffed. Prior findings surface to later runs as
**read-only context (retrieval)** so agents don't re-derive from scratch — this is
the "gets better over time" the user wants.

**CRITICAL distinction on "learning":** The local models do NOT learn across runs
(frozen weights; inference never updates them). What accumulates is a *database*
that gets fed back into agent *context* via retrieval. **The thing that gets
smarter over time is Gurshaan (the student), via the growing notebook** — not the
model. The feedback must be built as **visible retrieval the agents reference**,
NOT an autonomous compounding loop that auto-escalates each run harder than the
last. (That auto-compounding loop is the parked self-improving-offense capability —
see §11. Even against the lab, build it as retrieval, not auto-attack.)

**Replay bonus:** Because everything is persisted as a structured event stream, the
review UI can *replay a run* like a recording — scrub through time, watch the
Conference reach consensus, see the moment a bug was confirmed. Essentially free
once the event log exists; a fantastic learning surface.

---

## 7. The Team — deliberative Conference

**Decision:** A **fresh dedicated panel** (NOT the ideators reconvening), that
**genuinely deliberates**.

- **Roles (~4–6):** Clusterer (dedupe + merge cross-persona duplicates, boost
  confidence on convergence) → 2–3 Prioritizers with different leanings → Planner
  (develops top-ranked clusters into concrete attack plans) → Lead (final call).
  Fresh panel = neutral readers, no self-advocacy bias, fits the max-6 ceiling.
- **Ranking basis:** **Likelihood × impact only.** "Learning value" is explicitly
  SEPARATE — it is a tag Gurshaan can filter/sort on in the UI, NOT a term in the
  priority score. Keeping them separate means the system shows honest attacker
  prioritization, and the human decides what's worth studying.
- **Debate mechanism:** An **append-only shared transcript**, round-by-round. Round
  1 everyone posts; round 2 everyone reads round 1 and responds/revises; repeat.
  The transcript doubles as a replayable learning artifact.
- **Consensus definition:** The ranked **top-3 is identical two consecutive rounds**
  → consensus, stop.
- **Round cap:** **No more than 10 rounds.** If consensus is reached earlier, good.
  If it hits 10 without consensus, the **Lead agent decides**.
- **Oscillation:** Allowed to burn rounds until the cap (two agents flip-flopping a
  ranking is self-limited by the 10-round cap, then Lead cuts it). No extra
  stall-detection machinery — keep it simple.
- **Weak-pile handling:** Keep the **top 3** even from a weak pile. Then recognize
  it's thin and **FLAG to the human BEFORE pivoting**: surface "here's what we've
  got, it's weak, we want to go deeper on X — approve?" The human is the hinge on
  every pivot. On approval, the pivot is **DEEPEN** — tell the independents to stop
  surveying and go deeper on the one or two promising-but-inconclusive areas (as
  opposed to re-tasking a fresh wide wave). The system never silently spins.

---

## 8. The Attack Pair — the sharp end

**Decision:** Two agents execute a developed plan. This is the ONLY stage that
hits the target with intent to exploit.

- **Division of labor:** Decided **per-plan by the Conference**, based on the
  method the plan requires (e.g. driver+reviewer for a delicate IDOR, two
  specialists for a multi-step chain). Not hardcoded — the plan includes an
  execution structure.
- **How far it goes when something works — TWO EXECUTORS (critical):**
  - **Lab executor** (own targets only): **full exploitation.** Dump the database,
    escalate, pivot — go as far as it can. Safe because the user owns the box. This
    is the exciting one and where the fun/learning is.
  - **Field executor** (registered programs): fires **exactly one human-approved
    proof-of-concept request, then hard-stops. No escalation logic is present on
    this path at all.**
  - The distinction is NOT "same engine with a 'prove and stop' config flag." It's
    that the escalation/ransack code is **absent and unreachable** on the field
    path. Safety comes from the capability being *absent*, not from a config value
    promising to behave. Same observable behavior (lab = full, field = minimal),
    but structurally enforced.
  - The governor (§9) selects which executor exists based on target. External
    targets can ONLY ever get the field executor.
- **Throttle:** **Full-speed in the lab** (user owns it, wants to study throughput
  and timing; reads logs/reports after rather than watching live). Field executor
  is inherently throttled/serialized by its single-PoC nature + ROE rate limits.
- **Telemetry requirement (from Gurshaan's speed interest):** Instrument the
  executor with rich timing telemetry — per-request latency, requests/sec,
  time-to-first-finding, bottleneck attribution (model inference vs network vs
  target). Produces a genuine performance dataset per run.

---

## 9. The Governor + Lab Environment — the chokepoint

**Decision:** A **three-tier governor** with **default-deny** on anything unknown.
This is the single most important design decision in the project.

1. **Lab allowlist** → lab executor, full send. The lab is explicitly registered
   (its Docker subnet).
2. **Registered & scoped field program** → field executor, human gate, throttle.
   Real targets must be *actively registered with their scope*, and the field
   executor refuses anything outside that scope.
3. **Everything else → REFUSE ENTIRELY.** Not even field mode. An unknown target
   gets *nothing*. The system's reflex when it doesn't recognize a target is **do
   nothing** — fail-safe, not fail-open.

**Lab environment:** A **dedicated Docker Compose network**, isolated from the real
LAN.
- One `docker-compose.yml` brings up the vulnerable apps as services on a **private
  bridge network** (e.g. `labnet`, ~`172.30.0.0/24`). Juice Shop, DVWA, WebGoat
  each a container with its own address.
- The **allowlist matches on the subnet** (`172.30.0.0/24` = lab). Unambiguous, no
  hostname-spoofing worry, no "is localhost:3000 the lab?" ambiguity.
- Belt-and-suspenders: the governor's allowlist AND Docker network isolation
  enforce the boundary from two different layers.
- vs plain-localhost: a dedicated subnet is a cleaner allowlist signal and avoids
  port/other-dev-stuff ambiguity. vs a full VM: unnecessary; Docker isolation + 32
  GB is plenty, and Compose makes the lab reproducible with one command.

**Field-mode networking reality:** The lab executor is sealed on `labnet` (no route
out — it *can't* reach the internet even if it wanted to). The field executor, by
definition, needs outbound internet to reach a registered program. So the two
executors run in **genuinely different network contexts**, which reinforces the
separation. Field mode is a **separate, deliberately-launched thing** (set up a
scoped program, be present, launch on purpose) — NEVER co-resident with a running
lab swarm. A lab run can therefore never "escape" onto the internet, and a field
run never has the full executor loaded.

**(Note the cyberlab-egress angle: Gurshaan's physical room has strict routing.
This is a real-world mirror of the sealed-labnet idea. Internet-needing steps —
model pulls, docker pulls, the KB research tool — should be done deliberately,
possibly from a less-restricted connection. Actual pentest runs are fully local
and don't care about egress.)**

### ORCHESTRATOR ↔ OLLAMA WIRING — a decision to lock

Containers cannot reach Ollama on `localhost` by default (Ollama listens on
`127.0.0.1`). Two options were identified:
- **(A) Run the orchestrator NATIVELY on the host** (in the `.venv`). It reaches
  Ollama via `localhost` and the lab apps via their published ports, both for free.
  Isolation is then enforced by the governor/allowlist. **← LEAN / RECOMMENDED**
  (simpler, and the governor already enforces the boundary).
- **(B) Keep the orchestrator in a container** and set `OLLAMA_HOST=0.0.0.0` so it
  reaches Ollama via `host.docker.internal:11434`. Preserves full network-sealing
  isolation but more setup.

**DEFAULT: Option A (host-native orchestrator)** unless there's a reason to prefer
the sealed-container isolation. The governor is the primary boundary either way.

---

## 10. The UI — the explainability instrument

**Decision:** **Both** a live TUI cockpit AND a local web dashboard, with
**review-after as the PRIMARY surface** and the live view as best-effort.

- **Core insight (Gurshaan's stated reason):** "I want to learn *why* the AI does
  something, more than do it myself." This reframes the UI from a pentest console
  into an **explainability instrument**. Consequence: **every agent, at every
  stage, must emit its reasoning as a first-class output** — why this hypothesis,
  why this ranking, why the Conference moved as it did, why the attack pair tried
  *that* request next and what the response told it. The system's job isn't just to
  find bugs; it's to **narrate its own thinking** so Gurshaan can study it.
- **Mode:** Launch-and-observe. No mid-run interjection beyond the designed gates
  (pivot-flags, field approval). Not a console; a window.
- **Adaptive UI throttling (Gurshaan's instinct, correctly implemented):** The UI
  must NEVER block or slow the workers. The heavy work (inference, executor) runs
  regardless; the UI *subscribes* to an event stream the workers write anyway.
  Under load the UI **drops frames / degrades to minimal** (skips intermediate
  tokens, batches updates, falls back to just a findings counter) rather than
  making an agent wait on a render. So under pressure the display gets choppier,
  the pentest never gets slower. **Everything is persisted at full fidelity
  regardless** — the live view is a lossy window; full detail is always read from
  the logs after.
- **Primary (gets the design effort):** the after-action review UI — reading full
  reasoning traces, replaying the Conference, stepping through the attack pair's
  request/response log, the findings board (clusters, confidence, likelihood ×
  impact ranking, the separate learning-value tag), run-level technical analysis.
- **Secondary (best-effort):** the live TUI cockpit. Since review-after is primary,
  the live view can be aggressively cheap.
- **Stack:** FastAPI backend serving a simple frontend; live view over WebSocket/SSE.

---

## 11. The Knowledge Base — curated expertise

**Decision:** A curated reference library the agents retrieve from, populated by an
**on-demand research tool with a human-pick gate**, retrieved **tag-based now with
a RAG-ready foundation**.

- **Contents:** OWASP testing guide, PortSwigger Web Security Academy writeups,
  CWE/CVE descriptions, published vuln taxonomies, disclosed HackerOne reports.
  Essentially "what a student reads to learn web security," made queryable.
- **Population — the THREE PROPERTIES that keep it safe (Gurshaan fully agreed):**
  The research tool is a **research assistant, NOT a standing harvester.** It is
  acceptable ONLY because:
  1. **Gurshaan initiates each research run** (it is NOT a cron job running itself).
  2. **The output lands as inert reading material** for him (NOT auto-ingested).
  3. **He genuinely selects each addition** (small enough volume that picking is a
     real decision, not a spacebar-held rubber stamp).
  Hit those three → it's "scans better than I could, basically hand-curated, more
  efficient search." Miss them → it slides into the parked self-updating-offense
  loop. **Build:** on-demand research tool → cited digest → human-pick review queue
  → tagged corpus. Nothing auto-ingests; nothing runs unprompted; the corpus grows
  only by Gurshaan's click. **NO standing/scheduled harvester. NO auto-ingest.**
- **Retrieval:** Tag-based under the hood now (knowledge tagged by vuln class; the
  access-control agent gets the access-control section). But the retrieval
  **interface is abstracted** so a vector store / embeddings (RAG) can be dropped in
  behind the same interface later, when Gurshaan moves to a beefier machine —
  agents won't notice the swap.

---

## 12. The Reporting Pipeline — outputs

**Decision:** Three report types, all **schema-consistent structured Markdown**,
all **fully technical** in register.

- **Report types:**
  1. **Per-finding report** — one per confirmed bug: what/where, the reasoning that
     found it, the PoC, impact, and how the agents got there.
  2. **Run summary** — the whole session at a glance: what was tested, Conference
     decisions, what was confirmed, telemetry/speed stats.
  3. **Run-level technical analysis** — replaces the originally-pitched "student
     teaching digest." Aggregated run-level synthesis (patterns across agents, how
     personas diverged, Conference decision rationale, telemetry) — but **technical,
     not pedagogical.**
- **Format:** **Schema-consistent structured Markdown with YAML front-matter**,
  fenced code blocks for every request/response and PoC, stable section names
  across every report. **Reason:** Gurshaan runs the output through his OWN analysis
  tools, so reports must be *machine-parseable* — consistent headers, front-matter
  metadata (finding ID, vuln class, confidence, likelihood, impact, timestamps,
  which agents touched it), predictable fields. Not freeform prose.
- **Register — IMPORTANT global rule:** **Fully technical and explanatory across
  ALL outputs** (reasoning traces, Conference transcript, per-finding reports,
  everything). NO pedagogical softening anywhere in this project. The
  simplification happens in Gurshaan's *analysis tools*, not the source material.
  **(This is the OPPOSITE of Gurshaan's class/study-guide material, which is gentle
  and plain-language. This project = technical and raw.)**

---

## 13. Rules of Engagement (ROE) — authorization encoded

**Decision:** ROE is a **structured per-target file**, **both advisory AND
code-enforced**, built from **two sources merged to the stricter value**, with
**stop/refuse** on the two failure modes.

- **File:** Every target (lab or field) has a structured ROE (YAML/JSON) loaded
  before any agent touches it. Lab ROE: permissive (subnet, full exploitation, no
  rate limit, all classes). Field ROE: restrictive, mirrors the program's published
  rules (in-scope domains, out-of-scope paths, max request rate, allowed test
  types, human-gate requirement).
- **Advisory AND enforced:** The ROE is injected into agent prompts (so they behave,
  and so Gurshaan can watch them reason *within constraints* — itself a lesson) AND
  it is a **hard code filter at the executor** — every outbound request is validated
  against scope/rate rules before it's allowed out, regardless of what the agent
  "wanted." **Model proposes, governor disposes.** Advisory-only is never enough for
  real targets; the code is the backstop.
- **Two-source merge (field):** Gurshaan supplies an ROE AND the system
  independently derives one from the program's published policy. They merge by
  taking the **MORE RESTRICTIVE value on every field** (tightest rate limit,
  smallest scope intersection, most conservative allowed-test list). Disagreement
  resolves **inward** — can only ever shrink the permitted surface. Two independent
  derivations of the boundary; if Gurshaan forgot a restriction the model catches
  it, if the model misread the policy Gurshaan's version catches it.
  *(Gurshaan's insight: tighter scope = more powerful/legitimate pentest, because a
  finding inside tight scope is unambiguously valid, whereas sloppy wide scope is
  often just wandering out of bounds. Constraint sharpens the result.)*
- **The two failure modes — the load-bearing safety insight (Gurshaan agreed after
  understanding WHY):** The independent derivation only has value if it can OVERRIDE
  in exactly the cases where the human is wrong. So:
  - **Empty scope intersection** (user's ROE and published scope don't overlap):
    **STOP, show the diff, human resolves deliberately.** Do NOT auto-pick either
    side. The disagreement is *evidence the user misread scope*. (NOT "default to
    the user's ROE" — that would make the check do nothing in the only case it
    matters, like a smoke detector that defers to you about whether there's a fire.)
  - **No published ROE found / unverifiable:** **Field run REFUSES.** Do NOT fall
    back to the user-supplied ROE alone. "No published program policy" often means
    *no authorization to test this target at all* — bug-bounty authorization COMES
    FROM the program's existence and scope statement. A self-asserted ROE with zero
    corroboration is indistinguishable from "I typed a hostname I want to hit." This
    is precisely the default-deny case from §9.
  - **Cost to the lab: zero.** The lab's ROE is self-authorizing because Gurshaan
    owns the box (verified by the `labnet` subnet). All this strictness applies
    ONLY to field mode — only when about to touch someone else's machine.

---

## 14. The Conference Mechanics (consolidated)

Already covered in §7; restating the locked mechanics for build clarity:
- Fresh panel of ~4–6 roles (Clusterer, 2–3 Prioritizers, Planner, Lead).
- Append-only shared debate transcript, round-by-round (post → read → revise).
- Consensus = identical ranked top-3 two rounds running.
- Cap = 10 rounds; on cap without consensus, Lead decides.
- Clusters by hypothesis; cross-persona agreement = confidence boost.
- Weak pile → keep top 3 → FLAG to human → on approval, DEEPEN.

---

## 15. Tech Stack

- **Language:** Python. (Rust/lower-level explicitly rejected — I/O- and
  inference-bound, not CPU-bound. See §1.)
- **Agent framework:** **LangGraph.** It models the pipeline as a graph of agent
  nodes with state passing (which IS the ideators → Conference → attack-pair
  pipeline), has first-class support for the cyclic deliberation loop (the 10-round
  Conference is a cyclic graph), and plugs into local Ollama cleanly. Chosen BECAUSE
  Gurshaan explicitly does not want to do software engineering / build plumbing —
  the framework does the orchestration so he configures-and-observes.
  *(CrewAI = too rigid for this custom pipeline shape; AutoGen = conversation-centric
  and heavier. LangGraph fits best.)*
- **UI:** FastAPI + simple frontend; live view over WebSocket/SSE.
- **Containerization:** Docker + Docker Compose for the lab (reusable with
  Gurshaan's WASM/Docker attack-defense project).
- **Honest expectation set:** This is still a big system (15 agents, deliberative
  panel, governor, KB, dual-executor attack layer, web UI). Even framework-assisted
  and even with code generated for him, there will be irreducible configuration,
  wiring, and debugging. Gurshaan will be *running and reading* more than *writing*
  — which suits him — but it is NOT zero-touch.

---

## 16. Build Order

Optimized to get Gurshaan to a *watchable thing* fast, then layer richness. Each
milestone is a thing that runs. No time pressure was stated — so build each
milestone *properly* before moving on (real structure, real error handling,
telemetry baked in from the start). "No time pressure" = "no technical debt."

1. **Skeleton + governor + lab** — project scaffold, Compose lab with ONE
   vulnerable app (Juice Shop) on `labnet`, the governor/allowlist. Nothing attacks.
   *See:* lab comes up, governor correctly tags the target as lab-mode.
2. **One agent, end to end** — a single `{vuln_class, persona}` ideator that recons
   Juice Shop and emits a structured report to the store. *See:* one agent think,
   produce a readable finding.
3. **The pool + several agents** — the adaptive concurrency pool, 2–6 ideators
   across the matrix. *See:* multiple agents working in batches, reports piling in.
4. **The Conference** — the fresh panel, deliberation, ranked plans. *See:* the
   debate transcript unfold and produce prioritized plans.
5. **The attack pair (lab executor)** — plans executed against Juice Shop,
   full-send. *See:* the system confirm planted bugs end to end.
6. **The review UI** — the web dashboard reading the event stream, replayable runs,
   report views. *See:* the whole thing, comfortably, after-action.
7. **Knowledge base + research tool**, then
8. **Field mode** (scoped executor, ROE merge, the gates) **LAST, deliberately,**
   once the lab system is solid and well-understood. Field mode is the riskiest
   piece and must sit on a proven base.

Later lab additions: DVWA and WebGoat wired into `docker-compose.yml` (only Juice
Shop pulled so far).

---

## 17. Environment State (as built during this conversation)

- **Project folder:** `<repo-root>` (Windows, device "<host>").
- **Python venv:** `.venv` created in the folder; packages installed (langgraph,
  langchain, langchain-ollama, ollama, fastapi, uvicorn[standard], websockets,
  httpx, pydantic, pyyaml, psutil, rich, aiosqlite, python-dotenv, beautifulsoup4,
  python-frontmatter). `requirements.txt` present (may be regenerated by CC).
- **System tools:** Python 3.12, Git 2.56, Ollama 0.40.14, Docker Desktop 4.98
  (engine running, WSL2 backend).
- **Models pulled:** `qwen2.5-coder:7b`, `llama3.1:8b`.
- **Lab image pulled:** `bkimminich/juice-shop:latest`.
- **Note:** Python 3.14 is what the venv resolved to for some wheels (cp314 wheels
  seen in pip output) — verify interpreter version if a package misbehaves.

---

## 18. The Boundaries (stated plainly, so they travel with the project)

These are not optional constraints bolted on — they ARE the architecture, and they
are what make BugginBaby a legitimate learning tool rather than an attack weapon.
A build that removes them is building a different, dangerous thing.

1. **Full capability against the lab; disciplined capability against real targets.**
   The lab (owned by Gurshaan, sealed on `labnet`) gets the full swarm, full
   exploitation, full speed. Real registered programs get: scoped, human-gated,
   single-PoC, no-escalation-logic-present field executor.
2. **Default-deny on unknown targets.** Unknown target → the system does nothing.
3. **The dual executors are structurally separate.** The field path does not
   *contain* escalation/ransack logic; safety is capability-absence, not a config
   flag. External targets can only ever get the field executor.
4. **The knowledge-base research tool is an on-demand assistant with a real
   human-pick gate — never a standing autonomous harvester, never auto-ingest.**
5. **No self-improving offensive loop.** Accumulated findings inform via visible
   retrieval; they never autonomously compound into harder-hitting automated attacks.
6. **ROE is code-enforced, two-source, merge-to-stricter; empty-intersection stops,
   no-ROE-found refuses.**

The learning goal — watching AI reason about security — is fully served by all of
the above. Nothing Gurshaan actually wants to learn from requires crossing any of
these lines.

---
## 19. BUILD LOG — Milestone 1 (COMPLETE) + Milestone 2 kickoff decision

### Milestone 1 — COMPLETE & VERIFIED
Branch `m1-skeleton-governor-lab` (11 commits) → merged to `main` locally.

**Verification (fresh teardown + rebuild):**
- 85 unit tests + 13 live lab tests pass.
- Juice Shop answers 200 at `127.0.0.1:3000` via the gateway; has NO internet access;
  publishes NO ports of its own.
- Governor returns **LAB** for `http://172.30.0.10:3000/` and **REFUSE** for
  `127.0.0.1:3000`, `172.30.0.1` (host side of the Docker network), `example.com`,
  `8.8.8.8`, a stopped Juice Shop, and Docker being down.

**Sealed-network + gateway decision (APPROVED — a real conflict CC caught):**
- `internal: true` (sealed labnet) ALSO blocks port publishing, so the host-native
  orchestrator couldn't reach Juice Shop at all.
- REJECTED — unsealed labnet: would give Juice Shop internet access; since **SSRF is
  one of the 9 vuln classes**, a lab agent probing SSRF could pivot through Juice Shop
  to the real internet — the exact escape the sealing exists to prevent.
- CHOSEN — sealed labnet + a tiny `nginx:1.27-alpine` gateway bound to **loopback**,
  passing traffic only to Juice Shop, only on `127.0.0.1`. Keeps Juice Shop sealed (no
  internet, SSRF can't escape) while giving the host loopback-only access. Cost: one
  extra pinned image.

**Governor = 6 positive checks, else REFUSE with a reason:**
1. Docker running + labnet exists.
2. labnet is actually sealed.
3. Docker's real subnet matches `.env` `LAB_SUBNET`.
4. Target is a literal IPv4 URL (URL tricks refused).
5. Address is inside the subnet.
6. Address belongs to a running container **labelled a lab target AND attached to
   labnet alone AND publishing no ports.**
Check 6 is **positive identification, not label-trust** — it refuses in-subnet
non-apps like `172.30.0.1` and the gateway's own address.

**Independent review found + fixed (before any code ever touched a target):**
1. **URL authority-confusion bypass** — `http://evil\@172.30.0.10/` returned LAB, but
   curl/browsers actually connect to `evil`; 8 variants worked. FIX: URLs must be
   exactly `http(s)://<IPv4>[:port][/path]`; the governor returns a **CLEANED** URL,
   never the raw input.
2. **Gateway could forward between networks.** FIX: IP forwarding off; both containers
   drop all Linux privileges.
3. **Target label alone was trusted.** FIX: a labelled container is LAB only if
   attached to labnet alone and publishing no ports.
4. **Windows/PowerShell curly-quotes** in Juice Shop metadata made a real lab look
   missing. FIXED. (Same root cause as the UTF-16 `requirements.txt` artifact — watch
   for this Windows smart-quote/encoding pattern elsewhere.)

**Calls CC made unprompted (all approved):**
- Git identity set for this repo only, as Gurshaan Sohi.
- Images pinned by digest: Juice Shop v20.3.0, nginx 1.27 (manual digest edit to upgrade).
- Extra URL-trick test cases; CLI checks that Juice Shop publishes nothing; disabled an
  unrelated noisy test plugin.
- Verified the `httpx2` dependency is legitimate.
- Role→model config implemented WITH a test that **fails if any model name is hardcoded
  in Python** — the swap-seam requirement, now enforced.

**Deferred (minor, approved to defer):** clearer error on a loopback `LAB_SUBNET`; loud
failure on a broken `.env`; state minimum Python in `pyproject.toml`.

### Milestone 2 — KICKOFF DECISION

**Problem:** on Docker Desktop/Windows the host CANNOT route to `172.30.0.10` directly
— Windows would send that traffic to the real LAN. The governor correctly IDENTIFIES
`172.30.0.10` as LAB, but the executor must never CONNECT to it.

**DECISION (Option 1, CHOSEN):** the governor returns the reachable gateway address
(`127.0.0.1:3000`) as the connection endpoint. The governor now does two jobs —
**authorize the target AND return the one safe address to dial.** Keeps the host-native
orchestrator default; stays entirely on loopback. (Option 2 — executor in a container
on labnet — is the fully-sealed alternative in DESIGN.md, not chosen now.)

**HARD INVARIANT for Milestone 2 (NOT optional — it is the whole safety property of
Option 1):**
- The executor connects **ONLY** to the address the governor returns, and **re-runs the
  governor check on every connection.**
- The executor has **no path** to connect to a raw/arbitrary address — not
  `172.30.0.10`, not anything a plan proposes directly.
- A **test must prove** the executor refuses to connect to anything except the
  governor's returned endpoint.

**Branch/remote:** merged `m1-skeleton-governor-lab` → `main` locally. **No GitHub
remote yet** (solo project, security tooling). If a remote is ever created it must be
**PRIVATE**.


---

## 20. BUILD LOG — Milestone 2 plan APPROVED (ready to build, not yet built)

Plan: `docs/superpowers/plans/2026-11-03-milestone-2-one-ideator.md`.
State: Milestone 1 merged to `main` locally (85 unit + 13 live tests pass on the
merged result; no remote).

### ROE clarification (resolved a point of confusion)
- The structured ROE **file** + two-source **merge-to-stricter**
  (empty-intersection-stops, no-ROE-found-refuses) is **FIELD-MODE only = Milestone 8.**
- The **lab is SELF-AUTHORIZING** (Gurshaan owns the box, verified by the sealed
  labnet / subnet), so it needs no ROE file. For the lab, rules of engagement go into
  the **ideator's PROMPT AS TEXT.** This is correct and consistent — the case-by-case
  merge applies ONLY to field targets, which don't exist until M8. (So "lab ROE as
  prompt text now, structured ROE file at M8" is right, not a contradiction.)

### Loopback binding — VERIFIED at OS level (not assumed)
- The only listener on `:3000` is `127.0.0.1` (Docker Desktop); nothing on `0.0.0.0`
  or IPv6. Made permanent by a live test that checks the OS listener + a governor
  check that runs every request. If the gateway is ever published on anything but
  `127.0.0.1`, the governor refuses everything behind it.

### The invariant enforcement — `LabClient` (single network chokepoint)
ALL target traffic goes through one component, `LabClient`, one method
`get(target_url)`. On every call it:
1. Re-runs the governor.
2. Refuses unless the answer is LAB with an endpoint.
3. Checks the endpoint really is `127.0.0.1` (defense even against a governor bug).
4. Dials only that endpoint.
Its internal HTTP connection refuses any request not authorized in that same call (no
bypass of `get()`), **ignores proxy env vars**, and **never auto-follows redirects.**

### Tests that prove the invariant (all must-pass)
- Only the governor's endpoint is dialled; `172.30.0.10` is never contacted.
- A REFUSE, a LAB-without-endpoint, or a non-loopback endpoint each send ZERO requests.
- The governor runs once per call; if it flips to REFUSE mid-run, the next request is
  never sent.
- Calling the internal connection directly is refused.
- **STRUCTURAL test fails if any file other than `labclient.py` imports networking code.**
- **Removing any one safeguard must turn a test red.**
- **End-to-end with the real model (HARD GATE):** every logged request went to
  `127.0.0.1:3000`, none to `172.30.0.10`.

### Rest of Milestone 2
- Gateway mapping from Docker itself: container labels tell the governor which loopback
  port leads to which target; the governor checks against what's actually running.
- Model calls: each role's model from `models.yaml`; the model must answer in a fixed
  JSON format; one retry with the error, then a recorded failure.
- Store: an SQLite event log that can be replayed later; every request logged with timing.
- Recon: GET requests only, capped at 25/run. Reads headers, page title, scripts,
  `robots.txt`, and API paths found in `main.js`. External links are logged but NEVER
  fetched.
- Ideator: observe → hypothesize → record. The **hypothesize step has NO network access
  at all.**
- New command: `python -m bugginbaby ideate <url> --vuln-class …`.

### Scoping choices flagged (approved)
- Recon is a **FIXED request set, not persona-driven** — keeps M2 fast/deterministic on
  this hardware; letting the model decide what to fetch waits for M3.
- Plain `sqlite3`, not `aiosqlite` — async storage only pays off under concurrency,
  which arrives in M3; the swap stays easy.
- **No ROE file yet** — lab ROE is prompt text; the structured ROE file is a Milestone 8
  item (see ROE clarification above).

### Housekeeping
- The §19 (and now §20) edits to `CHAT_REFERENCE.md` are uncommitted — commit them at/before
  Milestone 2 start.


---

## 21. BUILD LOG — Milestone 2 COMPLETE (merged to main locally)

Branch `m2-one-ideator` (10 commits) → merged to `main` locally. All four must-pass
gates green; no Critical review findings.

### Test counts (fresh teardown + rebuild)
- Unit: **205 passed.**
- Live (lab, no model): **20 passed.**
- End-to-end with the real model: **1 passed** (75s final run, 2m17s first) — blocking gate.
- **Invariant confirmed:** all 25 logged requests → `127.0.0.1:3000`, none → `172.30.0.10`.
  The e2e test records what was actually sent at the network layer and checks the log
  matches it exactly.

### The four gates
1. **E2e with real model** — passed (above).
2. **Structural test — changed BAN-LIST → ALLOW-LIST** (each file gets a fixed list of
   allowed imports). Reviewer showed the ban-list missed `ftplib`, `smtplib`,
   `os.system`, etc. 15 planted rogue files (each a different way to open a network
   path) all caught. Also limits `subprocess` to `lab.py`.
3. **Remove-any-safeguard-goes-red** — removed each of 11 safeguards one at a time; a
   test failed every time (re-run governor, loopback check, proxy-setting pin, proxies
   honoured, auto-redirects, bypass `get()`, one-shot permit, missing-endpoint check,
   exact-URL match, GET-only, narrow network-error catch). First sweep exposed **4
   safeguards nothing pinned individually → tests added.** None removed/weakened.
4. **Loopback binding** — two live checks: OS socket table AND actually trying to
   connect on this PC's non-loopback addresses. A container published on `0.0.0.0`
   went red on both and was reachable on the real LAN address `10.27.0.184`. Real
   gateway passes both. Governor refuses everything behind any gateway Docker reports
   on anything but `127.0.0.1`.

### Independent review (no Critical; all fixed with failing-first tests)
- One bad URL ended recon (a malformed link made the run look like the lab went down).
  Now logged without being fetched; recon stops only after 3 refusals in a row.
- A network error crashed the run (one timeout aborted everything). Now a recorded
  result; the run continues.
- Structural test was a ban-list → now an allow-list (gate 2).

### Platform finding (Windows)
Windows reports the Docker listener's state **UNRELIABLY** — 35/40 samples showed
closed/missing while it was actually listening. A state-based check could pass even
with a `0.0.0.0` listener. FIX: loopback tests ignore socket state and verify by
**actually connecting** (strictly stronger). (Same Windows family as curly-quotes +
UTF-16 — on Windows, verify behavior, never trust reported state.)

### Reasoning quality (the learning payload — works, visible, varies by pair)
- **Security-misconfig / recon-maximalist:** found the real exposed `/ftp` directory
  listing via `robots.txt` — a genuine Juice Shop weakness, legit reasoning.
- **Broken-access-control / insider:** treated "readable without login" as
  access-control and cited a mangled path — a 7B-model limitation. This is the system
  **working as designed** (watch a model reason imperfectly) and is exactly what the
  **Milestone 4 Conference** exists to catch.

### Unprompted calls (approved)
- Loopback tests ignore socket state (strictly stronger).
- Proxy test uses a real local server + real connection code (a fake connection
  wouldn't catch the regression).
- Gateway ports come from Docker's actual bindings, not requested ones.
- A no-port URL uses the scheme default and is refused — `https://172.30.0.10/` was LAB
  in M1, now REFUSE (a tightening).
- Labels re-read from each container, not trusted from Docker's filter.
- Added store readers + a filename guard (`runs()`, `reports()`, agent-name validation).
- Probe snippets strip HTML so the `/ftp` listing is visible, not page boilerplate.
- Structural test also limits `subprocess` to `lab.py`.
- Silenced langsmith's Python 3.14 deprecation warning.

### Deferred — TWO TO TRACK INTO MILESTONE 3
1. **Port verification:** `LabClient` checks the endpoint is loopback but NOT that the
   port is the gateway's (the governor is the only port check). Fine with one target;
   M3 adds more targets/gateways on different loopback ports → `LabClient` should verify
   the correct gateway port per target. **PUT IN THE M3 PLAN.**
2. **`sqlite3` → `aiosqlite` swap** comes due in M3 (the pool's concurrency makes async
   storage worth it).

Other deferred (minor, correct to defer): Ollama address unvalidated + Ollama client
honours proxies (this is MODEL traffic, OUTSIDE the target invariant); body-size cap
applied after decompression; per-read timeout allows slow-drip; model text not escaped
in the Markdown copy (SQLite is authoritative); cookies persist but only ever to
`127.0.0.1`; long Windows folder names from long target paths; a caller could pass
`LabClient` a different governor (production never does; a test could forbid it).


---

## 22. BUILD LOG — Milestone 3 plan APPROVED (ready to build, not yet built)

Plan: `docs/superpowers/plans/2026-11-03-milestone-3-pool-and-swarm.md` (246 lines).
State: Milestone 2 merged to `main` locally with §21 committed (205 unit + 20 live
pass; no remote).

### Pre-planning checks (CC ran these)
- **VRAM:** readable on the RTX 3050 via NVIDIA's driver library; needs one new package,
  NVIDIA's official `nvidia-ml-py` (no networking code).
- **Ollama concurrency:** runs requests concurrently but QUEUES them — 2 of 3 simultaneous
  requests waited ~2s before Ollama started on them. That wait is exactly what the
  throughput signal measures.
- **Gateway routes:** nginx can build routes from environment variables Docker reports, so
  the governor reads where each gateway port ACTUALLY leads instead of trusting a label.

### Pool design
- Floor 2, hard ceiling 6, a check every 3s, at most one new agent per check.
- Two signals: (a) **resources** — CPU never blocks ("~100% is fine"); (b) **model queue**
  — how long agents wait for the model vs how long it computes; adds an agent when the
  model has spare capacity, lowers the target when agents mostly wait.
- Running agents are never cancelled; they pause only between steps, and only at 97% RAM.
- Every number is a setting in `config/pool.yaml`.

### Matrix / roster
- 15 pairs in `config/roster.yaml`, covering all 9 vuln classes and all 7 personas.
- 5 contrast groups put the SAME vuln class through different personas (e.g. broken access
  control as insider, follow-the-money, recon-maximalist).

### Carry-forward #1 (per-target gateway port) — checked in TWO independently-derived places
- The governor requires the target's gateway port actually leads to that target.
- Each `LabClient` is bound to ONE target and records that target's gateway port at
  creation; it then refuses any other lab target, and any endpoint on a different port,
  even if the governor says LAB.

### Carry-forward #2 (async store)
- Moves to `aiosqlite` with the same event/replay contract; reads an M2-written database
  back unchanged.

### The invariant across the concurrency jump
- `LabClient` keeps ALL its safeguards and stays **synchronous**. The new async code calls
  it through a **worker thread**, so the audited chokepoint is NOT rewritten.
- The structural test also bans async networking calls.
- The safeguard sweep grows from 11 → 14.
- **GATE (blocking):** a real-model pool run with **4 concurrent agents** — every request
  to `127.0.0.1:3000`, none to `172.30.0.x`, and the log must match the wire.

### Decisions (all resolved)
1. **Second live target = the DECOY** (a tiny static nginx page using the image already
   pulled). Its job: prove live that each agent dials only its own target's gateway port.
   NOT DVWA now — DVWA runs MySQL + Apache as root and needs its own hardening pass; keep
   it deferred per DESIGN.md.
2. **`nvidia-ml-py` approved** — one internet pull, then local; if it can't load, VRAM is
   reported unavailable and the pool keeps working (never depends on the VRAM reading).
3. **Recon stays FIXED per agent, not persona-driven** — wasn't on the M3 list and
   shouldn't be; M3 is about parallelism, not smarter recon. Persona still shapes the
   HYPOTHESIS step.
4. **Runtime:** a full 15-agent run ≈ 20–30 min on this laptop (model is the bottleneck).
   The pool will likely settle at 2–4 agents and LOG WHY; on a stronger machine it climbs
   toward 6. Expected and fine — the logged "why" decisions are part of the payload.

### SEPARATE FIX FLAGGED (not an M3 blocker, but fix before destructive-heavy work)
- The `guardrails` guard-destructive hook is FAILING on Windows: the error shows a mangled
  path with backslashes stripped (`C:Users<user>.claudeplugins...guard-destructive.sh: No
  such file or directory`). It's "non-blocking," so the build continued — but it means the
  **destructive-command safety net is silently inactive on this machine right now.** Fix
  the hook's Windows path handling (or confirm a known plugin issue + workaround). Same
  Windows path/encoding family as the UTF-16 and curly-quote issues.


---

## 23. BUILD LOG — guardrails hook bug found + fixed (Windows/WSL); pending restart verify

Discovered while CC was about to start Milestone 3. The `guardrails` plugin (from the
`fvadicamo/dev-agent-skills` marketplace) — specifically its `guard-destructive` HOOK —
was silently dead on this Windows machine, so **every Bash command since the session
began ran with NO destructive-command guard.**

### Root cause
- The hook tells Claude Code to run a program called `bash`.
- On this machine the only `bash` on the Windows PATH is the **WSL alias** (launches
  Ubuntu); Git Bash is not on PATH.
- Ubuntu's bash treats every `\` in the Windows path as an escape character and DROPS it,
  so the hook script path arrives mangled (`C:Users<user>...guard-destructive.sh`) and the
  script isn't found.
- Claude Code treats a hook launch failure as a **non-blocking** error → the guard never
  ran, silently. (This is the "boss form" of the same Windows backslash/encoding family
  as the UTF-16 `requirements.txt` and curly-quote issues.)
- CC reproduced the exact error by launching the hook the same way Claude Code does.

### The fix (one launch line in the installed plugin's `hooks.json`)
- Changed to a **quoted path run through Git Bash** — a standard form that works the same
  on Mac/Linux.
- Added **`onFailure: "block"`** — if the guard ever can't start again, Bash commands are
  **blocked with a visible reason** instead of running unguarded (silent-failure →
  loud-failure; the right safety posture).
- Original backed up at:
  `<repo-root>\AppData\Local\Temp\claude\4c0af41a40cfb54f\da3b3755-c08b-472e-aee3-6c5ff94f72b7\scratchpad\guardrails-1.7.6-hooks.json.orig`

### Testing (through the corrected launch line — behaves as designed)
- `ls` allowed.
- `git clean -fd` asks for confirmation.
- `docker volume rm` and `rm -rf /` blocked.
- A commit message that merely MENTIONS `rm -rf /` is allowed (matches commands, not text).

### NOT live until a Claude Code restart
- Pre-restart, CC sent a harmless probe the guard should block (removing a Docker volume
  that doesn't exist). It REACHED Docker ("no such volume"), proving the session was still
  using the hook as loaded at startup.
- **Verification sequence:** restart CC (done) → resume → **first step is that probe, which
  must come back BLOCKED (not "no such volume" reaching Docker)** → only then commit the M3
  plan branch and build. Do NOT skip this confirmation.

### Follow-ups
- **A plugin update WILL overwrite this fix** (the latest copy, 1.7.6, still has the broken
  line). CC saved a memory to re-check after updates. After any `guardrails` update, re-run
  the probe to confirm the guard still fires.
- **Report upstream (optional, recommended):** legit bug — hook invokes bare `bash`, which
  resolves to WSL on Windows and strips backslashes; one-line fix (quoted path via Git Bash
  + `onFailure: "block"`). CC can DRAFT the GitHub issue text; Gurshaan files it himself
  (`gh` not installed, no remote). CC couldn't check the plugin's existing issues for the
  same reason.
- **Not plugin-specific:** any other plugin hook that invokes `bash` the same way would hit
  WSL too. None of the other installed plugins matched CC's search for this pattern, but
  worth knowing.


---

## 24. BUILD LOG — Milestone 3 COMPLETE (overnight); ready to merge (NOT merged)

Built, reviewed, and left ready-to-merge overnight (Tue→Wed Nov 4) per the authorized
overnight list. Branch `m3-pool-swarm`, 8 commits, clean tree. **CC did not merge — left
as a morning decision.**

### Tests & gates (all green)
- **321 unit + 31 live pass.** Both real-model gates passed. Review came back clean (no
  Critical / no fail-open); its one Important finding is fixed.
- **Gate 1 — 4-agent real-model:** 100 requests, all `127.0.0.1:3000`, none `172.30.0.10`,
  event log == socket wire, max concurrent 4.
- **Gate 2 — structural:** only `labclient.py` touches the network; async networking banned
  by name — **hardened after review** to also catch `from os import`, aliased imports, and
  `getattr` shell-out indirection.
- **Gate 3 — safeguard sweep (now 14):** removing any one `LabClient` safeguard turns a test red.
- **Gate 4 — per-target gateway-port invariant:** tested against the decoy — a client refuses
  any other target or any other port even on a LAB verdict.

### The 15-agent run (the first real swarm)
- ~16.5 min, **14/15 agents ok** (one model schema-failure, recorded).
- **375 requests, every one to `127.0.0.1:3000`, none to `172.30.0.x`** — the invariant held
  across FULL concurrency and two targets.
- The pool climbed **2→3→4→5→6 one step at a time**, logging its reasoning each step
  ("exploring one step up"), and held at the hard ceiling of 6. (On this laptop the model is
  the bottleneck, so it pushed to the ceiling; a dedicated box would behave the same with more
  headroom.)
- NOTE: the morning report came through truncated and the requested reasoning SAMPLE (a
  contrast pair + a strong and a weak/wrong hypothesis) was not included — surface it from
  `MORNING_REPORT.md`; it's the learning payload worth reading.

### Decisions left for the morning (from `MORNING_REPORT.md`)
1. **Merge M3 → main (local)?** — recommended YES. Sequence: restart CC first (decision 3),
   then `git checkout main && git merge --no-ff m3-pool-swarm`, then `pytest -q`.
2. **Approve the M4 Conference plan?** — `docs/superpowers/plans/2026-11-04-milestone-4-conference.md`,
   written not built. **READ IT PROPERLY before approving** — the Conference is the brain of
   the system and where the weak/mangled-citation hypotheses are meant to get caught.
3. **Restart CC to activate the two Windows fixes** (guard launch fix + guard workspace-root
   env) — both load at session start. **Do this BEFORE the merge work.** Use `claude --continue`.
4. **Mixed commit attribution** (Opus 5.5 early, 4.8 later, from the mid-milestone model switch)
   — **DECISION: leave as the honest record; do NOT normalize.** The history truthfully showing
   the switch is more accurate, and it's a solo local repo with no credit/legal weight on
   authorship.

### Model / safety-routing note (resolved)
- The assistant helping architect this is **Opus 4.8**. Anthropic routes some queries from its
  most-capable models down to Opus 4.8 as a **safety measure** on certain sensitive topics;
  security/pentest content can trip it. This may or may not be what switched CC mid-build
  (could also have been a manual change or availability).
- **"Default to 5.5, auto-fall-back to 4.8 when a guardrail trips" is NOT a configurable
  setting.** The routing runs ONE direction only (drops to the safer model on sensitive
  content); there is no opt-in reverse fallback to wire up.
- Gurshaan CAN select which model CC uses (a real setting). If he has Opus 5.5 and wants it for
  build work, he simply selects it — that's model choice, not circumvention.
- **BOUNDARY (logged):** building a subagent/architecture whose PURPOSE is to circumvent the
  safety routing (so 5.5 handles what the safety layer would route to 4.8) is OUT and will not
  be designed. Engineering specifically to defeat a safety mechanism is off the table regardless
  of intent. (Consistent with every other boundary in this project.)
- Reality check: all 3 milestones were built with every gate green on 4.8 (plus the switching).
  The actual bottleneck is the local 7B models doing the pentesting, not the model that helps
  architect — model-swapping on the build side doesn't change that.


---

## 25. BUILD LOG — M3 reasoning sample + the overconfidence finding → M4 Conference HARD REQUIREMENT

The full overnight report's reasoning sample (truncated in the first paste) is the first
real look at the swarm thinking, and it produced a load-bearing finding for M4.

### The 15-agent reasoning sample (observed)
- **Contrast pair, same vuln class (broken access control):** the **insider** persona went
  for IDOR on the data endpoints; the **recon-maximalist** ignored the API and chased `/ftp`
  as a forgotten feature — genuinely different attacker instincts. VALIDATES the
  {vuln_class × persona} matrix: same class, different surface, different reasoning.
- **Strong hypothesis:** security-misconfig / recon-maximalist correctly found the real
  `/ftp` backup-file directory listing and noted `robots.txt` isn't access control. Legit.
- **Weak hypothesis:** the insider's IDOR claim is the M2 failure repeating — **0.85
  confidence on reasoning that contradicts its own evidence** (public list endpoints ≠
  other-users' private objects).
- **Pool:** climbed 2→3→4→5→6; queue ratio stayed ~0.01, so the **CAP (not the signals)
  stopped it — exactly as §5 intends** (ceiling as the attention/coherence guard; on this
  laptop the model is the bottleneck, so the queue never saturates).
- **Convergence working:** insider and recon-maximalist did NOT converge on the IDOR → it
  correctly got NO confidence boost.

### THE KEY FINDING: the 7B models are systematically overconfident
Self-reported confidence is an unreliable signal (0.85 on self-contradicting reasoning).
This VALIDATES ranking on likelihood × impact (panel-assessed), NOT self-reported confidence.

### HARD REQUIREMENT for the M4 Conference build
The Conference exists to catch exactly the overconfident-wrong hypothesis above. BUT the
panel is made of the SAME systematically-overconfident 7B-class models — so it only catches
it if it **scrutinizes the evidence, rather than re-aggregating confidence.** The M4
Conference MUST:
1. **Ignore / heavily down-weight the ideator's self-reported confidence** and **RE-DERIVE
   likelihood from the evidence itself.** The 0.85 carries no weight into the ranking.
2. Include an explicit **falsification / devil's-advocate step** before ranking — "argue why
   this is NOT a real vuln." This is what catches "public list endpoints ≠ other users'
   objects." ("How confident are you?" anchors a 7B model high; "does X follow from Y?" is a
   checkable question it does better on — so frame the panel's job as evidence-checking.)
3. Make the Prioritizers' output an **evidence-support judgment** (does the evidence support
   the claim: yes / no / partial, + what would have to be true), NOT a re-scored confidence.
4. Treat **cross-persona convergence as a primary ranking input; self-reported confidence as
   noise.** Ranking stays **likelihood × impact ONLY**; learning-value remains a separate UI
   tag.

**M4 review lens:** the first question to ask the M4 plan — does the panel RE-DERIVE
likelihood from the evidence (with a falsification step), or does it RE-AGGREGATE the
ideators' confidence? Former catches the bad IDOR; latter inherits the blind spot.

### Panel model choice (the swap-seam lever)
- **OPTIONAL:** run a heavier local model (e.g. a 14B if it fits in 32GB RAM, slowly) on
  JUST the Prioritizer / Lead / Planner roles. Feasible because the Conference runs AFTER the
  ideators, with few roles, not competing for concurrency. Better *calibrated*, but bigger
  models are overconfident too — so this **complements** the structural fixes above, does not
  replace them. It's a config change via the per-role model seam; worth A/B-ing the catch rate.
- **NOT the approach:** a frontier API (Opus 5.5, etc.) as the automated judge. Reasons:
  breaks local-first (cost + cloud dependency); REDUCES learning value (watching a frontier
  model just succeed teaches less than watching local models deliberate + layered review
  compensate); and a Claude model as the automated prioritization brain for REAL targets is
  the field-mode boundary. Lab-only, a heavier model on the Lead is permissible, but it is not
  the design's judge.

### Overnight build-hygiene (completed)
- **rm paths:** no committed `rm -rf $VAR`; CC's own commands now resolve scratch paths
  explicitly.
- **Guard workspace-root fix:** root cause was Windows path spelling (`C:/…` resolved against
  `$PWD` in MSYS form). Fixed via a gitignored `.claude/settings.local.json` env
  (`CLAUDE_PROJECT_DIR` / `GUARD_ALLOWED_EXTRA` in `/c/…` form) — verified in a probe, needs a
  restart. CC did NOT edit the safety script. (This fix lives in the user's own repo config,
  so it PERSISTS — unlike the `hooks.json` launch fix, which a plugin update overwrites.)
- **Upstream issue:** FILED by Gurshaan on GitHub (fvadicamo/dev-agent-skills) — both Windows
  bugs, with repro + root cause + one-line fix.


---

*End of conversation reference. See `DESIGN.md` for the build specification.*
