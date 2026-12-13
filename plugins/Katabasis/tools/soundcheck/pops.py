# Pops: for each switch/knob move, the peak of the output's >7 kHz content in the 60 ms after the
# event, relative to the 300 ms before it (input: a 220 Hz sine, drives off, so a clean
# transition adds no HF). Anything above ~+10 dB is a discontinuity you can hear.
import numpy as np, subprocess, sys
from scipy.io import wavfile
from scipy.signal import butter, sosfilt
sr=44100
BIN=sys.argv[1] if len(sys.argv)>1 else 'new'
t=np.arange(sr*9)/sr; np.asarray(0.3*np.sin(2*np.pi*220*t),np.float32).tofile('/tmp/kbtest/sine220.raw')
sos=butter(6,7000,btype='high',fs=sr,output='sos')
D=['1=100','6=0','31=0','23=0']           # mix 100, velvet 0, crypt 0, echo 0
CR=['31=50']                              # crypt return 50 %
cases={
 'crypt mix 0->50 (Maw)':      (D+['@3:31=50','@6:31=0'],[3,6]),
 'crypt mix 0->50 (Crypt eng)':(D+['71=0','@3:31=50','@6:31=0'],[3,6]),
 'crypt summon off/on':        (D+CR+['@3:84=0','@3.3:84=1','@6:84=0','@8:84=1'],[3,3.3,6,8]),
 'engine Maw->Crypt->Maw':     (D+CR+['@3:71=0','@6:71=1'],[3,6]),
 'freeze on/off (Crypt)':      (D+CR+['71=0','@3:40=1','@6:40=0'],[3,6]),
 'freeze on/off (Maw)':        (D+CR+['@3:40=1','@6:40=0'],[3,6]),
 'maw regen 40->90->40':       (D+CR+['@3:73=90','@6:73=40'],[3,6]),
 'maw node clean->fall->rise': (D+CR+['@3:77=2','@6:77=3'],[3,6]),
 'maw time 220->900 blend':    (D+CR+['@3:74=900','@6:74=220'],[3,6]),
 'dark tail 0->100 (Maw hall)':(D+CR+['36=0','@3:36=100','@6:36=0'],[3,6]),
 'echo mix 0->50':             (D+['@3:23=50','@6:23=0'],[3,6]),
 'echo summon off/on':         (D+['23=50','@3:83=0','@3.2:83=1','@6:83=0','@8:83=1'],[3,3.2,6,8]),
 'drive summon off/on':        (D+['6=60','@3:81=0','@6:81=1'],[3,6]),
 'velvet stage off/on':        (D+['6=60','@3:87=0','@6:87=1'],[3,6]),
 'ghosts summon off/on':       (D+['15=80','19=60','@3:82=0','@6:82=1'],[3,6]),
 'double 0->100':              (D+['@3:15=100','@6:15=0'],[3,6]),
 'pan summon (sine)':          (D+['66=1','@3:86=0','@6:86=1'],[3,6]),
 'haunt summon (orbit)':       (D+['23=40','41=1','@3:85=0','@6:85=1'],[3,6]),
 'throw on/off':               (D+['31=20','23=20','@3:45=1','@6:45=0'],[3,6]),
 'route series->split':        (D+['6=40','9=40','12=40','@3:4=2','@6:4=0'],[3,6]),
}
hp=None
worst=[]
for name,(p,evs) in cases.items():
    subprocess.run([f'/tmp/kbtest/{BIN}','/tmp/kbtest/sine220.raw','/tmp/kbtest/_p.wav']+p,check=True,capture_output=True)
    y=wavfile.read('/tmp/kbtest/_p.wav')[1].astype(float)
    h=np.abs(sosfilt(sos,y[:,0]))+np.abs(sosfilt(sos,y[:,1]))
    res=[]
    for e in evs:
        i=int(e*sr); before=h[i-int(0.3*sr):i-int(0.01*sr)].max()+1e-7; after=h[i:i+int(0.06*sr)].max()
        res.append((20*np.log10(after/before), 20*np.log10(after+1e-9)))
    worst.append(max(r[0] for r in res if r[1] > -80) if any(r[1] > -80 for r in res) else -99)
    print(f'{name:30s} '+'  '.join(f'{r[0]:+6.1f} ({r[1]:5.0f})' for r in res))
print('worst audible jump (events whose HF exceeds -80 dBFS) %+.1f dB'%max(worst))
