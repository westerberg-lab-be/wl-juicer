"""Rule C at the kiosk (bridge protocol 4). Rules: raw = C without any kiosk text; X = wl-xcon's wording; F = the agreed text (docs/fast-interface.md section 6); F0 = that text before 2026-12-24, which dropped the order at every Nack, REPEATED included. Default: a short run. The full one is `500 4 2000`; its output is settle_kiosk_out.txt.
The board, the pump, the status line and the program are modelled; every delay and fault rate is assumed. Times in s."""
import random,sys,bisect,heapq,importlib.util,pathlib
sp=importlib.util.spec_from_file_location('m',str(pathlib.Path(__file__).parent/'settle_chair.py'));m=importlib.util.module_from_spec(sp);sp.loader.exec_module(m)
near=m.near
_src=open(m.__file__).read();_a=_src.index("        # snapshots: change");_b=_src.index("    def resume(s,t):")
exec("def make_lines(s,R,rs,garble=0.,backlog=None,poll=0.,frozen=None,splice=0.,idle=0.):\n"+_src[_a:_b])
class K:
    resume=m.World.resume;C=m.World.C
    def __init__(s,seed,n=600,gap=(2.,25.),lost=.03,lightmiss=.02,stop=.03,jam=.01,extra=0.,extra_idle=0.,staff=0.,staffdelay=(0,2.5),staff_idle=0.,
                 late=0.,latemax=10.,G=90.,port=0.,portmax=60.,reset=0.,nack=0.,nacklost=0.,acklost=0.,xlost=0.,fast=False,hang=None,stall=None,restart=0.,ppm=100e-6,**kw):
        R=s.R=random.Random(seed);s.G=G;s.rw=[];s.extra=[];s.staff=[];T=[];acc=[];s.gaps=[];s.jump=[];s.clock='ok';s.ppm=ppm;s.st=[];s.hg=[]
        rs=[];t=15.;last=-9.;dark=-9.
        for i in range(n):
            N=R.choice((1,1,3,15,40,137));o=dict(id=i,p=t,N=N,sent=0,ps=[],nack=False);s.rw.append(o)
            if stall and R.random()<.1:s.st.append((t+R.uniform(-1,N*.06+2),R.uniform(*stall)))
            if t<dark or R.random()<nack:                      # refused by the board, not one pulse
                o['nack']=True;o['read']=None if R.random()<nacklost else t+R.uniform(.004,.05);e=t+.1
            else:
                usb=R.uniform(.002,.02);L=[];q=[(t+usb,0,'s')];sent=conf=0;lt=t;oldest=[];unsent=N;c=0
                stopat=t+R.uniform(0,N*.065+.1) if R.random()<stop else 1e18
                li=R.randrange(N) if R.random()<lost else -1;ji=R.randrange(N) if R.random()<jam else -1;xi=R.randrange(N) if R.random()<(extra+(xlost and .5)) else -1
                if restart and R.random()<restart:rx=t+R.uniform(-.5,N*.065+1.5);rs.append((rx,R.choice('fm')))
                rx=rs[-1][0] if rs else -99
                for x in ([t+R.uniform(0,N*.065)] if R.random()<staff else []):q.append((x,1,'h'))
                heapq.heapify(q);jd=-9.;end=None
                def pump(x,kind,lose=False,jamit=False,see=True):
                    nonlocal last,jd,dark
                    if lose:return
                    ta=x+.003
                    if ta<jd or rx<=ta<rx+6 :acc.append(ta);T.append(ta);return           # refused, counted
                    if jamit:
                        f=max(ta+.1,last+.08);jd=f+5.5;dark=max(dark,jd);acc.append(ta);T.append(f)
                        for k in range(len(T)):
                            if T[k]>f and acc[k]<f:T[k]=f                                 # cancelled
                        return
                    f=max(ta+.082,last+.060);last=f;acc.append(ta);T.append(f)
                    if see:heapq.heappush(q,(f,2,'l'))
                pend=[]
                while True:
                    lim=max(lt,pend[0])+.3 if pend else 1e18
                    nx=q[0][0] if q else 1e18
                    if min(lim,nx)>=1e18:end=lt+.02;break
                    if lim<nx:end=lim;break
                    x,_,k=heapq.heappop(q)
                    if k=='s':
                        if x>stopat or sent>=N:unsent=0;continue
                        j=sent;sent+=1;pend.append(x);o['ps'].append(j==li)
                        pump(x,'s',lose=j==li,jamit=j==ji,see=R.random()>=lightmiss/max(1,N/4))
                        if j==xi:s.extra.append(x+.023);pump(x+.02,'x')
                        if j==0 and N>1:heapq.heappush(q,(x+.06,0,'s'))
                    elif k=='h':s.staff.append((x,x+R.uniform(*staffdelay)));pump(x,'h')
                    elif k=='l' and pend:
                        pend.pop(0);lt=x;conf+=1
                        if conf>=1 and sent<N and x<stopat and sent>=2:heapq.heappush(q,(x+R.uniform(.018,.03),0,'s'))
                    if x>stopat and not pend:end=x+.02;break
                    if sent==N and not pend and not any(z[2]=='h' for z in q):end=x+.02;break
                for z in q:
                    if z[2]=='h':s.staff.append((z[0],z[0]+R.uniform(*staffdelay)));pump(z[0],'h')
                o['sent']=sent;o['span']=max(0.,lt-(t+usb)) if conf else 0.;e=max(end,max(T[-3:],default=0))
                rd=end+R.uniform(.002,.03)*(1 if not fast else .2);o['reads']=[rd]
                if R.random()<late:o['reads']=[rd+R.uniform(0,latemax)]
                if R.random()<port:                              # result lost with the port, repeated after HelloAck
                    o['reads']=[rd+R.uniform(1,portmax)]
                    if R.random()<.5:o['reads'].append(o['reads'][0]+R.uniform(1,30))
                if R.random()<reset or (xlost and xi>=0 and xi<sent):o['reads']=[]
                if o['reads'] and R.random()<.1:o['reads'].append(o['reads'][0]+R.uniform(1,40))      # sent again
                if acklost and R.random()<acklost:o['rep']=t+R.uniform(.05,.3)      # Dose taken, Ack lost, Dose sent again: Nack(REPEATED)
            g=R.uniform(*gap);nt=e+g
            if not o['nack'] and not o['reads']:nt=max(nt,t+G+2)       # no new order while one is open
            elif not o['nack']:nt=max(nt,min(o['reads'][0],o['p']+G)+.05)
            elif o['read'] is None:nt=max(nt,t+G+.1)
            if R.random()<extra_idle and g>4:x=R.uniform(e+1,e+g-1);s.extra.append(x+.003);acc.append(x);T.append(x+.09)
            if R.random()<staff_idle and g>4:x=R.uniform(e+1,e+g-1);s.staff.append((x,x+R.uniform(*staffdelay)));acc.append(x);T.append(x+.09)
            if hang and R.random()<.5:s.hg.append((e+R.uniform(-.6,1.5),R.uniform(*hang)))
            s.gaps.append((e,nt));t=nt
        s.end=t+45;s.st.sort();o=[]
        for a,l in s.st:
            if not o or a>o[-1][0]+o[-1][1]+1:o.append((a,l))
        s.st=o;s.hg=sorted(s.hg+s.st);s.extra.sort();s.ta=sorted(acc);s.tf=sorted(T);rs.sort();s.rs=rs;s.poll=0
        make_lines(s,R,rs,**kw)
