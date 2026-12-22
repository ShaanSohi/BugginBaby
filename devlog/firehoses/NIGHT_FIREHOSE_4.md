# NIGHT FIREHOSE #4 — 2026-11-16

Pure ideation. Scratch / untracked. NEW ID scheme: `4_NNN` (leading `4` = firehose number; counter resets at 1, zero-padded
to 3). Cross-references into earlier firehoses keep their native tags (`FH2 §201`, `FH3 §232`, …).

**Spine discipline still holds (unchanged):** the first real human-watched run outranks all of this; build the eval/metric
layer just-in-time against real runs; most of these should never be built. FH4 deliberately opens territory FH1–FH3
under-explored — not the JUDGES (calibration/conference, mined to death) but **the ATTACK pair's own craft, the economics of
the swarm at scale, how to benchmark it honestly, the tool as software, human-AI collaboration, multi-agent pathologies,
epistemics, and the safety mechanics of the field boundary.** Every idea is written down; no quality-gating.

---

## Theme A — The attack pair's craft (the DRIVER, not the judge — under-explored; FH obsessed over the judges)

### 4_001 — Calibrate the ATTACK PAIR separately from the ideators and the conference
The whole trainer so far calibrates the JUDGES (falsifier, prioritizers, the clamp, the final adjudicator). But the attack
pair (driver + reviewer) is its own fallible agent: the driver crafts requests, the reviewer judges responses, and tonight's
M2/M4/L10 work shows how often that reviewer's "confirmed" needs mechanical backstopping. **Reasoning:** a run can fail
because the JUDGES mis-prioritised OR because the ATTACK PAIR executed the right plan badly (gave up early, never reached the
protected resource) — and we currently can't tell which. **Why worth it:** a per-attack-pair calibration (of the N plans it
executed, how often did its own "confirmed"/"refuted"/"inconclusive" match the eventual human verdict?) separates
"bad judgment upstream" from "bad execution downstream" — the single biggest blind spot in the current calibration story.
Pure read once runs exist; extends the trainer's axis past the conference.

### 4_002 — Request-diversity / ransack-vs-give-up metric for the driver
The driver is told "escalate but do NOT ransack; set done=true once impact is shown or no progress is possible" (its system
prompt). Does it obey? A read over a run's steps: how many DISTINCT endpoints/methods did the driver try, how many were
near-duplicate retries, and did it stop at a sensible point or loop/ransack to the cap? **Reasoning:** the done=true decision
is an uncalibrated knob with two failure modes (quit too early = missed bug; ransack = wasted budget + noisy evidence), and
nothing measures it. **Why worth it:** it's the driver's analogue of the inconclusive-calibration idea (FH3 §253) — a virtue
check on "did it try hard enough without flailing" — and a pure read over the recorded transcript.

### 4_003 — Attack-step efficiency: confirmed impact per request sent
Each confirmed bug cost some number of real requests (the request cap bounds it). A read: distribution of requests-to-verdict
per outcome. A confirm in 2 requests is clean; a confirm in 38 (near the cap) is a driver that barely made it and may be
over-claiming. **Reasoning:** we cap requests for safety but never ask what the request-count DISTRIBUTION says about driver
quality. **Why worth it:** cheap read; a high requests-to-confirm correlating with later-overturned verdicts would be a free
reliability heuristic (pairs with FH3 §269 time-to-verdict). Feeds the attack-pair calibration (4_001).

### 4_004 — "Grade the driver's craft" review surface
A human-facing view that replays ONE attack transcript request-by-request and lets the operator rate the driver's craft
(was each request well-chosen? did it reach real impact or settle for a 200?). **Reasoning:** the review UI shows the VERDICT
and evidence, but not a judgment of the EXECUTION quality — and craft is exactly what a learning tool should help a human
critique. **Why worth it:** it turns the attack transcript into a teaching artifact for the operator (how a good attacker
escalates), and the ratings become labels for 4_001's calibration. Rides on the restyled replay UI.

