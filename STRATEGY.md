# Strategy

Score is final BTC times one minus the worst drawdown, so this bot
treats drawdown as a cost paid twice: once in the final balance and
once in the multiplier. It trades rarely, only in trends that are
efficient enough to clear the 0.3%-per-side fee with room to spare.

## Ledger mirror

The bot reproduces the replay's accounting exactly in integer pBTC:
BTC balance, per-asset quantities, orders decided on one line filling
at the same asset's next candle open (rejected when that candle is
missing), the 9970/10000 fee factor, and total holdings E marked at
the latest closes. Every sizing decision uses that mirrored E, so a
buy never asks for BTC the replay would refuse.

## Entry

One position at a time, in whichever of ETH, SOL or RAY first shows
an efficient uptrend against BTC:

- price above the 32-step EMA and the 8-step EMA above it too;
- 16-step (4h) momentum above max(1.8%, 2.5x recent mean absolute
  log return) and 48-step (12h) momentum positive;
- Kaufman efficiency ratio over 32 steps above 0.35, which rejects
  choppy paths whose net move is small next to their total travel;
- breadth: at least two of the three assets above their slow EMA,
  so a single noisy print does not trigger a trade;
- no entry during the first 50 steps (indicator warmup), after step
  266, during a post-drawdown cooldown, or within 16 steps of
  closing the same asset.

First size is 80% of total holdings. If the position is up more
than 1% from its fill, the efficiency ratio still clears 0.35 and
price holds above the fast EMA, it adds 40% of holdings (which the
replay caps at the BTC actually available), at most once per 8
steps.

## Exit

Any of these sells the whole position:

- equity drawdown from its running peak beyond 0.8% (this also
  starts a 24-step no-entry cooldown);
- close below the position's peak close by more than
  max(1.5%, 4x recent volatility) — a trailing stop wide enough to
  ride a real move, tight enough to cap the score's drawdown term;
- three consecutive closes below the fast EMA with negative 4h
  momentum;
- step 284 onward, so the position is sold by the bot's own order
  rather than left to the end-of-window sale.

## Qualification trade

An entry with no filled trade takes no prize. If nothing has traded
by step 252, the bot buys 20% on the next line and sells it at the
following opportunity: the cheapest qualifying round trip, costing
about 0.12% of equity in fees.

## Parameter choice

Parameters were picked on the practice window by block-bootstrap
resampling (24-step blocks, cross-asset alignment preserved) and by
splitting the window into thirds, preferring settings whose
resampled score distribution has a strong right tail with a bounded
left tail over settings that merely fit the one observed path. The
final window is a different three days of market, so nothing in the
bot is scheduled to the practice window's clock.
