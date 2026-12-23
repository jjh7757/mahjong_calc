"""개념도 껍데기(rim.style = shell): 기계 상자를 통째로 감싸는 한 덩어리 바깥 몸통 + 매립 화면.

단면(자리 0, 탁자 중심에서 바깥으로 h, 높이 z):
  A 윗띠 바깥 끝(z = 윗면 T)            h = 안쪽 벽 + top_band_w
  B 작은 깎음 아래 끝                    h = A + edge_bevel_w
  C 화면 면 위끝                         h = 바깥 반폭 - face_h·tan(face_tilt)
  D 화면 면 아래끝(가장 넓음)             h = 바깥 반폭
  E 곧은 치마 아래끝                     h = 바깥 반폭 - skirt_in(0 이면 개념도 그대로)
  F 바닥판(밑 깎음이 안으로 들어감)       h = E - bottom_step_in
높이마다 모서리를 c 만큼 45° 로 깎은 팔각형을 두고 '곧은 선 잇기(ruled loft)' 로 이어 모서리에 삼각 면을 만든다.
속은 wall_t 만큼 안으로 줄인 팔각형 잇기로 파내고, 펠트 쪽 안쪽 벽(inner_wall_t)만 남긴다.
바닥판 가운데는 받침대 윗판이 지나가는 구멍.
손패 카메라를 테두리 위에 낮게 얹는 배치(camera.layout = rim_top_low)면 변마다 가운데 30 cm 의 벽 · 윗띠를 낮춘다(low_notch).
나누기: 화면 면 아래끝(D) 높이에서 위 · 아래로 가르고, rim.split = four 면 모서리 대각선으로 네 조각씩.
"""

from __future__ import annotations

import math

import numpy as np
from build123d import Align, Box, Cylinder, Part, Plane, Polygon, Pos, Rot, extrude, loft

from params import Params
from table_envelope import box_bottom_z, felt_z, seat_matrix, seat_rotate

A_MIN = (Align.CENTER, Align.CENTER, Align.MIN)
SEAT_KO = ["남", "동", "북", "서"]
K = math.sqrt(2) - 1      # 벽 두께 t 만큼 안으로 줄일 때 깎은 다리 길이가 줄어드는 비율


def octagon(h: float, c: float) -> list[tuple[float, float]]:
    """반폭 h, 모서리 깎은 다리 c 인 팔각형 꼭짓점(반시계, 자리 0 변 왼쪽 끝부터)."""
    return [(-h + c, -h), (h - c, -h), (h, -h + c), (h, h - c),
            (h - c, h), (-h + c, h), (-h, h - c), (-h, -h + c)]


def levels(prm: Params) -> dict[str, tuple[float, float, float]]:
    """껍데기 바깥 높이 단계 {이름: (z, h, c)}."""
    s, r, m = prm.shell, prm.rim, prm.mech
    fz = felt_z(prm)
    T = fz + r.h_above_felt
    inner = r.inner_half(m)
    oh = r.outer_half
    zA, hA = T, inner + s.top_band_w
    zB, hB = T - s.edge_bevel_h, hA + s.edge_bevel_w
    zC = T - s.face_top_drop
    hC = oh - s.face_h * math.tan(math.radians(s.face_tilt))
    zD, hD = zC - s.face_h, oh
    zE, hE = zD - s.skirt_h, oh - s.skirt_in
    zF = box_bottom_z(prm) - s.floor_gap - s.wall_t
    hF = hE - s.bottom_step_in
    cE = s.c_max if s.c_skirt < 0 else s.c_skirt
    L = {"F": (zF, hF, s.c_bottom), "E": (zE, hE, cE), "D": (zD, hD, s.c_max),
         "C": (zC, hC, s.c_face_top), "B": (zB, hB, s.c_bevel), "A": (zA, hA, s.c_top)}
    zs = [v[0] for v in L.values()]
    assert all(a < b for a, b in zip(zs, zs[1:])), f"껍데기 높이 단계 순서가 꼬임: {L}"
    assert hB <= hC + 1e-6, f"화면 면 위끝(h={hC:.0f})이 윗띠 깎음(h={hB:.0f})보다 안쪽 — face_tilt · face_h · top_band_w 를 줄일 것"
    assert zE > zF + 5, "치마 아래끝이 바닥판보다 낮음 — skirt_h · face_h 를 줄이거나 기계 상자 높이 확인"
    # 기계 상자 모서리(대각선 거리)가 껍데기 속 안에 들어가는지
    mech_diag = (max(m.outer_w, m.outer_d) / 2 + r.box_clearance) * math.sqrt(2)
    for name in ("E", "D"):
        z, h, c = L[name]
        assert (2 * (h - s.wall_t) - c) / math.sqrt(2) > mech_diag, f"{name} 높이에서 껍데기 모서리가 기계 상자 모서리를 침범"
        assert h - s.wall_t >= max(m.outer_w, m.outer_d) / 2 + r.box_clearance - 1e-6, f"{name} 높이에서 껍데기 옆면이 기계 상자 옆면을 침범(skirt_in 이 큼)"
    return L


