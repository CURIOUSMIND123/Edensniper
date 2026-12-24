"""Every trade the live rule (alerts/brain.py) would have made from 1 October 2026, written to alerts/flow-tested.json for the
Flow screen's trade list (its "on history" tab: worked out afterwards, not traded). Crude and gold in the world price, $.

    python brain_trades.py
"""
import datetime as dt, json, os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'alerts'))
import brain
import brain_test as B
import brain_swing as W

FIRST = '2026-10-01'
IST = dt.timezone(dt.timedelta(hours=5, minutes=30))
WORDS = {'nifty': ('BUY CALL', 'BUY PUT'), 'sensex': ('BUY CALL', 'BUY PUT')}
KEEP = {'nifty': 1, 'sensex': 1, 'btc': 0, 'crude': 2, 'gold': 1}

def row(n, t, at, out):
    k = KEEP[n]
    d = abs(t['tp'] - t['px'])
    return dict(at=at, out=out, action=WORDS.get(n, ('BUY', 'SELL'))[0 if t['side'] > 0 else 1], px=round(t['px'], k), sl=round(t['px'] - t['side'] * d, k), tp=round(t['tp'], k),
                hit=t['hit'], out_px=round(t['px_out'], k), pts=round(t['pts'], k), pct=round(t['pts'] / t['px'] * 100, 2), best=round(t['best'], k), worst=round(t['worst'], k), why=t['why'])

if __name__ == '__main__':
    out = {}
    for n in ('nifty', 'sensex'):
        days, O, H, L, C = B.load(n)
        sig = B.noise(O, C)
        hm = lambda m: f"{(555 + m) // 60:02d}:{(555 + m) % 60:02d}"
        out[n] = [row(n, t, f"{d} {hm(t['m'])}", f"{d} {hm(t['out'])}") for i, d in enumerate(days) if d >= FIRST
                  for t in brain.day_calls(O[i, 0], C[i - 1, -1], sig[i].tolist(), list(zip(O[i].tolist(), H[i].tolist(), L[i].tolist(), C[i].tolist())))['closed']]
    for n, h in (('btc', 2), ('crude', 1), ('gold', 1)):
        w = lambda t: dt.datetime.fromtimestamp(t + h * 3600, IST).strftime('%Y-%m-%d %H:%M')
        out[n] = [x for x in (row(n, t, w(t['t']), w(t['out'])) for t in brain.ride_calls([tuple(b) for b in W.bars(n, h).tolist()])['closed']) if x['at'] >= FIRST]
    p = os.path.join(os.path.dirname(os.path.abspath(brain.__file__)), 'flow-tested.json')
    json.dump(out, open(p, 'w'), separators=(',', ':'))
    for n, x in out.items():
        print(n, len(x), x[0]['at'], '-', x[-1]['out'], f"won {sum(t['pts'] > 0 for t in x)}, points {sum(t['pts'] for t in x):+,.1f} ({sum(t['pct'] for t in x):+.1f}%)")
