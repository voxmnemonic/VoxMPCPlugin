"""Checks for the Maw engine (Engine = Maw): stability at runaway Regen, Freeze, decay
behaviour, clicks on engine switches and Time changes, and that the default sound
is unchanged against the reference build. Run after run.sh has built /tmp/kbtest/{new,old}."""
import numpy as np, subprocess
from scipy.io import wavfile
sr = 44100
ENG, DENSE, REGEN, TIME, SYNC, TONE, NODE, LFO, LRATE, MOVE = range(71, 81)
BASE = ['1=100', '6=0', '31=100', f'{ENG}=1']   # wet-heavy, no drive, Maw on


def run(b, params, inp='burst60.raw'):
    r = subprocess.run(['/tmp/kbtest/' + b, '/tmp/kbtest/' + inp, '/tmp/kbtest/_m.wav'] + params,
                       check=True, capture_output=True, text=True)
    return wavfile.read('/tmp/kbtest/_m.wav')[1].astype(float), r.stderr.strip()


def rms(y, t0, t1):
    s = y[int(t0 * sr):int(t1 * sr)]
    return 20 * np.log10(np.sqrt(np.mean(s ** 2)) + 1e-12)


print('== default sound unchanged (Engine = Crypt)')
a, _ = run('old', [], 'voice.raw'); b, _ = run('new', [], 'voice.raw')
print(f'max |new - old| = {np.abs(a - b).max():.2e}')

print('== 60 s runs (noise burst, then silence)')
cases = {}
for node, nn in enumerate(['Clean', 'Grit', 'Fall', 'Rise']):
    for dense in (0, 60, 100):
        cases[f'{nn:5s} regen 100 dense {dense:3d}'] = [f'{NODE}={node}', f'{REGEN}=100', f'{DENSE}={dense}']
cases['Clean regen 100 time 5 ms'] = [f'{REGEN}=100', f'{TIME}=5', f'{DENSE}=100']
cases['Clean regen 100 time 2 s lfo -100'] = [f'{REGEN}=100', f'{TIME}=2000', f'{LFO}=-100', f'{LRATE}=10']
cases['Grit regen 100 tone +100'] = [f'{NODE}=1', f'{REGEN}=100', f'{TONE}=100']
cases['Fall regen 100 tone -100 lfo 100'] = [f'{NODE}=2', f'{REGEN}=100', f'{TONE}=-100', f'{LFO}=100', f'{LRATE}=10']
cases['Clean regen 60 (endless)'] = [f'{REGEN}=60']
cases['Clean regen 40 (decays)'] = [f'{REGEN}=40']
cases['Freeze at 1 s, after the burst'] = [f'{REGEN}=40', '@1.0:40=1']
cases['Freeze at 1 s, Rise, lfo 100'] = [f'{NODE}=3', f'{REGEN}=90', f'{LFO}=100', '@1.0:40=1']
for name, p in cases.items():
    y, info = run('new', BASE + p)
    lv = ' '.join(f'{rms(y, t, t + 1):6.1f}' for t in [0, 1, 5, 10, 20, 40, 58])
    print(f'{name:36s} peak {np.abs(y).max():.3f} nan {np.isnan(y).any()!s:5s} rms@0,1,5,10,20,40,58s: {lv} | {info}')

print('== clicks (largest 2nd difference within 50 ms of a change vs the quiet run)')
def click(params, at):
    y, _ = run('new', params, 'voice.raw')
    d = np.abs(np.diff(y[:, 0], 2))
    i = int(at * sr)
    return d[i - 200:i + int(0.05 * sr)].max(), np.median(d[int(0.2 * sr):]) + 1e-9
for name, p, at in [
        ('engine Crypt -> Maw', [f'@2.5:{ENG}=1'], 2.5),
        ('engine Maw -> Crypt', [f'{ENG}=1', f'@2.5:{ENG}=0'], 2.5),
        ('time 220 -> 900 Blend', [f'{ENG}=1', f'@2.5:{TIME}=900'], 2.5),
        ('time 220 -> 900 Glide', [f'{ENG}=1', f'{MOVE}=1', f'@2.5:{TIME}=900'], 2.5),
        ('time 220 -> 900 Jump', [f'{ENG}=1', f'{MOVE}=2', f'@2.5:{TIME}=900'], 2.5),
        ('node Clean -> Fall', [f'{ENG}=1', f'{REGEN}=60', f'@2.5:{NODE}=2'], 2.5)]:
    y0, _ = run('new', ['31=60'] + [q for q in p if not q.startswith('@')], 'voice.raw')
    pk, med = click(['31=60'] + p, at)
    ref = np.abs(np.diff(y0[:, 0], 2))[int(at * sr) - 200:int(at * sr) + int(0.05 * sr)].max()
    print(f'{name:26s} near change {pk:.4f}  same span without the change {ref:.4f}  ratio {pk / max(ref, 1e-9):.2f}')

print('== CPU (voice, Maw, everything on)')
_, info = run('new', BASE + [f'{NODE}=2', f'{REGEN}=80', f'{LFO}=60', f'{TONE}=-40', '15=60', '19=50', '23=50'], 'voice.raw')
print(info)
_, info = run('new', ['31=60'], 'voice.raw'); print('Crypt default:', info)
