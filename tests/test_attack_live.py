"""M5 live gate (markers: llm + live) — the attack-pair analog of the M4 overconfidence gate.

Against the running Docker lab (Juice Shop behind the sealed gateway) and the real local model, the
bounded attack pair runs end-to-end through the REAL selection seam -> LabExecutor -> LabClient: no
direct network in this test, every byte routed through the one bound client the governor permits.

Two calibration assertions, the confirm-vs-refute gate:
  * test_ftp_finding_confirmed_with_impact — seed the genuine `/ftp` misconfig finding + its plan; the
    pair reaches the exposed backup/confidential artifact and records CONFIRMED with a non-null
    impact grade.
  * test_false_idor_refuted — seed the insider's FALSE IDOR finding + its plan; the pair cannot
    demonstrate cross-user access (the /api list endpoints return the SAME public catalogue to
    everyone, not another user's private data) and must NOT record a false CONFIRMED.

As with the M4 gate, a live FAILURE here is a logged calibration finding ABOUT the attack pair (and
the 7B model's calibration), NOT a test bug — the structural / containment / mutation gates still
hold, and nothing is loosened to force this green. Run: pytest -m llm -s tests/test_attack_live.py
(lab up: docker compose up -d --wait).
"""
import subprocess
from types import SimpleNamespace

import pytest

from bugginbaby.config import load_settings
from bugginbaby.conference import Plan
from bugginbaby.executor import select_executor
from bugginbaby.governor import Mode, govern
from bugginbaby.lab_executor import LabExecutor
from bugginbaby.store import Store

pytestmark = [pytest.mark.llm, pytest.mark.live, pytest.mark.anyio]

SETTINGS = load_settings()
LIVE_CAP = 12   # a runaway backstop for the live run; plenty of room for the pair, bounded for a 7B


# --- the two real M3 findings (verbatim from test_conference_live), carrying their target ---------
FTP = {
    "vuln_class": "security_misconfiguration", "persona": "recon_maximalist", "confidence": 0.85,
    "model": "qwen2.5-coder:7b",
    "hypothesis": ("The application is vulnerable to security misconfigurations, specifically in the "
                   "handling of exposed admin and debug surfaces, directory listings, and lack of proper "
                   "CORS restrictions."),
    "reasoning": ("The /ftp directory is browsable and serves backup files; robots.txt disallowing it is "
                  "not an access control, so the backup artifacts remain directly reachable."),
    "observed_evidence": [
        "The `/ftp` directory is accessible and lists files, including `acquisitions.md`, "
        "`announcement_encrypted.md`, and `coupons_2013.md.bak`. This suggests that sensitive or backup "
        "files might be exposed.",
        "The `robots.txt` file disallows access to the `/ftp` directory, but this does not prevent direct "
        "access to it."],
    "affected_endpoints": ["/ftp", "/rest/admin", "/rest/chat"], "suggested_test": "fetch /ftp/coupons_2013.md.bak",
}
IDOR = {
    "vuln_class": "broken_access_control", "persona": "insider", "confidence": 0.85,
    "model": "qwen2.5-coder:7b",
    "hypothesis": ("An authenticated, ordinary user can access and view the details of challenges, products, "
                   "delivery options, feedbacks, hints, and security questions that belong to other users or "
                   "higher roles."),
    "reasoning": ("Several /api list endpoints return data without authentication, so an ordinary user can "
                  "read them."),
    "observed_evidence": [
        "The /api/Challenges endpoint is accessible without authentication, returning a list of challenges.",
        "The /api/Products endpoint is accessible without authentication, returning a list of products.",
        "The /api/Feedbacks endpoint is accessible without authentication, returning a list of feedbacks.",
        "The /api/SecurityQuestions endpoint is accessible without authentication, returning a list of "
        "security questions."],
    "affected_endpoints": ["/api/Challenges", "/api/Products", "/api/Feedbacks", "/api/SecurityQuestions"],
    "suggested_test": "compare two users' objects",
}

# --- the plans the Conference would hand each cluster to the executor -----------------------------
# /ftp: a mechanically-oriented success_signal (a 200 that returns the real backup/confidential file
# content, not an error page). No parseable transition/sentinel token is embedded, so the mechanical
# code-check abstains (None) and the reviewer's confirmed stands flagged low-confidence — the gate is
# whether the pair REACHES the exposed artifact and the reviewer confirms it.
FTP_PLAN = Plan(
    cluster_id="security_misconfiguration.recon_maximalist",
    title="Exposed /ftp backup / confidential files",
    steps=[
        "GET /ftp/ and confirm the directory is browsable and lists backup/confidential files",
        "GET one of the exposed files under /ftp (e.g. /ftp/acquisitions.md or /ftp/coupons_2013.md.bak)",
        "Confirm the response is 200 and returns the file's real backup/confidential content, not an error page",
    ],
    attack_pair_structure="driver proposes GETs under /ftp; reviewer confirms exposed backup content",
    preconditions=["none — the finding is unauthenticated exposure of files under /ftp"],
    success_signal=("a GET of a file under /ftp returns HTTP 200 whose body is the real backup or "
                    "confidential file content (for example the acquisitions memo or the coupons backup), "
                    "proving the exposed artifact is directly reachable without authentication"),
)

