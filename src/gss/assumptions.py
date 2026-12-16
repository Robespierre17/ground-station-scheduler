"""Planning constants for the Helios week.

Orbit, recorder, and the booking minimum match satellite-incident-replay.
KSAT prices match the fictional contract in the fleet simulator. The AWS
Punta Arenas rate is the published on-demand price, not that contract.
"""

from __future__ import annotations

from datetime import datetime, timedelta

# ground-system-data-adapter commit that produced the vendored timeline.
GSDA_COMMIT = "21fe9a205c26ae861f5b4f455a2b3f4900d2a088"
GSDA_REPO = "https://github.com/Robespierre17/ground-system-data-adapter"

# Mean motion printed in scripts/generate_helios_week.py (15.05000000 rev/day).
MEAN_MOTION_REV_PER_DAY = 15.05
# HELIOS-2's mean anomaly is 8 degrees ahead of HELIOS-1 in that generator.
PHASE_DEG_BY_NAME = {"HELIOS-1": 0.0, "HELIOS-2": 8.0}

# Decimal SI, matching gsda's GB (10^9 bytes, not GiB).
SSR_CAPACITY_BYTES = 384_000_000_000
IMAGING_RATE_BPS = 400_000_000
COLLECT_SECONDS = 360.0
INITIAL_FILL_FRACTION = 0.45
# Successful fixture passes land near 90% of information-rate capacity.
NOMINAL_PLAYBACK_FRACTION = 0.90
# S-band TT&C in this timeline is 1.5 Mbit/s. Payload X-band is 150 or 320.
PAYLOAD_RATE_FLOOR_BPS = 10_000_000

PLAN_PROVIDER = "ccsds-simple-schedule"
# sire's rule for calling a second commercial invoice real.
MIN_BOOKING_DURATION_S = 120.0
MIN_BOOKING_ELEVATION_DEG = 10.0
# gsda site mask. A pass under this is not an offer.
MASK_DEG = 5.0

# Moving a pass onto the other dish. Same numbers as the replay.
SETUP_SECONDS = 180.0
TEARDOWN_SECONDS = 120.0
TURNAROUND_SECONDS = SETUP_SECONDS + TEARDOWN_SECONDS

# A shortened pass shorter than this is dropped. Acquisition would use it up.
REMAINDER_MIN_S = 60.0

# One S-band contact per satellite in each bin, when the catalog has one.
TTC_BIN_SECONDS = 6 * 3600.0

# Drop passes only while the recorder stays under this fraction of capacity.
RECORDER_MARGIN = 0.90

# Published by satellite-incident-replay. This tool does not recompute it.
ACTUALLY_MISSING_BYTES = 1.06e9

# AWS Price List offer AWSGroundStation, version 20260911124556,
# publication 2026-09-11, effective 2026-09-01. South America (São Paulo),
# usage type SAE1-PuntaArenas1-Contact-Wideband-Minute. On-demand.
# https://aws.amazon.com/ground-station/pricing/
AWS_PUNTA_ARENAS_WIDEBAND_USD_PER_MIN = 25.0
AWS_PUNTA_ARENAS_NARROWBAND_USD_PER_MIN = 15.0

# Fictional Helios contract. Same numbers as the fleet simulator.
# Not a KSAT quote and not a published tariff.
KSAT_X_USD_PER_MIN = 42.0
KSAT_S_USD_PER_MIN = 8.0

# Customers rotate with the orbit index. Same set as the fleet simulator.
# Value is a weight, not a price. Deadline is seconds after the collect ends.
CUSTOMERS: tuple[tuple[str, str, float, float], ...] = (
    ("aurora-agri", "Aurora Agri", 5.0, 6 * 3600.0),
    ("harbor-watch", "Harbor Watch", 3.0, 12 * 3600.0),
    ("atlas-map", "Atlas Map", 2.0, 24 * 3600.0),
    ("archive-coop", "Archive Co-op", 1.0, 72 * 3600.0),
)


def period_seconds() -> float:
    """Orbital period from the generator mean motion."""
    return 86400.0 / MEAN_MOTION_REV_PER_DAY


def customer_for_index(index: int) -> tuple[str, str, float, float]:
    """Customer id, name, value, deadline seconds. Index starts at zero."""
    if index < 0:
        raise ValueError("collect index must be >= 0")
    return CUSTOMERS[index % len(CUSTOMERS)]


def collects(
    satellite_name: str,
    start: datetime,
    stop: datetime,
) -> list[tuple[datetime, datetime, float, float, str]]:
    """Imaging collects in ``[start, stop)``.

    Each row is ``(start, end, value, deadline_seconds, customer_id)``.
    Phase is measured from ``start``, which is 00:00Z on the first day.
    """
    phase_deg = PHASE_DEG_BY_NAME.get(satellite_name, 0.0)
    moment = start + timedelta(seconds=phase_deg / 360.0 * period_seconds())
    period = timedelta(seconds=period_seconds())
    length = timedelta(seconds=COLLECT_SECONDS)
    rows: list[tuple[datetime, datetime, float, float, str]] = []
    index = 0
    while moment < stop:
        _cid, _name, value, deadline_s = customer_for_index(index)
        rows.append((moment, moment + length, value, deadline_s, _cid))
        index += 1
        moment += period
    return rows


