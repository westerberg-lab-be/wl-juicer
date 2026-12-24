"""Why the interface allows only the preset q250 (its sections 1 and 7), and why the kiosk keeps both counts when it answers late.
Kiosk rules as in the interface, section 7.2, against pumps with other presets; then the chair rig's 70.8 ms pacing.
Part 2 uses one fixed delay per reward and leaves out the 3 ms filter. It shows the cause, not how often it happens: with a new delay for every dose the failing band is wider. Uses kiosk_model.py and fsm.py."""
import pathlib
import numpy as np
S=(pathlib.Path(__file__).parent/'kiosk_model.py').read_text().split("if __name__")[0]
def r(a,b):
    global S
    assert a in S,a
    S=S.replace(a,b)
r("cache=True","");r("f=250*200/60.","f=RPM*200/60.");r("t-tstop>=.1-1e-9","t-tstop>=.045-1e-9")
r("pos-lag>=50*(given+1)-1.","pos-lag>=50*(given+1)-.02");r("lag=np.random.random()*.9","lag=0.")
r("lim=.25 if rule==0 else .30","lim=.30");r("ok=mn<=darklen<=.25","ok=mn<=darklen<=.30");r("mn=.028","mn=.030")
r("since<16 and","since<PN and");r("since>=16 and","since>=PN and")
# the 55 ms rule, and the count of the doses since the motor last stood still, as a set of bits: bit n = "n doses" is possible
r("if rule==2 and cnt>0 and sincecnt==16: mn=RM","if cnt>0 and sent>cnt and tsent[cnt]>lastcnt-.018: mn=max(mn,.055)\n                if cnt>0 and bits==(1<<KN): mn=RM")
r("if sincecnt==16: sincecnt=0\n                sincecnt+=1","bits=((bits&~(1<<KN))<<1)|(2 if bits&(1<<KN) else 0)")
r("if cnt==sent and t-lastcnt>.12: sincecnt=0","")
r("sincecnt=0; lastgiven=0","bits=1; lastgiven=0")
r("prevlight=t-segstart; cand=False","prevlight=t-segstart; cand=False\n                if prevlight>=SURE: bits=1\n                elif prevlight>=DOUBT: bits|=1")
def run(N,a,b,RPM=250,PN=16,KN=16,DOUBT=.040,SURE=.050,n=400):
    g={};exec(f"RPM={RPM};PN={PN};KN={KN};DOUBT={DOUBT};SURE={SURE}\n"+S,g);q=np.random.default_rng(5)
    x=[g['sim'](N,.05,2,0,0.,0.,q.uniform(a,b),i,.018,0.) for i in range(n)]
    return f"false stalls {sum(v[4] for v in x)} of {n}, counted more than given {sum(v[1]>v[2] for v in x)}, most given but not counted {max(v[2]-v[1] for v in x)}"
if __name__=='__main__':
    print("1. Rest count of the preset. Rewards of 16, 17 and 40 doses, replies within 18 ms")
    for nm,k in(("q250",{}),("q200, kiosk expects the rest after 16",dict(RPM=200,PN=14)),("q200, kiosk expects it after 14",dict(RPM=200,PN=14,KN=14))):
        for N in(16,17,40): print("  ",nm,"|",N,"doses |",run(N,0.,.018,n=200,**k),flush=True)
    print("2. Late replies at q250, rewards of 40 (reply counted from the accepted light, which is 18 ms after the rise)")
    S0=S
    for low in(55,45):
        S=S0.replace("mn=max(mn,.055)",f"mn=max(mn,.0{low})")
        for nm,k in(("one count, starts again at 45 ms of light",dict(DOUBT=.045,SURE=.045)),("both counts kept",{})):
            for a,b in((0.,.030),(.030,.045),(.050,.060),(.060,.080)): print(f"   {low} ms rule |",nm,"| reply %.0f-%.0f ms |"%(a*1e3,b*1e3),run(40,a,b,**k),flush=True)
    S=S0
    from fsm import go,dl
    print("3. Chair rig, one pulse every 70.8 ms")
    for nm,rpm,nr in(("q250",250,16),("q200",200,14),("q250s50 (modelled as a rest after each dose)",250,1)):
        for n in(15,40,137,255):
            x=go(np.arange(n)*.0708,rpm=rpm,nrest=nr,V=14.4,T=n*(.14 if nr==1 else .1)+4);print("  ",nm,"|",n,"doses | refused",x[2],"| most unconfirmed",x[3],flush=True)
    print("4. Shortest dark of a dose whose pulse was sent just after a rise, the next one 40-90 ms behind it (pump model, 3 ms filter)")
    k=[]
    for V,ld in((12.,.18),(16.8,.05)):
        for cth in(.15,.85):
            kw=dict(V=V,load=ld,sx=2.,cth=cth);r2=go([0,.06],**kw)[0][-1]
            for y in np.arange(.04,.09,.003): r,d,*o=go([0,.06,r2,r2+y],**kw);k.append(dl(r,d)[0][2])
    print("   %.1f-%.1f ms"%(min(k),max(k)))
