"""The long histories big_moves.py, brain_test.py and brain_swing.py read (../.cache/long, not in git): Yahoo daily candles
(Sensex 1997, Nifty 2007, crude and gold 2000, Bitcoin 2014) and two years of hourly crude and gold; Bitcoin hourly from
2017 (data.binance.vision); the index minutes of 2022 (Upstox); the evening positions of FIIs, desks and retail (NSE).

    python big_moves_data.py
"""
import concurrent.futures as cf, datetime as dt, io, json, os, sys, urllib.parse, urllib.request, zipfile
import rebuild_cache as R

L = os.path.join(R.CACHE, 'long')
UA = {'User-Agent': 'Mozilla/5.0'}

def read(url, timeout=30):
    return urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=timeout).read()

def save(name, d):
    json.dump(d, open(os.path.join(L, name + '.json'), 'w'))
    print(name, len(d), flush=True)

def yahoo(sym, itv, p1, p2):
    r = json.loads(read(f"https://query1.finance.yahoo.com/v8/finance/chart/{urllib.parse.quote(sym)}?interval={itv}&period1={p1}&period2={p2}"))['chart']['result'][0]
    q = r['indicators']['quote'][0]
    return [[t, a, b, c, d, v or 0] for t, a, b, c, d, v in zip(r['timestamp'], q['open'], q['high'], q['low'], q['close'], q['volume']) if None not in (a, b, c, d)]

def bitcoin(url):
    try:
        z = zipfile.ZipFile(io.BytesIO(read(url, 60)))
    except OSError:
        return []
    out = []
    for l in z.read(z.namelist()[0]).decode().splitlines():
        f = l.split(',')
        if f[0].isdigit():
            t = int(f[0])
            out.append([t // 1000000 if t > 10 ** 14 else t // 1000] + [float(x) for x in f[1:6]] + [float(f[9])])
    return out

def positions(d):
    y, m, dd = d.split('-')
    for _ in range(3):
        try:
            text = read(f"https://archives.nseindia.com/content/nsccl/fao_participant_oi_{dd}{m}{y}.csv", 8).decode('latin1')
        except OSError:
            continue
        r = {}
        for l in text.splitlines():
            p = [x.strip().strip('"') for x in l.split(',')]
            if p[0] in ('Client', 'DII', 'FII', 'Pro'):
                r[p[0]] = [int(float(x)) for x in p[1:15] if x]
        if 'FII' in r:
            return d, r
    return d, None

if __name__ == '__main__':
    os.makedirs(L, exist_ok=True)
    today, now = dt.date.today(), int(dt.datetime.now().timestamp())
    for s, n in (('^NSEI', 'nifty'), ('^BSESN', 'sensex'), ('GC=F', 'gold'), ('CL=F', 'crude'), ('BTC-USD', 'btc'), ('^INDIAVIX', 'vix'), ('ES=F', 'es')):
        save(n + '_d', yahoo(s, '1d', 1400000000 if n == 'btc' else 0, now))
    for s, n in (('GC=F', 'gold'), ('CL=F', 'crude')):
        save(n + '_h', yahoo(s, '60m', now - 729 * 86400, now))
    base, urls, d = 'https://data.binance.vision/data/spot', [], dt.date(2017, 8, 1)
    while d < today.replace(day=1):
        urls.append(f"{base}/monthly/klines/BTCUSDT/1h/BTCUSDT-1h-{d:%Y-%m}.zip")
        d = (d.replace(day=28) + dt.timedelta(days=4)).replace(day=1)
    urls += [f"{base}/daily/klines/BTCUSDT/1h/BTCUSDT-1h-{today.replace(day=k)}.zip" for k in range(1, today.day)]
    with cf.ThreadPoolExecutor(6) as ex:
        save('btc_h', sorted(x for a in ex.map(bitcoin, urls) for x in a))
        for n in ('nifty', 'sensex'):
            save(n + '_2022', R.minutes(n, dt.date(2022, 1, 1), dt.date(2022, 12, 31)))
        days = sorted({str((dt.datetime(1970, 1, 1) + dt.timedelta(seconds=r[0] + 19800)).date()) for r in json.load(open(os.path.join(L, 'nifty_d.json')))})
        save('poi', {d: r for d, r in ex.map(positions, [d for d in days if d >= '2021-09']) if r})
