"""Dimensioned drawings from the solids in shaft_parts.py (sections are cut from the solids; dimensions are typed and checked by eye against them)."""
import matplotlib;matplotlib.use("Agg")
import matplotlib.pyplot as plt,cadquery as cq,numpy as np
from matplotlib.path import Path
from matplotlib.patches import PathPatch,Circle
from matplotlib.backends.backend_pdf import PdfPages
from shaft_parts import *
N,MG,TE,IN,GR="#030711","#C9187B","#0A6E6B","#16202E","#55606F"
def cut(ax,sol,plane,off,ix,iy,fc="#FAF8F3",dx=0,dy=0,hatch=None,ls="-"):
    P={"XZ":cq.Plane((0,off,0),(1,0,0),(0,-1,0)),"XY":cq.Plane((0,0,off),(1,0,0),(0,0,1)),"YZ":cq.Plane((off,0,0),(0,1,0),(1,0,0))}[plane]
    f=cq.Workplane(P).rect(400,400).extrude(.001)
    for s in sol.intersect(f).solids().vals():
        face=max((q for q in s.Faces()),key=lambda q:q.Area())
        V=[];C=[]
        for w in [face.outerWire()]+face.innerWires():
            segs=[]
            for e in w.Edges():
                q=[e.positionAt(t) for t in np.linspace(0,1,2 if e.geomType()=="LINE" else 40)];segs.append([(p.x,p.y,p.z) for p in q])
            pts=segs.pop(0)
            while segs:
                D=[(np.linalg.norm(np.subtract(pts[-1],q[0])),i,0) for i,q in enumerate(segs)]+[(np.linalg.norm(np.subtract(pts[-1],q[-1])),i,1) for i,q in enumerate(segs)]
                d,i,r=min(D);assert d<1e-3,d
                q=segs.pop(i);pts=pts+(q[::-1] if r else q)
            V+=[(p[ix]+dx,p[iy]+dy) for p in pts]+[(0,0)];C+=[Path.MOVETO]+[Path.LINETO]*(len(pts)-1)+[Path.CLOSEPOLY]
        ax.add_patch(PathPatch(Path(V,C),fc=fc,ec=N,lw=1.1,hatch=hatch,ls=ls))
def dim(ax,p,q,o,t,v=False,fs=8,side=0):
    """v False: horizontal dimension at y=o; True: vertical at x=o"""
    A=dict(arrowstyle="<->",color=MG,lw=.8,shrinkA=0,shrinkB=0)
    if v:
        for a in(p,q):ax.plot([a[0],o],[a[1]]*2,color=MG,lw=.4)
        ax.annotate("",(o,p[1]),(o,q[1]),arrowprops=A);ax.text(o+(.4 if side==0 else -.4),(p[1]+q[1])/2,t,fontsize=fs,color=IN,rotation=90,ha="left" if side==0 else "right",va="center")
    else:
        for a in(p,q):ax.plot([a[0]]*2,[a[1],o],color=MG,lw=.4)
        ax.annotate("",(p[0],o),(q[0],o),arrowprops=A);ax.text((p[0]+q[0])/2,o+.25,t,fontsize=fs,color=IN,ha="center",va="bottom")
def note(ax,p,q,t,fs=8,ha="left"): ax.annotate(t,p,q,fontsize=fs,color=IN,ha=ha,va="center",arrowprops=dict(arrowstyle="->",color=MG,lw=.8))
def sheet(title,mat):
    f=plt.figure(figsize=(16.5,11.7),facecolor="white");f.text(.03,.97,title,fontsize=16,weight="bold",color=IN);f.text(.03,.955,mat,fontsize=9,color=GR,va="top",linespacing=1.3);return f
def ax(f,r,t,xl,yl):
    a=f.add_axes(r);a.set_aspect("equal");a.set_xlim(*xl);a.set_ylim(*yl);a.axis("off");a.set_title(t,fontsize=10.5,color=IN,loc="left");return a
