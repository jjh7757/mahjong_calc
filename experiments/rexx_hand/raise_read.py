"""테두리 위로 올린 카메라(raise_cam.py)의 화면을 만들어 지금 검출기 + 분류기에 읽힌다. sim_full.py 와 같은 시험 · 같은 줄(2026-12-23 사용자 그림).

  python -X utf8 raise_read.py <이름,…> [화질] [몫/나눔] [줄 수]      → frames/sim/raise_*.csv
  python -X utf8 raise_read.py show <csv …>
이름 = 뒤로_높이_앞테두리_화각(예 11_77_28_120). 벽 속 배치(40_120 같은 sim_geom.py 이름)도 같이 넣어 견줄 수 있다. 환경변수 SLOT=1 이면 벽 속 카메라의 창 밖을 까맣게 그린다.
sim_full.frame 에 더한 것: 위에서 보이는 패 윗면, 카메라와 벽 사이 테두리가 가리는 부분, 숙인 카메라의 배경.
"""
import csv
import os
import sys
import time
from concurrent.futures import ProcessPoolExecutor

import cv2
import numpy as np

import raise_cam as rc
import sim_full as sf
import sim_read as sr

RIM = (196, 200, 202)
SLOT = os.environ.get("SLOT")                              # 벽 속 카메라가 벽의 창(펠트 위 7.1 ~ 26.7 mm)으로만 내다보는 것까지 그림 — 창 밖은 벽 속이라 까맣다


