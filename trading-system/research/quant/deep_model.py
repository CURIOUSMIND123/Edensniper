"""Heavy model (asked on 8 December 2026: "the math model running heavily on the data ... before the big money decides").
Every minute 09:30-14:30, January 2023 - 2 December 2026, about 140 measurements of the index and what drives it:
returns over 1-90 minutes, volatility, ranges, candle shapes, distance to every level (yesterday, CPR, pivots, the
first 15 minutes, round numbers, the day's average price), the other index, midcap / smallcap, the five heaviest
stocks (their moves against the index, volume surges, buy / sell volume pressure), NiftyBees volume (2025 on), the
evening option OI walls and PCR (2025 on), days to expiry, time, the previous days.

Two questions, each answered by gradient-boosted trees (several settings tried on 2024 only, the best one then used
for 2025-2026), extra trees and a neural network, averaged, and relearned every month from earlier months only:
  1. Which comes first within the next hour: +0.20% or -0.20% (or neither)?
  2. How far will price travel in the next hour (up and down)?
Scored only on months the models had not seen. Trades: when the model is in its most confident 1-5% (the threshold
from earlier months only), into the barrier or an hour, 0.02% cost a trade (spread, charges, an hour's time decay of
an in-the-money option, in index terms).

    python deep_model.py nifty        (or sensex; about 30-60 minutes on 4 cores; writes ../.cache/deep_<nm>.pkl)
    DEEP_BEST=hgb_b python deep_model.py nifty     (a re-run: the trees' setting already chosen on 2024)
"""
import json, os, pickle, sys, time, warnings
import numpy as np, pandas as pd
from sklearn.ensemble import ExtraTreesClassifier, HistGradientBoostingClassifier, HistGradientBoostingRegressor
from sklearn.impute import SimpleImputer
from sklearn.neural_network import MLPClassifier
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

NM = (sys.argv[1] if len(sys.argv) > 1 else 'nifty').lower()
OTHER = 'sensex' if NM == 'nifty' else 'nifty'
CACHE = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '.cache')
B, H, COST = 0.002, 60, 0.0002
END = '2026-12-02'
HEAVY = {'reliance': 0.09, 'hdfcbank': 0.13, 'icicibank': 0.09, 'infy': 0.05, 'tcs': 0.03}
ROUND = {'nifty': 100, 'sensex': 500}[NM]
T0 = time.time()
warnings.filterwarnings('ignore', category=RuntimeWarning)

def log(*a):
    print(f"[{time.time() - T0:6.0f}s]", *a, flush=True)

def load(name):
    d = json.load(open(os.path.join(CACHE, f'{name}.json')))
    ks = [k for k in d if k[:10] <= END]
    df = pd.DataFrame([d[k][:5] for k in ks], index=pd.to_datetime(ks)).sort_index()
    df.columns = ['o', 'h', 'l', 'c', 'v'][:df.shape[1]]
    t = df.index.hour * 60 + df.index.minute
    return df[(t >= 555) & (t <= 929)]

# ---------------------------------------------------------------- data
T = load(f'{NM}_1m')
idx = T.index
day = idx.normalize()
tod = idx.hour * 60 + idx.minute
o, h, l, c = (T[k].values for k in 'ohlc')
lc = np.log(c)
pos = pd.Series(1, index=idx).groupby(day).cumsum().values - 1         # minute number within the day
log('loaded', NM, len(T), 'minutes', T.index[0], T.index[-1])

F = {}
def per_day_shift(x, k):
    s = pd.Series(x, index=idx).groupby(day).shift(k).values
    return s

def masked(x, k):
    x = np.asarray(x, dtype=float).copy()
    x[pos < k] = np.nan
    return x

# own moves (basis points)
for k in (1, 2, 3, 5, 10, 15, 20, 30, 45, 60, 90):
    F[f'r{k}'] = (lc - np.log(per_day_shift(c, k))) * 1e4
day_open = pd.Series(o, index=idx).groupby(day).transform('first').values
F['r_open'] = (lc - np.log(day_open)) * 1e4
r1 = np.r_[np.nan, np.diff(lc)] * 1e4
r1[pos == 0] = np.nan
R1 = pd.Series(r1, index=idx)
for k in (5, 15, 30, 60):
    F[f'vol{k}'] = masked(R1.rolling(k).std().values, k)
    F[f'rng{k}'] = masked((pd.Series(h, index=idx).rolling(k).max() - pd.Series(l, index=idx).rolling(k).min()).values / c * 1e4, k)
    F[f'up{k}'] = masked((pd.Series(h, index=idx).rolling(k).max().values / c - 1) * 1e4, k)
    F[f'dn{k}'] = masked((1 - pd.Series(l, index=idx).rolling(k).min().values / c) * 1e4, k)
