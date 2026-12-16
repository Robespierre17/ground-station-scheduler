"""Self-contained HTML comparison. The page loads nothing else."""

from __future__ import annotations

from html import escape

from gss.assumptions import SSR_CAPACITY_BYTES
from gss.formatutil import gb, hours, minutes_label, money, percent
from gss.models import DutyCase, PlanScore, Report, SatEnd

_CSS = """
:root { color-scheme: light; }
* { box-sizing: border-box; }
body { margin: 0; background: #f4f1ea; color: #1c1915;
  font-family: "Segoe UI", Helvetica, sans-serif; line-height: 1.45; }
main { max-width: 40rem; margin: 0 auto; padding: 1rem 1rem 2.5rem; }
header h1 { font-size: 1.45rem; line-height: 1.2; margin: 0 0 0.3rem; font-weight: 650; }
.kicker { margin: 0; letter-spacing: 0.08em; text-transform: uppercase;
  font-size: 0.72rem; color: #8c2f2f; font-weight: 650; }
.dek { margin: 0.4rem 0 0; color: #3f3a33; }
.tiles { display: grid; grid-template-columns: 1fr 1fr; gap: 0.5rem; margin: 1rem 0; }
.tile { background: #fffdf8; border: 1px solid #e2dcd0; border-radius: 8px; padding: 0.65rem 0.75rem; }
.tile b { display: block; font-size: 1.15rem; font-weight: 700; letter-spacing: -0.01em; }
.tile span { display: block; color: #5c564c; font-size: 0.82rem; }
.tile em { font-style: normal; color: #1f6b3a; font-weight: 650; }
h2 { font-size: 1.05rem; margin: 1.3rem 0 0.4rem; }
ol.notes { margin: 0; padding-left: 1.2rem; }
ol.notes li { margin: 0.45rem 0; }
.plans { list-style: none; margin: 0; padding: 0; }
.plans li { background: #fffdf8; border: 1px solid #e2dcd0; border-radius: 8px;
  padding: 0.7rem 0.8rem; margin: 0.45rem 0; }
.plans li.pick { border-color: #1f6b3a; border-width: 2px; }
.plans b { display: block; font-size: 1rem; }
.plans .nums { display: block; margin: 0.2rem 0; font-variant-numeric: tabular-nums; }
.plans span, .note { color: #5c564c; font-size: 0.82rem; overflow-wrap: break-word; }
.tile span { overflow-wrap: break-word; }
figure { margin: 0.6rem 0 0; }
svg { width: 100%; height: auto; background: #fffdf8; border: 1px solid #e2dcd0; border-radius: 8px; }
figcaption { color: #5c564c; font-size: 0.82rem; margin-top: 0.35rem; }
footer { color: #5c564c; font-size: 0.82rem; }
footer li { margin: 0.35rem 0; }
"""


