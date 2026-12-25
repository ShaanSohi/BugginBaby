# Bar changelog

Append-only record of every **bright-line** change -- the confirm bar / governor / `LabClient` / the
confirm-bar functions + GATE in `lab_executor.py` -- and the gate evidence that let it land. A
bright-line change lands ONLY through the maintainer together-session **and** a green fail-closed
gate; this file is the public audit trail that it did.

New PASS lines are auto-appended by `python -m tools.gate --changelog` (9_006 / 9_031) after a full
gate run (suite / barcheck / off-lab-0 / publish [/ live]). The barcheck proves the 5 protected
files are blob-identical and the bar primitives' AST-sha matches the base, so a line here means the
bright line was verified byte-identical at that commit (or, for a deliberate change, reviewed).

## History

- **8_001 surface-scoped grounding** (merged into `main`) -- the confirm gate grounds an
  uncorroborated confirm only on a body from the surface its `success_signal` names, matched by
  PREFIX (`p == s or p.startswith(s + "/")`). Catalog precision 0.143 -> 0.333, recall 0.25 held,
  0 TP lost. The earlier EXACT-match attempt was gate-ABORTED (a `/ftp` directory->file TP loss the
  live suite caught, which the stored-corpus replay missed) -- which is why the live attack suite is
  part of `tools/gate.py --live`.

- **Lever-B surface-scoped corroboration** (merged into `main`, authorized together-session
  2026-12-23; issue #3). `_corroborate`'s transition/differential/sentinel checks saw only a flat
  status list, so they could corroborate across UNRELATED responses (401 on one surface + 200 on
  another "confirming" a claim; any two differing endpoints an "IDOR"; a sentinel only in the SPA
  shell). The corroborated path is HIGH-confidence (a `True` skips the grounding gate), so these were
  the most dangerous latent false-confirms. Fix: a fail-safe WRAPPER `_corroborate_scoped` that keeps
  a `True` only when the corroboration is coherent on ONE resource/route (transition on the same path,
  differential within the same collection, sentinel in a non-shell grounded body) and otherwise
  DEMOTES `True -> None` (defer to the 8_001 grounding gate); `False`/`None` pass through unchanged
  (a monotonicity property test pins this). **sha-unchanged proof:** `_corroborate` = `93a9f057a275`,
  `_real_grounding_bodies` = `94b4ddaa69c1`, `_normalize_decision` = `eeea713c6fe0` -- ALL unchanged;
  `verdict`/`conference`/`governor`/`labclient` blob-identical; the `lab_executor.py` diff is confined
  to the 3 new helpers + the single gate-caller swap. **TP preservation:** the stored corpus has 10
  confirmed verdicts, ALL `corroborated=None` -> Lever-B is a no-op on every one (10 before = 10
  after, 0 TP lost); the live `/ftp` TP still confirms; full suite 784 green.

- **#5 Conference scorer floor + planner skip** (merged into `main`, authorized together-session
  2026-12-23). The Conference `_rank` scorer loop and `plan_clusters` planner loop propagated an
  `LLMError` (a truncated-JSON model output under load) as an unhandled crash, aborting the whole
  conference -- while the falsifier step already degraded gracefully. Fix (mirrors falsify): `_rank`
  catches `LLMError` and appends `_floored_item(c)` -- a `RankedItem` with `support='no'` and
  **score = 0.0** (`likelihood * impact`, `impact=0`), built through the untouched primitives, so it
  can never be prioritized or confirmed; `plan_clusters` catches `LLMError` and skips that cluster
  (a coverage gap routed to the weak pile for the human, never a false-confirm). **sha-unchanged
  proof:** `cites_real_evidence` = `700bfa2a831a`, `clamp_likelihood` = `a674a3cf5ab2`,
  `_enforce_verdict` = `83e5cd76d5e2` -- ALL unchanged; `verdict`/`governor`/`labclient`/`lab_executor`
  blob-identical; the `conference.py` diff is confined to exactly 3 hunks (the `_floored_item` helper
  + the two loop try/excepts). Full suite 787 green (incl. 3 new fail-closed tests).

- **F2 single-path app-shell exclusion** (merged into `main`, authorized together-session 2026-12-23;
  issue #2). The confirm gate's SPA-shell exclusion was COUNT-based -- a shell fingerprint (title + script
  srcs) was dropped only when served at >=2 DISTINCT paths this attack. The app shell echoed at just ONE
  new path (e.g. an unknown route under /ftp) slipped through and could ground an uncorroborated confirm.
  Fix: the KNOWN root shell signature -- recon's `shell_signature(GET /)`, persisted by the ideator and
  read ONCE at the gate -- is ALSO added to the exclusion set, threaded through the shared grounding
  primitives (`_real_grounding_bodies` + `_scoped_grounding_bodies` + `_corroboration_is_grounded` +
  `_corroborate_scoped`), so it fixes BOTH the 8_001 grounding gate and Lever-B's sentinel path at once.
  **Stricter-only:** `shells` only GROWS, so a confirm can only turn INTO an inconclusive, never the
  reverse; an empty sig == pre-F2 behavior (no-op), so an absent recon sig changes nothing. **Wiring note:**
  the RAW `shell_signature(root.body)` is persisted, NOT `(obs.title, obs.scripts)` -- `obs.scripts` are
  RESOLVED urls, not the raw `<script src>` the signature keys on, which would silently no-op on relative
  srcs. **sha-change proof:** `_real_grounding_bodies` = `94b4ddaa69c1` -> `e6bbe3a881e2` (the ONLY
  bar-primitive change, authorized); `_corroborate` = `93a9f057a275` and `_normalize_decision` =
  `eeea713c6fe0` UNCHANGED; `cites_real_evidence`/`clamp_likelihood`/`_enforce_verdict`/`adjudicate`
  untouched (verdict/conference/governor/labclient blob-identical). **0-TP proof:** the full LIVE suite is
  green (36 passed) -- the genuine `/ftp` backup-file exposure STILL confirms (`GET /ftp/acquisitions.md ->
  200`), the false IDOR stays refused, off-lab 0; a stored replay would have missed a live-only flip (the
  8_001 lesson), so the gate ran live. Full unit suite 795 green (incl. 6 new F2 tests: single-path
  exclusion, real-body preservation, no-op back-compat, 50-shell fuzz, subset property, end-to-end wiring).

