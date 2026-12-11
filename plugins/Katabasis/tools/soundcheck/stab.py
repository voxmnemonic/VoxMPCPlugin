import numpy as np, subprocess
from scipy.io import wavfile
sr=44100
def run(b,params,inp='burst60.raw'):
    r=subprocess.run(['/tmp/kbtest/'+b,'/tmp/kbtest/'+inp,'/tmp/kbtest/_s.wav']+params,check=True,capture_output=True,text=True)
    return wavfile.read('/tmp/kbtest/_s.wav')[1].astype(float), r.stderr.strip()
cases={
 'abyss max, decay 20, dark 100':['1=100','6=0','31=100','33=20','36=100','37=100','38=100','32=100'],
 'freeze after burst':['1=100','6=0','31=100','40=1','33=20'],
 'echo fb 95 pingpong wobble':['1=100','6=0','31=0','23=100','26=95','28=100','24=0','25=900'],
 'echo fb 95 scatter dark':['1=100','6=0','31=0','23=100','26=95','30=2','27=0'],
 'everything max':['1=100','6=100','9=100','12=100','15=100','19=100','23=100','26=95','31=100','33=20','36=100','37=100','38=100','41=2'],
}
for name,p in cases.items():
    y,info=run('new',p)
    rms=[20*np.log10(np.sqrt(np.mean(y[int(t*sr):int((t+1)*sr)]**2))+1e-12) for t in [0,1,5,10,20,40,58]]
    print(f'{name:32s} peak {np.abs(y).max():.3f} nan {np.isnan(y).any()}  rms@0,1,5,10,20,40,58s:',' '.join(f'{v:6.1f}' for v in rms),' |',info)