def render_page(report: Report) -> str:
    """Return one HTML document for a phone or a laptop."""
    title = f"{report.operator} ground station plan"
    body = "\n".join(
        [
            _header(report, title),
            _tiles(report),
            _breakdown(report),
            _chart(report),
            _plans(report),
            _duty(report),
            _notes(report),
            _footer(report),
        ]
    )
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{escape(title)}</title>
<style>{_CSS}</style>
</head>
<body>
<main>
{body}
</main>
</body>
</html>
"""


def _header(report: Report, title: str) -> str:
    return (
        "<header>"
        '<p class="kicker">Helios Imaging · cross-network</p>'
        f"<h1>{escape(title)}</h1>"
        f'<p class="dek">{escape(report.week_label)}, UTC. An independent optimizer across '
        "the networks in the timeline. Not a booking service, and not owned by one provider.</p>"
        "</header>"
    )


def _by_key(report: Report, key: str) -> PlanScore:
    for plan in report.plans:
        if plan.key == key:
            return plan
    raise KeyError(key)


def _tiles(report: Report) -> str:
    booked = _by_key(report, "booked")
    recommended = _by_key(report, "recommended")
    left_aboard = recommended.end_bytes - booked.end_bytes
    tiles = [
        (
            money(recommended.cost_usd),
            f"recommended, booked {money(booked.cost_usd)}. The gap is itemized below.",
        ),
        (
            gb(recommended.delivered_bytes),
            (
                f"expected payload, {gb(max(left_aboard, 0.0))} of backlog "
                "left aboard that booked would have cleared"
            ),
        ),
        (
            percent(recommended.ontime_fraction),
            (
                f"on time, earliest-deadline. {recommended.missed_count} missed, "
                f"{recommended.pending_count} pending at week end"
            ),
        ),
        (
            hours(recommended.latency_seconds),
            f"value-weighted latency, from {hours(booked.latency_seconds)}",
        ),
        (
            minutes_label(recommended.conflict_seconds),
            f"station conflict, from {minutes_label(booked.conflict_seconds)}",
        ),
        (
            str(recommended.paid_twice),
            f"passes paid twice, from {booked.paid_twice}",
        ),
        (
            gb(recommended.peak_bytes),
            (
                f"peak fill, {_of_recorder(recommended.peak_bytes)}, "
                f"from {gb(booked.peak_bytes)} booked"
            ),
        ),
    ]
    rows = "".join(
        f"<div class='tile'><b>{escape(value)}</b><span>{escape(caption)}</span></div>"
        for value, caption in tiles
    )
    return f"<section class='tiles'>{rows}</section>"


def _printed_delta(report: Report, plan: PlanScore, booked: PlanScore) -> float:
    """Dollar gap to print.

    The one-invoice bar uses the itemized invoice line, not a second
    subtraction. Those two floats sit on a half-dollar and were rounding to
    $857 on one Python and $858 on another.
    """
    if plan.key == "one-invoice":
        for item in report.savings:
            if item.key == "invoice":
                return item.usd
    return booked.cost_usd - plan.cost_usd


def _chart(report: Report) -> str:
    booked = _by_key(report, "booked")
    shown = [plan for plan in report.plans if plan.key != "booked"]
    deltas = [max(0.0, _printed_delta(report, plan, booked)) for plan in shown]
    top = max(deltas) if deltas else 1.0
    top = top or 1.0
    width = 440
    bar_h = 22
    gap = 8
    height = 16 + len(shown) * (bar_h + gap)
    parts = [
        f'<svg viewBox="0 0 {width} {height}" role="img" aria-label="Dollars cheaper than booked">',
    ]
    for index, plan in enumerate(shown):
        y = 8 + index * (bar_h + gap)
        delta = _printed_delta(report, plan, booked)
        length = max(2.0, (max(delta, 0.0) / top) * 180)
        if plan.key == "recommended":
            color = "#1f6b3a"
        elif plan.key == "cadence":
            color = "#9a9386"
        else:
            color = "#1e4d7b"
        parts.append(
            f'<text x="0" y="{y + 15}" font-size="12" fill="#1c1915">{escape(plan.label)}</text>'
        )
        parts.append(
            f'<rect x="130" y="{y}" width="{length:.1f}" height="{bar_h}" rx="4" fill="{color}"/>'
        )
        parts.append(
            f'<text x="{136 + length:.1f}" y="{y + 15}" font-size="12" fill="#1c1915">'
            f"-{escape(money(delta))}</text>"
        )
    parts.append("</svg>")
    return (
        "<figure>"
        + "".join(parts)
        + "<figcaption>Cheaper than the booked week. The S-band bar is a command cadence, "
        "not a network choice.</figcaption></figure>"
    )


def _breakdown(report: Report) -> str:
    items = "".join(
        f"<li><b>{escape(item.label)}, {escape(money(item.usd))}</b> {escape(item.detail)}</li>"
        for item in report.savings
    )
    minimum = f"<p class='note'>{escape(report.pair_test_note)}</p>"
    return f"<h2>Where the money goes</h2><ol class='notes'>{items}</ol>{minimum}"


def _plans(report: Report) -> str:
    items: list[str] = []
    for plan in report.plans:
        klass = "pick" if plan.key == "recommended" else ""
        demand = ""
        if plan.overflow_bytes > 1e6:
            demand = f" Overflow {gb(plan.overflow_bytes)}."
        ends = ", ".join(_end_peak(item) for item in plan.ends)
        items.append(
            f"<li class='{klass}'><b>{escape(plan.label)}</b>"
            f"<span class='nums'>{escape(money(plan.cost_usd))} · {escape(gb(plan.delivered_bytes))} "
            f"expected · {escape(gb(plan.realized_bytes))} with hindsight · "
            f"{escape(minutes_label(plan.conflict_seconds))} conflict · "
            f"{plan.paid_twice} paid twice · {plan.passes} passes</span>"
            f"<span>{escape(plan.blurb)} On time {escape(percent(plan.ontime_fraction))}. "
            f"Latency {escape(hours(plan.latency_seconds))}. "
            f"End fill {escape(ends)}.{escape(demand)}</span></li>"
        )
    return "<h2>Plans</h2><ul class='plans'>" + "".join(items) + "</ul>"


def _duty(report: Report) -> str:
    case = report.duty_case
    if case is None:
        return ""
    return (
        "<h2>If imaging were lighter</h2>"
        f"<p class='note'>At {case.duty:.0%} of the 360 s collect, "
        f"{escape(money(case.recommended_cost_usd))} against {escape(money(case.booked_cost_usd))}, "
        f"latency {escape(hours(case.recommended_latency_seconds))} against "
        f"{escape(hours(case.booked_latency_seconds))}, "
        f"{escape(_ontime_phrase(case))}. "
        f"{escape(_end_phrase(case))}"
        f"{_cap_tail(report)}</p>"
    )


def _of_recorder(nbytes: float) -> str:
    return f"{percent(nbytes / SSR_CAPACITY_BYTES)} of the recorder"


def _end_peak(item: SatEnd) -> str:
    return f"{item.name} {gb(item.end_bytes)} (peak {gb(item.peak_bytes)})"


def _end_phrase(case: DutyCase) -> str:
    bits: list[str] = []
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


def _cap_tail(report: Report) -> str:
    sentence = _cap_sentence(report)
    if not sentence:
        return ""
    return " " + sentence


def _cap_sentence(report: Report) -> str:
    """The latency budget, omitted when it buys the same plan as the slack."""
    cap = report.duty_capped
    if cap is None or cap.latency_cap_hours is None:
        return ""
    case = report.duty_case
    if case is not None and cap.recommended_cost_usd == case.recommended_cost_usd:
        return ""
    saved = cap.booked_cost_usd - cap.recommended_cost_usd
    return (
        f"A {cap.latency_cap_hours:.0f} h latency budget spends down to "
        f"{money(cap.recommended_cost_usd)} ({money(saved)} under booked), "
        f"latency {hours(cap.recommended_latency_seconds)} against "
        f"{hours(cap.booked_latency_seconds)} booked. {_end_phrase(cap)}"
    )


def _notes(report: Report) -> str:
    items = "".join(f"<li>{escape(text)}</li>" for text in report.decisions)
    demand = (
        "The recommendation meets the week's collects."
        if report.meets_demand
        else ("The recommendation does not finish the week's collects inside the recorder.")
    )
    accounted = report.accounted
    lead = (
        f"{demand} Accounted loss stays {gb(accounted.loss_bytes)}. "
        f"Actually missing stays {gb(accounted.actually_missing_bytes)}, the Troll TR-4 holes. "
        f"Portal rows flagged on two networks: {accounted.portal_pairs}. "
        f"Invoices that are really paid twice: {accounted.commercial_pairs}."
    )
    return (
        f"<h2>Why these passes</h2><p class='note'>{escape(lead)} "
        f"{escape(report.aws_only_note)}</p><ol class='notes'>{items}</ol>"
    )


def _footer(report: Report) -> str:
    items = "".join(f"<li>{escape(line)}</li>" for line in report.assumptions)
    return f"<h2>Assumptions</h2><footer><ul>{items}</ul></footer>"
