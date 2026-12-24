"""Loop gain of the limiter, broken in the base lead (Middlebrook voltage injection at the low-ohm sense side), and a disturbed trapezoidal run at 20 ns: Gear hides ringing."""
import subprocess
from limiter import QM,H
T='''* loop
.model PASS VDMOS NCHAN VTO={vto} KP={kp} RS=6m RD=9m RG=3 LAMBDA=0.003 CGS={cgs}n CGDMAX={cgd}n CGDMIN=0.3n A=0.4 CJO=2.5n VJ=.7 M=.45 IS=1e-11 RB=5m KSUBTHRES=.1
{QM}
Vd vd 0 {vds}
Lc vd dd {lc}
Rbal dd d 1
M1 d g s PASS temp=75
Lss s sx {ls}n
Rs sx 0 .2
V9 v9 0 9
Rpu v9 gg 1k
Rg gg g1 {rg}
Lg g1 g 20n
Q1 gg b 0 Qmmbt3904lt1g temp={tq}
Rnb sy b {rb}
Vt sy sx DC 0 AC 1
Idis 0 sx PWL(0 0 200u 0 200.05u .3)
.options {meth} reltol=1e-4 gmin=1e-10
.control
op
ac dec 60 1k 100meg
let lg=-v(sx)/v(sy)
let m=db(lg)
let p=180/pi*cph(lg)
meas ac fc WHEN m=0 CROSS=LAST
meas ac dc0 FIND m AT=1k
meas ac pc FIND p WHEN m=0 CROSS=LAST
tran 20n 600u 0 20n
meas tran i0 AVG v(sx) from=150u to=190u
meas tran mx MAX v(sx) from=200u to=600u
meas tran mn MIN v(sx) from=200u to=600u
meas tran pp1 PP v(sx) from=230u to=250u
meas tran ppe PP v(sx) from=500u to=600u
.endc
.end
'''
B=dict(vto=3.6,kp=30,cgs=7.7,cgd=6,vds=6,lc='1n',ls=10,rg=10,rb=100,tq=35,meth='method=trap')
def run(n,**k):
    open(H+'/ac.cir','w').write(T.format(**{**B,**k,'QM':QM}))
    r=subprocess.run(['nice','ngspice','-b',H+'/ac.cir'],capture_output=True,text=True,timeout=200);d={}
    for l in r.stdout.splitlines():
        q=l.replace('=',' = ').split()
        if len(q)>2 and q[1]=='=' and q[0] in('fc','dc0','pc','i0','mx','mn','pp1','ppe'):
            try:d[q[0]]=float(q[2])
            except:pass
    g=lambda x:d.get(x,float('nan'))
    print(f"{n:32s} DC loop {g('dc0'):.1f} dB  crossover {g('fc')/1e3:.0f} kHz  phase there {g('pc'):.0f} deg | I {g('i0')/.2:.2f} A, disturbed {g('mn')/.2:.2f}..{g('mx')/.2:.2f}, ripple 30 us later {g('pp1')/.2*1e3:.1f} mA, at the end {g('ppe')/.2*1e3:.1f} mA",flush=True)
if __name__=='__main__':
    run('base, 6 V across');run('2 V across',vds=2);run('12 V across',vds=12)
    run('coil in series',lc='1.2m',vds=6)
    run('caps x0.4',cgs=3,cgd=2.4);run('caps x2',cgs=15.4,cgd=12);run('gain x2',kp=60);run('gain x0.4',kp=12)
    run('source lead 40 nH',ls=40);run('source lead 100 nH',ls=100);run('no gate resistor',rg=.1);run('base 1k',rb=1000)
    run('5 C',tq=5);run('60 C',tq=60)
    run('worst mix: gain x2, 40 nH, 12 V, caps x0.4',kp=60,ls=40,vds=12,cgs=3,cgd=2.4)
