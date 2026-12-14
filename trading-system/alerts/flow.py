"""Flow: institutional measures for Nifty, Sensex, MCX crude and gold, and Bitcoin, on the app's Flow screen (asked on 8
December 2026). Information, not calls: none of these has a free history to test it, so every minute is recorded to
DATA_DIR/flow/<day>.jsonl for testing later. Free public data only:

  Nifty / Sensex   Groww's option chain and near futures (price, OI, total buy / sell quantity), Upstox 1-minute candles
                   of the index and its 10 heaviest stocks
  crude / gold     Upstox 1-minute candles of the near MCX futures (price, volume, OI); Yahoo: WTI, COMEX gold, USD/INR
  Bitcoin          Binance spot and perpetual (price, funding, open interest, order book, taker buys), Deribit options
  regime           India VIX (Upstox), S&P 500 futures, Brent, USD/INR (Yahoo)

The four measures (A-D), per asset where the data exists:
  A  IMPULSE   Nifty / Sensex: the 10 heaviest stocks' move in index points (approximate weights) against the index's own
               move over 1 and 5 minutes - heavyweights ahead = pressure the index hasn't shown yet. Crude / gold: the
               last 5 minutes' futures volume against the day's average. Bitcoin: real aggressive buying minus selling
               (taker volume) over 5 minutes.
  B  GAMMA     net dealer gamma exposure (GEX, Rs / $ per 1% move) from each option's open interest and its gamma
               (implied volatility worked out from the option's price, Black-Scholes), the usual convention that dealers
               are long the calls and short the puts (an assumption); the zero-gamma flip = the price where it changes
               sign. Above 0: dealers damp moves (pinning); below 0: they add to them (trend).
  C  BASIS     futures minus spot and its 15-minute change, and the futures' order book (buy - sell) / (buy + sell);
               crude / gold: the MCX price's premium over the international price x USD/INR; Bitcoin: perpetual minus
               index, funding, order book (20 levels).
  D  EDGE      realised volatility of the last 15 minutes against the at-the-money implied volatility (> 0.85: moving
               more than the options price in; < 0.70: premiums dear).
Plus the futures' OI build-up (price and OI together), the session windows 9:25-11:15 / 13:45-14:50, expiry-day
flattening by 14:55, and the in-the-money strikes near 0.65 delta.
"""
import collections, datetime as dt, gzip, json, math, os, threading, time, urllib.parse, urllib.request

IST = dt.timezone(dt.timedelta(hours=5, minutes=30))
R = 0.065                                  # the rupee interest rate for the option prices
UA = {'Accept': 'application/json', 'User-Agent': 'Mozilla/5.0'}
STOCKS = [  # name, Upstox key, approximate weight % in Nifty, in Sensex
    ('HDFC Bank', 'NSE_EQ|INE040A01034', 13.0, 15.0), ('ICICI Bank', 'NSE_EQ|INE090A01021', 9.0, 10.4),
    ('Reliance', 'NSE_EQ|INE002A01018', 8.5, 10.0), ('Infosys', 'NSE_EQ|INE009A01021', 4.8, 5.6),
    ('Bharti Airtel', 'NSE_EQ|INE397D01024', 4.6, 5.3), ('L&T', 'NSE_EQ|INE018A01030', 3.9, 4.5),
    ('ITC', 'NSE_EQ|INE154A01025', 3.4, 4.0), ('TCS', 'NSE_EQ|INE467B01029', 2.9, 3.4),
    ('Axis Bank', 'NSE_EQ|INE238A01034', 3.0, 3.5), ('SBI', 'NSE_EQ|INE062A01020', 3.0, 3.5)]
INDEX = {'nifty': dict(name='NIFTY', groww='nifty', key='NSE_INDEX|Nifty 50', lot=65, wcol=2, imp=6, bas=5),
         'sensex': dict(name='SENSEX', groww='sp-bse-sensex', key='BSE_INDEX|SENSEX', lot=20, wcol=3, imp=20, bas=15)}
MCX = {'crude': dict(name='CRUDE OIL (MCX)', sym='CRUDEOIL', intl='CL=F', conv=lambda p, inr: p * inr, stop=0.004),
       'gold': dict(name='GOLD (MCX)', sym='GOLD', intl='GC=F', conv=lambda p, inr: p * inr / 31.1035 * 10, stop=0.0025)}
STOP = {'nifty': 0.18, 'sensex': 0.18, 'crude': 0.004, 'gold': 0.0025, 'btc': 0.004}   # options: of the premium; others: of the price
YAHOO = {'vix': None, 'es': 'ES=F', 'brent': 'BZ=F', 'inr': 'INR=X', 'wti': 'CL=F', 'comex': 'GC=F'}
STATE = {}                                 # asset -> its latest snapshot
HIST = collections.defaultdict(lambda: collections.deque(maxlen=400))   # asset -> [(time, {numbers})]
CACHE = {}                                 # url -> (time, data)
LOCK = threading.Lock()
THREAD = []
DATA_DIR = '.'

def now_ist():
    return dt.datetime.now(IST)

def get(url, fresh=55, timeout=10, raw=False):
    c = CACHE.get(url)
    if c and time.time() - c[0] < fresh:
        return c[1]
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        body = r.read()
    d = body if raw else json.loads(body)
    CACHE[url] = (time.time(), d)
    return d

def upstox_today(key, fresh=55):
    """Today's 1-minute candles [(minute, o, h, l, c, volume, oi)], oldest first."""
    d = get(f"https://api.upstox.com/v3/historical-candle/intraday/{urllib.parse.quote(key, safe='')}/minutes/1", fresh)
    out = []
    for r in d['data']['candles']:
        out.append((int(r[0][11:13]) * 60 + int(r[0][14:16]),) + tuple(r[1:7]) + ((0,) if len(r) < 7 else ()))
    return sorted(out)

def upstox_prev_close(key):
    t = now_ist().date()
    d = get(f"https://api.upstox.com/v3/historical-candle/{urllib.parse.quote(key, safe='')}/days/1/{t - dt.timedelta(days=1)}/{t - dt.timedelta(days=12)}", 3600)
    rows = sorted(d['data']['candles'])
    return rows[-1][4] if rows else None

def yahoo(sym):
    d = get(f"https://query1.finance.yahoo.com/v8/finance/chart/{urllib.parse.quote(sym)}?interval=1m&range=1d", 55)
    m = d['chart']['result'][0]['meta']
    px, pc = m.get('regularMarketPrice'), m.get('chartPreviousClose') or m.get('previousClose')
    return px, ((px / pc - 1) * 100 if px and pc else None)

# ---------------- Black-Scholes ----------------
def ncdf(x):
    return 0.5 * (1 + math.erf(x / math.sqrt(2)))

def npdf(x):
    return math.exp(-x * x / 2) / math.sqrt(2 * math.pi)

def bs(S, K, T, v, call, r=R):
    sq = v * math.sqrt(T)
    d1 = (math.log(S / K) + (r + v * v / 2) * T) / sq
    d2 = d1 - sq
    if call:
        return S * ncdf(d1) - K * math.exp(-r * T) * ncdf(d2), d1
    return K * math.exp(-r * T) * ncdf(-d2) - S * ncdf(-d1), d1

def implied(price, S, K, T, call, r=R):
    if not price or price <= 0 or T <= 0:
        return None
    intrinsic = max(0.0, (S - K * math.exp(-r * T)) if call else (K * math.exp(-r * T) - S))
    if price <= intrinsic + 0.05:
        return None
    lo, hi = 0.01, 4.0
    for _ in range(50):
        mid = (lo + hi) / 2
        if bs(S, K, T, mid, call, r)[0] > price:
            hi = mid
        else:
            lo = mid
    return (lo + hi) / 2 if 0.011 < lo < 3.9 else None

def gamma(S, K, T, v, r=R):
    d1 = (math.log(S / K) + (r + v * v / 2) * T) / (v * math.sqrt(T))
    return npdf(d1) / (S * v * math.sqrt(T))

def delta(S, K, T, v, call, r=R):
    d1 = (math.log(S / K) + (r + v * v / 2) * T) / (v * math.sqrt(T))
    return ncdf(d1) if call else ncdf(d1) - 1