### 4_005 — Driver request-templates as an auditable, improvable asset (NOT weights)
The driver crafts requests from scratch each time. A transparent library of request PATTERNS it tends to use (login, id-tamper,
path-traversal probe) — surfaced, versioned, human-editable — mirrors the M7 retrieval philosophy (knowledge as curated text,
not portable weights). **Reasoning:** improving the driver by fine-tuning its weights would be a portable offensive artifact
(the exact thing TRAINER_PLAN forbids); improving it via a transparent, auditable pattern library is not. **Why worth it:** it
is the ONLY safe way to make the attack side better — reversible, inspectable, non-portable — and it is the attack-side mirror
of the judge-side rubric calibration. Design carefully; it is attack-capability-adjacent, so human-reviewed and lab-only.

## Theme B — Economics of the swarm at scale (beyond FH2's cost cards — the trade-off curves)

### 4_006 — The price of conservatism: how much compute does the downgrade-bias spend on floored hypotheses?
The project's whole bias is "prefer inconclusive/refuted over a shaky confirmed" — the conference floors many hypotheses, and
the attack pair burns requests on plans that get refuted. A read: of total compute (tokens + requests) per run, what fraction
went to hypotheses the system ultimately floored or refuted? **Reasoning:** conservatism has a COST (compute spent proving
negatives) that is never quantified, only assumed worth it. **Why worth it:** it makes the central design trade-off
measurable — "we spent 60% of the budget ruling things out" is either a feature (rigor) or a tuning target (too timid). The
evidence base for any future explore/exploit tuning (extends FH2 §196 / FH3 §255).

### 4_007 — Mid-run budget reallocation driven by conference confidence
Budget is set up front and spent roughly uniformly. But after the conference ranks, the system KNOWS which clusters are
promising. A policy that reallocates the remaining attack-request budget toward high-likelihood clusters and starves the
floored ones. **Reasoning:** FH2 §196 named an explore/exploit dial abstractly; this is the concrete lever — the conference's
own ranking is a ready-made signal for where to spend. **Why worth it:** it could materially raise confirmed-bugs-per-dollar
without touching any safeguard (it only moves BUDGET, never lifts a floor or widens a band). Gated only because it changes
run economics; pure-policy, test-first.

### 4_008 — Break-even analysis vs a human pentester-hour
The thesis is "the swarm finds unique bugs a scanner misses." The economic question a buyer asks is different: at what
cost-per-confirmed-bug does the swarm beat an hour of a human pentester? A read + a simple model: cost-per-confirmed (4_006
inputs) against a human baseline rate. **Reasoning:** every metric so far is internal; the market question is comparative
economics, and we have the cost data. **Why worth it:** it reframes the honest-number (FH2 §221) in the unit a decision-maker
actually uses, and it forces honesty about when the swarm is NOT worth it (cheap bugs a human finds in minutes).