## #7 fix A -- intended-public allowlist (precision; stricter-only; recall-held)

An uncorroborated confirm whose claim names ONLY endpoints the target INTENDS to be public is reaching
intended data, not a finding -> downgraded to inconclusive. Landed as the authorized #7 together-session
("Fixes #7"), chosen from the #7 shadow-replay matrix (docs/goldset/PRECISION_MATRIX.md): A alone is the
clean win -- precision 0.625 -> 0.714 with ZERO recall loss (it kills the /api/Challenges intended-public
false positive and keeps the /ftp subtree + /metrics + /rest/admin exposures). **Stricter-only:** the hook
fires ONLY after a confirm already SURVIVES the (unchanged) bar and can only turn that confirm INTO an
inconclusive, never create one; an empty allowlist is a no-op; a claim naming any non-public surface stands.
**Mechanism:** a new module `bugginbaby/precision.py` (`signal_surfaces` + `INTENDED_PUBLIC` +
`intended_public_downgrade`) called from a new always-on hook in `lab_executor.execute`, placed AFTER
`adjudicate` returns outcome=="confirmed"; `INTENDED_PUBLIC` is a per-target, bar-adjacent allowlist -- the
one reviewed knob, the architect-session's to tune per target. **sha-change proof:** ALL 6 bar primitives
UNCHANGED -- `_real_grounding_bodies`=e6bbe3a881e2, `_corroborate`=93a9f057a275, `_normalize_decision`=
eeea713c6fe0 (lab_executor AST-shas frozen), and `cites_real_evidence`=700bfa2a831a / `clamp_likelihood`=
a674a3cf5ab2 / `_enforce_verdict`=83e5cd76d5e2 untouched (verdict/conference/governor/labclient blob-
identical to origin/main). The lab_executor diff is CONFINED to the hook (one import + the downgrade
branch); every existing decision line is byte-identical. **0-TP proof:** the shadow-replay matrix shows
TP 5 -> 5 (recall held 1.0) and the FULL LIVE suite is green -- the genuine /ftp exposure STILL confirms,
the false IDOR stays refused, off-lab 0; a stored replay alone is not enough (the 8_001 lesson), so the gate
ran live. Full unit suite 933 green (incl. tests/test_precision.py + 2 lab_executor hook tests).

## #12 _corroborate transition direction -- only DENIED->SUCCESS corroborates (stricter-only)

`_corroborate`'s same-path transition check was direction-AGNOSTIC: it corroborated ANY `frm -> to`
status change observed on one path, so a benign same-direction change -- `200 -> 401` (auth re-enforced
after a first hit) or `200 -> 500` (server error) -- stood as a HIGH-confidence corroboration (a `True`
skips the grounding gate), the same class of latent false-confirm as Lever-B. Landed as the authorized
#12 together-session ("Fixes #12"). **Fix:** a one-line guard in the transition branch --
`if not (frm in (401, 403) and 200 <= to < 300): return None` -- so ONLY a DENIED->SUCCESS flip
(`401/403 -> 2xx`, the actual access/bypass signature) corroborates; every other direction returns
`None` and falls through to the UNCHANGED grounding gate. **Stricter-only:** the guard only turns a
transition `True` INTO `None` (defer to grounding), never the reverse; `False`/`None` pass through
unchanged -- a confirm can only become harder, never easier. **sha-change proof:** `_corroborate` =
`93a9f057a275` -> `15ae777b6920` (the ONLY bar-primitive change, authorized); `_real_grounding_bodies`
= `e6bbe3a881e2` and `_normalize_decision` = `eeea713c6fe0` UNCHANGED; `cites_real_evidence` =
`700bfa2a831a` / `clamp_likelihood` = `a674a3cf5ab2` / `_enforce_verdict` = `83e5cd76d5e2` untouched
(`verdict`/`conference`/`governor`/`labclient` blob-identical to origin/main). The `lab_executor.py`
diff is CONFINED to the 5-line guard; every existing decision line is byte-identical. **0-TP proof:**
the FULL LIVE suite is green (41 passed) -- the genuine `/ftp` backup-file escalation STILL confirms
(`GET /ftp/acquisitions.md -> 200`, grounded via code-check with no transition, so the guard is a no-op
for it), off-lab 0; the two previously-`xfail` wrong-direction cases (`200 -> 401` reverse, `200 -> 500`)
now REFUSE and are un-`xfail`ed in `tests/test_adversarial_extended.py` (the third #12 case, cross-path,
already refused and needed no change). A stored replay alone is not enough (the 8_001 lesson), so the
gate ran live.

## Gate-PASS log (auto-appended by tools/gate.py --changelog)
