"""A stand-in for Polymarket US so tests never touch the internet."""


def quote(value):
    return None if value is None else {"value": f"{value:.4f}", "currency": "USD"}


def market(slug, title, bid, ask):
    return {"slug": slug, "title": title, "sportsMarketType": "soccer_team_full_time_winner",
            "bestBidQuote": quote(bid), "bestAskQuote": quote(ask)}


def event(home, away, start, prices, slug="epl-a-b"):
    """prices = ((home bid, ask), (tie bid, ask), (away bid, ask))."""
    return {"slug": slug, "title": f"{home} vs. {away}", "startTime": start, "markets": [
        market(f"atc-{slug}-hom", f"{home} (Reg. Time)", *prices[0]),
        market(f"atc-{slug}-draw", "Tie (Reg. Time)", *prices[1]),
        market(f"atc-{slug}-awy", f"{away} (Reg. Time)", *prices[2]),
    ]}


class FakeApi:
    def __init__(self, leagues=None, full_events=None, paid=None):
        self.leagues = leagues or {}
        self.full_events = full_events or {}
        self.paid = paid or {}       # market slug -> payout
        self.events = self
        self.markets = _Markets(self)

    def get(self, path, query=None):
        league = path.split("/")[3]
        return {"events": self.leagues.get(league, []) if query["offset"] == 0 else []}

    def retrieve_by_slug(self, slug):
        return {"event": self.full_events[slug]}


class _Markets:
    def __init__(self, api):
        self.api = api

    def retrieve_by_slug(self, slug):
        return {"market": {"slug": slug, "closed": slug in self.api.paid}}

    def settlement(self, slug):
        return {"slug": slug, "settlement": f"{self.api.paid[slug]:.2f}"}
