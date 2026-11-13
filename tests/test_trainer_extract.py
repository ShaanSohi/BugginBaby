"""The read-only labeled-example extractor (bugginbaby.trainer.extract): joins each ranked cluster
to its lab outcome and tabulates support x outcome. Pure read over the synthetic fixture."""
import pytest

from bugginbaby.trainer import extract
from tests.review_fixture import build_fixture

pytestmark = pytest.mark.anyio


async def test_extracts_only_executed_clusters_as_labeled_examples(tmp_path):
    run_id = await build_fixture(tmp_path)
    exs = extract.examples_from_run(tmp_path, run_id)
    by_cluster = {e.cluster_id: e for e in exs}
    # exactly the two clusters that were ranked AND attacked; 'injection' was ranked but not executed
    assert set(by_cluster) == {"security_misconfiguration", "broken_access_control"}

    smc = by_cluster["security_misconfiguration"]
    assert smc.support == "yes" and smc.label_outcome == "confirmed" and smc.label_impact_grade == "low"
    assert smc.proposed_likelihood == 0.85 and smc.clamped_likelihood == 0.8 and smc.impact == 0.9
    assert smc.vuln_class == "security_misconfiguration"

    idor = by_cluster["broken_access_control"]
    assert idor.support == "no" and idor.label_outcome == "refuted" and idor.label_impact_grade is None


async def test_confusion_matrix_counts_support_vs_outcome(tmp_path):
    run_id = await build_fixture(tmp_path)
    exs = extract.examples_from_run(tmp_path, run_id)
    m = extract.support_outcome_matrix(exs)
    assert m[("yes", "confirmed")] == 1   # calibrated: strong support, lab confirmed
    assert m[("no", "refuted")] == 1      # calibrated: no support, lab refuted
    assert sum(m.values()) == 2
    assert ("no", "inconclusive") not in m  # inconclusive is never synthesized from a refuted label

    table = extract.format_matrix(m)
    assert table.isascii() and "confirmed" in table and "refuted" in table and "inconclusive" in table


async def test_examples_from_store_reads_every_run(tmp_path):
    await build_fixture(tmp_path)
    exs = extract.examples_from_store(tmp_path)  # reads targets -> runs -> reports, read-only
    assert len(exs) == 2
    assert {e.label_outcome for e in exs} == {"confirmed", "refuted"}
