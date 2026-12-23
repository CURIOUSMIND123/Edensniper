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

def test_a_sell_is_kept_to_the_end():
    r = brain.day_calls(1000, 1000, NOISE, rows([1000 - 0.05 * m for m in range(375)]))
    assert [t['why'] for t in r['closed']] == ['15:15'] and r['closed'][0]['side'] == -1 and not r['open']
    assert r['closed'][0]['pts'] > 15 and r['closed'][0]['worst'] == 0

def test_the_sl_ends_it_and_the_same_side_waits():
    r = brain.day_calls(1000, 1000, NOISE, rows([1000 + 0.1 * m for m in range(30)] + [999.5] * 31 + [1003] * 60))
    assert [(t["side"], t["why"]) for t in r["closed"]] == [(1, "SL")] and r["open"]["side"] == 1       # inside the noise in between: a new push may count
    assert abs(r['closed'][0]['pts'] + r['closed'][0]['px'] * brain.SL) < 1e-9
    r = brain.day_calls(1000, 1000, NOISE, rows([1002.9] * 30 + [999.8] + [1002.9] * 60))      # still outside the noise at the next look: no second BUY
    assert len(r['closed']) == 1 and not r['open']

def test_spikes_between_the_looks_give_no_call():
    p = [1000.0] * 375
    p[40] = p[70] = 1010
    r = brain.day_calls(1000, 1000, NOISE, rows(p))
    assert not r['closed'] and not r['open']

def test_the_bias_turns():
    b = [(i * 14400, 100 + i * .1, 100.2 + i * .1, 99.9 + i * .1, 100.1 + i * .1) for i in range(300)]
    b += [((300 + i) * 14400, 130 - i * .3, 130.1 - i * .3, 129.6 - i * .3, 129.7 - i * .3) for i in range(120)]
    r = brain.swing_calls(b)
    assert r['open']['side'] == -1 and [t['why'] for t in r['closed']] == ['bias turned'] and r['closed'][0]['side'] == 1 and r['turn'] > b[-1][4]

def test_the_paper_record_books_then_turns():
    flow.DATA_DIR = tempfile.mkdtemp()
    flow.TRACK.update(open={}, closed=[])
    said = []
    flow.NOTIFY[:] = [lambda text, title, a: said.append(title)]
    buy = dict(id='1', side=1, action='BUY', at='-', px=100, sl=95, best=0, worst=0, strength='', why='w')
    s = dict(name='BTC', px=101.0, _pos=buy, _closed=[], _open=True)
    flow.track_brain('btc', s)
    flow.track_brain('btc', s)                              # kept: nothing new
    s.update(px=110.0, _pos=dict(buy, id='2', side=-1, action='SELL', sl=120), _closed=[dict(id='1', best=15, worst=-2, reason='bias turned', px_out=110)])
    flow.track_brain('btc', s)
    assert said == ['BTC BUY', 'BTC BOOK BUY +9 pts (bias turned)', 'BTC SELL'], said
    flow.TRACK.update(open={}, closed=[])
    flow.track_load()                                       # after a restart: the same call still open, the booked one kept
    assert flow.TRACK['open']['btc']['id'] == '2' and flow.track_stats('btc')['pts'] == 9

if __name__ == '__main__':
    for k, f in list(globals().items()):
        if k.startswith('test_'):
            f()
            print('ok', k)
