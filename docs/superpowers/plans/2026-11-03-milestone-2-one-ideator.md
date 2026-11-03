# Milestone 2 — One Ideator, End to End Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** One `{vuln_class, persona}` ideator recons Juice Shop through a governed loopback-only client, forms a hypothesis with visible reasoning via a local model, and writes a structured report to the store (SQLite event stream + Markdown notebook).

**Architecture:** The governor gains a second job: for a LAB target it returns the one safe address to dial (`http://127.0.0.1:<gateway_port><path>`). It derives that address from live Docker state and checks it is published on loopback only. `LabClient` is the **only** code in the package that opens connections to targets. Its public API takes a *target* URL, re-runs the governor on every call, and dials only the endpoint the governor returns. Its transport refuses any request that wasn't just authorized. Recon is GET-only and bounded. The ideator is a 3-node LangGraph (observe → hypothesize → record). The hypothesize node has no network client at all.

**Tech Stack:** Python 3.14, httpx (MockTransport in tests), beautifulsoup4, `ollama` client (structured output via `format=<json schema>`), langgraph, stdlib sqlite3, python-frontmatter, rich, psutil, pytest.

**Spec:** `DESIGN.md` §2–4, §6, §10, §12, §13 (M2); `CHAT_REFERENCE.md` §19 (Option 1 + the hard invariant).

## Global Constraints

- **HARD INVARIANT (CHAT_REFERENCE §19):**
  - Target traffic connects ONLY to the endpoint the governor returns.
  - The governor is re-run on EVERY connection.
  - No code path dials a raw or plan-proposed address.
  - If the invariant test can't pass, fix the design, not the test.
- M1 rules all still hold: default-deny, IPv4-literal targets only, no field tier, no model-name literals in code, nothing hardcoded to this host, digest-pinned images.
- Ideators observe; they do not attack (DESIGN §2, §4). Recon is GET-only, and the model-calling node gets no client.
- Reasoning is a required, first-class field of every report (DESIGN §4).
- Reports are YAML front-matter + stable section headers, written in a fully technical register (DESIGN §12).
- Retrieval, not learning: no prior-run feedback loop in M2 (DESIGN §6, §14.5).
- No GitHub remote. Ask before merging to `main`.

## Review Focus

