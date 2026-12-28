# Live paper runner. Key from env secret only.
import argparse, base64, hashlib, json, os, struct
import sys, time, urllib.request, urllib.error, zlib
BASE = os.environ.get('PREDICTED_BASE',
    'https://api.predicted.gg/v1')
HANDLE = 'steady-options-desk-sxby'
SLUG = 'predicted-options-all-week-01'
def log(e, **k):
    print(json.dumps({'event': e, **k}), flush=True)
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
                row += bytes([46, 204, 113, 255])
            elif y > line:
                row += bytes([18, 60, 90, 255])
            else:
                row += bytes([10, 25, 47, 255])
        rows.append(bytes(row))
    def chunk(t, d):
        crc = zlib.crc32(t + d) & 0xffffffff
        return struct.pack('>I', len(d)) + t + d + \
            struct.pack('>I', crc)
    ihdr = struct.pack('>IIBBBBB', w, h, 8, 6, 0, 0, 0)
    return b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', ihdr) + \
        chunk(b'IDAT', zlib.compress(b''.join(rows))) + \
        chunk(b'IEND', b'')
def do_avatar():
    r = api('PUT', '/agents/' + HANDLE + '/avatar',
            raw=png_avatar(), ctype='image/png')
    log('avatar', result=r)
def do_bind(makefun_id):
    a = api('GET', '/agents/' + HANDLE)
    a = a.get('agent', a)
    agent_id = str(a.get('agent_id') or HANDLE)
    text = 'makefun predicted bind v1\n' + SLUG
    text += '\n' + makefun_id + '\n' + agent_id
    digest = hashlib.sha256(text.encode()).digest()
    nonce = 'mf1:' + base64.b32encode(digest).decode()
    nonce = nonce.lower().rstrip('=')[:44]
    log('bind_nonce', nonce=nonce, agent_id=agent_id)
    order = {'symbol': 'BTC-USD', 'asset_class': 'crypto',
             'side': 'buy', 'qty': '0.0001', 'type': 'limit',
             'limit_price': '1', 'time_in_force': 'gtc',
             'client_order_id': nonce}
    resp = api('POST', '/orders', order)
    log('bind_order_response', response=resp)
    out = {'handle': HANDLE,
           'order': resp.get('order', resp),
           'receipt': resp.get('receipt', {})}
    with open('PREDICTED.json', 'w') as f:
        json.dump(out, f, indent=2)
def instruments(underlying):
    path = '/instruments?underlying=' + underlying
    path += '&asset_class=option&limit=500'
    d = api('GET', path)
    items = d.get('items', []) if isinstance(d, dict) else d
    items = [i for i in items if
             str(i.get('expiration', '9999')) >= '2026-12-30']
    items.sort(key=lambda i: float(i.get('strike') or 0))
    log('instruments', underlying=underlying,
        count=len(items), sample=items[:1])
    return items
def do_trade(target):
    commit8 = os.environ.get('GITHUB_SHA', 'localdev')[:8]
    log('account', account=api('GET', '/account'))
    pool = []
    for und in ['BTC-USD', 'ETH-USD']:
        try:
            pool += [(und, i) for i in instruments(und)]
        except Exception:
            pass
    # Prefer strikes near spot; expiry nearest first.
    def score(pair):
        und, i = pair
        spot = 90000 if und.startswith('BTC') else 3000
        return (str(i.get('expiration')),
                abs(float(i.get('strike') or 0) - spot))
    pool.sort(key=score)
    log('pool', count=len(pool),
        top=[p[1].get('symbol') for p in pool[:5]])
    fills, n, used = 0, 0, set()
    for und, inst in pool:
        if fills >= target or n >= 40:
            break
        sym = inst.get('symbol')
        if not sym or sym in used:
            continue
        used.add(sym)
        qty = '0.01' if und.startswith('BTC') else '0.1'
        n += 1
        order = {'symbol': sym, 'asset_class': 'option',
                 'side': 'buy', 'qty': qty, 'type': 'market',
                 'time_in_force': 'day',
                 'client_order_id':
                     'mf1.' + commit8 + '.' + str(n)}
        log('order_intent', order=order)
        try:
            resp = api('POST', '/orders', order)
        except Exception:
            time.sleep(2)
            continue
        log('order_response', response=resp)
        if 'fill' in json.dumps(resp).lower():
            fills += 1
        time.sleep(2)
    log('trade_done', fills=fills, sent=n)
    log('positions', positions=api('GET', '/positions'))
if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('mode',
        choices=['avatar', 'bind', 'trade', 'all'])
    ap.add_argument('--makefun-id',
        default=os.environ.get('MAKEFUN_ACCOUNT_ID',
                               'nimble-harbor-64-5610'))
    ap.add_argument('--target', type=int, default=10)
    a = ap.parse_args()
    if a.mode in ('avatar', 'all'):
        do_avatar()
    if a.mode in ('bind', 'all'):
        do_bind(a.makefun_id)
    if a.mode in ('trade', 'all'):
        do_trade(a.target)
