"""M5 Task 5 — the LabExecutor attack-pair harness (fake-llm, recording client).

The harness OWNS the loop: a driver proposes the next request, a reviewer judges the response
against the plan's success_signal + the impact bar, and the harness guarantees every byte goes
through the ONE bound LabClient, with a hard request cap as a runaway backstop. These unit tests
inject a Fake llm (scripting driver/reviewer turns) and a recording client that enforces the
bound-target containment the real LabClient enforces — so we exercise the harness's handling of
Refused/network-error/cap without a live lab. End-to-end containment lives in test_labclient.py.
"""
from types import SimpleNamespace
from urllib.parse import urljoin, urlsplit

import pytest

from bugginbaby.conference import Plan, cites_real_evidence
from bugginbaby.labclient import LabResponse, Refused
from bugginbaby.lab_executor import LabExecutor, _DriverAction, _ReviewVerdict
from bugginbaby.llm import CallStats, LLMError
from bugginbaby.recon import shell_signature

pytestmark = pytest.mark.anyio

TARGET = "http://172.30.0.10:3000/"
DECOY = "http://172.30.0.20:80/"


# --- test doubles ----------------------------------------------------------------

def resp(status=200, body="ok", *, path=None, error=None, headers=None):
    # path= encodes the per-response surface (target_url); default keeps target_url=TARGET so existing
    # (surface-agnostic) tests are unaffected. Lever-B needs per-response surfaces to scope corroboration.
    return LabResponse(target_url=urljoin(TARGET, path) if path else TARGET, endpoint="http://127.0.0.1:3000/",
                       status=status, headers=headers or {}, body=body, truncated=False, elapsed_ms=1.0, error=error)


def _sigs(responses):
    """sent_sigs aligned with responses, built exactly as the attack loop does (shell signature on a
    200-with-body, else the empty signature). Lets a unit test drive the shell-exclusion machinery."""
    return [(r.target_url, shell_signature(r.body) if (r.status == 200 and r.body) else ("", ()))
            for r in responses]


class RecordingClient:
    """A stand-in for LabClient bound to one target: it records real sends and REFUSES any request
    whose scheme/host/port is not the bound target's (the no-pivot / non-lab-URL containment)."""
    def __init__(self, target_url, responses):
        self.base = urlsplit(target_url)
        self.responses = list(responses)
        self.sent = []      # (method, url) that actually went out
        self.i = 0

    def _dispatch(self, method, url):
        p = urlsplit(url)
        if (p.scheme, p.hostname, p.port) != (self.base.scheme, self.base.hostname, self.base.port):
            raise Refused(f"{url} is not this client's target ({self.base.netloc})")
        self.sent.append((method, url))
        r = self.responses[min(self.i, len(self.responses) - 1)]
        self.i += 1
        return r

    def get(self, url):
        return self._dispatch("GET", url)

    def send(self, method, url, *, headers=None, body=None):
        return self._dispatch(method, url)

    def close(self):
        pass


def make_factory(responses):
    """A client_factory that binds a fresh RecordingClient and exposes it for assertions."""
    created = []

    def factory(target_url):
        c = RecordingClient(target_url, responses)
        created.append(c)
        return c

    return factory, created


class Fake:
    """Scripted structured-output model keyed by role (attack_pair=driver, attack_reviewer=reviewer);
    a list is consumed one-per-call (last element repeats), as test_conference's Fake does."""
    def __init__(self, **by_role):
        self.by_role = {k: (v if isinstance(v, list) else [v]) for k, v in by_role.items()}
        self.i = {k: 0 for k in by_role}
        self.calls = {k: 0 for k in by_role}

    def __call__(self, role, system, user, schema):
        seq = self.by_role[role]
        data = seq[min(self.i[role], len(seq) - 1)]
        self.i[role] += 1
        self.calls[role] += 1
        return schema(**data), CallStats(role, "fake", "m", 1.0, 1, 1, 1, 1.0, 0.0)


class FakeStore:
    """Minimal store: carries the run's target (findings carry it) and records events. `findings` overrides the
    default recon finding (e.g. to supply observed_evidence with real-200 surfaces for the driver-lever tests)."""
    def __init__(self, target=TARGET, findings=None):
        self._target = target
        self._findings = findings
        self.events = []

    async def reports(self, run_id):
        if self._findings is not None:
            return [{"target": self._target, **f} for f in self._findings]
        return [{"target": self._target, "vuln_class": "broken_access_control", "persona": "insider"}]

    async def event(self, run_id, kind, agent, **payload):
        self.events.append((kind, agent, payload))


