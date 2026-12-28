"""Role -> model lookup: the config half of the model-backend swap seam (DESIGN §3).

Agents ask model_for(role); no agent code names a model. The provider interface
that consumes a ModelSpec arrives with the first agent (milestone 2).
"""
from pathlib import Path
from typing import Any, Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field

ROLES = ("ideator", "clusterer", "prioritizer", "planner", "lead", "attack_pair", "attack_reviewer")
MODELS_YAML = Path(__file__).resolve().parent.parent / "config" / "models.yaml"


class ModelSpec(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    backend: Literal["ollama"]  # widen only when a new backend adapter exists
    model: str = Field(min_length=1)
    params: dict[str, Any] = {}
    timeout_s: float | None = None  # per-role backend-call budget (s); None -> OLLAMA_CALL_TIMEOUT env (default 90).
                                    # A 7B role on CPU (num_gpu:0) needs minutes; a 3B role keeps the short default.


def model_for(role: str, path: Path = MODELS_YAML) -> ModelSpec:
    entries = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    return ModelSpec.model_validate(entries[role])  # KeyError / ValidationError (a ValueError)
