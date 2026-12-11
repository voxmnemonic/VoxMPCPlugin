import numpy as np, subprocess, sys
from scipy.signal.windows import blackmanharris
from scipy.io import wavfile
sr=44100
def run(binary, inp, params):
    out='/tmp/kbtest/_a.wav'
    subprocess.run(['/tmp/kbtest/'+binary, '/tmp/kbtest/'+inp, out]+params, check=True, stderr=subprocess.DEVNULL)
    return wavfile.read(out)[1][:,0].astype(float)
def alias_db(y, f0):
    seg=y[sr:sr+65536]; w=blackmanharris(len(seg)); Y=np.abs(np.fft.rfft(seg*w))**2
    fr=np.fft.rfftfreq(len(seg),1/sr)
    harm=np.zeros_like(fr,bool)
    for k in range(1,int(20000/f0)+1): harm |= np.abs(fr-k*f0)<12
    band=(fr>40)&(fr<20000)
    return 10*np.log10(Y[band&~harm].sum()/Y[band&harm].sum())
base=['1=100','31=0','5=100']
cases={'Velvet 100':['6=100'],'Rust 100':['6=0','9=100','10=100'],'Wire 100':['6=0','12=100'],'All series 70':['6=70','9=70','12=70','10=100','13=100']}
for name,p in cases.items():
    for f in [1000,3700,7300]:
        a=alias_db(run('old',f'sine{f}.raw',base+p),f); b=alias_db(run('new',f'sine{f}.raw',base+p),f)
        print(f'{name:14s} {f:5d} Hz  alias/harmonic energy: old {a:7.1f} dB   new {b:7.1f} dB')
