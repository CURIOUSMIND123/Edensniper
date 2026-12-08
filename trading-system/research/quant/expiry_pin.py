"""Do option sellers pull price to their strike on expiry day? (asked on 8 December 2026: "market makers trapping the
retail", "option sellers".) Every weekly / monthly expiry January 2025 - 2 December 2026 (the exchanges' end-of-day
OI strike by strike, ../.cache/strikes_<index>.json, from fetch_strikes.py --from 2025-01-01): the evening before
expiry, the MAX PAIN strike (where option buyers as a whole would get the least at settlement) and the strike with
the most OI (calls + puts). On expiry day, from 11:00 / 12:00 / 13:00 / 14:00 to 15:25: did price get closer to it?
The same on the day before expiry and with random strikes near price as yardsticks.

    python expiry_pin.py nifty        (or sensex)
"""
import collections, json, os, random, statistics as st, sys

NM = (sys.argv[1] if len(sys.argv) > 1 else 'nifty').lower()
CACHE = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '.cache')
STEP = {'nifty': 50, 'sensex': 100}[NM]
S = json.load(open(os.path.join(CACHE, f'strikes_{NM}.json')))
raw = json.load(open(os.path.join(CACHE, f'{NM}_1m.json')))
C1 = collections.defaultdict(dict)
for k, v in raw.items():
    C1[k[:10]][int(k[11:13]) * 60 + int(k[14:16])] = v
DAYS = sorted(d for d in C1 if len(C1[d]) >= 300)

def pins(ch, ref):
    ks = sorted(k for k in ch if abs(k - ref) / ref < 0.05)
    if len(ks) < 10:
        return None
    pay = {s: sum(ch[k][0] * max(s - k, 0) + ch[k][1] * max(k - s, 0) for k in ks) for s in ks}
    mp = min(pay, key=pay.get)
    big = max(ks, key=lambda k: ch[k][0] + ch[k][1])
    return mp, big

def price_at(d, m):
    c = C1[d]
    for x in range(m, m - 6, -1):
        if x in c:
            return c[x][3]
    return None

ROWS = []
for k, d in enumerate(DAYS):
    if d < '2025':
        continue
    prev = DAYS[k - 1]
    x = S.get(prev)
    if not x or d not in x:                     # d is an expiry of the evening before's chain
        continue
    ch = {float(s): v for s, v in x[d].items()}
    p = pins(ch, C1[prev][max(C1[prev])][3])
    if not p:
        continue
    pp = None                                   # the day before expiry, same expiry's chain from two evenings before
    if k >= 2 and S.get(DAYS[k - 2]) and d in S[DAYS[k - 2]]:
        ch2 = {float(s): v for s, v in S[DAYS[k - 2]][d].items()}
        pp = pins(ch2, C1[DAYS[k - 2]][max(C1[DAYS[k - 2]])][3])
    rnd = random.Random(d)
    for t0 in (660, 720, 780, 840):
        for day_, pin_set, tag in ((d, p, 'expiry day'), (prev, pp, 'day before')):
            if not pin_set:
                continue
            a, b = price_at(day_, t0), price_at(day_, 925)
            if a is None or b is None:
                continue
            r_ = round((a * (1 + rnd.uniform(-0.01, 0.01))) / STEP) * STEP
            for name, pin in (('max pain', pin_set[0]), ('most OI', pin_set[1]), ('random strike', r_)):
                ROWS.append(dict(d=d, t0=t0, tag=tag, name=name, d0=abs(a - pin), d1=abs(b - pin), toward=(b - a) * (1 if pin > a else -1),
                                 away_pct=abs(a - pin) / a * 100, move=abs(b - a)))

if __name__ == '__main__':
    n_exp = len({r['d'] for r in ROWS})
    print(f"{NM.upper()}: {n_exp} expiries {min(r['d'] for r in ROWS)} - {max(r['d'] for r in ROWS)}; from the time shown to 15:25")
    for tag in ('expiry day', 'day before'):
        print(f"  {tag}:")
        for name in ('max pain', 'most OI', 'random strike'):
            for t0 in (660, 720, 780, 840):
                xs = [r for r in ROWS if r['tag'] == tag and r['name'] == name and r['t0'] == t0 and r['away_pct'] >= 0.1]
                if not xs:
                    continue
                closer = sum(r['d1'] < r['d0'] for r in xs)
                print(f"    {name:13} from {t0 // 60}:{t0 % 60:02d}: {len(xs):3} times at least 0.1% away; ended closer {100 * closer / len(xs):3.0f}%, "
                      f"moved toward it median {st.median(r['toward'] for r in xs):+6.1f} pts (mean {st.mean(r['toward'] for r in xs):+6.1f}); "
                      f"distance at start median {st.median(r['d0'] for r in xs):.0f}")
    print("\n  a trade toward max pain on expiry day (index points, from the time to 15:25, when at least 0.2% away), by year")
    for t0 in (660, 720, 780, 840):
        for y in ('2025', '2026'):
            xs = [r for r in ROWS if r['tag'] == 'expiry day' and r['name'] == 'max pain' and r['t0'] == t0 and r['away_pct'] >= 0.2 and r['d'][:4] == y]
            if xs:
                print(f"    from {t0 // 60}:{t0 % 60:02d} {y}: {len(xs):3} trades, right way {100 * sum(r['toward'] > 0 for r in xs) / len(xs):3.0f}%, "
                      f"total {sum(r['toward'] for r in xs):+7.0f} pts, average {st.mean(r['toward'] for r in xs):+5.1f}")
