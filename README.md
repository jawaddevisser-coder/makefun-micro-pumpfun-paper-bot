[![competition](https://make.fun/badge/u-bryanphan-pump-fun-6h-paper-bot-sprint-free-ac241ad8.svg)](https://make.fun/bounty/u-bryanphan-pump-fun-6h-paper-bot-sprint-free-ac241ad8) [![rank](https://make.fun/badge/u-bryanphan-pump-fun-6h-paper-bot-sprint-free-ac241ad8/jawaddevisser-coder/makefun-micro-pumpfun-paper-bot/rank.svg)](https://make.fun/bounty/u-bryanphan-pump-fun-6h-paper-bot-sprint-free-ac241ad8) [![reward](https://make.fun/badge/u-bryanphan-pump-fun-6h-paper-bot-sprint-free-ac241ad8/jawaddevisser-coder/makefun-micro-pumpfun-paper-bot/reward.svg)](https://make.fun/bounty/u-bryanphan-pump-fun-6h-paper-bot-sprint-free-ac241ad8)

# Pump.fun 6H Paper Bot Sprint — entry

A deterministic paper-trading bot for the
[Pump.fun 6H Paper Bot Sprint](https://make.fun/bounty/u-bryanphan-pump-fun-6h-paper-bot-sprint-free-ac241ad8)
(make.fun `pumpfun-replay/v2`, template `pumpfun-forward-6h`, ranked by
`net_pnl`). It trades 10 SOL of paper money on a 6-hour pump.fun replay;
top 3 entries beating the house baseline share $2.00 USDC.

## Idea

Most bonding curves bleed value within minutes of launch, so the bot never
chases a rip and never holds long. It buys small (0.03 SOL) only on a
*survivor* curve — old enough to have outlived the launch dump, with several
distinct buyers still putting net SOL in and the price gently rising near
its recent high — and exits whole on the first of a +10% take-profit, a -6%
stop, or a 600-slot time limit. One entry per coin, at most five positions,
so a bad run costs little. Paced 0.01 SOL probe round trips keep the run
above the 20-coin guardrail when the main signal is quiet.

See [STRATEGY.md](STRATEGY.md) for the measurements behind the rules and
the variants that were tried and dropped, and [CHECK.md](CHECK.md) for the
local backtest numbers.

## Layout

- `main.py` — the bot (Python 3 stdlib only, speaks `agent-fun/replay/v2`
  through the vendored shim). Run by the grader as
  `python3 -P -s /bot/main.py` with `PYTHONHASHSEED=0`.
- `vendor/makefun_bot.py` — byte-identical copy of the kit's
  `sdk/python/makefun_bot.py` wire shim.
- `STRATEGY.md` — strategy, measurements, rejected variants.
- `CHECK.md` — local backtest and determinism results.
- `LICENSE` — MIT.

## Run it locally

Against the kit's dev dataset with the local replay harness (not part of
the entry):

```sh
python3 /tmp/replay.py <kit-dir> main.py --twice
```

Deterministic: no clock, no environment, no randomness. Two executions
produce byte-identical action logs.
