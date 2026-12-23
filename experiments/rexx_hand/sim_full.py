"""모의 시험 3: 손패 카메라 화면을 통째로(1920×1080) 만들어 지금 검출기 + 분류기에 넣는다. 자리를 알려 주지 않는다 — 패 찾기까지 본다.

  python -X utf8 sim_full.py [줄 수] [배치,…] [화질,…] [방법,…] [몫/나눔]      → frames/sim/full_*.csv, 각도별 · 배치별 표
  python -X utf8 sim_full.py show <csv …>                                      → 여러 몫을 합쳐 표
  · 방법: raw = 카메라 화면을 그대로(검출기가 받는 폭 1280 에 꽉 차게). padNN = 화면을 0.NN 배로 줄여서 그대로(가까운 패가 모델이 배운 크기를 넘지 않게). flat = 카메라 자리를 아니까 손패 줄이 선 면으로 화면을 펴서(1 mm = 3 화소) 읽음.
    펼 때 손패까지의 거리는 ±5 mm(환경변수 DERR) 어긋나게 알고, 줄이 벽과 이루는 기울기는 모른다고 침(벽과 나란하다고 봄).
  · 읽기 = v1114_draft.read_image 그대로(운영 검출기 tile-obb-r8 + 분류기 tile-cls-mnv3s-v3). 패마다 더 정면으로 보이는 카메라의 답만 셈.
  · 찾음 = 검출 상자의 가운데가 그 패 앞면 폭의 0.35 배 안에 있음. 맞음 = 찾은 상자의 이름이 같음.
"""
import csv
import os
import sys
import time
from concurrent.futures import ProcessPoolExecutor

import cv2
import numpy as np
from PIL import Image

import sim_read as sr


def rays(c, x0, x1, y0, y1):
    """화면의 네모(열 x0:x1, 행 y0:y1)에 든 화소마다 시선 방향."""
    U, V = np.meshgrid(np.arange(x0, x1) - c[14] / 2 + 0.5, c[15] / 2 - 0.5 - np.arange(y0, y1)); xn, yn = U / c[12], V / c[13]; th = np.maximum(np.hypot(xn, yn), 1e-9); s = np.sin(th) / th
    return ((xn * s)[..., None] * c[3:6] + (yn * s)[..., None] * c[6:9] + np.cos(th)[..., None] * c[9:12]).astype(np.float32)


