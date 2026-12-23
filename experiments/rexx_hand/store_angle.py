"""손패 카메라에 패가 얼마나 비스듬히 · 작게 찍히나: 매장에서 잰 손패(store_cover.py 와 같은 것)로 배치마다 잰다.

  ../../hardware/.venv/Scripts/python store_angle.py
비스듬한 각 = 패 앞면을 똑바로 본 방향과 카메라가 보는 방향 사이(0 이면 정면). 카메라 자리와 패 자리로만 정해지고 렌즈 화각과는 상관없다.
"""
import sys

import numpy as np

import store_cover as sc
from store_cover import cam, te


def views(p, T, face_of):
    """패마다 (화면에 온전히 들어온 카메라 중 가장 정면인 것의 각, 그때 가로 화소, 세로 화소). 안 들어오면 각 = nan."""
    row, X, D = T; c = p.camera; fz = te.felt_z(p); fx, fy = cam._focal(p); best = np.full(len(row), np.nan); W, H = np.zeros(len(row)), np.zeros(len(row))
    Y = -face_of(D); tx, ty = X[:, 1] - X[:, 0], Y[:, 1] - Y[:, 0]; n = np.stack([ty, -tx], 1) / np.hypot(tx, ty)[:, None]            # 앞면이 향하는 쪽(-y, 앉은 사람 쪽)
    for ps in cam.camera_poses_seat0(p):
        P = np.stack([np.stack([X, Y, np.full_like(X, fz + z)], -1) for z in (0.5, 28.0)], 1).reshape(len(row), 4, 3); d = P - ps.lens; x, y, z = d @ ps.right, d @ ps.up, d @ ps.fwd
        rho = np.hypot(x, y); th = np.arctan2(rho, z) / np.maximum(rho, 1e-9); u, v = fx * th * x, fy * th * y; ok = ((np.abs(u) <= c.h_px / 2) & (np.abs(v) <= c.v_px / 2)).all(1)
        m = np.stack([X.mean(1), Y.mean(1)], 1) - ps.lens[:2]; a = np.degrees(np.arccos(np.clip(-(m * n).sum(1) / np.hypot(*m.T), -1, 1))); w = (np.abs(u[:, 1] - u[:, 0]) + np.abs(u[:, 3] - u[:, 2])) / 2; h = np.abs(v[:, 2] - v[:, 0])
        take = ok & (np.isnan(best) | (a < best)); best[take], W[take], H[take] = a[take], w[take], h[take]
    return best, W, H


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8"); R, A, gi, side = sc.load(); T = sc.tiles(A); row = T[0]; n = row.max() + 1
    faces = (("벽", lambda D: 375 - D), ("가운데", lambda D: sc.L_STORE - D))
    print("배치(뒤로 mm · 좌우 · 화각) | 기준 | 줄 전체가 [화면 안 / 60° 안 / 55° 안 / 50° 안] | 패 각도 50·90·95·99% | 가장 비스듬한 5% 의 가로 화소")
    for b, off, h in ((0, 80, 103), (0, 80, 120), (10, 80, 140), (15, 80, 130), (20, 80, 120), (20, 80, 125), (20, 80, 130), (20, 80, 140), (20, 90, 130), (25, 80, 125), (25, 80, 130), (30, 80, 130)):
        for name, f in faces:
            a, w, _ = views(sc.make(b, off, h), T, f); full = []
            for lim in (90, 60, 55, 50):
                ok = np.nan_to_num(a, nan=99) <= lim; g = np.ones(n, bool); np.logical_and.at(g, row, ok); full.append(100 * g.mean())
            s = a[np.isfinite(a)]; q = np.percentile(s, (50, 90, 95, 99)); worst = np.median(w[np.nan_to_num(a) >= q[2]])
            print(f"{b:3d} · {off:3d} · {h}° | {name:3s} | " + " / ".join(f"{x:5.1f}" for x in full) + " | " + " ".join(f"{x:3.0f}°" for x in q) + f" | {worst:.0f}")
    keep = {"row": row}
    for b, h in ((0, 103), (0, 120), (10, 140), (20, 120), (20, 125), (20, 130), (25, 130), (30, 130)):
        for name, f in zip(("wall", "center"), (x[1] for x in faces)):
            keep[f"{b}_{h}_{name}"] = views(sc.make(b, 80, h), T, f)[0]
    (sc.HERE / "frames" / "sim").mkdir(parents=True, exist_ok=True); np.savez(sc.HERE / "frames" / "sim" / "angles.npz", **keep)          # sim_read.py expect 가 씀
