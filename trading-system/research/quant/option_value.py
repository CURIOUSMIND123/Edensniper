"""The real value of an option (asked on 8 December 2026: "math of real value of option, right buy and right booking",
"option sellers"). The option chains the server recorded every minute from 21 October 2026 (../.cache/oi_rec): every
5 minutes 09:30-14:30, the at-the-money call and put, their implied volatility (Black-Scholes, as the Flow screen
works it out) against how much the index had really been moving (the last 15 / 60 minutes' 1-minute moves,
annualised). Then what the at-the-money straddle (call + put, no view on direction) and the in-the-money options
(0.65 delta) were worth 15 / 30 / 60 minutes later, at their recorded prices. If the option math is right, options
bought when they were cheap against the real movement gain, and the ones bought when dear lose.

    python option_value.py nifty        (or sensex)
"""
import collections, datetime as dt, glob, json, math, os, statistics as st, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'alerts'))
import flow as F

NM = (sys.argv[1] if len(sys.argv) > 1 else 'nifty').lower()
CACHE = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '.cache')
raw = json.load(open(os.path.join(CACHE, f'{NM}_1m.json')))
C1 = collections.defaultdict(dict)
for k, v in raw.items():
    C1[k[:10]][int(k[11:13]) * 60 + int(k[14:16])] = v
REC = {}
for f in sorted(glob.glob(os.path.join(CACHE, 'oi_rec', f'*-{NM}.jsonl'))):
    rows = {}
    for line in open(f):
        try:
            r = json.loads(line)
            rows[r['m']] = r
        except ValueError:
            pass
    REC[os.path.basename(f)[:10]] = rows

def at(d, m):
    """the chain at the close of minute m (row m+1 holds the prices at the close of minute m)"""
    return REC[d].get(m + 1) or REC[d].get(m + 2)

def px(r, k, call):
    for K, coi, cl, poi, pl in r['k']:
        if K == k:
            return cl if call else pl
    return None

def years(d, m, exp):
    t = dt.datetime.fromisoformat(f"{d}T{m // 60:02d}:{m % 60:02d}:00+05:30")
    return max((dt.datetime.fromisoformat(exp + 'T15:30:00+05:30') - t).total_seconds(), 600) / (365 * 86400)

OUT = []
for d in sorted(REC):
    c = C1.get(d)
    if not c or len(c) < 300:
        continue
    for m in range(570, 871, 5):
        r = at(d, m)
        if not r or m - 60 not in c:
            continue
        S, T = r['spot'], years(d, m, r['expiry'])
        ks = sorted(x[0] for x in r['k'])
        atm = min(ks, key=lambda k: abs(k - S))
        cp, pp = px(r, atm, True), px(r, atm, False)
        if not cp or not pp:
            continue
        ivs = [v for v in (F.implied(cp, S, atm, T, True), F.implied(pp, S, atm, T, False)) if v]
        if not ivs:
            continue
        iv = sum(ivs) / len(ivs)
        cl = [c[x][3] for x in range(m - 60, m + 1) if x in c]
        rv60, rv15 = F.rv(cl), F.rv(cl[-16:])
        # the in-the-money (0.65 delta) call and put
        itm = {}
        for call in (True, False):
            best = None
            for k in ks:
                p_ = px(r, k, call)
                v = F.implied(p_, S, k, T, call) if p_ else None
                if v:
                    dl = abs(F.delta(S, k, T, v, call))
                    if best is None or abs(dl - 0.65) < abs(best[1] - 0.65):
                        best = (k, dl, p_)
            itm[call] = best
        row = dict(d=d, m=m, S=S, iv=iv, rv60=rv60, rv15=rv15, expiry_day=r['expiry'] == d, strad=cp + pp, T=T)
        for h in (15, 30, 60):
            r2 = at(d, m + h)
            if not r2:
                continue
            c2, p2 = px(r2, atm, True), px(r2, atm, False)
            if c2 and p2:
                row[f's{h}'] = (c2 + p2) / (cp + pp) - 1
            row[f'mv{h}'] = r2['spot'] - S
            for call in (True, False):
                b = itm[call]
                if b:
                    q = px(r2, b[0], call)
                    if q:
                        row[f"{'c' if call else 'p'}{h}"] = q / b[2] - 1
        # what the straddle "costs" in index points for an hour, and what an hour really moved
        row['implied_hour'] = S * iv * math.sqrt(1 / (252 * 6.25))
        if m + 60 in c:
            seg = [c[x] for x in range(m + 1, m + 61) if x in c]
            row['moved_hour'] = abs(c[m + 60][3] - S)
            row['range_hour'] = max(x[1] for x in seg) - min(x[2] for x in seg)
        OUT.append(row)

