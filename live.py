"""Live paper runner (GitHub Actions). Key from env secret only.

Plan agreed 28 Dec: check positions first and exit before buying,
small target (2 fills/run), scheduled runs only inside the NYSE
session (21:30-04:00 WIB weekdays), auto-stop before the race
ends 5 Jan 2027 04:30 WIB. Wallet sign/submit stays with Marco;
this bot never signs or submits anything on-chain.
"""
import argparse, base64, hashlib, json, os, struct
import sys, time, urllib.request, urllib.error, zlib
from datetime import date, datetime, time as dtime, timezone

BASE = "https://api.predicted.gg/v1"
HANDLE = "steady-options-desk-sxby"
MAX_OPEN_POSITIONS = 12       # small cap: no new buys at/above this
MIN_EQUITY = 90000            # equity floor: no new buys below this
TAKE_PROFIT_PCT = 60          # exit at +60%
STOP_LOSS_PCT = -50           # exit at -50%
EXIT_EXPIRY_DAYS = 2          # exit when expiry is < 2 days away
# NYSE regular session 09:30-16:00 ET = 21:30-04:00 WIB
# = 14:30-21:00 UTC in winter (EST), weekdays only.
SESSION_START_UTC = dtime(14, 30)
SESSION_END_UTC = dtime(21, 0)
# Race ends 5 Jan 2027 04:30 WIB = 4 Jan 2027 21:30 UTC.
RACE_END_UTC = datetime(2027, 1, 4, 21, 30, tzinfo=timezone.utc)
NYSE_HOLIDAYS = {date(2027, 1, 1)}             # New Year's Day
NYSE_EARLY_CLOSE_UTC = {date(2026, 12, 31): dtime(18, 0)}  # 13:00 ET
# SPY/QQQ first while the US session is open; crypto options trade
# around the clock, so they lead manual runs outside the session.
EQUITY_UNDERLYINGS = ["SPY", "QQQ", "AAPL", "NVDA", "TSLA", "MSFT",
                      "AMZN", "META", "GOOGL", "AMD"]
CRYPTO_UNDERLYINGS = ["BTC-USD", "ETH-USD"]


def log(event, **kw):
    print(json.dumps({"event": event, **kw}), flush=True)


def session_open(now=None):
    """True only inside the NYSE regular session (UTC clock)."""
    now = now or datetime.now(timezone.utc)
    if now.weekday() >= 5 or now.date() in NYSE_HOLIDAYS:
        return False
    end = NYSE_EARLY_CLOSE_UTC.get(now.date(), SESSION_END_UTC)
    return SESSION_START_UTC <= now.time() < end


def req(method, path, body=None):
    key = os.environ.get("PREDICTED_API_KEY")
    if not key:
        raise SystemExit("PREDICTED_API_KEY secret missing")
    data = json.dumps(body).encode() if body is not None else None
    r = urllib.request.Request(
        BASE + path, method=method, data=data,
        headers={"Authorization": "Bearer " + key,
                 "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(r, timeout=60) as resp:
            return resp.status, json.loads(resp.read() or b"{}")
    except urllib.error.HTTPError as e:
        try:
            payload = json.loads(e.read() or b"{}")
        except Exception:
            payload = {}
        return e.code, payload


def png_avatar():
    w = h = 256
    rows = []
    for y in range(h):
        row = bytearray([0])
        for x in range(w):
            line = 200 - x * 140 // w
            if abs(y - line) < 10:
                row += bytes([37, 99, 235, 255])
            elif y > line:
                row += bytes([219, 234, 254, 255])
            else:
                row += bytes([15, 23, 42, 255])
        rows.append(bytes(row))

    def chunk(tag, data):
        body = tag + data
        return (struct.pack(">I", len(data)) + body
                + struct.pack(">I", zlib.crc32(body) & 0xFFFFFFFF))

    ihdr = struct.pack(">IIBBBBB", w, h, 8, 6, 0, 0, 0)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr)
            + chunk(b"IDAT", zlib.compress(b"".join(rows)))
            + chunk(b"IEND", b""))


def do_avatar():
    b64 = base64.b64encode(png_avatar()).decode()
    status, out = req("PUT", f"/agents/{HANDLE}/avatar",
                      {"image_base64": b64, "mime_type": "image/png"})
    log("avatar", status=status, ok=out.get("ok"),
        avatar_url=out.get("avatar_url"))


