"""The option-seller box (asked on 2 December 2026, with a note on that day's 2:15 pm Sensex sweep): trade the edges of
the range option writers defend, never its middle; sweeps of a wall that snap back; the 2:15-2:52 pm short-covering
window; wall defence / capitulation from the change in OI; a chop kill-switch from the ATM straddle; breadth.

    python seller_box.py nifty        (or sensex)

Rules as given (points: Nifty / Sensex):
  MAP_BOX        support = the strike with the most put OI at or below price, resistance = the most call OI at or above
                 (ATM +/- 8 strikes). Price in the middle 50% of the box -> no trade (THETA_TRAP).
  DETECT_SWEEP   from 09:45: a 1-minute low 0.03%-0.12% under the support wall (or the last 30 minutes' low) and a close
                 back above it within that candle or the next 3 (none going deeper than 0.12%) -> BUY at that close
                 (mirror -> SELL). Each level once a day; one trade at a time.
                 Stop: the sweep's extreme -5 / -15 (at most 40 / 120 away). Target: resistance -5 / -15 (SELL: support
                 +5 / +15), at least as far as the stop (1R) unless said otherwise. Out by 14:52 (MIS cut-off).
  LIVE OI        (the days the alert program recorded the chain every minute, from 21 October 2026): the walls of that
                 minute; BUY only if the put OI at the support wall did not fall in the last 15 minutes and the PCR rose
                 (SELL: call OI at resistance not falling, PCR fell); no entries while the ATM straddle lost 5%+ in an
                 hour with price inside a 0.25% range (chop kill-switch); near resistance (within 0.05%): call OI up 3%+
                 in 10 minutes -> out (wall defended); price 0.08% above it with call OI down 3%+ in 10 minutes -> keep,
                 stop to the wall, target the next wall (gamma squeeze).
                 The option result: the at-the-money call (BUY) / put (SELL) bought at the recorded price right after
                 the entry candle and sold at the one right after the exit candle, x the lot (65 / 20).
  CLOCK          a fall from 12:30 to 14:15 of 0.25%+ -> BUY at 14:15, out at the resistance wall -5 / -15 or 14:52;
                 stop the low since 12:30 -5 / -15 (mirror for a rise -> SELL). Alone, and only with a sweep 13:45-14:15.
  BREADTH        the index 0.8%+ below yesterday's close while the Nifty Smallcap 100 is 0.2%+ above its own -> BUY
                 (the first minute from 09:45), out at 14:52 or 15:25.
  THE APP'S CALLS  the calls the app actually gave (its history, ../.cache/app_history.json): those before 09:45, those
                 in the middle of the box, against the PCR's 30-minute change.

Walls from the evening before (the exchanges' bhavcopy, fetch_strikes.py) for the 3 months to 2 December 2026 and
2025-2026; from the live chain on the recorded days. Costs 4 / 12 points a trade; a candle reaching both the stop and
the target counts as the stop.
"""
import collections, datetime as dt, glob, json, os, statistics as st, sys, time

NM = (sys.argv[1] if len(sys.argv) > 1 else 'nifty').lower()
SYM = NM.upper()
CACHE = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '.cache')
STEP, BUF, CAP, COST, LOT = {'nifty': (50, 5, 40, 4, 65), 'sensex': (100, 15, 120, 12, 20)}[NM]
NEAR = 8                                     # strikes each side of the money
FROM3M = '2026-09-01'
START, LAST_IN, OUT = 585, 891, 892          # 09:45 first entry, 14:51 the last, out at 14:52 (minutes from midnight)

def jload(p):
    for k in range(5):
        try:
            return json.load(open(p))
        except (ValueError, OSError):
            time.sleep(2)
    return {}

def candles(name):
    by = collections.defaultdict(list)
    raw = jload(os.path.join(CACHE, f'{name}_1m.json'))
    for k in sorted(raw):
        v = raw[k]
        by[k[:10]].append((int(k[11:13]) * 60 + int(k[14:16]), v[0], v[1], v[2], v[3]) + ((v[4],) if len(v) > 4 else ()))
    return by

C1 = candles(NM)
SMALL = candles('smallcap')
BEES = {}
if NM == 'nifty':
    for f in ('niftybees_1m_old.json', 'niftybees_1m.json'):
        for k, v in jload(os.path.join(CACHE, f)).items():
            if len(v) > 4:
                BEES[(k[:10], int(k[11:13]) * 60 + int(k[14:16]))] = v[4]
