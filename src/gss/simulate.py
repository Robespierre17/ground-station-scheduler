"""Recorder fill, delivery, and latency for one spacecraft.

Playback is oldest-first. Imaging and playback run together. At any instant
the spacecraft uses the fastest pass that is actually on the air. A lower
pass on a shared antenna is silent during the overlap.
"""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field
from datetime import datetime, timedelta

from gss.assumptions import (
    COLLECT_SECONDS,
    IMAGING_RATE_BPS,
    INITIAL_FILL_FRACTION,
    MIN_BOOKING_DURATION_S,
    MIN_BOOKING_ELEVATION_DEG,
    PRIOR_DEADLINE_S,
    SSR_CAPACITY_BYTES,
    collects,
)
from gss.models import Offer

_CAP = float(SSR_CAPACITY_BYTES)
_INIT = INITIAL_FILL_FRACTION * _CAP
_WRITE = IMAGING_RATE_BPS / 8.0
_EPS = 1e-3


@dataclass
class Collect:
    """One imaging product."""

    nbytes: float
    end: datetime
    deadline: datetime
    value: float
    customer_id: str
    delivered_at: datetime | None = None
    lost: float = 0.0


@dataclass
class Chunk:
    """Bytes still on the recorder, oldest at the front."""

    remaining: float
    collect: Collect | None


@dataclass(frozen=True)
class MissedProduct:
    """A collect whose deadline fell inside the week and was not met."""

    customer_id: str
    collected_at: datetime
    deadline: datetime
    delivered_at: datetime | None


@dataclass
class SatSim:
    """One spacecraft after a plan."""

    delivered_bytes: float
    overflow_bytes: float
    peak_bytes: float
    end_bytes: float
    collect_bytes: float
    latency_numerator: float
    latency_denominator: float
    ontime_numerator: float
    ontime_denominator: float
    pending_count: int = 0
    missed_count: int = 0
    misses: tuple[MissedProduct, ...] = ()

    @property
    def latency_seconds(self) -> float:
        if self.latency_denominator <= 0:
            return 0.0
        return self.latency_numerator / self.latency_denominator

    @property
    def ontime_fraction(self) -> float:
        if self.ontime_denominator <= 0:
            return 1.0
        return self.ontime_numerator / self.ontime_denominator


@dataclass
class _Segment:
    start: datetime
    end: datetime
    rate: float


def integrate(
    fill: float, write: float, read: float, dt: float, cap: float
) -> tuple[float, float, float]:
    """Advance a dual-port recorder.

    Returns ``(fill, delivered, overflow)``. Reading cannot exceed the bytes
    that are already stored or being written in the same interval.
    """
    if dt <= 0 or (write <= 0 and read <= 0):
        return fill, 0.0, 0.0
    if read <= _EPS:
        room = cap - fill
        produced = write * dt
        if produced <= room:
            return fill + produced, 0.0, 0.0
        return cap, 0.0, produced - room
    if write >= read:
        delivered = read * dt
        grow = (write - read) * dt
        room = cap - fill
        if grow <= room + _EPS:
            return min(cap, fill + grow), delivered, 0.0
        if write <= read:
            return cap, delivered, 0.0
        overflow = grow - room
        return cap, delivered, overflow
    net = read - write
    if fill <= _EPS:
        return 0.0, write * dt, 0.0
    time_to_empty = fill / net
    if time_to_empty >= dt:
        return fill - net * dt, read * dt, 0.0
    delivered = read * time_to_empty + write * (dt - time_to_empty)
    return 0.0, delivered, 0.0


def keeps_dish(left: Offer, right: Offer) -> bool:
    """True when ``left`` keeps the antenna over ``right``."""
    if left.elevation_deg != right.elevation_deg:
        return left.elevation_deg > right.elevation_deg
    if left.aos != right.aos:
        return left.aos < right.aos
    return left.id < right.id


def overlap_seconds(left: Offer, right: Offer) -> float:
    """Seconds shared by two windows."""
    start = max(left.aos, right.aos)
    end = min(left.los, right.los)
    return max(0.0, (end - start).total_seconds())


