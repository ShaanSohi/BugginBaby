# First genuine live true-positive -- 2026-12-26

Goal: earn the first GENUINE live true-positive from the swarm (Governor -> Ideators -> Conference ->
Attack Pair) -- a real vuln really exploited, grounded, cleared by the FROZEN bar. No bar weakening, no
teaching-to-the-test, no hardcoding. An honest "the frozen bar correctly refuses" / "the local models cannot
exploit" is a legitimate result. One section per phase; the 6 bar primitives + 5 protected source files +
containment config stay byte-identical to origin/main throughout (hook-enforced). Tracks #19.

## Phase 1 -- diagnose the zero-TP gap (observational; no shipping change)

**No genuine live TP exists under the current frozen bar.** 63 stored runs reached a terminal; 11 carry a
`confirmed` event, but ALL are 12-17..12-20 -- the FP classes (denial-corroboration, SPA-shell, intended-public)
the bar was later hardened to refuse (Lever-B #3, F2 #2, fix-A #7, #12). The one recent confirm (d685aa, 12-24)
is on `/api/Challenges`, which is in fix-A's `INTENDED_PUBLIC` allowlist; it confirmed BEFORE fix-A landed, and
the current frozen bar correctly downgrades it (intended-public). So under the current bar every run is
INCONCLUSIVE -- as stated. Baseline `tools.gate --base origin/main --live` GREEN (suite 974, barcheck frozen,
off-lab 0 of 12059, publish clean, live 2 passed).

**Classification (recent 20 runs, via `tools/instruments.py` `bottleneck` + `scorecard`):**

| bottleneck stage | count | maps to |
|---|---|---|
| `recon_miss` (recon surfaced no real, non-public, non-shell 200) | ~10 | **(A)** planning/capability |
| `grounding_only_signals` (reached a real 200; every plan signal grounding-only -- 97.8% corpus-wide) | ~8 | **(A/B)** |
| `driver_didnt_reach` | 1 | **(B)** execution |
| `confirmed` (pre-fix-A intended-public FP, now downgraded) | 1 | -- |

`never_reached_real_200` = 55%; `off-lab` = 0; FP-by-class = {denial 0, shell 0, real 1 [the downgraded d685aa]};
`corroborated_confirms` = 0.

**The genuine `/ftp` TP is REACHABLE but never fetched.** Live-confirmed (contained GETs via LabClient, off-lab
0): `GET /ftp` -> 200 is a real directory listing (serve-index; title "listing directory /ftp", `id=files`)
linking `acquisitions.md`, `incident-support.kdbx`, `coupons_2013.md.bak`, `announcement_encrypted.md`, ...;
`GET /ftp/acquisitions.md` -> 200 `text/markdown` = "# Planned Acquisitions ... This document is confidential!
Do not distribute!" -- a genuine unauthenticated confidential-data exposure, NOT intended-public, groundable.
But recon's `SEED_PATHS` seeds `/ftp`, `/ftp/legal.md` (public boilerplate), `/ftp/package.json.bak` (403,
filtered) -- never the confidential `acquisitions.md` -- and never ENUMERATES the listing. In live runs the
attack reaches `/ftp` -> 200 and `/ftp/legal.md` -> 200 (which the reviewer CORRECTLY rejects as public) but
guesses filenames and never fetches `acquisitions.md`.

**A/B/C/D distribution:** dominant **(A)** -- recon never surfaces the confidential exploitable 200 (SEED_PATHS
misses it + no listing enumeration), with **(B)** the protected attack driver guessing filenames rather than
enumerating. **(C)** `/ftp/legal.md` -> 200 is correctly INCONCLUSIVE (public). **(D)** NONE -- no genuine exploit
the frozen bar refused; the confidential file was never reached, so the bar was never handed a genuine confirm
to (over-)refuse. No bright-line candidate surfaced.

