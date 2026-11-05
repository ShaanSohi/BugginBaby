"""CLI.
  python -m bugginbaby govern <target>                                   exit 0 = LAB, 2 = REFUSE
  python -m bugginbaby ideate <target_url> --vuln-class X --persona Y    exit 0 = report, 1 = model failure, 2 = REFUSE
  python -m bugginbaby swarm <target_url> [--roster PATH]                exit 0 = all ok, 1 = partial/failed, 2 = REFUSE
  python -m bugginbaby confer <run_id>                                   exit 0 = ranked, 1 = weak/nothing, 2 = unknown run
"""
import argparse
import asyncio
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

    from bugginbaby.labclient import Refused
    from bugginbaby.llm import LLMError
    from bugginbaby.store import Store

    load_dotenv()
    console = Console()

    async def run():
        async with await Store.open(Path(os.environ.get("BUGGINBABY_DATA", "data"))) as store:
            path = await ideator.run_ideator(args.target_url, args.vuln_class, args.persona, store=store,
                                             max_requests=args.max_requests)
            return path, (await store.reports(path.parent.name))[-1]

    try:
        path, report = asyncio.run(run())
    except Refused as e:
        console.print(f"REFUSE  {e.reason}")
        return 2
    except LLMError as e:
        console.print(f"[red]model failure:[/red] {e}")
        return 1
    console.print(Panel(report["hypothesis"], title=f"hypothesis  (confidence {report['confidence']:.2f})"))
    console.print(Panel(report["reasoning"], title="reasoning"))
    console.print(Panel("\n".join(f"- {e}" for e in report["observed_evidence"]), title="observed evidence"))
    console.print(f"report: {path}")
    return 0


def _swarm(args) -> int:
    from rich.console import Console

    from bugginbaby.labclient import Refused
    from bugginbaby.pool import load_pool_config
    from bugginbaby.store import Store

    load_dotenv()
    console = Console()
    roster = ideator.load_roster(args.roster) if args.roster else ideator.load_roster()
    pool_cfg = load_pool_config()
    last = {"action": None}

    def observer(kind: str, agent: str, payload: dict) -> None:
        if kind == "agent_started":
            console.print(f"[green]start[/green]  {agent}  (running {payload['running']}/{payload['target']})")
        elif kind == "agent_finished":
            colour = "green" if payload["status"] == "ok" else "red"
            console.print(f"[{colour}]done[/{colour}]   {agent}  {payload['status']}")
        elif kind == "controller_tick" and payload["action"] != last["action"]:
            last["action"] = payload["action"]
            console.print(f"[dim]pool[/dim]   {payload['reason']}")

    async def run():
        async with await Store.open(Path(os.environ.get("BUGGINBABY_DATA", "data"))) as store:
            return await ideator.run_swarm(args.target_url, roster, store=store, pool_cfg=pool_cfg,
                                           max_requests=args.max_requests, observer=observer)

    try:
        summary = asyncio.run(run())
    except Refused as e:
        console.print(f"REFUSE  {e.reason}")
        return 2
    console.print(f"\n[bold]{summary['status']}[/bold]: {summary['agents']}  "
                  f"max concurrent {summary['max_concurrent']}, {summary['requests']} requests, "
                  f"{summary['wall_s']}s; mean model {summary['mean_llm_s']}s, "
                  f"queue ratio {summary['mean_queue_ratio']}, {summary['tokens_per_s']} tok/s")
    console.print(f"run: {summary['run_id']}")
    return 0 if summary["status"] == "ok" else 1


def _confer(args) -> int:
    from rich.console import Console

    from bugginbaby import conference
    from bugginbaby.store import Store

    load_dotenv()
    console = Console()

    async def run():
        async with await Store.open(Path(os.environ.get("BUGGINBABY_DATA", "data"))) as store:
            if not await store.events(args.run_id):
                return None
            return await conference.run_conference(args.run_id, store=store)

    result = asyncio.run(run())
    if result is None:
        console.print(f"unknown run {args.run_id}")
        return 2
    console.print(f"[bold]{result.how}[/bold]  (weak={result.weak})")
    for i in result.ranked:
        console.print(f"  {i.cluster_id}  support={i.judgment.support}  score={i.score:.2f}  "
                      f"(likelihood {i.likelihood:.2f} x impact {i.impact:.2f})")
    for p in result.plans:
        console.print(f"  plan {p.cluster_id}: {p.title}  [{p.attack_pair_structure}]")
    if result.weak:
        console.print("[yellow]WEAK PILE — FLAG:[/yellow] nothing cleared the evidence bar. "
                      "Review the ranked judgments and approve DEEPEN to re-task ideators; nothing pivots without you.")
        return 1
    return 0 if result.ranked else 1


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="bugginbaby")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("govern", help="ask the governor how a target would be treated").add_argument("target")
    p = sub.add_parser("ideate", help="run one {vuln_class, persona} ideator against a lab target")
    p.add_argument("target_url")
    p.add_argument("--vuln-class", required=True)
    p.add_argument("--persona", required=True)
    p.add_argument("--max-requests", type=_budget, default=MAX_REQUESTS)
    sw = sub.add_parser("swarm", help="run a roster of ideators against a lab target through the adaptive pool")
    sw.add_argument("target_url")
    sw.add_argument("--roster", type=Path, default=None, help="roster YAML (default: config/roster.yaml)")
    sw.add_argument("--max-requests", type=_budget, default=MAX_REQUESTS)
    cf = sub.add_parser("confer", help="run the Conference over a stored swarm run's findings")
    cf.add_argument("run_id")
    args = parser.parse_args(argv)

    if args.command == "ideate":
        return _ideate(args)
    if args.command == "swarm":
        return _swarm(args)
    if args.command == "confer":
        return _confer(args)
    d = govern(args.target)
    print(f"{d.mode.value.upper():<7} {str(d.ip or '-'):<15} {d.reason}")
    if d.endpoint:
        print(f"{'':<7} {'':<15} dial: {d.endpoint}")
    return 0 if d.mode is Mode.LAB else 2


if __name__ == "__main__":
    sys.exit(main())