def gex_at(opts, S, T, mult, r=R):
    """Net dealer gamma (dealers long calls, short puts) in money per 1% move at price S."""
    g = 0.0
    for K, call, v, oi in opts:
        g += (1 if call else -1) * gamma(S, K, T, v, r) * oi * mult * S * S * 0.01
    return g

def flip_of(opts, S, T, mult, r=R):
    """The price nearest S (within 4%) where net gamma changes sign, or None."""
    grid = [S * (1 + k * 0.001) for k in range(-40, 41)]
    vals = [gex_at(opts, x, T, mult, r) for x in grid]
    best = None
    for a, b, va, vb in zip(grid, grid[1:], vals, vals[1:]):
        if va == 0 or (va > 0) != (vb > 0):
            x = a + (b - a) * (abs(va) / (abs(va) + abs(vb))) if va != vb else a
            if best is None or abs(x - S) < abs(best - S):
                best = x
    return best

def rv(closes):
    """Annualised realised volatility of 1-minute closes (Indian session minutes)."""
    r = [math.log(b / a) for a, b in zip(closes, closes[1:]) if a > 0 and b > 0]
    if len(r) < 5:
        return None
    m = sum(r) / len(r)
    return math.sqrt(sum((x - m) ** 2 for x in r) / (len(r) - 1)) * math.sqrt(252 * 375)

def past(asset, field, mins):
    """The value of `field` about `mins` minutes ago in the asset's history."""
    t0 = time.time() - mins * 60
    best = None
    for t, v in HIST[asset]:
        if t <= t0 and v.get(field) is not None:
            best = v[field]
    return best

def card(key, title, value, tone, meaning):
    return dict(k=key, title=title, value=value, tone=tone, meaning=meaning)

def session_state(expiry_today):
    now = now_ist()
    m = now.hour * 60 + now.minute
    if now.weekday() >= 5 or m < 555 or m >= 930:
        return 'market closed', False
    if expiry_today and m >= 895:
        return 'EXPIRY DAY: flatten 0DTE options now (14:55 rule)', False
    if 565 <= m < 675:
        return 'active window 9:25 - 11:15 (opening rebalancing)', True
    if 825 <= m < 890:
        return 'active window 13:45 - 14:50 (afternoon hedging)', True
    if 675 <= m < 825:
        return 'mid-day chop 11:15 - 13:45: the rules stand aside', False
    return 'outside the active windows', False

def buildup(dp, doi):
    if dp is None or doi is None:
        return '-'
    return ('long build-up (price up, OI up)' if dp > 0 and doi > 0 else 'short covering (price up, OI down)' if dp > 0 else
            'short build-up (price down, OI up)' if doi > 0 else 'long unwinding (price down, OI down)')

def align(imp_dir, bas_dir, edge, gex):
    """Direction when A and C agree; how many of the four line up."""
    d = imp_dir if imp_dir and imp_dir == bas_dir else 0
    n = (imp_dir != 0) + (bas_dir != 0 and bas_dir == imp_dir) + (edge is not None and edge >= 0.85) + (gex is not None and gex < 0)
    if not d:
        return 'no alignment: impulse and basis do not agree', 0, n
    return f"{'BUY' if d > 0 else 'SELL'} bias, {n} of 4 line up", d, n

# how often price touched a level this far away (%) within the next hour, from any moment 09:30-14:30, up or down
# (research/quant/level_map.py, Nifty and Sensex 2023-2026; real levels and random prices alike - distance is all that
# counts). Between the points: straight lines.
REACH = ((0.0, 100), (0.05, 76), (0.10, 55), (0.15, 39), (0.20, 28), (0.25, 20), (0.30, 14), (0.40, 7), (0.50, 4),
         (0.60, 2), (0.80, 1))
ROUNDS = {'nifty': 100, 'sensex': 500}

def reach_odds(dist_pct):
    for (x0, y0), (x1, y1) in zip(REACH, REACH[1:]):
        if dist_pct < x1:
            return round(y0 + (y1 - y0) * (dist_pct - x0) / (x1 - x0))
    return 1


def move_map(n, S, ix, rows):
    """Today's levels above and below price: yesterday's high / low / close, the CPR and pivots (official daily candle),
    the first 15 minutes' range, round numbers, the option OI walls; each with its distance and the odds of getting there
    within an hour."""
    spec = INDEX[n]
    t = now_ist().date()
    d = get(f"https://api.upstox.com/v3/historical-candle/{urllib.parse.quote(spec['key'], safe='')}/days/1/{t - dt.timedelta(days=1)}/{t - dt.timedelta(days=12)}", 3600)
    prev = sorted(r for r in d['data']['candles'] if r[0][:10] < str(t))
    lv = {}
    if prev:
        H, L, C = prev[-1][2], prev[-1][3], prev[-1][4]
        P = (H + L + C) / 3
        bc = (H + L) / 2
        tc = 2 * P - bc
        lv.update({'CPR top': max(tc, bc), 'CPR bottom': min(tc, bc), 'pivot': P, 'R1': 2 * P - L, 'S1': 2 * P - H,
                   'R2': P + (H - L), 'S2': P - (H - L), 'yesterday high': H, 'yesterday low': L, 'yesterday close': C})
    first = [x for x in ix if x[0] < 570]
    if len(first) >= 15:
        lv['15-min high'], lv['15-min low'] = max(x[2] for x in first), min(x[3] for x in first)
    step = ROUNDS[n]
    for k in range(-3, 4):
        r = (round(S / step) + k) * step
        lv[f"round number {r:,.0f}"] = r
    calls = [(K, ce.get('openInterest') or 0) for K, ce, pe in rows if K >= S and ce]
    puts = [(K, pe.get('openInterest') or 0) for K, ce, pe in rows if K <= S and pe]
    if calls:
        lv['call OI wall'] = max(calls, key=lambda x: x[1])[0]
    if puts:
        lv['put OI wall'] = max(puts, key=lambda x: x[1])[0]
    pts = sorted((v, 'round number' if k.startswith('round number') else k) for k, v in lv.items() if v)
    merged = []                                  # levels within 0.03% of each other count as one
    for v, k in pts:
        if merged and abs(v - merged[-1][0]) / v < 0.0003:
            merged[-1] = (merged[-1][0], merged[-1][1] + ' + ' + k)
        else:
            merged.append((v, k))
    def row(v, k):
        dp = abs(v - S) / S * 100
        return dict(name=k, px=round(v, 2), pts=round(v - S, 1), pct=round(dp, 2), odds=reach_odds(dp))
    above = [row(v, k) for v, k in merged if v > S * 1.0003][:4]
    below = [row(v, k) for v, k in reversed(merged) if v < S * 0.9997][:4]
    return dict(above=above, below=below)

import dayplan as DP

BEES_KEY = 'NSE_EQ|INF204KB14I2'           # NIFTYBEES: its volume stands in for the index's (an index has no volume)
PLAN = {}                                  # index -> today's day plan: zones, the running scenarios, today's trades
PLAN_BIN = {'nifty': 5, 'sensex': 15}
PLAN_TESTED = {                             # research/quant/dayplan_test.py, 8 Jan 2025 - 2 Dec 2026, 0.65-delta option after costs, 1 lot
    'nifty': 'tested Jan 2025 - Dec 2026: 1,064 trades, 50% won, +Rs 83,698 a lot (2025 -Rs 27,333, 2026 +Rs 1,11,031), worst run -Rs 63,032; traps alone lost',
    'sensex': 'tested Jan 2025 - Dec 2026: 1,037 trades, 49% won, +Rs 18,079 a lot (2025 -Rs 15,597, 2026 +Rs 33,676), worst run -Rs 71,060; traps alone lost'}

def upstox_days(key, back=12):
    """1-minute candles of the sessions before today: {date: [(minute, o, h, l, c, volume)]}."""
    t = now_ist().date()
    d = get(f"https://api.upstox.com/v3/historical-candle/{urllib.parse.quote(key, safe='')}/minutes/1/{t - dt.timedelta(days=1)}/{t - dt.timedelta(days=back)}", 3600, 20)
    out = collections.defaultdict(list)
    for r in d['data']['candles']:
        m = int(r[0][11:13]) * 60 + int(r[0][14:16])
        if 555 <= m <= 929:
            out[r[0][:10]].append((m, r[1], r[2], r[3], r[4], r[5] if len(r) > 5 else 0))
    return {k: sorted(v) for k, v in out.items()}

