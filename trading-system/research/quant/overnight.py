"""When does the index gain: overnight or during the day? (23 December 2026.) Clean 1-minute candles January 2022 - 22
December 2026, bought at 15:20 and sold at 9:16 / 9:20 / 9:30 the next session against bought at 9:20 and sold at 15:20;
by year, by the kind of day before, and what the 0.65-delta call and put really did overnight (the chains recorded 21
October - 8 December 2026).

    python overnight.py nifty        (or sensex)
"""
import json, os, sys
import numpy as np
import brain_test as B

n = (sys.argv[1] if len(sys.argv) > 1 else 'nifty').lower()
if __name__ == '__main__':
    days, O, H, L, C = B.load(n)
    y = np.array([d[:4] for d in days])
    buy = C[:-1, 364]                                       # 15:19 candle's close = 15:20
    print(f"{n.upper()} {days[0]} - {days[-1]}, share of price a year (250 nights / days)")
    for lab, x, yy in (('overnight 15:20 to 9:16', C[1:, 0] / buy - 1, y[1:]), ('overnight 15:20 to 9:20', C[1:, 4] / buy - 1, y[1:]), ('overnight 15:20 to 9:30', C[1:, 14] / buy - 1, y[1:]),
                       ('day 9:20 to 15:20', C[:, 364] / C[:, 4] - 1, y), ('first hour 9:20 to 10:20', C[:, 64] / C[:, 4] - 1, y), ('last hour 14:20 to 15:20', C[:, 364] / C[:, 304] - 1, y)):
        print(f"  {lab:26} {25000 * x.mean():+6.1f}% a year (t {x.mean() / x.std() * len(x) ** .5:+.1f}), up {100 * (x > 0).mean():.0f}% of times, average {1e4 * x.mean():+.1f} bp | "
              + ' '.join(f"{k}: {25000 * x[yy == k].mean():+.0f}%" for k in sorted(set(yy))))
    nt = C[1:, 4] / buy - 1
    d1 = C[:-1, 364] / O[:-1, 0] - 1
    ma = np.array([C[max(0, i - 19):i + 1, 364].mean() for i in range(len(days) - 1)])
    pos = (buy - L[:-1, :365].min(1)) / (H[:-1, :365].max(1) - L[:-1, :365].min(1))
    for lab, m in (('after an up day (+0.3%)', d1 > .003), ('after a down day (-0.3%)', d1 < -.003), ('above the 20-day average', buy > ma), ('below it', buy <= ma),
                   ('closing in the top quarter', pos > .75), ('closing in the bottom quarter', pos < .25)):
        a, b = m & (y[:-1] < '2025'), m & (y[:-1] >= '2025')
        print(f"  night {lab:30} 2022-24 {1e4 * nt[a].mean():+5.1f} bp ({a.sum()}) | 2025-26 {1e4 * nt[b].mean():+5.1f} bp ({b.sum()})")
    sys.argv = ['x', n]
    import option_value as V
    ds = [d for d in sorted(V.REC) if d in V.C1]
    r = {True: [], False: []}
    for a, b in zip(ds, ds[1:]):
        x, z = V.at(a, 920), V.at(b, 560)
        if not x or not z or x['expiry'] != z['expiry']:
            continue
        for call in (True, False):
            best = None
            for k in (q[0] for q in x['k']):
                p = V.px(x, k, call)
                v = p and V.F.implied(p, x['spot'], k, V.years(a, 920, x['expiry']), call)
                if v:
                    dl = abs(V.F.delta(x['spot'], k, V.years(a, 920, x['expiry']), v, call))
                    if best is None or abs(dl - .65) < abs(best[1] - .65):
                        best = (k, dl, p)
            q = best and V.px(z, best[0], call)
            if q:
                r[call].append((q - best[2], (z['spot'] - x['spot']) * (1 if call else -1) * best[1]))
    for call, x in r.items():
        x = np.array(x)
        print(f"  recorded nights, 0.65-delta {'call' if call else 'put '}: {len(x)}, option {x[:, 0].mean():+.1f} points a night, of it the index move {x[:, 1].mean():+.1f}, time {(x[:, 0] - x[:, 1]).mean():+.1f}")
