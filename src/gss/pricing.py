"""Per-minute quotes. AWS Punta Arenas is published. KSAT is illustrative."""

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
