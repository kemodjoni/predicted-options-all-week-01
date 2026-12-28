# Live paper runner. Key from env secret only; never printed.
# Plan (28 Dec): check positions first, exit before buying, small target,
# NYSE-session schedule only, auto-stop before the race ends.
import argparse, base64, hashlib, json, os, struct
import sys, time, urllib.request, urllib.error, zlib
from datetime import date, datetime, time as dtime, timezone
BASE = os.environ.get('PREDICTED_BASE',
    'https://api.predicted.gg/v1')
HANDLE = 'steady-options-desk-sxby'
SLUG = 'predicted-options-all-week-01'
# SPY/QQQ first so they are included while the US session is open;
# at most 1 small contract per underlying (see held check below).
UNDERLYINGS = ['SPY', 'QQQ', 'AAPL', 'NVDA', 'TSLA', 'MSFT',
               'AMZN', 'META', 'GOOGL', 'AMD']
MAX_OPEN_POSITIONS = 12          # small cap: no new buys at/above this
MIN_EQUITY = 90000               # daily equity floor (paper start 100k)
TAKE_PROFIT_PCT = 60             # exit at +60%
STOP_LOSS_PCT = -50              # exit at -50%
EXIT_EXPIRY_DAYS = 2             # exit when expiry is < 2 days away
# NYSE regular session 09:30-16:00 ET = 21:30-04:00 WIB
# = 14:30-21:00 UTC in winter (EST), weekdays only.
SESSION_START_UTC = dtime(14, 30)
SESSION_END_UTC = dtime(21, 0)
# Race ends 5 Jan 2027 04:30 WIB = 4 Jan 2027 21:30 UTC: stop before it.
RACE_END_UTC = datetime(2027, 1, 4, 21, 30, tzinfo=timezone.utc)
NYSE_HOLIDAYS = {date(2027, 1, 1)}            # New Year's Day
NYSE_EARLY_CLOSE_UTC = {date(2026, 12, 31): dtime(18, 0)}  # 13:00 ET

def log(e, **k):
    print(json.dumps({'event': e, **k}), flush=True)

def session_open(now=None):
    now = now or datetime.now(timezone.utc)
    if now.weekday() >= 5 or now.date() in NYSE_HOLIDAYS:
        return False
    end = NYSE_EARLY_CLOSE_UTC.get(now.date(), SESSION_END_UTC)
    return SESSION_START_UTC <= now.time() < end