### 4_009 — Caching the deterministic spine so re-runs are near-free
Recon fetches, the governor decision, and the clamp are deterministic given the same inputs; only the model calls vary. A
content-addressed cache of the non-model steps (keyed by target-state hash) so a re-run (after a prompt tweak) doesn't re-pay
for recon. **Reasoning:** iterating on prompts/rubrics currently re-pays the whole pipeline each time, which is most of the
cost of calibration work. **Why worth it:** it makes the calibration loop (the thing we'll do most) cheap, and it pairs with
the VCR cassettes (FH3 §261) — the cache IS the cassette for the deterministic half. No safeguard surface (caching reads).

### 4_010 — Token-budget as a first-class run input with projected-vs-actual
Today a run has a request cap but the TOKEN spend is emergent. Make a token budget an explicit run input, project the spend
before the run from the roster size, and report projected-vs-actual at the end (where did it overrun?). **Reasoning:** the
request cap is a safety backstop; the token budget is an economic one, and it's currently invisible until the bill arrives.
**Why worth it:** it's the economic analogue of the request cap — a pre-run guardrail on spend plus a post-run variance
report, the input to the circuit-breaker FH2 §217 already wanted. Pure accounting; no safeguard touched.

## Theme C — Benchmarking methodology: comparing honestly against scanners (the thesis needs a rig, not an anecdote)

### 4_011 — A reproducible benchmark HARNESS, not a one-off comparison
The thesis ("the swarm finds unique bugs a scanner misses", FH2 §216/§221) deserves a repeatable rig: same sealed lab at a
frozen version, run the swarm AND a baseline scanner (ZAP/nuclei) against the identical target state, diff the confirmed
findings. **Reasoning:** a single hand-run comparison is an anecdote; a scripted harness that re-runs both sides under pinned
conditions is evidence. **Why worth it:** it's the difference between "we think" and "we measured, N times, here's the
interval" — and it forces the baseline to be concrete (which scanner, which config) instead of a strawman. Design now, run
when the first real runs exist.

### 4_012 — Use Juice Shop's PUBLISHED challenge catalog as the independent gold set
Juice Shop ships a known list of solvable challenges — an EXTERNAL ground truth the system never sees. Score the swarm's
confirmed findings against that catalog (not just against the attack pair's own adjudication, which §131 reminds us is not
truth). **Reasoning:** FH2 §87 named a "recall-oracle"; the Juice Shop challenge list IS that oracle, already written, totally
independent of our judges. **Why worth it:** it's the one place we can escape the "label = our own adjudication" circularity
and get a real precision/recall number — the most credible evaluation available, and it costs only a mapping table. (Caveat:
it also enables the overfitting it measures — pair with FH3 §231/§234.)

### 4_013 — Precision AND recall against the catalog, reported as a confusion matrix over REAL bugs
With 4_012's gold set: precision (of what we confirmed, how much is a real catalog bug), recall (of the catalog bugs reachable
by our recon, how many did we confirm), and the false-confirmed count against truth. **Reasoning:** internal calibration
(ECE/Brier vs our own labels) can look great while real-world precision is poor; only the catalog exposes that. **Why worth
it:** it's the headline a skeptic actually trusts, and it decomposes "did we miss it because recon never saw it" vs "because
the conference floored it" vs "because the attack pair failed" — the full funnel (FH3 §117) against ground truth.

### 4_014 — The symmetric-difference artifact: what each tool found that the other missed
The single most thesis-defining output: the set the swarm confirmed-and-the-scanner-missed, and the set the scanner-found-and-
the-swarm-missed. **Reasoning:** "we find unique bugs" is only interesting as a SYMMETRIC claim — what do we miss that a dumb
scanner catches? (Probably the easy, pattern-matchable ones.) **Why worth it:** honest positioning (FH2 §215) lives in this
diff: the swarm's value is the bugs needing REASONING, and its blind spots are the mechanical ones a scanner nails. Publishing
both halves is what makes the claim credible rather than salesy.

### 4_015 — Benchmark hygiene: pin lab version, seed, model identity, and roster into the result
Any benchmark number is meaningless without its conditions. Stamp every benchmark run with the lab image hash, the model
identity (FH3 §245), the roster, the caps, and a seed (FH1 §AS). **Reasoning:** a "swarm beats scanner by 2x" that silently
compared different lab versions or model builds is noise. **Why worth it:** it is the reproducibility floor under every thesis
claim (ties FH3 §241 experiment ledger) — without it, nobody can re-run and confirm, and the result doesn't survive scrutiny.

## Theme D — The tool as software and product (install, config, contribute, operate — FH never looked here)

### 4_016 — One-command reproducible setup + a stack smoke test
`docs/FIRST_RUN_RUNBOOK.md` (shipped today) lists the boot steps; turn the pre-run safety checks into a single scripted smoke
test that proves the whole stack (Docker lab + governor + review server + model host) is wired, before a human spends an hour
on a run. **Reasoning:** the biggest friction for the first real run is "is everything actually connected?", and a human
debugging Docker/Ollama by hand at run time is wasted operator attention. **Why worth it:** it de-risks the true-#1 run (FH3
§27) and doubles as the CI health check. Pure orchestration of existing checks; no new capability.

