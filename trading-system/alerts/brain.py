"""The brain (asked on 23 December 2026: "if there is a sell call keep it until it does SL, if the bias changes to buy
book the last call; not calls changing every 5 minutes"). One bias per market, held. Pure functions: flow.py runs them
live, research/quant/brain_check.py runs the same code on history.

Nifty / Sensex, inside the day (day_calls): how far is price from the open against how far it usually is at that minute
(the average of the last 14 days, "the normal noise")? Further than 1.25 times that = somebody big is pushing. Looked at
only every 30 minutes (9:45, 10:15 ...), so a quick spike and back - the usual fakeout - gives no call. The call is kept
until its SL (0.30% from the entry, whenever it trades there), or until a 30-minute look finds price back through the
day's average price (the push is over) or beyond the noise the other way (the bias turned), or 15:15. No profit target:
booking early turned the profit into a loss in the test, the few big days pay for the small losses.

Bitcoin (4-hour bars), crude and gold (1-hour bars), round the clock (swing_calls): three averages - 50, 100 and 200
bars - vote; each turns only when price closes beyond it by one average bar range. All three the same way = the call,
kept for days if need be, until all three have turned.
"""

LOOK = 30               # minutes between looks
K = 1.25                # how many times the normal noise counts as a push
SL = 0.003              # the index call's stop, share of the entry price
LAST, FLAT = 315, 360   # minutes after 9:15: no new call from 14:30, everything out at 15:15
DAYS = 14               # days of "normal"
SPEEDS = (50, 100, 200)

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

def day_calls(o, pc, noise, rows, k=K, sl=SL):
    """rows: today's closed minutes from 9:15, [(o, h, l, c)]. Returns dict(closed, open, up, down, avg, blocked) -
    up / down: where a push would start at the last minute; avg: the day's average price."""
    hi0, lo0 = max(o, pc), min(o, pc)
    closed, pos, blocked, tot, avg, up, dn = [], None, 0, 0.0, o, None, None
    for m, (_, h, l, c) in enumerate(rows[:375]):
        tot += (h + l + c) / 3
        avg = tot / (m + 1)
        up, dn = hi0 * (1 + k * noise[m]), lo0 * (1 - k * noise[m])
        out = None
        if pos:
            s = pos['side']
            pos['best'] = max(pos['best'], (h - pos['px']) if s > 0 else (pos['px'] - l))
            pos['worst'] = min(pos['worst'], (l - pos['px']) if s > 0 else (pos['px'] - h))
            if sl and ((l <= pos['sl']) if s > 0 else (h >= pos['sl'])):
                out = ('SL', pos['sl'])
                pos['worst'] = -abs(pos['px'] - pos['sl'])
                blocked = s                                   # the same side again only after the push has ended once
        look = (m + 1) % LOOK == 0
        want = (1 if c > up else -1 if c < dn else 0) if look else 0
        if look and pos and not out:
            out = (('15:15', c) if m >= FLAT - 1 else ('bias turned', c) if want == -s else
                   ('push over', c) if s * (c - avg) < 0 else None)
        if out:
            closed.append(dict(pos, out=m + 1, why=out[0], px_out=out[1], pts=pos['side'] * (out[1] - pos['px'])))
            pos = None
        if look and blocked and want != blocked:
            blocked = 0
        if look and pos is None and want and want != blocked and m < LAST:
            pos = dict(side=want, m=m + 1, px=c, sl=c * (1 - want * sl) if sl else None, best=0.0, worst=0.0)
    return dict(closed=closed, open=pos, up=up, down=dn, avg=avg, blocked=blocked)

def swing_calls(bars, speeds=SPEEDS, band=1.0):
    """bars: closed bars [(time, o, h, l, c)], oldest first. Returns dict(closed, open, votes, turn) - turn: the close
    that would turn the call (its SL; it follows the averages)."""
    n = len(bars)
    c = [b[4] for b in bars]
    tr = [bars[0][2] - bars[0][3]] + [max(b[2], a[4]) - min(b[3], a[4]) for a, b in zip(bars, bars[1:])]
    st, sums = [0] * len(speeds), [sum(c[:s]) for s in speeds]
    atr, closed, pos, ma = 0.0, [], None, [None] * len(speeds)
    for i in range(n):
        if i >= 20:
            atr = sum(tr[i - 19:i + 1]) / 20
        for j, s in enumerate(speeds):
            if i >= s:
                sums[j] += c[i] - c[i - s]
            if i >= s and i > 20:
                ma[j] = sums[j] / s
                st[j] = 1 if c[i] > ma[j] + band * atr else -1 if c[i] < ma[j] - band * atr else st[j]
        if i <= max(speeds):
            continue
        v = sum(st)
        want = 1 if v >= 2 else -1 if v <= -2 else 0
        if pos:
            s = pos['side']
            pos['best'] = max(pos['best'], s * ((bars[i][2] if s > 0 else bars[i][3]) - pos['px']))
            pos['worst'] = min(pos['worst'], s * ((bars[i][3] if s > 0 else bars[i][2]) - pos['px']))
            if want == -s:
                closed.append(dict(pos, out=bars[i][0], why='bias turned', px_out=c[i], pts=s * (c[i] - pos['px'])))
                pos = None
        if pos is None and want:
            pos = dict(side=want, t=bars[i][0], px=c[i], best=0.0, worst=0.0)
    turn = None
    if pos:
        lv = [m - pos['side'] * band * atr for m, x in zip(ma, st) if x == pos['side'] and m]
        if lv:
            turn = min(lv) if pos['side'] > 0 else max(lv)
    return dict(closed=closed, open=pos, votes=list(st), averages=ma, turn=turn, atr=atr)