def frame(c, T, tex, back):
    fz, L, W, H = c[16], c[:3], int(c[14]), int(c[15]); im = np.empty((H, W, 3), np.float32); im[:] = (60, 62, 66); up = len(c) > 17
    with np.errstate(divide="ignore", invalid="ignore"):
        if up:
            R = sf.rays(c, 0, W, 0, H); im[R[..., 2] < 0] = (30, 92, 70)
        else:
            im[H // 2:] = (30, 92, 70)
        best = np.full((H, W), 1e9, np.float32)
        for j, (A, e, n, w) in enumerate(T):
            B = A + e * w; P = np.array([[*(q - n * k), fz + z] for q in (A, B) for k in (0, sr.TD) for z in (0, sr.TH)]); u, v = sr.project(c, P); x0, x1 = int(np.clip(u.min() + W / 2 - 3, 0, W)), int(np.clip(u.max() + W / 2 + 3, 0, W)); y0, y1 = int(np.clip(H / 2 - v.max() - 14, 0, H)), int(np.clip(H / 2 - v.min() + 14, 0, H))
            if x1 <= x0 or y1 <= y0:
                continue
            D, bb, ii = sf.rays(c, x0, x1, y0, y1), best[y0:y1, x0:x1], im[y0:y1, x0:x1]
            t = ((A - L[:2]) @ n) / (D[..., :2] @ n); X = L + t[..., None] * D; a = (X[..., :2] - A) @ e; b = fz + sr.TH - X[..., 2]; h = (t > 0) & (t < bb) & (a >= 0) & (a <= w) & (b >= 0) & (b <= sr.TH)
            q = cv2.remap(tex[j], (a / w * 84 - 0.5).astype(np.float32), (b / sr.TH * 112 - 0.5).astype(np.float32), cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE); ii[h] = q[h]; bb[h] = t[h]
            for C, sg in ((A, 1), (B, -1)):
                if ((C - L[:2]) @ e) * sg > 0:
                    t = ((C - L[:2]) @ e) / (D[..., :2] @ e); X = L + t[..., None] * D; a = -((X[..., :2] - C) @ n); b = fz + sr.TH - X[..., 2]; h = (t > 0) & (t < bb - 1e-4) & (a >= 0) & (a <= sr.TD) & (b >= 0) & (b <= sr.TH); ii[h & (a < 10)] = (206, 206, 202); ii[h & (a >= 10)] = back; bb[h] = t[h]
            if L[2] > fz + sr.TH:                              # 윗면(카메라가 패보다 높을 때만 보임)
                t = (fz + sr.TH - L[2]) / D[..., 2]; X = L + t[..., None] * D; a = (X[..., :2] - A) @ e; k = -((X[..., :2] - A) @ n); h = (t > 0) & (t < bb - 1e-4) & (a >= 0) & (a <= w) & (k >= 0) & (k <= sr.TD); ii[h & (k < 10)] = (232, 232, 228); ii[h & (k >= 10)] = back; bb[h] = t[h]
    if SLOT and not up and L[1] < -sr.WALL - 5:
        with np.errstate(divide="ignore", invalid="ignore"):
            R = sf.rays(c, 0, W, 0, H); z = L[2] + (-sr.WALL - L[1]) / R[..., 1] * R[..., 2] - fz; im[(R[..., 1] <= 0) | (z < 7.1) | (z > 26.7)] = (14, 14, 16)
    if up:                                                    # 앞 테두리에 막힌 시선 = 벽 자리에서 테두리 윗면보다 낮은 시선
        with np.errstate(divide="ignore", invalid="ignore"):
            t = (-sr.WALL - L[1]) / R[..., 1]; im[(R[..., 1] > 0) & (L[2] + t * R[..., 2] < fz + c[17]) | (R[..., 1] <= 0) & (R[..., 2] < 0)] = RIM
    return im


def cam(name):
    b, h, rim, f = [float(x) for x in name.split("_")]; return np.array([np.r_[c, rim] for c in rc.cams(b, h, f)])


def init(names):
    sf.init(); sf.frame = frame; sr.G["cam"].update({n: cam(n) for n in names if n.count("_") == 3})


def show(Q):
    for o in dict.fromkeys(q[1] for q in Q):
        for s in dict.fromkeys(q[3] for q in Q):
            v = [q for q in Q if q[1] == o and q[3] == s]; E = {}
            for q in v:
                E.setdefault(q[0], []).append(q)
            print(f"  {o:16s} {s:6s} | 화면 안 {100 * np.mean([q[7] != '' for q in v]):5.1f}% · 찾음 {100 * np.mean([q[9] != '' for q in v]):5.1f}% · 맞음 {100 * np.mean([q[9] == q[6] for q in v]):5.1f}% | 줄 통째로 맞음 {sum(all(q[9] == q[6] for q in w) for w in E.values())} / {len(E)}")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    if sys.argv[1] == "show":
        show([q for p in sys.argv[2:] for q in list(csv.reader(open(p, encoding="utf-8")))[1:]]); sys.exit()
    names, how, part, n = sys.argv[1].split(","), sys.argv[2] if len(sys.argv) > 2 else "mid", [int(x) for x in (sys.argv[3] if len(sys.argv) > 3 else "0/1").split("/")], int(sys.argv[4]) if len(sys.argv) > 4 else 64; t0 = time.time()
    m = len(np.load(sr.SIM / "geom.npz", allow_pickle=True)["rows"]); idx = np.random.default_rng(5).permutation(m)[:n][part[0]::part[1]]
    with ProcessPoolExecutor(int(os.environ.get("JOBS", 4)), initializer=init, initargs=(names,)) as ex:
        Q = [q for w in ex.map(sf.job, [(int(r), names, [how], ["pad40", "flat"]) for r in idx]) for q in w]
    with open(sr.SIM / f"raise_{'-'.join(names)}_{how}_{n}_{part[0]}{'' if sf.DERR == 5 else f'_d{sf.DERR:g}'}{'_slot' if SLOT else ''}.csv", "w", newline="\n", encoding="utf-8") as f:
        w = csv.writer(f, lineterminator="\n"); w.writerow(["row", "opt", "how", "way", "i", "n", "name", "ang", "w", "got", "conf"]); w.writerows([[str(x) for x in q] for q in Q])
    show(Q); print(f"{time.time() - t0:.0f}초")
