"""벽 속 카메라(4 cm 뒤)가 내다볼 벽의 창 — 크기, 창 위에 남는 벽이 버티는 정도, 덮개를 세워 달 때 맞은편에 비치는 범위. 2026-12-23 사용자 "벽쪽이 길게 뚫려 있어야 될거 같은데".

  python -X utf8 slot_calc.py
어림 계산이다(재료 = 출력물 PETG 로 보고 탄성 2,000 MPa, 창 위 벽 = 높이 18.3 · 두께 6 에 LED 홈 8 × 4 를 빼고 윗띠 40 × 4 를 더한 단면).
"""
import math
import sys

DEPTH, OFF, LO, HI, WALL_T, WALL_H, HAND = 42.0, 80.0, 7.1, 26.7, 6.0, 45.0, 53.0          # 렌즈 끝 ~ 벽 안쪽 면, 카메라 좌우, 창 아래 · 위(펠트 위), 벽 두께 · 높이, 벽 ~ 손패


def window(hfov):
    h = DEPTH * math.tan(math.radians(hfov / 2)); return OFF - h, OFF + h


def sag(span, load=50.0, e=2000.0):
    """창 위에 남은 벽을 양끝 받친 보로 보고 가운데를 load(N)로 누를 때 처짐(mm) · 아래쪽 응력(MPa)."""
    parts = ((6 * 18.3, 26.7 + 18.3 / 2, 6 * 18.3 ** 3 / 12), (-4 * 8, 37.0, -4 * 8 ** 3 / 12), (40 * 4, 43.0, 40 * 4 ** 3 / 12)); a = sum(p[0] for p in parts); c = sum(p[0] * p[1] for p in parts) / a
    i = sum(p[2] + p[0] * (p[1] - c) ** 2 for p in parts); return load * span ** 3 / (48 * e * i), load * span / 4 * (c - 26.7) / i


def mirror(eye_back, eye_h, top, d=HAND):
    """맞은편 사람(눈 = 내 벽에서 eye_back · 펠트 위 eye_h)이 세운 덮개(위끝 top)에 비쳐 볼 수 있는 내 패 앞면의 높이(바닥에서 mm)."""
    k = d / (eye_back + d); return (top - k * eye_h) / (1 - k)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    for f in (120, 125):
        a, b = window(f); gap = 2 * a; print(f"화각 {f}°: 카메라마다 창 폭 {b - a:.1f} mm(벽 안쪽 면) · 높이 {HI - LO:.1f} mm, 두 창 사이 {'살 ' + format(gap, '.1f') + ' mm' if gap > 0 else '이어짐(겹침 ' + format(-gap, '.1f') + ' mm)'}, 끝에서 끝 {2 * b:.0f} mm = 벽 750 mm 의 {100 * 2 * b / 750:.0f}%")
    for span, name in ((145.5, "창 하나(가운데 기둥 있음)"), (321.0, "기둥 없이 이어진 창")):
        for load in (50, 200):
            d, s = sag(span, load); print(f"  {name} {span:.0f} mm 를 {load / 9.8:.0f} kg 으로 누름: 처짐 {d:.1f} mm · 응력 {s:.0f} MPa")
    print("맞은편에 비치는 내 패 높이(세운 덮개, 위끝 26.7): ", {f"눈 {b} · {h}": round(mirror(b, h, HI), 1) for b, h in ((950, 470), (1000, 430), (1120, 400), (1200, 380))})
    print("  덮개 대신 벽 전체(높이 45)가 번들거리면: ", {f"눈 {b} · {h}": round(mirror(b, h, WALL_H), 1) for b, h in ((1000, 430), (1120, 400))}, "· 벽 18 이면", round(mirror(1000, 430, 18), 1), "· 매장 벽 11 이면", round(mirror(1000, 430, 11), 1))
    for t in (5, 10, 15):
        e = math.degrees(math.atan2(430 - 20, 1000)); r = e + 2 * t; print(f"  덮개를 {t}° 앞으로 숙이면: 맞은편 시선({e:.0f}° 내려봄)이 비친 뒤 {r:.0f}° 로 내려감 → 창 높이 20 에서 {20 / math.tan(math.radians(r)):.0f} mm 앞 펠트에 닿음(손패는 {HAND:.0f} mm 앞)")
    print("들어갈 수 있는 것(창 높이 19.6, 문턱 7.1): 눕힌 패(두께 16.5)는 문턱에 걸림 · 점봉(두께 3 ~ 6) · 주사위 · 동전 · 손가락 끝 · 먼지 · 튄 음료는 들어감")
