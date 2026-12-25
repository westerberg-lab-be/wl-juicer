"""Placement trial. Real KiCad 10 footprints, real courtyards, on the 175 x 138 board with its notch. Run with KiCad's own python.
The parts come from kicad/bom.csv, so from the netlist. Regions are filled shelf by shelf; every courtyard keeps `gap` to the next. Then every pair, the edge, the holes, the notch, the port keep-outs and the heights are checked."""
import pcbnew,sys,math,json,os,tempfile,csv,subprocess
from pcbnew import FromMM as F,VECTOR2I as V
FP='/Applications/KiCad/KiCad.app/Contents/SharedSupport/footprints/';WL=os.path.join(os.path.dirname(os.path.abspath(__file__)),'../../lib/wl-juicer.pretty');WF=os.path.join(os.path.dirname(os.path.abspath(__file__)),'../kicad/wl-fast.pretty')
T2='WF/TO-220-3_Vertical_Drill1.3mm'
# part of the footprint's name -> height above the board in mm; the first that fits counts
HIGH=[('CP_Radial_D16',27),('CP_Radial_D10',20),('Fuseholder',20),('TO-220',18.5),('TerminalBlock',14),('JST',10),('PinHeader',9),('Encoder_5W',7),('TO-263',4.7),('Keystone_5000',5),('C_1210',2.7),('D_SMC',2.6),('WSR',2.5),('SSOP-20',2),('SOIC',1.8),('SOT-223',1.8),('QFP',1.6),('SOT-23-5',1.5),('SOD-123',1.4),('C_0805',1.4),('C_1206',1.4),('SOT-23',1.2),('SOP-8',1.1),('Oscillator',1),('C_0603',.9),('R_',.8)]
# order number -> what the drawing writes on it; the checks below use some of these names
SAY={'TC4427ACOA713':'gate driver TC4427A','RC2512FK-7W33RL':'damping 33R','WSR5R1000FEA':'sense','IRF4905PBF':'high-side bridge','35ZLH2200MEFC16X25':'2200 uF','35ZLH470MEFC10X16':'470 uF','TPS7A4501KTTR':'5 V regulator','TPS7A4533DCQR':'3.3 V','TPS7A4901DGNR':'9 V regulator','SN74HCT08DR':'AND gates','LCMXO2-1200HC-4TG100C':'FPGA','SN74LVC541ADBR':'buffer 5 V to 3.3 V','PRPC008SAAN-RC':'programming','PRPC005SAAN-RC':'programming','STM32G081RBT6':'microcontroller','FM25CL64B-G':'FRAM','3557-2':'phase fuse','SN74AHCT14DR':'encoder filter','B4P-VH':'motor','B5B-PH-K-S':'encoder','B2B-XH-A':'float','B8B-PHDSS':'temperature sensor','PRPC002SAAN-RC':'link of the fourth receiver'}
# group -> where it may go: rectangles in mm
AT={'sense A':[(26,14.5,56,24)],'sense B':[(90,14.5,120,24)],'series resistors':[(2,38,38,51)],'phase fuses':[(30,50,72,72)],'drive A':[(9,14.5,72,37.5),(40,38,72,50)],'drive B':[(74,14.5,134,49)],
'5 V chips':[(40,76,62,89)],'5 V ports':[(114,81,134,95)],
'power':[(136,14.5,173,78),(108,51,134,79),(74,96.3,107.4,108),(2,72,28,89),(30,68,72,75)],'both must agree':[(2,51,28,71)],'FPGA':[(74,51,106,96),(108,80,140,96)],'microcontroller':[(142,80,173,107.5),(108,98,140,107),(30,51,72,89)],'sound':[(108,115.5,173,127.5)],'panel':[(2,90,72,122)],'fiber':[(74,108.5,173,114.5),(77,115,104,137)]}
def real(POWER):
    """group -> (parts, rectangles), from the parts list of the netlist (kicad/bom.csv); and what the mechanics fix."""
    G={g:([],r) for g,r in AT.items()};fixed={};used=set()
    for r in csv.DictReader(open(os.path.join(os.path.dirname(os.path.abspath(__file__)),'../kicad/bom.csv'))):
        fp=r['footprint'].replace('wl-fast:','WF/').replace(':','/');o=r['order'];h=next((h for k,h in HIGH if k in fp),3)
        for ref in r['refs'].split():
            n=int(''.join(c for c in ref if c.isdigit()));m=SAY.get(o,'')
            if o in('IXTH75N10L2','IRLZ44NPBF') or 'HFBR' in fp or n<100 or o=='B5B-XH-A' or ref==POWER:fixed.setdefault(o,[]).append((ref,fp));continue
            g='sound' if n>=950 else 'panel' if n>=800 or o=='B4P-VH' else {1:'power',2:'power',4:'both must agree',5:'FPGA',6:'microcontroller',7:'fiber'}.get(n//100) or ('drive A' if n<350 else 'drive B')
            if n//100==3:g={'sense':'sense A' if n<350 else 'sense B','phase fuse':'phase fuses'}.get(m,g)
            if 'TerminalBlock' in fp:g,m=('power','packs') if n<200 else ('series resistors','series resistor')
            if o=='TPS7A4501KTTR':g='5 V ports' if '5 V chips' in used else '5 V chips';used.add(g)   # far apart, each with its own copper
            if o.startswith('SQM120'):m='battery, main or supply switch'
            if o=='B4B-XH-A':m='buttons'
            if o=='B3B-XH-A':m='PURGE that stays in'
            G[g][0].append((fp,1,h,m,ref))
    return G,fixed
def plug(net):
    """The plug that carries `net`, from KiCad's netlist."""
    import re
    d=tempfile.mkdtemp(prefix='wlx_');subprocess.run(['kicad-cli','sch','export','netlist','-o',d+'/n',os.path.join(os.path.dirname(os.path.abspath(__file__)),'../kicad/fast.kicad_sch')],check=True,capture_output=True)
    t=open(d+'/n').read();t=t[t.index('(name "%s")'%net):];return re.search(r'\(ref "(J\d+)"\)',t[:t.index('(net',5)] if '(net' in t[5:] else t)[1]
def pairs(nets=('REQ','BTN_PRIME')):
    """The two 2 kohm pull-ups of each line that must never float (ports.md), from KiCad's netlist: [(R701,R702),...]."""
    import re
    d=tempfile.mkdtemp(prefix='wlx_');subprocess.run(['kicad-cli','sch','export','netlist','-o',d+'/n',os.path.join(os.path.dirname(os.path.abspath(__file__)),'../kicad/fast.kicad_sch')],check=True,capture_output=True)
    t=open(d+'/n').read();val=dict(re.findall(r'\(comp\s*\(ref "(R\d+)"\)\s*\(value "([^"]*)"',t));out=[]
    for net in nets:
        s=re.split(r'\(net\s',t[re.search(r'\(name "/?%s"\)'%net,t).start():])[0];r=sorted(x for x in re.findall(r'\(ref "(R\d+)"\)',s) if val.get(x)=='2k')
        if len(r)!=2:raise SystemExit(f'{net}: {r}, wanted two pull-ups of 2 kohm')
        out.append(tuple(r))
    return out
def load(n):
    l,f=n.split('/');b=pcbnew.FootprintLoad(WL if l=='WL' else {'WF':WF,'wl-juicer':WL}.get(l,FP+l+'.pretty'),f)
    if b is None:raise SystemExit('missing '+n)
    return b
def court(fp):
    p=fp.GetCourtyard(pcbnew.F_CrtYd)
    if p.OutlineCount()==0:p=fp.GetCourtyard(pcbnew.B_CrtYd)
    bb=p.BBox() if p.OutlineCount() else fp.GetBoundingBox(False)
    return [x/1e6 for x in (bb.GetLeft(),bb.GetTop(),bb.GetRight(),bb.GetBottom())]
HOT=3.   # mm between a sense resistor and a high-side bridge transistor or the damping resistor (review 11)
def drc(path):
    """KiCad's own check of the same board: every overlap and every hole or copper too near. Nothing is routed, so open connections don't count.
    Silkscreen isn't placement. The ports stick out of the front edge on purpose."""
    j=path+'.json';subprocess.run(['kicad-cli','pcb','drc','--severity-all','--format','json','-o',j,path],check=True,capture_output=True);found={}
    for v in json.load(open(j))['violations']:found.setdefault(v['type'],[]).append(' / '.join(i['description'] for i in v['items'])[:110])
    print("KiCad's own check:",{k:len(v) for k,v in found.items()} or 'no message')
    return [('KiCad',k,len(v),v[:2]) for k,v in found.items() if not k.startswith(('silk','lib_','text_'))]
APART=10.   # mm between the two pull-ups of a pair, centre to centre: one bad spot on the board or in soldering must not take both
def main(gap=.5,row=1.0,out='trial.kicad_pcb'):
    bd=pcbnew.BOARD();n=0;pl=[];miss=[];A={}
    P=[(0,0),(175,0),(175,138),(75.5,138),(75.5,130),(60.5,130),(60.5,138),(0,138)]
    for i in range(8):
        s=pcbnew.PCB_SHAPE(bd);s.SetShape(pcbnew.SHAPE_T_SEGMENT);s.SetStart(V(F(P[i][0]),F(P[i][1])));s.SetEnd(V(F(P[(i+1)%8][0]),F(P[(i+1)%8][1])));s.SetLayer(pcbnew.Edge_Cuts);bd.Add(s)
    POWER=plug('PWR_BTN');G,fix=real(POWER);PAIR=pairs()
    if 'plantpair' not in sys.argv:   # the second one of each pair goes last, away from the first
        second={b for _,b in PAIR};late=[i for items,_ in G.values() for i in items if i[4] in second]
        for g in G:G[g]=([i for i in G[g][0] if i[4] not in second],G[g][1])
        G['second pull-ups']=(late,[(74,96.3,107.4,108),(108,80,140,107)])
    def put(fpn,x,y,rot,h,g,note='',ref=''):   # x,y = centre of the courtyard
        nonlocal n
        fp=load(fpn);n+=1;fp.SetReference(ref or f'X{n}');fp.SetValue((note or fpn.split('/')[1])[:30]);bd.Add(fp);fp.SetPosition(V(0,0));fp.SetOrientationDegrees(rot);c=court(fp)
        fp.SetPosition(V(F(x-(c[0]+c[2])/2),F(y-(c[1]+c[3])/2)));c=court(fp);pl.append((g,fpn,c,h,note,len(fp.Pads())));return c
    # fixed by the mechanics (board zero = box X 52, Y 100.6)
    for x,(r,f) in zip((38,162),fix['IXTH75N10L2']):put(f,x,4.2,0,45,'bracket','pass transistor',r)
    for x,(r,f) in zip((63.35,83.35,117.35,137.35),fix['IRLZ44NPBF']):put(f,x,3.6,0,40,'bracket','low-side bridge',r)
    ports=[r for o in('HFBR-2412TZ','HFBR-1414TZ') for r,_ in fix[o]];assert len(ports)==4
    for x,t in((90.05,'fourth, from Xcon'),(112.05,'status'),(134.05,'witness'),(156.05,'reward')):
        fp=load(HF);n+=1;fp.SetReference(ports.pop(0) if t in('fourth, from Xcon','reward') else ports.pop());fp.SetValue(t);bd.Add(fp);fp.SetOrientationDegrees(270);fp.SetPosition(V(F(x),F(132.7)));pl.append(('port',HF,court(fp),13,t,len(fp.Pads())))
    for x,y in((5,12),(170,12.5),(170,133.2),(54,133),(106,49.5-.2)):put('MountingHole/MountingHole_3.2mm_M3',x,y,0,3,'hole','M3')
    put('MountingHole/MountingHole_3.2mm_M3_Pad',5,133,0,3,'hole','M3, box')
    for o,y in(('CHV1206-FX-1004ELF',126.6),('C1206C103KDRACTU',123.9)):put(fix[o][0][1],5,y,0,1.4,'hole','',fix[o][0][0])   # 1 Mohm and 10 nF to the box, at the hole with the pad
    put('WF/JST_XH_B3B-XH-A_1x03_Drill1.0mm',122,123.8,0,10,'panel','power button',POWER)   # by itself, below its button: its wire on another button's wire keeps the box on (ports.md)
    put('WF/JST_XH_B5B-XH-A_1x05_Drill1.0mm',168.8,117,90,7,'sound','knob and sounder',fix['B5B-XH-A'][0][0])   # far from the buttons' plugs
    fixed=[p[2] for p in pl]
    for g,(items,regs) in G.items():
        L=[];fixed=[p[2] for p in pl]
        warm=[p[2] for p in pl if p[4]=='sense'];hot=lambda f,m:f==T2 or 'damping' in m
        near=lambda a,f,m:hot(f,m) and [(r[0]-HOT+gap,r[1]-HOT+gap,r[2]+HOT-gap,r[3]+HOT-gap) for r in warm] or []
        for it in items:
            fpn,k,h,note,ref=it
            c=court(load(fpn));w,t=c[2]-c[0],c[3]-c[1]
            for _ in range(k):L.append((fpn,w,t,h,note,ref))
        A[g]=sum((w+.5)*(t+.5) for _,w,t,*_ in L)
        L=[(f,w,t,h,m,0,r) if t<=w else (f,t,w,h,m,90,r) for f,w,t,h,m,r in L];L.sort(key=lambda q:-q[2])
        for x0,y0,x1,y1 in regs:
            y=y0
            while L and y<y1:
                x=x0;hh=0;took=False;i=0
                while i<len(L):
                    f,w,t,h,m,ro,rf=L[i]
                    if hh and t>hh or y+t>y1: i+=1;continue
                    xx=x
                    while xx+w<=x1:
                        q=[r for r in fixed+near(0,f,m) if xx<r[2]+gap and r[0]-gap<xx+w and y<r[3]+gap and r[1]-gap<y+t]
                        if not q:break
                        xx=max(r[2] for r in q)+gap+.01
                    if xx+w>x1:i+=1;continue
                    # stack small parts under each other inside the shelf
                    c=put(f,xx+w/2,y+t/2,ro,h,g,m,rf);took=True;hh=hh or t;L.pop(i);yy=y+t+gap
                    while hh and True:
                        j=next((j for j,q in enumerate(L) if q[1]<=w+.01 and yy+q[2]<=y+hh+.01),None)
                        if j is None:break
                        f2,w2,t2,h2,m2,r2,rf2=L.pop(j);c2=(xx,yy,xx+w2,yy+t2)
                        if any(c2[0]<r[2]+gap and r[0]-gap<c2[2] and c2[1]<r[3]+gap and r[1]-gap<c2[3] for r in fixed+near(0,f2,m2)):L.append((f2,w2,t2,h2,m2,r2,rf2));break
                        put(f2,xx+w2/2,yy+t2/2,r2,h2,g,m2,rf2);yy+=t2+gap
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
    at={f.GetReference():f.GetPosition() for f in bd.GetFootprints()}
    for a,b in PAIR:
        if a in at and b in at:
            d=math.hypot(at[a].x-at[b].x,at[a].y-at[b].y)/1e6;print(f'pull-ups {a} and {b} apart, mm: {d:.1f}')
            if d<APART:bad.append(('pull-ups of a pair side by side',a,b,round(d,1)))
    want=sum(len(r['refs'].split()) for r in csv.DictReader(open(os.path.join(os.path.dirname(os.path.abspath(__file__)),'../kicad/bom.csv'))))+6
    if len(pl)!=want or len({f.GetReference() for f in bd.GetFootprints()})!=want:bad.append(('parts',len(pl),'the netlist has',want))
    if 'plant' in sys.argv:   # one resistor pushed onto its neighbour: KiCad must see it
        a,b=[f for f in bd.GetFootprints() if 'R_0805' in str(f.GetFPID().GetLibItemName())][:2];a.SetPosition(b.GetPosition()+V(F(.6),0))
    warm=[c for _,_,c,_,m,_ in pl if m=='5 V regulator'];mid=[((c[0]+c[2])/2,(c[1]+c[3])/2) for c in warm];cu=[0]*len(warm)
    for i in range(175):   # the tab is ground: ground copper on top between the parts, nearer to this regulator than to the other
        for j in range(138):
            p=(i+.5,j+.5);q=[math.dist(p,m) for m in mid];k=q.index(min(q))
            if q[k]<=30 and not any(c[0]<p[0]<c[2] and c[1]<p[1]<c[3] for _,_,c,_,_,_ in pl):cu[k]+=.01
    print('free copper on top within 30 mm of each 5 V regulator, cm2:',[round(v,1) for v in cu],'apart, mm:',round(math.dist(*mid)))
    if min(cu)<10:bad.append(('copper for a 5 V regulator',cu))
    path=os.path.join(tempfile.mkdtemp(prefix='wlx_'),out);bd.Save(path);bad+=drc(path);pads=sum(p[5] for p in pl);cy=sum((c[2]-c[0]+.5)*(min(c[3],138)-max(c[1],0)+.5) for _,_,c,_,_,_ in pl)
    print(f"footprints {len(pl)}, pads {pads}, courtyards with 0.25 mm: {cy:.0f} mm2 = {cy/24030:.0%} of 24030; pads per cm2 {pads/240.3:.1f}")
    print("not placed:",miss);print("clashes:",len(bad),bad[:8]);print({g:round(a) for g,a in A.items()})
    if any(a.startswith('plant') for a in sys.argv[1:]):return
    json.dump([(g,c,h,m,f) for g,f,c,h,m,_ in pl],open(os.path.join(os.path.dirname(os.path.abspath(__file__)),'trial.json'),'w'))
if __name__=='__main__':
    HF='WF/Broadcom_HFBR-x41xTZ_ST_Threaded_Drill1.15mm';
    print('port courtyard',court(load(HF)));main()
