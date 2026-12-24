"""Independent test of wl-xcon's settling rule (a draft of docs/fast-interface.md section 6). The agreed text is rule C. The other rules are the drafts it was compared with. Default: a short run. The full one is `2500 4 '' 5000`.
Rules: base = steps 1-9 only; A, B, AB = with the additions; C = my causal rule: a line counts for "not given" only if its `up` proves it was taken after the last pulse.
All times in s. True time t; computer clock now=C(t); pump clock up. Nothing here models the real devices' delays exactly: they are assumed."""
import random,sys,bisect
DR=150e-6
def near(L,t,k=4):
    i=bisect.bisect_right(L,(t,1e18));return L[max(0,i-k):i]
class World:
    """One session: pulses, pump, lines with stamp / first byte in the driver's buffer / moment the program reads it."""
    def __init__(s,seed,kind='single',n=2000,backlog=None,hang=None,poll=0.,stall=None,clock='ok',lossp=.05,frozen=None,restart=None,garble=0.,staff=0.,extra=0.,senddelay=0.,idle=0.,relhang=None,splice=0.,gap=(1.,12.),fifo=10**9,ppm=100e-6,lightmiss=.05):
        R=s.R=random.Random(seed);s.kw=(clock,)
        t=5.;s.pulses=[]        # (t_stamp_before, t_emit, lost)
        s.gaps=[];sent=0
        while sent<n:
            N=1 if kind=='single' else R.choice((3,15,15,40,137));N=min(N,max(1,n-sent)) if kind=='single' else N
            lp=lossp if N==1 else lossp/8
            for i in range(N):
                ts=t+i*.0708;te=ts
                if senddelay and R.random()<.05:te=ts+R.uniform(0,senddelay)
                s.pulses.append([ts,te,R.random()<lp]);sent+=1
                if staff and R.random()<staff:s.pulses.append([ts+.03,ts+.03,False]);sent+=1
            t+=N*.0708;g=R.uniform(*gap)
            if idle and R.random()<idle:g=R.uniform(7200,30000)
            s.gaps.append((t,t+g));t+=g
        s.end=t+20
        # stalls of the whole computer: list of (t0,length); the sender is stopped too
        s.st=[]
        if stall:
            for a,b in s.gaps:
                if R.random()<.15:s.st.append((a+R.uniform(-.5,b-a-.5),R.uniform(*stall)))
            s.st.sort();o=[]
            for a,l in s.st:
                if not o or a>o[-1][0]+o[-1][1]+1:o.append((a,l))
            s.st=o
            for p in s.pulses:
                e=s.resume(p[0])
                if e>p[0]:p[0]=p[1]=e+R.uniform(0,.002)
        s.pulses.sort(key=lambda p:p[1])
        for i in range(1,len(s.pulses)):
            if s.pulses[i][1]<s.pulses[i-1][1]+.02:s.pulses[i][1]=s.pulses[i-1][1]+.02;s.pulses[i][0]=max(s.pulses[i][0],0)
        s.jump=[]
        if clock=='jump':
            for a,b in s.gaps:
                if R.random()<.05:s.jump.append((a+R.uniform(-.3,1.),R.choice((-5,-1.5,1.5,5))))
        s.clock=clock;s.ppm=ppm
        # hangs of the reading program only
        s.hg=[]
        if hang:
            for a,b in s.gaps:
                if R.random()<.5:s.hg.append((a+R.uniform(-.4,.3),R.uniform(*hang)))
        if relhang:                                  # begins between the two candidate lines
            for a,b in s.gaps:
                if R.random()<.7:s.hg.append((a+R.uniform(.4,2.2),R.uniform(*relhang)))
        s.hg=sorted(s.hg+s.st);s.poll=poll
        # pump
        ev=[]      # (t,kind)
        s.acc=[];s.extra=[]
        rs=[]
        if restart:
            for a,b in s.gaps:
                if R.random()<.03:rs.append((a+R.uniform(-.5,1.5),R.choice(('f','m'))))
        s.rs=rs;dark=[(x,x+6) for x,_ in rs]
        last=-9;fin=[]
        for p in s.pulses:
            if p[2]:continue
            k=2 if extra and R.random()<extra else 1
            for j in range(k):
                ta=p[1]+.003+.02*j
                if j:s.extra.append(ta)
                if any(a<=ta<b for a,b in dark):fin.append((ta,ta));continue       # refused, counted
                c=max(ta+.082,last+.060);last=c;fin.append((ta,c))
        if extra:
            for a,b in s.gaps:                        # invented by the pump while idle
                if R.random()<extra and b-a>3:
                    ta=R.uniform(a+.5,b-1);s.extra.append(ta);fin.append((ta,ta+.082))
        s.extra.sort();s.ta=sorted(f[0] for f in fin);s.tf=sorted(f[1] for f in fin)
        s.conf=[f[1] for f in fin if R.random()>=lightmiss];s.conf.sort()
        # snapshots: change +<=60 ms, change+350 ms, 250 ms in a run, 1.0 s at rest
        chg=sorted(set(s.ta+s.tf));W=[]
        i=0;t=.5
        want=[];
        for j,x in enumerate(chg):
            want.append(x+R.uniform(.005,.06))
            if j+1==len(chg) or chg[j+1]>x+.35:want.append(x+.35+R.uniform(0,.02))
        t=.5;out=[];wi=0;free=0.
        while t<s.end:
            nx=t+(1.0+R.uniform(0,.05))
            if idle:                               # long idles: one line in 20 s is enough, except near doses
                j=bisect.bisect_right(chg,t)
                if (j==0 or t-chg[j-1]>60) and (j<len(chg) and chg[j]-t>300):nx=t+20
            while wi<len(want) and want[wi]<=t:wi+=1
            if wi<len(want) and want[wi]<nx:nx=want[wi]
            nx=max(nx,free);first=nx+R.uniform(.002,.02);dur=236*86.8e-6;free=first+dur
            out.append((nx,first));t=nx
        s.off=R.uniform(0,5e4)
        s.lines=[];av=0.;fz=[]
        if frozen:
            for a,b in s.gaps:
                if R.random()<.05:fz.append((a+R.uniform(-.5,.5),R.uniform(2,30)))
        s.fz=fz;fb=[x for x,k in rs if k=='f'];mb=[x for x,k in rs if k=='m']
        prev=None;occ=[]
        fzi=0
        for q,(sn,first) in enumerate(out):
            if rs and any(x<=sn<x+1.5 for x in fb+mb):continue
            stamp=sn
            while fzi<len(fz) and fz[fzi][0]+fz[fzi][1]<sn:fzi+=1
            if fzi<len(fz) and fz[fzi][0]<=sn:stamp=fz[fzi][0]
            nf=bisect.bisect_right(fb,stamp);nm=bisect.bisect_right(mb,sn)
            up=(stamp-(fb[nf-1] if nf else -s.off))
            T=bisect.bisect_right(s.tf,stamp);Q=bisect.bisect_right(s.ta,stamp)-T
            av=max(av,first+R.uniform(.001,.016)+(backlog(first) if backlog else 0.))
            for a,l in near(s.st,av):                     # computer stopped: the adapter holds the bytes
                if a<=av<a+l:av=a+l+.001
            r=av
            if poll:r=(int(av/poll)+1)*poll
            for a,l in near(s.hg,r):
                if a<=r<a+l:r=a+l+.0005
            r+=R.uniform(0,.02);s.rl=r=max(r,getattr(s,'rl',0.)+1e-6)
            bad=R.random()<garble
            L=dict(st=stamp,av=av,r=r,T=T,q=Q,up=round(up,3),id=(nm,nf),bad=bad)
            if splice and prev and R.random()<splice:L['T']=prev['T'];L['q']=prev['q']      # old totals, new `up`, checksum happens to fit
            s.lines.append(L);prev=dict(T=T,q=Q)
        s.lines.sort(key=lambda L:(L['r'],L['st']))
        m=-1
        for L in s.lines:L['r']=m=max(L['r'],m)
    def resume(s,t):
        for a,l in near(s.st,t):
            if a<=t<a+l:return a+l
        return t
    def ractive(s,t):                       # first moment >= t at which the program really reads
        if s.poll:t=(int(t/s.poll)+1)*s.poll
        for _ in range(3):
            for a,l in near(s.hg,t):
                if a<=t<a+l:t=a+l+.0005
        return t
    def C(s,t):
        c=t*(1+s.ppm)
        if s.clock=='stops':
            i=bisect.bisect_right(s.st,(t,1e18))
            if not hasattr(s,'cs'):
                s.cs=[0.]
                for a,l in s.st:s.cs.append(s.cs[-1]+l)
            if i:c-=s.cs[i-1]+min(s.st[i-1][1],t-s.st[i-1][0])
        for a,d in s.jump:
            if t>a:c+=d
        return c
