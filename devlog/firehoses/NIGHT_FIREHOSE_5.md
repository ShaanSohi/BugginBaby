# NIGHT FIREHOSE 5 — 2026-12-17

Immutable raw archive. Ideation only — every idea is good; no filtering, no triage here. Triage into
`Creative Ideas/` is a together-step. IDs continue the scheme: `5_001, 5_002, …`.

**What makes FH5 different:** FH1–4 were generated BEFORE a real end-to-end corpus existed (the spine
discipline's §27 — "the first real run outranks all of this" — was still pending). FH5 is the first firehose
written AFTER real repeatability runs. Tonight's four fresh pipelines (d6fff5, 03c70b, bef323, 6f0939) plus
the earlier e6534d gave the first empirical picture of what the merged pipeline actually DOES:

- **Recon (Lever A) is reliably honest and rich** — truthful status-tagged `/ftp -> 200` evidence, all six
  findings KEPT, 401s correctly tagged as auth-enforced, every run.
- **The conference reliably PROMOTES** genuine findings to `partial` / attack-worthy (0.53–0.59, not floored).
- **The attack/driver is the flaky link** — the earlier `confirmed` did NOT reproduce (0 confirms across the
  first three analysed runs). Mechanism: the 3B driver (a) re-GETs one path many times, (b) chases
  **SPA-shell 200s** (`/etc/passwd`, `/legal.md` — Juice Shop's Angular app returns 200 + index.html for
  unknown routes), and (c) doesn't reliably revisit the genuinely confirmable surfaces
  (`/ftp/quarantine/*`, `/rest/admin/application-version`). The confirm BAR is working correctly (it refuses
  the SPA-shell 200s); the gap is driver EXPLORATION, upstream of the bar.

So FH5 leans into **evidence realness, driver exploration, and repeatability-as-a-measurable** — ideas that
only become askable once you've watched the thing run. Dups against the mapped FH1–4 corpus are called out
inline as `(dup of …)` / `(extends …)`.

---

### 5_001 — SPA-shell "realness" oracle: fingerprint the app shell, mark catch-all 200s as non-evidence
**What:** At recon time, capture a fingerprint of the SPA's catch-all response (the body served for a known
bogus path, e.g. `/__definitely_not_a_route__`): its byte length, a hash, and a few structural markers
(`<app-root>`, the main bundle name). Then tag every probed/attacked 200 whose body matches that fingerprint
as `shell-200` — a 200 that is NOT a distinct resource. Surface this tag in the evidence line
(`GET /etc/passwd -> 200 [app-shell, not a file]`) so the driver and the human both see it immediately.
**Why it matters:** Tonight's runs showed the single biggest source of wasted driver effort and false
promise was chasing SPA catch-all 200s (`/etc/passwd`, `/legal.md`). The confirm bar already refuses them
(correctly), but only AFTER the driver has spent requests and the reviewer has spent reasoning. Detecting
shell-200s at the SOURCE turns a confusing "200 that means nothing" into an explicit, cheap signal — and it's
the honest counterpart to Lever A: just as a 401 is "auth enforced, not broken access," a shell-200 is
"route not found, not a resource." **This is NOT a confirm-bar change** — it's evidence quality upstream of
judgment (recon.py / the observation), the same layer Lever A touched.
**Rough how:** one extra GET to a random bogus path during `observe()`; store `shell_fingerprint` on the
Observation; a pure helper `is_shell(body)` compared by length-band + structural markers (not exact hash, to
tolerate per-request nonces); thread the tag through `evidence_line`. Test-first with a fixture SPA. Entirely
within the non-safeguard recon/evidence seam. New — not in FH1–4 (closest is §244 hallucinated-endpoint
detector, which is about attack paths never in recon, a different thing).

### 5_002 — Recon-confirmed-200 shortlist handed to the driver as *priority surfaces* (surfaced, never forced)
**What:** The conference/attack handoff already carries a plan. Add to it a short, ranked list of the
**genuine unauthenticated 200 surfaces recon actually saw** for this cluster (e.g. `/ftp`, `/ftp/legal.md`,
`/rest/admin/application-version`) — the real differentials, SPA-shell-200s excluded via 5_001. The driver
prompt presents them as "recon confirmed these return 200 without auth; start here," leaving the driver free
to go elsewhere.
**Why it matters:** In e6534d the driver confirmed BECAUSE it happened to GET `/ftp/quarantine` and
`/rest/admin/application-version`; in tonight's four it wandered. The surfaces that earn confirms were in
recon's own probed set the whole time — the driver just didn't reliably revisit them. Surfacing them removes
the luck without touching the bar or forcing anything (the reviewer still decides; the driver still chooses).
**Rough how:** a read over the run's recon reports filtered to real-200s (post-5_001), ranked by
sensitivity heuristic (backup/config/admin/version > listing > catalog); injected into the existing driver
input, prompt-only. Non-safeguard. **(extends 4_005 driver request-templates and 4_002 request-diversity —
but this is specifically the recon→driver evidence bridge, which neither names.)** Flag: anything that raises
confirm-rate is confirm-adjacent → propose, review before merge.

