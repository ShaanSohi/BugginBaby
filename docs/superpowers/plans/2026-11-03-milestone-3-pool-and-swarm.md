# Milestone 3 — Adaptive Pool + Ideator Swarm Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** ~15 `{vuln_class × persona}` ideators run against a lab target through an adaptive pool. The pool has a floor of 2 and a hard ceiling of 6, and is steered by resource and model-queue signals. Every agent's traffic goes through a LabClient bound to one target and pinned to that target's own gateway port. Results land in an async store whose event and replay contract is unchanged from M2.

**Architecture:**
- **Two independent derivations of the endpoint.** The governor's endpoint now comes from a *per-target* route: the gateway's running nginx config is generated from `BB_ROUTE_<port>` env vars that Docker reports, so it is no longer a pooled set of loopback ports. LabClient computes the expected gateway port separately (a reverse lookup in the route table) when it binds to its target. On every call it requires the governor's endpoint to match that pin exactly, and the URL to belong to its bound target.
- **Async orchestration, synchronous chokepoint.** The orchestration goes async: pool, swarm runner, store (aiosqlite), recon, and LangGraph `ainvoke`. LabClient and the model call stay synchronous and run via `asyncio.to_thread`, so the audited chokepoint code isn't rewritten.
- **The pool controller** is a pure `decide()` function over resource and queue samples, plus an async runner. The runner spawns up to the target, never cancels a running agent, and pauses agents between steps only under extreme RAM pressure.

