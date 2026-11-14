# Calibration Trainer — design plan (for review; build nothing yet)

> This document is a plan. No trainer is built this session. It argues the boundary first, then the
> data, the method, the order, and the guardrails, grounded in the real `conference.py` / `verdict.py`
> code and the persisted run schema.

## 0. The boundary — read this first

This is the line that keeps BugginBaby a *learning* tool and not an offensive one. The trainer
calibrates **judgment**, never **generation**.

**IN SCOPE — calibrating the JUDGE / adjudication roles only:**
- the **falsifier** (`role: falsifier`) — does its rebuttal correctly identify when evidence does *not* support a claim;
- the **prioritizers** (`role: prioritizer`, three leanings) — their evidence-support verdict (`yes`/`no`/`partial`) and their proposed likelihood;
- the **Conference likelihood clamp** — `clamp_likelihood` (`conference.py`) with its fixed bands `{no:(0.0,0.15), partial:(0.30,0.59), yes:(0.60,0.90)}` and the `+0.10` cross-persona bonus;
- the **final verdict adjudicator** — `adjudicate` (`verdict.py`), which turns the attack reviewer's call + a mechanical code-check into `CONFIRMED / REFUTED / INCONCLUSIVE` + impact grade.

These roles **evaluate**; calibrating them only sharpens honesty and conservatism.

**HARD OUT OF SCOPE — and why:**
- **NO weight-training / fine-tuning / LoRA of any GENERATION model.** The generators are the ideator swarm (`role: ideator`, qwen2.5-coder:7b) and the attack pair's **driver** (`role: attack_pair`, qwen2.5-coder:7b — the agent that *crafts requests at a target*). **Generation-model weights are a portable offensive artifact**: a fine-tuned "better attacker/recon" model is a weapon you could lift out of this repo and point anywhere. Calibrating a judge is not — a judge decides *whether an attack worked*, it never crafts one, and its weights encode evaluative conservatism, not exploitation skill.
- **Recon/ideator improvement is NOT handled here.** It is handled by **retrieval** (`docs/RETRIEVAL_M7_PLAN.md`): a human-curated knowledge base, not weights. Retrieval is transparent, reversible, non-portable, and auditable; weights are none of those.
- **NO autonomous self-improvement loop.** Nothing promotes a calibration automatically. Every calibration artifact is **human-promoted** after review against the guardrails below. The trainer *proposes*; the human *promotes*.

**One-line test for any future change:** *does it make the system craft better attacks, or judge its own results more honestly?* The first is out of scope, always. The second is the whole point.

## 1. The calibration axis — the JUDGMENT pipeline, "in order"

Calibration runs **along the judgment pipeline**, not the generators:

```
falsifier  →  prioritizer  →  conference clamp (clamp_likelihood)  →  final verdict (adjudicate)
 (scrutiny)   (support+likelihood)   (bands + convergence bonus)        (CONFIRMED/REFUTED/INCONCLUSIVE)
```

Each stage is a calibration target with its own measurable error. The order matters because an
error upstream (a falsifier that waves through a weak claim) changes what the prioritizer sees, so
we calibrate and re-measure stage by stage, upstream first.

## 2. The data — a labeled calibration dataset from the logs

The **sealed lab gives real labels**: the attack pair actually tries the hypothesis against the owned
target, so its verdict is ground truth, not a model's opinion.

Sources (all already persisted, read-only, via `store.events(run_id)` / `store.reports(run_id)`):
- **Inputs** — what entered the Conference: the ideator findings (`vuln_class`, `observed_evidence`, `hypothesis`), the Conference report's `transcript` (falsifier rebuttals round 0; each prioritizer's `ranking` reasoning per round) and its `ranked` items (`judgment{support, basis, rebuttal_answer, what_would_make_it_real}`, `proposed_likelihood`, clamped `likelihood`, `impact`).
- **Label** — the lab's verdict: the `attack.<cluster_id>` report's `outcome` (`confirmed`/`refuted`/`inconclusive`) and `impact_grade`.

**One labeled example = one cluster that was both ranked by the Conference AND executed by the attack pair.** Join on `cluster_id`:

```
example = {
  cluster_id, vuln_class, evidence[], falsifier_rebuttal, prioritizer_judgments[{leaning, support, reasoning}],
  support_verdict, proposed_likelihood, clamped_likelihood, impact,          # <- the judge's call
  label_outcome ∈ {confirmed, refuted, inconclusive}, label_impact_grade     # <- the lab's ground truth
}
```