def run(W,rule,G=None):
    G=G or W.G
    fin=rule in('F','F0');HOLD=3. if fin else 0.
    r=dict(ng_wrong=0,lost_ng=0,lost_unk=0,given_unk=0,warn=0,warn_false=0,x_missed=0,x_unknown=0,lat=[],latng=[],settled=0,open=0,noS=0)
    ev=[]
    for o in W.rw:
        p=W.resume(o['p']);ev.append((p,0,'O',o))
        if o['nack']:
            if o['read']:ev.append((max(p,W.resume(o['read']))+1e-4,1,'N',o))
        else:
            for x in o['reads']:ev.append((max(p+1e-4,W.resume(x)),1,'R',o))
            if 'rep' in o and rule!='F':ev.append((max(p+1e-4,W.resume(o['rep'])),1,'N',o))      # F: REPEATED changes nothing
    ev+=[(W.resume(b),2,'F',a) for a,b in W.staff]+[(L['r'],3,'L',L) for L in W.lines if not L['bad']]
    ev.sort(key=lambda e:(e[0],e[1]))
    base=None;S=0;op=[];order=None;pairs=[];dlow=None;first=None;P=0.;Pt=0.;own=None;prev=None;lastL=None;since=None;newbase=-99.;undo=None
    X=W.extra;xin=lambda a,b:bisect.bisect_right(X,b)-bisect.bisect_right(X,a)
    now=t=0.
    def unknown(also=()):
        nonlocal op,S,first,own,since
        for l in list(op)+list(also):r['lost_unk' if l else 'given_unk']+=1
        op=[];S=0;first=None;own=None;since=None
    def drop(forget=False):                                     # new chain; what is open is unknown
        nonlocal base,pairs,dlow
        nonlocal undo
        unknown();base=None;undo=None
        if order:order['void']=True
        if forget:pairs=[];dlow=None
    def save():
        nonlocal undo
        undo=dict(t=now,base=base,S=S,op=list(op),pairs=list(pairs),dlow=dlow,own=own,r={k:(len(v) if isinstance(v,list) else v) for k,v in r.items()})
    def proved(L):return len(pairs)==3 and L['up']>=max(u+1.001*(P-p) for p,u in pairs)+.05
    def look(L,retro=False):
        nonlocal base,S,op,first,since,pairs,own,newbase,dlow,undo
        d=now-L['up']
        if base is None:
            if order or L['q'] or retro:return
            if proved(L) or (len(pairs)<3 and now>=P+10):base=L;S=0;op=[];newbase=now;first=None;since=None;own=None
            return
        T=L['T']-base['T'];top=S+(order['N'] if order and rule!='raw' else 0)
        if T>top:
            first=None
            if since is None:since=now
            if now>=since+HOLD:
                r['warn']+=1;r['warn_false']+=xin(base['st'],L['st'])==0;drop(True)
            return
        since=None
        if order and rule!='raw' or L['q']:first=None;return
        if T==S:
            if S:
                save();r['settled']+=1;r['x_missed']+=xin(base['st'],L['st']);r['lat'].append(t-Pt)
                if own is not None:pairs=(pairs+[(own,L['u1'])])[-3:];dlow=(d,now) if dlow is None or d<dlow[0] else dlow
            S=0;op=[];own=None;base=L;first=None;return
        if now>P+(30 if len(pairs)==3 else 3.5) and not(proved(L) and first):drop();return
        if retro or not proved(L):return
        if first is None or first['T']!=L['T']:first=L;return
        save();ng=S-T;tl=sum(op);r['ng_wrong']+=max(0,ng-tl);r['lost_ng']+=min(ng,tl);r['x_missed']+=xin(base['st'],L['st']);r['latng'].append(t-Pt)
        S=0;op=[];own=None;base=L;first=None
    for t,_,k,x in ev:
        now=W.C(t)
        if order and now>order['c']+G:                           # neither Reward nor Nack
            r['noS']+=1;u=order['ps'];order=None;unknown(u);base=None;undo=None;P=now;Pt=t
        if pairs and now-pairs[-1][0]>1800:pairs=[]
        if k=='O':
            if order:unknown(order['ps']);base=None
            order=x;x['c']=now;x['void']=False;first=None
            if rule=='raw':P=now
        elif k=='N':
            if order is x:order=None;v=x['void'];lastL and look(lastL,True)
        elif k=='R':
            if order is not x:continue                            # repeated, or too late: not counted again
            order=None;P=now;Pt=t
            if x['void'] or base is None:unknown(x['ps']);base=None
            else:
                S+=x['sent'];op+=x['ps'];own=x['c']+(x['span']*.999 if fin else 0) if x['sent'] else own
                if lastL:look(lastL,True)
        elif k=='F':
            P=now;Pt=t
            if base is None:continue
            if fin and now<newbase+HOLD:drop();continue            # this dose may already be in the base line
            if fin and undo and now<undo['t']+HOLD:                # late staff count: take back the last settling
                for q_,v in undo['r'].items():
                    if isinstance(r[q_],list):del r[q_][v:]
                    else:r[q_]=v
                base=undo['base'];S+=undo['S'];op=undo['op']+op;pairs=undo['pairs'];dlow=undo['dlow'];own=own or undo['own'];undo=None;first=None
            S+=1;op.append(False)
            if not fin:own=now
            if lastL:look(lastL,True)
        else:
            L=x;d=now-L['up']
            if prev and (L['id']!=prev['id'] or L['up']<prev['up'] or L['T']<prev['T']):drop(True)
            L['u1']=lastL['u1'] if fin and lastL and lastL['q']==0 and L['q']==0 and lastL['T']==L['T'] and lastL['id']==L['id'] else L['up']   # first line with these totals
            prev=lastL=L
            if dlow and d<dlow[0]-.1-.001*(now-dlow[1]):pairs=[];dlow=None;first=None
            look(L)
    r['open']=len(op)
    r['x_total']=len(X);return r
