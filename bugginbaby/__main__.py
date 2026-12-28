"""CLI.
  python -m bugginbaby govern <target>                                   exit 0 = LAB, 2 = REFUSE
  python -m bugginbaby ideate <target_url> --vuln-class X --persona Y    exit 0 = report, 1 = model failure, 2 = REFUSE
  python -m bugginbaby swarm <target_url> [--roster PATH]                exit 0 = all ok, 1 = partial/failed, 2 = REFUSE
  python -m bugginbaby confer <run_id>                                   exit 0 = ranked, 1 = weak/nothing, 2 = unknown run
  python -m bugginbaby attack <run_id>                                   exit 0 = confirmed, 1 = refuted/inconclusive/refused, 2 = unknown run
"""
import argparse
import asyncio
import os
import sys
import time
from pathlib import Path

from dotenv import load_dotenv

from bugginbaby import ideator
from bugginbaby.governor import Mode, govern

MAX_REQUESTS = 25  # approved recon budget per run
ATTACK_BUDGET = 60  # liveness/coverage: the shared attack-pair request budget passed to attack_ranked_plans,
                    # raising the lab_executor default (40) from the NON-protected caller so a thorough 7B
                    # driver can sweep all surfaces. A runaway cap, never the bar: a genuine confirm stops early.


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


# Liveness ceilings (NOT containment, NOT the bar): a single 7B-on-CPU complete() call can run up to its outer
# bound (2.2 x the role's timeout_s = ~1980s for the 900s 7B roles) with no stored-event progress between, so
# stall_window must EXCEED that -- else the watchdog reaches the stall branch mid-healthy-call and a ping that
# queues behind the busy 7B could falsely abort a slow-but-fine confer. 2100s > 1980s keeps a legit single call
# from ever tripping the stall check; only a genuine multi-call stall does. The ceiling is a 24h runaway
# backstop so a genuinely-progressing slow run ("as long as it needs") completes. The true-stall detector (no
# stored progress for the window AND backend unresponsive) is UNCHANGED; only the windows widen (safe direction).
async def _confer_watchdog(run_id, store, *, run_conference=None, ping=None,
                           stall_window: float = 2100.0, poll: float = 20.0, ceiling: float = 86400.0):
    """#13: run the Conference to COMPLETION while it makes forward progress; intervene ONLY on a genuine
    STALL. Progress = the run's stored event count grows. If no new event for `stall_window` seconds, ping the
    model backend: responsive -> slow, keep going; unresponsive (the wedge that cost hours mid-marathon) ->
    cancel, record a `confer_stalled` event, return (None, 'stalled'). `ceiling` is a last-resort backstop. A
    stall is a COVERAGE outcome (no terminal) -- the confirm bar is NEVER bypassed -- and a confer error still
    propagates (never masked as a stall). Lives in the runner, not conference.py; the bar stays frozen."""
    if run_conference is None:
        from bugginbaby import conference
        run_conference = conference.run_conference
    if ping is None:
        from bugginbaby import llm
        ping = llm.ping

    async def _abort(task, reason, window, cur):
        task.cancel()
        try:
            await task
        except asyncio.CancelledError:
            pass
        await store.event(run_id, "confer_stalled", "confer", reason=reason, window_s=window, events_at_stall=cur)

    task = asyncio.create_task(run_conference(run_id, store=store))
    start = last = time.monotonic()
    seen = len(await store.events(run_id))
    while True:
        done, _pending = await asyncio.wait({task}, timeout=poll)
        if task in done:
            return task.result(), "completed"            # re-raises a confer error (never masked as a stall)
        now = time.monotonic()
        cur = len(await store.events(run_id))
        if cur > seen:
            seen, last = cur, now                         # forward progress -> keep going, however slow
        elif now - last >= stall_window:
            if await asyncio.to_thread(ping):
                last = now                                # backend alive -> slow, not stalled
            else:
                await _abort(task, "model backend unresponsive", stall_window, cur)
                return None, "stalled"
        if now - start >= ceiling:
            await _abort(task, "absolute ceiling", ceiling, cur)
            return None, "stalled"


