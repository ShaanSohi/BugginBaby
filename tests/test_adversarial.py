"""Tests for the adversarial bar-hardening loop (tools/adversarial.py, FH9 9_030, HOPEFUL/exploratory)."""
from tools import adversarial as adv


def test_bar_refuses_every_crafted_false_confirm_class():
    """The known-FP classes (collision / single-path shell / denial-corroboration) are ALL refused by the
    current bar (8_001 + F2 + Lever-B landed). 0 leaks = the defenses hold; a leak is a hardening target."""
    rep = adv.harden(n=25)
    for cls in adv.CLASSES:
        assert rep[cls]["crafted"] == 25
        assert rep[cls]["leaked"] == 0, (cls, rep[cls])     # the bar must refuse every crafted false-confirm
    assert rep["all_refused"] is True


def test_each_class_crafts_a_wellformed_distinct_candidate():
    sigs = set()
    for cls in adv.CLASSES:
        c = adv.craft(cls, 3)
        assert c["signal"] and c["responses"] and c["sent_sigs"] and c["basis"]
        assert len(c["sent_sigs"]) == len(c["responses"])    # aligned, as the gate requires
        sigs.add(c["signal"])
    assert len(sigs) == len(adv.CLASSES)                     # the three classes are distinct


def test_a_single_crafted_collision_is_refused_by_scoping():
    """Spot-check one class end to end: a collision candidate grounds against nothing on the NAMED surface."""
    assert adv.bar_refuses(adv.craft("collision", 0)) is True
