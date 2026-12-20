"""Read soccer match markets from Polymarket US.

Read-only. No account and no API key are used, so this code cannot place orders.
"""

import time
from datetime import datetime, timezone

from polymarket_us import PolymarketUS
from polymarket_us.errors import PolymarketUSError

WINNER = "soccer_team_full_time_winner"  # home / tie / away after regular time


def client() -> PolymarketUS:
    return PolymarketUS()  # deliberately no key


def price(quote) -> float | None:
    try:
        return float(quote["value"])
    except (TypeError, KeyError, ValueError):
        return None


def when(text: str) -> datetime:
    moment = datetime.fromisoformat(text.replace("Z", "+00:00"))
    return moment if moment.tzinfo else moment.replace(tzinfo=timezone.utc)


def parse_event(event: dict, league: str) -> dict | None:
    """Turn one feed event into {home, away, kickoff, markets}, or None."""
    title = event.get("title") or ""
    if event.get("closed") or event.get("ended") or " vs. " not in title:
        return None
    home, away = (part.strip() for part in title.split(" vs. ", 1))
    markets = [m for m in event.get("markets") or []
               if m.get("sportsMarketType") == WINNER and not m.get("closed")]
    if not markets or not event.get("startTime") or not event.get("slug"):
        return None
    return {"event": event["slug"], "league": league, "home": home, "away": away,
            "kickoff": when(event["startTime"]), "markets": markets}


def sides(match: dict, resolve) -> dict:
    """Which market is the home win, the tie and the away win."""
    found = {}
    clubs = {resolve(match["home"]): "home", resolve(match["away"]): "away"}
    clubs.pop(None, None)
    for market in match["markets"]:
        slug, title = market.get("slug") or "", market.get("title") or ""
        label = title.removesuffix("(Reg. Time)").strip()
        if slug.endswith("-draw") or label.lower() in ("tie", "draw"):
            side = "draw"
        else:
            side = clubs.get(resolve(label))
        if side and slug:
            found[side] = {"slug": slug, "bid": price(market.get("bestBidQuote")),
                           "ask": price(market.get("bestAskQuote"))}
    return found


def upcoming(api, leagues: list, now: datetime) -> tuple:
    """All matches that have not kicked off yet. Returns (matches, problems)."""
    matches, problems, seen = [], [], set()
    for league in leagues:
        try:
            for page in range(3):
                data = api.get(f"/v2/leagues/{league}/events",
                               query={"limit": 50, "offset": page * 50})
                events = data.get("events") or []
                for event in events:
                    slug = event.get("slug")
                    if slug in seen or event.get("closed") or event.get("ended"):
                        continue
                    seen.add(slug)
                    match = parse_event(event, league) or _full_event(api, event, league)
                    if match and match["kickoff"] > now:
                        matches.append(match)
                if len(events) < 50:
                    break
        except (PolymarketUSError, ValueError) as error:
            problems.append(f"Polymarket {league} failed ({type(error).__name__}).")
    return sorted(matches, key=lambda m: m["kickoff"]), problems


def _full_event(api, event: dict, league: str) -> dict | None:
    """Knockout games list "who advances" first. Fetch the rest of their markets."""
    title = event.get("title") or ""
    if " vs. " not in title or not event.get("slug"):
        return None
    try:
        data = api.events.retrieve_by_slug(event["slug"])
    except PolymarketUSError:
        return None
    time.sleep(0.1)
    return parse_event(data.get("event") or data, league)


def settlement(api, slug: str) -> float | None:
    """1.0 if the market paid out, 0.0 if not, None if not settled yet."""
    time.sleep(0.1)  # a busy weekend means many lookups in a row
    try:
        data = api.markets.retrieve_by_slug(slug)
        if not (data.get("market") or data).get("closed"):
            return None
        value = float(api.markets.settlement(slug)["settlement"])
    except (PolymarketUSError, KeyError, TypeError, ValueError):
        return None
    return value if 0 <= value <= 1 else None
