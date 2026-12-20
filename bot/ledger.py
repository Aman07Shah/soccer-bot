"""The bot's memory: what it predicted, what it pretend-bought, how it went."""

import csv
from datetime import timedelta

from . import markets, paper
from .settings import DATA

PREDICTION_FIELDS = ["market", "event", "outcome", "match", "kickoff", "model_p",
                     "first_mid", "last_mid", "last_seen", "result"]
TRADE_FIELDS = ["market", "event", "outcome", "match", "kickoff", "opened", "price",
                "model_p", "edge", "contracts", "closing_mid", "status", "profit"]


def load(name: str, folder=None) -> list:
    path = (folder or DATA) / name
    if not path.exists():
        return []
    with open(path, encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def save(name: str, fields: list, rows: list, folder=None) -> None:
    with open((folder or DATA) / name, "w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fields)
        writer.writeheader()
        writer.writerows(rows)


def record(predictions: list, trades: list, match: dict, sides: dict, probs: dict,
           rules: dict, now) -> str:
    """Log our chances for a match and maybe open one pretend trade."""
    by_market = {p["market"]: p for p in predictions}
    name = f"{match['home']} vs. {match['away']}"
    kickoff = match["kickoff"].isoformat()

    for outcome, side in sides.items():
        if side["bid"] is None or side["ask"] is None:
            continue
        mid = round((side["bid"] + side["ask"]) / 2, 4)
        row = by_market.get(side["slug"])
        if row is None:
            row = {"market": side["slug"], "event": match["event"], "outcome": outcome,
                   "match": name, "first_mid": mid, "result": ""}
            predictions.append(row)
            by_market[side["slug"]] = row
        row.update(kickoff=kickoff, model_p=round(probs[outcome], 4), last_mid=mid,
                   last_seen=now.isoformat(timespec="seconds"))

    # Keep the latest price before kickoff, to see if the market moved our way.
    for trade in trades:
        row = by_market.get(trade["market"])
        if row and trade["event"] == match["event"]:
            trade["closing_mid"] = row["last_mid"]

    if any(t["event"] == match["event"] for t in trades):
        return "already bought"
    if match["kickoff"] - now > timedelta(hours=rules["hours_before_kickoff"]):
        return "waiting"

    quotes = {o: (s["bid"], s["ask"]) for o, s in sides.items()}
    trade, reason = paper.choose(probs, quotes, rules)
    if trade:
        side = sides[trade["outcome"]]
        trades.append({
            "market": side["slug"], "event": match["event"], "outcome": trade["outcome"],
            "match": name, "kickoff": kickoff, "opened": now.isoformat(timespec="seconds"),
            "price": trade["price"], "model_p": round(trade["model_p"], 4),
            "edge": round(trade["edge"], 4), "contracts": rules["contracts"],
            "closing_mid": by_market.get(side["slug"], {}).get("last_mid", trade["price"]),
            "status": "open", "profit": "",
        })
    return reason


def settle(api, predictions: list, trades: list, fee_rate: float, now) -> int:
    """Fill in results for matches that are over. Returns how many markets settled."""
    waiting = {r["market"] for r in predictions if r["result"] == ""}
    waiting |= {t["market"] for t in trades if t["status"] == "open"}
    kickoffs = {r["market"]: r["kickoff"] for r in predictions + trades}

    paid = {}
    for slug in sorted(waiting):
        if markets.when(kickoffs[slug]) + timedelta(hours=3) > now:
            continue
        value = markets.settlement(api, slug)
        if value is not None:
            paid[slug] = value

    for row in predictions:
        if row["market"] in paid:
            row["result"] = paid[row["market"]]
    for trade in trades:
        if trade["status"] == "open" and trade["market"] in paid:
            payout, cost = paid[trade["market"]], float(trade["price"])
            trade["profit"] = paper.profit(cost, payout, int(trade["contracts"]), fee_rate)
            trade["status"] = "won" if payout == 1 else "lost" if payout == 0 else "void"
    return len(paid)


def summary(predictions: list, trades: list) -> dict:
    """The scorecard."""
    done = [t for t in trades if t["status"] != "open"]
    closed = [t for t in done if t["closing_mid"] not in ("", None)]
    graded = [p for p in predictions if p["result"] != "" and float(p["result"]) in (0, 1)]

    def brier(column):
        if not graded:
            return None
        return sum((float(p[column]) - float(p["result"])) ** 2 for p in graded) / len(graded)

    staked = sum(float(t["price"]) * int(t["contracts"]) for t in done)
    return {
        "open": len(trades) - len(done),
        "settled": len(done),
        "won": sum(t["status"] == "won" for t in done),
        "profit": sum(float(t["profit"]) for t in done),
        "staked": staked,
        "price_move": (sum(float(t["closing_mid"]) - float(t["price"]) for t in closed) / len(closed)
                       if closed else None),
        "graded": len(graded),
        "brier_model": brier("model_p"),
        "brier_market": brier("last_mid"),
    }