DAILY = jload(os.path.join(CACHE, f'{NM}_daily.json'))
DAYS = sorted(d for d in C1 if len(C1[d]) > 300)
PREV = {d: DAYS[k - 1] for k, d in enumerate(DAYS) if k}
STK = jload(os.path.join(CACHE, f'strikes_{NM}.json'))

def eod_chain(d):
    """{strike: (call OI, put OI)} of the nearest expiry, from the evening before day d; or None."""
    p = PREV.get(d)
    x = STK.get(p) if p else None
    if not x:
        return None
    ex = sorted(x)[0]
    return {float(k): (v[0], v[1]) for k, v in x[ex].items()}

def walls(chain, px):
    """(support, resistance) from {strike: (call OI, put OI)} around price px."""
    if not chain:
        return None, None
    atm = round(px / STEP) * STEP
    ks = [k for k in chain if abs(k - atm) <= NEAR * STEP]
    below = [k for k in ks if k <= px and chain[k][1]]
    above = [k for k in ks if k >= px and chain[k][0]]
    s = max(below, key=lambda k: chain[k][1]) if below else None
    r = max(above, key=lambda k: chain[k][0]) if above else None
    return s, r

def middle(s, r, px):
    return s is not None and r is not None and r > s and 0.25 <= (px - s) / (r - s) <= 0.75

# ---------------- the recorded chain (live OI) ----------------
REC = {}
for f in sorted(glob.glob(os.path.join(CACHE, 'oi_rec', f'*-{NM}.jsonl'))):
    d = os.path.basename(f)[:10]
    rows = {}
    for line in open(f):
        try:
            r = json.loads(line)
        except ValueError:
            continue
        rows[r['m']] = r
    if len(rows) > 300:
        REC[d] = rows

def rec_at(d, m, back=0):
    """The recorded chain at minute m - back (or the closest minute before it, within 3)."""
    rows = REC.get(d, {})
    for k in range(4):
        r = rows.get(m - back - k)
        if r:
            return r
    return None

def rec_chain(r):
    return {k[0]: (k[1] or 0, k[3] or 0) for k in r['k']} if r else None

def ltp(d, m, strike, kind):
    for k in range(4):
        r = REC.get(d, {}).get(m + k)
        if r:
            for row in r['k']:
                if row[0] == strike:
                    return row[2] if kind == 'CE' else row[4]
    return None

def straddle(r):
    atm = min(r['k'], key=lambda row: abs(row[0] - r['spot']))
    return (atm[2] or 0) + (atm[4] or 0) if atm[2] and atm[4] else None

def oi_at(r, strike, kind):
    for row in (r['k'] if r else []):
        if row[0] == strike:
            return row[1] if kind == 'CE' else row[3]
    return None

# ---------------- sweeps ----------------
def sweeps(d, levels):
    """levels(i) -> [(level, side, tag)] known before candle i. -> signals (candle index, side, entry, extreme, level, tag)."""
    c1, out, used = C1[d], [], set()
    for i in range(1, len(c1)):
        if not (START <= c1[i][0] <= LAST_IN):
            continue
        for lv, side, tag in levels(i):
            if lv is None:
                continue
            key = (tag, round(lv, 1), side)
            if key in used:
                continue
            dmin, dmax = lv * 0.0003, lv * 0.0012
            pierce = (lv - c1[i][3]) if side > 0 else (c1[i][2] - lv)
            if pierce < dmin:
                continue
            if pierce > dmax:
                used.add(key)                        # a real break, not a sweep
                continue
            ext = c1[i][3] if side > 0 else c1[i][2]
            for j in range(i, min(i + 4, len(c1))):
                ext = min(ext, c1[j][3]) if side > 0 else max(ext, c1[j][2])
                if (lv - ext if side > 0 else ext - lv) > dmax:
                    break
                if (c1[j][4] > lv) if side > 0 else (c1[j][4] < lv):
                    if c1[j][0] <= LAST_IN:
                        out.append(dict(j=j, i=i, side=side, e=c1[j][4], ext=ext, lv=lv, tag=tag))
                    break
            used.add(key)
    return out

def eod_levels(d, which):
    ch, c1 = eod_chain(d), C1[d]
    def f(i):
        px = c1[i - 1][4]
        out = []
        if which in ('wall', 'both'):
            s, r = walls(ch, px)
            out += [(s, 1, 'wall'), (r, -1, 'wall')]
        if which in ('30m', 'both') and i >= 30:
            out += [(min(x[3] for x in c1[i - 30:i]), 1, '30m'), (max(x[2] for x in c1[i - 30:i]), -1, '30m')]
        return out
    return f

