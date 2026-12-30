"""Static marketplace page: compare upcoming passes and demo-book one.

Every figure is generated from the planner or from skyfield passes. Type is a
system stack, so the layout does not depend on a font CDN. Compare, sort, and
the booking sheet run in the browser from data baked into the page.
"""

from __future__ import annotations

import json
from html import escape

from gss.formatutil import gb, hours, minutes_label, money, percent
from gss.market import (
    CATALOG,
    MARKET_NOW,
    PROFILES,
    STATIONS,
    Needs,
    best_pass,
    build_passes,
    craft_payload,
    filter_passes,
    pass_payload,
)
from gss.models import PlanScore, Report

_CSS = """
:root {
  color-scheme: light;
  --bg: #f3f5f8;
  --card: #fff;
  --ink: #142033;
  --muted: #5b6b80;
  --line: #d7e0ea;
  --accent: #0b6bcb;
  --accent-soft: #e7f2fc;
  --good: #0f7a4a;
  --good-soft: #e6f6ee;
  --warn: #8a5a00;
  --warn-soft: #fff4d8;
  --best: #0b6bcb;
}
* { box-sizing: border-box; }
[hidden] { display: none !important; }
html, body { margin: 0; overflow-x: clip; }
body {
  background: var(--bg); color: var(--ink);
  font-family: "Segoe UI", ui-sans-serif, system-ui, sans-serif;
  line-height: 1.45; font-size: 1rem;
}
button, select, input { font: inherit; color: inherit; }
.nums { font-variant-numeric: tabular-nums; }
.appbar {
  background: var(--card); border-bottom: 1px solid var(--line);
  padding: 0.85rem 1rem 0.75rem; position: sticky; top: 0; z-index: 5;
}
.brand-row { display: flex; flex-wrap: wrap; gap: 0.45rem; align-items: center; }
.brand { font-weight: 750; letter-spacing: -0.03em; font-size: 1.05rem; }
.pill, .badge {
  display: inline-block; border-radius: 999px; padding: 0.14rem 0.55rem;
  font-size: 0.75rem; border: 1px solid var(--line); background: #f8fafc;
}
.pill.demo { background: var(--warn-soft); color: var(--warn); border-color: transparent; font-weight: 700; }
main { max-width: 72rem; margin: 0 auto; padding: 0.85rem 0.85rem 5.5rem; }
.hero { margin: 0.2rem 0 0.8rem; }
.hero h1 { margin: 0.15rem 0 0.35rem; font-size: 1.45rem; letter-spacing: -0.03em; line-height: 1.2; }
.fine, .note { color: var(--muted); font-size: 0.88rem; }
.kicker { margin: 0; color: var(--accent); font-size: 0.72rem; font-weight: 750; letter-spacing: 0.08em; text-transform: uppercase; }
.mobile-note { display: none; }
.panel, .card, .sheet, details.insights {
  background: var(--card); border: 1px solid var(--line); border-radius: 14px;
}
.panel { padding: 0.85rem; margin: 0 0 0.75rem; }
.chips, .sorts, .needs, .craft-meta { display: flex; flex-wrap: wrap; gap: 0.4rem; }
.chips button, .sorts button, .book, .ghost {
  border: 1px solid var(--line); background: #fff; border-radius: 999px;
  padding: 0.45rem 0.75rem; min-height: 2.4rem;
}
.chips button .op { color: var(--muted); font-size: 0.82rem; }
.chips button.on, .sorts button.on { background: var(--accent); color: #fff; border-color: var(--accent); }
.chips button.on .op { color: #e8f2fc; }
.needs { margin-top: 0.7rem; }
.needs label, .custom label { display: flex; flex-direction: column; gap: 0.2rem; font-size: 0.78rem; color: var(--muted); flex: 1 1 8.5rem; min-width: 0; }
.needs input, .needs select, .custom input, .custom select {
  border: 1px solid var(--line); border-radius: 10px; padding: 0.5rem 0.55rem; background: #fff; min-height: 2.5rem;
  width: 100%; min-width: 0; max-width: 100%;
}
.custom { display: none; margin-top: 0.75rem; padding-top: 0.7rem; border-top: 1px solid var(--line); }
.custom.open { display: block; }
.custom-grid { display: grid; gap: 0.5rem; grid-template-columns: 1fr 1fr; }
.craft-meta { margin-top: 0.55rem; }
.toolbar { display: flex; flex-wrap: wrap; gap: 0.45rem; align-items: center; justify-content: space-between; margin: 0.2rem 0 0.55rem; }
.best-banner {
  background: var(--accent-soft); color: #0a3d73; border-radius: 12px;
  padding: 0.65rem 0.75rem; margin: 0 0 0.6rem;
}
.pass {
  background: var(--card); border: 1px solid var(--line); border-radius: 14px;
  padding: 0.8rem 0.85rem; margin: 0 0 0.55rem;
}
.pass.best { border-color: #9cc4ee; box-shadow: 0 0 0 2px var(--accent-soft); }
.pass-top { display: flex; justify-content: space-between; gap: 0.6rem; align-items: flex-start; }
.pass h3 { margin: 0.1rem 0; font-size: 1.02rem; }
.price { font-size: 1.2rem; font-weight: 750; letter-spacing: -0.03em; }
.meta { display: flex; flex-wrap: wrap; gap: 0.3rem; margin: 0.35rem 0; }
.badge.best { background: var(--accent); color: #fff; border-color: transparent; }
.badge.published { background: var(--good-soft); color: var(--good); border-color: transparent; }
.badge.illustrative { background: var(--warn-soft); color: var(--warn); border-color: transparent; }
.badge.aws { background: #fff4e5; color: #9a4d00; border-color: transparent; }
.badge.ksat { background: #e7f6ee; color: #0f7a4a; border-color: transparent; }
.book { background: var(--accent); color: #fff; border-color: var(--accent); font-weight: 700; width: 100%; margin-top: 0.45rem; border-radius: 12px; }
.sheet-wrap {
  position: fixed; inset: 0; background: rgba(16, 28, 46, 0.45);
  display: flex; align-items: flex-end; justify-content: center; z-index: 20; padding: 0.6rem;
}
.sheet { width: min(32rem, 100%); padding: 1rem 1rem 1.1rem; }
.sheet h2 { margin: 0.2rem 0 0.4rem; }
.sheet dl { display: grid; grid-template-columns: 7.5rem 1fr; gap: 0.3rem 0.6rem; margin: 0.6rem 0; align-items: baseline; }
.sheet dt { color: var(--muted); }
.sheet dd { margin: 0; font-weight: 650; overflow-wrap: anywhere; }
.ghost { width: 100%; margin-top: 0.4rem; border-radius: 12px; }
details.insights { margin-top: 1rem; }
details.insights summary { cursor: pointer; padding: 0.85rem; font-weight: 700; }
details.insights .inner { padding: 0 0.85rem 0.95rem; }
.split { margin: 0.4rem 0; padding: 0; list-style: none; }
.split li { display: flex; justify-content: space-between; gap: 0.6rem; padding: 0.18rem 0; }
.empty { padding: 1rem; text-align: center; color: var(--muted); }
@media (max-width: 719px) {
  .hero h1 { font-size: 1.22rem; }
  .hero .fine { display: none; }
  .hero .mobile-note { display: block; }
  .chips { flex-wrap: nowrap; overflow-x: auto; padding-bottom: 0.2rem; }
  .chips button { flex: 0 0 auto; }
  .needs { display: grid; grid-template-columns: minmax(0, 1fr) minmax(0, 1fr); }
  .best-banner { font-size: 0.92rem; }
  main { padding-bottom: 2rem; }
}
@media (min-width: 720px) {
  .hero h1 { font-size: 1.85rem; }
  .pass { display: grid; grid-template-columns: minmax(0, 1fr) 9.5rem; gap: 0.6rem; align-items: center; }
  .book { width: auto; margin-top: 0; }
  .custom-grid { grid-template-columns: repeat(3, 1fr); }
  .sheet-wrap { align-items: center; }
}
"""


