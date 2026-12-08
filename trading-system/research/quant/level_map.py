"""Where is price rejected, where does it break and run to? (asked on 8 December 2026: "where it can be rejected, where
it can be reversed, from where to where, booking at the level"). Every level type the app draws, 2023-2026, first touch
of the day from 09:30, against random prices as the yardstick.

    python level_map.py nifty        (or sensex)

At the first touch (from 09:30, after price was at least 0.1% away): REJECTED = price goes back 0.15% the way it came
before going 0.15% through (within an hour) - 50% is a coin; BROKEN = the other way. After a break: how far it ran
beyond the level within the hour (median), and how often it reached the next level of the map that way (that count
starts after a 0.15% move, so near levels come out at 100% by construction). From any moment (every 5 minutes, 09:30
- 14:30): how often price touched a level 0.05% - 0.8% away within the next hour, and for a target / exit pair which
was touched first (the Flow screen's odds: alerts/flow.py REACH).
Levels: CPR top / bottom / pivot, R1 / S1 / R2 / S2, yesterday's high / low / close, the 3-day volume lines and
yesterday's POC, the first 15 minutes' high / low, round numbers (Nifty 100s, Sensex 500s), last week's high / low, the
option OI walls (2025 on: the most call OI above / put OI below the open, the evening before), 5 random prices a day.
"""
import collections, json, os, random, statistics as st, sys
import levels_style as LS

NM = LS.NM
X, AWAY = 0.0015, 0.001
ROUND = {'nifty': 100, 'sensex': 500}[NM]
STEP = {'nifty': 50, 'sensex': 100}[NM]
CACHE = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '.cache')
STK = json.load(open(os.path.join(CACHE, f'strikes_{NM}.json'))) if os.path.exists(os.path.join(CACHE, f'strikes_{NM}.json')) else {}
DAYS = [d for d in LS.DAYS if d >= '2023']
ALL = sorted(LS.sess)
PREV = {d: ALL[k - 1] for k, d in enumerate(ALL) if k}

def kind(name):
    return ('CPR' if name in ('P', 'CPR top', 'CPR bottom') else 'pivot R1 / S1' if name in ('R1', 'S1') else
            'pivot R2 / S2' if name in ('R2', 'S2') else name if name in ('yesterday high', 'yesterday low', 'yesterday close') else
            'volume line' if name.startswith('volume line') else name)

def week_hl(d):
    import datetime as dt
    t = dt.date.fromisoformat(d)
    mon = t - dt.timedelta(days=t.weekday())
    prev = [x for x in ALL if str(mon - dt.timedelta(days=7)) <= x < str(mon)]
    if not prev:
        return None
    return max(max(c[2] for c in LS.sess[x]) for x in prev), min(min(c[3] for c in LS.sess[x]) for x in prev)

def walls(d, px):
    p = PREV.get(d)
    x = STK.get(p) if p else None
    if not x:
        return {}
    ch = {float(k): v for k, v in x[sorted(x)[0]].items()}
    atm = round(px / STEP) * STEP
    ks = [k for k in ch if abs(k - atm) <= 8 * STEP]
    up = [k for k in ks if k >= px]
    dn = [k for k in ks if k <= px]
    out = {}
    if up:
        out['OI wall (calls)'] = max(up, key=lambda k: ch[k][0])
    if dn:
        out['OI wall (puts)'] = max(dn, key=lambda k: ch[k][1])
    return out

def levels(d):
    c1, cx = LS.sess[d], LS.CX[d]
    L = dict(LS.day_levels(cx, c1))
    L['yesterday close'] = cx['yc']
    o = c1[0][1]
    for k in range(-3, 4):
        r = (round(o / ROUND) + k) * ROUND
        L[f'round {r:g}'] = r
    w = week_hl(d)
    if w:
        L['last week high'], L['last week low'] = w
    L.update(walls(d, o))
    rnd = random.Random(d)
    for k in range(5):
        L[f'random {k}'] = o * (1 + rnd.uniform(-0.012, 0.012))
    return L

def label(name):
    if name.startswith('round '):
        return 'round number'
    if name.startswith('random'):
        return 'random price (yardstick)'
    return kind(name)

EV = []
for d in DAYS:
    c1 = LS.sess[d]
    L = levels(d)
    start = next((i for i, x in enumerate(c1) if x[0] >= 570), None)
    if start is None:
        continue
    for name, lv in L.items():
        if lv is None:
            continue
        away, side = False, 0
        for i in range(start, len(c1)):
            m, o, h, l, c = c1[i]
            if m > 900:
                break
            prev = c1[i - 1][4]
            if abs(prev - lv) / lv >= AWAY:
                away, side = True, (1 if prev < lv else -1)       # +1: coming up to it (resistance), -1: down (support)
            if not away or not (l <= lv <= h):
                continue
            res, run, j_end = None, 0.0, None
            for k in range(i, min(i + 61, len(c1))):
                hh, ll = c1[k][2], c1[k][3]
                back = (lv - ll) if side > 0 else (hh - lv)       # moved back the way it came
                thru = (hh - lv) if side > 0 else (lv - ll)       # moved through
                run = max(run, thru)
                if thru >= lv * X and (res is None):
                    res = 'broken'
                    j_end = k
                    break
                if back >= lv * X:
                    res = 'rejected'
                    break
            if res == 'broken':                                    # how far it ran beyond within the hour
                for k in range(j_end, min(i + 61, len(c1))):
                    run = max(run, (c1[k][2] - lv) if side > 0 else (lv - c1[k][3]))
                beyond = sorted(x for n2, x in L.items() if x and n2 != name and not n2.startswith('random') and
                                (x > lv * (1 + 0.0005) if side > 0 else x < lv * (1 - 0.0005)))
                nxt = (beyond[0] if side > 0 else beyond[-1]) if beyond else None
                reached = nxt is not None and any(((c1[k][2] >= nxt) if side > 0 else (c1[k][3] <= nxt)) for k in range(i, min(i + 61, len(c1))))
                EV.append(dict(d=d, kind=label(name), side=side, res=res, run=run / lv * 100, reached=reached,
                               gap=abs(nxt - lv) / lv * 100 if nxt else None))
            elif res == 'rejected':
                EV.append(dict(d=d, kind=label(name), side=side, res=res))
            break

