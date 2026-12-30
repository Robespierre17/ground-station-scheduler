"""Cross-network pass marketplace: catalog, skyfield visibility, and Best."""

from __future__ import annotations

import hashlib
import math
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from functools import cache

from skyfield.api import EarthSatellite, load, wgs84
from skyfield.timelib import Timescale

from gss.assumptions import (
    MASK_DEG,
    MIN_BOOKING_DURATION_S,
    NOMINAL_PLAYBACK_FRACTION,
)
from gss.formatutil import gb, money
from gss.pricing import AWS_PROVIDER, Quote, quote_aws_station, quote_contact

# Demo clock for Commercial Space Week. Passes are upcoming from this instant.
MARKET_NOW = datetime(2027, 1, 11, 0, 0, tzinfo=UTC)
LOOKAHEAD = timedelta(hours=48)

X_RATE_BPS = 150_000_000.0
S_RATE_BPS = 1_500_000.0

_MU_KM3_S2 = 398600.4418
_WGS84_A_KM = 6378.137
_J2 = 1.08262668e-3
_SSO_RAD_S = 1.991063853e-7  # 360 deg / 365.2422 days


@dataclass(frozen=True)
class Station:
    """One bookable aperture on a named network."""

    id: str
    network: str
    network_label: str
    name: str
    site_key: str
    latitude_deg: float
    longitude_deg: float
    altitude_m: float


@dataclass(frozen=True)
class Craft:
    """One spacecraft the marketplace can price."""

    id: str
    name: str
    operator: str
    orbit_type: str
    altitude_km: float
    inclination_deg: float
    raan_deg: float
    mean_anomaly_deg: float
    norad: int
    catalog: bool


@dataclass(frozen=True)
class MarketPass:
    """One upcoming contact a visitor can compare and demo-book."""

    id: str
    craft_id: str
    craft_name: str
    operator: str
    network: str
    network_label: str
    station_id: str
    station_name: str
    band: str
    aos: datetime
    los: datetime
    duration_s: float
    max_elevation_deg: float
    expected_bytes: float
    price_usd: float
    usd_per_min: float
    price_basis: str
    booking_ref: str

    @property
    def expected_gb(self) -> float:
        return self.expected_bytes / 1e9


@dataclass(frozen=True)
class Needs:
    """What the operator asked the comparison to satisfy."""

    craft_id: str
    band: str
    min_gb: float
    latency_hours: float
    network: str = "all"