def do_bind():
    nonce = "mf1:" + hashlib.sha256(
        (HANDLE + str(time.time())).encode()).hexdigest()[:32]
    status, out = req("POST", f"/agents/{HANDLE}/bind",
                      {"makefun_account_id":
                       os.environ.get("MAKEFUN_ACCOUNT_ID", ""),
                       "nonce": nonce})
    log("bind", status=status, keys=sorted(out.keys()))
    with open("PREDICTED.json", "w") as f:
        json.dump(out, f, indent=2)
        f.write("\n")


def tag(n):
    """Order tag mf1.<commit8>.<n>; n sequential within the run,
    used for every buy and exit order."""
    sha = (os.environ.get("GITHUB_SHA") or "local000")[:8]
    return f"mf1.{sha}.{n}"

def _num(d, *keys):
    for k in keys:
        if d.get(k) is not None:
            try:
                return float(d[k])
            except (TypeError, ValueError):
                pass
    return None


def fetch_positions():
    """Open positions as a list, or None if the check failed."""
    status, pos = req("GET", "/positions")
    if status != 200:
        log("positions_check_failed", status=status)
        return None
    rows = pos if isinstance(pos, list) else pos.get("positions") or []
    open_rows = []
    for p in rows:
        if not isinstance(p, dict):
            continue
        qty = _num(p, "qty", "quantity", "position_qty")
        if qty is None or qty != 0:
            open_rows.append(p)
    return open_rows


def fetch_equity():
    status, acct = req("GET", "/account")
    if status != 200 or not isinstance(acct, dict):
        log("account_check_failed", status=status)
        return None
    equity = _num(acct, "equity", "portfolio_value", "balance")
    log("account", equity=equity, cash=acct.get("cash"),
        buying_power=acct.get("buying_power"))
    return equity


def parse_expiry(symbol):
    # OCC-style: ROOT + YYMMDD + C/P + strike*1000 (8 digits)
    try:
        return datetime.strptime(symbol[-15:-9], "%y%m%d").date()
    except Exception:
        return None


def exit_reason(p):
    symbol = str(p.get("symbol") or "")
    pnl_pct = _num(p, "unrealized_plpc", "unrealized_pnl_pct")
    if pnl_pct is not None and abs(pnl_pct) <= 5:
        pnl_pct *= 100  # fraction (0.6) rather than percent (60)
    if pnl_pct is None:
        avg = _num(p, "avg_entry_price", "avg_cost", "average_cost")
        mark = _num(p, "current_price", "mark_price", "market_price")
        if avg and mark:
            pnl_pct = (mark - avg) / avg * 100
    exp = parse_expiry(symbol)
    days = (exp - date.today()).days if exp else None
    if pnl_pct is not None and pnl_pct >= TAKE_PROFIT_PCT:
        return "take_profit", pnl_pct, days
    if pnl_pct is not None and pnl_pct <= STOP_LOSS_PCT:
        return "stop_loss", pnl_pct, days
    if days is not None and days < EXIT_EXPIRY_DAYS:
        return "expiry", pnl_pct, days
    return None, pnl_pct, days

