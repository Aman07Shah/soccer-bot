import csv
import os
import random
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import httpx

from bot import elo, model, names, paper, results, settings

RULES = settings.load()["trading"]


class Names(unittest.TestCase):
    def test_three_spellings_one_club(self):
        for spelling in ("Man City", "Manchester City FC", "MANCHESTER CITY"):
            self.assertEqual(names.resolve(spelling), "Man City")
        self.assertEqual(names.resolve("FK Bodø/Glimt"), "Bodoe Glimt")
        self.assertEqual(names.resolve("Borussia Mönchengladbach"), "M'gladbach")
        self.assertEqual(names.resolve("RC Deportivo A Coruna"), "La Coruna")  # seen in the live feed

    def test_unknown_is_not_guessed(self):
        self.assertIsNone(names.resolve("Manchester"))
        self.assertIsNone(names.resolve("SK Slavia Praha"))

    def test_every_known_club_has_a_rating(self):
        with open(settings.DATA / "seed_ratings.csv", encoding="utf-8") as handle:
            rated = {r["club"] for r in csv.DictReader(handle)}
        self.assertEqual([c for c in names.ALIASES if c not in rated], [])


class Ratings(unittest.TestCase):
    def test_equal_teams_are_even_without_home_advantage(self):
        self.assertAlmostEqual(elo.expected_home(1500, 1500, 0), 0.5)

    def test_points_are_shared_and_big_wins_count_more(self):
        narrow, wide = {"a": 1500, "b": 1500}, {"a": 1500, "b": 1500}
        elo.update(narrow, "a", "b", 1, 0, 20, 0)
        elo.update(wide, "a", "b", 4, 0, 20, 0)
        self.assertGreater(wide["a"], narrow["a"])
        self.assertAlmostEqual(narrow["a"] + narrow["b"], 3000)


class Model(unittest.TestCase):
    def test_chances_add_to_one_and_favour_the_stronger_side(self):
        weak = model.probabilities(-0.5, 2, -0.7, 0.5)
        strong = model.probabilities(0.5, 2, -0.7, 0.5)
        self.assertAlmostEqual(sum(strong.values()), 1)
        self.assertGreater(strong["home"], weak["home"])

    def test_training_recovers_known_numbers(self):
        rng, samples = random.Random(1), []
        for _ in range(4000):
            x = rng.uniform(-1, 1)
            chances = model.probabilities(x, 2.0, -0.7, 0.5)
            samples.append((x, rng.choices(list(chances), list(chances.values()))[0]))
        for found, true in zip(model.fit(samples), (2.0, -0.7, 0.5)):
            self.assertAlmostEqual(found, true, delta=0.15)


class TradeRule(unittest.TestCase):
    probs = {"home": 0.50, "draw": 0.27, "away": 0.23}

    def quotes(self, home, draw=(0.29, 0.30), away=(0.29, 0.30)):
        return {"home": home, "draw": draw, "away": away}

    def test_fee_matches_the_published_formula(self):
        self.assertAlmostEqual(paper.fee_per_contract(0.5, 0.0695), 0.017375)

    def test_buys_when_the_price_is_clearly_cheap(self):
        trade, _ = paper.choose(self.probs, self.quotes((0.42, 0.43)), RULES)
        self.assertEqual((trade["outcome"], trade["price"]), ("home", 0.43))

    def test_passes_on_small_edges_wide_spreads_and_wild_disagreements(self):
        for home in ((0.45, 0.46), (0.30, 0.43), (0.19, 0.20)):
            trade, _ = paper.choose(self.probs, self.quotes(home), RULES)
            self.assertIsNone(trade, home)

    def test_profit_includes_the_fee(self):
        self.assertAlmostEqual(paper.profit(0.40, 1, 1, 0.0695), 0.58)
        self.assertAlmostEqual(paper.profit(0.40, 0, 1, 0.0695), -0.42)


class Results(unittest.TestCase):
    match = {"id": 7, "status": "FINISHED", "utcDate": "2026-12-09T20:00:00Z",
             "homeTeam": {"name": "Arsenal FC"}, "awayTeam": {"name": "FC Porto"}}

    def test_extra_time_is_ignored(self):
        row = results.parse({**self.match, "score": {
            "duration": "PENALTY_SHOOTOUT", "fullTime": {"home": 6, "away": 5},
            "regularTime": {"home": 1, "away": 1}}}, "CL")
        self.assertEqual((row["home_goals"], row["away_goals"]), (1, 1))

    def test_reading_without_saving_leaves_no_file(self):
        body = {"matches": [{**self.match, "score": {"fullTime": {"home": 2, "away": 1}}}]}
        real = httpx.Client
        transport = httpx.MockTransport(lambda request: httpx.Response(200, json=body))
        folder = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, folder)
        path = folder / "results.csv"
        with mock.patch.dict(os.environ, {"FOOTBALL_DATA_TOKEN": "t"}), \
                mock.patch.object(httpx, "Client", lambda **kw: real(transport=transport, **kw)), \
                mock.patch.object(results.time, "sleep"):
            rows, ok, problems = results.update(["PL"], path, write=False)
        self.assertEqual((len(rows), ok, problems), (1, True, []))
        self.assertFalse(path.exists())

    def test_matches_before_the_ratings_snapshot_are_skipped(self):
        old = {**self.match, "utcDate": "2026-08-20T20:00:00Z",
               "score": {"fullTime": {"home": 1, "away": 0}}}
        self.assertIsNone(results.parse(old, "CL"))


if __name__ == "__main__":
    unittest.main()
