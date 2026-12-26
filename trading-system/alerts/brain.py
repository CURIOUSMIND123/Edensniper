"""The brain: one trade at a time (asked on 23 and 24 December 2026: "one time one trade; every entry has the SL and the TP;
if the bias changes the previous entry ends at the current price and the other side starts; until something new forms keep
it riding, above the TP as well"). Pure functions: flow.py runs them live, research/quant/brain_check.py on history.

Entry: a real push. SL: fixed at the entry. TP: as far away as the SL. At the TP nothing is sold: the trade rides on, but the
SL now locks profit and follows (26 December 2026, after a Bitcoin trade gave back 1,750 of 2,438 points: "hold if the data
shows no reversal, and trail"; research/quant/after_tp.py). Out: the SL, or a new signal the other way (out at that price, the
other side starts). Nifty / Sensex also at 15:15.

Nifty / Sensex, inside the day (day_calls): a push = price further from the day's open than it normally is at that minute
(the average of the last 14 days), looked at only every 30 minutes (9:45, 10:15 ...), so a quick spike and back - the usual
fakeout - gives no call. SL and TP 0.30%. After the TP the SL follows 0.30% behind the best price and keeps at least a third
of the best profit.

Bitcoin (2-hour candles), crude and gold (1-hour) (ride_calls): a push = a candle closing beyond every close of the last 60
candles. SL and TP three average candle ranges. After the TP the SL keeps half of the best profit, and the trade also ends when
the data turns: a candle closing beyond the last 10 closes the other way.
"""

LOOK = 30               # minutes between looks
K = 1.0                 # how many times the normal noise counts as a push
SL = 0.003              # the index call's SL and TP, share of the entry price
LAST, FLAT = 315, 360   # minutes after 9:15: no new call from 14:30, everything out at 15:15
DAYS = 14               # days of "normal"
RANGE, ATRS = 60, 3     # Bitcoin, crude, gold: closes to break, SL and TP in average candle ranges
TURN = 10               # after the TP: a close beyond this many closes the other way = the data turned

def normal_noise(days):
    """days: the last sessions, each [(o, h, l, c)] of the minutes 0..374 (None where missing). Returns the average
    distance from the day's open at each minute, as a share."""
    out = []
    last = [None] * len(days)
    op = [next((x[0] for x in d if x), None) for d in days]
    for m in range(375):
        v = []
        for i, d in enumerate(days):
            if m < len(d) and d[m]:
                last[i] = d[m][3]
            if last[i] and op[i]:
                v.append(abs(last[i] / op[i] - 1))
        out.append(sum(v) / len(v) if v else 0.0)
    return out

def new_trade(side, px, dist, **when):
    return dict(when, side=side, px=px, sl=px - side * dist, tp=px + side * dist, best=0.0, worst=0.0, hit=False)

def step(t, o, h, l, keep, follow, closed=True):
    """One candle of a running trade: the SL first (a candle opening past it: at the open), then the best and the worst. After
    the TP the SL keeps the share `keep` of the best profit, with `follow` also one SL distance behind the best price; it moves
    at the candle's close, for the next one. Returns the price when the SL traded."""
    s, p, d = t['side'], t['px'], abs(t['tp'] - t['px'])
    if (l <= t['sl']) if s > 0 else (h >= t['sl']):
        x = min(t['sl'], o) if s > 0 else max(t['sl'], o)
        t['worst'] = min(t['worst'], s * (x - p))
        return x
    t['best'] = max(t['best'], (h - p) if s > 0 else (p - l))
    t['worst'] = min(t['worst'], (l - p) if s > 0 else (p - h))
    t['hit'] = t['hit'] or t['best'] >= d
    if t['hit'] and closed:
        sl = p + s * max(keep * t['best'], t['best'] - d if follow else 0)
        t['sl'] = max(t['sl'], sl) if s > 0 else min(t['sl'], sl)
    return None

def end(t, px, why, **when):
    return dict(t, **when, px_out=px, why=why, pts=t['side'] * (px - t['px']))

def sl_word(t):
    return 'trailing SL' if t['hit'] else 'SL'

def day_calls(o, pc, noise, rows, k=K, sl=SL):
    """rows: today's closed minutes from 9:15, [(o, h, l, c)]. Returns dict(closed, open, up, down): up / down = where a
    push would start at the last minute."""
    hi0, lo0 = max(o, pc), min(o, pc)
    closed, t, blocked, up, dn = [], None, 0, None, None
    for m, (op, h, l, c) in enumerate(rows[:375]):
        up, dn = hi0 * (1 + k * noise[m]), lo0 * (1 - k * noise[m])
        out = None
        if t:
            x = step(t, op, h, l, 1 / 3, True)
            if x is not None:
                out, blocked = (x, sl_word(t)), t['side']         # the same side again only after the push has ended once
        look = (m + 1) % LOOK == 0
        want = (1 if c > up else -1 if c < dn else 0) if look else 0
        if look and t and not out:
            out = (c, '15:15') if m >= FLAT - 1 else (c, 'new signal') if want == -t['side'] else None
        if out:
            closed.append(end(t, *out, out=m + 1))
            t = None
        if look and blocked and want != blocked:
            blocked = 0
        if look and not t and want and want != blocked and m < LAST - 1:
            t = new_trade(want, c, c * sl, m=m + 1)
    return dict(closed=closed, open=t, up=up, down=dn)

def ride_calls(bars, forming=None, start=0, n=RANGE, atrs=ATRS):
    """bars: closed candles [(time, o, h, l, c)], oldest first; forming: the candle being made (its SL and TP count, a
    signal needs the close); start: no trade opens on a candle before this time. Returns dict(closed, open, up, down): up / down = the closes that would give a new signal."""
    c = [b[4] for b in bars]
    tr = [bars[0][2] - bars[0][3]] + [max(b[2], a[4]) - min(b[3], a[4]) for a, b in zip(bars, bars[1:])]
    closed, t = [], None
    for i in range(max(n, 20) + 1, len(bars)):
        tm, op, h, l, px = bars[i]
        hi, lo = max(c[i - n:i]), min(c[i - n:i])
        sig = 1 if px > hi else -1 if px < lo else 0
        if t:
            x = step(t, op, h, l, 0.5, False)
            if x is not None:
                closed.append(end(t, x, sl_word(t), out=tm))
                t = None
            elif sig == -t['side']:
                closed.append(end(t, px, 'new signal', out=tm))
                t = None
            elif t['hit'] and (px < min(c[i - TURN:i]) if t['side'] > 0 else px > max(c[i - TURN:i])):
                closed.append(end(t, px, 'the data turned', out=tm))
                t = None
        if not t and sig and tm >= start:
            t = new_trade(sig, px, atrs * sum(tr[i - 19:i + 1]) / 20, t=tm)
    if t and forming:
        x = step(t, forming[1], forming[2], forming[3], 0.5, False, closed=False)
        if x is not None:
            closed.append(end(t, x, sl_word(t), out=forming[0]))
            t = None
    return dict(closed=closed, open=t, up=max(c[-n:]), down=min(c[-n:]), turn_up=max(c[-TURN:]), turn_down=min(c[-TURN:]))