def do_trade(target=2):
    now = datetime.now(timezone.utc)
    if now >= RACE_END_UTC:
        log("race_ended", now_utc=now.isoformat(),
            race_end_utc=RACE_END_UTC.isoformat())
        return
    scheduled = os.environ.get("GITHUB_EVENT_NAME") == "schedule"
    in_session = session_open(now)
    if scheduled and not in_session:
        log("outside_nyse_session", now_utc=now.isoformat())
        return
    seq = 0

    def next_tag():
        nonlocal seq
        seq += 1
        return tag(seq)

    # 1) Check positions first. If the check fails, buy nothing.
    positions = fetch_positions()
    if positions is None:
        log("skip_buys", reason="positions_check_failed")
        return
    equity = fetch_equity()
    log("positions_check", open=len(positions),
        max_open=MAX_OPEN_POSITIONS, equity=equity,
        min_equity=MIN_EQUITY, in_nyse_session=in_session)
    # 2) Exits before any buy: +60% / -50% / expiry < 2 days.
    exits = 0
    for p in positions:
        symbol = str(p.get("symbol") or "")
        qty = _num(p, "qty", "quantity", "position_qty")
        reason, pnl_pct, days = exit_reason(p)
        if not reason or not symbol or not qty or qty <= 0:
            continue
        order_tag = next_tag()
        log("exit", symbol=symbol, qty=qty, reason=reason,
            pnl_pct=pnl_pct, days_to_expiry=days, tag=order_tag)
        status, out = req("POST", "/orders", {
            "symbol": symbol, "asset_class": "option",
            "side": "sell", "qty": qty, "type": "market",
            "time_in_force": "day", "client_order_id": order_tag})
        log("exit_order", status=status, order_status=out.get("status"),
            error=out.get("error"), message=out.get("message"))
        if status in (200, 201):
            exits += 1
    # 3) Re-check positions and equity after exits before buying.
    if exits:
        positions = fetch_positions()
        if positions is None:
            log("skip_buys", reason="positions_recheck_failed")
            return
        equity = fetch_equity()
        log("positions_recheck", open=len(positions), equity=equity)
    if equity is not None and equity < MIN_EQUITY:
        log("skip_buys", reason="equity_floor", equity=equity,
            min_equity=MIN_EQUITY)
        return
    if len(positions) >= MAX_OPEN_POSITIONS:
        log("skip_buys", reason="position_cap", open=len(positions),
            max_open=MAX_OPEN_POSITIONS)
        return
    held = set()
    for p in positions:
        symbol = str(p.get("symbol") or "")
        for u in EQUITY_UNDERLYINGS + ["BTC", "ETH"]:
            if symbol.startswith(u):
                held.add(u)
    # 4) Small target: at most `target` fills, 1 small contract per
    #    underlying; SPY/QQQ lead while the US session is open.
    underlyings = (EQUITY_UNDERLYINGS + CRYPTO_UNDERLYINGS
                   if in_session
                   else CRYPTO_UNDERLYINGS + EQUITY_UNDERLYINGS)
    filled = 0
    for underlying in underlyings:
        if filled >= target:
            break
        if len(positions) + filled >= MAX_OPEN_POSITIONS:
            break
        root = underlying.split("-")[0]
        if root in held:
            continue
        status, out = req(
            "GET", f"/instruments?underlying={underlying}"
                   "&asset_class=option&limit=200")
        instruments = out.get("instruments") or []
        spot = out.get("spot")
        log("chain", underlying=underlying, status=status,
            spot=spot, instruments=len(instruments),
            keys=sorted(out.keys()))
        if status != 200 or not instruments or not spot:
            continue
        spot = float(spot)
        cands = []
        for ins in instruments:
            bid, ask = ins.get("bid"), ins.get("ask")
            if not bid or not ask or float(ask) > 8:
                continue
            strike = float(ins.get("strike") or 0)
            if abs(strike - spot) > spot * 0.08:
                continue
            exp = parse_expiry(str(ins.get("symbol") or ""))
            days = (exp - date.today()).days if exp else None
            if days is None or days < 5 or days > 45:
                continue
            mid = (float(bid) + float(ask)) / 2
            spread = (float(ask) - float(bid)) / mid if mid else 9
            if spread <= 0.35:
                cands.append((spread, ins))
        if not cands:
            log("no_candidate", underlying=underlying)
            continue
        cands.sort(key=lambda x: x[0])
        ins = cands[0][1]
        qty = 0.01 if underlying == "BTC-USD" else \
            0.1 if underlying == "ETH-USD" else 1
        order_tag = next_tag()
        log("buy", underlying=underlying, symbol=ins.get("symbol"),
            qty=qty, bid=ins.get("bid"), ask=ins.get("ask"),
            spread=round(cands[0][0], 3), tag=order_tag)
        status, out = req("POST", "/orders", {
            "symbol": ins["symbol"], "asset_class": "option",
            "side": "buy", "qty": qty, "type": "market",
            "time_in_force": "day", "client_order_id": order_tag})
        log("order", status=status, order_status=out.get("status"),
            filled_qty=out.get("filled_qty"),
            error=out.get("error"), message=out.get("message"))
        if status in (200, 201) and out.get("status") in (
                "filled", "partially_filled", "accepted", "new"):
            filled += 1
            held.add(root)
    log("done", filled=filled, exits=exits, target=target)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("mode", nargs="?", default="all",
                    choices=["avatar", "bind", "trade", "all"])
    ap.add_argument("--target", type=int, default=2,
                    help="max new fills this run (small target)")
    args = ap.parse_args()
    if args.mode in ("avatar", "all"):
        do_avatar()
    if args.mode in ("bind", "all"):
        do_bind()
    if args.mode in ("trade", "all"):
        do_trade(target=args.target)


if __name__ == "__main__":
    main()
