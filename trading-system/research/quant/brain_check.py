"""The live brain (alerts/brain.py, the same code the server runs) on history. Nifty / Sensex: January 2022 - 22 December
2026, its settings picked on 2022-2024 (brain_test.py, brain_detail.py). Bitcoin 2018-2026, crude and gold from December
2024. Costs: the index 0.02% of price a trade; the 0.65-delta option its measured time cost an hour (Nifty 1.7, Sensex
4.0 points) and 2 / 6 points of spread and charges a trade; Bitcoin 0.10%, crude 0.05%, gold 0.03%.

    python brain_check.py nifty | sensex | btc | crude | gold
"""
import json, os, sys
import numpy as np
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'alerts'))
import brain
import brain_test as B
import brain_swing as W

LOT = {'nifty': 65, 'sensex': 20}
HOUR, FEE = {'nifty': 1.7, 'sensex': 4.0}, {'nifty': 2.0, 'sensex': 6.0}

def line(lab, x, unit='bp', rs=None):
    x = np.array(x)
    if len(x) < 2:
        return print(f"  {lab:10} {len(x)} trades")
    w, l = x[x > 0], x[x <= 0]
    print(f"  {lab:10} {len(x):4} trades, won {100 * len(w) / len(x):3.0f}%, avg win {w.mean():+6.1f} / loss {l.mean():+6.1f} {unit}, total {x.sum():+7.0f} {unit}, "
          f"t {x.mean() / x.std() * len(x) ** .5:+.1f}" + (f", Rs {sum(rs):+,.0f} a lot" if rs is not None else ''))

def index(n):
    days, O, H, L, C = B.load(n)
    rows = [list(zip(O[i].tolist(), H[i].tolist(), L[i].tolist(), C[i].tolist())) for i in range(len(days))]
    sig = B.noise(O, C)
    chk = brain.normal_noise(rows[100:114])                      # the live function gives the same noise as the fast one
    assert max(abs(a - b) for a, b in zip(chk, sig[114])) < 1e-12
    T = []
    for i in range(15, len(days)):
        for t in brain.day_calls(O[i, 0], C[i - 1, -1], sig[i].tolist(), rows[i])['closed']:
            T.append((days[i], t))
    bp = np.array([(t['pts'] / t['px'] - B.COST) * 1e4 for _, t in T])
    rs = np.array([(0.65 * t['pts'] - HOUR[n] * (t['out'] - t['m']) / 60 - FEE[n]) * LOT[n] for _, t in T])
    y = np.array([d[:4] for d, _ in T])
    print(f"{n.upper()}: {len(T) / len(days):.2f} calls a day, held {np.median([t['out'] - t['m'] for _, t in T]):.0f} minutes (median), SL {brain.SL:.2%}")
    line('all', bp, 'bp', rs)
    line('2022-24', bp[y < '2025'], 'bp', rs[y < '2025'])
    line('2025-26', bp[y >= '2025'], 'bp', rs[y >= '2025'])
    for k in sorted(set(y)):
        line(k, bp[y == k], 'bp', rs[y == k])
    eq = np.cumsum(rs)
    print(f"  worst run Rs {(eq - np.maximum.accumulate(np.r_[0, eq])[1:]).min():,.0f} a lot, most losses in a row {max(len(s) for s in ''.join('L' if x <= 0 else 'W' for x in bp).split('W'))}")
    for w in ('SL', 'push over', 'bias turned', '15:15'):
        x = [b for b, (_, t) in zip(bp, T) if t['why'] == w]
        if x:
            print(f"  out by {w:12} {len(x):4}, {np.mean(x):+6.1f} bp each")
    dec = [(d, t) for d, t in T if d >= '2026-12-09']
    print(f"  9-22 December 2026 (what the old Flow traded live): {len(dec)} calls, {sum(t['pts'] for _, t in dec):+.0f} points; "
          + ', '.join(f"{d[5:]} {'BUY' if t['side'] > 0 else 'SELL'} {t['pts']:+.0f}" for d, t in dec))

def swing(n):
    b = W.bars(n, 4 if n == 'btc' else 1)
    T = brain.swing_calls([tuple(x) for x in b.tolist()])['closed']
    old = W.run_votes(b, brain.SPEEDS, 1.0, W.COST[n])
    assert [round(t['pts'], 6) for t in T] == [round(t[1] * (t[4] - t[2]), 6) for t in old]
    x = np.array([(t['pts'] / t['px'] - W.COST[n]) * 100 for t in T])
    y = np.array([str(np.datetime64(int(t['out']), 's'))[:4] for t in T])
    print(f"{n.upper()}: {len(T)} calls, held {np.median([(t['out'] - t['t']) / 86400 for t in T]):.1f} days (median)")
    line('all', x, '%')
    for k in sorted(set(y)):
        line(k, x[y == k], '%')
    eq = np.cumsum(x)
    print(f"  worst run {(eq - np.maximum.accumulate(np.r_[0, eq])[1:]).min():.0f}% of price; worst call {x.min():+.1f}%")

if __name__ == '__main__':
    n = sys.argv[1].lower()
    (index if n in LOT else swing)(n)
