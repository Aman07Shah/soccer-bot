"""Elo ratings: every club has a number, and results move it up or down."""

import math

START_RATING = 1400.0


def expected_home(home: float, away: float, home_advantage: float) -> float:
    """Expected score for the home side (win = 1, draw = 0.5, loss = 0)."""
    return 1 / (1 + 10 ** ((away - home - home_advantage) / 400))


def update(ratings: dict, home: str, away: str, home_goals: int, away_goals: int,
           k: float, home_advantage: float) -> None:
    """Move both ratings after a match. What one side gains, the other loses."""
    rh = ratings.get(home, START_RATING)
    ra = ratings.get(away, START_RATING)
    score = 1.0 if home_goals > away_goals else 0.5 if home_goals == away_goals else 0.0
    # Bigger wins move ratings more, with shrinking returns.
    margin = max(1, abs(home_goals - away_goals))
    change = k * (1 + math.log(margin)) * (score - expected_home(rh, ra, home_advantage))
    ratings[home] = rh + change
    ratings[away] = ra - change
