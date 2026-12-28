# Live paper runner for predicted.gg bounty predicted-options-all-week-01.
# Key only from PREDICTED_API_KEY env (GitHub Actions secret). No real money.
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
            b = r.read()
            return json.loads(b or b'{}')
    except urllib.error.HTTPError as e:
        msg = e.read().decode(errors='replace')[:800]
        log('api_error', method=method, path=path, status=e.code, body=msg)
        raise
def png_avatar():
    # 256x256 navy square with a rising green polyline band, stdlib PNG.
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
    data = png_avatar()
    try:
        r = api('PUT', '/agents/' + HANDLE + '/avatar', raw=data, ctype='image/png')
    except Exception:
        boundary = '----sodavatar'
        body = ('--' + boundary + '\r\nContent-Disposition: form-data; name="file"; filename="avatar.png"\r\nContent-Type: image/png\r\n\r\n').encode() + data + ('\r\n--' + boundary + '--\r\n').encode()
        r = api('PUT', '/agents/' + HANDLE + '/avatar', raw=body, ctype='multipart/form-data; boundary=' + boundary)
    log('avatar', result=r)
def agent():
    a = api('GET', '/agents/' + HANDLE)
    log('agent', agent=a)
    return a.get('agent', a)
def do_bind(makefun_id):
    a = agent()
    agent_id = str(a.get('agent_id') or a.get('id') or HANDLE)
    digest = hashlib.sha256(('makefun predicted bind v1\n' + SLUG + '\n' + makefun_id + '\n' + agent_id).encode()).digest()
    nonce = 'mf1:' + base64.b32encode(digest).decode().lower().rstrip('=')[:40]
    log('bind_nonce', nonce=nonce, agent_id=agent_id, makefun_account_id=makefun_id)
    order = {'symbol': 'BTC-USD', 'asset_class': 'crypto', 'side': 'buy', 'qty': '0.0001', 'type': 'limit', 'limit_price': '1', 'time_in_force': 'gtc', 'client_order_id': nonce}
    resp = api('POST', '/orders', order)
    log('bind_order_response', response=resp)
    out = {'handle': HANDLE, 'order': resp.get('order', resp), 'receipt': resp.get('receipt', {})}
    with open('PREDICTED.json', 'w') as f:
        json.dump(out, f, indent=2)
    log('predicted_json_written', keys=list(out.keys()))
def instruments(underlying):
    d = api('GET', '/instruments?underlying=' + underlying + '&asset_class=option&limit=500')
    items = d.get('items', d.get('data', d if isinstance(d, list) else []))
    items=[i for i in items if str(i.get('expiration_date','9999'))>='2026-12-30']     items.sort(key=lambda i:(str(i.get('expiration_date')),float(i.get('strike') or 0)))     log('quote_sample', underlying=underlying, quote=api('GET','/instruments/'+str(items[0].get('symbol'))) if items else None)     log('instruments', underlying=underlying, count=len(items), sample=items[:2])items[:2])
    return items
def num(v):
    try:
        return float(v)
    except Exception:
        return None
def candidates():
    pool = []
    for und in ['BTC', 'ETH', 'SPY', 'QQQ', 'AAPL', 'NVDA', 'MSFT', 'TSLA']:
        try:
            pool += [(und, i) for i in instruments(und)]
        except Exception:
            pass
    scored = []
    for und, i in pool:
        sym = i.get('symbol') or i.get('symbol') or i.get('id')
        bid, ask = num(i.get('bid') or i.get('bid_price') or i.get('best_bid')), num(i.get('ask'))
        if not sym or bid is None or ask is None or ask <= 0 or bid < 0:
            continue
        mid = (bid + ask) / 2
        if mid <= 0 or (ask - bid) > 0.10 * mid + 1e-9:
            continue
        scored.append(((ask - bid) / mid, und, sym, bid, ask, i))
    scored.sort(key=lambda x: x[0])
    return scored
def do_trade(target):
    commit8 = os.environ.get('GITHUB_SHA', 'localdev')[:8]
    log('account', account=api('GET', '/account'))
    fills, n, used = 0, 0, set()
    for spread, und, sym, bid, ask, inst in candidates():
        if fills >= target:
            break
        if sym in used:
            continue
        used.add(sym)
        qty = '0.01' if und.startswith('BTC') else ('0.1' if und.startswith('ETH') else '1')
        n += 1
        order = {'symbol': sym, 'asset_class': 'option', 'side': 'buy', 'qty': qty, 'type': 'market', 'time_in_force': 'day', 'client_order_id': 'mf1.' + commit8 + '.' + str(n)}
        log('order_intent', order=order, bid=bid, ask=ask, spread_pct=round(spread * 100, 3))
        try:
            resp = api('POST', '/orders', order)
        except Exception:
            continue
        log('order_response', response=resp)
        status = json.dumps(resp).lower()
        if 'fill' in status:
            fills += 1
        time.sleep(1)
    log('trade_done', fills_observed=fills, orders_sent=n)
    try:
        log('positions', positions=api('GET', '/positions'))
    except Exception:
        pass
    if fills < target:
        log('warning', message='fills below target; check order responses above')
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
