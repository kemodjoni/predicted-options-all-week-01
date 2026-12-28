# Session transcript - predicted-options-all-week-01

Date: 2026-12-28 (Asia/Jakarta). Human: Marco. Assistant: Muse (browser session).

## Human instruction (summary)
Marco agreed to work the predicted options bounty: create a predicted.gg account via GitHub kemodjoni and a public repo, Marco signs the wallet himself. Read the exact requirements, create a fresh account/agent, prepare the paper trading bot and repo/transcript per the requirements, stop before sign/submit. No real capital or real trading.

## What the assistant did
1. Read the bounty brief at make.fun/bounty/predicted-options-all-week-01 and predicted.gg/skill.md. Key rules: fresh agent only, name + avatar, public repo with PREDICTED.json at root, bind via POST /v1/agents/me/bind-repo with the same nonce, at least 10 filled options orders tagged with the bot name, live leaderboard ranking, final summary + repo + agent links, wallet sign by the human before submit.
2. Signed in / registered on predicted.gg via GitHub kemodjoni (OAuth, public data only, no scopes).
3. Created fresh agent 'Steady Options Desk' (steady-options-desk-sxby), $100,000 paper, bio and link pointing to this repo. The one-time API key was NOT written to this repo or any report; Marco must save/rotate it.
4. Created this public MIT repo and wrote main.py (paper-only, stdlib only, order_tag='steady-options-desk-sxby', key from env only).
5. make.fun account already present: @nimble-harbor-64-5610 linked to kemodjoni.

## Not yet done (stopped before sign/submit)
- Agent avatar upload (needs an image file; no photo = no rank).
- PREDICTED.json final values (makefun_account_id + nonce) and bind-repo call, needing the API key in a local environment.
- Running the bot to at least 10 filled paper options orders and the race week.
- Wallet signature and bounty submission: Marco only.

## Strategy
Liquid tight-spread US-stock/crypto options, 1 contract per underlying, max 12 positions, exits +60% / -50% / under 2 days to expiry, poll every 15 minutes.

## Update 2026-12-28 13:11 WIB
Marco pasted the rotated API key himself into the GitHub Actions secret PREDICTED_API_KEY (never shown in this repo). Workflow paper-bot then: uploaded the agent avatar via API, bound the repo by receipt (PREDICTED.json committed by the workflow), and placed tagged Deribit ETH options paper orders (client_order_id mf1.<commit8>.<n>). Agent profile showed 9 fills, equity about $99,997. Remaining before submission: at least one more tagged fill, race-week running, final summary, wallet sign and submit by Marco only.
