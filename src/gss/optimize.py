"""Choose a cost-effective plan and score it against the baselines."""

from __future__ import annotations

from collections import defaultdict
from datetime import datetime, timedelta

from gss.assumptions import (
    ACTUALLY_MISSING_BYTES,
    INITIAL_FILL_FRACTION,
    RECORDER_MARGIN,
    REMAINDER_MIN_S,
    SETUP_SECONDS,
    SSR_CAPACITY_BYTES,
    TEARDOWN_SECONDS,
    TTC_BIN_SECONDS,
    TURNAROUND_SECONDS,
    assumption_lines,
)
from gss.catalog import Antenna, Catalog, hits_outage
from gss.formatutil import gb, money
from gss.models import (
    Accounted,
    Decision,
    DutyCase,
    Offer,
    Outage,
    Plan,
    PlanScore,
    Report,
    SatEnd,
    Saving,
)
from gss.simulate import (
    SatSim,
    keeps_dish,
    overlap_seconds,
    paid_twice,
    simulate_satellite,
    station_conflict_seconds,
)

_INIT = INITIAL_FILL_FRACTION * SSR_CAPACITY_BYTES
_KIND_ORDER = {"swap": 0, "move": 1, "outage": 2, "drop": 3, "keep": 4, "ttc": 5}


def build_report(
    catalog: Catalog,
    *,
    collect_duty: float = 1.0,
    alternate_duty: float | None = 0.6,
    max_latency_hours: float | None = None,
) -> Report:
    """Recommended plan, the isolating baselines, and an optional lower duty."""
    if collect_duty <= 0:
        raise ValueError("collect duty must be > 0")
    if max_latency_hours is not None and max_latency_hours <= 0:
        raise ValueError("max latency must be > 0")
    report = _assemble(catalog, collect_duty, max_latency_hours)
    if alternate_duty is not None and alternate_duty != collect_duty and collect_duty == 1.0:
        other = _assemble(catalog, alternate_duty, None)
        report.duty_case = _duty_case(other, alternate_duty, None)
        capped = _assemble(catalog, alternate_duty, 4.0)
        report.duty_capped = _duty_case(capped, alternate_duty, 4.0)
    return report


def _duty_case(report: Report, duty: float, cap_hours: float | None) -> DutyCase:
    booked = _score(report, "booked")
    recommended = _score(report, "recommended")
    return DutyCase(
        duty=duty,
        booked_cost_usd=booked.cost_usd,
        recommended_cost_usd=recommended.cost_usd,
        booked_passes=booked.passes,
        recommended_passes=recommended.passes,
        unbought_passes=booked.passes - recommended.passes,
        recommended_delivered_bytes=recommended.delivered_bytes,
        booked_latency_seconds=booked.latency_seconds,
        recommended_latency_seconds=recommended.latency_seconds,
        booked_ontime_fraction=booked.ontime_fraction,
        recommended_ontime_fraction=recommended.ontime_fraction,
        latency_cap_hours=cap_hours,
    )


def _score(report: Report, key: str) -> PlanScore:
    for plan in report.plans:
        if plan.key == key:
            return plan
    raise KeyError(key)


def _assemble(catalog: Catalog, collect_duty: float, max_latency_hours: float | None) -> Report:
    plans = build_plans(catalog, collect_duty=collect_duty, max_latency_hours=max_latency_hours)
    scores = [score_plan(catalog, plan, collect_duty=collect_duty) for plan in plans]
    recommended = next(plan for plan in plans if plan.key == "recommended")
    booked_score = next(item for item in scores if item.key == "booked")
    rec_score = next(item for item in scores if item.key == "recommended")
    return Report(
        operator=catalog.operator,
        week_label=catalog.week_label,
        plans=scores,
        decisions=[item.text for item in recommended.decisions],
        accounted=Accounted(
            loss_bytes=catalog.loss_bytes,
            conflict_seconds=catalog.conflict_seconds,
            maintenance_collisions=catalog.maintenance_collisions,
            portal_pairs=catalog.portal_pairs,
            commercial_pairs=catalog.commercial_pairs,
            actually_missing_bytes=ACTUALLY_MISSING_BYTES,
        ),
        assumptions=assumption_lines(),
        meets_demand=_fleet_meets(catalog, recommended, collect_duty),
        savings=_savings(catalog.offers, recommended.offers, booked_score, rec_score),
        below_pair_test=sum(1 for offer in catalog.offers if offer.below_pair_test),
        pair_test_unbought=_pair_test_unbought(catalog.offers, recommended.offers),
        aws_only_note=_aws_note(catalog, collect_duty),
    )


