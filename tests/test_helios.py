"""The Helios week stays consistent with the rest of the portfolio."""

from __future__ import annotations

from pathlib import Path

import pytest

from gss.catalog import load_catalog
from gss.optimize import build_report
from gss.page import render_page


@pytest.fixture(scope="module")
def report():  # type: ignore[no-untyped-def]
    return build_report(load_catalog())


def test_accounted_week_matches_the_other_tools() -> None:
    catalog = load_catalog()
    assert round(catalog.loss_bytes / 1e9, 2) == 25.33
    assert catalog.conflict_seconds == 482
    assert catalog.maintenance_collisions == 1
    assert catalog.portal_pairs == 11
    assert catalog.commercial_pairs == 2
    assert catalog.week_label == "18 Jan - 24 Jan 2027"


def test_recommendation_beats_the_booked_week_on_cost_and_conflicts(report) -> None:  # type: ignore[no-untyped-def]
    booked = next(plan for plan in report.plans if plan.key == "booked")
    recommended = next(plan for plan in report.plans if plan.key == "recommended")
    cheapest = next(plan for plan in report.plans if plan.key == "cheapest")
    ksat = next(plan for plan in report.plans if plan.key == "ksat")
    aws = next(plan for plan in report.plans if plan.key == "aws")

    assert report.meets_demand
    assert round(booked.cost_usd) == 128_239
    assert round(recommended.cost_usd) == 121_817
    assert recommended.cost_usd < cheapest.cost_usd < booked.cost_usd
    assert ksat.cost_usd < booked.cost_usd
    assert aws.delivered_bytes < 50e9

    assert booked.conflict_seconds == 482
    assert recommended.conflict_seconds == 0
    assert cheapest.conflict_seconds == 482
    assert booked.paid_twice == 2
    assert recommended.paid_twice == 0
    assert cheapest.paid_twice == 0
    assert booked.outage_overlaps == 1
    assert recommended.outage_overlaps == 0

    # The move puts the overlapped 8.13 GB back on the air. Net payload is lower
    # because short passes and the inset AWS windows are not bought in full.
    assert recommended.delivered_bytes > booked.delivered_bytes - 50e9
    assert recommended.delivered_bytes < booked.delivered_bytes


def test_decisions_name_the_tradeoffs(report) -> None:  # type: ignore[no-untyped-def]
    text = "\n".join(report.decisions)
    assert "8.13 GB" in text
    assert "Troll TR-4" in text
    assert "carrier lock" in text
    assert "illustrative" in text
    assert "published" in text
    assert "04:00Z" in text
    assert "S-band keeps" in text
    assert "1.06 GB" in render_page(report)
    assert "25.33 GB" in render_page(report)


def test_page_is_a_phone_document(report) -> None:  # type: ignore[no-untyped-def]
    html = render_page(report)
    assert "viewport" in html
    assert "Recommended" in html
    assert "$121,817" in html
    assert "$128,239" in html
    assert "Not a booking service" in html
    checked = Path("examples/helios-schedule.html").read_text(encoding="utf-8")
    assert checked == html
