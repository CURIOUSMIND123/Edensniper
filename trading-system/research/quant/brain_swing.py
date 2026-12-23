"""The held bias for markets that trade round the clock: Bitcoin (hourly 2017-2026), crude and gold (hourly from
December 2024, daily from 2000). One call kept until its stop or until the bias turns; nothing is closed by the clock.

  break    the highest / lowest close of the last N bars broken = BUY / SELL (somebody big pushed it out of the range);
           stop M times the average bar range behind the best price since, or the opposite break = turn
  average  price against its N-bar average, with a band of B average ranges to ignore small crossings; turn = the other side

Costs a turn: Bitcoin 0.10%, crude 0.05%, gold 0.03% of price. Chosen on the first part, checked on the rest.

    python brain_swing.py btc | crude | gold
"""
import itertools, json, os, sys
import numpy as np

L = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '.cache', 'long')
COST = {'btc': 0.0010, 'crude': 0.0005, 'gold': 0.0003}

def bars(n, tf):
    a = np.array([r[:5] for r in json.load(open(os.path.join(L, f"{n}_{'d' if tf == 24 else 'h'}.json")))], float)
    a = a[(a[:, 3] > 0)]
    if tf in (1, 24):
        return a
    k = (a[:, 0] // (tf * 3600)).astype(int)                       # hourly into tf-hour bars
    cut = np.r_[0, np.flatnonzero(np.diff(k)) + 1, len(a)]
    return np.array([[a[i, 0], a[i, 1], a[i:j, 2].max(), a[i:j, 3].min(), a[j - 1, 4]] for i, j in zip(cut[:-1], cut[1:])])

def atr(b, n=20):
    tr = np.maximum(b[1:, 2], b[:-1, 4]) - np.minimum(b[1:, 3], b[:-1, 4])
    tr = np.r_[b[0, 2] - b[0, 3], tr]
    out = np.convolve(tr, np.ones(n) / n)[:len(tr)]
    out[:n] = np.nan
    return out

def run(b, kind, N, M, cost):
    """[(time in, side, price in, time out, price out, best %, why)] at closes"""
    c, h, l, A = b[:, 4], b[:, 2], b[:, 3], atr(b)
    if kind == 'average':
        ma = np.convolve(c, np.ones(N) / N)[:len(c)]
    out, pos = [], None
    for i in range(max(N, 20) + 1, len(b)):
        if kind == 'break':
            want = 1 if c[i] > c[i - N:i].max() else -1 if c[i] < c[i - N:i].min() else 0
        else:
            want = 1 if c[i] > ma[i] + M * A[i] else -1 if c[i] < ma[i] - M * A[i] else 0
        if pos:
            s, j, p = pos[0], pos[1], pos[2]
            pos[3] = max(pos[3], h[i]) if s > 0 else min(pos[3], l[i])
            why = 'turn' if want == -s else 'stop' if kind == 'break' and s * (c[i] - pos[3]) < -M * A[i] else None
            if why:
                out.append((b[j, 0], s, p, b[i, 0], c[i], s * (pos[3] / p - 1), why, s * (c[i] / p - 1) - cost))
                pos = None
        if pos is None and want:
            pos = [want, i, c[i], c[i]]
    return out

def run_votes(b, Ns, M, cost, need=2):
    """Three averages vote (price beyond each average by M average ranges); BUY / SELL when at least `need` agree net;
    kept until the vote turns. [(as run())]"""
    c, h, l, A = b[:, 4], b[:, 2], b[:, 3], atr(b)
    st = np.zeros((len(Ns), len(c)), int)
    for k, N in enumerate(Ns):
        ma = np.convolve(c, np.ones(N) / N)[:len(c)]
        for i in range(max(N, 21), len(c)):
            st[k, i] = 1 if c[i] > ma[i] + M * A[i] else -1 if c[i] < ma[i] - M * A[i] else st[k, i - 1]
    v = st.sum(0)
    out, pos = [], None
    for i in range(max(Ns) + 1, len(b)):
        want = 1 if v[i] >= need else -1 if v[i] <= -need else 0
        if pos:
            s, j, p = pos[0], pos[1], pos[2]
            pos[3] = max(pos[3], h[i]) if s > 0 else min(pos[3], l[i])
            pos[4] = min(pos[4], l[i]) if s > 0 else max(pos[4], h[i])
            if want == -s:
                out.append((b[j, 0], s, p, b[i, 0], c[i], s * (pos[3] / p - 1), 'turn', s * (c[i] / p - 1) - cost, s * (pos[4] / p - 1)))
                pos = None
        if pos is None and want:
            pos = [want, i, c[i], c[i], c[i]]
    return out

def stat(T, a, b):
    x = np.array([t[7] for t in T if a <= t[0] < b])
    if len(x) < 5:
        return '-', 0, len(x)
    eq = np.cumsum(x)
    dd = (eq - np.maximum.accumulate(np.r_[0, eq])[1:]).min()
    return f"{100 * x.sum():+6.0f}% ({len(x)} trades, {100 * (x > 0).mean():.0f}% won, worst run {100 * dd:.0f}%)", x.sum(), len(x)

if __name__ == '__main__':
    n = sys.argv[1]
    ts = lambda s: np.datetime64(s, 's').astype(int)
    plan = [(4, '2018-01-01', '2023-01-01', '2027'), (1, '2018-01-01', '2023-01-01', '2027'), (24, '2015-01-01', '2021-01-01', '2027')] if n == 'btc' else \
           [(1, '2024-12-01', '2026-01-01', '2027'), (4, '2024-12-01', '2026-01-01', '2027'), (24, '2001-01-01', '2014-01-01', '2027')]
    for tf, a, m, z in plan:
        b = bars(n, tf)
        res = []
        for kind, N, M in list(itertools.product(('break',), (20, 40, 55, 100), (2, 3, 4, 6))) + list(itertools.product(('average',), (20, 50, 100, 200), (0.5, 1, 2))):
            T = run(b, kind, N, M, COST[n])
            res.append((stat(T, ts(a), ts(m)), stat(T, ts(m), ts(z)), (kind, N, M)))
        res.sort(key=lambda r: -r[0][1])
        good = [r for r in res if r[0][1] > 0]
        print(f"{n.upper()} {tf}-hour bars: {len(good)} of {len(res)} versions made money {a[:4]}-{m[:4]}, {sum(r[1][1] > 0 for r in good)} of them again {m[:4]}-2026 "
              f"(all versions, average later: {100 * np.mean([r[1][1] for r in res]):+.0f}%)")
        for M in (0.5, 1, 2):
            T = run_votes(b, (50, 100, 200), M, COST[n])
            print(f"   VOTES of 50 / 100 / 200, M={M}: {stat(T, ts(a), ts(m))[0]} | later {stat(T, ts(m), ts(z))[0]}")
        for r in res[:4]:
            print(f"   {r[2][0]:8} N={r[2][1]:3} M={r[2][2]:3}: {r[0][0]} | later {r[1][0]}")