def paid_twice(offers: tuple[Offer, ...] | list[Offer]) -> int:
    """Two commercial networks on one pass that meets the booking minimum."""
    grouped: dict[str, list[Offer]] = {}
    for offer in offers:
        grouped.setdefault(offer.group_id, []).append(offer)
    count = 0
    for members in grouped.values():
        if len({item.provider for item in members}) < 2:
            continue
        duration = max(item.duration_s for item in members)
        elevation = max(item.elevation_deg for item in members)
        if duration >= MIN_BOOKING_DURATION_S and elevation >= MIN_BOOKING_ELEVATION_DEG:
            count += 1
    return count


def station_conflict_seconds(offers: tuple[Offer, ...] | list[Offer]) -> float:
    """Open time with two spacecraft on one antenna."""
    rows = sorted(offers, key=lambda item: (item.aos, item.id))
    total = 0.0
    for index, left in enumerate(rows):
        for right in rows[index + 1 :]:
            if right.aos >= left.los:
                break
            if left.station_id != right.station_id or left.satellite_id == right.satellite_id:
                continue
            total += overlap_seconds(left, right)
    return total


def _subtract(
    spans: list[tuple[datetime, datetime]],
    start: datetime,
    end: datetime,
) -> list[tuple[datetime, datetime]]:
    kept: list[tuple[datetime, datetime]] = []
    for left, right in spans:
        if end <= left or start >= right:
            kept.append((left, right))
            continue
        if start > left:
            kept.append((left, start))
        if end < right:
            kept.append((end, right))
    return [(left, right) for left, right in kept if right > left]


def audible_spans(
    offer: Offer, plan: tuple[Offer, ...] | list[Offer]
) -> list[tuple[datetime, datetime]]:
    """Parts of ``offer`` that are on the air. A lost overlap is cut out."""
    spans = [(offer.aos, offer.los)]
    for other in plan:
        if other.id == offer.id or other.station_id != offer.station_id:
            continue
        if other.satellite_id == offer.satellite_id or not keeps_dish(other, offer):
            continue
        start = max(offer.aos, other.aos)
        end = min(offer.los, other.los)
        if end <= start:
            continue
        spans = _subtract(spans, start, end)
    return spans


def _segments(
    offer: Offer, plan: tuple[Offer, ...] | list[Offer], *, realized: bool
) -> list[_Segment]:
    rate = offer.playback_rate(realized=realized)
    if not offer.payload or rate <= 0:
        return []
    return [_Segment(start, end, rate) for start, end in audible_spans(offer, plan) if end > start]


def _earliest(state: _State) -> Chunk | None:
    """The chunk whose deadline comes first. The backlog does not jump the queue."""
    best: Chunk | None = None
    best_at: datetime | None = None
    for chunk in state.chunks:
        if chunk.remaining <= _EPS:
            continue
        when = chunk.collect.deadline if chunk.collect is not None else state.prior_deadline
        if best_at is None or when < best_at:
            best = chunk
            best_at = when
    return best


@dataclass
class _State:
    prior_deadline: datetime
    chunks: deque[Chunk] = field(default_factory=deque)
    imaging: Collect | None = None
    active: list[_Segment] = field(default_factory=list)
    delivered: float = 0.0
    overflow: float = 0.0
    peak: float = _INIT
    prev: datetime | None = None

    def fill(self) -> float:
        return sum(chunk.remaining for chunk in self.chunks)


def _advance(state: _State, moment: datetime, cap: float) -> None:
    if state.prev is None:
        state.prev = moment
        return
    dt = (moment - state.prev).total_seconds()
    state.prev = moment
    if dt <= 0:
        return
    write = state.imaging.nbytes / COLLECT_SECONDS if state.imaging is not None else 0.0
    read = max((segment.rate for segment in state.active), default=0.0)
    fill, delivered, overflow = integrate(state.fill(), write, read, dt, cap)
    produced = write * dt
    if produced > 0 and state.imaging is not None:
        if not state.chunks or state.chunks[-1].collect is not state.imaging:
            state.chunks.append(Chunk(0.0, state.imaging))
        state.chunks[-1].remaining += produced
    left = overflow
    while left > _EPS and state.chunks:
        chunk = state.chunks[-1]
        cut = min(left, chunk.remaining)
        chunk.remaining -= cut
        left -= cut
        if chunk.collect is not None:
            chunk.collect.lost += cut
        if chunk.remaining <= _EPS:
            state.chunks.pop()
    left = delivered
    while left > _EPS and state.chunks:
        chosen = _earliest(state)
        if chosen is None:
            break
        cut = min(left, chosen.remaining)
        chosen.remaining -= cut
        left -= cut
        if chosen.remaining <= _EPS:
            state.chunks.remove(chosen)
            collect = chosen.collect
            if collect is not None and collect.lost <= 1.0 and collect.delivered_at is None:
                collect.delivered_at = moment
    state.delivered += delivered
    state.overflow += overflow
    state.peak = max(state.peak, fill)
    # Drop dust so the next interval does not see a negative fill.
    if state.chunks and state.chunks[0].remaining < 0:
        state.chunks[0].remaining = 0.0


