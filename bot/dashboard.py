"""Build the one-page scorecard. Plain HTML and SVG, no outside files.

Team names and titles come from a public feed, so everything from outside is
escaped before it goes on the page.
"""

from html import escape

STYLE = """
:root{color-scheme:light dark;--bg:#fff;--ink:#191919;--soft:#666;--line:#e6e6e6;--series:#257de0;--card:#f7f7f7}
@media (prefers-color-scheme:dark){:root{--bg:#191919;--ink:#efefef;--soft:#9c9c9c;--line:#383838;--series:#338ced;--card:#222}}
*{box-sizing:border-box}
body{margin:0 auto;max-width:860px;padding:24px 16px 48px;background:var(--bg);color:var(--ink);font:15px/1.5 system-ui,sans-serif}
h1{font-size:26px;margin:0 0 4px}h2{font-size:18px;margin:36px 0 10px}
.soft{color:var(--soft)}
.note{border:1px solid var(--line);border-left:4px solid var(--series);border-radius:6px;padding:10px 14px;margin:14px 0}
.tiles{display:grid;grid-template-columns:repeat(auto-fit,minmax(180px,1fr));gap:10px}
.tile{background:var(--card);border-radius:8px;padding:12px 14px}
.tile b{display:block;font-size:24px}
.scroll{overflow-x:auto}
table{border-collapse:collapse;width:100%;font-size:14px}
th,td{text-align:left;padding:7px 10px 7px 0;border-bottom:1px solid var(--line);white-space:nowrap}
th{color:var(--soft);font-weight:600}
.wrap th,.wrap td{white-space:normal}
td.n,th.n{text-align:right;font-variant-numeric:tabular-nums}
svg{width:100%;height:auto;max-width:560px}
svg text{fill:var(--soft);font-size:12px}
"""

LOCAL_TIMES = """
document.querySelectorAll('time').forEach(function(t){
  t.textContent=new Date(t.dateTime).toLocaleString([],{month:'short',day:'numeric',hour:'numeric',minute:'2-digit'});
});
"""


def money(value: float) -> str:
    return f"{'-' if value < 0 else '+' if value > 0 else ''}${abs(value):.2f}"


def stamp(moment) -> str:
    text = moment if isinstance(moment, str) else moment.isoformat(timespec="seconds")
    return f'<time datetime="{escape(text)}">{escape(text[:16].replace("T", " "))} UTC</time>'


def table(headers: list, rows: list, numeric: set = frozenset(), wrap: bool = False) -> str:
    def cells(tag, values):
        return "".join(f'<{tag}{" class=n" if i in numeric else ""}>{v}</{tag}>'
                       for i, v in enumerate(values))

    body = "".join(f"<tr>{cells('td', row)}</tr>" for row in rows)
    return f'<div class=scroll><table{" class=wrap" if wrap else ""}><tr>{cells("th", headers)}</tr>{body}</table></div>'


def tile(label: str, value: str, detail: str) -> str:
    return f"<div class=tile><span class=soft>{label}</span><b>{value}</b><span class=soft>{detail}</span></div>"


def scorecard(s: dict) -> str:
    move = "--" if s["price_move"] is None else f"{s['price_move'] * 100:+.1f}¢"
    accuracy = "--" if s["brier_model"] is None else f"{s['brier_model']:.3f} vs {s['brier_market']:.3f}"
    return "<div class=tiles>" + "".join([
        tile("Pretend profit", money(s["profit"]), f"on ${s['staked']:.2f} of pretend bets"),
        tile("Finished trades", str(s["settled"]), f"{s['won']} won, {s['open']} still open"),
        tile("Price change after buying", move, "last price minus what we paid"),
        tile("Miss score: us vs market", accuracy, f"{s['graded']} graded prices, lower wins"),
    ]) + "</div>"


def profit_chart(trades: list) -> str:
    done = sorted((t for t in trades if t["status"] != "open"), key=lambda t: t["kickoff"])
    if len(done) < 2:
        return "<p class=soft>A profit chart appears after two finished trades.</p>"
    totals, running = [], 0.0
    for trade in done:
        running += float(trade["profit"])
        totals.append(running)

    low, high = min(0, *totals), max(0, *totals)
    span = (high - low) or 1
    x = lambda i: 60 + 480 * i / (len(totals) - 1)
    y = lambda v: 20 + 180 * (high - v) / span
    points = " ".join(f"{x(i):.1f},{y(v):.1f}" for i, v in enumerate(totals))
    hovers = "".join(
        f'<circle cx="{x(i):.1f}" cy="{y(v):.1f}" r="7" fill="transparent">'
        f"<title>{escape(done[i]['match'])}: total {money(v)}</title></circle>"
        for i, v in enumerate(totals))
    grid = "".join(
        f'<line x1="60" x2="540" y1="{y(v):.1f}" y2="{y(v):.1f}" stroke="var(--line)"/>'
        f'<text x="52" y="{y(v) + 4:.1f}" text-anchor="end">{money(v)}</text>'
        for v in sorted({low, 0.0, high}))
    return (
        '<svg viewBox="0 0 560 230" role="img" aria-label="Running pretend profit">' + grid
        + f'<polyline points="{points}" fill="none" stroke="var(--series)" stroke-width="2" stroke-linejoin="round"/>'
        + f'<circle cx="{x(len(totals) - 1):.1f}" cy="{y(totals[-1]):.1f}" r="4" fill="var(--series)"/>'
        + hovers + '<text x="300" y="224" text-anchor="middle">finished trades, oldest to newest</text></svg>')