def judge(W,rule,post=True,twoline=True,dl=3.5,guard=True,K=3,QW=10,KEEP=False):
    """Runs the rule over the lines in the order the program reads them."""
    A='A' in rule;B='B' in rule;Cc=rule=='C'
    r=dict(false_ng=0,lost_unk=0,lost_ng=0,given_unk=0,warn=0,missed_extra=0,lat=[],latng=[],false_warn=0,doses=len(W.pulses),lost=sum(p[2] for p in W.pulses))
    ev=[(p[0],0,('S',p)) for p in W.pulses]+[(p[1],1,('E',p)) for p in W.pulses]+[(c+.001,2,('K',None)) for c in W.conf]+[(L['r'],3,('L',L)) for L in W.lines if not L['bad']]
    ev.sort(key=lambda e:(e[0],e[1]))
    S=0;op=[];P=-9;Pt=-9;Pb=None;base=None;first=None;hist=[];dmin=None;dlast=None;proof=None;ref=None;prev=None;pend=0;Lp=0;dl0=dl;dlow=None;refs=[]
    def unk():
        nonlocal S,op,first
        for p in op:
            if p[2]:r['lost_unk']+=1
            else:r['given_unk']+=1
        S=0;op=[];first=None
    def exin(a,b):return bisect.bisect_right(W.extra,b)-bisect.bisect_right(W.extra,a)
    for t,_,(k,x) in ev:
        now=W.C(t)
        if k=='S':
            S+=1;op.append(x);Pb=now;P=now;Pt=t;Lp=t;first=None;pend+=1;continue
        if k=='E':
            pend-=1
            if post and x[1]>x[0]:P=max(P,now);Pt=t;Lp=t;first=None
            continue
        if k=='K':
            if op and not Cc:P=max(P,now);Pt=max(Pt,t);first=None
            continue
        L=x;a=now;tot=L['T']
        if prev and (L['id']!=prev['id'] or L['up']<prev['up']-1e-9 or tot<prev['T']):
            unk();base=None;hist=[];dmin=None;ref=None;refs=[];dlow=None;proof=None if 'r' in rule else proof
        prev=L
        d=a-L['up']
        if 'r' in rule and dmin is not None and d<dmin-.1:proof=None     # r: d fell, so the clock or the link changed
        if A:
            dmin=d if dmin is None else min(d,dmin+.0002*max(0,a-dlast));dlast=a
        else:
            hist.append((a,d))
            while hist and hist[0][0]<a-120:hist.pop(0)
            dmin=min(h[1] for h in hist)
        # a stall without confirmation is declared 300 ms after the last pulse
        PP=P+(.3 if op and not Cc else 0);PPt=Pt+(.3 if op and not Cc else 0)
        E=W.ractive(PPt+.3);En=W.C(E)
        if Cc:
            old=True
            if ref and P-ref[0]>1800:ref=None;refs=[];dlow=None          # a reference is good for 30 minutes
            if ref:
                need=max(u+(P-p)*1.001 for p,u in refs)+.05                 # 0.1 % for the two clocks
                old=L['up']<need
            fresh=not old
        else:fresh=L['av']>E and a>=En and d-dmin<=.1
        if base and op and a>(P if Cc else En)+(30 if Cc and ref else dl) and not(L['q']==0 and tot-base['T']==S):
            if not(L['q']==0 and fresh and first and tot==first['T'] and tot-base['T']<S and (Cc or L['up']>=first['up']+.9)):
                unk();base=None
        if post and pend and L['q']==0 and base and tot-base['T']<S:continue        # a send that hasn't returned blocks 'not given'
        if Cc and guard and ref:                       # the clock must not have stood still since the reference
            if dlow is not None and d<dlow[0]-.1-.001*(a-dlow[1]):ref=None;refs=[];first=None;fresh=False
            if dlow is None or d<dlow[0]:dlow=(d,a)
        if L['q']:
            first=None;continue
        if base is None:
            if ((fresh and ('q' not in rule or a>=P+10)) or (Cc and ref is None and a>=P+QW)):unk();base=L
            continue
        T=tot-base['T']
        if T==S:
            if S:
                r['missed_extra']+=exin(base['st'],L['st']);r['lat'].append(t-Lp)
                proof=(a-P);proof_t=a
                if Cc:
                    v=(Pb,L['up'])
                    refs=(refs+[v])[-K:];ref=refs[0] if len(refs)>=K else None      # the last K proofs; the latest bound counts
                    if dlow is None or d<dlow[0]:dlow=(d,a)
            S=0;op=[];base=L;first=None;continue
        if T>S:
            if not fresh and not Cc:continue
            e=exin(base['st'],L['st']);r['warn']+=1
            if not e:r['false_warn']+=1
            unk()
            if Cc and KEEP:base=L if fresh else None
            elif Cc:base=L if QW<1 else None;ref=None;refs=[];dlow=None
            else:base=None
            continue
        if not fresh:continue
        if first is None or first['T']!=tot:
            first=L
            if not(Cc and not twoline):continue
        if Cc or L['up']>=first['up']+.9:
            if B and (proof is None or proof>1.0 or ('m' in rule and a-proof_t>600)):   # m: a proof is good for 10 minutes
                if 'w' in rule and a<=En+dl:continue              # w: wait for T=S until the deadline of step 9 (as settle.py does)
                unk();base=None;continue                          # else 'unknown' at once, then a new chain
            ng=S-T;tl=sum(p[2] for p in op);r['false_ng']+=max(0,ng-tl);r['lost_ng']+=min(ng,tl)
            r['missed_extra']+=exin(base['st'],L['st']);r['latng'].append(t-Lp)
            S=0;op=[];base=L;first=None
    r['open']=len(op)                                   # never booked: must stay near 0
    return r