def plan_update(n, S, ix, rows):
    """Builds today's zones (before 09:30 a preview without the first 15 minutes; at 09:30 the day's plan, fixed) and
    feeds the closed minutes to the scenarios. Returns the new events [(minute, 'entry' | 'exit', trade)]."""
    spec, now = INDEX[n], now_ist()
    today, m_now = str(now.date()), now.hour * 60 + now.minute
    P = PLAN.get(n)
    if not P or P['day'] != today:
        P = PLAN[n] = dict(day=today, run=None, fed=0, zones=None, built=None)
    final = m_now >= 570 and any(x[0] >= 569 for x in ix)
    if P['zones'] is None or (final and P['run'] is None):
        hist, bees = upstox_days(spec['key']), upstox_days(BEES_KEY)
        days = sorted(d for d in hist if d < today and len(hist[d]) >= 300)[-5:]
        if not days:
            return []
        y = hist[days[-1]]
        H, L, C = max(r[2] for r in y), min(r[3] for r in y), y[-1][4]
        Pv, bc = (H + L + C) / 3, (H + L) / 2
        lv = {'yesterday high': H, 'yesterday low': L, 'yesterday close': C, 'CPR top': max(2 * Pv - bc, bc), 'CPR bottom': min(2 * Pv - bc, bc)}
        first = [tuple(x[:5]) for x in ix if x[0] < 570] if final else []
        if first:
            lv['15-min high'], lv['15-min low'] = max(r[2] for r in first), min(r[3] for r in first)
        calls = [(K, ce.get('openInterest') or 0) for K, ce, pe in rows if K >= S and ce]
        puts = [(K, pe.get('openInterest') or 0) for K, ce, pe in rows if K <= S and pe]
        if calls:
            lv['call OI wall'] = max(calls, key=lambda x: x[1])[0]
        if puts:
            lv['put OI wall'] = max(puts, key=lambda x: x[1])[0]
        tv = {x[0]: x[5] for x in upstox_today(BEES_KEY) if x[0] < 570} if final else {}
        zones = DP.build_zones([([r[:5] for r in hist[d]], {r[0]: r[5] for r in bees.get(d, [])}) for d in days], PLAN_BIN[n], lv, first, tv)
        P.update(zones=zones, built='09:30' if final else now.strftime('%H:%M'), run=DP.Day(zones) if final else None, fed=0)
    out = []
    if P['run']:
        for x in ix:
            if P['fed'] < x[0] < m_now:
                ev = P['run'].feed(*x[:5])
                P['fed'] = x[0]
                if ev:
                    out.append((x[0], ev[0], dict(ev[1])))
    return out

def hm(m):
    return f"{m // 60:02d}:{m % 60:02d}"

def plan_view(n, S):
    P = PLAN.get(n)
    if not P or not P['zones']:
        return None
    run = P['run']
    zs = []
    for z in P['zones']:
        if abs(z['mid'] / S - 1) > 0.012:
            continue
        zs.append(dict(lo=round(z['lo'], 1), hi=round(z['hi'], 1), tags=z['tags'], score=z['score'],
                       where='here' if z['lo'] <= S <= z['hi'] else 'above' if z['lo'] > S else 'below'))
    sc = run.sc if run and run.sc is not None else DP.scenarios(P['zones'], S)
    word = {1: 'BUY CALL', -1: 'BUY PUT'}
    scen = []
    for name in ('BREAK UP', 'TRAP UP', 'BREAK DOWN', 'TRAP DOWN'):
        x = sc.get(name)
        if not x:
            continue
        if name.startswith('TRAP'):
            trig = (f"price goes above {x['zone']['hi']:,.0f} and a 5-min candle closes back under it" if x['side'] < 0 else
                    f"price goes below {x['zone']['lo']:,.0f} and a 5-min candle closes back over it")
            stop = "beyond the trap's extreme"
        else:
            trig = f"5-min close {'above' if x['side'] > 0 else 'below'} {x['trigger']:,.0f}"
            stop = f"{x['stop']:,.0f}"
        pts = abs(x['target'] - x['trigger'])
        scen.append(dict(name=name, action=word[x['side']], trigger=trig, target=round(x['target'], 1), target_tags=x['tgt_zone']['tags'],
                         zone_tags=x['zone']['tags'], stop=stop, pts=round(pts), risk=round(abs(x['trigger'] - x['stop'])) if x['stop'] else None,
                         away=round(abs(x['trigger'] - S))))
    trades = [dict(kind=t['kind'], action=word[t['side']], at=hm(t['m']), px=round(t['px'], 1), target=round(t['target'], 1), stop=round(t['stop'], 1),
                   out=hm(t['out_m']), px_out=round(t['px_out'], 1), why=t['why'], pts=t['pts']) for t in (run.trades if run else [])]
    o = run.open if run else None
    return dict(built=P['built'], final=bool(run), zones=zs, scenarios=scen, trades=trades, tested=PLAN_TESTED[n],
                open=o and dict(kind=o['kind'], action=word[o['side']], at=hm(o['m']), px=round(o['px'], 1), target=round(o['target'], 1),
                                stop=round(o['stop'], 1), now_pts=round(o['side'] * (S - o['px']), 1)))

WORDS = {'nifty': ('BUY CALL', 'BUY PUT'), 'sensex': ('BUY CALL', 'BUY PUT'), 'btc': ('BUY', 'SELL'), 'crude': ('BUY', 'SELL'),
         'gold': ('BUY', 'SELL')}

def verdict(asset, votes, gates, plan_up, plan_dn, hold=''):
    """votes: [(name, -1 / 0 / +1, reason)]; gates: reasons no new trade should start now. Three or more of the five votes
    the same way (net) = a trade signal; two = a lean; less = no direction."""
    score = sum(v for _, v, _ in votes)
    up, dn = WORDS[asset]
    why = [dict(v=v, t=t) for _, v, t in votes if t]
    if abs(score) >= 3:
        word = up if score > 0 else dn
        if gates:
            return dict(action='WAIT', tone='flat', lean=1 if score > 0 else -1, score=score, why=why, gates=gates, plan='', hold='',
                        headline=f"{word} signal ({abs(score)} of 5), but not now: " + '; '.join(gates))
        return dict(action=word, tone='up' if score > 0 else 'dn', lean=1 if score > 0 else -1, score=score, why=why, gates=[],
                    plan=plan_up if score > 0 else plan_dn, hold=hold, headline=f"{word}: {abs(score)} of 5 signals agree")
    lean = 1 if score > 0 else -1 if score < 0 else 0
    return dict(action='WAIT', tone='flat', lean=lean, score=score, why=why, gates=gates, plan='', hold='',
                headline=(f"leaning {'up' if lean > 0 else 'down'} ({abs(score)} of 5) - not enough yet" if abs(score) == 2 else
                          'no clear direction - wait'))

def oi_vote(p_now, p_then, oi_now, oi_then, min_move):
    """Price and open interest over the last 15 minutes -> (vote, reason)."""
    if None in (p_now, p_then, oi_now, oi_then) or abs(p_now - p_then) < min_move or oi_now == oi_then:
        return 0, None
    up, oiup = p_now > p_then, oi_now > oi_then
    return (1 if up else -1), ('long build-up' if up and oiup else 'short covering' if up else 'short build-up' if oiup else
                               'long unwinding') + ' in the futures (15 min)'