F['vol_ratio'] = F['vol15'] / F['vol60']
dhi = pd.Series(h, index=idx).groupby(day).cummax().values
dlo = pd.Series(l, index=idx).groupby(day).cummin().values
F['day_pos'] = (c - dlo) / np.maximum(dhi - dlo, 1e-9)
F['day_rng'] = (dhi - dlo) / c * 1e4
F['twap_d'] = (c / (pd.Series(c, index=idx).groupby(day).cumsum().values / (pos + 1)) - 1) * 1e4
# candle shapes: last minute and last 5 minutes
rng1 = np.maximum(h - l, 1e-9)
F['body1'] = (c - o) / rng1
F['uw1'] = (h - np.maximum(o, c)) / rng1
F['lw1'] = (np.minimum(o, c) - l) / rng1
o5 = per_day_shift(o, 4)
h5 = pd.Series(h, index=idx).rolling(5).max().values
l5 = pd.Series(l, index=idx).rolling(5).min().values
r5 = np.maximum(h5 - l5, 1e-9)
F['body5'] = masked((c - o5) / r5, 5)
F['uw5'] = masked((h5 - np.maximum(o5, c)) / r5, 5)
F['lw5'] = masked((np.minimum(o5, c) - l5) / r5, 5)
# streaks: up minutes among the last 10
F['upmin10'] = masked(pd.Series((r1 > 0).astype(float), index=idx).rolling(10).sum().values, 10)

# daily table and levels
D = T.groupby(day).agg(o=('o', 'first'), h=('h', 'max'), l=('l', 'min'), c=('c', 'last'))
P = D.shift(1)
Pv = (P.h + P.l + P.c) / 3
bc = (P.h + P.l) / 2
tc = 2 * Pv - bc
lev = pd.DataFrame({'yh': P.h, 'yl': P.l, 'yc': P.c, 'cpr_t': np.maximum(tc, bc), 'cpr_b': np.minimum(tc, bc), 'pv': Pv,
                    'r1': 2 * Pv - P.l, 's1': 2 * Pv - P.h, 'r2': Pv + (P.h - P.l), 's2': Pv - (P.h - P.l)})
first15 = T[(tod >= 555) & (tod < 570)].groupby(day[(tod >= 555) & (tod < 570)]).agg(fh=('h', 'max'), fl=('l', 'min'))
lev = lev.join(first15)
L = lev.reindex(day).values
for j, name in enumerate(lev.columns):
    F[f'd_{name}'] = (c / L[:, j] - 1) * 1e4
F['d_round_up'] = (np.ceil(c / ROUND) * ROUND / c - 1) * 1e4
F['d_round_dn'] = (1 - np.floor(c / ROUND) * ROUND / c) * 1e4
F['cpr_w'] = ((lev.cpr_t - lev.cpr_b) / lev.yc * 1e4).reindex(day).values
F['gap'] = ((D.o / P.c - 1) * 1e4).reindex(day).values
F['y_ret'] = ((P.c / P.o - 1) * 1e4).reindex(day).values
F['y_rng'] = ((P.h - P.l) / P.c * 1e4).reindex(day).values
F['y_close_pos'] = ((P.c - P.l) / (P.h - P.l)).reindex(day).values
F['ret5d'] = ((D.c.shift(1) / D.c.shift(6) - 1) * 1e4).reindex(day).values
F['ret20d'] = ((D.c.shift(1) / D.c.shift(21) - 1) * 1e4).reindex(day).values
atr10 = ((D.h - D.l) / D.c).shift(1).rolling(10).mean()
F['atr10'] = (atr10 * 1e4).reindex(day).values
F['rng_vs_atr'] = F['day_rng'] / F['atr10']
F['y_rng_vs_atr'] = F['y_rng'] / F['atr10']

