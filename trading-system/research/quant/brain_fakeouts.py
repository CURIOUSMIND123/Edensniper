"""Fakeout or real push? Every call of the live brain (alerts/brain.py) on history, split by what could be seen at that
moment. A split counts only if it helps on BOTH indices in 2022-2024 and then again in 2025-2026. The two indices move
together, so by luck alone about half the splits would pass: only the large, steady ones mean something. At the end the
two that do (heavy volume in the five big stocks; an opening minute that had not already jumped the call's way). bp = basis points of the index a trade, after costs.

    python brain_fakeouts.py
"""
import json, os, sys
import numpy as np, pandas as pd
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'alerts'))
import brain
import brain_test as B
from big_moves import daily

CACHE = B.CACHE
W = {'reliance': 9, 'hdfcbank': 13, 'icicibank': 9, 'infy': 5, 'tcs': 3}

def grid(name, days):
    """close and signed volume of a stock on the index's minutes"""
    raw = json.load(open(os.path.join(CACHE, f'heavy_{name}_1m.json')))
    pos = {d: i for i, d in enumerate(days)}
    C, V, S = np.full((len(days), 375), np.nan), np.zeros((len(days), 375)), np.zeros((len(days), 375))
    for k, v in raw.items():
        i, m = pos.get(k[:10]), int(k[11:13]) * 60 + int(k[14:16]) - 555
        if i is not None and 0 <= m < 375:
            C[i, m], V[i, m], S[i, m] = v[3], v[4], v[4] * np.sign(v[3] - v[0])
    return pd.DataFrame(C).ffill(axis=1).values, V, S

def features(n, D, T, other, heavy, poi, vix):
    days, O, H, L, C = D
    sig = B.noise(O, C)
    rng = (H.max(1) - L.min(1)) / O[:, 0]
    rows = []
    for t in T:
        i, s, a, p = t[0], t[1], t[2], t[3]
        o, pc = O[i, 0], C[i - 1, -1]
        r = dict(day=days[i], bp=B.net(t) / p * 1e4, stopped=t[8] .startswith("SL"))
        band = max(o, pc) * (1 + brain.K * sig[i, a]) if s > 0 else min(o, pc) * (1 - brain.K * sig[i, a])
        r['far beyond the noise'] = s * (p - band) / p
        r['the opening minute had not jumped its way'] = -s * (C[i, 0] / o - 1)
        r['the other index the same way'] = s * (other[4][i, a] / other[1][i, 0] - 1) / sig[i, a] if other[0][i] == days[i] else np.nan
        r['gap the same way'] = s * (o / pc - 1)
        r['late in the day'] = a
        r['quiet days before (3-day range / 20-day)'] = -rng[i - 3:i].mean() / rng[max(0, i - 20):i].mean()
        r['yesterday the same way'] = s * (pc / C[i - 2, -1] - 1)
        r['5 days the same way'] = s * (pc / C[i - 6, -1] - 1)
        r['last 30 min straight (net / path)'] = s * (C[i, a] - C[i, max(0, a - 30)]) / np.abs(np.diff(C[i, max(0, a - 30):a + 1])).sum()
        r['today already wide'] = (H[i, :a + 1].max() - L[i, :a + 1].min()) / o / rng[max(0, i - 14):i].mean()
        if heavy and not np.isnan(heavy['hdfcbank'][0][i, a]):
            mv = {k: s * (c[i, a] / c[i, 0] - 1) for k, (c, _, _) in heavy.items()}
            r['heavyweights ahead of the index'] = sum(W[k] * x for k, x in mv.items()) / sum(W.values()) - s * (p / C[i, 0] - 1)     # both from the first minute's close
            r['heavyweights pushing (count of 5)'] = sum(x > 0 for x in mv.values())
            r['money: heavyweights signed volume'] = s * sum(W[k] * sg[i, :a + 1].sum() / max(1, v[i, :a + 1].sum()) for k, (_, v, sg) in heavy.items())
            r['money: volume against usual'] = np.mean([v[i, max(0, a - 29):a + 1].sum() / max(1, np.median([v[j, max(0, a - 29):a + 1].sum() for j in range(max(0, i - 10), i)])) for _, v, _ in heavy.values()])
        q = poi.get(days[i - 1])
        if q is not None:
            r['against retail (their longs, evening before)'] = -s * q[0]
            r['with the FIIs (their longs, evening before)'] = s * q[1]
        r['VIX high (against 120 days)'] = vix.get(days[i - 1], np.nan)
        rows.append(r)
    return pd.DataFrame(rows)

