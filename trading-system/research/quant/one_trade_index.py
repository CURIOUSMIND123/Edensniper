"""Nifty / Sensex, one trade at a time with an SL and a TP (24 December 2026): the held push of brain_test.py with the TP at 1,
2 or 3 times the SL's distance, and what happens there: keep riding, SL to the entry, a trailing SL, or booked; out at the
day's average price or not. January 2022 - 22 December 2026, bp of the index after costs, 2022-2024 | 2025-2026.

    python one_trade_index.py nifty        (or sensex)
"""
import sys
import numpy as np
import brain_test as B

n=sys.argv[1]; days,O,H,L,C=B.load(n); sg=B.noise(O,C); tw=np.cumsum((H+L+C)/3,1)/np.arange(1,376)
OL,HL,LL,CL,TW,SG=[x.tolist() for x in (O,H,L,C,tw,sg)]
def run(k,sl,r,then,avg):
    out=[]
    for i in range(15,len(days)):
        o,pc=OL[i][0],CL[i-1][-1]; hi,lo=max(o,pc),min(o,pc); s=0; blk=0
        h,l,c,t,g=HL[i],LL[i],CL[i],TW[i],SG[i]
        for m in range(29,360):
            look=(m+1)%30==0
            x=None
            if s:
                if (l[m]<=st) if s>0 else (h[m]>=st): x=st; blk=s if s*(st-p)<=0 else 0
                elif then=='book' and ((h[m]>=tp) if s>0 else (l[m]<=tp)): x=tp; blk=s
                if x is None:
                    best=max(best,h[m]) if s>0 else min(best,l[m])
                    if not hit and s*(best-tp)>=0: hit=True
                    if hit and then=='entry': st=max(st,p) if s>0 else min(st,p)
                    if hit and then=='trail': st=max(st,best-d) if s>0 else min(st,best+d)
            if not look and x is None: continue
            w=0
            if look: w=1 if c[m]>hi*(1+k*g[m]) else -1 if c[m]<lo*(1-k*g[m]) else 0
            if s and x is None and (m==359 or w==-s or (avg and s*(c[m]-t[m])<0)): x=c[m]
            if x is not None: out.append((days[i],(s*(x/p-1)-B.COST)*1e4,hit)); s=0
            if look:
                if blk and w!=blk: blk=0
                if not s and w and w!=blk and m<314: s,p,hit=w,c[m],False; d=sl*p; st,tp,best=p-s*d,p+s*r*d,p
    return out
for avg in (True,False):
    for k,sl in ((1.25,.003),(1.0,.003),(1.25,.004)):
        for r,then in ((2,'keep'),(1,'entry'),(2,'entry'),(3,'entry'),(1,'trail'),(2,'trail'),(3,'trail'),(1,'book'),(2,'book'),(3,'book')):
            T=run(k,sl,r,then,avg); e=[x for d,x,_ in T if d<'2025']; q=[x for d,x,_ in T if d>='2025']
            print(f"{n} exit at average={avg!s:5} k={k} SL {sl:.1%} TP {r}x {then:5}: {sum(e):+6.0f} | {sum(q):+6.0f} bp, {len(T)} calls, won {100*np.mean([x>0 for x in e+q]):.0f}%, reached TP {100*np.mean([z for *_,z in T]):.0f}%")
