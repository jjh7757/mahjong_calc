"""손패 카메라 두 대의 간격 · 바깥으로 튼 각 · 화각을 바꿔, 줄 전체를 **그대로** 읽어 맞힐 확률(sim_full.py 의 찾기 + 읽기 곡선, 보통 화질)이 어디서 가장 높은지 본다.
화면을 펴서 읽으면 60° 까지 다 맞으므로(README) 괄호 안의 "화면에 다 들어옴" 이 곧 맞힐 확률에 가깝다.

  ../../hardware/.venv/Scripts/python store_search.py [뒤로 mm,… | -]      # - 면 탐색은 건너뛰고 아래 비교만(약 20초)
"""
import csv
import itertools
import os
import sys
from concurrent.futures import ProcessPoolExecutor

import numpy as np

import store_cover as sc



def curve():
    """화면을 펴지 않고 그대로 읽을 때, 각도마다 찾아서 맞힌 비율(sim_full.py, 화질 보통, 64줄 × 잰 배치 모두). 90° 는 0 으로 둔다."""
    Q = [q for p in (sc.HERE / "frames" / "sim").glob("full_*_mid_pad40*_64_*.csv") if p.stem.rsplit("_", 1)[-1].isdigit() for q in csv.DictReader(open(p, encoding="utf-8")) if q["way"] == "pad40" and q["ang"]]; x, y = [0.0], [1.0]
    for lo, hi in ((0, 20), (20, 30), (30, 40), (40, 45), (45, 50), (50, 55), (55, 60), (60, 75)):
        v = [q for q in Q if lo <= float(q["ang"]) < hi]; x.append(np.mean([float(q["ang"]) for q in v])); y.append(np.mean([q["got"] == q["name"] for q in v]))
    return x + [75.0], y + [0.0]


ANGS, CURVE = curve()
D = {}


