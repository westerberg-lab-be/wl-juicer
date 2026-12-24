"""Floor plan to scale, mm: Hammond 1550N (240.3 x 240.3 x 96.3 inside). Checks every pair for overlap, board and bosses included; then draws. A planted clash shows that the check works."""
import os;os.chdir(os.path.dirname(os.path.abspath(__file__)))
import matplotlib;matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle,Polygon,Circle
N,MG,TE,VI,SK,SL,PA,IN,GR,HA="#030711","#C9187B","#0A6E6B","#452D81","#67B2EA","#6F809A","#FAF8F3","#16202E","#55606F","#8894A6"
L=W=240.3;H=96.3
B=[(52,100.6),(227,100.6),(227,238.6),(127.5,238.6),(127.5,230.6),(112.5,230.6),(112.5,238.6),(52,238.6)]
P=[("Pump head 114DV",[(4.5,46.5,14,78,12,76)],MG),
("Wall between wet and dry, 3 mm, with foot",[(46.5,49.5,8,232,10,86),(49.5,66,80,232,10,13)],N),
("Motor block, 20 mm (new)",[(49.5,69.5,16,76,12.6,72.6)],GR),
("Motor 22-02PD",[(69.5,125.9,17.4,74.6,14,71.2)],SL),
("Encoder and rear shaft",[(125.9,141.8,26,66,22.6,62.6)],SK),
("Encoder plug and motor leads, upwards, with bend",[(128,142,34,58,62.6,86)],None),
("Heat bracket, 152 x 70 mm, foot under the board",[(76,228,88,92,10,80),(76,228,92,108,10,13)],VI),
("2 pass transistors (TO-247), 4 bridge transistors (TO-220)",[(82+0,98,92,97,24,45),(206,222,92,97,24,45)]+[(x,x+10.7,92,96.6,24,40) for x in(110,130,164,184)],N),
("2 series resistors RH050 on the floor plate",[(150,220.7,4,33,10,25.5),(150,220.7,33.6,62.6,10,25.5)],VI),
("2200 µF capacitor",[(188,204.5,108,124.5,17.6,44.6)],SL),
("Air sensor (option)",[(8.5,43.5,95,130,20,50)],SK),
("Inlet gland, rear wall",[(20,32,0,8,31,43)],TE),
("Outlet union, front wall",[(19.5,32.5,214,240.3,24,37)],TE),
("Drain in the floor",[(22,30,172,180,8,10)],TE),
("Fiber ports: status, witness, reward",[(x,x+12.7,228.3,240.3,17.6,30.3) for x in(157.7,179.7,201.7)],TE),
("Buttons: PRIME, PURGE, PURGE (stays in), CLEAR, power",[(x-9,x+9,210,240.3,53,71) for x in(62,82,102,142,166)],MG),
("Volume knob (left) and sounder (right), front wall",[(184,200,224.8,240.3,54,70),(209,223,223.8,240.3,55,69)],SK),
("4 battery feedthroughs, right wall, 60 mm up",[(227.8,240.3,y-2.5,y+2.5,57.5,62.5) for y in(24,38,52,66)],N)]
BOSS=[(0,7,0,7),(233.3,L,0,7),(0,7,233.3,L),(233.3,L,233.3,L),(113,127,0,6.8),(113,127,233.5,L),(0,6.8,113,127),(233.5,L,113,127)]
def ov(a,b): return all(a[2*q]<b[2*q+1]-.01 and b[2*q]<a[2*q+1]-.01 for q in range(3))
def inp(x,y):
    c=False
    for i in range(len(B)):
        (a,b),(d,e)=B[i],B[i-1]
        if (b>y)!=(e>y) and x<(d-a)*(y-b)/(e-b)+a:c=not c
    return c
def check(P):
    out=[];F=[(n,b) for n,bs,_ in P for b in bs]
    for n,b in F:
        if b[0]<0 or b[2]<0 or b[1]>L+.01 or b[3]>W+.01 or b[5]>90: out.append(n+": outside the box or above 90 mm")
        for q in BOSS:
            if ov(b,q+(0,H)): out.append(n+": hits a boss")
        if b[4]<17.6 and b[5]>15 and any(inp(b[0]+(b[1]-b[0])*i/60,b[2]+(b[3]-b[2])*j/60) for i in range(61) for j in range(61)) : out.append(n+": hits the board")
    for i,(n,a) in enumerate(F):
        for m,b in F[i+1:]:
            if n!=m and ov(a,b): out.append(n+" x "+m)
    return out
