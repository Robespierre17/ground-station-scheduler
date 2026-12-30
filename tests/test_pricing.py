"""Quotes for the published AWS rate and the illustrative KSAT contract."""

from __future__ import annotations

import pytest

from gss.formatutil import money
from gss.pricing import is_payload, quote_aws_station, quote_contact


def test_aws_wideband_rounds_up_to_the_published_minute() -> None:
    quote = quote_contact("aws-ground-station", True, 553)
    assert quote.basis == "published"
    assert quote.usd_per_min == 25
    assert quote.minutes == 10
    assert quote.usd == 250


def test_aws_exact_minute_is_not_rounded_up_again() -> None:
    quote = quote_contact("aws-ground-station", True, 60)
    assert quote.minutes == 1
    assert quote.usd == 25


def test_ksat_bills_fractional_minutes_with_a_one_minute_floor() -> None:
    short = quote_contact("ksat", True, 14)
    assert short.basis == "illustrative"
    assert short.usd == 42
    long = quote_contact("ksat", True, 588)
    assert long.usd == pytest.approx(588 / 60 * 42)
    sband = quote_contact("ksat", False, 600)
    assert sband.usd_per_min == 8
    assert sband.usd == pytest.approx(80)


def test_negative_duration_is_rejected() -> None:
    with pytest.raises(ValueError, match="duration"):
        quote_contact("ksat", True, -1)


def test_half_dollar_rounds_the_same_on_every_python() -> None:
    """857.50 is the one-invoice gap. It must print $858, not $857."""
    assert money(857.5) == "$858"
    assert money(857.499999999) == "$858"
    assert money(857.500000001) == "$858"
    assert money(2.93) == "$2.93"
    assert money(128_238.6) == "$128,239"


def test_payload_floor() -> None:
    assert is_payload("X", 1.0)
    assert is_payload("S", 1_500_000) is False
    assert is_payload(None, 10_000_000)


def test_ohio_wideband_uses_the_published_ohio_rate() -> None:
    quote = quote_aws_station("ohio", True, 120)
    assert quote.usd_per_min == 22
    assert quote.usd == 44
    assert quote.basis == "published"


def test_unknown_aws_station_and_negative_duration_fail() -> None:
    with pytest.raises(KeyError, match="not-a-site"):
        quote_aws_station("not-a-site", True, 60)
    with pytest.raises(ValueError, match="duration"):
        quote_aws_station("ohio", True, -5)
