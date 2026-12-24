"""The limiter with the chosen damping, 33 ohm + 2.2 uF, and its standing current against temperature (section 3.4)."""
from limiter import sim
from limiter_corners import cor,C
S=[C[0],C[1],C[2],C[4],C[6]]
cor('33+2.2u','start',S,csn='2.2u');cor('33+2.2u','run',S,csn='2.2u')
print('standing: motor still, E=0, long step')
for t in(5,25,45,60):
    o=[]
    for l in(dict(),dict(inj=5,rinj=2150)):
        for ar in(3,1,1/3):
            d=sim('st2',E=0,phi=0,h=10e-3,tq=t,area=ar,**l);o.append(round(d.get('isend',-1),2))
    print(t,o,flush=True)
