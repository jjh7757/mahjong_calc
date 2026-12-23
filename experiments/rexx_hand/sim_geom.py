"""모의 시험 준비 1: 매장에서 잰 손패 줄(판 · 자리마다 둘, 무작위)의 패마다 자리와 앞뒤 어긋남, 그리고 견줄 카메라 배치를 저장한다.

  ../../hardware/.venv/Scripts/python sim_geom.py        → frames/sim/geom.npz
"""
import sys
from concurrent.futures import ProcessPoolExecutor

import numpy as np
from PIL import Image

import store_cover as sc
import store_measure as sm

REC = sc.HERE.parent / "visit_20261114" / "head_rec" / "rec_20261114_125617"
OUT = sc.HERE / "frames" / "sim"
OPTS = ((0, 120), (10, 140), (15, 130), (25, 130), (40, 120), (40, 125), (40, 115), (50, 110), (80, 103))          # (뒤로 mm, 가로 화각)


def one(a):
    ms, side = a; q = sm.hand(np.asarray(Image.open(REC / f"f_{ms}.jpg").convert("RGB")), sm.G[side], cols=True)
    if not q:
        return None
    q, X, Y = q; n = max(1, int(round((q["x1"] - q["x0"]) / 21))); e = np.linspace(q["x0"], q["x1"], n + 1); xm = (q["x0"] + q["x1"]) / 2; o = []
    for i in range(n):
        m = (X > e[i] + 3) & (X < e[i + 1] - 3); r = Y[m] - (q["d"] + q["slope"] * (X[m] - xm)); r = r[np.abs(r) < 12]; o.append(float(np.median(r)) if len(r) >= 5 else 0.0)
    return ms, side, float(q["d"]), float(q["slope"]), e, np.array(o)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8"); OUT.mkdir(parents=True, exist_ok=True); R, A, gi, side = sc.load(); rng = np.random.default_rng(11); job = []
    for k in sorted(set(zip(gi, side))):
        i = np.where((gi == k[0]) & (side == k[1]))[0]; job += [(R[j]["ms"], str(k[1])) for j in rng.choice(i, min(2, len(i)), replace=False)]
    with ProcessPoolExecutor(6, initializer=sm.init, initargs=(sm.L0,)) as ex:
        Q = [q for q in ex.map(one, job, chunksize=4) if q]
    st = np.concatenate([np.abs(np.diff(q[5])) for q in Q]); print("줄", len(Q), "패", sum(len(q[5]) for q in Q), "옆 패와 앞뒤 어긋남(mm) 50·75·90·95·99%", np.percentile(st, (50, 75, 90, 95, 99)).round(1))
    cams = {}
    for b, h in OPTS:
        p = sc.make(b, 80, h); fx, fy = sc.cam._focal(p); cams[f"{b}_{h}"] = np.array([np.r_[ps.lens, ps.right, ps.up, ps.fwd, fx, fy, p.camera.h_px, p.camera.v_px, sc.te.felt_z(p)] for ps in sc.cam.camera_poses_seat0(p)])
    np.savez(OUT / "geom.npz", rows=np.array(Q, dtype=object), **{"cam_" + k: v for k, v in cams.items()}); print("저장", OUT / "geom.npz")
