"""Static product page for reserving ground station passes.

Every figure is formatted from the report. Type is a system stack, so the
layout does not depend on a font CDN. Tabs and the reservation cart run in
the browser from data attributes on the generated markup.
"""

from __future__ import annotations

from datetime import datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal
from html import escape

from gss.formatutil import cents, gb, hours, minutes_label, money, percent
from gss.models import DutyCase, PassWindow, PlanScore, Report, Saving

_KEY = frozenset({"conflict", "switched", "deferred"})
_DECISION = {
    "reserved": "Reserved",
    "switched": "Switched network",
    "conflict": "Conflict resolved",
    "dropped": "Dropped",
    "deferred": "Deferred",
}

_CSS = """
:root {
  color-scheme: light;
  --bg: #f4f6f8;
  --card: #fff;
  --ink: #172033;
  --muted: #5c6b80;
  --line: #d9e0ea;
  --accent: #0b6bcb;
  --accent-soft: #e8f2fc;
  --good: #0f7a4a;
  --good-soft: #e7f6ee;
  --warn: #9a6700;
  --warn-soft: #fff6df;
  --drop: #5c6b80;
  --drop-soft: #eef1f5;
}
* { box-sizing: border-box; }
[hidden] { display: none !important; }
html, body { margin: 0; overflow-x: clip; }
body {
  background: var(--bg); color: var(--ink);
  font-family: "Segoe UI", ui-sans-serif, system-ui, sans-serif;
  line-height: 1.45; font-size: 0.98rem;
}
button, select, input { font: inherit; color: inherit; }
.nums, .price, .rail b, .card .when { font-variant-numeric: tabular-nums; }
.appbar {
  background: var(--card); border-bottom: 1px solid var(--line);
  padding: 0.75rem 1rem 0.55rem;
}
.brand-row, .tabs, .filters, .meta, .rail-actions { display: flex; flex-wrap: wrap; gap: 0.4rem; align-items: center; }
.brand { font-weight: 700; letter-spacing: -0.02em; margin-right: 0.3rem; }
.pill, .badge {
  display: inline-block; border-radius: 999px; padding: 0.12rem 0.5rem;
  font-size: 0.75rem; border: 1px solid var(--line); background: #f8fafc; max-width: 100%;
}
.tabs { margin-top: 0.45rem; }
.tabs button, .scenario, .filters button, .rail-actions button, .sell button {
  border: 1px solid var(--line); background: #fff; border-radius: 8px; padding: 0.4rem 0.65rem;
}
.tabs button.on, .scenario.on { background: var(--accent); color: #fff; border-color: var(--accent); }
main { max-width: 72rem; margin: 0 auto; padding: 0.8rem 0.85rem 2rem; }
.panel { display: none; }
.panel.active { display: block; }
.layout { display: grid; gap: 0.75rem; }
.filters select { border: 1px solid var(--line); border-radius: 8px; background: #fff; padding: 0.35rem 0.4rem; max-width: 100%; }
.rail, .card, .station, .cred, details {
  background: var(--card); border: 1px solid var(--line); border-radius: 12px;
}
.rail, .station, .cred { padding: 0.8rem 0.85rem; }
.rail { order: -1; }
.rail h2 { margin: 0.15rem 0; font-size: 1.7rem; letter-spacing: -0.03em; }
.kicker { margin: 0; color: var(--accent); font-size: 0.72rem; font-weight: 700; letter-spacing: 0.08em; text-transform: uppercase; }
.fine, .note, figcaption { color: var(--muted); font-size: 0.86rem; }
.split { margin: 0.4rem 0; padding: 0; list-style: none; }
.split li { display: flex; justify-content: space-between; gap: 0.6rem; padding: 0.15rem 0; }
.sla { display: grid; grid-template-columns: 1fr 1fr; gap: 0.35rem; margin: 0.5rem 0; }
.sla div { background: #f8fafc; border-radius: 8px; padding: 0.35rem 0.45rem; }
.sla b { display: block; }
.alert { border-radius: 8px; padding: 0.45rem 0.55rem; margin: 0.35rem 0; background: var(--warn-soft); color: #6b4a00; }
.confirm { border-radius: 8px; padding: 0.45rem 0.55rem; background: var(--good-soft); color: var(--good); }
.card { padding: 0.7rem 0.75rem; margin: 0.4rem 0; }
.card.show { display: block; }
.card { display: none; }
.card h3 { margin: 0.15rem 0; font-size: 1rem; }
.badge.reserved { background: var(--good-soft); color: var(--good); border-color: transparent; }
.badge.switched, .badge.conflict { background: var(--accent-soft); color: var(--accent); border-color: transparent; }
.badge.deferred { background: var(--warn-soft); color: var(--warn); border-color: transparent; }
.badge.dropped { background: var(--drop-soft); color: var(--drop); border-color: transparent; }
.badge.net-ksat { background: #e7f6ee; color: #0f7a4a; border-color: transparent; }
.badge.net-aws { background: #fff4e5; color: #9a4d00; border-color: transparent; }
.tick { display: flex; gap: 0.4rem; align-items: center; font-size: 0.85rem; color: var(--muted); }
svg { width: 100%; height: auto; display: block; }
.legend { display: flex; flex-wrap: wrap; gap: 0.7rem; list-style: none; padding: 0; margin: 0.4rem 0; }
.legend i { display: inline-block; width: 0.7rem; height: 0.7rem; border-radius: 99px; margin-right: 0.3rem; vertical-align: -1px; }
details summary { cursor: pointer; padding: 0.75rem 0.85rem; font-weight: 650; }
details .inner { padding: 0 0.85rem 0.9rem; color: var(--muted); }
.sell-grid, .stations { display: grid; gap: 0.6rem; }
.sell label { display: block; font-size: 0.78rem; color: var(--muted); margin-top: 0.35rem; }
.sell input, .sell select { width: 100%; border: 1px solid var(--line); border-radius: 8px; padding: 0.4rem; }
h2.section { font-size: 1.25rem; margin: 0.2rem 0 0.45rem; }
@media (min-width: 960px) {
  .layout { grid-template-columns: minmax(0, 1fr) 22rem; align-items: start; }
  .rail { order: 0; position: sticky; top: 0.6rem; }
  .stations { grid-template-columns: 1fr 1fr; }
}
"""


