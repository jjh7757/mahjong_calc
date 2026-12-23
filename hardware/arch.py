"""위 카메라 아치(개념도): 모서리 윗띠 위 받침 → 수직 관 → 탁자 가운데 쪽으로 휘는 관 → 가운데 위 카메라 머리(아래를 봄).

관은 속 빈 원관(선이 속으로 지나감)을 경로를 따라 쓸어 만든다(sweep).
점검: 위 카메라(핀홀) 시야가 펠트 전체 + 테두리 안쪽 윗모서리를 덮는지, 덮으려면 화각 · 높이가 얼마 필요한지,
      아치 관 자체가 영상에 들어오는지.
"""

from __future__ import annotations

import math

import numpy as np
from build123d import Align, Box, Circle, Cylinder, Edge, Part, Plane, Pos, Rot, Wire, sweep

from params import Params
from table_envelope import felt_z

A_MIN = (Align.CENTER, Align.CENTER, Align.MIN)


def corner_dir(k: int) -> np.ndarray:
    """모서리 k 방향 단위 벡터(탁자 중심 → 모서리). 0 = (+X,-Y) 에서 반시계로."""
    a = math.radians(-45 + 90 * k)
    return np.array([math.cos(a), math.sin(a), 0.0])


def geometry(prm: Params) -> dict:
    o, r = prm.overhead, prm.rim
    fz = felt_z(prm)
    T = fz + r.h_above_felt
    inner = r.inner_half(prm.mech)
    u = corner_dir(o.corner)
    d = inner * math.sqrt(2) + o.base_d / 2 + 4          # 받침 중심: 펠트 구멍 모서리에서 4mm 띄움
    base_c = u * d
    lens_z = fz + o.cam_h_above_felt                      # 렌즈 끝(아래 끝) 높이
    head_bot = lens_z + o.lens_len
    z_tube = head_bot + o.head_h / 2
    R = o.bend_r
    p0 = base_c + np.array([0, 0, T + o.base_h])
    p1 = base_c + np.array([0, 0, z_tube - R])
    assert p1[2] > p0[2] + 10, "아치가 너무 낮음 — cam_h_above_felt 를 키우거나 bend_r 를 줄일 것"
    assert d - R > o.head_w / 2, "휘는 반지름이 모서리 ~ 가운데 거리보다 큼 — bend_r 를 줄일 것"
    cen = base_c - u * R + np.array([0, 0, z_tube - R])  # 호 중심
    pm = cen + u * R * math.cos(math.radians(45)) + np.array([0, 0, R * math.sin(math.radians(45))])
    p2 = base_c - u * R + np.array([0, 0, z_tube])
    p3 = np.array([0.0, 0.0, z_tube]) + u * (o.head_w / 2)      # 관 끝 = 머리 옆면(맞닿음)
    return {"T": T, "u": u, "base_c": base_c, "lens_z": lens_z, "head_bot": head_bot, "z_tube": z_tube,
            "path": [p0, p1, pm, p2, p3], "diag_d": d}


def build_arch(prm: Params) -> list[tuple[str, Part]]:
    o = prm.overhead
    g = geometry(prm)
    p0, p1, pm, p2, p3 = (tuple(map(float, q)) for q in g["path"])
    path = Wire([Edge.make_line(p0, p1), Edge.make_three_point_arc(p1, pm, p2), Edge.make_line(p2, p3)])
    prof = Plane(origin=p0, x_dir=(1, 0, 0), z_dir=(0, 0, 1)) * (Circle(o.tube_d / 2) - Circle(o.tube_d / 2 - o.tube_wall))
    tube = sweep(prof, path=path)
    bc = g["base_c"]
    base = Pos(bc[0], bc[1], g["T"]) * Cylinder(o.base_d / 2, o.base_h, align=A_MIN)
    base -= Pos(bc[0], bc[1], g["T"] - 1) * Cylinder(o.cable_hole_d / 2, o.base_h + 2, align=A_MIN)   # 선 구멍
    u = g["u"]
    ang = math.degrees(math.atan2(u[1], u[0]))
    head = Pos(0, 0, g["head_bot"]) * Rot(0, 0, ang) * Box(o.head_w, o.head_d, o.head_h, align=A_MIN)
    lens = Pos(0, 0, g["lens_z"]) * Cylinder(o.lens_d / 2, o.lens_len, align=A_MIN)
    return [("아치_받침", base), ("아치_관", tube), ("위카메라_머리", head), ("위카메라_렌즈", lens)]