def render_page(report: Report) -> str:
    """Return the marketplace page for a phone or a laptop."""
    payload = _market_payload()
    title = "Ground station market"
    body = "\n".join(
        [
            _appbar(),
            "<main>",
            _hero(),
            _picker(),
            _results_shell(),
            _insights(report),
            "</main>",
            _sheet(),
            f"<script type='application/json' id='market-data'>{payload}</script>",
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
{body}
<script>{_script()}</script>
</body>
</html>
"""


def _market_payload() -> str:
    passes = build_passes()
    default_needs = Needs("helios-1", "X", 5.0, 24.0)
    visible = filter_passes(passes, default_needs)
    winner = best_pass(visible)
    blob = {
        "now": MARKET_NOW.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "default_best": None if winner is None else winner.id,
        "catalog": [craft_payload(item) for item in CATALOG],
        "profiles": [craft_payload(item) for item in PROFILES],
        "stations": [
            {
                "id": item.id,
                "name": item.name,
                "network": item.network,
                "network_label": item.network_label,
            }
            for item in STATIONS
        ],
        "passes": [pass_payload(item) for item in passes],
    }
    return json.dumps(blob, separators=(",", ":"))


def _appbar() -> str:
    return (
        "<header class='appbar'>"
        "<div class='brand-row'>"
        "<span class='brand'>Ground station market</span>"
        "<span class='pill demo'>Demo · no real booking</span>"
        "<span class='pill'>Any operator · AWS Ground Station and KSAT</span>"
        "</div>"
        "</header>"
    )


def _hero() -> str:
    return (
        "<section class='hero'>"
        "<p class='kicker'>Compare networks, then book</p>"
        "<h1>Compare every network's upcoming passes, then book.</h1>"
        "<p class='fine'>Pick a satellite or enter an orbit. Passes are skyfield visibility "
        "against station coordinates. AWS prices are published. KSAT prices are "
        "illustrative, not a tariff. Booking is a demo only.</p>"
        "<p class='fine mobile-note'>Skyfield passes · AWS published · KSAT illustrative · demo booking</p>"
        "</section>"
    )


def _picker() -> str:
    chips = "".join(
        (
            f"<button type='button' class='{'on' if item.id == 'helios-1' else ''}' "
            f"data-craft='{escape(item.id)}'>{escape(item.name)}"
            f"<span class='op'> · {escape(item.operator)}</span></button>"
        )
        for item in CATALOG
    )
    return (
        "<section class='panel' id='picker'>"
        "<p class='kicker'>Satellite</p>"
        f"<div class='chips' id='craft-chips'>{chips}"
        "<button type='button' data-craft='custom'>Custom orbit</button></div>"
        "<div class='craft-meta' id='craft-meta'></div>"
        "<div class='custom' id='custom-form'>"
        "<div class='custom-grid'>"
        "<label>Orbit type<select id='c-type'>"
        "<option value='sso'>Sun-synchronous</option>"
        "<option value='leo'>Mid-inclination LEO</option>"
        "<option value='polar'>Polar</option>"
        "</select></label>"
        "<label>Altitude km<input id='c-alt' type='number' min='300' max='900' value='550'></label>"
        "<label>Inclination °<input id='c-inc' type='number' min='0' max='98' step='0.1' value='97.6'></label>"
        "</div>"
        "<p class='fine'>Custom requests snap to the nearest orbit already propagated "
        "with skyfield. Low-inclination craft cannot see Svalbard.</p>"
        "</div>"
        "<div class='needs'>"
        "<label>Data needed GB<input id='n-gb' type='number' min='0' step='0.5' value='5'></label>"
        "<label>Latency budget h<input id='n-lat' type='number' min='1' max='48' step='1' value='24'></label>"
        "<label>Band<select id='n-band'><option value='X'>X-band</option>"
        "<option value='S'>S-band</option><option value='all'>Either band</option></select></label>"
        "<label>Network<select id='n-net'><option value='all'>All networks</option>"
        "<option value='aws-ground-station'>AWS Ground Station</option>"
        "<option value='ksat'>KSAT</option></select></label>"
        "</div>"
        "</section>"
    )


def _results_shell() -> str:
    return (
        "<section id='results'>"
        "<div class='toolbar'>"
        "<div class='sorts' role='group' aria-label='Sort passes'>"
        "<button type='button' class='on' data-sort='cheapest'>Cheapest</button>"
        "<button type='button' data-sort='soonest'>Soonest</button>"
        "<button type='button' data-sort='data'>Most data</button>"
        "</div>"
        "<p class='fine nums' id='result-count'></p>"
        "</div>"
        "<div class='best-banner' id='best-banner' hidden></div>"
        "<div id='pass-list'></div>"
        "</section>"
    )


def _sheet() -> str:
    return (
        "<div class='sheet-wrap' id='sheet' hidden>"
        "<div class='sheet' role='dialog' aria-labelledby='sheet-title' aria-modal='true'>"
        "<p class='kicker'>Demo confirmation</p>"
        "<h2 id='sheet-title'>Pass reserved in this demo</h2>"
        "<p class='fine'>No network was contacted. No sign-in. No payment.</p>"
        "<dl>"
        "<dt>Booking ref</dt><dd class='nums' id='c-ref'></dd>"
        "<dt>Satellite</dt><dd id='c-sat'></dd>"
        "<dt>Network</dt><dd id='c-net'></dd>"
        "<dt>Station</dt><dd id='c-st'></dd>"
        "<dt>Start</dt><dd class='nums' id='c-when'></dd>"
        "<dt>Duration</dt><dd class='nums' id='c-dur'></dd>"
        "<dt>Est. downlink</dt><dd class='nums' id='c-gb'></dd>"
        "<dt>Price basis</dt><dd id='c-basis'></dd>"
        "<dt>Total</dt><dd class='nums price' id='c-total'></dd>"
        "</dl>"
        "<button type='button' class='ghost' id='sheet-close'>Close</button>"
        "</div></div>"
    )


def _by_key(report: Report, key: str) -> PlanScore:
    for plan in report.plans:
        if plan.key == key:
            return plan
    raise KeyError(key)


def _insights(report: Report) -> str:
    booked = _by_key(report, "booked")
    recommended = _by_key(report, "recommended")
    gap = booked.cost_usd - recommended.cost_usd
    split = "".join(
        f"<li><span>{escape(item.label)}</span><span class='nums'>{escape(money(item.usd))}</span></li>"
        for item in report.savings
    )
    decisions = "".join(f"<li>{escape(text)}</li>" for text in report.decisions[:6])
    return (
        "<details class='insights'>"
        "<summary>Helios week planner · recommended vs booked</summary>"
        "<div class='inner'>"
        "<p class='fine'>The same analytical engine still prices the Helios Imaging week "
        f"{escape(report.week_label)}. Recommended {escape(money(recommended.cost_usd))} against "
        f"booked {escape(money(booked.cost_usd))}, a {escape(money(gap))} gap. "
        f"Conflict {escape(minutes_label(booked.conflict_seconds))} booked to "
        f"{escape(minutes_label(recommended.conflict_seconds))} recommended. "
        f"On time {escape(percent(recommended.ontime_fraction))}. "
        f"Latency {escape(hours(recommended.latency_seconds))}.</p>"
        f"<ul class='split'>{split}</ul>"
        f"<p class='fine'>Accounted loss stays {escape(gb(report.accounted.loss_bytes))}. "
        f"Actually missing stays {escape(gb(report.accounted.actually_missing_bytes))}. "
        "KSAT rates on that week are illustrative. AWS Punta Arenas wideband is the "
        "published $25/min rate.</p>"
        "<p class='fine'>Playback is earliest-deadline. Demand is met at the backlog target. "
        "Recorder peak stays inside the margin.</p>"
        f"<ol>{decisions}</ol>"
        "</div></details>"
    )


def _script() -> str:
    return r"""
(function () {
  var data = JSON.parse(document.getElementById("market-data").textContent);
  var now = Date.parse(data.now);
  var state = { craft: "helios-1", sort: "cheapest" };

  function craftMeta(id) {
    var all = data.catalog.concat(data.profiles);
    for (var i = 0; i < all.length; i++) if (all[i].id === id) return all[i];
    return data.catalog[0];
  }
  function syncCustomFields() {
    var kind = document.getElementById("c-type").value;
    if (kind === "sso") {
      document.getElementById("c-inc").value = "97.6";
      if (Number(document.getElementById("c-alt").value) < 450) {
        document.getElementById("c-alt").value = "550";
      }
    } else if (kind === "polar") {
      document.getElementById("c-inc").value = "90";
      document.getElementById("c-alt").value = "550";
    } else if (kind === "leo") {
      document.getElementById("c-inc").value = "51.6";
      document.getElementById("c-alt").value = "420";
    }
    var profile = nearestProfile();
    document.getElementById("c-alt").value = String(profile.altitude_km);
    document.getElementById("c-inc").value = String(profile.inclination_deg);
  }
  function nearestProfile() {
    var kind = document.getElementById("c-type").value;
    var alt = Number(document.getElementById("c-alt").value);
    var inc = Number(document.getElementById("c-inc").value);
    var pool = data.profiles.filter(function (item) {
      if (kind === "sso") return item.orbit_type === "sso";
      if (kind === "polar") return item.orbit_type === "polar";
      return item.orbit_type === "leo";
    });
    pool.sort(function (a, b) {
      if (kind === "leo") {
        var da = Math.abs(a.inclination_deg - inc) * 4 + Math.abs(a.altitude_km - alt);
        var db = Math.abs(b.inclination_deg - inc) * 4 + Math.abs(b.altitude_km - alt);
        return da - db;
      }
      return Math.abs(a.altitude_km - alt) - Math.abs(b.altitude_km - alt);
    });
    return pool[0];
  }
  function needs() {
    return {
      craft: state.craft,
      band: document.getElementById("n-band").value,
      minGb: Number(document.getElementById("n-gb").value) || 0,
      latencyH: Number(document.getElementById("n-lat").value) || 24,
      network: document.getElementById("n-net").value
    };
  }
  function matches(item, need) {
    if (item.craft_id !== need.craft) return false;
    if (need.band !== "all" && item.band !== need.band) return false;
    if (need.network !== "all" && item.network !== need.network) return false;
    var aos = Date.parse(item.aos);
    if (aos > now + need.latencyH * 3600 * 1000) return false;
    if (item.expected_gb + 1e-9 < need.minGb) return false;
    return true;
  }
  function sortRows(rows, key) {
    var copy = rows.slice();
    copy.sort(function (a, b) {
      if (key === "soonest") return Date.parse(a.aos) - Date.parse(b.aos) || a.price_usd - b.price_usd;
      if (key === "data") return b.expected_gb - a.expected_gb || a.price_usd - b.price_usd;
      return a.price_usd - b.price_usd || Date.parse(a.aos) - Date.parse(b.aos) || b.expected_gb - a.expected_gb;
    });
    return copy;
  }
  function bestOf(rows) {
    if (!rows.length) return null;
    return sortRows(rows, "cheapest")[0];
  }
  function relative(iso) {
    var delta = Date.parse(iso) - now;
    var mins = Math.round(delta / 60000);
    if (mins < 60) return "in " + mins + " min";
    var hours = Math.floor(mins / 60);
    var rem = mins % 60;
    if (hours < 48) return "in " + hours + " h " + rem + " min";
    return iso;
  }
  function localish(iso) {
    var d = new Date(iso);
    return d.toUTCString().replace("GMT", "UTC");
  }
  function paintMeta() {
    var meta = craftMeta(state.craft);
    document.getElementById("craft-meta").innerHTML =
      "<span class='badge'>" + meta.operator + "</span>" +
      "<span class='badge'>" + meta.orbit_type.toUpperCase() + "</span>" +
      "<span class='badge nums'>" + meta.altitude_km + " km</span>" +
      "<span class='badge nums'>" + meta.inclination_deg + "°</span>";
  }
  function render() {
    paintMeta();
    var need = needs();
    var rows = sortRows(data.passes.filter(function (item) { return matches(item, need); }), state.sort);
    var winner = bestOf(rows);
    document.getElementById("result-count").textContent = rows.length + " passes";
    var banner = document.getElementById("best-banner");
    if (winner) {
      banner.hidden = false;
      banner.innerHTML = "<b>Best</b> · cheapest pass that meets these needs · " +
        winner.network_label + " · " + winner.station_name + " · " + winner.price_label +
        " · " + winner.expected_label;
    } else {
      banner.hidden = true;
    }
    var list = document.getElementById("pass-list");
    if (!rows.length) {
      list.innerHTML = "<p class='empty'>No pass meets these needs in the lookahead. Loosen the data or latency budget.</p>";
      return;
    }
    list.innerHTML = rows.map(function (item) {
      var best = winner && item.id === winner.id;
      var netClass = item.network === "ksat" ? "ksat" : "aws";
      var basisClass = item.price_basis === "published" ? "published" : "illustrative";
      return "<article class='pass" + (best ? " best" : "") + "' data-id='" + item.id + "'>" +
        "<div><div class='pass-top'><h3 class='nums'>" + item.aos.replace("T", " ").replace("Z", "Z") +
        "</h3><div class='price nums'>" + item.price_label + "</div></div>" +
        "<p class='fine'>" + relative(item.aos) + " · " + localish(item.aos) + "</p>" +
        "<div class='meta'>" +
        (best ? "<span class='badge best'>Best</span>" : "") +
        "<span class='badge " + netClass + "'>" + item.network_label + "</span>" +
        "<span class='badge'>" + item.station_name + "</span>" +
        "<span class='badge'>" + (item.band === "X" ? "X-band" : "S-band") + "</span>" +
        "<span class='badge " + basisClass + "'>" + item.basis_label + "</span>" +
        "</div>" +
        "<p class='nums'>" + item.duration_label + " · " + item.expected_label + " · " +
        item.rate_label + " · peak " + item.max_elevation_deg + "°</p></div>" +
        "<button type='button' class='book' data-book='" + item.id + "'>Book</button>" +
        "</article>";
    }).join("");
  }
  function openSheet(id) {
    var item = data.passes.filter(function (row) { return row.id === id; })[0];
    if (!item) return;
    document.getElementById("c-ref").textContent = item.booking_ref;
    document.getElementById("c-sat").textContent = item.craft_name + " · " + item.operator;
    document.getElementById("c-net").textContent = item.network_label;
    document.getElementById("c-st").textContent = item.station_name;
    document.getElementById("c-when").textContent = item.aos + " · " + relative(item.aos);
    document.getElementById("c-dur").textContent = item.duration_label;
    document.getElementById("c-gb").textContent = item.expected_label;
    document.getElementById("c-basis").textContent = item.basis_label + " · " + item.rate_label;
    document.getElementById("c-total").textContent = item.price_label;
    document.getElementById("sheet").hidden = false;
  }
  document.getElementById("craft-chips").addEventListener("click", function (event) {
    var button = event.target.closest("button");
    if (!button) return;
    document.querySelectorAll("#craft-chips button").forEach(function (node) {
      node.classList.toggle("on", node === button);
    });
    var custom = document.getElementById("custom-form");
    if (button.getAttribute("data-craft") === "custom") {
      custom.classList.add("open");
      syncCustomFields();
      state.craft = nearestProfile().id;
    } else {
      custom.classList.remove("open");
      state.craft = button.getAttribute("data-craft");
    }
    render();
  });
  ["c-type", "c-alt", "c-inc"].forEach(function (id) {
    document.getElementById(id).addEventListener("change", function () {
      if (!document.getElementById("custom-form").classList.contains("open")) return;
      if (id === "c-type") syncCustomFields();
      else {
        var profile = nearestProfile();
        document.getElementById("c-alt").value = String(profile.altitude_km);
        document.getElementById("c-inc").value = String(profile.inclination_deg);
      }
      state.craft = nearestProfile().id;
      render();
    });
  });
  ["n-gb", "n-lat", "n-band", "n-net"].forEach(function (id) {
    document.getElementById(id).addEventListener("change", render);
    document.getElementById(id).addEventListener("input", render);
  });
  document.querySelectorAll("[data-sort]").forEach(function (button) {
    button.addEventListener("click", function () {
      state.sort = button.getAttribute("data-sort");
      document.querySelectorAll("[data-sort]").forEach(function (node) {
        node.classList.toggle("on", node === button);
      });
      render();
    });
  });
  document.getElementById("pass-list").addEventListener("click", function (event) {
    var button = event.target.closest("[data-book]");
    if (button) openSheet(button.getAttribute("data-book"));
  });
  document.getElementById("sheet-close").addEventListener("click", function () {
    document.getElementById("sheet").hidden = true;
  });
  document.getElementById("sheet").addEventListener("click", function (event) {
    if (event.target.id === "sheet") document.getElementById("sheet").hidden = true;
  });
  render();
})();
"""
