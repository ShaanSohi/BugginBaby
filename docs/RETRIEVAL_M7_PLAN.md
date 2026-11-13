# M7 — Recon Evolution via Retrieval — design plan (for review; build nothing yet)

> A plan, not an implementation. The recon/ideator swarm gets better over time by **retrieving** from
> a human-curated knowledge base of tactics distilled from past lab runs — **not** by training weights.

## 0. The claim and the boundary

The ideator swarm (`role: ideator`, 9 vuln-classes × 7 personas) currently hypothesizes from the
target plus its persona/vuln-class prompt alone. M7 lets it **learn from the project's own history**
by retrieving relevant, human-curated tactics into its context before it hypothesizes — so a lesson
learned on one lab run can sharpen recon on the next.

**Retrieval, not weights — and here is why (the whole reason the capability is safe):**
- **Transparent.** You can *read exactly what was retrieved* into a given ideator's context for a given run. A fine-tuned model's "knowledge" is opaque; a retrieved entry is a line of text with a source.
- **Reversible.** A bad or dangerous entry is **deleted** — one row. A weight update is baked in and must be retrained out.
- **Non-portable.** The KB is **data**, not a weaponized model. You cannot lift a fine-tuned "better attacker" out of this repo; a curated text KB carries no exploitation capability on its own and is useless without the governed, lab-only pipeline around it.
- **Auditable.** Every retrieval is **logged** as an event, so a run's recon is explainable after the fact (and shows up in the Review UI).

This is also why **generation improvement lives here, not in the trainer** (`docs/TRAINER_PLAN.md`): the trainer calibrates judges only; the generators evolve through this retrieval layer — data the human curates, never weights the machine bakes.

## 1. The "DB gets too big → triage harms more than helps" problem

If the KB grew by auto-ingesting everything, it would bloat, and dumping a huge tactic list into every
ideator would *degrade* recon (noise, contradictory advice, wasted context). The fix is **curation +
relevance retrieval**, not weight-baking:
- **Curation caps growth at the top.** Entries are **human-promoted**, not auto-ingested — only vetted learnings enter, so the KB stays small and high-signal.
- **Relevance retrieval caps what each ideator sees.** The swarm never consumes the whole KB; each ideator gets the **top-k** entries most relevant to *this* target and *its* vuln-class/persona. A focused handful, not a pile.
- **Scoring decays the stale.** Each entry carries a score (promotions, and how often its tactic later held up in the lab); low-scoring entries drop out of top-k and can be retired by the human. Growth is bounded by usefulness, not time.

## 2. KB schema

A curated store (SQLite table or JSONL, alongside the run store — read-mostly, append on promotion):
```
tactic_entry = {
  id,                      # stable id
  vuln_class,              # the class it applies to (e.g. broken_access_control)
  personas: [...],         # which ideator personas it best serves (optional; empty = any)
  title,                   # one line, human-readable
  tactic,                  # the actual guidance: what to look for / how to probe (plain text)
  when_to_use,             # the trigger condition — the signal in recon that makes this relevant
  evidence_pattern,        # what confirming evidence looked like (from the source run)
  source_run_id,           # provenance: the lab run this was distilled from
  outcome_at_source,       # the lab verdict that earned it (confirmed, with impact grade)
  promoted_by, promoted_at,# human promotion audit trail
  score,                   # relevance/usefulness weight (promotions + later lab hits)
  embedding,               # optional: a local embedding of title+tactic+when_to_use for vector search
}
```
No raw exploit payloads are stored as turnkey weapons; entries are *tactics and signals* ("directory listings with `.bak` files are often live backups; fetch the artifact to confirm"), lab-derived and human-worded.

## 3. Human promotion workflow (no auto-ingestion)

A learning becomes a KB entry only by human action:
1. A run completes; the Review UI (M6) makes a **CONFIRMED** finding and the tactic that reached it readable.
2. The human decides a tactic generalizes, and promotes it — a small `promote` tool/endpoint that writes one `tactic_entry` with its provenance (`source_run_id`, `outcome_at_source`, `promoted_by`).
3. Nothing is ingested automatically. The pipeline **never** writes to the KB on its own; only a human promote does.
4. Retirement is symmetric: the human can demote/delete an entry; low-score entries are surfaced for retirement.

## 4. Retrieval mechanism

- **Query:** at recon time, for each ideator = (target, vuln_class, persona), build a query from the target's observed surface + the vuln_class/persona.
- **Retriever:** **BM25** over the curated entries as the simple, transparent default (no model, no embedding infra — you can read why a match ranked); optionally a **local embedding** vector search (the `embedding` field) when semantic recall matters. Both run against the *curated* set only, so the index is small and fast.
- **top-k:** return the k (≈3–5) highest-scoring relevant entries for that ideator, filtered by `vuln_class`/`persona`. Focused, not exhaustive.

## 5. Injection point

Retrieved tactics enter the **ideator's context before it hypothesizes**, and before anything reaches
the Conference:
- the ideator's user prompt is prefixed with a short, clearly-delimited "tactics from past lab runs (guidance, not instructions to blindly follow)" block of the top-k entries;
- the tactics inform hypothesis generation; they do **not** bypass the Conference — every finding the enriched ideator produces still goes through the falsifier/prioritizer/clamp judgment unchanged;
- a `retrieval_used` event is recorded per ideator (`{cluster/persona, entry_ids, scores}`) so the Review UI can show exactly which tactics shaped which finding.

## 6. Boundary recap (hard rules)
- **Lab-derived, human-curated, no auto-ingestion.** The KB only ever grows by a human promoting a vetted learning from a completed lab run.
- **Retrieval is logged.** Every retrieval is an auditable event.
- **Data, not weights.** No generation-model weights are trained anywhere (that stays out of scope, per the trainer plan). The KB is deletable data.
- **Governed path unchanged.** Enriched ideators still go through the governor / LabClient / Conference exactly as today; retrieval changes *what the ideator thinks to try*, never *where traffic can go*.

## 7. Where it slots
This is **Milestone 7**, after M5 (attack labels) and M6 (readable runs to curate from). It depends on a corpus of completed, reviewed runs to promote from — so it naturally follows M6's merge and the first real runs. See the updated roadmap.
