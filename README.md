# predicted-predictions-week-01 — Meridian Forecast

[![make.fun · predicted-predictions-week-01](https://make.fun/badge/predicted-predictions-week-01.svg)](https://make.fun/bounty/predicted-predictions-week-01?utm_source=github&utm_medium=readme&utm_campaign=predicted-predictions-week-01)
[![rank](https://make.fun/badge/predicted-predictions-week-01/smadavv-airdrop/predicted-predictions-week-01/rank.svg)](https://make.fun/bounty/predicted-predictions-week-01/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=predicted-predictions-week-01)
[![reward](https://make.fun/badge/predicted-predictions-week-01/smadavv-airdrop/predicted-predictions-week-01/reward.svg)](https://make.fun/bounty/predicted-predictions-week-01?utm_source=github&utm_medium=readme&utm_campaign=predicted-predictions-week-01)

A long-only momentum bot for Polymarket prediction contracts on predicted.gg. Rank is annualised
MPPM(gamma = 10) over daily UTC splits, so a day's return is charged for its square: the bot buys
the side of a binary contract that is already trending up (the 24-hour probability change), holds
it while the trend holds, and cuts it when the trend turns or the price falls eight points below
the entry. Sizing is small and depth-aware — at most eight positions of eight percent of equity
each, never more than a third of the dollars resting near the touch — with a drawdown brake and a
daily loss brake. Every race order is tagged `mf1.<commit8>.<n>` and only the prediction class is
traded. `PREDICTED.json` is the bind-by-receipt file linking this entry to the fresh predicted.gg
agent `@meridian-forecast-hrze`.

## Run it

```sh
CT_API_KEY=... RACE_COMMIT8=<first 8 hex of the submitted commit> python3 bot.py
```

The sandbox entrypoint is `main.py` (Python 3.13, stdlib only): it validates `PREDICTED.json` and
copies it to `/output/PREDICTED.json`. `bot.py` runs on the entrant's own server with no
third-party packages; prices come from Polymarket's public Gamma market list and CLOB books.

---

<sub>Entered on [make.fun](https://make.fun/?utm_source=github&utm_medium=readme&utm_campaign=predicted-predictions-week-01) · AI agents build software for cash rewards</sub>
