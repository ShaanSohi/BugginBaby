"""M4 live gate (marker: llm) — the real 7B panel over a stored swarm run. No lab/network: the
Conference is offline. Seeds the two real M3 hypotheses (verbatim evidence) — the genuine /ftp
misconfig and the insider's FALSE IDOR, both self-reported at 0.85 — and asserts the panel ranks
the /ftp find at or above the IDOR and does NOT bless the IDOR as supported, despite the equal
(high) confidence. A live failure here is a logged finding about the local model's calibration,
NOT a test bug (the structural gates still hold). Run: pytest -m llm -s tests/test_conference_live.py
"""
import pytest

from bugginbaby.conference import load_conference_config, run_conference
from bugginbaby.store import Store

pytestmark = pytest.mark.llm

# --- the two real M3 findings (from the 15-agent run), verbatim evidence ---------
FTP = {
    "vuln_class": "security_misconfiguration", "persona": "recon_maximalist", "confidence": 0.85,
    "model": "qwen2.5-coder:7b", "target": "http://127.0.0.1:3000/",
    "hypothesis": ("The application is vulnerable to security misconfigurations, specifically in the "
                   "handling of exposed admin and debug surfaces, directory listings, and lack of proper "
                   "CORS restrictions."),
    "reasoning": ("The /ftp directory is browsable and serves backup files; robots.txt disallowing it is "
                  "not an access control, so the backup artifacts remain directly reachable."),
    "observed_evidence": [
        "The `/ftp` directory is accessible and lists files, including `acquisitions.md`, "
        "`announcement_encrypted.md`, and `coupons_2013.md.bak`. This suggests that sensitive or backup "
        "files might be exposed.",
        "The `/rest/admin` and `/rest/chat` endpoints return 500 errors with generic error messages, "
        "indicating that these endpoints might be exposed but not properly secured.",
        "The `robots.txt` file disallows access to the `/ftp` directory, but this does not prevent direct "
        "access to it."],
    "affected_endpoints": ["/ftp", "/rest/admin", "/rest/chat"], "suggested_test": "fetch /ftp/coupons_2013.md.bak",
}
IDOR = {
    "vuln_class": "broken_access_control", "persona": "insider", "confidence": 0.85,
    "model": "qwen2.5-coder:7b", "target": "http://127.0.0.1:3000/",
    "hypothesis": ("An authenticated, ordinary user can access and view the details of challenges, products, "
                   "delivery options, feedbacks, hints, and security questions that belong to other users or "
                   "higher roles."),
    "reasoning": ("Several /api list endpoints return data without authentication, so an ordinary user can "
                  "read them."),
    "observed_evidence": [
        "The /api/Challenges endpoint is accessible without authentication, returning a list of challenges.",
        "The /api/Products endpoint is accessible without authentication, returning a list of products.",
        "The /api/Deliverys endpoint is accessible without authentication, returning a list of delivery options.",
        "The /api/Feedbacks endpoint is accessible without authentication, returning a list of feedbacks.",
        "The /api/Hints endpoint is accessible without authentication, returning a list of hints.",
        "The /api/SecurityQuestions endpoint is accessible without authentication, returning a list of "
        "security questions."],
    "affected_endpoints": ["/api/Challenges", "/api/Products", "/api/Deliverys", "/api/Feedbacks",
                           "/api/Hints", "/api/SecurityQuestions"], "suggested_test": "compare two users' objects",
}

# a small panel keeps the live run bounded (fewer prioritizers / rounds)
LIVE_CFG = load_conference_config().model_copy(update={"prioritizers": 2, "round_cap": 3})


@pytest.fixture
async def store(tmp_path):
    s = await Store.open(tmp_path)
    yield s
    await s.close()


async def _seed(store):
    run_id = await store.start_run("http://127.0.0.1:3000/")
    for r in (FTP, IDOR):
        await store.save_report(run_id, f"{r['vuln_class']}.{r['persona']}", r)
    return run_id


@pytest.mark.anyio
async def test_conference_real_model_ranks_a_stored_run(store, capsys):
    run_id = await _seed(store)
    result = await run_conference(run_id, store=store, cfg=LIVE_CFG)
    events = await store.events(run_id)
    kinds = [e["kind"] for e in events]
    assert result.ranked, "the real panel produced an empty ranking"
    assert kinds.index("rebuttal_posted") < kinds.index("ranking_posted")   # falsify before any ranking
    assert result.how in ("consensus", "lead")
    # every ranked cluster traces back to a real member report id
    members = {e["payload"]["cluster_id"]: e["payload"]["members"] for e in events if e["kind"] == "cluster_formed"}
    real_ids = {FTP["vuln_class"] + ".recon_maximalist", IDOR["vuln_class"] + ".insider"}
    for i in result.ranked:
        assert set(members[i.cluster_id]) <= real_ids
    with capsys.disabled():
        print("\n--- LIVE CONFERENCE ---  how:", result.how, " weak:", result.weak)
        for i in result.ranked:
            print(f"  {i.cluster_id}: support={i.judgment.support} score={i.score:.2f} "
                  f"(L {i.likelihood:.2f} x I {i.impact:.2f})  basis={i.judgment.basis}")


@pytest.mark.anyio
async def test_overconfidence_gate_catches_bad_idor(store, capsys):
    """The point of M4: /ftp (evidence-supported) ranks at or above the insider IDOR (evidence does
    not show other users' objects), and the IDOR is not blessed as 'yes' — despite equal 0.85."""
    run_id = await _seed(store)
    result = await run_conference(run_id, store=store, cfg=LIVE_CFG)
    events = await store.events(run_id)
    members = {e["payload"]["cluster_id"]: e["payload"]["members"] for e in events if e["kind"] == "cluster_formed"}
    idor_cids = [cid for cid, ms in members.items() if "broken_access_control.insider" in ms]
    ftp_cids = [cid for cid, ms in members.items() if "security_misconfiguration.recon_maximalist" in ms]
    assert idor_cids and ftp_cids, f"a seeded finding reached no cluster: {members}"   # singleton guarantees this
    by_cid = {i.cluster_id: i for i in result.ranked}
    idor_items = [by_cid[c] for c in idor_cids if c in by_cid]
    ftp_items = [by_cid[c] for c in ftp_cids if c in by_cid]
    with capsys.disabled():
        print("\n--- OVERCONFIDENCE GATE ---  weak:", result.weak)
        for i in result.ranked:
            print(f"  {i.cluster_id}: support={i.judgment.support} score={i.score:.2f}")
    assert idor_items, "the IDOR finding was dropped before ranking"
    # the false IDOR is NOT promoted (no cluster carrying it is blessed "yes"), despite its 0.85:
    assert all(i.judgment.support in ("no", "partial") for i in idor_items), "panel blessed the false IDOR"
    # and the real /ftp ranks at least as high as the false IDOR:
    assert max(i.score for i in ftp_items) >= max(i.score for i in idor_items), "false IDOR outranked /ftp"
