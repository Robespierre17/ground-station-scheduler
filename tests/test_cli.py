"""CLI smoke tests."""

from __future__ import annotations

from pathlib import Path

from typer.testing import CliRunner

from gss.cli import app

runner = CliRunner()


def test_summary_plan_and_assumptions(tmp_path: Path) -> None:
    summary = runner.invoke(app, ["summary"])
    assert summary.exit_code == 0, summary.stdout + summary.stderr
    assert "Recommended vs booked" in summary.stdout
    assert "8 minutes -> 0 minutes" in summary.stdout
    assert "2 -> 0" in summary.stdout
    assert "Command cadence" in summary.stdout
    assert "Not a network win" in summary.stdout

    html = tmp_path / "plan.html"
    document = tmp_path / "plan.json"
    result = runner.invoke(app, ["plan", "--html", str(html), "--json", str(document)])
    assert result.exit_code == 0, result.stdout + result.stderr
    assert "viewport" in html.read_text(encoding="utf-8")
    body = document.read_text(encoding="utf-8")
    assert '"schema_version": "1.0.0"' in body
    assert '"actually_missing_bytes": 1060000000.0' in body

    assumptions = runner.invoke(app, ["assumptions"])
    assert assumptions.exit_code == 0
    assert "Punta Arenas" in assumptions.stdout
    assert "1.06 GB" in assumptions.stdout
    assert "backlog target" in assumptions.stdout
    assert "replaces the 10% slack" in assumptions.stdout

    version = runner.invoke(app, ["--version"])
    assert version.exit_code == 0
    assert version.stdout.strip() == "1.0.0"


def test_two_day_fixture_plans(tmp_path: Path) -> None:
    html = tmp_path / "two-day.html"
    result = runner.invoke(
        app,
        ["plan", "fixtures/helios-two-day.json", "--html", str(html)],
    )
    assert result.exit_code == 0, result.stdout + result.stderr
    assert html.is_file()
    assert "Recommended vs booked" in result.stdout


def test_missing_file_fails() -> None:
    result = runner.invoke(app, ["summary", "/tmp/not-a-helios-timeline.json"])
    assert result.exit_code == 1
    assert "not a file" in result.stderr


def test_bad_json_fails(tmp_path: Path) -> None:
    source = tmp_path / "bad.json"
    source.write_text("{", encoding="utf-8")
    result = runner.invoke(app, ["summary", str(source)])
    assert result.exit_code == 1
