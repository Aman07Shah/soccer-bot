"""One full pass: results -> ratings -> market prices -> pretend trades -> page."""

import json
from datetime import datetime, timezone

from . import dashboard, ledger, markets, model, names, ratings, results
from .backtest import LIVE_SEED_DATE
from .settings import DATA, SITE

# Results codes for the leagues the bot trades.
TRADED = {"PL", "PD", "SA", "BL1", "FL1"}


def run(api, config: dict, data=DATA, site=SITE, now=None, fetch=results.update,
        save: bool = True) -> dict:
    """With save=False nothing is written. Fresh results are still read, for this run only."""
    now = now or datetime.now(timezone.utc)
    rules = config["trading"]
    params = json.loads((data / "model.json").read_text())

    if save:
        rows, fresh, problems = fetch(config["results"]["competitions"], data / "results.csv")
    else:
        rows, fresh, problems = fetch(config["results"]["competitions"], data / "results.csv",
                                      write=False)
    strangers = sorted({name for row in rows if row["competition"] in TRADED
                        for name in (row["home"], row["away"]) if names.resolve(name) is None})
    if strangers:  # that club's rating would be missing a result
        fresh = False
        problems.append("New trades are paused. Add these names to bot/names.py: "
                        + ", ".join(strangers))
    current, unknown = ratings.current(rows, params, ratings.seed(data / "seed_ratings.csv"))

    predictions = ledger.load("predictions.csv", data)
    trades = ledger.load("trades.csv", data)
    if save:
        ledger.settle(api, predictions, trades, rules["fee_rate"], now)

    found, market_problems = markets.upcoming(api, config["markets"]["leagues"], now)
    problems = problems + market_problems

    shown, skipped = [], set(unknown)
    for match in found:
        home, away = names.resolve(match["home"]), names.resolve(match["away"])
        missing = [raw for raw, club in ((match["home"], home), (match["away"], away))
                   if club not in current]
        if missing:
            skipped.update(missing)
            continue
        gap = model.gap(current[home], current[away], params["home_advantage"])
        probs = model.probabilities(gap, params["b"], params["c1"], params["c2"])
        sides = markets.sides(match, names.resolve)
        if not save:
            status = "just looking"
        elif fresh:
            status = ledger.record(predictions, trades, match, sides, probs, rules, now)
        else:
            status = "off: ratings old"
        shown.append({**match, "probs": probs, "sides": sides, "status": status})

    if rows:
        note = (f"Ratings: {LIVE_SEED_DATE} snapshot plus {len(rows)} results, "
                f"the latest from {max(r['date'] for r in rows)}.")
    else:
        note = (f"Ratings: {LIVE_SEED_DATE} snapshot only. Results since then are not loaded, "
                "so these chances can be out of date.")
    state = {
        "ratings_note": note, "now": now, "problems": problems, "matches": shown, "skipped": sorted(skipped),
        "predictions": predictions, "trades": trades,
        "summary": ledger.summary(predictions, trades),
        "backtest": json.loads((data / "backtest.json").read_text()),
    }
    if save:
        ledger.save("predictions.csv", ledger.PREDICTION_FIELDS, predictions, data)
        ledger.save("trades.csv", ledger.TRADE_FIELDS, trades, data)
        site.mkdir(exist_ok=True)
        (site / "index.html").write_text(dashboard.render(state), encoding="utf-8")
    return state
