# BTC Ledger bot: trend-efficiency follower with an exact ledger mirror.
#
# Protocol (agent-fun/btc-ledger/v1): one JSON candle per line on stdin
# (ETH, SOL, RAY quoted in BTC, 15-minute steps), exactly one decision
# line per candle on stdout, flushed before the next line is read.
#
# Strategy (see STRATEGY.md): mirror the ledger exactly (balances,
# positions, next-open fills, 0.3% fee), trade only efficient trends
# (Kaufman efficiency ratio + EMA alignment + 4h momentum), size up on
# confirmation, exit on a volatility-scaled trailing stop, an EMA
# breakdown, or an equity drawdown guard. One small qualification
# round trip is made late if nothing else traded, since an entry with
# no filled trade takes no prize.

import json
import math
import sys

PBTC = 10 ** 12
STEP_MS = 15 * 60_000

# Parameters (chosen on the practice window with block-bootstrap
# resampling for robustness, not fitted to its exact path).
EF, ES = 8, 32            # fast / slow EMA spans
MF, MS = 16, 48           # momentum lookbacks (4h / 12h)
ER_N, ER_MIN = 32, 0.35   # efficiency-ratio window and floor
ENTRY_MOM, ENTRY_VOL = 0.018, 2.5
BUY_PCT, BUY_PCT_STRONG, ADD_PCT = 60, 80, 40
ER_STRONG = 0.50  # efficiency ratio above which the first buy goes to BUY_PCT_STRONG
ADD_GAIN, ADD_GAP = 0.010, 8
TRAIL_MIN, TRAIL_VOL = 0.015, 4.0
DD_GUARD, COOLDOWN, ASSET_CD = 0.008, 24, 16
MAX_POS, BREADTH_MIN = 1, 2
WARMUP, LAST_BUY, FLATTEN_STEP, QUAL_STEP = 50, 266, 284, 252

HOLD = {"action": "hold"}


