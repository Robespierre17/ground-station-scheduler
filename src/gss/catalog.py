"""Read a gsda 1.1.0 timeline into offers a scheduler can price."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from importlib.resources import files
from pathlib import Path

from gsda.models import CanonicalDataset, Contact, ContactStatus, GroundStation
from gsda.service import load_dataset
from gsda.sites import resolve_site

from gss.assumptions import (
    ACTUALLY_MISSING_BYTES,
    MASK_DEG,
    MIN_BOOKING_DURATION_S,
    MIN_BOOKING_ELEVATION_DEG,
    NOMINAL_PLAYBACK_FRACTION,
    PLAN_PROVIDER,
)
from gss.models import Offer, Outage
from gss.pricing import is_payload, quote_contact

_NOT_AN_OFFER = frozenset({ContactStatus.CANCELLED, ContactStatus.FAILED_TO_SCHEDULE})


@dataclass(frozen=True)
class Antenna:
    """One aperture, plus the site it stands on."""

    station_id: str
    label: str
    antenna: str
    antenna_key: str
    site_id: str
    site_name: str
    network: str


@dataclass(frozen=True)
class Catalog:
    """The week, the offers, and the figures the other tools already published."""

    operator: str
    start: datetime
    stop: datetime
    offers: tuple[Offer, ...]
    outages: tuple[Outage, ...]
    antennas: tuple[Antenna, ...]
    loss_bytes: float
    conflict_seconds: float
    maintenance_collisions: int
    portal_pairs: int
    commercial_pairs: int

    @property
    def week_label(self) -> str:
        end = self.stop - timedelta(days=1)
        return f"{self.start.day} {self.start:%b} - {end.day} {end:%b %Y}"


def packaged_timeline_bytes() -> bytes:
    """The vendored Helios merged timeline."""
    return files("gss.data").joinpath("helios-merged-timeline.json").read_bytes()


def load_timeline(source: Path | None = None) -> CanonicalDataset:
    """Read canonical JSON, or the vendored Helios week when ``source`` is omitted."""
    if source is None:
        return load_dataset(packaged_timeline_bytes())
    return load_dataset(source)


def load_catalog(source: Path | None = None) -> Catalog:
    """Build offers from a canonical timeline."""
    return catalog_from_dataset(load_timeline(source))


def catalog_from_dataset(dataset: CanonicalDataset) -> Catalog:
    """Price every commercial contact and copy the accounted week."""
    antennas = tuple(_antenna(station) for station in dataset.ground_stations)
    by_id = {item.station_id: item for item in antennas}
    names = {satellite.id: satellite.name for satellite in dataset.satellites}
    offers: list[Offer] = []
    for contact in dataset.contacts:
        if contact.provider == PLAN_PROVIDER or contact.status in _NOT_AN_OFFER:
            continue
        antenna = by_id.get(contact.ground_station_id)
        if antenna is None:
            continue
        offer = _offer(contact, antenna, names.get(contact.satellite_id, contact.satellite_id))
        if offer is None:
            continue
        offers.append(offer)
    offers.sort(key=lambda item: (item.aos, item.id))
    start, stop = _span(dataset)
    operator = next(
        (satellite.operator for satellite in dataset.satellites if satellite.operator),
        "Helios Imaging",
    )
    return Catalog(
        operator=operator or "Helios Imaging",
        start=start,
        stop=stop,
        offers=tuple(offers),
        outages=tuple(_outages(dataset, by_id)),
        antennas=antennas,
        loss_bytes=_lost_bytes(dataset),
        conflict_seconds=_conflict_seconds(dataset),
        maintenance_collisions=_maintenance_collisions(dataset),
        portal_pairs=_portal_pairs(dataset),
        commercial_pairs=_commercial_pairs(offers),
    )


def antenna_key(station: GroundStation) -> str:
    """Comparable aperture token. ``SG-42`` and ``SVALSAT-SG-42`` share ``SG42``."""
    raw = station.antenna or station.site_code or station.name
    return raw.upper().replace("-", "").replace(" ", "")


def _antenna(station: GroundStation) -> Antenna:
    site = resolve_site(station)
    site_id = site.id if site is not None else station.id
    site_name = site.name if site is not None else station.name
    key = antenna_key(station)
    antenna = station.antenna or station.site_code or station.name
    label = f"{site_name} {station.antenna}" if station.antenna else station.name
    return Antenna(
        station_id=station.id,
        label=label,
        antenna=antenna,
        antenna_key=key,
        site_id=site_id,
        site_name=site_name,
        network=station.network,
    )


def _offer(contact: Contact, antenna: Antenna, satellite_name: str) -> Offer | None:
    elevation = contact.max_elevation_deg
    if elevation is not None and elevation < MASK_DEG:
        return None
    band = contact.band.value if contact.band is not None else ""
    rate = float(contact.downlink_rate_bps or 0.0)
    payload = is_payload(band or None, rate)
    if elevation is None:
        fraction = NOMINAL_PLAYBACK_FRACTION if payload else 0.0
        elevation = MIN_BOOKING_ELEVATION_DEG
    elif not payload:
        fraction = 0.0
    else:
        # The provider window already starts at the mask. Successful passes in the
        # fixture land near 90% of that window, including passes that peak under 10°.
        fraction = NOMINAL_PLAYBACK_FRACTION
    duration = (contact.planned_los - contact.planned_aos).total_seconds()
    priced = quote_contact(contact.provider, payload, duration)
    if contact.status in (ContactStatus.COMPLETED, ContactStatus.PARTIAL, ContactStatus.FAILED):
        received: float | None = float(contact.data_volume_bytes or 0.0)
    else:
        received = None
    below = duration < MIN_BOOKING_DURATION_S or float(elevation) < MIN_BOOKING_ELEVATION_DEG
    return Offer(
        id=contact.id,
        satellite_id=contact.satellite_id,
        satellite_name=satellite_name,
        provider=contact.provider,
        station_id=antenna.station_id,
        station_label=antenna.label,
        site_id=antenna.site_id,
        site_name=antenna.site_name,
        antenna=antenna.antenna,
        band=band or "?",
        rate_bps=rate,
        elevation_deg=float(elevation),
        aos=contact.planned_aos,
        los=contact.planned_los,
        group_id=contact.pass_group_id or contact.id,
        payload=payload and fraction > 0 and rate > 0,
        price_usd=priced.usd,
        price_basis=priced.basis,
        usd_per_min=priced.usd_per_min,
        byte_rate=(fraction * rate / 8.0) if payload else 0.0,
        status=contact.status.value,
        below_booking_minimum=below,
        received_bytes=received,
    )


def _outages(dataset: CanonicalDataset, antennas: dict[str, Antenna]) -> list[Outage]:
    rows: list[Outage] = []
    for outage in dataset.station_outages:
        antenna = antennas.get(outage.ground_station_id)
        if antenna is None:
            continue
        rows.append(
            Outage(
                id=outage.id,
                station_id=outage.ground_station_id,
                site_id=antenna.site_id,
                antenna_key=antenna.antenna_key,
                start=outage.start,
                end=outage.end,
                reason=outage.reason or "maintenance",
            )
        )
    return rows


def same_aperture(offer: Offer, outage: Outage, antennas: tuple[Antenna, ...]) -> bool:
    """True when the offer and the outage name the same dish."""
    if offer.site_id != outage.site_id:
        return False
    offer_key = next(
        (item.antenna_key for item in antennas if item.station_id == offer.station_id),
        "",
    )
    if not offer_key or not outage.antenna_key:
        return False
    longer = outage.antenna_key
    shorter = offer_key
    return shorter == longer or longer.endswith(shorter) or shorter.endswith(longer)


def hits_outage(
    offer: Offer, outages: tuple[Outage, ...], antennas: tuple[Antenna, ...]
) -> Outage | None:
    """The outage this window clips, if any."""
    for outage in outages:
        if not same_aperture(offer, outage, antennas):
            continue
        if offer.aos < outage.end and offer.los > outage.start:
            return outage
    return None


def _span(dataset: CanonicalDataset) -> tuple[datetime, datetime]:
    instants: list[datetime] = []
    for contact in dataset.contacts:
        instants.extend((contact.planned_aos, contact.planned_los))
    for outage in dataset.station_outages:
        instants.extend((outage.start, outage.end))
    first = min(instants).astimezone(UTC)
    last = max(instants).astimezone(UTC)
    start = first.replace(hour=0, minute=0, second=0, microsecond=0)
    stop = last.replace(hour=0, minute=0, second=0, microsecond=0)
    if stop < last:
        stop += timedelta(days=1)
    return start, stop


def _lost_bytes(dataset: CanonicalDataset) -> float:
    lost = 0.0
    for contact in dataset.contacts:
        if contact.status not in (ContactStatus.FAILED, ContactStatus.PARTIAL):
            continue
        if contact.downlink_rate_bps is None:
            continue
        duration = (contact.planned_los - contact.planned_aos).total_seconds()
        capacity = contact.downlink_rate_bps * duration / 8.0
        lost += max(0.0, capacity - float(contact.data_volume_bytes or 0))
    return lost


def _conflict_seconds(dataset: CanonicalDataset) -> float:
    from gsda.models import OverlapDisposition, OverlapKind

    return sum(
        overlap.overlap_seconds
        for overlap in dataset.overlaps
        if (
            overlap.kind is OverlapKind.STATION_CONFLICT
            and overlap.disposition is OverlapDisposition.CONFLICT
        )
    )


def _maintenance_collisions(dataset: CanonicalDataset) -> int:
    from gsda.models import Commitment, OverlapKind

    by_id = {contact.id: contact for contact in dataset.contacts}
    hits: set[str] = set()
    for overlap in dataset.overlaps:
        if overlap.kind is not OverlapKind.OUTAGE_COLLISION or not overlap.contact_ids:
            continue
        contact = by_id.get(overlap.contact_ids[0])
        if contact is not None and contact.commitment is Commitment.COMMITTED:
            hits.add(contact.id)
    return len(hits)


def _portal_pairs(dataset: CanonicalDataset) -> int:
    """gsda's paid-twice row count: two providers, including the operator plan."""
    grouped: dict[str, list[Contact]] = {}
    for contact in dataset.contacts:
        if contact.pass_group_id:
            grouped.setdefault(contact.pass_group_id, []).append(contact)
    count = 0
    for members in grouped.values():
        booked = [item for item in members if item.status not in _NOT_AN_OFFER]
        if len({item.provider for item in booked}) >= 2:
            count += 1
    return count


def _commercial_pairs(offers: list[Offer]) -> int:
    """Two commercial invoices on one pass that meets the booking minimum."""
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


def missing_bytes_note() -> float:
    """The replay's published hole. Not derived from this process."""
    return ACTUALLY_MISSING_BYTES