def frame(c, T, tex, back):
    """카메라 화면 한 장. 패마다 그 패가 보이는 네모 안에서만 광선을 따라가 빠르다."""
    fz, L, W, H = c[16], c[:3], int(c[14]), int(c[15]); im = np.empty((H, W, 3), np.float32); im[:] = (60, 62, 66); im[H // 2:] = (30, 92, 70)          # 카메라가 수평이라 아래 절반이 펠트
    with np.errstate(divide="ignore", invalid="ignore"):
        best = np.full((H, W), 1e9, np.float32)
        for j, (A, e, n, w) in enumerate(T):
            B = A + e * w; P = np.array([[*(q - n * k), fz + z] for q in (A, B) for k in (0, sr.TD) for z in (0, sr.TH)]); u, v = sr.project(c, P); x0, x1 = int(np.clip(u.min() + W / 2 - 3, 0, W)), int(np.clip(u.max() + W / 2 + 3, 0, W)); y0, y1 = int(np.clip(H / 2 - v.max() - 14, 0, H)), int(np.clip(H / 2 - v.min() + 14, 0, H))
            if x1 <= x0 or y1 <= y0:
                continue
            D, bb, ii = rays(c, x0, x1, y0, y1), best[y0:y1, x0:x1], im[y0:y1, x0:x1]
            t = ((A - L[:2]) @ n) / (D[..., :2] @ n); X = L + t[..., None] * D; a = (X[..., :2] - A) @ e; b = fz + sr.TH - X[..., 2]; h = (t > 0) & (t < bb) & (a >= 0) & (a <= w) & (b >= 0) & (b <= sr.TH)
            q = cv2.remap(tex[j], (a / w * 84 - 0.5).astype(np.float32), (b / sr.TH * 112 - 0.5).astype(np.float32), cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE); ii[h] = q[h]; bb[h] = t[h]
            for C, sg in ((A, 1), (B, -1)):
                if ((C - L[:2]) @ e) * sg > 0:
                    t = ((C - L[:2]) @ e) / (D[..., :2] @ e); X = L + t[..., None] * D; a = -((X[..., :2] - C) @ n); b = fz + sr.TH - X[..., 2]; h = (t > 0) & (t < bb - 1e-4) & (a >= 0) & (a <= sr.TD) & (b >= 0) & (b <= sr.TH); ii[h & (a < 10)] = (206, 206, 202); ii[h & (a >= 10)] = back; bb[h] = t[h]
    return im


SHIFT = float(os.environ.get("SHIFT", 0))                 # 손패를 잰 자리보다 벽에서 더 멀리(+) · 가까이(−) 옮김(mm) — 잰 거리가 틀렸거나 새 탁자에서 달라질 때를 봄
DERR = float(os.environ.get("DERR", 5))                  # 펼 때 손패까지의 거리를 얼마나 어긋나게 아는지(mm, 표준편차)
PPM, CW, CH, CY = 3.0, 1280, 720, 300                     # 편 그림: 1 mm = 3 화소, 캔버스, 패 윗변이 놓이는 줄


def unwarp(z, c, D):
    """카메라 화면 → 벽에서 D mm 떨어진(벽과 나란한) 면을 정면에서 본 그림. 위아래 12 mm 밖은 빈 바탕."""
    y = -sr.WALL + D; im = np.empty((CH, CW, 3), np.uint8); im[:] = (30, 92, 70); r0, r1 = int(CY - 12 * PPM), int(CY + (sr.TH + 12) * PPM); a, b = np.meshgrid((np.arange(CW) - CW / 2 + 0.5) / PPM, (np.arange(r0, r1) - CY + 0.5) / PPM)
    u, v = sr.project(c, np.stack([c[0] + a, np.full_like(a, y), c[16] + sr.TH - b], -1).reshape(-1, 3)); im[r0:r1] = cv2.remap(z, (u + c[14] / 2 - 0.5).reshape(a.shape).astype(np.float32), (c[15] / 2 - 0.5 - v).reshape(a.shape).astype(np.float32), cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT, borderValue=(30, 92, 70)); return im


def init():
    sr.init(); import v1114_draft as vd; sr.G["vd"] = vd


def job(a):
    r, opts, hows, ways = a; G = sr.G; row = list(G["rows"][r]); row[2] = row[2] + SHIFT; rng = np.random.default_rng(3000 + r); pick = rng.integers(0, len(G["f"]), len(row[5])); tex = [G["f"][k].astype(np.float32) for k in pick]; back = ((190, 120, 150), (120, 118, 165))[r % 2]; T = sr.tiles(row, "wall"); Dk = row[2] + rng.normal(0, DERR); out = []; q = sr.SIM / f"tmp_{os.getpid()}.jpg"
    M = np.array([[*(A + e * w / 2), 0] for A, e, n, w in T])
    for o in opts:
        C = G["cam"][o]; view = [sr.best_view(C, T, i) for i in range(len(T))]; got = {}
        for k in {v[0] for v in view if v}:
            c = C[k]; im = frame(c, T, tex, back); M[:, 2] = c[16] + sr.TH / 2; u, v = sr.project(c, M); f = (-sr.WALL + Dk - c[1]) / (M[:, 1] - c[1]); fx, fy = f * (M[:, 0] - c[0]) * PPM, (c[16] + sr.TH - (c[2] + f * (M[:, 2] - c[2]))) * PPM + CY
            for h in hows:
                z = sr.spoil(im, rng, h)
                for s in ways:
                    if s != "flat":                                   # raw = 화면을 꽉 채워(검출기가 긴 변 1280 으로 맞춤 → 0.667 배), padNN = 0.NN 배로 줄여 1280×720 바탕에
                        e = 2 / 3 if s == "raw" else int(s[3:]) / 100; J = Image.new("RGB", (CW, CH), (114, 114, 114)); m = Image.fromarray(z).resize((round(1920 * e), round(1080 * e)), Image.LANCZOS); J.paste(m, ((CW - m.width) // 2, (CH - m.height) // 2)); X, Y, tol = u * e + CW / 2, CH / 2 - v * e, [0.35 * w[2] * e + 3 if w else 0 for w in view]
                    else:
                        J = Image.fromarray(unwarp(z, c, Dk)); X, Y, tol = fx + CW / 2, fy, [0.35 * sr.TW * PPM] * len(T)
                    J.save(q, quality=92); R = G["vd"].read_image(G["rd"], q); q.unlink(); P = np.array([[x["box"][0] + x["box"][2] / 2, x["box"][1] + x["box"][3] / 2] for x in R]).reshape(-1, 2)
                    for i, w in enumerate(view):
                        if w and w[0] == k:
                            d = np.hypot(P[:, 0] - X[i], P[:, 1] - Y[i]) if len(R) else np.array([1e9]); j = int(d.argmin()); got[i, h, s] = (R[j]["t"], R[j]["c"]) if d[j] < tol[i] else ("", 0.0)
        for i, w in enumerate(view):
            for h in hows:
                for s in ways:
                    out.append([r, o, h, s, i, len(T), G["n"][pick[i]], *((round(w[1], 1), round(float(w[2]), 1), *got[i, h, s]) if w else ("", "", "", ""))])
    return out


def show(Q):
    for h in dict.fromkeys(q[2] for q in Q):
        for s in dict.fromkeys(q[3] for q in Q):
            V = [q for q in Q if q[2] == h and q[3] == s]; print(f"\n== 화질 {h} · 방법 {s} — 각도 | 패 수 | 찾음 | 맞음 | 확신 0.8 이상으로 맞음")
            for lo, hi in ((0, 20), (20, 30), (30, 40), (40, 45), (45, 50), (50, 55), (55, 60), (60, 75)):
                v = [q for q in V if q[7] != "" and lo <= float(q[7]) < hi]
                if v:
                    print(f"  {lo:2d} ~ {hi:2d}° | {len(v):4d} | {100 * np.mean([q[9] != '' for q in v]):5.1f}% | {100 * np.mean([q[9] == q[6] for q in v]):5.1f}% | {100 * np.mean([q[9] == q[6] and float(q[10]) >= 0.8 for q in v]):5.1f}%")
            for o in dict.fromkeys(q[1] for q in V):
                v = [q for q in V if q[1] == o]; E = {}
                for q in v:
                    E.setdefault(q[0], []).append(q)
                end = [max((x for x in w), key=lambda x: float(x[7]) if x[7] != "" else 99) for w in E.values()]; print(f"  배치 {o:7s} | 패 {len(v)} 중 화면 안 {100 * np.mean([q[7] != '' for q in v]):5.1f}% · 찾음 {100 * np.mean([q[9] != '' for q in v]):5.1f}% · 맞음 {100 * np.mean([q[9] == q[6] for q in v]):5.1f}% | 줄({len(E)})마다 가장 비스듬한 패가 맞음 {100 * np.mean([q[9] == q[6] for q in end]):5.1f}% | 줄 전체 맞음 {100 * np.mean([all(q[9] == q[6] for q in w) for w in E.values()]):5.1f}%")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    if sys.argv[1:2] == ["show"]:
        show([q for p in sys.argv[2:] for q in list(csv.reader(open(p, encoding="utf-8")))[1:]]); sys.exit()
    n = int(sys.argv[1]) if len(sys.argv) > 1 else 24; opts = (sys.argv[2] if len(sys.argv) > 2 else "0_120,10_140,25_130").split(","); hows = (sys.argv[3] if len(sys.argv) > 3 else "good,mid").split(","); ways = (sys.argv[4] if len(sys.argv) > 4 else "pad40,flat").split(","); part = [int(x) for x in (sys.argv[5] if len(sys.argv) > 5 else "0/1").split("/")]; t0 = time.time()
    m = len(np.load(sr.SIM / "geom.npz", allow_pickle=True)["rows"]); idx = np.random.default_rng(5).permutation(m)[:n][part[0]::part[1]]
    with ProcessPoolExecutor(int(os.environ.get("JOBS", 5)), initializer=init) as ex:
        Q = [q for w in ex.map(job, [(int(r), opts, hows, ways) for r in idx]) for q in w]
    with open(sr.SIM / f"full_{'-'.join(opts)}_{'-'.join(hows)}_{'-'.join(ways)}_{n}_{part[0]}{'' if DERR == 5 else f'_d{DERR:g}'}{f'_s{SHIFT:g}' if SHIFT else ''}.csv", "w", newline="\n", encoding="utf-8") as f:
        w = csv.writer(f, lineterminator="\n"); w.writerow(["row", "opt", "how", "way", "i", "n", "name", "ang", "w", "got", "conf"]); w.writerows(Q)
    show(Q); print(f"\n{time.time() - t0:.0f}초")