# time and expiry
F['tod'] = tod.values.astype(float)
F['dow'] = idx.day_of_week.values.astype(float)
days = D.index
def expiry_days(nm):
    out = set()
    weeks = pd.Series(days, index=days).groupby(days.to_period('W'))
    for _, ds in weeks:
        d0 = ds.iloc[0]
        if nm == 'nifty':
            wd = 3 if d0 < pd.Timestamp('2025-09-01') else 1
        else:
            wd = 4 if d0 < pd.Timestamp('2025-01-01') else 1 if d0 < pd.Timestamp('2025-09-01') else 3
        tgt = d0 - pd.Timedelta(days=d0.day_of_week) + pd.Timedelta(days=wd)
        ok = [d for d in ds if d <= tgt]
        if ok:
            out.add(ok[-1])
    return sorted(out)
EXP = expiry_days(NM)
dte = {}
for d in days:
    nxt = next((k for k, e in enumerate(EXP) if e >= d), None)
    dte[d] = np.nan if nxt is None else sum(1 for x in days if d <= x < EXP[nxt])
F['dte'] = pd.Series(dte).reindex(day).values.astype(float)
F['expiry_day'] = (F['dte'] == 0).astype(float)

# the other index, midcap, smallcap, heavyweights, NiftyBees
def rel_feats(tag, X, ks=(1, 5, 15, 30, 60), vol=False):
    X = X.reindex(idx).groupby(day).ffill(limit=5)
    xc = np.log(X['c'].values)
    for k in ks:
        rx = (xc - np.log(per_day_shift(X['c'].values, k))) * 1e4
        F[f'{tag}_rel{k}'] = rx - F[f'r{k}']
        if k in (5, 15):
            F[f'{tag}_r{k}'] = rx
    if vol and 'v' in X:
        v = X['v'].fillna(0).values
        sign = np.sign(X['c'].values - X['o'].values)
        V = pd.Series(v, index=idx)
        base = V.rolling(375 * 5, min_periods=375).mean().values
        F[f'{tag}_vz5'] = masked(V.rolling(5).sum().values / np.maximum(base * 5, 1e-9), 5)
        F[f'{tag}_vz15'] = masked(V.rolling(15).sum().values / np.maximum(base * 15, 1e-9), 15)
        F[f'{tag}_press15'] = masked(pd.Series(v * sign, index=idx).rolling(15).sum().values / np.maximum(V.rolling(15).sum().values, 1e-9), 15)
        F[f'{tag}_press5'] = masked(pd.Series(v * sign, index=idx).rolling(5).sum().values / np.maximum(V.rolling(5).sum().values, 1e-9), 5)
    return X

rel_feats('oth', load(f'{OTHER}_1m'))
rel_feats('mid', load('midcap_1m'), ks=(5, 15, 30))
rel_feats('small', load('smallcap_1m'), ks=(5, 15, 30))
comp = {k: 0 for k in (1, 5, 15, 30)}
press = 0
for nm_, w in HEAVY.items():
    rel_feats(nm_, load(f'heavy_{nm_}_1m'), ks=(1, 5, 15, 30), vol=True)
    for k in comp:
        comp[k] = comp[k] + w * np.nan_to_num(F[f'{nm_}_rel{k}'])
    press = press + w * np.nan_to_num(F[f'{nm_}_press15'])
for k in comp:
    F[f'heavy_gap{k}'] = comp[k] / sum(HEAVY.values())
F['heavy_press15'] = press / sum(HEAVY.values())
if os.path.exists(os.path.join(CACHE, 'niftybees_1m.json')):
    rel_feats('bees', load('niftybees_1m'), ks=(5, 15), vol=True)
log('price features', len(F))

# evening option OI (2025 on): walls, PCR
stk_f = os.path.join(CACHE, f'strikes_{NM}.json')
if os.path.exists(stk_f):
    S = json.load(open(stk_f))
    rows = {}
    for d_, x in S.items():
        e = sorted(x)[0]
        ch = {float(k): v for k, v in x[e].items()}
        ce = sum(v[0] for v in ch.values())
        pe = sum(v[1] for v in ch.values())
        rows[pd.Timestamp(d_)] = dict(pcr=pe / ce if ce else np.nan, ch=ch)
    sd = sorted(rows)
    prev = {}
    for d in days:
        k = np.searchsorted(sd, d) - 1
        prev[d] = rows[sd[k]] if k >= 0 and (d - sd[k]).days <= 5 else None
    cw = np.full(len(c), np.nan)
    pw = np.full(len(c), np.nan)
    pcr = np.full(len(c), np.nan)
    dd = day.values
    for d in days:
        r = prev.get(d)
        if not r:
            continue
        m = dd == d.to_datetime64()
        ref = c[m][0]
        ks = [k for k in r['ch'] if abs(k - ref) / ref < 0.03]
        up = [k for k in ks if k >= ref]
        dn = [k for k in ks if k <= ref]
        if up:
            cw[m] = max(up, key=lambda k: r['ch'][k][0])
        if dn:
            pw[m] = max(dn, key=lambda k: r['ch'][k][1])
        pcr[m] = r['pcr']
    F['d_callwall'] = (c / cw - 1) * 1e4
    F['d_putwall'] = (c / pw - 1) * 1e4
    F['pcr_prev'] = pcr