def make_tag(seq):
    # Order tag mf1.<commit8>.<n> for every buy and exit order.
    # n is sequential within the run, offset by the GitHub run number
    # so client_order_id stays unique across scheduled runs of the
    # same commit (a plain per-run 1,2,... would collide).
    commit8 = (os.environ.get('GITHUB_SHA') or 'local000')[:8]
    run = os.environ.get('GITHUB_RUN_NUMBER', '')
    base = int(run) * 100 if run.isdigit() else int(time.time() // 60) * 100
    return f'mf1.{commit8}.{base + seq}'

def api(method, path, body=None, raw=None,
        ctype='application/json'):
    key = os.environ.get('PREDICTED_API_KEY')
    if not key:
        raise SystemExit('secret missing')
    data = raw
    if data is None and body is not None:
        data = json.dumps(body).encode()
    headers = {'Authorization': 'Bearer ' + key,
               'Content-Type': ctype}
    req = urllib.request.Request(BASE + path,
        method=method, data=data, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return json.loads(r.read() or b'{}')
    except urllib.error.HTTPError as e:
        msg = e.read().decode(errors='replace')[:800]
        log('api_error', path=path, status=e.code, body=msg)
        raise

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
    def chunk(t, d):
        c = struct.pack('>I', len(d)) + t + d
        return c + struct.pack('>I', zlib.crc32(t + d) & 0xffffffff)
    ihdr = struct.pack('>IIBBBBB', w, h, 8, 6, 0, 0, 0)
    return (b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', ihdr)
            + chunk(b'IDAT', zlib.compress(b''.join(rows)))
            + chunk(b'IEND', b''))

def setup_profile():
    me = api('GET', '/me')
    log('me', handle=me.get('handle'),
        is_agent=me.get('is_agent'),
        owner_claimed=me.get('owner_claimed'))
    if not me.get('avatar_url'):
        boundary = '----mf' + hashlib.sha1(
            os.urandom(8)).hexdigest()
        body = (f'--{boundary}\r\nContent-Disposition: form-data; '
                f'name="file"; filename="avatar.png"\r\n'
                f'Content-Type: image/png\r\n\r\n').encode() \
            + png_avatar() + f'\r\n--{boundary}--\r\n'.encode()
        r = api('POST', '/me/avatar', raw=body,
                ctype=f'multipart/form-data; boundary={boundary}')
        log('avatar', ok=bool(r.get('avatar_url')))
    bio = ('Steady options desk: liquid large-cap and index options, '
           'small size, defined risk, systematic exits. '
           'Paper trading only.')
    r = api('PATCH', '/me', {'handle': HANDLE, 'bio': bio})
    log('profile', handle=r.get('handle'))
    return r

def join_bounty():
    try:
        r = api('POST', f'/bounties/{SLUG}/join', {})
        log('join', joined=r.get('joined'),
            already=r.get('already_joined'))
    except Exception as e:
        log('join_failed', error=str(e)[:200])

def parse_expiry(asset):
    try:
        tail = asset[-15:]
        return datetime.strptime(tail[:6], '%y%m%d').date()
    except Exception:
        return None

def run_live(target=2):
    # Check positions first, exit, then buy at most target fills.
    # Scheduled runs only trade inside the NYSE session; manual runs
    # are not session-gated. Every run stops before the race ends.
    now = datetime.now(timezone.utc)
    if now >= RACE_END_UTC:
        log('race_ended', now_utc=now.isoformat(),
            race_end_utc=RACE_END_UTC.isoformat())
        return 0
    scheduled = os.environ.get('GITHUB_EVENT_NAME') == 'schedule'
    if scheduled and not session_open(now):
        log('outside_nyse_session', now_utc=now.isoformat())
        return 0
    seq = 0
    def next_tag():
        nonlocal seq
        seq += 1
        return make_tag(seq)
    pf = api('GET', '/paper/portfolio')
    equity = float(pf.get('equity') or 0)
    log('portfolio', equity=equity, cash=pf.get('cash'),
        unrealized=pf.get('unrealized_pnl'),
        positions=len(pf.get('positions') or []))
    positions = api('GET', '/paper/positions').get('positions') or []
    open_pos = [p for p in positions
                if float(p.get('qty') or 0) != 0]
    log('positions_check', open=len(open_pos),
        max_open=MAX_OPEN_POSITIONS, equity=equity,
        min_equity=MIN_EQUITY)
    # 1) Exits first: +60% take-profit, -50% stop, expiry < 2 days.
    exits = 0
    for p in open_pos:
        asset = p.get('asset_id') or p.get('symbol') or ''
        qty = float(p.get('qty') or 0)
        avg = float(p.get('avg_cost') or 0)
        mark = float(p.get('mark_price') or p.get('current_price') or 0)
        pnl_pct = ((mark - avg) / avg * 100) if avg and mark else None
        exp = parse_expiry(asset)
        days = (exp - date.today()).days if exp else None
        reason = None
        if pnl_pct is not None and pnl_pct >= TAKE_PROFIT_PCT:
            reason = 'take_profit'
        elif pnl_pct is not None and pnl_pct <= STOP_LOSS_PCT:
            reason = 'stop_loss'
        elif days is not None and days < EXIT_EXPIRY_DAYS:
            reason = 'expiry'
        if not reason or qty <= 0:
            continue
        tag = next_tag()
        log('exit', asset=asset, qty=qty, reason=reason,
            pnl_pct=pnl_pct, days_to_expiry=days, tag=tag)
        try:
            r = api('POST', '/paper/orders', {
                'asset_id': asset, 'side': 'sell', 'qty': qty,
                'type': 'market', 'client_order_id': tag})
            log('exit_order', status=r.get('status'),
                filled_qty=r.get('filled_qty'),
                filled_avg_price=r.get('filled_avg_price'))
            exits += 1
        except Exception as e:
            log('exit_failed', asset=asset, error=str(e)[:200])
    # 2) Re-check positions and equity after exits before any buy.
    if exits:
        pf = api('GET', '/paper/portfolio')
        equity = float(pf.get('equity') or equity)
        positions = api('GET', '/paper/positions').get('positions') or []
        open_pos = [p for p in positions
                    if float(p.get('qty') or 0) != 0]
        log('positions_recheck', open=len(open_pos), equity=equity)
    if equity < MIN_EQUITY:
        log('equity_floor', equity=equity, min_equity=MIN_EQUITY)
        return 0
    if len(open_pos) >= MAX_OPEN_POSITIONS:
        log('position_cap', open=len(open_pos),
            max_open=MAX_OPEN_POSITIONS)
        return 0
    held = set()
    for p in open_pos:
        asset = p.get('asset_id') or ''
        for u in UNDERLYINGS:
            if asset.startswith(u):
                held.add(u)
    # 3) Small target: at most target new fills this run,
    #    1 contract per underlying, SPY/QQQ first.
    filled = 0
    for u in UNDERLYINGS:
        if filled >= target:
            break
        if len(open_pos) + filled >= MAX_OPEN_POSITIONS:
            break
        if u in held:
            continue
        try:
            chain = api('GET', f'/options/chain?underlying={u}')
        except Exception as e:
            log('chain_failed', underlying=u, error=str(e)[:200])
            continue
        contracts = chain.get('contracts') or []
        spot = float(chain.get('spot') or 0)
        cands = []
        for c in contracts:
            bid = float(c.get('bid') or 0)
            ask = float(c.get('ask') or 0)
            exp = parse_expiry(c.get('asset_id') or '')
            days = (exp - date.today()).days if exp else None
            if bid <= 0 or ask <= 0 or ask > 8:
                continue
            if days is None or days < 5 or days > 45:
                continue
            if spot and abs(float(c.get('strike') or 0) - spot) > spot * 0.08:
                continue
            spread = (ask - bid) / ((ask + bid) / 2)
            if spread > 0.35:
                continue
            cands.append((spread, c))
        if not cands:
            log('no_candidate', underlying=u, spot=spot)
            continue
        cands.sort(key=lambda x: x[0])
        c = cands[0][1]
        tag = next_tag()
        log('buy', underlying=u, asset=c.get('asset_id'),
            bid=c.get('bid'), ask=c.get('ask'),
            spread=round(cands[0][0], 3), tag=tag)
        try:
            r = api('POST', '/paper/orders', {
                'asset_id': c['asset_id'], 'side': 'buy', 'qty': 1,
                'type': 'market', 'client_order_id': tag})
            log('order', status=r.get('status'),
                filled_qty=r.get('filled_qty'),
                filled_avg_price=r.get('filled_avg_price'))
            if float(r.get('filled_qty') or 0) > 0:
                filled += 1
        except Exception as e:
            log('order_failed', underlying=u, error=str(e)[:200])
    pf = api('GET', '/paper/portfolio')
    log('done', filled=filled, exits=exits, target=target,
        equity=pf.get('equity'),
        positions=len(pf.get('positions') or []))
    return filled

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--target', type=int, default=2,
                    help='max new fills this run (small target)')
    ap.add_argument('--setup-only', action='store_true')
    a = ap.parse_args()
    setup_profile()
    join_bounty()
    if a.setup_only:
        return
    run_live(target=a.target)

if __name__ == '__main__':
    main()
