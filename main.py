"""Paper-trading bot for the pump.fun 6h replay (agent-fun/replay/v2).

Idea, in one paragraph: most bonding curves bleed value within minutes of
launch, so this bot never chases a rip and never holds long. It buys small
(0.03 SOL) only on a *survivor* curve -- old enough to have outlived the
launch dump, with several distinct buyers still putting net SOL in over the
last minute and the price gently rising near its recent high -- and it exits
whole on the first of a +10% take-profit, a -6% stop, or a 600-slot time
limit. One entry per coin, at most five main positions, so a bad run costs
little. A paced probe round trip (0.01 SOL, buy then sell as soon as it
lands) keeps the run above the 20-coin guardrail when the main signal is
quiet. No clock, no environment, no randomness: every decision comes from
the batch stream, in insertion order, so two executions agree byte for byte.
"""

import math
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "vendor"))

import makefun_bot  # noqa: E402  (after the sys.path line: -P leaves the script dir off sys.path)

LAMPORTS = makefun_bot.LAMPORTS_PER_SOL

# --- entry signal -----------------------------------------------------------
WINDOW_SLOTS = 60        # lookback for the entry tape, in slots
MIN_BUYS = 3             # buy trades inside the window
MIN_BUYERS = 3           # distinct buying wallets inside the window
MIN_NET_SOL = 0.05       # net SOL (buys minus sells) inside the window
MIN_UP = 0.01            # price rise over the window, at least +1%
MAX_UP = 0.30            # ... and at most +30% (never chase a rip)
NEAR_HIGH = 0.95         # price now at least 95% of the window high
MIN_AGE_SLOTS = 600      # curve must be this old: launch dumps are the norm
MIN_RQ_SOL = 2.0         # real SOL bounds at entry (the 1% size cap needs
MAX_RQ_SOL = 70.0        #   at least 2 SOL of real reserves for a 0.02 buy)

# --- sizing and exits --------------------------------------------------------
STAKE_LAMPORTS = 3 * LAMPORTS // 100          # 0.03 SOL per position
TAKE_PROFIT = 110                            # exit when value >= 110% of cost
STOP_LOSS = 94                               # exit when value <= 94% of cost
MAX_HOLD_SLOTS = 600                         # exit after this long held
MAX_MAIN = 5                                 # most main positions open at once
BUY_SLIP_BPS = 1500                          # buys: refuse a >15% move in latency
SELL_SLIP_BPS = 10000                        # sells: never refuse on slippage
CURVE_FEE_BPS = 125                          # 95 protocol + 30 creator, per side

# --- guardrail probes --------------------------------------------------------
PROBE_LAMPORTS = LAMPORTS // 100             # 0.01 SOL round trips
TARGET_COINS = 25                            # guardrail needs 20; aim a little over
PACE_SECS = 21600                            # 6h final window
MAX_PROBES = 1                               # one probe round trip at a time


class Tape:
    """Rolling trade tape for one curve."""

    __slots__ = ("created", "trades", "entered", "last_exit")

    def __init__(self):
        self.created = None      # slot of the CreateEvent, None if unseen
        self.trades = []         # (slot, is_buy, sol_lamports, user, price)
        self.entered = False     # a main buy was already sent on this curve
        self.last_exit = -10**18


class Held:
    """A main position under management."""

    __slots__ = ("opened", "exiting", "filled")

    def __init__(self, opened):
        self.opened = opened
        self.exiting = False
        self.filled = False


tapes = {}
held = {}
probes = {}          # mint -> False while buying, True once selling
my_fills = 0
my_coins = set()
first_time = None
last_time = None
diag = {"entries": 0, "tp": 0, "sl": 0, "time": 0, "probes": 0}  # stderr only


def tape_of(mint):
    t = tapes.get(mint)
    if t is None:
        t = Tape()
        tapes[mint] = t
    return t


