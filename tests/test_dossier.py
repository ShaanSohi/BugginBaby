"""Tests for the bright-line evidence-dossier scan (tools/dossier.py, FH9 9_010)."""
from tools import dossier


def test_scan_classifies_confirms_and_computes_tp_loss_ceilings():
    """The empirical core of a dossier: every stored CONFIRMED verdict by its bar path, so a candidate's
    TP-loss ceiling is explicit (what made Lever-B's 0-TP-loss provable: 0 corroborated=True confirms)."""
    payloads = [
        '{"corroborated": null, "impact_grade": "high"}',       # grounding-path
        '{"corroborated": null, "impact_grade": "critical"}',   # grounding-path
        '{"corroborated": true, "impact_grade": "medium"}',     # corroboration-path
        '{"corroborated": false, "impact_grade": "low"}',       # contradicted (adjudicate downgrades)
    ]
    scan = dossier.scan(payloads)
    assert scan["total_confirmed"] == 4
    assert scan["by_corroboration"] == {"corroborated": 1, "uncorroborated": 2, "contradicted": 1}
    # a corroboration-scoping candidate (Lever-B class, demotes True->None) can flip at most the corroborated ones
    assert scan["ceilings"]["corroboration-scoping"] == 1
    # a grounding-tightening candidate (8_001 / F2 class) can flip at most the uncorroborated ones
    assert scan["ceilings"]["grounding-tightening"] == 2


def test_scan_zero_corroborated_is_a_zero_tp_loss_forward_safeguard():
    """The Lever-B shape: no corroborated=True confirm in the corpus -> a corroboration-scoping candidate
    is a forward safeguard with a 0-TP-loss ceiling."""
    payloads = ['{"corroborated": null}', '{"corroborated": null}']
    scan = dossier.scan(payloads)
    assert scan["ceilings"]["corroboration-scoping"] == 0
    assert scan["forward_safeguard_classes"] == ["corroboration-scoping"]