def calibration_chart(buckets: list) -> str:
    buckets = [b for b in buckets if b["count"] >= 30]  # tiny groups are just noise
    x = lambda v: 50 + 300 * v
    y = lambda v: 310 - 300 * v
    grid = "".join(
        f'<line x1="50" x2="350" y1="{y(v)}" y2="{y(v)}" stroke="var(--line)"/>'
        f'<text x="42" y="{y(v) + 4}" text-anchor="end">{v:.0%}</text>'
        f'<text x="{x(v)}" y="328" text-anchor="middle">{v:.0%}</text>'
        for v in (0, 0.25, 0.5, 0.75, 1))
    dots = "".join(
        f'<circle cx="{x(b["said"]):.1f}" cy="{y(b["happened"]):.1f}" r="5" fill="var(--series)" '
        f'stroke="var(--bg)" stroke-width="2"><title>Said {b["said"]:.0%}, happened '
        f'{b["happened"]:.0%} ({b["count"]} cases)</title></circle>'
        for b in buckets)
    return (
        '<svg viewBox="0 0 370 350" style="max-width:420px" role="img" '
        'aria-label="Predicted chance against how often it happened">' + grid
        + f'<line x1="{x(0)}" y1="{y(0)}" x2="{x(1)}" y2="{y(1)}" stroke="var(--soft)" '
        'stroke-width="1.5" stroke-dasharray="6 4"/>' + dots
        + '<text x="200" y="345" text-anchor="middle">chance we gave (dashed line = perfect)</text></svg>')


def upcoming(matches: list) -> str:
    if not matches:
        return "<p class=soft>No upcoming matches with prices right now.</p>"

    def trio(values):
        return " / ".join("--" if v is None else f"{v * 100:.0f}" for v in values)

    rows = []
    for m in matches:
        ours = trio(m["probs"][o] for o in ("home", "draw", "away"))
        market = trio(m["sides"].get(o, {}).get("ask") for o in ("home", "draw", "away"))
        rows.append([stamp(m["kickoff"]), f"{escape(m['home'])} vs. {escape(m['away'])}",
                     ours, market, escape(m["status"])])
    return table(["Kickoff", "Match", "Our % (H / D / A)", "Buy price ¢", "Bot says"], rows, {2, 3})


def trade_table(trades: list) -> str:
    if not trades:
        return "<p class=soft>No pretend trades yet.</p>"
    rows = [[stamp(t["kickoff"]), escape(t["match"]), escape(t["outcome"]),
             f"{float(t['price']) * 100:.0f}¢", f"{float(t['model_p']):.0%}", escape(t["status"]),
             "--" if t["profit"] == "" else money(float(t["profit"]))]
            for t in sorted(trades, key=lambda t: t["kickoff"], reverse=True)[:25]]
    older = "<p class=soft>Newest 25 shown. All of them are in data/trades.csv.</p>" if len(trades) > 25 else ""
    return table(["Kickoff", "Match", "Pick", "Paid", "Our chance", "Status", "Profit"], rows, {3, 4, 6}) + older


def past_seasons(b: dict) -> str:
    errors = table(["Predictor", "Error, lower is better"], [
        ["Bookmakers", f"{b['bookmaker']['log_loss']:.3f}"],
        ["This model", f"{b['model']['log_loss']:.3f}"],
        ["Always guessing the average", f"{b['always_average']['log_loss']:.3f}"],
    ], {1}, wrap=True)
    bets = table(["Simulated betting", "Trades", "Return"], [
        [label, str(b[key]["trades"]), f"{b[key]['return_pct']:+.1f}%"]
        for label, key in (("At bookmaker odds", "bet_at_bookmaker_odds"),
                           ("At Polymarket-style prices (estimated)", "bet_on_polymarket_like_prices"))
    ], {1, 2}, wrap=True)
    cases = table(["We said", "It happened", "Cases"], [
        [f"{c['said']:.0%}", f"{c['happened']:.0%}", str(c["count"])] for c in b["calibration"]
    ], {0, 1, 2})
    return (
        f"<p>{b['test_matches']:,} matches from {escape(b['test_from'])} to {escape(b['test_to'])} "
        "in England, Spain, Italy, Germany and France. The settings were chosen on earlier seasons only.</p>"
        + errors + bets + "<h2>Do our percentages mean what they say?</h2>"
        + calibration_chart(b["calibration"])
        + f"<details><summary>Numbers behind the chart</summary>{cases}</details>")


def render(state: dict) -> str:
    problems = "".join(f"<div class=note>{escape(p)}</div>" for p in state["problems"])
    skipped = ("<h2>Skipped</h2><p class=soft>No rating for these names, so no guess and no trade: "
               + escape(", ".join(state["skipped"])) + ".</p>") if state["skipped"] else ""
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Soccer paper-trading bot</title><style>{STYLE}</style></head><body>
<h1>Soccer paper-trading bot</h1>
<p class=soft>Pretend money only. It never places an order. Updated {stamp(state['now'])}.<br>{escape(state['ratings_note'])}</p>
<div class=note>On past seasons this model lost money in simulated betting. It is a learning project,
not a way to make money, and not betting advice.</div>
{problems}
<h2>Scorecard (live pretend trades)</h2>
{scorecard(state['summary'])}
{profit_chart(state['trades'])}
<h2>Upcoming matches</h2>
{upcoming(state['matches'])}
<h2>Pretend trades</h2>
{trade_table(state['trades'])}
<h2>Tested on past seasons</h2>
{past_seasons(state['backtest'])}
{skipped}
<script>{LOCAL_TIMES}</script>
</body></html>
"""
