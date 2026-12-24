"""Pump and kiosk sender in a closed loop, with injected faults (review 10a). kiosk_rules.py runs it with the final figures; run by itself it shows the earlier ones."""
import numpy as np
from numba import njit
# closed loop: pump + kiosk sender with injected faults. fk: 0 none,1 lost pulse,2 doubled pulse,3 false light flash,4 dark flicker,5 real stall
RM=.070
@njit(cache=True)
def sim(N,rest,rule,fk,ft,fd,react,seed,lightmin,stopat):
    np.random.seed(seed); dt=1e-4; f=250*200/60.; a=f/.02; lit=.0225
    pos=0.;v=0.;target=0;q=0;since=0;tstop=-10.;resting=False;restend=0.;moving=False;lag=0.
    acc=0;given=0;trise=-9.;tdark=0; light=True; dead=False
    sent=0;cnt=0;last=-9.;dueT=-1.; tl=-9.; ev=0.; seen=True; segstart=-9.; darklen=0.; prevlight=9.; cand=False; lastcnt=-9.; stalled=False; tsent=np.zeros(N+4); npulse=0; stopped=False; tstopped=0.
    pend=np.full(4,-1.); tend=-1.; done=False; T=N*.13+6
    sincecnt=0; lastgiven=0; lead=0
    for j in range(int(T/dt)):
        t=j*dt
        # sender
        if stopat>0 and t>=stopat and not stopped: stopped=True
        base=max(lastcnt, tsent[cnt] if cnt<sent else t)
        if rule==0: base=max(lastcnt, tsent[0]) if sent>0 else t      # report 7.5: last rise or FIRST pulse
        lim=.25 if rule==0 else .30
        if sent>cnt and t-base>lim and not stalled: stalled=True
        if not stopped and not stalled and sent<N and sent-cnt<2 and t-last>=.06 and t>=dueT:
            tsent[sent]=t; sent+=1; last=t; npulse+=1; k=1
            if fk==1 and npulse==int(ft)+1: k=0
            if fk==2 and npulse==int(ft)+1: k=2
            if not dead: q+=k; acc+=k
            # 3 ms receive filter ignored
        # pump
        if not moving and t-tstop>=.1-1e-9 and not resting: since=0
        if resting and t>=restend: resting=False; since=0
        rem=target-pos
        if q>0 and not resting and since<16 and not dead:
            if (not moving) or rem<=v*v/(2*a)+v*dt+1e-9: q-=1;target+=50;since+=1;moving=True;rem=target-pos
        if moving and not dead:
            if rem<=v*v/(2*a)+1e-9: v=max(v-a*dt,0.)
            elif v<f: v=min(v+a*dt,f)
            if v<a*dt and rem<.6: v=0.;pos=target;moving=False;tstop=t
            else: pos+=v*dt
            if v==0. and rem>=.6: v=a*dt
            if fk==5 and pos>50*(int(ft))+23: dead=True;q=0
            if pos-lag>=50*(given+1)-1.: given+=1;trise=t;lag=np.random.random()*.9
        if not moving and since>=16 and not resting and tstop==t: resting=True;restend=t+rest
        if cnt-given>lead: lead=cnt-given
        true=(given>=acc or t<trise+lit) and not dead
        obs=true
        if fk==3 and ft<=t<ft+fd: obs=True
        if fk==4 and ft<=t<ft+fd: obs=False
        # kiosk receiver
        if obs!=seen:
            if obs: darklen=t-segstart; cand=True
            else: 
                if cand and t-segstart<lightmin: pass
                prevlight=t-segstart; cand=False
            if obs: pass
            segstart=t; seen=obs
        if seen and cand and t-segstart>=lightmin:
            cand=False
            if rule==0: ok=.020<=darklen<=.25
            else:
                mn=.028
                if prevlight>=.030: mn=.060
                if rule==2 and cnt>0 and sincecnt==16: mn=RM
                ok=mn<=darklen<=.25
            if ok and sent>cnt:
                cnt+=1; lastcnt=t; dueT=t+react; 
                if sincecnt==16: sincecnt=0
                sincecnt+=1
        if cnt==sent and t-lastcnt>.12: sincecnt=0
        if (cnt>=N or stalled or stopped) and tend<0: tend=t
        if tend>0 and t-tend>.6: break
    return sent,cnt,given,acc,stalled,lead
rng=np.random.default_rng(1)
def camp(rule,rest,fk,n=1500,N=40):
    bad=dict(false_stall=0,over_sent=0,conf_not_given=0,given_not_conf=0)
    for s in range(n):
        ft=rng.integers(1,N-1) if fk in(1,2,5) else rng.uniform(.02,2.6); fd=rng.uniform(.012,.022) if fk==3 else rng.uniform(.005,.06)
        S,C,G,A,st,te=sim(N,rest,rule,fk,ft,fd,rng.uniform(.0,.018),s,.012,0.)
        if fk==0 and st: bad['false_stall']+=1
        if G>N: bad['over_sent']+=1
        if C>G: bad['conf_not_given']+=1
        if G>C: bad['given_not_conf']+=1
    return bad
if __name__=='__main__':
    nm=['none','lost pulse','doubled pulse','false light 12-22ms','dark flicker 5-60ms','real stall']
    for rule,rn in ((0,'report 7.5-7.7'),(1,'corrected, rest unknown'),(2,'corrected + rest counted')):
        for rest in ((.1,) if rule!=1 else (.1,.05)):
            print('##',rn,'rest',rest)
            for fk in range(6): print('  ',nm[fk],camp(rule,rest,fk),flush=True)
    print('137/138 doses paced, time', [sim(n,.1,2,0,0.,0.,.01,1,.012,0.)[5] for n in (14,137,138)])
