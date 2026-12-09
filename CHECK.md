# CHECK.md — local verification

All checks below were run on this machine against the kit's frozen dev
dataset (`dataset_sha256 b661ceee...` in `kit.json`: 24h window, 1,222 coins,
126,801 trades, 63,369 batches). The local replay driver is a faithful
Python port of the kit's own `baselines/pilot/momentum/tools/sim.ts`
engine; it was validated by reproducing the TypeScript sim's equal-weight
baseline **exactly** (net -0.019283 SOL, 5 fills, 5 coins, 5 trips, 0 wins,
drawdown 0.0093, 0 rejected).

## Backtest (dev window, 24h)

| metric | this bot | kit pilot momentum | kit equal-weight baseline |
|---|---|---|---|
| net PnL | **-0.112822 SOL** | -9.387258 SOL | -0.019283 SOL |
| fills | 244 | 410 | 5 |
| coins traded | 122 | 48 | 5 |
| round trips | 122 | 80 | 5 |
| winning trips | 36 (30%) | 5 | 0 |
| avg win / avg loss | +0.00475 / -0.00329 SOL | — | — |
| max drawdown | 0.0130 (1.3%) | 0.9502 (95%) | 0.0093 |
| rejected orders | 1 (max_slippage) | 31,164 | 0 |
| failed txs | 5 | 15 | 0 |

Exit mix (diagnostics from the bot's stderr): 124 entries — 33 take-profit,
73 stop-loss, 13 time-limit, 3 probe round trips.

Guardrails on the dev window: 122 coins with a 0.01+ SOL round trip (need
20), max drawdown 1.3% (limit 50%). The 6h final window has roughly a
quarter of the dev window's coins; the main signal alone produced 122 coins
in 24h, so ~30 coins are expected in 6h, above the 20-coin bar, with the
paced probes as backup.

## Honest reading

The dev-window net PnL is **negative (-0.11 SOL)**. The measurements in
STRATEGY.md show why: median coin drift is down, round-trip fees are ~2.5%
plus transaction fees, and no price-action filter tested lifts the win rate
above ~35%. The bot's edge, if any, is loss control: tiny stakes (0.03
SOL), at most 0.15 SOL deployed of 10 SOL, 1.3% drawdown — versus the pilot
momentum baseline losing 95%. Whether the fresh 6h final window lands
above zero depends on that window's coins; the bot is built to survive it
cheaply and bank the spikes that do come. Variants tried (tighter/wider
exits, trailing stop, gentle-rise-only entries, wider stop) all landed
between -0.11 and -0.21 SOL on this window, i.e. within about one standard
error of each other, so the shipped settings are the simplest robust point
rather than the sharpest backtest.

## Determinism

Two full executions of the dev replay produced byte-identical action logs
(63,369 replies each) and identical net PnL (-0.112822 SOL both runs).

## Kit check

```
node cli/makefun.mjs check --repo <entry-dir> --worktree
```

Result: **4 passed, 1 failed, 14 skipped, 5 checked at submission.**

- Passed: `competition_open`, `snapshot` (9 files),
  `license_osi` (MIT), `entrypoint` (main.py selects python3.13).
- Failed: `transcripts_present` — no transcripts were uploaded yet. That is
  expected at build stage: transcripts are bundled by the coordinator at
  submission time (this builder does not bundle or submit). All transcript
  checks are skipped until the bundle exists.
- At submission (need the public repo + push, coordinator's job):
  `repo_public`, `repo_owner` (satisfied by the committed
  `.makefun/owner.json`), `repo_created_after_open`, `commit_in_repo`,
  `duplicate_snapshot`.
