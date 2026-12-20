"""Current ratings = the starting snapshot plus every result since."""

import csv

from . import elo, names
from .settings import DATA


def seed(path=None) -> dict:
    with open(path or DATA / "seed_ratings.csv", encoding="utf-8") as handle:
        return {r["club"]: float(r["elo"]) for r in csv.DictReader(handle)}


def current(results: list, params: dict, start: dict) -> tuple:
    """Returns (ratings, names we could not place)."""
    ratings, unknown = dict(start), set()
    for row in sorted(results, key=lambda r: (r["date"], int(r["id"]))):
        home, away = names.resolve(row["home"]), names.resolve(row["away"])
        missing = [raw for raw, club in ((row["home"], home), (row["away"], away))
                   if club not in ratings]
        if missing:
            unknown.update(missing)
            continue
        elo.update(ratings, home, away, int(row["home_goals"]), int(row["away_goals"]),
                   params["k"], params["home_advantage"])
    return ratings, unknown
