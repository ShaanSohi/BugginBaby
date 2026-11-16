"""Calibration metrics over the deliberately-MISCALIBRATED fixture (TRAINER_PLAN §5; firehose §56/§50/§77/§117).

These are pure reads over a synthetic labeled set whose judges are KNOWN to be off, so the metrics have
exact, hand-checkable values. All measurement-only: no calibration is applied, no judge/band is edited,
nothing touches the network, LabClient, or the governor.
"""
import pytest

from bugginbaby.trainer import extract, calibrate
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


# --- §64/§65 the conclusive-join + Wilson score interval -------------------------------

def test_wilson_score_interval():
    """Wilson interval: brackets the point estimate, stays within [0,1], and n=0 means 'no information'."""
    lo, hi = calibrate.wilson(2, 5)
    assert lo == pytest.approx(0.1176, abs=1e-3) and hi == pytest.approx(0.7693, abs=1e-3)
    assert lo <= 2 / 5 <= hi
    assert calibrate.wilson(0, 0) == (0.0, 1.0)         # no data -> the whole interval
    lo5, hi5 = calibrate.wilson(5, 10)
    assert lo5 == pytest.approx(1 - hi5, abs=1e-9)       # symmetric around 0.5 at k/n = 0.5
    assert 0.0 <= calibrate.wilson(1, 3)[0] and calibrate.wilson(3, 3)[1] <= 1.0


def test_wilson_clamps_out_of_range_k():
    """Audit nit: an out-of-range count must clamp into [0, n], not crash the sqrt (k>n made the radicand
    negative -> a complex result -> TypeError). n==0 still means 'no information'."""
    assert calibrate.wilson(3, 2) == calibrate.wilson(2, 2)   # k>n clamped to n
    assert calibrate.wilson(-1, 5) == calibrate.wilson(0, 5)  # k<0 clamped to 0
    assert calibrate.wilson(0, 0) == (0.0, 1.0)               # n==0 unchanged
    assert calibrate.wilson(2, -3) == (0.0, 1.0)              # n<0 is 'no information', not a crash
    lo, hi = calibrate.wilson(3, 2)
    assert 0.0 <= lo <= hi <= 1.0                             # a valid interval, no exception


async def test_conclusive_join_excludes_inconclusive(tmp_path):
    """Only confirmed/refuted carry the support/likelihood signal; inconclusive is never a conclusive label."""
    run_id = await build_miscalibrated_fixture(tmp_path)
    exs = extract.examples_from_run(tmp_path, run_id)
    conc = calibrate.conclusive(exs)
    assert len(conc) == 12 and len(exs) == 16                     # 4 inconclusive excluded
    assert all(e.label_outcome in ("confirmed", "refuted") for e in conc)


# --- §50/§34 per-band calibration -----------------------------------------------------

async def test_per_band_calibration_numbers(tmp_path):
    run_id = await build_miscalibrated_fixture(tmp_path)
    exs = extract.examples_from_run(tmp_path, run_id)
    bands = calibrate.per_band_calibration(exs)
    assert list(bands) == ["no", "partial", "yes"]                # always the three, in order

    y = bands["yes"]
    assert (y["n"], y["n_conclusive"], y["n_confirmed"], y["n_refuted"], y["n_inconclusive"]) == (6, 5, 2, 3, 1)
    assert y["confirmation_rate"] == pytest.approx(0.40)
    assert y["false_rate"] == pytest.approx(0.60)                 # judged-yes the lab refuted
    assert y["mean_likelihood"] == pytest.approx(0.816)           # judge said ~0.82, reality 0.40
    assert y["wilson_lo"] <= y["confirmation_rate"] <= y["wilson_hi"]

    assert bands["no"]["confirmation_rate"] == pytest.approx(0.25)    # over-skeptic: judged-no yet 1/4 confirmed
    assert bands["no"]["false_rate"] == pytest.approx(0.75)
    assert bands["partial"]["confirmation_rate"] == pytest.approx(2 / 3)


async def test_yes_band_false_rate_is_the_headline(tmp_path):
    run_id = await build_miscalibrated_fixture(tmp_path)
    exs = extract.examples_from_run(tmp_path, run_id)
    assert calibrate.yes_band_false_rate(exs) == pytest.approx(0.60)


def test_per_band_tolerates_missing_and_unknown_support():
    """§64/§65 robustness: unknown/None support and empty bands never raise; the three bands still report."""
    exs = [
        extract.LabeledExample("c1", "x", None, None, 0.2, None, "confirmed", "low"),   # support None, no likelihood
        extract.LabeledExample("c2", "x", "weird", 0.5, 0.5, 0.5, "refuted", None),     # unknown support band
    ]
    bands = calibrate.per_band_calibration(exs)
    assert list(bands) == ["no", "partial", "yes"]
    assert all(bands[b]["n"] == 0 for b in bands)                 # unknown supports fall in no band
    assert bands["yes"]["confirmation_rate"] is None             # empty band -> None, not a crash


# --- §77 the minimum-viable-trainer scorecard -----------------------------------------

