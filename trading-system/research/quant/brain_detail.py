"""The held bias of brain_test.py taken apart: the version picked on 2022-2024 (the best worst-of-both-indices), by
year and side, dearer costs, the size of wins against losses, the same number of trades at random (is it luck?), the
rupees of the 0.65-delta option, and which conditions known at the entry made it better ("the brain": picked on
2022-2024, checked on 2025-2026).

    python brain_detail.py pick          the version both indices agree on
    python brain_detail.py nifty         (or sensex) the details
"""
import itertools, json, os, sys
import numpy as np
import brain_test as B

K, EV, STP, GAP = 1.25, 30, 'twap', True
LOT = {'nifty': 65, 'sensex': 20}
# the option beyond its delta (time value, volatility), option points an hour, and its spread and charges, points a trade:
# measured on the chains recorded 21 October - 8 December 2026
HOUR, FEE = {'nifty': 1.7, 'sensex': 4.0}, {'nifty': 2.0, 'sensex': 6.0}

def rupees(n, t):
    return (0.65 * t[1] * (t[5] - t[3]) - HOUR[n] * (t[4] - t[2]) / 60 - FEE[n]) * LOT[n]

def pick():
    tot = {}
    for n in ('nifty', 'sensex'):
        D = B.load(n)
        sig = B.noise(D[1], D[4])
        for key in itertools.product((0.75, 1.0, 1.25, 1.5), (15, 30), ('twap', 'open', 'turn'), (True, False)):
            T = B.run(*D, sig, key[0], key[1], key[2], gap=key[3])
            tot.setdefault(key, []).append((B.score(D[0], T, '2022', '2025')[0], B.score(D[0], T, '2025', '2027')[0]))
    for k, v in sorted(tot.items(), key=lambda x: -min(a for a, _ in x[1]))[:8]:
        print(f"  k={k[0]} every {k[1]} stop={k[2]} gap={k[3]}: 2022-24 Nifty {v[0][0]:+.0f} Sensex {v[1][0]:+.0f} | 2025-26 {v[0][1]:+.0f} {v[1][1]:+.0f} bp")

def line(lab, x, rs=None):
    x = np.array(x)
    if len(x) < 5:
        return print(f"  {lab:34} {len(x)} trades")
    w, l = x[x > 0], x[x <= 0]
    print(f"  {lab:34} {len(x):4} trades, won {100 * len(w) / len(x):3.0f}%, avg win {w.mean():+5.0f} / loss {l.mean():+5.0f} bp, total {x.sum():+6.0f} bp, "
          f"t {x.mean() / x.std() * len(x) ** .5:+.1f}" + (f", Rs {sum(rs):+,.0f} a lot" if rs is not None else ''))

if __name__ == '__main__':
    n = (sys.argv[1] if len(sys.argv) > 1 else 'nifty').lower()
    if n == 'pick':
        sys.exit(pick())
    D = B.load(n)
    days, O, H, L, C = D
    sig = B.noise(O, C)
    T = B.run(*D, sig, K, EV, STP, gap=GAP)
    bp = np.array([B.net(t) / t[3] * 1e4 for t in T])
    rs = np.array([rupees(n, t) for t in T])
    yr = np.array([days[t[0]][:4] for t in T])
    print(f"{n.upper()} k={K} every {EV} min, stop {STP}: {len(T) / len(days):.2f} trades a day, held {np.median([t[4] - t[2] for t in T]):.0f} minutes (median)")
    line('all', bp, rs)
    for y in sorted(set(yr)):
        line(y, bp[yr == y], rs[yr == y])
    for s, nm in ((1, 'BUY'), (-1, 'SELL')):
        m = np.array([t[1] == s for t in T])
        line(nm + ' 2022-24', bp[m & (yr < '2025')], rs[m & (yr < '2025')])
        line(nm + ' 2025-26', bp[m & (yr >= '2025')], rs[m & (yr >= '2025')])
    for y in ('2022-24', '2025-26'):
        m = (yr < '2025') if y == '2022-24' else (yr >= '2025')
        line(f'costs doubled {y}', bp[m] - B.COST * 1e4)
    eq = np.cumsum(rs)
    print(f"  worst run (option, 1 lot): Rs {(eq - np.maximum.accumulate(np.r_[0, eq])[1:]).min():,.0f}; most losses in a row "
          f"{max(len(s) for s in ''.join('L' if x <= 0 else 'W' for x in bp).split('W'))}; the best 10% of trades made {100 * np.sort(bp)[-len(bp) // 10:].sum() / bp.sum():.0f}% of the money")
    print('  why out: ' + ', '.join(f"{w} {sum(t[8] == w for t in T)} ({np.mean([b for b, t in zip(bp, T) if t[8] == w]):+.0f} bp each)" for w in ('stop', 'turn', '15:15')))
    rng = np.random.default_rng(0)                                 # the same entries' minutes and holding times, a coin for the side
    base = np.array([(t[5] - t[3]) / t[3] * 1e4 for t in T])
    lk = [(base * rng.choice((-1, 1), len(T))).sum() - B.COST * 1e4 * len(T) for _ in range(4000)]
    print(f"  a coin for the side, 4,000 times: {100 * np.mean(np.array(lk) >= bp.sum()):.1f}% did as well")
