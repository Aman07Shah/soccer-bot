"""Test the model on past seasons before trusting it with anything.

Ratings start from a 2018 snapshot and then move only with our own update rule,
so every prediction uses nothing that was unknown on match day.

Data: github.com/xgabora/Club-Football-Match-Data-2000-2025 (MIT licence),
pinned to one commit so anyone gets the same numbers.
"""

import csv
import json
import math
from datetime import date

import httpx

from . import elo, model, paper
from .settings import DATA

COMMIT = "25882a58a736daf7ece3781940eac17ae1117a66"
BASE = f"https://raw.githubusercontent.com/xgabora/Club-Football-Match-Data-2000-2025/{COMMIT}/data/"
CACHE = DATA / "cache"

SEED_DATE = "2018-07-01"      # ratings start here
TEST_FROM = "2022-07-01"      # learn before this date, test after it
LIVE_SEED_DATE = "2026-09-01"  # snapshot the live bot starts from
BIG5 = {"E0", "SP1", "I1", "D1", "F1"}
NOT_EUROPE = {"ARG", "BRA", "CHN", "JAP", "MEX", "USA"}
RESULT = {"H": "home", "D": "draw", "A": "away"}


def download(name: str):
    path = CACHE / name
    if not path.exists():
        print(f"Downloading {name} ...")
        CACHE.mkdir(parents=True, exist_ok=True)
        part = path.with_suffix(".part")
        with httpx.stream("GET", BASE + name, timeout=120, follow_redirects=True) as reply:
            reply.raise_for_status()
            with open(part, "wb") as handle:
                for chunk in reply.iter_bytes():
                    handle.write(chunk)
        part.replace(path)
    return path