def _interp(L, z):
    """바깥 단계 사이를 높이 z 에서 선형 보간한 (h, c)."""
    items = sorted(L.values())
    for (z0, h0, c0), (z1, h1, c1) in zip(items, items[1:]):
        if z0 <= z <= z1:
            t = (z - z0) / (z1 - z0)
            return h0 + t * (h1 - h0), c0 + t * (c1 - c0)
    raise ValueError(z)


def _loft(lv: list[tuple[float, float, float]]) -> Part:
    secs = [Pos(0, 0, z) * Polygon(*octagon(h, c), align=None) for z, h, c in lv]
    return loft(secs, ruled=True)


# ---------------------------------------------------------------- 낮춘 벽(camera.layout = rim_top_low)
def side_prism(pts, half: float, x0: float = 0.0) -> Part:
    """자리 0 단면 다각형 [(가운데에서 바깥 거리 h, 높이 z)] 을 변 방향으로 x0 ± half 만큼 늘인 기둥."""
    return extrude(Plane(origin=(x0, 0, 0), x_dir=(0, -1, 0), z_dir=(-1, 0, 0)) * Polygon(*pts, align=None), half, both=True)


def low_surface(prm: Params) -> list[tuple[float, float]]:
    """낮춘 테두리 윗면의 단면 꺾은선 [(가운데에서 바깥 거리 h, 높이 z)]: 벽면 → 꺾이는 곳 → 윗띠 바깥 끝 A."""
    c, fz, inner = prm.camera, felt_z(prm), prm.rim.inner_half(prm.mech)
    T, hA, _ = levels(prm)["A"]
    return [(inner, fz + c.notch_wall_h), (inner + c.notch_back, fz + c.notch_back_h), (hA, T)]


def low_notch(prm: Params) -> tuple[Part, Part]:
    """자리 0 의 낮춘 벽 (더할 살, 파낼 것). 단면의 낮춘 면은 꺾은선 (벽면, notch_wall_h) → (notch_back 뒤, notch_back_h) → 윗띠 바깥 끝 A.
    정면에서는 사다리꼴(바닥 쪽 반폭 notch_half, 윗면 높이에서 + notch_ramp). 살은 낮춘 면 아래와 양끝 벽 바깥에 면에 수직으로 wall_t 두께."""
    c, t = prm.camera, prm.shell.wall_t
    inner = prm.rim.inner_half(prm.mech)
    T, hA, _ = levels(prm)["A"]
    surf = low_surface(prm)
    assert surf[0][1] < surf[1][1] < T and inner < surf[1][0] < hA, "낮춘 벽 단면 순서가 꼬임 — notch_* 확인"
    k = c.notch_ramp / (T - surf[0][1])                       # 양끝 벽: 높이 1 에 옆으로 벌어지는 폭
    up = 20.0                                                 # 윗면 위로 넉넉히 파냄

    def front(grow, z0, z1):
        """정면 사다리꼴(양끝 벽을 grow 만큼 바깥으로)을 벽 ~ 윗띠 바깥 끝까지 늘인 기둥."""
        x = lambda z: c.notch_half + k * (z - surf[0][1]) + grow
        sk = Polygon((-x(z0), z0), (x(z0), z0), (x(z1), z1), (-x(z1), z1), align=None)
        return extrude(Plane(origin=(0, 0, 0), x_dir=(1, 0, 0), z_dir=(0, -1, 0)) * sk, hA + 20)

    # 낮춘 면을 아래로 t 만큼(면에 수직) 옮긴 꺾은선
    g = [(b[1] - a[1]) / (b[0] - a[0]) for a, b in zip(surf, surf[1:])]
    d = [t * math.hypot(1.0, s) for s in g]
    hm = (surf[0][1] - d[0] - g[0] * surf[0][0] - surf[1][1] + d[1] + g[1] * surf[1][0]) / (g[1] - g[0])
    low = [(surf[0][0], surf[0][1] - d[0]), (hm, surf[1][1] - d[1] + g[1] * (hm - surf[1][0])), (hA, T - d[1])]
    z0 = low[0][1] - 1.0
    fill = side_prism([(inner, T), *low, (hA, T)], 400.0) & front(t * math.hypot(1.0, k), z0, T)
    cut = side_prism([(inner - 1, T + up), (inner - 1, surf[0][1]), *surf, (hA, T + up)], 400.0) & front(0.0, z0, T + up)
    return fill, cut


