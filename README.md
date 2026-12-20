# Soccer paper-trading bot

A Python bot that guesses soccer results, compares its guesses with prices on
Polymarket US, and makes **pretend** trades. It runs by itself on GitHub every
3 hours and publishes a scorecard page.

**It never places a real order.** It uses no Polymarket account or key.

## Does it make money?

No, not in testing. On 7,180 matches from 2022 to 2026 that the settings never saw:

| | Prediction error (lower is better) |
|---|---|
| Bookmakers | 0.969 |
| This model | 0.987 |
| Always guessing the average | 1.072 |

| Simulated betting | Return |
|---|---|
| At bookmaker odds | -9.7% |
| At Polymarket-style prices (estimated, not real Polymarket history) | -7.2% |

The percentages are honest (when it says 35%, it happens about 36% of the time),
but the market knows things this model does not: injuries, lineups, rest, news.

## How it works

1. **Ratings.** Every club has an Elo number that moves after each result (`bot/elo.py`).
2. **Chances.** The rating gap becomes home / tie / away percentages (`bot/model.py`).
3. **Prices.** It reads the current buy and sell prices (`bot/markets.py`).
4. **Rule.** It pretend-buys one contract only if its chance beats the price plus
   the fee by 3 points or more, within 48 hours of kickoff. A gap over 15 points is
   skipped, because it usually means the model is missing news (`bot/paper.py`).
5. **Grading.** After the match it records the profit, whether the price moved its
   way, and whether it or the market was closer (`bot/ledger.py`).

Change the numbers in `settings.toml`.

## Run it on your laptop (Windows)

Install Python 3.13 from python.org and tick **Add python.exe to PATH**.
Unzip this folder, open it in File Explorer, type `cmd` in the address bar, then:

```
py -m pip install -r requirements.txt
py -m unittest
py -m bot look
```

`look` prints upcoming matches, prices and the model's chances. It saves nothing.
Without a results token the chances use ratings from 2026-09-01 and can be out of date;
`look` says so on its second line. For fresh ratings, get the token (see below) and run this
in the same window first (it lasts until you close the window):

```
set FOOTBALL_DATA_TOKEN=paste-your-token-here
py -m bot look
```

`look` then spends about a minute reading results, and still saves nothing.
`py -m bot run` does a full pass and writes `site\index.html`. Double-click it.
Once the bot is on GitHub, let GitHub do `run` and use only `look` on your laptop, so your
folder never disagrees with the repository.
`py -m bot backtest` redoes the test above (downloads about 45 MB, one time).

## Run it on GitHub, so your laptop can stay off

1. **Get a free results token** at https://www.football-data.org/client/register.
   It arrives by email. Treat it like a password and never paste it into a file.
2. Install **GitHub Desktop** and sign in.
3. File > Add local repository > pick this folder > "create a repository" > Create.
4. Click **Publish repository** and untick **Keep this code private**.
5. On github.com, open the repository, then Settings > Secrets and variables >
   Actions > **New repository secret**. Name it `FOOTBALL_DATA_TOKEN` and paste the token.
6. Settings > Pages > Source: **GitHub Actions**.
7. Actions tab > **Run bot** > **Run workflow**.

A green check means it worked. Your dashboard is at
`https://YOUR-USERNAME.github.io/REPOSITORY-NAME/`.

Before changing code later, press **Pull origin** in GitHub Desktop, because the
bot commits its trade log to the repository.

Without the token the page still shows prices and chances, but no pretend trades
are made, because the ratings would be out of date.

## Check on it about once a month

- **No matches listed?** Check the season is on. Polymarket may also not have
  listed that league yet (the Champions League showed none on 2026-12-17).
- **A name under "Skipped"?** Add its spelling to `bot/names.py`. Some clubs have
  no rating at all and stay skipped (Slavia Praha, Slovan Bratislava, Shakhtar, Sabah).
- **Red X in Actions?** Open it and read the last lines. A feed may have changed.
- **Schedule stopped?** GitHub pauses schedules in a public repository after 60 days
  with no activity. Press **Enable workflow** in the Actions tab.
- **New season?** Keep it running across the summer so `data/results.csv` has no gap.

## Limits

- Ratings ignore injuries, lineups and fixtures in cups other than the Champions League.
- Ratings start from a 2026-09-01 snapshot.
- Prices are checked every few hours, so the "last price" is not exactly at kickoff.
- It assumes a pretend order fills at the listed price.

## Data

See [DATA_CREDITS.md](DATA_CREDITS.md).
