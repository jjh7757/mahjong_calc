"""손패 카메라를 화면 양옆으로 벌려 안쪽으로 비스듬히 조준한 배치(2026-12-23 사용자 그림)를 raise_read.py 와 같은 시험 · 같은 줄로 읽힌다.

  python -X utf8 wide_read.py <이름,…> [화질] [몫/나눔] [줄 수]      → frames/sim/wide_*.csv
  python -X utf8 wide_read.py show <csv …>                          → 배치 · 방법별 표, 펴서 읽기의 자리별 표, 첫 배치와 줄 단위 짝 비교
  python -X utf8 wide_read.py check                                 → 카메라 방향 · 미리 한 셈과 맞춰 보기
  python -X utf8 wide_read.py peek <이름,…> [화질] [줄 수]           → frames/sim/wide_peek/ 에 왼쪽 카메라 화면과 편 그림(읽힌 그대로)
이름 = 뒤로_높이_앞테두리_화각_o간격_조준(예 40_50_15_90_o240_h). 간격 = 카메라가 변 가운데에서 옆으로 떨어진 mm.
  조준 s = 옆으로 안 돌리고 벽에서 53 mm 손패의 가운데 높이를 보게 숙임(raise_cam.cams 그대로). h = 자기 쪽 절반의 가운데(∓78, 벽에서 53 mm, 펠트 위 14 mm)를 봄.
환경변수 CANVAS: 편 그림의 가운데 x. cam(기본) = 카메라의 x(sim_full.unwarp 그대로), half = 자기 쪽 절반의 가운데(∓78).
raise_read.py 와 다른 점: 카메라 방향, 편 그림의 가운데, 배치마다 무작위 수를 새로 시작함(이름을 여럿 넣어도 하나씩 돌린 것과 같은 결과).
"""
import csv
import math
import os
import sys
import time
from concurrent.futures import ProcessPoolExecutor

import cv2
import numpy as np
from PIL import Image

import raise_cam as rc
import raise_read as rr
import sim_full as sf
import sim_read as sr

HALF, AIM = 78.0, 53.0
CANVAS = os.environ.get("CANVAS", "cam")


def cam(name):
    """배치 이름 → 카메라 두 대(왼쪽, 오른쪽). 배열 꼴은 raise_read.cam 과 같다."""
    b, h, rim, fov, off, aim = name.split("_"); b, h, rim, fov, off = float(b), float(h), float(rim), float(fov), float(off[1:])
    if aim == "s":
        return np.array([np.r_[c, rim] for c in rc.cams(b, h, fov, off=off, aim=AIM)])
    f, o = rc.W / math.radians(fov), []
    for sg in (-1, 1):
        L = np.array([sg * off, -(rc.WALL + b), rc.FZ + h]); T = np.array([sg * HALF, -(rc.WALL - AIM), rc.FZ + 14]); fwd = (T - L) / np.linalg.norm(T - L); right = np.cross(fwd, (0, 0, 1.0)); right /= np.linalg.norm(right); up = np.cross(right, fwd)
        o.append(np.r_[L, right, up, fwd, f, f, rc.W, rc.H, rc.FZ, rim])
    return np.array(o)


def center(c):
    """편 그림의 가운데가 놓일 x."""
    return c[0] if CANVAS == "cam" else math.copysign(HALF, c[0])


def unwarp(z, c, D, x0):
    """sim_full.unwarp 와 같고 가운데 x 만 x0."""
    y = -sr.WALL + D; im = np.empty((sf.CH, sf.CW, 3), np.uint8); im[:] = (30, 92, 70); r0, r1 = int(sf.CY - 12 * sf.PPM), int(sf.CY + (sr.TH + 12) * sf.PPM); a, b = np.meshgrid((np.arange(sf.CW) - sf.CW / 2 + 0.5) / sf.PPM, (np.arange(r0, r1) - sf.CY + 0.5) / sf.PPM)
    u, v = sr.project(c, np.stack([x0 + a, np.full_like(a, y), c[16] + sr.TH - b], -1).reshape(-1, 3)); im[r0:r1] = cv2.remap(z, (u + c[14] / 2 - 0.5).reshape(a.shape).astype(np.float32), (c[15] / 2 - 0.5 - v).reshape(a.shape).astype(np.float32), cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT, borderValue=(30, 92, 70)); return im


def init(names):
    sf.init(); sf.frame = rr.frame; sr.G["cam"].update({n: cam(n) for n in names})


