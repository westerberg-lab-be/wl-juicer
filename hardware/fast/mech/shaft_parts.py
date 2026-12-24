"""Shaft adapter, motor block, and the starting-force test set: solids, checks, STEP files. z = 0 is the head-side face of the 3 mm plate, + towards the head."""
import cadquery as cq, math, os
os.chdir(os.path.dirname(os.path.abspath(__file__)));os.makedirs("cad",exist_ok=True)
def cyl(d,z0,z1): return cq.Workplane("XY",origin=(0,0,z0)).circle(d/2).extrude(z1-z0)
def ybore(d,x,z,y0,y1): return cq.Workplane("XZ",origin=(x,y0,z)).circle(d/2).extrude(-(y1-y0))
def box(x0,x1,y0,y1,z0,z1): return cq.Workplane("XY").box(x1-x0,y1-y0,z1-z0,centered=False).translate((x0,y0,z0))
TIP,SH,FL=8.25,.3,-1.5           # tongue tip, shoulder, bore floor
TON=cyl(8,SH-.01,TIP).intersect(box(-5,5,-1.6875,1.6875,0,9))   # 3.375 thick
AD=cyl(24,-20.7,-5.3).union(cyl(10,-5.4,SH)).union(TON)
AD=AD.cut(cyl(6.357,-21,FL))
AD=AD.cut(box(0,13,-.5,.5,-21,-7.3)).cut(box(-1.,13,-13,13,-8.3,-7.3))   # clamp slit, cross slot
AD=AD.cut(ybore(3.3,7.5,-14.5,-13,0)).cut(ybore(4.5,7.5,-14.5,0,13)).cut(box(3.7,13,2.9,13,-18.3,-10.7))
AD=AD.cut(ybore(3.0,-4.33,-11,-13,13))
# motor shaft with flat; motor face at z=-23
def shaft(flat=5.84,tip=-2.4):
    s=cyl(6.345,-23,tip);return s.cut(box(-5,-(flat-6.345/2),-5,5,tip-15,tip+1))
SCREW=ybore(4,7.5,-14.5,-7.1,2.9).union(ybore(7,7.5,-14.5,2.9,6.9));PIN=ybore(3,-4.33,-11,-9,9)
# block
c=23.57
BL=box(-30,30,-30,30,-23,-3).edges("|Z").chamfer(3).union(cyl(21.975,-3,2.1))
BL=BL.cut(cyl(30,-24,-4.5)).cut(cyl(12,-5,3)).cut(cyl(38.18,-24,-21))
for x in(-c,c):
    for y in(-c,c): BL=BL.cut(cyl(3.3,-24,-10).translate((x,y,0)))
for x in(-18.5,18.5): BL=BL.cut(cyl(3.3,-15,-2).translate((x,17,0)))
for x in(-24.5,24.5): BL=BL.cut(cyl(3.3,-15,-2).translate((x,-8,0)))
MOT=box(-28.6,28.6,-28.6,28.6,-23-56.4,-23).union(cyl(38.1,-23,-21.5)).union(cyl(6.345,-95.3,-79))
# test rod: tongue, D10 neck, D11.9 guide in the block's D12 bore, D16 stop, D10 shaft through the bush, 8 mm flats, M4 end
ROD=cyl(16,-20.6,-4.7).union(cyl(11.9,-4.8,-.8)).union(cyl(10,-.9,SH)).union(TON).union(cyl(10,-36.3,-9.0))
ROD=ROD.cut(box(-6,6,4,6,-36.4,-30.5)).cut(box(-6,6,-6,-4,-36.4,-30.5)).cut(cyl(3.3,-36.4,-25))
# second bearing: takes the motor's place on the block
BU=box(-28,28,-28,28,-29,-23).edges("|Z").chamfer(4).union(cyl(38.08,-23.1,-21.1)).cut(cyl(10.05,-30,-20))
for x in(-c,c):
    for y in(-c,c): BU=BU.cut(cyl(4.5,-30,-22).translate((x,y,0)))