A=abs(sum(B[i][0]*B[(i+1)%len(B)][1]-B[(i+1)%len(B)][0]*B[i][1] for i in range(len(B))))/2
over=[n for n,bs,_ in P for b in bs if b[4]>=17.6 and inp((b[0]+b[1])/2,(b[2]+b[3])/2)]
print("board %.0f mm2"%A,"| clashes:",check(P),"| planted clash found:",check(P+[("test",[(60,80,30,40,20,30)],N)])!=[],"| above the board:",sorted(set(over)))
fig=plt.figure(figsize=(17,12.5),facecolor=PA)
a=fig.add_axes([.03,.27,.94,.67]);a.set_facecolor(PA);a.set_aspect("equal")
a.add_patch(Rectangle((-2.5,-2.5),L+5,W+5,fc="none",ec=N,lw=1));a.add_patch(Rectangle((0,0),L,W,fc="#FFFFFF",ec=N,lw=1.3))
for q in BOSS:a.add_patch(Rectangle((q[0],q[2]),q[1]-q[0],q[3]-q[2],fc=HA,ec="none"))
a.add_patch(Polygon(B,fc="none",ec=TE,lw=2,hatch=".."))
for i,(n,bs,c) in enumerate(P,1):
    for k,b in enumerate(bs):
        foot=b[5]<=13 and b[4]>=10
        a.add_patch(Rectangle((b[0],b[2]),b[1]-b[0],b[3]-b[2],fc="none" if c is None or foot else c,ec=N,lw=.8,ls="--" if c is None or foot else "-",zorder=3))
        w,h=b[1]-b[0],b[3]-b[2]
        if foot:continue
        small=min(w,h)<7
        x,y=(b[0]+b[1])/2,(b[2]+b[3])/2
        if n.startswith("Wall"):y=190;x+=6
        elif n.startswith("Heat"):x=150;y-=5
        elif n.startswith("2 pass"):y+=6.5
        elif n.startswith("4 batt"):x-=9
        elif n.startswith("Encoder plug"):y=30;x+=3
        a.text(x,y,str(i),ha="center",va="center",fontsize=9.5 if small else 11,weight="bold",color=N if small or c in(None,SK) else "white",zorder=5,bbox=dict(fc="white",ec="none",pad=.6) if small else None)
a.plot([26,26],[-9,14],color=MG,lw=4,zorder=2);a.plot([26,26],[78,W+9],color=MG,lw=4,zorder=2.5)
a.text(30,-8.5,"inlet, from the bottle",fontsize=9,color=IN,va="center");a.text(30,W+7.5,"to the spout",fontsize=9,color=IN,va="center")
a.annotate("",(-7,72),(-7,20),arrowprops=dict(arrowstyle="->",color=MG,lw=2));a.text(-10,46,"flow over the top\n(clockwise from the front)",rotation=90,fontsize=8.5,color=IN,ha="right",va="center")
a.text(140,160,"BOARD  175 x 138 mm, one notch",fontsize=13,color=TE,weight="bold",ha="center",bbox=dict(fc="white",ec="none"))
a.add_patch(Rectangle((275,14),206,131,fc="#FFFFFF",ec=N,lw=1))
for x in(279,382):
    a.add_patch(Rectangle((x,19),95,121,fc=SL,ec=N));a.text(x+47.5,80,"pack PB-S98S\n95 x 121 x 59\non its V-mount plate,\n10 A fuse at the plate",ha="center",va="center",color="white",fontsize=9)
for y in(38,52):a.plot([242.8,275],[y,y],color=N,lw=2)
a.text(275,11,"Pack carrier: a separate 3 mm plate, 206 x 131 mm, beside the box or on the shelf.\nEach pack has its own twisted pair, at most 0.3 m, in one braid bonded to the wall.",fontsize=9.5,color=IN,va="bottom")
s=fig.add_axes([.555,.29,.40,.225]);s.set_facecolor(PA);s.set_aspect("equal");s.add_patch(Rectangle((0,0),L,H,fc="#FFFFFF",ec=N,lw=1.3));s.add_patch(Rectangle((1,8),238,2,fc=N));s.add_patch(Rectangle((52,16),175,1.6,fc=TE,zorder=6))
for i,(n,bs,c) in enumerate(P,1):
    if n.startswith(("Volume","2200","Drain","2 pass","Fiber","Buttons","Heat","4 batt","Air","Outlet","Inlet")):continue
    for b in bs[:1]:
        s.add_patch(Rectangle((b[0],b[4]),b[1]-b[0],b[5]-b[4],fc=c or "none",ec=N,lw=.8,ls="-" if c else "--",zorder=3))
        if b[1]-b[0]>7:s.text((b[0]+b[1])/2,(b[4]+b[5])/2,str(i),ha="center",va="center",fontsize=9,weight="bold",color=N if c in(None,SK) else "white",zorder=5)
s.plot([-6,L+6],[96.3,96.3],color=HA,ls=":");s.plot([4.5,69.5],[42.6,42.6],color="white",lw=.8,ls="-.",zorder=7)
s.set_xlim(-8,L+8);s.set_ylim(0,100);s.set_title("Section through the pump and motor, seen from the rear wall; height in mm",fontsize=9.5,color=IN,loc="left");s.tick_params(labelsize=7.5,colors=GR)
a.set_xlim(-24,490);a.set_ylim(W+14,-14);a.tick_params(labelsize=8,colors=GR);a.set_title("Hammond 1550N, inside 240.3 x 240.3 x 96.3 mm, top view with the lid off; X and Y in mm",fontsize=11.5,color=IN,loc="left")
for i,(n,_,_) in enumerate(P):fig.text(.035+.315*(i//6),.225-.026*(i%6),f"{i+1}  {n}",fontsize=10.5,color=IN)
fig.text(.035,.052,"Grey: the box's screw bosses. Dashed: feet under the board, and free space. Buttons stand 36 mm above the board, so only low parts go under them.",fontsize=9.5,color=IN)
fig.text(.035,.03,"From makers' drawings: box, head, motor, encoder, resistors, packs, button holes. Button depth: 19.1 at most behind the wall, 30 with wires. Assumed: union, gland, sensor place, tube slope, plate height as in today's box.",fontsize=9.5,color=GR)
fig.text(.035,.965,"Fast reward pump: floor plan",fontsize=16,color=IN,weight="bold")
fig.savefig("floorplan.png",dpi=105,facecolor=PA);fig.savefig("floorplan.pdf",facecolor=PA)
