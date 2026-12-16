"""Command line for the cross-network scheduler."""

from __future__ import annotations

from importlib.metadata import version
from pathlib import Path
from typing import NoReturn

import typer
from gsda.errors import GsdaError

from gss.assumptions import BACKLOG_TARGET_FRACTION, LATENCY_SLACK_FRACTION, assumption_lines
from gss.catalog import load_catalog
from gss.formatutil import gb, hours, minutes_label, money, percent
from gss.models import PlanScore, Report
from gss.optimize import build_report
from gss.page import render_page

app = typer.Typer(
    add_completion=False,
    no_args_is_help=True,
    help="Compare ground station networks and recommend a cost-effective week.",
)


def _version(value: bool) -> None:
    if value:
        typer.echo(version("gss"))
        raise typer.Exit


@app.callback()
def main(
    version_flag: bool = typer.Option(
        False,
        "--version",
        callback=_version,
        is_eager=True,
        help="Print the package version and exit.",
    ),
) -> None:
    """Compare ground station networks and recommend a cost-effective week."""


@app.command("summary")
def summary_command(
    source: Path | None = typer.Argument(
        None,
        help="Canonical timeline JSON. Defaults to the vendored Helios week.",
    ),
    collect_duty: float = typer.Option(
        1.0,
        "--collect-duty",
        help="Fraction of the 360 s imaging collect. 1 is the Helios week.",
    ),
    max_latency_hours: float | None = typer.Option(
        None,
        "--max-latency-hours",
        help="Latency budget in hours. Replaces the slack. Not an extra guard.",
    ),
    backlog_target: float = typer.Option(
        BACKLOG_TARGET_FRACTION,
        "--backlog-target",
        help="Recorder fill the week may end at, as a fraction of capacity.",
    ),
    latency_slack: float = typer.Option(
        LATENCY_SLACK_FRACTION,
        "--latency-slack",
        help="How far latency may stretch when no hour budget is set.",
    ),
) -> None:
    """Print the recommended plan against what was booked."""
    _print(_load(source, collect_duty, max_latency_hours, backlog_target, latency_slack))


@app.command("plan")
def plan_command(
    source: Path | None = typer.Argument(
        None,
        help="Canonical timeline JSON. Defaults to the vendored Helios week.",
    ),
    html: Path | None = typer.Option(None, "--html", help="Write the self-contained plan page."),
    json_out: Path | None = typer.Option(None, "--json", help="Write the plan report as JSON."),
    collect_duty: float = typer.Option(
        1.0,
        "--collect-duty",
        help="Fraction of the 360 s imaging collect. 1 is the Helios week.",
    ),
    max_latency_hours: float | None = typer.Option(
        None,
        "--max-latency-hours",
        help="Latency budget in hours. Replaces the slack. Not an extra guard.",
    ),
    backlog_target: float = typer.Option(
        BACKLOG_TARGET_FRACTION,
        "--backlog-target",
        help="Recorder fill the week may end at, as a fraction of capacity.",
    ),
    latency_slack: float = typer.Option(
        LATENCY_SLACK_FRACTION,
        "--latency-slack",
        help="How far latency may stretch when no hour budget is set.",
    ),
) -> None:
    """Write the comparison page and the headline numbers."""
    report = _load(source, collect_duty, max_latency_hours, backlog_target, latency_slack)
    if html is not None:
        html.write_text(render_page(report), encoding="utf-8")
        typer.echo(f"wrote {html}")
    if json_out is not None:
        json_out.write_text(report.model_dump_json(indent=2), encoding="utf-8")
        typer.echo(f"wrote {json_out}")
    _print(report)


@app.command("assumptions")
def assumptions_command(
    backlog_target: float = typer.Option(
        BACKLOG_TARGET_FRACTION,
        "--backlog-target",
        help="Recorder fill the week may end at, as a fraction of capacity.",
    ),
    latency_slack: float = typer.Option(
        LATENCY_SLACK_FRACTION,
        "--latency-slack",
        help="How far latency may stretch when no hour budget is set.",
    ),
) -> None:
    """Print the model behind the plan."""
    for line in assumption_lines(backlog_target=backlog_target, latency_slack=latency_slack):
        typer.echo(line)
        typer.echo()


