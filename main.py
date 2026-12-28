# Steady Options Desk - paper-only options bot for predicted.gg
# Bounty predicted-options-all-week-01. No real money.
# API key only from PREDICTED_API_KEY env, never committed.
# Strategy: scan liquid US-stock/crypto options, tight spreads, buy 1 contract
# per underlying (max 12), order_tag='steady-options-desk-sxby' on every order.
# Usage: PREDICTED_API_KEY=... python3 main.py --dry-run | --paper | --bind
import argparse, json, os, sys, time, urllib.request, urllib.error
from datetime import datetime, timezone
BASE = os.environ.get('PREDICTED_BASE', 'https://predicted.gg/v1')
TAG = 'steady-options-desk-sxby'
UNDERLYINGS = ['SPY','QQQ','AAPL','NVDA','TSLA','MSFT','BTC','ETH']
MAX_POSITIONS = 12
def log(event, **kw):
    print(json.dumps({'ts': datetime.now(timezone.utc).isoformat(), 'event': event, **kw}), flush=True)
def api(method, path, body=None):
    key = os.environ.get('PREDICTED_API_KEY')
    if not key:
        raise SystemExit('PREDICTED_API_KEY env required')
    req = urllib.request.Request(BASE+path, method=method, data=json.dumps(body).encode() if body is not None else None, headers={'Authorization':'Bearer '+key,'Content-Type':'application/json'})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return json.loads(r.read() or b'{}')
    except urllib.error.HTTPError as e:
        log('api_error', path=path, status=e.code, body=e.read().decode(errors='replace')[:500])
        raise
def pick(pool, held):
    cands = []
    for i in pool:
        sym = str(i.get('symbol',''))
        und = str(i.get('underlying', sym.split()[0] if sym else '')).upper()
        bid, ask = i.get('bid'), i.get('ask')
        if und not in UNDERLYINGS or und in held or not bid or not ask:
            continue
        spread = (ask-bid)/ask
        if spread <= 0.25:
            cands.append((spread, und, i))
    cands.sort(key=lambda x: x[0])
    seen, out = set(), []
    for spread, und, i in cands:
        if und not in seen:
            seen.add(und); out.append(i)
    return out
def run_once(place):
    log('account', account=api('GET','/account'))
    positions = api('GET','/positions').get('positions',[])
    held = {str(p.get('underlying','')).upper() for p in positions}
    log('positions', count=len(positions), held=sorted(held))
    data = api('GET','/instruments?asset_class=options&limit=500')
    pool = data.get('instruments', data if isinstance(data,list) else [])
    for inst in pick(pool, held):
        if len(positions) >= MAX_POSITIONS:
            break
        order = {'symbol':inst.get('symbol'),'side':'buy','qty':1,'type':'market','order_tag':TAG}
        log('intended_order', order=order, bid=inst.get('bid'), ask=inst.get('ask'))
        if place:
            log('order_result', result=api('POST','/orders',order))
            positions.append(order)
def bind():
    body = {'repo_url':os.environ.get('REPO_URL','https://github.com/kemodjoni/predicted-options-all-week-01'),'makefun_account_id':os.environ['MAKEFUN_ACCOUNT_ID'],'nonce':os.environ['BIND_NONCE']}
    log('bind_result', result=api('POST','/agents/me/bind-repo',body))
if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('--dry-run', action='store_true')
    ap.add_argument('--paper', action='store_true')
    ap.add_argument('--bind', action='store_true')
    ap.add_argument('--loop-minutes', type=int, default=0)
    a = ap.parse_args()
    if a.bind:
        bind(); sys.exit(0)
    while True:
        run_once(place=a.paper and not a.dry_run)
        if not a.loop_minutes:
            break
        time.sleep(a.loop_minutes*60)
