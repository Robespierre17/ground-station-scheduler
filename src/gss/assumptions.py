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

# Prior-orbit backlog deadline. Same 72 h the fleet simulator uses for that product.
# Deadline-first playback dumps a customer collect before this backlog.
PRIOR_DEADLINE_S = 72 * 3600.0

# Drop passes only while the recorder stays under this fraction of capacity.
RECORDER_MARGIN = 0.90
# A plan meets demand at or below this fill, not the 45% starting fill.
# When the booked week already ends higher, that end fill is the target.
BACKLOG_TARGET_FRACTION = 0.30
# A drop may stretch value-weighted latency by this fraction, and no more.
# A --max-latency-hours budget replaces it.
LATENCY_SLACK_FRACTION = 0.10
LATENCY_SLACK = 1.0 + LATENCY_SLACK_FRACTION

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


def assumption_lines(
    *,
    backlog_target: float = BACKLOG_TARGET_FRACTION,
    latency_slack: float = LATENCY_SLACK_FRACTION,
) -> list[str]:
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
            "A station conflict is gsda's: two spacecraft on one antenna, over "
            "setup_start to teardown_end when the file has those times, otherwise "
            "over the planned window. This timeline sets neither field. No pair on "
            "one antenna comes within 5 min without already overlapping, so the "
            "open conflict stays 482 s. A fixed 5 min pad is not that definition. "
            f"A move onto the sibling dish still needs {SETUP_SECONDS / 60:.0f} min of "
            f"setup and {TEARDOWN_SECONDS / 60:.0f} min of teardown, and the same AOS "
            "and LOS. The higher pass keeps the dish. The other keeps the seconds "
            "that do not overlap."
        ),
        (
            "SG-42 maintenance is 18 Jan 2027 04:00-05:00Z, the outage in the timeline. "
            "The accounted collision is the committed plan row, 84 s. The KSAT S-band "
            "on that dish starts inside the window. A recommended pass that clips an "
            "outage is shortened to the open minutes, or dropped if less than "
            f"{REMAINDER_MIN_S:.0f} s would remain."
        ),
        (
            "The demand is the week's collects. A plan meets demand when the recorder "
            "ends the week at or below "
            f"{backlog_target:.0%}, the operator's backlog target, not the "
            "starting fill. Nothing may overflow. When the booked week already ends "
            "above that, the target for that spacecraft is the booked end fill. "
            "Passes are dropped only while the end fill stays at or below the target, "
            f"the peak stays under {RECORDER_MARGIN:.0%} of capacity, the missed count "
            f"does not rise, and value-weighted latency stays within {latency_slack:.0%}. "
            "On-time is value-weighted. Customers rotate with the orbit "
            f"index: {customers}. Latency runs from the end of the collect to the "
            "playback that finishes it. Playback is earliest-deadline, not oldest-first. "
            f"The {INITIAL_FILL_FRACTION:.0%} initial fill is the replay's prior-orbit "
            f"backlog, kept so this repo does not invent a different recorder. It has a "
            f"{PRIOR_DEADLINE_S / 3600:.0f} h deadline, the fleet simulator's prior product, "
            "so it does not jump ahead of a customer collect. "
            "This repo plays back earliest-deadline-first; the fleet simulator compares "
            "oldest-first with value-first. The three are not interchangeable. "
            "A product whose deadline is after the week, and that is still aboard, is "
            "pending. It is not counted as missed. "
            f"--max-latency-hours replaces the {latency_slack:.0%} slack; "
            "it is a budget, not an extra guard."
        ),
        (
            "S-band and X-band in this fixture are separate bookings. All 109 S-band "
            "contacts are at Svalbard, and none overlaps a same-satellite X-band pass. "
            "The shortest gap is about 85 min. A real KSAT dish can carry TT&C on the "
            "X-band pass; this file does not, so folding them together would invent a "
            "contact. S-band cost is an operator cadence, one contact per satellite "
            f"per {TTC_BIN_SECONDS / 3600:.0f} h when the catalog has one at or above "
            "10°. It is not part of the network-choice saving. Bins with no S-band stay empty."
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
            "Baselines isolate one decision each. Booked is every commercial contact. "
            "One invoice keeps a single commercial provider on each visibility and "
            "still buys every pass, including the Troll conflict. S-band cadence keeps "
            "every X-band contact and thins only command passes. The recommendation "
            "does all three, moves the conflict onto the free dish, and leaves a pass "
            "unbought only while the recorder still ends at or below the backlog target. "
            "AWS alone is a footnote: this timeline has no AWS polar site. "
            "The search is greedy. It is not a claim of a global optimum. "
            "A collect duty below 1 scales the imaging volume and is a second scenario, "
            "not a change to the replay's 360 s collect."
        ),
    ]
