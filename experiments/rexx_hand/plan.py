# REXX 구멍 자리(mm, 탁자 가운데 원점, x 오른쪽 · y 그 자리 사람 쪽) — 위에서 찍은 사진 alb2
import numpy as np
A={'i1':(-260,195.5),'i2':(123,195.5),'o1':(-260,227),'o2':(123,227),'h1':(-160,307),'h2':(127,307),'w1':(-160,339.5),'w2':(127,339.5)}
ROT={'S':lambda x,y:(x,y),'W':lambda x,y:(-y,x),'N':lambda x,y:(-x,-y),'E':lambda x,y:(y,-x)}
PT={s+k:ROT[s](*v) for s in ROT for k,v in A.items()}
for s in ROT: PT[s+'q1']=ROT[s](-125.5,136); PT[s+'q2']=ROT[s](125.5,136)
PT['SWc']=(-136,136); PT['SEc']=(136,136); PT['NWc']=(-136,-136); PT['NEc']=(136,-136)
SEG=[(s+a,s+b) for s in ROT for a,b in (('i1','i2'),('o1','o2'),('i1','o1'),('i2','o2'),('h1','h2'),('h1','w1'),('h2','w2'),('q1','q2'))]
def app(H,p): p=np.atleast_2d(np.asarray(p,float)); q=np.c_[p,np.ones(len(p))]@H.T; return q[:,:2]/q[:,2:]
def dlt(W,I):
    A=[]
    for (X,Y),(x,y) in zip(W,I): A+= [[X,Y,1,0,0,0,-x*X,-x*Y,-x],[0,0,0,X,Y,1,-y*X,-y*Y,-y]]
    A=np.array(A,float); s=np.linalg.norm(A,axis=1,keepdims=True); _,_,V=np.linalg.svd(A/s); return V[-1].reshape(3,3)/V[-1][-1]