# ---------------------------------------------------------------- 시야 점검(핀홀, 아래를 봄, 영상 가로 = X)
def _required_half_angles(prm: Params, lens_z: float) -> tuple[float, float, list]:
    r = prm.rim
    fz = felt_z(prm)
    inner = r.inner_half(prm.mech)
    T = fz + r.h_above_felt
    pts = []
    for z in (fz, T):
        for sx in (-1, 1):
            for sy in (-1, 1):
                pts.append(np.array([sx * inner, sy * inner, z]))
    ax = max(math.degrees(math.atan2(abs(p[0]), lens_z - p[2])) for p in pts)
    ay = max(math.degrees(math.atan2(abs(p[1]), lens_z - p[2])) for p in pts)
    return ax, ay, pts


def overhead_check(prm: Params) -> dict:
    o, r = prm.overhead, prm.rim
    g = geometry(prm)
    fz = felt_z(prm)
    T = g["T"]
    lz = g["lens_z"]
    inner = r.inner_half(prm.mech)
    ax, ay, _ = _required_half_angles(prm, lz)
    th, tv = math.tan(math.radians(o.hfov / 2)), math.tan(math.radians(o.vfov / 2))
    ok = math.tan(math.radians(ax)) <= th + 1e-9 and math.tan(math.radians(ay)) <= tv + 1e-9
    H = lz - fz
    foot = (H * th, H * tv)                                  # 펠트 높이에서 덮는 반폭(X, Y)
    # 지금 화각으로 덮으려면 필요한 렌즈 높이(펠트 위): 테두리 윗모서리가 가장 어려움
    need_h = (T - fz) + inner / min(th, tv)
    # 16:9 등 센서 비율을 지킨 채 필요한 화각
    asp = o.h_px / o.v_px
    need_v = 2 * ay
    need_h_fov = 2 * math.degrees(math.atan(asp * math.tan(math.radians(ay))))
    mm_px = 2 * H * th / o.h_px
    # 아치 관이 영상에 들어오는가(렌즈보다 낮은 경로 점만)
    seen = []
    blocks = []          # 펠트(+ 관 반지름 여유) 위로 그림자를 드리우는 점 = 펠트를 가림
    path = g["path"]
    samples = []
    for a, b in zip(path[:-1], path[1:]):
        for t in np.linspace(0, 1, 30):
            samples.append(a + (b - a) * t)
    samples.append(g["base_c"] + np.array([0, 0, T]))
    for q in samples:
        dz = lz - q[2]
        if dz <= 1:
            continue
        if abs(q[0]) / dz <= th and abs(q[1]) / dz <= tv:
            seen.append(q)
        k = (lz - fz) / dz                       # 렌즈에서 본 점을 펠트 높이로 내려 비춘 위치
        m = o.tube_d / 2 * k
        if abs(q[0]) * k - m <= inner and abs(q[1]) * k - m <= inner:
            blocks.append(q)
    return {"lens_h": H, "req_half_x": ax, "req_half_y": ay, "need_square_fov": 2 * max(ax, ay),
            "need_v_fov_aspect": need_v, "need_h_fov_aspect": need_h_fov, "ok": ok, "foot": foot,
            "need_lens_h": need_h, "mm_per_px": mm_px, "arch_in_view": len(seen) > 0,
            "arch_in_view_min_z": min((q[2] for q in seen), default=None), "arch_blocks_felt": len(blocks) > 0}
