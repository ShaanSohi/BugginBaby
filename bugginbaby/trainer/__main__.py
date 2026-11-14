"""Read-only calibration CLI: `python -m bugginbaby.trainer <cmd> <data_dir> [run_id]`.

Subcommands print numbers to the screen and change nothing — no calibration is applied, no judge/band/prompt is
edited, nothing is wired into a live decision, and nothing touches the network, LabClient, or the governor.

  extract  the support x lab-outcome confusion table
  report   the minimum-viable-trainer scorecard (ECE/Brier, the false-CONFIRMED guardrail, recall, inconclusive rate)
  funnel   the discovery funnel (hypotheses -> ranked -> executed -> confirmed) and where it drops off
"""
import argparse
import sys

from bugginbaby.trainer import calibrate, extract


def _load_examples(data_dir, run_id):
    return (extract.examples_from_run(data_dir, run_id) if run_id
            else extract.examples_from_store(data_dir))


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(
        prog="bugginbaby.trainer",
        description="read-only calibration tooling over persisted runs (measurement-only; edits no judge/band)")
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name, helptext in (("extract", "support x outcome confusion table"),
                           ("report", "the calibration scorecard"),
                           ("funnel", "the discovery funnel and its drop-offs")):
        p = sub.add_parser(name, help=helptext)
        p.add_argument("data_dir")
        p.add_argument("run_id", nargs="?", help="one run; omit to read the whole store")
    args = ap.parse_args(argv)

    if args.cmd == "funnel":
        fn = (calibrate.funnel_from_run(args.data_dir, args.run_id) if args.run_id
              else calibrate.funnel_from_store(args.data_dir))
        print(calibrate.format_funnel(fn))
        return 0
    examples = _load_examples(args.data_dir, args.run_id)
    if args.cmd == "extract":
        print(extract.format_matrix(extract.support_outcome_matrix(examples)))
    elif args.cmd == "report":
        print(calibrate.format_scorecard(calibrate.scorecard(examples)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
