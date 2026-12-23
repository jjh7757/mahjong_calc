"""테두리 위로 올린 손패 카메라(2026-12-23 사용자 그림)를 벽 속 카메라와 견준다. 1단계 = 셈만.

  ../../hardware/.venv/Scripts/python raise_cam.py
자리: 뒤로 = 렌즈 끝이 벽에서 바깥(사람 쪽)으로 물러난 mm, 높이 = 렌즈 가운데가 펠트 위로 올라온 mm, 테두리 = 카메라와 벽 사이 테두리 윗면의 펠트 위 높이.
  · 카메라에 보임 = 앞면 네 모서리가 한 대의 화면 안 + 테두리에 가려지는 아래쪽이 2 mm 이하.
  · 사람에게 보임 = 앉은 눈에서 그 패 앞면을 볼 때 올린 턱(위끝 = 렌즈 가운데 + 12 mm)에 가려지는 아래쪽 mm. 눈 자리는 hardware/params.py 의 값(바깥 선에서 25 cm 뒤 · 바닥에서 115 cm)과, 기대앉은 자리(38 cm 뒤 · 118 cm).
"""
import math
import sys

import numpy as np

WALL, FZ, TOP, W, H = 375.0, 735.0, 12.0, 1920, 1080
EYES = {"보통": (475 + 250, 1150 - FZ), "숙임": (475 + 130, 1100 - FZ), "기댐": (475 + 380, 1180 - FZ)}


def cams(back, high, hfov, off=80.0, aim=53.0):
    """geom.npz 와 같은 꼴의 카메라 두 대. 벽에서 aim mm 떨어진 손패의 가운데 높이를 보게 숙인다."""
    q = math.atan2(high - 14, back + aim); f = W / math.radians(hfov); o = []
    for x in (-off, off):
        o.append(np.r_[x, -WALL - back, FZ + high, 1, 0, 0, 0, math.sin(q), math.cos(q), 0, math.cos(q), -math.sin(q), f, f, W, H, FZ])
    return np.array(o)


def hidden(d, back, z, edge_back, edge_z):
    """(벽에서 back 뒤 · 높이 z)에서 벽에서 d 앞의 패를 볼 때, 벽에서 edge_back 뒤 · 높이 edge_z 인 모서리에 가려지는 아래쪽 mm."""
    k = (d + edge_back) / (d + back); return np.clip((edge_z - k * z) / (1 - k), 0, 28)


def seen(C, T, rim):
    """패마다 카메라 두 대 중 하나에 앞면이 다 보이는지."""
    row, X, D = T; ok = np.zeros(len(row), bool)
    P = np.stack([np.stack([X, -(WALL - D), np.full_like(X, FZ + z)], -1) for z in (0.5, 28.0)], 1).reshape(len(row), 4, 3)
    for c in C:
        d = P - c[:3]; x, y, z = d @ c[3:6], d @ c[6:9], d @ c[9:12]; r = np.hypot(x, y); t = np.arctan2(r, z) / np.maximum(r, 1e-9); back, high = -WALL - c[1], c[2] - FZ
        ok |= ((np.abs(c[12] * t * x) <= W / 2) & (np.abs(c[13] * t * y) <= H / 2)).all(1) & (hidden(D, back, high, 0, rim) <= 2).all(1)
    full = np.ones(row.max() + 1, bool); np.logical_and.at(full, row, ok); return full.mean() * 100


if __name__ == "__main__":
    import store_cover as sc
    sys.stdout.reconfigure(encoding="utf-8"); R, A, gi, side = sc.load(); T = sc.tiles(A); d = A[:, 0]
    print("뒤로 높이 테두리 | 숙인 각 | 화각별 줄 전체가 카메라에 보임 90/100/110/120° | 사람 눈에 가려지는 아래쪽 mm(벽~손패 3.7/5.3/6.4 cm) 보통 · 숙임 · 기댐 | 턱이 테두리 위로")
    for back, high, rim in ((11, 77, 28), (25, 53, 28), (36, 94, 45), (49, 69, 45), (36, 94, 15), (49, 52, 28), (49, 52, 15), (55, 45, 15), (60, 60, 15), (40, 40, 15), (55, 38, 11)):
        s = [seen(cams(back, high, h), T, rim) for h in (90, 100, 110, 120)]
        e = [" ".join(f"{hidden(q, yb - WALL, z, back, high + TOP):4.0f}" for q in (37, 53, 64)) for yb, z in EYES.values()]
        print(f"{back:3d} {high:4d} {rim:4d}   | {math.degrees(math.atan2(high - 14, back + 53)):4.0f}° | {s[0]:4.0f} {s[1]:4.0f} {s[2]:4.0f} {s[3]:4.0f} | {e[0]}  ·  {e[1]}  ·  {e[2]} | +{high + TOP - rim}")
