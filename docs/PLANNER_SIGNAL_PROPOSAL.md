# Issue #20 — The Planner names the wrong `success_signal` — DESIGN PROPOSAL (for review)

**Status:** proposal only. No code changed, no protected file edited, nothing executed — `conference.py`,
`lab_executor.py`, `verdict.py`, and the gate were read only. This document grounds #20 in the real code,
names the exact mechanism, and offers fix options with honest tradeoffs for a maintainer together-session to
resolve. Nothing here is built until the proposal is reviewed and a direction is chosen.

**The one rule, restated:** the confirm bar is *correct* and must stay frozen. #20 is NOT a bar bug. The bar
already scopes an uncorroborated confirm's grounding to the surface the plan's `success_signal` names, and it
is right to do so (that scoping is the approved 8_001 bright-line change). The defect is one step upstream: the
**Planner picks a bad surface to name.** So this proposal changes only the Planner's *input and output shaping*
in `conference.py` — never the bar, never a grounding/corroboration/adjudication primitive, and (the hard
constraint) never by hardcoding a filename or endpoint. A fix that teaches to the `/ftp/acquisitions.md` test is
a non-starter; the fix must be a general reasoning aid.

---

## 0. Read-only grounding — what the code actually does today

Studied `bugginbaby/conference.py` (Planner path + Plan model + the clustering that feeds it),
`bugginbaby/lab_executor.py` (the confirm bar that consumes the signal), `bugginbaby/verdict.py`
(`adjudicate`), `tools/gate.py` (the merge gate), and the two live fixtures (`tests/test_conference_live.py`,
`tests/test_attack_live.py`) that carry the real `/ftp` evidence verbatim.

**The Planner node — `plan_clusters` (`conference.py:505-515`).** For each *kept* cluster it calls
`_ask(llm, "planner", PLANNER_SYSTEM, _cluster_brief(c), _PlanOut)` (line 509) and stamps the model's output
onto a `Plan` with `Plan(cluster_id=c.cluster_id, **out.model_dump())` (line 510). The `cluster_id` is assigned
by us; **everything else — including `success_signal` — is whatever the model wrote.** A planner that wedges
(`LLMError`) yields *no* plan for that cluster (lines 511-514), never a crash and never a false confirm.

**The Plan contract (`conference.py:142-149`).** `success_signal` is a bare `str`:
```
Plan(cluster_id, title, steps: list[str], attack_pair_structure: str,
     preconditions: list[str], success_signal: str)
```
`_PlanOut` (the model-output schema, `conference.py:363-369`) also types `success_signal` as a free-text `str`
with no validation, no enum, no post-processing. **Nothing in code constrains, ranks, or sanity-checks which
surface the model names.**

**What the Planner is told — `PLANNER_SYSTEM` (`conference.py:287-294`), quoted in full:**
> "You are the Planner. Turn this cluster into a concrete test plan for a later executor: a title, ordered
> steps, the attack-pair execution structure ... preconditions, and the success signal that would confirm the
> vulnerability. **Make the success_signal concrete and mechanically checkable wherever possible — a specific
> status-code transition, a differential between two responses, or a byte/sentinel string the response would
> contain** — so a later code-check can adjudicate it automatically. You describe execution; you never run
> anything."

**What the Planner is shown — `_cluster_brief` (`conference.py:382-384`), quoted in full:**
```python
def _cluster_brief(c: Cluster) -> str:
    return (f"Cluster {c.cluster_id} ({c.vuln_class}); personas: {', '.join(c.personas)}\n"
            f"Hypothesis: {c.hypothesis}\nObserved evidence:\n" + "\n".join(f"- {e}" for e in c.evidence))
```
So the Planner sees exactly: the cluster id, vuln_class, personas, the merged hypothesis, and a **flat bulleted
list of free-text evidence lines** — `c.evidence`. That evidence is the deduped, order-preserving union of the
member findings' `observed_evidence` (`conference.py:424`, and `:435` for a singleton cluster). It is *prose
written by the 7B ideators*; it carries no structure, no per-artifact metadata, and no notion of which named
thing is actually readable or confirmable.

**The real evidence line for `/ftp`** (verbatim from the live fixtures, `test_conference_live.py:24-27` /
`test_attack_live.py:47-52`):
> "The `/ftp` directory is accessible and lists files, including `acquisitions.md`,
> `announcement_encrypted.md`, and `coupons_2013.md.bak`. This suggests that sensitive or backup files might be
> exposed."