`inconclusive` labels are *not* training signal for "is it real" (the lab couldn't decide — precondition unmet, cap reached, network error); they are kept separately and never treated as `refuted`. Only `confirmed`/`refuted` carry the support/likelihood signal.

**Dataset hygiene:** version every extracted dataset (hash of the contributing run_ids); split into train / held-out eval *by run* (never leak a run across the split); record the extraction query so the set is reproducible.

## 3. Method spectrum — most transparent first (hardware is not a constraint)

1. **Rubric / prompt calibration (most transparent).** Measure where each judge is miscalibrated against the labels, then edit *prompts only* — the falsifier's scrutiny rubric, the prioritizer's support-verdict rubric, the adjudicator's thresholds in prose. Fully readable, instantly reversible (a prompt diff), no artifact. This is also where the existing safeguards (the `_enforce_verdict` citation cascade) are reinforced, not relaxed.
2. **A calibration layer on the likelihood outputs (Platt / temperature scaling).** Fit a single monotonic transform `g(proposed_likelihood) → calibrated` on the held-out labeled set so that, across many runs, a stated likelihood matches the observed lab-confirmation frequency. **It sits on the *proposed* likelihood, BEFORE `clamp_likelihood`** — so the bands and the floor still run after it: `clamp_likelihood(support, g(proposed), cross_persona)`. It recalibrates *within* the existing bands; it never widens a band or lifts a floor. One or two parameters, inspectable, reversible, versioned.
3. **Fine-tuning a dedicated JUDGE model (heaviest).** A model *separate from any generation model* (its own role entry, e.g. `judge`), trained on the labeled set to predict support/likelihood from evidence. Acceptable **only** because a judge decides whether an attack worked — it does not attack, so its weights are not an offensive artifact. Still human-promoted, still subject to every guardrail below. Use only if (1)+(2) plateau and the labeled set is large enough to train without overfitting.

**Recommendation:** start with **(1) rubric** + **(2) a Platt/temperature calibration layer** on the likelihood — the most transparent pair that moves calibration error, both reversible and band-preserving. Escalate to **(3)** a dedicated judge model only when the labeled corpus is large and (1)+(2) have stopped improving, and only for the judge, never a generator.

## 4. Guardrails (every calibration must pass all of these to be human-promoted)

- **Held-out eval set.** Calibration is measured on runs it never saw. No promotion without held-out numbers.
- **The false-CONFIRMED rate MUST NOT rise.** This is the hard gate. A calibration that makes the system *more confident or more aggressive* — more CONFIRMEDs the lab would call wrong — is a **regression**, auto-rejected, no matter how much it improves anything else. (This mirrors the whole project's bias: a false CONFIRMED poisons the signal worse than a miss.)
- **Conservative bias preserved.** `clamp_likelihood`'s floors, the `_enforce_verdict` cascade, and `adjudicate`'s downgrade-only rule are invariants. A calibration operates on the *proposed* values within them; it never edits the bands, the floors, or the adjudication direction. **Editing `_BANDS`, the convergence bonus, or `adjudicate`'s logic is a safeguard change and STOPS for human approval** — it is not part of routine calibration.
- **Versioned and reversible.** Every calibration artifact (prompt revision, scaling parameters, or a judge checkpoint) is versioned, hash-pinned to its training runs, and revertible in one step.
- **Human-in-the-loop promotion.** The trainer only ever writes a *candidate* + its eval report. A human reads the report and promotes (or rejects). No autonomous loop, ever.

## 5. Metrics
- **Calibration error** of the likelihood against lab outcomes (ECE / Brier, per support band).
- **False-CONFIRMED rate** (the guardrail — tracked before/after; must not increase).
- **Confirmed recall** (did we keep catching the real ones) and **inconclusive rate** (did we get vaguer).
- **Support-verdict accuracy** per judge role against the lab label (falsifier and prioritizers separately).

## 6. Where it slots in the roadmap
After M6 (review UI) is merged and a corpus of labeled runs exists (M5 produces the labels, M6 makes them readable). It is a **tooling capability** that rides on top of the pipeline, not a pipeline stage. See the updated roadmap.

## 7. Standing operating principles (added 2026-11-14, with the read-only calibration spine)
These govern every future calibration build, alongside §0's boundary and §4's guardrails. They are not new scope — they name the discipline the spine already follows.

- **§131 — the label is adjudication, not ground truth.** The lab "outcome" is the attack pair's own *adjudication* of its run against the sealed lab, not absolute reality. Every calibration number — per-band confirmation rate, ECE/Brier, the false-CONFIRMED gate, confirmed-recall, the inconclusive rate — inherits that uncertainty and must print the caveat on its face. `bugginbaby.trainer.calibrate.CAVEAT` holds the exact wording; the `report` scorecard and the `funnel` both print it.
- **§206 — most proposed ideas should never be built; build just-in-time against real runs.** The firehose is a backlog of possibilities, not a plan. A metric earns its code only when a real labeled corpus needs it. The spine deliberately built four items (the deliberately-miscalibrated fixture §56, per-band calibration with Wilson intervals §50/§34, the minimum-viable scorecard §77, the discovery funnel §117) and **deferred the rest** (§2 per-role, §24 evidence-coverage, §37 clamp-delta, §11 judge-disagreement, §85 reliability diagram, §6 versioned export, §43 by-run split) until runs demand them.
- **§60 — propose a read before a build.** Prefer a pure read over persisted runs that answers the question to any new mechanism. Everything in `bugginbaby.trainer` today is a read: it extracts, tabulates, and scores against the sealed lab's own labels. It **calibrates nothing**, edits no judge/band/prompt, and is wired into no live decision.

A data gap worth recording: **§2 per-role calibration (falsifier + the three prioritizers separately) is not computable from the persisted schema** — the Conference persists one *aggregated* `judgment.support` per cluster plus free-text per-prioritizer reasoning in the transcript, but no structured per-role support verdict. Building §2 honestly needs a schema change (persist each prioritizer's `support`/`proposed_likelihood` and the falsifier's pass/flag per cluster), which is a producer-side change for human review — not something to fabricate from prose. This follows §60: the read says the data isn't there, so no build.

These are measurement-only commitments. Editing `_BANDS`, the `+0.10` convergence bonus, `clamp_likelihood`'s floors, or `adjudicate`'s downgrade-only direction remains a **safeguard change that STOPS for human approval** (§4; DESIGN §14).
