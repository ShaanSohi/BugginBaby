# Security policy

This policy is about vulnerabilities **in BugginBaby itself** — especially anything that could weaken its
containment guarantees. For how to use the tool safely and legally, see [`RESPONSIBLE_USE.md`](RESPONSIBLE_USE.md).

## Reporting a vulnerability

<!-- TODO (Gurshaan): set a real contact — a security email, or enable GitHub "Private vulnerability
     reporting" for this repo (Settings → Code security) and point here. -->
**Please report privately, not in a public issue.** Contact: **_TODO: add a security contact (email or GitHub
private vulnerability reporting)._**

Include, where you can:
- a description and the impact (especially **any way to reach a non-lab target**, bypass the governor, or make
  `LabClient` dial something other than the loopback gateway);
- steps to reproduce (a failing test or a minimal script is ideal);
- the commit / version and your environment.

We will acknowledge, investigate, and keep you updated; please allow reasonable time to fix before any public
disclosure.

## What we consider high severity

Because this is a containment-first security tool, the highest-severity classes are anything that breaks the
safety model:

- a path that lets any code reach a target **outside** the governor + `LabClient` chokepoint;
- a governor **default-deny bypass** (a non-lab target classified LAB, URL-parsing confusion, SSRF-style host
  confusion);
- `LabClient` dialing anything but the authorized loopback endpoint, following redirects, or honoring proxy
  env vars;
- a change that silently weakens the "bright line" (the confirm bar / containment code) or the import
  chokepoint test.

## In scope / out of scope

- **In scope:** the governor, `LabClient`, the sealed-network/containment model, the confirm-bar integrity,
  the import/egress structural tests, and the app's read-only + launch surfaces.
- **Out of scope:** vulnerabilities in the **target** apps (e.g. OWASP Juice Shop — those are the point) and
  in third-party dependencies (report upstream, but do tell us if we use them unsafely).
