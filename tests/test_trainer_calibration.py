"""Calibration metrics over the deliberately-MISCALIBRATED fixture (TRAINER_PLAN §5; firehose §56/§50/§77/§117).

These are pure reads over a synthetic labeled set whose judges are KNOWN to be off, so the metrics have
exact, hand-checkable values. All measurement-only: no calibration is applied, no judge/band is edited,
nothing touches the network, LabClient, or the governor.
"""
import pytest

from bugginbaby.trainer import extract
from tests.calibration_fixture import build_miscalibrated_fixture

pytestmark = pytest.mark.anyio


async def test_miscalibrated_fixture_has_known_off_diagonal_mass(tmp_path):
    """§56: the fixture must actually exercise calibration error — judged-yes the lab refuted (over-confidence),
    judged-no the lab confirmed (over-skepticism), and a spread of inconclusives kept as their own class."""
    run_id = await build_miscalibrated_fixture(tmp_path)
    exs = extract.examples_from_run(tmp_path, run_id)
    m = extract.support_outcome_matrix(exs)
    assert sum(m.values()) == 16                       # ranked AND executed; 2 ranked-only carry no label
    assert m[("yes", "refuted")] == 3                  # the dangerous quadrant, deliberately heavy
    assert m[("no", "confirmed")] == 1                 # over-skepticism: judged-no, lab confirmed
    assert m[("yes", "inconclusive")] == 1 and m[("no", "inconclusive")] == 1
    assert m[("partial", "inconclusive")] == 2         # inconclusive spread, never folded into refuted
    assert m[("yes", "confirmed")] == 2 and m[("no", "refuted")] == 3   # calibrated corners still present
