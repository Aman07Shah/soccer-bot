"""Finished matches since the ratings snapshot, from football-data.org (free tier).

Needs a free token in the FOOTBALL_DATA_TOKEN environment variable. Never put
the token in a file that gets committed.
"""

import csv
import os
import time

import httpx

from .backtest import LIVE_SEED_DATE
from .settings import DATA

API = "https://api.football-data.org/v4/competitions/{code}/matches"
FIELDS = ["id", "date", "competition", "home", "away", "home_goals", "away_goals"]


def parse(match: dict, code: str) -> dict | None:
    """One API match as a results.csv row, or None if we cannot use it."""
    if match.get("status") != "FINISHED" or match["utcDate"][:10] < LIVE_SEED_DATE:
        return None
    score = match.get("score") or {}
    # Markets and ratings are about 90 minutes, not extra time or penalties.
    if score.get("duration", "REGULAR") == "REGULAR":
        goals = score.get("fullTime")
    else:
        goals = score.get("regularTime")
    if not goals or goals.get("home") is None or goals.get("away") is None:
        return None
    return {
        "id": str(match["id"]), "date": match["utcDate"][:10], "competition": code,
        "home": match["homeTeam"]["name"], "away": match["awayTeam"]["name"],
        "home_goals": goals["home"], "away_goals": goals["away"],
    }


def load(path=None) -> list:
    path = path or DATA / "results.csv"
    if not path.exists():
        return []
    with open(path, encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def save(rows: list, path=None) -> None:
    path = path or DATA / "results.csv"
    with open(path, "w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, FIELDS)
        writer.writeheader()
        writer.writerows(sorted(rows, key=lambda r: (r["date"], int(r["id"]))))


def update(codes: list, path=None, pause: float = 6.5, write: bool = True) -> tuple:
    """Fetch new results. Returns (all rows, fresh, problems).

    fresh is True only if every competition answered. The bot opens no new
    pretend trades on stale ratings.
    """
    stored = {r["id"]: r for r in load(path)}
    token = os.environ.get("FOOTBALL_DATA_TOKEN", "").strip()
    if not token:
        return list(stored.values()), False, ["No FOOTBALL_DATA_TOKEN, so ratings are not updating."]

    problems = []
    with httpx.Client(headers={"X-Auth-Token": token}, timeout=30) as client:
        for number, code in enumerate(codes):
            if number:
                time.sleep(pause)  # free tier allows 10 requests a minute
            try:
                reply = client.get(API.format(code=code), params={"status": "FINISHED"})
                reply.raise_for_status()
                for match in reply.json()["matches"]:
                    row = parse(match, code)
                    if row:
                        stored[row["id"]] = row
            except (httpx.HTTPError, KeyError, ValueError) as error:
                # Keep the message short: it ends up on a public page.
                status = getattr(getattr(error, "response", None), "status_code", None)
                problems.append(f"Results for {code} failed ({status or type(error).__name__}).")

    if write:
        save(list(stored.values()), path)
    return list(stored.values()), not problems, problems
