"""One bias, held: does it pay to keep a call until its stop or until the bias turns? (asked on 23 December 2026: "if
there is a sell call keep it until it does SL, if the bias changes to buy then book the last call".)

The bias for Nifty / Sensex: how far price is from the day's open compared with how far it usually is at that minute
(the average of the last 14 days: "the normal noise"). Beyond the noise = somebody is pushing: BUY above, SELL below.
Inside it = nothing. The call is kept until price is back at its stop or the other side breaks (book, and turn).
Stops tried: the day's average price (twap), the open, or only the other side's band. Looked at every 5 / 15 / 30
minutes at the close. Everything is out at 15:15. January 2022 - 22 December 2026.

Chosen on 2022-2024, checked on 2025-2026. Points of the index a trade after costs of 0.02% of the index.

    python brain_test.py nifty        (or sensex)
"""
import itertools, json, os, sys
import numpy as np

CACHE = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '.cache')
COST = 0.0002

def load(n):
    raw = json.load(open(os.path.join(CACHE, 'long', f'{n}_2022.json')))
    raw.update(json.load(open(os.path.join(CACHE, f'{n}_1m.json'))))
    by = {}
    for k, v in raw.items():
        m = int(k[11:13]) * 60 + int(k[14:16]) - 555
        if 0 <= m < 375:
            by.setdefault(k[:10], {})[m] = v
    days = sorted(d for d in by if len(by[d]) >= 300)
    O, H, Lo, C = (np.full((len(days), 375), np.nan) for _ in range(4))
    for i, d in enumerate(days):
        for m, v in by[d].items():
            O[i, m], H[i, m], Lo[i, m], C[i, m] = v[:4]
        last = None
        for m in range(375):                                   # a missing minute keeps the last price
            if np.isnan(C[i, m]):
                p = last if last is not None else O[i][~np.isnan(O[i])][0]
                O[i, m] = H[i, m] = Lo[i, m] = C[i, m] = p
            last = C[i, m]
    return days, O, H, Lo, C

def noise(O, C, n=14):
    mv = np.abs(C / O[:, :1] - 1)
    s = np.full_like(C, np.nan)
    cs = np.cumsum(np.vstack([np.zeros(375), mv]), axis=0)
    s[n:] = (cs[n:-1] - cs[:-n - 1]) / n
    return s

def run(days, O, H, L, C, sig, k=1.0, every=30, stop='twap', first=30, last=315, gap=True, flat=360):
    """[(day index, side, minute in, price in, minute out, price out, best, worst, why)]"""
    out = []
    twap = np.cumsum((H + L + C) / 3, axis=1) / np.arange(1, 376)
    pc = np.r_[np.nan, C[:-1, -1]]
    checks = [m for m in range(every - 1, 375, every)]
    for i in range(15, len(days)):
        o = O[i, 0]
        hi0, lo0 = (max(o, pc[i]), min(o, pc[i])) if gap else (o, o)
        pos = None
        for m in checks:
            if m < first - 1:
                continue
            p = C[i, m]
            up, dn = hi0 * (1 + k * sig[i, m]), lo0 * (1 - k * sig[i, m])
            want = 1 if p > up else -1 if p < dn else 0
            if pos:
                s = pos[0]
                st = twap[i, m] if stop == 'twap' else o if stop == 'open' else None
                why = ('15:15' if m >= flat - 1 else 'turn' if want == -s else 'stop' if st is not None and s * (p - st) < 0 else None)
                if why:
                    a = pos[1]
                    seg_h, seg_l = H[i, a + 1:m + 1].max(), L[i, a + 1:m + 1].min()
                    best = (seg_h - pos[2]) if s > 0 else (pos[2] - seg_l)
                    worst = (seg_l - pos[2]) if s > 0 else (pos[2] - seg_h)
                    out.append((i, s, a, pos[2], m, p, best, worst, why))
                    pos = None
            if pos is None and want and m <= last - 1:
                pos = (want, m, p)
        if pos:
            a, s = pos[1], pos[0]
            p = C[i, 374]
            out.append((i, s, a, pos[2], 374, p, 0, 0, '15:30'))
    return out

def net(t):
    return t[1] * (t[5] - t[3]) - COST * t[3]

def score(days, T, a, b):
    x = [net(t) / t[3] * 1e4 for t in T if a <= days[t[0]] < b]
    return (np.sum(x), len(x), np.mean(np.array(x) > 0) * 100 if x else 0)

if __name__ == '__main__':
    n = (sys.argv[1] if len(sys.argv) > 1 else 'nifty').lower()
    days, O, H, L, C = load(n)
    sig = noise(O, C)
    print(f"{n.upper()} {days[0]} - {days[-1]} ({len(days)} days); basis points of the index after costs (1 bp = {C[-1, -1] / 1e4:.1f} pts)")
    res = []
    for k, ev, stp, gap in itertools.product((0.5, 0.75, 1.0, 1.25, 1.5), (5, 15, 30), ('twap', 'open', 'turn'), (True, False)):
        T = run(days, O, H, L, C, sig, k, ev, stp, gap=gap)
        res.append(((k, ev, stp, gap), score(days, T, '2022', '2025'), score(days, T, '2025', '2027')))
    res.sort(key=lambda r: -r[1][0])
    print(f"  versions: {len(res)}; positive on 2022-2024: {sum(r[1][0] > 0 for r in res)}; of those positive on 2025-2026: {sum(r[1][0] > 0 and r[2][0] > 0 for r in res)}")
    for r in res[:8] + res[-2:]:
        print(f"  k={r[0][0]} every {r[0][1]} min stop={r[0][2]} gap={r[0][3]}: 2022-24 {r[1][0]:+6.0f} bp ({r[1][1]} trades, {r[1][2]:.0f}% won) | 2025-26 {r[2][0]:+6.0f} bp ({r[2][1]}, {r[2][2]:.0f}%)")
