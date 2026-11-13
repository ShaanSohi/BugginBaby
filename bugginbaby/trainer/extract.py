"""Read-only extraction of labeled calibration examples from persisted runs.

The cheapest, highest-signal first step of the calibration trainer (docs/TRAINER_PLAN.md §2;
NIGHT_FIREHOSE §AC / §E1): the sealed lab gives *real* labels, so joining each Conference-ranked
cluster to its attack outcome yields ground truth, not a model's opinion. From those labels, the
(support verdict x lab outcome) confusion table shows — before any calibration is built — exactly
where the judges are over- or under-confident.

Pure read. It reuses the existing ReviewData layer (sqlite3 mode=ro), so it needs no new network
allowlist entry, and it imports no LabClient / governor and performs no write and no network call.
`inconclusive` is kept as its own class and is NEVER folded into `refuted` (the lab couldn't decide
is not the lab deciding "not real").
"""
import argparse
import sys
from collections import Counter
from dataclasses import dataclass

from bugginbaby.review.data import ReviewData
from bugginbaby.review import views


@dataclass(frozen=True)
class LabeledExample:
    cluster_id: str
    vuln_class: str
    support: str | None          # the Conference's evidence-support verdict: yes / partial / no
    proposed_likelihood: float | None   # pre-clamp judge likelihood
    clamped_likelihood: float | None    # post-clamp (banded) likelihood
    impact: float | None
    label_outcome: str           # the lab's ground truth: confirmed / refuted / inconclusive
    label_impact_grade: str | None


def examples_from_reports(reports: list[dict]) -> list[LabeledExample]:
    """One labeled example per cluster that was BOTH ranked by the Conference AND executed by the
    attack pair, joined on cluster_id. A cluster that was ranked but never attacked has no
    ground-truth label and is skipped (it is not evidence either way)."""
    _findings, conf, attacks = views.split_reports(reports)
    attack_by_cluster = {a.get("agent", "").split("attack.", 1)[-1]: a for a in attacks}
    out = []
    for it in (conf or {}).get("ranked", []):
        cid = it.get("cluster_id")
        a = attack_by_cluster.get(cid)
        if not a:
            continue  # ranked but not executed -> no label
        j = it.get("judgment", {})
        out.append(LabeledExample(
            cluster_id=cid,
            vuln_class=a.get("vuln_class") or cid,
            support=j.get("support"),
            proposed_likelihood=it.get("proposed_likelihood"),
            clamped_likelihood=it.get("likelihood"),
            impact=it.get("impact"),
            label_outcome=a.get("outcome"),
            label_impact_grade=a.get("impact_grade"),
        ))
    return out


def examples_from_run(data_dir, run_id: str) -> list[LabeledExample]:
    """Read one run's reports through the read-only ReviewData layer and extract its examples."""
    with ReviewData(data_dir) as rd:
        return examples_from_reports(rd.reports(run_id))


def examples_from_store(data_dir) -> list[LabeledExample]:
    """Every labeled example across every run in the store (read-only)."""
    out: list[LabeledExample] = []
    with ReviewData(data_dir) as rd:
        for t in rd.targets():
            for r in rd.runs(t["target"]):
                out.extend(examples_from_reports(rd.reports(r["run_id"])))
    return out


_SUPPORTS = ("yes", "partial", "no")
_OUTCOMES = ("confirmed", "refuted", "inconclusive")


def support_outcome_matrix(examples) -> Counter:
    """The (support verdict x lab outcome) confusion table — the judges' honesty at a glance.
    `yes->refuted` is over-confidence (the dangerous quadrant); `no->confirmed` is over-skepticism;
    the diagonal is calibrated. `inconclusive` stays its own column, never merged into `refuted`."""
    return Counter((e.support, e.label_outcome) for e in examples)


def format_matrix(matrix) -> str:
    """Render the confusion table as plain ASCII (terminal-safe; no chars that break a cp1252 console)."""
    present_s = {s for (s, _o) in matrix}
    present_o = {o for (_s, o) in matrix}
    supports = [s for s in _SUPPORTS if s in present_s] + sorted((s for s in present_s if s not in _SUPPORTS), key=str)
    outcomes = list(_OUTCOMES) + sorted((o for o in present_o if o not in _OUTCOMES), key=str)
    header = f"{'support / outcome':<18}|" + "".join(f"{str(o):>13}" for o in outcomes)
    lines = [header, "-" * len(header)]
    for s in supports:
        lines.append(f"{str(s):<18}|" + "".join(f"{matrix.get((s, o), 0):>13}" for o in outcomes))
    lines.append(f"(total labeled examples: {sum(matrix.values())})")
    return "\n".join(lines)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(
        prog="bugginbaby.trainer.extract",
        description="read-only: print the support x lab-outcome confusion table over a run or a whole store")
    ap.add_argument("data_dir")
    ap.add_argument("run_id", nargs="?", help="one run; omit to tabulate the whole store")
    args = ap.parse_args(argv)
    examples = (examples_from_run(args.data_dir, args.run_id) if args.run_id
                else examples_from_store(args.data_dir))
    print(format_matrix(support_outcome_matrix(examples)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