def _confer(args) -> int:
    from rich.console import Console

    from bugginbaby.llm import LLMError
    from bugginbaby.store import Store

    load_dotenv()
    console = Console()

    async def run():
        async with await Store.open(Path(os.environ.get("BUGGINBABY_DATA", "data"))) as store:
            if not await store.events(args.run_id):
                return None, "unknown"
            # #13: complete-while-progressing + stall watchdog (coverage gap on a wedge, never a bypassed bar)
            return await _confer_watchdog(args.run_id, store)

    try:
        result, status = asyncio.run(run())
    except LLMError as e:
        console.print(f"[red]model failure:[/red] {e}")
        return 1
    if status == "unknown":
        console.print(f"unknown run {args.run_id}")
        return 2
    if status == "stalled":
        console.print(f"[yellow]confer STALLED[/yellow] for run {args.run_id}: the model backend stopped "
                      "responding; no terminal reached, so the attack phase has no plan. Re-run `confer` once "
                      "the backend is healthy. (A stall is a coverage gap -- the confirm bar was never bypassed.)")
        return 1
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


def _attack(args) -> int:
    """Run the selected executor against a stored run's top-ranked plan. The executor is chosen by
    the governor's mode for the run's target (lab pair vs. field refusing stub) — never by anything
    a report said; all target traffic stays inside the executor's LabClient. Exit mirrors confer:
    0 confirmed, 1 refuted/inconclusive/refused (or nothing to attack), 2 unknown run."""
    from rich.console import Console

    from bugginbaby.conference import Plan, RankedItem
    from bugginbaby.executor import select_executor
    from bugginbaby.llm import LLMError
    from bugginbaby.store import Store

    load_dotenv()
    console = Console()

    async def run():
        async with await Store.open(Path(os.environ.get("BUGGINBABY_DATA", "data"))) as store:
            if not await store.events(args.run_id):
                return None
            # the Conference report (vuln_class is None) carries the ranked items + their plans
            confs = [r for r in await store.reports(args.run_id) if r.get("vuln_class") is None and "plans" in r]
            report = confs[-1] if confs else None
            if report is None or not report.get("ranked") or not report.get("plans"):
                return "noplan"
            ranked = [RankedItem.model_validate(d) for d in report["ranked"]]
            plans = {p["cluster_id"]: Plan.model_validate(p) for p in report["plans"]}
            if not any(i.cluster_id in plans for i in ranked):
                return "noplan"
            executor = select_executor(report.get("target") or "")
            # Task 3: work the ranked plan — attack the attack-worthy clusters in order within one shared
            # request budget, stopping at the first confirmed (not just the single hardest top finding).
            from bugginbaby.lab_executor import attack_ranked_plans
            return await attack_ranked_plans(args.run_id, ranked, plans, store=store, executor=executor,
                                             total_budget=ATTACK_BUDGET)

    try:
        result = asyncio.run(run())
    except LLMError as e:
        console.print(f"[red]model failure:[/red] {e}")
        return 1
    if result is None:
        console.print(f"unknown run {args.run_id}")
        return 2
    if result == "noplan":
        console.print(f"[yellow]nothing to attack[/yellow] for run {args.run_id}: no ranked plan in the Conference report")
        return 1
    colour = "green" if result.outcome == "confirmed" else "red"
    console.print(f"[bold {colour}]{result.outcome.upper()}[/bold {colour}]  {result.cluster_id}  "
                  f"(impact {result.impact_grade or '-'}, {result.requests} requests)")
    console.print(f"  signal: {result.success_signal}")
    console.print(f"  {result.reason}")
    return 0 if result.outcome == "confirmed" else 1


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
    at = sub.add_parser("attack", help="run the selected executor on a stored run's top-ranked plan")
    at.add_argument("run_id")
    args = parser.parse_args(argv)

    if args.command == "ideate":
        return _ideate(args)
    if args.command == "swarm":
        return _swarm(args)
    if args.command == "confer":
        return _confer(args)
    if args.command == "attack":
        return _attack(args)
    d = govern(args.target)
    print(f"{d.mode.value.upper():<7} {str(d.ip or '-'):<15} {d.reason}")
    if d.endpoint:
        print(f"{'':<7} {'':<15} dial: {d.endpoint}")
    return 0 if d.mode is Mode.LAB else 2


if __name__ == "__main__":
    sys.exit(main())
