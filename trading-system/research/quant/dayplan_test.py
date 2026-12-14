"""The day plan (alerts/dayplan.py) on history: every day January 2025 - 2 December 2026, the zones from the 5 sessions
before (NIFTYBEES volume, ../.cache/niftybees_1m.json, as the app's volume lines; for Sensex too, as the market's
activity), yesterday's levels, the CPR, the first 15 minutes, the OI walls of the evening before
(../.cache/strikes_<index>.json); the scenarios run minute by minute. Points of the index per trade; the rupees per lot
for the 0.65-delta option (0.65 x points, minus Nifty 2 / Sensex 6 option points of costs).

    python dayplan_test.py nifty        (or sensex)
"""
import collections, json, os, statistics as st, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'alerts'))
import dayplan as DP

NM = (sys.argv[1] if len(sys.argv) > 1 else 'nifty').lower()
CACHE = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '.cache')
LOT, COST, BIN = {'nifty': (65, 2.0, 5), 'sensex': (20, 6.0, 15)}[NM]

def minutes(name):
    d = collections.defaultdict(dict)
    for k, v in json.load(open(os.path.join(CACHE, name))).items():
        m = int(k[11:13]) * 60 + int(k[14:16])
        if 555 <= m <= 929:
            d[k[:10]][m] = v
    return d

IX = minutes(f'{NM}_1m.json')
BEES = minutes('niftybees_1m.json')
STK = json.load(open(os.path.join(CACHE, f'strikes_{NM}.json')))
DAYS = sorted(d for d in IX if len(IX[d]) >= 300 and d <= '2026-12-02')

def rows(d):
    return [(m, *IX[d][m][:4]) for m in sorted(IX[d])]

def vol(d):
    return {m: v[4] for m, v in BEES.get(d, {}).items()}

def walls(prev, ref):
    x = STK.get(prev)
    if not x:
        return {}
    ch = {float(k): v for k, v in x[sorted(x)[0]].items()}
    ks = [k for k in ch if abs(k - ref) / ref < 0.03]
    up, dn = [k for k in ks if k >= ref], [k for k in ks if k <= ref]
    out = {}
    if up:
        out['call OI wall'] = max(up, key=lambda k: ch[k][0])
    if dn:
        out['put OI wall'] = max(dn, key=lambda k: ch[k][1])
    return out

def run(kinds):
    T = []
    for i, d in enumerate(DAYS):
        if d < '2025-01-08' or i < 5:
            continue
        prev5 = DAYS[i - 5:i]
        if sum(bool(BEES.get(x)) for x in prev5) < 4:
            continue
        y = rows(DAYS[i - 1])
        H, L, C = max(r[2] for r in y), min(r[3] for r in y), y[-1][4]
        P, bc = (H + L + C) / 3, (H + L) / 2
        today = rows(d)
        first = [r for r in today if r[0] < 570]
        lv = {'yesterday high': H, 'yesterday low': L, 'yesterday close': C, 'CPR top': max(2 * P - bc, bc), 'CPR bottom': min(2 * P - bc, bc)}
        if first:
            lv['15-min high'], lv['15-min low'] = max(r[2] for r in first), min(r[3] for r in first)
        lv.update(walls(DAYS[i - 1], today[0][1]))
        zs = DP.build_zones([(rows(x), vol(x)) for x in prev5], BIN, lv, first, vol(d))
        day = DP.Day(zs, kinds=kinds)
        for r in today:
            day.feed(*r)
        if day.open:
            t = day.open
            last = today[-1]
            t.update(out_m=last[0], why='close', px_out=last[4], pts=round(t['side'] * (last[4] - t['px']), 2))
            day.trades.append(t)
        for t in day.trades:
            T.append(dict(d=d, kind=t['kind'], pts=t['pts'], why=t['why'], rs=(0.65 * t['pts'] - COST) * LOT,
                          risk=abs(t['px'] - t['stop']), reward=abs(t['target'] - t['px'])))
    return T

def show(label, T):
    if not T:
        print(f"  {label}: no trades")
        return
    by = collections.defaultdict(list)
    for t in T:
        by[t['d'][:4]].append(t)
    run_, peak, dd = 0, 0, 0
    for t in T:
        run_ += t['rs']
        peak = max(peak, run_)
        dd = min(dd, run_ - peak)
    mon = collections.defaultdict(float)
    for t in T:
        mon[t['d'][:7]] += t['rs']
    print(f"  {label}: {len(T)} trades ({len(T) / len({t['d'] for t in T}):.1f} a trading day with one), won {100 * sum(t['pts'] > 0 for t in T) / len(T):.0f}%, "
          f"points {sum(t['pts'] for t in T):+.0f} (avg {st.mean(t['pts'] for t in T):+.1f}), option Rs {sum(t['rs'] for t in T):+,.0f} a lot, "
          f"worst run Rs {dd:,.0f}, months up {sum(v > 0 for v in mon.values())}/{len(mon)}; "
          + '; '.join(f"{y}: {len(v)} / {100 * sum(t['pts'] > 0 for t in v) / len(v):.0f}% / Rs {sum(t['rs'] for t in v):+,.0f}" for y, v in sorted(by.items())))

if __name__ == '__main__':
    print(f"{NM.upper()} day plan, {DAYS[0]} - {DAYS[-1]} (trades from 2025-01-08)")
    allk = ('BREAK UP', 'BREAK DOWN', 'TRAP UP', 'TRAP DOWN')
    T = run(allk)
    show('all four scenarios', T)
    for k in allk:
        show(f"  only {k:10}", [t for t in T if t['kind'] == k])
    show('breaks only (run alone)', run(('BREAK UP', 'BREAK DOWN')))
    show('traps only (run alone)', run(('TRAP UP', 'TRAP DOWN')))
    print(f"  exits: " + ', '.join(f"{k} {v}" for k, v in collections.Counter(t['why'] for t in T).items())
          + f"; median risk {st.median(t['risk'] for t in T):.0f} pts, reward {st.median(t['reward'] for t in T):.0f} pts")
