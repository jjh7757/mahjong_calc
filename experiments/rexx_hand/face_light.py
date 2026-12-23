"""손패 앞면이 받는 주변 빛(계산) — 테두리 벽 · 윗면 · 카메라 턱 · 앉은 사람 몸이 가리는 만큼. 2026-12-23 사용자 "3번 안에 들어 있어서 그늘생기잖아".

  python -X utf8 face_light.py
빛 = 위쪽 반구가 고르게 밝다고 봄(천장과 방 벽이 같은 밝기). 세운 패의 앞면(벽 · 앉은 사람 쪽을 봄) 위의 점에서 트인 방향만 모아 더한다.
값 = 아무것도 안 가릴 때의 %. 반사광(펠트 · 테두리 · 옷)과 LED 는 넣지 않았다. 자리: s = 벽에서 바깥(사람 쪽)으로 mm, 높이 = 펠트 위 mm.
"""
import sys

import numpy as np

U = 53.0                                                    # 벽 ~ 손패 앞면
SHAPES = {                                                  # 테두리 윗면 꺾은선 (s, 높이) · 카메라 턱 (x0, x1, s0, s1, 앞 높이, 뒤 높이)
    "매장 탁자(벽 1.1 cm)": ([(0, 11), (70, 11)], []),
    "② 테두리 위에 낮게": ([(0, 18), (34, 40), (50, 45), (63, 33)], [(57.5, 102.5, 35, 72, 60, 81), (-102.5, -57.5, 35, 72, 60, 81)]),
    "③ 벽 속 4 cm(틀 98 cm)": ([(0, 45), (74, 45), (87, 33)], []),
    "지금 도면(벽 4.5 cm)": ([(0, 45), (50, 45), (63, 33)], []),
}
BODY = ((220, -220, 220, 295), (200, -80, 80, 515))         # 앉은 사람: (s, x0, x1, 위끝) 몸통 · 머리 — 틀 끝(s = 100)에서 12 cm 뒤, 어깨 펠트 위 29.5 cm
PHI, EPS = np.meshgrid(np.radians(np.arange(-89.5, 90, 1.0)), np.radians(np.arange(0.5, 90, 1.0))); W = np.cos(PHI) * np.cos(EPS) ** 2; M = np.tan(EPS) / np.cos(PHI); TP = np.tan(PHI)


def open_dirs(shape, x0, z0, body=True, u=U):
    """앞면의 점 (x0, z0)에서 방향마다 트였는지."""
    prof, pods = shape; ok = np.ones(PHI.shape, bool)
    for s, h in prof:
        ok &= z0 + M * (s + u) >= h
    for xa, xb, sa, sb, ha, hb in pods:
        with np.errstate(divide="ignore", invalid="ignore"):
            t0, t1 = (xa - x0) / TP - u, (xb - x0) / TP - u          # 광선이 턱의 x 범위를 지나는 s 구간
        lo, hi = np.maximum(np.minimum(t0, t1), sa), np.minimum(np.maximum(t0, t1), sb); hit = lo < hi
        for s in (lo, hi):
            top = ha + (hb - ha) * np.clip((s - sa) / (sb - sa - 9), 0, 1); ok &= ~(hit & (z0 + M * (s + u) < top))
    if body:
        for s, xa, xb, top in BODY:
            x = x0 + (s + u) * TP; ok &= ~((x >= xa) & (x <= xb) & (z0 + M * (s + u) <= top))
    return ok


def light(shape, x0, z0, body=True, u=U):
    return 100 * W[open_dirs(shape, x0, z0, body, u)].sum() / W.sum()


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8"); xs, zs = np.arange(-126, 127, 21.0), (3.0, 14.0, 25.0)
    for body in (True, False):
        print(f"\n== 앉은 사람 {'있음' if body else '없음'} — 손패 13장 · 앞면의 아래(3 mm) / 가운데(14) / 위(25) 가 받는 빛(가림 없을 때의 %), 줄 평균 | 가장 어두운 패 | 가장 밝은 패")
        ref = None
        for name, shape in SHAPES.items():
            A = np.array([[light(shape, x, z, body) for x in xs] for z in zs]); ref = A.mean() if ref is None else ref
            print(f"  {name:20s} 아래 {A[0].mean():4.1f} · 가운데 {A[1].mean():4.1f} · 위 {A[2].mean():4.1f} | 앞면 평균 {A.mean():4.1f} (매장 = 100 이면 {100 * A.mean() / ref:3.0f}) | 가장 어두운 패 {A.mean(0).min():4.1f} · 밝은 패 {A.mean(0).max():4.1f} | 위아래 차 {A[2].mean() / max(A[0].mean(), 1e-9):.1f}배")
    print("\n== 손패가 벽에서 3.7 / 5.3 / 6.8 cm 일 때 앞면 평균(앉은 사람 있음)")
    for name, shape in SHAPES.items():
        print(f"  {name:20s}", " / ".join(f"{np.mean([light(shape, x, z, True, u) for x in xs for z in zs]):4.1f}" for u in (37.0, 53.0, 68.0)))