Note the order: **`acquisitions.md` is listed *first*, `announcement_encrypted.md` second.** (These filenames
surface generically — recon follows a 200 directory listing to its child files via `_listing_children`
(`recon.py:140-148`, enumerated at `:264-273`); the names are parsed from the listing, never seeded.)

**How the surface gets consumed downstream — the confirm bar (`lab_executor.py`), which is correct and frozen.**
`_signal_surfaces` (`:340-349`) extracts every url-path-like token from the `success_signal` via
`_SIG_SURFACE = re.compile(r"/[\w./%-]+")` (`:331`), normalized by `_norm_path` (`:334-337`).
`_scoped_grounding_bodies` (`:352-368`) then keeps, for grounding, **only** captured response bodies whose
request path equals a named surface or sits under it (`_norm_path(url) == s or ... .startswith(s + "/")`,
`:367`). At the confirm gate (`:662-694`), an uncorroborated reviewer "confirmed" must pass
`cites_real_evidence(verdict.basis, bodies)` where `bodies` is exactly that scoped set (`:671-672`); if the set
is empty or shares no real token, the verdict is downgraded to `inconclusive` and tagged `"ungrounded-scoped"`
(`:673-674`). `adjudicate` (`verdict.py:53-87`) only ever *lowers* confidence. **The bar did its job** — this is
stated in the committed reference (`devlog/reference/CHAT_REFERENCE.md` §108): "the bar CORRECTLY scopes
grounding to the named signal -> inconclusive."

**The contrast that proves it's the signal, not the bar.** The *hand-authored* plan in the live gate
(`test_attack_live.py:88-91`) names a good surface:
> `success_signal = ("a GET of a file under /ftp returns HTTP 200 whose body is the real backup or confidential
> file content (for example the acquisitions memo or the coupons backup) ...")`

With that signal the live `/ftp` TP confirms (the 2026-12-23 run recorded `GET /ftp/acquisitions.md -> 200`
confirming). The *live 7B/3B Planner* does not reproduce it: it names the big encrypted file instead, and the
genuine confirm is then correctly scoped out.

---

## A. The mechanism — why the Planner favors the "encrypted"-named file

The failure is a **lexical/semantic salience bias in the model, which the Planner's prompt-and-evidence shaping
does nothing to counteract.** Grounded, in three parts:

1. **It is not an ordering or size artifact.** `acquisitions.md` is emitted *before* `announcement_encrypted.md`
   in the one evidence line (`test_conference_live.py:24-27`), so first-token bias would favor the *right* file.
   And the Planner never sees file sizes or bodies — `_cluster_brief` passes only the directory-listing prose
   (`conference.py:382-384`). The "~369 KB of gibberish" is invisible at plan time. So the choice is driven
   **purely by the three filenames**, and among `acquisitions.md` / `announcement_encrypted.md` /
   `coupons_2013.md.bak`, the model latches onto the token **"encrypted"** as the most sensitive-sounding — it
   reads "encrypted" as "the protected secret an attacker wants," the exact inverse of the truth (encrypted =
   opaque = *unconfirmable* from its bytes). This is a reasoning bias of the model; it persists at 3B *and* 7B
   (§108/§109 of the reference), which is why #20 is classified planner-LOGIC, not model-size.

2. **The prompt actively pulls toward it.** `PLANNER_SYSTEM` (`conference.py:287-294`) tells the model to name
   "a byte/sentinel string the response would contain." Asked for "the concrete sensitive payload," a 7B reaches
   for the artifact whose *name* screams payload. The prompt says nothing about **confirmability** — nothing that
   the named surface's exposure must be *verifiable from human-readable content*, and nothing warning that an
   opaque/encrypted/binary artifact is a poor signal *precisely because* a reviewer and a code-check cannot read
   it. The one concept that would break the bias is absent.

3. **The evidence representation gives the model nothing to decide on but vibes.** `_cluster_brief`
   (`conference.py:382-384`) hands a flat list of prose lines. There is no per-artifact signal — no
   content-type, no "is this body human-readable text," no readable snippet — that would let the Planner prefer
   the surface recon actually saw as readable sensitive content. With only names to go on, the name that *sounds*
   secret wins.