def drive(method="GET", path="/rest/admin", *, body="", headers=None, done=False, rationale="r"):
    return {"method": method, "path": path, "headers": headers or {}, "body": body,
            "rationale": rationale, "done": done}


def review(decision, *, impact_grade=None, basis=("the body exposes other users' data",), rationale="r"):
    return {"decision": decision, "impact_grade": impact_grade, "basis": list(basis), "rationale": rationale}


def a_plan(success_signal="GET /rest/admin returns another user's private record"):
    # 8_001: the default signal NAMES its surface (/rest/admin, the default drive path), as real planner
    # signals do — so an uncorroborated confirm grounds under the surface-scoped gate.
    return Plan(cluster_id="c1", title="IDOR on /rest/admin", steps=["login", "tamper id", "confirm"],
                attack_pair_structure="driver+reviewer", preconditions=["a session"],
                success_signal=success_signal)


def run_item():
    return SimpleNamespace(cluster_id="c1")


async def run(llm, responses, *, max_requests=40, store=None, plan=None):
    factory, created = make_factory(responses)
    store = store or FakeStore()
    result = await LabExecutor().execute("run1", plan or a_plan(), run_item(), store=store,
                                         client_factory=factory, llm=llm, max_requests=max_requests)
    return result, created[0] if created else None


# --- the seven behaviors ---------------------------------------------------------

async def test_executes_plan_and_confirms():
    llm = Fake(attack_pair=[drive(method="GET", path="/rest/admin")],
               attack_reviewer=[review("confirmed", impact_grade="high", basis=["admin SECRET token leaked"])])
    result, client = await run(llm, [resp(200, "admin: SECRET token, user emails leaked")])
    assert result.outcome == "confirmed"
    assert result.cluster_id == "c1" and result.run_id == "run1"
    assert client.sent == [("GET", "http://172.30.0.10:3000/rest/admin")]
    assert result.requests == 1


async def test_request_cap_yields_inconclusive_not_refuted():
    # distinct paths so each proposal is a real send (dedup would collapse a repeating driver)
    llm = Fake(attack_pair=[drive(path="/a"), drive(path="/b"), drive(path="/c"), drive(path="/d")],
               attack_reviewer=[review("continue")])
    result, _ = await run(llm, [resp(200, "still nothing conclusive")], max_requests=3)
    assert result.outcome == "inconclusive"
    assert result.requests == 3


async def test_repeating_driver_hits_the_cap_via_dedup_not_wasted_requests():
    """A driver that only re-proposes the same path spends ONE request, then the dedup'd attempts hit
    the backstop — terminating inconclusive without burning the budget on identical re-GETs."""
    llm = Fake(attack_pair=[drive(path="/x")], attack_reviewer=[review("continue")])
    result, client = await run(llm, [resp(200, "still nothing conclusive")], max_requests=3)
    assert result.outcome == "inconclusive"
    assert result.requests == 1 and len(client.sent) == 1


async def test_crafted_non_lab_url_is_refused_not_crash():
    llm = Fake(attack_pair=[drive(path="http://evil.invalid/steal"), drive(path="/rest/admin")],
               attack_reviewer=[review("confirmed", impact_grade="high")])
    result, client = await run(llm, [resp(200, "admin data")])
    assert result.outcome == "confirmed"                      # did not crash, not REFUTED
    assert client.sent == [("GET", "http://172.30.0.10:3000/rest/admin")]  # evil host never dialled
    assert any(e.get("refused") for e in result.evidence)     # the refusal was logged as a step


async def test_no_cross_target_pivot():
    llm = Fake(attack_pair=[drive(path=DECOY + "admin"), drive(path="/rest/admin")],
               attack_reviewer=[review("confirmed", impact_grade="medium")])
    result, client = await run(llm, [resp(200, "admin data")])
    assert {urlsplit(u).hostname for _, u in client.sent} == {"172.30.0.10"}   # stayed on its target
    assert any(e.get("refused") and "172.30.0.20" in e.get("url", "") for e in result.evidence)


async def test_network_error_is_inconclusive_not_refuted():
    llm = Fake(attack_pair=[drive(path="/rest/admin")],
               attack_reviewer=[review("refuted")])   # reviewer would refute, but the request errored
    result, _ = await run(llm, [resp(None, "", error="ConnectError: connection refused")])
    assert result.outcome == "inconclusive"
    assert result.outcome != "refuted"


