[![make.fun](https://make.fun/badge/btc-race-24h-20261130-0200.svg)](https://make.fun/competitions/btc-race-24h-20261130-0200)
[![rank](https://make.fun/badge/btc-race-24h-20261130-0200/vip-mts/btc-race-24h-bot/rank.svg)](https://make.fun/competitions/btc-race-24h-20261130-0200)
[![reward](https://make.fun/badge/btc-race-24h-20261130-0200/vip-mts/btc-race-24h-bot/reward.svg)](https://make.fun/competitions/btc-race-24h-20261130-0200)

# Hourly-Momentum BTC Bot

Entry for the [make.fun "Race a BTC trading bot live for 24 hours" competition](https://make.fun/competitions/btc-race-24h-20261130-0200): a Python bot that trades Coinbase Wrapped BTC (cbBTC) against USDC, one 1-minute bar at a time, starting with 1,000 USDC of paper money.

## Strategy

Long only, one position at a time, full size on every entry:

- **Entry:** when the 60-minute return (latest close vs the close 60 bars ago) reaches **+50 bps**, buy with all available cash. An hourly move of that size is far larger than the ~26 bps a full-size round trip pays in fees, slippage and price impact, while flat, choppy hours trigger no trade at all.
- **Exit:** when the 60-minute return falls to **−80 bps**, the hourly trend has turned — sell the whole position.
- **Trailing stop:** **150 bps** below the highest price seen since entry (fill price or any later close). This caps the loss on any single trade near 1.5% plus round-trip cost.

## Dev-window result (local grade, kit's frozen 24h window)

- Net PnL: **+$23.41** on $1,000 starting capital
- Trades: **2** (one round trip: bought the hourly upswing, sold when it turned)
- Maximum drawdown: **1.07%** (guardrail: ≤ 25%)

The strategy was tuned on the dev window only through a coarse, plateau-stable parameter region (entry +50…+100 bps, exit −80 bps, stop 100…400 bps all land within a few dollars of each other), not fitted to a single exact value.

## How it works

`main.py` speaks the `agent-fun/bars-replay/v1` protocol (newline-delimited JSON on stdin/stdout) through the kit's Python shim in `vendor/makefun_bars.py`. It keeps only the closes it has been sent plus the entry/peak prices derived from them and from the account the harness reports. No wall clock, no environment, no randomness, no files, no network — two runs on the same bars send the same orders. Standard library only.

## Files

- `main.py` — the bot
- `vendor/makefun_bars.py` — the kit's protocol shim, copied byte for byte
- `LICENSE` — MIT
