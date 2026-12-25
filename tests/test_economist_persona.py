"""Tests for the economist persona (config/matrix.yaml, FH1 H/AZ, HOPEFUL/exploratory)."""
from bugginbaby.ideator import load_matrix, system_prompt


def test_economist_persona_loads_and_is_wellformed():
    personas = load_matrix()["personas"]
    assert "economist" in personas
    econ = personas["economist"]
    assert econ["name"] == "Economist" and econ["brief"].strip()
    # a distinct mindset, not a rephrase of follow_the_money (whole-system incentives vs a single transaction)
    assert econ["brief"] != personas["follow_the_money"]["brief"]
    assert "incentive" in econ["brief"].lower() or "arbitrag" in econ["brief"].lower()


def test_economist_persona_injects_into_the_ideator_prompt():
    m = load_matrix()
    prompt = system_prompt(m["vuln_classes"]["business_logic"], m["personas"]["economist"])
    assert "incentive" in prompt.lower()                    # the persona brief reaches the ideator verbatim
