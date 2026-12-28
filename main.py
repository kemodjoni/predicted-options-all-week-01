# Steady Options Desk - entrypoint for make.fun bounty predicted-options-all-week-01.
# Sandbox (no network, no secrets): copy PREDICTED.json to /output/PREDICTED.json.
# Live paper trading lives in live.py and runs on our own infrastructure
# (GitHub Actions) with PREDICTED_API_KEY from a secret; never committed.
# Strategy: liquid tight-spread US-stock + Deribit crypto options, small size
# per contract, every race order tagged client_order_id mf1.<commit8>.<n>.
import os, shutil, sys
def main():
    src = None
    for cand in ('/bot/PREDICTED.json', 'PREDICTED.json', os.path.join(os.path.dirname(os.path.abspath(__file__)), 'PREDICTED.json')):
        if os.path.exists(cand):
            src = cand
            break
    if not src:
        raise SystemExit('PREDICTED.json not found')
    out_dir = '/output' if os.path.isdir('/output') or os.access('/', os.W_OK) else 'output'
    os.makedirs(out_dir, exist_ok=True)
    shutil.copyfile(src, os.path.join(out_dir, 'PREDICTED.json'))
    print('copied', src, '->', os.path.join(out_dir, 'PREDICTED.json'))
if __name__ == '__main__':
    if len(sys.argv) > 1 and sys.argv[1] in ('avatar', 'bind', 'trade', 'all'):
        import live
        sys.argv = [sys.argv[0]] + sys.argv[1:]
        raise SystemExit(__import__('runpy').run_module('live', run_name='__main__'))
    main()