def shell_body(prm: Params, floor_hole_half: float) -> Part:
    s, r = prm.shell, prm.rim
    L = levels(prm)
    fz = felt_z(prm)
    T = L["A"][0]
    inner = r.inner_half(prm.mech)
    order = ["F", "E", "D", "C", "B", "A"]
    outer = _loft([L[k] for k in order])

    t = s.wall_t
    inn = []
    zF = L["F"][0]
    h, c = _interp(L, zF + t)
    inn.append((zF + t, h - t, c - K * t))
    for k in ("E", "D", "C", "B"):
        z, h, c = L[k]
        inn.append((z, h - t, c - K * t))
    h, c = _interp(L, T - t)
    inn.append((T - t, h - t, c - K * t))
    cavity = _loft(inn)
    wall = inner + s.inner_wall_t
    cavity -= Pos(0, 0, fz) * Box(2 * wall, 2 * wall, T - fz + 10, align=A_MIN)   # 펠트 쪽 안쪽 벽 남김
    body = outer - cavity
    body -= Pos(0, 0, fz - 1) * Box(2 * inner, 2 * inner, T - fz + 5, align=A_MIN)  # 펠트 구멍
    body -= Pos(0, 0, zF - 1) * Box(2 * floor_hole_half, 2 * floor_hole_half, t + 2, align=A_MIN)
    if prm.camera.layout == "rim_top_low":
        fill, cut = low_notch(prm)
        body = body + [seat_rotate(fill, k) for k in range(4)] - [seat_rotate(cut, k) for k in range(4)]
    if prm.overhead.enabled:      # 위 카메라 선 구멍: 아치 받침 바로 밑 윗띠
        import arch as arch_mod
        bc = arch_mod.geometry(prm)["base_c"]
        body -= Pos(bc[0], bc[1], T - t - 1) * Cylinder(prm.overhead.cable_hole_d / 2, t + 2, align=A_MIN)
    return body


def corner_pads(prm: Params, skip_corner: int | None) -> list[tuple[str, Part]]:
    """모서리 윗띠 위 장식 판(개념도의 작은 네모 판). skip_corner = 아치가 선 모서리."""
    s, r = prm.shell, prm.rim
    L = levels(prm)
    T, hA, cA = L["A"]
    inner = r.inner_half(prm.mech)
    d_in = inner * math.sqrt(2)
    d_out = (2 * hA - cA) / math.sqrt(2)
    d = (d_in + d_out) / 2
    out = []
    for k in range(4):
        if skip_corner is not None and k == skip_corner:
            continue
        # 모서리 k: 0 = (+X,-Y) 에서 반시계로 90° 씩
        pad = Pos(d / math.sqrt(2), -d / math.sqrt(2), T) * Rot(0, 0, 45) * Box(s.pad_len, s.pad_w, s.pad_h, align=A_MIN)
        out.append((f"장식판_모서리{k}", seat_rotate(pad, k)))
    return out


# ---------------------------------------------------------------- 매립 화면(side_flush)
def face_frame(prm: Params) -> dict:
    """자리 0 화면 면(C~D)의 좌표 틀: top · bot(변 가운데 위 · 아래 끝), n(바깥), up(면 위쪽), right(플레이어 오른쪽),
    flat_half(모서리 깎은 면이 시작하기 전까지의 반길이)."""
    L = levels(prm)
    zC, hC, cC = L["C"]
    zD, hD, cD = L["D"]
    top = np.array([0.0, -hC, zC])
    bot = np.array([0.0, -hD, zD])
    n = np.array([0.0, -(zC - zD), hD - hC]); n /= np.linalg.norm(n)
    up = (top - bot) / np.linalg.norm(top - bot)
    return {"top": top, "bot": bot, "n": n, "up": up, "right": np.array([1.0, 0.0, 0.0]),
            "len": float(np.linalg.norm(top - bot)), "flat_half": min(hC - cC, hD - cD)}


def on_face_box(F: dict, center, w: float, h: float, depth: float, off: float = 0.0) -> Part:
    """화면 면에 나란한 상자: 바깥쪽 면이 center - n·off 에 있고 안쪽으로 depth."""
    c = np.asarray(center, float) - F["n"] * (off + depth / 2)
    return Plane(origin=tuple(c), x_dir=tuple(F["right"]), z_dir=tuple(F["n"])) * Box(w, h, depth)


