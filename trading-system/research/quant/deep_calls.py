"""Does the heavy model (deep_model.py) help the app's own calls? For every recorded call (../.cache/app_history.json,
the app's breakout / magnet / other calls with how far they went for and against) at or after 09:30, the model's
reading at that minute - learnt from earlier months only - : its chance of +0.20% first in the call's direction, and
how far it expected price to travel in the next hour. Calls split by those readings.

    python deep_calls.py nifty        (after deep_model.py nifty)
"""
import json, os, pickle, sys
import numpy as np, pandas as pd

NM = (sys.argv[1] if len(sys.argv) > 1 else 'nifty').lower()
CACHE = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '.cache')
R = pickle.load(open(os.path.join(CACHE, f'deep_{NM}.pkl'), 'rb'))
P = (R['P_h'] + R['P_e'] + R['P_n']) / 3
pos = {t: i for i, t in enumerate(R['idx'])}
calls = [c for c in json.load(open(os.path.join(CACHE, 'app_history.json')))['calls'] if c['index'] == NM.upper()]
rows = []
for c in calls:
    t = pd.Timestamp(f"{c['d']} {c['time']}")
    i = pos.get(t)
    if i is None or np.isnan(P[i, 0]):
        continue
    sd = 1 if c['side'] == 'BUY' else -1
    agree = (P[i, 2] - P[i, 0]) * sd
    rows.append(dict(d=c['d'], setup=c['setup'], ok=bool(c['success']), pts=c.get('pts') or 0, mfe=c.get('mfe') or 0,
                     mae=c.get('mae') or 0, agree=agree, travel=R['U'][i] + R['D'][i]))
df = pd.DataFrame(rows)
print(f"{NM.upper()}: {len(df)} of {len(calls)} calls have a model reading (09:30 on, from 2024; the model never saw that month)")
if len(df):
    for col, lab in (('agree', "model's lean with the call (up chance - down chance, call's side)"), ('travel', 'expected travel next hour (bps)')):
        q = df[col].quantile([1 / 3, 2 / 3]).values
        for nm_, m in (('lowest third', df[col] <= q[0]), ('middle', (df[col] > q[0]) & (df[col] <= q[1])), ('highest third', df[col] > q[1])):
            x = df[m]
            print(f"  {lab:62} {nm_:14} {len(x):3} calls: success {100 * x.ok.mean():3.0f}%, points {x.pts.sum():+8.1f}, "
                  f"went for median {x.mfe.median():.1f} / against {x.mae.median():.1f}")
