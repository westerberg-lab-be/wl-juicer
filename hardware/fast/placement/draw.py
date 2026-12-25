"""Draws trial.json, which place.py writes, as placement.png."""
import os;os.chdir(os.path.dirname(os.path.abspath(__file__)))
import json,matplotlib;matplotlib.use("Agg");import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle,Polygon
d=json.load(open('trial.json'));C={'bracket':'#030711','sense A':'#C9187B','sense B':'#C9187B','phase fuses':'#452D81','drive A':'#C9187B','drive B':'#C9187B','power':'#452D81','5 V chips':'#452D81','5 V ports':'#452D81','both must agree':'#12A5A1','FPGA':'#67B2EA','microcontroller':'#6F809A','sound':'#030711','series resistors':'#452D81','panel':'#55606F','fiber':'#0A6E6B','second pull-ups':'#C9187B','port':'#0A6E6B','hole':'#8894A6'}
f,a=plt.subplots(figsize=(14,11.4),facecolor='#FAF8F3');a.set_facecolor('#FAF8F3')
a.add_patch(Polygon([(0,0),(175,0),(175,138),(75.5,138),(75.5,130),(60.5,130),(60.5,138),(0,138)],fc='white',ec='#030711',lw=1.5))
for g,c,h,m,_ in d:
    a.add_patch(Rectangle(c[:2],c[2]-c[0],c[3]-c[1],fc=C[g],ec='white',lw=.4))
    if m and (c[2]-c[0])*(c[3]-c[1])>55:a.text((c[0]+c[2])/2,(c[1]+c[3])/2,m.replace(', ',',\n'),fontsize=6.8,color='#030711' if g in('FPGA','both must agree') else 'white',ha='center',va='center',rotation=90 if c[3]-c[1]>1.5*(c[2]-c[0]) else 0)
for x in(1,21,41,81,105):a.add_patch(Rectangle((x,109.4),18,28.6,fc='none',ec='#C9187B',ls='--',lw=1))
a.add_patch(Rectangle((24,0),152,7.4,fc='none',ec='#452D81',ls='--'))
for i,(n,c) in enumerate([(n,c) for n,c in C.items() if n not in('5 V chips','5 V ports','drive B','sense A','sense B','phase fuses','hole','series resistors','second pull-ups')]):a.text(2+i*17.3,147,n,color=c,fontsize=9.5,weight='bold')
a.text(0,-13,'Placement trial: real KiCad footprints on the 175 x 138 mm board',fontsize=15,weight='bold',color='#16202E');a.text(0,-9.5,'Seen from above, front wall below. Dashed magenta: buttons 36 mm above the board. Dashed violet: heat bracket\'s foot under the board.',fontsize=10,color='#55606F')
a.set_xlim(-3,178);a.set_ylim(150,-17);a.set_aspect('equal');a.set_xlabel('mm');f.tight_layout();f.savefig('placement.png',dpi=95,facecolor='#FAF8F3')
