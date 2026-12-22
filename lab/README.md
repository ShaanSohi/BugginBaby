# lab

> **Why this exists:** the sealed lab network — the loopback-only gateway and the services behind it —
> that the governor inspects (via Docker) to decide LAB vs REFUSE. Outbound-to-target traffic reaches a
> lab target only through this gateway on `127.0.0.1`; nothing on the labnet is routable from the host LAN.

| File | Overview |
|---|---|
| `gateway.conf.template` | nginx gateway config template: publishes one lab target on a loopback-only port; the single dial address the governor returns. |
| `decoy/` | a non-target decoy service on the labnet (the containment negative control). See `decoy/README.md`. |

<sub>Hand-written (the gateway file is a `.template`, outside the generator's source extensions).</sub>