# ---------------- each asset ----------------
def index_snapshot(n):
    spec = INDEX[n]
    url = f"https://groww.in/v1/api/option_chain_service/v1/option_chain/derivatives/{spec['groww']}"
    g = get(url, 12)
    lp = g.get('livePrice') or {}
    S = float(lp.get('value') or 0)
    pc = float(lp.get('close') or 0)
    oc = g['optionChain']
    ed = oc.get('expiryDetailsDto') or {}
    ex = ed.get('currentExpiry')
    now = now_ist()
    rolled = False
    if ex == str(now.date()) and now.hour * 60 + now.minute >= 900 and len(ed.get('expiryDates') or []) > 1:
        oc = get(url + '?expiry=' + ed['expiryDates'][1], 12)['optionChain']    # from 15:00 on expiry day: the next expiry
        ex, rolled = ed['expiryDates'][1], True
    T = max((dt.datetime.fromisoformat(ex + 'T15:30:00+05:30') - now).total_seconds(), 1800) / (365 * 86400) if ex else None
    lot = (oc.get('expiryDetailsDto') or {}).get('expiryLotSize') or spec['lot']
    rows = sorted((r['callOption']['strikePrice'] / 100, r.get('callOption') or {}, r.get('putOption') or {}) for r in oc['optionChains'] if r.get('callOption'))
    atm = min(rows, key=lambda r: abs(r[0] - S))[0] if rows else None
    near = [r for r in rows if atm and abs(r[0] - atm) <= 12 * (rows[1][0] - rows[0][0] if len(rows) > 1 else 50)]
    opts, ivs, ditm, prem = [], {}, {'CE': None, 'PE': None}, {}
    for K, ce, pe in near:
        for o, call in ((ce, True), (pe, False)):
            if o and o.get('ltp'):
                prem[f"{K:g} {'CE' if call else 'PE'}"] = float(o['ltp'])
            if not o or not T:
                continue
            v = implied(float(o.get('ltp') or 0), S, K, T, call)
            if v:
                opts.append((K, call, v, float(o.get('openInterest') or 0)))
                ivs[(K, call)] = v
                dl = delta(S, K, T, v, call)
                tag = 'CE' if call else 'PE'
                if abs(abs(dl) - 0.65) < 0.08 and (ditm[tag] is None or abs(abs(dl) - 0.65) < abs(abs(ditm[tag][1]) - 0.65)):
                    ditm[tag] = (K, dl, float(o.get('ltp') or 0))
    gx = gex_at(opts, S, T, lot) / 1e7 if opts and T else None          # Rs crore per 1%
    fl = flip_of(opts, S, T, lot) if opts and T else None
    atm_iv = [ivs.get((atm, True)), ivs.get((atm, False))]
    atm_iv = sum(x for x in atm_iv if x) / len([x for x in atm_iv if x]) if any(atm_iv) else None
    # futures
    fut = (g.get('futures') or [{}])[0].get('livePrice') or {}
    F = float(fut.get('ltp') or 0) or None
    basis = F - S if F and S else None
    bq, sq = float(fut.get('totalBuyQty') or 0), float(fut.get('totalSellQty') or 0)
    obi = (bq - sq) / (bq + sq) if bq + sq else None
    foi, fpoi = fut.get('openInterest'), fut.get('prevOpenInterest')
    # the index and its heavyweights, 1-minute candles
    ix = upstox_today(spec['key'])
    closes = [x[4] for x in ix]
    rv15 = rv(closes[-16:]) if len(closes) >= 16 else None
    edge = rv15 / atm_iv if rv15 and atm_iv else None
    imp = {1: 0.0, 5: 0.0}
    movers, have = [], 0
    for nm, key, wn, ws in STOCKS:
        try:
            c = upstox_today(key)
        except Exception:
            continue
        if len(c) < 7:
            continue
        have += 1
        w = (wn if n == 'nifty' else ws) / 100
        for k in (1, 5):
            imp[k] += w * (c[-1][4] / c[-1 - k][4] - 1) * (closes[-1] if closes else S)
        movers.append((nm, (c[-1][4] / c[-6][4] - 1) * 100))
    act = {k: (closes[-1] - closes[-1 - k]) if len(closes) > k else None for k in (1, 5)}
    gap5 = imp[5] - act[5] if have >= 8 and act[5] is not None else None
    imp_dir = 0 if gap5 is None else 1 if gap5 >= spec['imp'] else -1 if gap5 <= -spec['imp'] else 0
    b15 = past(n, 'basis', 15)
    db = basis - b15 if basis is not None and b15 is not None else None
    bas_dir = (1 if db is not None and db >= spec['bas'] and obi is not None and obi >= 0.35 else
               -1 if db is not None and db <= -spec['bas'] and obi is not None and obi <= -0.35 else 0)
    text, d, nal = align(imp_dir, bas_dir, edge, gx)
    sess, active = session_state(ex == str(now.date()))
    fair = None
    try:                                         # the fair basis to the futures' own expiry ("29 Dec '26 ")
        fx = dt.datetime.strptime(((g.get('futures') or [{}])[0].get('expiry') or '').strip(), "%d %b '%y").date()
        fair = S * R * max((fx - now.date()).days, 0) / 365 if S else None
    except ValueError:
        pass
    vwap = float(lp.get('vwapPrice') or 0) or None
    ov, ot = oi_vote(F, past(n, 'fut', 15), foi, past(n, 'foi', 15), spec['bas'])
    votes = [('heavyweights', imp_dir, 'heavyweights pushing up ahead of the index' if imp_dir > 0 else
              'heavyweights pulling down ahead of the index' if imp_dir < 0 else None),
             ('basis', 0 if db is None else 1 if db >= spec['bas'] else -1 if db <= -spec['bas'] else 0,
              None if db is None or abs(db) < spec['bas'] else 'futures bought ahead of spot' if db > 0 else 'futures sold ahead of spot'),
             ('order book', 0 if obi is None else 1 if obi >= 0.2 else -1 if obi <= -0.2 else 0,
              None if obi is None or abs(obi) < 0.2 else 'more buyers than sellers queued in the futures' if obi > 0 else
              'more sellers than buyers queued in the futures'),
             ('futures OI', ov, ot),
             ('VWAP', 0 if not vwap else 1 if S > vwap * 1.0005 else -1 if S < vwap * 0.9995 else 0,
              None if not vwap or abs(S / vwap - 1) < 0.0005 else "above the day's VWAP: buyers in control" if S > vwap else
              "below the day's VWAP: sellers in control")]
    gates = []
    if not active:
        gates.append(sess)
    if edge is not None and edge < 0.70:
        gates.append(f"options cost more than the movement justifies (edge {edge:.2f})")
    out_by = '14:55 (expiry day)' if ex == str(now.date()) else '15:15'
    try:
        mp = move_map(n, S, ix, near)
    except Exception:
        mp = dict(above=[], below=[])
    levels_for = {}
    for tag, sd in (('CE', 1), ('PE', -1)):
        ahead = mp['above'] if sd > 0 else mp['below']
        behind = mp['below'] if sd > 0 else mp['above']
        tgt = next((x for x in ahead if x['pct'] >= 0.15), ahead[-1] if ahead else None)
        stp = next((x for x in behind if x['pct'] >= 0.10), behind[-1] if behind else None)
        nxt = next((x for x in ahead if tgt and abs(x['pts']) > abs(tgt['pts'])), None)
        levels_for[tag] = (tgt, stp, nxt)
    def plan(tag):
        v = ditm[tag]
        tgt, stp, nxt = levels_for[tag]
        if not v:
            return f"buy an in-the-money {tag} near 0.65 delta; out by {out_by}"
        p, dl = v[2], abs(v[1])
        txt = f"buy {v[0]:,.0f} {tag} (delta {dl:.2f}) at about Rs {p:,.1f}"
        if tgt:
            txt += (f"; book at {tgt['name']} {tgt['px']:,.0f} ({abs(tgt['pts']):,.0f} pts away), option about "
                    f"Rs {p + dl * abs(tgt['pts']):,.1f}")
        if stp:
            txt += f"; exit if {stp['name']} {stp['px']:,.0f} breaks (option about Rs {max(p - dl * abs(stp['pts']) - dl * S * 0.0005, p * 0.75):,.1f})"
        if tgt and stp:
            txt += (f"; by distance alone price touches the booking level within the hour about {tgt['odds']}% of the time and the "
                    f"exit about {reach_odds(stp['pct'] + 0.05)}% - the signals have to beat that")
        txt += f"; never more than -25% on the option; out by {out_by}"
        if tgt and nxt:
            txt += (f". If it goes through {tgt['px']:,.0f} without stopping, book most there and keep a small part for "
                    f"{nxt['name']} {nxt['px']:,.0f} (about {nxt['odds']}%), exit for that part moved to {tgt['px']:,.0f}")
        return txt

    vd = verdict(n, votes, gates, plan('CE'), plan('PE'))
    vd['option'] = {1: ditm['CE'] and dict(k=ditm['CE'][0], kind='CE', prem=ditm['CE'][2]),
                    -1: ditm['PE'] and dict(k=ditm['PE'][0], kind='PE', prem=ditm['PE'][2])}
    vd['levels'] = {1: [x and x['px'] for x in levels_for['CE'][:2]], -1: [x and x['px'] for x in levels_for['PE'][:2]]}
    vd['expiry_today'] = ex == str(now.date())
    try:
        events = plan_update(n, S, ix, near)
        pv = plan_view(n, S)
    except Exception as e:
        events, pv = [], dict(error=f"{type(e).__name__}: {e}"[:120])
    live = vd['headline']
    run = (PLAN.get(n) or {}).get('run')
    o = run.open if run else None
    if o:
        tag = 'CE' if o['side'] > 0 else 'PE'
        v = ditm[tag]
        opt = (f"buy {v[0]:,.0f} {tag} (delta {abs(v[1]):.2f}, about Rs {v[2]:,.1f} now); " if v else '')
        vd.update(action=WORDS[n][0 if o['side'] > 0 else 1], tone='up' if o['side'] > 0 else 'dn', lean=o['side'], gates=[],
                  headline=f"{o['kind']} at {hm(o['m'])} ({o['px']:,.1f})",
                  plan=opt + f"target {o['target']:,.0f} ({abs(o['target'] - o['px']):,.0f} pts), exit if {o['stop']:,.0f} trades; out by 15:15. "
                       f"Now {o['side'] * (S - o['px']):+,.0f} pts. Fixed when it started - it does not change minute by minute", hold='')
    else:
        vd.update(action='WAIT', tone='flat', gates=[], plan='', hold='',
                  headline=('Day plan set at ' + pv['built'] + ' - waiting for one of its triggers' if pv and pv.get('final') else
                            'Day plan from 09:30 (zones below are the preview)' if pv and pv.get('zones') else 'Day plan: building'))
    vd['live'] = 'live signals (information only): ' + live
    nums = dict(spot=S, fut=F, basis=basis, obi=obi, gex=gx, flip=fl, atm_iv=atm_iv, rv=rv15, edge=edge, imp5=imp[5], act5=act[5], gap5=gap5, foi=foi,
                vwap=vwap, score=vd['score'], action=vd['action'])
    cards = [
        card('A', 'Heavyweight impulse', '-' if gap5 is None else f"{imp[5]:+.1f} vs index {act[5]:+.1f} pts (5 min): gap {gap5:+.1f}",
             'up' if imp_dir > 0 else 'dn' if imp_dir < 0 else 'flat',
             f"top-10 stocks' weighted move against the index; a gap of {spec['imp']}+ points = pressure the index hasn't shown yet"
             + (f" ({have}/10 stocks)" if have < 10 else '') + ('; 5-min movers: ' + ', '.join(f"{a} {b:+.2f}%" for a, b in sorted(movers, key=lambda x: -abs(x[1]))[:4]) if movers else '')),
        card('B', 'Dealer gamma (GEX)', '-' if gx is None else f"{gx:+,.0f} Rs cr per 1%" + (f"; flip {fl:,.0f}" if fl else '; no flip within 4%'),
             'dn' if gx is not None and gx < 0 else 'up' if gx is not None else 'flat',
             ('NEGATIVE: dealers add to moves - trends run, option buyers can chase' if gx is not None and gx < 0 else
              'POSITIVE: dealers damp moves - pinning between walls, take quick scalps only') + ' (assumes dealers long calls, short puts; our test of 32 days found no difference in how far price moved)'),
        card('C', 'Basis + order book', '-' if basis is None else f"futures {F:,.1f}: basis {basis:+.1f}" + (f" ({db:+.1f} in 15 min)" if db is not None else '') +
             (f"; order book {obi:+.2f}" if obi is not None else ''),
             'up' if bas_dir > 0 else 'dn' if bas_dir < 0 else 'flat',
             (f"basis widening {spec['bas']}+ points with buy queue > +0.35 = futures being bought ahead of spot" +
              (f"; fair basis now about {fair:+.0f}" if fair else '') +
              ('; Sensex futures trade thinly, so their price (and this basis) can be stale' if n == 'sensex' else ''))),
        card('D', 'Edge (realised / implied)', '-' if edge is None else f"{edge:.2f} (moving {rv15 * 100:.1f}% vs IV {atm_iv * 100:.1f}% a year)",
             'up' if edge is not None and edge >= 0.85 else 'dn' if edge is not None and edge < 0.70 else 'flat',
             'above 0.85: price moving more than the options charge for - buying has an edge; under 0.70: premiums dear, stay out'),
    ]
    fchg = fut.get('dayChange')                  # the futures' own change today (steadier than the index's late prints)
    extra = [['Futures OI', buildup(float(fchg) if fchg is not None else (S - pc if pc else None), (foi - fpoi) if foi is not None and fpoi is not None else None) +
              (f" ({foi - fpoi:+,} contracts today)" if foi is not None and fpoi is not None else '')],
             ['ITM 0.65-delta strikes', ', '.join(f"{v[0]:,.0f} {k} (delta {abs(v[1]):.2f}, Rs {v[2]:,.1f})" for k, v in ditm.items() if v) or '-'],
             ['Expiry', f"{ex}" + (' - TODAY: flatten 0DTE by 14:55' if ex == str(now.date()) else
                                   ' (today\'s expiry is over: gamma and IV use the next one)' if rolled else '')]]
    return dict(name=spec['name'], px=S, chg=(S - pc) if pc else None, pct=((S / pc - 1) * 100) if pc else None, cards=cards,
                read=text, dir=d, session=sess, active=active, extra=extra, nums=nums, verdict=vd, _prem=prem, map=mp, plan=pv,
                _events=events, _lot=lot)

