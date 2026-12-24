"""Kiosk rules against the final pump: rest 50 ms after 16, standstill 45 ms, confirm sharp. Reviewer's closed-loop sender, parameters changed only."""
import pathlib
s=(pathlib.Path(__file__).parent/'kiosk_model.py').read_text().split("if __name__")[0]
s=s.replace("t-tstop>=.1-1e-9","t-tstop>=.045-1e-9").replace("mn=.028","mn=MN").replace("RM=.070","RM=.070\nMN=.030").replace("cnt==sent and t-lastcnt>.12","cnt==sent and t-lastcnt>.08")
s=s.replace("pos-lag>=50*(given+1)-1.","pos-lag>=50*(given+1)-.02").replace("lag=np.random.random()*.9","lag=0.").replace("lim=.25 if rule==0 else .30","lim=.30").replace("ok=mn<=darklen<=.25","ok=mn<=darklen<=.30")
for MN,LM in ((.028,.012),(.030,.018),(.030,.015)):
    t=s.replace("MN=.030",f"MN={MN}").replace("s,.012,0.)",f"s,{LM},0.)").replace("rng.uniform(.012,.022)",f"rng.uniform({LM},.022)").replace("cache=True","")
    g={};exec(t,g);print("dark>=",MN,"light>=",LM)
    for i,nm in enumerate(('none','lost pulse','doubled pulse','false light','dark flicker','real stall')): print("  ",nm,g['camp'](2,.05,i,n=1200),flush=True)
