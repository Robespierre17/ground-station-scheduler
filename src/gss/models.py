"""Offers, plans, and the JSON report."""

from __future__ import annotations

from dataclasses import dataclass, replace
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from gss.assumptions import MIN_BOOKING_DURATION_S, MIN_BOOKING_ELEVATION_DEG
from gss.pricing import Quote, quote_contact


@dataclass(frozen=True)
class Offer:
    """One commercial contact the scheduler may buy."""

    id: str
    satellite_id: str
    satellite_name: str
    provider: str
    station_id: str
    station_label: str
    site_id: str
    site_name: str
    antenna: str
    band: str
    rate_bps: float
    elevation_deg: float
    aos: datetime
    los: datetime
    group_id: str
    payload: bool
    price_usd: float
    price_basis: str
    usd_per_min: float
    byte_rate: float
    status: str
    below_pair_test: bool = False
    received_bytes: float | None = None

    @property
    def duration_s(self) -> float:
        return max(0.0, (self.los - self.aos).total_seconds())

    def playback_rate(self, *, realized: bool) -> float:
        """Bytes per second. Realized uses the file's volume once the pass has run."""
        if realized and self.received_bytes is not None:
            if self.duration_s <= 0:
                return 0.0
            return max(0.0, self.received_bytes) / self.duration_s
        return self.byte_rate

    @property
    def expected_bytes(self) -> float:
        return self.byte_rate * self.duration_s

    def dollars_per_gb(self) -> float:
        """Price per expected gigabyte. Empty passes sort last."""
        if self.expected_bytes <= 0:
            return 1e18
        return self.price_usd / (self.expected_bytes / 1e9)

    def with_window(self, aos: datetime, los: datetime, *, new_id: str | None = None) -> Offer:
        """Same contact, a shorter window, price and bytes recomputed."""
        duration = max(0.0, (los - aos).total_seconds())
        priced: Quote = quote_contact(self.provider, self.payload, duration)
        received = self.received_bytes
        if received is not None and self.duration_s > 0:
            received = received * duration / self.duration_s
        below = duration < MIN_BOOKING_DURATION_S or self.elevation_deg < MIN_BOOKING_ELEVATION_DEG
        return replace(
            self,
            id=new_id or self.id,
            aos=aos,
            los=los,
            price_usd=priced.usd,
            price_basis=priced.basis,
            usd_per_min=priced.usd_per_min,
            received_bytes=received,
            below_pair_test=below,
        )

    def on_antenna(
        self,
        *,
        station_id: str,
        station_label: str,
        antenna: str,
        new_id: str,
    ) -> Offer:
        """Same visibility on a sibling dish. The price does not change."""
        return replace(
            self,
            id=new_id,
            station_id=station_id,
            station_label=station_label,
            antenna=antenna,
        )


@dataclass(frozen=True)
class Outage:
    """A published maintenance window on one aperture."""

    id: str
    station_id: str
    site_id: str
    antenna_key: str
    start: datetime
    end: datetime
    reason: str


@dataclass(frozen=True)
class Decision:
    """One sentence an operator can check."""

    kind: str
    text: str


@dataclass(frozen=True)
class Plan:
    """A named set of offers."""

    key: str
    label: str
    blurb: str
    offers: tuple[Offer, ...]
    decisions: tuple[Decision, ...] = ()


class SatEnd(BaseModel):
    """Recorder fill for one spacecraft."""

    model_config = ConfigDict(extra="forbid")

    name: str
    end_bytes: float
    peak_bytes: float


class MissedCollect(BaseModel):
    """A product whose deadline fell inside the week and was not met."""

    model_config = ConfigDict(extra="forbid")

    satellite_name: str
    customer_id: str
    collected_at: datetime
    deadline: datetime
    delivered_at: datetime | None = None


class PlanScore(BaseModel):
    """How one plan scores under the same recorder model."""

    model_config = ConfigDict(extra="forbid")

    key: str
    label: str
    blurb: str
    cost_usd: float
    delivered_bytes: float
    overflow_bytes: float
    conflict_seconds: float
    paid_twice: int
    outage_overlaps: int
    latency_seconds: float
    ontime_fraction: float
    missed_count: int
    pending_count: int
    passes: int
    payload_passes: int
    ttc_passes: int
    peak_bytes: float
    end_bytes: float
    realized_bytes: float
    ends: list[SatEnd]
    misses: list[MissedCollect] = Field(default_factory=list)


class Saving(BaseModel):
    """One piece of the booked-minus-recommended gap."""

    model_config = ConfigDict(extra="forbid")

    key: str
    label: str
    usd: float
    detail: str


class DutyCase(BaseModel):
    """A second imaging duty, so the planner has spare passes to refuse."""

    model_config = ConfigDict(extra="forbid")

    duty: float
    booked_cost_usd: float
    recommended_cost_usd: float
    booked_passes: int
    recommended_passes: int
    unbought_passes: int
    booked_conflict_seconds: float = 0.0
    recommended_conflict_seconds: float = 0.0
    recommended_delivered_bytes: float
    booked_latency_seconds: float
    recommended_latency_seconds: float
    booked_ontime_fraction: float
    recommended_ontime_fraction: float
    latency_cap_hours: float | None = None
    booked_delivered_bytes: float = 0.0
    booked_ends: list[SatEnd] = Field(default_factory=list)
    recommended_ends: list[SatEnd] = Field(default_factory=list)
    savings: list[Saving] = Field(default_factory=list)
    windows: list[PassWindow] = Field(default_factory=list)


class PassWindow(BaseModel):
    """One booked contact, and whether the recommendation still buys it."""

    model_config = ConfigDict(extra="forbid")

    satellite_name: str
    site_name: str
    station_label: str
    provider: str
    band: str
    aos: datetime
    los: datetime
    duration_s: float
    price_usd: float
    kept_price_usd: float
    usd_per_min: float
    expected_bytes: float
    price_basis: str
    decision: str
    kept: bool
    moved_to: str | None = None
    group_id: str = ""
    pair_station_label: str | None = None
    pair_provider: str | None = None
    pair_price_usd: float | None = None
    pair_kept_price_usd: float | None = None
    pair_price_basis: str | None = None
    pair_usd_per_min: float | None = None
    pair_duration_s: float | None = None
    pair_expected_bytes: float | None = None
    pair_aos: datetime | None = None
    pair_los: datetime | None = None


class Accounted(BaseModel):
    """Figures already published for this week. Not recomputed into new headlines."""

    model_config = ConfigDict(extra="forbid")

    loss_bytes: float = Field(description="gsda accounted loss, capacity minus received.")
    conflict_seconds: float
    maintenance_collisions: int
    portal_pairs: int = Field(description="Rows gsda flags as booked on two networks.")
    commercial_pairs: int = Field(description="Pairs that are actually two invoices.")
    actually_missing_bytes: float


class Report(BaseModel):
    """The comparison the CLI prints and the page renders."""

    model_config = ConfigDict(extra="forbid")

    schema_version: Literal["1.0.0"] = "1.0.0"
    operator: str
    week_label: str
    plans: list[PlanScore]
    decisions: list[str]
    accounted: Accounted
    assumptions: list[str]
    meets_demand: bool
    savings: list[Saving]
    below_pair_test: int
    pair_test_unbought: int
    pair_test_note: str
    aws_only_note: str
    duty_case: DutyCase | None = None
    duty_capped: DutyCase | None = None
    windows: list[PassWindow] = Field(default_factory=list)