MCX_KEYS = {}

def mcx_key(sym):
    day = str(now_ist().date())
    if MCX_KEYS.get('day') != day:
        raw = get('https://assets.upstox.com/market-quote/instruments/exchange/MCX.json.gz', 3600 * 6, 30, raw=True)
        rows = json.loads(gzip.decompress(raw))
        t = time.time() * 1000
        for s in ('CRUDEOIL', 'GOLD'):
            fut = [x for x in rows if x.get('instrument_type') == 'FUT' and (x.get('trading_symbol') or '').startswith(s + ' FUT ')
                   and (x.get('expiry') or 0) > t + 2 * 86400 * 1000]
            if fut:
                f = min(fut, key=lambda x: x['expiry'])
                MCX_KEYS[s] = (f['instrument_key'], f['trading_symbol'])
        MCX_KEYS['day'] = day
    return MCX_KEYS.get(sym)

def mcx_snapshot(a):
    spec = MCX[a]
    key, tsym = mcx_key(spec['sym'])
    c = upstox_today(key)
    if not c:
        raise ValueError('no candles today')
    pc = upstox_prev_close(key)
    px = c[-1][4]
    vol5 = sum(x[5] for x in c[-5:])
    vavg = sum(x[5] for x in c) / len(c) * 5
    surge = vol5 / vavg if vavg else None
    dp5 = px - c[-6][4] if len(c) > 6 else None
    imp_dir = (1 if surge and surge >= 1.5 and dp5 and dp5 > 0 else -1 if surge and surge >= 1.5 and dp5 and dp5 < 0 else 0)
    oi, oi0 = c[-1][6], c[0][6]
    oi15 = c[-16][6] if len(c) > 16 else None
    intl, _ = yahoo(spec['intl'])
    inr, _ = yahoo('INR=X')
    par = spec['conv'](intl, inr) if intl and inr else None
    prem = (px / par - 1) * 100 if par else None
    p30 = past(a, 'prem', 30)
    dprem = prem - p30 if prem is not None and p30 is not None else None
    rv15 = rv([x[4] for x in c[-16:]]) if len(c) >= 16 else None
    vw = sum(x[4] * x[5] for x in c) / sum(x[5] for x in c) if sum(x[5] for x in c) else None
    p15 = c[-16][4] if len(c) > 16 else None
    ov, ot = oi_vote(px, p15, oi, oi15, px * 0.0005)
    mom = (px / p15 - 1) * 100 if p15 else None
    votes = [('volume', imp_dir, 'a volume surge pushing price up' if imp_dir > 0 else 'a volume surge pushing price down' if imp_dir < 0 else None),
             ('futures OI', ov, ot),
             ('VWAP', 0 if not vw else 1 if px > vw * 1.0005 else -1 if px < vw * 0.9995 else 0,
              None if not vw or abs(px / vw - 1) < 0.0005 else "above the day's VWAP: buyers in control" if px > vw else "below the day's VWAP: sellers in control"),
             ('premium', 0 if dprem is None else 1 if dprem >= 0.05 else -1 if dprem <= -0.05 else 0,
              None if dprem is None or abs(dprem) < 0.05 else 'Indian buyers paying up over the world price' if dprem > 0 else 'the Indian premium shrinking'),
             ('momentum', 0 if mom is None else 1 if mom >= 0.15 else -1 if mom <= -0.15 else 0,
              None if mom is None or abs(mom) < 0.15 else f"{'up' if mom > 0 else 'down'} {abs(mom):.2f}% in 15 minutes")]
    open_now = 540 <= now_ist().hour * 60 + now_ist().minute < 1410 and now_ist().weekday() < 5
    st_ = spec['stop']
    vd = verdict(a, votes, [] if open_now else ['MCX is closed'],
                 f"buy the {tsym} future near {px:,.0f}; stop {px * (1 - st_):,.0f} (-{st_:.2%}), target {px * (1 + 2 * st_):,.0f} (+{2 * st_:.2%}); out within an hour",
                 f"sell the {tsym} future near {px:,.0f}; stop {px * (1 + st_):,.0f} (+{st_:.2%}), target {px * (1 - 2 * st_):,.0f} (-{2 * st_:.2%}); out within an hour")
    nums = dict(px=px, vol_surge=surge, oi=oi, prem=prem, rv=rv15, vwap=vw, score=vd['score'], action=vd['action'])
    cards = [
        card('A', 'Volume impulse', '-' if surge is None else f"last 5 min volume {surge:.1f}x the day's average; price {dp5:+,.0f} in 5 min" if dp5 is not None else f"{surge:.1f}x",
             'up' if imp_dir > 0 else 'dn' if imp_dir < 0 else 'flat', '1.5x+ with a move = real money pushing it that way'),
        card('B', 'Dealer gamma (GEX)', 'not available', 'flat', 'no free MCX option chain with open interest'),
        card('C', 'Premium over international', '-' if prem is None else f"{prem:+.2f}% over {spec['intl']} x USD/INR" + (f" ({dprem:+.2f} in 30 min)" if dprem is not None else ''),
             'up' if dprem is not None and dprem >= 0.1 else 'dn' if dprem is not None and dprem <= -0.1 else 'flat',
             'a rising premium = Indian buyers paying up over the world price (the level includes import duty and carry; watch its change)'),
        card('D', 'Realised volatility', '-' if rv15 is None else f"{rv15 * 100:.1f}% a year (15 min)", 'flat', 'no free MCX option IV to compare it with'),
    ]
    extra = [['Futures OI', buildup(px - pc if pc else None, oi - oi15 if oi15 is not None else None) + f" (last 15 min; {oi - oi0:+,} today)"],
             ['Contract', tsym], ['Hours', 'MCX 9:00 - 23:30']]
    return dict(name=spec['name'], px=px, chg=px - pc if pc else None, pct=(px / pc - 1) * 100 if pc else None, cards=cards,
                read='volume pushing ' + ('up' if imp_dir > 0 else 'down') if imp_dir else 'no volume push', dir=imp_dir,
                session='MCX session' if open_now else 'MCX closed', active=open_now, extra=extra, nums=nums, verdict=vd)

