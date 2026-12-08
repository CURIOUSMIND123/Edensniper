"""Does dealer gamma (GEX) tell trend from pin? (asked on 8 December 2026 with the Flow screen.) The option chains the
server recorded every minute from 21 October 2026 (../.cache/oi_rec, /api/oi_files); GEX and the zero-gamma flip
worked out as the Flow screen does (alerts/flow.py: implied volatility from each option's price, Black-Scholes, dealers
assumed long calls and short puts). Every 15 minutes from 09:45 to 14:15: GEX's sign, then the next hour's range, how
far price ended from where it started, and whether it kept going the way of the 30 minutes before.

    python gex_test.py nifty        (or sensex)
"""
import collections, datetime as dt, glob, json, os, statistics as st, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'alerts'))
import flow as F

NM = (sys.argv[1] if len(sys.argv) > 1 else 'nifty').lower()
CACHE = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '.cache')
LOT = {'nifty': 65, 'sensex': 20}[NM]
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

def gex_of(r, d, m):
    S = r['spot']
    t = dt.datetime.fromisoformat(f"{d}T{m // 60:02d}:{m % 60:02d}:00+05:30")
    T = max((dt.datetime.fromisoformat(r['expiry'] + 'T15:30:00+05:30') - t).total_seconds(), 1800) / (365 * 86400)
    opts = []
    for k, coi, cl, poi, pl in r['k']:
        for oi, px, call in ((coi, cl, True), (poi, pl, False)):
            v = F.implied(px, S, k, T, call) if px and oi else None
            if v:
                opts.append((k, call, v, oi))
    if len(opts) < 10:
        return None, None, T
    return F.gex_at(opts, S, T, LOT), F.flip_of(opts, S, T, LOT), T

rows = []
for d in sorted(REC):
    c = C1.get(d)
    if not c or len(c) < 300:
        continue
    for m in range(585, 856, 15):
        r = REC[d].get(m + 1) or REC[d].get(m)
        if not r or m + 60 not in c or m - 30 not in c:
            continue
        g, fl, T = gex_of(r, d, m)
        if g is None:
            continue
        seg = [c[k] for k in range(m, m + 61) if k in c]
        e = c[m][3]
        rng = (max(x[1] for x in seg) - min(x[2] for x in seg)) / e * 100
        mv = (c[m + 60][3] - e) / e * 100
        prior = (e - c[m - 30][3]) / e * 100
        rows.append(dict(d=d, m=m, g=g, fl=fl, S=r['spot'], T=T, rng=rng, mv=mv, prior=prior, expiry_day=r['expiry'] == d))

def summary(label, xs):
    if not xs:
        return f"  {label:44} -"
    cont = [x for x in xs if abs(x['prior']) >= 0.1]
    k = sum((x['mv'] > 0) == (x['prior'] > 0) for x in cont)
    return (f"  {label:44} {len(xs):4} moments ({len({x['d'] for x in xs})} days): next hour's range median {st.median(x['rng'] for x in xs):.2f}%, "
            f"moved median {st.median(abs(x['mv']) for x in xs):.2f}%; after a 0.1%+ half-hour move, kept going {100 * k / len(cont) if cont else 0:.0f}% ({len(cont)})")

if __name__ == '__main__':
    print(f"{NM.upper()}: recorded chains {min(REC)} - {max(REC)}, {len({x['d'] for x in rows})} days with candles")
    print(summary('GEX negative (dealers short gamma: trend?)', [x for x in rows if x['g'] < 0]))
    print(summary('GEX positive (dealers long gamma: pin?)', [x for x in rows if x['g'] > 0]))
    print(summary('price below the flip', [x for x in rows if x['fl'] and x['S'] < x['fl']]))
    print(summary('price above the flip', [x for x in rows if x['fl'] and x['S'] > x['fl']]))
    print(summary('not expiry day, GEX negative', [x for x in rows if x['g'] < 0 and not x['expiry_day']]))
    print(summary('not expiry day, GEX positive', [x for x in rows if x['g'] > 0 and not x['expiry_day']]))
    print(summary('all moments', rows))
    by = collections.Counter((x['d'], x['g'] < 0) for x in rows)
    neg_days = len({d for (d, n) in by if n})
    print(f"  days with negative GEX at some point: {neg_days} of {len({x['d'] for x in rows})}")
