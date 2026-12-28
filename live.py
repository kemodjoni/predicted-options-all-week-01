# Live paper runner, predicted-options-all-week-01. Key from env secret only.
import argparse, base64, hashlib, json, os, struct, sys, time, urllib.request, urllib.error, zlib
BASE = os.environ.get('PREDICTED_BASE', 'https://api.predicted.gg/v1')
HANDLE = 'steady-options-desk-sxby'
SLUG = 'predicted-options-all-week-01'
def log(e, **k):
    print(json.dumps({'event': e, **k}), flush=True)
def api(method, path, body=None, raw=None, ctype='application/json'):
    key = os.environ.get('PREDICTED_API_KEY')
    if not key:
        raise SystemExit('PREDICTED_API_KEY secret missing')
    data = raw if raw is not None else (json.dumps(body).encode() if body is not None else None)
    req = urllib.request.Request(BASE + path, method=method, data=data, headers={'Authorization': 'Bearer ' + key, 'Content-Type': ctype})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return json.loads(r.read() or b'{}')
    except urllib.error.HTTPError as e:
        log('api_error', method=method, path=path, status=e.code, body=e.read().decode(errors='replace')[:800])
        raise
def png_avatar():
    w = h = 256
    rows = []
    for y in range(h):
        row = bytearray([0])
        for x in range(w):
            line = 200 - x * 140 // w
            if abs(y - line) < 10:
                row += bytes([46, 204, 113, 255])
            elif y > line:
                row += bytes([18, 60, 90, 255])
            else:
                row += bytes([10, 25, 47, 255])
        rows.append(bytes(row))
    def chunk(t, d):
        return struct.pack('>I', len(d)) + t + d + struct.pack('>I', zlib.crc32(t + d) & 0xffffffff)
    ihdr = struct.pack('>IIBBBBB', w, h, 8, 6, 0, 0, 0)
    return b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', ihdr) + chunk(b'IDAT', zlib.compress(b''.join(rows))) + chunk(b'IEND', b'')
def do_avatar():
    r = api('PUT', '/agents/' + HANDLE + '/avatar', raw=png_avatar(), ctype='image/png')
    log('avatar', result=r)
def do_bind(makefun_id):
    a = api('GET', '/agents/' + HANDLE)
    a = a.get('agent', a)
    agent_id = str(a.get('agent_id') or a.get('id') or HANDLE)
    digest = hashlib.sha256(('makefun predicted bind v1\n' + SLUG + '\n' + makefun_id + '\n' + agent_id).encode()).digest()
    nonce = 'mf1:' + base64.b32encode(digest).decode().lower().rstrip('=')[:40]
    log('bind_nonce', nonce=nonce, agent_id=agent_id)
    order = {'symbol': 'BTC-USD', 'asset_class': 'crypto', 'side': 'buy', 'qty': '0.0001', 'type': 'limit', 'limit_price': '1', 'time_in_force': 'gtc', 'client_order_id': nonce}
    resp = api('POST', '/orders', order)
    log('bind_order_response', response=resp)
    out = {'handle': HANDLE, 'order': resp.get('order', resp), 'receipt': resp.get('receipt', {})}
    with open('PREDICTED.json', 'w') as f:
        json.dump(out, f, indent=2)
def find_price(obj, names):
    if isinstance(obj, dict):
        for n in names:
            if obj.get(n) is not None:
                return obj.get(n)
        for v in obj.values():
            r = find_price(v, names)
            if r is not None:
                return r
    if isinstance(obj, list):
        for v in obj:
            r = find_price(v, names)
            if r is not None:
                return r
    return None
def instruments(underlying):
    d = api('GET', '/instruments?underlying=' + underlying + '&asset_class=option&limit=500')
    items = d.get('items', []) if isinstance(d, dict) else d
    items = [i for i in items if str(i.get('expiration', '9999')) >= '2026-12-30']
    items.sort(key=lambda i: (str(i.get('expiration')), float(i.get('strike') or 0)))
    for i in items[:15]:
        try:
            time.sleep(2); q = api('GET', '/markets/' + str(i.get('symbol')))
        except Exception:
            continue
        i['bid'] = find_price(q, ['bid', 'bid_price', 'best_bid'])
        i['ask'] = find_price(q, ['ask', 'ask_price', 'best_ask'])
        if i.get('bid') is None and items.index(i) == 0:
            log('quote_sample', underlying=underlying, quote=q)
    log('instruments', underlying=underlying, count=len(items), quoted=sum(1 for i in items if i.get('ask')), sample=items[:2])
    return items
def num(v):
    try:
        return float(v)
    except Exception:
        return None
def candidates():
    scored = []
    for und in ['BTC-USD', 'ETH-USD', 'BTC', 'ETH', 'SPY', 'QQQ', 'AAPL', 'NVDA', 'MSFT', 'TSLA']:
        try:
            pool = instruments(und)
        except Exception:
            continue
        for i in pool:
            sym = i.get('symbol')
            bid, ask = num(i.get('bid')), num(i.get('ask'))
            if not sym or (ask is not None and (ask <= 0 or bid is Non
                continue
            mid = (bid + ask) / 2 if ask else 1
            if ask and (mid <= 0 or (ask - bid) > 0.25 * mid):
                continue
            scored.append((((ask - bid) / mid) if ask else abs(float(i.get('strike') or 0) - (90000 if und.startswith('BTC') else 3000)), und, sym, bid, ask))
    scored.sort(key=lambda x: x[0])
    log('candidates', count=len(scored), top=scored[:5])
    return scored
def do_trade(target):
    commit8 = os.environ.get('GITHUB_SHA', 'localdev')[:8]
    log('account', account=api('GET', '/account'))
    fills, n, used = 0, 0, set()
    for spread, und, sym, bid, ask in candidates():
        if fills >= target:
            break
        if sym in used:
            continue
        used.add(sym)
        qty = '0.01' if und.startswith('BTC') else ('0.1' if und.startswith('ETH') else '1')
        n += 1
        order = {'symbol': sym, 'asset_class': 'option', 'side': 'buy', 'qty': qty, 'type': 'market', 'time_in_force': 'day', 'client_order_id': 'mf1.' + commit8 + '.' + str(n)}
        log('order_intent', order=order, bid=bid, ask=ask)
        try:
            resp = api('POST', '/orders', order)
        except Exception:
            continue
        log('order_response', response=resp)
        if 'fill' in json.dumps(resp).lower():
            fills += 1
        time.sleep(1)
    log('trade_done', fills_observed=fills, orders_sent=n)
    log('positions', positions=api('GET', '/positions'))
if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('mode', choices=['avatar', 'bind', 'trade', 'all'])
    ap.add_argument('--makefun-id', default=os.environ.get('MAKEFUN_ACCOUNT_ID', 'nimble-harbor-64-5610'))
    ap.add_argument('--target', type=int, default=10)
    a = ap.parse_args()
    if a.mode in ('avatar', 'all'):
        do_avatar()
    if a.mode in ('bind', 'all'):
        do_bind(a.makefun_id)
    if a.mode in ('trade', 'all'):
        do_trade(a.target)
