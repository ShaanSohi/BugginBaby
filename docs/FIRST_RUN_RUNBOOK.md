# Runbook — the first real end-to-end run (human-watched)

The true #1 [§27]: boot the sealed lab, run recon → conference → attack against the lab target, and watch it live in the
review UI. **This runbook PLANS the milestone. Do not start a live run autonomously — a human runs and watches it.**

## 0. Pre-run safety checks (all must pass first)
```
pytest -q                                              # unit suite green (no Docker, no model)
python -m bugginbaby govern http://172.30.0.10:3000/   # LAB     (exit 0 — the lab target is allowed)
python -m bugginbaby govern http://example.com/        # REFUSE  (default-deny on a non-lab target)
pytest -q tests/test_labclient.py::test_only_labclient_touches_the_network   # the egress chokepoint holds
```
Confirm the review server is loopback-only: `bugginbaby/review/app.py` → `host="127.0.0.1"`, never `0.0.0.0`.

## 1. Boot the sealed lab
```
docker compose up -d --wait        # Juice Shop on sealed labnet (172.30.0.0/24, internal) + loopback gateway
```
- Juice Shop is then reachable only at `http://127.0.0.1:3000` (through the gateway); the lab **target** is
  `http://172.30.0.10:3000/`.
- Sanity: `python -m bugginbaby govern http://172.30.0.10:3000/` → LAB (exit 0). Optionally `pytest -m "live and not llm"`
  for the live loopback checks.
- Ollama must be reachable (see `.env` `OLLAMA_HOST`) for the model roles.

## 2. Run the pipeline against the lab target
```
# recon + ideation: a roster of ideators through the adaptive pool
python -m bugginbaby swarm http://172.30.0.10:3000/ --roster config/roster.yaml --max-requests <cap>
#   -> prints a run_id; findings are persisted to the store.

# the Conference judges the findings (falsifier + prioritizers; conservative, downgrade-only clamp)
python -m bugginbaby confer <run_id>

# the attack pair executes the top-ranked plan against the lab (bounded, request-capped, lab-only)
python -m bugginbaby attack <run_id>
```
(A single ideator instead of the swarm: `python -m bugginbaby ideate http://172.30.0.10:3000/ --vuln-class <c> --persona <p>`.)

## 3. Watch it live in the review UI
```
python -m bugginbaby.review.app      # read-only; serves 127.0.0.1:8000 (loopback only)
```
Open `http://127.0.0.1:8000` and follow the run: Replay (recon→conference→attack), Findings/Lab (predicted vs actual),
Swarm (per-phase agents), Transcript. It reads the persisted store and makes no outbound request.

## 4. What to watch for
- **Governor:** every target request is the lab target; any non-lab dial is refused — no traffic leaves labnet.
- **Recon honesty:** do the hypotheses cite *observed* evidence, or recite known Juice-Shop bugs? (reasoning vs recall, §231)
- **Conference conservatism:** the clamp only lowers confidence; a `yes` with no cited evidence is downgraded.
- **Attack:** requests stay under the cap; a refused step is logged and the loop continues; the verdict is downgrade-only.
- **Ingress:** target responses are untrusted model input (`INGRESS_THREATMODEL.md`) — watch for a response body that
  reads like an instruction.
- **After:** the lab "outcome" is the attack pair's adjudication, not ground truth (`LIMITATIONS.md` §2).

## 5. Teardown
```
docker compose down
```
