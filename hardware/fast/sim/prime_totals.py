"""PRIME/PURGE against the four totals: every order of events, exhaustively. State: mode, queue, dose running and its progress, button, totals (small numbers). Invariant: given+refused+cancelled+unknown+queued = pulses seen; MANUAL steps never while a dose is open."""
from collections import deque
def nexts(s,rule):
    m,q,run,btn,armable,T,S=s;out=[]           # q = waiting, run = 0 none, 1 no step yet, 2 stepping
    g,r,c,u=T
    def st(m=m,q=q,run=run,btn=btn,a=armable,T=(g,r,c,u),S=S):return (m,q,run,btn,a,T,S)
    if S<4:                                      # a pulse from the peer
        if m in('READY','RUN','LAST') and q+(run>0)<3 and not(m=='LAST'):out.append(('pulse ok',st(m='RUN',q=q+1,S=S+1)))
        else:out.append(('pulse refused',st(T=(g,r+1,c,u),S=S+1)))
    if not btn:
        if m in('READY','DARK'):out.append(('press',st(m='MANUAL',btn=1)))
        elif m=='RUN':
            if rule=='good':                     # waiting doses cancelled, the running one is finished first
                out.append(('press',st(m='LAST' if run==2 else 'MANUAL',q=0,run=2 if run==2 else 0,btn=1,T=(g,r,c+q+(run==1),u))))
            else:out.append(('press',st(m='MANUAL',btn=1)))   # broken: jumps in with doses open
        elif m=='STOPPED':out.append(('press, ignored',st(btn=1)))
        elif m=='LAST':out.append(('press again',st(btn=1)))
    else:out.append(('release',st(btn=0,m='DARK' if m=='MANUAL' else m)))
    if m in('RUN',) and run==0 and q:out.append(('start',st(q=q-1,run=1)))
    if m in('RUN','LAST') and run==1:out.append(('step',st(run=2)))
    if run==2 and m in('RUN','LAST'):
        nm=('RUN' if q else 'READY') if m=='RUN' else('MANUAL' if btn else 'DARK')
        out.append(('confirmed',st(m=nm,run=0,T=(g+1,r,c,u))));out.append(('missing',st(m='STOPPED',q=0,run=0,T=(g,r,c+q,u+1))))
    if m=='MANUAL':
        out.append(('manual step',st()));out.append(('manual jam',st(m='STOPPED')))
        if rule=='bad':out.append(('quarter turn seen',st(T=(g+1,r,c,u))))
    if m=='STOPPED':out.append(('permission back',st(m='DARK')))
    if m=='DARK' and not btn:out.append(('armed',st(m='READY')))
    return out
def check(rule):
    s0=('DARK',0,0,0,0,(0,0,0,0),0);seen={s0:None};Q=deque([s0]);bad=None;n=0
    while Q:
        s=Q.popleft();n+=1;m,q,run,b,a,T,S=s
        if sum(T)+q+(run>0)!=S or (m=='MANUAL' and (q or run)) or sum(T)>S:
            tr=[];x=s
            while seen[x]:tr.append(seen[x][1]);x=seen[x][0]
            return n,'BROKEN after: '+' > '.join(reversed(tr))
        for e,t in nexts(s,rule):
            if sum(t[5])>6:continue
            if t not in seen:seen[t]=(s,e);Q.append(t)
    return n,'holds in every state'
for r in('good','bad'):print(r,check(r))
