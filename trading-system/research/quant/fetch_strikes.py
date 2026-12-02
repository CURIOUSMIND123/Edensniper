"""Option OI strike by strike, end of day, for the option-seller box test (seller_box.py): Nifty (NSE) and Sensex (BSE)
F&O bhavcopies from FIRST on. For each day, the two nearest expiries after it: {strike: [call OI, put OI, call OI
change, put OI change, call close, put close]}; also that day's summary for pcr_<index>.json (as fetch_pcr.py makes it,
so levels_style.py's OI WALL calls work for these days).

    python fetch_strikes.py                 (both; or: python fetch_strikes.py sensex)
    python fetch_strikes.py --from 2025-01-01      from an earlier day

Saved to ../.cache/strikes_<index>.json. Known after the close: a day's numbers are for the next session.
"""
import collections, csv, datetime as dt, io, json, os, sys, zipfile
import fetch_pcr as FP

FIRST = dt.date(2026, 8, 20)

def rows_of(name, d):
    ymd = d.replace('-', '')
    if name == 'nifty':
        raw = FP.get(f"https://nsearchives.nseindia.com/content/fo/BhavCopy_NSE_FO_0_0_0_{ymd}_F_0000.csv.zip", 'https://www.nseindia.com/')
        if not raw:
            return None
        z = zipfile.ZipFile(io.BytesIO(raw))
        text = z.read(z.namelist()[0]).decode()
    else:
        raw = FP.get(f"https://www.bseindia.com/download/Bhavcopy/Derivative/BhavCopy_BSE_FO_0_0_0_{ymd}_F_0000.CSV", 'https://www.bseindia.com/')
        if not raw or not raw.lstrip().startswith(b'TradDt'):
            return None
        text = raw.decode()
    return list(csv.DictReader(io.StringIO(text)))

def strikes(rows, sym, d):
    by = collections.defaultdict(lambda: collections.defaultdict(lambda: [0.0, 0.0, 0.0, 0.0, None, None]))
    for r in rows:
        if r.get('TckrSymb') != sym or r.get('FinInstrmTp') != 'IDO':
            continue
        x, k = r['XpryDt'], 0 if r['OptnTp'] == 'CE' else 1
        s = by[x][float(r['StrkPric'])]
        s[k] += float(r['OpnIntrst'] or 0)
        s[k + 2] += float(r['ChngInOpnIntrst'] or 0)
        try:
            s[k + 4] = float(r.get('ClsPric') or r.get('ClosePric') or 0) or None
        except ValueError:
            pass
    near = sorted(x for x in by if x > d)[:2]
    return {x: {str(k): v for k, v in sorted(by[x].items())} for x in near}

if __name__ == '__main__':
    if '--from' in sys.argv:
        FIRST = dt.date.fromisoformat(sys.argv[sys.argv.index('--from') + 1])
    which = [a for a in sys.argv[1:] if a in ('nifty', 'sensex')]
    for name, sym in (('nifty', 'NIFTY'), ('sensex', 'SENSEX')):
        if which and name not in which:
            continue
        path, ppath = f'../.cache/strikes_{name}.json', f'../.cache/pcr_{name}.json'
        out = json.load(open(path)) if os.path.exists(path) else {}
        pcr = json.load(open(ppath)) if os.path.exists(ppath) else {}
        days = sorted(d for d in json.load(open(f'../.cache/{name}_daily.json')) if d >= str(FIRST))
        for d in days:
            if d in out and d in pcr:
                continue
            rows = rows_of(name, d)
            if not rows:
                print('missing', name, d, flush=True)
                continue
            out[d] = strikes(rows, sym, d)
            s = FP.summarise(rows, sym, d)
            if s:
                pcr[d] = s
            if len(out) % 25 == 0:
                json.dump(out, open(path, 'w'))
                json.dump(pcr, open(ppath, 'w'))
        json.dump(out, open(path, 'w'))
        json.dump(pcr, open(ppath, 'w'))
        print(name, len(out), 'days of strikes', flush=True)
