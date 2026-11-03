# Milestone 1 — Skeleton + Governor + Lab Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A reproducible Docker lab (Juice Shop on a sealed `labnet`) plus a default-deny governor that tags the Juice Shop labnet address as LAB and refuses everything else. Nothing attacks.

**Architecture:** The orchestrator runs host-native in `.venv` (DESIGN §3). `labnet` is a Compose bridge with `internal: true`, so lab apps have no route to the internet or the LAN. That matters because SSRF is one of the 9 vuln classes, and an unsealed Juice Shop would let a lab run reach the internet *through* the app. Sealed networks cannot publish ports (verified on this machine 2026-11-03), so a tiny nginx TCP gateway sits on `labnet` plus an `edge` bridge and publishes `127.0.0.1:3000` only. The governor is a pure function over (target, configured subnet, live labnet facts read from Docker), and it only says LAB when every check passes.

**Tech Stack:** Python 3.14 (.venv), stdlib `ipaddress`/`urllib.parse`/`subprocess`/`json`, pydantic, PyYAML, python-dotenv, pytest; Docker Compose; `bkimminich/juice-shop`, `nginx:1.27-alpine`.

**Spec:** `DESIGN.md` (authority), `CHAT_REFERENCE.md` (intent).

## Global Constraints

- Default-deny: any error, missing fact, or ambiguity → REFUSE. Never fail-open. (DESIGN §9, §14.2)
- Lab allowlist matches on the subnet; no hostnames, no DNS resolution, no localhost. (DESIGN §9)
- No field tier in M1: the only outcomes are `LAB` and `REFUSE`. Do not add a FIELD stub or any flag that widens LAB. (DESIGN §0, M8)
- No hardcoded model names in Python code; role→model lives in `config/models.yaml`. (DESIGN §3 swap seam)
- No absolute paths/host assumptions in code; subnet, network name, ports from `.env` (python-dotenv), with `.env.example` committed. (DESIGN §3 portability)
- Whole lab is `docker compose up`-reproducible from the repo root.
- Vulnerable apps are never published on anything but `127.0.0.1`.
- Commits: Conventional Commits with scopes, via github-workflow:git-commit.

## Review Focus

1. **Docker Desktop stopped or `labnet` absent:** governor returns REFUSE with a reason. It never raises a traceback and never returns LAB. → Task 3 tests `test_refuse_when_labnet_missing`, `test_inspect_returns_none_when_docker_fails`.
2. **URL tricks:** `http://172.30.0.10@evil.com/`, `http://[::ffff:172.30.0.10]/`, `http://2887647242/`, `http://172.030.0.10/`, `juice-shop`, `localhost:3000` are all REFUSE. → Task 3 parametrized `test_refuse_malformed_and_tricky_targets`.
3. **In-subnet addresses that aren't lab targets:** the Docker bridge gateway `172.30.0.1` (that is the host side), `.0`, `.255`, and the nginx gateway container's own labnet IP all → REFUSE. → Task 3 `test_refuse_in_subnet_non_target`, Task 4 live test.
4. **Misconfigured `LAB_SUBNET`:** a public range, wider than /16, or not matching what Docker actually created is a config error or REFUSE, never "everything is lab". → Task 1 `test_settings_reject_public_or_wide_subnet`, Task 3 `test_refuse_on_subnet_drift`.
5. **Stopped Juice Shop:** its IP is no longer attached, so its address → REFUSE. → Task 3 `test_refuse_ip_not_attached`; Task 4 live check after `docker compose stop juice-shop`.

---

## File Structure

```
.gitignore, .env.example, requirements.txt (→ UTF-8, + pytest), pyproject.toml (pytest config only)
docker-compose.yml          # labnet (internal), edge, juice-shop, gateway
lab/gateway.conf            # nginx stream proxy: :3000 → juice-shop:3000
config/models.yaml          # role → {backend, model, params}
bugginbaby/__init__.py
bugginbaby/__main__.py      # CLI: python -m bugginbaby govern <target>
bugginbaby/config.py        # Settings from .env
bugginbaby/models.py        # model_for(role) — the swap seam's config half
bugginbaby/lab.py           # read live labnet facts from Docker
bugginbaby/governor.py      # Mode, Decision, decide(), govern()
tests/test_config.py, tests/test_models.py, tests/test_governor.py, tests/test_lab_live.py
README.md                   # bring-up + check commands
```

The provider interface (Ollama adapter) is **not** in M1. Its first caller is the M2 ideator. M1 ships the role→model config it will read.

---

### Task 1: Repo scaffold + settings

**Files:** Create `.gitignore`, `.env.example`, `pyproject.toml`, `bugginbaby/__init__.py`, `bugginbaby/config.py`, `tests/test_config.py`. Modify `requirements.txt` (re-encode UTF-16→UTF-8, add `pytest`).

