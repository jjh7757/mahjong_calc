"""테두리 위에 낮게 얹은 손패 카메라(2026-12-23 사용자 결정) — 완성품 모델(hardware/, 배치 rim_top_low)과 따로 푼 대조 계산.

  python -X utf8 low_check.py
hardware/ 코드를 쓰지 않고 숫자만으로 같은 것을 다시 센다(모델 검토용): 턱의 끝점, 카메라가 보는 손패(거리별), 앉은 사람이 보는 자기 손패 · 자기 화면.
좌표: h = 탁자 가운데에서 바깥으로(안쪽 벽 375), z = 펠트 위 높이, x = 변을 따라. 턱은 주둥이(원 → 네모) + 상자 + 받침, 테두리는 낮춘 면 + 윗띠 + 화면 면.
"""
import math
import sys

import numpy as np

INNER, T, A, B, C, D = 375.0, 45.0, (425.0, 45.0), (438.0, 35.0), (438.56, 33.0), (475.0, -103.0)
SET, HIGH, TILT, OFF, HFOV, W, H = 40.0, 50.0, math.radians(21.2), 80.0, 120.0, 1920, 1080
NW, NB, NBH, NHALF, NRAMP = 15.0, 34.0, 40.0, 150.0, 22.0                       # 낮춘 벽 높이, 비탈 끝(뒤로 · 높이), 반폭, 끝이 벌어지는 폭
R0, SQ, A1, A2, CH = 11.75, 22.0, 21.0, 35.0, ((33.3, 22.0), (35.0, 20.75))   # 주둥이 앞 반지름, 상자 반폭, 주둥이 끝 · 상자 끝, 뒤 위 모서리 깎음(모델과 같게 — 처음 잡은 (27, 22) ~ (35, 16) 은 보드 모서리를 깎아 못 씀)
CT, ST, F = math.cos(TILT), math.sin(TILT), W / math.radians(HFOV)
EYES = {"보통": (475 + 250.0, 1150 - 735.0), "숙임": (475 + 130.0, 1100 - 735.0), "기댐": (475 + 380.0, 1180 - 735.0)}
XS = [-144.5 + 21.5 * i for i in range(13)] + [144.5]


def w2l(P, xc):
    """세계 (x, h, z) → 카메라 좌표 (a 뒤로, s 위로, x 옆)."""
    dh, dz = P[..., 1] - (INNER + SET), P[..., 2] - HIGH; return dh * CT + dz * ST, -dh * ST + dz * CT, P[..., 0] - xc


def l2w(a, s):
    return INNER + SET + a * CT - s * ST, HIGH + a * ST + s * CT


def in_pod(P):
    out = np.zeros(P.shape[:-1], bool); g0, g1 = l2w(A1, -SQ), l2w(A2, -SQ)
    for xc in (-OFF, OFF):
        a, s, x = w2l(P, xc); t = np.clip(a / A1, 0, 1); snout = (a >= 0) & (a <= A1) & (np.hypot(np.maximum(np.abs(x) - SQ * t, 0), np.maximum(np.abs(s) - SQ * t, 0)) <= (1 - t) * R0 + 1e-9)
        box = (a >= A1) & (a <= A2) & (np.abs(x) <= SQ) & (np.abs(s) <= SQ) & (s <= CH[0][1] - np.maximum(a - CH[0][0], 0) * (CH[0][1] - CH[1][1]) / (CH[1][0] - CH[0][0]))
        q = np.stack([P[..., 1], P[..., 2]], -1); cr = lambda u, v: (v[0] - u[0]) * (q[..., 1] - u[1]) - (v[1] - u[1]) * (q[..., 0] - u[0]); d = [cr(g0, g1), cr(g1, C), cr(C, g0)]
        out |= snout | box | ((np.abs(x) <= SQ) & (((d[0] >= 0) & (d[1] >= 0) & (d[2] >= 0)) | ((d[0] <= 0) & (d[1] <= 0) & (d[2] <= 0))))
    return out


def in_rim(P):
    x, h, z = np.abs(P[..., 0]), P[..., 1], P[..., 2]; b = h - INNER
    s = np.where(b <= NB, NW + b * (NBH - NW) / NB, NBH + (b - NB) * (T - NBH) / (A[0] - INNER - NB)); wz = NHALF + NRAMP * np.clip((z - NW) / (T - NW), 0, 1)
    band = (b >= 0) & (h <= A[0]) & (z <= T) & ((z <= s) | (x >= wz))
    bev = (h > A[0]) & (h <= B[0]) & (z <= A[1] + (h - A[0]) * (B[1] - A[1]) / (B[0] - A[0])); lip = (h > B[0]) & (h <= C[0]) & (z <= B[1] + (h - B[0]) * (C[1] - B[1]) / (C[0] - B[0]))
    face = (h > C[0]) & (h <= D[0]) & (z <= C[1] + (h - C[0]) * (D[1] - C[1]) / (D[0] - C[0])); return band | bev | lip | face


def blocked(a, b, skip=0.0, step=0.4):
    """a → b 선분이 테두리 · 턱을 지나는가. a 에서 skip mm 까지는 안 봄(렌즈 끝이 턱 앞면 위라서)."""
    a, b = np.asarray(a, float), np.asarray(b, float); n = max(int(np.linalg.norm(b - a) / step), 2); k = np.linspace(0, 1, n)[1:-1]; k = k[k * np.linalg.norm(b - a) > skip]
    P = a + (b - a) * k[:, None]; P = P[(P[:, 1] > INNER - 1) & (P[:, 1] < D[0] + 1)]; return bool(len(P)) and bool((in_rim(P) | in_pod(P)).any())