def on(a,b,d):return m.onset(random.Random(5),a,b,d)
CASES=[('1 healthy link',{}),
('2a Reward late 0-10 s, one in three',dict(late=.33)),('2b Reward read long after the lines with its doses (1-3 s)',dict(late=1.,latemax=3.)),
('2c Reward read long before the lines (lines 1.3 s late)',dict(fast=True,backlog=lambda t:1.3)),
('3a Reward lost with the port, repeated 1-60 s later, some twice',dict(port=.15)),('3a2 the same, waiting only 30 s instead of 90',dict(port=.15,G=30.)),('3b Reward lost for good (board reset), 5 %',dict(reset=.05)),
('4 Nack 10 %, one in five lost',dict(nack=.1,nacklost=.2)),
('4b Ack lost in 10 %, the same Dose sent again: Nack(REPEATED)',dict(acklost=.1)),
('5 many stalls and stops',dict(lost=.1,lightmiss=.1,stop=.2,jam=.05)),
('6a lines 3 s late from the start',dict(backlog=lambda t:3.)),('6b lines 6 s late from the start',dict(backlog=lambda t:6.)),
('6c lines 0.5-6 s late, comes and goes',dict(backlog=on(60,400,(.5,6)))),('6d lateness grows 1 s in 10 min, up to 6 s',dict(backlog=lambda t:min(6,t/600))),
('7a line reader hangs 0.5-5 s',dict(hang=(.5,5))),('7b whole computer stalls 0.5-8 s, clock runs',dict(stall=(.5,8))),
('8a pump restarts, 3 % of rewards',dict(restart=.03)),('8b 20 % of lines lost',dict(garble=.2)),('8c totals frozen 2-30 s',dict(frozen=1)),
('9a extra dose in 5 % of rewards',dict(extra=.05)),('9b the same, half of the rewards stopped early',dict(extra=.05,stop=.5)),('9c extra dose between rewards, 3 %',dict(extra_idle=.03)),
('9d extra dose, its Reward lost',dict(xlost=.05,lost=.0)),
('10a staff dose during the reward 10 %, counted 0-2.5 s late',dict(staff=.1)),('10b the same between rewards',dict(staff_idle=.1)),('10c count 0-6 s late: beyond the 3 s',dict(staff=.05,staff_idle=.05,staffdelay=(0,6))),
('11 all at once, lines 0.5-6 s late',dict(late=.1,port=.05,reset=.01,nack=.05,nacklost=.1,extra=.01,staff=.03,staff_idle=.03,hang=(.5,3),restart=.005,garble=.05,stop=.1,backlog=on(60,400,(.5,6))))]
if __name__=='__main__':
    n=int(sys.argv[1]) if len(sys.argv)>1 else 100;M=int(sys.argv[2]) if len(sys.argv)>2 else 1;s0=int(sys.argv[3]) if len(sys.argv)>3 else 2000;only=sys.argv[4] if len(sys.argv)>4 else ''
    q=lambda v,p:sorted(v)[int(p*(len(v)-1))] if v else float('nan')
    print('given but "not given" | lost: "not given" / unknown | given unknown | extra: total / settled unnoticed | warnings: all / false ;; settle median, "not given" median / longest ;; still open')
    for name,kw in CASES:
        if only and only not in name:continue
        A={}
        for i in range(M):
            W=K(s0+i,n=n,**kw)
            for ru in('raw','X','F0','F') if 'acklost' in kw else ('raw','X','F'):
                z=A.setdefault(ru,{});
                for k,v in run(W,ru).items():z[k]=z.get(k,[] if isinstance(v,list) else 0)+v
                z['doses']=z.get('doses',0)+sum(o['sent'] for o in W.rw)+len(W.staff);z['lost']=z.get('lost',0)+sum(sum(o['ps']) for o in W.rw)
        print(f"\n{name}: {n*M} rewards, {z['doses']} doses, {z['lost']} lost")
        for ru,z in A.items():print(f"  {ru:3s} {z['ng_wrong']:5d} | {z['lost_ng']:4d} / {z['lost_unk']:4d} | {z['given_unk']:6d} | {z['x_total']:4d} / {z['x_missed']:3d} | {z['warn']:4d} / {z['warn_false']:4d} ;; {q(z['lat'],.5):.2f} , {q(z['latng'],.5):.2f} / {q(z['latng'],1):.2f} ;; {z['open']}",flush=True)
