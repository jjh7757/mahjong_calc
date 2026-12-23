"""테두리(기계 상자를 두르는 새 틀) + 화면 받침 — 매개변수 뼈대.

rim.style = shell(개념도, 기본) 이면 몸통은 shell.py 의 껍데기, 화면 side_flush 는 껍데기 면 매립.
아래 설명은 rim.style = box_rim(legacy) 의 단면이다.

단면(자리 0, 바깥 → 안):
  윗덩어리: 펠트 높이 ~ 펠트 + h_above_felt, 안쪽 벽(inner_half) ~ 바깥 끝(outer_half).
           안쪽 턱(lip_overhang)이 기계 상자 윗면 가장자리 위에 얹힌다.
  치마   : 펠트 아래로 skirt_depth 만큼, 상자 옆면에서 box_clearance 떨어져 둘러쌈.
           안쪽 벽 · 바깥 벽 사이가 선 통로(밑이 열린 U 자, 덮개판 생략).
파내는 것: 카메라 주머니 · 시야 창 · 선 구멍, LED 띠 홈(안쪽 벽 위쪽), 화면 받침 자리 · 선 구멍,
           상자 체결 볼트 구멍(치마 안쪽 벽, 자리만).
윗덩어리는 지금 꽉 찬 덩어리다 — 실제는 껍질(속 빈) 구조로 바꿀 것.
"""

from __future__ import annotations

import math

import numpy as np
from build123d import (Align, Axis, Box, Cylinder, Part, Plane, Polygon, Pos, Rectangle,
                       RectangleRounded, extrude)

from camera import camera_pods, rim_cuts_for_cameras
from params import Params
from table_envelope import felt_z, seat_matrix, seat_rotate

A_MIN = (Align.CENTER, Align.CENTER, Align.MIN)
SEAT_KO = ["남", "동", "북", "서"]


def _ring(outer_sk, inner_w, inner_d):
    return outer_sk - Rectangle(inner_w, inner_d)


def rim_body(prm: Params) -> Part:
    r, m = prm.rim, prm.mech
    fz = felt_z(prm)
    ow = r.outer_w
    inner = r.inner_half(m)
    bw, bd = m.outer_w + 2 * r.box_clearance, m.outer_d + 2 * r.box_clearance

    top = Pos(0, 0, fz) * extrude(_ring(RectangleRounded(ow, ow, r.corner_r), 2 * inner, 2 * inner),
                                  r.h_above_felt)
    skirt = Pos(0, 0, fz - r.skirt_depth) * extrude(
        _ring(RectangleRounded(ow, ow, r.corner_r), bw, bd), r.skirt_depth)
    ci = ow - 2 * r.skirt_t_out
    channel = Pos(0, 0, fz - r.skirt_depth - 1) * extrude(
        _ring(RectangleRounded(ci, ci, max(r.corner_r - r.skirt_t_out, 1.0)),
              bw + 2 * r.skirt_t_in, bd + 2 * r.skirt_t_in), r.skirt_depth + 1)
    body = top + skirt - channel

    # LED 띠 홈: 안쪽 벽 위쪽을 빙 둘러 판다
    gz = fz + r.h_above_felt - r.led_groove_from_top - r.led_groove_h
    g = 2 * (inner + r.led_groove_depth)
    body -= Pos(0, 0, gz) * extrude(_ring(Rectangle(g, g), 2 * inner, 2 * inner), r.led_groove_h)

    # 상자 체결 볼트 구멍(치마 안쪽 벽을 가로로 뚫음, 위치는 실측 필요)
    f = prm.fast
    for k in range(4):
        half = (m.outer_d if k % 2 == 0 else m.outer_w) / 2 + r.box_clearance
        for x in f.rim_bolt_x:
            hole = Pos(x, -(half + r.skirt_t_in / 2), fz - r.skirt_depth / 2) * Cylinder(
                f.rim_bolt_clear_d / 2, r.skirt_t_in + 4, rotation=(90, 0, 0))
            body -= seat_rotate(hole, k)
    return body


