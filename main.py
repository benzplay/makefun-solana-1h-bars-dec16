#!/usr/bin/env python3
"""Solana 1H Bars Sprint entry: breadth-aware momentum with risk exits.

Long-only, deterministic, standard library only. Every twelve
tradable bars the bot ranks the universe by trailing momentum, keeps only
symbols above their trend average with positive momentum, and sizes
exposure by market breadth: broad strength earns four full slots,
weak breadth earns fewer, smaller slots and leaves the rest in cash
instead of donating it to a falling market. Between rebalances an
hourly risk check exits a position whose trend breaks, whose loss
from entry grows too large, or which falls too far from its peak
close since entry. Orders decided on a bar fill at the next open;
sells go first and the buys they fund are sent on the following bar,
since a sell's proceeds never fund a buy in the same reply.
"""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "vendor"))
import makefun_bars

REBALANCE_EVERY = 12
MAX_SLIPPAGE_BPS = 300
STOP_LOSS = 0.04
TRAIL_STOP = 0.055
MIN_TRADE_FRACTION = 0.008

closes = {}
entry_close = {}
peak_close = {}
pending_buys = None
orders_sent = 0


def ema(values, span):
    if not values:
        return None
    k = 2.0 / (span + 1)
    out = float(values[0])
    for v in values[1:]:
        out = v * k + out * (1.0 - k)
    return out


def trailing_return(values, lookback):
    if len(values) <= lookback:
        return None
    return values[-1] / values[-1 - lookback] - 1.0


def momentum_score(values):
    """Blend of 36h/24h/12h returns, using what history exists."""
    parts = []
    for lookback, weight in ((36, 0.45), (24, 0.35), (12, 0.20)):
        r = trailing_return(values, lookback)
        if r is not None:
            parts.append((r, weight))
    if not parts:
        r = trailing_return(values, max(1, len(values) - 1))
        return r
    total = sum(w for _, w in parts)
    return sum(r * w for r, w in parts) / total


def rank_symbols(state):
    ranked = []
    breadth = 0
    for info in state.hello["symbols"]:
        symbol = info["symbol"]
        values = closes.get(symbol) or []
        if len(values) < 4 or state.close(symbol) is None:
            continue
        trend = ema(values, 24 if len(values) >= 24 else 12)
        score = momentum_score(values)
        if score is None:
            continue
        if values[-1] > trend and score > 0:
            breadth += 1
            ranked.append((score, symbol))
    ranked.sort(key=lambda item: (-item[0], item[1]))
    return [symbol for _, symbol in ranked], breadth


def target_weights(state):
    ranked, breadth = rank_symbols(state)
    if breadth >= 5:
        slots, weight = 4, 0.25
    elif breadth >= 3:
        slots, weight = 3, 0.25
    elif breadth >= 1:
        slots, weight = 2, 0.20
    else:
        return {}
    caps = state.hello["caps"]
    slots = min(slots, caps["max_open_positions"], caps["max_orders_per_bar"])
    weight = min(weight, caps["max_weight_bps"] / 10000.0)
    return {symbol: weight for symbol in ranked[:slots]}


def sell_order(state, symbol, fraction=1.0):
    holding = state.positions.get(symbol)
    if holding is None or holding.qty <= 0:
        return None
    qty = int(holding.qty * fraction)
    if qty <= 0:
        return None
    return {"side": "sell", "symbol": symbol, "qty": qty,
            "max_slippage_bps": MAX_SLIPPAGE_BPS}


def buy_orders(state, targets):
    global orders_sent
    orders = []
    min_notional = int(state.hello["fees"]["min_notional_quote_units"])
    cash = state.cash
    for symbol in sorted(targets):
        if state.close(symbol) is None:
            continue
        held = state.positions.get(symbol)
        held_value = state.value(symbol, held.qty) if held else 0
        want = int(targets[symbol] * state.equity) - held_value
        room = state.weight_room(symbol)
        amount = min(want, room, cash)
        if amount < min_notional:
            continue
        if held and amount < MIN_TRADE_FRACTION * state.equity:
            continue
        orders.append({"side": "buy", "symbol": symbol,
                       "notional_quote_units": amount,
                       "max_slippage_bps": MAX_SLIPPAGE_BPS})
        cash -= amount
        entry_close.setdefault(symbol, closes[symbol][-1])
        peak_close.setdefault(symbol, closes[symbol][-1])
    orders_sent += len(orders)
    return orders


def risk_exits(state):
    exits = []
    for symbol in sorted(state.positions):
        values = closes.get(symbol) or []
        if len(values) < 4:
            continue
        peak_close[symbol] = max(peak_close.get(symbol, values[-1]), values[-1])
        entry = entry_close.get(symbol)
        trend_fast = ema(values, 12)
        recent = trailing_return(values, 6)
        broken = values[-1] < trend_fast and recent is not None and recent < 0
        stopped = entry is not None and values[-1] < entry * (1.0 - STOP_LOSS)
        trailed = values[-1] < peak_close[symbol] * (1.0 - TRAIL_STOP)
        if broken or stopped or trailed:
            order = sell_order(state, symbol)
            if order:
                exits.append(order)
                entry_close.pop(symbol, None)
                peak_close.pop(symbol, None)
    return exits


def on_batch(state, batch):
    global pending_buys, orders_sent
    for info in state.hello["symbols"]:
        symbol = info["symbol"]
        close = state.close(symbol)
        if close is not None:
            closes.setdefault(symbol, []).append(close)
    if state.warming_up:
        return []
    tradable = batch["seq"] - state.warmup_bars
    if pending_buys is not None:
        targets = pending_buys
        pending_buys = None
        return buy_orders(state, targets)
    if tradable % REBALANCE_EVERY == 0:
        targets = target_weights(state)
        sells = []
        for symbol in sorted(state.positions):
            held_value = state.value(symbol, state.positions[symbol].qty)
            want = targets.get(symbol, 0.0) * state.equity
            if want <= 0:
                order = sell_order(state, symbol)
                if order:
                    sells.append(order)
                    entry_close.pop(symbol, None)
                    peak_close.pop(symbol, None)
            elif held_value - want > MIN_TRADE_FRACTION * state.equity:
                order = sell_order(state, symbol, (held_value - want) / held_value)
                if order:
                    sells.append(order)
        orders_sent += len(sells)
        if sells:
            pending_buys = targets
            return sells
        return buy_orders(state, targets)
    exits = risk_exits(state)
    orders_sent += len(exits)
    return exits


if __name__ == "__main__":
    makefun_bars.run(on_batch)
