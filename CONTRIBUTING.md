# Contributing to BugginBaby

Thanks for your interest. BugginBaby is a security tool whose value is its **safety model**, so contributions
are held to that standard. Please read this before opening a PR.

## Non-negotiables (what makes this project different)

1. **The bright line.** The containment + confirm-bar code is change-controlled and must **not** be modified
   in an ordinary contribution:
   - `bugginbaby/governor.py`, `bugginbaby/labclient.py`, `bugginbaby/verdict.py`, `bugginbaby/conference.py`;
   - the confirm-bar functions in `bugginbaby/lab_executor.py` (`_corroborate`, `_real_grounding_bodies`,
     `_normalize_decision`, and the confirm-GATE block) and `cites_real_evidence` / `adjudicate` /
     `clamp_likelihood` / `_enforce_verdict`.
   A change to any of these needs explicit human (maintainer) review and a clear safety rationale. If your work
   seems to require one, **stop and open an issue first** describing why — don't just edit it.
2. **Containment stays intact.** Nothing may reach a target outside the governor + `LabClient` chokepoint. The
   UI/app process stays **read-only** on the store and imports no `LabClient`/governor. There is **no** path to
   a non-lab target — don't add one (field mode is gated behind M8; see
   [`docs/FIELD_SAFETY_DESIGN.md`](docs/FIELD_SAFETY_DESIGN.md)).
3. **The structural safeguards must stay green.** `tests/test_labclient.py` enforces an **import allowlist**
   (only `labclient.py` reaches the network; each network-capable import is confined to one file). **Conform to
   it — never widen it** to make a test pass. Loopback-only binds (`127.0.0.1`), the review/app read-only
   guarantees, and the chokepoint walk are safeguards too.

## Workflow

- **Test-first (TDD).** Write a failing test, watch it fail, then the minimal code to pass. New behavior
  without a test that failed first won't be merged.
- **Full suite green before every commit:** `pytest` (unit; no Docker/model). Live/model tiers:
  `pytest -m "live and not llm"` (needs `docker compose up -d --wait`) and `pytest -m llm -s`.
- Keep changes focused; follow the surrounding style; update the relevant per-folder `README.md` if you add a
  file. Each commit should leave the suite green.

## Dev setup

```bash
python -m venv .venv && .venv/Scripts/pip install -r requirements.txt   # Linux/mac: .venv/bin/pip
cp .env.example .env
docker compose up -d --wait        # the sealed lab (Juice Shop + gateway)
pytest                             # unit tests
```

Local models run on [Ollama](https://ollama.com) (see `config/models.yaml` for the roles/models).

## Pull requests

Open PRs against `main`. The PR template asks whether your change touches the bright line, containment, or the
confirm bar — answer it honestly; those PRs get extra scrutiny. By contributing you agree your contribution is
yours to give and may be distributed under the project's license (to be finalized).

## Conduct

Be respectful. See [`CODE_OF_CONDUCT.md`](CODE_OF_CONDUCT.md). Use the tool and your contributions responsibly
— see [`RESPONSIBLE_USE.md`](RESPONSIBLE_USE.md).
