"""Junctions with the limiter, 1 ohm, 16.8 V, 45 C inside. Zjc .31, pad 1.0 (assumed), plate 270 J/K, box 1.3 W/K; TO-220 bridge low FET 1.0 + pad 1.5."""
def T(P,Ptot,t,Rj,Rp,reps=1,pause=0):
    tc=tp=0;m=0;dt=5e-3
    for _ in range(reps):
        for p,q,d in ((P,Ptot,t),(0,0,pause)):
            for _ in range(int(d/dt)):
                f=(tc-tp)/Rp;tc+=(p-f)/4*dt;tp+=(f+q-p-1.3*tp)/270*dt;m=max(m,tc+p*Rj)
    return round(45+m),round(45+tp)
for n,P,Q,t,k in (("1 mL",26,75,.87,{}),("PRIME 14.4 s",26,75,14.4,{}),("two 10 mL",26,75,19.7,{}),("20 PRIMEs, 10 s apart",26,75,14.4,dict(reps=20,pause=10)),("standing 3.74 A 20 s",39,102,20,{}),("standing 2.76 A 20 s",32,84,20,{}),("standing 3.74 A 2.2 s",39,102,2.2,{})):
    print(n,"pass",T(P,Q,t,.31,1.,**k),"bridge low FET 3 W: ",T(3,Q,t,1.,1.5,**k))