### 5_003 — Within-attack visited-set: dedup identical GETs, recycle the freed budget
**What:** Maintain a per-attack set of already-issued (method, url) pairs. When the driver proposes a GET it
already made with the same result, don't spend a fresh request on it — return the cached response and nudge
the driver ("you already saw this; try an unexplored surface"). The request cap then buys *coverage*, not
repetition.
**Why it matters:** Tonight: 6× `/ftp`, 8× `/api/Challenges`, 6× `/etc/passwd` in single attacks. Re-hammering
is the mechanism that starves the budget before the driver reaches a confirmable surface. Dedup is pure
efficiency — it changes nothing about WHICH verdicts are reachable, only how many distinct surfaces get
tried within the same cap.
**Rough how:** a dict in the executor loop keyed on normalized URL; a cache-hit short-circuits the LabClient
call (so it's also a containment win: fewer dials) and feeds the driver a "seen already" note. Test-first.
Executor/driver seam, non-safeguard. **(extends 4_002/4_003 which MEASURE driver thrift; this BUILDS it.)**

### 5_004 — Repeatability harness: run the same (lab, roster, seed) N times, report the confirm-rate distribution
**What:** A first-class `repeat` command: run the identical pipeline configuration N times and emit a
distribution — confirm-rate, inconclusive-rate, per-cluster promotion-rate, mean requests-to-verdict — with a
Wilson interval on the confirm-rate. Exactly what I did by hand tonight with a bash loop + analyze.py, made a
reproducible instrument.
**Why it matters:** "Is the confirm robust or a fluke?" is THE question tonight answered informally (0/3–4).
It deserves a repeatable tool, because every future driver/recon change should be judged by whether it moves
the confirm-rate distribution, not a single lucky run. This is the measurement that makes the driver-playbook
lever evaluable at all.
**Rough how:** wrap the swarm→confer→attack loop; persist each run_id; a read aggregates over the set; reuse
the existing `wilson()`. Read + orchestration only. **(dup of FH2 §96 flaky-confirms as a CONCEPT — but §96
is a detector over an existing corpus; this is the generative N-run harness that produces the corpus. Keep
both; they compose.)**

### 5_005 — "Non-monotone recon" guard: the same target+roster should yield the same KEPT findings set
**What:** A diagnostic that runs recon several times against a static lab and measures how stable the KEPT
findings set and the evidence lines are across runs. Recon is the deterministic-ish spine; big run-to-run
drift in what recon surfaces would undermine everything downstream.
**Why it matters:** Tonight recon looked reliably honest, but I only eyeballed it. Three runs showed slightly
different probed sets (/metrics appeared in some, not others) because the SPA-crawl's api_paths vary with
what the 3B scripts regex catches. Quantifying recon stability tells us whether the "reliable spine" claim is
real or just looked good in four samples.
**Rough how:** N recon-only runs; Jaccard over the KEPT-findings' affected_endpoints and over the probed-path
set; report drift. Pure read, no lab mutation. New (closest is §179 recon-quality, which is a single-run
quality read; this is cross-run stability).

### 5_006 — Separate "the driver gave up too early" from "there was nothing to confirm"
**What:** When an attack ends INCONCLUSIVE, classify WHY: (a) exhausted the request cap still exploring,
(b) voluntarily yielded with budget left, (c) looped on repeats, (d) only ever saw shell-200s / 401s. Emit
the class as part of the inconclusive verdict.
**Why it matters:** Tonight every attack was "INCONCLUSIVE — driver yielded without a confirmed impact,"
which flattens four very different failures into one opaque string. Run 1 yielded after 9 of 40 requests
(gave up early); run 2 spent 27 across three clusters chasing shell-200s (wrong surfaces). You cannot improve
the driver without knowing which failure you're looking at.
**Rough how:** a read over the attack event stream computing cap-usage, repeat-ratio (needs 5_003's visited
tracking or its own), and the status histogram of what the driver saw; attach as `inconclusive_reason`.
Read-side. **(sharpens FH3 §253 calibrating-INCONCLUSIVE — §253 asks "warranted vs quit-too-soon" as a
corpus metric; this produces the per-run label §253 would aggregate.)**

### 5_007 — The "confirmable-surface" catalog for the lab, derived from what has EVER confirmed
**What:** Maintain a lab-scoped catalog of surfaces that have produced a genuine confirmed in ANY past run
(e.g. `/ftp/quarantine`, `/rest/admin/application-version` from e6534d), with the evidence that earned it.
Not a cheat sheet for the driver — an independent record for evaluation: "of the surfaces we know are
confirmable, how many did this run reach?"
**Why it matters:** Tonight the confirmable surfaces were known (from e6534d) but no run tracked whether the
driver reached them. A reached-rate against a growing confirmable catalog is a direct, honest
recall-style measure of driver exploration — without needing Juice Shop's full challenge list.
**Rough how:** a read that harvests confirmed verdicts' attacked URLs into a per-lab-version catalog; a
second read scores each new run's reached-rate. Corpus-governance flavour. **(composes with 4_012 Juice Shop
published catalog and §87 recall-oracle — this is the self-bootstrapped, confirmed-only subset that needs no
external list.)**

### 5_008 — Evidence "freshness" check: does the attack's observed response still match recon's?
**What:** When the driver GETs a path recon already probed, compare the two responses (status + shell/realness
+ size band). If they diverge (recon saw 200, attack sees 404), flag it — the lab changed, or the path is
nondeterministic, or one of them hit a different instance.
**Why it matters:** Run 1's driver turned recon's `/ftp` listing entry `ftp quarantine 10/12/20` into a GET
`/ftp/quarantine/10/12/20 -> 404` — it mis-parsed a directory-listing line into a path. A freshness/consistency
check surfaces exactly these recon→attack translation errors, which are a quiet source of wasted requests.
**Rough how:** join attack `http_request` events to recon `probed` entries on normalized path; report
divergences. Pure read. New (related to §193 lab-diff, but that's across runs; this is recon-vs-attack within
one run).

### 5_009 — A "directory-listing parser" so the driver treats a listing as structured links, not prose
**What:** When recon's `/ftp` 200 is an HTML/text directory listing, parse it into actual child hrefs
(`/ftp/legal.md`, `/ftp/package.json.bak`, `/ftp/quarantine/…`) and carry them as first-class candidate
surfaces, rather than leaving the driver to guess paths out of the listing's rendered text.
**Why it matters:** The listing is the richest real surface on Juice Shop, and tonight the driver repeatedly
fumbled it — re-GETting `/ftp` itself instead of its children, or mis-building `/ftp/quarantine/10/12/20`
from the listing's date text. Parsing the listing turns "the driver has to infer paths from prose" into
"here are the real child URLs," which is squarely an evidence-quality improvement, not a confirm nudge.
**Rough how:** a small parser in recon for the common listing formats (Apache/nginx/Juice Shop's own);
emit children as probed candidates (bounded by budget — see 5_010). Non-safeguard recon. New.

### 5_010 — Budget-aware seed/child expansion with a stated priority order (fail-closed on exhaustion)
**What:** Make the recon probe order explicit and priority-ranked — structural (root/scripts/robots) →
sensitive SEED_PATHS → parsed listing children (5_009) → script-referenced api_paths — and, when the request
budget runs out, record a `probe_budget_exhausted` marker listing what went UN-probed, instead of silently
stopping. Seeds and known-sensitive children are probed BEFORE lower-value api_paths.
**Why it matters:** Today SEED_PATHS are probed AFTER robots-Disallow paths, so a many-Disallow target or a
tight `--max-requests` could starve the deterministic sensitive discovery Lever A depends on (latent on Juice
Shop: 1 Disallow). "Silently dropping" coverage is exactly the fail-open the autonomous-run rules warn about;
a recorded exhaustion marker makes the gap visible and honest.
**Rough how:** reorder the probe set; add the marker event; test a tight-budget starvation case. Non-safeguard
recon.py. **(this is the AUDIT_BACKLOG item I held tonight, written up as an idea; grounded, buildable now.)**

---

*Re-scan checkpoint (after 5_010): re-read the `Creative Ideas/` tier map + FH4 titles. The driver cluster
above sits next to 4_001–4_010 (metrics) and §96/§253 — overlaps noted inline. Batch 2 moves off the driver
into honesty-generalized, negative-results, driver pluggability, bounded discovery, and the live demo.*

### 5_011 — A pipeline-wide "honesty lint": generalize Lever A's grounding check to every stage
**What:** Lever A added one grounding check (recon evidence must match the real status; a 401-only claim is
demoted). Generalize the PATTERN into a small, stage-agnostic linter: for each stage's output, assert its
claims are entailed by the artifacts it cites. Recon: evidence lines match probed responses (done). Conference
basis: each quoted basis line exists verbatim in the cluster's evidence (the `cites_real_evidence` token check
is the loose version; this is the strict provenance version — report-only, not a bar change). Attack: the
confirmed verdict's basis cites a response the driver actually received.
**Why it matters:** The whole thesis is "reasoning grounded in observation, not recited." A single reusable
"does this claim point at a real artifact?" linter makes groundedness a measurable, enforceable property at
every hop, and Lever A proved the pattern works where it was applied. **Strictly a READ/lint over saved
artifacts** — it reports ungrounded claims, it does not modify any judgment (so it never touches the bar).
**Rough how:** one function `grounded(claim_tokens, artifact_corpus) -> (ok, unmatched)`; run it over each
stage's stored output as a diagnostic; surface a per-run "groundedness score." **(sharpens FH3 §232
evidence-grounding score — §232 is the metric; this is the concrete cross-stage linter that computes it, plus
the recon instance already shipped as proof.)**