def live_levels(d, which):
    c1 = C1[d]
    def f(i):
        px = c1[i - 1][4]
        r = rec_at(d, c1[i - 1][0])
        out = []
        if which in ('wall', 'both') and r:
            s, rr = walls(rec_chain(r), px)
            out += [(s, 1, 'wall'), (rr, -1, 'wall')]
        if which in ('30m', 'both') and i >= 30:
            out += [(min(x[3] for x in c1[i - 30:i]), 1, '30m'), (max(x[2] for x in c1[i - 30:i]), -1, '30m')]
        return out
    return f

def walk(d, j, side, e, stp, tgt, live=False, wall=None):
    """From the candle after j: -> (why, exit minute, points before costs, exit price)."""
    c1 = C1[d]
    for k in range(j + 1, len(c1)):
        m, o, h, l, c = c1[k][:5]
        if (l <= stp) if side > 0 else (h >= stp):
            return 'stop', m, side * (stp - e), stp
        if (h >= tgt) if side > 0 else (l <= tgt):
            return 'target', m, side * (tgt - e), tgt
        if live and wall:
            r0, r10 = rec_at(d, m), rec_at(d, m, 10)
            kind = 'CE' if side > 0 else 'PE'
            a, b = oi_at(r0, wall, kind), oi_at(r10, wall, kind)
            if a and b:
                ch = (a - b) / b
                near = abs(c - wall) <= wall * 0.0005
                through = side * (c - wall) >= wall * 0.0008
                if near and ch >= 0.03:
                    return 'wall held', m, side * (c - e), c
                if through and ch <= -0.03:
                    nxt = walls(rec_chain(r0), c)
                    stp = wall
                    tgt = (nxt[1] - side * BUF) if side > 0 and nxt[1] and nxt[1] > c else \
                          (nxt[0] + BUF) if side < 0 and nxt[0] and nxt[0] < c else tgt
                    wall = None                       # trail from here: stop at the old wall
        if m >= OUT - 1:
            return 'time', m + 1, side * (c - e), c
    m, o, h, l, c = c1[-1][:5]
    return 'time', m, side * (c - e), c

def trades(sigs, d, rr=1.0, live=False, need=None):
    """One at a time: -> list of trade dicts."""
    out, free = [], -1
    c1 = C1[d]
    for s in sorted(sigs, key=lambda x: x['j']):
        if s['j'] <= free:
            continue
        side, e, j = s['side'], s['e'], s['j']
        m = c1[j][0]
        stp = s['ext'] - side * BUF
        risk = side * (e - stp)
        if risk <= 0 or risk > CAP:
            continue
        if live:
            r = rec_at(d, m)
            ch = rec_chain(r)
        else:
            ch = eod_chain(d)
        sw, rw = walls(ch, e)
        if middle(sw, rw, e):
            continue
        tgt = (rw - BUF) if side > 0 and rw else (sw + BUF) if side < 0 and sw else None
        if tgt is None or side * (tgt - e) <= 0 or side * (tgt - e) < rr * risk:
            continue
        if need and not need(d, m, side, sw, rw):
            continue
        why, xm, pts, xp = walk(d, j, side, e, stp, tgt, live, rw if side > 0 else sw)
        t = dict(d=d, m=m, side=side, e=e, stp=stp, tgt=tgt, why=why, xm=xm, pts=pts - COST, tag=s['tag'], lv=s['lv'], risk=risk)
        if live:
            k = round(e / STEP) * STEP
            kind = 'CE' if side > 0 else 'PE'
            # the recorder's row for minute m holds the prices at the close of candle m - 1
            a, b = ltp(d, m + 1, k, kind), ltp(d, xm if why == 'time' else xm + 1, k, kind)
            t['opt'] = (k, kind, a, b, round((b - a) * LOT) if a and b else None)
        out.append(t)
        free = next((k for k in range(len(c1)) if c1[k][0] >= xm), len(c1))
    return out

def summary(ts, label):
    if not ts:
        return f"  {label:46} no trades"
    w = sum(t['pts'] > 0 for t in ts)
    line = f"  {label:46} {len(ts):3} trades  won {100 * w / len(ts):3.0f}%  {sum(t['pts'] for t in ts):+8.0f} points"
    opt = [t['opt'][4] for t in ts if t.get('opt') and t['opt'][4] is not None]
    if opt:
        line += f"  | options: {len(opt)} priced, {sum(x > 0 for x in opt)} won, Rs {sum(opt):+,.0f}"
    return line