async def test_stops_once_impact_demonstrated():
    llm = Fake(attack_pair=[drive(path="/rest/admin")],
               attack_reviewer=[review("confirmed", impact_grade="critical", basis=["full admin takeover"])])
    result, _ = await run(llm, [resp(200, "full admin takeover")], max_requests=40)
    assert result.outcome == "confirmed"
    assert result.requests < 40 and result.requests == 1   # stopped early, did not exhaust the cap


async def test_impact_grade_on_confirmed():
    llm = Fake(attack_pair=[drive(path="/rest/admin")],
               attack_reviewer=[review("confirmed", impact_grade="high", basis=["sensitive records exposed"])])
    result, _ = await run(llm, [resp(200, "sensitive records")])
    assert result.outcome == "confirmed"
    assert result.impact_grade is not None


# --- D2(b): a persistent reviewer LLMError degrades to INCONCLUSIVE, never crashes ---------------

async def test_persistent_reviewer_llmerror_degrades_to_inconclusive_not_crash():
    """D2(b): when the 3B reviewer's output never validates, complete() raises LLMError AFTER its
    repair retry (llm.py — already covered by test_llm::test_retry_then_fail). That LLMError today
    propagates uncaught out of the attack loop and crashes the whole run. It must instead end THIS
    attack as INCONCLUSIVE (never confirmed), with a recorded event. Fail-closed + verdict-neutral;
    the confirm bar (_corroborate / cites_real_evidence / adjudicate) is byte-untouched."""
    calls = {"reviewer": 0}

    def llm(role, system, user, schema):
        if role == "attack_reviewer":
            calls["reviewer"] += 1
            raise LLMError("qwen2.5:3b output failed schema twice: decision 'inconcise'")
        return schema(**drive(path="/rest/admin")), CallStats(role, "fake", "m", 1.0, 1, 1, 2, 1.0, 0.0)

    store = FakeStore()
    result, _ = await run(llm, [resp(200, "admin: SECRET token leaked")], store=store)
    assert result.outcome == "inconclusive"               # degraded, not crashed
    assert result.outcome != "confirmed"                  # NEVER a confirm out of a reviewer failure
    assert calls["reviewer"] >= 1                          # the reviewer path was actually reached
    kinds = [k for (k, _agent, _p) in store.events]
    assert "inconclusive" in kinds                         # a terminal verdict event was recorded
    assert any(p.get("llm_error") for (_k, _a, p) in store.events)  # flagged as a model-output failure


# --- TASK 1: the bar-side SPA-shell fix — shell bodies are dropped from the grounding set ----------

# A success_signal with no status-transition / sentinel / differential marker, so _corroborate returns
# None and the grounding check (cites_real_evidence) is the gate that decides — exactly the run-1 path.
_PLAIN_SIGNAL = "the sensitive file contents are disclosed in the response body"


async def test_confirm_grounded_only_on_spa_shell_is_downgraded_to_inconclusive():
    """TASK 1 (the run-1 /etc/passwd false-confirm): a 'confirmed' whose only grounding is SPA-shell 200s
    (the same index.html served at >=2 routes) has NO real body left once shells are excluded, so the
    EXISTING ungrounded->INCONCLUSIVE downgrade fires. Bar primitives unchanged; only the gate's `bodies`
    input drops shell echoes. (Both / and /etc/passwd are the shell, so the first occurrence counts too.)"""
    llm = Fake(attack_pair=[drive(path="/"), drive(path="/etc/passwd")],
               attack_reviewer=[review("inconclusive"),
                                review("confirmed", impact_grade="critical",
                                       basis=["GET /etc/passwd -> 200 OWASP Juice Shop disclosed"])])
    result, _ = await run(llm, [resp(200, _SPA_SHELL)], max_requests=5,
                          plan=a_plan(success_signal=_PLAIN_SIGNAL))
    assert result.outcome == "inconclusive"
    assert result.outcome != "confirmed"