def hidden(src, x, d, skip=0.0):
    """src 에서 볼 때 (x, 벽에서 d 앞) 패 앞면 가운데 세로선의 아래쪽이 가려지는 높이 mm."""
    for z in np.arange(0.25, 28.0, 0.25):
        if not blocked(src, (x, INNER - d, z), skip):
            return z - 0.25
    return 28.0


def cam_view(d):
    rows = []
    for x in XS:
        best = None
        for xc in (-OFF, OFF):
            lens = np.array([xc, INNER + SET, HIGH]); pts = {k: np.array(p) for k, p in {"c": (x, INNER - d, 14), "l": (x - 10.5, INNER - d, 14), "r": (x + 10.5, INNER - d, 14), "t": (x, INNER - d, 28), "b": (x, INNER - d, 0)}.items()}; uv = {}
            for k, p in pts.items():
                a, s, xx = w2l(p[None], xc); zc = -a[0]; r = math.hypot(xx[0], s[0]); th = math.atan2(r, zc); uv[k] = (F * th * xx[0] / max(r, 1e-9), F * th * s[0] / max(r, 1e-9))
            ins = lambda q: abs(q[0]) <= W / 2 and abs(q[1]) <= H / 2
            if not ins(uv["c"]):
                continue
            v = lens - pts["c"]; ang = math.degrees(math.acos(v[1] / np.linalg.norm(v)))
            if best is None or ang < best[0]:
                best = (ang, all(ins(q) for q in uv.values()), abs(uv["r"][0] - uv["l"][0]), hidden(lens, x, d, 1.5), blocked(lens, pts["c"], 1.5))
        rows.append(best)
    ok = [r for r in rows if r and not r[4]]; return len(ok), sum(r[1] for r in ok), max((r[3] for r in ok), default=28), min((r[2] for r in ok), default=0), max((r[0] for r in ok), default=0)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    pts = {"주둥이 앞 위": l2w(0, R0), "상자 꼭대기": l2w(*CH[0]), "뒤끝 위": l2w(*CH[1]), "뒤끝 아래": l2w(A2, -SQ), "상자 밑 앞": l2w(A1, -SQ), "렌즈 아래 끝": l2w(0, -8.25)}
    print("턱 끝점(h, 펠트 위 z): " + " · ".join(f"{k} ({v[0]:.1f}, {v[1]:.1f})" for k, v in pts.items()))
    print("카메라가 보는 손패 — 벽 ~ 손패 mm | 중심 /14 | 온전 /14 | 아래 가림 최대 mm | 최소 가로 px | 최악 시선각°")
    for d in (20, 25, 37, 53, 64, 75, 94):
        n, f, hid, px, ang = cam_view(d); print(f"  {d:3d} | {n:2d} | {f:2d} | {hid:5.2f} | {px:6.1f} | {ang:5.1f}")
    print("앉은 사람이 보는 자기 손패 — 아래 가림 최대 mm(그 패의 x), 거리 25 / 37 / 53 / 64 mm")
    for name, (eh, ez) in EYES.items():
        eye = (0.0, eh, ez); o = []
        for d in (25, 37, 53, 64):
            v = [(max(hidden(eye, x + dx, d) for dx in (-10.5, 0, 10.5)), x) for x in XS]; m = max(v); o.append(f"{m[0]:4.1f}(x {m[1]:+.1f})")
        print(f"  {name}: " + " · ".join(o))
    aw, ah = 172.3, 107.7; uf = np.array([C[0] - D[0], C[1] - D[1]]); L = float(np.hypot(*uf)); uf /= L; m = (np.array(C) + np.array(D)) / 2
    print(f"앉은 사람이 보는 자기 화면 — 유효 화면 {aw} × {ah} mm(위끝 h {m[0] + uf[0] * ah / 2:.1f} · z {m[1] + uf[1] * ah / 2:.1f}), 격자 41 × 25")
    for name, (eh, ez) in EYES.items():
        eye = (0.0, eh, ez); hid = 0; deep = 0.0; where = set()
        for i, u in enumerate(np.linspace(-aw / 2, aw / 2, 41)):
            for j, v in enumerate(np.linspace(ah / 2, -ah / 2, 25)):
                q = m + uf * v + np.array([uf[1], -uf[0]]) * 0.4          # 화면 면에서 바깥으로 0.4
                a, b = np.asarray(eye), np.array([u, q[0], q[1]]); n = max(int(np.linalg.norm(b - a) / 0.4), 2); k = np.linspace(0, 1, n)[1:-1]; P = a + (b - a) * k[:, None]; P = P[(np.linalg.norm(P - b, axis=1) > 2.0) & (P[:, 1] < D[0] + 40)]
                if (in_pod(P) | (in_rim(P) & (P[:, 1] <= C[0]))).any():                      # 화면 면 자체(C 아래)는 가리는 것으로 안 침
                    hid += 1; deep = max(deep, ah / 2 - v); where.add(round(float(u)))
        print(f"  {name}: 가려진 점 {hid}/{41 * 25} = {100 * hid / (41 * 25):.1f}% · 화면 위끝에서 {deep:.1f} mm 까지" + (f" · x {min(where)} ~ {max(where)}" if where else ""))