def job(a):
    """sim_full.job 과 같은 순서로 무작위 수를 쓴다(그래야 앞선 결과와 줄마다 짝이 맞음). 다른 것은 편 그림의 가운데와 그 채점 자리뿐."""
    r, o, hows, ways, peek = a; G = sr.G; row = list(G["rows"][r]); row[2] = row[2] + sf.SHIFT; rng = np.random.default_rng(3000 + r); pick = rng.integers(0, len(G["f"]), len(row[5])); tex = [G["f"][k].astype(np.float32) for k in pick]; back = ((190, 120, 150), (120, 118, 165))[r % 2]
    T = sr.tiles(row, "wall"); Dk = row[2] + rng.normal(0, sf.DERR); out = []; q = sr.SIM / f"tmp_{os.getpid()}.jpg"; M = np.array([[*(A + e * w / 2), 0] for A, e, n, w in T])
    C = G["cam"][o]; view = [sr.best_view(C, T, i) for i in range(len(T))]; got = {}
    for k in {v[0] for v in view if v}:
        c = C[k]; x0 = center(c); im = sf.frame(c, T, tex, back); M[:, 2] = c[16] + sr.TH / 2; u, v = sr.project(c, M); f = (-sr.WALL + Dk - c[1]) / (M[:, 1] - c[1]); fx, fy = (f * (M[:, 0] - c[0]) + (c[0] - x0)) * sf.PPM, (c[16] + sr.TH - (c[2] + f * (M[:, 2] - c[2]))) * sf.PPM + sf.CY
        for h in hows:
            z = sr.spoil(im, rng, h)
            for s in ways:
                if s != "flat":
                    e = int(s[3:]) / 100; J = Image.new("RGB", (sf.CW, sf.CH), (114, 114, 114)); m = Image.fromarray(z).resize((round(1920 * e), round(1080 * e)), Image.LANCZOS); J.paste(m, ((sf.CW - m.width) // 2, (sf.CH - m.height) // 2)); X, Y, tol = u * e + sf.CW / 2, sf.CH / 2 - v * e, [0.35 * w[2] * e + 3 if w else 0 for w in view]
                else:
                    J = Image.fromarray(unwarp(z, c, Dk, x0)); X, Y, tol = fx + sf.CW / 2, fy, [0.35 * sr.TW * sf.PPM] * len(T)
                if peek:
                    if k == 0:
                        (J if s == "flat" else Image.fromarray(z)).save(f"{peek}/{o}_row{r}_{'flat' if s == 'flat' else 'raw'}.jpg", quality=92)
                    continue
                J.save(q, quality=92); R = G["vd"].read_image(G["rd"], q); q.unlink(); P = np.array([[x["box"][0] + x["box"][2] / 2, x["box"][1] + x["box"][3] / 2] for x in R]).reshape(-1, 2)
                for i, w in enumerate(view):
                    if w and w[0] == k:
                        d = np.hypot(P[:, 0] - X[i], P[:, 1] - Y[i]) if len(R) else np.array([1e9]); j = int(d.argmin()); got[i, h, s] = (R[j]["t"], R[j]["c"]) if d[j] < tol[i] else ("", 0.0)
    if peek:
        return []
    for i, w in enumerate(view):
        for h in hows:
            for s in ways:
                out.append([r, o, h, s, i, len(T), G["n"][pick[i]], *((round(w[1], 1), round(float(w[2]), 1), *got[i, h, s]) if w else ("", "", "", ""))])
    return out


def rows_ok(v):
    E = {}
    for q in v:
        E[q[0]] = E.get(q[0], True) and q[9] == q[6]
    return E


def show(Q):
    opts, ways = list(dict.fromkeys(q[1] for q in Q)), list(dict.fromkeys(q[3] for q in Q)); V = {(o, s): [q for q in Q if q[1] == o and q[3] == s] for o in opts for s in ways}
    print("| 배치 | 방법 | 화면 안 | 찾음 | 맞음 | 줄 통째로 맞음 |\n|---|---|---|---|---|---|")
    for (o, s), v in V.items():
        E = rows_ok(v); print(f"| {o} | {s} | {100 * np.mean([q[7] != '' for q in v]):.1f}% | {100 * np.mean([q[9] != '' for q in v]):.1f}% | {100 * np.mean([q[9] == q[6] for q in v]):.1f}% | {sum(E.values())}/{len(E)} |")
    print("\n펴서 읽기 · 줄 안 자리별(왼쪽부터 0 ~ 13) — 맞음 % / 평균 각도 ° / 평균 가로 화소(각도 · 화소는 화면 안에 든 패만, 자리 13 은 14장 줄만)\n| 배치 | " + " | ".join(map(str, range(14))) + " |\n|" + "---|" * 15)
    for o in opts:
        cell = []
        for i in range(14):
            v = [q for q in V[o, "flat"] if int(q[4]) == i]; w = [q for q in v if q[7] != ""]; cell.append(f"{100 * np.mean([q[9] == q[6] for q in v]):.0f} / {np.mean([float(q[7]) for q in w]):.0f} / {np.mean([float(q[8]) for q in w]):.0f}" if w else f"{0 if v else '-'} / - / -")
        print(f"| {o} | " + " | ".join(cell) + " |")
    if len(opts) > 1:
        print(f"\n줄 단위 짝 비교(첫 배치 {opts[0]} 기준)")
        for s in ways:
            a = rows_ok(V[opts[0], s])
            for o in opts[1:]:
                b = rows_ok(V[o, s]); m = a.keys() & b.keys(); print(f"  {s:6s} {o:22s} | 둘 다 맞음 {sum(a[k] and b[k] for k in m)} · 기준만 {sum(a[k] and not b[k] for k in m)} · 이 배치만 {sum(b[k] and not a[k] for k in m)} · 둘 다 틀림 {sum(not a[k] and not b[k] for k in m)}")


def check():
    print("배치 | 안쪽으로 돈 각 · 숙인 각 | 손패가 변 가운데 · 53 mm 일 때 왼쪽 7장의 가장 비스듬한 각 · 가장 좁은 폭")
    for n in ("40_50_15_120_o80_s", "40_50_15_120_o80_h", "40_50_15_120_o125_h", "40_50_15_120_o160_h", "40_50_15_120_o200_h", "40_50_15_120_o240_h", "40_50_15_90_o160_h", "40_50_15_90_o200_h", "40_50_15_90_o240_h", "40_50_15_70_o240_h", "70_50_15_90_o240_h"):
        C = cam(n); F = C[0][9:12]; T = [(np.array([(i - 7) * sr.TW, -sr.WALL + AIM]), np.array([1.0, 0]), np.array([0, -1.0]), sr.TW) for i in range(14)]; b = [sr.best_view(C[:1], T, i) for i in range(7)]
        print(f"  {n:20s} | {math.degrees(math.atan2(F[0], F[1])):5.1f}° · {-math.degrees(math.asin(F[2])):4.1f}° | " + (f"{max(x[1] for x in b):.1f}° · {min(x[2] for x in b):.0f} px" if all(b) else f"화면 밖 {sum(x is None for x in b)}장"))


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    if sys.argv[1] == "check":
        check(); sys.exit()
    if sys.argv[1] == "show":
        show([q for p in sys.argv[2:] for q in list(csv.reader(open(p, encoding="utf-8")))[1:]]); sys.exit()
    peek = None
    if sys.argv[1] == "peek":
        peek = str(sr.SIM / "wide_peek"); os.makedirs(peek, exist_ok=True); del sys.argv[1]
    names, how = sys.argv[1].split(","), sys.argv[2] if len(sys.argv) > 2 else "mid"; t0 = time.time(); m = len(np.load(sr.SIM / "geom.npz", allow_pickle=True)["rows"]); order = np.random.default_rng(5).permutation(m)
    if peek:
        init(names)
        for r in order[:int(sys.argv[3]) if len(sys.argv) > 3 else 2]:
            for o in names:
                job((int(r), o, [how], ["pad40", "flat"], peek))
        sys.exit()
    part, n = [int(x) for x in (sys.argv[3] if len(sys.argv) > 3 else "0/1").split("/")], int(sys.argv[4]) if len(sys.argv) > 4 else 64; idx = order[:n][part[0]::part[1]]
    with ProcessPoolExecutor(int(os.environ.get("JOBS", 4)), initializer=init, initargs=(names,)) as ex:
        Q = [q for w in ex.map(job, [(int(r), o, [how], ["pad40", "flat"], None) for o in names for r in idx]) for q in w]
    with open(sr.SIM / f"wide_{'-'.join(names)}_{how}_{n}_{part[0]}{'' if sf.DERR == 5 else f'_d{sf.DERR:g}'}{'_half' if CANVAS == 'half' else ''}.csv", "w", newline="\n", encoding="utf-8") as f:
        w = csv.writer(f, lineterminator="\n"); w.writerow(["row", "opt", "how", "way", "i", "n", "name", "ang", "w", "got", "conf"]); w.writerows([[str(x) for x in q] for q in Q])
    show([[str(x) for x in q] for q in Q]); print(f"{time.time() - t0:.0f}초")