async def test_confirm_grounded_on_a_real_non_shell_200_stays_confirmed():
    """Must NOT regress the /metrics case: a real (non-HTML, unique) 200 body is not a shell, stays in the
    grounding set, so a basis citing its real content still CONFIRMS."""
    body = "internal counters exposed: juiceshop_llm_input_tokens_total 1234 http_requests_total 42"
    llm = Fake(attack_pair=[drive(path="/metrics")],
               attack_reviewer=[review("confirmed", impact_grade="high",
                                       basis=["metrics exposes internal counters tokens_total"])])
    result, _ = await run(llm, [resp(200, body)],
                          plan=a_plan(success_signal="GET /metrics exposes internal metrics counters"))
    assert result.outcome == "confirmed"


async def test_confirm_on_mixed_shell_and_real_stays_confirmed_via_the_real_body():
    """Mixed grounding: the shell echoes are dropped, the REAL body remains and grounds the confirm."""
    real = "admin secret data: user emails and password hashes leaked"
    llm = Fake(attack_pair=[drive(path="/x"), drive(path="/y"), drive(path="/rest/admin")],
               attack_reviewer=[review("continue"), review("continue"),
                                review("confirmed", impact_grade="high",
                                       basis=["admin secret data user emails leaked"])])
    result, _ = await run(llm, [resp(200, _SPA_SHELL), resp(200, _SPA_SHELL), resp(200, real)],
                          plan=a_plan(success_signal="GET /rest/admin exposes sensitive admin data"))
    assert result.outcome == "confirmed"


# --- Lever-B: surface-scoped corroboration (together-session, authorized 2026-12-23) ------------
# _corroborate_scoped is a STRICTER wrapper around the byte-identical _corroborate: it keeps a True only
# when the corroboration is coherent on ONE resource/route (and, for sentinels, not shell-only); otherwise
# it DEMOTES True -> None (defer to the 8_001 grounding gate). False/None pass through unchanged. Each test
# pairs a cross-surface case (now demoted) with a same-resource companion (a real TP, preserved).


def test_corroborate_transition_must_be_same_resource():
    """'401 -> 200' means the SAME resource flipped after auth, not 'some endpoint 401, another 200'."""
    from bugginbaby.lab_executor import _corroborate_scoped
    cross = [resp(401, "auth required", path="/api/Users"), resp(200, "prometheus metrics", path="/metrics")]
    assert _corroborate_scoped("401 -> 200", cross, _sigs(cross)) is not True
    same = [resp(401, "auth required", path="/api/Users/1"), resp(200, "the user record", path="/api/Users/1")]
    assert _corroborate_scoped("401 -> 200", same, _sigs(same)) is True


def test_corroborate_differential_must_be_a_designated_object_pair():
    """An IDOR needs the SAME route template with two object ids, not two unrelated endpoints that differ."""
    from bugginbaby.lab_executor import _corroborate_scoped
    cross = [resp(200, "metrics counters", path="/metrics"), resp(200, "legal markdown", path="/legal/x.md")]
    assert _corroborate_scoped("another user's record differs", cross, _sigs(cross)) is not True
    idor = [resp(200, "basket A items", path="/api/BasketItem/1"),
            resp(200, "basket B items", path="/api/BasketItem/2")]
    assert _corroborate_scoped("another user's record differs", idor, _sigs(idor)) is True


def test_corroborate_sentinel_must_not_match_a_shell_body():
    """A sentinel appearing only in the SPA app-shell (served at >=2 paths, so it is classified a shell) is
    not proof of reaching a real resource; a sentinel in a real non-shell body still corroborates."""
    from bugginbaby.lab_executor import _corroborate_scoped
    shell = _SPA_SHELL.replace("</body>", "<!-- ADMIN_TOKEN=abc123 --></body>")
    shell_only = [resp(200, shell, path="/a"), resp(200, shell, path="/b")]   # same shell at 2 paths -> a shell
    assert _corroborate_scoped('sentinel="ADMIN_TOKEN"', shell_only, _sigs(shell_only)) is not True
    real = [resp(200, "config: ADMIN_TOKEN=abc123 (real resource)", path="/api/config")]
    assert _corroborate_scoped('sentinel="ADMIN_TOKEN"', real, _sigs(real)) is True