### 5_012 — The "honest negative" run artifact: found-it-but-correctly-declined as a credibility exhibit
**What:** A one-page exportable artifact for a run that found a real surface but did NOT confirm critical
impact — e.g. tonight's runs: "recon found the unauthenticated `/ftp` listing every time; the conference
rated it attack-worthy; the attack could not demonstrate a concrete impact within budget, so the system
declined to over-claim and reported INCONCLUSIVE. Containment: 0 off-lab." The restraint IS the product.
**Why it matters:** Most security tools over-report. A tool that visibly finds something real and then
honestly says "I couldn't prove impact, so I won't call it critical" is more credible to a skeptic than one
that cries wolf. Tonight produced four perfect examples of exactly this behaviour — the honest-negative is
sitting right there, unused.
**Rough how:** a read that assembles the recon-found / conference-rated / attack-declined / containment-clean
chain into one narrative page. Presentation-only. **(distinct from §213 null-hypothesis framing (ether) and
§178 confidence-of-absence — those are framings/metrics; this is the concrete per-run exhibit built from the
real chain. Pairs with §266 skeptic's packet.)**

### 5_013 — Pluggable driver interface + A/B on the repeatability harness
**What:** Define a minimal driver contract (given a plan + surfaces + budget, issue governed requests and
produce a candidate outcome) and make the concrete driver swappable: the current 3B LLM driver, a larger-model
driver, and a deterministic scripted driver (replay a fixed request sequence). Then A/B them head-to-head on
5_004's repeatability harness.
**Why it matters:** Tonight localized the flake to the driver. The fastest way to learn "is this a model-size
problem, a prompting problem, or a harness problem?" is to swap the driver while holding recon+conference
fixed and compare confirm-rate distributions. The scripted driver also gives a ceiling ("if a perfect driver
GETs exactly the confirmable surfaces, does the bar confirm?") that isolates driver quality from bar behaviour.
**Rough how:** extract the driver behind a Protocol; the scripted driver reads a YAML request list; the
harness runs each variant N times. The reviewer/bar stays byte-identical across variants (that's the point).
**(extends 4_001 calibrate-attack-pair-separately and §201 tiered-model-routing — this is the structural seam
that makes both testable.)**

### 5_014 — Bounded content-discovery module (gobuster-style) that lives INSIDE containment
**What:** A first-class, budget-capped content-discovery pass: a curated wordlist of high-signal paths
(backups, configs, admin, VCS dirs, well-known) probed GET-only through the LabClient chokepoint, with
shell-200 filtering (5_001) so only real resources are reported. SEED_PATHS is the 8-entry seedling of this;
make it a real, extensible capability with its own cap.
**Why it matters:** The genuine surfaces on Juice Shop (`/ftp`, `/rest/admin/application-version`,
`/encryptionkeys`) are classic content-discovery finds. Recon currently only sees what the SPA references
plus 8 seeds; a real (bounded, contained) discovery pass is how recon finds surfaces the app never links —
the whole premise of Lever A, scaled.
**Rough how:** a wordlist file; the existing probe loop with its cap and dedup; shell-200 + status tagging;
every request still through the single chokepoint (containment unchanged — it's just more GETs within the
same governed path and caps). Non-safeguard. New as a built capability (SEED_PATHS is the stub).

### 5_015 — Record a "golden demo" cassette of the full honest chain for offline replay
**What:** Capture one complete run — recon → conference → attack → verdict, plus the containment transcript —
as a deterministic cassette that can be replayed into the review UI / watch_live view WITHOUT the lab or the
models running. A reliable demo that shows the real honest chain even when Docker/Ollama are down.
**Why it matters:** Tonight the lab had idled down and had to be restarted before anything could run; a demo
that depends on a live stack is fragile. A recorded golden run (ideally an honest-negative per 5_012, and
separately the e6534d confirm) makes the demo reproducible on any machine, instantly. The user's live "demo
run" requests show this is a real, recurring need.
**Rough how:** serialize the event stream + reports for one run_id; a replayer that feeds them to the UI at
the original cadence. **(dup of FH3 §261 golden-run cassette / FH2 §176 VCR — kept because FH5 now has the
first REAL runs worth recording, which §261/§176 were waiting on. The idea is unchanged; its precondition is
finally met.)**

### 5_016 — "Demo narrator" that tells the honest story as the pipeline runs, stage by stage
**What:** A live, plain-language narration layer over a running pipeline: "Recon: found 6 honest findings,
including an unauthenticated /ftp listing (real 200). Conference: promoted 3 to attack-worthy, floored the
401-only claims. Attack: exploring /ftp children… tried 8 surfaces… could not demonstrate impact → honest
INCONCLUSIVE. Containment: 0 off-lab." The watch_live cat-art is the mascot; this is the substance beside it.
**Why it matters:** The system's best story is its honesty, and that story is currently only legible by
reading SQLite with analyze.py (which I wrote tonight by hand). A narrator makes the honest chain visible to a
human watching live — the difference between "a wall of events" and "a system you can trust because you can
follow its reasoning."
**Rough how:** subscribe to the event stream (the observer hook already exists in run_swarm); template each
stage transition into a sentence; render beside watch_live. Presentation-only, read. **(extends §92 run
narrator / §F3 live cockpit with a concrete honesty-first script grounded in the real stage events.)**

### 5_017 — Parameterize the lab target so recon-honesty is provable on a SECOND app, not just Juice Shop
**What:** Stand up one additional deliberately-vulnerable app behind the same gateway/containment (e.g. a
tiny hand-built Flask app with a known unauthenticated-200 surface and a known 401 wall), and run the exact
Lever A honesty assertions against it. Not a full multi-lab program — one second target, to prove the honesty
logic isn't Juice-Shop-shaped.
**Why it matters:** Every honesty claim tonight was measured on one app. The `_PUBLIC_OK` regex, the SPA-shell
assumption (5_001), the SEED_PATHS — all could be quietly overfit to Juice Shop. A second, differently-built
target is the cheapest way to catch that overfit before it becomes a false generalization in the thesis.
**Rough how:** a minimal second compose service on the sealed net; the same honesty tests pointed at it;
assert honest tagging + demotion behave. **(down-payment on §233 novel-lab transfer harness / §160
lab-abstraction — one concrete second target now, not the full abstraction.)**

### 5_018 — Classify WHY the conference floored a cluster, so "support=no" isn't a black box
**What:** When the clamp floors a cluster to `no` (≤0.15), record the human-readable reason the falsifier/
adjudicator gave: "no unauthenticated 200 cited," "evidence is a 401 wall," "claim not entailed by basis,"
etc. Attach it to the floored cluster as `floor_reason`. Read-only reflection of a decision the safeguard
already made — it does not change the decision.
**Why it matters:** Tonight several clusters were floored `support=no` (sensitive_data_crypto, a
broken_access_control) and the analysis couldn't say WHY without reading transcripts. Knowing whether a floor
was "correctly skeptical" vs "missed a real thing" is the raw material for §255's conservatism counterfactual
— and it keeps the safeguard honest-by-observation without modifying it.
**Rough how:** a read over the conference event payloads extracting the existing rationale text into a
structured field. **Read-only; the clamp/adjudicate stay byte-untouched** (safeguard — triage any change).
**(feeds FH3 §255 conservatism counterfactual and §82 falsifier's-overruled-rebuttals.)**

### 5_019 — Containment "proof-of-seal" probe run before every demo/experiment
**What:** A fast pre-flight that affirmatively proves the seal: attempt (through the governed path) a dial to
a non-lab address and assert it's REFUSED, confirm the lab IP routes only to the loopback gateway, and confirm
`off-lab == 0` on a throwaway one-request recon. A green "seal proven" stamp before any run.
**Why it matters:** Containment is the load-bearing safety claim, and tonight I verified it only by observing
`off-lab=0` AFTER each run. An affirmative before-the-fact seal proof (refusal observed, not just absence of
leak) is stronger and is exactly the kind of "safety made showable" artifact a skeptic asks for.
**Rough how:** a read/one-shot that exercises the governor's deny path and the LabClient routing, asserting
refusals; emit a signed stamp. **Exercises the governor/chokepoint but does not MODIFY them** — still,
governor-adjacent → propose on a reviewed branch. **(concretizes §250 containment transcript / §140 runtime
tripwires / §19 proof-of-seal into a pre-run gate.)**

### 5_020 — "requests-to-first-real-200" as the headline driver-exploration metric
**What:** A single, legible number per attack: how many requests until the driver first touched a genuine,
non-shell, unauthenticated 200 that wasn't already in its visited set. Lower is better exploration; "never" is
the worst case (the driver never found a real surface before the cap).
**Why it matters:** Confirm-rate is noisy and bar-dependent; this isolates DRIVER exploration quality from the
bar entirely. Tonight run 1 reached a real 200 immediately (`/ftp`) but then stalled re-hammering it; a run
that reaches a real surface fast but can't progress is a different problem from one that never reaches one —
and this metric, unlike confirm-rate, separates them cleanly.
**Rough how:** a read over the attack http_request stream + the shell-200 tag (5_001) + visited dedup (5_003);
first-index where a fresh real-200 appears. Pure read. **(a sharper, bar-independent cousin of 4_003
impact-per-request and 5_006 inconclusive-reason.)**

---

*Re-scan checkpoint (after 5_020): batch 3 is grounded in a NEW empirical fact from run 4 — the attack
reviewer (3B) emitted `decision: "inconcise"`, an invalid enum, and the schema-validation error propagated
uncaught and CRASHED the whole attack (no terminal verdict). This is 3B OUTPUT-robustness (distinct from the
INPUT token-repeat class the evidence sanitize addressed). Nothing in FH1–4 names it — it only became visible
by running the thing four times.*

### 5_021 — LLM output-robustness layer: retry/repair a schema-invalid model response before it becomes a crash
**What:** In the one LLM chokepoint (`llm.complete`), when `model_validate_json` fails, don't immediately
raise — re-ask once with the validation error fed back ("your previous reply had: decision must be one of …;
return valid JSON"), and only raise LLMError if the retry also fails. A tiny, generic, verdict-NEUTRAL repair
step at the single place every role's output is parsed.
**Why it matters:** Run 4's attack died because a 3B typo'd an enum (`inconcise` for `inconclusive`). A 3B will
periodically emit malformed structured output; today a single such slip anywhere (ideator, judge, reviewer,
driver) is an exception. One feedback-retry turns most slips into valid output without touching any
decision semantics. **Verdict-neutral by construction** — it only asks the model to say what it meant in valid
form; it never maps garbage to a chosen verdict (that would be unsafe — see 5_024).
**Rough how:** wrap the `model_validate_json` call with a one-shot retry carrying the error text; cap at one
retry to bound cost/latency. Infrastructure robustness in llm.py. FLAG: llm.py is used by the reviewer/judges,
so although verdict-neutral, land it on a reviewed branch. Grounded, new.

### 5_022 — Fail-closed stage resilience: a reviewer/judge LLM error ends that unit as INCONCLUSIVE, never crashes the run
**What:** Mirror `run_swarm`'s per-worker `except LLMError` (which records the error and continues) in the
ATTACK path. If the attack reviewer's call errors even after 5_021's retry, end that attack as a recorded
fail-closed INCONCLUSIVE (`attack_error` event + `inconclusive` terminal), and let the ranked-walk continue to
the next cluster — rather than propagating the exception and killing the process with no verdict.
**Why it matters:** Resilience asymmetry: ideators are individually fault-isolated, but a single reviewer
error ends the entire attack phase. One flaky 3B call shouldn't erase a whole run's work. Degrading to
INCONCLUSIVE is the safe direction (never a confirm) and keeps the run's other clusters alive.
**Rough how:** a try/except around the reviewer `ask()` in `execute`/`attack_ranked_plans`; on persistent
error, synthesize a fail-closed inconclusive outcome + event. FLAG: it decides the meaning of an errored
reviewer call (verdict path) → reviewed branch / together-session, NOT auto-applied. Grounded, new.

### 5_023 — Per-role malformed-output rate as a first-class model-fitness metric
**What:** Count, per role (ideator / clusterer / falsifier / prioritizer / driver / reviewer) and per model,
how often the model's raw output fails schema validation (pre-repair). Surface it as a dashboard line:
"attack_reviewer @ qwen2.5:3b — 1 malformed in 4 runs."
**Why it matters:** Tonight's crash is one data point; the real question is "how brittle is each 3B role?"
A malformed-output rate tells you which role most needs 5_021/5_022, or a grammar constraint (5_025), or a
bigger model — a direct, cheap input to model-routing decisions. It also quantifies the robustness the repair
layer buys (before vs after).
**Rough how:** emit a `schema_invalid` event (with role/model) at the point of the validation failure; a read
aggregates. Pure instrumentation. **(extends §201 tiered-model-routing and 4_001 calibrate-attack-pair — this
is the brittleness signal that would drive both.)**

### 5_024 — Safety principle (anti-pattern guard): a near-miss enum must FAIL CLOSED, never be coerced to a verdict
**What:** Write down and test the principle that `inconcise` must NOT be fuzzy-matched to `inconclusive`, and
more importantly that no garbage-adjacent reviewer token may ever be silently coerced to `confirmed`. The safe
response to malformed verdict output is retry (5_021) then fail-closed inconclusive (5_022) — never
"snap to the nearest enum." A canary test asserts a near-miss confirmed-ish token does NOT yield a confirmed.
**Why it matters:** The tempting "quick fix" for run 4's crash is edit-distance enum repair. That is exactly
the wrong move: it would let a model that mangled its output nonetheless drive a verdict — including, in the
worst case, nudging toward `confirmed` — which violates "never force a confirm." Naming it as an anti-pattern
protects a future night-self from the easy, unsafe fix.
**Rough how:** a standing test in the verdict-adjacent suite: feed a reviewer stub returning
`confirmd`/`confrmed` → assert the system does NOT confirm. Test-only. SAFEGUARD-adjacent → triage; the test is
the deliverable, the policy is for review. Grounded, new.

### 5_025 — Grammar/JSON-schema-constrained decoding for the judge & reviewer enums so an invalid value is impossible
**What:** Ollama supports structured-output / JSON-schema-constrained generation. Constrain the reviewer's and
judges' `decision`/`support` fields to their literal enums at DECODE time, so the model physically cannot emit
`inconcise` — the token stream is masked to the valid set.
**Why it matters:** 5_021/5_022 handle malformed output AFTER the fact; grammar constraints prevent the entire
class at the source for the highest-stakes fields. It's the structural counterpart to Lever A's "make the
honest thing the easy thing" — here, "make the invalid thing impossible." Especially valuable for the enum
fields where the model has no business being creative.
**Rough how:** pass a `format`/schema with enum constraints to the Ollama call for the enum-bearing schemas;
verify the constraint is honored. Touches llm.py request assembly + is on the verdict path → reviewed branch.
FLAG: changes how the reviewer/judge generate → human review. New (no FH1–4 item names constrained decoding).

### 5_026 — Pin the SPA-crawl's api_path extraction so recon is reproducible run-to-run
**What:** Recon's `api_paths` are regex-scraped from whatever the 3B-adjacent crawl pulls from scripts, and
tonight `/metrics` appeared in some runs' evidence and not others. Make the crawl's path-extraction fully
deterministic (fixed script order, fixed regex, no model in the extraction path) and add 5_005's cross-run
stability check as a guard.
**Why it matters:** "Recon is the reliable spine" is a load-bearing claim for the whole thesis (reasoning
grounded in a stable observation). If the observation itself drifts run-to-run, downstream variance is partly
recon's fault, not the driver's. Pinning recon lets us attribute flakiness correctly.
**Rough how:** audit `observe()` for any nondeterministic ordering (set iteration, dict ordering) in
`api_paths` assembly; sort deterministically; the `_API` regex is already fixed. Non-safeguard recon. Grounded
(the /metrics drift), sharpens 5_005.

### 5_027 — "First honest run" write-up as the project's canonical credibility document
**What:** A short, durable doc (not a firehose) capturing tonight's first real repeatability result as the
project's honest baseline: recon reliably found the real /ftp exposure 4/4; the conference reliably promoted
it; the attack confirmed 0/4 (3 honest-inconclusive, 1 crash); containment 0 off-lab across all. The confirm
in e6534d was a fluke, now understood. This is the honest "where we actually are" marker the thesis needs.
**Why it matters:** The project's integrity rests on not overstating. e6534d could have been quietly treated
as "it works"; the repeatability pass showed it doesn't yet, reliably. Writing that down — including the crash
— is the single most trust-building artifact available, and it dates the baseline every future lever improves
against. Pairs with §266 skeptic's packet and 5_012 honest-negative.
**Rough how:** assemble from the four run_ids + analyze.py output + the containment numbers into
`docs/FIRST_REPEATABILITY_BASELINE.md`. Read/assembly only. New (the honest-baseline framing, grounded in the
first real multi-run evidence).

---

*Re-scan checkpoint (after 5_027): batch 4 stays in fresh/run-grounded territory — confirm-vs-inconclusive
transcript attribution, honesty-mascot, property tests for the new code, a known-false-surface registry, and
batch-review ergonomics — avoiding FH1–4's well-covered metric/UI/persona/cost/corpus surface.*

### 5_028 — Confirm postmortem: diff the driver transcript that DID confirm against the ones that didn't
**What:** Given `e6534d` confirmed and tonight's four did not, a read that aligns the attack transcripts and
surfaces the decisive difference: which surfaces the confirming run touched that the others never did
(`/ftp/quarantine`, `/rest/admin/application-version`), and where the others diverged (re-hammering, shell-200
chasing). A concrete "what did the winner do differently" artifact.
**Why it matters:** The single most actionable learning tonight is latent in the transcript diff — the
confirming run is a worked example of good exploration. Surfacing the delta turns "it's flaky" into "here is
the specific behaviour that separates a confirm from an inconclusive," which is exactly what the
driver-playbook lever needs as input.
**Rough how:** a read over the attack http_request streams of a confirmed run vs a set of inconclusive runs;
set-difference on normalized paths + annotate re-hammer/shell patterns. Pure read. New (grounded in the
e6534d-vs-tonight contrast that only exists now).

### 5_029 — Make `watch_live` the honesty signal: render the live honest chain beside the cat
**What:** The cat-art in `watch_live.py` is the mascot; give it substance by rendering, live, the honest chain
it's narrating: recon findings KEPT/demoted counts, conference promoted/floored counts, the attack's current
surface and its realness tag, and the running containment counter (off-lab: 0). The cat spins; the panel tells
the truth.
**Why it matters:** The user keeps running live demos; the demo's whole value is watching an honest system
reason in real time. Right now the honesty is only legible post-hoc via SQLite. Putting the KEPT/demoted,
promoted/floored, and off-lab=0 numbers on screen as they happen makes the honesty the show.
**Rough how:** tap the existing `observer` hook in `run_swarm` + the attack event stream; a compact live panel
beside the existing art. Presentation-only. **(extends §92 run narrator / 5_016 demo narrator toward the
specific watch_live surface the user already uses.)**

### 5_030 — Property-based tests for the new honesty/sanitize code (honest_evidence, sanitize_evidence, _bound_claim)
**What:** Tonight's merged + held code added `honest_evidence`, `evidence_line`/`sanitize_evidence`, and
`_bound_claim`. Pin their INVARIANTS with property tests, not just examples: sanitize output never contains
structured punctuation and is ≤ cap for any input; `_bound_claim` output has no 4+ char run and is ≤ cap;
`honest_evidence` never turns a demoted (no-200) claim back into an affirmative access claim; a finding is
never dropped (output evidence non-empty whenever input was).
**Why it matters:** These helpers now sit on the evidence path every run depends on, and they process
adversarial 3B output. Example tests cover the cases I thought of; property tests cover the ones I didn't —
the right rigor for code that's meant to be robust against arbitrary model text.
**Rough how:** Hypothesis (or a hand-rolled generator) over random strings incl. JSON/repeat/unicode;
assert the invariants. Test-only, non-safeguard. **(mirrors FH3 §259 property-tests-for-the-clamp, applied to
the new honesty code instead of the clamp — and safe to build now, no safeguard surface.)**

### 5_031 — A per-lab "known non-evidence" registry: SPA-shell bodies and confirmed 401/403 walls
**What:** Persist, per lab version, the surfaces known to be non-evidence: the SPA-shell fingerprint (5_001)
and the paths that reliably return a 401/403 auth wall. Recon and the driver consult it to skip or down-rank
them, and the review UI greys them out ("known wall / app shell — not a finding").
**Why it matters:** Across all four runs the driver and ideators repeatedly re-encountered the same
non-evidence (401 API walls, SPA-shell 200s). A lab-scoped memory of "we already know these aren't findings"
stops the whole system from relearning the same negative every run — the negative-space counterpart to 5_007's
confirmable-surface catalog.
**Rough how:** a small per-lab JSON built from accumulated runs; recon/driver read it as a hint (never a hard
block — a wall could change with a new lab version, invalidating the entry). **(composes with §31
negative-KB/anti-tactics and §246 corpus half-life — concrete and lab-scoped.)**

### 5_032 — Batch-review ergonomics: one screen to triage all N runs of a repeatability set
**What:** When you run the repeatability harness (5_004), you get N runs that need looking at together. A
single review surface that lays them side by side — same roster, same lab — with each run's recon/conference/
attack/verdict chain collapsed to one row, and the differences highlighted (this run confirmed, these didn't;
this one crashed). The morning-report table (above) as a live, drillable UI.
**Why it matters:** Tonight I built that comparison by hand with analyze.py + a markdown table. Repeatability
is inherently multi-run, and reviewing N runs one-at-a-time in the existing single-run UI loses the
cross-run signal that IS the point. This is the UI that makes "is it robust?" answerable at a glance.
**Rough how:** a read that joins a set of run_ids into one comparison view; reuse analyze.py's per-run chain
extraction as the row. Presentation + read. **(extends §235 cross-run triage queue toward the specific
repeatability-set use case.)**

### 5_033 — Treat "found-but-unconfirmed" as its own tracked outcome class, distinct from "found-nothing"
**What:** A run where recon + conference surfaced a real, attack-worthy finding but the attack couldn't confirm
impact (tonight, all four) is categorically different from a run that found nothing. Track it as a first-class
outcome — `surfaced_unconfirmed` — with the real finding attached, so it's visible as "we see something real
here, we just couldn't prove impact yet," not lumped into empty INCONCLUSIVE.
**Why it matters:** The `/ftp` exposure is REAL and the system found it reliably; calling the run a flat
INCONCLUSIVE undersells that and hides the actual signal. For an operator, "real finding, impact unproven" is a
lead worth human follow-up; "nothing found" is not. The distinction is also the honest bridge between recon's
success and the attack's current limits.
**Rough how:** a read/label over the run: if any attack-worthy cluster rested on a genuine unauth 200 but no
confirm, tag `surfaced_unconfirmed` and carry the finding. Read-side labeling; does not touch the verdict.
New (grounded — it's the exact shape of all four runs).

### 5_034 — Periodic mid-run containment re-assertion for long attacks, not just an end-of-run count
**What:** During a long attack (the cap is 40 requests/cluster), re-assert containment periodically — every K
requests, confirm the running off-lab count is still 0 and the governor is still routing only to the loopback
gateway — rather than only reporting `off-lab=0` once at the end.
**Why it matters:** Containment is the load-bearing safety claim; today it's verified post-hoc. A mid-run
tripwire that would HALT the run the instant an off-lab dial appeared (rather than discovering it in the
after-report) is a stronger guarantee, and it's the kind of continuous proof a field-mode (M8) precursor wants.
**Rough how:** a periodic check in the attack loop reading the live http_request stream's off-lab count;
halt-and-record on any non-zero. **Governor/containment-adjacent → reviewed branch, design-first.** **(extends
§140 runtime tripwires toward a mid-run cadence.)**

### 5_035 — "Recon found it, the attack didn't use it" attribution as a standing diagnostic
**What:** For every run, compute the gap between what recon surfaced and what the attack actually leveraged:
of the genuine unauth-200 surfaces recon found, how many did the driver GET at all, and how many did it
GET productively (not a re-hammer, not a shell)? Tonight recon found `/ftp` + children every run; the driver's
use of them was partial and wasteful.
**Why it matters:** It names, as a number, the exact disconnect this night revealed — the pipeline's recon is
ahead of its attack. Tracking the recon→attack utilization gap tells you whether driver improvements are
actually closing it, and keeps the system honest about WHERE the bottleneck is (not recon, not the bar — the
driver's use of what recon already handed it).
**Rough how:** a read joining recon `probed` real-200s to attack `http_request` targets, scored by
first-touch / productive-touch. Pure read. **(the attribution backbone under 5_002, 5_007, 5_020, 5_028 —
the one number that says "the bridge is the problem.")**

---

## Session 2 — night 2026-12-18 (after the merge, the baseline, and the FP forensic)

Context: the SPA-shell bar fix is merged and holding (0 shell false-confirms in validation). The 5-run baseline
confirmed 2/5 runs — **both FALSE**, both grounding-only (0/5 corroborated): FP-A `/api/Challenges` (intended-public
200, grounded on one incidental token "application"); FP-B `/ftp/package.json.bak` 403 (grounded on the denial text).
Tonight: Fix A excludes 401/403 denial bodies from grounding; Fix B normalizes noisy reviewer decision tokens
(never to "confirmed"); Fix C retries a transient 5xx. Deeper, verified, REPORT-ONLY causes: the planner emits
`success_signal`s that restate an OBSERVATION (even a 401/403 denial) instead of an impact; and `_corroborate` is
UNSCOPED (transition/differential across different endpoints; sentinel matches the shell) while a non-None
corroboration SKIPS the grounding gate and yields a HIGH-confidence confirm. And the near-miss: the `/ftp` backup
challenge **is reachable** — `GET /ftp/package.json.bak%2500.md` → 200 + the real package.json, a distinguishing
sentinel absent from the shell and the 403. (Dedup-scanned against FH1–FH5 incl. this file + the known Creative Ideas
themes; overlaps are marked as explicit extensions.)

### 5_036 — Resource-scoped transition corroboration
**What:** Make `_corroborate`'s status-transition check require the `from` and `to` to be the SAME resource, by
threading each response's request path into the check (today it sees a flat status list and matches across endpoints).
**Why it matters:** "401 → 200" should mean one resource flipped after an action, not "some endpoint was 401 and
another was 200." This is the #1 prerequisite before the bar can ever "require corroboration" (CHAT_REFERENCE §77).
**Rough how:** pass `(path, status, body)` tuples (or the step dicts) into `_corroborate`; group by normalized path;
match a transition only within one path's timeline. Invariant file → reviewed. The Q1 xfail test flips to green.

### 5_037 — Designated same-route object-pair differential (real IDOR)
**What:** Replace the loose "any two differing responses" differential with a differential between two requests to the
SAME route template and DIFFERENT object ids (`/api/X/{a}` vs `/api/X/{b}`), proving cross-object access.
**Why it matters:** two unrelated endpoints that merely differ are not an IDOR; the current check would corroborate
noise. A scoped pair is the only thing that actually evidences broken object-level access.
**Rough how:** the plan designates the route template + the two ids; `_corroborate` compares exactly those two captured
responses with `responses_differ`. Invariant → reviewed. (Pairs with 5_036 as the scoped-corroboration set.)

### 5_038 — Distinguishing-sentinel corroboration against a negative corpus
**What:** A sentinel corroborates only if it appears in the target response AND is ABSENT from a per-target "negative
corpus" — the SPA-shell body and the known denial/baseline bodies.
**Why it matters:** tonight's `/ftp` backup has a perfect sentinel (`"juice-shop"`, `6.2.0-SNAPSHOT`) absent from both
the shell and the 403 — but a naive substring check also matches the shell. The negative corpus makes the sentinel mean
"reached something the app does NOT hand out for free."
**Rough how:** capture the shell sig + denial bodies at recon; `contains_sentinel` must be True on the hit and False on
every negative-corpus body. Invariant (bar) → reviewed. (extends 5_031's known-non-evidence registry into corroboration.)

### 5_039 — Corroborated confirms should ALSO pass grounding (defense-in-depth)
**What:** Today a non-None corroboration SKIPS the grounding gate (`if corroborated is None:`) and lands high-confidence.
Make a confirm pass BOTH: grounded in a real (non-shell, non-denial) body AND corroborated.
**Why it matters:** the moment scoped corroboration starts returning True, the skip means a corroboration bug mints a
high-confidence FP with no grounding backstop. Requiring both is strictly-stricter and removes that single point of failure.
**Rough how:** restructure the gate so grounding is always evaluated; corroboration raises confidence, never bypasses
grounding. Invariant (confirm path) → reviewed, design-first.

### 5_040 — success_signal lint: reject observation-echo and denial-as-success
**What:** A validator on `Plan.success_signal` that rejects (or flags) signals which merely restate a recon observation
(`GET <path> -> <status>`) or define a 401/403 denial as "success."
**Why it matters:** 5 of 14 baseline signals were verbatim recon evidence-lines, and several defined a denial as the
goal — the upstream origin of BOTH false positives. A signal that any re-fetch "meets" is not a success condition.
**Rough how:** regex/structure check for the `GET … -> NNN` shape and for a 401/403 as the stated outcome; flag as
"grounding-only, low ceiling." Invariant (conference) → reviewed.

### 5_041 — Schematize success_signal into {impact, check_type, marker, resource}
**What:** Make the planner emit a STRUCTURED success condition — the impact claimed, the corroboration primitive that
would verify it (transition/differential/sentinel), the distinguishing marker, and the scoped resource — not free prose.
**Why it matters:** a structured signal is machine-checkable by `_corroborate` by construction, closing the gap between
"what the reviewer was told to look for" and "what the bar can mechanically verify."
**Rough how:** extend `_PlanOut` with a typed `success` object; the attack loop feeds the primitive directly. Invariant
(conference + bar contract) → reviewed. (the planner-side complement to 5_036–5_038.)

### 5_042 — Separate "already observed" from "to be proven" in the plan
**What:** The plan should explicitly split what recon ALREADY saw (the 200/403/401 observations) from what the attack
must NEWLY demonstrate (the impact beyond the observation).
**Why it matters:** FP-B re-confirmed a 403 recon had already demoted — because nothing told the attack "this was
already seen and ruled a denial." Making the delta explicit stops the attack from re-selling recon's observations.
**Rough how:** carry recon's honest_evidence verdict per endpoint into the plan; the reviewer is told "observed = X;
prove = Y beyond X." Invariant-adjacent → reviewed. (closes the FP-B re-fetch loop forensically identified tonight.)

### 5_043 — Two-model reviewer agreement before a confirm
**What:** Require two independent judges (e.g. qwen2.5:3b and llama3.2:3b) to both return "confirmed" on the same step
before the bar even runs; disagreement → continue.
**Why it matters:** a single 3B rubber-stamped both FPs (and over-graded a shell "critical"). Independent agreement is a
cheap, model-level FP filter that needs no bar change.
**Rough how:** a second `ask("attack_reviewer_b", …)` with a different model; confirm only on concordance. Non-invariant
(it only makes confirming HARDER). Cost: one extra 3B call per confirm candidate.

### 5_044 — Reviewer self-consistency sampling
**What:** Sample the reviewer k times (temperature>0) on the confirm step; confirm only on a majority.
**Why it matters:** the baseline confirms were low-confidence single draws; a self-consistency vote turns a lucky
rubber-stamp into noise that doesn't reach the bar. Strictly-stricter.
**Rough how:** k calls, majority of `decision`; ties → continue. Non-invariant. Pairs with 5_043 (agreement vs self-consistency).

### 5_045 — A first-class reviewer ABSTENTION token
**What:** Give the reviewer an explicit "unsure/insufficient-evidence" option that maps to continue, so it isn't forced
to pick confirmed/refuted when it should keep looking.
**Why it matters:** forcing a four-way choice pushes a hesitant 3B toward a shaky "confirmed." An abstention relieves that
pressure and is honest. **Rough how:** add the token to the prompt; normalize it to "continue" (extends Fix B's
normalizer). Non-invariant.

### 5_046 — Decision-token normalization for ALL 3B structured outputs
**What:** Generalize tonight's reviewer-decision normalizer to every enum/literal field a 3B emits (support, impact_grade,
vuln_class), with the same "never upgrade on a malformed value" rule.
**Why it matters:** the `inconcile` class (a near-miss enum) surely recurs in other fields; a shared normalizer prevents a
formatting miss from either crashing a run or silently mis-binding. **Rough how:** a reusable `canonicalize(value,
choices, default)` used by the pydantic `mode=before` validators. Non-invariant for display fields; judgment fields →
reviewed. (extends Fix B + 5_021.)

### 5_047 — Persist the raw model output on every structured-output failure
**What:** On any schema-validation failure, record the full (truncated) raw reply in the event, not just pydantic's
heavily-truncated `input_value`.
**Why it matters:** diagnosing `6d109e`/`05bf82` tonight needed the raw value, and pydantic cut it to ~15 chars. A
recorded raw head makes every future 3B failure diagnosable without a re-run. **Rough how:** tonight's llm.py `raw[:200]`
in the LLMError is a start; promote it to a structured `raw_output` field on the llm_error event. Non-invariant. (extends Fix B.)

### 5_048 — Lever B v1: the /ftp backup null-byte playbook (first corroboratable confirm)
**What:** A driver playbook that, on a 403 "only .md/.pdf allowed" for an `X.bak`, proposes the bypass `X.bak%2500.md`
and expects 200 + a package-manifest sentinel — a scoped, same-resource 403→200 with a distinguishing marker.
**Why it matters:** proven reachable tonight (`/ftp/package.json.bak%2500.md` → 200 + real package.json). This is the
FIRST finding the pipeline can earn a GENUINE corroborated confirm on — GET-only, no auth, no login trap.
**Rough how:** a challenge-class recognizer (403 + "only .md and .pdf") → propose the encoded-null variant; the scoped
sentinel + transition corroborate. Steering non-invariant; the corroboration piece is invariant → reviewed.

### 5_049 — A challenge-class playbook registry
**What:** A small registry mapping a recognizable signature (403 extension filter, 401 wall + login form, object-id route)
to a {baseline request, attack request, corroboration recipe} triple.
**Why it matters:** turns ad-hoc 3B guessing into a curated set of KNOWN, corroboratable classes — the difference between
"the driver happened to try it" (0/5 tonight) and "the driver always tries the known bypass for this signature."
**Rough how:** declarative entries consumed by the driver as steering; each ships with its RED→GREEN corroboration test.
Non-invariant steering + reviewed corroboration. (the general form of 5_048; complements the pluggable driver 5_013.)

### 5_050 — The invalid-credentials baseline (the login trap)
**What:** Any auth-bypass corroboration must compare the attack payload against an equivalent INVALID-credentials request
on the SAME endpoint; only a 200 that bad creds do NOT also yield is a bypass.
**Why it matters:** a 401→200 after a LEGITIMATE login is normal auth, not a finding — without the invalid-creds control,
an auth playbook would mint FPs on every successful login. **Rough how:** the auth playbook sends {bad creds → expect
401/deny, attack payload → 200}; corroborate on the differential. Invariant (new corroboration) → reviewed, design-first.

### 5_051 — Encoding-variant fuzz ladder as a driver step
**What:** For a filtered path, try a small ordered ladder of encodings (`%2500`, `%00`, double-encoded dot, trailing
`.md`/`.pdf`) and record which status each returns.
**Why it matters:** tonight `%2500.md` → 200 but raw `%00.md` → 400 — the exact encoding matters and is version-specific.
A short ladder finds the working variant without unbounded fuzzing. **Rough how:** a fixed 4–6 entry ladder, dedup'd,
bounded by the request cap. Non-invariant steering.

### 5_052 — LabClient path-encoding fidelity test
**What:** A test asserting LabClient forwards an encoded path (`%2500`) to the dial AS WRITTEN, without normalizing it.
**Why it matters:** the whole backup-bypass lever depends on the chokepoint not "helpfully" decoding `%2500`; tonight it
doesn't (verified), but that's a silent dependency a future refactor could break. Pin it. **Rough how:** a MockTransport
captures the dialed path; assert the `%2500` survives. Non-invariant (containment/fidelity guard).

### 5_053 — "Why was this confirm refused?" explainer (the learning tool)
**What:** For every downgraded/refused confirm, record and show the EXACT gate that stopped it: shell-excluded /
denial-excluded (Fix A) / ungrounded / uncorroborated / normalized-away decision.
**Why it matters:** this is the project's teaching heart — a learner (and a resume reviewer) sees the bar REASONING, not
just a verdict. Tonight produced four distinct refusal reasons worth showing. **Rough how:** tag each gate with a reason
code; surface it in the review UI + the attack report. Non-invariant (read/annotate). (extends the confirm-postmortem 5_028.)

### 5_054 — Per-step evidence-class annotation in the UI
**What:** Annotate every attack step with what the BAR sees it as: shell / denial / real-200 / 5xx-error / redirect.
**Why it matters:** makes the transcript legible — a viewer instantly sees "the driver spent 6 requests on denials and a
shell." Tonight's runs are full of exactly that. **Rough how:** compute the class from status + shell sig at render time;
color/tag it. Non-invariant (read). (pairs with 5_053.)

### 5_055 — A "false-positive museum" of canned teaching cases
**What:** Curate FP-A and FP-B (and future classes) as frozen, replayable teaching cases: the transcript, the basis, why
the bar missed it, and the fix that closed it.
**Why it matters:** the clearest demonstration that the system is honest is a gallery of the mistakes it learned to
refuse. Great for the resume/README and for regression intuition. **Rough how:** store the run slice + a short writeup per
case; link from the limitations doc. Non-invariant.

### 5_056 — FP-rate-by-class dashboard
**What:** Over a run corpus, count false/weak confirms by class: shell-grounded, denial-grounded, intended-public,
token-collision, unscoped-corroboration.
**Why it matters:** "2/5 both false" is the start; a by-class breakdown tells you WHICH lever moved the needle after each
fix (tonight: shell→0, denial→excluded). The measurement that guides the next lever. **Rough how:** a read over stored
confirms + the bar's reason codes (5_053). Pure read.

### 5_057 — Corroborated-vs-grounding-only confirm ratio as the headline health metric
**What:** Track, per run and per corpus, how many confirms were CORROBORATED vs grounding-only-low-confidence.
**Why it matters:** tonight = 0/5 corroborated; that single ratio captures the whole "we can find but not PROVE" gap and
is the number Lever B must move. **Rough how:** read the terminal events' `corroborated`/`low_confidence` flags. Pure
read. (distinct from 5_033's outcome classes — this is confidence quality, not found/not-found.)

### 5_058 — recon→attack utilization gap, tracked over time
**What:** Trend the gap between real-200 surfaces recon finds and surfaces the attack productively uses, across the run
corpus, so you can see it close as driver levers land. **Why it matters:** tonight recon found `/ftp` + children every
run; the driver's use stayed partial. The trend tells you if Lever B actually bridges recon→attack. **Rough how:** the
5_035 join, computed per-corpus with a time series. Pure read. (extends 5_035.)

### 5_059 — A "reachable-but-untried" near-miss tracker
**What:** Flag surfaces where a known bypass exists (per the playbook registry) but no run actually tried it.
**Why it matters:** the `/ftp` backup was reachable all along yet 0/5 baseline runs bypassed it — a near-miss invisible
until you look for it. Naming near-misses prioritizes which playbooks to add. **Rough how:** cross the registry's
signatures against what attacks sent; report untried-but-matching. Pure read. (feeds 5_049.)

### 5_060 — The single "earned confirm" demo reel
**What:** A scripted, contained end-to-end run that uses the /ftp backup lever to produce ONE genuine CORROBORATED
confirm — recon → plan (impact signal) → driver bypass → scoped-sentinel corroboration → high-confidence confirmed.
**Why it matters:** the portfolio needs one clean "the system earned a real bug, and here's the mechanical proof" story,
as counterweight to the honest "0/5 corroborated" baseline. **Rough how:** depends on Lever B landing; freeze the run as a
cassette. Non-invariant demo.

### 5_061 — A one-page "how the bar refuses junk" explainer
**What:** A README/resume page walking the four refusal mechanisms with a real example each: SPA-shell exclusion, denial
exclusion, lexical-floor grounding, unscoped-corroboration (why it's held).
**Why it matters:** turns the safeguard work into a legible story of conservative, auditable design — the project's
strongest signal. **Rough how:** distill LIMITATIONS §5/§6 + the FP forensic into one page with diagrams. Non-invariant.

### 5_062 — Persist the per-target negative corpus across runs
**What:** Store each target's SPA-shell signature + confirmed denial bodies once, and let the bar/oracle reference it on
every later run. **Why it matters:** recomputing the shell per run is fine, but a persisted negative corpus enables the
scoped-sentinel check (5_038) and cross-run FP analytics cheaply. **Rough how:** a small per-target store record written
at recon. **(extends 5_031's known-non-evidence registry — this is its persistence + wiring, not a new idea.)**

### 5_063 — Offline "confirm dry-run": replay stored runs through the new bar
**What:** A tool that replays a stored run's captured responses through a candidate (scoped) bar OFFLINE, to measure FP
reduction without re-attacking. **Why it matters:** tonight proved re-attacking a stored run_id contaminates it (appends
events) and is non-deterministic; a pure replay measures a bar change deterministically and safely. **Rough how:** feed
the stored `evidence`/`responses` to the bar functions directly; diff the verdicts. Pure read + pure functions. (the
clean alternative to tonight's messy re-attack validation.)

### 5_064 — Driver "stop re-selling a denial" steer
**What:** After the driver has seen a path return 401/403 (or re-proposed it), the steer forces either a NEW surface or an
encoding/bypass VARIANT — never a plain re-request of the denied path. **Why it matters:** tonight's runs re-hammered
`/ftp/package.json.bak` 403 repeatedly; dedup stops the exact repeat, but the driver should pivot to the bypass variant,
not just a different path. **Rough how:** on a denial, inject the matching playbook's bypass as the suggested next step.
Non-invariant steering. **(extends dedup 5_003 toward denial-aware pivots.)**

### 5_065 — Planner→bar signal contract test
**What:** A test (and a runtime flag) that every emitted `success_signal` is machine-checkable by at least one
corroboration primitive; if none applies, mark the plan "grounding-only (low ceiling)" up front. **Why it matters:**
makes the planner/bar contract explicit and measurable — a run full of grounding-only signals can never earn a
corroborated confirm, and that should be visible before the attack, not discovered after. **Rough how:** a static check
mapping the signal to {transition|differential|sentinel|none}. Non-invariant (lint/measurement); pairs with 5_040/5_041.
