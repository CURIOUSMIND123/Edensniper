"""The levels are worked out again before the open when the program loaded them too early.    python test_levels.py"""
import cprb_alerts as A

def test_a_night_start_gets_the_right_levels_in_the_morning():
    said, answers = [], [dict(prev='2026-12-22', stale=True), dict(prev='2026-12-23', stale=False)]
    A.load = lambda names, today: {n: dict(answers.pop(0), name='NIFTY') for n in names}
    A.plan_text = lambda cx: 'plan after ' + cx['prev']
    A.alert = lambda text, push=True, **k: said.append(text)
    A.CHART = False
    cxs = {'nifty': dict(prev='2026-12-22', name='NIFTY')}
    assert A.morning_levels(['nifty'], '2026-12-24', cxs) is False and not said       # still not published: ask again, say nothing
    assert A.morning_levels(['nifty'], '2026-12-24', cxs) is True
    assert said == ['plan after 2026-12-23'] and cxs['nifty']['prev'] == '2026-12-23'

if __name__ == '__main__':
    test_a_night_start_gets_the_right_levels_in_the_morning()
    print('ok')
