"""CLI.
  python -m bugginbaby govern <target>                                   exit 0 = LAB, 2 = REFUSE
  python -m bugginbaby ideate <target_url> --vuln-class X --persona Y    exit 0 = report, 1 = model failure, 2 = REFUSE
"""
import argparse
import os
import sys
from pathlib import Path

from dotenv import load_dotenv

from bugginbaby import ideator
from bugginbaby.governor import Mode, govern

MAX_REQUESTS = 25  # approved recon budget per run


def _budget(value: str) -> int:
    n = int(value)
    if not 1 <= n <= MAX_REQUESTS:
        raise argparse.ArgumentTypeError(f"must be 1..{MAX_REQUESTS}")
    return n


def _ideate(args) -> int:
    from rich.console import Console
    from rich.panel import Panel

    from bugginbaby.labclient import LabClient, Refused
    from bugginbaby.llm import LLMError
    from bugginbaby.store import Store

    load_dotenv()
    console = Console()
    store = Store(Path(os.environ.get("BUGGINBABY_DATA", "data")))
    try:
        with LabClient(args.target_url) as client:
            path = ideator.run_ideator(args.target_url, args.vuln_class, args.persona, store=store,
                                       client=client, max_requests=args.max_requests)
    except Refused as e:
        console.print(f"REFUSE  {e.reason}")
        return 2
    except LLMError as e:
        console.print(f"[red]model failure:[/red] {e}")
        return 1
    report = store.reports(path.parent.name)[-1]
    console.print(Panel(report["hypothesis"], title=f"hypothesis  (confidence {report['confidence']:.2f})"))
    console.print(Panel(report["reasoning"], title="reasoning"))
    console.print(Panel("\n".join(f"- {e}" for e in report["observed_evidence"]), title="observed evidence"))
    console.print(f"report: {path}")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="bugginbaby")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("govern", help="ask the governor how a target would be treated").add_argument("target")
    p = sub.add_parser("ideate", help="run one {vuln_class, persona} ideator against a lab target")
    p.add_argument("target_url")
    p.add_argument("--vuln-class", required=True)
    p.add_argument("--persona", required=True)
    p.add_argument("--max-requests", type=_budget, default=MAX_REQUESTS)
    args = parser.parse_args(argv)

    if args.command == "ideate":
        return _ideate(args)
    d = govern(args.target)
    print(f"{d.mode.value.upper():<7} {str(d.ip or '-'):<15} {d.reason}")
    if d.endpoint:
        print(f"{'':<7} {'':<15} dial: {d.endpoint}")
    return 0 if d.mode is Mode.LAB else 2


if __name__ == "__main__":
    sys.exit(main())
