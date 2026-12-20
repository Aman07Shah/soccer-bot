"""Command line:  python -m bot run | look | backtest"""

import argparse
import os
import sys

from . import backtest, cycle, markets, settings


def cents(value) -> str:
    return "  --" if value is None else f"{value * 100:3.0f}¢"


def show(state: dict) -> None:
    for problem in state["problems"]:
        print("!", problem)
    print(state["ratings_note"])
    if not state["matches"]:
        print("No upcoming matches with prices right now.")
    for match in state["matches"]:
        start = match["kickoff"].astimezone().strftime("%a %b %d %I:%M %p")
        print(f"\n{match['home']} vs. {match['away']}  ({start})  [{match['status']}]")
        for outcome in ("home", "draw", "away"):
            side = match["sides"].get(outcome, {})
            print(f"   {outcome:<5} our chance {match['probs'][outcome]:4.0%}"
                  f"   buy {cents(side.get('ask'))}   sell {cents(side.get('bid'))}")
    if state["skipped"]:
        print("\nSkipped (no rating):", ", ".join(state["skipped"]))


def print_backtest(report: dict) -> None:
    print(f"\n{report['test_matches']} matches, {report['test_from']} to {report['test_to']}")
    print("Prediction error (log loss, lower is better)")
    for label, key in (("our model", "model"), ("bookmaker", "bookmaker"),
                       ("always guess the average", "always_average")):
        print(f"   {label:<26}{report[key]['log_loss']:.4f}")
    for label, key in (("bookmaker odds", "bet_at_bookmaker_odds"),
                       ("Polymarket-style prices", "bet_on_polymarket_like_prices")):
        r = report[key]
        print(f"Simulated betting at {label}: {r['trades']} trades, {r['return_pct']:+.1f}% return")


def main() -> int:
    parser = argparse.ArgumentParser(prog="python -m bot",
                                     description="Soccer paper-trading bot. Pretend money only.")
    parser.add_argument("command", choices=["run", "look", "backtest"], help=(
        "run: full update and dashboard. look: print prices and our chances. "
        "backtest: rebuild the model from past seasons."))
    command = parser.parse_args().command
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(errors="replace")  # old Windows consoles
    config = settings.load()

    if command == "backtest":
        print_backtest(backtest.run(config["trading"]))
        return 0

    if command == "look" and os.environ.get("FOOTBALL_DATA_TOKEN", "").strip():
        print("Reading the latest results first. This takes about a minute.")
    with markets.client() as api:
        state = cycle.run(api, config, save=command == "run")
    show(state)
    if command == "run":
        print(f"\nDashboard written to {settings.SITE / 'index.html'}")
    # Fail loudly only if no league could be read at all.
    failed = sum(p.startswith("Polymarket ") for p in state["problems"])
    return 1 if failed == len(config["markets"]["leagues"]) else 0


if __name__ == "__main__":
    sys.exit(main())