def _print(report: Report) -> None:
    booked = _plan(report, "booked")
    recommended = _plan(report, "recommended")
    typer.echo(f"{report.operator}, {report.week_label}")
    typer.echo("Recommended vs booked")
    typer.echo(f"  Cost                {money(booked.cost_usd)} -> {money(recommended.cost_usd)}")
    typer.echo(
        f"  Payload delivered   {gb(booked.delivered_bytes)} -> {gb(recommended.delivered_bytes)}"
    )
    typer.echo(
        "  Station conflict    "
        f"{minutes_label(booked.conflict_seconds)} -> {minutes_label(recommended.conflict_seconds)}"
    )
    typer.echo(f"  Paid twice          {booked.paid_twice} -> {recommended.paid_twice}")
    typer.echo(f"  On maintenance      {booked.outage_overlaps} -> {recommended.outage_overlaps}")
    typer.echo(
        "  Value-weighted      "
        f"{hours(booked.latency_seconds)} -> {hours(recommended.latency_seconds)}"
    )
    typer.echo(
        f"  On time             {percent(booked.ontime_fraction)} -> "
        f"{percent(recommended.ontime_fraction)}"
    )
    typer.echo(
        f"  Missed / pending    {booked.missed_count}/{booked.pending_count} -> "
        f"{recommended.missed_count}/{recommended.pending_count}"
    )
    for sat in recommended.ends:
        booked_sat = next(item for item in booked.ends if item.name == sat.name)
        typer.echo(
            f"  {sat.name} end/peak  "
            f"{gb(booked_sat.end_bytes)}/{gb(booked_sat.peak_bytes)} -> "
            f"{gb(sat.end_bytes)}/{gb(sat.peak_bytes)}"
        )
    typer.echo(
        f"  With hindsight      {gb(booked.realized_bytes)} -> {gb(recommended.realized_bytes)}"
    )
    typer.echo()
    for line in report.savings:
        typer.echo(f"  {line.label}: {money(line.usd)}")
        typer.echo(f"    {line.detail}")
    typer.echo()
    for plan in report.plans:
        typer.echo(
            f"{plan.label:16}  {money(plan.cost_usd):>10}  {gb(plan.delivered_bytes):>12}  "
            f"{plan.passes:4} passes"
        )
    typer.echo()
    for note in report.decisions:
        typer.echo(note)
        typer.echo()


def _plan(report: Report, key: str) -> PlanScore:
    for plan in report.plans:
        if plan.key == key:
            return plan
    _fail(f"missing plan {key}")


def _load(
    source: Path | None,
    collect_duty: float = 1.0,
    max_latency_hours: float | None = None,
    backlog_target: float = BACKLOG_TARGET_FRACTION,
    latency_slack: float = LATENCY_SLACK_FRACTION,
) -> Report:
    if source is not None and not source.is_file():
        _fail(f"not a file: {source}")
    if collect_duty <= 0:
        _fail("collect duty must be > 0")
    if max_latency_hours is not None and max_latency_hours <= 0:
        _fail("max latency must be > 0")
    if not 0 < backlog_target <= 1:
        _fail("backlog target must be greater than 0 and at most 1")
    if latency_slack < 0:
        _fail("latency slack must be >= 0")
    try:
        catalog = load_catalog(source)
        return build_report(
            catalog,
            collect_duty=collect_duty,
            max_latency_hours=max_latency_hours,
            backlog_target=backlog_target,
            latency_slack=latency_slack,
        )
    except (GsdaError, OSError, ValueError) as exc:
        _fail(str(exc))


def _fail(message: str) -> NoReturn:
    typer.echo(message, err=True)
    raise typer.Exit(1)