def btc_snapshot():
    prem = get('https://fapi.binance.com/fapi/v1/premiumIndex?symbol=BTCUSDT', 12)
    mark, idx = float(prem['markPrice']), float(prem['indexPrice'])
    fund = float(prem['lastFundingRate']) * 100
    basis = mark - idx
    depth = get('https://fapi.binance.com/fapi/v1/depth?symbol=BTCUSDT&limit=20', 8)
    bq = sum(float(x[1]) for x in depth['bids']); aq = sum(float(x[1]) for x in depth['asks'])
    obi = (bq - aq) / (bq + aq) if bq + aq else None
    oih = get('https://fapi.binance.com/futures/data/openInterestHist?symbol=BTCUSDT&period=5m&limit=13', 55)
    oi, oi1h = float(oih[-1]['sumOpenInterest']), float(oih[0]['sumOpenInterest'])
    kl = get('https://fapi.binance.com/fapi/v1/klines?symbol=BTCUSDT&interval=1m&limit=60', 20)
    closes = [float(k[4]) for k in kl]
    v5 = sum(float(k[5]) for k in kl[-5:]); tb5 = sum(float(k[9]) for k in kl[-5:])
    taker = (2 * tb5 - v5) / v5 if v5 else None          # (buys - sells) / volume
    dp1h = closes[-1] - closes[0]
    t24 = get('https://fapi.binance.com/fapi/v1/ticker/24hr?symbol=BTCUSDT', 30)
    # Deribit options: gamma and ATM IV
    gx, fl, atm_iv = None, None, None
    try:
        ob = get('https://www.deribit.com/api/v2/public/get_book_summary_by_currency?currency=BTC&kind=option', 55, 20)['result']
        S = ob[0]['underlying_price'] if ob else mark
        opts, near_exp = [], None
        exps = {}
        for o in ob:
            p = o['instrument_name'].split('-')
            e = dt.datetime.strptime(p[1], '%d%b%y').replace(hour=8, tzinfo=dt.timezone.utc)
            T = (e - dt.datetime.now(dt.timezone.utc)).total_seconds() / (365 * 86400)
            if T <= 1 / 365 / 24 or not o.get('mark_iv'):
                continue
            K, call, v = float(p[2]), p[3] == 'C', o['mark_iv'] / 100
            exps.setdefault(p[1], []).append((T, K, call, v, float(o.get('open_interest') or 0), o.get('underlying_price') or S))
        for e, xs in exps.items():
            for T, K, call, v, oi_, u in xs:
                opts.append((K, call, v, oi_, T))
        if opts:
            gx = sum((1 if c else -1) * gamma(S, K, T, v, 0) * oi_ * S * S * 0.01 for K, c, v, oi_, T in opts) / 1e6
            grid = [S * (1 + k * 0.002) for k in range(-40, 41)]
            vals = [sum((1 if c else -1) * gamma(x, K, T, v, 0) * oi_ * x * x * 0.01 for K, c, v, oi_, T in opts) for x in grid]
            for a_, b_, va, vb in zip(grid, grid[1:], vals, vals[1:]):
                if (va > 0) != (vb > 0):
                    x = a_ + (b_ - a_) * abs(va) / (abs(va) + abs(vb))
                    if fl is None or abs(x - S) < abs(fl - S):
                        fl = x
            e0 = min(exps, key=lambda e: min(x[0] for x in exps[e]) if min(x[0] for x in exps[e]) > 1 / 365 else 9)
            xs = exps[e0]
            k0 = min({x[1] for x in xs}, key=lambda k: abs(k - S))
            iv0 = [x[3] for x in xs if x[1] == k0]
            atm_iv = sum(iv0) / len(iv0) if iv0 else None
    except Exception:
        pass
    r = [math.log(b / a) for a, b in zip(closes[-16:], closes[-15:])]
    rv15 = (math.sqrt(sum((x - sum(r) / len(r)) ** 2 for x in r) / (len(r) - 1)) * math.sqrt(365 * 1440)) if len(r) > 5 else None
    edge = rv15 / atm_iv if rv15 and atm_iv else None
    b15 = past('btc', 'basis', 15)
    db = basis - b15 if b15 is not None else None
    imp_dir = 1 if taker is not None and taker >= 0.15 else -1 if taker is not None and taker <= -0.15 else 0
    bas_dir = 1 if obi is not None and obi >= 0.35 and (db is None or db >= 0) else -1 if obi is not None and obi <= -0.35 and (db is None or db <= 0) else 0
    text, d, nal = align(imp_dir, bas_dir, edge, gx)
    tv = sum(float(k[5]) for k in kl)
    vw = sum((float(k[2]) + float(k[3]) + float(k[4])) / 3 * float(k[5]) for k in kl) / tv if tv else None
    ov, ot = oi_vote(closes[-1], closes[-16], oi, float(oih[-4]['sumOpenInterest']) if len(oih) >= 4 else None, closes[-1] * 0.0005)
    votes = [('order flow', imp_dir, 'market buyers outweigh sellers (5 min)' if imp_dir > 0 else 'market sellers outweigh buyers (5 min)' if imp_dir < 0 else None),
             ('order book', 0 if obi is None else 1 if obi >= 0.3 else -1 if obi <= -0.3 else 0,
              None if obi is None or abs(obi) < 0.3 else 'bids stacked under price' if obi > 0 else 'offers stacked over price'),
             ('basis', 0 if db is None else 1 if db >= 5 else -1 if db <= -5 else 0,
              None if db is None or abs(db) < 5 else 'perpetual bid up over the index' if db > 0 else 'perpetual sold under the index'),
             ('open interest', ov, ot),
             ('VWAP', 0 if not vw else 1 if mark > vw * 1.0005 else -1 if mark < vw * 0.9995 else 0,
              None if not vw or abs(mark / vw - 1) < 0.0005 else "above the last hour's VWAP" if mark > vw else "below the last hour's VWAP")]
    vd = verdict('btc', votes, [],
                 f"buy BTC near {mark:,.0f}; stop {mark * 0.996:,.0f} (-0.4%), target {mark * 1.008:,.0f} (+0.8%); out within an hour",
                 f"sell BTC near {mark:,.0f}; stop {mark * 1.004:,.0f} (+0.4%), target {mark * 0.992:,.0f} (-0.8%); out within an hour",
                 '' if gx is None else 'options dealers add to moves (negative gamma)' if gx < 0 else 'options dealers damp moves (positive gamma)')
    nums = dict(px=mark, basis=basis, fund=fund, obi=obi, oi=oi, taker=taker, gex=gx, flip=fl, atm_iv=atm_iv, rv=rv15, edge=edge,
                vwap=vw, score=vd['score'], action=vd['action'])
    cards = [
        card('A', 'Aggressive order flow', '-' if taker is None else f"taker buys - sells {taker:+.2f} of volume (5 min)",
             'up' if imp_dir > 0 else 'dn' if imp_dir < 0 else 'flat', 'real market orders (Binance taker volume): +0.15 = buyers lifting the offer'),
        card('B', 'Dealer gamma (Deribit)', '-' if gx is None else f"{gx:+,.1f} $m per 1%" + (f"; flip {fl:,.0f}" if fl else '; no flip within 8%'),
             'dn' if gx is not None and gx < 0 else 'up' if gx is not None else 'flat',
             ('NEGATIVE: moves get amplified' if gx is not None and gx < 0 else 'POSITIVE: moves get damped') + ' (assumes dealers long calls, short puts; our test of 32 days found no difference in how far price moved)'),
        card('C', 'Basis + order book', f"perp - index {basis:+.1f} $" + (f" ({db:+.1f} in 15 min)" if db is not None else '') +
             f"; funding {fund:+.4f}%" + (f"; order book {obi:+.2f}" if obi is not None else ''),
             'up' if bas_dir > 0 else 'dn' if bas_dir < 0 else 'flat', 'book > +0.35 with the basis not falling = bids stacked under price'),
        card('D', 'Edge (realised / implied)', '-' if edge is None else f"{edge:.2f} (moving {rv15 * 100:.0f}% vs IV {atm_iv * 100:.0f}% a year)",
             'up' if edge is not None and edge >= 0.85 else 'dn' if edge is not None and edge < 0.70 else 'flat', 'above 0.85: moving more than options price in'),
    ]
    extra = [['Open interest', buildup(dp1h, oi - oi1h) + f" (1 hour: {oi - oi1h:+,.0f} BTC)"], ['Funding', f"{fund:+.4f}% per 8 hours"]]
    return dict(name='BTC (Binance perpetual)', px=mark, chg=float(t24['priceChange']), pct=float(t24['priceChangePercent']), cards=cards,
                read=text, dir=d, session='24 hours', active=True, extra=extra, nums=nums, verdict=vd)