log('features', len(F))

# ---------------------------------------------------------------- labels: first touch of +B / -B within H minutes
up_first = np.full(len(c), np.nan)
up_exc = np.full(len(c), np.nan)
dn_exc = np.full(len(c), np.nan)
first_k = np.full(len(c), np.nan)
starts = np.r_[0, np.flatnonzero(np.diff(day.values.astype('int64')) != 0) + 1, len(c)]
for a, b in zip(starts[:-1], starts[1:]):
    hh, ll, cc = h[a:b], l[a:b], c[a:b]
    n = b - a
    for i in range(n - H):
        fh, fl = hh[i + 1:i + 1 + H], ll[i + 1:i + 1 + H]
        up_exc[a + i] = (fh.max() / cc[i] - 1) * 1e4
        dn_exc[a + i] = (1 - fl.min() / cc[i]) * 1e4
        tu = np.flatnonzero(fh >= cc[i] * (1 + B))
        td = np.flatnonzero(fl <= cc[i] * (1 - B))
        u = tu[0] if len(tu) else 10 ** 6
        dn_ = td[0] if len(td) else 10 ** 6
        if u < dn_:
            up_first[a + i], first_k[a + i] = 1, u
        elif dn_ < u:
            up_first[a + i], first_k[a + i] = -1, dn_
        elif u == dn_ and u < 10 ** 6:
            up_first[a + i], first_k[a + i] = 0, u   # both in the same minute: unknown order
        else:
            up_first[a + i] = 0
close_h = np.full(len(c), np.nan)              # move at the hour's end (for trades that hit neither)
for a, b in zip(starts[:-1], starts[1:]):
    n = b - a
    if n > H:
        close_h[a:b - H] = (c[a + H:b] / c[a:b - H] - 1) * 1e4
log('labels')

X = pd.DataFrame(F, index=idx).astype('float32')
X = X.replace([np.inf, -np.inf], np.nan)
keep = (tod >= 570) & (tod <= 870) & ~np.isnan(up_first)
X, yd, yu, ydn, ch_, fk = X[keep], up_first[keep], up_exc[keep], dn_exc[keep], close_h[keep], first_k[keep]
dk = day[keep]
log('rows', len(X), 'features', X.shape[1])

# ---------------------------------------------------------------- walk-forward
def hgb(**kw):
    p = dict(max_iter=400, learning_rate=0.05, max_leaf_nodes=31, min_samples_leaf=200, l2_regularization=1.0,
             early_stopping=True, validation_fraction=0.15, n_iter_no_change=30, random_state=0)
    p.update(kw)
    return HistGradientBoostingClassifier(**p)

GRID = {'hgb_a': dict(), 'hgb_b': dict(max_leaf_nodes=15, min_samples_leaf=500), 'hgb_c': dict(max_leaf_nodes=63, min_samples_leaf=100, learning_rate=0.03),
        'hgb_d': dict(max_leaf_nodes=31, min_samples_leaf=1000, l2_regularization=5.0)}
months = pd.period_range('2024-01', END[:7], freq='M')
mper = dk.to_period('M')
def logloss(p, y):
    cls = {-1: 0, 0: 1, 1: 2}
    return -np.mean(np.log(np.clip(p[np.arange(len(y)), [cls[v] for v in y]], 1e-9, 1)))

def usable(tr):
    """columns with at least two different values in the training rows (the 2025-only measurements are empty before)"""
    with np.errstate(all='ignore'):
        sd = np.nanstd(X.values[tr], axis=0)
    return np.nan_to_num(sd) > 0

