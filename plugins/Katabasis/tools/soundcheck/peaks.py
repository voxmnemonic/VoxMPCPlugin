import numpy as np, subprocess, sys
from scipy.signal.windows import blackmanharris
from scipy.io import wavfile
sr=44100
binary, inp, f0 = sys.argv[1], sys.argv[2], float(sys.argv[3]); params=sys.argv[4:]
subprocess.run(['/tmp/kbtest/'+binary,'/tmp/kbtest/'+inp,'/tmp/kbtest/_p.wav']+params,check=True,stderr=subprocess.DEVNULL)
y=wavfile.read('/tmp/kbtest/_p.wav')[1][:,0].astype(float)
seg=y[sr:sr+65536]; Y=20*np.log10(np.abs(np.fft.rfft(seg*blackmanharris(len(seg))))+1e-9); fr=np.fft.rfftfreq(len(seg),1/sr)
Y-=Y.max()
idx=[i for i in range(2,len(Y)-2) if Y[i]>Y[i-1] and Y[i]>=Y[i+1] and Y[i]>-80 and fr[i]<20000]
for i in sorted(idx,key=lambda i:-Y[i])[:25]:
    h=fr[i]/f0; print(f'{fr[i]:8.1f} Hz {Y[i]:6.1f} dB  harmonic#{h:6.2f}')