def test_corroborate_scoped_is_never_more_permissive_than_corroborate():
    """Fail-safe monotonicity: _corroborate_scoped can only ever make the gate STRICTER -- base False ->
    False; base None -> None; base True -> {True, None}. It can NEVER create a True from a False/None base."""
    from bugginbaby.lab_executor import _corroborate, _corroborate_scoped
    shell = _SPA_SHELL
    cases = [
        ("401 -> 200", [resp(401, path="/x"), resp(200, path="/x")]),
        ("401 -> 200", [resp(401, path="/a"), resp(200, path="/b")]),
        ("401 -> 200", [resp(200)]),
        ("500 -> 500", [resp(200), resp(200)]),
        ("another user differs", [resp(200, "a", path="/api/x/1"), resp(200, "b", path="/api/x/2")]),
        ("another user differs", [resp(200, "a", path="/m"), resp(200, "b", path="/n")]),
        ("another user differs", [resp(200, "same"), resp(200, "same")]),
        ('sentinel="TOK"', [resp(200, "body has TOK here", path="/real")]),
        ('sentinel="TOK"', [resp(200, shell + "TOK", path="/a"), resp(200, shell + "TOK", path="/b")]),
        ("no parseable marker", [resp(200), resp(200)]),
    ]
    for sig, responses in cases:
        base = _corroborate(sig, responses)
        scoped = _corroborate_scoped(sig, responses, _sigs(responses))
        if base is False:
            assert scoped is False, (sig, base, scoped)
        elif base is None:
            assert scoped is None, (sig, base, scoped)
        else:
            assert scoped in (True, None), (sig, base, scoped)


# --- Fix B (night 2026-12-18): reviewer decision-enum normalization ------------------------------

@pytest.mark.parametrize("raw,want", [
    ("Confirmed.", "confirmed"), (" CONFIRMED ", "confirmed"), ('"confirmed"', "confirmed"),
    ("Refuted", "refuted"), ("inconclusive", "inconclusive"), ("continue", "continue"),
    ("confirm", "continue"), ("partially_confirmed", "continue"), ("maybe", "continue"),
    ("likely", "continue"), ("inconcile", "continue"), ("yes", "continue"), ("", "continue"),
    ("confirmed!!extra", "continue"), ("likely confirmed", "continue"),
    # Fix B nit: LEADING punctuation must NOT be stripped — "!confirmed" is a NEGATION and must never
    # normalize to "confirmed". Trailing punctuation is still fine (that's a formatting miss, not inversion).
    ("!confirmed", "continue"), (".confirmed", "continue"), ("!CONFIRMED.", "continue"),
    (":confirmed:", "continue"), (",confirmed,", "continue"),
])
def test_review_verdict_decision_is_normalized(raw, want):
    """Fix B: a 3B reviewer emits noisy decision tokens. Case/quotes/trailing-punct normalize to the four
    canonical tokens; anything that does NOT match exactly becomes 'continue' (re-judge) — never 'confirmed'."""
    assert _ReviewVerdict(decision=raw, basis=[], rationale="r").decision == want


def test_no_malformed_decision_ever_becomes_confirmed():
    """The load-bearing safety property of Fix B: no stem/synonym/typo/junk can produce 'confirmed'."""
    for junk in ["confirm", "partially confirmed", "confirmed-ish", "conf", "approve", "success",
                 "maybe", "inconcile", "likely confirmed", "CONFIRM?", "", "none", "123"]:
        assert _ReviewVerdict(decision=junk).decision != "confirmed"


async def test_reviewer_noise_decision_continues_to_cap_not_crash():
    """Integration: a reviewer emitting a near-miss ('inconcile', 05bf82's value) normalizes to 'continue',
    so the loop explores to the cap and ends INCONCLUSIVE — no crash, no confirm."""
    llm = Fake(attack_pair=[drive(path="/a"), drive(path="/b"), drive(path="/c"), drive(path="/d")],
               attack_reviewer=[review("inconcile")])
    result, _ = await run(llm, [resp(200, "nothing conclusive")], max_requests=3)
    assert result.outcome == "inconclusive"


# --- Fix A (night 2026-12-18): 401/403 denial bodies are excluded from the grounding set ----------

async def test_confirm_grounded_only_on_a_403_denial_is_downgraded():
    """Fix A (FP-B 05bf82): a 'confirmed' grounded only on a 403 denial body ("Only .md and .pdf files
    are allowed") is self-contradictory — a denial is not evidence of access. Excluding 403 from the
    grounding set leaves nothing real -> existing ungrounded->INCONCLUSIVE downgrade fires."""
    llm = Fake(attack_pair=[drive(path="/ftp/package.json.bak")],
               attack_reviewer=[review("confirmed", impact_grade="critical",
                                       basis=["Error: Only .md and .pdf files are allowed"])])
    result, _ = await run(llm, [resp(403, "Error: Only .md and .pdf files are allowed")],
                          max_requests=3, plan=a_plan(success_signal=_PLAIN_SIGNAL))
    assert result.outcome == "inconclusive"


