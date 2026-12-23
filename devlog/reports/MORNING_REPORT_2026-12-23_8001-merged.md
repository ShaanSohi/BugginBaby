# Morning report — 8_001 surface-scoped grounding MERGED to public main (prefix-corrected keystone)

**Context.** Applied the architect-approved exact->prefix scoping correction, re-ran the full fail-closed gate,
and **merged the 8_001 keystone to public main**. The corroboration frontier is now closed on main. (The prior
exact-match attempt was aborted by the gate for a directory->file TP loss; this is the corrected, re-reviewed
landing.)

## Phase 1 — the correction (on corroboration-8001)

One predicate line in `_scoped_grounding_bodies`, from EXACT to PREFIX: a request URL path matches a named
surface if it **equals** it OR is **under** it (`p == s or p.startswith(s + "/")`), mirroring
`roe._path_allowed`. This keeps a genuine confirm whose `success_signal` names a **directory** (`/ftp`) and
whose confirming request is a **file under it** (`/ftp/coupons_2013.md.bak`) — the live directory-listing TP
that exact-match downgraded. Added three unit tests (directory->file kept; parent/sibling of a named file
dropped; the `/` boundary respected, so `/ftp` never matches `/ftprandom`).

Still **stricter-only**: `_scoped_grounding_bodies` stays a subset of `_real_grounding_bodies` (the 400-case
subset property stays green) — no new confirms possible; prefix does **not** re-admit the cross-body collisions
(a colliding body is not under the named surface). Branch suite **774 passed**; barcheck: the only delta vs the
prior reviewed commit is that one predicate line plus the new tests; primitives byte-identical. The live
`test_ftp_finding_confirmed_with_impact` now **PASSES** (confirmed).

## Phase 2 — re-merge + 5-part gate (all PASS)

| Gate | Outcome |
|---|---|
| (a) full suite on merged main | **811 passed, 3 xfailed, 0 failed** — `test_ftp_finding` passes; even the D2 live-swarm flake passed this run |
| (b) barcheck | primitives byte-identical (ast-sha + git-diff); `verdict`/`conference`/`governor`/`labclient.py` blob-identical; `_scoped_grounding_bodies` present on main |
| (c) live re-check | the 4 denial-collisions (`9c5346`, `a2805b`, `830e1c`, `e1c0e5`) -> inconclusive; **0 TPs flipped** (/metrics + the /ftp directory->file TP preserved) |
| (d) smoke pipeline run | **off-lab 0** |
| (e) publish gate | **0 identifiers** tree AND all history; no tracked secrets |

All passed -> **pushed main**: `04b5d7f..385ec11`. New public main HEAD = **385ec11**. `_scoped_grounding_bodies`
is now on public main.

## Phase 3 — the win, honestly quantified

Catalog gold-set (OWASP Juice Shop, independent ground truth), re-scored against the merged bar:

| Metric | Before | After |
|---|---|---|
| Confirmed findings | 7 | **3** |
| **Precision** | **0.143** | **0.333** |
| **Recall** | **0.25** | **0.25** (held) |

The four cross-body collision FPs drop to inconclusive (precision **0.143 -> 0.333**); recall **holds** with
**0 TP lost** — the `/metrics` TP stays, and the prefix match preserves the `/ftp` directory-listing TP that
exact-match would have lost. The two residual FPs (`e6534d` over-claim on a non-catalog surface; `a95a90`
denial confirmed via the *corroboration* path) are **out of 8_001's scope**; precision rises further once those
separate classes land. `docs/EVALUATION.md` updated with this before/after (HELD on `catalog-goldset`).

## State

- **8_001 (prefix) is on public main.** The corroboration frontier is closed.
- The **F2 single-path-shell** gap remains open/separate; the `_corroborate` scoping gap (the 3 xfails +
  `a95a90`) is a distinct later together-session item.
- **M8 field capability** is one gate closer (a field confirm is now trustworthier) but stays **gated** on its
  own `[BRIGHT-LINE]` governor/LabClient review.

## Safety

Primitives byte-identical (`_corroborate` / `cites_real_evidence` / `adjudicate` / `_normalize_decision` /
`_real_grounding_bodies`); the four protected files blob-identical; stricter-only by construction (subset of
`_real`); **0 TP loss**; off-lab 0; **only `corroboration-8001` merged** (all other dev branches HELD/unmerged,
off the remote); repo identifier-clean. Every commit carries the noreply identity + `Co-Authored-By: Claude
Opus 4.8`.
