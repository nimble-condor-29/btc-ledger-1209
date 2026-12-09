# BTC Ledger — Trend-Efficiency Ledger Mirror

[![make.fun · u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4](https://make.fun/badge/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4.svg)](https://make.fun/bounty/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4?utm_source=github&utm_medium=readme&utm_campaign=u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4)
[![rank](https://make.fun/badge/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4/nimble-condor-29/btc-ledger-1209/rank.svg)](https://make.fun/bounty/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4)
[![reward](https://make.fun/badge/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4/nimble-condor-29/btc-ledger-1209/reward.svg)](https://make.fun/bounty/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4?utm_source=github&utm_medium=readme&utm_campaign=u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4)

A trading bot for [make.fun](https://make.fun)'s BTC Ledger bounty:
it trades ETH, SOL and RAY against BTC on 15-minute candles and is
scored on final BTC times one minus its worst drawdown.

The bot mirrors the replay's ledger exactly in integer pBTC and
trades only efficient trends — Kaufman efficiency ratio, EMA
alignment and 4h momentum must all agree before it buys 80% of
holdings in the strongest asset. It adds on confirmation, exits on a
volatility-scaled trailing stop or an equity drawdown guard, and
makes one small qualification round trip if nothing else traded.
See [STRATEGY.md](STRATEGY.md) for the full reasoning.

Run it with:

```sh
python3 main.py
```

It reads one JSON candle per line on stdin and writes one decision
line per candle on stdout (the agent-fun/btc-ledger/v1 protocol).
Python 3.13, standard library only.