async def test_scorecard_numbers(tmp_path):
    run_id = await build_miscalibrated_fixture(tmp_path)
    exs = extract.examples_from_run(tmp_path, run_id)
    sc = calibrate.scorecard(exs)
    assert sc["n_examples"] == 16 and sc["n_conclusive"] == 12
    assert sc["false_confirmed_rate"] == pytest.approx(0.60)      # the guardrail
    assert sc["confirmed_recall"] == pytest.approx(0.40)          # lab-confirmed that the judge rated yes
    assert sc["inconclusive_rate"] == pytest.approx(0.25)
    assert sc["ece"] == pytest.approx(0.2767, abs=1e-3)
    assert sc["brier"] == pytest.approx(0.2932, abs=1e-3)
    assert sc["per_band"]["yes"]["brier"] == pytest.approx(0.40788, abs=1e-3)
    assert sc["per_band"]["yes"]["calibration_gap"] == pytest.approx(0.416, abs=1e-3)
    assert "adjudication" in sc["caveat"]                         # §131 inherited uncertainty


async def test_format_scorecard_is_terminal_safe_and_shows_guardrail_and_caveat(tmp_path):
    run_id = await build_miscalibrated_fixture(tmp_path)
    sc = calibrate.scorecard(extract.examples_from_run(tmp_path, run_id))
    text = calibrate.format_scorecard(sc)
    assert text.isascii()                                        # cp1252-safe console
    low = text.lower()
    assert "false-confirmed" in low and "guardrail" in low
    assert "recall" in low and "inconclusive" in low
    assert "ece" in low and "brier" in low
    assert "adjudication" in text                                # the caveat printed on its face
    assert "0.60" in text                                        # the headline false-confirmed rate


async def test_report_cli_runs_and_prints_the_scorecard(tmp_path, capsys):
    run_id = await build_miscalibrated_fixture(tmp_path)
    from bugginbaby.trainer import __main__ as cli
    assert cli.main(["report", str(tmp_path), run_id]) == 0
    out = capsys.readouterr().out
    assert "false-CONFIRMED" in out and "adjudication" in out


# --- §117 the discovery funnel --------------------------------------------------------

async def test_funnel_counts_and_dropoffs(tmp_path):
    run_id = await build_miscalibrated_fixture(tmp_path)
    fn = calibrate.funnel_from_run(tmp_path, run_id)
    assert (fn["hypotheses"], fn["ranked"], fn["executed"], fn["confirmed"]) == (20, 18, 16, 5)
    assert fn["refuted"] == 7 and fn["inconclusive"] == 4
    assert fn["drops"]["hypotheses->ranked"] == 2        # dropped at the Conference
    assert fn["drops"]["ranked->executed"] == 2          # ranked but never attacked
    assert fn["drops"]["executed->confirmed"] == 11      # the big drop: refuted + inconclusive


async def test_funnel_over_store_aggregates(tmp_path):
    await build_miscalibrated_fixture(tmp_path)
    fn = calibrate.funnel_from_store(tmp_path)            # whole store (one run here)
    assert fn["hypotheses"] == 20 and fn["confirmed"] == 5


async def test_format_funnel_terminal_safe_and_labeled(tmp_path):
    run_id = await build_miscalibrated_fixture(tmp_path)
    text = calibrate.format_funnel(calibrate.funnel_from_run(tmp_path, run_id))
    assert text.isascii()
    low = text.lower()
    assert all(w in low for w in ("hypotheses", "ranked", "executed", "confirmed"))
    assert "adjudication" in text                        # confirmed is the lab's call, same caveat


async def test_funnel_cli(tmp_path, capsys):
    run_id = await build_miscalibrated_fixture(tmp_path)
    from bugginbaby.trainer import __main__ as cli
    assert cli.main(["funnel", str(tmp_path), run_id]) == 0
    assert "hypotheses" in capsys.readouterr().out.lower()


def test_funnel_drops_never_go_negative():
    """Audit nit: a store with an off-roster attack (more executed than ranked) must not print a negative
    drop-off. Each stage drop clamps at 0 so the funnel reads as a monotonic narrowing."""
    reports = [
        {"agent": "v1.p", "vuln_class": "v1", "hypothesis": "h"},                  # 1 hypothesis (finding)
        {"agent": "conference.x", "model": "conference", "ranked": []},            # 0 ranked
        {"agent": "attack.a", "model": "attack", "outcome": "confirmed", "vuln_class": "a"},
        {"agent": "attack.b", "model": "attack", "outcome": "refuted", "vuln_class": "b"},  # 2 executed > 0 ranked
    ]
    fn = calibrate.funnel_from_reports(reports)
    assert (fn["hypotheses"], fn["ranked"], fn["executed"], fn["confirmed"]) == (1, 0, 2, 1)
    assert fn["drops"]["ranked->executed"] == 0        # clamped, not -2
    assert all(v >= 0 for v in fn["drops"].values())   # no negative drop anywhere


async def test_scorecard_exposes_band_ece_bins(tmp_path):
    """N3: the ECE here is support-band-binned (not literature confidence-binned). The scorecard labels the
    method and exposes the bins, and ECE equals the weighted sum of |mean_pred - confirmation_rate| over them."""
    exs = extract.examples_from_run(tmp_path, await build_miscalibrated_fixture(tmp_path))
    sc = calibrate.scorecard(exs)
    assert sc["ece_method"] == "band-binned"
    bins = sc["ece_bins"]
    assert {b["band"] for b in bins} <= {"no", "partial", "yes"} and bins
    recomputed = sum(b["weight"] * abs(b["mean_pred"] - b["confirmation_rate"]) for b in bins)
    assert recomputed == pytest.approx(sc["ece"])