def build_plans(
    catalog: Catalog,
    *,
    collect_duty: float = 1.0,
    max_latency_hours: float | None = None,
) -> list[Plan]:
    """Recommended plan plus baselines that each change one decision."""
    recommended = _recommend(catalog, collect_duty, max_latency_hours)
    booked = Plan(
        key="booked",
        label="Booked",
        blurb="Every commercial contact on the portals, including both invoices and every S-band pass.",
        offers=catalog.offers,
    )
    payload = [offer for offer in catalog.offers if offer.payload]
    winners, _notes = _one_invoice(payload)
    one_invoice = Plan(
        key="one-invoice",
        label="One invoice",
        blurb="One commercial invoice per visibility. Every pass stays, including the Troll conflict.",
        offers=_sorted((*winners, *(offer for offer in catalog.offers if not offer.payload))),
    )
    ttc, _ttc_notes = _select_ttc(list(catalog.offers), catalog)
    cadence = Plan(
        key="cadence",
        label="S-band cadence",
        blurb="Every X-band contact. S-band thinned to one contact per satellite per 6 h.",
        offers=_sorted((*ttc, *(offer for offer in catalog.offers if offer.band != "S"))),
    )
    return [recommended, booked, one_invoice, cadence]


def score_plan(catalog: Catalog, plan: Plan, *, collect_duty: float = 1.0) -> PlanScore:
    """Cost, delivery, conflicts, and latency for one plan."""
    delivered = 0.0
    realized = 0.0
    overflow = 0.0
    end = 0.0
    peak = 0.0
    lat_num = 0.0
    lat_den = 0.0
    on_num = 0.0
    on_den = 0.0
    pending = 0
    missed = 0
    ends: list[SatEnd] = []
    for name in _names(catalog):
        sat_offers = [offer for offer in plan.offers if offer.satellite_name == name]
        stats = simulate_satellite(
            name,
            sat_offers,
            plan.offers,
            catalog.start,
            catalog.stop,
            collect_duty=collect_duty,
        )
        hindsight = simulate_satellite(
            name,
            sat_offers,
            plan.offers,
            catalog.start,
            catalog.stop,
            collect_duty=collect_duty,
            realized=True,
        )
        delivered += stats.delivered_bytes
        realized += hindsight.delivered_bytes
        overflow += stats.overflow_bytes
        end += stats.end_bytes
        peak = max(peak, stats.peak_bytes)
        lat_num += stats.latency_numerator
        lat_den += stats.latency_denominator
        on_num += stats.ontime_numerator
        on_den += stats.ontime_denominator
        pending += stats.pending_count
        missed += stats.missed_count
        ends.append(SatEnd(name=name, end_bytes=stats.end_bytes))
    payload = sum(1 for offer in plan.offers if offer.payload)
    ttc = sum(1 for offer in plan.offers if offer.band == "S")
    latency = lat_num / lat_den if lat_den else 0.0
    ontime = on_num / on_den if on_den else 1.0
    return PlanScore(
        key=plan.key,
        label=plan.label,
        blurb=plan.blurb,
        cost_usd=sum(offer.price_usd for offer in plan.offers),
        delivered_bytes=delivered,
        overflow_bytes=overflow,
        conflict_seconds=station_conflict_seconds(plan.offers),
        paid_twice=paid_twice(plan.offers),
        outage_overlaps=_outage_overlaps(plan.offers, catalog),
        latency_seconds=latency,
        ontime_fraction=ontime,
        missed_count=missed,
        pending_count=pending,
        passes=len(plan.offers),
        payload_passes=payload,
        ttc_passes=ttc,
        peak_bytes=peak,
        end_bytes=end,
        realized_bytes=realized,
        ends=ends,
    )


