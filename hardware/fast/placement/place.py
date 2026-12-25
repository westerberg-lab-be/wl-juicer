"""Placement trial. Real KiCad 10 footprints, real courtyards, on the 175 x 138 board with its notch. Run with KiCad's own python.
Regions are filled shelf by shelf; every courtyard keeps `gap` to the next. Then every pair, the edge, the holes, the notch, the port keep-outs and the heights are checked."""
import pcbnew,sys,math,json,os,tempfile
from pcbnew import FromMM as F,VECTOR2I as V
FP='/Applications/KiCad/KiCad.app/Contents/SharedSupport/footprints/';WL=os.path.join(os.path.dirname(os.path.abspath(__file__)),'../../lib/wl-juicer.pretty');WF=os.path.join(os.path.dirname(os.path.abspath(__file__)),'../kicad/wl-fast.pretty')
S='Package_SO/SOIC-8_3.9x4.9mm_P1.27mm';S14='Package_SO/SOIC-14_3.9x8.7mm_P1.27mm';S23='Package_TO_SOT_SMD/SOT-23';S235=S23+'-5';S236='WF/TSOT-23-6_ADI-S6';R='Resistor_SMD/R_0805_2012Metric';C='Capacitor_SMD/C_0805_2012Metric';C6='Capacitor_SMD/C_0603_1608Metric';C10='Capacitor_SMD/C_1210_3225Metric';R25='Resistor_SMD/R_2512_6332Metric';Z='Diode_SMD/D_SOD-123';SMC='Diode_SMD/D_SMC';WSL='WF/R_4527_WSR';T2='WF/TO-220-3_Vertical_Drill1.3mm';T263='WF/TO-263-2_Vishay_73397'
MS='WF/HVSSOP-8-1EP_3x3mm_P0.65mm_EP1.57x1.89mm_Pad0.45mm';TP='TestPoint/TestPoint_Keystone_5000-5004_Miniature';H=lambda n:f'Connector_PinHeader_2.54mm/PinHeader_1x{n:02d}_P2.54mm_Vertical';XH=lambda n:f'Connector_JST/JST_XH_B{n}B-XH-A_1x{n:02d}_P2.50mm_Vertical';LED='WF/LED_0805_LiteOn_Pad1.2mm'
def drive(k):return [(T2,2,18.5),(S,1,1.8,'gate driver TC4427A'),(R25,1,.8,'damping 33R'),(C10,3,2.7),('Resistor_SMD/R_1210_3225Metric',2,.8,'gate resistors, 0.5 W'),(S235,1,1.5,'current amplifier'),(S235,1,1.5,'op-amp, unfitted'),(S23,7,1.2),(Z,6,1.4),(R,24,.7),(C,9,1.4),(TP,5,5)]
G={
'sense A':([(WSL,2,2.5,'sense')],[(26,14.5,56,24)]),
'sense B':([(WSL,2,2.5,'sense')],[(90,14.5,120,24)]),
'series resistors':([('WF/TerminalBlock_OnShore_OSTTC022162_1x02_P5.08mm',2,14,'series resistor')],[(2,38,38,51)]),
'phase fuses':([('WF/Fuseholder_Keystone_3557-2_Drill1.7mm',2,20,'phase fuse'),(H(2),4,9,'current loop, bypass link')],[(30,50,72,72)]),
'drive A':(drive('A'),[(9,14.5,72,37.5),(40,38,72,50)]),
'drive B':(drive('B'),[(74,14.5,134,49)]),
'power':([('Capacitor_THT/CP_Radial_D16.0mm_P7.50mm',1,27,'2200 uF'),('Capacitor_THT/CP_Radial_D10.0mm_P5.00mm',1,20,'470 uF'),('Package_TO_SOT_SMD/TO-263-5_TabPin6',1,4.7,'5 V regulator'),(T263,4,4.7,'2 battery switches, main switch, supply switch'),('WF/TerminalBlock_OnShore_OSTTC022162_1x02_P5.08mm',2,14,'packs'),('WL/MSOP-8_3x3mm_P0.65mm_ADI-MS8',2,1.1,'LTC4414'),(MS,1,1.1,'9 V regulator'),('WF/SOT-223-6_TI-DCQ_Pad0.65mm',2,1.8,'3.3 V, one for each chip'),(SMC,2,2.6),('WF/R_2512_WSL_5-6.9mOhm',1,.8,'rail shunt'),(R25,1,.8,'bleeder'),(Z,1,1.4,'gate of the main switch'),(S235,1,1.5,'rail amplifier'),(S23,3,1.2),(C10,8,2.7),(R,24,.7),(C,16,1.4),(TP,5,5)],[(136,14.5,173,78),(108,51,134,79),(74,96.3,107.4,108),(2,72,28,89)]),
'both must agree':([(S14,1,1.8,'AND gates'),(S23,1,1.2,'gate of the supply switch'),(R,10,.7),(C6,1,.9),(TP,4,5)],[(2,51,28,71)]),
'FPGA':([('Package_QFP/TQFP-100_14x14mm_P0.5mm',1,1.6,'FPGA'),('Oscillator/Oscillator_SMD_ECS_2520MV-xxx-xx-4Pin_2.5x2.0mm',1,1),('Package_SO/SSOP-20_5.3x7.2mm_P0.65mm',1,2,'buffer 5 V to 3.3 V'),(H(8),1,9,'programming'),(C6,16,.9),(C,6,1.4),(R,30,.7),(S23,2,1.2),(TP,7,5)],[(74,51,106,96),(108,80,140,96)]),
'microcontroller':([('Oscillator/Oscillator_SMD_ECS_2520MV-xxx-xx-4Pin_2.5x2.0mm',1,1,'its own clock'),('Package_QFP/LQFP-64_10x10mm_P0.5mm',1,1.6,'microcontroller'),(S,1,1.8,'FRAM'),('Package_SO/SSOP-20_5.3x7.2mm_P0.65mm',1,2,'buffer 5 V to 3.3 V'),(S14,1,1.8,'encoder filter'),(H(5),1,9,'debug'),(C6,9,.9),(C,8,1.4),(R,26,.7),(S23,1,1.2),(TP,5,5)],[(142,80,173,107.5),(108,98,140,107),(30,51,72,89)]),
'sound':([(S235,1,1.5,'op-amp TLV9001'),(S23,2,1.2),('Resistor_SMD/R_1210_3225Metric',1,.8),(R,6,.7),(C,2,1.4)],[(108,115.5,173,127.5)]),
'panel':([('WF/JST_XH_B4B-XH-A_1x04_Drill1.0mm',2,10,'buttons'),('WF/JST_XH_B3B-XH-A_1x03_Drill1.0mm',1,10,'PURGE that stays in'),('WF/Encoder_5W_Keyed_Drill0.8mm',1,7,'encoder'),('WF/JST_XH_B2B-XH-A_1x02_Drill1.05mm',1,7,'float'),('WF/JST_PHD_B8B-PHDSS_2x04_Drill0.8mm',1,9,'temperature sensor'),('WF/JST_VH_B4P-VH_1x04_Drill1.75mm',1,10,'motor'),(S23,11,1.2,'ESD, line transistors'),(S235,1,1.5,'limiter of the encoder supply'),(R,18,.7),(C,7,1.4)],[(2,90,72,122)]),
'fiber':([(H(2),1,9,'link of the fourth receiver'),(R25,2,.8,'transmitters, 43 ohm'),(R,6,.7),(C,6,1.4),(S23,4,1.2),(TP,4,5)],[(74,108.5,173,114.5),(77,115,104,137)]),
}
def load(n):
    l,f=n.split('/');b=pcbnew.FootprintLoad(WL if l=='WL' else {'WF':WF}.get(l,FP+l+'.pretty'),f)
    if b is None:raise SystemExit('missing '+n)
    return b
