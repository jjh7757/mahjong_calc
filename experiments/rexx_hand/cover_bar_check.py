"""카메라 두 대를 한 덮개로 감싸면(2026-12-23 사용자 그림) 앉은 사람의 내 패 · 내 화면이 얼마나 더 가려지나 — 숫자만으로 셈.

  PYTHONDONTWRITEBYTECODE=1 python -X utf8 cover_bar_check.py <pods|bar|saddle>
pods = 지금 모델(카메라마다 따로), bar = 한 덩어리(카메라 자리의 단면을 두 카메라 바깥 끝까지 그대로 이음),
saddle = 한 덩어리인데 두 카메라 사이만 낮춤(윗면을 광축 높이까지 — 선 · 조명이 지나갈 낮은 다리).
low_check.py 의 테두리 · 턱 모양과 가림 계산을 그대로 쓰고, 턱 모양 함수만 바꿔 끼운다.
"""
import sys

import numpy as np

import low_check as lc

HALF = lc.OFF + lc.SQ                                        # 한 덩어리의 반폭(바깥 끝 = 지금 턱의 바깥 끝) 102


def section(a, s, top=None):
    """카메라 자리 단면(x = 카메라 가운데)에서 턱 안인가 — 주둥이(높이가 앞 R0 → 뒤 SQ 로 벌어짐) + 상자(뒤 위 모서리 깎음). top 을 주면 윗면을 s ≤ top 으로 자른다."""
    t = np.clip(a / lc.A1, 0, 1); hs = lc.R0 + (lc.SQ - lc.R0) * t
    snout = (a >= 0) & (a <= lc.A1) & (np.abs(s) <= hs)
    box = (a >= lc.A1) & (a <= lc.A2) & (np.abs(s) <= lc.SQ) & (s <= lc.CH[0][1] - np.maximum(a - lc.CH[0][0], 0) * (lc.CH[0][1] - lc.CH[1][1]) / (lc.CH[1][0] - lc.CH[0][0]))
    m = snout | box
    return m if top is None else m & (s <= top)


def foot(P):
    g0, g1 = lc.l2w(lc.A1, -lc.SQ), lc.l2w(lc.A2, -lc.SQ); q = np.stack([P[..., 1], P[..., 2]], -1)
    cr = lambda u, v: (v[0] - u[0]) * (q[..., 1] - u[1]) - (v[1] - u[1]) * (q[..., 0] - u[0]); d = [cr(g0, g1), cr(g1, lc.C), cr(lc.C, g0)]
    return ((d[0] >= 0) & (d[1] >= 0) & (d[2] >= 0)) | ((d[0] <= 0) & (d[1] <= 0) & (d[2] <= 0))


def make(kind):
    pods = lc.in_pod

    def bar(P):
        a, s, x = lc.w2l(P, 0.0); inx = np.abs(x) <= HALF
        if kind == "bar":
            return inx & (section(a, s) | foot(P))
        mid = np.abs(x) < lc.OFF - lc.SQ                     # 두 카메라 사이(지금 턱의 안쪽 끝 사이)
        return inx & (np.where(mid, section(a, s, 0.0), section(a, s)) | foot(P))
    return pods if kind == "pods" else bar


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8"); kind = sys.argv[1] if len(sys.argv) > 1 else "bar"; lc.in_pod = make(kind)
    name = {"pods": "따로 둘(지금 모델)", "bar": "한 덩어리(그림대로)", "saddle": "한 덩어리 · 사이만 낮춤"}[kind]
    print(f"[{name}] 덮개 폭 {'44 × 2' if kind == 'pods' else f'{2 * HALF:.0f}'} mm")
    n, f, hid, px, ang = lc.cam_view(53); print(f"  카메라가 보는 손패(53 mm): 중심 {n}/14 · 온전 {f}/14 · 아래 가림 {hid:.2f} mm · 최소 가로 {px:.1f} px · 최악 각 {ang:.1f}°")
    for pose, (eh, ez) in lc.EYES.items():
        eye = (0.0, eh, ez); o = []
        for d in (25, 37, 53, 64):
            v = [max(lc.hidden(eye, x + dx, d) for dx in (-10.5, 0, 10.5)) for x in lc.XS]; o.append(f"{d} mm: 최대 {max(v):4.1f} · 가려진 패 {sum(q > 0.3 for q in v):2d}/14 · 평균 {np.mean(v):4.1f}")
        print(f"  내 손패 · {pose}: " + " | ".join(o))
    aw, ah = 172.3, 107.7; uf = np.array([lc.C[0] - lc.D[0], lc.C[1] - lc.D[1]]); L = float(np.hypot(*uf)); uf /= L; m = (np.array(lc.C) + np.array(lc.D)) / 2
    for pose, (eh, ez) in lc.EYES.items():
        eye = (0.0, eh, ez); hid = 0; deep = 0.0
        for u in np.linspace(-aw / 2, aw / 2, 41):
            for v in np.linspace(ah / 2, -ah / 2, 49):
                q = m + uf * v + np.array([uf[1], -uf[0]]) * 0.4
                a, b = np.asarray(eye), np.array([u, q[0], q[1]]); k = np.linspace(0, 1, max(int(np.linalg.norm(b - a) / 0.4), 2))[1:-1]; P = a + (b - a) * k[:, None]; P = P[(np.linalg.norm(P - b, axis=1) > 2.0) & (P[:, 1] < lc.D[0] + 40)]
                if (lc.in_pod(P) | (lc.in_rim(P) & (P[:, 1] <= lc.C[0]))).any():
                    hid += 1; deep = max(deep, ah / 2 - v)
        print(f"  내 화면 · {pose}: 가려진 점 {100 * hid / (41 * 49):.1f}% · 위끝에서 {deep:.1f} mm 까지")
