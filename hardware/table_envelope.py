"""기계 상자 · 간섭 금지 구역 · 패 자리 — 자리 채움용 단순 모델.

진짜 기계 상자 모양이 아니다. 실측 전까지 '이 안으로 들어가면 안 된다' 는 상자 · 원기둥만 둔다.
모든 치수는 params.MechBox / Tiles / Rim 에서 온다(대부분 '실측 필요').
"""

from __future__ import annotations

import math

import numpy as np
from build123d import Align, Box, Cylinder, Part, Pos, Rectangle, Axis, Sketch

from params import Params

A_MIN = (Align.CENTER, Align.CENTER, Align.MIN)   # 밑면 기준으로 세우기


# ---------------------------------------------------------------- 자리 돌리기
def seat_rotate(shape, seat: int):
    """자리 0 기준으로 만든 물체를 자리 seat 로 돌린다(Z 축 seat*90°)."""
    return shape.rotate(Axis.Z, 90 * seat) if seat % 4 else shape


def seat_matrix(seat: int) -> np.ndarray:
    a = math.radians(90 * seat)
    c, s = math.cos(a), math.sin(a)
    return np.array([[c, -s, 0.0], [s, c, 0.0], [0.0, 0.0, 1.0]])


def to_world(v, seat: int) -> np.ndarray:
    return seat_matrix(seat) @ np.asarray(v, dtype=float)


# ---------------------------------------------------------------- 높이
def felt_z(prm: Params) -> float:
    return prm.mech.felt_z


def box_bottom_z(prm: Params) -> float:
    return prm.mech.felt_z - prm.mech.height


# ---------------------------------------------------------------- 기계 상자
def mech_box(prm: Params) -> Part:
    m = prm.mech
    return Pos(0, 0, box_bottom_z(prm)) * Box(m.outer_w, m.outer_d, m.height, align=A_MIN)


def felt_face(prm: Params) -> Sketch:
    """펠트 윗면(두께 없는 면, 그림용)."""
    s = 2 * prm.rim.inner_half(prm.mech)
    return Pos(0, 0, felt_z(prm)) * Rectangle(s, s)


# ---------------------------------------------------------------- 손패 · 패산 배치(자리 0 기준 숫자)
def hand_tile_centers_x(prm: Params) -> list[float]:
    """자리 0 손패 14장의 X 중심. 13장은 붙여 세우고 오른쪽(+X)에 뽑은 패 1장을 띄운다."""
    t = prm.tiles
    n = t.hand_count
    xs = []
    x = -t.hand_len / 2 + t.w / 2
    for i in range(n):
        xs.append(x)
        if i == n - 2:
            x += t.w + t.drawn_gap
        else:
            x += t.w + t.tile_gap
    return xs


def hand_tile_box_center(prm: Params, x: float) -> tuple[float, float, float]:
    t = prm.tiles
    return (x, -t.hand_row_center_dist, felt_z(prm) + t.h / 2)


def hand_tile_face(prm: Params, x: float) -> dict:
    """자리 0 기준 손패 앞면(플레이어 쪽, 법선 -Y) 점들."""
    t = prm.tiles
    y = -t.hand_row_center_dist - t.t / 2
    zc = felt_z(prm) + t.h / 2
    return {
        "center": np.array([x, y, zc]),
        "left": np.array([x - t.w / 2, y, zc]),
        "right": np.array([x + t.w / 2, y, zc]),
        "top": np.array([x, y, zc + t.h / 2]),
        "bottom": np.array([x, y, zc - t.h / 2]),
        "normal": np.array([0.0, -1.0, 0.0]),
    }


def hand_tiles(prm: Params, seat: int) -> list[Part]:
    t = prm.tiles
    out = []
    for x in hand_tile_centers_x(prm):
        c = hand_tile_box_center(prm, x)
        out.append(seat_rotate(Pos(*c) * Box(t.w, t.t, t.h), seat))
    return out


def wall_stacks(prm: Params, seat: int) -> list[Part]:
    """패산 17더미 × 2단(엎어 놓음): 더미 하나 = 21(폭) × 28(깊이) × 33(높이)."""
    t = prm.tiles
    out = []
    x0 = -t.wall_len / 2 + t.w / 2
    for i in range(t.wall_stacks):
        c = (x0 + i * t.w, -prm.mech.wall_center_dist, felt_z(prm))
        out.append(seat_rotate(Pos(*c) * Box(t.w, t.h, t.t * t.wall_layers, align=A_MIN), seat))
    return out


# ---------------------------------------------------------------- 간섭 금지 구역
def keepouts(prm: Params) -> list[tuple[str, Part]]:
    """(이름, 입체) 목록. 테두리 · 받침대 · 카메라 · 화면은 이것들과 부피가 겹치면 안 된다."""
    m, t, r = prm.mech, prm.tiles, prm.rim
    fz = felt_z(prm)
    bz = box_bottom_z(prm)
    inner = r.inner_half(m)
    ko: list[tuple[str, Part]] = [("기계 상자 몸통", mech_box(prm))]

    ko.append(("가운데 조작부", Pos(0, 0, bz) * Cylinder(m.console_r, m.height + m.console_h, align=A_MIN)))
    tt_h = m.height - m.turntable_top_below_felt - m.turntable_bottom_above_box_bottom
    ko.append(("회전판 부피", Pos(0, 0, bz + m.turntable_bottom_above_box_bottom)
               * Cylinder(m.turntable_r, tt_h, align=A_MIN)))
    if m.bottom_protrusion_h > 0:
        ko.append(("상자 밑 돌출", Pos(0, 0, bz - m.bottom_protrusion_h)
                   * Cylinder(m.bottom_protrusion_r, m.bottom_protrusion_h, align=A_MIN)))

    wall_h = t.t * t.wall_layers
    for k in range(4):
        # 올림판 구멍: 펠트 아래 구동부 + 펠트 위 패산 높이 + 여유 10
        lift = Pos(0, -m.wall_center_dist, fz - m.lift_depth) * Box(
            m.lift_len, m.lift_w, m.lift_depth + wall_h + 10, align=A_MIN)
        ko.append((f"자리{k} 올림판 · 패산", seat_rotate(lift, k)))
        # 손 작업 구역: 안쪽 벽 ~ 손패 뒤 + 여유, 손패 길이 + 양끝 여유
        y_far = -t.hand_row_center_dist + t.t / 2 + r.hand_zone_margin
        depth = inner + y_far          # y 범위 [-inner, y_far]
        zone = Pos(0, (-inner + y_far) / 2, fz) * Box(
            t.hand_len + 2 * r.hand_zone_margin, depth, r.play_zone_h, align=A_MIN)
        ko.append((f"자리{k} 손 작업 구역", seat_rotate(zone, k)))
        # 세운 손패 줄 자체(작업 구역이 안쪽 벽에 묶여 있어, 손패가 벽에 붙을 때도 잡히게 따로 둠)
        row = Pos(0, -t.hand_row_center_dist, fz) * Box(t.hand_len, t.t, t.h, align=A_MIN)
        ko.append((f"자리{k} 손패 줄", seat_rotate(row, k)))
    return ko
