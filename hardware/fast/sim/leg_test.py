"""N1/N2/N4/N5: run goes off with the legs apart for 5 ms, then both legs high. Makers' models where I have them (as limiter.py). Healthy / shorted pass transistor, 10.5 and 16.8 V. Plus 9 V rising before 5 V, and driver inputs into an unpowered driver."""
import subprocess
from limiter import QM,DL,H
T='''* legs
.include "{DL}/irf4905.spi"
.include "{DL}/irlz44n.spi"
.model PASS VDMOS NCHAN VTO={vto} KP=30 RS=6m RD=9m RG=3 LAMBDA=0.003 CGS=7.7n CGDMAX=6n CGDMIN=0.3n A=0.4 CJO=2.5n VJ=.7 M=.45 IS=1e-11 RB=5m TT=100n KSUBTHRES=.1
.model HOLD NMOS(LEVEL=1 VTO={vh} KP=.2 RD=1 RS=1 CGSO=0 CGDO=0)
.model BAT D(IS=2e-7 N=1.04 RS=2 BV=30 CJO=10p)
.model DI D(IS=1e-14 RS=20)
.model DZ D(BV=12 IBV=5m IS=1e-14 RS=10)
.model DZ18 D(BV=18 IBV=5m IS=1e-14 RS=10)
{QM}
.temp 50
Vb vbs 0 {V}
Rsw vbs vr {rsw}
Rsh vr vb 5m
Cw vb 0 470u IC={vb0}
Rbl vb 0 1k
Rdv vb vd 47
Cdv vd 0 1u IC={vb0}
Dzd 0 vd DZ18
Iq vd 0 {iq}
V9 v9 0 PWL(0 {v90} 200u 9)
* FPGA legs: a,b opposite until 5 ms after run off, then both high
Va a 0 PWL({pa})
Vbb bb 0 PWL({pb})
Ra a ai 10k
Rbn bb bi 10k
Ca ai 0 15p
Cbn bi 0 15p
Da ai vd DI
Dbn bi vd DI
Bq1 q1i 0 V=V(vd)*(0.5+0.5*tanh(20*(V(ai)-1.6)))
Bq2 q2i 0 V=V(vd)*(0.5+0.5*tanh(20*(V(bi)-1.6)))
Rq1 q1i q1 8
Rq2 q2i q2 8
Rh1 q1 gh1 1k
Rh2 q2 gh2 1k
Rl1 q1 gl1 1k
Rl2 q2 gl2 1k
Dz1 rtn gl1 DZ
Dz2 rtn gl2 DZ
Dz3 gh1 vb DZ
Dz4 gh2 vb DZ
XH1 c1 gh1 vb irf4905
XH2 c2 gh2 vb irf4905
XL1 c1 gl1 rtn irlz44n
XL2 c2 gl2 rtn irlz44n
Rsn c1 sn 33
Csn sn c2 2.2u
Rcp c1 c2 5k
Rc c1 x .5
Lc x y 1.2m IC=0
Vm y c2 0
Rbal rtn d 1
M1 d g s PASS temp=60
Rshort d s {rsho}
Lss s sx 10n
Rs sx 0 .2
Rpu v9 gg 1k
Rg gg g 10
Q1 gg b 0 Qmmbt3904lt1g temp=40
Rnb sx b 100
* hold transistor from 9 V, pulled down by run and permit
Mh gg h 0 0 HOLD
Rhp v9 h 10k
Chh h 0 60p
Srun h 0 run 0 SW
.model SW SW(VT=1.5 VH=.1 RON=5 ROFF=100Meg)
Vrun run 0 PWL({prun})
* sense chain
Rs1 sx am 1k
Dcl 0 am BAT
Cam am 0 8p
.options method=trap reltol=2e-3 abstol=1e-8 vntol=1e-5 gmin=1e-10 itl4=300 cshunt=1e-12
.tran 5u {tend} 0 5u uic
.control
run
{meas}
.endc
.end
'''
def go(meas,**k):
    d=dict(vto=3.6,vh=1.2,V=14.4,rsw=.02,vb0=None,iq='9m',v90=9,rsho='1e9',tend='34m',pa='0 0',pb='0 3.3',prun='0 0',QM=QM,DL=DL,meas=meas);d.update(k)
    if d['vb0'] is None:d['vb0']=d['V']
    f=H+'/legs.cir';open(f,'w').write(T.format(**d));r=subprocess.run(['nice','ngspice','-b',f],capture_output=True,text=True,timeout=300);o={}
    for l in r.stdout.splitlines():
        q=l.split()
        if len(q)>2 and q[1]=='=':
            try:o[q[0]]=float(q[2])
            except:pass
    return o or r.stderr[-600:]+r.stdout[-600:]
if __name__=='__main__':
    m='''let is=v(sx)/.2
let ir=(v(vr)-v(vb))/5m
let ic=i(vm)
meas tran on AVG is from=15m to=19.9m
meas tran s45 AVG is from=24m to=25m
meas tran s45mx MAX is from=24m to=25m
meas tran r45 AVG ir from=24m to=25m
meas tran s2 AVG is from=29m to=30m
meas tran r2 AVG ir from=29m to=30m
meas tran ic2 AVG ic from=29m to=30m
meas tran amn MIN v(am)
meas tran sxn MIN v(sx)
let vl=v(gl1)-v(rtn)
let vh1=v(vb)-v(gh2)
meas tran vlx MAX vl
meas tran vhx MAX vh1'''
    seq=dict(prun='0 0 1m 0 1.001m 3.3 20m 3.3 20.001m 0',pa='0 0 25m 0 25.0001m 3.3',pb='0 3.3')
    for V in(10.5,14.4,16.8):
        for n,rs in(('healthy','1e9'),('shorted','.02')):
            print(V,n,'legs apart 5 ms',go(m,V=V,rsho=rs,**seq),flush=True)
        print(V,'shorted','both high at once',go(m,V=V,rsho='.02',**{**seq,'pa':'0 0 20m 0 20.0001m 3.3'}),flush=True)
    m2='meas tran gmax MAX v(g) from=30u\nmeas tran ismax MAX v(sx) from=30u\nmeas tran h9 FIND v(h) AT=1m'
    for vto,vh in((2.5,1.5),(2.5,2.5),(3.6,1.2)):print('9 V rises first, pass threshold',vto,'hold threshold',vh,go(m2,v90=0,vto=vto,vh=vh,tend='2m',V=16.8,pa='0 3.3'),flush=True)
    m3='meas tran rail FIND v(vb) AT=4.9\nmeas tran inp FIND v(ai) AT=4.9\nmeas tran ia MAX i(va)\nmeas tran ib MIN i(va)'
    print('switch open, legs high, rail from 0',go(m3,rsw=1e9,vb0=0,V=14.4,pa='0 3.3',iq='0',tend='5').__str__().replace('nan',''),flush=True)