GEN="Dimensions in mm. General tolerance ISO 2768-m. First angle. Break edges 0.2 max.\nThe STEP file is the shape; this sheet gives the tolerances. DRAFT: ORDER NOTHING before the slot of the first pump head is measured; the adapter only after the test rod fits."
if __name__=="__main__":
    pdf=PdfPages("shaft-parts.pdf")
    # 1 adapter
    f=sheet("1  Shaft adapter, 1 piece per juicer  (adapter.step)","Stainless steel 1.4404 (316L), CNC turned and milled. Bore reamed. No coating. "+GEN)
    a=ax(f,[.03,.40,.55,.50],"Section 0.7 beside the axis, clear of the slit (z to the right; z = 0 is the face the pump head sits on)",(-29,16),(-19,19))
    sw=lambda s:s  # drawn with z horizontal
    cut(a,AD,"XZ",.7,2,0)
    a.plot([-27,14],[0,0],color=GR,ls="-.",lw=.7)
    dim(a,(-20.7,-12),(-5.3,-12),-14.5,"15.4");dim(a,(-20.7,-12),(SH,-5),-17,"21.0 ±0.05");pass
    dim(a,(SH,4),(TIP,1.7),7.5,"7.95 ±0.05");dim(a,(-20.7,12),(-8.3,12),14,"12.4");dim(a,(-8.3,12),(-7.3,12),14,"1.0");
    dim(a,(-20.7,12),(FL,3.2),16.6,"bore depth 19.2 +0.1/0, flat bottom");dim(a,(-20.7,12),(-14.5,7.5),11.2+.9,"6.2")
    dim(a,(TIP,-1.6875),(TIP,1.6875),10.5,"3.40 +0/-0.05  (tongue)",True);dim(a,(-20.7,-12),(-20.7,12),-25.5,"Ø24",True,side=1);dim(a,(-20.7,-3.178),(-20.7,3.178),-22.7,"Ø6.35 H7 (+0.012/0)",True,side=1)
    dim(a,(-1,-5),(-1,5),2.2,"Ø10 +0/-0.1",True);dim(a,(-20.7,-4.33),(-11,-4.33),-10.2,"9.7");note(a,(-11,-4.33),(-4,-8.6),"Ø3 H7 through, for dowel pin 3 m6 x 18;\naxis 4.33 ±0.03 from the bore axis");note(a,(SH,1.7),(4,5),"R0.3 both sides")
    b=ax(f,[.60,.52,.37,.38],"Cross-section at the clamp screw, seen from the pump head (z = -14.5)",(-17,20),(-15,16))
    cut(b,AD,"XY",-14.5,0,1);b.add_patch(Circle((0,0),.15,fc=N))
    for y in(1.5,-1.5):b.plot([-4.33+y]*2,[-11.2,11.2],color=TE,ls="--",lw=1)
    b.text(-15.5,12.2,"dashed: pin hole at z = -11",fontsize=8,color=TE);dim(b,(0,0),(7.5,-9.4),-13,"7.5");dim(b,(0,-3),(-4.33,-11),-14.2+.0,"4.33 ±0.03");note(b,(7.5,6.5),(12.5,12.5),"pocket for the screw head,\n7.6 wide (z), floor 2.9\nabove centre, open outwards;\nØ4.5 down to the slit");note(b,(7.5,-6),(12.6,-9),"M4, through");note(b,(11,0),(13.2,2.2),"slit 1.0");
    c=ax(f,[.78,.10,.19,.30],"Tongue, seen from the pump head",(-7,7),(-7,8.5));cut(c,cyl(10,-.5,SH),"XY",0,0,1,fc="white");cut(c,TON,"XY",4,0,1);dim(c,(-3.63,0),(3.63,0),6,"7.25 (from Ø8 +0/-0.1)")
    f.text(.03,.345,"The cross slot (1.0 wide at z = -8.3 to -7.3) is cut from the slit side to 1.0 beyond the axis. It\nfrees the clamp from the neck; the remaining half carries the torque. Tongue and bore: concentric within 0.05. The tongue's direction against the slit doesn't matter.\n\n"
      "Fitted with: 1 dowel pin ISO 2338 3 m6 x 18, A4 (pressed in first)   |   1 cap screw ISO 4762 M4 x 10, A4-80, 2.5 N·m, with medium thread locker and a paint mark.\n\n"
      "Fitting: slide the adapter on the motor shaft with the pin over the flat. Set the tongue's tip 31.25 ±0.2 mm from the motor's mounting face (1.5 mm boss excluded: measure from the flange).\nTighten. Then the motor goes into the block.\n\n"
      "Why it can't slip or loosen:   clamp by friction carries at least 1.9 N·m (µ 0.10), the motor's highest torque is 1.20 N·m, the pump needs 0.18-0.36 and the design load is 0.5.\n"
      "If the screw ever loosens, the pin meets the flat after 2-12° and drives by shape. The adapter can't travel: the block's 1.5 mm web is in front and the motor's boss is behind (0.8 mm each).",fontsize=9.5,color=IN,va="top",linespacing=1.45)
    pdf.savefig(f);f.savefig("cad/adapter.png",dpi=95);plt.close(f)
    # 2 block and plate
    f=sheet("2  Motor block, 1 piece per juicer  (motor_block.step)  and hole pattern of the 3 mm wall","Aluminium 6082 or 6061, CNC milled, bare (it bonds the motor to the box). "+GEN)
    a=ax(f,[.02,.48,.32,.42],"Seen from the pump head",(-42,42),(-40,42));cut(a,BL,"XY",-4,0,1)
    a.add_patch(Circle((0,0),10.99,fc="none",ec=N,lw=1.2));dim(a,(-30,-30),(30,-30),-35,"60");dim(a,(30,-30),(30,30),35,"60, corners 3 x 45°",True)
    dim(a,(-18.5,17),(18.5,17),33,"37.0 ±0.1: 2 x M4, 12 deep (pump head)");dim(a,(-24.5,-8),(24.5,-8),-39,"49.0 ±0.1: 2 x M4, 12 deep (block to wall)")
    dim(a,(0,0),(-18.5,17),-34,"17.0 ±0.1",True,side=1);dim(a,(0,0),(-24.5,-8),-39,"8.0",True,side=1)
    b=ax(f,[.35,.48,.32,.42],"Section through the axis",(-34,14),(-34,36));cut(b,BL,"XZ",0,2,0)
    dim(b,(-23,30),(-3,30),32.5,"20.0 ±0.1");dim(b,(-3,-30),(2.1,-11),-32.5,"5.1 +0/-0.1",fs=7.5);dim(b,(-23,-15),(-4.5,-15),-32.5,"18.5");dim(b,(2.1,-11),(2.1,11),6,"Ø22 +0/-0.05, edge R0.2",True);dim(b,(-3,-6),(-3,6),-1.8+4.6,"Ø12",True)
    dim(b,(-23,-19.05),(-23,19.05),-27,"Ø38.15 +0.05/0, 2.0 deep",True,side=1);dim(b,(-12,-15),(-12,15),-11,"Ø30",True)
    c=ax(f,[.68,.48,.31,.42],"Seen from the motor",(-42,42),(-40,42));cut(c,BL,"XY",-22,0,1);dim(c,(-23.57,-23.57),(23.57,-23.57),-35,"47.14 ±0.1: 4 x M4, 13 deep");dim(c,(23.57,-23.57),(23.57,23.57),35,"47.14 ±0.1",True)
    d=ax(f,[.02,.03,.36,.42],"Wall, 3 mm aluminium: holes as the test plate (test_plate.step), seen from the pump head",(-75,75),(-122,48));cut(d,PL,"XY",-.01,0,1)
    dim(d,(-11.05,0),(11.05,0),44,"Ø22.1 +0.1/0");dim(d,(-18.5,17),(18.5,17),29,"37.0: 2 x Ø4.5");dim(d,(-24.5,-8),(24.5,-8),-22,"49.0: 2 x Ø4.5, countersunk 90° to Ø9.2");dim(d,(0,0),(-18.5,17),-49,"17.0",True,side=1);dim(d,(0,0),(-24.5,-8),-55,"8.0",True,side=1);dim(d,(-45,-110),(45,-110),-117,"90 x 150 (test plate only)");dim(d,(-15,-95),(15,-95),-104,"30; 4 x Ø5 at -55 and -95 (test plate only)",fs=7)
    f.text(.42,.40,"The spigot (Ø22) and the recess (Ø38.15) must be concentric within 0.05: machine both in one setting.\n\n"
      "Order of assembly\n1  Wall to block: 2 countersunk screws ISO 10642 M4 x 12 (heads flush, under the pump head).\n2  Motor with its adapter into the recess; 4 cap screws M4 x 14 with washers from the motor side, 1.5 N·m, thread locker.\n    No motor screw lies under the pump head.\n3  Pump head: 2 cap screws M4 x 16, at most 0.5 N·m (maker's limit). Turn the rotor until the slot takes the tongue.\n\n"
      "Tongue's place against the head's seat (z = 0):  tip 8.25 (all tolerances together: 7.7 to 8.8), shoulder 0.3 (at most 0.85).\n"
      "The maker's drawing measures from the motor side of a plate whose thickness it doesn't give (scaled: about 1 mm).\n"
      "Read literally with our 3 mm plate, the tip may lie at 6.0-8.5; scaled from the drawing, at 8.0-10.5.  8.25 fits both readings.\n"
      "Measure it on the first head: depth of the slot and where the tongue ends.",fontsize=9.5,color=IN,va="top",linespacing=1.45)
    pdf.savefig(f);f.savefig("cad/block.png",dpi=95);plt.close(f)
    # 3 starting-torque test
    f=sheet("3  Starting-force test: rod, second bearing and grooved disc, 1 set for the lab","Files: test_rod, test_bush, test_disc, test_plate (.step). Rod: stainless 1.4404 or 1.4305. Bearing: POM. Disc: aluminium 6 mm, or acrylic. Used without the motor.\n"+GEN)
    a=ax(f,[.02,.605,.46,.28],"Rod, section (z to the right, same zero)",(-43,14),(-14,15));cut(a,ROD,"YZ",0,2,1)
    dim(a,(-36.3,5),(TIP,2),12.2,"44.55");dim(a,(-36.3,-5),(-30.5,-4),-9,"5.8");dim(a,(-36.3,-4),(-36.3,4),-38.8,"8.0 +0/-0.1 flats",True,side=1);dim(a,(-20.6,8),(-4.7,8),9.3,"15.9");dim(a,(-20.6,-8),(-20.6,8),-23,"Ø16",True,side=1);dim(a,(-4.7,6),(-.8,6),6.8,"3.9");dim(a,(SH,3),(TIP,1.7),5.6,"7.95");dim(a,(TIP,-4),(TIP,4),10.5,"Ø8, tongue 3.40 +0/-0.05",True)
    note(a,(-26,5),(-38,13.5),"Ø10 +0/-0.03");note(a,(-2.5,-5.9),(-10,-13),"Ø11.9 +0/-0.05: in the block's Ø12 bore");note(a,(-30,0),(-31,-12.6),"M4, 11 deep")
    b=ax(f,[.50,.40,.30,.50],"Disc, 6 mm thick, seen from the free side",(-125,125),(-118,118));cut(b,DI,"XY",-31.2,0,1)
    for k in range(24):
        t=np.radians(15*k);b.plot([-88*np.cos(t),-97*np.cos(t)],[88*np.sin(t),97*np.sin(t)],color=TE,lw=1.4);b.text(-81*np.cos(t)*.99,81*np.sin(t),str(15*k%90),fontsize=6.5,color=TE,ha="center",va="center",bbox=dict(fc="#FAF8F3",ec="none",pad=.3))
    b.add_patch(Circle((0,0),99.5,fc="none",ec=N,ls=":"));dim(b,(-102,-20),(102,-20),-112,"Ø204; groove root Ø199.0 ±0.1");note(b,(5,1),(-16,14),"window 10.1 x 8.06\n+0.04/0");note(b,(94,0),(104,-60),"Ø2, string",ha="left")
    c=ax(f,[.82,.62,.16,.28],"Groove, section",(92,106),(-40,-27));cut(c,DI,"YZ",0,1,2);dim(c,(103,-34.5),(103,-32.5),103.4,"2.0",True);dim(c,(99.5,-36.5),(102,-36.5),-38.3,"2.5")
    e=ax(f,[.82,.36,.16,.22],"Second bearing",(-34,38),(-38,34));cut(e,BU,"XY",-24,0,1);e.add_patch(Circle((0,0),19.04,fc="none",ec=N));dim(e,(-23.57,-23.57),(23.57,-23.57),-33,"47.14 ±0.2: 4 x Ø4.5");e.text(-17,-9,"56 x 56 x 6\nring Ø38.1 +0/-0.05,\n1.9 high; bore\nØ10.05 +0.05/0",fontsize=7,va="top",color=IN)
    s=ax(f,[.02,.03,.44,.55],"Set-up: block, plate, second bearing, rod, disc on the table's edge",(-48,72),(-122,112))
    from matplotlib.patches import Rectangle
    s.add_patch(Rectangle((0,-110),70,70,fc="#FAF8F3",ec=N));s.text(35,-75,"wooden block\n50 wide, 70 high,\nabout 150 long",fontsize=8.5,ha="center",va="center",color=IN);s.add_patch(Rectangle((0,-122),72,12,fc=GR));s.text(35,-116,"table",fontsize=8.5,ha="center",va="center",color="white")
    s.add_patch(Rectangle((0,-31),42,64,fc="none",ec=N,ls="--"));s.text(21,22,"pump head",fontsize=9,color=GR,ha="center")
    for q,k in((PL,"#6F809A"),(BL,"#FAF8F3"),(BU,"#67B2EA"),(ROD,"#C9187B"),(DI,"#FAF8F3")):cut(s,q,"YZ",0,2,1,fc=k)
    s.plot([-33.5]*2,[-122,-100],color=MG,lw=1.5);s.text(-46,-96,"string",fontsize=8.5,color=MG)
    f.text(.47,.345,"The string always leaves the disc 100 mm from the axis, so the pull is the same at every angle:\n100 g = 0.098 N·m,  200 g = 0.196,  300 g = 0.294,  500 g = 0.49.\n\n"
      "Marks: a line every 15°, numbered 0, 15, 30, 45, 60, 75 and again from 0, four times round\n(the head has four rollers and repeats every 90°).\n"
      "Read the mark where the string leaves the disc. A strip of tape on the disc with these marks is enough.\n\n"
      "Why a second bearing: the block guides the rod over only 4 mm. Alone, the disc's weight would press the tongue\nsideways in the slot and add friction. With it, the empty set-up must turn with 20 g or less.\n\n"
      "Direction: clockwise, seen from the front of the pump head. From the disc's side it looks anticlockwise,\nso the string hangs from the disc's left side, with two turns around it. Table at least 75 cm high.\nAlways come to a mark by turning this way, never back.\n\n"
      "Order: rod in from the disc's side; then the second bearing in the motor's place, 4 screws M4 x 16.\nIt keeps the rod from sliding out of the slot (0.5 mm of play). Disc on the flats, M4 x 10, large washer.\n"
      "The plate stands at the table's edge, so that the disc hangs free in front of it.\n\n"
      "How to measure and what the results mean: lever-test.pdf.\n\n"
      "Highest start:  below 0.09 N·m something is wrong;  up to 0.30 keep the design;  0.30-0.38 longer ramp, then 4.2 A;\n0.38-0.48 stop and ask;  above 0.48 stop before the board is ordered.\n"
      "Highest slow turning:  up to 0.22 keep;  0.22-0.28 run at 3.0 A;  above 0.28 stop.",fontsize=9,color=IN,va="top",linespacing=1.4)
    pdf.savefig(f);f.savefig("cad/test_set.png",dpi=95);plt.close(f);pdf.close()
