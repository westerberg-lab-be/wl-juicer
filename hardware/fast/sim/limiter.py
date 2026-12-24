"""Limiter with the makers' files. MMBT3904LT1G: onsemi .LIB (2014). IRF4905, IRLZ44N: Infineon .spi (1996). Their files are licensed and are not in this repository: see README.md, "The makers' models". IXTH75N10L2: no maker's file reachable; VDMOS fitted to the sheet, bounded.
Bridge gates from one rail-high driver per leg."""
import subprocess,sys,os,math,time,tempfile
H=tempfile.mkdtemp(prefix='wlx_')           # the circuit files go here, not into the repository
DL=os.environ.get('WLX_SPICE_MODELS','')
if not all(os.path.isfile(os.path.join(DL,f)) for f in('mmbt3904lt1g.lib','irf4905.spi','irlz44n.spi')):
    sys.exit('Set WLX_SPICE_MODELS to a folder with mmbt3904lt1g.lib, irf4905.spi and irlz44n.spi (hardware/fast/README.md).')
DL=os.path.abspath(DL);QM=open(DL+'/mmbt3904lt1g.lib').read()
T='''* limiter 10c
.include "{DL}/irf4905.spi"
.include "{DL}/irlz44n.spi"
.model PASS VDMOS NCHAN VTO={vto} KP={kp} RS=6m RD=9m RG=3 LAMBDA=0.003 CGS={cgs}n CGDMAX={cgd}n CGDMIN=0.3n A=0.4 CJO=2.5n VJ=.7 M=.45 IS=1e-11 RB=5m TT=100n KSUBTHRES=.1
{QM}
.temp {tb}
Vb vbs 0 {V}
Rb vbs vbl 0.06
Lw vbl vb 200n
Cw vb 0 470u
V9 v9 0 {vg}
* one rail-high driver (TC4427A class) per leg, 1k to each gate, 12 V zeners gate-source, optional diode for fast turn-off
Vq1 k1 0 PULSE(0 1 0 1u 1u {{{h}-1u}} {{2*{h}}})
Bq1 q1i 0 V=V(vb)*(1-V(k1))
Bq2 q2i 0 V=V(vb)*V(k1)
Rq1 q1i q1 8
Rq2 q2i q2 8
Rh1 q1 gh1 {rgh}
Rh2 q2 gh2 {rgh}
Rl1 q1 gl1 {rgl}
Rl2 q2 gl2 {rgl}
.model DZ D(BV={bz} IBV=5m IS=1e-14 RS=10)
Dz1 rtn gl1 DZ
Dz2 rtn gl2 DZ
Dz3 gh1 vb DZ
Dz4 gh2 vb DZ
XH1 c1 gh1 vb irf4905
XH2 c2 gh2 vb irf4905
XL1 c1 gl1 rtn irlz44n
XL2 c2 gl2 rtn irlz44n
Rsn c1 sn {rsn}
Csn sn c2 {csn}
Rcp c1 c2 5k
Rc c1 x {R}
Lc x y {L}m IC=0
Be y c2 V={E}*sin(3.14159265*time/{h}+{phi})
Rbal rtn d {rbal}
M1 d g s PASS temp={tf}
Lss s sx {ls}n
Rs sx 0 {rs}
Crt rtn 0 .5n
Rpu v9 gg {rpu}
Rg gg g {rg}
Q1 gg b 0 Qmmbt3904lt1g area={area} temp={tq}
Rnb sx b {rb}
Vinj vi 0 {inj}
Rinj vi b {rinj}
.options method=gear reltol=2e-3 abstol=1e-8 vntol=1e-5 gmin=1e-10 itl4=200 cshunt=1e-12
.tran 1u {{{n}*{h}}} {{({n}-4)*{h}}} 2u uic
.save all @r.xl1.rs[i] @r.xl2.rs[i]
.control
run
let is=v(sx)/{rs}
let ps=(v(d)-v(s))*is
let pl=(v(c1)-v(rtn))*@r.xl1.rs[i]+(v(c2)-v(rtn))*@r.xl2.rs[i]
let vgsl=v(gl1)-v(rtn)
let vgsh=v(vb)-v(gh1)
meas tran iavg AVG i(Lc) from={{({n}-4)*{h}}} to={{({n}-3)*{h}}}
meas tran ipk MAX i(Lc)
meas tran ispk MAX is
meas tran ismin MIN is
meas tran pavg AVG ps
meas tran ppk MAX ps
meas tran isend AVG is from={{({n}-3.15)*{h}}} to={{({n}-3.02)*{h}}}
meas tran pp PP is from={{({n}-3.1)*{h}}} to={{({n}-3.02)*{h}}}
meas tran plav AVG pl
meas tran vgsl MAX vgsl
meas tran vgsh MAX vgsh
meas tran rtnmin MIN v(rtn)
meas tran rtnmax MAX v(rtn)
meas tran vcmax MAX v(c1)
.endc
.end
'''
D=dict(vto=3.6,kp=30,cgs=7.7,cgd=6,area=1,V=14.4,h=2.4e-3,rgh=1e3,rgl=1e3,bz=12,rsn=33,csn='1u',R=.5,L=1.2,E=5.3,phi=.4,rbal=1.,tf=75,tb=75,tq=35,rs=.2,vg=9,rpu=1e3,rg=10,rb=100,inj=0,rinj=1e6,ls=10,n=8)
def sim(n='c',to=120,**k):
    p={**D,**k,'QM':QM,'DL':DL};f=f'{H}/{n}.cir';open(f,'w').write(T.format(**p))
    try:r=subprocess.run(['nice','ngspice','-b',f],capture_output=True,text=True,timeout=to)
    except subprocess.TimeoutExpired:return {'to':1}
    d={}
    for l in r.stdout.splitlines():
        q=l.split()
        if len(q)>2 and q[1]=='=':
            try:d[q[0]]=float(q[2])
            except:pass
    if 'vcmax' not in d:d['err']=(r.stderr or r.stdout)[-700:]
    return d
if __name__=='__main__':
    for ph in (.4,math.pi+.4):
        t=time.time();print(ph,sim(phi=ph),round(time.time()-t,1))
