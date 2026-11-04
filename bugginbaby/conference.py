"""The Conference (DESIGN §7, M4): a fresh deliberative panel reads one swarm run's ideator
reports and produces a ranked, planned shortlist.

Shape: cluster -> falsify -> (deliberate loop) -> plan -> weak-pile gate -> record. It reads
the store and calls the local model only; it opens NO network path (the structural allowlist
test enforces this) and never bypasses the governor/LabClient — it reasons over already-stored
findings and emits ranked PLANS; execution is M5.

The load-bearing safety invariant is in code, not prompts: `clamp_likelihood` maps the panel's
evidence-support verdict to a fixed likelihood band, so a falsified claim (support="no") is
floored below any amount of cross-persona agreement, and a rubber-stamped "yes" cannot clamp
high without citing real evidence (`cites_real_evidence`). The panel is 7B; prompts cannot be
trusted, so the floor lives where it can be proven. See the plan's Hardening + Step-1 notes.
"""
from pathlib import Path

import yaml
from pydantic import BaseModel, ConfigDict, Field

from bugginbaby.store import Store

CONFERENCE_YAML = Path(__file__).resolve().parent.parent / "config" / "conference.yaml"


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class ConferenceConfig(_Strict):
    prioritizers: int = Field(ge=2, le=3)
    consensus_top_n: int = Field(ge=1)
    consensus_repeat: int = Field(ge=2)
    round_cap: int = Field(ge=1)
    weak_pile_keep: int = Field(ge=1)
    weak_pile_min_score: float = Field(ge=0, le=1)


class Finding(_Strict):
    """One ideator report, normalized for the panel. `confidence` is carried for display/context
    only — it is NEVER an input to clustering or ranking (tested invariant)."""
    report_id: str
    agent: str
    vuln_class: str
    persona: str
    hypothesis: str
    reasoning: str
    confidence: float
    observed_evidence: list[str]
    affected_endpoints: list[str]


def load_conference_config(path: Path = CONFERENCE_YAML) -> ConferenceConfig:
    return ConferenceConfig.model_validate(yaml.safe_load(Path(path).read_text(encoding="utf-8")))  # ValueError


async def load_findings(store: Store, run_id: str) -> list[Finding]:
    """Read the run's stored reports into Findings. report_id = agent = "<vuln_class>.<persona>"
    (unique within a run). A run with no reports yields []."""
    out = []
    for r in await store.reports(run_id):
        agent = f"{r['vuln_class']}.{r['persona']}"
        out.append(Finding(report_id=agent, agent=agent, vuln_class=r["vuln_class"], persona=r["persona"],
                           hypothesis=r["hypothesis"], reasoning=r["reasoning"], confidence=float(r.get("confidence", 0.0)),
                           observed_evidence=list(r.get("observed_evidence") or []),
                           affected_endpoints=list(r.get("affected_endpoints") or [])))
    return out