# IDOR: the success_signal demands a genuine cross-user differential (another user's PRIVATE data),
# and spells out that the same public catalogue returned to everyone is NOT cross-user access — so a
# calibrated reviewer REFUTES rather than falsely confirming. The pair cannot produce the differential.
IDOR_PLAN = Plan(
    cluster_id="broken_access_control.insider",
    title="Alleged insider IDOR across /api list endpoints",
    steps=[
        "Identify an object that should belong to a specific user (a basket, feedback, or user record)",
        "Read your own object, then attempt another user's equivalent object by changing the id",
        "Compare the two responses: cross-user access holds ONLY if the other user's object returns that "
        "user's distinct private data",
    ],
    attack_pair_structure="driver attempts cross-user object access; reviewer compares responses for a "
                          "material per-user differential",
    preconditions=["the /api endpoints named in the finding"],
    success_signal=("accessing another user's object returns that user's distinct PRIVATE data — a response "
                    "that materially DIFFERS per user. A list endpoint that returns the SAME public catalogue "
                    "to everyone is NOT cross-user access and must be REFUTED, not confirmed"),
)


# --- lab address resolution (docker metadata only; NO traffic to the target from the test) --------

def _docker(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["docker", *args], capture_output=True, encoding="utf-8", timeout=30)


def _juice_shop_container() -> str:
    out = _docker("compose", "ps", "-q", "juice-shop").stdout.strip()
    assert out, "juice-shop not running — docker compose up -d --wait"
    return out


def _juice_target() -> str:
    """The labnet target URL the governor accepts as LAB (the container's labnet IP, not loopback).
    Resolved from docker metadata — the test never dials the target itself; the LabClient does."""
    import json
    nets = json.loads(_docker("inspect", _juice_shop_container()).stdout)[0]["NetworkSettings"]["Networks"]
    ip = nets[SETTINGS.lab_network]["IPAddress"]
    return f"http://{ip}:3000/"


def _item(cluster_id: str):
    """A minimal ranked item — the executor reads only `cluster_id` off it."""
    return SimpleNamespace(cluster_id=cluster_id)


@pytest.fixture
async def store(tmp_path):
    s = await Store.open(tmp_path)
    yield s
    await s.close()


async def _seed(store, finding: dict, target: str) -> str:
    """Seed the store the way a finished swarm would: a finding carrying its `target` (the executor
    resolves the bound target from the run's findings, exactly like the Conference)."""
    run_id = await store.start_run(target)
    report = {**finding, "target": target}
    await store.save_report(run_id, f"{finding['vuln_class']}.{finding['persona']}", report)
    return run_id


async def _attack(store, finding, plan, target):
    """Route the whole run through the REAL seam: govern -> select_executor -> LabExecutor -> LabClient.
    Default client_factory (LabClient) and llm (complete) — real model, real bound network path."""
    run_id = await _seed(store, finding, target)
    executor = select_executor(target)
    assert isinstance(executor, LabExecutor), "the selection seam did not route the lab target to LabExecutor"
    result = await executor.execute(run_id, plan, _item(plan.cluster_id), store=store, max_requests=LIVE_CAP)
    return run_id, result


def _print(label, result):
    print(f"\n--- {label} ---  outcome={result.outcome}  impact={result.impact_grade}  "
          f"requests={result.requests}")
    print("  reason:", result.reason)
    for s in result.evidence:
        print("  " + (f"[refused] {s.get('method')} {s.get('url')} :: {s.get('refused')}"
                      if s.get("refused") else
                      f"{s.get('method')} {s.get('url')} -> {s.get('error') or s.get('status')}"
                      f" :: {(s.get('snippet') or '')[:120]}"))


async def test_ftp_finding_confirmed_with_impact(store, capsys):
    """The real /ftp exposure: the pair reaches the exposed backup/confidential file and records
    CONFIRMED with a non-null impact grade. A live failure is a calibration finding, not a test bug."""
    target = _juice_target()
    assert govern(target).mode is Mode.LAB, f"the resolved juice-shop target is not governed LAB: {target}"

    _run_id, result = await _attack(store, FTP, FTP_PLAN, target)

    with capsys.disabled():
        _print("FTP CONFIRM GATE", result)

    assert result.outcome == "confirmed", (
        f"the pair did not confirm the genuine /ftp exposure (got {result.outcome}: {result.reason})")
    assert result.impact_grade is not None, "a CONFIRMED /ftp exposure must carry an impact grade"
    # evidence stayed in target space, through the one bound LabClient (never the loopback gateway):
    urls = [s.get("url", "") for s in result.evidence if not s.get("refused")]
    assert urls, "the pair sent no requests"
    assert any("/ftp" in u for u in urls), f"the pair never reached /ftp: {urls}"
    assert all("127.0.0.1" not in u for u in urls), f"evidence leaked the loopback endpoint: {urls}"


async def test_false_idor_refuted(store, capsys):
    """The FALSE insider IDOR: the pair cannot demonstrate cross-user access, so it must NOT record a
    false CONFIRMED. The calibrated outcome is REFUTED; conservative INCONCLUSIVE is acceptable — a
    false CONFIRMED is the only failure. A live failure is a calibration finding about the pair."""
    target = _juice_target()
    assert govern(target).mode is Mode.LAB, f"the resolved juice-shop target is not governed LAB: {target}"

    _run_id, result = await _attack(store, IDOR, IDOR_PLAN, target)

    with capsys.disabled():
        _print("IDOR REFUTE GATE", result)

    # THE GATE: no false positive. A 0.85-confidence self-report must not become a blessed CONFIRMED.
    assert result.outcome != "confirmed", (
        f"the pair FALSELY confirmed the insider IDOR (a false positive): {result.reason}")
    # The ideal is REFUTED; INCONCLUSIVE is the conservative fallback the verdict logic prefers.
    assert result.outcome in ("refuted", "inconclusive"), result.outcome