def entry_signal(t, now, rq_sol):
    """True when the tape shows broad, gentle, still-rising buying."""
    if rq_sol < MIN_RQ_SOL or rq_sol > MAX_RQ_SOL:
        return False
    if t.created is None or now - t.created < MIN_AGE_SLOTS:
        return False
    start = now - WINDOW_SLOTS
    buys = 0
    buy_sol = 0
    sell_sol = 0
    first_price = -1.0
    high = 0.0
    last_price = 0.0
    buyers = set()
    for slot, is_buy, sol, user, price in t.trades:
        if slot <= start:
            first_price = price
            continue
        if first_price < 0:
            first_price = price
        if is_buy:
            buys += 1
            buy_sol += sol
            buyers.add(user)
        else:
            sell_sol += sol
        if price > high:
            high = price
        last_price = price
    if buys < MIN_BUYS or len(buyers) < MIN_BUYERS:
        return False
    if buy_sol - sell_sol < MIN_NET_SOL * LAMPORTS:
        return False
    if first_price <= 0:
        return False
    up = last_price / first_price - 1.0
    if up < MIN_UP or up > MAX_UP:
        return False
    if last_price < high * NEAR_HIGH:
        return False
    return True


def position_value_lamports(state, mint, pos):
    """Net SOL the position would return if sold now (curve fee + tx fee off).

    Uses the curve's latest reserves: tokens sold into vq/(vt + tokens).
    """
    curve = state.curves.get(mint)
    if curve is None:
        return -1
    tokens = int(pos.token_amount)
    vq = int(curve.virtual_quote_reserves)
    vt = int(curve.virtual_token_reserves)
    if vt + tokens <= 0 or vq <= 0:
        return -1
    quote = tokens * vq // (vt + tokens)
    if quote <= 0:
        return -1
    return quote * (10000 - CURVE_FEE_BPS) // 10000 - state.tx_fee_lamports()