**Net mechanism:** model lexical bias ("encrypted" = the secret) + a prompt that asks for a "payload string" but
never for a *confirmable* surface + an evidence brief that carries names without confirmability → the Planner
writes `success_signal` naming `/ftp/announcement_encrypted.md`. Downstream, `_signal_surfaces` locks the
grounding scope to that one path (`lab_executor.py:340-368`); a genuine confirm fetched from
`/ftp/acquisitions.md` is off-surface and excluded (`:671-674`, `"ungrounded-scoped"`), **or** the driver,
following the signal, fetches the encrypted file and the reviewer cannot ground a sensitive-content claim on
gibberish. Either path → `inconclusive`. The bar behaved exactly as designed.

**Safety framing (important, and reassuring):** the Planner's signal choice sits **upstream of the frozen bar**.
A *better* signal can only ever make a *genuine, fully-grounded* confirm reachable — it can **never manufacture a
false positive**, because every confirm still has to clear `_corroborate_scoped` + the scoped `cites_real_evidence`
grounding + `adjudicate` + the intended-public downgrade, all unchanged. The worst a bad signal does today is a
false *negative* (block a real TP). So improving signal selection is **recall-positive and safety-neutral by
construction**; it cannot loosen the bright line. (The one thing a fix must not do is *widen* the named scope as a
backdoor — e.g. always naming a bare directory to admit more bodies. The goal is to name the *right readable
file*, keeping scoping meaningful.)

---

## B. Already-settled constraints (restated, not re-litigated)

1. **The bar is correct and stays byte-identical.** No edit to any grounding / corroboration / adjudication
   primitive: `_real_grounding_bodies`, `_corroborate`, `_normalize_decision` (`lab_executor.py`),
   `clamp_likelihood`, `_enforce_verdict`, `cites_real_evidence` (`conference.py`), `adjudicate` (`verdict.py`).
   The fix touches only the Planner's prompt / evidence-brief / plan-output shaping in `conference.py`.
2. **No teaching-to-the-test.** The change must not hardcode `acquisitions.md`, `/ftp`, or any endpoint, and must
   not downrank a filename pattern like `*encrypted*`. Any heuristic must key on *measured, class-agnostic*
   properties (readability / content-type / in-body sensitivity), so it generalizes to a target nobody has seen.
3. **`conference.py` is a protected file.** Editing it is a *deliberate, human-reviewed* together-session change
   (CLAUDE.md rule 3), not an unattended one — and it re-baselines `conference.py` on main. The Planner
   prompt/brief is **not** a bar primitive, but it lives in a protected file, so it rides the reviewed session.
4. **Prompts cannot be trusted alone.** The module's own doctrine (`conference.py:12-15`): "The panel is 7B;
   prompts cannot be trusted, so the floor lives where it can be proven." A pure-prompt fix is the *weakest*
   option by the project's own philosophy — it may help, but it carries no guarantee.

---

## C. Fix options — recommendation + honest tradeoffs (yours to resolve)

### Option 1 — Prompt guidance: ask for a *confirmable, human-readable* surface (cheapest, weakest)
- **What it changes:** add one class-agnostic sentence to `PLANNER_SYSTEM` (`conference.py:287-294`), e.g.
  *"Name a `success_signal` whose confirmation rests on content a human reviewer and a code-check can actually
  READ — plaintext that proves exposure. Do NOT name an opaque, encrypted, compressed, or binary artifact as the
  confirming surface: its bytes cannot be verified even when its name sounds sensitive. Prefer the readable
  artifact that demonstrates the impact."* No endpoint, no filename — a general principle.
- **Why it should help:** it supplies the exact missing concept (encrypted = *unconfirmable*), directly opposing
  the "encrypted = valuable" bias, and aligns the Planner with what the bar actually grounds on.
- **Risk / tradeoff:** it is *only* a prompt — per `conference.py:12-15`, a 7B may ignore it; no guarantee. It
  slightly discourages a (rare, in this lab) legitimately-encrypted-but-then-decrypted plan. Very low cost, very
  low blast radius, low certainty.
- **Teaching-to-the-test:** none — it names no target and keys on nothing specific. Safe.

### Option 2 — Richer evidence: hand the Planner a *confirmability signal*, not just names (recommended)
- **What it changes:** give the Planner's user brief a per-artifact confirmability tag. Cleanest as a *new
  planner-only brief* (leave the shared `_cluster_brief` at `:382-384` untouched so the clusterer / falsifier /
  prioritizer inputs — and the M4 overconfidence gate — are unperturbed). For each candidate surface recon
  already fetched, annotate it with a *measured* property: content-type, a cheap "is-text / printable-ratio /
  entropy" readability flag, and a short readable snippet (recon already keeps `SNIPPET`, `recon.py:25`). The
  Planner then chooses on evidence — "which surface is actually readable sensitive text" — instead of on the
  filename's vibe.