# ---------------------------------------------------------------- 화면
def _eye_seat0(prm: Params) -> np.ndarray:
    d = prm.display
    return np.array([0.0, -(prm.rim.outer_half + d.eye_back), d.eye_h])


def _panel_frame(prm: Params, center_xy, tilt_deg):
    """화면 중심 xy · 기울기 → (법선 n, 가로 x_dir). 법선은 눈 쪽 수평 방향으로 tilt 만큼 눕힘."""
    eye = _eye_seat0(prm)
    h = eye[:2] - np.asarray(center_xy, float)
    h = np.array([h[0], h[1], 0.0]) / np.linalg.norm(h)
    t = math.radians(tilt_deg)
    n = h * math.sin(t) + np.array([0, 0, 1.0]) * math.cos(t)
    x_dir = np.array([-h[1], h[0], 0.0])
    return n, x_dir


def _panel(prm: Params, c, n, x_dir) -> Part:
    w, hgt = prm.display.outer_wh
    pl = Plane(origin=tuple(c), x_dir=tuple(x_dir), z_dir=tuple(n))
    return pl * Box(w, hgt, prm.display.thickness)


def _post_under(prm: Params, c, n, xy, base_z) -> Part:
    """화면 뒷면 평면 아래에 닿지 않게 세운 네모 기둥(xy 중심, base_z 부터)."""
    d = prm.display
    cb = np.asarray(c) - np.asarray(n) * d.thickness / 2
    s = d.post_w / 2
    zs = []
    for dx in (-s, s):
        for dy in (-s, s):
            x, y = xy[0] + dx, xy[1] + dy
            zs.append(cb[2] - (n[0] * (x - cb[0]) + n[1] * (y - cb[1])) / n[2])
    top = min(zs) - 1.0
    assert top > base_z + 1, "화면이 너무 낮아 받침 기둥을 세울 수 없음"
    return Pos(xy[0], xy[1], base_z) * Box(d.post_w, d.post_w, top - base_z, align=A_MIN)


def displays_seat0(prm: Params) -> dict:
    """자리 0 화면 한 벌: panel, mount, center, normal, rim_cuts(테두리에서 팔 것)."""
    d, r, m = prm.display, prm.rim, prm.mech
    fz = felt_z(prm)
    rt = fz + r.h_above_felt
    oh, inner = r.outer_half, r.inner_half(m)
    tilt = d.tilt()
    cuts = []
    if d.option in ("corner_top_tilt", "corner_arm"):
        mid = (oh + inner) / 2
        if r.style == "shell":   # 껍데기는 모서리가 깎였으므로 모서리 윗띠의 대각선 가운데에 세움
            import shell as shell_mod
            _, hA, cA = shell_mod.levels(prm)["A"]
            dd = (inner * math.sqrt(2) + (2 * hA - cA) / math.sqrt(2)) / 2
            mid = dd / math.sqrt(2)
        xy = np.array([mid + d.corner_offset_x, -mid + d.corner_offset_y])
        n, xd = _panel_frame(prm, xy, tilt)
        c = np.array([xy[0], xy[1], rt])
        lift = d.low_clear if d.option == "corner_top_tilt" else d.arm_clear
        zmin = _panel(prm, c, n, xd).bounding_box().min.Z
        c[2] += rt + lift - zmin
        panel = _panel(prm, c, n, xd)
        mount = _post_under(prm, c, n, xy, rt - d.post_recess)
        cuts.append(Pos(xy[0], xy[1], rt - d.post_recess) * Box(
            d.post_w + 1, d.post_w + 1, d.post_recess + 1, align=A_MIN))
        cuts.append(Pos(xy[0], xy[1], fz - 15) * Cylinder(d.cable_hole_d / 2, rt - fz + 16, align=A_MIN))
    else:  # side_face_tilt: 자기 변 바깥 면 오른쪽 끝에 선반을 덧대고 화면을 기울여 얹음
        w, hgt = d.outer_wh
        cx = oh - r.corner_r - w / 2 - 10
        ledge_top = fz - d.ledge_below_felt + d.ledge_t
        xy = np.array([cx, -oh - d.ledge_depth / 2])
        for _ in range(3):   # 화면이 테두리 바깥 면에 닿지 않게(상자 기준 2mm) 바깥으로 밀기
            n, xd = _panel_frame(prm, xy, tilt)
            c = np.array([xy[0], xy[1], ledge_top])
            zmin = _panel(prm, c, n, xd).bounding_box().min.Z
            c[2] += ledge_top + 30 - zmin
            ymax = _panel(prm, c, n, xd).bounding_box().max.Y
            if ymax <= -oh - 2 + 1e-6:
                break
            xy[1] -= ymax - (-oh - 2)
        panel = _panel(prm, c, n, xd)
        depth = max(d.ledge_depth, (-oh) - (xy[1] - d.post_w / 2 - 10))
        ledge = Pos(cx, -oh - depth / 2, fz - d.ledge_below_felt) * Box(w + 20, depth, d.ledge_t, align=A_MIN)
        mount = ledge + _post_under(prm, c, n, xy, ledge_top)
        cuts.append(Pos(cx, -oh + r.skirt_t_out / 2, ledge_top + 6) * Cylinder(
            d.cable_hole_d / 2, r.skirt_t_out + 4, rotation=(90, 0, 0)))
    return {"panel": panel, "mount": mount, "center": c, "normal": n, "cuts": cuts}


