"""받침대(기계 상자 밑을 받치는 다리 · 기둥) + 전자 상자 — 매개변수 뼈대.

받침대 종류(params.Base.type):
  center_column = 윗판 + 가운데 각관 기둥 + 대각선 X 발. 전자 상자는 기둥 안에 세운 탑(부품을 위로 쌓음).
  four_legs     = 윗판 + 네 다리 + 바닥 가로대. 전자 상자는 윗판 밑에 매단 납작 상자(부품 2×2 배치).
윗판 볼트 4개 · 가운데 선 구멍은 자리만(상자 밑면 체결점 실측 필요).
선반 · 문 · 케이블 고정구는 생략.
"""

from __future__ import annotations

import math

import numpy as np
from build123d import Align, Box, Cylinder, Part, Pos, Rot

from params import Params
from table_envelope import box_bottom_z

A_MIN = (Align.CENTER, Align.CENTER, Align.MIN)
A_MAX = (Align.CENTER, Align.CENTER, Align.MAX)


# ---------------------------------------------------------------- 전자 부품 배치
def electronics_layout(prm: Params) -> dict:
    """부품 배치와 상자 안치수. mode: tower(위로 쌓기) / flat(2×2)."""
    e = prm.elec
    comps = e.components()
    g = e.gap
    placed = []   # (이름, (w,d,h), 상자 안 원점 기준 중심 (x,y,z_bottom))
    if prm.base.type == "center_column":
        W = max(c[1][0] for c in comps) + 2 * g
        D = max(c[1][1] for c in comps) + 2 * g
        z = g
        for name, (w, d, h) in comps:
            placed.append((name, (w, d, h), (0.0, 0.0, z)))
            z += h + g
        H = z
        mode = "tower"
    else:
        cols = [[comps[0], comps[2]], [comps[1], comps[3]]]
        colw = [max(c[1][0] for c in col) for col in cols]
        rowd = [max(cols[0][i][1][1], cols[1][i][1][1]) for i in range(2)]
        W = sum(colw) + 3 * g
        D = sum(rowd) + 3 * g
        H = max(c[1][2] for c in comps) + 2 * g
        for ci, col in enumerate(cols):
            x = -W / 2 + g + sum(colw[:ci]) + ci * g + colw[ci] / 2
            for ri, (name, (w, d, h)) in enumerate(col):
                y = -D / 2 + g + sum(rowd[:ri]) + ri * g + rowd[ri] / 2
                placed.append((name, (w, d, h), (x, y, g)))
        mode = "flat"
    return {"mode": mode, "inner": (W, D, H), "placed": placed}


