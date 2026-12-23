"""What does the market look like BEFORE a big move? (asked on 23 December 2026.) Daily candles as far back as free data
goes (../.cache/long: Sensex 1997, Nifty 2007, crude and gold 2000, Bitcoin 2014; big_moves_data.py fetches them) and the
positions NSE publishes every evening (FIIs, proprietary desks, retail "clients") from 2012.

BIG day: the day's move from the evening before is in the largest tenth of the last 250 days. For everything known the
evening before (and the open): how often a big day follows, and how often that big day is UP. Then the direction alone:
the next day and the next 5 days after each state, first half of the history against the second half.

    python big_moves.py
"""
import json, os, sys
import numpy as np, pandas as pd

L = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '.cache', 'long')

def daily(n, tz=5.5):
    d = pd.DataFrame(json.load(open(os.path.join(L, f'{n}_d.json'))), columns=list('tohlcv'))
    d.index = pd.to_datetime(d.t + int(tz * 3600), unit='s').dt.normalize()
    d = d[~d.index.duplicated(keep='last')]
    return d[(d.h > 0) & (d.l > 0)]

def frame(n):
    d = daily(n, 5.5 if n in ('nifty', 'sensex', 'vix') else 0)
    r = d.c.pct_change()
    f = pd.DataFrame(index=d.index)
    rng = (d.h - d.l) / d.c
    f['squeeze'] = rng.rolling(3).mean() / rng.rolling(20).mean()          # the last 3 days' range against 20 days'
    f['vol'] = r.rolling(10).std() / r.rolling(120).std()                   # recent movement against the usual
    f['yday'] = r.abs() / r.abs().rolling(20).mean()                        # was today itself big
    f['trend20'] = d.c / d.c.rolling(20).mean() - 1
    f['trend100'] = d.c / d.c.rolling(100).mean() - 1
    f['ret5'] = d.c.pct_change(5)
    f['closepos'] = (d.c - d.l) / (d.h - d.l).replace(0, np.nan)
    f['nxt'] = r.shift(-1)
    f['nxt5'] = d.c.shift(-5) / d.c - 1
    f['big'] = (r.abs() >= r.abs().rolling(250).quantile(0.9)).shift(-1).astype(float)
    f['gap'] = (d.o.shift(-1) / d.c - 1)
    f['intraday'] = (d.c / d.o - 1).shift(-1)
    return f.iloc[250:-5], d

def table(n, f, cols):
    base, up = f.big.mean(), (f.nxt[f.big == 1] > 0).mean()
    print(f"\n{n.upper()} {f.index[0]:%Y-%m-%d} - {f.index[-1]:%Y-%m-%d}, {len(f)} days: big day {100 * base:.0f}% of days, {100 * up:.0f}% of those UP")
    half = f.index[len(f) // 2]
    for c, lab in cols:
        g = f.dropna(subset=[c])
        q = g[c].rank(pct=True)
        cells = []
        for a, b, w in ((0, .2, 'lowest fifth'), (.8, 1.01, 'highest fifth')):
            x = g[(q > a) & (q <= b)]
            bx = x[x.big == 1]
            h1, h2 = x[x.index < half], x[x.index >= half]
            cells.append(f"{w}: big {100 * x.big.mean():3.0f}% (UP {100 * (bx.nxt > 0).mean():3.0f}%), next 5 days {100 * h1.nxt5.mean():+.2f}% / {100 * h2.nxt5.mean():+.2f}%")
        print(f"  {lab:36} " + ' | '.join(cells))

if __name__ == '__main__':
    own = [('squeeze', 'last 3 days range / 20 days'), ('vol', 'recent movement / usual'), ('yday', 'size of the day itself'),
           ('closepos', 'close in the day\'s range'), ('ret5', 'last 5 days'), ('trend20', 'against the 20-day average'), ('trend100', 'against the 100-day average')]
    for n in ('sensex', 'nifty', 'crude', 'gold', 'btc'):
        f, d = frame(n)
        cols = list(own)
        if n == 'nifty':
            v = daily('vix').c.reindex(f.index).ffill()
            f['vixchg'], f['vixlvl'] = v.pct_change(5), v / v.rolling(120).mean()
            es = daily('es', 0).c
            p = pd.DataFrame.from_dict({pd.Timestamp(k): {**{'fii': a['FII'][0] - a['FII'][1], 'fiil': a['FII'][0] / max(1, a['FII'][0] + a['FII'][1]),
                 'cll': a['Client'][0] / max(1, a['Client'][0] + a['Client'][1]), 'prol': a['Pro'][0] / max(1, a['Pro'][0] + a['Pro'][1]) if 'Pro' in a else np.nan}}
                 for k, a in json.load(open(os.path.join(L, 'poi.json'))).items() if 'Client' in a}, orient='index').sort_index()
            for c in ('fiil', 'cll', 'prol'):
                f[c] = p[c].reindex(f.index)
                f[c + 'z'] = (p[c] - p[c].rolling(60).mean()).reindex(f.index)
            f['fiichg'] = p.fiil.diff(3).reindex(f.index)
            cols += [('vixlvl', 'India VIX / its 120-day average'), ('vixchg', 'India VIX, 5-day change'), ('fiil', 'FII index-future longs share'),
                     ('fiilz', 'FII longs against their 60 days'), ('fiichg', 'FII longs, 3-day change'), ('cll', 'RETAIL longs share'),
                     ('cllz', 'RETAIL longs against their 60 days'), ('prolz', 'PRO desks against their 60 days')]
        table(n, f, cols)
        print(f"  overnight (close to open) {100 * f.gap.mean() * 250:+.1f}% a year | open to close {100 * f.intraday.mean() * 250:+.1f}% a year; "
              f"second half: {100 * f.gap[len(f) // 2:].mean() * 250:+.1f}% | {100 * f.intraday[len(f) // 2:].mean() * 250:+.1f}%")
        if n == 'nifty':                                            # the odds the Flow screen shows (alerts/flow.py BIG_ODDS)
            q = pd.qcut(f.vixlvl, 5)
            print('  big-day odds by India VIX / its 120-day average: ' + ', '.join(f"up to {k.right:.2f}: {100 * g.big.mean():.0f}% (since 2018 {100 * g.big[g.index >= '2018'].mean():.0f}%)" for k, g in f.groupby(q, observed=True)))
