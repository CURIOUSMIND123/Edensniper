"""The day plan (asked on 8-14 December 2026: "not calls changing every minute, but the consolidation of all the data:
order liquidity, heaviest volume, supply zones; and from that the scenarios"). Pure functions. The Flow screen
traded it on paper 14 - 23 December 2026 and it lost (Nifty -524, Sensex -911 points from 9 December); kept here for
dayplan_test.py and zone_reversals.py.

Zones, from the last 5 sessions and today so far:
  - volume: a 5-day volume profile (NIFTYBEES volume spread over each index minute's range, as the app's volume
    lines): the point of control, the value area's edges, every heavy-volume peak;
  - supply / demand: a 15-minute candle that price then left by 0.35% or more within 30 minutes on above-normal volume
    (supply: left downward; demand: upward), still untouched since;
  - yesterday's high / low / close, the CPR, today's first 15 minutes, the option OI walls (the most call OI above and
    put OI below, the evening before / live).
Zones within 0.05% of each other are one zone, scored by how many kinds meet there.

Scenarios, fixed at 09:30 and again only after a trade ends (never minute by minute):
  BREAK UP     a 5-minute close above the zone above -> calls; target the next zone up; out if back below that zone.
  BREAK DOWN   the mirror.
  TRAP UP      price runs above the zone above but a 5-minute candle closes back under it (the breakout buyers
               trapped) -> puts; target the zone below; out above the trap's high.
  TRAP DOWN    the mirror.
From 09:30 to 14:30; one trade at a time; out at the target, the stop or 15:15.
"""

BUF = 0.0002            # a close must clear a zone by 0.02%
MIN_TGT = 0.0015        # a target at least 0.15% away
MERGE = 0.0005

