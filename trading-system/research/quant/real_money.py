"""Four "real money" measures instead of option OI (asked on 3 December 2026): the intraday volume profile (POC and
high-volume nodes), aggressive order flow (cumulative delta and its divergence from price), the top-5 heavyweights
moving together, and how fast price reclaims a swept low. 2023-2025 and 2026 apart.

    python real_money.py nifty        (or sensex)

Data limits: free data has no bid / ask volume, so delta is estimated from NIFTYBEES 1-minute candles (volume x
(2 close - high - low) / (high - low): all buying when a candle closes at its high); the index has no volume, so
NIFTYBEES volume (the market's busy and quiet minutes) also stands in for Sensex's; no free history of expired futures,
so no basis. Heavyweights: HDFC Bank, Reliance, ICICI Bank, Infosys, TCS, 1-minute candles with volume (Upstox).

The yardstick: from the moment in question, does price go X its way before X against (X = 0.15%, within 60 minutes)?
Equal distances, so 50% = a coin; a measure that helps should be clearly above it in both periods.

1. VOLUME PROFILE: today's profile so far (NIFTYBEES volume spread over each minute's range, 5 / 15-point bins). From
   10:30 to 14:30, price comes back to today's POC (or a high-volume node, a low-volume node, or - to compare - a
   random price the day already traded) after 0.25% away: does it hold (bounce X) before it breaks (X through)?
   And the alert program's calls by where they start: in a high-volume node, a low-volume one, or between.
2. DELTA DIVERGENCE: a new 30-minute low with the cumulative delta higher than at the earlier low (buyers absorbing)
   -> up first? Against new lows without it; the mirror for highs. And the calls by the session's delta so far.
3. HEAVYWEIGHTS: after a 0.2%+ index move in 15 minutes (5-minute closes, 09:45-14:30): continues first when 4-5 of
   the 5 heavyweights moved the same way on rising turnover, against when they didn't? And the calls by how many
   heavyweights moved their way in the 15 minutes before.
4. SWEEP RECOVERY: a 1-minute low 0.03-0.12% under the 30-minute low, then a close back above it: fast (within 10
   minutes) on above-average volume, fast on thin volume, slow (11-30 minutes) -> up first from the reclaim? The
   mirror for highs. Also as a trade: stop past the sweep (+5 / +15), target 2x that, out by 15:15.
"""
import collections, json, os, random, statistics as st, sys
import stop_autopsy as SA

LS, A = SA.LS, SA.A
NM, COST = LS.NM, LS.COST
CACHE = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '.cache')
BIN, BUF = {'nifty': (5, 5), 'sensex': (15, 15)}[NM]
X = 0.0015
DAYS = [d for d in LS.DAYS if d >= '2023']
PER = (('2023-2025', lambda d: d < '2026'), ('2026', lambda d: d >= '2026'))

def mins(k):
    return int(k[11:13]) * 60 + int(k[14:16])

BEES = {}
for f in ('niftybees_1m_old.json', 'niftybees_1m.json'):
    for k, v in json.load(open(os.path.join(CACHE, f))).items():
        if len(v) > 4:
            BEES[(k[:10], mins(k))] = v
HEAVY, HCUM = {}, {}
for nm_ in ('hdfcbank', 'reliance', 'icicibank', 'infy', 'tcs'):
    p = os.path.join(CACHE, f'heavy_{nm_}_1m.json')
    if os.path.exists(p):
        HEAVY[nm_] = {(k[:10], mins(k)): v for k, v in json.load(open(p)).items()}
        by = collections.defaultdict(dict)
        for (d, m), v in HEAVY[nm_].items():
            by[d][m] = v[4]
        for d, mm in by.items():                 # cumulative volume from 09:15, by minute
            cum, s_ = [], 0.0
            for m in range(555, 930):
                s_ += mm.get(m, 0)
                cum.append(s_)
            HCUM[(nm_, d)] = cum

