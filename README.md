# BugginBaby

A multi-agent pentest **learning** tool: watch local-model agents reason about
security against a lab you own. Spec: [`DESIGN.md`](DESIGN.md) · rationale:
[`CHAT_REFERENCE.md`](CHAT_REFERENCE.md).

**Status:** Milestone 1. Lab + governor only; nothing attacks yet.

## Setup (any machine)

```bash
python -m venv .venv && .venv/Scripts/pip install -r requirements.txt   # Linux/mac: .venv/bin/pip
cp .env.example .env            # optional; defaults match the example
docker compose up -d --wait     # Juice Shop on sealed labnet + loopback gateway
```

Juice Shop is then at <http://127.0.0.1:3000> (through the gateway).

## The lab

| Piece | Network | Why |
|---|---|---|
| `labnet` (`172.30.0.0/24`) | `internal: true` | Lab apps have no route out. An SSRF in a lab app can't reach the internet or the LAN. |
| `juice-shop` (`172.30.0.10`) | labnet only | Labelled `bugginbaby.target=true`, so it's a lab target. |
| `gateway` (nginx TCP proxy) | labnet + edge | Sealed networks can't publish ports, so this forwards `127.0.0.1:3000` → Juice Shop. It is infrastructure, not a target. IP forwarding is off, so it never routes between networks. |

All lab containers drop every Linux capability (the gateway keeps the three nginx needs) and run with `no-new-privileges`.

## The governor

```bash
python -m bugginbaby govern http://172.30.0.10:3000/   # LAB    (exit 0)
python -m bugginbaby govern http://127.0.0.1:3000      # REFUSE (exit 2)
```

Default-deny. A target is **LAB** only if all of these hold:

1. Docker reports the `labnet` network.
2. The network is sealed (`internal: true`).
3. Its subnet equals `LAB_SUBNET`.
4. The target's host is a plain IPv4 literal. Hostnames are never resolved.
5. The IP is inside the subnet.
6. The IP belongs to a running container labelled `bugginbaby.target=true`, and that
   container is itself sealed: labnet is its only network and it publishes no ports.

URLs must be exactly `http(s)://<IPv4>[:port][/path]`. Userinfo (`user@`), backslashes,
whitespace and encoded hosts are refused, because URL parsers disagree about them.
A LAB decision carries a canonical `url` rebuilt from the parsed parts. Consumers use
that, never the raw input.

Anything else, including any error, is **REFUSE** with the reason printed.
The field tier (registered bug-bounty programs) arrives in milestone 8.

> **LAB is an authorization, not a route.** On Docker Desktop, the host cannot reach
> labnet addresses directly; the host's routing table may send `172.30.0.10` out to the
> LAN. Nothing connects to targets in milestone 1. How lab traffic reaches labnet is an
> open decision for milestone 2 (governor returns the gateway endpoint, or the lab
> executor runs inside labnet).

## Tests

```bash
pytest              # unit tests (no Docker needed)
pytest -m live -v   # live lab checks — needs `docker compose up -d --wait`
```

## Config

- `.env`: subnet, network name, ports, Ollama host. Docker Compose reads it too.
- `config/models.yaml`: which model each agent role uses. This is the only place model names live.
