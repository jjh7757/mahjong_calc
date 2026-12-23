"""초점 흐림 어림: 잰 손패 줄(11-14)에서 카메라 ~ 패 거리가 얼마나 벌어지고, 초점을 가장 좋은 곳에 맞췄을 때 패가 몇 화소로 퍼지나.

  ../../hardware/.venv/Scripts/python store_focus.py
  · 센서 1/2.8 인치(가로 5.57 mm, 1920 화소), 조리개 F2.0, 얇은 렌즈 어림. 퍼진 원의 지름(화소). 그림 흐림의 시그마로는 지름의 1/4 쯤.
"""
import sys

import numpy as np

import store_cover as sc

sys.stdout.reconfigure(encoding="utf-8"); R, A, gi, side = sc.load(); row, X, Dm = sc.tiles(A); fz = 0.0
print("배치 | 카메라 ~ 패 거리(mm) 1·50·99% | 맞출 초점(mm) | 퍼진 지름(화소) 50·95·99%")
for b, h in ((0, 120), (10, 140), (25, 125), (25, 130)):
    p = sc.make(b, 80, h); ps = sc.cam.camera_poses_seat0(p); f = (5.57 / 2) / np.radians(h / 2); xm = X.mean(1); ym = -(375 - Dm.mean(1)); d = np.min([np.hypot(xm - q.lens[0], ym - q.lens[1]) for q in ps], 0); w = np.quantile(d, (0.01, 0.99)); s = 2 / (1 / w[0] + 1 / w[1]); k = f * f / 2.0 * np.abs(1 / s - 1 / d) / (5.57 / 1920)
    print(f"  {b:2d} mm · {h}° | {np.percentile(d, (1, 50, 99)).round(0)} | {s:.0f} | {np.percentile(k, (50, 95, 99)).round(1)}")
