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
