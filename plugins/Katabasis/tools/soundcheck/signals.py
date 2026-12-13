import numpy as np
sr=44100
def save(name,x): np.asarray(x,dtype=np.float32).tofile('/tmp/kbtest/'+name)
rng=np.random.default_rng(1)
# Synthetic voice: additive harmonics with formant envelope, vibrato, phrases.
def formant_gain(f, F):
    g=np.zeros_like(f)
    for fc,bw,a in F: g += a/np.sqrt(1+((f-fc)/(bw/2))**2)
    return g
vowels=[[(700,110,1),(1220,120,.5),(2600,160,.25)],[(300,60,1),(2300,100,.4),(3000,120,.3)],[(500,80,1),(900,90,.6),(2400,120,.2)]]
dur=12.0; n=int(sr*dur); t=np.arange(n)/sr
x=np.zeros(n)
notes=[(0.3,1.6,220,0),(2.1,1.2,247,1),(3.5,2.2,196,2),(6.2,0.5,262,0),(6.9,0.5,247,1),(7.6,2.0,220,2)]
for st,ln,f0,v in notes:
    i0=int(st*sr); i1=min(n,int((st+ln)*sr)); tt=np.arange(i1-i0)/sr
    vib=1+0.012*np.sin(2*np.pi*5.5*tt)*np.clip(tt/0.4,0,1)
    ph=2*np.pi*np.cumsum(f0*vib)/sr
    env=np.clip(tt/0.03,0,1)*np.clip((ln-tt)/0.12,0,1)
    seg=np.zeros(len(tt))
    for h in range(1,int(9000/f0)):
        seg+= formant_gain(np.array([h*f0],dtype=float),vowels[v])[0]*h**-0.7*np.sin(h*ph)
    seg*=env/np.max(np.abs(seg))*0.35
    # consonant burst
    b=int(0.06*sr); nz=rng.standard_normal(b)*np.hanning(b)*0.05
    seg[:b]+=nz[:min(b,len(seg))]
    x[i0:i1]+=seg
save('voice.raw',x)
# Sines for aliasing: 2.5 s each
for f in [1000,3700,7300]:
    tt=np.arange(int(sr*2.5))/sr
    save(f'sine{f}.raw',0.3*np.sin(2*np.pi*f*tt)*np.clip(tt/0.01,0,1))
# Impulse then 25 s silence
imp=np.zeros(int(sr*25)); imp[100]=0.5; save('impulse.raw',imp)
# Noise burst then silence (stability)
nb=np.zeros(int(sr*60)); nb[:sr]=rng.standard_normal(sr)*0.2; save('burst60.raw',nb)
print('ok')
