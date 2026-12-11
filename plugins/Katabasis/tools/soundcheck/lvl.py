import numpy as np, subprocess
from scipy.io import wavfile
def lv(b,p):
    subprocess.run([f'/tmp/kbtest/{b}','/tmp/kbtest/voice.raw','/tmp/kbtest/_l.wav','1=100','31=0','5=100']+p,check=True,capture_output=True)
    y=wavfile.read('/tmp/kbtest/_l.wav')[1]; return 20*np.log10(np.sqrt(np.mean(y**2)))
for st,idx in [('vel',6),('rust',9),('wire',12)]:
    for d in [20,50,80,100]:
        p=['6=0',f'{idx}={d}'] 
        print(st,d,'old %.1f new %.1f'%(lv('old',p),lv('new',p)))
