"""Where did price reverse, where did it break, and how far did it go? (asked on 14 December 2026.) Every zone of the
day plan (alerts/dayplan.py, as dayplan_test.py builds them), January 2025 - 2 December 2026, its first touch from 09:30:
REVERSED = 0.15% back the way it came before 0.15% through; BROKE = the other way. Then how far price went that way
within the hour (points), by the zone's strength (how many kinds meet there) and kind.

    python zone_reversals.py nifty        (or sensex)
"""
import collections, random, statistics as st, sys
import dayplan_test as T
DP = T.DP

def q(xs, p):
    xs = sorted(xs)
    return xs[int(p * (len(xs) - 1))] if xs else 0

EV = []
for i, d in enumerate(T.DAYS):
    if d < '2025-01-08' or i < 5:
        continue
    prev5 = T.DAYS[i - 5:i]
    y = T.rows(T.DAYS[i - 1])
    H, L, C = max(r[2] for r in y), min(r[3] for r in y), y[-1][4]
    P, bc = (H + L + C) / 3, (H + L) / 2
    today = T.rows(d)
    first = [r for r in today if r[0] < 570]
    lv = {'yesterday high': H, 'yesterday low': L, 'yesterday close': C, 'CPR top': max(2 * P - bc, bc), 'CPR bottom': min(2 * P - bc, bc)}
    if first:
        lv['15-min high'], lv['15-min low'] = max(r[2] for r in first), min(r[3] for r in first)
    lv.update(T.walls(T.DAYS[i - 1], today[0][1]))
    zs = DP.build_zones([(T.rows(x), T.vol(x)) for x in prev5], T.BIN, lv, first, T.vol(d))
    rest = [r for r in today if r[0] >= 570]
    rnd = random.Random(d)
    fake = []
    for z in zs:                                 # the yardstick: the same zone, same width, moved to a random price nearby
        sh = z['mid'] * rnd.uniform(-0.01, 0.01)
        fake.append(dict(z, lo=z['lo'] + sh, hi=z['hi'] + sh, tags=['random'] , fake=True))
    for z in zs + fake:
        side = 0
        for k, (m, o, h, l, c) in enumerate(rest):
            if m > 870:
                break
            prev = rest[k - 1][4] if k else first[-1][4] if first else o
            if prev < z['lo']:
                side = 1                     # coming up from below: resistance
            elif prev > z['hi']:
                side = -1
            if not side or not (l <= z['hi'] and h >= z['lo']):
                continue
            edge = z['lo'] if side > 0 else z['hi']
            far = z['hi'] if side > 0 else z['lo']
            res, back, thru = None, 0, 0
            seg = rest[k:k + 61]
            for (_, _, hh, ll, _) in seg:
                b_ = (edge - ll) if side > 0 else (hh - edge)
                t_ = (hh - far) if side > 0 else (far - ll)
                if t_ >= far * 0.0015 and res is None:
                    res = 'broke'
                if b_ >= edge * 0.0015 and res is None:
                    res = 'reversed'
                back, thru = max(back, b_), max(thru, t_)
            if res:
                EV.append(dict(fake=z.get('fake', False), w=(z['hi'] - z['lo']) / z['lo'] * 100, d=d, score=z['score'], tags=z['tags'], side=side, res=res, go=back if res == 'reversed' else thru, px=edge))
            break

if __name__ == '__main__':
    print(f"{T.NM.upper()}: first touches of the day-plan zones from 09:30, 8 Jan 2025 - 2 Dec 2026 (0.15% decides)")
    def line(lab, xs):
        if not xs:
            return
        r = [e for e in xs if e['res'] == 'reversed']
        b = [e for e in xs if e['res'] == 'broke']
        print(f"  {lab:34} {len(xs):5} touches: reversed {100 * len(r) / len(xs):3.0f}% "
              f"(then went median {st.median(e['go'] for e in r) if r else 0:4.0f} pts, 1 in 4 went {q([e['go'] for e in r], .75):4.0f}+) | "
              f"broke {100 * len(b) / len(xs):3.0f}% (then ran median {st.median(e['go'] for e in b) if b else 0:4.0f}, 1 in 4 {q([e['go'] for e in b], .75):4.0f}+)")
    R, F = [e for e in EV if not e['fake']], [e for e in EV if e['fake']]
    line('all zones', R)
    line('RANDOM zones, same widths', F)
    for lo, hi in ((0, 0.06), (0.06, 0.15), (0.15, 1)):
        line(f'width {lo}-{hi}%: real', [e for e in R if lo <= e['w'] < hi])
        line(f'width {lo}-{hi}%: random', [e for e in F if lo <= e['w'] < hi])
    for s_ in (1, 2, 3):
        line(f'random, as strength {s_}', [e for e in F if (e['score'] >= 3 if s_ == 3 else e['score'] == s_)])
    EV = R
    for y in ('2025', '2026'):
        line(f'  {y}', [e for e in EV if e['d'][:4] == y])
    for s_ in (1, 2, 3):
        line(f'strength {s_}{"+" if s_ == 3 else ""} star', [e for e in EV if (e['score'] >= 3 if s_ == 3 else e['score'] == s_)])
    line('from below (resistance)', [e for e in EV if e['side'] > 0])
    line('from above (support)', [e for e in EV if e['side'] < 0])
    for tag in ('supply', 'demand', 'volume POC (5 days)', 'heavy volume', 'call OI wall', 'put OI wall', 'yesterday high', 'yesterday low', 'CPR top', '15-min high', '15-min low'):
        line(f'with {tag}', [e for e in EV if tag in e['tags']])