def onset(R,lo,hi,dl):
    ch=[];t=0
    while t<5e6 and len(ch)<4000:
        t+=R.uniform(lo,hi);ch.append((t,R.uniform(*dl) if len(ch)%2==0 else 0.))
    ks=[c[0] for c in ch]
    return lambda x:ch[bisect.bisect_right(ks,x)-1][1] if x>=ks[0] else 0.
def cases():
    R=random.Random(5);S='single';L='long'
    for k in(S,L):
        yield f'1 no fault, {k}',dict(kind=k)
        yield f'2 hang 0.5-3 s round the pulse, {k}',dict(kind=k,hang=(.5,3))
        yield f'3 hang between the two lines, {k}',dict(kind=k,relhang=(.5,4))
    for q in(.5,2.):yield f'4 reads only every {q} s',dict(poll=q)
    for D in(.5,.9,1.3,3.,6.):yield f'5a backlog {D} s from the start',dict(backlog=lambda t,D=D:D)
    yield '5a backlog 1.3 s from the start, long',dict(kind=L,backlog=lambda t:1.3)
    yield '5b backlog 1.3 s from 1000 s on, staying',dict(backlog=lambda t:1.3 if t>1000 else 0.)
    yield '5c backlog comes and goes (150-900 s)',dict(backlog=onset(R,150,900,(1.25,3)))
    yield '5d grows 1 s an hour, up to 4 s',dict(backlog=lambda t:min(4,t/3600))
    yield '5d grows 1 s in 10 min, up to 4 s',dict(backlog=lambda t:min(4,t/600))
    yield '5e 0.8 s from the start, +0.09 s every 9 min',dict(backlog=lambda t:min(1.6,.8+.09*int(t/540)))
    yield '5f idle 2-8 h now and then, backlog 1.8-4 s by turns',dict(idle=.3,backlog=onset(R,9000,30000,(1.8,4)))
    yield '5g idle 2-8 h, backlog 0.85 and 1.75 s by turns',dict(idle=.3,backlog=lambda t:.85 if int(t/4000)%4<2 else 1.75)
    yield '6a computer stalls 0.5-5 s, clock runs',dict(stall=(.5,5))
    yield '6b computer stalls 0.5-60 s, clock stops',dict(stall=(.5,60),clock='stops')
    yield '6c clock jumps +-1.5/5 s',dict(clock='jump')
    yield '6d clock 500 ppm off',dict(ppm=500e-6)
    yield '7a totals frozen 2-30 s, pump runs on',dict(frozen=1)
    yield '7b restarts of either chip',dict(restart=1)
    yield '7c 20 % of lines lost or garbled',dict(garble=.2)
    yield '7d staff doses in the reward, long',dict(kind=L,staff=.05)
    yield '7e extra doses 2 %',dict(extra=.02)
    yield '7f extra doses 2 %, long',dict(kind=L,extra=.02)
    yield '8a pulse leaves 0-4 s after its stamp; P before',dict(senddelay=4.,_post=False)
    yield '8b same; P set after it left',dict(senddelay=4.)
    yield '8c spliced lines 1 %',dict(splice=.01)