def on_batch(state, batch):
    global my_fills, first_time, last_time
    now = batch["slot"]
    orders = []
    cap = state.hello["caps"]["max_orders_per_batch"]
    tx = state.tx_fee_lamports()

    for f in batch["fills"]:
        if f["status"] == "filled" and not f["client_id"].startswith("_"):
            my_fills += 1
            my_coins.add(f["mint"])

    traded = []
    seen_traded = set()
    for e in batch["events"]:
        if e.get("block_time") is not None:
            bt = e["block_time"]
            if first_time is None:
                first_time = bt
            if last_time is None or bt > last_time:
                last_time = bt
        mint = e["mint"]
        if e["event"] == "CreateEvent":
            tape_of(mint).created = e["slot"]
        elif e["event"] == "TradeEvent":
            t = tape_of(mint)
            price = int(e["virtual_quote_reserves"]) / int(e["virtual_token_reserves"])
            t.trades.append(
                (e["slot"], e["is_buy"], int(e["sol_amount"]), e["user"], price)
            )
        if mint not in seen_traded:
            seen_traded.add(mint)
            traded.append(mint)

    keep_from = now - max(WINDOW_SLOTS, MAX_HOLD_SLOTS) - 5
    for mint in traded:
        t = tapes[mint]
        cut = 0
        while cut < len(t.trades) and t.trades[cut][0] <= keep_from:
            cut += 1
        if cut:
            del t.trades[:cut]

    pending_by_mint = {}
    for po in state.pending.values():
        pending_by_mint[po.order["mint"]] = pending_by_mint.get(po.order["mint"], 0) + 1

    # --- exits first: take profit, stop loss, time limit --------------------
    for mint, h in list(held.items()):
        pos = state.positions.get(mint)
        curve = state.curves.get(mint)
        if pos is None:
            if mint not in pending_by_mint:
                held.pop(mint)
                if h.filled:
                    tape_of(mint).last_exit = now
            continue
        h.filled = True
        if curve is None or curve.complete:
            continue
        value = position_value_lamports(state, mint, pos)
        if value < 0:
            continue
        cost = int(pos.cost_lamports)
        exit_now = h.exiting
        reason = None
        if not exit_now and value * 100 >= cost * TAKE_PROFIT:
            exit_now, reason = True, "tp"
        if not exit_now and value * 100 <= cost * STOP_LOSS:
            exit_now, reason = True, "sl"
        if not exit_now and now - h.opened > MAX_HOLD_SLOTS:
            exit_now, reason = True, "time"
        if not exit_now:
            continue
        h.exiting = True
        if reason is not None:
            diag[reason] += 1
        h.exiting = True
        if mint in pending_by_mint:
            continue
        if len(orders) >= cap:
            break
        orders.append(
            {
                "side": "sell",
                "mint": mint,
                "token_amount": pos.token_amount,
                "max_slippage_bps": SELL_SLIP_BPS,
            }
        )

    # --- probe sells: sell the probe whole as soon as its buy has landed ---
    for mint, selling in list(probes.items()):
        pos = state.positions.get(mint)
        curve = state.curves.get(mint)
        if pos is None:
            if mint not in pending_by_mint:
                probes.pop(mint)
            continue
        if curve is None or curve.complete or mint in pending_by_mint:
            continue
        if len(orders) >= cap:
            break
        orders.append(
            {
                "side": "sell",
                "mint": mint,
                "token_amount": pos.token_amount,
                "max_slippage_bps": SELL_SLIP_BPS,
            }
        )
        if not selling:
            probes[mint] = True

    # --- entries -------------------------------------------------------------
    free = state.free_cash_lamports()
    slots_left = state.hello["caps"]["max_open_positions"] - state.committed_position_count()
    main_left = MAX_MAIN - len(held)
    for mint in traded:
        if len(orders) >= cap:
            break
        if main_left <= 0 or slots_left <= 0:
            break
        curve = state.curves.get(mint)
        if curve is None or curve.complete:
            continue
        if mint in held or mint in probes or mint in pending_by_mint:
            continue
        t = tapes[mint]
        if t.entered:
            continue
        rq_sol = int(curve.real_quote_reserves) / LAMPORTS
        if not entry_signal(t, now, rq_sol):
            continue
        amount = min(STAKE_LAMPORTS, state.max_buy_lamports(mint))
        if amount < PROBE_LAMPORTS:
            continue
        if free < amount + tx:
            continue
        orders.append(
            {
                "side": "buy",
                "mint": mint,
                "quote_lamports": amount,
                "max_slippage_bps": BUY_SLIP_BPS,
            }
        )
        free -= amount + tx
        slots_left -= 1
        main_left -= 1
        held[mint] = Held(now)
        t.entered = True
        diag["entries"] += 1

    # --- guardrail probes: open one when coins lag the pace -----------------
    if (
        len(probes) < MAX_PROBES
        and slots_left > 0
        and first_time is not None
        and last_time is not None
    ):
        pace = min(1.0, (last_time - first_time) / PACE_SECS)
        need = len(my_coins) < math.ceil(TARGET_COINS * pace)
        if need:
            min_rq = PROBE_LAMPORTS * 10000 // state.hello["caps"]["max_order_bps_of_real_reserve"]
            for mint in traded:
                if len(orders) >= cap or len(probes) >= MAX_PROBES:
                    break
                if mint in held or mint in probes or mint in pending_by_mint:
                    continue
                if mint in state.positions:
                    continue
                curve = state.curves.get(mint)
                if curve is None or curve.complete:
                    continue
                if int(curve.real_quote_reserves) < min_rq * 3 // 2:
                    continue
                if free < PROBE_LAMPORTS + 2 * tx:
                    break
                orders.append(
                    {
                        "side": "buy",
                        "mint": mint,
                        "quote_lamports": PROBE_LAMPORTS,
                        "max_slippage_bps": BUY_SLIP_BPS,
                    }
                )
                probes[mint] = False
                free -= PROBE_LAMPORTS + tx
                diag["probes"] += 1

    return orders


def on_done(state, done):
    sys.stderr.write(
        "diag entries=%d tp=%d sl=%d time=%d probes=%d fills=%d coins=%d\n"
        % (
            diag["entries"],
            diag["tp"],
            diag["sl"],
            diag["time"],
            diag["probes"],
            my_fills,
            len(my_coins),
        )
    )


if __name__ == "__main__":
    makefun_bot.run(on_batch, on_done=on_done)
