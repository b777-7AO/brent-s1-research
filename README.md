# Brent S1: overnight spike fade, research monitor

A study and a dashboard for one mechanical rule on the WisdomTree 3x short Brent product (XS3306517098):

> If Brent at 09:00 Berlin is at least 5 % above its price at 17:00 Berlin of the previous session, go short at 09:00 and leave at 17:00.

**Research and backtest only. No orders are placed. Nothing here is investment advice or a recommendation to trade.**

Open `docs/index.html` in a browser. It is one self-contained file with no external requests. The page starts with a plain-language summary; the full statistics are folded under "All details and tests".

## What the study found

Data: 27,049 hourly Brent candles, 2021-12-01 to 2026-12-03 (1291 sessions), front-month CFD prices from the public Dukascopy feed.

**In favour**

- After overnight rises of 5 % or more, Brent fell 2.47 % on average between 09:00 and 17:00 (95 % interval -3.86 to -1.22 %, 15 mornings).
- The rule produced 15 signals and 13 trades. Modelled product return after costs: +6.27 % per trade (interval +2.57 to +10.02 %), 9 of 13 positive.
- 13 random trading days with the same trade matched that result in 0.01 % of 40,000 draws.
- Without the best one, two or three trades the mean stays positive (+5.27, +4.25, +3.45 %). Both halves of the sample are positive. No signal was caused by a contract roll.

**Against**

- Thirteen trades, most of them in two oil crises (March 2022 and 2026).
- The effect appears abruptly at 5 %: gaps of 3 to 5 % show none (+0.44 %, 36 mornings).
- The result depends on leaving at 17:00. Leaving at 11:00, 13:00 or 15:00 gives +0.83, +0.69 and +1.81 %, with intervals that include zero.
- Overnight falls of 5 % or more show no rebound (15 mornings, -0.05 %).
- No real product prices were available. The product follows the second-month contract and has moved less than the front-month model.

**Probabilities** (historical frequencies, 95 % Wilson intervals)

| Question | Estimate | Interval |
|---|---|---|
| Signal on a given morning, all regimes | 1.2 % | 0.7 to 1.9 % |
| Signal on a given morning, calm regime | 0.3 % | 0.1 to 1.1 % |
| Signal on a given morning, most volatile 5 % of days | 9.2 % | 4.3 to 18.7 % |
| Given a signal: Brent lower at 17:00 | 73 % | 48 to 89 % |
| Given a signal: modelled trade positive | 69 % | 42 to 87 % |

## Files

| File | Purpose |
|---|---|
| `s1.py` | The rule, the product model and the backtest (original script; the exit-time setting, which was ignored, is fixed) |
| `update_data.py` | Appends the newest hourly candles from the public feed, after checking them against the stored ones |
| `research/study.py` | Runs every test and writes `research/results.json` |
| `build_dashboard.py` | Writes `docs/index.html` from the results; holds the dated event list with its sources |
| `live_check.py` | Morning check on current prices from a second source (Yahoo BZ=F), with a guard against contract-switch glitches; writes `research/live.json` |
| `notify.py` | Sends the alert when a confirmed signal appears (GitHub issue, and e-mail if mail settings exist) |
| `data/brent_1h.csv` | Hourly candles, UTC |

## Update

```
python live_check.py
python update_data.py
python research/study.py
python build_dashboard.py
```

The feed sometimes refuses the newest day files; the dashboard then says how old its data is.

## Limits

The study measures what happened in one five-year sample. It cannot show that the pattern will continue. Before the pattern is treated as real it needs many more signals, real product quotes for entry and exit, and a check against the second-month contract.