def _recommend(catalog: Catalog, collect_duty: float, max_latency_hours: float | None) -> Plan:
    decisions: list[Decision] = []
    trimmed, trim_notes = _trim_outages(catalog.offers, catalog)
    decisions.extend(trim_notes)
    ttc, ttc_notes = _select_ttc(trimmed, catalog)
    decisions.extend(ttc_notes)
    payload = [offer for offer in trimmed if offer.payload]
    winners, swap_notes = _one_invoice(payload)
    decisions.extend(swap_notes)
    moved, move_notes = _resolve_conflicts(winners, ttc, catalog)
    decisions.extend(move_notes)
    kept, drop_notes = _drop_spare(moved, ttc, catalog, collect_duty, max_latency_hours)
    decisions.extend(drop_notes)
    dead = [offer for offer in catalog.offers if offer.band == "X" and not offer.payload]
    if dead:
        decisions.append(Decision("drop", _mask_text(dead)))
    decisions.sort(key=lambda item: _KIND_ORDER.get(item.kind, 9))
    offers = tuple(sorted((*kept, *ttc), key=lambda item: (item.aos, item.id)))
    return Plan(
        key="recommended",
        label="Recommended",
        blurb=(
            "One invoice per visibility, the free dish on the conflict, "
            "maintenance respected, spare passes left unbought."
        ),
        offers=offers,
        decisions=tuple(decisions),
    )


def _sorted(offers: tuple[Offer, ...] | list[Offer]) -> tuple[Offer, ...]:
    return tuple(sorted(offers, key=lambda item: (item.aos, item.id)))


def _root(offer_id: str) -> str:
    return offer_id.split(":on:")[0].split(":open")[0]


def _trim_outages(
    offers: tuple[Offer, ...], catalog: Catalog
) -> tuple[list[Offer], list[Decision]]:
    kept: list[Offer] = []
    notes: list[Decision] = []
    for offer in offers:
        outage = hits_outage(offer, catalog.outages, catalog.antennas)
        if outage is None:
            kept.append(offer)
            continue
        window = _open_piece(offer, outage)
        if window is None:
            notes.append(Decision("outage", _covered_text(offer, outage)))
            continue
        aos, los = window
        if (los - aos).total_seconds() + 1e-6 < REMAINDER_MIN_S:
            notes.append(Decision("outage", _covered_text(offer, outage)))
            continue
        if aos == offer.aos and los == offer.los:
            kept.append(offer)
            continue
        trimmed = offer.with_window(aos, los, new_id=f"{offer.id}:open")
        notes.append(Decision("outage", _trim_text(offer, trimmed, outage)))
        kept.append(trimmed)
    return kept, notes


def _open_piece(offer: Offer, outage: Outage) -> tuple[datetime, datetime] | None:
    pieces: list[tuple[datetime, datetime]] = []
    if offer.aos < outage.start:
        pieces.append((offer.aos, min(offer.los, outage.start)))
    if offer.los > outage.end:
        pieces.append((max(offer.aos, outage.end), offer.los))
    useful = [(start, end) for start, end in pieces if end > start]
    if not useful:
        return None
    return max(useful, key=lambda item: (item[1] - item[0]).total_seconds())


