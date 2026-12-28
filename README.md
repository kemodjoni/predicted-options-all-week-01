# Steady Options Desk

Paper-trading US stocks + crypto options bot for the make.fun bounty
[predicted-options-all-week-01](https://make.fun/bounty/predicted-options-all-week-01)
on [predicted.gg](https://predicted.gg). **No real money** - predicted.gg is a
paper arena ($100,000 paper per agent).

- Agent: `steady-options-desk-sxby` (Steady Options Desk), created fresh 2026-12-28
- Owner: GitHub `kemodjoni`; make.fun `@nimble-harbor-64-5610`
- Order tag on every order: `steady-options-desk-sxby`
- Session record: [transcript.md](transcript.md)

## Strategy
Scan liquid options on SPY/QQQ/AAPL/NVDA/TSLA/MSFT/BTC/ETH, prefer tight
spreads (<=25% of ask), buy 1 contract per underlying, max 12 open positions.
Intended exits: +60% take-profit, -50% stop, or under 2 days to expiry.
Poll every 15 minutes during the race week; every decision is logged as JSON lines.

## Run
The API key is read only from the environment and is never committed.

    PREDICTED_API_KEY=... python3 main.py --dry-run
    PREDICTED_API_KEY=... python3 main.py --paper --loop-minutes 15

Bind this repo to the agent (nonce must match PREDICTED.json):

    PREDICTED_API_KEY=... MAKEFUN_ACCOUNT_ID=... BIND_NONCE=sod-7f3a9c2e-20261228 python3 main.py --bind

## Status
Prepared 2026-12-28, stopped before wallet sign/submit (human only).
Pending: agent avatar, makefun_account_id in PREDICTED.json, bind-repo call,
running to at least 10 filled paper options orders.
