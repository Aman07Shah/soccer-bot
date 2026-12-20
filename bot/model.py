"""Turn a rating gap into home / draw / away chances.

This is an ordered logistic regression. The three results sit on one line,
away win < draw < home win, and two cut points divide it. Three numbers are
learned from past matches: the slope (b) and the cut points (c1, c2).
"""

import math


def _sigmoid(z: float) -> float:
    return 1 / (1 + math.exp(-z))


def gap(home: float, away: float, home_advantage: float) -> float:
    return (home + home_advantage - away) / 400


def probabilities(x: float, b: float, c1: float, c2: float) -> dict:
    away = _sigmoid(c1 - b * x)
    away_or_draw = _sigmoid(c2 - b * x)
    return {"home": 1 - away_or_draw, "draw": away_or_draw - away, "away": away}


def fit(samples: list, steps: int = 400, rate: float = 1.0) -> tuple:
    """Learn (b, c1, c2) from [(gap, "home" | "draw" | "away"), ...]."""
    b, c1, c2 = 2.0, -0.8, 0.4
    n = len(samples)
    for _ in range(steps):
        db = dc1 = dc2 = 0.0
        for x, result in samples:
            f1 = _sigmoid(c1 - b * x)
            f2 = _sigmoid(c2 - b * x)
            if result == "away":
                dc1 += 1 - f1
                db -= (1 - f1) * x
            elif result == "home":
                dc2 -= f2
                db += f2 * x
            else:
                middle = max(f2 - f1, 1e-9)
                d1, d2 = f1 * (1 - f1), f2 * (1 - f2)
                dc1 -= d1 / middle
                dc2 += d2 / middle
                db -= x * (d2 - d1) / middle
        b += rate * db / n
        c1 += rate * dc1 / n
        c2 += rate * dc2 / n
    return b, c1, c2