def court(fp):
    p=fp.GetCourtyard(pcbnew.F_CrtYd)
    if p.OutlineCount()==0:p=fp.GetCourtyard(pcbnew.B_CrtYd)
    bb=p.BBox() if p.OutlineCount() else fp.GetBoundingBox(False)
    return [x/1e6 for x in (bb.GetLeft(),bb.GetTop(),bb.GetRight(),bb.GetBottom())]
HOT=3.   # mm between a sense resistor and a high-side bridge transistor or the damping resistor (review 11)
def main(gap=.5,row=1.0,out='trial.kicad_pcb'):
    bd=pcbnew.BOARD();n=0;pl=[];miss=[];A={}
    P=[(0,0),(175,0),(175,138),(75.5,138),(75.5,130),(60.5,130),(60.5,138),(0,138)]
    for i in range(8):
        s=pcbnew.PCB_SHAPE(bd);s.SetShape(pcbnew.SHAPE_T_SEGMENT);s.SetStart(V(F(P[i][0]),F(P[i][1])));s.SetEnd(V(F(P[(i+1)%8][0]),F(P[(i+1)%8][1])));s.SetLayer(pcbnew.Edge_Cuts);bd.Add(s)
    def put(fpn,x,y,rot,h,g,note=''):   # x,y = centre of the courtyard
        nonlocal n
        fp=load(fpn);n+=1;fp.SetReference(f'X{n}');fp.SetValue((note or fpn.split('/')[1])[:30]);bd.Add(fp);fp.SetPosition(V(0,0));fp.SetOrientationDegrees(rot);c=court(fp)
        fp.SetPosition(V(F(x-(c[0]+c[2])/2),F(y-(c[1]+c[3])/2)));c=court(fp);pl.append((g,fpn,c,h,note,len(fp.Pads())));return c
    # fixed by the mechanics (board zero = box X 52, Y 100.6)
    for x in(38,162):put('WF/TO-247-3_Vertical_Drill1.8mm',x,4.2,0,45,'bracket','pass transistor')
    for x in(63.35,83.35,117.35,137.35):put(T2,x,3.6,0,40,'bracket','low-side bridge')
    import subprocess
    W=pcbnew
    for x,t in((90.05,'fourth, from Xcon'),(112.05,'status'),(134.05,'witness'),(156.05,'reward')):
        fp=pcbnew.FootprintLoad(FP+'OptoDevice.pretty','Broadcom_HFBR-x41xTZ_ST_Thread') if False else None
        fp=load(HF);n+=1;fp.SetReference(f'X{n}');fp.SetValue(t);bd.Add(fp);fp.SetOrientationDegrees(270);fp.SetPosition(V(F(x),F(132.7)));pl.append(('port',HF,court(fp),13,t,len(fp.Pads())))
    for x,y in((5,12),(170,12.5),(5,133),(170,133.2),(54,133),(106,49.5-.2)):put('MountingHole/MountingHole_3.2mm_M3',x,y,0,3,'hole','M3')
    put('WF/JST_XH_B3B-XH-A_1x03_Drill1.0mm',122,123.8,0,10,'panel','power button')   # by itself, below its button: its wire on another button's wire keeps the box on (ports.md)
    put('WF/JST_XH_B5B-XH-A_1x05_Drill1.0mm',168.8,117,90,7,'sound','knob and sounder')   # far from the buttons' plugs
    fixed=[p[2] for p in pl]
    for g,(items,regs) in G.items():
        L=[];fixed=[p[2] for p in pl]
        warm=[p[2] for p in pl if p[4]=='sense'];hot=lambda f,m:f==T2 or 'damping' in m
        near=lambda a,f,m:hot(f,m) and [(r[0]-HOT+gap,r[1]-HOT+gap,r[2]+HOT-gap,r[3]+HOT-gap) for r in warm] or []
        for it in items:
            fpn,k,h=it[:3];note=it[3] if len(it)>3 else ''
            c=court(load(fpn));w,t=c[2]-c[0],c[3]-c[1]
            for _ in range(k):L.append((fpn,w,t,h,note))
        A[g]=sum((w+.5)*(t+.5) for _,w,t,_,_ in L)
        L=[((f,w,t,h,m,0) if t<=w or t>1e9 else (f,t,w,h,m,90)) for f,w,t,h,m in L];L.sort(key=lambda q:-q[2])
        L=[q for q in L]
        for x0,y0,x1,y1 in regs:
            y=y0
            while L and y<y1:
                x=x0;hh=0;took=False;i=0
                while i<len(L):
                    f,w,t,h,m,ro=L[i]
                    if hh and t>hh or y+t>y1: i+=1;continue
                    xx=x
                    while xx+w<=x1:
                        q=[r for r in fixed+near(0,f,m) if xx<r[2]+gap and r[0]-gap<xx+w and y<r[3]+gap and r[1]-gap<y+t]
                        if not q:break
                        xx=max(r[2] for r in q)+gap+.01
                    if xx+w>x1:i+=1;continue
                    # stack small parts under each other inside the shelf
                    c=put(f,xx+w/2,y+t/2,ro,h,g,m);took=True;hh=hh or t;L.pop(i);yy=y+t+gap
                    while hh and True:
                        j=next((j for j,q in enumerate(L) if q[1]<=w+.01 and yy+q[2]<=y+hh+.01),None)
                        if j is None:break
                        f2,w2,t2,h2,m2,r2=L.pop(j);c2=(xx,yy,xx+w2,yy+t2)
                        if any(c2[0]<r[2]+gap and r[0]-gap<c2[2] and c2[1]<r[3]+gap and r[1]-gap<c2[3] for r in fixed+near(0,f2,m2)):L.append((f2,w2,t2,h2,m2,r2));break
                        put(f2,xx+w2/2,yy+t2/2,r2,h2,g,m2);yy+=t2+gap
                    x=xx+w+gap
                if not took:break
                y+=hh+row
            left=y1-y
        if L:miss.append((g,len(L),round(sum(q[1]*q[2] for q in L)),[q[0].split('/')[1][:22] for q in L[:5]]))
    # checks
    bad=[]
    for i,(g,f,c,h,m,_) in enumerate(pl):
        if g!='port' and (c[0]<0 or c[1]<(-9 if g=='bracket' else 0) or c[2]>175 or c[3]>138):bad.append(('edge',g,f,[round(v,1) for v in c]))
        if c[2]>60 and c[0]<76 and c[3]>129.5:bad.append(('notch',g,f))
        if c[3]>109.4-0 and h>35:bad.append(('height under buttons',f))
        for (g2,f2,c2,h2,m2,_) in pl[i+1:]:
            if c[0]<c2[2]-.001 and c2[0]<c[2]-.001 and c[1]<c2[3]-.001 and c2[1]<c[3]-.001:bad.append(('overlap',g,f[-25:],g2,f2[-25:]))
    # sense resistors: no plastic within 10 mm, and 7 cm2 of one outer layer for each, not shared, within 25 mm, clear of through-hole parts
    sense=[c for _,_,c,_,m,_ in pl if m=='sense'];thru=[(f,c) for _,f,c,_,_,_ in pl if any(k in f for k in('THT','TO-2','Fuse','Pin','Terminal','JST','HFBR','Hole','Keystone','Encoder')) and 'TO-263' not in f]
    away=lambda a,b:max(a[0]-b[2],b[0]-a[2],a[1]-b[3],b[1]-a[3])
    for f,c in thru:
        if any(k in f for k in('Fuse','PinH','Terminal','JST','CP_','HFBR')) and min(away(c,q) for q in sense)<10:bad.append(('plastic near a sense resistor',f))
    for _,f,c,_,m,_ in pl:
        if f==T2 and c[1]>10 or 'damping' in m:
            if min(away(c,q) for q in sense)<HOT-.01:bad.append(('hot part near a sense resistor',f,[round(v,1) for v in c]))
    print('nearest hot part to a sense resistor, mm:',round(min(away(c,q) for _,f,c,_,m,_ in pl if f==T2 or 'damping' in m for q in sense),1))
    talk=[c for g,f,c,_,_,_ in pl if g=='sound' and 'JST' in f];push=[c for g,f,c,_,m,_ in pl if g=='panel' and any(k in m for k in('buttons','PURGE'))]
    d=min(max(away(a,b),0) for a in talk for b in push);print('speaker plug to the nearest button plug, mm:',round(d,1))
    if d<80:bad.append(('speaker plug near a button plug',d))
    power=[c for _,_,c,_,m,_ in pl if m=='power button'];rest=push+[c for g,_,c,_,m,_ in pl if m=='float'];d=min([max(away(a,b),0) for a in power for b in rest] or [0]);print('power button plug to the nearest plug of a button or the float, mm:',round(d,1))
    if d<40:bad.append(('power button plug near a button plug',d))
    own=[0]*len(sense);mid=[((c[0]+c[2])/2,(c[1]+c[3])/2) for c in sense]
    for i in range(175):
        for j in range(138):
            p=(i+.5,j+.5);q=[math.dist(p,m) for m in mid];k=q.index(min(q))
            if q[k]<=25 and not any(c[0]<p[0]<c[2] and c[1]<p[1]<c[3] for _,c in thru):own[k]+=.01
    print('copper on one outer layer for each sense resistor, cm2:',[round(v,1) for v in own])
    if min(own)<7:bad.append(('copper for the sense resistors',own))
    bd.Save(os.path.join(tempfile.mkdtemp(prefix='wlx_'),out));pads=sum(p[5] for p in pl);cy=sum((c[2]-c[0]+.5)*(min(c[3],138)-max(c[1],0)+.5) for _,_,c,_,_,_ in pl)
    print(f"footprints {len(pl)}, pads {pads}, courtyards with 0.25 mm: {cy:.0f} mm2 = {cy/24030:.0%} of 24030; pads per cm2 {pads/240.3:.1f}")
    print("not placed:",miss);print("clashes:",len(bad),bad[:8]);print({g:round(a) for g,a in A.items()})
    json.dump([(g,c,h,m,f) for g,f,c,h,m,_ in pl],open(os.path.join(os.path.dirname(os.path.abspath(__file__)),'trial.json'),'w'))
if __name__=='__main__':
    HF='WF/Broadcom_HFBR-x41xTZ_ST_Threaded_Drill1.15mm';ROT=int(sys.argv[1]) if len(sys.argv)>1 else 0
    print('port courtyard',court(load(HF)));main()
