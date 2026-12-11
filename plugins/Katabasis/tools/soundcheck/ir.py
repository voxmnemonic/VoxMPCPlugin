import numpy as np, subprocess, sys
from scipy.io import wavfile
from scipy.signal import butter, sosfilt
sr=44100
def run(binary, params, inp='impulse.raw'):
    subprocess.run(['/tmp/kbtest/'+binary,'/tmp/kbtest/'+inp,'/tmp/kbtest/_ir.wav']+params,check=True,stderr=subprocess.DEVNULL)
    y=wavfile.read('/tmp/kbtest/_ir.wav')[1].astype(float); return y
def t60(x):
    e=np.cumsum((x**2)[::-1])[::-1]; e/=e[0]+1e-30; edb=10*np.log10(e+1e-30)
    i5=np.argmax(edb<-5); i25=np.argmax(edb<-25)
    if i25<=i5: return float('nan')
    return 3*(i25-i5)/sr
def ned(x, win=int(0.02*sr)):  # normalized echo density (Abel & Huang)
    out=[]
    for t in [0.01,0.03,0.06,0.1,0.2]:
        i=int(t*sr); s=x[i:i+win]; sd=s.std()+1e-30
        out.append(np.mean(np.abs(s)>sd)/0.3173)
    return out
def analyse(binary, params, label):
    y=run(binary, params); wet=y[200:,:]   # skip the dry impulse at 100
    L=wet[:,0]; R=wet[:,1]
    bands={'125':(88,177),'500':(354,707),'2k':(1414,2828),'8k':(5657,11314)}
    s=f'{label:28s} T60:'
    for k,(a,b) in bands.items():
        sos=butter(4,[a,b],btype='band',fs=sr,output='sos'); s+=f' {k}={t60(sosfilt(sos,L)):.2f}'
    corr=np.corrcoef(L[sr//10:sr*2],R[sr//10:sr*2])[0,1]
    s+=f' | L/R corr {corr:+.2f} | energy {10*np.log10((L**2).sum()+(R**2).sum()):.1f} dB'
    s+=' | NED '+' '.join(f'{v:.2f}' for v in ned(L))
    print(s)
P=['1=100','6=0','31=100','34=0']
for label,extra in [('default (3.5 s, dark 30)',[]),('dark 0',['36=0']),('dark 100',['36=100']),('damp 0 dark 0',['35=0','36=0']),('size 0 decay 1',['32=0','33=1']),('decay 10 size 100',['32=100','33=10'])]:
    for b in ['old','new']: analyse(b,P+extra,f'{b} {label}')
print('late spectral centroid (Hz) of the wet tail, 0.3-0.8 s vs 2-3 s:')
for b in ['old','new']:
    for d in ['0','100']:
        y=run(b,P+['36='+d,'33=6'])[200:,0]
        def cen(a,b_):
            s=y[int(a*sr):int(b_*sr)]; Y=np.abs(np.fft.rfft(s))**2; f=np.fft.rfftfreq(len(s),1/sr); return (Y*f).sum()/Y.sum()
        print(f'  {b} dark {d:3s}: {cen(0.3,0.8):6.0f} -> {cen(2,3):6.0f}')
