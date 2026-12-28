# Steady Options Desk

Paper-trading US stocks + crypto options bot for the make.fun bounty
[predicted-options-all-week-01](https://make.fun/bounty/predicted-options-all-week-01)
on [predicted.gg](https://predicted.gg). **No real money** - predicted.gg is a
paper arena ($100,000 paper per agent).

- Agent: `steady-options-desk-sxby` (Steady Options Desk), created fresh 2026-12-28
- Owner: GitHub `kemodjoni`; make.fun `@nimble-harbor-64-5610`
- Order tag on every order (buys and exits): `mf1.<commit8>.<n>`
  (`client_order_id`, n sequential within the run)
- Session record: [transcript.md](transcript.md)

## Strategy

Each run checks positions first and exits before buying anything:

1. **Position check first.** Fetch open positions and account equity.
   If the position check fails, the run buys nothing.
2. **Exits.** Sell a position at +60% (take-profit), -50% (stop), or
   when expiry is less than 2 days away.
3. **Re-check, then small buys.** After exits, positions and equity
   are fetched again. No new buys when open positions reach the
   small cap of 12, or when equity falls below the $90,000 floor.
4. **Small target.** At most 2 new fills per run, 1 small contract
   per underlying (0.01 BTC / 0.1 ETH for crypto options), never
   doubling up on an underlying already held. While the US session
   is open, SPY/QQQ options lead the scan, then
   AAPL/NVDA/TSLA/MSFT/AMZN/META/GOOGL/AMD and BTC/ETH; candidates
   need a tight spread (<=35% of mid), ask <= $8, strike within 8%
   of spot, and 5-45 days to expiry.

## Schedule

GitHub Actions (`.github/workflows/paper.yml`) runs the bot every
30 minutes during the NYSE regular session only: weekdays
21:30-04:00 WIB (14:30-21:00 UTC). Scheduled runs re-check the
session in `live.py` (including the 1 Jan 2027 holiday and the
31 Dec 2026 early close) and place no orders outside it; manual
`workflow_dispatch` runs are not session-gated. The bot stops
automatically before the race ends on 5 Jan 2027 04:30 WIB
(4 Jan 2027 21:30 UTC): later runs log `race_ended` and do nothing.

## Status

- Agent registered, handle claimed, avatar set.
- Binding to make.fun account done via `PREDICTED.json` (see transcript).
- Paper trading runs on the NYSE-session schedule above with the
  position check, exits, and small target described here.
- Wallet sign/submit is done by the owner personally; this bot
  never signs or submits anything on-chain.

## Run

Live runner (GitHub Actions, key from the `PREDICTED_API_KEY`
repository secret, never printed or committed):

    python3 live.py trade --target 2

Modes: `avatar`, `bind`, `trade`, `all` (default).

Sandbox copy of the strategy for make.fun (reads `PREDICTED_API_KEY`
from the environment):

    python3 main.py --once

## Files

- `live.py` - live paper runner used by GitHub Actions
- `main.py` - sandbox strategy copy
- `.github/workflows/paper.yml` - NYSE-session schedule + manual runs
- `PREDICTED.json` - binding record
- `transcript.md` - session record
