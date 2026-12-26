"""What to do once the TP is reached? (asked on 26 December 2026: a Bitcoin BUY went 2,438 points up, past its TP, and gave
1,750 of them back with the SL still at the entry: "hold if the data shows no reversal, and trail the TP".) The live trades of
alerts/brain.py; from the TP on, one of:

  entry        the SL at the entry (the rule until now)
  keep 1/2     the SL keeps half of the best profit so far (1/3, 2/3 the same)
  behind 0.5R  the SL follows the best price at half (one) SL distance
  turn 10      out when the data turns: Bitcoin, crude, gold a candle closing beyond the last 10 (20) closes the other way;
               Nifty / Sensex a 30-minute look on the wrong side of the last 1 (2) looks' prices; the SL at the entry
  turn+1/2     both: out when the data turns, and the SL keeps half of the best profit
  1R+1/3       the SL follows one SL distance behind, and keeps at least a third
  book         sold at the TP

The SL moves at a candle's close; a next candle opening past it is filled at its open.

    python after_tp.py nifty | sensex | btc | crude | gold      total after costs, first part | rest
"""
import os, sys
import numpy as np
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'alerts'))
import brain

RULES = [('entry', 0), ('keep', 1 / 3), ('keep', 1 / 2), ('keep', 2 / 3), ('behind', 1.0), ('turn', 1), ('turn', 2), ('turn+1/3', 1), ('turn+1/2', 1), ('turn+2/3', 1), ('1R+1/3', 0), ('1R+1/2', 0), ('book', 0)]
FLOOR = {'1/3': 1 / 3, '1/2': 0.5, '2/3': 2 / 3}

def walk(s, p, d, O, H, L, C, kind, x, turn, other, last):
    """From the candle after the entry: (exit price, index of the exit candle, best). turn(i): the data turned at candle i's
    close; other(i): a new signal the other way (its close); last: the last candle's index."""
    sl, tp, best, hit = p - s * d, p + s * d, 0.0, False
    for i in range(len(C)):
        if (L[i] <= sl) if s > 0 else (H[i] >= sl):
            return min(sl, O[i]) if s > 0 else max(sl, O[i]), i, best, hit      # the SL moves at a candle's close: the next can open past it
        best = max(best, (H[i] - p) if s > 0 else (p - L[i]))
        if best >= d:
            hit = True
        if hit:
            if kind == 'book':
                return tp, i, best, True
            keep = x * best if kind == 'keep' else best - x * d if kind == 'behind' else FLOOR[kind.split('+')[1]] * best if '+' in kind else 0
            if kind.startswith('1R'):
                keep = max(keep, best - d)
            n = p + s * max(keep, 0)
            sl = max(sl, n) if s > 0 else min(sl, n)
            if 'turn' in kind and turn(i):
                return C[i], i, best, True
        if other(i) or i == last:
            return C[i], i, best, hit
    return C[-1], len(C) - 1, best, hit

def show(rows, parts, unit):
    print(f"  {'after the TP':14} {'first part':>30} | {'rest':>30} | of the best profit kept (trades past the TP)")
    for (k, x), T in rows:
        cell = []
        for a, z in parts:
            v = np.array([t[1] for t in T if a <= t[0] < z])
            eq = np.cumsum(v)
            cell.append(f"{v.sum():+7.0f}{unit} {100 * (v > 0).mean():3.0f}% won run {(eq - np.maximum.accumulate(np.r_[0, eq])[1:]).min():6.0f}")
        kept = [t[2] for t in T if t[3]]
        nm = {'entry': 'SL at entry', 'keep': f'keep {x:.2f}', 'behind': f'behind {x}R', 'turn': f'turn {x * TURN}', 'book': 'book'}.get(k, k.replace('turn', f'turn {TURN}'))
        print(f"  {nm:14} {cell[0]:>30} | {cell[1]:>30} | {100 * np.mean(kept):3.0f}%   {len(T)} trades")

