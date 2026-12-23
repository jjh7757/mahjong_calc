# 맞춘 평면(H)으로 펴서: 벽 쪽에서 안쪽으로 훑어 처음 만나는 '세워진 손패 앞면 밑변' 을 찾는다
import sys,json,os; sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
import numpy as np
from PIL import Image,ImageDraw
from scipy.ndimage import map_coordinates
from plan import *
sys.stdout.reconfigure(encoding='utf-8')
def rect(img,H,x0=-250,x1=250,y0=150,y1=345,st=0.5):
    X,Y=np.meshgrid(np.arange(x0,x1+.01,st),np.arange(y0,y1+.01,st)); q=app(H,np.c_[X.ravel(),Y.ravel()]); a=np.asarray(img).astype(float)
    hh,ww=a.shape[:2]; ok=((q[:,0]>1)&(q[:,0]<ww-2)&(q[:,1]>1)&(q[:,1]<hh-2)).reshape(X.shape)
    return np.stack([map_coordinates(a[...,c],[q[:,1],q[:,0]],order=1,mode='nearest').reshape(X.shape) for c in range(3)],-1),ok,X[0],Y[:,0]
def bottoms(img,H,masks=(),wallmax=337,need=14):
    R,ok,xs,ys=rect(img,H); r,g,b=R[...,0],R[...,1],R[...,2]; mx,mn=R.max(-1),R.min(-1)
    felt=((np.maximum(g,b)-r)>22)&((mx-mn)>0.22*mx)&(mx>25); white=(mn>105)&((mx-mn)<0.30*mx+8)&~((r-b>42)&(r-g>16)); st=ys[1]-ys[0]; out=np.full(len(xs),np.nan); lim=np.where(ys<=wallmax)[0][-1]; n=int(need/st); m=int(3/st)
    for j in range(len(xs)):
        F=felt[:lim+1,j][::-1]; Wt=white[:lim+1,j][::-1]; O=ok[:lim+1,j][::-1]
        for i in range(m,len(F)-n):
            if O[i-m] and O[i+n] and Wt[i:i+3].all() and F[i-m-2:i-2].mean()>0.6 and F[i:i+n].mean()<0.12: out[j]=ys[lim]-i*st; break
    return xs,out,R
def linefit(xs,y,lo=-250,hi=250):
    # 가장 긴 곧은 밑변 하나: 점 둘로 직선을 세워 가까운 점이 가장 많은 것
    m=np.isfinite(y)&(xs>=lo)&(xs<=hi); X,Yv=xs[m],y[m]
    if len(X)<60: return None
    rng=np.random.default_rng(0); best=None
    for _ in range(800):
        i,j=rng.integers(0,len(X),2)
        if abs(X[i]-X[j])<30: continue
        s=(Yv[j]-Yv[i])/(X[j]-X[i])
        if abs(s)>0.25: continue
        k=np.abs(Yv-(Yv[i]+s*(X-X[i])))<2.0; n=k.sum()
        if best is None or n>best[0]: best=(n,k)
    if best is None: return None
    k=best[1]; s,c=np.polyfit(X[k],Yv[k],1); return s,c,X[k].min(),X[k].max(),k.sum()*(xs[1]-xs[0])
if __name__=='__main__':
    S=sys.argv[1]; D=json.load(open(f'{S}/fit/picks.json',encoding='utf-8')); rows=[]
    for n in sys.argv[2:]:
        d=D[n]; im=Image.open(f'{S}/{d["src"]}').convert('RGB'); H=np.load(f'{S}/fit/{n}.npy'); lo,hi=d.get('xr',[-250,250])
        xs,y,R=bottoms(im,H); f=linefit(xs,y,lo,hi); v=Image.fromarray(R.clip(0,255).astype('uint8')); dr=ImageDraw.Draw(v); 
        T=lambda x,yy:((x-xs[0])*2,(yy-150)*2)
        for a,b in (((-160,307),(127,307)),((-160,307),(-160,339)),((127,307),(127,339)),((-250,339.5),(250,339.5))): dr.line([T(*a),T(*b)],fill=(255,0,255),width=1)
        if f: s,c,x0,x1,L=f; dr.line([T(x0,c+s*x0),T(x1,c+s*x1)],fill=(0,60,255),width=2); print(n,'벽 ~ 손패 앞면: 왼끝 %.0f · 가운데 %.0f · 오른끝 %.0f mm (잡힌 길이 %.0f mm)'%(339.5-(c+s*x0),339.5-(c+s*(x0+x1)/2),339.5-(c+s*x1),L))
        else: print(n,'손패 줄 못 찾음')
        dr.text((6,4),n,fill=(255,255,0)); v.save(f'{S}/fit/{n}_flat.png')