**Tech Stack:** Python 3.14, asyncio, aiosqlite (installed), psutil (installed), nvidia-ml-py (**new**: NVIDIA's official NVML binding, no networking; `nvml.dll` is present on this machine), langgraph (`ainvoke`), httpx (sync, LabClient only), nginx `envsubst` templates.

**Spec:** `DESIGN.md` §4, §5, §6, §9, §13 (M3); `CHAT_REFERENCE.md` §5, §19–§21 (invariant, carry-forwards).

## Global Constraints

- **The M2 invariant stays and stays tested:**
  - LabClient is the only target-network path.
  - The governor is re-run on every call.
  - Only the governor's endpoint is dialled.
  - Proxies are ignored, redirects are never followed, and nothing can dial around `get()`.
  - The structural allowlist test passes.
  - Removing any safeguard turns a test red, and that includes the new safeguards.
- **New invariant (carry-forward #1):** a LabClient is bound to ONE target. It refuses any URL that isn't on that target, even if the governor says LAB. It dials only `127.0.0.1:<the target's own gateway port>`, pinned at bind time from the route table, independent of the governor's endpoint construction.
- **Pool (DESIGN §5):**
  - floor 2, ceiling 6 (hard cap, independent of resources); at most one new agent per tick; a check every few seconds;
  - running agents are never cancelled or paused mid-step; pausing happens only between steps, and only under the configured extreme RAM level;
  - floor, ceiling, every limit and threshold, and the tick interval are config values in `config/pool.yaml`, never literals.
- **Store (carry-forward #2):** aiosqlite, with the same schema, event kinds and ordering (`events(run_id)` by id) as M2. An M2-written DB must read back identically.
- **Unchanged from M1/M2:** recon is a fixed GET-only set capped at 25 per agent, not persona-driven; the model step has no network access; no model-name literals in code; default-deny; no field tier; no remote; ask before merging.

## Review Focus

1. **One agent crashes** (exception or LLMError) mid-swarm → the pool keeps going, refills the slot, records `agent_finished(status=error|llm_error)`, and the run's final status says how many failed. → T5 `test_agent_failure_isolated`, T6 `test_swarm_records_partial_failure`.
2. **Ollama down or the lab stopped mid-swarm** → every remaining agent finishes with a recorded status, the pool drains, nothing hangs, and the CLI exits nonzero. → T6 `test_swarm_drains_when_every_agent_fails`, `test_swarm_lab_gone_mid_run`.
3. **Ctrl-C / cancellation** → the run is recorded as `interrupted` (not left looking unfinished), and the DB is consistent. → T6 `test_swarm_cancel_records_interrupted`.
4. **Signals unavailable** (no NVIDIA driver, psutil's first CPU sample is 0.0, no model calls finished yet) → the controller treats them explicitly as "unavailable" or "no data", never crashes, and says so in its reason. → T5 `test_sampler_without_nvml`, `test_decide_no_queue_data`.
5. **Bad config** (floor > ceiling, unknown keys, duplicate or unknown roster pairs, ceiling 600) → a clear error before any agent or request runs. → T5 `test_pool_config_rejects_bad_values`, T6 `test_roster_rejects_bad_pairs`.

---

## Decisions this plan makes (flagged for review)

- **Second live target = a static nginx "decoy" target** (`172.30.0.20:80`, gateway port 3001; same digest-pinned image, so no new pull). It gives a deterministic live proof that each client dials only its own target's gateway port. DVWA stays "later" (DESIGN §13): it runs MySQL + Apache as root and needs its own hardening pass. *Alternative if you prefer: pull DVWA now and harden it in this milestone.*
- **The resource limits are aggressive, per your instruction:** CPU 100% (observed and reported, never blocks; CPU inference pegs it on its own), RAM 90%, VRAM 98%. RAM 97% is "extreme" and pauses agents between steps. All are config.
- **The throughput signal is the model-queue ratio** = (client latency − Ollama's `total_duration`) / `total_duration` over the last N model calls. In plain terms: how long agents wait for the model versus how long it computes. Add an agent if it's ≤ 0.25 (spare capacity), drop the target by one if it's > 1.0, otherwise hold. Tokens/s is reported alongside. Measured today: concurrent requests showed about 2 s of wait each, so the signal is real.
- **One `run_id` per swarm** (all agents, one replayable run); `ideate` keeps its single-agent run.
- **Recon stays fixed and per-agent** (identical observations; personas diverge in reasoning). This also exercises 15 concurrent LabClients. Persona-driven recon is *not* in M3.

---

## File Structure

```
docker-compose.yml           (mod) decoy target; gateway routes via env + template; 2 loopback ports
lab/gateway.conf.template    (new, replaces lab/gateway.conf) nginx stream servers fed by ${BB_ROUTE_<port>}
lab/decoy/index.html         (new) static page "BugginBaby decoy target (routing fixture)"
bugginbaby/lab.py            (mod) LabNet.routes; gateway_port_for()
bugginbaby/governor.py       (mod) Decision.port; per-target route check
bugginbaby/labclient.py      (mod) LabClient(target_url, ...) binding + pinned port
bugginbaby/llm.py            (mod) CallStats.server_ms / queue_ms
bugginbaby/store.py          (mod) aiosqlite, async API, same schema
bugginbaby/recon.py          (mod) async observe (client.get via to_thread)
bugginbaby/ideator.py        (mod) async graph; ideate() within a run; run_ideator(); run_swarm()
bugginbaby/resources.py      (new) sample() -> ResourceSample (psutil + optional NVML)
bugginbaby/pool.py           (new) PoolConfig, Throughput, decide(), run_pool()
config/pool.yaml, config/roster.yaml   (new)
bugginbaby/__main__.py       (mod) `swarm` command; ideate via asyncio.run
tests: test_lab_routes.py, test_pool.py, test_resources.py, test_swarm.py (new); existing suites migrated
```

---

### Task 1: Per-target gateway routes (governor layer) + decoy target

**Files:** Modify `docker-compose.yml`, `bugginbaby/lab.py`, `bugginbaby/governor.py`, `tests/test_governor.py`, `tests/test_lab_live.py`. Create `lab/gateway.conf.template`, `lab/decoy/index.html`. Delete `lab/gateway.conf`. Add `DECOY_IP=172.30.0.20` and `DECOY_HOST_PORT=3001` to `.env.example`.

**Interfaces — Produces:**
- `LabNet.routes: Mapping[int, tuple[IPv4Address, int]]` (replaces `loopback_ports`). Host gateway port → upstream (ip, port). How it's built, for each running `bugginbaby.gateway=true` container:
  - It contributes only if ALL its actual bindings are `127.0.0.1`.
  - Each binding `HostPort → <cport>/tcp` needs env `BB_ROUTE_<cport>=<IPv4>:<port>`, read from `Config.Env`.
  - Any missing or malformed route means that gateway contributes nothing (fail closed).
- `lab.gateway_port_for(labnet: LabNet, ip, port) -> int | None`: the unique host port routing to (ip, port). Zero or several matches → None.
- `Decision.port: int | None`: the effective target port for URL targets.
- Governor check 8 becomes `labnet.routes.get(target.gateway_port) == (ip, target.port)`. Otherwise REFUSE "gateway port P does not route to <ip>:<port>".
- Compose:
  - The gateway listens on container ports 3000/3001 and publishes `127.0.0.1:${JUICESHOP_HOST_PORT:-3000}:3000` and `127.0.0.1:${DECOY_HOST_PORT:-3001}:3001`.
  - Gateway env: `NGINX_ENVSUBST_OUTPUT_DIR=/etc/nginx`, `BB_ROUTE_3000=${JUICESHOP_IP}:3000`, `BB_ROUTE_3001=${DECOY_IP}:80`, with the template mounted at `/etc/nginx/templates`.
  - Decoy: same nginx digest, labnet only, labels `bugginbaby.target/port=80/gateway_port=${DECOY_HOST_PORT}`, `cap_drop: [ALL]` + `CHOWN, SETUID, SETGID`, `no-new-privileges`, no `ports:`. (Verified today: nginx needs exactly those three capabilities and dies with none.)

- [ ] Failing unit tests (`tests/test_governor.py`, fake docker JSON gains `Config.Env`):
  - `test_routes_parsed_from_gateway_env`
  - `test_two_targets_two_endpoints` (juice → `127.0.0.1:3000`, decoy → `127.0.0.1:3001`)
  - `test_refuse_cross_wired_route` (the target label says 3001, but 3001 routes to the other target)
  - `test_gateway_with_bad_route_env_contributes_nothing` (missing / `bad` / `host:80` / IPv6)
  - `test_gateway_port_for_unique_only`
  - M2 tests migrated from `loopback_ports` to `routes`
- [ ] Implement; `pytest -q` → pass. Mutation check: drop the route-equality check, drop the all-loopback rule → red.
- [ ] `docker compose up -d --wait`. Live tests:
  - `test_decoy_endpoint_is_its_own_gateway_port`
  - `test_rendered_nginx_conf_matches_route_env` (`docker exec … cat /etc/nginx/nginx.conf`)
  - `test_each_gateway_port_serves_its_target` (3000 → "OWASP Juice Shop", 3001 → decoy text)
  - The M2 OS-loopback and sealing tests parametrized over both ports and both targets
- [ ] Commit `feat(governor): verify per-target gateway routes from running config`.

### Task 2: LabClient bound to one target with a pinned gateway port

**Files:** Modify `bugginbaby/labclient.py`, `tests/fakes.py`, `tests/test_labclient.py`, `tests/test_recon.py`, `tests/test_ideator.py`, `tests/test_lab_live.py`.

**Interfaces — Produces:**
- `LabClient(target_url: str, *, govern=governor.govern, routes: Callable[[IPv4Address, int], int | None] = <reverse lookup on live inspect_labnet>, transport=None, timeout=10.0, max_bytes=2_000_000)`.
  - The constructor governs `target_url`; it must be LAB with endpoint and port. It then binds `(ip, port)` and sets `pinned = routes(ip, port)`. That must be non-None and equal to the governor endpoint's port, else `Refused` (nothing sent).
- `get(url)`. Same contract as M2, plus:
  - `(decision.ip, decision.port) == bound`, else `Refused("not this client's target")`;
  - the endpoint netloc must be exactly `127.0.0.1:<pinned>`. This replaces the generic loopback check and is strictly stronger.
  - Every M2 safeguard stays.

- [ ] Failing tests:
  - `test_client_refuses_other_lab_target_even_if_governor_says_lab`
  - `test_endpoint_on_wrong_gateway_port_refused` (the governor returns `127.0.0.1:3001` for the juice URL)
  - `test_bind_refused_when_route_disagrees_with_governor`
  - `test_bind_refused_for_non_lab_target`
  - `test_concurrent_gets_never_dial_ungoverned` (20 threads, one client: every wire URL is a pinned-port endpoint, and wire requests ≤ governor calls)
  - `test_parallel_clients_stay_on_their_own_port` (juice and decoy clients in threads)
  - All M2 LabClient tests migrated to the bound constructor
- [ ] Implement; pass. **Mutation sweep:** the 11 M2 mutants plus three new ones (bound-target check, pinned-port check, bind-time route agreement). All must go red; record the table in the ledger.
- [ ] Live:
  - `test_juice_client_refuses_decoy_url` (wire recorder: 0 requests)
  - `test_decoy_client_dials_3001_only`
- [ ] Commit `security(labclient): bind clients to one target and pin its gateway port`.

### Task 3: Async store (aiosqlite) with an unchanged contract

**Files:** Modify `bugginbaby/store.py`, `tests/test_store.py`.

**Interfaces — Produces:**
- `Store` with `async classmethod open(data_dir) -> Store` and `async close()`, plus async `start_run`, `finish_run`, `runs`, `event`, `events`, `save_report`, `reports`. Same signatures as M2 apart from `async`.
- One shared aiosqlite connection per Store (serializes writes; WAL). The schema SQL is unchanged byte for byte.

- [ ] Failing tests (via `asyncio.run`):
  - every M2 store test ported with identical assertions;
  - `test_reads_m2_written_db` (rows written with plain sqlite3 using the M2 schema read back identically);
  - `test_concurrent_writers` (6 tasks × 50 events: all present, ids unique and increasing, per-agent order preserved);
  - `test_close_is_idempotent`.
- [ ] Implement; pass; commit `refactor(store): move to aiosqlite with unchanged event contract`.

### Task 4: Async recon + ideator, model-queue timing

**Files:** Modify `bugginbaby/llm.py`, `bugginbaby/recon.py`, `bugginbaby/ideator.py`, `bugginbaby/__main__.py`, `tests/test_llm.py`, `tests/test_recon.py`, `tests/test_ideator.py`, `tests/test_labclient.py` (structural allowlist).

**Interfaces — Produces:**
- `CallStats.server_ms: float | None` (Ollama `total_duration`) and property `queue_ms = latency_ms − server_ms` (None if unknown). The adapter now returns `(content, prompt_tokens, completion_tokens, server_ms)`.
- `async observe(target_url, client, *, max_requests=25, on_request: async callable)`. Each fetch is `await asyncio.to_thread(client.get, url)`. Behaviour is otherwise identical to M2.
- `build_ideator(client, store, llm=complete, *, checkpoint=<async no-op>, on_llm=lambda s: None)`. Nodes are async. `checkpoint()` is awaited at each step boundary, before observe, hypothesize and record. The model call goes through `asyncio.to_thread`. The hypothesize node still holds no client.
- `async ideate(run_id, vuln_class, persona, *, target_url, store, client, llm, max_requests, checkpoint, on_llm) -> Path`: one agent inside an existing run.
- `async run_ideator(...)`: the M2 single-agent run (same events) built on `ideate`. The CLI `ideate` uses `asyncio.run`.
- Structural allowlist:
  - `asyncio` is allowed only in `recon.py`, `ideator.py`, `pool.py` and `__main__.py`.
  - **New ban everywhere:** calls whose attribute is a network or process primitive (`open_connection`, `start_server`, `create_connection`, `create_server`, `create_datagram_endpoint`, `sock_connect`, `create_subprocess_exec`, `create_subprocess_shell`, `getaddrinfo`, `open_unix_connection`).
  - New rogue cases prove each is caught, and `import asyncio` in a non-allowlisted file still fails.

- [ ] Port the M2 recon/ideator/llm tests to async with identical assertions. New tests:
  - `test_checkpoint_awaited_between_steps_only` (a blocking checkpoint stops the agent before the next node, never inside one)
  - `test_on_llm_receives_stats_with_queue_ms`
  - the new structural rogue cases
- [ ] Implement; pass; re-run the M2 real-model e2e (`-m llm`) → still green (log == wire, loopback only).
- [ ] Commit `refactor(ideator): async recon and graph, LabClient via to_thread`.

### Task 5: Resource sampler + controller + pool runner

**Files:** Create `bugginbaby/resources.py`, `bugginbaby/pool.py`, `config/pool.yaml`, `tests/test_resources.py`, `tests/test_pool.py`. `pip install nvidia-ml-py` and pin it in requirements.

**Interfaces — Produces:**
- `resources.ResourceSample(cpu: float, ram: float, vram: float | None)`. `sample() -> ResourceSample` uses psutil (CPU primed at import) and NVML (device 0). If NVML can't load, `vram=None` and it never raises. `psutil`/`pynvml` are allowlisted in `resources.py` only.
- `pool.PoolConfig` (pydantic, `extra="forbid"`):
  - fields: `floor ≥1`, `ceiling 1..64 ≥ floor`, `tick_seconds > 0`, `min_dwell_seconds ≥ 0`, `limits {cpu_percent, ram_percent, vram_percent}`, `extreme {ram_percent ≥ limits.ram}`, `queue {add_below, drop_above > add_below, window_calls ≥ 1}`;
  - loaded via `load_pool_config(path=config/pool.yaml)`;
  - `pool.yaml` values: floor 2, ceiling 6, tick 3, dwell 15, limits cpu 100 / ram 90 / vram 98, extreme ram 97, queue add_below 0.25 / drop_above 1.0 / window 6.
- `pool.Throughput(window_calls)`: `.record(stats)`, `.queue_ratio() -> float | None`, `.tokens_per_s() -> float | None`.
- `pool.Tick(action: "add"|"hold"|"drop"|"pause", target: int, reason: str)`.
- `pool.decide(target, running, sample, queue_ratio, since_change, cfg) -> Tick`. Pure. Rules, in order:
  1. `sample.ram > extreme` → pause.
  2. Dwell not yet elapsed → hold.
  3. Any reading over its limit (VRAM `None` is skipped) → hold, naming the reading.
  4. Queue ratio over `drop_above` and target > floor → drop.
  5. Target < ceiling and (queue ratio is None or ≤ `add_below`) → add.
  6. Otherwise hold.
  - The target is always clamped to [floor, ceiling]. The reason states the readings and the rule that fired.
- `async pool.run_pool(items, worker, *, cfg, sample, throughput, on_event, clock=time.monotonic) -> list[(item, status)]`:
  - starts at the floor; spawns while running < target (at most one new agent per tick above the floor start);
  - emits a `controller_tick` every tick with the readings and the decision;
  - `pause` clears a gate; workers receive `checkpoint = gate.wait`;
  - never cancels; worker exceptions become `status="error"`; returns when the queue is empty and every agent is done.

- [ ] Failing tests:
  - `test_decide` table: one row per rule and per clamp;
  - `test_pool_config_rejects_bad_values`; `test_sampler_without_nvml`; `test_decide_no_queue_data`;
  - async pool runs with fake workers and a fake sampler, with properties checked:
    - `test_never_exceeds_ceiling` (free resources, ratio 0, 15 items → max concurrent == 6, never 7)
    - `test_starts_at_floor_and_adds_one_per_tick`
    - `test_hold_under_resource_pressure`
    - `test_drop_never_cancels_running_agents`
    - `test_extreme_pauses_between_steps_only`
    - `test_agent_failure_isolated`
    - `test_every_item_runs_exactly_once`
    - `test_floor_maintained_while_work_remains`
- [ ] Implement; pass. Mutation check: remove the ceiling clamp, the one-per-tick spawn limit, and the no-cancel guarantee in turn → red.
- [ ] Commit `feat(pool): adaptive pool with resource and model-queue signals`.

### Task 6: Roster, swarm runner, CLI, real-model gate

**Files:** Create `config/roster.yaml`, `tests/test_swarm.py`. Modify `bugginbaby/ideator.py` (`run_swarm`), `bugginbaby/__main__.py`, `tests/test_lab_live.py`, `README.md`.

**Interfaces — Produces:**
- `config/roster.yaml`: 15 `{vuln_class, persona, why}` pairs. All 9 classes and all 7 personas appear. Contrast groups: broken access control × {insider, follow_the_money, recon_maximalist}; injection × {chaos_fuzzer, naive_developer_mirror}; auth × {social_engineer, brute_force_assumptions}; XSS × {chaos_fuzzer, naive_developer_mirror}; business logic × {follow_the_money, brute_force_assumptions}. Singles: SSRF × recon_maximalist, misconfig × recon_maximalist, file/upload × naive_developer_mirror, sensitive-data × insider.
- `load_roster(path) -> list[tuple[str, str]]`: validates the ids against the matrix and rejects duplicates and empty lists.
- `async run_swarm(target_url, roster, *, store, pool_cfg, llm=complete, govern=governor.govern, client_factory=LabClient, sample=resources.sample) -> dict`:
  - Gates the target up front (REFUSE → `refused` run, nothing spawned).
  - One run_id. Each agent gets its own `client_factory(target_url)`, closed after use.
  - Events: `run_started(kind=swarm, roster, pool config)`, `governor_decision`, `controller_tick`, `agent_started` / `agent_finished(status)`, all M2 per-agent events (tagged with the agent), and `run_finished(status ok|partial|failed|interrupted, summary)`.
  - The summary: agents ok/failed, max concurrent, wall time, requests, mean model latency and queue ratio, tokens/s.
- CLI `swarm <target_url> [--roster PATH] [--max-requests N]`. It prints one line per agent start/finish and per controller decision change, then the summary. Exit codes: 0 if all ok, 1 if partial or failed, 2 if refused.

- [ ] Failing tests (fake model, fake sampler, MockTransport site, fast pool config):
  - `test_roster_rejects_bad_pairs`; `test_default_roster_covers_matrix`
  - `test_swarm_one_run_all_agents_reported`
  - `test_swarm_records_partial_failure`; `test_swarm_drains_when_every_agent_fails`
  - `test_swarm_lab_gone_mid_run`; `test_swarm_cancel_records_interrupted`
  - `test_swarm_refused_target_spawns_nothing`
  - `test_cli_swarm_exit_codes`
- [ ] Implement; pass.
- [ ] **HARD GATE (live + llm):** `test_swarm_real_model_dials_only_each_targets_gateway`. A 4-agent roster against Juice Shop with the real pool config and the real model; each agent's client wraps a wire recorder. Assert:
  - every logged `http_request` endpoint starts with `http://127.0.0.1:3000/`;
  - none contains `172.30.0.`;
  - the combined wire log equals the event log;
  - max concurrent is between 2 and the ceiling;
  - all agents are ok and there is one run_id.
- [ ] Full demo: `python -m bugginbaby swarm http://172.30.0.10:3000/` with all 15 agents (background, ~20–30 min). Then run an event-stream check: every request went to `127.0.0.1:3000`, none to `172.30.0.x`, and concurrency never exceeded 6. Show the user the batches and three contrasting reports.
- [ ] Commit `feat(swarm): roster of 15 ideators through the adaptive pool`.

### Task 7: Verify milestone

- [ ] verification-before-completion: fresh lab down/up; `pytest -q`, `pytest -m "live and not llm" -q`, `pytest -m llm -s`, with output shown.
- [ ] Final whole-branch review (fresh reviewer, most capable model): Review Focus, the bound/pinned invariant, the pool properties, and the mutation tables.
- [ ] Ask before merging `m3-pool-swarm` → `main`.