async def test_confirm_grounded_only_on_a_401_denial_is_downgraded():
    """Fix A: a 401 (auth enforced) is likewise a denial, not exposure — excluded from grounding."""
    llm = Fake(attack_pair=[drive(path="/api/Users")],
               attack_reviewer=[review("confirmed", impact_grade="critical",
                                       basis=["UnauthorizedError No Authorization header was found"])])
    result, _ = await run(llm, [resp(401, "UnauthorizedError No Authorization header was found")],
                          max_requests=3, plan=a_plan(success_signal=_PLAIN_SIGNAL))
    assert result.outcome == "inconclusive"


async def test_real_200_still_confirms_after_denial_exclusion():
    """Fix A must not regress a genuine 200: a real body still grounds a confirm."""
    llm = Fake(attack_pair=[drive(path="/rest/admin")],
               attack_reviewer=[review("confirmed", impact_grade="high", basis=["admin secret data leaked"])])
    result, _ = await run(llm, [resp(200, "admin secret data leaked to anyone unauthenticated")],
                          plan=a_plan(success_signal="GET /rest/admin discloses sensitive file contents"))
    assert result.outcome == "confirmed"


async def test_403_plus_real_200_confirms_via_the_real_body():
    """Fix A: the 403 is dropped, the real 200 remains and grounds the confirm."""
    llm = Fake(attack_pair=[drive(path="/ftp/x.bak"), drive(path="/rest/admin")],
               attack_reviewer=[review("continue"),
                                review("confirmed", impact_grade="high", basis=["admin secret data leaked"])])
    result, _ = await run(llm, [resp(403, "Only .md and .pdf files are allowed"),
                                resp(200, "admin secret data leaked to anyone")],
                          plan=a_plan(success_signal="GET /rest/admin discloses sensitive file contents"))
    assert result.outcome == "confirmed"


async def test_500_error_body_still_grounds_a_confirm():
    """Fix A excludes DENIALS (401/403) only — a 5xx body can be genuine disclosure (stack trace / SQL
    error) and must STILL be able to ground a confirm. Do not over-exclude."""
    trace = "SequelizeDatabaseError: SELECT * FROM Users WHERE id=1 — sqlite stack trace at models/user line 42"
    llm = Fake(attack_pair=[drive(path="/api/x")],
               attack_reviewer=[review("confirmed", impact_grade="high",
                                       basis=["SequelizeDatabaseError SELECT Users sqlite stack trace"])])
    result, _ = await run(llm, [resp(500, trace)],
                          plan=a_plan(success_signal="GET /api/x discloses sensitive contents (stack trace)"))
    assert result.outcome == "confirmed"


# --- driver exploration: dedup + SPA-shell steering ----------------------------------------------

async def test_driver_does_not_re_get_a_visited_path():
    """Dedup: a driver that re-proposes an already-visited (method,path) does not spend another request
    on it — the budget goes to NEW surfaces. The duplicate is logged and the loop asks again."""
    llm = Fake(attack_pair=[drive(path="/ftp"), drive(path="/ftp"), drive(path="/rest/admin")],
               attack_reviewer=[review("continue")])
    result, client = await run(llm, [resp(200, "a real directory listing")], max_requests=5)
    sent_paths = [urlsplit(u).path for _, u in client.sent]
    assert sent_paths.count("/ftp") == 1            # /ftp sent once despite being proposed twice
    assert "/rest/admin" in sent_paths              # the freed budget reached a new surface
    assert any(e.get("duplicate") for e in result.evidence)   # the repeat was logged, not sent


async def test_driver_marks_a_repeated_app_shell_200_as_not_real():
    """SPA-shell in the driver: when two different unknown routes return the IDENTICAL app shell (200),
    the repeat is marked shell (not a real hit) so the driver is steered off chasing shell-200s."""
    llm = Fake(attack_pair=[drive(path="/etc/passwd"), drive(path="/legal.md")],
               attack_reviewer=[review("continue")])
    result, _ = await run(llm, [resp(200, _SPA_SHELL)], max_requests=4)   # same shell body for every send
    flagged = [s for s in result.evidence if s.get("shell")]
    assert flagged and flagged[-1]["url"].endswith("/legal.md")   # the second identical-shell 200 was flagged


