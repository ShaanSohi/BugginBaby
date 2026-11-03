from pathlib import Path

import pytest
import yaml

from bugginbaby.models import ROLES, ModelSpec, model_for

REPO = Path(__file__).resolve().parent.parent
MODELS_YAML = REPO / "config" / "models.yaml"


@pytest.mark.parametrize("role", ROLES)
def test_every_role_configured(role):
    spec = model_for(role)
    assert isinstance(spec, ModelSpec)
    assert spec.backend == "ollama"
    assert spec.model


def test_unknown_role_raises():
    with pytest.raises(KeyError):
        model_for("not_a_role")


@pytest.mark.parametrize("entry", [
    {"backend": "openai", "model": "x"},   # backend without an adapter
    {"backend": "ollama"},                  # missing model
    {"backend": "ollama", "model": ""},     # empty model
    {"backend": "ollama", "model": "x", "surprise": 1},  # unknown key (typo guard)
])
def test_bad_entry_rejected(tmp_path, entry):
    path = tmp_path / "models.yaml"
    path.write_text(yaml.safe_dump({"ideator": entry}))
    with pytest.raises(ValueError):
        model_for("ideator", path)


def test_no_model_literals_in_code():
    """DESIGN §3: no agent code may hardcode a model name — config/models.yaml is the only place."""
    names = {e["model"] for e in yaml.safe_load(MODELS_YAML.read_text()).values()}
    offenders = [
        f"{p.relative_to(REPO)}: {n}"
        for p in (REPO / "bugginbaby").rglob("*.py")
        for n in names
        if n in p.read_text(encoding="utf-8")
    ]
    assert not offenders, offenders