def by_month(ts):
    g = collections.defaultdict(list)
    for t in ts:
        g[t['d'][:7]].append(t['pts'])
    return '  '.join(f"{k}: {len(v)} tr {sum(v):+.0f}" for k, v in sorted(g.items()))

def show(ts, n=200):
    for t in ts[:n]:
        o = t.get('opt')
        os_ = f"  {o[0]:.0f} {o[1]} {o[2]} -> {o[3]}: Rs {o[4]:+,}" if o and o[4] is not None else ''
        print(f"    {t['d']} {t['m'] // 60:02d}:{t['m'] % 60:02d} {'BUY ' if t['side'] > 0 else 'SELL'} {t['tag']:4} at {t['e']:,.2f} "
              f"stop {t['stp']:,.0f} target {t['tgt']:,.0f} -> {t['why']} {t['xm'] // 60:02d}:{t['xm'] % 60:02d} {t['pts']:+.0f}{os_}")

# ---------------- clock and breadth (need no OI) ----------------
def at(c1, m):
    return next((x for x in c1 if x[0] >= m), None)

def clock_trades(days, need_sweep=False):
    out = []
    for d in days:
        c1 = C1[d]
        a, b = at(c1, 750), at(c1, 855)
        if not a or not b:
            continue
        leg = (b[4] - a[4]) / a[4]
        if abs(leg) < 0.0025:
            continue
        side = 1 if leg < 0 else -1
        seg = [x for x in c1 if 750 <= x[0] <= 855]
        ext = min(x[3] for x in seg) if side > 0 else max(x[2] for x in seg)
        if need_sweep:
            sg = [s for s in sweeps(d, eod_levels(d, 'both') if eod_chain(d) else eod_levels(d, '30m')) if s['side'] == side and 825 <= C1[d][s['j']][0] <= 855]
            if not sg:
                continue
        e = b[4]
        stp = ext - side * BUF
        ch = eod_chain(d)
        sw, rw = walls(ch, e)
        tgt = (rw - BUF) if side > 0 and rw else (sw + BUF) if side < 0 and sw else e + side * 10 ** 6
        if side * (tgt - e) <= 0:
            tgt = e + side * 10 ** 6
        j = c1.index(b)
        why, xm, pts, xp = walk(d, j, side, e, stp, tgt)
        out.append(dict(d=d, m=b[0], side=side, e=e, stp=stp, tgt=tgt, why=why, xm=xm, pts=pts - COST, tag='clk', lv=0, risk=side * (e - stp)))
    return out

def breadth_trades(days, idx_th=-0.008, sm_th=0.002, out_m=OUT - 1):
    out = []
    for d in days:
        p = PREV.get(d)
        if not p or p not in DAILY or d not in SMALL:
            continue
        yc = DAILY[p][4]
        sp = [x for x in SMALL.get(p, [])]
        if not sp:
            continue
        syc = sp[-1][4]
        sm = {x[0]: x[4] for x in SMALL[d]}
        for j, x in enumerate(C1[d]):
            if not (START <= x[0] <= LAST_IN) or x[0] not in sm:
                continue
            if (x[4] - yc) / yc <= idx_th and (sm[x[0]] - syc) / syc >= sm_th:
                c1 = C1[d]
                e = x[4]
                xx = next((y for y in c1 if y[0] >= out_m), c1[-1])
                out.append(dict(d=d, m=x[0], side=1, e=e, stp=0, tgt=0, why='time', xm=xx[0], pts=xx[4] - e - COST, tag='brd', lv=0, risk=0))
                break
    return out

# ---------------- the app's own calls ----------------
def app_calls():
    h = jload(os.path.join(CACHE, 'app_history.json'))
    return [c for c in h.get('calls', []) if c['index'] == SYM]

def pcr_change(d, m, back=30):
    a, b = rec_at(d, m), rec_at(d, m, back)
    return (a['pcr'] - b['pcr']) if a and b and a.get('pcr') and b.get('pcr') else None

