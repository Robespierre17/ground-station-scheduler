"""Self-contained HTML story for the Helios week.

The page is static. Every figure is formatted from the report. Type is a
system stack, so the hero does not reflow when the network is down.
"""

from __future__ import annotations

from datetime import datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal
from html import escape

from gss.formatutil import gb, hours, minutes_label, money, percent
from gss.models import DutyCase, PassWindow, PlanScore, Report

_CSS = """
:root {
  color-scheme: dark;
  --bg: #07090f;
  --bg-2: #10151f;
  --line: rgba(232, 238, 247, 0.12);
  --text: #e8eef7;
  --muted: #93a0b5;
  --accent: #7ee0ff;
  --accent-dim: rgba(126, 224, 255, 0.14);
  --warn: #e7c27a;
}
* { box-sizing: border-box; }
html, body { margin: 0; overflow-x: clip; }
body {
  background:
    radial-gradient(900px 420px at 100% -10%, rgba(126, 224, 255, 0.16), transparent 55%),
    radial-gradient(700px 380px at -20% 8%, rgba(126, 224, 255, 0.08), transparent 50%),
    var(--bg);
  color: var(--text);
  font-family: "Segoe UI", ui-sans-serif, system-ui, sans-serif;
  line-height: 1.5;
  font-size: 1rem;
}
main { max-width: 68rem; margin: 0 auto; padding: 1.25rem 1.1rem 3rem; }
a { color: var(--accent); }
h1, h2, h3, p { overflow-wrap: break-word; }
h3 { margin: 0.2rem 0 0.25rem; font-size: 1rem; }
h1 { font-size: clamp(1.85rem, 7vw, 3.4rem); line-height: 1.08; letter-spacing: -0.03em;
  font-weight: 640; margin: 0.35rem 0 0.7rem; }
h2 { font-size: clamp(1.35rem, 4vw, 1.8rem); letter-spacing: -0.02em; margin: 0 0 0.45rem; font-weight: 620; }
.kicker { margin: 0; letter-spacing: 0.14em; text-transform: uppercase; font-size: 0.72rem;
  color: var(--accent); font-weight: 650; }
.lede { color: var(--muted); font-size: 1.05rem; max-width: 38rem; margin: 0; }
.hero { padding: 1.2rem 0 1.6rem; animation: rise 0.7s ease both; }
.hero-grid { display: grid; gap: 1.25rem; }
.saved { margin: 1.1rem 0 0.2rem; }
.saved b { display: block; font-size: clamp(2.7rem, 12vw, 4.6rem); letter-spacing: -0.04em;
  line-height: 0.95; font-weight: 680; color: var(--accent); }
.saved span { color: var(--muted); }
.pair { margin: 0.2rem 0 0; color: var(--text); }
.micro { display: grid; grid-template-columns: 1fr 1fr; gap: 0.55rem; margin: 1rem 0 0; padding: 0; list-style: none; }
.micro li, .card, .step, .budget, .cred {
  background: rgba(16, 21, 31, 0.86); border: 1px solid var(--line); border-radius: 14px;
}
.micro li { padding: 0.7rem 0.75rem; }
.micro b { display: block; font-size: 1.15rem; }
.micro span, .card p, .step p, .fine { color: var(--muted); font-size: 0.88rem; }
.budget { padding: 0.9rem 1rem; }
.budget b { color: var(--warn); font-size: 1.35rem; letter-spacing: -0.02em; }
section { margin: 2.2rem 0; }
.cards, .steps { display: grid; gap: 0.7rem; }
.card, .step { padding: 0.95rem 1rem; }
.step em { font-style: normal; color: var(--accent); font-weight: 650; letter-spacing: 0.08em; font-size: 0.75rem; }
.compare { display: grid; gap: 0.35rem; margin-top: 1rem; }
.row, .head { display: grid; grid-template-columns: 1.15fr 0.9fr 1fr; gap: 0.35rem;
  align-items: baseline; padding: 0.45rem 0; border-bottom: 1px solid var(--line); }
.head { color: var(--muted); font-size: 0.75rem; letter-spacing: 0.08em; text-transform: uppercase; }
.row b { font-weight: 620; }
.dim { color: var(--muted); }
figure { margin: 1rem 0 0; }
svg { width: 100%; height: auto; display: block; }
figcaption, .note { color: var(--muted); font-size: 0.88rem; }
.legend { display: flex; flex-wrap: wrap; gap: 0.7rem 1rem; margin: 0.6rem 0 0; padding: 0; list-style: none; }
.legend i { display: inline-block; width: 0.7rem; height: 0.7rem; border-radius: 2px; margin-right: 0.35rem; }
.cred { padding: 0.9rem 1rem; margin-top: 0.7rem; }
details { border: 1px solid var(--line); border-radius: 14px; background: rgba(16, 21, 31, 0.72); margin-top: 0.7rem; }
summary { cursor: pointer; padding: 0.85rem 1rem; font-weight: 600; }
details .inner { padding: 0 1rem 1rem; color: var(--muted); }
details li { margin: 0.4rem 0; }
footer { display: flex; flex-wrap: wrap; gap: 0.8rem 1.2rem; margin-top: 2rem; padding-top: 1rem;
  border-top: 1px solid var(--line); color: var(--muted); }
@keyframes rise { from { opacity: 0; transform: translateY(10px); } to { opacity: 1; transform: none; } }
@media (prefers-reduced-motion: reduce) {
  .hero { animation: none; }
}
@media (min-width: 800px) {
  main { padding: 2rem 1.5rem 4rem; }
  .hero-grid { grid-template-columns: 1.35fr 0.8fr; align-items: end; }
  .cards { grid-template-columns: 1fr 1fr 1fr; }
  .steps { grid-template-columns: 1fr 1fr 1fr 1fr; }
  .micro { grid-template-columns: 1fr 1fr 1fr; }
}
"""


