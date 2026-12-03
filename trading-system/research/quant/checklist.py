"""The 4-signal "comfortable entry" checklist (asked on 3 December 2026, after that day's 10:55 Sensex sweep of 83,300):
enter only when all four fire together, one attempt per level, no trade otherwise.

    python checklist.py nifty        (or sensex)

BUY (SELL is the mirror):
  1. SWEEP + FAST RECLAIM  a 1-minute low 15-40 Sensex points (0.018-0.048%; Nifty about 5-12) under the last 30
                           minutes' low, and a close back above it within 10 minutes (none deeper than that) -> the
                           entry is that close, 09:45-14:30.
  2. ORDER FLOW            the reclaim minute's estimated delta is positive (NIFTYBEES: buyers lifting the price).
  3. HEAVYWEIGHTS + BREADTH  3+ of HDFC Bank, Reliance, ICICI Bank, Infosys, TCS not down over the last 15 minutes,
                           and the Nifty Midcap 100 and Smallcap 100 both green on the day.
  4. RUNWAY                150+ Sensex points (0.18%; Nifty about 46) to the nearest overhead level: today's open, an
                           earlier swing high or broken swing low of the day, yesterday's high / low / close, the CPR.
Stop: the sweep's extreme -15 / -5 points. Target: that overhead level -15 / -5. Out by 15:15. One attempt per level,
one trade at a time. Costs 12 / 4 points. Rupees: the guardrail's fixed risk, Rs 7,000 a trade (result in R x 7,000).
Also each step on its own, to see what each condition adds; and a replay of 3 December 2026.
"""
import collections, json, os, sys
import levels_style as LS

NM, COST = LS.NM, LS.COST
CACHE = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '.cache')
BUF = {'nifty': 5, 'sensex': 15}[NM]
SW_MIN, SW_MAX, RUN = 15 / 83300, 40 / 83300, 150 / 83300
RISK_RS = 7000
HV = ('hdfcbank', 'reliance', 'icicibank', 'infy', 'tcs')

def mins(k):
    return int(k[11:13]) * 60 + int(k[14:16])

def load(name):
    out = collections.defaultdict(dict)
    files = ('niftybees_1m_old.json', 'niftybees_1m.json') if name == 'niftybees' else (f'heavy_{name}_1m.json' if name in HV else f'{name}_1m.json',)
    for f in files:
        for k, v in json.load(open(os.path.join(CACHE, f))).items():
            out[k[:10]][mins(k)] = v
    return out

DATA = {n: load(n) for n in ('niftybees', 'smallcap', 'midcap') + HV}

def prev_close(series, d):
    days = sorted(x for x in series if x < d)
    if not days:
        return None
    mm = series[days[-1]]
    return mm[max(mm)][3]