def render_page(report: Report) -> str:
    """Return the product page for a phone or a laptop."""
    title = "Ground station scheduler"
    body = "\n".join([_appbar(report), _book(report), _map_tab(report), _sell(report)])
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{escape(title)}</title>
<style>{_CSS}</style>
</head>
<body>
{body}
<script>{_script()}</script>
</body>
</html>
"""


def _by_key(report: Report, key: str) -> PlanScore:
    for plan in report.plans:
        if plan.key == key:
            return plan
    raise KeyError(key)


def _net(provider: str) -> str:
    if provider == "aws-ground-station":
        return "AWS"
    if provider == "ksat":
        return "KSAT"
    return provider


def _band(band: str) -> str:
    if band == "X":
        return "X-band"
    if band == "S":
        return "S-band"
    return band


def _when(offer: PassWindow) -> str:
    if offer.aos.date() == offer.los.date():
        return f"{offer.aos:%d %b %H:%MZ}-{offer.los:%H:%MZ}"
    return f"{offer.aos:%d %b %H:%MZ}-{offer.los:%d %b %H:%MZ}"


def _minutes(seconds: float) -> str:
    minutes = seconds / 60.0
    if abs(minutes - round(minutes)) < 0.05:
        return f"{round(minutes)} min"
    return f"{minutes:.1f} min"


def _whole_minutes(seconds: float) -> str:
    minutes = seconds / 60.0
    if abs(minutes - round(minutes)) < 0.05:
        return str(round(minutes))
    return f"{minutes:.1f}"


def _rate(usd_per_min: float) -> str:
    shown = money(usd_per_min)
    if shown.endswith(".00"):
        shown = shown[:-3]
    return f"{shown}/min"


def _as_shown(amount: float) -> Decimal:
    """The dollars ``money`` will print, so grouped lines add up on the page."""
    cents_value = Decimal(f"{abs(amount):.6f}").quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    if cents_value >= 100:
        cents_value = cents_value.quantize(Decimal("1"), rounding=ROUND_HALF_UP)
    return cents_value


def _segments(savings: list[Saving]) -> list[tuple[str, float, str]]:
    by = {item.key: item for item in savings}
    if any(key in by for key in ("cadence", "passes", "invoice", "trim")):
        rows: list[tuple[str, float, str]] = []
        if "cadence" in by:
            rows.append((by["cadence"].label, float(_as_shown(by["cadence"].usd)), "#8b93a7"))
        if "passes" in by and by["passes"].usd > 0:
            rows.append((by["passes"].label, float(_as_shown(by["passes"].usd)), "#c47d12"))
        shown = [_as_shown(by[key].usd) for key in ("invoice", "trim") if key in by]
        network = float(sum(shown, Decimal(0)))
        if network > 0:
            rows.append(("Network decision", network, "#0b6bcb"))
        return rows
    return [(item.label, float(_as_shown(item.usd)), "#0b6bcb") for item in savings if item.usd > 0]


def _network_usd(savings: list[Saving]) -> float:
    for label, usd, _color in _segments(savings):
        if label == "Network decision":
            return usd
    return 0.0


def _lookahead(windows: list[PassWindow]) -> str:
    if not windows:
        return ""
    days = {item.aos.date() for item in windows}
    return f"{len(days)}-day lookahead"


def _sats(windows: list[PassWindow]) -> str:
    names = sorted({item.satellite_name for item in windows})
    return " & ".join(names)


def _appbar(report: Report) -> str:
    windows = report.windows
    pill = f"{report.operator} · {_sats(windows)} · {report.week_label} · {_lookahead(windows)}"
    return (
        "<header class='appbar'>"
        "<div class='brand-row'>"
        "<span class='brand'>Ground station scheduler</span>"
        f"<span class='pill'>{escape(pill)}</span>"
        "</div>"
        "<nav class='tabs' aria-label='Workspace'>"
        "<button type='button' data-tab='book' class='on'>Book Passes</button>"
        "<button type='button' data-tab='map'>Pass Map</button>"
        "<button type='button' data-tab='sell'>Sell Capacity</button>"
        "</nav>"
        "</header>"
    )


def _book(report: Report) -> str:
    feeds = _feed(report, "nominal")
    rails = _rail(report, "nominal")
    if report.duty_capped is not None:
        feeds = _feed(report, "budget") + feeds
        rails = _rail(report, "budget") + rails
    return (
        "<section class='panel active' data-panel='book' id='book'>"
        f"{_filters(report)}"
        f"<div class='layout'><div class='feed'>{feeds}</div>{rails}</div>"
        "</section>"
    )


def _filters(report: Report) -> str:
    windows = report.windows
    sats = sorted({item.satellite_name for item in windows})
    nets = sorted({_net(item.provider) for item in windows})
    sat_opts = "".join(f"<option value='{escape(name)}'>{escape(name)}</option>" for name in sats)
    net_opts = "".join(f"<option value='{escape(name)}'>{escape(name)}</option>" for name in nets)
    budget = ""
    if report.duty_capped is not None:
        budget = _scenario_button(report, "budget", True)
    nominal_on = report.duty_capped is None
    return (
        "<div class='filters'>"
        f"{budget}{_scenario_button(report, 'nominal', nominal_on)}"
        f"<select id='f-sat' aria-label='Spacecraft'><option value='all'>All spacecraft</option>{sat_opts}</select>"
        "<select id='f-band' aria-label='Band'><option value='all'>All bands</option>"
        "<option value='X'>X-band</option><option value='S'>S-band</option></select>"
        f"<select id='f-net' aria-label='Network'><option value='all'>All networks</option>{net_opts}</select>"
        "<select id='f-view' aria-label='View'><option value='key'>Key decisions</option>"
        "<option value='all'>All passes</option>"
        "<option value='switched'>Switched / Saved</option>"
        "<option value='dropped'>Dropped</option></select>"
        "</div>"
    )


def _scenario_button(report: Report, scenario: str, active: bool) -> str:
    booked = _by_key(report, "booked")
    recommended = _by_key(report, "recommended")
    cap = report.duty_capped
    if scenario == "budget" and cap is not None and cap.latency_cap_hours is not None:
        saved = cap.booked_cost_usd - cap.recommended_cost_usd
        label = (
            f"{cap.duty:.0%} imaging · {cap.latency_cap_hours:.0f} h latency budget · "
            f"{money(cap.recommended_cost_usd)} vs {money(cap.booked_cost_usd)} · "
            f"{money(saved)} saved"
        )
    else:
        gap = booked.cost_usd - recommended.cost_usd
        label = (
            f"Nominal week · 100% imaging · {money(recommended.cost_usd)} vs "
            f"{money(booked.cost_usd)} · {money(gap)} gap"
        )
    klass = "scenario on" if active else "scenario"
    return (
        f"<button type='button' class='{klass}' data-scenario='{scenario}'>{escape(label)}</button>"
    )


def _rail(report: Report, scenario: str) -> str:
    booked = _by_key(report, "booked")
    recommended = _by_key(report, "recommended")
    cap = report.duty_capped
    hidden = " hidden" if scenario == "nominal" and cap is not None else ""
    if scenario == "budget" and cap is not None:
        plan_cost = cap.recommended_cost_usd
        book_cost = cap.booked_cost_usd
        passes = cap.recommended_passes
        ontime = _ontime_short(cap.recommended_ontime_fraction, cap.booked_ontime_fraction)
        latency = (
            f"latency {hours(cap.recommended_latency_seconds)} against "
            f"{hours(cap.booked_latency_seconds)} booked, on time {ontime}"
        )
        payload = (
            f"{gb(cap.recommended_delivered_bytes, places=0)} / "
            f"{gb(cap.booked_delivered_bytes, places=0)}"
        )
        savings = cap.savings
        windows = cap.windows
        conflict_booked = cap.booked_conflict_seconds
        conflict_plan = cap.recommended_conflict_seconds
    else:
        plan_cost = recommended.cost_usd
        book_cost = booked.cost_usd
        passes = recommended.passes
        latency = (
            f"latency {hours(recommended.latency_seconds)} against "
            f"{hours(booked.latency_seconds)} booked, on time "
            f"{_ontime_short(recommended.ontime_fraction, booked.ontime_fraction)}"
        )
        ontime = _ontime_short(recommended.ontime_fraction, booked.ontime_fraction)
        payload = (
            f"{gb(recommended.delivered_bytes, places=0)} / {gb(booked.delivered_bytes, places=0)}"
        )
        savings = report.savings
        windows = report.windows
        conflict_booked = booked.conflict_seconds
        conflict_plan = recommended.conflict_seconds
    split = "".join(
        f"<li><span>{escape(label)}</span><span class='nums'>{escape(money(usd))}</span></li>"
        for label, usd, _color in _segments(savings)
    )
    return (
        f"<aside class='rail' data-rail='{scenario}' data-mode='plan' "
        f"data-official='{escape(money(plan_cost))}' data-booked='{escape(money(book_cost))}'"
        f"{hidden}>"
        "<p class='kicker'>Weekly reservation</p>"
        f"<h2 class='price' data-total>{escape(money(plan_cost))}</h2>"
        f"<p class='fine'>Booked baseline <span class='nums'>{escape(money(book_cost))}</span>. "
        f"Savings <span class='nums'>{escape(money(book_cost - plan_cost))}</span>.</p>"
        f"<p class='badge' data-modified hidden>Modified demo selection</p>"
        f"<ul class='split'>{split}</ul>"
        "<div class='sla'>"
        f"<div><span class='fine'>Latency</span><b class='nums'>{escape(latency)}</b></div>"
        f"<div><span class='fine'>On time</span><b class='nums'>{escape(ontime)}</b></div>"
        f"<div><span class='fine'>Payload</span><b class='nums'>{escape(payload)}</b></div>"
        f"<div><span class='fine'>Passes reserved</span><b class='nums'>{passes}</b></div>"
        "</div>"
        f"{_alerts(report, windows, conflict_booked, conflict_plan)}"
        "<div class='rail-actions'>"
        "<button type='button' data-reserve>Reserve Week Plan</button>"
        "<button type='button' data-compare>Compare Booked</button>"
        "<button type='button' data-reset>Reset to Optimized</button>"
        "</div>"
        "<p class='confirm' data-confirm hidden>Demo only. No pass was reserved with a network.</p>"
        "</aside>"
    )


def _ontime_short(recommended: float, booked: float) -> str:
    left = percent(recommended)
    right = percent(booked)
    if left == right:
        return left
    return f"{left} vs {right}"


def _alerts(
    report: Report,
    windows: list[PassWindow],
    booked_conflict: float,
    plan_conflict: float,
) -> str:
    bits: list[str] = []
    moves = [item for item in windows if item.moved_to]
    rescued = _rescued_gb(report)
    if moves:
        move = moves[0]
        bits.append(
            "Troll conflict resolved. "
            f"{move.station_label} → {move.moved_to}, "
            f"{_whole_minutes(booked_conflict)} → {_whole_minutes(plan_conflict)} min, "
            f"+{rescued} rescued."
        )
    elif booked_conflict > 0 and plan_conflict <= 0:
        bits.append(
            "Booked week has a station conflict of "
            f"{_whole_minutes(booked_conflict)} min. This plan does not reserve those passes."
        )
    aurora = next((text for text in report.decisions if "no X-band site between" in text), "")
    if aurora:
        bits.append(f"Coverage gap. {aurora}")
    return "".join(f"<p class='alert'>{escape(text)}</p>" for text in bits)


def _rescued_gb(report: Report) -> str:
    for text in report.decisions:
        marker = "would lose "
        if marker in text and " GB" in text:
            return text.split(marker, 1)[1].split(" during", 1)[0]
    return ""


def _feed(report: Report, scenario: str) -> str:
    if scenario == "budget" and report.duty_capped is not None:
        windows = report.duty_capped.windows
    else:
        windows = report.windows
    ordered = sorted(windows, key=lambda item: (item.aos, item.satellite_name, item.station_label))
    groups: dict[datetime, list[tuple[int, PassWindow]]] = {}
    for index, item in enumerate(ordered):
        day = item.aos.replace(hour=0, minute=0, second=0, microsecond=0)
        groups.setdefault(day, []).append((index, item))
    blocks: list[str] = []
    first = True
    for day in sorted(groups):
        rows = groups[day]
        key_count = sum(1 for _index, item in rows if item.decision in _KEY)
        opened = " open" if scenario == "budget" and first and key_count else ""
        first = False
        only_nominal = report.duty_capped is None
        concealed = "" if scenario == "budget" or only_nominal else " hidden"
        cards = "".join(_pass_card(item, scenario, index) for index, item in rows)
        blocks.append(
            f"<details class='day' data-scenario='{scenario}'{opened}{concealed}>"
            f"<summary>{day:%d %b} · {key_count} key decisions · {len(rows)} passes</summary>"
            f"{cards}</details>"
        )
    return "".join(blocks)


def _pass_card(item: PassWindow, scenario: str, index: int) -> str:
    show = scenario == "budget" and item.decision in _KEY
    klass = "card show" if show else "card"
    checked = " checked" if item.kept else ""
    net = _net(item.provider)
    net_class = "net-ksat" if net == "KSAT" else "net-aws" if net == "AWS" else ""
    basis = ""
    if item.price_basis == "illustrative":
        basis = " · illustrative, not a tariff"
    delta = item.price_usd - (item.kept_price_usd if item.kept else 0.0)
    if item.kept and abs(item.price_usd - item.kept_price_usd) < 0.005:
        delta_text = "same as booked"
    elif item.kept:
        delta_text = f"plan {money(item.kept_price_usd)} vs booked {money(item.price_usd)}"
    else:
        delta_text = f"not reserved, {money(item.price_usd)} stays with the booked week"
    move = ""
    if item.moved_to:
        move = f" {item.station_label} → {item.moved_to}."
    return (
        f"<article class='{klass}' data-scenario='{scenario}' data-decision='{item.decision}' "
        f"data-sat='{escape(item.satellite_name)}' data-band='{escape(item.band)}' "
        f"data-net='{escape(net)}' data-kept='{'1' if item.kept else '0'}' "
        f"data-plan='{cents(item.kept_price_usd)}' data-book='{cents(item.price_usd)}'>"
        f"<label class='tick'><input type='checkbox'{checked}> Include in week</label>"
        f"<h3 class='when'>{escape(_when(item))}</h3>"
        "<p class='meta'>"
        f"<span class='badge'>{escape(item.satellite_name)}</span>"
        f"<span class='badge'>{escape(_band(item.band))}</span>"
        f"<span class='badge {net_class}'>{escape(net)} · {escape(item.station_label)}</span>"
        f"<span class='badge {_decision_class(item.decision)}'>{escape(_DECISION[item.decision])}</span>"
        "</p>"
        f"<p class='nums'>{escape(_minutes(item.duration_s))} · {escape(gb(item.expected_bytes))} · "
        f"{escape(_rate(item.usd_per_min))}{escape(basis)} · "
        f"<b>{escape(money(item.kept_price_usd if item.kept else item.price_usd))}</b></p>"
        f"<p class='fine'>{escape(delta_text)}.{escape(move)} "
        f"Delta vs leaving it on the booked invoice: {escape(money(delta))}.</p>"
        f"</article>"
    )


def _decision_class(decision: str) -> str:
    return decision if decision in _DECISION else "dropped"


def _map_tab(report: Report) -> str:
    chart, note = _pass_map(report.windows) if report.windows else ("", "")
    return (
        "<section class='panel' data-panel='map' id='map'>"
        "<h2 class='section'>Pass map</h2>"
        "<p class='fine'>Every booked pass. Filled dots stay in the recommended week. "
        "Hollow dots are left unbought. S-band stays its own booking.</p>"
        f"{chart}<p class='note'>{escape(note)}</p>"
        f"<p class='note'>{escape(_rescue(report))}</p>"
        f"{_working(report)}"
        "</section>"
    )


def _working(report: Report) -> str:
    booked = _by_key(report, "booked")
    recommended = _by_key(report, "recommended")
    saving_bits = "".join(
        f"<li><b>{escape(item.label)}, {escape(money(item.usd))}</b> {escape(item.detail)}</li>"
        for item in report.savings
    )
    plans = "".join(_plan_line(plan) for plan in report.plans)
    decisions = "".join(f"<li>{escape(text)}</li>" for text in report.decisions)
    assumptions = "".join(f"<li>{escape(line)}</li>" for line in report.assumptions)
    accounted = report.accounted
    lead = (
        f"Accounted loss stays {gb(accounted.loss_bytes)}. "
        f"Actually missing stays {gb(accounted.actually_missing_bytes)}. "
        f"{report.pair_test_note} {report.aws_only_note}"
    )
    return (
        "<details>"
        "<summary>Working numbers and audit</summary>"
        "<div class='inner'>"
        f"<p>{escape(lead)}</p>"
        f"<p>End fill {_end_line(booked, recommended)}. "
        f"Recommended peak {escape(gb(recommended.peak_bytes))}, "
        f"booked peak {escape(gb(booked.peak_bytes))}.</p>"
        "<h3>Where the money goes</h3>"
        f"<ul>{saving_bits}</ul>"
        f"{_cadence(report)}"
        "<h3>The four plans</h3>"
        f"<ul>{plans}</ul>"
        "<h3>Why these passes</h3>"
        f"<ol>{decisions}</ol>"
        "<h3>Assumptions</h3>"
        f"<ul>{assumptions}</ul>"
        f"<p>{escape(_duty_line(report))}</p>"
        "</div></details>"
    )


def _sell(report: Report) -> str:
    illustrative = any(item.price_basis == "illustrative" for item in report.windows)
    note = ""
    if illustrative:
        note = (
            "<p class='fine'>KSAT rates on this timeline are illustrative demo rates, "
            "not a tariff. AWS Punta Arenas wideband is the published on-demand rate.</p>"
        )
    return (
        "<section class='panel' data-panel='sell' id='sell'>"
        "<h2 class='section'>Sell capacity</h2>"
        f"{note}"
        f"<div class='stations'>{_station_cards(_budget_windows(report), 'budget')}"
        f"{_station_cards(report.windows, 'nominal')}</div>"
        f"{_list_form(report.windows)}"
        "</section>"
    )


def _budget_windows(report: Report) -> list[PassWindow]:
    if report.duty_capped is not None and report.duty_capped.windows:
        return report.duty_capped.windows
    return report.windows


def _station_cards(windows: list[PassWindow], scenario: str) -> str:
    if not windows:
        return ""
    grouped: dict[str, list[PassWindow]] = {}
    for item in windows:
        grouped.setdefault(item.station_label, []).append(item)
    hidden = "" if scenario == "budget" else " hidden"
    cards: list[str] = []
    for label in sorted(grouped):
        rows = grouped[label]
        reserved = sum(1 for item in rows if item.kept)
        open_count = len(rows) - reserved
        sample = rows[0]
        rates = sorted({(item.band, item.usd_per_min, item.price_basis) for item in rows})
        rate_bits = []
        for band, usd, basis in rates:
            suffix = ", illustrative, not a tariff" if basis == "illustrative" else ", published"
            rate_bits.append(f"{_band(band)} {_rate(usd)}{suffix}")
        cards.append(
            f"<article class='station' data-sell='{scenario}'{hidden}>"
            f"<h3>{escape(label)}</h3>"
            f"<p class='meta'><span class='badge net-{_net(sample.provider).lower()}'>"
            f"{escape(_net(sample.provider))}</span> "
            f"<span class='badge'>{escape(sample.site_name)}</span></p>"
            f"<p class='nums'>{len(rows)} listed · {reserved} reserved · {open_count} open</p>"
            f"<p class='fine'>{escape('; '.join(rate_bits))}.</p>"
            "</article>"
        )
    return "".join(cards)


def _list_form(windows: list[PassWindow]) -> str:
    if not windows:
        return ""
    labels = sorted({item.station_label for item in windows})
    options = "".join(f"<option>{escape(label)}</option>" for label in labels)
    sample = min(windows, key=lambda item: (item.usd_per_min, item.station_label))
    rate = (
        f"{sample.usd_per_min:.0f}"
        if sample.usd_per_min == int(sample.usd_per_min)
        else f"{sample.usd_per_min:.2f}"
    )
    return (
        "<form class='sell station' id='list-form'>"
        "<h3>List antenna window (demo)</h3>"
        "<p class='fine'>Preview only. Nothing is sent to a network.</p>"
        f"<label>Station<select name='station'>{options}</select></label>"
        "<label>Band<select name='band'><option>X-band</option><option>S-band</option></select></label>"
        "<label>Window<input name='window' placeholder='UTC window'></label>"
        f"<label>$/min<input name='rate' inputmode='decimal' value='{rate}'></label>"
        "<p><button type='submit'>List Antenna Window (Demo)</button></p>"
        "<ul id='demo-listings'></ul>"
        "</form>"
    )


def _pass_map(windows: list[PassWindow]) -> tuple[str, str]:
    sites = sorted({item.site_name for item in windows})
    origin = min(item.aos for item in windows).replace(hour=0, minute=0, second=0, microsecond=0)
    last = max(item.aos for item in windows)
    days: list[datetime] = []
    cursor = origin
    while cursor.date() <= last.date():
        days.append(cursor)
        cursor += timedelta(days=1)
    grouped: dict[tuple[str, datetime], list[PassWindow]] = {}
    for item in windows:
        day = item.aos.replace(hour=0, minute=0, second=0, microsecond=0)
        grouped.setdefault((item.site_name, day), []).append(item)
    pitch = 7.0
    cols = 5
    label_w = 92.0
    day_w = 38.0
    header = 16.0

    def cell_rows(count: int) -> int:
        if count <= 0:
            return 1
        return (count + cols - 1) // cols

    row_heights = []
    for site in sites:
        deepest = max(cell_rows(len(grouped.get((site, day), []))) for day in days)
        row_heights.append(deepest * pitch + 8)
    width = label_w + len(days) * day_w
    height = header + sum(row_heights) + 4
    parts = [
        f'<svg viewBox="0 0 {width:.0f} {height:.0f}" role="img" '
        'aria-label="Booked passes by site. Filled dots are kept.">'
    ]
    for index, day in enumerate(days):
        x = label_w + index * day_w
        parts.append(f'<text x="{x + 2:.1f}" y="12" fill="#5c6b80" font-size="10">{day.day}</text>')
    top = header
    moves: list[str] = []
    for site, row_h in zip(sites, row_heights, strict=True):
        parts.append(
            f'<text x="0" y="{top + 12:.1f}" fill="#172033" font-size="10">{escape(site)}</text>'
        )
        for index, day in enumerate(days):
            cell = sorted(
                grouped.get((site, day), []), key=lambda item: (item.aos, item.station_label)
            )
            for offset, item in enumerate(cell):
                cx = label_w + index * day_w + 4 + (offset % cols) * pitch
                cy = top + 8 + (offset // cols) * pitch
                if item.kept:
                    fill = "#0b6bcb"
                    stroke = "#9a6700" if item.moved_to else "none"
                else:
                    fill = "none"
                    stroke = "#8aa0b8"
                parts.append(
                    f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="2.3" fill="{fill}" '
                    f'stroke="{stroke}" stroke-width="1.2">'
                    f"<title>{escape(item.station_label)} {item.aos:%d %b %H:%M}</title></circle>"
                )
                if item.moved_to:
                    moves.append(f"{item.station_label} → {item.moved_to} on {item.aos:%d %b}")
        top += row_h
    parts.append("</svg>")
    kept = sum(1 for item in windows if item.kept)
    note = f"{len(windows)} booked passes, {kept} still bought."
    if moves:
        note = f"{note} {' '.join(dict.fromkeys(moves))}."
    legend = (
        "<ul class='legend'><li><i style='background:#0b6bcb'></i>Kept</li>"
        "<li><i style='background:#fff;border:1px solid #8aa0b8'></i>Unbought</li></ul>"
    )
    return "<figure>" + "".join(parts) + legend + "</figure>", note


def _cadence(report: Report) -> str:
    rows = _command_days(report.windows)
    if len(rows) < 2:
        return ""
    sites = sorted({item.site_name for item in report.windows if item.band == "S"})
    where = sites[0] if len(sites) == 1 else "the command sites"
    booked = sum(count for _day, count, _kept in rows)
    kept = sum(count for _day, _booked, count in rows)
    return (
        f"<p>Command contacts at {escape(where)}. {booked} booked, {kept} kept. "
        "S-band is a separate booking from X-band.</p>"
        f"{_day_bars(rows)}"
    )


def _command_days(windows: list[PassWindow]) -> list[tuple[datetime, int, int]]:
    command = [item for item in windows if item.band == "S"]
    if not command:
        return []
    origin = min(item.aos for item in command).replace(hour=0, minute=0, second=0, microsecond=0)
    stop = max(item.aos for item in command)
    days: list[tuple[datetime, int, int]] = []
    cursor = origin
    while cursor.date() <= stop.date():
        nxt = cursor + timedelta(days=1)
        mine = [item for item in command if cursor <= item.aos < nxt]
        days.append((cursor, len(mine), sum(1 for item in mine if item.kept)))
        cursor = nxt
    return days


def _day_bars(rows: list[tuple[datetime, int, int]]) -> str:
    width = 640
    height = 200
    pad_l, pad_b, pad_t, pad_r = 32, 26, 8, 8
    inner_w = width - pad_l - pad_r
    inner_h = height - pad_t - pad_b
    peak = max(max(booked, kept) for _day, booked, kept in rows) or 1
    group = inner_w / len(rows)
    bar = group * 0.28
    parts = [
        f'<svg viewBox="0 0 {width} {height}" role="img" aria-label="Command contacts by day">'
    ]
    for index, (day, booked, kept) in enumerate(rows):
        gx = pad_l + index * group + group * 0.16
        booked_h = inner_h * (booked / peak)
        kept_h = inner_h * (kept / peak)
        base = pad_t + inner_h
        parts.append(
            f'<rect x="{gx:.1f}" y="{base - booked_h:.1f}" width="{bar:.1f}" height="{booked_h:.1f}" '
            f'rx="3" fill="#8aa0b8"><title>Booked {booked}</title></rect>'
        )
        parts.append(
            f'<rect x="{gx + bar + 3:.1f}" y="{base - kept_h:.1f}" width="{bar:.1f}" '
            f'height="{max(kept_h, 0):.1f}" rx="3" fill="#0b6bcb"><title>Kept {kept}</title></rect>'
        )
        parts.append(
            f'<text x="{gx:.1f}" y="{height - 6}" fill="#5c6b80" font-size="11">{day.day}</text>'
        )
    parts.append("</svg>")
    return "<figure>" + "".join(parts) + "</figure>"


def _plan_line(plan: PlanScore) -> str:
    ends = ", ".join(
        f"{item.name} {gb(item.end_bytes)} (peak {gb(item.peak_bytes)})" for item in plan.ends
    )
    return (
        f"<li><b>{escape(plan.label)}</b> {escape(money(plan.cost_usd))}, "
        f"{escape(gb(plan.delivered_bytes))} expected, "
        f"{escape(gb(plan.realized_bytes))} with hindsight, "
        f"{escape(minutes_label(plan.conflict_seconds))} conflict, "
        f"{plan.paid_twice} paid twice, {plan.passes} passes. "
        f"On time {escape(percent(plan.ontime_fraction))}. "
        f"Latency {escape(hours(plan.latency_seconds))}. End fill {escape(ends)}.</li>"
    )


def _end_line(booked: PlanScore, recommended: PlanScore) -> str:
    bits = []
    for sat in recommended.ends:
        other = next(item for item in booked.ends if item.name == sat.name)
        bits.append(f"{sat.name} {gb(sat.end_bytes)} against {gb(other.end_bytes)} booked")
    return ", ".join(bits)


def _duty_line(report: Report) -> str:
    case = report.duty_case
    if case is None:
        return ""
    text = (
        f"At {case.duty:.0%} of the collect, {money(case.recommended_cost_usd)} against "
        f"{money(case.booked_cost_usd)}, latency {hours(case.recommended_latency_seconds)} against "
        f"{hours(case.booked_latency_seconds)}, {_ontime_phrase(case)}. {_end_phrase(case)}"
    )
    cap = report.duty_capped
    if cap is None or cap.latency_cap_hours is None:
        return text
    if cap.recommended_cost_usd == case.recommended_cost_usd:
        return text
    saved = cap.booked_cost_usd - cap.recommended_cost_usd
    return (
        text
        + f" A {cap.latency_cap_hours:.0f} h latency budget spends down to "
        + f"{money(cap.recommended_cost_usd)} ({money(saved)} under booked)."
    )


def _end_phrase(case: DutyCase) -> str:
    bits = []
    for sat in case.recommended_ends:
        booked = next(item for item in case.booked_ends if item.name == sat.name)
        bits.append(f"{sat.name} {gb(sat.end_bytes)} against {gb(booked.end_bytes)} booked")
    if not bits:
        return ""
    return "End fill " + ", ".join(bits) + "."


def _ontime_phrase(case: DutyCase) -> str:
    recommended = percent(case.recommended_ontime_fraction)
    booked = percent(case.booked_ontime_fraction)
    if recommended == booked:
        return f"on time {recommended} either way"
    return f"on time {recommended} against {booked}"


def _rescue(report: Report) -> str:
    booked = _by_key(report, "booked")
    recommended = _by_key(report, "recommended")
    rescued = _rescued_gb(report)
    line = (
        f"{_whole_minutes(booked.conflict_seconds)} → "
        f"{_whole_minutes(recommended.conflict_seconds)} minutes conflict"
    )
    if rescued:
        line = f"{line}, {rescued} rescued"
    return line


def _script() -> str:
    return r"""
