"""The limiter in the corners of the specification's section 3.4, with 33 ohm + 1 uF across the coil. The first two lines are the table; the rest are the variations. Add "all" for those."""
from limiter import sim
import math,sys,json
C=[(16.8,.96,.45,3.6),(16.8,.96,.45,4.4),(16.8,1.44,.55,2.5),(14.4,1.2,.5,3.6),(12,1.44,.6,4.4),(12,.96,.45,2.5),(10.5,1.44,.6,3.6)]
LV=dict(start={},run=dict(inj=5,rinj=2150))
def cor(name,lvl,cs=C,phs=((-1.2,5.3),(-.6,5.3),(.4,5.3),(0,0)),tqs=(5,60),ars=(1,),**kk):
    r=[];bad=[]
    for V,L,R,vto in cs:
        for ph,E in phs:
            for tq in tqs:
                for ar in ars:
                    a={**dict(V=V,L=L,R=R,vto=vto,phi=ph,E=E,tq=tq,area=ar),**LV[lvl],**kk};d=sim('sw',**a)
                    if 'vcmax' not in d:bad.append((V,ph,tq,ar,str(d)[-120:]));continue
                    d['V']=V;r.append(d)
    f=lambda k,g:g(x[k] for x in r)
    hi=[x['iavg'] for x in r if x['V']>=14.4]
    print(f"{lvl:5s} {name:26s} n{len(r)} mean {f('iavg',min):.2f}-{f('iavg',max):.2f} hi {min(hi or [0]):.2f}+ end {f('isend',min):.2f}-{f('isend',max):.2f} coil {f('ipk',max):.1f} sense {f('ispk',max):.1f}/{f('ismin',min):.1f} P {f('pavg',max):.0f}/{f('ppk',max):.0f} Plow {f('plav',max):.1f} pp {f('pp',max):.3f} vgsl {f('vgsl',max):.1f} vgsh {f('vgsh',max):.1f} rtn {f('rtnmin',min):.1f}..{f('rtnmax',max):.1f} bad {len(bad)} {bad[:1]}",flush=True)
if __name__=='__main__':
    for l in ('start','run'):cor('base',l)
    if 'all' not in sys.argv:sys.exit()
    S=[C[1],C[2],C[6]]
    cor('spread +-28 mV','start',S,ars=(1/3,3));cor('spread +-28 mV','run',S,ars=(1/3,3))
    cor('braking phases','start',C[:4],phs=((math.pi-.6,5.3),(math.pi+.4,5.3)))
    cor('slow start step 10 ms','start',S,phs=((.4,1.3),(0,0)),h=10e-3)
    cor('no snubber','start',S,rsn=1e6,csn='1p')
    cor('pass caps x0.4','start',S,cgs=3,cgd=2.4,phs=((.4,5.3),(0,0)));cor('pass caps x2','start',S,cgs=15.4,cgd=12,phs=((.4,5.3),(0,0)))
    cor('pass gain x0.4','start',S,kp=12,phs=((.4,5.3),(0,0)));cor('pass gain x2','start',S,kp=60,phs=((.4,5.3),(0,0)))
    cor('source lead 40 nH','start',S,ls=40,phs=((.4,5.3),(0,0)))
    cor('no series R','start',S,rbal=.001,phs=((.4,5.3),(0,0)))
    cor('gate rail 7.5','start',S,vg=7.5,phs=((.4,5.3),(0,0)))
    cor('gates 220 ohm','start',S,rgh=220,rgl=220,phs=((.4,5.3),(0,0)))
    cor('all cold 5C','start',S,tb=5,tf=5,tqs=(5,),phs=((.4,5.3),(0,0)))