def _vent_slots_on_face(face_len, face_h, wall, axis_normal: str, center, e, z0):
    """면 하나에 가로로 긴 환기 구멍 격자(아래 · 위 띠 두 줄 묶음)."""
    cuts = []
    ncol = max(1, int((face_len - 20) // (e.vent_w + 10)))
    nrow = max(1, int((face_h - 20) // e.vent_pitch))
    span = ncol * (e.vent_w + 10) - 10
    for ci in range(ncol):
        u = -span / 2 + e.vent_w / 2 + ci * (e.vent_w + 10)
        for ri in range(nrow):
            z = z0 + 10 + e.vent_pitch / 2 + ri * e.vent_pitch
            if axis_normal == "y":
                s = Pos(center[0] + u, center[1], z) * Box(e.vent_w, wall + 4, e.vent_h)
            else:
                s = Pos(center[0], center[1] + u, z) * Box(wall + 4, e.vent_w, e.vent_h)
            cuts.append(s)
    return cuts


def electronics_box(prm: Params) -> tuple[Part, list[tuple[str, Part]], dict]:
    """전자 상자(속 빈 판금 상자 + 환기 구멍 + 윗면 선 구멍)와 부품 자리 채움 입체."""
    e, b = prm.elec, prm.base
    lay = electronics_layout(prm)
    W, D, H = lay["inner"]
    t = e.wall_t
    if lay["mode"] == "tower":
        z0 = b.column_elec_z
    else:
        z0 = box_bottom_z(prm) - b.top_plate_t - (H + 2 * t)
    outer = Pos(0, 0, z0) * Box(W + 2 * t, D + 2 * t, H + 2 * t, align=A_MIN)
    inner = Pos(0, 0, z0 + t) * Box(W, D, H, align=A_MIN)
    box = outer - inner
    # 환기: 탑이면 ±Y 면 아래 · 위 띠, 납작이면 ±X 면 전체
    if lay["mode"] == "tower":
        band = min(60.0, (H + 2 * t) / 3)
        for yy in (-(D / 2 + t / 2), D / 2 + t / 2):
            for zb in (z0, z0 + H + 2 * t - band):
                for c in _vent_slots_on_face(W + 2 * t, band, t, "y", (0, yy), e, zb):
                    box -= c
    else:
        for xx in (-(W / 2 + t / 2), W / 2 + t / 2):
            for c in _vent_slots_on_face(D + 2 * t, H + 2 * t, t, "x", (xx, 0), e, z0):
                box -= c
    box -= Pos(0, 0, z0 + H + t - 1) * Cylinder(e.cable_hole_d / 2, t + 2, align=A_MIN)
    comps = []
    for name, (w, d, h), (x, y, zb) in lay["placed"]:
        comps.append((name, Pos(x, y, z0 + t + zb) * Box(w, d, h, align=A_MIN)))
    info = dict(lay)
    info["outer"] = (W + 2 * t, D + 2 * t, H + 2 * t)
    info["z0"] = z0
    return box, comps, info


# ---------------------------------------------------------------- 받침대
def _top_plate(prm: Params) -> tuple[Part, float]:
    b, m, f = prm.base, prm.mech, prm.fast
    zt = box_bottom_z(prm)
    pw, pd = m.outer_w - 2 * b.top_plate_inset, m.outer_d - 2 * b.top_plate_inset
    plate = Pos(0, 0, zt) * Box(pw, pd, b.top_plate_t, align=A_MAX)
    hp = b.bolt_pattern / 2
    for sx in (-1, 1):
        for sy in (-1, 1):
            plate -= Pos(sx * hp, sy * hp, zt - b.top_plate_t - 1) * Cylinder(
                f.base_bolt_clear_d / 2, b.top_plate_t + 2, align=A_MIN)
    plate -= Pos(0, 0, zt - b.top_plate_t - 1) * Cylinder(b.cable_hole_d / 2, b.top_plate_t + 2, align=A_MIN)
    return plate, min(pw, pd) / 2


def build_base(prm: Params) -> tuple[Part, dict]:
    b, e = prm.base, prm.elec
    zt = box_bottom_z(prm)
    zp = zt - b.top_plate_t           # 윗판 밑면
    plate, plate_half = _top_plate(prm)
    info: dict = {"top_z": zt}
    if b.type == "center_column":
        col_h = zp - b.foot_h
        col = Pos(0, 0, b.foot_h) * Box(b.column_w, b.column_w, col_h, align=A_MIN)
        col -= Pos(0, 0, b.foot_h - 1) * Box(b.column_w - 2 * b.column_t, b.column_w - 2 * b.column_t,
                                             col_h + 2, align=A_MIN)
        foot = Box(b.foot_span, b.foot_w, b.foot_h, align=A_MIN)
        feet = Rot(0, 0, 45) * foot + Rot(0, 0, -45) * foot
        # 기둥 ±Y 면 환기 구멍: 전자 탑 높이 범위 아래 · 위 띠
        _, _, einfo = electronics_box(prm)
        eh = einfo["outer"][2]
        band = min(60.0, eh / 3)
        body = plate + col + feet
        for yy in (-(b.column_w / 2 - b.column_t / 2), b.column_w / 2 - b.column_t / 2):
            for zb in (b.column_elec_z, b.column_elec_z + eh - band):
                for c in _vent_slots_on_face(b.column_w - 2 * b.column_t, band, b.column_t, "y", (0, yy), e, zb):
                    body -= c
        a = b.foot_span / 2 / math.sqrt(2)
        info["support"] = [(a, a), (-a, a), (-a, -a), (a, -a)]
        info["support_note"] = "X 발 끝을 이은 정사각(발 폭 무시, 보수적)"
    else:
        lp = plate_half - b.leg_inset - b.leg_w / 2
        body = plate
        for sx in (-1, 1):
            for sy in (-1, 1):
                body += Pos(sx * lp, sy * lp, 0) * Box(b.leg_w, b.leg_w, zp, align=A_MIN)
        L = 2 * lp - b.leg_w
        for k in range(4):
            bar = Pos(0, -lp, b.stretcher_z) * Box(L, b.stretcher_w, b.stretcher_w, align=A_MIN)
            body += Rot(0, 0, 90 * k) * bar
        a = lp + b.leg_w / 2
        info["support"] = [(a, a), (-a, a), (-a, -a), (a, -a)]
        info["support_note"] = "네 다리 바깥 모서리를 이은 정사각"
    return body, info


# ---------------------------------------------------------------- 넘어짐(보고용)
def tip_safety(prm: Params, support: list[tuple[float, float]]) -> list[dict]:
    """수직 하중만 본 넘어짐 여유. 무게(중심) + 기대는 힘(테두리 끝 점) 합력 위치가
    받침 다각형 밖으로 나가는 힘 F_c 를 구해 F_c / 기대는 힘 을 여유로 낸다."""
    g = 9.81
    W = prm.base.total_mass * g
    F = prm.base.lean_force
    oh = prm.rim.outer_half
    pts = {"변 가운데": np.array([0.0, -oh]), "모서리": np.array([oh, -oh])}
    poly = np.array(support)
    out = []
    for name, P in pts.items():
        # 원점 → P 광선이 다각형 경계와 만나는 비율 s*
        best = math.inf
        for i in range(len(poly)):
            a, c = poly[i], poly[(i + 1) % len(poly)]
            M = np.array([P, a - c]).T
            if abs(np.linalg.det(M)) < 1e-12:
                continue
            s, u = np.linalg.solve(M, a)
            if s > 0 and -1e-9 <= u <= 1 + 1e-9:
                best = min(best, s)
        if best >= 1:
            out.append({"where": name, "F_c": math.inf, "safety": math.inf})
            continue
        Fc = W * best / (1 - best)
        out.append({"where": name, "F_c": Fc, "safety": Fc / F})
    return out