# Site-level coordinates. KSAT Svalbard, Troll, Punta Arenas, and Singapore
# match the Helios timeline. Other sites are public facility locations.
STATIONS: tuple[Station, ...] = (
    Station("ksat-svalbard", "ksat", "KSAT", "Svalbard", "svalbard", 78.2297, 15.4078, 450.0),
    Station("ksat-troll", "ksat", "KSAT", "Troll", "troll", -72.0117, 2.5350, 1270.0),
    Station(
        "ksat-punta-arenas",
        "ksat",
        "KSAT",
        "Punta Arenas",
        "punta-arenas",
        -53.0026,
        -70.8456,
        34.0,
    ),
    Station("ksat-singapore", "ksat", "KSAT", "Singapore", "singapore", 1.2970, 103.7860, 15.0),
    Station("ksat-tromso", "ksat", "KSAT", "Tromsø", "tromso", 69.6618, 18.9417, 100.0),
    Station("ksat-inuvik", "ksat", "KSAT", "Inuvik", "inuvik", 68.3250, -133.5620, 62.0),
    Station(
        "ksat-hartebeesthoek",
        "ksat",
        "KSAT",
        "Hartebeesthoek",
        "hartebeesthoek",
        -25.8890,
        27.6840,
        1378.0,
    ),
    Station("ksat-awarua", "ksat", "KSAT", "Awarua", "awarua", -46.5250, 168.3810, 13.0),
    Station(
        "aws-punta-arenas",
        AWS_PROVIDER,
        "AWS Ground Station",
        "Punta Arenas 1",
        "punta-arenas",
        -53.0026,
        -70.8456,
        34.0,
    ),
    Station(
        "aws-ohio", AWS_PROVIDER, "AWS Ground Station", "Ohio 1", "ohio", 40.0992, -82.9989, 250.0
    ),
    Station(
        "aws-oregon",
        AWS_PROVIDER,
        "AWS Ground Station",
        "Oregon 1",
        "oregon",
        45.8390,
        -119.7000,
        180.0,
    ),
    Station(
        "aws-hawaii",
        AWS_PROVIDER,
        "AWS Ground Station",
        "Hawaii 1",
        "hawaii",
        20.7984,
        -156.3319,
        30.0,
    ),
    Station(
        "aws-alaska",
        AWS_PROVIDER,
        "AWS Ground Station",
        "Alaska 1",
        "alaska",
        64.8378,
        -147.7164,
        140.0,
    ),
    Station(
        "aws-ireland",
        AWS_PROVIDER,
        "AWS Ground Station",
        "Ireland 1",
        "ireland",
        53.3498,
        -6.2603,
        20.0,
    ),
    Station(
        "aws-stockholm",
        AWS_PROVIDER,
        "AWS Ground Station",
        "Stockholm 1",
        "stockholm",
        59.3293,
        18.0686,
        30.0,
    ),
    Station(
        "aws-bahrain",
        AWS_PROVIDER,
        "AWS Ground Station",
        "Bahrain 1",
        "bahrain",
        26.0667,
        50.5577,
        10.0,
    ),
    Station(
        "aws-cape-town",
        AWS_PROVIDER,
        "AWS Ground Station",
        "Cape Town 1",
        "cape-town",
        -33.9249,
        18.4241,
        30.0,
    ),
    Station(
        "aws-singapore",
        AWS_PROVIDER,
        "AWS Ground Station",
        "Singapore 1",
        "singapore",
        1.3521,
        103.8198,
        30.0,
    ),
    Station(
        "aws-dubbo",
        AWS_PROVIDER,
        "AWS Ground Station",
        "Dubbo 1",
        "dubbo",
        -32.2569,
        148.6011,
        280.0,
    ),
)


def altitude_km_from_mean_motion(rev_per_day: float) -> float:
    """Circular-orbit altitude for a mean motion in revolutions per day."""
    n = rev_per_day * 2.0 * math.pi / 86400.0
    semi = float((_MU_KM3_S2 / (n * n)) ** (1.0 / 3.0))
    return semi - _WGS84_A_KM


def mean_motion_rev_per_day(altitude_km: float) -> float:
    """Keplerian mean motion for a circular orbit at ``altitude_km``."""
    semi = _WGS84_A_KM + altitude_km
    n = math.sqrt(_MU_KM3_S2 / (semi**3))
    return n * 86400.0 / (2.0 * math.pi)


def sso_inclination_deg(altitude_km: float) -> float:
    """Sun-synchronous inclination for a circular orbit at ``altitude_km``."""
    semi = _WGS84_A_KM + altitude_km
    n = math.sqrt(_MU_KM3_S2 / (semi**3))
    cosine = -_SSO_RAD_S * (semi / _WGS84_A_KM) ** 2 / (1.5 * n * _J2)
    cosine = max(-1.0, min(1.0, cosine))
    return math.degrees(math.acos(cosine))


def _helios_altitude_km() -> float:
    return altitude_km_from_mean_motion(15.05)


CATALOG: tuple[Craft, ...] = (
    Craft(
        "helios-1",
        "HELIOS-1",
        "Helios Imaging",
        "sso",
        _helios_altitude_km(),
        sso_inclination_deg(_helios_altitude_km()),
        18.0,
        0.0,
        99901,
        True,
    ),
    Craft(
        "helios-2",
        "HELIOS-2",
        "Helios Imaging",
        "sso",
        _helios_altitude_km(),
        sso_inclination_deg(_helios_altitude_km()),
        18.0,
        8.0,
        99902,
        True,
    ),
    Craft(
        "meridian-1",
        "MERIDIAN-1",
        "Meridian Earth",
        "leo",
        420.0,
        51.6,
        72.0,
        40.0,
        99911,
        True,
    ),
    Craft(
        "polaris-1",
        "POLARIS-1",
        "Polar Survey",
        "sso",
        700.0,
        sso_inclination_deg(700.0),
        140.0,
        120.0,
        99921,
        True,
    ),
    Craft(
        "cirrus-3",
        "CIRRUS-3",
        "Cirrus Weather",
        "leo",
        500.0,
        45.0,
        210.0,
        200.0,
        99931,
        True,
    ),
)