def walk(make, months_, sub=3, impute=False):
    out = np.full((len(X), 3), np.nan)
    for M in months_:
        tr = (mper < M) & (np.arange(len(X)) % sub == 0)
        te = mper == M
        if te.sum() == 0:
            continue
        m = make()
        use = usable(tr)
        Xtr, Xte = X.values[tr][:, use], X.values[te][:, use]
        m.fit(Xtr, yd[tr])
        out[te] = m.predict_proba(Xte)
    return out

# 1. settings chosen on 2024 only
m24 = [M for M in months if M.year == 2024]
t24 = (mper >= m24[0]) & (mper <= m24[-1])
base = np.array([np.mean(yd[mper < m24[0]] == v) for v in (-1, 0, 1)])
log('2024 baseline (class shares) log loss', round(logloss(np.tile(base, (t24.sum(), 1)), yd[t24]), 4))
scores = {}
for name, kw in GRID.items():
    if os.environ.get('DEEP_BEST'):              # the choice already made on 2024 (a re-run): skip the search
        break
    p = walk(lambda: hgb(**kw), m24)
    scores[name] = logloss(p[t24], yd[t24])
    log('2024', name, round(scores[name], 4))
best = os.environ.get('DEEP_BEST') or min(scores, key=scores.get)
log('chosen on 2024:', best)

# 2. all months with the chosen trees + extra trees + neural network
P_h = walk(lambda: hgb(**GRID[best]), months)
log('trees done')
P_e = walk(lambda: make_pipeline(SimpleImputer(strategy='median'), ExtraTreesClassifier(n_estimators=150, min_samples_leaf=300, max_features=0.3, n_jobs=4, random_state=0)), months, sub=4)
log('extra trees done')
P_n = walk(lambda: make_pipeline(SimpleImputer(strategy='median'), StandardScaler(), MLPClassifier(hidden_layer_sizes=(128, 64), alpha=1e-3, max_iter=60, early_stopping=True, random_state=0)), months, sub=6)
log('neural network done')
P = (P_h + P_e + P_n) / 3
pickle.dump(dict(P_h=P_h, P_e=P_e, P_n=P_n), open(os.path.join(CACHE, f'deep_{NM}_cls.pkl'), 'wb'))

# 3. how far it travels (up / down excursion), gradient-boosted regression
def walk_reg(y):
    out = np.full(len(X), np.nan)
    for M in months:
        tr = (mper < M) & (np.arange(len(X)) % 3 == 0)
        te = mper == M
        if te.sum() == 0:
            continue
        m = HistGradientBoostingRegressor(max_iter=400, learning_rate=0.05, min_samples_leaf=300, early_stopping=True, random_state=0)
        use = usable(tr)
        m.fit(X.values[tr][:, use], np.log1p(np.maximum(y[tr], 0)))
        out[te] = np.expm1(m.predict(X.values[te][:, use]))
    return out
U_hat = walk_reg(yu)
D_hat = walk_reg(ydn)
log('excursion models done')

pickle.dump(dict(idx=X.index, yd=yd, yu=yu, ydn=ydn, ch=ch_, fk=fk, P_h=P_h, P_e=P_e, P_n=P_n, U=U_hat, D=D_hat, best=best,
                 scores=scores, cols=list(X.columns), r60=X['rng60'].values), open(os.path.join(CACHE, f'deep_{NM}.pkl'), 'wb'))

# ---------------------------------------------------------------- report
ok = ~np.isnan(P[:, 0])
yr = X.index.year.values
s = P[:, 2] - P[:, 0]
print(f"\n{NM.upper()}: {ok.sum()} unseen minutes, 2024-01 - {END}; +{B * 100:.2f}% / -{B * 100:.2f}% first within {H} minutes")
print("  shares: up first {:.1f}%, down first {:.1f}%, neither {:.1f}%".format(*(100 * np.mean(yd[ok] == v) for v in (1, -1, 0))))
for nm_, PP in (('trees', P_h), ('extra trees', P_e), ('neural net', P_n), ('all three', P)):
    for y_ in (2024, 2025, 2026):
        m = ok & (yr == y_)
        b_ = np.array([np.mean(yd[(yr < y_) & ok] == v) if y_ > 2024 else base[i] for i, v in enumerate((-1, 0, 1))])
        print(f"  {nm_:12} {y_}: log loss {logloss(PP[m], yd[m]):.4f} vs class shares {logloss(np.tile(b_, (m.sum(), 1)), yd[m]):.4f}")