def pct(xs):
    return f"{100 * sum(xs) / len(xs):3.0f}% ({len(xs):4})" if xs else '   -       '

if __name__ == '__main__':
    print(f"{NM.upper()} {DAYS[0]} - {DAYS[-1]}: first touch of each level from 09:30; rejected = 0.15% back before 0.15% through (50% = a coin)")
    print(f"  {'level':28} {'rejected 2023-25':>18} {'rejected 2026':>16} | if broken: ran (median) / reached the next level (2023-26)")
    kinds = sorted({e['kind'] for e in EV}, key=lambda k: -sum(1 for e in EV if e['kind'] == k))
    for k in kinds:
        a = [e['res'] == 'rejected' for e in EV if e['kind'] == k and e['d'] < '2026']
        b = [e['res'] == 'rejected' for e in EV if e['kind'] == k and e['d'] >= '2026']
        br = [e for e in EV if e['kind'] == k and e['res'] == 'broken']
        runs = [e['run'] for e in br]
        rch = [e['reached'] for e in br if e['gap'] is not None]
        print(f"  {k:28} {pct(a):>18} {pct(b):>16} | {st.median(runs) if runs else 0:.2f}% / {pct(rch)}")
    print("\n  by side (all level types but random, 2023-2026): resistance (touched from below) / support (from above)")
    for sd, nm in ((1, 'resistance'), (-1, 'support')):
        for per, f in (('2023-25', lambda d: d < '2026'), ('2026', lambda d: d >= '2026')):
            xs = [e['res'] == 'rejected' for e in EV if e['side'] == sd and f(e['d']) and not e['kind'].startswith('random')]
            ys = [e['res'] == 'rejected' for e in EV if e['side'] == sd and f(e['d']) and e['kind'].startswith('random')]
            print(f"    {nm:10} {per}: levels {pct(xs)}   random {pct(ys)}")
    print("\n  after a break: reached the next level within the hour, by how far it was (real levels | random prices; 2023-25 / 2026)")
    for lo, hi in ((0, 0.1), (0.1, 0.2), (0.2, 0.35), (0.35, 0.6), (0.6, 9)):
        cells = []
        for rnd in (False, True):
            for per, f in (('2023-25', lambda d: d < '2026'), ('2026', lambda d: d >= '2026')):
                xs = [e['reached'] for e in EV if e['res'] == 'broken' and e['gap'] is not None and lo <= e['gap'] < hi
                      and f(e['d']) and e['kind'].startswith('random') == rnd]
                cells.append(pct(xs))
        print(f"    next level {lo:.2f}-{hi:.2f}% away:  levels {cells[0]} / {cells[1]}   random {cells[2]} / {cells[3]}")

    print("\n  from any moment (every 5 minutes 09:30-14:30, up and down): touched a level this far away within the next hour")
    B = (0.05, 0.10, 0.15, 0.20, 0.25, 0.30, 0.40, 0.50, 0.60, 0.80)
    PAIRS = ((0.15, 0.05), (0.15, 0.10), (0.20, 0.10), (0.25, 0.10), (0.20, 0.15), (0.30, 0.15), (0.40, 0.20))
    for per, f in (('2023-25', lambda d: d < '2026'), ('2026', lambda d: d >= '2026')):
        hit, n, first = collections.Counter(), 0, {p: [0, 0, 0] for p in PAIRS}
        for d in DAYS:
            if not f(d):
                continue
            c = LS.sess[d]
            for i, x in enumerate(c):
                if x[0] < 570 or x[0] > 870 or x[0] % 5 or len(c) - i < 31:
                    continue
                S, seg = x[4], c[i + 1:i + 61]
                hi, lo = max(y[2] for y in seg) / S * 100 - 100, 100 - min(y[3] for y in seg) / S * 100
                n += 2
                for b in B:
                    hit[b] += (hi >= b) + (lo >= b)
                for a, b in PAIRS:
                    for sd in (1, -1):
                        out = 2                                       # 0 target first, 1 exit first (or the same minute), 2 neither
                        for y in seg:
                            if (y[3] <= S * (1 - b / 100)) if sd > 0 else (y[2] >= S * (1 + b / 100)):
                                out = 1
                                break
                            if (y[2] >= S * (1 + a / 100)) if sd > 0 else (y[3] <= S * (1 - a / 100)):
                                out = 0
                                break
                        first[(a, b)][out] += 1
        print(f"    {per}: " + '  '.join(f"{b:.2f}% {100 * hit[b] / n:.0f}%" for b in B) + f"  ({n // 2} moments)")
        print(f"      target / exit (% away): target first / exit first / neither in the hour; of those decided (coin: exit / both)")
        for (a, b), r in first.items():
            print(f"        +{a:.2f} / -{b:.2f}: {100 * r[0] / sum(r):3.0f}% / {100 * r[1] / sum(r):3.0f}% / {100 * r[2] / sum(r):3.0f}%;"
                  f" {100 * r[0] / max(1, r[0] + r[1]):3.0f}% ({100 * b / (a + b):.0f}%)")