PROFILES: tuple[Craft, ...] = (
    Craft(
        "profile-sso-500",
        "Custom SSO 500 km",
        "Custom orbit",
        "sso",
        500.0,
        sso_inclination_deg(500.0),
        30.0,
        10.0,
        99801,
        False,
    ),
    Craft(
        "profile-sso-600",
        "Custom SSO 600 km",
        "Custom orbit",
        "sso",
        600.0,
        sso_inclination_deg(600.0),
        30.0,
        10.0,
        99802,
        False,
    ),
    Craft(
        "profile-sso-700",
        "Custom SSO 700 km",
        "Custom orbit",
        "sso",
        700.0,
        sso_inclination_deg(700.0),
        30.0,
        10.0,
        99803,
        False,
    ),
    Craft(
        "profile-leo-400-28",
        "Custom LEO 400 km 28°",
        "Custom orbit",
        "leo",
        400.0,
        28.0,
        50.0,
        20.0,
        99811,
        False,
    ),
    Craft(
        "profile-leo-420-52",
        "Custom LEO 420 km 52°",
        "Custom orbit",
        "leo",
        420.0,
        51.6,
        50.0,
        20.0,
        99812,
        False,
    ),
    Craft(
        "profile-leo-500-45",
        "Custom LEO 500 km 45°",
        "Custom orbit",
        "leo",
        500.0,
        45.0,
        50.0,
        20.0,
        99813,
        False,
    ),
    Craft(
        "profile-leo-500-70",
        "Custom LEO 500 km 70°",
        "Custom orbit",
        "leo",
        500.0,
        70.0,
        50.0,
        20.0,
        99814,
        False,
    ),
    Craft(
        "profile-polar-550",
        "Custom polar 550 km",
        "Custom orbit",
        "polar",
        550.0,
        90.0,
        50.0,
        20.0,
        99821,
        False,
    ),
)


def all_craft() -> tuple[Craft, ...]:
    """Catalog satellites plus the custom-orbit profiles baked into the page."""
    return CATALOG + PROFILES


def craft_by_id(craft_id: str) -> Craft:
    for item in all_craft():
        if item.id == craft_id:
            return item
    raise KeyError(craft_id)


def match_profile(
    *,
    orbit_type: str,
    altitude_km: float,
    inclination_deg: float,
) -> Craft:
    """Nearest baked profile for a custom orbit request."""
    kind = orbit_type.lower()
    if kind == "sso":
        pool = [item for item in PROFILES if item.orbit_type == "sso"]
        return min(pool, key=lambda item: abs(item.altitude_km - altitude_km))
    if kind == "polar":
        pool = [item for item in PROFILES if item.orbit_type == "polar"]
        return min(pool, key=lambda item: abs(item.altitude_km - altitude_km))
    pool = [item for item in PROFILES if item.orbit_type == "leo"]
    return min(
        pool,
        key=lambda item: (
            abs(item.inclination_deg - inclination_deg) * 4.0 + abs(item.altitude_km - altitude_km)
        ),
    )


def tle_checksum(line: str) -> str:
    """TLE modulo-10 checksum of the first 68 characters."""
    total = 0
    for char in line[:68]:
        if char.isdigit():
            total += int(char)
        elif char == "-":
            total += 1
    return str(total % 10)


