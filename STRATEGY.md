# Strategy: survivor-momentum scalping on the pump.fun replay

## What the data says

Before writing the bot I measured the kit's dev window (24h, 1,222 coins,
126,801 trades) instead of guessing:

- From a coin's 5th trade, the median return is **-8% after ~2 minutes** and
  **-17% after ~10 minutes**. Most curves bleed value fast; only 29% are up
  after 2 minutes.
- Yet **52% of coins spike more than +10%** at some point inside 10 minutes,
  and 35% spike more than +25%. The upside exists, but only briefly.
- Short-horizon momentum does **not** persist: after a +20% rip in 40 slots
  the median next-60-slot return is -3.1%; after a -20% dump it is -8%.
  Chasing rips and buying dumps both lose.
- The flattest forward returns belong to **old survivors** (age > 6,000 slots:
  mean +0.1% over the next 300 slots) and to gentle rises (+3..+10% trailing:
  median 0.0% over the next 60 slots).
- The pilot momentum baseline in the kit loses **-9.39 SOL of 10 SOL** on
  this window (drawdown 95%): it pyramids to 2 SOL per position and holds up
  to 1,500 slots with 20% stops while the median coin falls 17% in 10
  minutes. Holding long and sizing big is what kills bots here.

Conclusion: there is no strong directional edge in price action alone. The
only defensible shape is **small stakes, short holds, tight exits, many
independent tickets on spikes** — lose little on the 70% of trades that
fail, bank the spikes that do come.

## Rules

**Entry** (one per coin, ever), all from the per-curve tape built from the
batch stream:

- Curve age at least 600 slots (~4 min): the launch dump must be over.
- Over the last 60 slots: at least 3 buy trades, from at least 3 distinct
  wallets, net inflow at least 0.05 SOL.
- Price up between +1% and +30% over the window, sitting at 95% or more of
  the window high: rising, but not a rip.
- Real SOL between 2 and 70 (the 1%-of-real-reserve size cap needs at least
  2 SOL of real reserves for a 0.02 SOL buy).

**Size:** 0.03 SOL per position, at most 5 main positions open. Maximum
deployed capital is 0.15 SOL of the 10 SOL paper bankroll; a bad run costs
little by construction.

**Exits** (whole position, first trigger wins):

- Take profit at +10% of cost, stop loss at -6% of cost (value measured net
  of the 1.25% curve fee and the transaction fee).
- Time limit: 600 slots (~4 min) held.
- A curve that completes is closed by the replay itself.

**Guardrail probes:** the run needs a 0.01 SOL round trip on at least 20
coins. When the coins traded lag a pace of 25 coins over the 6h window, the
bot opens a 0.01 SOL probe on a liquid curve and sells it whole as soon as
the buy lands. On the dev window the main signal alone produced 122 coins,
so probes fired only 3 times; they are insurance, not the strategy.

**Execution details:** buys carry 1,500 bps of slippage (a >15% move inside
the 2-slot latency refuses the buy instead of chasing it); sells carry
10,000 bps. Orders are whole, never split: buys on one coin in one reply
share one size cap, and splitting never improves the price.

## Determinism

No clock, no environment, no randomness. Every decision comes from the
batch stream; iteration is over insertion-ordered dicts only (sets are used
for membership tests, never iterated). Two executions of the same run
produce byte-identical action logs (verified locally, see CHECK.md).

## What was tried and dropped

- Tighter exits (TP +8% / SL -4%, hold 300 slots, min age 1,500): win rate
  fell to 15%, net -0.149 SOL. Noise stops positions out before they move.
- Wider exits (TP +15% / SL -10%, hold 900): net -0.209 SOL. Losses grow
  faster than wins when holds lengthen.
- Trailing stop (arm at +10%, exit 8% below peak, hard cap +50%): average
  win grew 50% (+0.0071 SOL) but win rate fell to 24%, net -0.119 SOL.
- Gentle-rise-only entries (+3..+10% over the window): net -0.160 SOL.
- Wider stop alone (SL -10%, TP +10%): win rate rose to 35% but average
  loss grew more, net -0.145 SOL.

The shipped settings (TP +10% / SL -6% / hold 600 / age 600) were the best
of the variants measured and the least tuned: all variants land within
about one standard error of each other, so the design prefers the simplest
robust point rather than the sharpest backtest.