(function () {
  function money(value) {
    var sign = value < 0 ? "-" : "";
    var abs = Math.abs(value);
    if (abs >= 10000) {
      return sign + "$" + Math.floor((abs + 50) / 100).toLocaleString("en-US");
    }
    return sign + "$" + (abs / 100).toFixed(2);
  }
  function scenario() {
    var active = document.querySelector(".scenario.on");
    return active ? active.getAttribute("data-scenario") : "budget";
  }
  function rail() {
    return document.querySelector('[data-rail="' + scenario() + '"]');
  }
  function apply() {
    var sc = scenario();
    var sat = document.getElementById("f-sat").value;
    var band = document.getElementById("f-band").value;
    var net = document.getElementById("f-net").value;
    var view = document.getElementById("f-view").value;
    document.querySelectorAll(".card").forEach(function (card) {
      var ok = card.getAttribute("data-scenario") === sc;
      if (sat !== "all" && card.getAttribute("data-sat") !== sat) ok = false;
      if (band !== "all" && card.getAttribute("data-band") !== band) ok = false;
      if (net !== "all" && card.getAttribute("data-net") !== net) ok = false;
      var decision = card.getAttribute("data-decision");
      if (view === "key" && decision !== "conflict" && decision !== "switched" && decision !== "deferred") ok = false;
      if (view === "switched" && decision !== "conflict" && decision !== "switched") ok = false;
      if (view === "dropped" && decision !== "dropped" && decision !== "deferred") ok = false;
      card.classList.toggle("show", ok);
    });
    document.querySelectorAll("details.day").forEach(function (day) {
      if (day.getAttribute("data-scenario") !== sc) {
        day.hidden = true;
        return;
      }
      var any = day.querySelector(".card.show");
      day.hidden = !any;
      if (view !== "key") day.open = true;
    });
    document.querySelectorAll("[data-rail]").forEach(function (node) {
      node.hidden = node.getAttribute("data-rail") !== sc;
    });
    document.querySelectorAll("[data-sell]").forEach(function (node) {
      node.hidden = node.getAttribute("data-sell") !== sc;
    });
  }
  function unchanged(sc) {
    var cards = document.querySelectorAll('.card[data-scenario="' + sc + '"]');
    for (var i = 0; i < cards.length; i++) {
      var box = cards[i].querySelector("input");
      var kept = cards[i].getAttribute("data-kept") === "1";
      if (box.checked !== kept) return false;
    }
    return true;
  }
  function cart() {
    var sc = scenario();
    var node = rail();
    if (!node || node.getAttribute("data-mode") === "booked") return;
    var box = node.querySelector("[data-total]");
    var badge = node.querySelector("[data-modified]");
    if (unchanged(sc)) {
      box.textContent = node.getAttribute("data-official");
      badge.hidden = true;
      return;
    }
    var total = 0;
    document.querySelectorAll('.card[data-scenario="' + sc + '"] input:checked').forEach(function (input) {
      total += Number(input.closest(".card").getAttribute("data-plan"));
    });
    box.textContent = money(total);
    badge.hidden = false;
    badge.textContent = "Modified demo selection";
  }
  document.querySelectorAll(".scenario").forEach(function (button) {
    button.addEventListener("click", function () {
      document.querySelectorAll(".scenario").forEach(function (item) {
        item.classList.toggle("on", item === button);
      });
      apply();
    });
  });
  ["f-sat", "f-band", "f-net", "f-view"].forEach(function (id) {
    document.getElementById(id).addEventListener("change", apply);
  });
  document.querySelectorAll(".card input").forEach(function (input) {
    input.addEventListener("change", function () {
      var node = rail();
      if (node) node.setAttribute("data-mode", "custom");
      cart();
    });
  });
  document.querySelectorAll("[data-compare]").forEach(function (button) {
    button.addEventListener("click", function () {
      var sc = scenario();
      var node = rail();
      node.setAttribute("data-mode", "booked");
      document.querySelectorAll('.card[data-scenario="' + sc + '"] input').forEach(function (input) {
        input.checked = true;
      });
      node.querySelector("[data-total]").textContent = node.getAttribute("data-booked");
      var badge = node.querySelector("[data-modified]");
      badge.hidden = false;
      badge.textContent = "Showing the booked week";
    });
  });
  document.querySelectorAll("[data-reset]").forEach(function (button) {
    button.addEventListener("click", function () {
      var sc = scenario();
      var node = rail();
      node.setAttribute("data-mode", "plan");
      document.querySelectorAll('.card[data-scenario="' + sc + '"] input').forEach(function (input) {
        input.checked = input.closest(".card").getAttribute("data-kept") === "1";
      });
      cart();
    });
  });
  document.querySelectorAll("[data-reserve]").forEach(function (button) {
    button.addEventListener("click", function () {
      button.parentElement.parentElement.querySelector("[data-confirm]").hidden = false;
    });
  });
  function show(tab) {
    document.querySelectorAll("[data-panel]").forEach(function (panel) {
      panel.classList.toggle("active", panel.getAttribute("data-panel") === tab);
    });
    document.querySelectorAll("[data-tab]").forEach(function (button) {
      button.classList.toggle("on", button.getAttribute("data-tab") === tab);
    });
  }
  document.querySelectorAll("[data-tab]").forEach(function (button) {
    button.addEventListener("click", function () { show(button.getAttribute("data-tab")); });
  });
  var form = document.getElementById("list-form");
  form.addEventListener("submit", function (event) {
    event.preventDefault();
    var data = new FormData(form);
    var item = document.createElement("li");
    item.textContent = "Demo listing: " + data.get("station") + " · " + data.get("band") + " · " + data.get("window") + " · $" + data.get("rate") + "/min. Not sent to a network.";
    document.getElementById("demo-listings").prepend(item);
  });
  var initial = (location.hash || "#book").slice(1);
  if (initial === "map" || initial === "sell" || initial === "book") show(initial);
  apply();
})();
"""
