"""매장에서 잰 손패(store_measure.py 결과)를 틀 도면에 그대로 넣어, 손패 카메라 두 대로 줄 끝에서 끝까지 다 보이는 비율을 잰다.

  ../../hardware/.venv/Scripts/python store_cover.py
패 한 장 = 앞면 네 모서리가 카메라 한 대에 모두 들어와야 보이는 것으로 친다. 손패가 새 탁자에서도 "벽에서 같은 거리" 일지 "가운데에서 같은 거리" 일지 모르므로 둘 다 잰다.
"""
import csv
import datetime as dt
import json
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "hardware"))
import camera as cam  # noqa: E402
import table_envelope as te  # noqa: E402
from params import make_params  # noqa: E402

L_STORE, TILE = 353.0, 21.0


def load():
    R = [r for f in ("h2", "h3") for r in csv.DictReader(open(HERE / "frames" / "store" / f"{f}.csv", encoding="utf-8"))]
    A = np.array([[float(r[k]) for k in ("d", "slope", "x0", "x1")] for r in R])
    games = [g for q in ("h2_1114", "h3_1114") for g in json.load(open(HERE.parent / "paifu_frames" / "hanchan" / f"{q}.json", encoding="utf-8"))["games"]]
    start = [dt.datetime.strptime("20261114" + g.split("_")[1], "%Y%m%d%H%M%S").timestamp() * 1000 for g in games]
    gi = np.searchsorted(np.sort(start), [int(r["ms"]) for r in R]) - 1
    return R, A, gi, np.array([r["side"] for r in R])


def tiles(A):
    """손패 줄마다 패로 나눈 네 모서리: (줄 번호, 옆 자리, 벽에서 거리)."""
    n = np.maximum(1, np.rint((A[:, 3] - A[:, 2]) / TILE).astype(int)); row = np.repeat(np.arange(len(A)), n)
    k = np.concatenate([np.arange(q) for q in n]); w = ((A[:, 3] - A[:, 2]) / n)[row]; xa = A[row, 2] + k * w; xm = (A[:, 2] + A[:, 3])[row] / 2
    X = np.stack([xa, xa + w], 1); return row, X, A[row, 0][:, None] + A[row, 1][:, None] * (X - xm[:, None])


def visible(p, T, face_of):
    row, X, D = T; fz = te.felt_z(p); c = p.camera; fx, fy = cam._focal(p); ok = np.zeros(len(row), bool)
    P = np.stack([np.stack([X, -face_of(D), np.full_like(X, fz + z)], -1) for z in (0.5, 28.0)], 1).reshape(len(row), 4, 3)
    for ps in cam.camera_poses_seat0(p):
        d = P - ps.lens; x, y, z = d @ ps.right, d @ ps.up, d @ ps.fwd; rho = np.hypot(x, y); th = np.arctan2(rho, z) / np.maximum(rho, 1e-9)
        ok |= ((np.abs(fx * th * x) <= c.h_px / 2) & (np.abs(fy * th * y) <= c.v_px / 2)).all(1)
    full = np.ones(row.max() + 1, bool); np.logical_and.at(full, row, ok); return full, ok


def pixels(p, T, face_of):
    """패마다 가장 크게 보이는 카메라에서 앞면 가로 화소(높이 가운데). 안 보이면 0."""
    row, X, D = T; c = p.camera; fx, _ = cam._focal(p); best = np.zeros(len(row)); P = np.stack([X, -face_of(D), np.full_like(X, te.felt_z(p) + 14.0)], -1)
    for ps in cam.camera_poses_seat0(p):
        d = P - ps.lens; x, y, z = d @ ps.right, d @ ps.up, d @ ps.fwd; rho = np.hypot(x, y); u = fx * np.arctan2(rho, z) / np.maximum(rho, 1e-9) * x
        best = np.maximum(best, np.where((np.abs(u) <= c.h_px / 2).all(1), np.abs(u[:, 1] - u[:, 0]), 0))
    return best


def make(back=0.0, off=80.0, hfov=120.0, inner=None):
    p = make_params("concept"); p.camera.lens_recess += back; p.camera.two_offset = off; p.camera.hfov = hfov
    p.camera.vfov = hfov * p.camera.v_px / p.camera.h_px          # 화소가 네모이니 등거리 어안의 세로 화각은 가로에 맞물린다(도면의 90° 는 짐작값 — 그대로 쓰면 화면이 위아래로 눌림)
    if inner:
        p.rim.lip_overhang += p.rim.inner_half(p.mech) - inner
    return p


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    R, A, gi, side = load(); T = tiles(A); wall = lambda inner: (lambda D: inner - D); mid = lambda D: L_STORE - D
    d = A[:, 0]; c = (A[:, 2] + A[:, 3]) / 2; q = lambda v: np.round(np.percentile(v, (5, 25, 50, 75, 95))).astype(int).tolist()
    print(f"손패 {len(A)}번 · 벽 ~ 손패 5/25/50/75/95%: {q(d)} · 옆으로 치우침 {q(c)} · 기울어 양 끝 차이 {q(np.abs(A[:, 1]) * (A[:, 3] - A[:, 2]))}")
    H = {}
    for g, s, v in zip(gi, side, d):
        H.setdefault((g, s), []).append(v)
    m = np.array([np.median(v) for v in H.values() if len(v) >= 3]); print(f"판 · 자리마다 가운데 값 {len(m)}개: {q(m)} · 범위 {m.min():.0f} ~ {m.max():.0f}")
    rng = np.random.default_rng(0); p = make(12, 85)                       # 벡터 계산이 camera.project 와 같은지
    for i in rng.integers(0, len(T[0]), 200):
        t = [x[i:i + 1] for x in T]; a = visible(p, (np.zeros(1, int), t[1], t[2]), wall(375))[1][0]
        b = any(all(cam.inside_image(p, cam.project(p, ps, np.array([t[1][0][k], -(375 - t[2][0][k]), te.felt_z(p) + z]))) for k in (0, 1) for z in (0.5, 28)) for ps in cam.camera_poses_seat0(p))
        assert a == b
    def line(name, p, inner):
        o = []
        for f in (wall(inner), mid):
            full, ok = visible(p, T, f); b = pixels(p, T, f)[ok]; o.append("줄 전체 %5.1f%% · 패 낱장 %5.1f%% · 가로 화소 5%%/가운데 %3.0f/%3.0f" % (100 * full.mean(), 100 * ok.mean(), *np.percentile(b, (5, 50))))
        print(f"{name:24s}| 벽에서 같은 거리: {o[0]} | 가운데에서 같은 거리: {o[1]}")

    print("\n일반 전탁 도면(벽 375, 카메라 좌우 80)")
    for b, h in ((0, 120), (10, 120), (25, 120), (10, 130), (25, 130), (0, 140), (10, 140), (25, 140), (0, 150)):
        line(f"뒤로 {b:2d} mm · 화각 {h}°", make(b, 80, h), 375)
    print("REXX 용(벽 340, 카메라는 일반 전탁과 같은 자리 = 벽에서 37 뒤)")
    for h in (120, 130, 140):
        line(f"화각 {h}°", make(35, 80, h, inner=340.0), 340)
