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

## What IS defensible
The containment story — one egress chokepoint, default-deny governor, loopback-only read-only review, downgrade-only
adjudication — is structurally proven by tests. The *conservatism* bias (a false CONFIRMED is treated as worse than a
miss) is real and visible in the clamp. These are architecture claims, not performance claims — and they hold.
