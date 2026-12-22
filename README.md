# BugginBaby

> ⚠️ **Responsible use — read first.** BugginBaby is a **research / learning** tool for **authorized**
> security testing only. It runs **lab-only by default**, against a sealed local network you own (an OWASP
> Juice Shop you spin up). Only test systems you **own** or have **explicit written permission** to test.
> See [`RESPONSIBLE_USE.md`](RESPONSIBLE_USE.md).

A multi-agent pentest **learning** tool: watch local-model agents reason about
security against a lab you own. Spec: [`DESIGN.md`](DESIGN.md) · design rationale:
[`CHAT_REFERENCE.md`](devlog/reference/CHAT_REFERENCE.md) · desktop app: [`docs/APP_PLAN.md`](docs/APP_PLAN.md) ·
architecture graph: [`docs/ARCHITECTURE/`](docs/ARCHITECTURE/).

**Status:** the governed pipeline — a recon swarm → the Conference → an attack pair with a three-valued,
evidence-grounded confirm bar — runs against the lab. A lab-mode desktop app and the M8 field-safety on-ramp
are in progress on held branches; known open frontiers (e.g. the confirm bar's surface-scoped grounding) are
tracked in [`docs/AUDIT_BACKLOG.md`](docs/AUDIT_BACKLOG.md). See [Status & roadmap](#status--roadmap).

## Safety model (the short version)

BugginBaby is built so it **cannot** reach anything but a target you have sealed into a lab:

- **Sealed containment, lab-only by default.** Lab apps run on an `internal: true` Docker network with no
  route out; traffic reaches a target only through a loopback gateway. (Details: [The lab](#the-lab).)
- **Default-deny governor.** A target is touched only if every containment check passes; anything else, or any
  error, is REFUSE. (Details: [The governor](#the-governor).)
- **One network chokepoint.** All target traffic goes through `LabClient`, re-governed on every call; a
  structural test fails the build if any module but `labclient.py` imports networking code. (Details:
  [LabClient](#labclient-the-single-network-chokepoint).)
- **A protected "bright line."** The containment + confirm-bar code (`governor.py`, `labclient.py`, and the
  verdict / confirm-bar functions) is change-controlled — edits require human review, never an autonomous
  change. Contributors must respect it: see [`CONTRIBUTING.md`](CONTRIBUTING.md).
- **Field mode is gated.** Testing a real, non-lab target is a future milestone (M8), gated behind explicit
  two-source authorization and a safety on-ramp. **No dispatch path to a non-lab target exists today.**
  (Design: [`docs/FIELD_SAFETY_DESIGN.md`](docs/FIELD_SAFETY_DESIGN.md).)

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

For a LAB URL the governor also returns `endpoint`: the loopback gateway address
(`http://127.0.0.1:3000/...`). That is the **only** address anything may dial. On Docker
Desktop the host can't reach labnet, and Windows would route `172.30.0.10` out to the LAN.
The gateway counts only if Docker reports every one of its bindings on `127.0.0.1`.

## LabClient: the single network chokepoint

All traffic to lab targets goes through `LabClient.get(target_url)`. On every call it:

1. re-runs the governor (never caches an answer);
2. refuses unless the answer is LAB with an endpoint;
3. re-checks that the endpoint is exactly `127.0.0.1:<port>`, even if the governor says LAB;
4. dials only that endpoint, GET only, ignoring proxy env vars, never following redirects.

The connection underneath refuses any request that `get()` didn't authorize in that call.
A structural test fails if any module other than `labclient.py` imports networking code.

## Running one ideator

```bash
python -m bugginbaby ideate http://172.30.0.10:3000/ --vuln-class broken_access_control --persona insider
```

Recon is GET-only and capped at 25 requests (root page, scripts, `robots.txt`, then paths
found there). Other-origin links are logged, never fetched. The model then forms one
hypothesis with its reasoning and evidence. It has no network access at that step.
Output goes to `$BUGGINBABY_DATA` (default `./data`):

- `bugginbaby.db`: runs, the replayable event stream (every request with timing), reports
- `notebook/<target>/<run_id>/<vuln_class>.<persona>.md`: the report, YAML front-matter + fixed sections

Vuln classes and personas are listed in `config/matrix.yaml`. Expect a few minutes per run
on CPU inference.

## Tests

```bash
pytest                          # unit tests (no Docker, no model)
pytest -m "live and not llm"    # live lab checks: needs `docker compose up -d --wait`
pytest -m llm -s                # real-model end-to-end (lab + Ollama; minutes)
```

## Config

- `.env`: subnet, network name, ports, Ollama host. Docker Compose reads it too.
- `config/models.yaml`: which model each agent role uses. This is the only place model names live.

## Desktop app

A cross-platform, browser-launch **lab-mode app** folds the three operator surfaces — **Launch** a run,
**Live-watch** it (with a first-class off-lab containment guard), and **Review** finished runs — into one
offline, loopback-only application. The UI stays read-only on the store and imports no LabClient/governor;
launching only spawns the existing governed pipeline as a subprocess. Spec + architecture:
[`docs/APP_PLAN.md`](docs/APP_PLAN.md). (In progress on a held branch; not yet on `main`.)

## Status & roadmap

- **Done / on `main`:** the sealed lab + containment (governor, LabClient), the recon swarm, the Conference
  (deliberative panel), the attack-pair harness, and the **three-valued, evidence-grounded confirm bar**;
  a read-only Review UI; an offline instruments layer.
- **In progress (held branches, under review):** the lab-mode desktop app; the confirm-bar's **surface-scoped
  grounding** fix for a known false-positive class (evidence in [`docs/AUDIT_BACKLOG.md`](docs/AUDIT_BACKLOG.md));
  the M8 field-safety **ROE-as-code** on-ramp (design: [`docs/FIELD_SAFETY_DESIGN.md`](docs/FIELD_SAFETY_DESIGN.md)).
- **Later:** M8 field mode (gated), and a public open-source release.

## Project docs

[`RESPONSIBLE_USE.md`](RESPONSIBLE_USE.md) · [`CONTRIBUTING.md`](CONTRIBUTING.md) ·
[`SECURITY.md`](SECURITY.md) · [`CODE_OF_CONDUCT.md`](CODE_OF_CONDUCT.md) · [`DESIGN.md`](DESIGN.md) ·
[`docs/`](docs/) · [`LICENSE`](LICENSE) (GPL-3.0).

## License

BugginBaby is free software, licensed under the **GNU General Public License v3.0** — see [`LICENSE`](LICENSE).

Copyright (C) 2026 Gurshaan Sohi. This program is distributed in the hope that it will be useful, but
WITHOUT ANY WARRANTY; without even the implied warranty of MERCHANTABILITY or FITNESS FOR A PARTICULAR
PURPOSE. See the GNU General Public License for more details. Use it responsibly — see
[`RESPONSIBLE_USE.md`](RESPONSIBLE_USE.md).