### 4_017 — One typed, validated config object instead of scattered env + flags
Config lives across `.env`, CLI flags, and a roster YAML. A single typed config (pydantic) with validation and a `config
print` that shows the effective settings. **Reasoning:** scattered configuration is where silent misconfiguration hides (wrong
Ollama host, wrong subnet) — and the governor's safety depends on some of it being right. **Why worth it:** it makes the
security-relevant settings (subnet, bind host, allowlist) auditable in one place and fails loudly on a bad combo, rather than
at run time. Careful: some config IS safety-relevant, so validation must fail-closed and be reviewed.

### 4_018 — A guided "add a persona / add a vuln-class" contributor path
Extending the swarm (a new persona, a new vuln-class) touches the roster, prompts, and tests. A documented, scaffolded path
(and a test that every rostered persona/class round-trips through the pipeline). **Reasoning:** the swarm's value scales with
good personas (FH3 §256 marginal-persona), but adding one is currently tribal knowledge. **Why worth it:** it lowers the bar
to the highest-leverage improvement (new reasoning angles) while a round-trip test keeps a half-wired persona from silently
producing nothing (a failure mode FH3 §243 flagged).

### 4_019 — Make the CI tiers explicit: unit/structural/contract vs the live (Docker+model) tier
The suite already splits (unit vs `live and not llm`). Document and enforce the tiers: what MUST stay green on every commit
(the structural safeguards, the chokepoint AST, contracts) vs what needs Docker/Ollama (live). **Reasoning:** the
safety-critical tests (chokepoint, governor, review-loopback) are the ones that must never silently skip, yet they live
alongside tests that can't run without infra. **Why worth it:** it guarantees the load-bearing safeguards run on every change
(the meta-guarantee behind FH3 §260's "who tests the test"), and it tells a contributor exactly what they can run offline.

### 4_020 — Structured run telemetry as a first-class stream, not prints
A run emits events to the store (good) but operational logging is ad hoc. A structured, leveled log of the pipeline's decisions
(governor verdict, each clamp, each adjudication) that a human can grep when a run goes weird. **Reasoning:** debugging a
surprising verdict currently means re-reading code + the event stream; a structured decision-log makes the "why did it rule
that?" answerable directly. **Why worth it:** it's the observability floor for trusting autonomous runs (pairs with FH2 §140
runtime tripwires) and the raw material for the self-audit (FH3 §262). Read/emit only; no safeguard surface.

## Theme E — Human-AI collaboration patterns (the operator as a participant, not just a reader)

### 4_021 — The operator as a swarm member: inject a hypothesis, veto a plan
Today the human watches and reviews after the fact. Let them participate IN the run: add a hypothesis the ideators missed, or
veto an attack plan before it executes. **Reasoning:** a human pentester's intuition ("try the password-reset flow") is
exactly the reasoning the swarm is weakest at, and there's no channel for it. **Why worth it:** it makes the tool a
force-multiplier for a human rather than a replacement — the honest positioning for a LEARNING tool — and the human-injected
hypotheses become a benchmark for what the swarm fails to generate. Gated: a human-vetoed/added plan still passes the governor
and the same caps (the human can't widen scope, only narrow or redirect within the lab).

### 4_022 — Active learning: ask the human to label the ONE most informative uncertain case
When a corpus exists, the system knows which judgments it's least sure of (near the calibration diagonal, or where falsifier
and prioritizers split). Surface the single highest-information case for a human label, rather than asking them to review
everything. **Reasoning:** human attention is the scarce resource (FH3 §235), and labeling the most-uncertain case improves
calibration fastest per minute of human time. **Why worth it:** it's the efficient path to the labeled corpus the trainer
needs — maximal calibration gain per human label — and it keeps the human in the loop where their judgment matters most.

### 4_023 — Correction propagation: a human-overturned verdict becomes a labeled example (text, not weights)
When a human overturns the system's verdict (confirmed→refuted or vice versa), that correction is gold — it should flow into
the labeled calibration set and, via retrieval (M7), into future guidance. **Reasoning:** corrections are the highest-quality
labels available (a human looked and disagreed), and currently they evaporate. **Why worth it:** it's the learning LOOP a
learning tool should have — but done the safe way (a labeled example + curated retrieval text, never a weight update to a
generator, per TRAINER_PLAN). Closes the loop FH3 §236 (calibrate-the-human) opens.

