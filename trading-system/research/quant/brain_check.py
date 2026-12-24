"""The live brain (alerts/brain.py, the same code the server runs) on history. Nifty / Sensex: January 2022 - 22 December
2026. Bitcoin 2018-2026, crude and gold from December 2024. The rule after the TP was picked in one_trade.py and
one_trade_index.py. Costs: the index 0.02% of price a trade; the 0.65-delta option its measured time cost an hour (Nifty 1.7, Sensex
4.0 points) and 2 / 6 points of spread and charges a trade; Bitcoin 0.10%, crude 0.05%, gold 0.03%.

    python brain_check.py nifty | sensex | btc | crude | gold
"""
import json, os, sys
import numpy as np
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'alerts'))
import brain
import brain_test as B
import brain_swing as W
import one_trade as Q

LOT = {'nifty': 65, 'sensex': 20}
HOUR, FEE = {'nifty': 1.7, 'sensex': 4.0}, {'nifty': 2.0, 'sensex': 6.0}

def line(lab, x, unit='bp', rs=None):
    x = np.array(x)
    if len(x) < 2:
        return print(f"  {lab:10} {len(x)} trades")
    w, l = x[x > 0], x[x <= 0]
    print(f"  {lab:10} {len(x):4} trades, won {100 * len(w) / len(x):3.0f}%, avg win {w.mean():+6.1f} / loss {l.mean():+6.1f} {unit}, total {x.sum():+7.0f} {unit}, "
          f"t {x.mean() / x.std() * len(x) ** .5:+.1f}" + (f", Rs {sum(rs):+,.0f} a lot" if rs is not None else ''))

def ends(T, x, unit):
    print(f"  reached the TP: {100 * np.mean([t['hit'] for t in T]):.0f}%")
    for w in sorted({t['why'] for t in T}):
        v = [b for b, t in zip(x, T) if t['why'] == w]
        print(f"  out by {w:30} {len(v):4}, {np.mean(v):+6.1f} {unit} each")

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
    ends([t for _, t in T], bp, 'bp')
    dec = [(d, t) for d, t in T if d >= '2026-12-09']
    print(f"  9-22 December 2026 (what the old Flow traded live): {len(dec)} calls, {sum(t['pts'] for _, t in dec):+.0f} points; "
          + ', '.join(f"{d[5:]} {'BUY' if t['side'] > 0 else 'SELL'} {t['pts']:+.0f}" for d, t in dec))

def swing(n):
    b = W.bars(n, 2 if n == 'btc' else 1)
    T = brain.ride_calls([tuple(x) for x in b.tolist()])['closed']
    old = Q.run(b, Q.signal(b, 'break', brain.RANGE), brain.ATRS, 1, 'entry', W.atr(b))      # the research code gives the same trades
    k = len(old) - 5                                                # (it starts later: the first trades differ)
    assert [round(t['pts'] / t['px'], 9) for t in T[-k:]] == [round(t[3], 9) for t in old[-k:]]
    x = np.array([(t['pts'] / t['px'] - W.COST[n]) * 100 for t in T])
    y = np.array([str(np.datetime64(int(t['out']), 's'))[:4] for t in T])
    print(f"{n.upper()}: {len(T)} calls, held {np.median([(t['out'] - t['t']) / 86400 for t in T]):.1f} days (median)")
    line('all', x, '%')
    for k in sorted(set(y)):
        line(k, x[y == k], '%')
    ends(T, x, '%')
    print(f"  {len(T) / ((b[-1, 0] - b[0, 0]) / 604800):.1f} calls a week")
    eq = np.cumsum(x)
    print(f"  worst run {(eq - np.maximum.accumulate(np.r_[0, eq])[1:]).min():.0f}% of price; worst call {x.min():+.1f}%")

if __name__ == '__main__':
    n = sys.argv[1].lower()
    (index if n in LOT else swing)(n)