if __name__ == '__main__':
    n = sys.argv[1]
    rows = []
    if n in ('nifty', 'sensex'):
        import brain_test as B
        TURN = 1
        days, O, H, L, C = B.load(n)
        sg = B.noise(O, C)
        for kind, x in RULES:
            T = []
            for i in range(15, len(days)):
                hi, lo = max(O[i, 0], C[i - 1, -1]), min(O[i, 0], C[i - 1, -1])
                want = lambda m: 1 if C[i, m] > hi * (1 + sg[i, m]) else -1 if C[i, m] < lo * (1 - sg[i, m]) else 0
                m, blk = 29, 0
                while m < 314:
                    w = want(m)
                    if blk and w != blk:
                        blk = 0
                    if not w or w == blk:
                        m += 30
                        continue
                    p, d = C[i, m], C[i, m] * brain.SL
                    look = lambda k: (m + 1 + k + 1) % 30 == 0
                    turn = lambda k: look(k) and k >= 29 * x and all(w * (C[i, m + 1 + k] - C[i, m + 1 + k - 30 * j]) < 0 for j in range(1, x + 1))
                    q, k, best, hit = walk(w, p, d, O[i, m + 1:360], H[i, m + 1:360], L[i, m + 1:360], C[i, m + 1:360], kind, x, turn, lambda k: look(k) and want(m + 1 + k) == -w, 359 - m - 1)
                    T.append((days[i], (w * (q / p - 1) - B.COST) * 1e4, w * (q - p) / best if best else 0, hit))
                    e = m + 1 + k
                    turned = look(k) and want(e) == -w and q == C[i, e]
                    blk = 0 if turned else w
                    m = e if turned else e + (29 - e % 30 if (e + 1) % 30 else 30 if want(e) == w else 0) if (e + 1) % 30 else e
                    if not turned and (e + 1) % 30 == 0:
                        m = e + 30 if want(e) == w else e
                        blk = w if want(e) == w else 0
            rows.append(((kind, x), T))
        show(rows, (('2022', '2025'), ('2025', '2027')), 'bp')
    else:
        import brain_swing as W
        TURN = 10
        b = W.bars(n, 2 if n == 'btc' else 1)
        o, h, l, c = b[:, 1], b[:, 2], b[:, 3], b[:, 4]
        A = W.atr(b)
        win = lambda N: np.lib.stride_tricks.sliding_window_view(c, N)
        def ext(N):
            w = win(N)
            u, v = np.full(len(c), np.nan), np.full(len(c), np.nan)
            u[N:], v[N:] = w[:-1].max(1), w[:-1].min(1)
            return u, v
        U, V = ext(brain.RANGE)
        for kind, x in RULES:
            u, v = ext(10 * max(1, x)) if 'turn' in kind else (U, V)
            T, i = [], 61
            while i < len(c) - 1:
                s = 1 if c[i] > U[i] else -1 if c[i] < V[i] else 0
                if not s:
                    i += 1
                    continue
                j = i + 1
                q, k, best, hit = walk(s, c[i], brain.ATRS * A[i], o[j:], h[j:], l[j:], c[j:], kind, x, lambda k: c[j + k] < v[j + k] if s > 0 else c[j + k] > u[j + k],
                                       lambda k: c[j + k] < V[j + k] if s > 0 else c[j + k] > U[j + k], len(c) - j - 1)
                T.append((b[i, 0], 100 * (s * (q / c[i] - 1) - W.COST[n]), s * (q - c[i]) / best if best else 0, hit))
                i = j + k                                               # the exit candle's close can open the next one
            rows.append(((kind, x), T))
        ts = lambda y: float(np.datetime64(y, 's').astype(int))
        show(rows, ((ts('2018-01-01'), ts('2023-01-01')), (ts('2023-01-01'), ts('2027-01-01'))) if n == 'btc' else ((ts('2024-12-01'), ts('2026-01-01')), (ts('2026-01-01'), ts('2027-01-01'))), '%')
