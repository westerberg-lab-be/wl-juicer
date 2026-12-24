"""Linear current drive + hybrid stepper + roller head. SI units.
topo 0: today's topology (polarity bridge + one pass device in the return). Polarity same as current: pass regulates, u in [-0.7, Vs]; opposite: diodes return current to the supply, u=-(Vs+1.4).
topo 1: four-quadrant linear bridge, u in [-Vs,Vs] less drop, current always drawn from the supply.
mode 0 full step (both phases Iset), 1 half step (Iset, or 1.414 Iset alone), 2 sine 1/16 (amplitude Iset)."""
import math
from numba import njit
ST=math.pi/100;NR=50
@njit
def run(topo,mode,fs,ramp,n,load,sx,sxst,J,Km,R,L,V0,Rb,Iset,Ib,tb,zeta,Rx,drop,lpf,dt):
    vis=2*zeta*math.sqrt(NR*Km*Iset*J)
    dist=fs*ramp;Tr=max(0.,(n-dist)/fs);T=2*ramp+Tr
    th=0.;w=0.;ra=rb=0.
    a0=math.pi/4 if mode<2 else 0.
    I0=Ib; ia=I0*(1. if mode<2 else 0.);ib=I0
    ra=ia;rb=ib
    lag=0.;Es=0.;Ea=0.;Pk=0.;ishare=0.;c1=0;mxd=0.;Ecu=0.
    for k in range(int((T+.03)/dt)):
        t=k*dt;wc=0.
        if t<ramp: c=.5*fs/ramp*t*t;wc=fs*t/ramp
        elif t<ramp+Tr: c=.5*fs*ramp+fs*(t-ramp);wc=fs
        elif t<T: r=T-t;c=n-.5*fs/ramp*r*r;wc=fs*r/ramp
        else: c=float(n)
        I=Ib if t<tb else Iset
        if mode==0: q=math.floor(c+1e-9)
        elif mode==1: q=math.floor(c*2+1e-9)/2
        else: q=math.floor(c*16+1e-9)/16
        e=q*math.pi/2+a0
        if mode==2: ta=I*math.sin(e);tbv=I*math.cos(e)
        else:
            sa=math.sin(e);cb=math.cos(e)
            ta=1.41421*I*sa;tbv=1.41421*I*cb   # full: +-I; half: 1.414 I alone
        ra+=(ta-ra)*dt/lpf;rb+=(tbv-rb)*dt/lpf
        if topo==0: ra=ta;rb=tbv
        te=NR*th+a0; sn=math.sin(te);cs=math.cos(te)
        tot=0.;pd=0.;newa=ia;newb=ib
        Vs=V0-drop
        for p in range(2):
            i=ia if p==0 else ib;r=ra if p==0 else rb;b=Km*w*cs if p==0 else -Km*w*sn
            if topo==0:
                s=1. if r>1e-9 else (-1. if r<-1e-9 else 0.)
                x=i*s
                if s==0.: # both off: current returns through diodes
                    s=1. if i>0 else -1.; x=i*s; rr=0.
                    want=-1e9
                    lo=-(Vs+1.4);hi=lo
                elif x<-1e-3: rr=abs(r);lo=Vs;hi=Vs+1.4;lo=hi
                else: rr=abs(r);lo=-.7;hi=Vs
                # voltage wanted to follow rr with time constant lpf
                u=L*(rr-x)/lpf+R*x+b*s
                u=min(max(u,lo),hi)
                nx=x+(u-(R+Rx)*x-b*s)/L*dt
                if (r==0.) and nx<0: nx=0.
                nw=nx*s
                sup=x if (x>=0 and lo!=hi) else -abs(x)
                diss=max(0.,(V0-u)*x) if (x>=0 and lo!=hi) else 1.4*abs(x)
            else:
                u=L*(r-i)/lpf+R*i+b;u=min(max(u,-Vs),Vs)
                nw=i+(u-(R+Rx)*i-b)/L*dt
                sup=abs(i);diss=(V0*abs(i)-u*i)
            if p==0:newa=nw
            else:newb=nw
            tot+=sup;pd+=diss
            if diss>mxd:mxd=diss
            Ecu+=i*i*R*dt
        tq=Km*(ia*cs-ib*sn)-vis*(w-wc*ST)
        ia=newa;ib=newb
        ld=load*(sx if abs(th)<sxst*ST else 1.)
        if w==0. and abs(tq)<=ld:a=0.
        else:
            sg=1. if (w>0 or (w==0 and tq>0)) else -1.
            a=(tq-sg*ld)/J
        nw=w+a*dt
        if w*nw<0:nw=0.
        w=nw;th+=w*dt
        if t<T:
            Es+=V0*tot*dt;Ea+=pd*dt
            if ramp<t<ramp+Tr: ishare+=(abs(ia)+abs(ib))/2;c1+=1
        l=abs(c-th/ST)
        if l>lag:lag=l
    return th/ST,lag,T,Es,Ea,mxd,(ishare/c1 if c1 else 0.)
OZ=.00706155;OZI=1.829e-5
M={"17-15SD":(1.2,2.18e-3,85*OZ,2.1,.70*OZI),"17-15PD":(.3,.39e-3,85*OZ,4.2,.70*OZI),"17-01SD":(2.8,4.1e-3,85*OZ,1.4,.7*OZI),"17-01PD":(.7,1.15e-3,85*OZ,2.8,.70*OZI),
"22-02SD":(1.8,4.8e-3,170*OZ,2.1,1.5*OZI),"22-02PD":(.5,1.2e-3,170*OZ,4.2,1.5*OZI),"31-01SD":(4.5,12.76e-3,270*OZ,1.4,2.6*OZI),"31-01PD":(1.1,3.82e-3,270*OZ,2.8,3.6*OZI)}
def par(m,k=.79,slow=True):
    R,L,H,In,J=M[m];return (R*1.1 if slow else R, L*1.2 if slow else L, H/In/math.sqrt(2)*k, J+1e-5)
def one(m,topo,mode,V,I,Ib,load,sx,n=50,ramp=.02,tb=.025,rpm=250,sxst=2.,k=.79,slow=True,zeta=.05,lpf=6e-5):
    R,L,Km,J=par(m,k,slow)
    return run(topo,mode,rpm*200/60,ramp,n,load,sx,sxst,J,Km,R,L,V,0.,I,Ib,tb,zeta,.2,.3 if topo==0 else .8,lpf,2e-6)
def maxload(*a,sx=1.,n=50,**kw):
    best=0.;x=.02
    while x<1.6:
        ok=True
        for z in (.02,.1):
            th,lag,*_=one(*a,x,sx,n=n,zeta=z,**kw)
            if abs(th-n)>2.1 or lag>2.: ok=False;break
        if not ok:break
        best=x;x+=.02
    return best