def craft_tle(craft: Craft, epoch: datetime = MARKET_NOW) -> tuple[str, str]:
    """Two-line element set for a near-circular orbit at the demo epoch."""
    year = epoch.year % 100
    day = epoch.timetuple().tm_yday + (
        epoch.hour / 24.0 + epoch.minute / 1440.0 + epoch.second / 86400.0
    )
    mean_motion = mean_motion_rev_per_day(craft.altitude_km)
    ecc = 1000  # 0.0001000, near-circular
    line1 = (
        f"1 {craft.norad:05d}U 26101A   {year:02d}{day:012.8f}  .00000000  00000-0  00000-0 0  999"
    )
    line1 = line1[:68] + tle_checksum(line1)
    line2 = (
        f"2 {craft.norad:05d} {craft.inclination_deg:8.4f} {craft.raan_deg:8.4f} "
        f"{ecc:07d} {0.0:8.4f} {craft.mean_anomaly_deg:8.4f} {mean_motion:11.8f}    0"
    )
    line2 = line2[:68] + tle_checksum(line2)
    if len(line1) != 69 or len(line2) != 69:
        raise ValueError(f"TLE length {len(line1)}/{len(line2)} for {craft.id}")
    return line1, line2


def _quote(station: Station, band: str, duration_s: float) -> Quote:
    payload = band == "X"
    if station.network == AWS_PROVIDER:
        return quote_aws_station(station.site_key, payload, duration_s)
    return quote_contact(station.network, payload, duration_s)


def _expected_bytes(band: str, duration_s: float) -> float:
    rate = X_RATE_BPS if band == "X" else S_RATE_BPS
    return NOMINAL_PLAYBACK_FRACTION * rate * duration_s / 8.0


def _booking_ref(craft_id: str, station_id: str, aos: datetime, band: str) -> str:
    raw = f"{craft_id}|{station_id}|{band}|{aos:%Y%m%dT%H%M%SZ}"
    digest = hashlib.sha1(raw.encode("ascii")).hexdigest()[:8].upper()
    return f"DEMO-{digest}"


def find_passes(
    craft: Craft,
    station: Station,
    *,
    start: datetime = MARKET_NOW,
    stop: datetime | None = None,
    band: str = "X",
) -> list[MarketPass]:
    """Skyfield rise/set windows above the 5° mask, at least 120 s long."""
    halt = stop if stop is not None else start + LOOKAHEAD
    ts = _timescale()
    satellite = _satellite(craft.id)
    observer = wgs84.latlon(station.latitude_deg, station.longitude_deg, station.altitude_m)
    times, events = satellite.find_events(
        observer, ts.from_datetime(start), ts.from_datetime(halt), altitude_degrees=MASK_DEG
    )
    windows: list[tuple[datetime, datetime, float]] = []
    rise: datetime | None = None
    peak = 0.0
    for instant, event in zip(times, events, strict=True):
        when = instant.utc_datetime().replace(tzinfo=UTC)
        difference = (satellite - observer).at(instant)
        elevation = float(difference.altaz()[0].degrees)
        if event == 0:
            rise = when
            peak = elevation
        elif event == 1:
            peak = max(peak, elevation)
        elif event == 2 and rise is not None:
            windows.append((rise, when, peak))
            rise = None
            peak = 0.0
    rows: list[MarketPass] = []
    for aos, los, elevation in windows:
        duration = (los - aos).total_seconds()
        if duration < MIN_BOOKING_DURATION_S:
            continue
        priced = _quote(station, band, duration)
        pass_id = f"{craft.id}:{station.id}:{band}:{aos:%Y%m%dT%H%M%SZ}"
        rows.append(
            MarketPass(
                id=pass_id,
                craft_id=craft.id,
                craft_name=craft.name,
                operator=craft.operator,
                network=station.network,
                network_label=station.network_label,
                station_id=station.id,
                station_name=station.name,
                band=band,
                aos=aos,
                los=los,
                duration_s=duration,
                max_elevation_deg=elevation,
                expected_bytes=_expected_bytes(band, duration),
                price_usd=priced.usd,
                usd_per_min=priced.usd_per_min,
                price_basis=priced.basis,
                booking_ref=_booking_ref(craft.id, station.id, aos, band),
            )
        )
    return rows


