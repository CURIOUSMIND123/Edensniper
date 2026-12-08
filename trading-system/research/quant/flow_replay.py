"""The Flow screen's signals replayed through one day, minute by minute, as if the screen had been on (asked on 8 December
2026: "what trades could it have given me today, when, and how much with Rs 50,000").

    python flow_replay.py [day]        (default: today; Upstox's intraday candles serve only today)

Same thresholds as alerts/flow.py. Data: Upstox 1-minute candles of Nifty, Sensex, their near futures (price, volume,
open interest) and the 10 heaviest stocks; the option chains the server recorded every minute (../.cache/oi_rec,
/api/oi_files) for the 0.65-delta strike, its price and the at-the-money implied volatility; MCX crude / gold near
futures, Yahoo WTI / COMEX gold / USD/INR 1-minute. Not recorded for past minutes: the futures' buy / sell queue (that
vote sits out, so 3 of the other 4 must agree) - and Bitcoin (Binance's futures data is not reachable from here).

Money: Rs 50,000; each option trade uses at most 30% of the account (Rs 15,000) - as many lots as fit, or 1 lot if one
lot fits in half the account; Rs 60 a round trip for brokerage and charges. Crude: 1 crude-mini lot (10 barrels,
Rs 10 a rupee of price). Gold: a full gold-mini lot needs more margin than Rs 50,000, so gold is shown in points.
"""
import datetime as dt, json, math, os, sys, urllib.parse, urllib.request
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'alerts'))
import flow as F

DAY = sys.argv[1] if len(sys.argv) > 1 else str(dt.datetime.now(F.IST).date())
CACHE = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '.cache')
CAP0, SHARE, CHARGES = 50000.0, 0.30, 60.0
IDX = {'nifty': dict(key='NSE_INDEX|Nifty 50', fut='NSE_FO|58875', lot=65, imp=6, bas=5),
       'sensex': dict(key='BSE_INDEX|SENSEX', fut='BSE_FO|1145756', lot=20, imp=20, bas=15)}
MCXK = {'crude': ('MCX_FO|576264', 'CL=F', lambda p, inr: p * inr, 0.004), 'gold': ('MCX_FO|559933', 'GC=F', lambda p, inr: p * inr / 31.1035 * 10, 0.0025)}

def get(url):
    req = urllib.request.Request(url, headers={'Accept': 'application/json', 'User-Agent': 'Mozilla/5.0'})
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.load(r)

def load():
    p = os.path.join(CACHE, f'replay_{DAY}.json')
    if os.path.exists(p):
        return json.load(open(p))
    keys = [v['key'] for v in IDX.values()] + [v['fut'] for v in IDX.values()] + [s[1] for s in F.STOCKS] + [v[0] for v in MCXK.values()]
    d = {'upstox': {}, 'yahoo': {}}
    for k in keys:
        rows = get(f"https://api.upstox.com/v3/historical-candle/intraday/{urllib.parse.quote(k, safe='')}/minutes/1")['data']['candles']
        d['upstox'][k] = {int(r[0][11:13]) * 60 + int(r[0][14:16]): r[1:7] + ([0] * (7 - len(r))) for r in rows if r[0][:10] == DAY}
    for sym in ('CL=F', 'GC=F', 'INR=X'):
        y = get(f"https://query1.finance.yahoo.com/v8/finance/chart/{urllib.parse.quote(sym)}?interval=1m&range=1d")['chart']['result'][0]
        out = {}
        for t, c in zip(y['timestamp'], y['indicators']['quote'][0]['close']):
            x = dt.datetime.fromtimestamp(t, F.IST)
            if c and str(x.date()) == DAY:
                out[x.hour * 60 + x.minute] = c
        d['yahoo'][sym] = out
    json.dump(d, open(p, 'w'))
    return d

D = load()
U = {k: {int(m): v for m, v in mm.items()} for k, mm in D['upstox'].items()}
Y = {k: {int(m): v for m, v in mm.items()} for k, mm in D['yahoo'].items()}