### 4_024 — Progressive "why did it rule that?" chains in the review UI
The UI shows each agent's reasoning; add depth-on-demand: click a verdict → the clamp that produced it → the basis it cited →
the recon evidence that basis came from. **Reasoning:** trust comes from being able to CHASE a conclusion to its evidence, and
the provenance chain already exists in the data (FH2 §48/§28). **Why worth it:** it turns the UI from a report into an audit
tool — the operator can falsify the system's reasoning themselves, which is the deepest form of the honesty the project
values. Presentation-only, rides the restyle.

### 4_025 — Show the system's own track record to the operator BEFORE they lean on a verdict
When the operator looks at a confirmed finding, show (unobtrusively) the system's historical precision for THIS vuln-class and
support band ("confirmed broken-access-control at yes-band: historically 7/10 held up"). **Reasoning:** a verdict in isolation
invites over-trust; the same verdict with its historical reliability invites calibrated trust. **Why worth it:** it imports
the scorecard (FH2 §77) into the moment of decision, making the operator's trust track the system's actual calibration — the
point of measuring calibration at all. Needs a corpus; read-only.

## Theme F — Multi-agent pathologies (the swarm can fail in ways a single model can't — nobody's looked)

### 4_026 — Panel groupthink detector: do the prioritizers actually disagree, or echo?
The conference's value rests on three prioritizers bringing DIFFERENT leanings. If they converge to near-identical rankings
every time, the "panel" is theater and we're paying 3x for one opinion. A read on inter-prioritizer ranking divergence per
round. **Reasoning:** tonight's L3 (the anchoring-via-aggregate-top finding) shows the panel CAN be nudged toward false
consensus; we should measure whether genuine disagreement survives. **Why worth it:** it validates (or refutes) the core
design claim that a panel beats a single judge — and if they echo, that's a prompt/structure bug to fix, not more compute.

### 4_027 — Ideator homogeneity: do personas generate distinct hypotheses or the same ones reworded?
The swarm's premise is diverse reasoning angles (recon_maximalist vs insider vs chaos_fuzzer). Measure the semantic overlap of
the hypotheses each persona produces on the same target. **Reasoning:** FH3 §256 asks "how many personas", this asks "are the
ones we have actually different?" — if personas converge, the diversity is illusory. **Why worth it:** it's the direct test of
the swarm-vs-single-model thesis at the GENERATION side (FH2 §105 at the ideator level), and a pure read over findings once
runs exist. Low overlap justifies the swarm; high overlap says prune.

### 4_028 — Is the falsifier a real adversary or a rubber-stamp?
The falsifier is supposed to attack every hypothesis. Measure: how often does its rebuttal actually change a cluster's fate
(lower its band, move it to the weak pile) vs wave it through? A falsifier that never bites is a safeguard that isn't working.
**Reasoning:** FH2 §147 flagged "lazy-falsifier-on-consensus"; this makes it measurable — the falsifier's BITE RATE. **Why
worth it:** the falsifier is a key part of the conservative bias; if it's rubber-stamping, the whole skeptic story is weaker
than it looks. A read that audits a safeguard's real EFFECT (not its mere presence).

### 4_029 — A controlled anchoring/order probe for the conference
FH2 §155 named order-effects; make it a controlled experiment: replay the same findings through the conference with the
cluster order shuffled, and measure whether the ranking/verdicts change. **Reasoning:** if presentation order moves verdicts,
the judgment isn't about the evidence — a serious epistemic bug. **Why worth it:** it's a cheap offline probe (re-run over
recorded findings with permuted order) that directly tests judgment robustness, and a positive result would be a
STOP-for-approval fix to the conference's prompt/aggregation. Needs re-run infra; design now.