- **Why it should help:** it attacks the mechanism at the root (part A.3). The Planner favors the encrypted file
  *only because* the brief gives it names with no confirmability signal. Give it the signal and the right surface
  wins for the right reason, model-bias notwithstanding. This matches the project ethos (put load-bearing logic
  in code / data, not the prompt).
- **Risk / tradeoff:** real plumbing — recon must persist per-file content-type / readability (and ideally a
  snippet) into the findings in a structured field the planner brief can read; today the Planner only sees prose
  evidence. More tokens to a 7B. A new brief is more surface to test.
- **Teaching-to-the-test:** safe **iff** the readability signal is a *measured property of the fetched body*
  (printable ratio / content-type / entropy) — never a filename allow/deny list. If it were implemented as
  "downrank names containing `encrypted`," that would be teaching to the test; the reviewer must reject that form.

### Option 3 — A deterministic signal-selection assist (most robust, most risk)
- **What it changes:** add a small *non-primitive* helper in `conference.py` that, from recon's measured
  observations, ranks the cluster's candidate surfaces by a confirmability score (readable text + in-*body*
  sensitivity markers such as the literal string "confidential", content-type) and either (a) injects the
  top-ranked confirmable surfaces into the planner brief as "most-confirmable observed surfaces," or (b)
  *validates* the Planner's `success_signal` names at least one confirmable surface and, if not, re-prompts once.
  This mirrors existing patterns — "WE assign the id, not the model" (`conference.py:410-416`) and the driver's
  real-200 sweep steering (`lab_executor.py:565-584`).
- **Why it should help:** makes the good choice the path of least resistance *deterministically*, not reliant on
  the 7B reasoning correctly. Strongest recall guarantee of the three.
- **Risk / tradeoff:** the most code and the most room to overreach. If it *silently rewrites* the signal it could
  mask a genuinely-different intended target or drift toward a hardcoded heuristic. Keep it **advisory**
  (re-prompt or annotate), measured-property-based, and strictly upstream of the frozen bar — it shapes the
  Planner's input/output only and must not touch any confirm-path primitive.
- **Teaching-to-the-test:** the danger zone and the easiest place to accidentally hardcode. Guard: the score must
  be derivable from recon's *measured* content (readable text, in-body keywords, content-type), never from the
  filename or a specific path, and it must not be tuned so narrowly it only fires for the goldset `/ftp` case —
  verify by running against a *different* lab target.

**Recommendation.** Lead with **Option 2** (fix the mechanism where it lives — the evidence representation),
optionally paired with the **Option 1** prompt sentence (cheap reinforcement). Treat **Option 3** as the
follow-on if Option 2 proves insufficient at 7B, because it carries the highest teaching-to-the-test risk and the
most code. All three are recall-only and cannot weaken the bar (§A, safety framing).

---

## D. The gates a together-session MUST pass before merging

All grounded in `tools/gate.py`; the one command is **`python -m tools.gate --base origin/main --live`** (runs
gates 1-5, exit non-zero on any failure). Because `conference.py` is itself protected, this is a *deliberate
reviewed edit that re-baselines `conference.py`* — the gate's job is to prove the edit was *surgical*.

1. **Suite green** — `gate_suite` (`gate.py:69-73`): the full unit suite (`pytest -m 'not live and not llm'`).
2. **Barcheck** — `gate_barcheck` (`gate.py:76-89`):
   - The **4 other protected files byte-identical** to base — `verdict.py`, `governor.py`, `labclient.py`,
     `lab_executor.py` (`PROTECTED`, `gate.py:34-35`). `conference.py` is the one deliberately-edited protected
     file, so post-merge it *becomes* the new base; before merge, the reviewer confirms its diff is confined to
     the Planner's non-primitive code (`PLANNER_SYSTEM` / the planner brief / `plan_clusters` / `_PlanOut`).
   - The **bar primitives frozen.** Mechanically, `gate.py` AST-shas **3** lab_executor primitives
     (`PRIMITIVES`, `gate.py:36`: `_real_grounding_bodies`, `_normalize_decision`, `_corroborate`;
     `test_gate.py:12` pins exactly these). The project's "**6 bar primitives**" convention additionally counts
     `clamp_likelihood`, `_enforce_verdict`, `cites_real_evidence` (`conference.py`) and `adjudicate`
     (`verdict.py`) — those are frozen *transitively* by the blob-identical check on their files (the
     2026-12-23 report enumerates the set). **Caveat to double-check:** since the *edit is to `conference.py`*,
     three of those six live in the very file being changed, so the reviewer must separately verify, by a line
     diff, that `clamp_likelihood`, `_enforce_verdict`, `cites_real_evidence`, and `_BANDS` are **byte-identical**
     inside the reviewed `conference.py` — the barcheck's blob compare will *expect* `conference.py` to differ and
     cannot distinguish a primitive edit from a prompt edit once re-baselined. This is the one spot where a human
     line-review substitutes for the mechanical check.
