"""Run with the option sellers (asked on 8 December 2026): every weekly / monthly expiry January 2025 - 2 December 2026,
sell the at-the-money straddle the evening before expiry at the exchange's closing prices (end-of-day bhavcopy,
../.cache/strikes_<index>.json), hold to expiry, settle at the expiry day's last half hour average (how NSE / BSE
settle). Also the iron fly (the same, plus a bought call and put some distance away, so the loss is capped and the
margin small enough for a Rs 50,000 account) and the same entered two evenings before. Costs: Nifty 6 points, Sensex
20 points a trade (brokerage, charges, slippage on 4 legs). One lot: Nifty 65 units, Sensex 20 (lot sizes of 2026;
2025 had 75 / 20, the rupees below use 2026's).

    python seller_test.py nifty        (or sensex)
"""
import collections, json, os, statistics as st, sys

NM = (sys.argv[1] if len(sys.argv) > 1 else 'nifty').lower()
CACHE = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '.cache')
LOT, COST = {'nifty': (65, 6.0), 'sensex': (20, 20.0)}[NM]
WINGS = {'nifty': (100, 200, 300), 'sensex': (300, 600, 1000)}[NM]
S = json.load(open(os.path.join(CACHE, f'strikes_{NM}.json')))
raw = json.load(open(os.path.join(CACHE, f'{NM}_1m.json')))
C1 = collections.defaultdict(dict)
for k, v in raw.items():
    C1[k[:10]][int(k[11:13]) * 60 + int(k[14:16])] = v
DAYS = sorted(d for d in C1 if len(C1[d]) >= 300)

def settle(d):
    xs = [C1[d][m][3] for m in range(900, 930) if m in C1[d]]
    return sum(xs) / len(xs) if xs else None

def trade(chain, spot, fin, wing):
    ks = sorted(chain)
    atm = min(ks, key=lambda k: abs(k - spot))
    ce, pe = chain[atm][4], chain[atm][5]
    if not ce or not pe:
        return None
    credit = ce + pe
    pay = max(fin - atm, 0) + max(atm - fin, 0)
    out = dict(atm=atm, credit=credit, straddle=credit - pay - COST)
    if wing:
        kc, kp = atm + wing, atm - wing
        if kc not in chain or kp not in chain or not chain[kc][4] or not chain[kp][5]:
            return out
        debit = chain[kc][4] + chain[kp][5]
        pay_w = pay - max(fin - kc, 0) - max(kp - fin, 0)
        out['fly'] = credit - debit - pay_w - COST
        out['max_loss'] = wing - (credit - debit) + COST
    return out

if __name__ == '__main__':
    print(f"{NM.upper()}: sell at the close before expiry, settle at expiry (points a lot; x{LOT} = rupees); costs {COST:g} pts")
    for back in (1, 2):
        for wing in (None,) + WINGS:
            res = []
            for k, d in enumerate(DAYS):
                if d < '2025' or k < back:
                    continue
                e = DAYS[k - back]
                x = S.get(e)
                if not x or d not in x:
                    continue
                fin = settle(d)
                spot = C1[e][max(C1[e])][3]
                t = trade({float(s): v for s, v in x[d].items()}, spot, fin, wing)
                if not t or (wing and 'fly' not in t):
                    continue
                res.append((d, t['fly'] if wing else t['straddle'], t.get('max_loss')))
            if not res:
                continue
            pts = [r[1] for r in res]
            by = collections.defaultdict(list)
            for d, p, _ in res:
                by[d[:4]].append(p)
            run, peak, dd = 0, 0, 0
            for p in pts:
                run += p
                peak = max(peak, run)
                dd = min(dd, run - peak)
            name = 'short straddle' if not wing else f'iron fly +/-{wing}'
            ml = f", max loss a trade {st.median(r[2] for r in res):.0f} pts (Rs {st.median(r[2] for r in res) * LOT:,.0f})" if wing else ''
            print(f"  {back} evening(s) before, {name:18}: {len(res)} expiries, won {100 * sum(p > 0 for p in pts) / len(pts):3.0f}%, "
                  f"total {sum(pts):+7.0f} pts (Rs {sum(pts) * LOT:+,.0f}), average {st.mean(pts):+6.1f}, worst {min(pts):+6.0f}, "
                  f"worst run {dd:+6.0f}{ml}; " + ', '.join(f"{y}: {sum(v):+.0f} ({len(v)})" for y, v in sorted(by.items())))
