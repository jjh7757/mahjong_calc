"""매장 헤드 녹화(위에서 찍은 대국)에서 네 자리의 벽 ~ 세운 손패 앞면 거리를 잰다.

  python store_measure.py <녹화 폴더> <시작 번호> <끝 번호> <간격> <결과.csv> [L]
세운 패는 위에서 보면 바깥(사람 쪽)부터 흰 띠 → 뒷면 색 띠(분홍 · 보라 두 벌이 판마다 번갈아 나온다)로 보인다. 패 윗면 높이(28 mm) 평면으로 펴서 흰 띠의 바깥 끝 = 앞면을 찾는다.
"""
import csv
import json
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
from PIL import Image

from store_calib import OUT, corners, files, pose

TILE_H, L0 = 28.0, 353.0             # L0 = 가운데 ~ 벽. 세운 손패의 패 간격이 21.0 mm 가 되게 맞춘 값(네 자리 · 세 시각에서 352 ~ 353)
SIDES = {"아래": (np.array([1.0, 0]), np.array([0, 1.0])), "오른쪽": (np.array([0, -1.0]), np.array([1.0, 0])),
         "위": (np.array([-1.0, 0]), np.array([0, -1.0])), "왼쪽": (np.array([0, 1.0]), np.array([-1.0, 0]))}      # (그 자리 사람의 오른쪽, 바깥쪽)
D0, D1, DS, XS = -8.0, 170.0, 0.5, 1.0                       # 벽에서 안쪽으로 재는 범위 · 간격(mm)


def calib():
    """여러 시각의 벽 선을 가운데 값으로 합친 자세."""
    Q = [json.load(open(p)) for p in sorted(OUT.glob("calib_*.json"))]
    L = {k: tuple(np.median([q["lines"][k][:2] for q in Q], axis=0)) for k in Q[0]["lines"]}
    R, t, _, _ = pose(corners(L), Q[0]["f"]); return R, t, Q[0]["f"]


def grid(side, L, h, cal):
    R, t, f = cal; ex, ey = SIDES[side]
    xs, ds = np.arange(-L + 15, L - 15, XS), np.arange(D0, D1, DS); X, D = np.meshgrid(xs, ds)
    P = X[..., None] * ex + (L - D)[..., None] * ey; q = np.c_[P.reshape(-1, 2), np.full(X.size, -h)] @ R.T + t * L
    uv = f * q[:, :2] / q[:, 2:] + 747.5
    return xs, ds, np.rint(uv[:, 0]).astype(int).clip(0, 1495).reshape(X.shape), np.rint(uv[:, 1]).astype(int).clip(0, 1495).reshape(X.shape)


def runs_first(mask):
    """열마다 True 가 이어지는 길이(아래로)."""
    n = np.zeros_like(mask, int); acc = np.zeros(mask.shape[1], int)
    for i in range(mask.shape[0] - 1, -1, -1):
        acc = np.where(mask[i], acc + 1, 0); n[i] = acc
    return n