print("\n  the model's side right (of minutes where one side was touched first), by how sure it was (top x% of minutes)")
for y_ in (2024, 2025, 2026):
    m = ok & (yr == y_) & (yd != 0)
    a = np.abs(s[m])
    cells = []
    for q in (100, 50, 20, 10, 5, 2, 1):
        thr = np.percentile(np.abs(s[ok & (yr == y_)]), 100 - q)
        mm = a >= thr
        right = np.sign(s[m][mm]) == yd[m][mm]
        cells.append(f"top {q}%: {100 * right.mean():.1f}% ({mm.sum()})")
    print(f"    {y_}: " + '  '.join(cells))

# trades: threshold from earlier months only; one at a time, to the barrier or the hour
def trades(top):
    res = []
    open_until = None
    sv = s
    for M in months[3:]:
        prior = ok & (mper < M)
        thr = np.percentile(np.abs(sv[prior]), 100 - top)
        for i in np.flatnonzero(mper == M):
            if np.isnan(sv[i]) or abs(sv[i]) < thr:
                continue
            t_ = X.index[i]
            if open_until is not None and t_ < open_until:
                continue
            side = np.sign(sv[i])
            if yd[i] == side:
                r, k = B * 1e4, fk[i]
            elif yd[i] == -side:
                r, k = -B * 1e4, fk[i]
            else:
                r, k = side * ch_[i], H
            if yd[i] == 0 and not np.isnan(fk[i]):     # both in one minute: count it as a loss
                r = -B * 1e4
            res.append((t_, side, r - COST * 1e4))
            open_until = t_ + pd.Timedelta(minutes=int(k) + 1)
    return pd.DataFrame(res, columns=['t', 'side', 'bps'])
print(f"\n  trades (from 2024-04; cost {COST * 1e4:.0f} bps each), in index basis points (1 bp of Nifty 26,000 = 2.6 points)")
for top in (5, 2, 1, 0.5):
    tr = trades(top)
    if tr.empty:
        continue
    by = tr.groupby(tr.t.dt.year).bps.agg(['count', 'mean', 'sum'])
    mon = tr.groupby(tr.t.dt.to_period('M')).bps.sum()
    print(f"    top {top}%: {len(tr)} trades, won {100 * (tr.bps > 0).mean():.0f}%, avg {tr.bps.mean():+.2f} bps, total {tr.bps.sum():+.0f} bps; "
          f"months up {100 * (mon > 0).mean():.0f}%; " + '; '.join(f"{y}: {int(r['count'])} / {r['mean']:+.2f} / {r['sum']:+.0f}" for y, r in by.iterrows()))

# travel: does the model know how far price will go?
rng_a = yu + ydn
rng_p = U_hat + D_hat
m = ~np.isnan(rng_p)
print("\n  how far it travels in the next hour (up + down, bps): model vs the last hour's range as a plain guess")
for y_ in (2024, 2025, 2026):
    mm = m & (yr == y_)
    cm = np.corrcoef(np.log(rng_p[mm]), np.log(rng_a[mm]))[0, 1]
    naive = X['rng60'].values[mm]
    nn = ~np.isnan(naive)
    cn = np.corrcoef(np.log(naive[nn]), np.log(rng_a[mm][nn]))[0, 1]
    dec = pd.qcut(rng_p[mm], 10, labels=False)
    reach = (np.maximum(yu[mm], ydn[mm]) >= 30)
    print(f"    {y_}: correlation model {cm:.2f} / plain guess {cn:.2f}; actual range by model's tenth (lowest -> highest): "
          + ' '.join(f"{np.median(rng_a[mm][dec == q]):.0f}" for q in range(10))
          + f"; touched 0.3% either way: lowest tenth {100 * reach[dec == 0].mean():.0f}%, highest {100 * reach[dec == 9].mean():.0f}%")
skew = U_hat - D_hat
for y_ in (2024, 2025, 2026):
    mm = m & (yr == y_) & (yd != 0)
    top = np.abs(skew[mm]) >= np.percentile(np.abs(skew[m & (yr == y_)]), 90)
    print(f"    {y_}: excursion models' lean (up minus down), top 10%: right side first {100 * np.mean(np.sign(skew[mm][top]) == yd[mm][top]):.1f}% ({top.sum()})")
log('done')
