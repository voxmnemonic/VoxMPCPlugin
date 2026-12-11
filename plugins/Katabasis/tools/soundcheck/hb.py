import math, numpy as np, sys
def ipowp(x,n): return x**n
def acc_num(q, order, c):
    i=0; j=1; acc=0.0
    while True:
        t = q**(i*(i+1)) * math.sin((i*2+1)*c*math.pi/order) * j
        acc += t; j=-j; i+=1
        if abs(t) <= 1e-100: break
    return acc
def acc_den(q, order, c):
    i=1; j=-1; acc=0.0
    while True:
        t = q**(i*i) * math.cos(i*2*c*math.pi/order) * j
        acc += t; j=-j; i+=1
        if abs(t) <= 1e-100: break
    return acc
def design(n, tbw):
    k = math.tan((1-tbw*2)*math.pi/4); k*=k
    kk = (1-k*k)**0.25
    e = 0.5*(1-kk)/(1+kk); e2=e*e; e4=e2*e2
    q = e*(1+e4*(2+e4*(15+150*e4)))
    order = n*2+1
    co=[]
    for idx in range(n):
        c=idx+1
        num = acc_num(q,order,c)*q**0.25
        den = acc_den(q,order,c)+0.5
        ww=num/den; w2=ww*ww
        x = math.sqrt((1-w2*k)*(1-w2/k))/(1+w2)
        co.append((1-x)/(1+x))
    return co
def resp(co, w):
    # H(z) = 0.5*(A0(z^2) + z^-1 A1(z^2)); even coefs path0, odd path1
    z = np.exp(1j*w)
    z2 = z*z
    def ap(a): return (a + 1/z2)/(1 + a/z2)
    A0 = np.ones_like(z); A1=np.ones_like(z)
    for i,a in enumerate(co):
        if i%2==0: A0 = A0*ap(a)
        else: A1 = A1*ap(a)
    return 0.5*(A0 + A1/z)
if __name__=="__main__":
 for n,tbw in [(int(sys.argv[1]), float(sys.argv[2]))] if len(sys.argv)>2 else [(12,0.035),(8,0.08),(4,0.2)]:
     co = design(n,tbw)
     w = np.linspace(0.001, np.pi-0.001, 20000)
     H = resp(co,w); m=20*np.log10(np.abs(H)+1e-30)
     pb = w < (0.5-tbw)*np.pi; sb = w > (0.5+tbw)*np.pi
     print(n, tbw, 'passband ripple dB', m[pb].min(), m[pb].max(), 'stopband max dB', m[sb].max())
     print('  {' + ', '.join('%.12ff'%c for c in co) + '}')
