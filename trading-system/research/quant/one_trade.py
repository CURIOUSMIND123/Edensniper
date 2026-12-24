"""One trade at a time, each with an SL and a TP (asked on 24 December 2026: "one time one trade; if the bias changes the
previous entry ends at the current price and the other side starts; until something new forms keep it riding, above the TP
as well"). Bitcoin 2018-2026, crude and gold from December 2024, on 1-, 2- and 4-hour candles.

Entry: a candle closes beyond the last N candles' high / low, or three averages agree. SL: a average ranges from the
entry. TP: r times the SL's distance. At the TP nothing is closed; what happens to the SL then:
  keep   nothing          entry  it moves to the entry          trail  it follows the best price at the SL's distance
  book   (yardstick) the trade is closed at the TP
Out: SL, or the opposite signal (closed at that candle's price, the other side starts).

    python one_trade.py btc | crude | gold        chosen on the first part, checked on the rest
"""
import itertools, sys
import numpy as np
from brain_swing import COST, atr, bars

def signal(b, kind, N):
    """+1 / -1 on the candle where the signal is given, else 0"""
    c = b[:, 4]
    out = np.zeros(len(c), int)
    if kind == 'break':
        w = np.lib.stride_tricks.sliding_window_view(c, N)
        out[N:] = np.where(c[N:] > w[:-1].max(1), 1, np.where(c[N:] < w[:-1].min(1), -1, 0))
        return out
    v = np.zeros(len(c), int)
    A = atr(b)
    for n in N:
        ma = np.convolve(c, np.ones(n) / n)[:len(c)]
        x = np.where(c > ma + A, 1, np.where(c < ma - A, -1, 0))
        i = np.where(x != 0, np.arange(len(x)), 0)
        v += x[np.maximum.accumulate(i)]                              # each keeps its side until the other
    s = np.where(v >= len(N) - 1, 1, np.where(v <= 1 - len(N), -1, 0))
    prev = 0
    for k in range(max(N) + 21, len(c)):                              # given once, when it changes
        if s[k] and s[k] != prev:
            out[k] = prev = s[k]
    return out

def run(b, sig, a, r, then, A):
    """[(time in, time out, side, result share before costs, reached the TP, why)]"""
    h, l, c, t = b[:, 2].tolist(), b[:, 3].tolist(), b[:, 4].tolist(), b[:, 0].tolist()
    out, s = [], 0
    for i in range(221, len(c)):
        if s:
            x = None
            if (l[i] <= sl) if s > 0 else (h[i] >= sl):
                x = (sl, 'SL')
            elif then == 'book' and ((h[i] >= tp) if s > 0 else (l[i] <= tp)):
                x = (tp, 'TP')
            if not x:
                best = max(best, h[i]) if s > 0 else min(best, l[i])
                if not hit and s * (best - tp) >= 0:
                    hit = True
                if hit and then == 'entry':
                    sl = max(sl, p) if s > 0 else min(sl, p)
                if hit and then == 'trail':
                    sl = max(sl, best - d) if s > 0 else min(sl, best + d)
                if sig[i] == -s:
                    x = (c[i], 'new signal')
            if x:
                out.append((t0, t[i], s, s * (x[0] / p - 1), hit, x[1]))
                s = 0
        if not s and sig[i]:
            s, p, t0, d, hit = int(sig[i]), c[i], t[i], a * A[i], False
            sl, tp, best = p - s * d, p + s * r * d, p
    return out

def stat(T, a, z, cost):
    x = np.array([t[3] - cost for t in T if a <= t[0] < z])
    if len(x) < 10:
        return None
    eq = np.cumsum(x)
    return dict(tot=100 * x.sum(), n=len(x), won=100 * (x > 0).mean(), dd=100 * (eq - np.maximum.accumulate(np.r_[0, eq])[1:]).min(), t=x.mean() / x.std() * len(x) ** .5)

if __name__ == '__main__':
    n = sys.argv[1]
    ts = lambda s: float(np.datetime64(s, 's').astype(int))
    a, m, z = (ts('2018-01-01'), ts('2023-01-01'), ts('2027-01-01')) if n == 'btc' else (ts('2024-12-01'), ts('2026-01-01'), ts('2027-01-01'))
    for tf in (1, 2, 4):
        b = bars(n, tf)
        A = atr(b)
        res = []
        for kind, N in [('break', x) for x in (20, 40, 80)] + [('votes', (10, 20, 50)), ('votes', (20, 50, 100)), ('votes', (50, 100, 200))]:
            sg = signal(b, kind, N)
            for sa, r, then in itertools.product((2, 3, 5), (1, 2, 3), ('keep', 'entry', 'trail', 'book')):
                T = run(b, sg, sa, r, then, A)
                x, y = stat(T, a, m, COST[n]), stat(T, m, z, COST[n])
                if x and y:
                    res.append((x, y, (kind, N, sa, r, then)))
        weeks = [(m - a) / 604800, (min(z, b[-1, 0]) - m) / 604800]
        print(f"\n{n.upper()} {tf}-hour: {sum(q[0]['tot'] > 0 for q in res)} of {len(res)} versions up in the first part, {sum(q[0]['tot'] > 0 and q[1]['tot'] > 0 for q in res)} of those again after")
        for th in ('keep', 'entry', 'trail', 'book'):
            g = [q for q in res if q[2][4] == th]
            print(f"   after the TP {th:5}: average of all versions {np.mean([q[0]['tot'] for q in g]):+5.0f}% then {np.mean([q[1]['tot'] for q in g]):+5.0f}%")
        for x, y, k in sorted(res, key=lambda q: -q[0]['tot'] / max(5, -q[0]['dd']))[:4]:
            print(f"   {k[0]} {k[1]} SL {k[2]} TP {k[3]}x {k[4]:5}: {x['tot']:+5.0f}% ({x['n'] / weeks[0]:.1f} a week, {x['won']:.0f}% won, run {x['dd']:.0f}%) | then {y['tot']:+5.0f}% ({y['n'] / weeks[1]:.1f} a week, {y['won']:.0f}%, run {y['dd']:.0f}%, t {y['t']:+.1f})")
