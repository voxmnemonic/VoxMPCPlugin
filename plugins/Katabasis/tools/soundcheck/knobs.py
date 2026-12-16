# Knob sweeps: each continuous knob moved min->max->min in 10 ms steps (like a Q-Link turn) over a
# steady 220 Hz sine; reports the worst HF crest (peak / local RMS of >7 kHz) during the sweep vs.
# the same measure on the held signal before it. Big positive numbers = zipper / crackle.
import numpy as np, subprocess, sys
from scipy.io import wavfile
from scipy.signal import butter, sosfilt
sr=44100; BIN='/tmp/kbtest/'+(sys.argv[1] if len(sys.argv)>1 else 'new')
t=np.arange(sr*7)/sr; np.asarray(0.3*np.sin(2*np.pi*220*t),np.float32).tofile('/tmp/kbtest/s220.raw')
sos=butter(6,7000,btype='high',fs=sr,output='sos')
D=['1=100','6=0','31=0','23=0']
ctx={'drive':['6=60'],'dbl':['15=80'],'chr':['19=80'],'echo':['23=50'],'crypt':['31=50','71=0'],'maw':['31=50'],
     'haunt':['41=1','23=40'],'pan':['66=1'],'none':[]}
knobs=[(0,'Output',-24,6,'none'),(1,'Mix',0,100,'echo'),(2,'Input',-12,24,'drive'),(3,'Low Cut',20,600,'none'),
 (5,'Drive Mix',0,100,'drive'),(6,'Velvet',0,100,'none'),(7,'Velvet Tone',0,100,'drive'),(8,'Velvet Lvl',-24,6,'drive'),
 (9,'Rust',0,100,'none'),(10,'Rust Tone',0,100,['9=60']),(12,'Fuzz',0,100,'none'),(13,'Fuzz Tone',0,100,['12=60']),
 (15,'Double',0,100,'none'),(16,'Detune',0,30,'dbl'),(17,'Dbl Time',5,40,'dbl'),(18,'Dbl Width',0,100,'dbl'),
 (19,'Chorus',0,100,'none'),(20,'Chr Rate',0.05,5,'chr'),(21,'Chr Depth',0,100,'chr'),(22,'Chr Width',0,100,'chr'),
 (23,'Echo',0,100,'none'),(25,'Echo Time',20,2000,['23=50','24=0']),(26,'Feedback',0,95,'echo'),(27,'Echo Tone',0,100,'echo'),
 (28,'Wobble',0,100,'echo'),(29,'Duck',0,100,'echo'),(31,'Crypt',0,100,'none'),(32,'Size',0,100,'crypt'),
 (33,'Decay',0.3,20,'crypt'),(34,'Predelay',0,250,'crypt'),(35,'Damping',0,100,'crypt'),(36,'Dark Tail',0,100,'maw'),
 (37,'Abyss',0,100,'crypt'),(38,'Crypt Mod',0,100,'crypt'),(39,'Crypt Width',0,100,'crypt'),(34,'Predelay (Maw)',0,250,'maw'),
 (42,'Haunt Rate',0.02,8,'haunt'),(43,'Haunt Depth',0,100,'haunt'),(44,'Spread',0,100,'haunt'),
 (68,'Pan Rate',0.05,10,'pan'),(69,'Pan Depth',0,100,'pan'),(70,'Pan Phase',0,360,'pan'),
 (72,'Dense',0,100,'maw'),(73,'Regen',0,100,'maw'),(74,'Maw Time',5,2000,'maw'),(74,'Maw Time glide',5,2000,['31=50','80=1']),
 (74,'Maw Time jump',5,2000,['31=50','80=2']),(76,'Maw Tone',-100,100,'maw'),(78,'Maw LFO',-100,100,'maw'),(79,'LFO Rate',0.02,10,'maw')]
def crest(h):
    w=int(0.02*sr); n=len(h)//w; h=h[:n*w].reshape(n,w)
    pk=np.abs(h).max(1); rms=np.sqrt((h**2).mean(1))+1e-9
    return pk, rms
rows=[]
for idx,name,lo,hi,c in knobs:
    setup=D+(ctx[c] if isinstance(c,str) else c)
    log = lo>0 and hi/lo>50
    evs=[]
    steps=200
    for s in range(steps+1):
        f=s/steps
        v=lo*(hi/lo)**f if log else lo+(hi-lo)*f
        evs.append('@%.4f:%d=%g'%(2.0+2.0*f,idx,v)); evs.append('@%.4f:%d=%g'%(6.0-1.99*f,idx,v))
    subprocess.run([BIN,'/tmp/kbtest/s220.raw','/tmp/kbtest/_k.wav']+setup+['%d=%g'%(idx,lo)]+evs,check=True,capture_output=True)
    y=wavfile.read('/tmp/kbtest/_k.wav')[1].astype(float)
    h=np.abs(sosfilt(sos,y[:,0]))+np.abs(sosfilt(sos,y[:,1]))
    full=np.abs(y).max(1)
    # HF jump: peak HF in each 20 ms frame vs the median of the 10 frames before it
    w=int(0.02*sr); n=len(h)//w; pk=h[:n*w].reshape(n,w).max(1)
    a0,a1=int(2.0/0.02),int(6.0/0.02)
    jumps=[20*np.log10((pk[i]+1e-9)/(max(np.median(pk[i-10:i]),np.median(pk[i+1:i+11]))+3e-4)) for i in range(a0,a1)]
    j=max(jumps); at=(a0+int(np.argmax(jumps)))*0.02
    lvl=20*np.log10(pk[a0:a1].max()+1e-9)
    nan=not np.isfinite(y).all()
    rows.append((j,name,at,lvl,np.abs(y).max(),nan))
for j,name,at,lvl,mx,nan in sorted(rows,reverse=True):
    print(f'{name:18s} HF jump {j:+6.1f} dB at {at:4.2f}s  HF peak {lvl:6.1f} dBFS  out peak {mx:5.2f}{"  NaN!" if nan else ""}')
