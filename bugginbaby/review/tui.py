"""The live TUI cockpit - v1 stub (DESIGN §10: secondary / best-effort).

A read-only terminal review of a persisted run, reusing the same data + view layer as the web
dashboard. It prints a run's overview, verdicts, the ranked findings and a compact phase timeline.
Read-only: it never triggers a run, attacks, or mutates data, and opens no network. The full live
cockpit (subscribing to an in-flight event stream) is future work; this stub reviews completed runs.

Usage:  python -m bugginbaby.review.tui <data_dir> [run_id]
        (no run_id -> lists the runs)
"""
import argparse
import sys

from rich.console import Console
from rich.panel import Panel

from bugginbaby.review.data import ReviewData
from bugginbaby.review import views

_SUP = {"yes": "green", "partial": "yellow", "no": "red"}
_OUT = {"confirmed": "green", "refuted": "red", "inconclusive": "yellow"}


def _c(text, color):
    return f"[{color}]{text}[/{color}]" if color else str(text)


def render_run(rd: ReviewData, run_id: str) -> str:
    """The run summary as rich markup (returned so it is testable without a terminal)."""
    run = rd.run(run_id)
    if not run:
        return f"[red]no such run: {run_id}[/red]"
    events, reports = rd.events(run_id), rd.reports(run_id)
    ov = views.run_overview(run, events, reports)
    v = ov["verdicts"]
    lines = [
        f"[bold]{ov['target']}[/bold]   [dim]{run_id}[/dim]",
        f"status {ov['status']}   {ov['counts']['findings']} findings | {ov['counts']['clusters']} clusters | "
        f"{ov['counts']['attacks']} attacks",
        f"{_c(str(v['confirmed']) + ' confirmed', 'green')}   {_c(str(v['refuted']) + ' refuted', 'red')}   "
        f"{_c(str(v['inconclusive']) + ' inconclusive', 'yellow')}",
        "",
        "[bold]findings[/bold]  [dim](likelihood x impact -> score | support | verdict)[/dim]",
    ]
    for c in views.findings_board(reports)["clusters"]:
        # pad the VISIBLE text to the column width BEFORE colorizing: markup tags have length,
        # so a `{markup:<N}` would count the invisible tags and misalign the column.
        sup = _c(f"{c.get('support') or '-':<9}", _SUP.get(c.get("support"), ""))
        out = _c(c.get("outcome") or "not executed", _OUT.get(c.get("outcome"), "dim"))
        grade = f" | {c['impact_grade']}" if c.get("impact_grade") else ""
        lines.append(f"  {c['score']:.2f}  {c['cluster_id']:<28} {sup} {out}{grade}")
    an = views.analysis(events, reports)
    ph = an["phases"]
    lines += ["", f"[bold]timeline[/bold]  recon {ph['recon']} | conference {ph['conference']} | attack {ph['attack']}"
              f"   [dim]{an['requests']['count']} target requests, {an['llm']['calls']} model calls[/dim]"]
    return "\n".join(lines)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="bugginbaby.review.tui", description="read-only terminal review of a run")
    ap.add_argument("data_dir")
    ap.add_argument("run_id", nargs="?")
    args = ap.parse_args(argv)
    console = Console()
    with ReviewData(args.data_dir) as rd:
        if not args.run_id:
            console.print(Panel.fit("[bold]BugginBaby - review[/bold]   [dim]read-only cockpit (v1 stub)[/dim]"))
            for t in rd.targets():
                console.print(f"\n[bold]{t['target']}[/bold]  [dim]{t['runs']} run(s)[/dim]")
                for r in rd.runs(t["target"]):
                    console.print(f"  {r['run_id']}  [dim]{r.get('status') or 'running'} | {r.get('started_at')}[/dim]")
            console.print("\n[dim]pass a run_id to review it.[/dim]")
            return 0
        console.print(Panel(render_run(rd, args.run_id), title="run review", border_style="cyan"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