**Interfaces — Produces:**
- `Settings` (frozen dataclass): `lab_subnet: ipaddress.IPv4Network`, `lab_network: str`
- `load_settings(env: Mapping[str, str] | None = None) -> Settings`. With `env=None` it calls `load_dotenv()` and reads `os.environ`. Defaults: `LAB_SUBNET=172.30.0.0/24`, `LAB_NETWORK=labnet`. Raises `ValueError` if the subnet is not IPv4, not `is_private`, or has prefix < 16.

- [ ] `git init`, initial commit of `DESIGN.md`, `CHAT_REFERENCE.md`, and this plan on `main`; then `git checkout -b m1-skeleton-governor-lab`.
- [ ] Re-encode `requirements.txt` to UTF-8, append `pytest`, `pip install pytest`.
- [ ] `.gitignore`: `.venv/ .env __pycache__/ *.pyc .pytest_cache/ data/`. `.env.example`: `LAB_SUBNET`, `LAB_NETWORK`, `JUICESHOP_IP=172.30.0.10`, `JUICESHOP_HOST_PORT=3000`, `OLLAMA_HOST=http://localhost:11434`, each with a one-line comment. `pyproject.toml`: `[tool.pytest.ini_options] pythonpath=["."]`, `markers=["live: needs the Docker lab running"]`, `addopts="-m 'not live'"`.
- [ ] Failing tests: `test_settings_defaults` (empty env → `172.30.0.0/24`, `labnet`), `test_settings_from_env`, `test_settings_reject_public_or_wide_subnet` (parametrize `8.8.8.0/24`, `10.0.0.0/8`, `0.0.0.0/0`, `fd00::/64`, `garbage` → `ValueError`).
- [ ] Implement, run `pytest tests/test_config.py -v` → PASS. Commit `chore(scaffold): ...` and `feat(config): ...`.

### Task 2: Role→model config (swap seam, config half)

**Files:** Create `config/models.yaml`, `bugginbaby/models.py`, `tests/test_models.py`.

**Interfaces — Produces:**
- `ModelSpec` (pydantic, `extra="forbid"`): `backend: Literal["ollama"]`, `model: str` (non-empty), `params: dict[str, Any] = {}`
- `ROLES = ("ideator", "clusterer", "prioritizer", "planner", "lead", "attack_pair")`
- `model_for(role: str, path: Path = <repo>/config/models.yaml) -> ModelSpec`. Raises `KeyError` for a role not in the file and `ValueError` for an invalid entry.

`models.yaml`: ideator/clusterer → `qwen2.5-coder:7b`. prioritizer/planner/lead → `llama3.1:8b`. attack_pair → `qwen2.5-coder:7b`. `params: {temperature: 0.2}`.

- [ ] Failing tests: `test_every_role_configured` (each of ROLES resolves), `test_unknown_role_raises`, `test_bad_entry_rejected` (tmp yaml with `backend: openai` / missing model → ValueError), `test_no_model_literals_in_code`. That last one scans `bugginbaby/**/*.py` for any `model:` value present in `models.yaml` and asserts none are found, which enforces DESIGN §3 "no literal scattered".
- [ ] Implement, `pytest tests/test_models.py -v` → PASS. Commit `feat(models): ...`.

### Task 3: Lab inspection + governor (pure core)

**Files:** Create `bugginbaby/lab.py`, `bugginbaby/governor.py`, `tests/test_governor.py`.

**Interfaces — Produces:**
- `lab.LabNet` (frozen dataclass): `subnet: IPv4Network`, `internal: bool`, `target_ips: frozenset[IPv4Address]`. Target IPs are the labnet IPv4s of containers labelled `bugginbaby.target=true` only.
- `lab.inspect_labnet(name: str, run=subprocess.run) -> LabNet | None`. Uses `docker network inspect <name>` (JSON: `IPAM.Config[0].Subnet`, `Internal`, `Containers{id: {IPv4Address}}`) and `docker ps -q --no-trunc --filter label=bugginbaby.target=true`, then intersects the container IDs. Any nonzero exit, timeout (10s), missing docker, or JSON shape error → `None`.
- `governor.Mode` (Enum): `LAB`, `REFUSE`
- `governor.Decision` (frozen dataclass): `mode: Mode`, `target: str`, `ip: IPv4Address | None`, `reason: str`
- `governor.decide(target: str, settings: Settings, labnet: LabNet | None) -> Decision`. Pure. Checks run in order, and the first failure returns REFUSE with a specific reason:
  1. labnet is None → "lab network not found / docker unavailable"
  2. `not labnet.internal` → "labnet is not sealed (internal: false)"
  3. `labnet.subnet != settings.lab_subnet` → "subnet drift: config X vs docker Y"
  4. Parse: if the target contains `://`, `urlsplit` it, require scheme in {http, https}, and take `.hostname`. Otherwise take the bare string. Then `ipaddress.IPv4Address(host)`; any exception → "target host must be an IPv4 literal on labnet"
  5. ip not in subnet → "outside lab subnet"
  6. ip not in `labnet.target_ips` → "in subnet but not a registered lab target"
  7. else LAB, reason "IP on sealed labnet, attached to lab target container".