def regime_snapshot():
    out = {}
    try:
        vx = upstox_today('NSE_INDEX|India VIX')
        pc = upstox_prev_close('NSE_INDEX|India VIX')
        out['vix'] = (vx[-1][4], (vx[-1][4] / pc - 1) * 100 if pc else None) if vx else (None, None)
    except Exception:
        out['vix'] = (None, None)
    for k in ('es', 'brent', 'inr', 'comex', 'wti'):
        try:
            out[k] = yahoo(YAHOO[k])
        except Exception:
            out[k] = (None, None)
    risk = ((out['es'][1] or 0) <= -1 or (out['vix'][1] or 0) >= 8 or (out['inr'][1] or 0) >= 0.3)
    return dict(items=[['India VIX', out['vix']], ['S&P 500 futures', out['es']], ['Brent', out['brent']], ['USD/INR', out['inr']],
                       ['WTI', out['wti']], ['COMEX gold', out['comex']]],
                risk_off=risk, note='RISK-OFF: global stress - big moves likelier' if risk else 'no global stress')

# ---------------- the signals' own record (paper) ----------------
TRACK = dict(open={}, closed=[], cool={})
NOTIFY = []
INDEXES = ('nifty', 'sensex')

def track_file():
    return os.path.join(DATA_DIR, 'flow', 'signals.jsonl')

def track_write(e):
    os.makedirs(os.path.join(DATA_DIR, 'flow'), exist_ok=True)
    with open(track_file(), 'a') as f:
        f.write(json.dumps(e, separators=(',', ':')) + '\n')

def track_load():
    try:
        with open(track_file()) as f:
            for line in f:
                try:
                    e = json.loads(line)
                except ValueError:
                    continue
                if e.get('ev') == 'open':
                    TRACK['open'][e['asset']] = e
                elif e.get('ev') == 'close':
                    o = TRACK['open'].pop(e['asset'], None)
                    if o:
                        TRACK['closed'].append(dict(o, **{k: e.get(k) for k in ('out_at', 'why_out', 'ret', 'px_out', 'idx_out', 'pts', 'rs')}))
    except OSError:
        pass
    today = str(now_ist().date())
    for a, o in list(TRACK['open'].items()):            # an index / MCX trade can't run into another day
        if o.get('day') != today and a != 'btc':
            TRACK['open'].pop(a)

def tell(text, title, a):
    for f in NOTIFY:
        try:
            f(text, title, a)
        except Exception:
            pass

def track_plan(a, s):
    """Nifty / Sensex: a paper trade opens when a day-plan scenario triggers and closes when it ends (target, stop,
    15:15), the 0.65-delta option at its live price."""
    now = now_ist()
    m_now = now.hour * 60 + now.minute
    vd = s['verdict']
    for m, kind, t in s.get('_events') or []:
        o = TRACK['open'].get(a)
        if kind == 'entry' and not o and m >= m_now - 3:
            op = (vd.get('option') or {}).get(t['side'])
            if not op:
                continue
            key = f"{op['k']:g} {op['kind']}"
            o = dict(ev='open', asset=a, day=str(now.date()), t=time.time(), at=now.strftime('%Y-%m-%d ') + hm(m), side=t['side'],
                     action=WORDS[a][0 if t['side'] > 0 else 1], px=round(t['px'], 2), scenario=t['kind'], opt=key,
                     entry=(s.get('_prem') or {}).get(key) or op['prem'], tgt_idx=round(t['target'], 2), stp_idx=round(t['stop'], 2),
                     lot=s.get('_lot'), why=[t['kind']], plan=vd.get('plan'))
            track_write(o)
            TRACK['open'][a] = o
            tell(f"FLOW {o['action']} {s['name']} ({t['kind']} at {o['px']:,.1f}): {key} at about Rs {o['entry']:,.1f}; "
                 f"target {t['target']:,.0f} ({abs(t['target'] - t['px']):,.0f} pts), exit if {t['stop']:,.0f} trades; out by 15:15. Paper.",
                 f"{s['name']} {o['action']} {key} ({t['kind']})", a)
        elif kind == 'exit' and o and o.get('scenario'):
            cur = (s.get('_prem') or {}).get(o['opt']) or o['entry']
            ret = cur / o['entry'] - 1
            c = dict(ev='close', asset=a, out_at=now.strftime('%Y-%m-%d ') + hm(m), why_out=t['why'], ret=round(ret * 100, 2), px_out=cur,
                     idx_out=round(t['px_out'], 2), pts=t['pts'], rs=round((cur - o['entry']) * (o.get('lot') or 0)))
            track_write(c)
            TRACK['open'].pop(a)
            TRACK['closed'].append(dict(o, **c))
            tell(f"FLOW EXIT {s['name']} {o['opt']}: {t['why']}, index {t['pts']:+,.1f} pts, option {o['entry']:,.1f} -> {cur:,.1f} "
                 f"({ret * 100:+.1f}%, Rs {c['rs']:+,} a lot). Paper.", f"{s['name']} EXIT ({t['why']}) {t['pts']:+,.0f} pts", a)