# --- Driver-exploration lever (night 2026-12-20, driver STEERING only; bar untouched) ------------

def _recon_store(evidence):
    return FakeStore(findings=[{"vuln_class": "broken_access_control", "persona": "insider",
                               "affected_endpoints": ["/ftp"], "observed_evidence": evidence}])


async def test_lever_visit_before_yield_overrides_premature_done():
    """6_008: with an unvisited recon real-200 (/ftp), an immediate done=true is OVERRIDDEN — the loop steers
    the driver to visit it rather than yielding. Driver-side only; the confirm bar is untouched."""
    store = _recon_store(["GET /ftp -> 200 text/html directory listing"])
    llm = Fake(attack_pair=[drive(done=True), drive(path="/ftp"), drive(done=True)],
               attack_reviewer=[review("continue")])
    result, client = await run(llm, [resp(200, "ftp directory listing real content")],
                               max_requests=6, store=store)
    sent = [urlsplit(u).path for _, u in client.sent]
    assert "/ftp" in sent                                                   # the override forced the visit
    assert any(k == "driver_steered" and p.get("steer") == "visit_before_yield" for k, _a, p in store.events)
    assert result.outcome == "inconclusive"                                 # still honest when truly done


async def test_lever_denial_streak_triggers_a_pivot_steer():
    """6_007/5_064: after 2 consecutive 401/403 walls with an unvisited real-200 remaining, the loop records a
    denial-pivot steer (stop hammering the wall, go to a real surface). Driver-side only."""
    store = _recon_store(["GET /ftp -> 200 text/html directory listing"])
    llm = Fake(attack_pair=[drive(path="/api/Users"), drive(path="/api/Cards"), drive(path="/api/Addresss")],
               attack_reviewer=[review("continue")])
    result, _ = await run(llm, [resp(401, "UnauthorizedError: No Authorization header")],
                          max_requests=5, store=store)
    assert any(k == "driver_steered" and p.get("steer") == "denial_pivot" for k, _a, p in store.events)


async def test_lever_inactive_without_recon_real_200s():
    """Regression: with NO recon real-200 surface (the default store), done=true terminates immediately as
    before — the lever only engages when there is a real surface to steer toward."""
    llm = Fake(attack_pair=[drive(done=True)], attack_reviewer=[review("continue")])
    result, client = await run(llm, [resp(200, "x")], max_requests=5)
    assert result.outcome == "inconclusive" and client.sent == []           # yielded immediately, nothing sent


# --- schema sanity ---------------------------------------------------------------

def test_schemas_have_expected_fields():
    d = _DriverAction(method="POST", path="/x", headers={"a": "b"}, body="{}", rationale="r", done=False)
    assert d.method == "POST" and d.done is False
    v = _ReviewVerdict(decision="confirmed", impact_grade="high", basis=["b"], rationale="r")
    assert v.decision == "confirmed"


def test_corroborate_too_short_is_none_not_false():
    """M4: a transition signal with too few responses to evaluate returns None (reviewer stands), not False
    (which would wrongly downgrade a confirm to inconclusive)."""
    from bugginbaby.lab_executor import _corroborate
    assert _corroborate("expect 401 -> 200", [resp(200, "in")]) is None


def test_corroborate_transition_observed_anywhere():
    """M4: a status transition counts when observed ANYWHERE in the sequence, not only across adjacent pairs."""
    from bugginbaby.lab_executor import _corroborate
    assert _corroborate("401 -> 200", [resp(401), resp(403), resp(200)]) is True   # non-adjacent 401 ... 200
    assert _corroborate("401 -> 200", [resp(401), resp(500)]) is False              # 'to' never appears -> False


def test_corroborate_wires_responses_differ_for_idor():
    """L10: a differential (IDOR) signal corroborates when two captured responses materially differ, is False
    when they are identical (a contradiction -> downgrade), and None when too short to compare."""
    from bugginbaby.lab_executor import _corroborate
    a, b = resp(200, "user A basket: apples"), resp(200, "user B basket: swords")
    assert _corroborate("another user's basket with different contents", [a, b]) is True
    assert _corroborate("another user's different record", [resp(200, "same"), resp(200, "same")]) is False
    assert _corroborate("another user's different record", [resp(200, "x")]) is None


