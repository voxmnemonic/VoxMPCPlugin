import numpy as np, subprocess
from scipy.io import wavfile
from scipy.signal import butter, sosfilt
sr=44100
t=np.arange(sr*8)/sr; np.asarray(0.3*np.sin(2*np.pi*220*t),np.float32).tofile('/tmp/kbtest/sine220.raw')
sos=butter(4,7000,btype='high',fs=sr,output='sos')
def run(b,p):
    subprocess.run(['/tmp/kbtest/'+b,'/tmp/kbtest/sine220.raw','/tmp/kbtest/_c.wav']+p,check=True,capture_output=True)
    y=wavfile.read('/tmp/kbtest/_c.wav')[1].astype(float); return y
cases={
 'crypt size 0->100':['6=0','31=60','@4:32=100'],
 'crypt predelay 0->250':['6=0','31=60','34=0','@4:34=250'],
 'freeze on/off':['6=0','31=60','@3:40=1','@5:40=0'],
 'echo time 100->900 free':['6=0','31=0','23=60','24=0','25=100','@4:25=900'],
 'echo sync change':['6=0','31=0','23=60','@4:24=3'],
 'echo mode switch':['6=0','31=0','23=60','@4:30=0','@5:30=2'],
 'route series->split':['6=40','9=40','12=40','31=0','@4:4=2'],
 'velvet 0->100':['6=0','31=0','@4:6=100'],
 'double on':['6=0','31=0','@4:15=100'],
 'chorus on':['6=0','31=0','@4:19=100'],
 'throw on/off':['6=0','31=20','23=20','@3:45=1','@5:45=0'],
 'mix 100->40':['6=30','31=30','@4:1=40'],
}
for name,p in cases.items():
    for b in ['old','new']:
        y=run(b,['1=100']+p)[:,0]
        h=np.abs(sosfilt(sos,y)); w=int(0.005*sr)
        blocks=h[:len(h)//w*w].reshape(-1,w).max(1)
        base=np.median(blocks[int(1.0*sr/w):])+1e-9
        bb=blocks[int(1*sr/w):]; i=bb.argmax()
        print(f'{name:26s} {b}: worst HF block {20*np.log10(bb.max()+1e-9):6.1f} dBFS at {1+i*w/sr:5.2f}s; 90th pct after 6s {20*np.log10(np.percentile(blocks[int(6*sr/w):],90)+1e-9):6.1f} dBFS')