def rec(n):
    rows = {}
    p = os.path.join(CACHE, 'oi_rec', f'{DAY}-{n}.jsonl')
    if os.path.exists(p):
        for line in open(p):
            try:
                r = json.loads(line)
                rows[r['m']] = r
            except ValueError:
                pass
    return rows

def hm(m):
    return f"{m // 60:02d}:{m % 60:02d}"

def chain_at(R, m):
    """The recorded chain with the prices at the close of minute m (the recorder's row m + 1)."""
    for k in (1, 2, 3, 0):
        if m + k in R:
            return R[m + k]
    return None

def size(cap, prem, lot):
    one = prem * lot
    n = int(cap * SHARE // one)
    return n if n else (1 if one <= cap * 0.5 else 0)

def index_day(n, cap):
    spec = IDX[n]
    ix, fu = U[spec['key']], U[spec['fut']]
    R = rec(n)
    st = [(U[s[1]], (s[2] if n == 'nifty' else s[3]) / 100) for s in F.STOCKS]
    mins = sorted(m for m in ix if m in fu)
    trades, open_t, cool, signals = [], None, -99, []
    cvw, vv = 0.0, 0.0
    for m in mins:
        o, h, l, c = ix[m][:4]
        cvw += (h + l + c) / 3 * (fu[m][4] or 0)
        vv += fu[m][4] or 0
        if open_t:                                       # follow the open trade on the option's recorded price
            ch = chain_at(R, m)
            px = None
            if ch:
                for row in ch['k']:
                    if row[0] == open_t['k']:
                        px = row[2] if open_t['kind'] == 'CE' else row[4]
            if px:
                ret = px / open_t['entry'] - 1
                why = ('stop' if ret <= -0.18 else 'target' if ret >= 0.30 else '60 minutes' if m - open_t['m'] >= 60 else
                       'end of day' if m >= (895 if open_t['exp_today'] else 915) else None)
                if why:
                    if why == 'target':                  # a limit order at +30% fills there
                        px, ret = open_t['entry'] * 1.30, 0.30
                    pnl = (px - open_t['entry']) * open_t['lots'] * spec['lot'] - CHARGES
                    cap += pnl
                    trades.append(dict(open_t, out=hm(m), exit=px, exit_why=why, ret=ret * 100, pnl=pnl, cap=cap))
                    open_t, cool = None, m
            continue
        if m < 565 or m - 15 not in ix or m - 15 not in fu or m - 5 not in ix:
            continue
        S = c
        imp, have = 0.0, 0
        for rows, w in st:
            if m in rows and m - 5 in rows:
                imp += w * (rows[m][3] / rows[m - 5][3] - 1) * S
                have += 1
        gap5 = imp - (S - ix[m - 5][3]) if have >= 8 else None
        v_imp = 0 if gap5 is None else 1 if gap5 >= spec['imp'] else -1 if gap5 <= -spec['imp'] else 0
        db = (fu[m][3] - S) - (fu[m - 15][3] - ix[m - 15][3])
        v_bas = 1 if db >= spec['bas'] else -1 if db <= -spec['bas'] else 0
        v_oi, t_oi = F.oi_vote(fu[m][3], fu[m - 15][3], fu[m][5], fu[m - 15][5], spec['bas'])
        vw = cvw / vv if vv else None
        v_vw = 0 if not vw else 1 if S > vw * 1.0005 else -1 if S < vw * 0.9995 else 0
        score = v_imp + v_bas + v_oi + v_vw
        if abs(score) < 3:
            continue
        side = 1 if score > 0 else -1
        why = [t for t, v in (('heavyweights ahead', v_imp), ('basis', v_bas), (t_oi or 'futures OI', v_oi), ('VWAP', v_vw)) if v == side]
        gates = []
        active = 565 <= m < 675 or 825 <= m < 890
        ch = chain_at(R, m)
        exp_today = bool(ch and ch['expiry'] == DAY)
        if not active:
            gates.append('outside the windows')
        if exp_today and m >= 895:
            gates.append('expiry day after 14:55')
        if ch:
            T = max((dt.datetime.fromisoformat(ch['expiry'] + 'T15:30:00+05:30') -
                     dt.datetime.fromisoformat(f"{DAY}T{hm(m)}:00+05:30")).total_seconds(), 1800) / (365 * 86400)
            atm = min(ch['k'], key=lambda r: abs(r[0] - S))
            ivs = [F.implied(atm[2], S, atm[0], T, True), F.implied(atm[4], S, atm[0], T, False)]
            ivs = [x for x in ivs if x]
            rv = F.rv([ix[k][3] for k in range(m - 15, m + 1) if k in ix])
            edge = rv / (sum(ivs) / len(ivs)) if ivs and rv else None
            if edge is not None and edge < 0.70:
                gates.append(f'options dear (edge {edge:.2f})')
            best = None
            for row in ch['k']:
                K, ltp = row[0], (row[2] if side > 0 else row[4])
                v = F.implied(ltp, S, K, T, side > 0) if ltp else None
                if v:
                    dl = abs(F.delta(S, K, T, v, side > 0))
                    if abs(dl - 0.65) < 0.08 and (best is None or abs(dl - 0.65) < abs(best[1] - 0.65)):
                        best = (K, dl, ltp)
        else:
            gates.append('no option prices recorded')
            best, edge = None, None
        locked = len(trades) >= 2 and all(t['pnl'] <= 0 for t in trades[-2:])
        if locked:
            gates.append('2 losses in a row today')
        signals.append((m, side, score, why, gates))
        if gates or not best or m - cool < 15:
            continue
        lots = size(cap, best[2], spec['lot'])
        if not lots:
            continue
        open_t = dict(m=m, at=hm(m), side=side, k=best[0], kind='CE' if side > 0 else 'PE', delta=best[1], entry=best[2], lots=lots,
                      idx=S, why=why, exp_today=exp_today, score=score)
    return trades, signals, cap

def mcx_day(a):
    key, intl, conv, stp = MCXK[a]
    c = U[key]
    mins = sorted(c)
    trades, open_t, cool, signals = [], None, -99, []
    tot_v, tot_pv, vols = 0.0, 0.0, []
    prem_hist = {}
    for m in mins:
        o, h, l, cl, v, oi = c[m][:6]
        tot_v += v or 0; tot_pv += cl * (v or 0); vols.append(v or 0)
        inr = next((Y['INR=X'][k] for k in range(m, m - 30, -1) if k in Y['INR=X']), None)
        wp = next((Y[intl][k] for k in range(m, m - 10, -1) if k in Y[intl]), None)
        if inr and wp:
            prem_hist[m] = (cl / conv(wp, inr) - 1) * 100
        if open_t:
            r_lo, r_hi = open_t['side'] * (l / open_t['entry'] - 1), open_t['side'] * (h / open_t['entry'] - 1)
            worst, best = min(r_lo, r_hi), max(r_lo, r_hi)
            why, px = None, None
            if worst <= -stp:
                why, px = 'stop', open_t['entry'] * (1 - open_t['side'] * stp)
            elif best >= 2 * stp:
                why, px = 'target', open_t['entry'] * (1 + open_t['side'] * 2 * stp)
            elif m - open_t['m'] >= 60:
                why, px = '60 minutes', cl
            if why:
                pts = open_t['side'] * (px - open_t['entry'])
                trades.append(dict(open_t, out=hm(m), exit=px, exit_why=why, pts=pts))
                open_t, cool = None, m
            continue
        if m - 16 not in c or len(vols) < 10:
            continue
        vavg = sum(vols) / len(vols) * 5
        surge = sum(vols[-5:]) / vavg if vavg else 0
        dp5 = cl - c[m - 5][3] if m - 5 in c else 0
        v_vol = 1 if surge >= 1.5 and dp5 > 0 else -1 if surge >= 1.5 and dp5 < 0 else 0
        v_oi, t_oi = F.oi_vote(cl, c[m - 15][3], oi, c[m - 15][5], cl * 0.0005)
        vw = tot_pv / tot_v if tot_v else None
        v_vw = 0 if not vw else 1 if cl > vw * 1.0005 else -1 if cl < vw * 0.9995 else 0
        p0, p30 = prem_hist.get(m), next((prem_hist[k] for k in range(m - 30, m - 40, -1) if k in prem_hist), None)
        dprem = p0 - p30 if p0 is not None and p30 is not None else None
        v_pr = 0 if dprem is None else 1 if dprem >= 0.05 else -1 if dprem <= -0.05 else 0
        mom = (cl / c[m - 15][3] - 1) * 100
        v_mo = 1 if mom >= 0.15 else -1 if mom <= -0.15 else 0
        score = v_vol + v_oi + v_vw + v_pr + v_mo
        if abs(score) < 3:
            continue
        side = 1 if score > 0 else -1
        signals.append((m, side, score))
        locked = len(trades) >= 2 and all(t['pts'] <= 0 for t in trades[-2:])
        if m - cool < 15 or locked:
            continue
        open_t = dict(m=m, at=hm(m), side=side, entry=cl, score=score,
                      why=[t for t, v in (('volume surge', v_vol), (t_oi or 'OI', v_oi), ('VWAP', v_vw), ('premium', v_pr), ('momentum', v_mo)) if v == side])
    return trades, signals

if __name__ == '__main__':
    print(f"FLOW SIGNALS REPLAYED THROUGH {DAY} (Rs {CAP0:,.0f} account; options: up to 30% a trade, stop -18%, target +30%, "
          f"an hour at most; Rs {CHARGES:.0f} charges a trade)")
    cap = CAP0
    for n in IDX:
        trades, signals, cap = index_day(n, cap)
        print(f"\n{n.upper()}: {len(signals)} minutes with 3+ signals the same way; {len(trades)} trades taken")
        for t in trades:
            print(f"  {t['at']} {'BUY CALL' if t['side'] > 0 else 'BUY PUT '} {t['k']:,.0f} {t['kind']} (delta {t['delta']:.2f}) x {t['lots']} lot{'s' if t['lots'] > 1 else ''} "
                  f"at Rs {t['entry']:,.2f} ({t['score']:+d}: {', '.join(t['why'])}) -> {t['out']} {t['exit_why']} at Rs {t['exit']:,.2f} "
                  f"({t['ret']:+.1f}%): Rs {t['pnl']:+,.0f}  account Rs {t['cap']:,.0f}")
        blocked = [s for s in signals if s[4]]
        if blocked:
            from collections import Counter
            print('  signals held back: ' + ', '.join(f"{k} ({v} min)" for k, v in Counter(g for s in blocked for g in s[4]).most_common()))
            first = {}
            for m, side, sc, why, gates in blocked:
                key = (side, tuple(gates))
                if key not in first:
                    first[key] = (m, sc, why, gates)
            for (side, _), (m, sc, why, gates) in sorted(first.items(), key=lambda kv: kv[1][0])[:6]:
                print(f"    e.g. {hm(m)} {'BUY CALL' if side > 0 else 'BUY PUT'} ({sc:+d}: {', '.join(why)}) - not taken: {', '.join(gates)}")
    print(f"\nNifty + Sensex: Rs {CAP0:,.0f} -> Rs {cap:,.0f} ({cap - CAP0:+,.0f})")
    for a in MCXK:
        trades, signals = mcx_day(a)
        print(f"\n{a.upper()} (MCX near future): {len(signals)} minutes with 3+ signals; {len(trades)} trades")
        for t in trades:
            rs = f" = Rs {t['pts'] * 10 - CHARGES:+,.0f} on 1 crude-mini lot" if a == 'crude' else ''
            print(f"  {t['at']} {'BUY ' if t['side'] > 0 else 'SELL'} at {t['entry']:,.0f} ({t['score']:+d}: {', '.join(t['why'])}) -> {t['out']} {t['exit_why']} "
                  f"at {t['exit']:,.0f}: {t['pts']:+,.0f} points{rs}")
