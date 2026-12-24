"""Dose logic + limiter drive + rotor, closed. Rotor physics as in the concept study (K x0.79, slow coil), 1 ohm series, limiter lag 60 us.
Confirm at (50k - cth) steps of the ROTOR. Rest: after the 16th dose since the motor (commanded) last stood still for `still`."""
import math,numpy as np
from numba import njit
from drive import par,NR,ST
@njit(cache=True)
def pump(cmd,fs,ramp,V,Irun,Ist,tb,load,sx,zeta,R,L,Km,J,rest,nrest,still,lit,hold,qmax,cth,treset,T):
    dt=5e-6;acc=fs/ramp;n=len(cmd)
    c=0.;v=0.;goal=0.;q=0;ci=0;taken=0;acd=0
    th=0.;w=0.;ia=0.;ib=0.;a0=math.pi/4;t_start=-1.
    rises=np.full(n,-1.);darks=np.full(n,-1.);at=np.full(n,-1.);nr=0;nd=0;ref=0;qm=0
    since=0;tstop=-1.;moving=False;resting=False;rend=0.;boost=-1.;lag=0.;el=0.;elm=0.;off=1.;late=0.;stall=False
    vis=2*zeta*math.sqrt(NR*Km*Irun*J);thbrk=0.
    for j in range(int(T/dt)):
        t=j*dt
        while ci<n and cmd[ci]<=t:
            if q>=qmax: ref+=1
            else: q+=1;at[acd]=cmd[ci];acd+=1
            ci+=1
        wait=acd-nr
        if wait>qm:qm=wait
        if not moving and t-tstop>=still-1e-9: since=0
        if resting and t>=rend: resting=False;since=0
        togo=goal-c
        if q>0 and not resting and since<nrest and (not moving or togo<=v*v/(2*acc)+v*dt+1e-9):
            q-=1;goal+=50.;since+=1;togo=goal-c
            if v<.98*fs: boost=t+tb
            if not moving: moving=True;thbrk=th
        if moving:
            vs=math.sqrt(2*acc*max(togo,0.));v=max(min(v+acc*dt,fs,vs),8.);c=min(c+v*dt,goal)
            if c>=goal-1e-9: c=goal;v=0.;moving=False;tstop=t
        if not moving and since>=nrest and not resting and tstop==t: resting=True;rend=t+rest
        on=moving or (t-tstop<hold and tstop>=0)
        if nd<acd and nd==nr and (nr==0 or t>=rises[nr-1]+lit): darks[nd]=t;nd+=1
        # drive
        I=(Ist if t<boost else Irun) if on else 0.
        e=math.floor(c+1e-9)*math.pi/2+a0
        te=NR*th+a0;sn=math.sin(te);cs=math.cos(te);Vs=V-.3
        for p in range(2):
            i=ia if p==0 else ib
            r=math.sin(e) if p==0 else math.cos(e);s=1. if r>0 else -1.
            x=i*s;b=(Km*w*cs if p==0 else -Km*w*sn)*s
            if not on:u=(Vs+1.4)*(1. if x<0 else -1.) if abs(x)>1e-2 else b+R*x
            elif x<-1e-3:u=Vs+1.4
            else:u=min(max(L*(I-x)/6e-5+R*x+b,-.7),Vs-1.2*x)
            x+=(u-R*x-b)/L*dt
            if p==0:ia=x*s
            else:ib=x*s
        tq=Km*(ia*cs-ib*sn)-(vis*(w-v*ST) if on else 0.)
        ld=load*(sx if abs(th-thbrk)<10*ST else 1.)
        if w==0. and abs(tq)<=ld:a=0.
        else:
            sg=1. if (w>0 or (w==0 and tq>0)) else -1.
            a=(tq-sg*ld)/J
        nw=w+a*dt
        if w*nw<0:nw=0.
        w=nw;th+=w*dt
        l=abs(c-th/ST)
        if l>lag:lag=l
        if nr<n and th/ST>=50*(nr+1)-cth and c>=50*(nr+1)-1e-6: 
            rises[nr]=t;nr+=1
        cur=on or abs(ia)+abs(ib)>.05
        if cur: el+=dt;off=0.
        else:
            off+=dt
            if off>=treset: el=0.
            elif el>0: el+=dt
        if el>elm:elm=el
    return rises[:nr],darks[:nd],ref,qm,lag,elm,th/ST
P=par("22-02PD");Pf=par("22-02PD",slow=False)
def go(cmd,rpm=250,ramp=.02,V=12.,Ir=2.5,Is=3.5,tb=None,load=.15,sx=1.,z=.05,rest=.05,nrest=16,still=.045,lit=.0225,hold=.02,qmax=15,cth=.5,treset=.015,T=None,p=P,delay=.003):
    c=np.sort(np.asarray(cmd,float))+delay
    R,L,Km,J=p
    return pump(c,rpm*200/60,ramp,V,Ir,Is,tb or ramp+.005,load,sx,z,R,L,Km,J,rest,nrest,still,lit,hold,qmax,cth,treset,T or c[-1]+1.8)
def dl(r,d):
    k=min(len(r),len(d));return (r[:k]-d[:k])*1e3,(d[1:k]-r[:k-1])*1e3
if __name__=="__main__":
    K=[(V,ld,z,cth) for V in (12.,16.8) for ld in (.05,.18) for z in (.02,.1) for cth in (1.,)]
    acc={}
    def add(k,x): a=acc.setdefault(k,[1e9,-1e9]);a[0]=min(a[0],float(np.min(x)));a[1]=max(a[1],float(np.max(x)))
    for V,ld,z,cth in K:
        kw=dict(V=V,load=ld,sx=2.,z=z,cth=cth)
        r,d,*o=go([0],**kw);add("single",dl(r,d)[0]);add("pulse->rise idle",r*1e3);add("pulse->dark idle",d*1e3)
        r,d,*o=go([0]*6,**kw);k,l=dl(r,d);add("first",k[0]);add("middle",k[1:-1]);add("last",k[-1]);add("light in run",l)
        r,d,*o=go(np.arange(40)*.0603,**kw);k,l=dl(r,d);add("17th after rest",k[16]);add("33rd after rest",k[32]);add("16th (last before rest)",k[15]);add("light run w rest",l)
        for x in np.arange(56,140,1.5):
            r,d,*o=go([0,x/1e3],**kw);k,l=dl(r,d);add("late cmd: 1st",k[0]);add("late cmd: 2nd",k[1])
            if l[0]<22.6: add("late cmd: 2nd after 22.5 ms light",k[1])
            if l[0]>=30: add("2nd after light >30 ms",k[1])
            if o[4]<99 or o[2]>2: print("BAD",x,o)
    for k,v in acc.items(): print(f"{k:36s} {v[0]:.1f} .. {v[1]:.1f}")
    for n in (3,14,137): r,d,*o=go([.0605*i for i in range(n)],qmax=15,load=.18,sx=2.);print(n,"doses one ahead-ish:",round(float(r[-1]),3),"s, refused",o[0],"lag",round(o[2],2))