def simulate_satellite(
    satellite_name: str,
    satellite_offers: list[Offer],
    plan: tuple[Offer, ...] | list[Offer],
    start: datetime,
    stop: datetime,
    *,
    collect_duty: float = 1.0,
    realized: bool = False,
) -> SatSim:
    """Play ``satellite_offers`` from ``start`` to ``stop``. ``plan`` mutes overlaps."""
    rows = collects(satellite_name, start, stop)
    products = [
        Collect(
            nbytes=_WRITE * COLLECT_SECONDS * collect_duty,
            end=end,
            deadline=end + timedelta(seconds=deadline_s),
            value=value,
            customer_id=customer_id,
        )
        for _begin, end, value, deadline_s, customer_id in rows
    ]
    by_begin = {
        begin: product
        for (begin, _end, _value, _deadline, _customer), product in zip(rows, products, strict=True)
    }

    segments: list[_Segment] = []
    for offer in satellite_offers:
        if offer.satellite_name != satellite_name:
            continue
        segments.extend(_segments(offer, plan, realized=realized))

    events: list[tuple[datetime, int, str, object]] = [
        (start, 0, "mark", None),
        (stop, 0, "mark", None),
    ]
    for begin, product in by_begin.items():
        events.append((begin, 1, "c0", product))
        events.append((product.end, 1, "c1", product))
    for segment in segments:
        events.append((segment.start, 2, "p0", segment))
        events.append((segment.end, 2, "p1", segment))
    events.sort(key=lambda item: (item[0], item[1]))

    state = _State(
        prior_deadline=start + timedelta(seconds=PRIOR_DEADLINE_S),
        chunks=deque([Chunk(_INIT, None)]),
        peak=_INIT,
        prev=start,
    )
    for moment, _order, kind, payload in events:
        _advance(state, moment, _CAP)
        if kind == "c0" and isinstance(payload, Collect):
            state.imaging = payload
        elif kind == "c1" and state.imaging is payload:
            state.imaging = None
        elif kind == "p0" and isinstance(payload, _Segment):
            state.active.append(payload)
        elif kind == "p1" and isinstance(payload, _Segment):
            state.active = [item for item in state.active if item is not payload]
    lat_num = 0.0
    lat_den = 0.0
    on_num = 0.0
    on_den = 0.0
    pending = 0
    missed = 0
    misses: list[MissedProduct] = []
    for product in products:
        weight = product.value * product.nbytes
        finished = product.delivered_at
        delivered_ok = finished is not None and product.lost <= 1.0
        # A deadline after the week cannot be missed yet. Those products are pending.
        if product.deadline > stop and finished is None and product.lost <= 1.0:
            pending += 1
            continue
        on_den += weight
        lat_den += weight
        late = True
        if delivered_ok and finished is not None:
            latency = max(0.0, (finished - product.end).total_seconds())
            if finished <= product.deadline:
                on_num += weight
                late = False
            else:
                missed += 1
        else:
            latency = max(0.0, (stop - product.end).total_seconds())
            missed += 1
        if late:
            misses.append(
                MissedProduct(
                    customer_id=product.customer_id,
                    collected_at=product.end,
                    deadline=product.deadline,
                    delivered_at=finished,
                )
            )
        lat_num += weight * latency
    return SatSim(
        delivered_bytes=state.delivered,
        overflow_bytes=state.overflow,
        peak_bytes=state.peak,
        end_bytes=state.fill(),
        collect_bytes=sum(product.nbytes for product in products),
        latency_numerator=lat_num,
        latency_denominator=lat_den,
        ontime_numerator=on_num,
        ontime_denominator=on_den,
        pending_count=pending,
        missed_count=missed,
        misses=tuple(misses),
    )