if __name__ == '__main__':
    d3 = [d for d in DAYS if d >= FROM3M and eod_chain(d)]
    d25 = [d for d in DAYS if '2025' <= d < FROM3M and eod_chain(d)]
    dall = [d for d in DAYS if d >= '2023']
    print(f"{SYM}: last 3 months {d3[0]} - {d3[-1]} ({len(d3)} sessions with the walls); earlier with walls: {len(d25)} sessions"
          f" (2025 - August 2026); recorded live chain: {len(REC)} sessions ({min(REC) if REC else '-'} - {max(REC) if REC else '-'})")

    print("\n1. SWEEPS OF THE BOX EDGES (walls from the evening before)")
    res = {}
    for which in ('wall', '30m', 'both'):
        for rr in (1.0, 0.0):
            for per, days in (('3m', d3), ('2025-Aug 2026', d25)):
                ts = [t for d in days for t in trades(sweeps(d, eod_levels(d, which)), d, rr)]
                res[(which, rr, per)] = ts
                print(summary(ts, f"{which:4} sweeps, target >= {rr:g}R, {per}"))
    best = res[('both', 1.0, '3m')]
    print("   by month (both, 1R, 3 months): " + by_month(best))
    print("   by month (both, 1R, 2025-Aug 2026): " + by_month(res[('both', 1.0, '2025-Aug 2026')]))
    if NM == 'nifty':
        def vol_ok(d, m, side, sw, rw):
            v = BEES.get((d, m)); avg = [BEES.get((d, m - k)) for k in range(2, 32)]
            avg = [x for x in avg if x]
            return v and avg and v >= 1.5 * st.mean(avg)
        for per, days in (('3m', d3), ('2025-Aug 2026', d25)):
            ts = [t for d in days for t in trades(sweeps(d, eod_levels(d, 'both')), d, 1.0, need=vol_ok)]
            print(summary(ts, f"both + NIFTYBEES volume 1.5x, {per}"))

    print("\n2. LIVE OI (the recorded days): sweeps with the OI / PCR checks, the chop kill-switch and the wall decision")
    def oi_ok(d, m, side, sw, rw):
        r0, r15 = rec_at(d, m), rec_at(d, m, 15)
        if not (r0 and r15):
            return False
        wall, kind = (sw, 'PE') if side > 0 else (rw, 'CE')
        a, b = oi_at(r0, wall, kind), oi_at(r15, wall, kind)
        dp = (r0['pcr'] or 0) - (r15['pcr'] or 0)
        return a is not None and b is not None and a >= b and (dp > 0 if side > 0 else dp < 0)
    def not_chop(d, m, side, sw, rw):
        r0, r60 = rec_at(d, m), rec_at(d, m, 60)
        if not (r0 and r60):
            return True
        s0, s60 = straddle(r0), straddle(r60)
        c1 = [x for x in C1[d] if m - 60 <= x[0] < m]
        rng = (max(x[2] for x in c1) - min(x[3] for x in c1)) / c1[-1][4] if c1 else 1
        return not (s0 and s60 and (s0 - s60) / s60 <= -0.05 and rng <= 0.0025)
    both_ok = lambda *a: oi_ok(*a) and not_chop(*a)
    rdays = sorted(REC)
    live = {}
    for which in ('wall', 'both'):
        for nm_, need in (('no OI check', None), ('OI / PCR check', oi_ok), ('OI / PCR + chop kill-switch', both_ok)):
            ts = [t for d in rdays if d in C1 for t in trades(sweeps(d, live_levels(d, which)), d, 1.0, live=True, need=need)]
            live[(which, nm_)] = ts
            print(summary(ts, f"{which:4} sweeps, {nm_}"))
    ts = [t for d in rdays if d in C1 for t in trades(sweeps(d, eod_levels(d, 'both')), d, 1.0)]
    print(summary(ts, "the same days, walls from the evening before"))

    print("\n3. CLOCK: a 0.25%+ move 12:30 -> 14:15, the other way to 14:52")
    for per, days in (('3m', [d for d in DAYS if d >= FROM3M]), ('2023-Aug 2026', [d for d in dall if d < FROM3M])):
        ts = clock_trades(days)
        print(summary(ts, f"clock alone, {per}") + f"   (BUY {sum(t['side'] > 0 for t in ts)}, SELL {sum(t['side'] < 0 for t in ts)})")
        for sd, nm_ in ((1, 'BUY after a fall'), (-1, 'SELL after a rise')):
            print(summary([t for t in ts if t['side'] == sd], f"   {nm_}"))
    for per, days in (('3m', d3), ('2025-Aug 2026', d25)):
        print(summary(clock_trades(days, True), f"clock + a sweep 13:45-14:15, {per}"))

    print("\n4. BREADTH: index 0.8%+ down, Smallcap 100 0.2%+ up -> BUY")
    for per, days in (('3m', [d for d in DAYS if d >= FROM3M]), ('2023-Aug 2026', [d for d in dall if d < FROM3M])):
        for ith, sth in ((-0.008, 0.002), (-0.005, 0.0)):
            for om, lab in ((OUT - 1, '14:52'), (925, '15:25')):
                print(summary(breadth_trades(days, ith, sth, om), f"index {ith:+.1%} smallcap {sth:+.1%}, out {lab}, {per}"))

    print("\n5. THE APP'S CALLS (its history) by the box rules: success % (the app's own measure) and points")
    def tm(c):
        return int(c['time'][:2]) * 60 + int(c['time'][3:5])
    for per, f in (('Jan-Aug 2026', lambda d: d < FROM3M), ('Sep-Dec 2026', lambda d: d >= FROM3M)):
        cs = [c for c in app_calls() if f(c['d']) and eod_chain(c['d'])]
        groups = collections.defaultdict(list)
        for c in cs:
            m = tm(c)
            sw, rw = walls(eod_chain(c['d']), c['entry'])
            side = 1 if c['side'] == 'BUY' else -1
            groups['all'].append(c)
            groups['before 09:45' if m < 585 else 'from 09:45'].append(c)
            groups['middle of the box' if middle(sw, rw, c['entry']) else 'at an edge / outside'].append(c)
            if sw and rw and rw > sw:
                pos = (c['entry'] - sw) / (rw - sw)
                groups["BUY low in the box / SELL high" if (pos < 0.5) == (side > 0) else 'BUY high in the box / SELL low'].append(c)
            dp = pcr_change(c['d'], m)
            if dp is not None:
                groups['PCR 30m change with the call' if dp * side > 0 else 'PCR 30m change against the call'].append(c)
        print(f"  {per}:")
        for k in ('all', 'before 09:45', 'from 09:45', 'middle of the box', 'at an edge / outside', 'BUY low in the box / SELL high',
                  'BUY high in the box / SELL low', 'PCR 30m change with the call', 'PCR 30m change against the call'):
            v = groups.get(k, [])
            if v:
                print(f"    {k:42} {len(v):3} calls  success {100 * sum(c['success'] for c in v) / len(v):3.0f}%  {sum(c['pts'] for c in v):+8.0f} points")

    print("\n6. TRADES, last 3 months (sweeps of both levels, 1R; walls from the evening before):")
    show(best)
    print("\n   live-OI trades (both, OI / PCR + chop kill-switch):")
    show(live[('both', 'OI / PCR + chop kill-switch')])

    day = sys.argv[2] if len(sys.argv) > 2 else (max(REC) if REC else None)
    if day in REC and day in C1:
        print(f"\n7. REPLAY {day} 13:30 - 15:00 (live chain): what the box rules said")
        cm = {x[0]: x for x in C1[day]}
        for m in range(810, 905, 5):
            x, r, r30, r60 = cm.get(m), rec_at(day, m + 1), rec_at(day, m + 1, 30), rec_at(day, m + 1, 60)
            if not (x and r and r30 and r60 and straddle(r) and straddle(r60)):
                continue
            sw, rw = walls(rec_chain(r), x[4])
            pos = (x[4] - sw) / (rw - sw) if sw and rw and rw > sw else None
            s0, s60 = straddle(r), straddle(r60) if r60 else None
            seg = [y for y in C1[day] if m - 60 <= y[0] <= m]
            rng = (max(y[2] for y in seg) - min(y[3] for y in seg)) / x[4]
            chop = s0 and s60 and (s0 - s60) / s60 <= -0.05 and rng <= 0.0025
            print(f"  {m // 60:02d}:{m % 60:02d} close {x[4]:,.2f}  box {sw:,.0f} - {rw:,.0f} at {pos:.0%}"
                  f" {'MIDDLE' if pos is not None and 0.25 <= pos <= 0.75 else 'EDGE'}  PCR {r['pcr']} (30m {r['pcr'] - r30['pcr']:+.2f})"
                  f"  straddle {s0:,.0f} (1h {(s0 - s60) / s60:+.1%})  range 1h {rng:.2%}{'  CHOP' if chop else ''}")
        for which in ('wall', '30m'):
            sg = sweeps(day, live_levels(day, which))
            print(f"  sweeps of the {which} level that day: " + ('; '.join(
                f"{C1[day][s_['j']][0] // 60:02d}:{C1[day][s_['j']][0] % 60:02d} {'BUY' if s_['side'] > 0 else 'SELL'} (level {s_['lv']:,.2f}, "
                f"went to {s_['ext']:,.2f})" for s_ in sg) or 'none'))
