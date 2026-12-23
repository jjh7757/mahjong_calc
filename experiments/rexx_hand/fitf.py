# 장면 하나: 어림 대응점 → 선에 붙여 다듬기 → 겹쳐 그린 그림 + H 저장
import sys,json,os; sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
import numpy as np
from PIL import Image,ImageDraw
from scipy.optimize import least_squares
from scipy.ndimage import map_coordinates,gaussian_filter
from plan import *
sys.stdout.reconfigure(encoding='utf-8')
S=sys.argv[1]; D=json.load(open(f'{S}/fit/picks.json',encoding='utf-8')); names=sys.argv[2:] or list(D)
def run(n):
    d=D[n]; im=Image.open(f'{S}/{d["src"]}').convert('RGB'); a=np.asarray(im).astype(float); g=gaussian_filter(a.mean(2),0.7); hh,ww=g.shape
    ks=[k for k in d['pt']]; ex=d.get('xy',[]); W=np.array([PT[k] for k in ks]+[e[:2] for e in ex],float); I=np.array([d['pt'][k] for k in ks]+[e[2:] for e in ex],float); TH=d.get('thr',9)
    def solve(Wl,Il,lines,H0):
        # lines: (plan a, plan b, 찾은 점들)
        h0=(H0/H0[2,2]).ravel()[:8]
        def f(h):
            H=np.append(h,1).reshape(3,3); r=[(app(H,Wl)-Il).ravel()*Wp]
            for p,q,P in lines:
                u,v=app(H,[PT[p],PT[q]]); t=(v-u)/np.linalg.norm(v-u); r.append((P-u)@np.array([-t[1],t[0]])*Wl_line/np.sqrt(len(P)/8))
            return np.concatenate(r)
        s=least_squares(f,h0,x_scale=np.abs(h0)+1e-9,loss='soft_l1',f_scale=1.0); return np.append(s.x,1).reshape(3,3)
    Wp,Wl_line=1.0,1.0
    H=dlt(W,I)
    H=solve(W,I,[],H); used=[]
    for w,wp in ((9,0.5),(6,0.15),(4,0.05)):
        Wp=wp; lines=[]; used=[]
        for p,q in SEG:
            if d.get('skip') and (p[0]+p[1] in d['skip'] or p[0] in d['skip']): continue
            u,v=app(H,[PT[p],PT[q]]); L=np.linalg.norm(v-u)
            if L<14 or not np.isfinite(L): continue
            t=(v-u)/L; nn=np.array([-t[1],t[0]]); m=max(6,int(L/6)); P=[]
            for s in np.linspace(0.04,0.96,m):
                c=u+(v-u)*s
                if not (12<c[0]<ww-12 and 12<c[1]<hh-12): continue
                if any(x0<=c[0]<=x1 and y0<=c[1]<=y1 for x0,y0,x1,y1 in d.get('mask',[])): continue
                off=np.arange(-w,w+.01,.25); z=map_coordinates(g,[c[1]+off*nn[1],c[0]+off*nn[0]],order=1); i=int(z.argmin())
                bg=np.minimum(z[:max(3,len(z)//5)].mean(),z[-max(3,len(z)//5):].mean())
                flat=abs(z[:len(z)//5].mean()-z[-(len(z)//5):].mean())
                if bg-z[i]>TH and flat<22 and 2<i<len(z)-3: P.append(c+off[i]*nn)
            P=np.array(P)
            if len(P)<max(4,0.25*m): continue
            for _ in range(3):
                c=P.mean(0); _,_,V=np.linalg.svd(P-c); r=np.abs((P-c)@np.array([-V[0][1],V[0][0]])); k=r<max(0.7,2.2*np.median(r)); P=P[k]
                if len(P)<4: break
            if len(P)>=4: lines.append((p,q,P)); used.append((p+'-'+q[1:],len(P)))
        if len(lines)<8: Wp=max(Wp,0.5)
        if lines: H=solve(W,I,lines,H)
    res=[]
    for p,q,P in lines:
        u,v=app(H,[PT[p],PT[q]]); t=(v-u)/np.linalg.norm(v-u); res.append(np.median(np.abs((P-u)@np.array([-t[1],t[0]]))))
    np.save(f'{S}/fit/{n}.npy',H); k=1.5 if ww<=1300 else 1; o=im.resize((int(ww*k),int(hh*k)),Image.LANCZOS); dr=ImageDraw.Draw(o)
    got={(p,q) for p,q,_ in lines}
    for p,q in SEG:
        e=app(H,np.linspace(PT[p],PT[q],20)); 
        if (np.abs(e)>4000).any(): continue
        dr.line([tuple(x*k) for x in e],fill=(255,0,255) if (p,q) in got else (255,160,0),width=1)
    for s in ROT:
        e=app(H,np.linspace(ROT[s](-339.5,339.5),ROT[s](339.5,339.5),40)); e=e[(np.abs(e)<4000).all(1)]; dr.line([tuple(x*k) for x in e],fill=(255,0,0),width=2)
    Hi=np.linalg.inv(H); out=[]
    for nm,(x0,y0,x1,y1,nt) in d.get('hand',{}).items():
        s=nm[0]; e=app(Hi,[(x0,y0),(x1,y1)]); L=np.linalg.norm(e[1]-e[0]); ds={'S':e[:,1],'N':-e[:,1],'E':e[:,0],'W':-e[:,0]}[s]
        out.append((nm,339.5-ds[0],339.5-ds[1],L/nt)); dr.line([(x0*k,y0*k),(x1*k,y1*k)],fill=(0,80,255),width=3)
    o.save(f'{S}/fit/{n}.png'); print(n,'선',len(lines),'오차px 중앙 %.2f 최대 %.2f'%(np.median(res),np.max(res)) if res else '선 못 찾음',' '.join(f'{a}({b})' for a,b in used)[:260])
    for nm,a1,b1,p1 in out: print('   손패',nm,'벽까지 왼끝 %.0f · 오른끝 %.0f mm | 패 한 장 %.1f mm'%(a1,b1,p1))
for n in names:
    try: run(n)
    except Exception as e: print(n,'오류',type(e).__name__,e)
