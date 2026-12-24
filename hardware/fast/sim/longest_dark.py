"""Longest healthy dark (safety net: accept 49.0 steps 10 ms after the last step), 3 to 153 doses, 200 rpm. Uses fsm.py."""
import numpy as np
from fsm import go,dl
for rpm,nr in((250,16),(200,14)):
    m={}
    for V in(12.,16.8):
        for ld in(.05,.18):
            for name,cmd in(("single",[0]),("run",np.arange(nr+4)*(.0603 if rpm==250 else .0753))):
                for tag,cth in(("normal +1 step lag",1.0-.5),("last step issued",40.)):
                    r,d,*o=go(cmd,rpm=rpm,nrest=nr,V=V,load=ld,sx=2.,cth=cth);k,_=dl(r,d)
                    if name=="single": v=k[0]
                    else: v=k[nr]
                    m[(name,tag)]=max(m.get((name,tag),0),v)
    print(rpm,{k:round(float(v),1) for k,v in m.items()},"-> with net: single",round(m[("single","last step issued")]+10,1),"after rest",round(m[("run","last step issued")]+10,1))
for n in(3,14,15,137,153):
    r,d,*o=go([.0605*i for i in range(n)],qmax=15,load=.18,sx=2.);print(n,"doses",round(float(r[-1]),3),"s; 70 ms spacing",round(float(go([.0708*i for i in range(n)],load=.18,sx=2.)[0][-1]),3))