def signals(d, c1, data, cx):
    """-> list of trades (dicts) for one day: c1 = [(m, o, h, l, c)], data = {name: {minute: candle}} for that day."""
    out, used, free = [], set(), -1
    pc = {n: data.get(n + '_pc') for n in ('smallcap', 'midcap')}
    day_open = c1[0][1]
    piv_hi, piv_lo, broken = [], [], []
    for i in range(31, len(c1)):
        m = c1[i][0]
        if i >= 5:                                      # the day's swing points so far (a 5-minute pivot, 2 each side)
            k = i - 3
            if c1[k][2] == max(x[2] for x in c1[k - 2:k + 3]):
                piv_hi.append(c1[k][2])
            if c1[k][3] == min(x[3] for x in c1[k - 2:k + 3]):
                piv_lo.append(c1[k][3])
        if not (585 <= m <= 870) or i <= free:
            continue
        for side in (1, -1):
            w = c1[i - 30:i]
            lv = min(x[3] for x in w) if side > 0 else max(x[2] for x in w)
            key = (side, round(lv, 1))
            if key in used:
                continue
            pierce = (lv - c1[i][3]) if side > 0 else (c1[i][2] - lv)
            if pierce < lv * SW_MIN:
                continue
            used.add(key)                                # one attempt per level
            broken.append((side, lv))
            if pierce > lv * SW_MAX:
                continue
            ext, rec = (c1[i][3] if side > 0 else c1[i][2]), None
            for j in range(i, min(i + 11, len(c1))):
                ext = min(ext, c1[j][3]) if side > 0 else max(ext, c1[j][2])
                if (lv - ext if side > 0 else ext - lv) > lv * SW_MAX:
                    break
                if (c1[j][4] > lv) if side > 0 else (c1[j][4] < lv):
                    rec = j
                    break
            if rec is None or c1[rec][0] > 870:
                continue
            mr, e = c1[rec][0], c1[rec][4]
            t = dict(d=d, m=mr, side=side, e=e, lv=lv, ext=ext, sweep_m=m, checks={})
            # 2. order flow on the reclaim minute
            b = data['niftybees'].get(mr)
            t['checks']['delta'] = bool(b and b[1] > b[2] and side * (2 * b[3] - b[1] - b[2]) > 0)
            # 3. heavyweights not going against, breadth with it
            n_ok, have = 0, 0
            for h in HV:
                a, z = data[h].get(mr), data[h].get(mr - 15)
                if a and z:
                    have += 1
                    n_ok += side * (a[3] - z[3]) >= 0
            br = []
            for n in ('smallcap', 'midcap'):
                x = data[n].get(mr)
                br.append(bool(x and pc[n] and side * (x[3] - pc[n]) > 0))
            t['checks']['heavy'] = have == 5 and n_ok >= 3 and all(br)
            # 4. runway to the nearest level beyond the entry
            lv_all = [day_open, cx['yh'], cx['yl'], cx['yc'], cx['lv']['top'], cx['lv']['bot'], cx['lv']['p']] + \
                     (piv_hi if side > 0 else piv_lo) + [x for s_, x in broken if s_ == side and x != lv]
            ahead = [x for x in lv_all if side * (x - e) > e * 0.0002]
            near = min(ahead, key=lambda x: abs(x - e)) if ahead else e + side * e * 0.004
            t['run'] = abs(near - e)
            t['checks']['runway'] = t['run'] >= e * RUN
            t['tgt'] = near - side * BUF
            t['stp'] = ext - side * BUF
            # the trade
            risk = side * (e - t['stp'])
            if risk <= 0 or side * (t['tgt'] - e) <= 0:
                continue
            why, xm, px = 'time', None, None
            for x in c1[rec + 1:]:
                if (x[3] <= t['stp']) if side > 0 else (x[2] >= t['stp']):
                    why, xm, px = 'stop', x[0], t['stp']
                    break
                if (x[2] >= t['tgt']) if side > 0 else (x[3] <= t['tgt']):
                    why, xm, px = 'target', x[0], t['tgt']
                    break
                if x[0] >= 915:
                    why, xm, px = 'time', x[0], x[4]
                    break
            if px is None:
                xm, px = c1[-1][0], c1[-1][4]
            t.update(why=why, xm=xm, pts=side * (px - e) - COST, risk=risk)
            t['R'] = t['pts'] / risk
            out.append(t)
            if all(t['checks'].values()):
                free = next((k for k in range(len(c1)) if c1[k][0] >= xm), len(c1))
    return out

def day_data(d):
    out = {n: DATA[n].get(d, {}) for n in DATA}
    for n in ('smallcap', 'midcap'):
        out[n + '_pc'] = prev_close(DATA[n], d)
    return out

def line(ts, label):
    if not ts:
        return f"    {label:44} no trades"
    w = sum(t['pts'] > 0 for t in ts)
    R = sum(t['R'] for t in ts)
    return (f"    {label:44} {len(ts):4} trades  won {100 * w / len(ts):3.0f}%  {sum(t['pts'] for t in ts):+8.0f} pts  "
            f"{R:+6.1f} R  = Rs {R * RISK_RS:+10,.0f} at Rs {RISK_RS:,} risk a trade")