def load_csv(path) -> list:
    with open(path, encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def snapshot(rows: list, day: str) -> dict:
    return {r["club"]: float(r["elo"]) for r in rows if r["date"] == day}


def walk(matches: list, seed: dict, k: float, home_advantage: float):
    """Replay history. Yield each big-league match with its pre-match ratings."""
    ratings = dict(seed)
    for row in matches:
        home, away = row["HomeTeam"], row["AwayTeam"]
        if row["Division"] in BIG5:
            yield row, ratings.get(home, elo.START_RATING), ratings.get(away, elo.START_RATING)
        elo.update(ratings, home, away, int(float(row["FTHome"])), int(float(row["FTAway"])),
                   k, home_advantage)


def market_odds(row: dict):
    """The bookmaker's decimal odds, or None."""
    try:
        odds = [float(row[c]) for c in ("OddHome", "OddDraw", "OddAway")]
    except (ValueError, KeyError):
        return None
    return odds if all(o > 1 for o in odds) else None


def without_margin(odds: list) -> dict:
    """Bookmaker odds as chances that add to 100%."""
    raw = [1 / o for o in odds]
    return {name: value / sum(raw) for name, value in zip(paper.OUTCOMES, raw)}


def scores(predictions: list) -> dict:
    """Log loss and Brier score for [(chances, result), ...]. Lower is better."""
    log_loss = brier = 0.0
    for chances, result in predictions:
        log_loss -= math.log(max(chances[result], 1e-9))
        brier += sum((chances[o] - (o == result)) ** 2 for o in paper.OUTCOMES)
    n = len(predictions)
    return {"log_loss": log_loss / n, "brier": brier / n}


def simulate(games: list, rules: dict, polymarket_like: bool) -> dict:
    """Run the live trade rule over past matches and total the money."""
    trades, staked, won = 0, 0.0, 0.0
    fee_rate = rules["fee_rate"] if polymarket_like else 0.0
    rules = {**rules, "fee_rate": fee_rate}
    for ours, odds, result in games:
        if polymarket_like:  # fair price, half a cent either side, then the fee
            fair = without_margin(odds)
            quotes = {o: (fair[o] - 0.005, fair[o] + 0.005) for o in paper.OUTCOMES}
        else:                # pay exactly what the bookmaker offered
            quotes = {o: (1 / x, 1 / x) for o, x in zip(paper.OUTCOMES, odds)}
        trade, _ = paper.choose(ours, quotes, rules)
        if not trade:
            continue
        price = trade["price"]
        cost = price + paper.fee_per_contract(price, fee_rate)
        trades += 1
        staked += cost
        won += (trade["outcome"] == result) - cost
    return {"trades": trades, "staked": round(staked, 2), "profit": round(won, 2),
            "return_pct": round(100 * won / staked, 2) if staked else 0.0}


def calibration(predictions: list, width: float = 0.1) -> list:
    """When we say 30%, does it happen 30% of the time?"""
    buckets = {}
    for chances, result in predictions:
        for outcome in paper.OUTCOMES:
            slot = min(int(chances[outcome] / width), 9)
            total = buckets.setdefault(slot, [0, 0.0, 0])
            total[0] += 1
            total[1] += chances[outcome]
            total[2] += outcome == result
    return [{"said": round(t[1] / t[0], 4), "happened": round(t[2] / t[0], 4), "count": t[0]}
            for _, t in sorted(buckets.items())]


def run(rules: dict) -> dict:
    matches = load_csv(download("Matches.csv"))
    snapshots = load_csv(download("EloRatings.csv"))
    matches = sorted(
        (m for m in matches
         if m["Division"] not in NOT_EUROPE and m["MatchDate"] >= SEED_DATE
         and m["FTHome"] and m["FTAway"]),
        key=lambda m: m["MatchDate"],
    )
    seed = snapshot(snapshots, SEED_DATE)

    print("Choosing settings on 2018-2022 (can take a minute on a slow laptop) ...")
    best = None
    for k in (10, 15, 20):
        for home_advantage in (30, 45, 60, 75):
            train = [(model.gap(h, a, home_advantage), RESULT[row["FTResult"]])
                     for row, h, a in walk(matches, seed, k, home_advantage)
                     if row["MatchDate"] < TEST_FROM]
            b, c1, c2 = model.fit(train, steps=250)
            loss = scores([(model.probabilities(x, b, c1, c2), r) for x, r in train])["log_loss"]
            if best is None or loss < best[0]:
                best = (loss, k, home_advantage, train)
    _, k, home_advantage, train = best
    b, c1, c2 = model.fit(train)

    print("Testing on 2022-2026, which the settings never saw ...")
    base = {o: sum(r == o for _, r in train) / len(train) for o in paper.OUTCOMES}
    ours, basic, bookmaker, games = [], [], [], []
    for row, h, a in walk(matches, seed, k, home_advantage):
        odds = market_odds(row)
        if row["MatchDate"] < TEST_FROM or odds is None:
            continue
        result = RESULT[row["FTResult"]]
        chances = model.probabilities(model.gap(h, a, home_advantage), b, c1, c2)
        ours.append((chances, result))
        basic.append((base, result))
        bookmaker.append((without_margin(odds), result))
        games.append((chances, odds, result))

    report = {
        "made_on": date.today().isoformat(),
        "test_matches": len(games),
        "test_from": TEST_FROM,
        "test_to": matches[-1]["MatchDate"],
        "model": scores(ours),
        "always_average": scores(basic),
        "bookmaker": scores(bookmaker),
        "bet_at_bookmaker_odds": simulate(games, rules, polymarket_like=False),
        "bet_on_polymarket_like_prices": simulate(games, rules, polymarket_like=True),
        "calibration": calibration(ours),
    }
    params = {"k": k, "home_advantage": home_advantage,
              "b": round(b, 5), "c1": round(c1, 5), "c2": round(c2, 5)}

    DATA.mkdir(exist_ok=True)
    (DATA / "model.json").write_text(json.dumps(params, indent=2) + "\n")
    (DATA / "backtest.json").write_text(json.dumps(report, indent=2) + "\n")

    live_seed = snapshot(snapshots, LIVE_SEED_DATE)
    with open(DATA / "seed_ratings.csv", "w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(["club", "elo"])
        writer.writerows(sorted(live_seed.items()))
    return {**report, "settings": params}