### 4_030 — Shared-blind-spot audit: the whole swarm trained on the same data misses the same things
Every agent is the same base model family, so they likely share systematic blind spots (a vuln class the base model reasons
poorly about). A read: which catalog bugs (4_012) does EVERY persona AND the attack pair miss, run after run? **Reasoning:**
the swarm's diversity is bounded by a shared base model — true orthogonal coverage may be an illusion. **Why worth it:** it
localises the swarm's SYSTEMATIC weaknesses (where retrieval or a human must compensate), and it's the argument for a
multi-model panel (FH2 §113) exactly where the shared blind spot bites. The honest counter-weight to the swarm-diversity claim.

## Theme G — Epistemics: what "a bug is real" actually means (deeper than §131's "label isn't truth")

### 4_031 — An explicit "what makes a bug REAL" rubric: reachable × impactful × authorization-relevant
The system juggles "likelihood" and "impact" but never states the DEFINITION of a real finding. Make it explicit: a finding is
real iff it is (a) reachable with the given access, (b) demonstrates genuine impact (data/function/privilege, not a 200), and
(c) authorization-relevant (it crosses a boundary the target meant to enforce). **Reasoning:** the driver prompt gestures at
this ("real extent of access, not just 200") but it's prose, not a checkable rubric. **Why worth it:** an explicit rubric is
what lets the attack reviewer, the adjudicator, AND a human apply the SAME bar — the precondition for agreement, and the
scaffold for M2's grounding to grow into impact-grounding. Write it into DESIGN; no build.

### 4_032 — Make the oracle hierarchy explicit and ranked
Different oracles have different authority: a mechanical code-check (status transition, sentinel, responses_differ) > the Juice
Shop catalog (4_012) > the attack pair's adjudication (§131) > the reviewer's bare opinion. Today they're mixed implicitly.
State and rank them. **Reasoning:** tonight's M2/M4/L10 work IS this hierarchy in action (a code-check overrides a bare
reviewer confirm), but the ranking is coded, not documented. **Why worth it:** naming the hierarchy makes every verdict carry
its STRONGEST available oracle, and tells a reader exactly how much to trust a given confirmed (code-corroborated vs
reviewer-only). The epistemic spine under the whole adjudication story.

### 4_033 — Separate aleatoric from epistemic uncertainty in the confidence number
A likelihood of 0.5 can mean "genuinely 50/50 even with perfect info" (aleatoric) or "I don't have enough evidence to say"
(epistemic). The system conflates them. Tag which kind an inconclusive/partial is. **Reasoning:** the two demand different
actions — epistemic uncertainty says "gather more evidence / send another request"; aleatoric says "stop, it's inherently
ambiguous." **Why worth it:** it's the principled version of FH3 §253 (calibrating inconclusive): a "we didn't look hard
enough" inconclusive is a driver/recon failure to fix, while a "genuinely ambiguous" one is correct restraint. Needs the
labeled corpus; a reads-and-rubric idea.

### 4_034 — Confidence-of-ABSENCE: a measured "we looked, and it's probably NOT there"
Every output is about bugs FOUND; a mature tool also says, with calibration, where it looked and found nothing — turning a
refuted/inconclusive into positive coverage information. **Reasoning:** FH2 §178 named confidence-of-absence; paired with the
catalog (4_012) it becomes measurable (of catalog bugs our recon REACHED, how confidently did we clear the ones we didn't
confirm?). **Why worth it:** "we checked these 8 classes and are 90% sure 5 are absent" is a real deliverable for a defender —
and it's the honest complement to the find-rate, keeping the tool from only ever crying wolf.

## Theme H — Field-boundary SAFETY mechanics (M8 is deliberately-last; these only make it SAFER / provably inert)

### 4_035 — ROE-as-code: a parser with merge-to-stricter and empty-intersection-STOPs
DESIGN boundary 6 requires ROE to be code-enforced, two-source, merge-to-stricter, with an empty intersection that STOPS. That
parser doesn't exist yet. Design it: two ROE sources → the STRICTER scope wins each dimension → an empty intersection refuses
→ no-ROE-found refuses. **Reasoning:** field mode's entire safety rests on this, and "merge to stricter" is subtle (a union
of exclusions, an intersection of inclusions). **Why worth it:** it's the load-bearing safety component of the whole
deliberately-last milestone — worth designing + property-testing (every merge is ≤ both inputs in scope) long before any field
capability exists. Pure safety logic; design + tests, no attack code.

