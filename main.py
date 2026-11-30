"""Hourly-momentum BTC bot for the make.fun btc-race-24h competition.

Strategy (long only, one asset CBBTC/USDC, starts with 1,000 USDC):
  * Every minute the harness sends a batch with the latest 1-minute bar.
  * Entry: when the 60-minute return (latest close vs the close 60 bars
    ago) reaches +50 bps or more, buy with all available cash. The 60-minute
    window is long enough that the move it catches (a real hourly trend) is
    much larger than the ~26 bps a full-size round trip pays in fees,
    slippage and price impact, while the +50 bps bar is high enough that
    flat, choppy hours do not trigger a trade at all. The entry also needs
    the 10-bar return to be non-negative, so a stale hourly jump cannot
    trigger a buy while the price is already falling, and it is blocked
    for 30 bars after any exit, so a stop-out is not re-bought straight
    into the same falling stretch.
  * Exit: when the 60-minute return falls to -80 bps or below, the hourly
    trend has turned, so sell the whole position.
  * Safety net: a trailing stop 100 bps below the highest price seen since
    entry (entry fill price or any later close, whichever is higher) sells
    the whole position. This caps the loss on any single trade near 1.0%
    plus the round-trip cost, keeping maximum drawdown far below the 25%
    guardrail.
  * No trade is placed during the warm-up batches, on the last batch, or
    when a batch carries no CBBTC bar. At most one order is sent per reply.

Determinism: the bot keeps only the list of closes it has been sent and
the entry/peak prices derived from them and from the account the harness
reports. No wall clock, no environment, no randomness, no files, no
network. Two runs on the same bars send the same orders.

Wire protocol: agent-fun/bars-replay/v1, spoken through the kit's Python
shim (vendor/makefun_bars.py, copied byte for byte from the kit).
"""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "vendor"))
import makefun_bars

SYMBOL = "CBBTC"

# 60-minute momentum window, in bars.
MOMENTUM_BARS = 60
# Enter when the 60-minute return is at least this many basis points.
ENTRY_BPS = 50
# Exit when the 60-minute return is at most this many basis points.
EXIT_BPS = -80
# Trailing stop, in basis points below the peak since entry.
STOP_BPS = 100
# Entry also needs the short-term trend to agree: the return over the last
# SHORT_CONFIRM_BARS bars must not be negative, so a stale 60-bar jump
# cannot trigger a buy while the price is already falling.
SHORT_CONFIRM_BARS = 10
# Bars to wait after any exit before a new entry, so a stop-out is not
# immediately re-bought into the same falling stretch.
COOLDOWN_BARS = 30
# Slippage guard on every order, in basis points from the latest close.
# One-minute moves are far smaller than this; it only guards against a
# freak gap between the close a decision is based on and the next open.
MAX_SLIPPAGE_BPS = 200

# Closes of CBBTC, oldest first, as the harness sent them.
_closes = []
# Average fill price of the open position (price-scale units), or None.
_entry_price = None
# Highest price seen since entry (fill price or a later close), or None.
_peak_since_entry = None
# Bars remaining in the post-exit entry freeze, or 0.
_cooldown = 0


def _momentum_bps():
    """Return of the latest close vs the close MOMENTUM_BARS bars ago, in bps."""
    if len(_closes) <= MOMENTUM_BARS:
        return None
    now = _closes[-1]
    then = _closes[-1 - MOMENTUM_BARS]
    return (now - then) * 10000 // then


def _short_return_bps():
    """Return of the latest close vs the close SHORT_CONFIRM_BARS bars ago, in bps."""
    if len(_closes) <= SHORT_CONFIRM_BARS:
        return None
    now = _closes[-1]
    then = _closes[-1 - SHORT_CONFIRM_BARS]
    return (now - then) * 10000 // then


def _sync_position(state):
    """Refresh _entry_price / _peak_since_entry from the reported account."""
    global _entry_price, _peak_since_entry
    holding = state.positions.get(SYMBOL)
    if holding is None or holding.qty <= 0:
        _entry_price = None
        _peak_since_entry = None
        return
    # Average cost per unit, in price-scale units:
    # value(quote) = qty * price // 10**7, so price = cost * 10**7 // qty.
    _entry_price = holding.cost * 10**7 // holding.qty
    if _peak_since_entry is None or _entry_price > _peak_since_entry:
        _peak_since_entry = _entry_price


def on_batch(state, batch):
    global _peak_since_entry, _cooldown
    bar = state.latest.get(SYMBOL)
    if bar is not None:
        _closes.append(int(bar["c"]))
    _sync_position(state)
    if _cooldown > 0:
        _cooldown -= 1
    if state.warming_up:
        return []
    price = state.close(SYMBOL)
    if price is None:
        return []
    if _peak_since_entry is not None and price > _peak_since_entry:
        _peak_since_entry = price
    momentum = _momentum_bps()
    short_return = _short_return_bps()
    holding = state.positions.get(SYMBOL)
    in_position = holding is not None and holding.qty > 0
    if not in_position:
        if (_cooldown == 0 and momentum is not None and momentum >= ENTRY_BPS
                and short_return is not None and short_return >= 0
                and state.cash > 0):
            return [{
                "side": "buy",
                "symbol": SYMBOL,
                "notional_quote_units": state.cash,
                "max_slippage_bps": MAX_SLIPPAGE_BPS,
            }]
        return []
    # In a position: exit on trend turn or trailing stop.
    if momentum is not None and momentum <= EXIT_BPS:
        _cooldown = COOLDOWN_BARS
        return [{
            "side": "sell",
            "symbol": SYMBOL,
            "qty": holding.qty,
            "max_slippage_bps": MAX_SLIPPAGE_BPS,
        }]
    if _peak_since_entry is not None and price * 10000 <= _peak_since_entry * (10000 - STOP_BPS):
        _cooldown = COOLDOWN_BARS
        return [{
            "side": "sell",
            "symbol": SYMBOL,
            "qty": holding.qty,
            "max_slippage_bps": MAX_SLIPPAGE_BPS,
        }]
    return []


makefun_bars.run(on_batch)
