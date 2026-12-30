"""Marketplace Best selection, filters, and catalog pass geometry."""

from __future__ import annotations

from datetime import timedelta

import pytest

from gss.market import (
    CATALOG,
    MARKET_NOW,
    STATIONS,
    Craft,
    Needs,
    best_pass,
    build_passes,
    craft_by_id,
    filter_passes,
    find_passes,
    match_profile,
    sort_passes,
)
from gss.pricing import quote_aws_station


def _craft(craft_id: str) -> Craft:
    return next(item for item in CATALOG if item.id == craft_id)


def _station(station_id: str):
    return next(item for item in STATIONS if item.id == station_id)


def test_sso_sees_polar_sites_and_mid_inclination_cannot_see_svalbard() -> None:
    helios = _craft("helios-1")
    polaris = _craft("polaris-1")
    meridian = _craft("meridian-1")
    cirrus = _craft("cirrus-3")
    svalbard = _station("ksat-svalbard")
    troll = _station("ksat-troll")
    singapore = _station("ksat-singapore")
    stop = MARKET_NOW + timedelta(hours=48)

    helios_svalbard = find_passes(helios, svalbard, stop=stop)
    polaris_troll = find_passes(polaris, troll, stop=stop)
    assert len(helios_svalbard) >= 8
    assert len(polaris_troll) >= 6
    assert find_passes(meridian, svalbard, stop=stop) == []
    assert find_passes(cirrus, svalbard, stop=stop) == []
    assert len(find_passes(meridian, singapore, stop=stop)) >= 1
    assert all(item.duration_s >= 120 for item in helios_svalbard)
    assert all(item.max_elevation_deg >= 5 for item in helios_svalbard)


def test_aws_published_rates_are_site_specific() -> None:
    punta = quote_aws_station("punta-arenas", True, 553)
    ohio = quote_aws_station("ohio", True, 553)
    assert punta.basis == "published"
    assert punta.usd_per_min == 25
    assert punta.usd == 250
    assert ohio.usd_per_min == 22
    assert ohio.usd == 220
    sband = quote_aws_station("ireland", False, 60)
    assert sband.usd_per_min == 10
    assert sband.basis == "published"


def test_ksat_market_prices_stay_illustrative() -> None:
    rows = [
        item
        for item in build_passes()
        if item.craft_id == "helios-1" and item.network == "ksat" and item.band == "X"
    ]
    assert rows
    assert all(item.price_basis == "illustrative" for item in rows)
    aws = [
        item
        for item in build_passes()
        if item.craft_id == "helios-1" and item.network == "aws-ground-station"
    ]
    assert aws
    assert all(item.price_basis == "published" for item in aws)


def test_filter_and_best_pick_the_cheapest_pass_that_meets_needs() -> None:
    passes = build_passes()
    needs = Needs("helios-1", "X", 5.0, 24.0)
    visible = filter_passes(passes, needs)
    assert visible
    assert all(item.craft_id == "helios-1" for item in visible)
    assert all(item.band == "X" for item in visible)
    assert all(item.expected_gb >= 5.0 for item in visible)
    winner = best_pass(visible)
    assert winner is not None
    assert winner.price_usd == min(item.price_usd for item in visible)
    cheaper_later = [
        item
        for item in filter_passes(passes, Needs("helios-1", "X", 5.0, 48.0))
        if item.price_usd < winner.price_usd
    ]
    assert all(item.aos > MARKET_NOW + timedelta(hours=24) for item in cheaper_later)

    ksat_only = filter_passes(passes, Needs("helios-1", "X", 5.0, 24.0, network="ksat"))
    assert ksat_only
    assert all(item.network == "ksat" for item in ksat_only)
    soonest = sort_passes(visible, "soonest")
    assert soonest[0].aos == min(item.aos for item in visible)
    richest = sort_passes(visible, "data")
    assert richest[0].expected_bytes == max(item.expected_bytes for item in visible)


def test_custom_orbit_snaps_to_a_propagated_profile() -> None:
    sso = match_profile(orbit_type="sso", altitude_km=610, inclination_deg=97.8)
    assert sso.id == "profile-sso-600"
    leo = match_profile(orbit_type="leo", altitude_km=430, inclination_deg=51.6)
    assert leo.id == "profile-leo-420-52"
    polar = match_profile(orbit_type="polar", altitude_km=540, inclination_deg=90)
    assert polar.id == "profile-polar-550"
    svalbard = _station("ksat-svalbard")
    assert find_passes(leo, svalbard) == []
    assert len(find_passes(sso, svalbard)) >= 1
    assert craft_by_id("helios-1").name == "HELIOS-1"
    with pytest.raises(KeyError):
        craft_by_id("missing")
    with pytest.raises(KeyError):
        quote_aws_station("not-a-site", True, 60)
    with pytest.raises(ValueError, match="duration"):
        quote_aws_station("ohio", True, -1)
    assert best_pass([]) is None