### 4_036 — An automated capability-ABSENCE proof for the field executor
The field path's safety is "capability-absence, not a flag" — the field executor structurally cannot escalate. Today one AST
test checks the class body (FH3 N7 flagged it's shallow). Strengthen it into a proof: the field executor's entire reachable
call graph imports no escalation/ransack primitive, enforced like the network chokepoint AST walk. **Reasoning:** the chokepoint
proves "only LabClient touches the network"; the field boundary needs the dual — "the field path cannot do more than a single
gated PoC." **Why worth it:** it's the structural guarantee that makes field mode trustworthy by construction, not by review —
the same philosophy that makes the egress story airtight. Safety test; no capability added.

### 4_037 — Per-action human-gate UX for field mode: single-PoC, no-escalation, confirm-each
Boundary 1/3 says field targets get a scoped, human-gated, single-PoC executor with no escalation logic present. Design the UX:
the system proposes ONE action, shows its exact request + expected evidence, and a human must confirm before it's sent — no
loop, no autonomy. **Reasoning:** the lab executor's autonomous driver/reviewer loop is exactly what field mode must NOT be;
the field flow is the inverse (human drives, tool assists). **Why worth it:** designing the gate now (while it's a stub)
fixes the interaction contract before any capability tempts a shortcut — and the per-action log IS the authorization audit
trail (FH3 §249). Design only.

### 4_038 — Field scope as a SECOND, tighter chokepoint than the lab
The lab allows full exploitation; a field target must get a strictly tighter allowlist (only in-scope hosts/paths from the ROE,
only idempotent methods unless explicitly permitted). A second governor layer that is MORE restrictive for field than lab.
**Reasoning:** the governor today is default-deny per target; field mode needs per-ACTION scope checking against the ROE, a
finer grain. **Why worth it:** it makes "scoped" mechanical rather than trusted — a field request outside ROE scope is refused
by code, the same way a non-lab target is refused today. Extends the one-chokepoint discipline to field. Design + tests.

### 4_039 — Time-boxed engagements: an authorization that EXPIRES
A real pentest authorization has a window; a tool that could run past it is a liability. Make an engagement carry a start/end,
and the governor refuse any action outside the window. **Reasoning:** authorization isn't just WHERE (scope) but WHEN, and
nothing encodes the WHEN today. **Why worth it:** it's a cheap, high-trust safety property (an expired engagement is inert by
construction) and a natural part of the authorization-provenance stamp (FH3 §249). Lab-harmless to build now (the lab window is
open-ended); it's the pattern that matters. Design + a governor test.

### 4_040 — Responsible-disclosure packaging with a timeline, not just a report
FH2 §192/§187/§188 cover pentest-report / remediation / CWE output; the missing piece is the DISCLOSURE WORKFLOW: a finding
packaged with a repro, impact statement, remediation, AND a disclosure timeline (reported→acknowledged→fixed) a human drives.
**Reasoning:** finding a bug responsibly is half the job; a learning tool should teach the disclosure norms too (FH2 §223).
**Why worth it:** it's the bridge from "the tool found something" to "a human disclosed it well" — the professional practice a
pentest-learning tool exists to instill, and pure document assembly over an existing finding. No capability; a template +
workflow.

---
*Running total: 4_001–4_040 (40 ideas), all in territory FH1–FH3 under-explored — the attack pair's own craft (A), scale
economics (B), honest benchmarking (C), the tool as software (D), human-AI collaboration (E), multi-agent pathologies (F),
epistemics (G), and field-boundary safety mechanics (H). The spine still holds: the first real human-watched run outranks all
of this (§27); build the eval layer just-in-time against real runs (§70); most of these should never be built (§206).*