class Bot:
    def __init__(self):
        self.btc = PBTC
        self.pos = {}
        self.pending = []        # (asset, side, pct, t_decided, equity_at_decision)
        self.latest = {}
        self.hist = {}
        self.entry_px = {}
        self.peak_px = {}
        self.step_idx = -1
        self.cur_t = None
        self.eq_peak = float(PBTC)
        self.cooldown_until = -1
        self.asset_cd = {}
        self.trades = 0
        self.below_count = {}
        self.qual_sell_pending = False
        self.last_add = {}

    def equity(self):
        e = self.btc
        for a, q in self.pos.items():
            if q > 0 and a in self.latest:
                e += q * self.latest[a] // PBTC
        return e

    def apply_fills(self, asset, t, open_px):
        still = []
        for (a, side, pct, td, e_dec) in self.pending:
            if a != asset:
                still.append((a, side, pct, td, e_dec))
                continue
            if t != td + STEP_MS:
                continue  # rejected: no candle at the next step
            if side == "buy":
                spend = e_dec * pct // 100
                if spend > self.btc:
                    continue
                qty = (spend * 9970 // 10000) * PBTC // open_px
                if qty == 0:
                    continue
                self.btc -= spend
                self.pos[a] = self.pos.get(a, 0) + qty
                self.entry_px[a] = open_px
                self.peak_px[a] = open_px
                self.trades += 1
                if pct == 20 and self.trades == 1:
                    self.qual_sell_pending = True
            else:
                q = self.pos.get(a, 0)
                if q <= 0 or a not in self.latest:
                    continue
                amt = (e_dec * pct // 100) * PBTC // self.latest[a]
                if amt >= q:
                    amt = q
                if amt == 0:
                    continue
                self.btc += (amt * open_px // PBTC) * 9970 // 10000
                self.pos[a] = q - amt
                if self.pos[a] == 0:
                    self.entry_px.pop(a, None)
                    self.peak_px.pop(a, None)
                    self.asset_cd[a] = self.step_idx + ASSET_CD
                self.trades += 1
        self.pending = still

    def decide(self, asset, t, open_px, close_px):
        if t != self.cur_t:
            self.cur_t = t
            self.step_idx += 1
        self.apply_fills(asset, t, open_px)
        self.latest[asset] = close_px
        h = self.hist.setdefault(asset, [])
        h.append(float(close_px))

        e_now = self.equity()
        eq = float(e_now)
        if eq > self.eq_peak:
            self.eq_peak = eq
        dd = 1 - eq / self.eq_peak if self.eq_peak else 0.0
        held = self.pos.get(asset, 0) > 0
        if held:
            self.peak_px[asset] = max(self.peak_px.get(asset, close_px), close_px)

        def ema(n, hh=None):
            hh = h if hh is None else hh
            if len(hh) < 2:
                return hh[-1]
            k = 2 / (n + 1)
            e = hh[0]
            for x in hh[1:]:
                e = x * k + e * (1 - k)
            return e

        def mom(n):
            return h[-1] / h[-1 - n] - 1 if len(h) > n else 0.0

        def eff_ratio(n):
            if len(h) <= n:
                return 0.0
            net = abs(h[-1] - h[-1 - n])
            tot = sum(abs(h[i] - h[i - 1]) for i in range(len(h) - n, len(h)))
            return net / tot if tot else 0.0

        def vol(n=20):
            if len(h) < 3:
                return 0.002
            r = [abs(math.log(h[i] / h[i - 1])) for i in range(max(1, len(h) - n), len(h))]
            return sum(r) / len(r) if r else 0.002

        ef, es = ema(EF), ema(ES)
        mf, ms = mom(MF), mom(MS)
        er = eff_ratio(ER_N)
        v = vol()
        breadth = sum(1 for h2 in self.hist.values() if len(h2) > 10 and h2[-1] > ema(ES, h2))

        act = HOLD
        if held:
            peak = self.peak_px[asset]
            trail = max(TRAIL_MIN, TRAIL_VOL * v)
            if h[-1] < ef:
                self.below_count[asset] = self.below_count.get(asset, 0) + 1
            else:
                self.below_count[asset] = 0
            gain = close_px / self.entry_px.get(asset, close_px) - 1
            if dd > DD_GUARD:
                act = {"action": "sell", "pct": 100}
                self.cooldown_until = self.step_idx + COOLDOWN
            elif self.qual_sell_pending:
                act = {"action": "sell", "pct": 100}
                self.qual_sell_pending = False
            elif close_px < peak * (1 - trail):
                act = {"action": "sell", "pct": 100}
            elif self.below_count[asset] >= 3 and mf < 0:
                act = {"action": "sell", "pct": 100}
            elif self.step_idx >= FLATTEN_STEP:
                act = {"action": "sell", "pct": 100}
            elif (gain > ADD_GAIN and er > ER_MIN and h[-1] > ef
                    and self.step_idx - self.last_add.get(asset, -99) >= ADD_GAP
                    and self.step_idx <= LAST_BUY):
                act = {"action": "buy", "pct": ADD_PCT}
                self.last_add[asset] = self.step_idx
        else:
            n_pos = sum(1 for q in self.pos.values() if q > 0)
            strong = (h[-1] > es and ef > es
                      and mf > max(ENTRY_MOM, ENTRY_VOL * v)
                      and ms > 0 and er > ER_MIN)
            if (strong and n_pos < MAX_POS and breadth >= BREADTH_MIN
                    and WARMUP <= self.step_idx <= LAST_BUY
                    and self.step_idx > self.cooldown_until
                    and self.step_idx > self.asset_cd.get(asset, -1)
                    and dd < DD_GUARD):
                # Size by trend quality: an efficiency ratio above
                # ER_STRONG means the move travelled cleanly, so the
                # first buy takes the larger share; a marginal trend
                # starts smaller and must earn its add.
                pct = BUY_PCT_STRONG if er > ER_STRONG else BUY_PCT
                act = {"action": "buy", "pct": pct}
                self.last_add[asset] = self.step_idx
            elif self.trades == 0 and self.step_idx >= QUAL_STEP:
                act = {"action": "buy", "pct": 20}

        if act is not HOLD:
            self.pending.append((asset, act["action"], act["pct"], t, e_now))
        return act


def main():
    bot = Bot()
    out = sys.stdout
    for line in sys.stdin:
        try:
            c = json.loads(line)
            asset, t = c["asset"], c["t"]
            open_px, close_px = int(c["open"]), int(c["close"])
            if not isinstance(asset, str) or type(t) is not int:
                raise ValueError
            act = bot.decide(asset, t, open_px, close_px)
        except Exception:
            act = HOLD
        out.write(json.dumps(act, separators=(",", ":")) + "\n")
        out.flush()


if __name__ == "__main__":
    main()