def render_page(report: Report) -> str:
    """Return one HTML document for a phone or a laptop."""
    title = f"{report.operator}, across networks"
    body = "\n".join(
        [
            _hero(report),
            _problem(),
            _steps(),
            _results(report),
            _picture(report),
            _credibility(report),
            _method(report),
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


def _by_key(report: Report, key: str) -> PlanScore:
    for plan in report.plans:
        if plan.key == key:
            return plan
    raise KeyError(key)


def _hero(report: Report) -> str:
    booked = _by_key(report, "booked")
    recommended = _by_key(report, "recommended")
    cap = report.duty_capped
    nominal_gap = booked.cost_usd - recommended.cost_usd
    network = _network_decision(report)
    if cap is not None and cap.latency_cap_hours is not None:
        saved = cap.booked_cost_usd - cap.recommended_cost_usd
        headline = money(saved)
        stand = (
            f"Same bookings, {cap.duty:.0%} imaging, "
            f"a {cap.latency_cap_hours:.0f} h latency budget. "
            f"{money(cap.recommended_cost_usd)} against {money(cap.booked_cost_usd)}."
        )
    else:
        headline = money(nominal_gap)
        stand = (
            f"{money(recommended.cost_usd)} recommended against {money(booked.cost_usd)} booked."
        )
    nominal = (
        f"{money(network)} network decision on a week with no spare passes; "
        f"{money(nominal_gap)} total gap including cadence and deferral. "
        f"Payload {gb(recommended.delivered_bytes, places=0)} against "
        f"{gb(booked.delivered_bytes, places=0)}."
    )
    return (
        "<header class='hero'><div class='hero-grid'><div>"
        "<p class='kicker'>Ground station scheduler</p>"
        "<h1>Buy the passes the recorder actually needs.</h1>"
        f"<p class='lede'>The week shown is {escape(report.operator)}, "
        f"{escape(report.week_label)}. An independent optimizer across every "
        "network in the timeline, AWS Ground Station and KSAT among them. "
        "Not a booking service, and not owned by one provider.</p>"
        f"<p class='saved'><b>{escape(headline)}</b><span>saved</span></p>"
        f"<p class='pair'>{escape(stand)}</p>"
        f"<p class='note'>{escape(nominal)}</p>"
        "</div>"
        f"{_budget(report)}"
        "</div></header>"
    )


def _network_decision(report: Report) -> float:
    for label, usd, _color in _gap_segments(report):
        if label == "Network decision":
            return usd
    return 0.0


def _budget(report: Report) -> str:
    cap = report.duty_capped
    if cap is None or cap.latency_cap_hours is None:
        return ""
    recommended_on = percent(cap.recommended_ontime_fraction)
    booked_on = percent(cap.booked_ontime_fraction)
    ontime = (
        f"on time {recommended_on}"
        if recommended_on == booked_on
        else f"on time {recommended_on} against {booked_on}"
    )
    return (
        "<aside class='budget'>"
        f"<p class='kicker'>{cap.duty:.0%} imaging · {cap.latency_cap_hours:.0f} h latency budget</p>"
        f"<p>latency {escape(hours(cap.recommended_latency_seconds))} against "
        f"{escape(hours(cap.booked_latency_seconds))} booked, {escape(ontime)}</p>"
        f"<p class='fine'>{escape(money(cap.recommended_cost_usd))} against "
        f"{escape(money(cap.booked_cost_usd))}. The optimizer spends down to the "
        "latency budget.</p>"
        "</aside>"
    )


def _problem() -> str:
    cards = [
        (
            "Booked by habit",
            "An operator books a command contact every few hours and every payload pass "
            "the week offers, because nothing tells them which ones the recorder needs.",
        ),
        (
            "No view across them",
            "AWS and KSAT price the same sky differently. Nothing in the middle "
            "keeps one invoice and drops the other.",
        ),
        (
            "The recorder pays for it",
            "Bytes the spacecraft cannot hold, and gaps no antenna covers, "
            "are not visible on a single network's screen.",
        ),
    ]
    body = "".join(
        f"<article class='card'><h3>{escape(title)}</h3><p>{escape(text)}</p></article>"
        for title, text in cards
    )
    return (
        "<section>"
        "<p class='kicker'>The problem</p>"
        "<h2>Networks do not optimize each other.</h2>"
        "<p class='lede'>Operators overpay, and they keep contacts that do not change what gets down.</p>"
        f"<div class='cards'>{body}</div>"
        "</section>"
    )


def _steps() -> str:
    rows = [
        ("01", "Ingest", "Every pass and each network's rate card, from one timeline."),
        ("02", "Model", "Imaging onto the recorder, playback off it, earliest deadline first."),
        ("03", "Choose", "The cheapest set that holds the backlog target and the latency budget."),
        ("04", "Show", "The booked week beside the recommendation, with the dollars split."),
    ]
    body = "".join(
        f"<article class='step'><em>{escape(num)}</em><h3>{escape(title)}</h3>"
        f"<p>{escape(text)}</p></article>"
        for num, title, text in rows
    )
    return (
        "<section>"
        "<p class='kicker'>How it works</p>"
        "<h2>Four steps, one recorder.</h2>"
        f"<div class='steps'>{body}</div>"
        "</section>"
    )


def _results(report: Report) -> str:
    booked = _by_key(report, "booked")
    recommended = _by_key(report, "recommended")
    rows = [
        ("Cost", money(booked.cost_usd), money(recommended.cost_usd)),
        ("Payload", gb(booked.delivered_bytes), gb(recommended.delivered_bytes)),
        ("On time", percent(booked.ontime_fraction), percent(recommended.ontime_fraction)),
        ("Latency", hours(booked.latency_seconds), hours(recommended.latency_seconds)),
    ]
    body = "".join(
        f"<div class='row'><span>{escape(label)}</span>"
        f"<span class='dim'>{escape(left)}</span><b>{escape(right)}</b></div>"
        for label, left, right in rows
    )
    ends = _end_line(booked, recommended)
    return (
        "<section>"
        "<p class='kicker'>Results</p>"
        "<h2>The same week, priced once.</h2>"
        "<div class='compare'>"
        "<div class='head'><span></span><span>Booked</span><span>Recommended</span></div>"
        f"{body}</div>"
        f"<p class='note'>{escape(_rescue(report))}</p>"
        f"<p class='note'>End fill {escape(ends)}. "
        f"Recommended peak {escape(gb(recommended.peak_bytes))}, "
        f"booked peak {escape(gb(booked.peak_bytes))}.</p>"
        f"{_stack(report)}"
        "</section>"
    )


def _end_line(booked: PlanScore, recommended: PlanScore) -> str:
    bits: list[str] = []
    for sat in recommended.ends:
        other = next(item for item in booked.ends if item.name == sat.name)
        bits.append(f"{sat.name} {gb(sat.end_bytes)} against {gb(other.end_bytes)} booked")
    return ", ".join(bits)


def _as_shown(amount: float) -> Decimal:
    """The dollars ``money`` will print, so grouped lines add up on the page."""
    cents = Decimal(f"{abs(amount):.6f}").quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    if cents >= 100:
        cents = cents.quantize(Decimal("1"), rounding=ROUND_HALF_UP)
    return cents


def _gap_segments(report: Report) -> list[tuple[str, float, str]]:
    by = {item.key: item for item in report.savings}
    if any(key in by for key in ("cadence", "passes", "invoice", "trim")):
        rows: list[tuple[str, float, str]] = []
        if "cadence" in by:
            rows.append((by["cadence"].label, float(_as_shown(by["cadence"].usd)), "#8b93a7"))
        if "passes" in by:
            rows.append((by["passes"].label, float(_as_shown(by["passes"].usd)), "#e7c27a"))
        shown = [_as_shown(by[key].usd) for key in ("invoice", "trim") if key in by]
        network = float(sum(shown, Decimal(0)))
        if network > 0:
            rows.append(("Network decision", network, "#7ee0ff"))
        return [(label, usd, color) for label, usd, color in rows if usd > 0]
    palette = ("#8b93a7", "#e7c27a", "#7ee0ff", "#9a9386")
    return [
        (item.label, float(_as_shown(item.usd)), palette[index % len(palette)])
        for index, item in enumerate(report.savings)
        if item.usd > 0
    ]


def _stack(report: Report) -> str:
    parts = _gap_segments(report)
    if not parts:
        return ""
    total = sum(usd for _label, usd, _color in parts)
    width = 640
    height = 86
    x = 0.0
    shapes: list[str] = []
    for label, usd, color in parts:
        span = (usd / total) * width if total else 0.0
        shapes.append(
            f'<rect x="{x:.1f}" y="18" width="{max(span, 0.5):.1f}" height="28" rx="4" fill="{color}">'
            f"<title>{escape(label)} {escape(money(usd))}</title></rect>"
        )
        x += span
    legend = "".join(
        f"<li><i style='background:{color}'></i>{escape(label)}, {escape(money(usd))}</li>"
        for label, usd, color in parts
    )
    booked = _by_key(report, "booked")
    recommended = _by_key(report, "recommended")
    gap = booked.cost_usd - recommended.cost_usd
    return (
        "<figure>"
        f'<svg viewBox="0 0 {width} {height}" role="img" '
        f'aria-label="Split of {escape(money(gap))}">' + "".join(shapes) + "</svg>"
        f"<figcaption>Of the {escape(money(gap))} gap. "
        "Command cadence is an operator choice, not a network win.</figcaption>"
        f"<ul class='legend'>{legend}</ul>"
        "</figure>"
    )


def _rescue(report: Report) -> str:
    """Conflict minutes, and the bytes the move keeps on the air."""
    booked = _by_key(report, "booked")
    recommended = _by_key(report, "recommended")
    left = _whole_minutes(booked.conflict_seconds)
    right = _whole_minutes(recommended.conflict_seconds)
    rescued = ""
    for text in report.decisions:
        if "would lose" in text and "GB" in text:
            start = text.index("would lose ") + len("would lose ")
            rescued = text[start:].split(" during", 1)[0]
            break
    line = f"{left} → {right} minutes conflict"
    if rescued:
        line = f"{line}, {rescued} rescued"
    return line


def _whole_minutes(seconds: float) -> str:
    minutes = seconds / 60.0
    if abs(minutes - round(minutes)) < 0.05:
        return str(round(minutes))
    return f"{minutes:.1f}"


def _picture(report: Report) -> str:
    windows = report.windows
    if len(windows) < 2:
        return ""
    chart, note = _pass_map(windows)
    return (
        "<section>"
        "<p class='kicker'>One picture</p>"
        "<h2>Every booked pass, and which ones stay.</h2>"
        "<p class='lede'>One row per site, across the week. A filled dot is still bought. "
        "A hollow dot is left unbought.</p>"
        f"{chart}"
        f"<p class='note'>{escape(note)}</p>"
        "</section>"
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
        deepest = 1
        for day in days:
            deepest = max(deepest, cell_rows(len(grouped.get((site, day), []))))
        row_heights.append(deepest * pitch + 8)
    width = label_w + len(days) * day_w
    height = header + sum(row_heights) + 4
    parts = [
        f'<svg viewBox="0 0 {width:.0f} {height:.0f}" role="img" '
        'aria-label="Booked passes by site. Filled dots are kept.">',
    ]
    for index, day in enumerate(days):
        x = label_w + index * day_w
        parts.append(f'<text x="{x + 2:.1f}" y="12" fill="#93a0b5" font-size="10">{day.day}</text>')
    top = header
    moves: list[str] = []
    for site, row_h in zip(sites, row_heights, strict=True):
        parts.append(
            f'<text x="0" y="{top + row_h / 2:.1f}" fill="#e8eef7" font-size="10">{escape(site)}</text>'
        )
        for index, day in enumerate(days):
            cell = sorted(
                grouped.get((site, day), []), key=lambda item: (item.aos, item.station_label)
            )
            for offset, item in enumerate(cell):
                cx = label_w + index * day_w + 4 + (offset % cols) * pitch
                cy = top + 6 + (offset // cols) * pitch
                if item.kept:
                    fill = "#7ee0ff"
                    stroke = "#e7c27a" if item.moved_to else "none"
                else:
                    fill = "none"
                    stroke = "#8b93a7"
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
        "<ul class='legend'><li><i style='background:#7ee0ff'></i>Kept</li>"
        "<li><i style='background:transparent;border:1px solid #8b93a7'></i>Unbought</li></ul>"
    )
    figure = "<figure>" + "".join(parts) + legend + "</figure>"
    return figure, note


def _cadence(report: Report) -> str:
    rows = _command_days(report.windows)
    if len(rows) < 2:
        return ""
    sites = sorted({item.site_name for item in report.windows if item.band == "S"})
    where = sites[0] if len(sites) == 1 else "the command sites"
    chart = _day_bars(rows)
    booked = sum(booked_n for _day, booked_n, _kept in rows)
    kept = sum(kept_n for _day, _booked_n, kept_n in rows)
    return f"<p>Command contacts at {escape(where)}. {booked} booked, {kept} kept.</p>{chart}"


def _command_days(windows: list[PassWindow]) -> list[tuple[datetime, int, int]]:
    command = [item for item in windows if item.band == "S"]
    if not command:
        return []
    start = min(item.aos for item in command)
    origin = start.replace(hour=0, minute=0, second=0, microsecond=0)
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
    height = 220
    pad_l, pad_b, pad_t, pad_r = 32, 28, 12, 8
    inner_w = width - pad_l - pad_r
    inner_h = height - pad_t - pad_b
    peak = max(max(booked, kept) for _day, booked, kept in rows) or 1
    group = inner_w / len(rows)
    bar = group * 0.28
    parts = [
        f'<svg viewBox="0 0 {width} {height}" role="img" aria-label="Command contacts by day">',
    ]
    for frac in (0, 0.5, 1):
        y = pad_t + inner_h * (1 - frac)
        label = str(round(peak * frac))
        parts.append(
            f'<line x1="{pad_l}" y1="{y:.1f}" x2="{width - pad_r}" y2="{y:.1f}" '
            f'stroke="rgba(232,238,247,0.12)"/>'
        )
        parts.append(f'<text x="0" y="{y + 4:.1f}" fill="#93a0b5" font-size="11">{label}</text>')
    for index, (day, booked, kept) in enumerate(rows):
        gx = pad_l + index * group + group * 0.18
        booked_h = inner_h * (booked / peak)
        kept_h = inner_h * (kept / peak)
        parts.append(
            f'<rect x="{gx:.1f}" y="{pad_t + inner_h - booked_h:.1f}" width="{bar:.1f}" '
            f'height="{booked_h:.1f}" rx="3" fill="#8b93a7">'
            f"<title>Booked {booked}</title></rect>"
        )
        parts.append(
            f'<rect x="{gx + bar + 3:.1f}" y="{pad_t + inner_h - kept_h:.1f}" width="{bar:.1f}" '
            f'height="{max(kept_h, 0):.1f}" rx="3" fill="#7ee0ff">'
            f"<title>Kept {kept}</title></rect>"
        )
        parts.append(
            f'<text x="{gx:.1f}" y="{height - 8}" fill="#93a0b5" font-size="11">{day.day}</text>'
        )
    parts.append("</svg>")
    return (
        "<figure>"
        + "".join(parts)
        + "<ul class='legend'><li><i style='background:#8b93a7'></i>Booked</li>"
        "<li><i style='background:#7ee0ff'></i>Recommended</li></ul>"
        "<figcaption>Day of the month. Gray is booked. Blue is still bought.</figcaption>"
        "</figure>"
    )


def _credibility(report: Report) -> str:
    aurora = next((text for text in report.decisions if "missed its" in text), "")
    mask = _sentence(report, "5°")
    price = _ksat_line(report)
    cards = [text for text in (mask, price, aurora, report.pair_test_note) if text]
    body = "".join(f"<article class='cred'><p>{escape(text)}</p></article>" for text in cards[:3])
    return (
        "<section>"
        "<p class='kicker'>What is real</p>"
        "<h2>The physics stays. The prices are labeled.</h2>"
        f"{body}"
        "</section>"
    )


def _sentence(report: Report, needle: str) -> str:
    for line in report.assumptions:
        if needle in line:
            head, _sep, _rest = line.partition(". ")
            return head if head.endswith(".") else head + "."
    return ""


def _ksat_line(report: Report) -> str:
    for line in report.assumptions:
        if "not a KSAT tariff" not in line:
            continue
        head, _sep, _rest = line.partition(". ")
        first = head if head.endswith(".") else head + "."
        return f"{first} They are not a KSAT tariff."
    return ""


def _method(report: Report) -> str:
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
    duty = _duty_line(report)
    return (
        "<details class='working'>"
        "<summary>The working numbers</summary>"
        "<div class='inner'>"
        f"<p>{escape(lead)}</p>"
        f"<p>Recommended misses {recommended.missed_count}, "
        f"pending {recommended.pending_count}. Booked misses {booked.missed_count}, "
        f"pending {booked.pending_count}. "
        f"{escape(duty)}</p>"
        "<h3>Where the money goes</h3>"
        f"<ul>{saving_bits}</ul>"
        f"{_cadence(report)}"
        "<h3>The four plans</h3>"
        f"<ul>{plans}</ul>"
        "<h3>Why these passes</h3>"
        f"<ol>{decisions}</ol>"
        "<h3>Assumptions</h3>"
        f"<ul>{assumptions}</ul>"
        "</div></details>"
    )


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
    if (
        cap is None
        or cap.latency_cap_hours is None
        or cap.recommended_cost_usd == case.recommended_cost_usd
    ):
        return text
    saved = cap.booked_cost_usd - cap.recommended_cost_usd
    return (
        text
        + f" A {cap.latency_cap_hours:.0f} h latency budget spends down to "
        + f"{money(cap.recommended_cost_usd)} ({money(saved)} under booked), "
        + f"latency {hours(cap.recommended_latency_seconds)} against "
        + f"{hours(cap.booked_latency_seconds)} booked. {_end_phrase(cap)}"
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


def _footer(report: Report) -> str:
    return (
        "<footer>"
        f"<span>{escape(report.operator)}</span>"
        '<a href="https://github.com/Robespierre17/ground-station-scheduler">Source</a>'
        '<a href="https://robespierre17.github.io/">More demos</a>'
        "</footer>"
    )