def init():
    R, A, gi, side = sc.load(); D["T"] = sc.tiles(A[np.random.default_rng(1).permutation(len(A))[: len(A) // 2]])      # 무작위 절반(1,584줄)


def init_photos():
    """10-31 · 11-07 낱장 사진의 손패(같은 장면을 다시 찍은 것은 한 번만) — 11-14 하루에 맞춘 것이 아닌지 볼 때."""
    last, o = {}, []
    for q in csv.DictReader(open(sc.HERE / "frames" / "store" / "photos.csv", encoding="utf-8")):
        k, v = (q["photo"][:8], q["side"]), [float(q[x]) for x in ("d", "slope", "x0", "x1")]
        if not (k in last and abs(v[0] - last[k][0]) < 2.5 and abs(v[2] - last[k][2]) < 5 and abs(v[3] - last[k][3]) < 5):
            o.append(v)
        last[k] = v
    D["T"] = sc.tiles(np.array(o)); return len(o)


def score(a):
    back, xl, xr, toe, hfov, inner = a; row, X, Dm = D["T"]; p = sc.make(back, 80, hfov, inner=None if inner == 375 else inner); fx, fy = sc.cam._focal(p); c = p.camera; fz = sc.te.felt_z(p); base = sc.cam.camera_poses_seat0(p)[0]; out = []
    for f in (lambda v: inner - v, lambda v: sc.L_STORE - v):
        Y = -f(Dm); best = np.full(len(row), np.nan); t = np.stack([X[:, 1] - X[:, 0], Y[:, 1] - Y[:, 0]], 1); n = np.stack([t[:, 1], -t[:, 0]], 1) / np.hypot(*t.T)[:, None]
        for x0, s in ((-xl, -1), (xr, 1)):
            L = np.array([x0, *base.lens[1:]]); th = np.radians(s * toe); co, si = np.cos(th), np.sin(th); M = np.array([[co, si, 0], [-si, co, 0], [0, 0, 1]]); r, u, w = (M @ v for v in (base.right, base.up, base.fwd))
            P = np.stack([np.stack([X, Y, np.full_like(X, fz + z)], -1) for z in (0.5, 28.0)], 1).reshape(len(row), 4, 3) - L; x, y, z = P @ r, P @ u, P @ w; rho = np.hypot(x, y); k = np.arctan2(rho, z) / np.maximum(rho, 1e-9)
            ok = ((np.abs(fx * k * x) <= c.h_px / 2) & (np.abs(fy * k * y) <= c.v_px / 2)).all(1); m = np.stack([X.mean(1), Y.mean(1)], 1) - L[:2]; g = np.degrees(np.arccos(np.clip(-(m * n).sum(1) / np.hypot(*m.T), -1, 1))); take = ok & (np.isnan(best) | (g < best)); best[take] = g[take]
        v = np.where(np.isfinite(best), np.interp(np.nan_to_num(best, nan=90), ANGS, CURVE), 0.0); q = np.ones(row.max() + 1); np.multiply.at(q, row, v); full = np.ones(len(q), bool); np.logical_and.at(full, row, np.isfinite(best)); out += [100 * q.mean(), 100 * full.mean()]
    return a, out


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8"); backs = ([] if sys.argv[1] == "-" else [float(x) for x in sys.argv[1].split(",")]) if len(sys.argv) > 1 else [40.0]
    with ProcessPoolExecutor(int(os.environ.get("JOBS", 6)), initializer=init) as ex:
        for b in backs:
            R = list(ex.map(score, [(b, xl, xr, toe, h, 375) for xl, xr, toe, h in itertools.product((70, 80, 90), (80, 90, 100), (0, 5, 10), (120, 125, 130))], chunksize=4)); R.sort(key=lambda q: -(q[1][0] + q[1][2])); print(f"\n뒤로 {b:g} mm — 줄 전체를 읽을 확률(벽 기준 / 가운데 기준), 괄호 = 화면에 다 들어옴")
            for a, o in R[:6] + [q for q in R if q[0][1:4] == (80, 80, 0)]:
                print(f"  왼 {a[1]} · 오른 {a[2]} · 밖으로 {a[3]}° · 화각 {a[4]}° | {o[0]:5.1f} / {o[2]:5.1f}  ({o[1]:.1f} / {o[3]:.1f})")
        print("\n좌우 80 그대로, 화각 · 뒤로만 바꿈(11-14 무작위 절반)")
        for a, o in ex.map(score, [(b, 80, 80, 0, h, 375) for b, h in ((0, 103), (0, 120), (10, 140), (15, 130), (25, 130), (40, 120), (40, 125), (50, 110))]):
            print(f"  뒤로 {a[0]:2d} · {a[4]}° | {o[0]:5.1f} / {o[2]:5.1f}  ({o[1]:.1f} / {o[3]:.1f})")
        print("\nREXX 용(안쪽 벽 340) — 카메라를 일반 전탁과 같은 자리(가운데에서)에")
        for a, o in ex.map(score, [(35 + b, 80, 80, 0, h, 340) for b in (0, 40) for h in (115, 120, 125)]):
            print(f"  벽에서 {a[0] + 2:g} 뒤 · {a[4]}° | {o[0]:5.1f} / {o[2]:5.1f}  ({o[1]:.1f} / {o[3]:.1f})")
    print("\n10-31 · 11-07 사진의 손패", init_photos(), "개로 같은 계산")
    for b, h, xl, xr in ((0, 103, 80, 80), (0, 120, 80, 80), (10, 140, 80, 80), (15, 130, 80, 80), (25, 130, 80, 80), (40, 120, 80, 80), (40, 125, 80, 80), (50, 110, 80, 80)):
        o = score((b, xl, xr, 0, h, 375))[1]; print(f"  뒤로 {b:2d} · {h}° · 왼 {xl} 오른 {xr} | {o[0]:5.1f} / {o[2]:5.1f}  ({o[1]:.1f} / {o[3]:.1f})")
