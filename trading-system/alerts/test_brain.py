"""Checks of the held call (brain.py) and its paper record (flow.track_brain).    python test_brain.py"""
import os, sys, tempfile
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import brain, flow

def rows(path):
    """minutes from closes: open = the close before"""
    out, p = [], path[0]
    for c in path:
        out.append((p, max(p, c), min(p, c), c))
        p = c
    return out

NOISE = [0.001] * 375                                       # a push = more than 0.125% from the open

def test_a_sell_rides_past_its_tp():
    r = brain.day_calls(1000, 1000, NOISE, rows([1000 - 0.05 * m for m in range(375)]))
    t = r['closed'][0]
    assert [x['why'] for x in r['closed']] == ['15:15'] and t['side'] == -1 and t['hit'] and t['pts'] > 4 * abs(t['tp'] - t['px'])

def test_the_sl_ends_it_and_the_same_side_waits():
    r = brain.day_calls(1000, 1000, NOISE, rows([1000 + 0.1 * m for m in range(30)] + [999.5] * 31 + [1003] * 60))
    assert [(t['side'], t['why']) for t in r['closed']] == [(1, 'SL')] and r['open']['side'] == 1       # inside the noise in between: a new push may count
    assert abs(r['closed'][0]['pts'] + r['closed'][0]['px'] * brain.SL) < 1e-9
    r = brain.day_calls(1000, 1000, NOISE, rows([1002.9] * 30 + [999.8] + [1002.9] * 60))      # still outside the noise at the next look: no second BUY
    assert len(r['closed']) == 1 and not r['open']

def test_after_the_tp_the_sl_follows_and_keeps_a_third():
    r = brain.day_calls(1000, 1000, NOISE, rows([1002.9] * 30 + [1008.9] * 5 + [1001] * 20))                      # best 6, SL distance 3.0
    t = r['closed'][0]
    assert t['why'] == 'trailing SL' and abs(t['pts'] - (6 - 1002.9 * brain.SL)) < 1e-9
    t = brain.day_calls(1000, 1000, NOISE, rows([1002.9] * 30 + [1006] * 5 + [1001] * 20))['closed'][0]              # just past the TP: a third of 3.1
    assert t['why'] == 'trailing SL' and abs(t['pts'] - 3.1 / 3) < 1e-9

def test_a_new_signal_ends_the_old_trade_and_starts_the_other():
    r = brain.day_calls(1000, 1000, NOISE, rows([1002] * 59 + [998.9] * 2))       # no SL: 0.3% under 1002 is 998.99
    r2 = brain.day_calls(1000, 1000, NOISE, rows([1001.5] * 59 + [998.6] * 2))    # the look at 10:15 finds it under the noise
    assert r['closed'][0]['why'] == 'SL' and r2['closed'][0]['why'] == 'new signal' and r2['closed'][0]['px_out'] == 998.6 and r2['open']['side'] == -1

def test_spikes_between_the_looks_give_no_call():
    p = [1000.0] * 375
    p[40] = p[70] = 1010
    r = brain.day_calls(1000, 1000, NOISE, rows(p))
    assert not r['closed'] and not r['open']

def test_ride_locks_half_and_leaves_when_the_data_turns():
    b = [(i * 7200, 100 + i * .1, 100.3 + i * .1, 99.8 + i * .1, 100.1 + i * .1) for i in range(120)]
    up = brain.ride_calls(b)['open']
    assert up['side'] == 1 and up['hit'] and abs(up['sl'] - up['px'] - up['best'] / 2) < 1e-9
    last = b[-1][4]
    down = lambda k, a: [((120 + i) * 7200, last - i * a, last + .1 - i * a, last - .1 - (i + 1) * a, last - (i + 1) * a) for i in range(k)]
    r = brain.ride_calls(b + down(14, .1))                       # a slow fall: under the last 10 closes before the SL
    assert [t['why'] for t in r['closed']] == ['the data turned'] and not r['open']
    r = brain.ride_calls(b + down(60, .3))                       # goes on: the other side starts
    assert r['open']['side'] == -1
    f = brain.ride_calls(b, (120 * 7200, last, last, 0, 0))      # the candle being made can stop it
    assert f['closed'][-1]['why'] == 'trailing SL' and not f['open'] and not brain.ride_calls(b, start=10 ** 9)['open']
    gap = brain.ride_calls(b, (120 * 7200, 101, 101, 100, 100))  # opening past the SL: filled at the open
    assert gap['closed'][-1]['px_out'] == 101
    t = brain.ride_calls(b, (120 * 7200, last, last + 50, last, last))['open']
    assert t['best'] > 50 and t['sl'] == up['sl']                # its SL moves only when it has closed

def test_the_paper_record_books_then_turns():
    flow.DATA_DIR = tempfile.mkdtemp()
    flow.TRACK.update(open={}, closed=[])
    said = []
    flow.NOTIFY[:] = [lambda text, title, a: said.append(title)]
    buy = dict(id='1', side=1, action='BUY', at='-', px=100, sl=95, tp=105, hit=False, best=0, worst=0, strength='', why='')
    s = dict(name='BTC', px=101.0, _pos=buy, _closed=[], _open=True)
    flow.track_brain('btc', s)
    flow.track_brain('btc', s)                              # kept: nothing new
    s.update(px=108.0, _pos=dict(buy, hit=True))
    flow.track_brain('btc', s)
    flow.track_brain('btc', s)                              # the TP is said once
    s.update(px=110.0, _pos=dict(buy, id='2', side=-1, action='SELL', sl=120, tp=100), _closed=[dict(id='1', best=15, worst=-2, reason='new signal', px_out=110)])
    flow.track_brain('btc', s)
    assert said == ['BTC BUY', 'BTC TP reached - keep riding', 'BTC BOOK BUY +9 pts (new signal)', 'BTC SELL'], said
    flow.TRACK.update(open={}, closed=[])
    flow.track_load()                                       # after a restart: the same call still open, the booked one kept
    assert flow.TRACK['open']['btc']['id'] == '2' and flow.track_stats('btc')['pts'] == 9
    t = flow.trades('btc')['now']                           # the list: the running trade first, then the booked one
    assert [(x['action'], x['out'] is None, x['pts']) for x in t] == [('SELL', True, None), ('BUY', False, 9)]

if __name__ == '__main__':
    for k, f in list(globals().items()):
        if k.startswith('test_'):
            f()
            print('ok', k)