def hand(im, g, cols=False):
    """손패 앞면 선. cols=True 면 (선, 열마다의 옆 자리, 앞면 거리)도 — 패마다 앞뒤로 어긋난 정도를 볼 때."""
    xs, ds, U, V = g; a = im[V, U].astype(int); r, gg, b = a[..., 0], a[..., 1], a[..., 2]
    mx, mn = a.max(-1), a.min(-1)
    violet = (b - (r + gg) / 2 > 22) & (b > 85); white = (mn > 90) & (mx - mn < 40) & ~violet; back = violet | ((r - gg > 16) & (b - gg > -4) & (r > 90))
    wr, pr = runs_first(white), runs_first(back); k = int(1 / DS); y = np.full(len(xs), np.nan)
    start = white & ~np.vstack([np.zeros((1, white.shape[1]), bool), white[:-1]]) & (wr >= 6 * k) & (wr <= 17 * k)
    felt = (gg - r > 6) | (mx < 80)                                              # 펠트이거나 그늘 — 흰 틀 바로 뒤의 엎어 놓은 패를 손패로 잡지 않게
    for i, j in zip(*np.where(start)):
        if i < 3 * k or felt[i - 3 * k: i - k // 2, j].mean() < 0.6:
            continue
        e = i + wr[i, j]
        if e + 3 * k < len(ds) and pr[e: e + 2 * k + 1, j].max(initial=0) >= 3 * k and np.isnan(y[j]):
            y[j] = ds[i]
    m = np.isfinite(y)
    if m.sum() < 80:
        return None
    X, Y = xs[m], y[m]; rng = np.random.default_rng(1); best = None
    for _ in range(300):
        i, j = rng.integers(0, len(X), 2)
        if abs(X[i] - X[j]) < 40:
            continue
        s = (Y[j] - Y[i]) / (X[j] - X[i])
        if abs(s) < 0.2:
            q = np.abs(Y - Y[i] - s * (X - X[i])) < 2.5
            if best is None or q.sum() > best.sum():
                best = q
    if best is None or best.sum() < 80:
        return None
    ii = np.where(best)[0]; part = np.split(ii, np.where(np.diff(X[ii]) > 120)[0] + 1)      # 120 mm 넘게 떨어진 것(운 패 · 옆 사람 패)은 다른 줄. 팔에 가린 틈은 그대로 한 줄
    best = np.zeros(len(X), bool); best[max(part, key=len)] = True
    if best.sum() < 80:
        return None
    s, c = np.polyfit(X[best], Y[best], 1); xa, xb = X[best].min(), X[best].max(); xm = np.median(X[best])
    q = dict(d=c + s * xm, d_near=min(c + s * xa, c + s * xb), slope=s, x0=xa, x1=xb, n=int(best.sum()))
    return (q, X, Y) if cols else q


def pitch(a, q, side, L, cal):
    """찾은 손패의 흰 띠 가운데를 0.25 mm 로 따라가며 패 경계(어두운 골)의 간격을 잰다 → 패 한 장 폭(mm, 눈금 L 기준)."""
    R, t, f = cal; ex, ey = SIDES[side]; x = np.arange(q["x0"], q["x1"], 0.25); xm = (q["x0"] + q["x1"]) / 2; prof = []
    for off in (4.0, 5.5, 7.0):
        P = x[:, None] * ex + (L - (q["d"] + q["slope"] * (x - xm)) - off)[:, None] * ey
        w = np.c_[P, np.full(len(x), -TILE_H)] @ R.T + t * L; u, v = (f * w[:, :2] / w[:, 2:] + 747.5).T
        i, j = np.floor(v).astype(int).clip(0, 1494), np.floor(u).astype(int).clip(0, 1494); fy, fx = v - i, u - j
        prof.append(a[i, j] * (1 - fy) * (1 - fx) + a[i, j + 1] * (1 - fy) * fx + a[i + 1, j] * fy * (1 - fx) + a[i + 1, j + 1] * fy * fx)
    s = np.mean(prof, 0); s = np.clip(s - np.convolve(np.pad(s, 40, "edge"), np.ones(81) / 81, "valid"), -40, 6)
    if len(s) < 600:                              # 150 mm(7장) 보다 짧으면 안 씀
        return None
    ac = np.correlate(s, s, "full")[len(s) - 1:]; ac = ac / np.maximum(1, np.arange(len(s), 0, -1)); ac /= ac[0]; lag = np.arange(len(ac)) * 0.25
    p = np.arange(18.5, 23.5, 0.02); sc = np.mean([np.interp(k * p, lag, ac) for k in range(1, 6)], 0); k = int(sc.argmax())
    return (float(p[k]), float(sc[k])) if sc[k] > 0.25 else None


CAL, G = None, None


def init(L):
    global CAL, G
    CAL = calib(); G = {s: grid(s, L, TILE_H, CAL) for s in SIDES}


def work(p):
    try:
        im = np.asarray(Image.open(p).convert("RGB"))
    except Exception:
        return []
    return [[p.stem[2:], s, *(round(q[k], 3) for k in ("d", "d_near", "slope", "x0", "x1", "n"))] for s in SIDES if (q := hand(im, G[s]))]


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    fs = files(sys.argv[1]); i, j, st = map(int, sys.argv[2:5]); L = float(sys.argv[6]) if len(sys.argv) > 6 else L0
    pick = fs[i:j:st]
    with ProcessPoolExecutor(6, initializer=init, initargs=(L,)) as ex:
        rows = [r for q in ex.map(work, pick, chunksize=8) for r in q]
    with open(sys.argv[5], "w", newline="\n", encoding="utf-8") as f:
        w = csv.writer(f, lineterminator="\n"); w.writerow(["ms", "side", "d", "d_near", "slope", "x0", "x1", "n"]); w.writerows(rows)
    print("장면", len(pick), "· 잡힌 손패", len(rows))
    for s in SIDES:
        d = np.array([r[2] for r in rows if r[1] == s]); print(s, len(d), np.round(np.percentile(d, (5, 25, 50, 75, 95)), 1) if len(d) else "")