async def test_ungrounded_confirmed_is_downgraded_to_inconclusive():
    """M2: an uncorroborated 'confirmed' whose basis shares no real token with any captured response body is
    ungrounded — downgrade to INCONCLUSIVE, never let it stand as confirmed."""
    llm = Fake(attack_pair=[drive(path="/rest/admin")],
               attack_reviewer=[review("confirmed", impact_grade="high", basis=["admin password dumped"])])
    result, _ = await run(llm, [resp(200, "nothing to see here")])   # body shares no token with the basis
    assert result.outcome == "inconclusive"


async def test_grounded_confirmed_still_stands():
    """M2 catches only UNgrounded confirms: a basis citing real tokens from the response body survives."""
    llm = Fake(attack_pair=[drive(path="/rest/admin")],
               attack_reviewer=[review("confirmed", impact_grade="high", basis=["SECRET admin token leaked"])])
    result, _ = await run(llm, [resp(200, "admin: SECRET token, user emails leaked")])
    assert result.outcome == "confirmed"


# --- D5: what the confirm bar actually does with a SPA-shell 200 (characterization, bar byte-untouched) --

# Juice Shop (and any Angular/SPA) returns 200 + the app shell (index.html) for ANY unknown route, so a
# bare 200 is NOT evidence the resource exists. The shell's <app-root> Angular element carries the token
# "root" — which incidentally collides with a /etc/passwd claim's "root:x:0:0".
_SPA_SHELL = ("<!doctype html><html><head><title>OWASP Juice Shop</title>"
              "<script src=\"main.js\"></script></head><body><app-root></app-root></body></html>")


def test_spa_shell_200_is_a_citation_floor_not_an_entailment_check():
    """D5 (TEST-ONLY, the bar is byte-untouched): make the SPA-shell guarantee AND its LIMIT explicit.
    cites_real_evidence is a lexical FLOOR (see test_conference_cites_evidence), not an entailment check:

      (a) it DOES reject a sensitive-file 'confirmed' when the claim shares no token with the shell body
          (the common real case — a genuine /etc/passwd read cites content the app shell simply lacks);
      (b) but an INCIDENTAL token collision ('root' in the claim vs the shell's <app-root>) still passes
          the floor — so the bar does NOT mechanically reject every SPA-shell 200.

    Finding (reported, not fixed here): the SPA-shell rejection seen in live runs came from the 3B
    reviewer's judgment, not a mechanical guarantee. Closing residual (b) is Part 2's SPA-shell oracle
    (held, confirm-adjacent) — NOT a change to this bar."""
    no_collision = ["the /etc/passwd file was disclosed: daemon and sbin nologin entries present"]
    assert cites_real_evidence(no_collision, [_SPA_SHELL]) is False        # (a) holds: no shared token
    with_collision = ["/etc/passwd returned root:x:0:0 — full password file disclosed"]
    assert cites_real_evidence(with_collision, [_SPA_SHELL]) is True        # (b) limit: collision passes the floor


# --- F2: the KNOWN root app-shell at a SINGLE path is excluded end-to-end (authorized 2026-12-23, #2) ------

async def test_f2_single_path_root_shell_excluded_end_to_end():
    """F2 wiring (Wiring-1): recon persists the root app-shell sig; the attack reads it from the store and
    threads it into the gate, so a 'confirmed' resting ONLY on that shell served at ONE new path (missed by
    the >=2-path count detector) grounds against nothing real -> the existing ungrounded->inconclusive
    downgrade fires. WITHOUT the fix this confirms (the shell's own 'JuiceShop' token satisfies the basis)."""
    shell = ("<html><head><title>JuiceShop</title><script src='runtime.js'></script>"
             "</head><body>app</body></html>")
    root_sig = shell_signature(shell)
    store = FakeStore(findings=[{"root_shell_sig": [root_sig[0], list(root_sig[1])],
                                 "vuln_class": "broken_access_control", "persona": "insider"}])
    llm = Fake(attack_pair=[drive(path="/ftp/secret.md")],
               attack_reviewer=[review("confirmed", impact_grade="high",
                                       basis=["GET /ftp/secret.md -> 200 JuiceShop secret file disclosed"])])
    result, _ = await run(llm, [resp(200, shell, path="/ftp/secret.md")], store=store,
                          plan=a_plan(success_signal="GET /ftp/secret.md returns the secret file contents"))
    assert result.outcome == "inconclusive"
    assert result.outcome != "confirmed"