if __name__ == '__main__':
    days = [d for d in LS.DAYS if d >= '2023']
    allt = []
    for d in days:
        allt += signals(d, LS.sess[d], day_data(d), LS.CX[d])
    print(f"{NM.upper()} {days[0]} - {days[-1]}: sweeps of the 30-minute low / high reclaimed within 10 minutes")
    steps = (('1. sweep + fast reclaim only', ()), ('1 + 2 order flow', ('delta',)), ('1 + 3 heavyweights / breadth', ('heavy',)),
             ('1 + 4 runway', ('runway',)), ('ALL FOUR (the checklist)', ('delta', 'heavy', 'runway')))
    for per, f in (('2023-2025', lambda d: d < '2026'), ('2026', lambda d: d >= '2026'), ('last 3 months (Sep-Dec 2026)', lambda d: d >= '2026-09')):
        print(f"\n  {per}:")
        for lab, need in steps:
            print(line([t for t in allt if f(t['d']) and all(t['checks'][k] for k in need)], lab))
        full = [t for t in allt if f(t['d']) and all(t['checks'].values())]
        for sd, nm in ((1, 'BUY'), (-1, 'SELL')):
            print(line([t for t in full if t['side'] == sd], f"   all four, {nm} only"))
    full = [t for t in allt if all(t['checks'].values())]
    by = collections.defaultdict(list)
    for t in full:
        by[t['d'][:4]].append(t['R'])
    print("\n  all four, by year (R): " + '  '.join(f"{y}: {len(v)} tr {sum(v):+.1f} R" for y, v in sorted(by.items())))
    print("\n  all four, the trades of the last 3 months:")
    for t in [t for t in full if t['d'] >= '2026-09']:
        print(f"    {t['d']} {t['m'] // 60:02d}:{t['m'] % 60:02d} {'BUY ' if t['side'] > 0 else 'SELL'} at {t['e']:,.2f} (swept {t['lv']:,.2f} to "
              f"{t['ext']:,.2f}) stop {t['stp']:,.0f} target {t['tgt']:,.0f} -> {t['why']} {t['xm'] // 60:02d}:{t['xm'] % 60:02d} {t['pts']:+.0f} pts ({t['R']:+.2f} R)")

    # replay of 3 December 2026 (today's candles from ../.cache/today_2026-12-03.json)
    p = os.path.join(CACHE, 'today_2026-12-03.json')
    if os.path.exists(p):
        td = json.load(open(p))
        d = '2026-12-03'
        c1 = [(mins(k),) + tuple(v[:4]) for k, v in sorted(td[NM].items())]
        data = {n: {mins(k): v for k, v in td[n].items()} for n in ('niftybees', 'smallcap', 'midcap') + HV}
        for n in ('smallcap', 'midcap'):
            data[n + '_pc'] = prev_close(DATA[n], d)
        dl = json.load(open(os.path.join(CACHE, f'{NM}_daily.json')))
        pv = dl['2026-12-02']
        H, L, Cl = pv[2], pv[3], pv[4]
        P = (H + L + Cl) / 3
        bc, tc = (H + L) / 2, 2 * P - (H + L) / 2
        cx = dict(yh=H, yl=L, yc=Cl, lv=dict(p=P, top=max(tc, bc), bot=min(tc, bc)))
        print(f"\n  REPLAY {d} (candles to {c1[-1][0] // 60:02d}:{c1[-1][0] % 60:02d}): every sweep + fast reclaim and its checks")
        for t in signals(d, c1, data, cx):
            ck = ', '.join(f"{k} {'yes' if v else 'NO'}" for k, v in t['checks'].items())
            print(f"    {t['m'] // 60:02d}:{t['m'] % 60:02d} {'BUY ' if t['side'] > 0 else 'SELL'} at {t['e']:,.2f} (swept {t['lv']:,.2f} to {t['ext']:,.2f} at "
                  f"{t['sweep_m'] // 60:02d}:{t['sweep_m'] % 60:02d}; room {t['run']:.0f} pts): {ck} -> "
                  f"{'TAKEN' if all(t['checks'].values()) else 'no trade'}; would have been {t['why']} {t['pts']:+.0f} pts")