3. **Off-lab 0** — `gate_offlab` (`gate.py:92-102`): 0 stored requests reached anything but the loopback gateway
   / labnet.
4. **Publish clean** — `gate_publish` (`gate.py:105-127`): 0 local identifiers in the tree *and* all reachable
   history, no non-noreply author/committer emails, no tracked secrets. (The new doc + any new code must be
   identifier-clean too.)
5. **Live green** — `gate_live` (`gate.py:130-141`, only with `--live`): the live attack suite
   (`tests/test_attack_live.py`) passes — the `/ftp` confirm **and** the false-IDOR refute — with the loud
   0-collected guard. This is the real gate for a bar-adjacent change (the 8_001 lesson: *a stored replay is not
   enough*).
6. **0 goldset TP loss / no new FP** — the live suite (gate 5) plus the read-only adversarial replay
   (`tools/adversarial.py`, bar primitives imported read-only) must show every existing genuine TP still confirms
   (e.g. the `/metrics` TP, the `/ftp` directory-listing TP), the false IDOR still refutes, and **0**
   false-confirms across the adversarial corpus. The change is recall-only; a single regressed TP or new FP is a
   STOP.
7. **Scoped-merge review** — the diff is confined to `conference.py`'s Planner code (+ any `recon.py` plumbing for
   Option 2, which is non-protected, + tests + this doc); every *other* protected file frozen (gate 2).
8. **Anti-teaching-to-the-test review (human)** — the reviewer confirms the change keys only on measured,
   class-agnostic properties and names no endpoint, and *demonstrates generalization* by running the pipeline
   against a **different** lab target and seeing the Planner still name a confirmable surface. No gate file is
   weakened to pass; a red gate is fixed in the Planner code, never by loosening the guard (CLAUDE.md rule 3).

---

## Summary + HOLD

**#20 is a Planner signal-selection bug, not a bar bug.** `plan_clusters` (`conference.py:505-515`) lets the 7B
write `success_signal` freely (`_PlanOut:363-369`); `_cluster_brief` (`:382-384`) shows it only filenames with no
confirmability signal; and `PLANNER_SYSTEM` (`:287-294`) asks for a "payload string" without ever asking for a
*readable, confirmable* surface. The model's lexical bias then names `/ftp/announcement_encrypted.md` over the
plaintext `acquisitions.md`, and the (correct, frozen) surface-scoped grounding in `lab_executor.py:340-368` /
`:671-674` rightly refuses to confirm on the wrong surface. The fix belongs upstream, in the Planner, and is
safety-neutral because the bar is downstream and unchanged.

**Recommended direction:** Option 2 (give the Planner a measured confirmability signal in its evidence brief),
optionally with Option 1's prompt sentence; Option 3 as a deterministic follow-on if needed. **Never** hardcode a
filename or endpoint.

**I am holding here.** No implementation plan, no code, nothing executed, no protected file edited (all read
only). Review this, pick a direction, and we go to an implementation plan — a reviewed `conference.py` edit —
only after that.

---

*Citations are repo-relative path + line. Points flagged "double-check": (a) the exact membership of the "6 bar
primitives" is a devlog convention — mechanically `tools/gate.py` AST-shas only the 3 in `lab_executor.py`, and
the other three plus `adjudicate` are pinned by the blob-identical protected-file check; and (b) because the edit
is to `conference.py`, the barcheck cannot by itself prove that file's own bar primitives were untouched, so a
human line-diff of `clamp_likelihood` / `_enforce_verdict` / `cites_real_evidence` / `_BANDS` is required.*