def displays(prm: Params) -> list[dict]:
    if prm.display.option == "side_flush":
        import shell as shell_mod
        return shell_mod.flush_displays(prm)
    d0 = displays_seat0(prm)
    out = []
    for k in range(4):
        mm = seat_matrix(k)
        out.append({"seat": k,
                    "panel": seat_rotate(d0["panel"], k),
                    "mount": seat_rotate(d0["mount"], k),
                    "center": mm @ d0["center"], "normal": mm @ d0["normal"]})
    return out


def display_rim_cuts(prm: Params) -> list[Part]:
    if prm.display.option == "side_flush":
        import shell as shell_mod
        return shell_mod.flush_display_cuts(prm)
    d0 = displays_seat0(prm)
    return [seat_rotate(c, k) for k in range(4) for c in d0["cuts"]]


# ---------------------------------------------------------------- 조립 · 나누기
def _quadrant(k: int) -> Part:
    big = 2000.0
    tri = Polygon((0, 0), (-big, -big), (big, -big), align=None)
    return seat_rotate(Pos(0, 0, -10) * extrude(tri, 3000, dir=(0, 0, 1)), k)


def build_rim(prm: Params) -> list[tuple[str, Part]]:
    """테두리 조각 목록 [(이름, 입체)]. split='one' 이면 하나(껍데기는 위 · 아래 둘)."""
    if prm.rim.style == "shell":
        import shell as shell_mod
        from base import pedestal_top_half
        body = shell_mod.shell_body(prm, pedestal_top_half(prm) + prm.shell.floor_hole_clear)
        pods = camera_pods(prm)             # 테두리 위 카메라 턱(rim_top_low) — 껍데기와 한 몸. 떼는 덮개(joined)면 받침만
        if pods:
            body = body + pods - rim_cuts_for_cameras(prm)
        for c in ([] if pods else rim_cuts_for_cameras(prm)) + display_rim_cuts(prm):
            body -= c
        return shell_mod.split_shell(prm, body)
    body = rim_body(prm)
    for c in rim_cuts_for_cameras(prm) + display_rim_cuts(prm):
        body -= c
    if prm.rim.split == "one":
        return [("테두리", body)]
    return [(f"테두리_{SEAT_KO[k]}", body & _quadrant(k)) for k in range(4)]