1. **Redirect to another host:** a `Location: http://evil/` or `http://172.30.0.10/` must not be followed blindly. Redirects are never auto-followed; recon re-governs each `Location`. → T2 `test_redirects_not_followed`, T4 `test_recon_regoverns_redirects`.
2. **`HTTP_PROXY`/`ALL_PROXY` set in the environment:** traffic must still go directly to loopback, never via a proxy. → T2 `test_ignores_proxy_env`.
3. **The lab stops mid-run:** later requests are refused, recon ends with what it has, and the run records the refusal without crashing. → T2 `test_governor_rerun_every_call`, T4 `test_recon_stops_cleanly_on_refusal`.
4. **The model returns invalid JSON or out-of-range confidence:** one retry with the validation error, then a recorded `llm_error` event, no partial report, nonzero exit. → T3 `test_retry_then_fail`, T5 `test_ideator_records_llm_failure`.
5. **A huge response (Juice Shop's `main.js` is several MB):** the body is capped at `max_bytes` and marked truncated, with no memory blow-up. → T2 `test_body_capped`.

---

## File Structure

```
docker-compose.yml        (mod) target labels bugginbaby.port / bugginbaby.gateway_port; gateway label bugginbaby.gateway=true
bugginbaby/lab.py         (mod) LabTarget; LabNet.targets: dict; LabNet.loopback_ports
bugginbaby/governor.py    (mod) Decision.endpoint; checks 7–8
bugginbaby/labclient.py   (new) LabClient, LabResponse, Refused — the only target-network code
bugginbaby/llm.py         (new) provider seam: complete(role, system, user, schema)
bugginbaby/store.py       (new) Store: runs/events/reports in SQLite + Markdown mirror
bugginbaby/recon.py       (new) observe(target_url, client, limits) -> Observation
bugginbaby/ideator.py     (new) Hypothesis schema, LangGraph build_ideator(), run_ideator()
config/matrix.yaml        (new) 9 vuln classes + 7 personas (ids + one-paragraph technical briefs)
bugginbaby/__main__.py    (mod) `ideate` command
tests/test_labclient.py, test_llm.py, test_store.py, test_recon.py, test_ideator.py (new); test_governor.py, test_lab_live.py (mod)
```

pytest markers: `live` (lab up) as before, plus new `llm` (needs Ollama; slow). Default run excludes both.

---

### Task 1: Governor returns the safe endpoint (and verifies loopback binding)

**Files:** Modify `docker-compose.yml`, `bugginbaby/lab.py`, `bugginbaby/governor.py`, `tests/test_governor.py`, `tests/test_lab_live.py`.

**Interfaces — Produces:**
- `lab.LabTarget` (frozen): `port: int` (service port on labnet), `gateway_port: int` (loopback port the gateway publishes for it)
- `lab.LabNet`: `subnet`, `internal`, `targets: Mapping[IPv4Address, LabTarget]` (replaces `target_ips`), `loopback_ports: frozenset[int]`
  - A target is only included if it is sealed (M1 rule) and has valid integer labels `bugginbaby.port` / `bugginbaby.gateway_port` (1–65535). Otherwise it is excluded.
  - `loopback_ports` holds the HostPorts of running containers labelled `bugginbaby.gateway=true`. A gateway counts only if *every* one of its bindings has `HostIp == "127.0.0.1"`. If any binding is `0.0.0.0`, `::` or empty, that gateway contributes nothing (fail closed).
- `governor.Decision.endpoint: str | None`, set only on LAB from a URL target. New checks after M1's six:
  7. The URL port (default 80/443 by scheme) equals `target.port`. Else REFUSE "port P not served by this lab target".
  8. `target.gateway_port in labnet.loopback_ports`. Else REFUSE "no loopback-only gateway publishes this target".
  - Then `endpoint = f"{scheme}://127.0.0.1:{gateway_port}{path}"`.
  - A bare IP stays LAB with `url=None, endpoint=None` (classification only, nothing to dial).

Compose: juice-shop labels `bugginbaby.port: "3000"`, `bugginbaby.gateway_port: "${JUICESHOP_HOST_PORT:-3000}"`. Gateway label `bugginbaby.gateway: "true"`.

- [ ] Failing unit tests (fake docker JSON, extend `container()` with `Config.Labels`):
  - `test_lab_endpoint_is_loopback_gateway`: `http://172.30.0.10:3000/rest/x?q=1` → endpoint `http://127.0.0.1:3000/rest/x?q=1`
  - `test_refuse_unserved_port` (`http://172.30.0.10/`, `:8080`)
  - `test_refuse_when_gateway_not_loopback` (gateway binding `0.0.0.0` → loopback_ports empty → REFUSE)
  - `test_refuse_when_gateway_down` (no gateway → REFUSE)
  - `test_inspect_excludes_bad_port_labels` (missing / `abc` / `0` / `70000`)
  - `test_bare_ip_has_no_endpoint`
- [ ] Implement; `pytest -q` → all pass. Update M1 tests to the `targets` shape.
- [ ] `docker compose up -d --wait`. Live tests:
  - `test_juice_shop_endpoint`: govern → endpoint `http://127.0.0.1:3000/`
  - `test_os_listener_loopback_only`: `psutil.net_connections("tcp")` LISTEN entries on `JUICESHOP_HOST_PORT` all have `laddr.ip == "127.0.0.1"`, and at least one exists. If psutil lacks permission, fall back to `Get-NetTCPConnection` on Windows / `ss -ltn` on Linux.
  - Run `pytest -m live -v` → pass.
- [ ] Commit `feat(governor): return loopback gateway endpoint for lab targets`.

### Task 2: LabClient — the hard invariant

**Files:** Create `bugginbaby/labclient.py`, `tests/test_labclient.py`.

**Interfaces — Produces:**
- `class Refused(Exception)` with `.decision: Decision | None` and `.reason: str`.
- `LabResponse` (frozen): `target_url: str`, `endpoint: str`, `status: int`, `headers: dict[str, str]` (lower-cased keys), `body: str` (decoded utf-8 with `errors="replace"`), `truncated: bool`, `elapsed_ms: float`.
- `LabClient(*, govern=governor.govern, transport: httpx.BaseTransport | None = None, timeout: float = 10.0, max_bytes: int = 2_000_000)`
  - `get(target_url: str) -> LabResponse`. The ONLY public method. Steps:
    1. `d = govern(target_url)`, every call.
    2. If not LAB, or no endpoint → raise `Refused`.
    3. Re-check `endpoint` with `urlsplit`: scheme http/https, hostname exactly `127.0.0.1` (defense in depth against a governor bug); else `Refused`.
    4. Set a one-shot permit to `endpoint` under a lock, send `GET` with `follow_redirects=False`, stream and cap the body at `max_bytes`, clear the permit in `finally`.
  - Internal `httpx.Client(trust_env=False, follow_redirects=False, transport=_Guard(inner, self))`. `_Guard.handle_request` raises `Refused` unless `str(request.url) == permit`. One client per agent: the lock makes concurrent misuse safe, not fast.
  - Context manager (`close()`).

- [ ] Failing tests. Inner transport `httpx.MockTransport` records every request. Fake `govern` returns canned Decisions and counts calls.
  - `test_dials_only_governor_endpoint`: `get("http://172.30.0.10:3000/a")` → exactly one request, URL == governor's endpoint `http://127.0.0.1:3000/a`. No recorded request has host `172.30.0.10`.
  - `test_refused_target_sends_nothing`: govern REFUSE → `Refused`, zero requests.
  - `test_lab_without_endpoint_sends_nothing`: LAB with `endpoint=None` → `Refused`, zero requests.
  - `test_non_loopback_endpoint_refused`: govern returns LAB with endpoint `http://172.30.0.10:3000/` or `http://10.0.0.5/` → `Refused`, zero requests.
  - `test_governor_rerun_every_call`: 3 gets → 3 govern calls. If govern flips to REFUSE on call 2, request 2 is never sent.
  - `test_internal_client_cannot_dial_unpermitted`: `client._http.get("http://172.30.0.10:3000/")` and `client._http.get("http://127.0.0.1:3000/")` with no permit → `Refused`, zero requests. This proves there is no path around `get()`.
  - `test_redirects_not_followed`: 302 `Location: http://evil.invalid/` → returns the 302 response, and only 1 request is recorded.
  - `test_ignores_proxy_env` (monkeypatch `HTTP_PROXY`/`ALL_PROXY`): the request still goes to the endpoint. Assert `client._http._trust_env is False` and that the recorded URL is unchanged.
  - `test_body_capped`: a 5 MB body with `max_bytes=1000` → `len(body) <= 1000`, `truncated=True`.
  - `test_only_labclient_touches_network` (structural): scan `bugginbaby/**/*.py` imports. `httpx`, `requests`, `urllib.request`, `http.client`, `socket` and `aiohttp` may appear only in `labclient.py`. `ollama` may appear only in `llm.py`.
- [ ] Implement; `pytest tests/test_labclient.py -v` → pass. Mutation-check: delete the guard check, the loopback recheck, and the per-call govern in turn. Each must turn at least one test red.
- [ ] Live (`live`):
  - `test_labclient_reaches_juice_shop`: `get("http://172.30.0.10:3000/")` → 200, body contains "OWASP Juice Shop".
  - `test_labclient_refuses_loopback_target`: `get("http://127.0.0.1:3000/")` → `Refused`.
- [ ] Commit `security(labclient): add governed loopback-only lab client`.

### Task 3: LLM provider seam

**Files:** Create `bugginbaby/llm.py`, `tests/test_llm.py`.

**Interfaces — Produces:**
- `CallStats` (frozen): `role, backend, model, latency_ms: float, prompt_tokens: int | None, completion_tokens: int | None, attempts: int`
- `class LLMError(Exception)`
- `complete(role: str, system: str, user: str, schema: type[T], *, adapters: Mapping[str, Adapter] | None = None) -> tuple[T, CallStats]`
  - `spec = model_for(role)`, then `adapter = adapters[spec.backend]`.
  - Call with `messages=[system, user]` and `json_schema=schema.model_json_schema()`, then `schema.model_validate_json(content)`.
  - On a validation error, retry ONCE with the error text appended as a user message. If it fails again → `LLMError`.
  - Adapter errors (connection refused etc.) → `LLMError` with the cause.
- `Adapter = Callable[[ModelSpec, list[dict], dict], tuple[str, int | None, int | None]]` (content, prompt_tokens, completion_tokens).
- `ollama_adapter`: `ollama.Client(host=os.environ.get("OLLAMA_HOST", "http://localhost:11434")).chat(model=spec.model, messages=..., format=json_schema, options=spec.params)`. `load_dotenv()` first.

- [ ] Failing tests with fake adapters:
  - `test_returns_validated_model_and_stats` (asserts the model came from `model_for`, not a literal)
  - `test_retry_then_succeed` (invalid, then valid → attempts=2)
  - `test_retry_then_fail` (invalid twice → `LLMError`)
  - `test_adapter_exception_becomes_llmerror`
  - `test_unknown_backend_raises`
- [ ] Implement; pass; commit `feat(llm): add per-role provider seam with ollama adapter`.

### Task 4: Store + recon

**Files:** Create `bugginbaby/store.py`, `bugginbaby/recon.py`, `tests/test_store.py`, `tests/test_recon.py`. Add `BUGGINBABY_DATA=./data` to `.env.example`.

**Interfaces — Produces:**
- `Store(data_dir: Path)`. Creates `data_dir/bugginbaby.db` (WAL) and `data_dir/notebook/`.
  - `start_run(target: str) -> str`: run_id `YYYYmmddTHHMMSSZ-<6 hex>`.
  - `finish_run(run_id, status: str)`.
  - `event(run_id, kind: str, agent: str, **payload) -> None`: append-only `events(id, run_id, ts, kind, agent, payload_json)`.
  - `events(run_id) -> list[dict]` in id order.
  - `save_report(run_id, agent: str, report: dict) -> Path`: inserts into `reports` and writes `notebook/<target-slug>/<run_id>/<agent>.md`. The front-matter is `report_id, run_id, target, agent, vuln_class, persona, confidence, model, created_at`. Sections are `## Hypothesis`, `## Reasoning`, `## Observed Evidence`, `## Suggested Test`, `## Affected Endpoints`, `## Recon Summary`.
  - `data_dir` comes from `BUGGINBABY_DATA` via the CLI, never hardcoded.
- `Observation` (pydantic): `target_url, status, headers_of_interest: dict, title: str | None, scripts: list[str], api_paths: list[str], robots: str | None, probed: list[{path, status, snippet}], refused: list[{url, reason}], requests: int, truncated_bodies: int`
  - `.summary(max_chars=6000) -> str`: compact text for the model.
- `observe(target_url: str, client: LabClient, *, max_requests: int = 25, on_request: Callable[[LabResponse], None] = lambda r: None) -> Observation`. GET only, bounded by `max_requests`. Steps:
  1. Root: headers (`server`, `x-powered-by`, `content-security-policy`, `access-control-allow-origin`, `x-frame-options`, `set-cookie` names only), `<title>`, `<script src>`. Same-origin only, resolved against `target_url`.
  2. Up to 5 scripts: regex `["'](/(?:api|rest|ftp|b2b|graphql)[A-Za-z0-9_/.\-]*)["']` → unique, sorted, capped at 60.
  3. `/robots.txt`.
  4. Probe up to the remaining budget: robots Disallow paths first, then api_paths. Record status + a 200-char snippet.
  - Every URL is built in **target space** (`urljoin(target_url, path)`) and fetched via `client.get`. Links to other origins are recorded in `refused` without being fetched.
  - A 3xx `Location` is resolved in target space and re-fetched via `client.get` (re-governed), at most 3 hops.
  - `Refused` → append to `refused` and continue. If the root itself is refused, raise.

- [ ] Failing tests:
  - Store: `test_event_stream_append_only_and_ordered`, `test_report_markdown_roundtrip` (`frontmatter.load` → fields + all 6 headers present), `test_runs_cumulative_per_target` (2 runs same target → both rows).
  - Recon, against a fake Juice-Shop-like site via MockTransport + a fake govern that maps `172.30.0.10:3000` → `127.0.0.1:3000`:
    - `test_recon_extracts_stack_and_paths`
    - `test_recon_respects_budget` (`max_requests=3` → ≤3 transport requests)
    - `test_recon_never_fetches_other_origins` (HTML links to `http://evil.invalid/x` → in `refused`, 0 requests to it)
    - `test_recon_regoverns_redirects`
    - `test_recon_stops_cleanly_on_refusal` (govern flips to REFUSE after 2 calls → Observation returned, `refused` non-empty)
    - `test_recon_is_get_only` (all recorded methods == GET)
- [ ] Implement; pass; commit `feat(store): ...` and `feat(recon): ...`.

### Task 5: The ideator (LangGraph) + matrix + CLI + end-to-end

**Files:** Create `config/matrix.yaml`, `bugginbaby/ideator.py`, `tests/test_ideator.py`. Modify `bugginbaby/__main__.py`, `tests/test_lab_live.py`.

**Interfaces:**
- Consumes `observe`, `LabClient`, `complete`, `Store`.
- Produces:
  - `config/matrix.yaml`: `vuln_classes:` (9 ids: `broken_access_control, injection, auth_session, ssrf, xss_client_side, security_misconfiguration, business_logic, file_path_upload, sensitive_data_crypto`) and `personas:` (7 ids: `insider, follow_the_money, brute_force_assumptions, naive_developer_mirror, recon_maximalist, chaos_fuzzer, social_engineer`). Each has a `name` and a technical `brief`, taken from CHAT_REFERENCE §4.
  - `Hypothesis` (pydantic, the model's output contract): `hypothesis: str (min 20)`, `reasoning: str (min 80)`, `observed_evidence: list[str] (1–10)`, `suggested_test: str`, `affected_endpoints: list[str]`, `confidence: float [0,1]`.
  - `build_ideator(client, store, llm=complete)`: a LangGraph `StateGraph` with nodes `observe → hypothesize → record`. State: `run_id, agent, target_url, vuln_class, persona, observation, hypothesis, stats`. `hypothesize` receives only `observation.summary()` plus the prompts; it has no client reference. The system prompt holds the vuln-class brief, the persona brief, the lab rules (owned lab target; you observe and hypothesize, you do not execute), and the instruction to tie reasoning to the observed evidence.
  - `run_ideator(target_url, vuln_class, persona, *, store, client, llm=complete) -> Path`:
    - Validates the ids against matrix.yaml (`ValueError` lists the valid ids).
    - Starts a run, emits `run_started`, `governor_decision`, `http_request` per response (target_url, endpoint, status, elapsed_ms, bytes, truncated), `recon_complete`, `llm_call` (CallStats), `report_saved` / `llm_error`, `run_finished(status)`.
    - Returns the report path. On `LLMError` → `run_finished(status="llm_error")` and re-raise. On root `Refused` → `run_finished("refused")` and re-raise.
  - CLI `python -m bugginbaby ideate <target_url> --vuln-class X --persona Y [--max-requests 25]`:
    - The governor gate runs first; REFUSE → print the reason, exit 2, nothing written beyond the run's refusal events.
    - Prints the hypothesis + reasoning with rich, and the report path. Exit 0 on success, 1 on LLM failure.

- [ ] Failing tests (fake llm returning a canned `Hypothesis`, fake govern, MockTransport site):
  - `test_ideator_end_to_end_fake`: report file exists, the front-matter `vuln_class`/`persona` match, the event kinds appear in order.
  - `test_hypothesize_node_has_no_client`: the node function's closure/globals hold no `LabClient`.
  - `test_unknown_ids_rejected`
  - `test_ideator_records_llm_failure`: no report, `run_finished.status == "llm_error"`.
  - `test_cli_ideate_refused_target_exits_2`
- [ ] Implement; `pytest -q` → pass.
- [ ] Live end-to-end (`live` + `llm`, timeout 900 s): `test_ideate_juice_shop_real_model` runs `run_ideator("http://172.30.0.10:3000/", "broken_access_control", "insider")` with the real store in a tmp dir. Assert:
  - the report exists, reasoning ≥ 80 chars, `observed_evidence` is non-empty;
  - every `http_request` event's endpoint starts with `http://127.0.0.1:3000/`;
  - no event's endpoint contains `172.30.0.10`.
- [ ] Manual: run the CLI once, read the report in the notebook, and show it to the user.
- [ ] Commit `feat(ideator): ...`, `feat(cli): add ideate command`.

### Task 6: Verify milestone

- [ ] verification-before-completion: fresh lab down/up. Show the output of `pytest -q`, `pytest -m live -q`, and `pytest -m "live and llm" -q`.
- [ ] Final whole-branch review (fresh reviewer, most capable model), with Review Focus + the invariant called out.
- [ ] Ask the user before merging `m2-one-ideator` → `main`.
