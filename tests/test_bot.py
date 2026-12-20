"""The whole pass, start to finish, against a fake market."""

import shutil
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

from bot import cycle, ledger, markets, names, settings
from tests.fakes import FakeApi, event

NOW = datetime(2026, 12, 18, 12, tzinfo=timezone.utc)
KICKOFF = "2026-12-19T15:00:00Z"
NO_BUY = ((None, None), (None, None), (None, None))


def fresh(codes, path):
    return [], True, []


def stale(codes, path):
    return [], False, ["No FOOTBALL_DATA_TOKEN, so ratings are not updating."]


class Markets(unittest.TestCase):
    def test_reads_home_tie_and_away(self):
        api = FakeApi({"epl": [event("Brentford FC", "Liverpool FC", KICKOFF,
                                     ((0.38, 0.39), (0.30, 0.31), (0.31, 0.32)))]})
        found, problems = markets.upcoming(api, ["epl"], NOW)
        self.assertEqual(problems, [])
        sides = markets.sides(found[0], names.resolve)
        self.assertEqual([sides[s]["ask"] for s in ("home", "draw", "away")], [0.39, 0.31, 0.32])

    def test_knockout_games_are_fetched_in_full(self):
        full = event("Arsenal FC", "FC Porto", KICKOFF, NO_BUY, slug="ucl-ars-por")
        short = {**full, "markets": [{"slug": "advance", "sportsMarketType": "other"}]}
        found, _ = markets.upcoming(FakeApi({"ucl": [short]}, {"ucl-ars-por": full}), ["ucl"], NOW)
        self.assertEqual(len(found[0]["markets"]), 3)


class WholePass(unittest.TestCase):
    def setUp(self):
        folder = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, folder)
        self.data, self.site = folder / "data", folder / "site"
        self.data.mkdir()
        for name in ("model.json", "backtest.json", "seed_ratings.csv"):
            shutil.copy(settings.DATA / name, self.data / name)
        self.config = settings.load()

    def run_at(self, api, when, fetch=fresh):
        return cycle.run(api, self.config, self.data, self.site, when, fetch)

    def cheap_home(self):
        """A market that prices the home win a little under the model."""
        probe = FakeApi({"epl": [event("Arsenal FC", "Liverpool FC", KICKOFF, NO_BUY)]})
        ours = self.run_at(probe, NOW, stale)["matches"][0]["probs"]
        ask = round(ours["home"] - 0.08, 2)
        dear = lambda p: (round(p + 0.01, 2), round(p + 0.02, 2))
        return FakeApi({"epl": [event("Arsenal FC", "Liverpool FC", KICKOFF,
                                      ((ask - 0.01, ask), dear(ours["draw"]), dear(ours["away"])))]})

    def test_open_once_then_settle(self):
        api = self.cheap_home()
        self.run_at(api, NOW)
        self.run_at(api, NOW + timedelta(hours=3))
        trades = ledger.load("trades.csv", self.data)
        self.assertEqual([(t["outcome"], t["status"]) for t in trades], [("home", "open")])

        after = FakeApi(paid={"atc-epl-a-b-hom": 1, "atc-epl-a-b-draw": 0, "atc-epl-a-b-awy": 0})
        state = self.run_at(after, NOW + timedelta(days=2))
        trade = ledger.load("trades.csv", self.data)[0]
        self.assertEqual(trade["status"], "won")
        self.assertGreater(float(trade["profit"]), 0)
        self.assertEqual(state["summary"]["graded"], 3)

    def test_looking_reads_results_but_saves_nothing(self):
        calls = []

        def spy(codes, path, write=True):
            calls.append(write)
            return [], True, []

        api = FakeApi({"epl": [event("Arsenal FC", "Liverpool FC", KICKOFF, NO_BUY)]})
        state = cycle.run(api, self.config, self.data, self.site, NOW, spy, save=False)
        self.assertEqual(calls, [False])
        self.assertFalse((self.site / "index.html").exists())
        self.assertEqual(ledger.load("trades.csv", self.data), [])
        self.assertIn("snapshot only", state["ratings_note"])

    def test_no_trades_on_stale_ratings(self):
        self.run_at(self.cheap_home(), NOW, stale)
        self.assertEqual(ledger.load("trades.csv", self.data), [])

    def test_unknown_name_in_results_pauses_trading(self):
        def odd_name(codes, path):
            row = {"id": "1", "date": "2026-12-01", "competition": "PL", "home": "Arsenal London",
                   "away": "Everton FC", "home_goals": "1", "away_goals": "0"}
            return [row], True, []

        state = self.run_at(self.cheap_home(), NOW, odd_name)
        self.assertEqual(ledger.load("trades.csv", self.data), [])
        self.assertIn("Arsenal London", state["problems"][0])

    def test_no_trades_long_before_kickoff(self):
        self.run_at(self.cheap_home(), NOW - timedelta(days=10))
        self.assertEqual(ledger.load("trades.csv", self.data), [])

    def test_outside_text_is_escaped_on_the_page(self):
        api = FakeApi({"epl": [event("Arsenal FC", "Liverpool FC", KICKOFF, NO_BUY),
                               event("<script>x</script>", "Liverpool FC", KICKOFF, NO_BUY, "epl-c-d")]})
        self.run_at(api, NOW)
        page = (self.site / "index.html").read_text(encoding="utf-8")
        self.assertNotIn("<script>x", page)
        self.assertIn("&lt;script&gt;x", page)


if __name__ == "__main__":
    unittest.main()