if __name__=='__main__':
    n=int(sys.argv[1]) if len(sys.argv)>1 else 300;m=int(sys.argv[2]) if len(sys.argv)>2 else 1;s0=int(sys.argv[4]) if len(sys.argv)>4 else 0;only=sys.argv[3] if len(sys.argv)>3 else ''
    only=only if only!="''" else '';print('per rule: given but booked "not given" | lost booked unknown | given booked unknown | extra unnoticed | false warnings ;; settling s, normal median / lost median / lost max')
    for name,kw in cases():
        if only and only not in name:continue
        kw=dict(kw);post=kw.pop('_post',True);acc={}
        for sd in range(m):
            W=World(s0+sd+1,n=n,**kw)
            for ru in(('-','A','Bw','AB','ABw','ABmrqw','C') if len(sys.argv)<6 else sys.argv[5].split(',')):
                q=judge(W,ru,post=post);z=acc.setdefault(ru,{})
                for k,v in q.items():z[k]=z.get(k,[] if isinstance(v,list) else 0)+v
        z=next(iter(acc.values()));print(f"\n{name}: {z['doses']} doses, {z['lost']} lost")
        for ru,z in acc.items():
            f=lambda v,p:sorted(v)[int(p*(len(v)-1))] if v else float('nan')
            print(f"  {ru:7s} {z['false_ng']:5d} | {z['lost_unk']:4d} | {z['given_unk']:5d} | {z['missed_extra']:3d} | {z['false_warn']:4d} ;; {f(z['lat'],.5):.2f} / {f(z['latng'],.5):.2f} / {f(z['latng'],1):.2f} ;; never booked {z['open']}",flush=True)
