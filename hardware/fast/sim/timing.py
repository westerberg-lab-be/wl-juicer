"""Section 6 of the specification: dark and light times, the longest motor-on time, and the chair rig's pacing. Uses fsm.py."""
from fsm import *
def table(rpm=250,ramp=.02,rest=.05,nrest=16,show=True):
    acc={}
    def add(k,x): a=acc.setdefault(k,[1e9,-1e9]);a[0]=min(a[0],float(np.min(x)));a[1]=max(a[1],float(np.max(x)))
    per=50/(rpm*200/60);bad=0
    for V,ld,z in ((12.,.18,.02),(12.,.05,.1),(16.8,.05,.02),(16.8,.18,.1)):
        for cth in (.15,.5,.85):
            kw=dict(V=V,load=ld,sx=2.,z=z,cth=cth,rpm=rpm,ramp=ramp,rest=rest,nrest=nrest)
            r,d,*o=go([0],**kw)
            if len(r)<1: bad+=1;continue
            add("single",dl(r,d)[0]);add("pulse->rise",r*1e3)
            r,d,*o=go([0]*6,**kw);k,l=dl(r,d);add("first",k[0]);add("middle",k[1:-1]);add("last",k[-1])
            r,d,*o=go(np.arange(36)*(per+.0003),**kw,T=5.);k,l=dl(r,d);
            if len(k)>nrest: add("after rest",k[nrest])
            for x in np.arange(per-.004,per+.075,.0015):
                r,d,*o=go([0,x],**kw)
                if len(r)<2 or o[2]>2: bad+=1;continue
                k,l=dl(r,d);add("2nd, late command",k[1]);add("2nd after light>30" if l[0]>30 else "2nd after light 22.5-30",k[1])
    if show:
        print("rpm",rpm,"ramp",ramp,"rest",rest,"bad",bad)
        for k,v in acc.items(): print(f"   {k:28s} {v[0]:.1f} .. {v[1]:.1f}",flush=True)
table()
def timer(rpm,nrest,ramp=.02):
    w=0;q=0
    for S in np.concatenate([np.arange(.06,.2,.003),np.arange(.2,.4,.02)]):
        r,d,ref,qm,lag,el,s=go(np.arange(36)*S,rpm=rpm,nrest=nrest,ramp=ramp,T=36*max(S,3/rpm*5+.05)+2);w=max(w,el)
    return round(w,2)
for rpm,ns in ((250,(16,)),(200,(16,14,13)),(150,(10,)),(300,(16,))):
    for n in ns: print("longest motor-on time: rpm",rpm,"rest after",n,":",timer(rpm,n),"s (cut-off least 2.09)",flush=True)
print("chair rig, 50 ms rest, pump clock 0.1 % slow")
for S in (62.5,70.8):
    r,d,ref,qm,*o=go(np.arange(255)*S/1e3*.999,V=14.4,T=255*S/1e3+3);k,l=dl(r,d);print(S,"most unconfirmed",qm,"refused",ref,"dark %.0f-%.0f light %.1f-%.1f"%(k.min(),k.max(),l.min(),l.max()),flush=True)