if __name__ == '__main__':
    A = {n: B.load(n) for n in ('nifty', 'sensex')}
    p = {k: (v['Client'][0] / max(1, sum(v['Client'][:2])), v['FII'][0] / max(1, sum(v['FII'][:2])))
         for k, v in json.load(open(os.path.join(CACHE, 'long', 'poi.json'))).items() if 'Client' in v}
    q = pd.DataFrame(p, index=['cl', 'fii']).T.sort_index()
    q = (q - q.rolling(60).mean()).dropna()
    poi = {k: (r.cl, r.fii) for k, r in q.iterrows()}
    v = daily('vix').c
    v = v / v.rolling(120).mean()
    vix = {f'{k:%Y-%m-%d}': x for k, x in v.items()}
    F = {}
    for n in A:
        D, o = A[n], A['sensex' if n == 'nifty' else 'nifty']
        days, O, H, L, C = D
        sig = B.noise(O, C)
        T = [(i, t['side'], t['m'] - 1, t['px'], t['out'] - 1, t['px_out'], t['best'], t['worst'], t['why']) for i in range(21, len(days))
             for t in brain.day_calls(O[i, 0], C[i - 1, -1], sig[i].tolist(), list(zip(O[i].tolist(), H[i].tolist(), L[i].tolist(), C[i].tolist())))['closed']]
        F[n] = features(n, D, T, o, {k: grid(k, D[0]) for k in W}, poi, vix)
    print('average bp a trade: upper half minus lower half of each reading (halves cut at the 2022-2024 middle)')
    print(f"  {'':46} {'Nifty 22-24':>12} {'Sensex 22-24':>13} | {'Nifty 25-26':>12} {'Sensex 25-26':>13} | fakeouts up/low half 25-26")
    for c in F['nifty'].columns[3:]:
        cell, fk = [], []
        for n in ('nifty', 'sensex'):
            f = F[n].dropna(subset=[c])
            e, l = f[f.day < '2025'], f[f.day >= '2025']
            mid = e[c].median()
            for x in (e, l):
                cell.append(x.bp[x[c] > mid].mean() - x.bp[x[c] <= mid].mean())
            fk += [l.stopped[l[c] > mid].mean(), l.stopped[l[c] <= mid].mean()]
        ok = '  <== holds' if min(cell) > 0 else '  <== holds, the other way' if max(cell) < 0 else ''
        print(f"  {c:46} {cell[0]:+12.1f} {cell[2]:+13.1f} | {cell[1]:+12.1f} {cell[3]:+13.1f} | {100 * (fk[0] + fk[2]) / 2:.0f}% / {100 * (fk[1] + fk[3]) / 2:.0f}%{ok}")
    print("\nthe two signs together (cuts: the 2023-2024 middles; the stocks' minutes start in 2023)")
    for n in ('nifty', 'sensex'):
        q = ['money: volume against usual', 'the opening minute had not jumped its way']
        x = F[n][F[n].day < '2023']
        f = F[n].dropna(subset=q)
        cut = [f[f.day < '2025'][c].median() for c in q]
        k = sum((f[c] > x).astype(int) for c, x in zip(q, cut))
        print(f"  {n}: volume above {cut[0]:.2f}x the usual, opening minute less than {-cut[1] * 1e4:+.1f} bp the call's way")
        a, b = x[x[q[1]] > cut[1]], x[x[q[1]] <= cut[1]]
        print(f"    the opening minute alone in 2022 (not used for the cut): no jump {len(a)} calls, average {a.bp.mean():+.1f} bp | had jumped {len(b)}, {b.bp.mean():+.1f} bp")
        for v, nm in ((2, 'STRONG (both)'), (1, 'one of them'), (0, 'WEAK (neither)')):
            print(f"    {nm:15} " + ' | '.join(f"{lab}: {m.sum():3} calls, won {100 * (f.bp[m] > 0).mean():.0f}%, average {f.bp[m].mean():+.1f} bp, total {f.bp[m].sum():+.0f}"
                  for lab, m in (('2023-24', (k == v) & (f.day < '2025')), ('2025-26', (k == v) & (f.day >= '2025')))))
