"""사용자가 준 유튜브 쇼츠 사진(구멍이 변마다 하나인 AMOS)에서 탁자 가운데 · 벽 · 손패 사이 거리를 한꺼번에 맞춘다.

  python photo94.py               # 전부(조건을 조금씩 바꿔 가며, 1분 안쪽)

좌표는 화면 캡처(666×824)에서 눈으로 읽은 화소. 축: 원점 = 탁자 가운데(가운데 판 중심), x 오른쪽, y 앉은 사람 쪽, z 아래(위는 음수 — 오른손 축). 눈금 = 패 한 장 폭 21 mm.
모르는 것: 카메라 자세 6 · 초점거리 · 가운데 판 크기 · 손패 줄(자리 · 기울기) · 구멍 선 둘 · 벽 · 가까운 벽 높이.
"""
import sys

import numpy as np
from scipy.optimize import least_squares
from scipy.spatial.transform import Rotation

TILE = 21.0
PLATE = [((-1, -1), (156.4, 180.4)), ((1, -1), (331.4, 175.0)), ((1, 1), (358.2, 273.9)), ((-1, 1), (151.0, 281.4))]    # 가운데 판 윗면 네 모서리
HAND = [(103.6, 515.4), (146.8, 511.4), (190.4, 508.9), (233.2, 505.4), (275.7, 502.1), (317.9, 497.9), (360.0, 493.6), (400.0, 488.9),
        (440.0, 485.0), (480.7, 481.8)]                                                                                # 패 경계의 앞면 밑점(왼쪽부터)
SLOT_FAR, SLOT_NEAR = [(487.9, 444.6), (567.1, 438.6)], [(65.0, 535.7), (316.0, 517.5), (567.1, 499.3)]
SLOT_E = [(484.0, 118.5), (526.0, 183.5), (568.0, 248.5)]                                                            # 오른쪽 변 구멍 선 하나(안쪽 · 바깥쪽 가운데 하나)
WALL_N, WALL_E = [(410.0, 51.5), (540.0, 51.5)], [(545.0, 53.0), (567.0, 74.5)]                                       # 먼 쪽 · 오른쪽 벽의 펠트 끝
RIM_S = [(65.0, 702.9), (316.0, 678.3), (567.1, 653.6)]                                                              # 가까운 벽 윗모서리(밑은 가려짐)
PP = (316.0, 373.0)                                                                                                    # 9:16 세로 영상의 가운데


def solve(e_is_far: bool, pp=PP, tile=TILE, plate_h=5.0, use_walls=True):
    def proj(v, X):
        X = np.atleast_2d(np.asarray(X, float)); q = Rotation.from_rotvec(v[:3]).apply(X) + v[3:6]
        return np.c_[pp[0] + v[6] * q[:, 0] / q[:, 2], pp[1] + v[6] * q[:, 1] / q[:, 2]]

    def off(v, A, B, pts):                                             # 점들이 직선 AB 에서 떨어진 화소
        a, b = proj(v, [A, B]); t = (b - a) / np.linalg.norm(b - a); return (np.asarray(pts) - a) @ np.array([-t[1], t[0]])

    def res(v):
        s, x0, yh, th, y1, y2, yw, hr = v[7:15]
        r = [(proj(v, [(sx * s, sy * s, -plate_h) for (sx, sy), _ in PLATE]) - np.array([p for _, p in PLATE])).ravel()]
        k = np.arange(len(HAND)) * tile
        r.append((proj(v, np.c_[x0 + k * np.cos(th), yh + k * np.sin(th), 0 * k]) - np.array(HAND)).ravel())
        r += [off(v, (-200, y1, 0), (300, y1, 0), SLOT_FAR), off(v, (-200, y2, 0), (300, y2, 0), SLOT_NEAR)]
        ye = y1 if e_is_far else y2
        r.append(off(v, (ye, -200, 0), (ye, 200, 0), SLOT_E))
        if use_walls:
            r += [off(v, (-200, -yw, 0), (yw, -yw, 0), WALL_N), off(v, (yw, -yw, 0), (yw, 100, 0), WALL_E)]
        r.append(off(v, (-200, yw, -hr), (300, yw, -hr), RIM_S)); r.append([(hr - 20) / 10])          # 벽 높이는 20±10 안에서만
        return np.concatenate([np.ravel(q) for q in r])

    best = None
    for f in (650, 900):
        for cy, cz in ((600, 620),):
            c = np.array([0.0, cy, -cz]); z = np.array([0, 60.0, 0]) - c; z /= np.linalg.norm(z); x = np.array([1.0, 0, 0]); y = np.cross(z, x)
            R = np.stack([x, y, z]); v0 = np.r_[Rotation.from_matrix(R).as_rotvec(), -R @ c, f, 75, -110, 280, 0, 250, 285, 370, 20]
            q = least_squares(res, v0, x_scale=np.maximum(np.abs(v0), 0.1), loss="soft_l1", max_nfev=120)
            if best is None or q.cost < best.cost:
                best = q
    v = best.x; e = res(v); s, x0, yh, th, y1, y2, yw, hr = v[7:15]; k = 4.5 * tile
    ym = yh + k * np.sin(th)
    return dict(손패=ym, 벽=yw, 벽손패=yw - ym, 판=2 * s, 구멍=(y1, y2), 벽높이=hr, 초점=v[6], 기울기=np.degrees(th), 오차=float(np.sqrt(np.mean(e**2))), 최대=float(np.abs(e).max()))


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    show = lambda n, d: print(f"{n}: 가운데 ~ 손패 {d['손패']:.0f} · 가운데 ~ 벽 {d['벽']:.0f} → 벽 ~ 손패 {d['벽손패']:.0f} mm | 가운데 판 {d['판']:.0f} · 구멍 {d['구멍'][0]:.0f}~{d['구멍'][1]:.0f} · "
                              f"벽높이 {d['벽높이']:.0f} · 초점 {d['초점']:.0f} · 손패 기울기 {d['기울기']:.1f}° | 맞춤 오차 {d['오차']:.1f}(최대 {d['최대']:.1f}) 화소", flush=True)
    CASES = {"오른쪽 선 = 구멍 안쪽": (True, {}), "오른쪽 선 = 구멍 바깥쪽": (False, {}), "화면 가운데 40 위": (None, dict(pp=(316, 333))), "화면 가운데 40 아래": (None, dict(pp=(316, 413))),
             "판 두께 0": (None, dict(plate_h=0.0)), "판 두께 10": (None, dict(plate_h=10.0)), "먼 벽 안 씀": (None, dict(use_walls=False))}
    for n in (sys.argv[1:] or list(CASES)):
        far, k = CASES[n]
        show(n, min((solve(f, **k) for f in ((True, False) if far is None else (far,))), key=lambda d: d["오차"]))