def avg(xs):
    xs = [x for x in xs if x is not None]
    return (f"{100 * st.mean(xs):+5.1f}% (median {100 * st.median(xs):+5.1f}%, gained {100 * sum(x > 0 for x in xs) / len(xs):3.0f}%, {len(xs):4})"
            if xs else '-')

if __name__ == '__main__':
    days = sorted({r['d'] for r in OUT})
    print(f"{NM.upper()}: {len(days)} days {days[0]} - {days[-1]}, {len(OUT)} moments (every 5 minutes 09:30-14:30)")
    hx = [r for r in OUT if 'moved_hour' in r]
    print(f"  options priced for a move of {st.median(r['implied_hour'] for r in hx):.0f} pts an hour (1 sd, median); "
          f"the index really moved {st.median(r['moved_hour'] for r in hx):.0f} pts from start to end of the hour (median; "
          f"x1.25 = {st.median(r['moved_hour'] for r in hx) * 1.25:.0f} is the matching 1 sd), range {st.median(r['range_hour'] for r in hx):.0f}")
    print(f"  implied volatility median {100 * st.median(r['iv'] for r in OUT):.1f}%, real (last hour) median {100 * st.median(r['rv60'] for r in OUT if r['rv60']):.1f}%")
    print("\n  buying the at-the-money straddle (call + put), what it was worth later")
    for h in (15, 30, 60):
        print(f"    after {h:2} min: all {avg([r.get(f's{h}') for r in OUT])}")
    print("\n  by how cheap the options were: real movement (last 60 min) / implied volatility, thirds")
    xs = sorted([r for r in OUT if r['rv60']], key=lambda r: r['rv60'] / r['iv'])
    n = len(xs)
    for nm_, part in (('dearest third', xs[:n // 3]), ('middle', xs[n // 3:2 * n // 3]), ('cheapest third', xs[2 * n // 3:])):
        lo, hi = part[0]['rv60'] / part[0]['iv'], part[-1]['rv60'] / part[-1]['iv']
        print(f"    {nm_:15} (ratio {lo:.2f}-{hi:.2f}): straddle after 30 min {avg([r.get('s30') for r in part])}; after 60 {avg([r.get('s60') for r in part])}")
    xs = sorted([r for r in OUT if r['rv15']], key=lambda r: r['rv15'] / r['iv'])
    n = len(xs)
    print("    (the same with the last 15 minutes, as the Flow screen's 'edge')")
    for nm_, part in (('dearest third', xs[:n // 3]), ('middle', xs[n // 3:2 * n // 3]), ('cheapest third', xs[2 * n // 3:])):
        lo, hi = part[0]['rv15'] / part[0]['iv'], part[-1]['rv15'] / part[-1]['iv']
        print(f"    {nm_:15} (ratio {lo:.2f}-{hi:.2f}): straddle after 30 min {avg([r.get('s30') for r in part])}; after 60 {avg([r.get('s60') for r in part])}")
    print("\n  expiry day / other days: straddle after 30 / 60 min")
    for tag, f in (('expiry day', lambda r: r['expiry_day']), ('other days', lambda r: not r['expiry_day'])):
        part = [r for r in OUT if f(r)]
        print(f"    {tag:11}: {avg([r.get('s30') for r in part])} / {avg([r.get('s60') for r in part])}")
    print("\n  the in-the-money (0.65 delta) option, bought when the index then went the right way by at least 0.15% in the 30 minutes")
    for call, tag in ((True, 'call'), (False, 'put')):
        k = 'c30' if call else 'p30'
        good = [r[k] for r in OUT if k in r and r.get('mv30') is not None and (r['mv30'] if call else -r['mv30']) >= r['S'] * 0.0015]
        flat = [r[k] for r in OUT if k in r and r.get('mv30') is not None and abs(r['mv30']) < r['S'] * 0.0005]
        print(f"    {tag}: right way {avg(good)}; index flat (under 0.05%) {avg(flat)}")
    print("\n  what 30 minutes of nothing costs (straddle, index back within 0.05% of where it was), by time of day")
    for a, b in ((570, 660), (660, 780), (780, 871)):
        part = [r.get('s30') for r in OUT if a <= r['m'] < b and r.get('mv30') is not None and abs(r['mv30']) < r['S'] * 0.0005]
        print(f"    {a // 60}:{a % 60:02d}-{b // 60}:{b % 60:02d}: {avg(part)}")
