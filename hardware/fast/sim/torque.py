"""Torque with the limiter's weak corner: currents 2.2 run / 3.0 start (hot NPN), 3.5/2.5 nominal; 1 ohm; motor constant x.79 and x.71."""
from fsm import *
from drive import M,par
def ml(V,Ir,Is,sx,p,rpm=250,ramp=.02,n=1,sxs=10):
    b=0.
    for ld in np.arange(.06,.8,.02):
        for z in (.02,.1):
            r,d,ref,qm,lag,el,s=go([0]*n,V=V,Ir=Ir,Is=Is,sx=sx,load=ld,z=z,p=p,rpm=rpm,ramp=ramp,T=.5+n*.09)
            if lag>2 or len(r)<n:return b
        b=ld
    return b
for k in (.79,.71):
    p=par("22-02PD",k)
    for V in (10.5,12.,14.4,16.8):
        print(f"K x{k} V {V}:",*[f"{nm} x1 {ml(V,a,b,1.,p,n=14):.2f} x2 {ml(V,a,b,2.,p):.2f} |" for nm,a,b in (("3.5/2.5",2.5,3.5),("weak 3.0/2.2",2.2,3.0),("4.2/2.5",2.5,4.2))],flush=True)
p=par("22-02PD",.71)
print("K .71, 12 V, weak currents, 200 rpm:",ml(12.,2.2,3.,1.,p,rpm=200,n=6),ml(12.,2.2,3.,2.,p,rpm=200)," ramp 30:",ml(12.,2.2,3.,1.,p,ramp=.03,n=6),ml(12.,2.2,3.,2.,p,ramp=.03))