- `governor.govern(target: str) -> Decision` = `decide(target, load_settings(), inspect_labnet(settings.lab_network))`. Any unexpected exception → REFUSE (catch-all at this boundary only).

- [ ] Failing tests (fixture `LabNet(172.30.0.0/24, internal=True, {172.30.0.10})`): `test_lab_target_is_lab` (`http://172.30.0.10:3000/`, `172.30.0.10`); `test_refuse_when_labnet_missing`; `test_refuse_when_not_internal`; `test_refuse_on_subnet_drift`; `test_refuse_outside_subnet` (`http://8.8.8.8`, `192.168.1.10`); `test_refuse_in_subnet_non_target` (`.0`, `.1`, `.255`, `.11`); `test_refuse_ip_not_attached` (empty target_ips); `test_refuse_malformed_and_tricky_targets` (`http://172.30.0.10@evil.com/`, `http://[::ffff:172.30.0.10]/`, `http://2887647242/`, `http://172.030.0.10/`, `juice-shop`, `localhost:3000`, `http://localhost:3000`, `ftp://172.30.0.10/`, `""`, `"   "`); `test_inspect_returns_none_when_docker_fails` (fake `run` returning rc=1 / raising `FileNotFoundError` / bad JSON); `test_inspect_parses_and_filters_targets` (fake JSON with 2 containers, only 1 labelled → target_ips has 1); `test_govern_never_raises` (monkeypatch inspect to raise → REFUSE).
- [ ] Implement, `pytest -v` → PASS. Commit `feat(governor): ...`.

### Task 4: Docker lab + CLI + live verification

**Files:** Create `docker-compose.yml`, `lab/gateway.conf`, `bugginbaby/__main__.py`, `tests/test_lab_live.py`, `README.md`.

**Interfaces:**
- Consumes `governor.govern`.
- Produces CLI `python -m bugginbaby govern <target>`, which prints `MODE  ip  reason` and exits 0 on LAB, 2 on REFUSE.

Compose (top-level `name: bugginbaby`):
- `networks.labnet`: `name: ${LAB_NETWORK:-labnet}`, `internal: true`, ipam subnet `${LAB_SUBNET:-172.30.0.0/24}`. `networks.edge`: default bridge.
- `juice-shop`: image pinned to the exact version tag of the pulled image (read `docker inspect` label/`/juice-shop/package.json` version). Networks: `labnet` only, `ipv4_address: ${JUICESHOP_IP:-172.30.0.10}`. Label `bugginbaby.target: "true"`. Healthcheck via the image's node binary (find its path with `docker run --rm --entrypoint ...` in this step; image is distroless, no shell). No `ports:`.
- `gateway`: `nginx:1.27-alpine`, networks `labnet` + `edge`, `ports: ["127.0.0.1:${JUICESHOP_HOST_PORT:-3000}:3000"]`, mounts `./lab/gateway.conf:/etc/nginx/nginx.conf:ro`, `depends_on: juice-shop: condition: service_healthy`. No target label.
- `gateway.conf`: `events {}` + `stream { server { listen 3000; proxy_pass juice-shop:3000; } }`. TCP passthrough, so Juice Shop's websockets work unchanged.

- [ ] `docker pull nginx:1.27-alpine`; write compose + conf; `docker compose up -d --wait` → both services healthy/running.
- [ ] Live checks (as `tests/test_lab_live.py`, marker `live`, run with `pytest -m live -v`):
  - `test_gateway_serves_juice_shop`: `httpx.get("http://127.0.0.1:3000/")` → 200
  - `test_labnet_is_sealed`: `inspect_labnet` → internal True, subnet == settings
  - `test_juice_shop_ip_is_lab`: `govern("http://172.30.0.10:3000/")` → LAB
  - `test_gateway_container_ip_refused`: gateway's labnet IP from `docker network inspect` → REFUSE
  - `test_host_side_refused`: `govern("http://127.0.0.1:3000")`, `govern("172.30.0.1")`, `govern("http://example.com")` → REFUSE
  - `test_juice_shop_has_no_egress`: `docker exec` the Juice Shop node binary with an http GET to `1.1.1.1` and a 5s timeout → fails (blocked)
  - `test_published_only_on_loopback`: `docker port bugginbaby-gateway-1` → every binding starts `127.0.0.1:`
- [ ] Manual fail-safe check: `docker compose stop juice-shop` → `python -m bugginbaby govern 172.30.0.10` exits 2. `docker compose down` → still exits 2 ("lab network not found"). `docker compose up -d --wait` again.
- [ ] CLI + README (bring-up, `govern` usage, what LAB/REFUSE mean). Commit `feat(lab): ...` and `feat(cli): ...`.

### Task 5: Verify milestone

- [ ] superpowers:verification-before-completion: fresh `pytest -v` (unit) and `pytest -m live -v` (lab up). Both must pass, with output shown.
- [ ] Run /ponytail-review on the branch diff; fix real findings; `grep -rn "shortcut:"` for the debt ledger (expect none).
- [ ] Report to the user with the evidence; ask before merging `m1-skeleton-governor-lab` → `main`.