def first(c1, i, side, e, up, down, n=60):
    """From candle i+1: 'up' (X the given side first), 'down', or None (neither within n minutes)."""
    for x in c1[i + 1:i + 1 + n]:
        lo, hi = x[3], x[2]
        if side * ((lo if side > 0 else hi) - e) <= -down:
            return False
        if side * ((hi if side > 0 else lo) - e) >= up:
            return True
    return None

def pct(v):
    v = [x for x in v if x is not None]
    return f"{100 * sum(v) / len(v):3.0f}% ({len(v):4})" if v else '   -       '

def show(label, groups):
    print(f"  {label}")
    for k, by in groups.items():
        print(f"    {k:52} " + ' | '.join(f"{per} {pct(by.get(per, []))}" for per, _ in PER))

def period(d):
    return '2023-2025' if d < '2026' else '2026'

# ---------------- 1. volume profile ----------------
def profile_events():
    g = collections.defaultdict(lambda: collections.defaultdict(list))
    nodes = {}                                   # (day, minute) -> {bin: volume}, kept for the calls
    for d in DAYS:
        c1 = LS.sess[d]
        prof = collections.defaultdict(float)
        rnd = random.Random(d)
        away, ctrl = {}, []
        for i, (m, o, h, l, c) in enumerate(c1):
            if i and 630 <= m <= 870 and prof:
                px = c1[i - 1][4]
                tot = sum(prof.values())
                avg = tot / len(prof)
                poc = max(prof, key=prof.get) * BIN + BIN / 2
                hvn = [b * BIN + BIN / 2 for b, v in prof.items() if v >= 1.5 * avg]
                lvn = [b * BIN + BIN / 2 for b, v in prof.items() if v <= 0.4 * avg]
                if not ctrl:                             # 5 prices the day traded before 10:30, for comparison
                    ctrl = [c1[rnd.randrange(0, i)][4] for _ in range(5)]
                levels = [('POC', poc)] + [('high-volume node', x) for x in hvn if abs(x - poc) > 2 * BIN] + \
                         [('low-volume node', x) for x in lvn] + [('random traded price', x) for x in ctrl]
                for kind, lv in levels:
                    key = (kind, round(lv / BIN))
                    far = abs(px - lv) / lv >= 0.0025
                    if far:
                        away[key] = True
                    if away.get(key) and l <= lv <= h:
                        away[key] = False
                        side = 1 if px > lv else -1          # came down to it: does it hold as support?
                        g['price comes back to ' + kind][period(d)].append(first(c1, i, side, lv, lv * X, lv * X))
            if i % 5 == 4:
                nodes[(d, m + 1)] = dict(prof)
            v = BEES.get((d, m))
            if v and h >= l:
                lo, hi = int(l // BIN), int(h // BIN)
                for b in range(lo, hi + 1):
                    prof[b] += v[4] / (hi - lo + 1)
    return g, nodes

# ---------------- 2. delta divergence ----------------
def cvd(d):
    """Cumulative estimated delta of NIFTYBEES by minute (from 09:15)."""
    out, s = {}, 0.0
    for m in range(555, 930):
        v = BEES.get((d, m))
        if v:
            o, h, l, c, vol = v[:5]
            s += vol * ((2 * c - h - l) / (h - l)) if h > l else 0
        out[m] = s
    return out

def divergence_events():
    g = collections.defaultdict(lambda: collections.defaultdict(list))
    for d in DAYS:
        c1, cv = LS.sess[d], cvd(d)
        last = -99
        for i in range(31, len(c1)):
            m = c1[i][0]
            if not (585 <= m <= 870) or i - last < 10:
                continue
            w = c1[i - 30:i]
            jl = min(range(30), key=lambda k: w[k][3]); jh = max(range(30), key=lambda k: w[k][2])
            if c1[i][3] < w[jl][3] and jl < 25:                    # a new 30-minute low, the earlier one 5+ minutes back
                div = cv.get(m, 0) > cv.get(w[jl][0], 0)
                g['new low, delta HIGHER than at the earlier low -> up first' if div else
                  'new low, delta lower too -> up first'][period(d)].append(first(c1, i, 1, c1[i][4], c1[i][4] * X, c1[i][4] * X))
                last = i
            elif c1[i][2] > w[jh][2] and jh < 25:
                div = cv.get(m, 0) < cv.get(w[jh][0], 0)
                g['new high, delta LOWER than at the earlier high -> down first' if div else
                  'new high, delta higher too -> down first'][period(d)].append(first(c1, i, -1, c1[i][4], c1[i][4] * X, c1[i][4] * X))
                last = i
    return g

# ---------------- 3. heavyweights ----------------
def heavy_state(d, m, side, back=15):
    """How many heavyweights moved `side` over the last `back` minutes, and whether their turnover is rising."""
    n, vol_now, vol_avg, have = 0, 0.0, 0.0, 0
    for s, rows in HEAVY.items():
        a, b = rows.get((d, m - 1)), rows.get((d, m - 1 - back))
        cum = HCUM.get((s, d))
        if not (a and b and cum) or m - 1 - back < 555:
            continue
        have += 1
        n += (a[3] - b[3]) * side > 0
        k1, k0 = m - 1 - 555, m - 1 - back - 555
        vol_now += cum[k1] - cum[k0]
        vol_avg += cum[k1] / (k1 + 1) * back
    return (n if have == 5 else None), vol_now >= vol_avg > 0

def heavy_events():
    g = collections.defaultdict(lambda: collections.defaultdict(list))
    for d in DAYS:
        c1 = LS.sess[d]
        idx = {x[0]: k for k, x in enumerate(c1)}
        for m in range(585, 871, 5):
            i = idx.get(m - 1)
            j = idx.get(m - 16)
            if i is None or j is None:
                continue
            mv = (c1[i][4] - c1[j][4]) / c1[j][4]
            if abs(mv) < 0.002:
                continue
            side = 1 if mv > 0 else -1
            n, rising = heavy_state(d, m, side)
            if n is None:
                continue
            lab = ('4-5 of 5 heavyweights with it, turnover rising' if n >= 4 and rising else
                   '4-5 of 5 with it, turnover not rising' if n >= 4 else '0-3 of 5 with it (not backed)')
            g['0.2% move in 15 min, continues first: ' + lab][period(d)].append(first(c1, i, side, c1[i][4], c1[i][4] * X, c1[i][4] * X))
    return g

# ---------------- 4. sweep recovery ----------------
def sweep_events():
    g = collections.defaultdict(lambda: collections.defaultdict(list))
    tr = collections.defaultdict(lambda: collections.defaultdict(list))
    for d in DAYS:
        c1 = LS.sess[d]
        used = set()
        for i in range(31, len(c1)):
            m = c1[i][0]
            if not (585 <= m <= 870):
                continue
            for side in (1, -1):
                w = c1[i - 30:i]
                lv = min(x[3] for x in w) if side > 0 else max(x[2] for x in w)
                key = (side, round(lv, 1))
                if key in used:
                    continue
                pierce = (lv - c1[i][3]) if side > 0 else (c1[i][2] - lv)
                if pierce < lv * 0.0003:
                    continue
                used.add(key)
                if pierce > lv * 0.0012:
                    continue
                ext = c1[i][3] if side > 0 else c1[i][2]
                rec = None
                for j in range(i, min(i + 31, len(c1))):
                    ext = min(ext, c1[j][3]) if side > 0 else max(ext, c1[j][2])
                    if (lv - ext if side > 0 else ext - lv) > lv * 0.0012:
                        break
                    if (c1[j][4] > lv) if side > 0 else (c1[j][4] < lv):
                        rec = j
                        break
                if rec is None:
                    continue
                t_rec = c1[rec][0] - m
                vs = [BEES.get((d, c1[k][0]), [0] * 5)[4] for k in range(i, rec + 1)]
                va = [BEES.get((d, c1[k][0]), [0] * 5)[4] for k in range(i - 30, i)]
                busy = va and st.mean(vs) >= st.mean(va) > 0
                lab = ('fast (<= 10 min) on above-average volume' if t_rec <= 10 and busy else
                       'fast (<= 10 min) on thin volume' if t_rec <= 10 else 'slow (11-30 min)')
                nm = f"{'low' if side > 0 else 'high'} swept and reclaimed {lab}"
                e = c1[rec][4]
                g[nm][period(d)].append(first(c1, rec, side, e, e * X, e * X))
                stp = ext - side * BUF
                risk = side * (e - stp)
                if risk > 0:
                    res = first(c1, rec, side, e, 2 * risk, risk, n=915 - c1[rec][0])
                    pts = (2 * risk if res else -risk if res is False else side * (c1[-1][4] - e)) - COST
                    tr[nm][period(d)].append(pts)
    return g, tr

# ---------------- the calls ----------------
def calls_by(nodes):
    g = collections.defaultdict(lambda: collections.defaultdict(list))
    pts = collections.defaultdict(lambda: collections.defaultdict(list))
    for r in SA.CALLS:
        d, m, side = r['d'], r['known'], r['side']
        if d < '2023':
            continue
        per = period(d)
        prof = nodes.get((d, (m // 5) * 5))
        if prof:
            avg = sum(prof.values()) / len(prof)
            v = prof.get(int(r['e'] // BIN), 0)
            k = 'call starts in a high-volume node' if v >= 1.5 * avg else 'call starts in a low-volume node' if v <= 0.4 * avg else 'call starts between'
            g[k][per].append(r['success']); pts[k][per].append(r['t']['exit']['pnl'])
        cv = cvd(d)
        s = cv.get(m - 1, 0)
        k = "session's delta with the call" if s * side > 0 else "session's delta against the call"
        g[k][per].append(r['success']); pts[k][per].append(r['t']['exit']['pnl'])
        n, rising = heavy_state(d, m, side)
        if n is not None:
            k = ('4-5 heavyweights with the call (15 min before)' if n >= 4 else
                 '2-3 heavyweights with the call' if n >= 2 else '0-1 heavyweights with the call')
            g[k][per].append(r['success']); pts[k][per].append(r['t']['exit']['pnl'])
    print("\n5. THE ALERT PROGRAM'S CALLS (default + extra calls) by these measures: reached the success move "
          f"({SA.NEED} points) before the stop; points after costs")
    for k in g:
        print(f"    {k:52} " + ' | '.join(f"{per} {pct(g[k].get(per, []))} {sum(pts[k].get(per, [])):+7.0f}" for per, _ in PER))

if __name__ == '__main__':
    print(f"{NM.upper()} {DAYS[0]} - {DAYS[-1]}: up / down first by {X:.2%} (50% = a coin); heavyweights loaded: {', '.join(HEAVY) or 'none'}")
    g1, nodes = profile_events()
    show("1. VOLUME PROFILE (today's, so far): price comes back after 0.25% away - holds first?", g1)
    show("2. DELTA DIVERGENCE (NIFTYBEES estimated delta)", divergence_events())
    if len(HEAVY) == 5:
        show("3. HEAVYWEIGHTS", heavy_events())
    g4, t4 = sweep_events()
    show("4. SWEEP RECOVERY: reclaimed, then its way first?", g4)
    print("    as trades (stop past the sweep, target 2x, out by 15:15): " + '; '.join(
        f"{k.split(' swept and reclaimed ')[0]} {k.split(' swept and reclaimed ')[1]}: " +
        ', '.join(f"{per} {len(t4[k].get(per, []))} tr {sum(t4[k].get(per, [])):+.0f}" for per, _ in PER) for k in sorted(t4)))
    calls_by(nodes)
