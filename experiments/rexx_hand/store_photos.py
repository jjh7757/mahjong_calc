"""다른 날 매장에서 찍은 낱장 사진(app 촬영 original.jpg)에서 같은 방법으로 벽 ~ 세운 손패 거리를 잰다.

  python store_photos.py [L]     → frames/store/photos.csv · photos_1.jpg · photos_2.jpg(잰 선을 겹친 그림)
10-29 · 10-30 · 11-05 · 11-06 폴더와 11-07 아침은 옛 사진을 앱에 다시 넣은 것이라 뺐고, 같은 장면을 여러 번 찍은 것은 하나만 쓴다.
"""
import csv
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageOps

import store_measure as sm
from store_calib import OUT, corners, green, pose

EXP = Path(__file__).resolve().parents[1]
D1031 = "123140 124654 125839 130743 131411 132239 132954 133826 134815 142535 143104 164501 165043 165614 170105 171025 171245 171505 172424 174020 175951 181209 183022 183627"
D1107 = "115725 121440 122056 123102 123653 124650 125451 130338 131727 134620 134928 135545 142136 142639 143234 144348 145058 151320 153021 153311 153638 153939 154417 154904 155553"
PHOTOS = [("visit_20261031", "20261031_" + t) for t in D1031.split()] + [("visit_20261107", "20261107_" + t) for t in D1107.split()]


def walls(im):
    """네 벽 선: 네 가장자리에서 안으로 훑어 펠트가 처음 14화소 이어지는 자리를 모으고, 많이 겹치는 곧은 선을 고른다."""
    G = green(im); h, w = G.shape; out = {}; rng = np.random.default_rng(0)
    for side in ("left", "right", "top", "bottom"):
        A = G if side in ("left", "right") else G.T; A = A if side in ("left", "top") else A[:, ::-1]; n = A.shape[1]
        c = np.cumsum(np.pad(A.astype(int), ((0, 0), (1, 0))), 1); run = (c[:, 14:] - c[:, :-14]) >= 13; run &= A[:, : run.shape[1]]
        t = np.where(run.any(1))[0]; k = run[t].argmax(1); keep = k < 0.4 * n; t, k = t[keep].astype(float), k[keep].astype(float)
        k = k if side in ("left", "top") else n - 1 - k; best = None
        for _ in range(500):
            i, j = rng.integers(0, len(t), 2)
            if abs(t[i] - t[j]) < 0.25 * len(A):
                continue
            a = (k[j] - k[i]) / (t[j] - t[i]); m = np.abs(k - k[i] - a * (t - t[i])) < 2.0
            if abs(a) < 0.45 and (best is None or m.sum() > best.sum()):
                best = m
        for _ in range(4):
            a, b = np.polyfit(t[best], k[best], 1); best = np.abs(k - a * t - b) < 1.6
        out[side] = (float(a), float(b), int(best.sum()))
    return out


def grids(R, t, f, L, size, h=sm.TILE_H):
    w, hh = size; out = {}
    for s, (ex, ey) in sm.SIDES.items():
        xs, ds = np.arange(-L + 15, L - 15, sm.XS), np.arange(sm.D0, sm.D1, sm.DS); X, D = np.meshgrid(xs, ds)
        q = np.c_[(X[..., None] * ex + (L - D)[..., None] * ey).reshape(-1, 2), np.full(X.size, -h)] @ R.T + t * L; uv = f * q[:, :2] / q[:, 2:] + [(w - 1) / 2, (hh - 1) / 2]
        out[s] = (xs, ds, np.rint(uv[:, 0]).astype(int).clip(0, w - 1).reshape(X.shape), np.rint(uv[:, 1]).astype(int).clip(0, hh - 1).reshape(X.shape))
    return out


def work(a):
    (day, name), L = a; im = ImageOps.exif_transpose(Image.open(EXP / day / "captures" / name / "original.jpg")).convert("RGB").reduce(2); A = np.asarray(im); h, w = A.shape[:2]
    f = 6.3 / 0.0024 / 2; W = walls(A); C = corners({k: v[:2] for k, v in W.items()}); R, t, ratio, tilt = pose(C - [(w - 1) / 2, (h - 1) / 2] + 747.5, f)
    G = grids(R, t, f, L, (w, h)); rows, strips = [], []
    for s in sm.SIDES:
        xs, ds, U, V = G[s]; q = sm.hand(A, G[s]); g = A.min(2).astype(float); v = Image.fromarray(A[V, U]).resize((480, 128)); d = ImageDraw.Draw(v); p = None
        if q:
            fx = lambda x: (x - xs[0]) / (xs[-1] - xs[0]) * 480; fy = lambda y: (y - sm.D0) / (sm.D1 - sm.D0) * 128; y = lambda x: q["d"] + q["slope"] * (x - (q["x0"] + q["x1"]) / 2)
            d.line([fx(q["x0"]), fy(y(q["x0"])), fx(q["x1"]), fy(y(q["x1"]))], fill=(255, 40, 0), width=2)
            rows.append([name, s, *(round(float(q[k]), 3) for k in ("d", "d_near", "slope", "x0", "x1", "n"))])
        d.text((3, 2), f"{name[4:]} {q['d']:.0f} mm" if q else name[4:], fill=(255, 255, 0), stroke_width=2, stroke_fill=(0, 0, 0)); strips.append(v)
    return name, round(ratio, 3), round(tilt, 1), [W[k][2] for k in W], rows, strips, C


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8"); L = float(sys.argv[1]) if len(sys.argv) > 1 else sm.L0
    with ProcessPoolExecutor(6) as ex:
        Q = list(ex.map(work, [(p, L) for p in PHOTOS]))
    rows = [r for q in Q for r in q[4]]
    with open(OUT / "photos.csv", "w", newline="\n", encoding="utf-8") as fp:
        w = csv.writer(fp, lineterminator="\n"); w.writerow(["photo", "side", "d", "d_near", "slope", "x0", "x1", "n"]); w.writerows(rows)
    for n, part in enumerate((Q[: len(D1031.split())], Q[len(D1031.split()):]), 1):
        sh = Image.new("RGB", (484 * 4, 132 * len(part)))
        for i, q in enumerate(part):
            for j, v in enumerate(q[5]):
                sh.paste(v, (484 * j, 132 * i))
        sh.save(OUT / f"photos_{n}.jpg", quality=88)
    for q in Q:
        print(q[0], "비", q[1], "기울기", q[2], "선", q[3], {r[1]: round(r[2]) for r in q[4]})