# grooved disc: string 1.0 on a root of 199.0, so the pull is at 100.0 mm
DI=cyl(204,-36.5,-30.5).cut(cyl(206,-34.5,-32.5).cut(cyl(199,-35,-32)))
DI=DI.cut(box(-5.05,5.05,-4.03,4.03,-37,-30))
for k in range(6):
    a=math.radians(60*k+30);DI=DI.cut(cyl(44,-37,-30).translate((60*math.cos(a),60*math.sin(a),0)))
DI=DI.cut(cyl(2,-37,-30).translate((94,0,0))).cut(box(94,103,-1,1,-34.5,-32.5))
# test plate: long lower part, screwed to a wooden block 50 wide on the table
PL=box(-45,45,-110,40,-3,0).cut(cyl(22.1,-4,1))
for x in(-18.5,18.5): PL=PL.cut(cyl(4.5,-4,1).translate((x,17,0)))
for x in(-24.5,24.5): PL=PL.cut(cyl(4.5,-4,1).translate((x,-8,0))).cut(cq.Workplane("XY",origin=(x,-8,0)).circle(4.6).workplane(offset=-2.4).circle(2.2).loft())
for x in(-15,15):
    for y in(-55,-95): PL=PL.cut(cyl(5,-4,1).translate((x,y,0)))
def v(a):
    try:return a.val().Volume() if a.vals() else 0
    except Exception:return 0
def hit(n,a,b):
    w=sum(s.Volume() for s in a.intersect(b).solids().vals());print(f"{n:44s} overlap {w:.2f} mm3")
S=shaft()
if __name__=="__main__":
    hit("adapter x shaft",AD,S);hit("adapter x screw head/shank",AD,ybore(7,7.5,-14.5,2.9,6.9));hit("pin x shaft, nominal",PIN,S);hit("pin x shaft, flat 5.97",PIN,shaft(5.97));hit("pin x screw",PIN,SCREW)
    hit("CONTROL adapter x shaft of 6.6 mm",AD,cyl(6.6,-23,-2.4));hit("CONTROL shaft 1.2 mm too far",AD,shaft(5.84,-1.2))
    A=AD.union(SCREW).union(PIN)
    hit("adapter x block, tongue at 0 deg",A,BL);hit("same, axial +0.5",A.translate((0,0,.5)),BL);hit("same, axial -0.5",A.translate((0,0,-.5)),BL)
    hit("adapter x motor boss",A,cyl(38.1,-23,-21.5));hit("block x motor",BL,MOT);hit("block x plate",BL,PL);hit("rod x block",ROD,BL);hit("bush x block",BU,BL);hit("rod x bush",ROD,BU);hit("disc x rod",DI,ROD);hit("disc x bush",DI,BU);hit("CONTROL disc 2 mm nearer",DI.translate((0,0,2)),BU);hit("disc x plate",DI,PL);hit("table block x disc",box(-25,25,-110,-40,0,150),DI)
    rmax=max(math.hypot(p.x,p.y) for p in [q.Center() for q in A.vertices().vals()]);print("largest vertex radius",round(rmax,2),"pocket 15")
    rho=8.0e-6
    for n,s,r in(("adapter 316L",AD,rho),("with screw, pin",A,rho),("block 6082",BL,2.7e-6),("rod",ROD,rho),("bush, POM",BU,1.41e-6),("disc",DI,2.7e-6)):
        I=cq.Shape.matrixOfInertia(s.val());print(f"{n}: {s.val().Volume()*r*1000:.1f} g, J {I[2][2]*r*1e-6:.2e} kg m2, solids {len(s.solids().vals())}, valid {s.val().isValid()}")
    # pin lock: angle at which the flat meets the pin
    for f in(5.71,5.84,5.97):
        a=0
        while a<30 and sum(q.Volume() for q in PIN.intersect(shaft(f).rotate((0,0,0),(0,0,1),a)).solids().vals())<.002:a+=.25
        print("flat",f,"locks after",a,"deg")
    for n,s in(("adapter",AD),("motor_block",BL),("test_rod",ROD),("test_bush",BU),("test_disc",DI),("test_plate",PL)): cq.exporters.export(s,f"cad/{n}.step")
    print(os.listdir("cad"))
