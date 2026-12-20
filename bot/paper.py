"""The pretend-trade rule and the maths for grading it. No real orders, ever."""

OUTCOMES = ("home", "draw", "away")


def fee_per_contract(price: float, rate: float) -> float:
    return rate * price * (1 - price)


def choose(probs: dict, quotes: dict, rules: dict) -> tuple:
    """Pick at most one outcome of a match to "buy".

    probs:  {"home": p, "draw": p, "away": p} from our model
    quotes: {"home": (bid, ask), ...} from the market, None if missing
    Returns (trade or None, reason).
    """
    candidates = []
    for outcome in OUTCOMES:
        bid, ask = quotes.get(outcome, (None, None))
        if ask is None or not rules["min_price"] <= ask <= rules["max_price"]:
            continue
        edge = probs[outcome] - ask - fee_per_contract(ask, rules["fee_rate"])
        if edge > rules["max_edge"]:
            return None, "skip: gap too big"
        if bid is None or ask - bid > rules["max_spread"] + 1e-9:
            continue
        candidates.append((edge, outcome, ask))

    if not candidates:
        return None, "skip: no good price"
    edge, outcome, ask = max(candidates)
    if edge < rules["min_edge"]:
        return None, "skip: edge too small"
    return {"outcome": outcome, "price": ask, "edge": edge, "model_p": probs[outcome]}, "bought (pretend)"


def profit(price: float, payout: float, contracts: int, fee_rate: float) -> float:
    """Dollars won or lost. payout is 1 if the contract won, 0 if it lost."""
    fee = round(contracts * fee_per_contract(price, fee_rate), 2)
    return round(contracts * (payout - price) - fee, 4)