def _profile(days, bin_):
    """days: [(rows, vol)]; rows [(m, o, h, l, c)], vol {m: volume}. Volume per price bin."""
    p = {}
    for rows, vol in days:
        for m, o, h, l, c in rows:
            v = vol.get(m, 0)
            if not v:
                continue
            a, b = int(l // bin_), int(h // bin_)
            s = v / (b - a + 1)
            for k in range(a, b + 1):
                p[k] = p.get(k, 0.0) + s
    return p

def volume_zones(days, bin_):
    p = _profile(days, bin_)
    if not p:
        return []
    ks = sorted(p)
    lo, hi = ks[0], ks[-1]
    arr = [p.get(k, 0.0) for k in range(lo, hi + 1)]
    n = len(arr)
    sm = [(arr[i - 1] if i else 0) / 3 + arr[i] / 3 + (arr[i + 1] if i + 1 < n else 0) / 3 for i in range(n)]
    poc = max(range(n), key=arr.__getitem__)
    tot, a, b, s = sum(arr), poc, poc, arr[poc]
    while s < 0.7 * tot and (a > 0 or b < n - 1):
        up = arr[b + 1] if b + 1 < n else -1
        dn = arr[a - 1] if a > 0 else -1
        if up >= dn:
            b += 1
            s += up
        else:
            a -= 1
            s += dn
    px = lambda i: (lo + i + 0.5) * bin_
    out = [(px(poc), 'volume POC (5 days)'), ((lo + b + 1) * bin_, 'value area high'), ((lo + a) * bin_, 'value area low')]
    pos = sorted(x for x in sm if x > 0)
    thr = pos[int(0.8 * (len(pos) - 1))] if pos else 0
    for i in range(1, n - 1):
        if sm[i] >= thr and sm[i] >= sm[i - 1] and sm[i] >= sm[i + 1] and i != poc:
            out.append((px(i), 'heavy volume'))
    return out

def bars15(rows, vol):
    """1-minute rows -> 15-minute bars (m, o, h, l, c, v)."""
    out, cur = [], None
    for m, o, h, l, c in rows:
        k = (m - 555) // 15
        if cur is None or cur[0] != k:
            if cur:
                out.append(tuple(cur[1:]))
            cur = [k, m, o, h, l, c, vol.get(m, 0)]
        else:
            cur[3], cur[4], cur[5] = max(cur[3], h), min(cur[4], l), c
            cur[6] += vol.get(m, 0)
    if cur:
        out.append(tuple(cur[1:]))
    return out

def supply_demand(days, today_rows=(), today_vol=None):
    """Fresh supply / demand zones: [(lo, hi, 'supply' | 'demand')]."""
    seq = []
    for rows, vol in days:
        seq += bars15(rows, vol)
    if today_rows:
        seq += bars15(list(today_rows), today_vol or {})
    vs = sorted(b[5] for b in seq if b[5])
    med = vs[len(vs) // 2] if vs else 0
    out = []
    for i in range(len(seq) - 2):
        m, o, h, l, c, v = seq[i]
        nxt = seq[i + 1:i + 3]
        nv = sum(b[5] for b in nxt) / 2
        if med and nv < 1.2 * med:
            continue
        lo_n, hi_n = min(b[3] for b in nxt), max(b[2] for b in nxt)
        kind = 'supply' if lo_n <= l * (1 - 0.0035) else 'demand' if hi_n >= h * (1 + 0.0035) else None
        if not kind:
            continue
        later = seq[i + 3:]
        touched = any(b[2] >= l and b[3] <= h for b in later) if kind == 'supply' else any(b[3] <= h and b[2] >= l for b in later)
        if not touched:
            out.append((l, h, kind))
    return out

def build_zones(days, bin_, levels, today_rows=(), today_vol=None):
    """levels: {name: price}. Returns zones sorted by price: dict(lo, hi, tags, score)."""
    raw = []
    for p, t in volume_zones(days, bin_):
        raw.append((p * (1 - 0.0002), p * (1 + 0.0002), t))
    for lo, hi, k in supply_demand(days, today_rows, today_vol):
        raw.append((lo, hi, k))
    for t, p in levels.items():
        if p:
            raw.append((p * (1 - 0.0002), p * (1 + 0.0002), t))
    raw.sort()
    zs = []
    for lo, hi, t in raw:
        if zs and lo <= zs[-1]['hi'] * (1 + MERGE):
            z = zs[-1]
            z['hi'] = max(z['hi'], hi)
            if t not in z['tags']:
                z['tags'].append(t)
        else:
            zs.append(dict(lo=lo, hi=hi, tags=[t]))
    for z in zs:
        if z['hi'] - z['lo'] > z['lo'] * 0.004:          # a wide supply / demand block: keep its edge nearest the middle
            z['hi'] = z['lo'] * 1.004
        kinds = {'volume' if 'volume' in t or 'value area' in t else t for t in z['tags']}
        z['score'] = len(kinds)
        z['mid'] = (z['lo'] + z['hi']) / 2
    return zs

def scenarios(zones, p):
    """The four scenarios from price p: dict(kind -> dict(trigger, side, target, stop, zone, tgt_zone))."""
    above = [z for z in zones if z['hi'] > p * (1 + BUF)]
    below = [z for z in zones if z['lo'] < p * (1 - BUF)][::-1]
    R = above[0] if above else None
    S = below[0] if below else None
    out = {}
    if R:
        nxt = next((z for z in above[1:] if z['lo'] >= R['hi'] * (1 + MIN_TGT)), None)
        if nxt:
            out['BREAK UP'] = dict(side=1, trigger=R['hi'] * (1 + BUF), target=nxt['lo'], stop=R['lo'] * (1 - 0.0005), zone=R, tgt_zone=nxt)
        if S and S['hi'] <= R['lo'] * (1 - MIN_TGT):
            out['TRAP UP'] = dict(side=-1, trigger=R['hi'] * (1 + 0.0005), target=S['hi'], stop=None, zone=R, tgt_zone=S)
    if S:
        nxt = next((z for z in below[1:] if z['hi'] <= S['lo'] * (1 - MIN_TGT)), None)
        if nxt:
            out['BREAK DOWN'] = dict(side=-1, trigger=S['lo'] * (1 - BUF), target=nxt['hi'], stop=S['hi'] * (1 + 0.0005), zone=S, tgt_zone=nxt)
        if R and R['lo'] >= S['hi'] * (1 + MIN_TGT):
            out['TRAP DOWN'] = dict(side=1, trigger=S['lo'] * (1 - 0.0005), target=R['lo'], stop=None, zone=S, tgt_zone=R)
    return out

class Day:
    """Runs one day's plan over 1-minute candles. feed(m, o, h, l, c) after each closed minute; .trades, .sc, .open."""
    def __init__(self, zones, start=570, last_entry=870, flat=915, kinds=('BREAK UP', 'BREAK DOWN', 'TRAP UP', 'TRAP DOWN')):
        self.zones, self.start, self.last_entry, self.flat, self.kinds = zones, start, last_entry, flat, kinds
        self.sc, self.open, self.trades, self.bar, self.armed = None, None, [], None, {}

    def _plan(self, p):
        self.sc = {k: v for k, v in scenarios(self.zones, p).items() if k in self.kinds}
        self.armed = {}

    def feed(self, m, o, h, l, c):
        if m < self.start:
            return None
        if self.sc is None:
            self._plan(c)
        ev = None
        t = self.open
        if t:                                                          # exits first: stop, target (intrabar), time
            sd = t['side']
            hit_stop = (l <= t['stop']) if sd > 0 else (h >= t['stop'])
            hit_tgt = (h >= t['target']) if sd > 0 else (l <= t['target'])
            out = ('stop', t['stop']) if hit_stop else ('target', t['target']) if hit_tgt else ('15:15', c) if m >= self.flat else None
            if out:
                t.update(out_m=m, why=out[0], px_out=out[1], pts=round(sd * (out[1] - t['px']), 2))
                self.trades.append(t)
                self.open = None
                ev = ('exit', t)
                self._plan(c)
            return ev
        # 5-minute candle for closes
        k = (m - 555) // 5
        if self.bar is None or self.bar[0] != k:
            self.bar = [k, o, h, l, c]
        else:
            self.bar[2], self.bar[3], self.bar[4] = max(self.bar[2], h), min(self.bar[3], l), c
        for name, s in self.sc.items():                                # trap arming: price runs past the zone
            if name == 'TRAP UP' and h >= s['trigger']:
                self.armed[name] = max(self.armed.get(name, 0), h)
            if name == 'TRAP DOWN' and l <= s['trigger']:
                self.armed[name] = min(self.armed.get(name, 1e18), l)
        if (m - 555) % 5 != 4 or m > self.last_entry:
            return None
        bc = self.bar[4]
        for name, s in self.sc.items():
            go = None
            if name == 'BREAK UP' and bc >= s['trigger']:
                go = dict(stop=s['stop'])
            elif name == 'BREAK DOWN' and bc <= s['trigger']:
                go = dict(stop=s['stop'])
            elif name == 'TRAP UP' and name in self.armed and bc < s['zone']['hi']:
                go = dict(stop=self.armed[name] * (1 + 0.0005))
            elif name == 'TRAP DOWN' and name in self.armed and bc > s['zone']['lo']:
                go = dict(stop=self.armed[name] * (1 - 0.0005))
            if go and s['side'] * (s['target'] - bc) > bc * 0.0005 and s['side'] * (bc - go['stop']) > 0:
                self.open = dict(kind=name, side=s['side'], m=m, px=bc, target=s['target'], stop=go['stop'],
                                 zone=s['zone'], tgt_zone=s['tgt_zone'])
                return ('entry', self.open)
        # a scenario left behind (price ran past its target zone without a trigger): plan again
        if any(s['side'] * (bc - s['target']) > 0 for s in self.sc.values()):
            self._plan(bc)
        return None