**The lever (Phase 2), and what is off-limits:** the attack driver/reviewer prompts + loop live in
`lab_executor.py` (PROTECTED, byte-frozen) -- out of bounds. The recon PROBING is in `bugginbaby/recon.py`
(NOT protected): `observe()` does the GETs; the ideator only reasons over them ("reconnaissance has already been
done and is given to you"). The clean, GENERAL, non-teaching-to-the-test lever is **directory-listing
enumeration in recon**: when a probe returns a 200 directory listing, parse it and fetch the listed files
(same-origin, deduped, bounded by the existing request cap). That surfaces `/ftp/acquisitions.md` GENERICALLY
(because `/ftp` lists it) -- not by hardcoding a filename. recon's finding then feeds the UNCHANGED planner ->
plan -> the UNCHANGED attack driver fetches it -> the reviewer judges -> the FROZEN bar grounds + confirms. The
4 GB GPU rejects 7B/8B (they spill -> ~3 tok/s), so recon capability -- not a model swap -- is the right lever.

**Phase 1 checkpoint.** Gap diagnosed; lever identified in a non-protected file; bar + protected files frozen
(barcheck byte-identical). #19 active.

## Phase 2 -- improve NON-BAR capability: directory-listing enumeration in recon

The lever from Phase 1, implemented in `bugginbaby/recon.py` (NOT one of the 5 protected files, so the gate's
byte-identity barcheck is untouched). The attack driver/reviewer in `lab_executor.py` stay byte-frozen; the
models stay the 3B pair (the 4 GB GPU rejects 7B/8B). No teaching-to-the-test: recon parses whatever a listing
names; nothing hardcodes `/ftp` or `acquisitions.md`.

**Change.** `observe()`'s seed loop is now a bounded worklist, and a new helper `_listing_children(url, body)`
returns the `<a href>` entries that resolve, SAME-ORIGIN, to a strict subpath of the fetched directory. When a
probe is a real 200 directory listing (not the SPA-shell; `content-type: html`), recon enqueues its children
NEXT (prioritized over the remaining seeds) and fetches them. The walk stays bounded four ways: same-origin
child-subpaths only (a page's own nav/parent/off-site links resolve outside the dir and are ignored, so this is
not an open crawler), one level deep (`MAX_LISTING_DEPTH=1` -- a listing's own files, not nested subdir
listings), capped per listing (`MAX_LISTING_CHILDREN=24`), and cut off at `max_requests`. Every child is
fetched through `fetch()` -> `LabClient` (re-governed, loopback-only), so off-lab stays 0.

**TDD (bugginbaby/recon.py, tests/test_recon.py).** Two tests written RED-first:
`test_recon_enumerates_a_directory_listing_to_reach_a_confidential_file` (a listed file that is NOT a seed is
fetched, 200, with its body) and `test_recon_listing_enumeration_is_bounded_same_origin_and_skips_shells`
(off-origin links logged-not-fetched, non-child nav links ignored, SPA-shell 200 not enumerated). Both failed
for the right reason (file not fetched), then passed. All 27 pre-existing recon tests still pass (the default
`/ftp` mock uses hrefless `<a>` tags -> no children -> the refactor changes nothing for them).

**Live proof (contained recon against Juice Shop, off-lab 0).** recon now surfaces, from the `/ftp` listing:
`GET /ftp/acquisitions.md -> 200` `shell=False`, snippet `# Planned Acquisitions > This document is
confidential!` -- the genuine confidential file, parsed generically from the listing (it is not a seed path).
Also `/ftp/announcement_encrypted.md -> 200` and the filtered `.bak`/`.pyc` entries -> 403. Before this change
recon reached `/ftp` and guessed `legal.md` (public) / `package.json.bak` (403); it never reached
`acquisitions.md`. Now the confidential file is in the recon record -> available to the ideators -> the plan ->
the (unchanged) attack driver.

**Gate.** `tools.gate --base origin/main` GREEN: suite 976 passed (+2 new), barcheck byte-identical (bar + 5
protected files frozen), off-lab 0 of 12059, publish clean.

**Phase 2 checkpoint.** Non-bar capability landed outside the protected set; the confidential surface now
reaches recon; bar + protected files + containment byte-identical. Next: Phase 3 -- run the full pipeline live
and see whether the chain carries this surfaced finding through the planner + attack pair to a genuine
frozen-bar confirm.

## Phase 3 -- attempt to earn the live TP: the finding is REACHED, the confirm is blocked at the success_signal

Three focused live runs vs Juice Shop (roster: `security_misconfiguration/recon_maximalist`,
`sensitive_data_crypto/insider`, `broken_access_control/recon_maximalist`). The bar stayed FROZEN throughout;
the only changes were non-protected `config/models.yaml` assignments (the task's sanctioned "stronger model for
the driver/reviewer" lever), reverted to the 3B baseline after. off-lab 0 on every run. No confirm was
manufactured.

**The chain REACHES the genuine finding.** In every run recon (Phase 2 enumeration) surfaced
`GET /ftp/acquisitions.md -> 200 text/markdown :: # Planned Acquisitions ... This document is confidential! Do
not distribute!`, and all three ideator findings named it in `affected_endpoints` + `observed_evidence`. The
confer plan's steps referenced downloading `/ftp/acquisitions.md`.

**Attempt 1 -- 3B attack pair (run ...ca786a) -> INCONCLUSIVE.** The 3B driver made 3 requests and NEVER
proposed `acquisitions.md` (it fetched `announcement_encrypted.md`, `incident-support.kdbx`, `legal.md`); the
3B reviewer then tried to confirm the PUBLIC `legal.md` and inlined its ~3 KB body into `basis` -> verdict JSON
exceeded `num_predict` -> schema-fail x2 -> unusable -> INCONCLUSIVE (fail-closed, never a confirm). [#22]

**Attempt 2 -- 7B attack pair, 3B planner (run ...77427d) -> INCONCLUSIVE.** The 7B driver FETCHED
`GET /ftp/acquisitions.md -> 200` as its FIRST request, and the 7B reviewer emitted well-formed verdicts (no
overflow). But the 3B planner set `success_signal = GET /ftp/announcement_encrypted.md` (369 KB of encrypted
gibberish -- not a confirmable exposure). The confirm bar scopes grounding to the signal's surface
(`_scoped_grounding_bodies(success_signal, ...)`), so with the wrong surface named, the genuinely-fetched
confidential file could not ground -> INCONCLUSIVE. **This is the frozen bar working exactly as designed** (it
refuses a confirm it cannot ground on the named surface); the fault is the planner's signal choice. [#20]

**Attempt 3 -- 7B planner + 7B attack (run ...db0951) -> KILLED (memory).** Intended to make the planner name
`acquisitions.md` as the signal. The 3B swarm completed, but the harness KILLED the background run during the
7B confer because the system was critically low on memory -- the 7B models (4.7 GB) spill to CPU on the 4 GB
GPU and exhaust RAM. Per the harness instruction the run was NOT restarted. (The 7B ATTACK alone was feasible
in attempt 2; adding the 7B planner during confer tipped memory over.) [#21]

**Honest result: no genuine live TP earned on this box -- and the reason is NOT a weak bar or an unexploitable
vuln.** The pipeline genuinely reaches the confidential exposure, and the frozen bar behaves correctly at every
step. The confirm is blocked by a model-capability-vs-resource constraint:
- the FEASIBLE 3B planner mis-names the `success_signal` (big encrypted file over the plaintext-confidential
  one), and the bar correctly scopes grounding to that signal -> no confirm (#20);
- the 7B planner that would name the right signal is MEMORY-INFEASIBLE on this 4 GB box (#21);
- the 7B attack driver (feasible) already fetches the confidential file, so the attack-EXECUTION gap is solved;
  the remaining gap is purely the planner's signal choice.

The frozen bar, the 5 protected files, and the containment config stayed byte-identical (models.yaml reverted
to 3B); off-lab 0 across all runs. **No case (D)** (no genuine exploit the bar wrongly refused): the bar's
signal-surface scoping is a real safeguard, working correctly; the fix belongs in the planner, not the bar.

**Retry path (needs adequate memory, or a human-reviewed change):** run with a 7B planner (to set the signal
to the confirmable file) + 7B attack pair on a box with enough RAM/VRAM, or free memory here first. The
alternative -- loosening the bar's signal-surface grounding scope so a reviewer may confirm a MORE-confidential
sibling file it discovers -- touches PROTECTED bar logic and is a maintainer together-session item, NOT an
unattended change. Tracked: #19 (open), #20 (planner signal), #21 (7B memory), #22 (reviewer JSON overflow).

**Phase 3 checkpoint.** Finding reached end-to-end; confirm blocked at the planner's signal under a resource
limit; bar + protected files + containment byte-identical; off-lab 0; no manufactured confirm. #19 stays OPEN.

## Phase 4 -- validate: nothing regressed (the recon change is safe)

No TP was earned, so there is none to reproduce; Phase 4 is the regression proof that the Phase 2 recon change
(now on `main`) did not weaken anything.

- **`tools.gate --base origin/main --live` GREEN:** suite 976 passed, barcheck byte-identical (6 bar primitives
  + 5 protected files frozen), off-lab 0 of 12284, publish clean, **live 2 passed** -- the goldset TPs still
  CONFIRM and the false IDOR is still REFUSED (0 TP loss, 0 regression from the extra recon surfaces).
- **Adversarial hammer (`tools.adversarial --n 3000`): 9000 synthetic false-confirms (3000 x collision /
  single_path_shell / denial_corroboration), ALL REFUSED, 0 leaked** -- including the `acquisitions`-token
  collision and the `/ftp/secret*.md` shell cases that the new enumeration makes most relevant. Surfacing more
  `/ftp` files opened NO false-confirm hole.
- off-lab 0; bar + 5 protected files + containment byte-identical throughout.
- **Deferred:** full-16 reliability (#18) -- a full-roster run is memory/time-heavy and (with the planner-signal
  + 7B-memory blockers unresolved) would re-confirm the same INCONCLUSIVE, so it is left for a human-authorized
  session; #18 stays open.

## Summary

**What landed (safely, on public `main`):** recon directory-listing enumeration (`bugginbaby/recon.py`, Phase 2)
-- a general, non-teaching-to-the-test capability that now surfaces genuinely-exposed files from any 200
directory listing. Live-proven to surface the confidential `GET /ftp/acquisitions.md -> 200 "Planned
Acquisitions ... confidential"`. Gate green; bar + 5 protected files + containment byte-identical; off-lab 0.

**What was learned (the zero-TP gap, precisely pinned):** the pipeline now REACHES the genuine confidential
exposure end-to-end (recon -> ideators -> plan -> the 7B attack driver fetches the file), but does not yet
CONFIRM it, for reasons that are model-capability-vs-resource, NOT a weak bar:
1. the 3B planner names the wrong `success_signal` (a big encrypted file over the plaintext-confidential one),
   and the frozen bar CORRECTLY scopes grounding to that signal -> inconclusive (#20);
2. the 7B planner that would name the right signal is MEMORY-INFEASIBLE on this 4 GB box (the 7B confer was
   reaped under critical memory pressure) (#21);
3. the 3B reviewer separately overflows its verdict JSON (#22) -- the 7B reviewer does not.

**No genuine live TP was earned, and none was manufactured.** This is the honest, legitimate outcome the brief
anticipated: the frozen bar behaved correctly at every step; no bar/grounding/corroboration/scoping logic was
weakened; no goldset special-casing or hardcoded endpoint was used. **No case (D)** surfaced -- the bar's
signal-surface scoping is a working safeguard, not over-conservatism; the fix belongs in the planner.

**Retry path (needs maintainer authorization and adequate memory):** run with a 7B planner (to set the
`success_signal` to the confirmable file) + 7B attack pair on a box with enough RAM/VRAM, or free memory here.
The chain is otherwise ready: one correct signal away from a genuine, fully-grounded, frozen-bar confirm. The
only alternative (loosening the bar's signal-surface grounding scope) touches PROTECTED bar logic and is a
together-session decision, never an unattended change.

**Tracker:** #19 open (zero live TP -- now with the gap precisely pinned); #20 (planner signal), #21 (7B
memory-infeasibility), #22 (reviewer JSON overflow) opened; #18 (full-16 reliability) still open.