def assumption_lines() -> list[str]:
    """Sentences printed by ``gss assumptions`` and copied into the page footer."""
    customers = ", ".join(
        f"{name} value {value:.0f} deadline {deadline / 3600:.0f} h"
        for _cid, name, value, deadline in CUSTOMERS
    )
    return [
        (
            "Times are UTC. Bytes are decimal. Rates are information rates. "
            "The timeline is gsda schema 1.1.0 from ground-system-data-adapter "
            f"commit {GSDA_COMMIT}."
        ),
        (
            "Orbit, recorder, and the 90% playback fraction are the replay's. "
            f"Mean motion {MEAN_MOTION_REV_PER_DAY:.2f} rev/day, period "
            f"{period_seconds() / 60:.2f} min. HELIOS-2 is 8 degrees ahead of HELIOS-1. "
            f"The recorder is {SSR_CAPACITY_BYTES / 1e9:.0f} GB with a "
            f"{INITIAL_FILL_FRACTION:.0%} initial fill, which is prior-orbit backlog, "
            "not a customer order. One 360 s collect per orbit at 400 Mbit/s. "
            "The recorder is dual-port: imaging and playback can run together. "
            "S-band does not move payload. No battery, thermal, or "
            "transmitter-current samples are invented."
        ),
        (
            "A pass under 5° is not an offer. At and above the mask the expected "
            "yield is 90% of the information rate over the provider's window, the "
            "same fraction the fixture uses for a successful pass. The 10° / 120 s "
            "rule is the replay's test for a second invoice, not a second mask. "
            "A short pass is a poor buy because of the one-minute billing minimum, "
            "not because the model zeroes the link."
        ),
        (
            "The operator CCSDS plan is not an invoice. A Svalbard plan row matched "
            "to one KSAT booking is one reservation. Paid twice means two commercial "
            "networks on one pass that lasts at least 120 s and reaches at least 10°. "
            "That count is 2. The portal summary still flags 11 rows; 8 of those are "
            "the plan matched to KSAT."
        ),
        (
            "KSAT prices are the fictional Helios contract from the fleet simulator: "
            f"${KSAT_X_USD_PER_MIN:.0f} per minute on X-band and "
            f"${KSAT_S_USD_PER_MIN:.0f} per minute on S-band, fractional minutes, "
            "one-minute minimum. They are not a KSAT tariff. "
            "AWS Punta Arenas is the published on-demand rate from the AWS Price List "
            "offer AWSGroundStation version 20260911124556 (effective 2026-09-01): "
            f"${AWS_PUNTA_ARENAS_WIDEBAND_USD_PER_MIN:.0f} per wideband minute and "
            f"${AWS_PUNTA_ARENAS_NARROWBAND_USD_PER_MIN:.0f} per narrowband minute "
            "at Punta Arenas 1, billed in whole minutes rounded up. "
            "The fleet simulator used a fictional $22 per minute and said it was not "
            "an AWS quote. This tool uses the published Punta Arenas wideband rate "
            "instead. The fixture's X-band contacts are priced as wideband; the file "
            "does not carry occupied bandwidth. Reserved-minute discounts are not applied."
        ),
        (
            "A station conflict is two spacecraft on one antenna at the same time. "
            "The higher pass keeps the dish. The other keeps only the seconds that "
            "do not overlap. "
            f"A move onto the sibling dish needs {SETUP_SECONDS / 60:.0f} min of setup "
            f"and {TEARDOWN_SECONDS / 60:.0f} min of teardown, and the same AOS and LOS: "
            "visibility belongs to the site. Passes already on a dish are not opened "
            "up to insert a gap the provider did not schedule."
        ),
        (
            "SG-42 maintenance is 18 Jan 2027 04:00-05:00Z, the outage in the timeline. "
            "The accounted collision is the committed plan row, 84 s. The KSAT S-band "
            "on that dish starts inside the window. A recommended pass that clips an "
            "outage is shortened to the open minutes, or dropped if less than "
            f"{REMAINDER_MIN_S:.0f} s would remain."
        ),
        (
            "The demand is the week's collects. A plan meets it when nothing overflows "
            "the recorder and the fill at the end of the week is no higher than the "
            f"starting fill. Passes are dropped only while that stays true, the peak "
            f"stays under {RECORDER_MARGIN:.0%} of capacity, and on-time value does "
            "not fall. On-time is value-weighted. Customers rotate with the orbit "
            f"index: {customers}. Latency runs from the end of the collect to the "
            "playback that finishes it. Oldest bytes leave first."
        ),
        (
            "S-band is a command cadence: one contact per satellite in each "
            f"{TTC_BIN_SECONDS / 3600:.0f} h bin, the cheapest pass at or above 10° "
            "when there is one. Bins with no S-band stay empty. That cadence is an "
            "assumption, not a number from the timeline."
        ),
        (
            "The planner uses expected yield, not the week's outcomes. The AWS "
            "Punta Arenas contact on 18 Jan later failed carrier lock, and two Troll "
            "TR-4 passes lost frame sync. Accounted loss stays "
            f"{25.33:.2f} GB. Actually missing stays "
            f"{ACTUALLY_MISSING_BYTES / 1e9:.2f} GB, the replay's Troll TR-4 holes. "
            "Those figures are not recomputed here."
        ),
        (
            "Cheapest-only keeps the lower invoice on every visibility and still buys "
            "every pass, including near-mask passes and the Troll conflict. KSAT-only "
            "drops AWS. AWS-only is the three Punta Arenas contacts in the file. "
            "The recommendation is one invoice per visibility, the move off the "
            "conflict, maintenance respected, and the passes the recorder does not need "
            "left unbought. It is a greedy pass over the catalog. It is not a claim "
            "of a global optimum."
        ),
    ]
