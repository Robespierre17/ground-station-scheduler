"""Per-minute quotes. AWS on-demand rates are published. KSAT is illustrative."""

from __future__ import annotations

import math
from dataclasses import dataclass

from gss.assumptions import (
    AWS_PUNTA_ARENAS_NARROWBAND_USD_PER_MIN,
    AWS_PUNTA_ARENAS_WIDEBAND_USD_PER_MIN,
    KSAT_S_USD_PER_MIN,
    KSAT_X_USD_PER_MIN,
    PAYLOAD_RATE_FLOOR_BPS,
)

AWS_PROVIDER = "aws-ground-station"

# AWS Price List offer AWSGroundStation, version 20260911124556,
# publication 2026-09-11, effective 2026-09-01. On-demand minute rates.
# Wideband is X-band payload. Narrowband is S-band.
# https://aws.amazon.com/ground-station/pricing/
AWS_STATION_WIDEBAND_USD_PER_MIN: dict[str, float] = {
    "punta-arenas": 25.0,
    "alaska": 25.0,
    "hawaii": 25.0,
    "dubbo": 25.0,
    "ohio": 22.0,
    "oregon": 22.0,
    "ireland": 22.0,
    "stockholm": 22.0,
    "singapore": 22.0,
    "cape-town": 22.0,
    "bahrain": 22.0,
}
AWS_STATION_NARROWBAND_USD_PER_MIN: dict[str, float] = {
    "punta-arenas": 15.0,
    "alaska": 15.0,
    "hawaii": 15.0,
    "dubbo": 15.0,
    "ohio": 10.0,
    "oregon": 10.0,
    "ireland": 10.0,
    "stockholm": 10.0,
    "singapore": 10.0,
    "cape-town": 10.0,
    "bahrain": 10.0,
}


@dataclass(frozen=True)
class Quote:
    """One contact's price."""

    usd: float
    usd_per_min: float
    minutes: float
    basis: str


def is_payload(band: str | None, rate_bps: float | None) -> bool:
    """X-band, or any rate at or above the replay's payload floor."""
    if band == "X":
        return True
    return rate_bps is not None and rate_bps >= PAYLOAD_RATE_FLOOR_BPS


def quote_contact(provider: str, payload: bool, duration_s: float) -> Quote:
    """Price one contact.

    AWS bills whole minutes, rounded up, at the published Punta Arenas rate.
    The KSAT contract bills fractional minutes with a one-minute floor.
    """
    if duration_s < 0:
        raise ValueError("duration must be >= 0")
    if provider == AWS_PROVIDER:
        rate = (
            AWS_PUNTA_ARENAS_WIDEBAND_USD_PER_MIN
            if payload
            else AWS_PUNTA_ARENAS_NARROWBAND_USD_PER_MIN
        )
        minutes = float(max(1, math.ceil(duration_s / 60.0 - 1e-9)))
        return Quote(usd=minutes * rate, usd_per_min=rate, minutes=minutes, basis="published")
    rate = KSAT_X_USD_PER_MIN if payload else KSAT_S_USD_PER_MIN
    minutes = max(duration_s / 60.0, 1.0)
    return Quote(usd=minutes * rate, usd_per_min=rate, minutes=minutes, basis="illustrative")


def quote_aws_station(station_key: str, payload: bool, duration_s: float) -> Quote:
    """Price one AWS Ground Station contact at that site's published on-demand rate."""
    if duration_s < 0:
        raise ValueError("duration must be >= 0")
    table = AWS_STATION_WIDEBAND_USD_PER_MIN if payload else AWS_STATION_NARROWBAND_USD_PER_MIN
    try:
        rate = table[station_key]
    except KeyError as exc:
        raise KeyError(f"no published AWS rate for {station_key}") from exc
    minutes = float(max(1, math.ceil(duration_s / 60.0 - 1e-9)))
    return Quote(usd=minutes * rate, usd_per_min=rate, minutes=minutes, basis="published")
