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


def _plan(report, key: str):  # type: ignore[no-untyped-def]
    return next(plan for plan in report.plans if plan.key == key)


def test_recommendation_beats_the_booked_week_on_cost_and_conflicts(report) -> None:  # type: ignore[no-untyped-def]
    booked = _plan(report, "booked")
    recommended = _plan(report, "recommended")
    invoice = _plan(report, "one-invoice")
    cadence = _plan(report, "cadence")

    assert report.meets_demand
    assert round(booked.cost_usd) == 128_239
    assert round(recommended.cost_usd) == 123_201
    assert round(invoice.cost_usd) == 127_381
    assert recommended.cost_usd < cadence.cost_usd < booked.cost_usd
    assert invoice.cost_usd < booked.cost_usd

    assert booked.conflict_seconds == 482
    assert recommended.conflict_seconds == 0
    assert invoice.conflict_seconds == 482
    assert booked.paid_twice == 2
    assert recommended.paid_twice == 0
    assert invoice.paid_twice == 0
    assert booked.outage_overlaps == 1
    assert recommended.outage_overlaps == 0
    assert recommended.delivered_bytes < booked.delivered_bytes
    assert recommended.ontime_fraction > 0.9
    assert booked.ontime_fraction > 0.9
    assert recommended.missed_count == booked.missed_count == 1
    assert recommended.latency_seconds <= booked.latency_seconds * 1.1
    assert recommended.realized_bytes < recommended.delivered_bytes - 10e9
    for sat in recommended.ends:
        booked_end = next(item.end_bytes for item in booked.ends if item.name == sat.name)
        # 30% of 384 GB, or the booked end when the week already finishes higher.
        cap = max(booked_end, 0.30 * 384e9) + 1.5e8
        assert sat.end_bytes <= cap

    gap = booked.cost_usd - recommended.cost_usd
    assert sum(item.usd for item in report.savings) == pytest.approx(gap, abs=1.0)
    cadence_line = next(item for item in report.savings if item.key == "cadence")
    deferred = next(item for item in report.savings if item.key == "passes")
    assert "Not a network win" in cadence_line.detail
    assert cadence_line.usd > 3000
    assert deferred.label == "Passes deferred, not saved"
    assert "whenever it is downlinked" in deferred.detail
    assert report.duty_case is not None
    assert report.duty_capped is not None
    assert report.duty_case.recommended_ends
    assert report.duty_case.unbought_passes > 20
    assert report.duty_capped.recommended_cost_usd < report.duty_case.recommended_cost_usd
    assert report.duty_capped.recommended_latency_seconds <= 4 * 3600 + 1
    assert any("replaces the 10% slack" in line for line in report.assumptions)
    assert "optimizer drops" in report.pair_test_note
    assert "S-band cadence" in report.pair_test_note
    assert report.below_pair_test > 0
    assert "no AWS polar site" in report.aws_only_note


def test_decisions_name_the_tradeoffs(report) -> None:  # type: ignore[no-untyped-def]
    text = "\n".join(report.decisions)
    assert "8.13 GB" in text
    assert "Troll TR-4" in text
    assert "carrier lock" in text
    assert "illustrative" in text
    assert "published" in text
    assert "04:00Z" in text
    assert "S-band keeps" in text
    assert "Aurora Agri" in text
    assert "12:51Z" in text
    assert "20:19Z" in text
    assert "Troll 17:00Z" in text
    assert "mid-Pacific" in text
    assert "They are" in text
    page = render_page(report)
    assert "1.06 GB" in page
    assert "25.33 GB" in page
    assert "earliest-deadline" in page
    assert "backlog target" in page
    assert "peak" in page


def test_page_is_a_phone_document(report) -> None:  # type: ignore[no-untyped-def]
    html = render_page(report)
    assert "viewport" in html
    assert "Recommended" in html
    assert "$123,201" in html
    assert "$128,239" in html
    assert "Command cadence" in html
    assert "Passes deferred, not saved" in html
    assert "less aboard" in html
    assert "End fill" in html
    assert "latency budget" in html
    assert "Book Passes" in html
    assert "Sell Capacity" in html
    assert "Reserve Week Plan" in html
    assert "Compare Booked" in html
    assert "Recommended plan" in html
    assert "Not a booking service" not in html
    assert "Delta vs leaving it on the booked invoice" not in html
    assert "not reserved," not in html
    assert "Uber" not in html
    assert "Lyft" not in html
    assert "Booked week paid both passes. Dropping the duplicate KSAT pass saves $412." in html
    assert "Booked week paid both passes. Dropping the duplicate KSAT pass saves $404." in html
    assert "Saves $412 versus the booked week" not in html
    assert "Punta Arenas PA-1" in html
    assert "Punta Arenas 1" in html
    assert "Conflict fix: Troll TR-3 was double-booked. This pass moves to Troll TR-4." in html
    assert "Same price, $421." in html
    assert "4.0 h" in html
    assert "2.2 h booked" in html
    assert "Not booked: deferred" in html
    assert "Same as booked" in html
    assert ">Cadence<" in html
    assert ">Deferred<" in html
    assert ">Network decision<" in html
    assert "$54,071" in html
    assert "$3,702" in html
    assert "$861" in html
    assert "illustrative, not a tariff" in html
    assert "published" in html
    assert "S-band" in html
    assert "class='windows'" in html
    assert ">Open<" in html
    checked = Path("examples/helios-schedule.html").read_text(encoding="utf-8")
    assert checked == html


def test_key_decisions_lead_with_network_switches(report) -> None:  # type: ignore[no-untyped-def]
    html = render_page(report)
    budget = report.duty_capped
    assert budget is not None
    switches = [item for item in budget.windows if item.decision == "switched"]
    assert len(switches) == 2
    assert all(item.pair_station_label == "Punta Arenas 1" for item in switches)
    assert all(item.pair_price_usd == 250.0 for item in switches)
    first_day = html.split("18 Jan ·", 1)[1].split("</details>", 1)[0]
    switch_at = first_day.find("data-decision='switched'")
    deferred_at = first_day.find("data-decision='deferred'")
    assert 0 <= switch_at < deferred_at
    assert "AWS · Punta Arenas 1" in first_day
    assert "$412" in first_day
    assert "$250" in first_day
    conflict = next(item for item in report.windows if item.decision == "conflict")
    assert conflict.moved_to == "Troll TR-4"
    assert conflict.pair_station_label == "Troll TR-4"


def test_a_shorter_canonical_file_schedules() -> None:
    catalog = load_catalog(Path("fixtures/helios-two-day.json"))
    assert 0 < len(catalog.offers) < 200
    report = build_report(catalog, alternate_duty=None)
    assert _plan(report, "recommended").cost_usd > 0
    assert _plan(report, "one-invoice").paid_twice == 0