def track(a, s):
    vd = s.get('verdict')
    if not vd:
        return
    if a in INDEXES and not (TRACK['open'].get(a) and not TRACK['open'][a].get('scenario')):
        return track_plan(a, s)
    now = now_ist()
    m, t = now.hour * 60 + now.minute, time.time()
    o = TRACK['open'].get(a)
    if o:
        lvl = None
        if a in INDEXES:
            cur = (s.get('_prem') or {}).get(o['opt'])
            if cur is None:
                return
            ret = cur / o['entry'] - 1
            tg, sp, px, sd = o.get('tgt_idx'), o.get('stp_idx'), s['px'], o['side']
            lvl = ('target level' if tg and sd * (px - tg) >= 0 else
                   'stop level' if sp and sd * (sp - px) >= sp * 0.0005 else
                   'stop' if ret <= -0.25 else None)
        else:
            cur = s['px']
            ret = o['side'] * (cur / o['entry'] - 1)
        why = (lvl if a in INDEXES and lvl else None if a in INDEXES and o.get('tgt_idx') else
               'stop' if ret <= -STOP[a] else 'target' if ret >= (0.30 if a in INDEXES else 2 * STOP[a]) else None)
        why = why or ('60 minutes' if t - o['t'] >= 3600 else
               'end of day' if a in INDEXES and (m >= 915 or (o.get('expiry_today') and m >= 895)) else
               'MCX close' if a in ('crude', 'gold') and m >= 1405 else None)
        if why:
            c = dict(ev='close', asset=a, out_at=now.strftime('%Y-%m-%d %H:%M'), why_out=why, ret=round(ret * 100, 2), px_out=cur)
            track_write(c)
            TRACK['open'].pop(a)
            TRACK['closed'].append(dict(o, **c))
            TRACK['cool'][a] = t
            tell(f"FLOW EXIT {s['name']}{' ' + o['opt'] if o.get('opt') else ''}: {why}, {ret * 100:+.1f}% "
                 f"({'option' if a in INDEXES else 'price'} {o['entry']:,.1f} -> {cur:,.1f}). Paper, the Flow signals' own record.",
                 f"{s['name']} FLOW EXIT ({why}) {ret * 100:+.1f}%", a)
        return
    if vd['action'] == 'WAIT' or t - TRACK['cool'].get(a, 0) < 900:
        return
    side = 1 if vd['tone'] == 'up' else -1
    o = dict(ev='open', asset=a, day=str(now.date()), t=t, at=now.strftime('%Y-%m-%d %H:%M'), side=side, action=vd['action'],
             px=s['px'], why=[w['t'] for w in vd['why'] if w['v'] == side], plan=vd['plan'])
    if a in INDEXES:
        op = (vd.get('option') or {}).get(side)
        if not op:
            return
        key = f"{op['k']:g} {op['kind']}"
        tg, sp = ((vd.get('levels') or {}).get(side) or [None, None])
        o.update(opt=key, entry=(s.get('_prem') or {}).get(key) or op['prem'], expiry_today=vd.get('expiry_today'), tgt_idx=tg, stp_idx=sp)
    else:
        o['entry'] = s['px']
    track_write(o)
    TRACK['open'][a] = o
    tell(f"FLOW {vd['action']} {s['name']}: {vd['plan']}. Why: {', '.join(o['why'])}. "
         f"{vd.get('hold') + '. ' if vd.get('hold') else ''}Paper: the Flow signals are new and untested - watch their record first.",
         f"{s['name']} FLOW {vd['action']}{' ' + o['opt'] if o.get('opt') else ''}", a)

def track_stats(a=None):
    cs = [c for c in TRACK['closed'] if a is None or c['asset'] == a]
    if not cs:
        return dict(n=0)
    return dict(n=len(cs), won=sum((c.get('ret') or 0) > 0 for c in cs), avg=round(sum(c.get('ret') or 0 for c in cs) / len(cs), 2),
                since=min(c['at'] for c in cs)[:10],
                pts=round(sum(c.get('pts') or 0 for c in cs), 1), rs=sum(c.get('rs') or 0 for c in cs),
                last=[dict(at=c['at'][5:], out=(c.get('out_at') or '')[11:], what=c['action'] + (' ' + c['opt'] if c.get('opt') else ''),
                           kind=c.get('scenario'), px=c.get('px'), idx_out=c.get('idx_out'), pts=c.get('pts'), entry=c.get('entry'),
                           px_out=c.get('px_out'), ret=c.get('ret'), rs=c.get('rs'), why=c.get('why_out')) for c in cs[-12:]][::-1])

def refresh():
    jobs = [('nifty', lambda: index_snapshot('nifty')), ('sensex', lambda: index_snapshot('sensex')), ('crude', lambda: mcx_snapshot('crude')),
            ('gold', lambda: mcx_snapshot('gold')), ('btc', btc_snapshot), ('regime', regime_snapshot)]
    for a, f in jobs:
        try:
            s = f()
            s['at'] = now_ist().strftime('%H:%M:%S')
            vd = s.get('verdict')
            if vd:
                track(a, s)
                o = TRACK['open'].get(a)
                s['track'] = dict(stats=track_stats(a), all=track_stats(),
                                  open=o and dict(at=o['at'][11:], action=o['action'], opt=o.get('opt'), entry=o['entry'], plan=o.get('plan'),
                                                kind=o.get('scenario'), px=o.get('px'), cur=(s.get('_prem') or {}).get(o.get('opt'))))
            with LOCK:
                STATE[a] = s
            if 'nums' in s:
                HIST[a].append((time.time(), s['nums']))
        except Exception as e:
            with LOCK:
                old = STATE.get(a) or {}
                STATE[a] = dict(old, error=f"{type(e).__name__}: {e}"[:160])

def record():
    now = now_ist()
    os.makedirs(os.path.join(DATA_DIR, 'flow'), exist_ok=True)
    with LOCK:
        row = dict(t=now.strftime('%H:%M'), **{a: s.get('nums') for a, s in STATE.items() if s.get('nums')})
        row['regime'] = {k: v for k, v in (STATE.get('regime') or {}).get('items', [])}
    with open(os.path.join(DATA_DIR, 'flow', f"{now.date()}.jsonl"), 'a') as f:
        f.write(json.dumps(row, separators=(',', ':')) + '\n')

def start(data_dir, notify=None):
    """The background loop: everything every 15 seconds, one recorded row a minute; notify(text, title, asset) for each
    Flow trade opened or closed."""
    global DATA_DIR
    if THREAD:
        return
    DATA_DIR = data_dir
    if notify:
        NOTIFY.append(notify)
    track_load()
    def run():
        last = None
        while True:
            try:
                refresh()
                m = now_ist().strftime('%Y-%m-%d %H:%M')
                if m != last:
                    last = m
                    record()
            except Exception as e:
                print(f"  (flow: {e})")
            time.sleep(15)
    THREAD.append(threading.Thread(target=run, daemon=True))
    THREAD[0].start()

def snapshot():
    with LOCK:
        return {a: {k: v for k, v in s.items() if k != 'nums' and not k.startswith('_')} for a, s in STATE.items()}

def page():
    """The Flow page, read from flow.html next to this file (a change shows without a restart)."""
    p = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'flow.html')
    with open(p, encoding='utf-8') as f:
        return f.read()
