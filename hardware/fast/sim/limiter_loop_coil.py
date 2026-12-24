"""As limiter_loop.py, but with the real load: coil L+R, iron loss Rp across it, snubber Rsn+Csn across the coil, 5 k. This is the case that matters."""
import limiter_loop as ac
from limiter_loop import T,B,H,QM
import subprocess
ac.T=T.replace("Lc vd dd {lc}\n","Lc vd z {L}m\nRc z dd {R}\nRp vd dd {rp}\nRsn vd w {rsn}\nCsn w dd {csn}\nCrt dd 0 .5n\nCsw vd 0 1u\n").replace("1u\n","1u\n",1).replace("tran 20n 600u 0 20n","tran 50n 2m 0 50n").replace("from=200u to=600u","from=200u to=2m").replace("from=230u to=250u","from=300u to=500u").replace("from=500u to=600u","from=1.8m to=2m").replace("60 1k","60 100").replace("AT=1k","AT=100")
D=dict(L=1.2,R=.5,rp=5e3,rsn=33,csn='1u',vds=9)
def run(n,**k):ac.run(n,**{**D,**k})
if __name__=='__main__':
    print("ripple columns: 100-300 us after the disturbance, and 1.6-1.8 ms after")
    run('no snubber, 5k iron loss',rsn=1e6,csn='1p')
    run('no snubber, 500 ohm iron loss',rsn=1e6,csn='1p',rp=500)
    run('33 ohm + 1 uF');run('33 + 1u, L 1.44',L=1.44);run('33 + 1u, caps x2',cgs=15.4,cgd=12);run('33 + 1u, vds 14',vds=14);run('33 + 1u, vds 5.5',vds=5.5)
    for r,c in((33,'2.2u'),(33,'4.7u'),(22,'2.2u'),(15,'4.7u'),(10,'4.7u'),(47,'1u')):run(f'{r} ohm + {c}',rsn=r,csn=c)
    run('no snubber, Rpu.. base 1k',rsn=1e6,csn='1p',rb=1000)
