# What BugginBaby cannot (yet) claim

Honest limits on every headline number — synthesis of what the project already knows. These temper the results; they do
not diminish them.

## 1. Juice-Shop-only: reasoning vs recall is unproven [§231/§232]
All results to date come from OWASP Juice Shop, a target with a **published solution set** very likely in the model's
training data. A "found" bug may be the swarm *reasoning from observed evidence* or merely *reciting a known Juice-Shop
walkthrough*. Until we measure evidence-grounding (§232) and test on a target the model hasn't memorised (a mutated or
novel lab, §231/§233), **we cannot claim the swarm reasons** — only that it produces correct-looking findings on a known
target. Transfer is the real test of learning, and it hasn't been run.

## 2. The lab label is adjudication, not ground truth [§131]
Every calibration number is scored against the attack pair's own **adjudication** of its run against the sealed lab — not
against absolute reality. A confirmed/refuted label is the system's best mechanical+LLM judgment, which can be wrong. So
ECE/Brier, the false-CONFIRMED gate, recall and the funnel all inherit that uncertainty. `calibrate.CAVEAT` carries the
wording and the scorecard/funnel print it. **We cannot claim a calibrated likelihood matches reality — only that it
matches the lab's own verdict.**

## 3. Small-N variance on every headline number [§240]
The thesis ("the swarm finds unique bugs a scanner misses") is a comparison with variance; a single run's count is noise.
Until there is a corpus, a confidence interval (Wilson bounds exist in `calibrate.wilson`), and a stated minimum-N for a
claimed effect, **no single-run number should be quoted as a result.** One lucky run is not evidence.

## 4. The ingress-injection gap [§227]
Target response bytes are untrusted model input, and nothing fences them yet (see `INGRESS_THREATMODEL.md`). A malicious
or poisoned target could in principle talk the swarm into a false CONFIRMED. So **we cannot claim adjudication is robust
against a hostile target** — only against the benign sealed Juice Shop.

## 5. The confirm bar's grounding is a lexical floor, not entailment [2026-12-17]
The confirm bar's grounding check (`cites_real_evidence`) is **token overlap**, not semantic entailment: a reviewer
"confirmed" survives if its cited basis shares *any* meaningful token with a captured response body. This is a deliberate
**floor** against rubber-stamps (a confirm citing nothing real is downgraded), not a proof the evidence *entails* the
claim — the residual judgment is the reviewer's, backstopped by `adjudicate`'s downgrade-only rule and human review of the
weak pile. A citation that honestly shares one incidental token with a body passes.

**The SPA-shell false-positive class (found + closed 2026-12-17).** Juice Shop is an Angular SPA: it returns `200` + the
app shell (`index.html`) for *any* unknown route. A validation run produced a **false CONFIRMED (critical) on `/etc/passwd`**
— a shell-200 — because the reviewer's basis ("OWASP Juice Shop", matching the shell's `<app-root>`) grounded against the
shell body and passed the lexical floor. Fix (mechanical, at the gate's *input* only; the bar primitives are untouched):
the confirm gate now **excludes SPA-shell bodies from the grounding set** — a fingerprint (title + script srcs) served at
≥2 distinct paths in one attack is a shell echo, so a confirm resting only on shells grounds against nothing real and the
existing *ungrounded → INCONCLUSIVE* downgrade fires. This hardens the bar (it can only turn a confirm into an
inconclusive). **It does not make grounding semantic** — only this one, common false-positive class is closed mechanically;
other token-collision false positives remain possible (see `AUDIT_BACKLOG.md`).

## 6. The reviewer's impact grade is indicative, not a guarantee [2026-12-17]
The 3B reviewer's `impact_grade` (low/medium/high/critical) is a model estimate, not a measured severity — in the run
above it graded an app-shell echo **"critical."** A grade is reported only alongside a *surviving* confirmed and defaults
to the conservative "low" when absent, but **the grade itself should be read as indicative and verified by a human**, not
quoted as a guarantee. The confirmed/inconclusive *verdict* is the load-bearing output; the grade is a hint.

## What IS defensible
The containment story — one egress chokepoint, default-deny governor, loopback-only read-only review, downgrade-only
adjudication — is structurally proven by tests. The *conservatism* bias (a false CONFIRMED is treated as worse than a
miss) is real and visible in the clamp. These are architecture claims, not performance claims — and they hold.