def _select_ttc(offers: list[Offer], catalog: Catalog) -> tuple[list[Offer], list[Decision]]:
    sband = [offer for offer in offers if offer.band == "S"]
    kept: list[Offer] = []
    seen: set[str] = set()
    gaps = 0
    bins = int((catalog.stop - catalog.start).total_seconds() // TTC_BIN_SECONDS)
    names = sorted({offer.satellite_name for offer in sband})
    for name in names:
        mine = [offer for offer in sband if offer.satellite_name == name]
        for index in range(bins):
            begin = catalog.start + timedelta(seconds=index * TTC_BIN_SECONDS)
            end = begin + timedelta(seconds=TTC_BIN_SECONDS)
            candidates = [
                offer
                for offer in mine
                if offer.aos < end
                and offer.los > begin
                and hits_outage(offer, catalog.outages, catalog.antennas) is None
            ]
            if not candidates:
                gaps += 1
                continue
            high = [offer for offer in candidates if offer.elevation_deg >= 10]
            pool = high or candidates
            best = min(pool, key=lambda item: (item.price_usd, -item.elevation_deg, item.id))
            if best.id not in seen:
                kept.append(best)
                seen.add(best.id)
    cost = sum(offer.price_usd for offer in kept)
    full = sum(offer.price_usd for offer in sband)
    gap_text = f" {gaps} bins have no S-band contact." if gaps else ""
    note = Decision(
        "ttc",
        (
            f"S-band keeps {len(kept)} of {len(sband)} contacts, one per satellite per "
            f"{TTC_BIN_SECONDS / 3600:.0f} h when the catalog has one above 10°. "
            f"{money(cost)} instead of {money(full)}.{gap_text}"
        ),
    )
    return kept, [note]


def _one_invoice(payload: list[Offer]) -> tuple[list[Offer], list[Decision]]:
    grouped: dict[str, list[Offer]] = defaultdict(list)
    for offer in payload:
        grouped[offer.group_id].append(offer)
    winners: list[Offer] = []
    notes: list[Decision] = []
    ordered = sorted(grouped.values(), key=lambda members: min(item.aos for item in members))
    for members in ordered:
        ranked = sorted(
            members, key=lambda item: (item.dollars_per_gb(), -item.expected_bytes, item.id)
        )
        winners.append(ranked[0])
        for other in ranked[1:]:
            notes.append(Decision("swap", _swap_text(ranked[0], other)))
    return winners, notes


def _resolve_conflicts(
    payload: list[Offer],
    ttc: list[Offer],
    catalog: Catalog,
) -> tuple[list[Offer], list[Decision]]:
    selected = [*payload, *ttc]
    notes: list[Decision] = []
    limit = len(selected) + 2
    steps = 0
    while True:
        pair = _first_conflict(selected)
        if pair is None:
            break
        steps += 1
        if steps > limit:
            raise RuntimeError("station conflicts did not converge")
        left, right = pair
        lower = right if keeps_dish(left, right) else left
        higher = left if lower is right else right
        if not lower.payload:
            selected = [offer for offer in selected if offer.id != lower.id]
            notes.append(Decision("move", _drop_conflict_text(lower, higher)))
            continue
        sibling = _free_sibling(lower, selected, catalog)
        if sibling is None:
            selected = [offer for offer in selected if offer.id != lower.id]
            notes.append(Decision("move", _drop_conflict_text(lower, higher)))
            continue
        moved = lower.on_antenna(
            station_id=sibling.station_id,
            station_label=sibling.label,
            antenna=sibling.antenna,
            new_id=f"{lower.id}:on:{sibling.antenna}",
        )
        selected = [moved if offer.id == lower.id else offer for offer in selected]
        notes.append(Decision("move", _move_text(lower, higher, moved)))
    kept = [offer for offer in selected if offer.payload]
    return kept, notes


def _drop_spare(
    payload: list[Offer],
    ttc: list[Offer],
    catalog: Catalog,
    collect_duty: float,
    max_latency_hours: float | None,
) -> tuple[list[Offer], list[Decision]]:
    max_latency_s = None if max_latency_hours is None else max_latency_hours * 3600.0
    by_sat: dict[str, list[Offer]] = defaultdict(list)
    for offer in payload:
        by_sat[offer.satellite_name].append(offer)
    if max_latency_s is None:
        kept, dropped, refused = _drop_uncapped(by_sat, ttc, catalog, collect_duty)
    else:
        kept, dropped, refused = _drop_capped(by_sat, ttc, catalog, collect_duty, max_latency_s)
    notes: list[Decision] = []
    if dropped:
        notes.append(Decision("drop", _drop_text(dropped)))
    if refused is not None:
        notes.append(Decision("keep", _keep_text(refused)))
    return kept, notes


def _drop_uncapped(
    by_sat: dict[str, list[Offer]],
    ttc: list[Offer],
    catalog: Catalog,
    collect_duty: float,
) -> tuple[list[Offer], list[Offer], Offer | None]:
    kept: list[Offer] = []
    dropped: list[Offer] = []
    refused: Offer | None = None
    for name in sorted(by_sat):
        current = list(by_sat[name])
        others = [offer for sat, rows in by_sat.items() if sat != name for offer in rows]
        floor = _sat_stats(name, current, [*current, *others, *ttc], catalog, collect_duty)
        worst = sorted(current, key=lambda item: (-item.dollars_per_gb(), item.aos, item.id))
        for offer in worst:
            trial = [item for item in current if item.id != offer.id]
            stats = _sat_stats(name, trial, [*trial, *others, *ttc], catalog, collect_duty)
            if _still_healthy(stats, floor):
                current = trial
                dropped.append(offer)
            elif refused is None:
                refused = offer
        kept.extend(current)
    return kept, dropped, refused


def _drop_capped(
    by_sat: dict[str, list[Offer]],
    ttc: list[Offer],
    catalog: Catalog,
    collect_duty: float,
    max_latency_s: float,
) -> tuple[list[Offer], list[Offer], Offer | None]:
    """Drop the worst gigabytes while the fleet latency stays under the cap."""
    current = {name: list(rows) for name, rows in by_sat.items()}
    floors = {
        name: _sat_stats(name, rows, [*rows, *ttc, *_others(by_sat, name)], catalog, collect_duty)
        for name, rows in by_sat.items()
    }
    pool = sorted(
        (offer for rows in by_sat.values() for offer in rows),
        key=lambda item: (-item.dollars_per_gb(), item.aos, item.id),
    )
    dropped: list[Offer] = []
    refused: Offer | None = None
    for offer in pool:
        name = offer.satellite_name
        if offer not in current[name]:
            continue
        trial = [item for item in current[name] if item.id != offer.id]
        plan_trial = [
            item for sat, rows in current.items() for item in (trial if sat == name else rows)
        ]
        plan_trial.extend(ttc)
        stats = _sat_stats(name, trial, plan_trial, catalog, collect_duty)
        if (
            _still_healthy(stats, floors[name])
            and _fleet_latency(catalog, plan_trial, collect_duty) <= max_latency_s
        ):
            current[name] = trial
            dropped.append(offer)
        elif refused is None:
            refused = offer
    kept = [offer for rows in current.values() for offer in rows]
    return kept, dropped, refused


def _others(by_sat: dict[str, list[Offer]], name: str) -> list[Offer]:
    return [offer for sat, rows in by_sat.items() if sat != name for offer in rows]


def _fleet_latency(catalog: Catalog, plan: list[Offer], collect_duty: float) -> float:
    numerator = 0.0
    denominator = 0.0
    for name in _names(catalog):
        sat_offers = [offer for offer in plan if offer.satellite_name == name]
        stats = _sat_stats(name, sat_offers, plan, catalog, collect_duty)
        numerator += stats.latency_numerator
        denominator += stats.latency_denominator
    if denominator <= 0:
        return 0.0
    return numerator / denominator


def _pair_test_unbought(booked: tuple[Offer, ...], recommended: tuple[Offer, ...]) -> int:
    kept = {_root(offer.id) for offer in recommended}
    return sum(1 for offer in booked if offer.below_pair_test and offer.id not in kept)


def _sat_stats(
    name: str,
    sat_offers: list[Offer],
    plan: list[Offer],
    catalog: Catalog,
    collect_duty: float,
) -> SatSim:
    return simulate_satellite(
        name,
        sat_offers,
        plan,
        catalog.start,
        catalog.stop,
        collect_duty=collect_duty,
    )


def _still_healthy(stats: SatSim, floor: SatSim) -> bool:
    return (
        stats.overflow_bytes <= 1e6
        and stats.end_bytes <= _INIT + 1e6
        and stats.peak_bytes <= RECORDER_MARGIN * SSR_CAPACITY_BYTES + 1e6
        and stats.ontime_fraction + 1e-9 >= floor.ontime_fraction - 0.002
    )


def _fleet_meets(catalog: Catalog, plan: Plan, collect_duty: float) -> bool:
    for name in _names(catalog):
        sat_offers = [offer for offer in plan.offers if offer.satellite_name == name]
        stats = simulate_satellite(
            name,
            sat_offers,
            plan.offers,
            catalog.start,
            catalog.stop,
            collect_duty=collect_duty,
        )
        if stats.overflow_bytes > 1e6 or stats.end_bytes > _INIT + 1e6:
            return False
    return True


def _names(catalog: Catalog) -> list[str]:
    return sorted({offer.satellite_name for offer in catalog.offers})


def _outage_overlaps(offers: tuple[Offer, ...] | list[Offer], catalog: Catalog) -> int:
    return sum(
        1 for offer in offers if hits_outage(offer, catalog.outages, catalog.antennas) is not None
    )


def _first_conflict(offers: list[Offer]) -> tuple[Offer, Offer] | None:
    rows = sorted(offers, key=lambda item: (item.aos, item.id))
    for index, left in enumerate(rows):
        for right in rows[index + 1 :]:
            if right.aos >= left.los:
                break
            same_dish = (
                left.station_id == right.station_id and left.satellite_id != right.satellite_id
            )
            if same_dish and overlap_seconds(left, right) > 0:
                return left, right
    return None


def _free_sibling(offer: Offer, selected: list[Offer], catalog: Catalog) -> Antenna | None:
    mine = next(item for item in catalog.antennas if item.station_id == offer.station_id)
    siblings = [
        item
        for item in catalog.antennas
        if item.site_id == mine.site_id
        and item.network == mine.network
        and item.station_id != mine.station_id
    ]
    for sibling in sorted(siblings, key=lambda item: item.antenna):
        if _dish_free(sibling.station_id, offer, selected):
            return sibling
    return None


def _dish_free(station_id: str, offer: Offer, selected: list[Offer]) -> bool:
    for other in selected:
        if other.station_id != station_id or other.id == offer.id:
            continue
        if _separation(offer, other) < TURNAROUND_SECONDS:
            return False
    return True


def _separation(left: Offer, right: Offer) -> float:
    if left.los <= right.aos:
        return (right.aos - left.los).total_seconds()
    if right.los <= left.aos:
        return (left.aos - right.los).total_seconds()
    return -1.0


def _stamp(offer: Offer) -> str:
    return f"{offer.aos.day} {offer.aos:%b %H:%MZ}"


def _swap_text(chosen: Offer, rejected: Offer) -> str:
    later = ""
    if chosen.status == "failed":
        later = (
            " This contact later failed carrier lock. The other network's report of the "
            "same visibility completed. That outcome is not an input."
        )
    elif rejected.status == "failed":
        later = (
            " The rejected contact later failed carrier lock. Expected yield, not that "
            "outcome, is what the choice uses."
        )
    inset = ""
    providers = {chosen.provider, rejected.provider}
    aws_shorter = abs(chosen.duration_s - rejected.duration_s) >= 20
    if providers == {"aws-ground-station", "ksat"} and aws_shorter:
        inset = (
            " The AWS window is the reservation, inset from AOS and LOS, so it is "
            "shorter than the KSAT AOS pair."
        )
    return (
        f"{chosen.satellite_name} at {chosen.site_name} {_stamp(chosen)}: "
        f"{_network(chosen)} is {money(chosen.price_usd)} for {gb(chosen.expected_bytes)} "
        f"expected ({money(chosen.dollars_per_gb())}/GB, {chosen.price_basis}). "
        f"{_network(rejected)} is {money(rejected.price_usd)} for {gb(rejected.expected_bytes)} "
        f"({money(rejected.dollars_per_gb())}/GB, {rejected.price_basis}). "
        f"One invoice, the better gigabyte.{inset}{later}"
    )


def _move_text(lower: Offer, higher: Offer, moved: Offer) -> str:
    shared = overlap_seconds(lower, higher)
    withheld = lower.byte_rate * shared
    return (
        f"{higher.station_label} is double-booked {_stamp(higher)}. "
        f"{higher.satellite_name} at {higher.elevation_deg:.1f}° keeps the dish. "
        f"{lower.satellite_name} at {lower.elevation_deg:.1f}° would lose {gb(withheld)} "
        f"during the {shared:.0f} s overlap. "
        f"{lower.satellite_name} moves to {moved.station_label}. "
        f"The dish is free, including {SETUP_SECONDS / 60:.0f} min of setup and "
        f"{TEARDOWN_SECONDS / 60:.0f} min of teardown. Same AOS and LOS."
    )


def _drop_conflict_text(lower: Offer, higher: Offer) -> str:
    return (
        f"{lower.station_label} cannot take both spacecraft {_stamp(lower)}, "
        f"and no sibling dish is free. {lower.satellite_name} at {lower.elevation_deg:.1f}° "
        f"is dropped. {higher.satellite_name} at {higher.elevation_deg:.1f}° stays."
    )


def _drop_text(dropped: list[Offer]) -> str:
    cost = sum(offer.price_usd for offer in dropped)
    nbytes = sum(offer.expected_bytes for offer in dropped)
    return (
        f"{len(dropped)} passes the recorder does not need, the lowest-yield per dollar "
        f"among the 150 Mbit/s contacts. {money(cost)} for {gb(nbytes)}."
    )


def _keep_text(offer: Offer) -> str:
    return (
        f"{offer.satellite_name} {offer.station_label} {_stamp(offer)} stays at "
        f"{money(offer.dollars_per_gb())}/GB, {offer.elevation_deg:.1f}°. "
        "Dropping it would push the recorder above its starting fill or miss a deadline. "
        "A cheaper pass on the other side of the orbit does not cover this one."
    )


def _trim_text(original: Offer, trimmed: Offer, outage: Outage) -> str:
    return (
        f"{original.station_label} maintenance {outage.start:%d %b %H:%MZ}-{outage.end:%H:%MZ}. "
        f"{original.satellite_name} {_stamp(original)} is shortened to "
        f"{trimmed.aos:%H:%MZ}-{trimmed.los:%H:%MZ}, {money(trimmed.price_usd)} "
        f"instead of {money(original.price_usd)}. The accounted collision is the "
        "committed plan row, 84 s, which is not an invoice."
    )


def _mask_text(dead: list[Offer]) -> str:
    grouped: dict[str, list[Offer]] = defaultdict(list)
    for offer in dead:
        grouped[offer.group_id].append(offer)
    doubles = [
        members for members in grouped.values() if len({item.provider for item in members}) >= 2
    ]
    extra = ""
    if doubles:
        sample = min(doubles[0], key=lambda item: item.duration_s)
        extra = (
            f" One is {sample.satellite_name} at {sample.site_name} {_stamp(sample)}, "
            f"{sample.duration_s:.0f} s, invoiced by both networks."
        )
    cost = sum(offer.price_usd for offer in dead)
    return (
        f"{len(dead)} X-band passes sit on the 5° mask and have no expected yield "
        f"after acquisition. They are not bought. The booked plan pays {money(cost)} "
        f"for them.{extra}"
    )


def _covered_text(offer: Offer, outage: Outage) -> str:
    return (
        f"{offer.station_label} is inside maintenance "
        f"{outage.start:%d %b %H:%MZ}-{outage.end:%H:%MZ}. "
        f"{offer.satellite_name} {_stamp(offer)} is not bought."
    )


def _network(offer: Offer) -> str:
    if offer.provider == "aws-ground-station":
        return "AWS"
    if offer.provider == "ksat":
        return "KSAT"
    return offer.provider


def _savings(
    booked: tuple[Offer, ...],
    recommended: tuple[Offer, ...],
    booked_score: PlanScore,
    recommended_score: PlanScore,
) -> list[Saving]:
    """Split booked minus recommended into cadence, shorts, invoices, and trim."""
    rec_roots = {_root(offer.id) for offer in recommended}
    rec_by_root = {_root(offer.id): offer for offer in recommended}
    grouped: dict[str, list[Offer]] = defaultdict(list)
    for offer in booked:
        if offer.payload:
            grouped[offer.group_id].append(offer)
    rejected: set[str] = set()
    rejected_usd = 0.0
    for members in grouped.values():
        if len({item.provider for item in members}) < 2:
            continue
        chosen = min(
            members, key=lambda item: (item.dollars_per_gb(), -item.expected_bytes, item.id)
        )
        for other in members:
            if other.id == chosen.id:
                continue
            rejected.add(other.id)
            rejected_usd += other.price_usd
    trim_usd = 0.0
    trim_n = 0
    for root, offer in rec_by_root.items():
        if ":open" not in offer.id:
            continue
        original = next(item for item in booked if item.id == root)
        trim_usd += original.price_usd - offer.price_usd
        trim_n += 1
    cadence = [offer for offer in booked if offer.band == "S" and offer.id not in rec_roots]
    unbought = [
        offer
        for offer in booked
        if offer.payload and offer.id not in rejected and offer.id not in rec_roots
    ]
    unbought_usd = sum(offer.price_usd for offer in unbought)
    unbought_bytes = sum(offer.expected_bytes for offer in unbought)
    per_gb = unbought_usd / (unbought_bytes / 1e9) if unbought_bytes else 0.0
    ends = []
    for sat in recommended_score.ends:
        booked_end = next(item.end_bytes for item in booked_score.ends if item.name == sat.name)
        ends.append(f"{sat.name} ends at {gb(sat.end_bytes)} versus {gb(booked_end)} booked")
    end_text = "; ".join(ends)
    return [
        Saving(
            key="cadence",
            label="Command cadence",
            usd=sum(offer.price_usd for offer in cadence),
            detail=(
                f"{len(cadence)} S-band contacts not bought. Operator choice. "
                "This fixture books S and X as separate passes, about 85 min apart, "
                "so TT&C does not ride the payload contact. Not a network win."
            ),
        ),
        Saving(
            key="passes",
            label="Short passes left unbought",
            usd=unbought_usd,
            detail=(
                f"{len(unbought)} passes, {money(unbought_usd)} for {gb(unbought_bytes)} "
                f"at {money(per_gb)}/GB. Those bytes stay on the recorder ({end_text}). "
                "They are not lost."
            ),
        ),
        Saving(
            key="invoice",
            label="One invoice per visibility",
            usd=rejected_usd,
            detail=(
                "The dearer commercial invoice on each shared visibility. "
                "AWS Punta Arenas where that gigabyte is cheaper."
            ),
        ),
        Saving(
            key="trim",
            label="Maintenance trim",
            usd=trim_usd,
            detail=(
                f"{trim_n} pass shortened so it starts after the SG-42 outage. "
                "The accounted collision stays the committed plan row."
            ),
        ),
    ]


def _aws_note(catalog: Catalog, collect_duty: float) -> str:
    offers = tuple(offer for offer in catalog.offers if offer.provider == "aws-ground-station")
    plan = Plan(
        key="aws",
        label="AWS only",
        blurb="",
        offers=offers,
    )
    score = score_plan(catalog, plan, collect_duty=collect_duty)
    return (
        f"AWS alone is {score.passes} passes, {money(score.cost_usd)}, "
        f"{gb(score.delivered_bytes)} expected, {gb(score.overflow_bytes)} overflow. "
        "This timeline has no AWS polar site."
    )
