"""Recorder integration and a shared antenna."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest

from gss.models import Offer
from gss.simulate import integrate, keeps_dish, overlap_seconds, simulate_satellite


def _offer(**overrides: object) -> Offer:
    start = datetime(2027, 1, 18, tzinfo=UTC)
    base: dict[str, object] = {
        "id": "a",
        "satellite_id": "norad:99901",
        "satellite_name": "HELIOS-1",
        "provider": "ksat",
        "station_id": "dish",
        "station_label": "Troll TR-3",
        "site_id": "troll",
        "site_name": "Troll",
        "antenna": "TR-3",
        "band": "X",
        "rate_bps": 150_000_000.0,
        "elevation_deg": 40.0,
        "aos": start + timedelta(hours=2),
        "los": start + timedelta(hours=2, minutes=10),
        "group_id": "g",
        "payload": True,
        "price_usd": 420.0,
        "price_basis": "illustrative",
        "usd_per_min": 42.0,
        "byte_rate": 0.9 * 150_000_000 / 8,
        "status": "scheduled",
    }
    base.update(overrides)
    return Offer(**base)  # type: ignore[arg-type]


def test_integrate_drains_then_follows_the_write() -> None:
    # 10 bytes stored, write 1/s, read 3/s, 10 s. Empties in 5 s, then live at 1/s.
    fill, delivered, overflow = integrate(10, 1, 3, 10, 100)
    assert fill == 0
    assert delivered == 3 * 5 + 1 * 5
    assert overflow == 0


def test_integrate_overflows_when_the_write_exceeds_the_cap() -> None:
    fill, delivered, overflow = integrate(0, 10, 0, 5, 20)
    assert fill == 20
    assert delivered == 0
    assert overflow == 30


def test_integrate_reads_while_the_recorder_is_filling() -> None:
    fill, delivered, overflow = integrate(0, 5, 2, 4, 100)
    assert delivered == 8
    assert fill == 12
    assert overflow == 0


def test_higher_elevation_keeps_the_dish() -> None:
    low = _offer(id="low", elevation_deg=20)
    high = _offer(
        id="high",
        elevation_deg=50,
        satellite_name="HELIOS-2",
        satellite_id="norad:99902",
    )
    assert keeps_dish(high, low)
    assert overlap_seconds(low, high) == 600


def test_earliest_deadline_dumps_a_collect_before_the_backlog() -> None:
    start = datetime(2027, 1, 18, tzinfo=UTC)
    stop = start + timedelta(days=1)
    window_aos = start + timedelta(hours=1)
    window_los = window_aos + timedelta(minutes=20)
    primary = _offer(aos=window_aos, los=window_los)
    stats = simulate_satellite("HELIOS-1", [primary], [primary], start, stop)
    assert stats.ontime_numerator > 0


def test_a_pass_dumps_at_the_yield_rate_and_does_not_double_on_two_networks() -> None:
    start = datetime(2027, 1, 18, tzinfo=UTC)
    stop = start + timedelta(days=1)
    window_aos = start + timedelta(hours=1)
    window_los = window_aos + timedelta(minutes=10)
    primary = _offer(aos=window_aos, los=window_los, group_id="same")
    second = _offer(
        id="b",
        provider="aws-ground-station",
        station_id="other",
        aos=window_aos,
        los=window_los,
        group_id="same",
        price_basis="published",
        usd_per_min=25,
    )
    one = simulate_satellite("HELIOS-1", [primary], [primary], start, stop)
    both = simulate_satellite("HELIOS-1", [primary, second], [primary, second], start, stop)
    expected = 0.9 * 150_000_000 * 600 / 8
    assert one.delivered_bytes == pytest.approx(expected)
    assert both.delivered_bytes == pytest.approx(one.delivered_bytes)
