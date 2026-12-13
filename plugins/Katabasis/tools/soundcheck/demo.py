import numpy as np, subprocess
from scipy.io import wavfile
presets={
 'Velvet_Ghost':[],
 'Descent':'6=40 15=35 19=20 23=25 31=35 33=7 36=70 37=35 41=1 42=0.08',
 'Radio_Seance':'4=0 6=20 12=65 13=40 5=80 23=30 30=2 27=30 31=15 41=2 42=1.5',
 'Choir_Of_One':'6=15 15=70 16=16 19=45 21=55 31=35 32=80 33=5 41=3 43=70',
 'Broken_Megaphone':'4=2 6=50 9=55 12=70 5=100 3=250 11=2 14=2 23=20 30=0 31=10',
 'Abyss_Hymn':'6=10 15=40 31=55 32=100 33=14 36=100 37=70 35=60 41=1 42=0.04',
}
for name,p in presets.items():
    p=p.split() if isinstance(p,str) else p
    r={}
    for b in ['old','new']:
        out=f'/tmp/kbtest/demo/{name}_{b}.wav'
        subprocess.run([f'/tmp/kbtest/{b}','/tmp/kbtest/voice.raw','/tmp/kbtest/_d.wav']+p,check=True,capture_output=True)
        sr,y=wavfile.read('/tmp/kbtest/_d.wav')
        r[b]=20*np.log10(np.sqrt(np.mean(y**2)))
        wavfile.write(out,sr,(np.clip(y,-1,1)*32767).astype(np.int16))
    print(f'{name:18s} rms old {r["old"]:6.1f}  new {r["new"]:6.1f}  diff {r["new"]-r["old"]:+.1f} dB')