@cache
def _timescale() -> Timescale:
    return load.timescale(builtin=True)


@cache
def _satellite(craft_id: str) -> EarthSatellite:
    craft = craft_by_id(craft_id)
    line1, line2 = craft_tle(craft, MARKET_NOW)
    return EarthSatellite(line1, line2, craft.name, _timescale())


@cache
def build_passes() -> tuple[MarketPass, ...]:
    """Every catalog and profile pass in the lookahead, X-band and S-band."""
    rows: list[MarketPass] = []
    stop = MARKET_NOW + LOOKAHEAD
    for craft in all_craft():
        for station in STATIONS:
            for band in ("X", "S"):
                rows.extend(find_passes(craft, station, start=MARKET_NOW, stop=stop, band=band))
    rows.sort(key=lambda item: (item.aos, item.craft_id, item.station_id, item.band))
    return tuple(rows)


def filter_passes(
    passes: tuple[MarketPass, ...] | list[MarketPass], needs: Needs
) -> list[MarketPass]:
    """Passes for one craft that match band, network, latency, and data volume."""
    horizon = MARKET_NOW + timedelta(hours=needs.latency_hours)
    rows: list[MarketPass] = []
    for item in passes:
        if item.craft_id != needs.craft_id:
            continue
        if needs.band != "all" and item.band != needs.band:
            continue
        if needs.network != "all" and item.network != needs.network:
            continue
        if item.aos > horizon:
            continue
        if item.expected_gb + 1e-9 < needs.min_gb:
            continue
        rows.append(item)
    return rows


def sort_passes(passes: list[MarketPass], key: str) -> list[MarketPass]:
    """Cheapest, soonest, or most data. Ties break on start time, then id."""
    if key == "soonest":
        return sorted(passes, key=lambda item: (item.aos, item.price_usd, item.id))
    if key == "data":
        return sorted(
            passes, key=lambda item: (-item.expected_bytes, item.price_usd, item.aos, item.id)
        )
    return sorted(
        passes, key=lambda item: (item.price_usd, item.aos, -item.expected_bytes, item.id)
    )


def best_pass(passes: list[MarketPass]) -> MarketPass | None:
    """Cheapest pass that already meets the operator's needs."""
    if not passes:
        return None
    return sort_passes(passes, "cheapest")[0]


def pass_payload(item: MarketPass) -> dict[str, object]:
    """JSON-ready figures for the static page. Every number comes from this pass."""
    return {
        "id": item.id,
        "craft_id": item.craft_id,
        "craft_name": item.craft_name,
        "operator": item.operator,
        "network": item.network,
        "network_label": item.network_label,
        "station_name": item.station_name,
        "band": item.band,
        "aos": item.aos.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "duration_label": _minutes_label(item.duration_s),
        "max_elevation_deg": round(item.max_elevation_deg, 1),
        "expected_gb": round(item.expected_gb, 2),
        "expected_label": gb(item.expected_bytes),
        "price_usd": round(item.price_usd, 4),
        "price_label": money(item.price_usd),
        "rate_label": _rate_label(item.usd_per_min),
        "price_basis": item.price_basis,
        "basis_label": "published"
        if item.price_basis == "published"
        else "illustrative, not a tariff",
        "booking_ref": item.booking_ref,
    }


def craft_payload(craft: Craft) -> dict[str, object]:
    return {
        "id": craft.id,
        "name": craft.name,
        "operator": craft.operator,
        "orbit_type": craft.orbit_type,
        "altitude_km": round(craft.altitude_km, 1),
        "inclination_deg": round(craft.inclination_deg, 2),
        "catalog": craft.catalog,
    }


def _minutes_label(seconds: float) -> str:
    minutes = seconds / 60.0
    if abs(minutes - round(minutes)) < 0.05:
        return f"{round(minutes)} min"
    return f"{minutes:.1f} min"


def _rate_label(usd_per_min: float) -> str:
    shown = money(usd_per_min)
    if shown.endswith(".00"):
        shown = shown[:-3]
    return f"{shown}/min"