def flush_display_seat0(prm: Params) -> dict:
    """자리 0 화면: 화면 면(C~D)에 앞면을 맞춰 박는다. panel = LCD 모듈 상자, mount = 둘레 틀(트림),
    glass = 화면 유리 네 꼭짓점(그림용), cuts = 껍데기에서 파낼 주머니 · 틀 자리."""
    d, s = prm.display, prm.shell
    F = face_frame(prm)
    top, bot, n, up, right, face_len = F["top"], F["bot"], F["n"], F["up"], F["right"], F["len"]
    W, H = d.outer_wh
    tw, th = W + 2 * d.flush_trim, H + 2 * d.flush_trim
    assert th + 4 <= face_len, f"화면 + 틀 세로 {th:.0f}mm 가 화면 면 길이 {face_len:.0f}mm 보다 김 — shell.face_h 를 키울 것"
    c_front = top + (bot - top) * d.flush_pos + right * d.flush_offset
    # 화면이 면 안에 있는지(면 위 · 아래 끝, 모서리 깎은 면 시작 전)
    along = (c_front - top) @ (-up)
    assert along - th / 2 >= 2 and along + th / 2 <= face_len - 2, "화면 틀이 화면 면 위 · 아래로 넘침 — flush_pos 확인"
    flat_half = F["flat_half"]
    assert abs(d.flush_offset) + tw / 2 <= flat_half - 3, \
        f"화면 틀 끝 {abs(d.flush_offset) + tw / 2:.0f}mm 가 모서리 깎은 면({flat_half:.0f}mm)에 걸림 — flush_offset 을 줄일 것"

    def on_face(center_front, w, h, depth, out=0.0):
        """앞면이 center_front + n·out 인, 깊이 depth(안쪽으로) 상자."""
        c = center_front + n * out - n * depth / 2
        return Plane(origin=tuple(c), x_dir=tuple(right), z_dir=tuple(n)) * Box(w, h, depth)

    cl = d.flush_clear
    panel = on_face(c_front, W, H, d.thickness)
    trim = on_face(c_front, tw, th, d.flush_trim_t) - on_face(c_front, W + 2 * cl, H + 2 * cl, d.flush_trim_t + 2, 1)
    cuts = [on_face(c_front, W + 2 * cl, H + 2 * cl, d.thickness + s.wall_t + 4, 1),
            on_face(c_front, tw + 2 * cl, th + 2 * cl, d.flush_trim_t + 1, 1)]
    aw, ah = d.active_wh
    g = c_front + n * 0.4
    glass = [g - right * aw / 2 - up * ah / 2, g + right * aw / 2 - up * ah / 2,
             g + right * aw / 2 + up * ah / 2, g - right * aw / 2 + up * ah / 2]
    return {"panel": panel, "mount": trim, "center": c_front, "normal": n, "up": up, "right": right,
            "glass": glass, "cuts": cuts}


def flush_displays(prm: Params) -> list[dict]:
    d0 = flush_display_seat0(prm)
    out = []
    for k in range(4):
        mm = seat_matrix(k)
        out.append({"seat": k, "panel": seat_rotate(d0["panel"], k), "mount": seat_rotate(d0["mount"], k),
                    "center": mm @ d0["center"], "normal": mm @ d0["normal"],
                    "glass": [mm @ q for q in d0["glass"]]})
    return out


def flush_display_cuts(prm: Params) -> list[Part]:
    d0 = flush_display_seat0(prm)
    return [seat_rotate(c, k) for k in range(4) for c in d0["cuts"]]


# ---------------------------------------------------------------- 나누기
def _quadrant(k: int) -> Part:
    big = 3000.0
    tri = Polygon((0, 0), (-big, -big), (big, -big), align=None)
    return seat_rotate(Pos(0, 0, -10) * extrude(tri, 4000, dir=(0, 0, 1)), k)


def split_shell(prm: Params, body: Part) -> list[tuple[str, Part]]:
    zD = levels(prm)["D"][0]
    big = 4000.0
    upper = body & (Pos(0, 0, zD) * Box(big, big, big, align=A_MIN))
    lower = body & (Pos(0, 0, zD - big) * Box(big, big, big, align=A_MIN))
    if prm.rim.split == "one":
        return [("껍데기_위", upper), ("껍데기_아래", lower)]
    out = []
    for nm, part in (("위", upper), ("아래", lower)):
        for k in range(4):
            out.append((f"껍데기_{nm}_{SEAT_KO[k]}", part & _quadrant(k)))
    return out
