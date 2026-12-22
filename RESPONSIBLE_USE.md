# Responsible use

BugginBaby is a **research and learning** tool for understanding how multi-agent systems reason about web
security. It is powerful by design, and it is built to be **safe by default**. Using it responsibly is a
condition of using it at all.

## Authorized testing only

- **Only test systems you own, or for which you have explicit, written permission to test.** Unauthorized
  access to, or testing of, computer systems is illegal in most jurisdictions (e.g. the US CFAA, the UK
  Computer Misuse Act, and equivalents). You are solely responsible for how you use this tool.
- The intended use is a **local lab you own** — the bundled OWASP Juice Shop on a sealed Docker network — or,
  in the future and only through the gated field on-ramp, a target you are **explicitly authorized** to test
  (e.g. a bug-bounty program whose scope and rules of engagement permit it).

## Lab-only by default

- Out of the box, BugginBaby runs **lab-only**. The containment model makes this structural, not advisory:
  - lab apps run on an `internal: true` Docker network with **no route out**;
  - a **default-deny governor** authorizes a target only if every containment check passes;
  - **all** target traffic goes through a single network chokepoint (`LabClient`), re-governed on every call;
  - a structural test fails the build if any other module imports networking code.
- See the [README](README.md) "Safety model" and "The governor" sections for the details.

## Field mode is gated — and not available yet

- Testing a real, non-lab target ("field mode", milestone M8) **does not exist today**: there is **no dispatch
  path** to a non-lab target in the shipped code.
- When it is built, it will be gated behind an explicit, **two-source rules-of-engagement authorization**
  (ROE-as-code), a **per-action human approval**, **expiring authorization**, and a capability-absence proof —
  see [`docs/FIELD_SAFETY_DESIGN.md`](docs/FIELD_SAFETY_DESIGN.md). Do not attempt to bypass these gates or to
  point the tool at a non-lab target.

## Don't

- Don't use BugginBaby against any system without authorization.
- Don't remove, weaken, or route around the containment safeguards (the governor, `LabClient`, the sealed
  network, the import chokepoint) to reach a non-lab target.
- Don't use it to gain unauthorized access, exfiltrate data, disrupt services, or harm anyone.

## Disclosure

If you find a real vulnerability in a system you are authorized to test, follow responsible-disclosure
practice and the program's rules. To report a vulnerability **in BugginBaby itself**, see
[`SECURITY.md`](SECURITY.md).

*By using this tool you agree to use it only for lawful, authorized purposes.*
