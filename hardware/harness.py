"""틀(껍데기) 안 전자부품과 선 — elec.wiring = "two_wire"(12-22 사용자 결정 "2가닥으로 정해").

틀 밖으로 나가는 선은 둘뿐이다: 랜선 1(→ 미니 PC) + 12V 전원선 1(→ 12V 어댑터).

틀 안 부품(자리 0 기준으로 놓고 네 변에 같은 모양으로 돌린다):
  랜 허브(5구)   화면 오른쪽 옆, 랜 단자가 화면 쪽을 봄 — 카메라 2 · 화면 1 을 모으고 옆 변 허브와 잇는다
  화면 보드      화면 바로 뒤 — 랜으로 그림을 받아 화면에 띄우고 터치를 돌려보낸다
  분배판         화면 왼쪽 옆 — 12V 를 카메라 · 조명으로 나누고, 5V 로 낮춰 화면 · 허브에 준다(퓨즈)
선:
  나가는 선   변 0 왼쪽(분배판 옆)에서 기계부 옆 틈 → 바닥판 틈 → 받침대 윗판 둘레 틈으로 내려간다(납작한 선)
  이음선      변 0 → 1 → 2 → 3 을 랜 1 + 12V 1 로 잇는다(모서리 0 · 1 · 2). 위 카메라 선은 모서리 3 의 기둥 속을 타고 내려와 변 3 으로
  짧은 선     변마다 카메라 2 · 화면 · 허브 · 조명으로 가는 선
허브 단자 5구: 첫 변 = 밖 1 · 다음 변 1 · 카메라 2 · 화면 1 / 가운데 변 = 앞 변 1 · 다음 변 1 · 3 / 끝 변 = 앞 변 1 · 3 · 위 카메라 1.

선은 굵기가 있는 관으로 만들어 껍데기 · 기계부 · 화면 · 카메라와 부딪히는지 본다. 짧은 선은 네 변이 같은 모양이라 변 0 만 점검한다.
화면이 매립형(side_flush)이 아니거나 몸통이 껍데기가 아니면 만들지 않는다(build 가 None).
"""

from __future__ import annotations

import math

import numpy as np
from build123d import Align, Box, Cylinder, Part, Plane, Pos, Sphere

import arch as arch_mod
import base as base_mod
import camera as cam_mod
import shell as shell_mod
from params import Params
from table_envelope import box_bottom_z, felt_z, seat_matrix, seat_rotate

A_MIN = (Align.CENTER, Align.CENTER, Align.MIN)
LAN, DC12, DC5 = "랜", "12V", "5V"
N_LINK = 3                       # 변 사이 이음매(모서리 0 · 1 · 2), 모서리 3 은 위 카메라 기둥 자리


def applies(prm: Params) -> bool:
    return prm.elec.wiring == "two_wire" and prm.rim.style == "shell" and prm.display.option == "side_flush"


# ---------------------------------------------------------------- 도우미
def wire(path, d: float) -> Part:
    """꺾은선 path 를 따라가는 지름 d 의 둥근 선(마디마다 공으로 이음)."""
    pts = [np.asarray(q, float) for q in path]
    out = Part()
    for i, (a, b) in enumerate(zip(pts, pts[1:])):
        v = b - a
        n = float(np.linalg.norm(v))
        if n < 1e-6:
            continue
        out += Plane(origin=tuple(a), z_dir=tuple(v / n)) * Cylinder(d / 2, n, align=A_MIN)
        if i:
            out += Pos(*a) * Sphere(d / 2)
    return out


def path_len(path) -> float:
    pts = np.asarray(path, float)
    return float(np.linalg.norm(np.diff(pts, axis=0), axis=1).sum())


def _corner_gap(prm: Params, z: float) -> tuple[float, float]:
    """높이 z 에서 모서리의 (기계부 모서리 ~ 껍데기 속면 틈, 그 한가운데를 지나는 |x| + |y|)."""
    s = prm.shell
    h, c = shell_mod._interp(shell_mod.levels(prm), z)
    lim = 2 * (h - s.wall_t) - (c - shell_mod.K * s.wall_t)
    me = max(prm.mech.outer_w, prm.mech.outer_d)
    return (lim - me) / math.sqrt(2), (lim + me) / 2


# ---------------------------------------------------------------- 자리 0 부품 · 선 자리
def seat0(prm: Params) -> dict:
    """자리 0 기준: bodies(이름 → 입체), zones(꽂을 자리), pts(선이 붙는 점), 이음선이 지나는 높이."""
    e, d = prm.elec, prm.display
    F = shell_mod.face_frame(prm)
    n, up, right = F["n"], F["up"], F["right"]
    c0 = F["top"] + (F["bot"] - F["top"]) * d.flush_pos + right * d.flush_offset
    wall_n = prm.shell.wall_t * float(-n[1])                 # 껍데기 벽의 면 수직 두께
    off = wall_n + e.part_gap
    trim = d.outer_wh[0] / 2 + d.flush_trim
    hw, hd, ht = e.hub
    bw, bh = e.disp_board
    pw, ph, pt = e.dist_board

    def at(u, v, depth):
        return c0 + right * u + up * v - n * depth

    def box(u, v, w, h, dep, o):
        return shell_mod.on_face_box(F, at(u, v, 0.0), w, h, dep, o)

    u_plug = trim + 2.0                                      # 허브 단자 앞 빈자리가 시작하는 곳(화면 틀 바로 옆)
    u_hub = u_plug + e.hub_plug + hd / 2
    u_dist = -(trim + 20.0 + pw / 2)
    assert u_hub + hd / 2 + e.hub_dc_plug <= F["flat_half"] - 3, "허브가 모서리 깎은 면에 걸림 — 화면 옆 자리가 모자람"
    assert -u_dist + pw / 2 <= F["flat_half"] - 3, "분배판이 모서리 깎은 면에 걸림"
    u_bd, v_bd = -bw / 2 + 8.0, -8.0                          # 화면 보드: 랜 단자(55 변)가 허브 쪽(+x)
    o_bd = d.thickness + e.disp_standoff
    bodies = {"랜 허브": box(u_hub, 0.0, hd, hw, ht, off),
              "화면 보드": box(u_bd, v_bd, bw, bh, e.disp_board_h, o_bd),
              "분배판": box(u_dist, 0.0, pw, ph, pt, off)}
    zones = {"허브 랜 플러그": box(u_plug + e.hub_plug / 2, 0.0, e.hub_plug, 75.0, 16.0, off + 3.5),
             "허브 전원 플러그": box(u_hub + hd / 2 + e.hub_dc_plug / 2, 0.0, e.hub_dc_plug, 12.0, 12.0, off + 5.5),
             "화면 보드 랜 플러그": box(u_bd + bw / 2 + e.disp_plug / 2, v_bd + 2.4, e.disp_plug, 16.0, 16.0, o_bd + 2.0)}
    mid = off + ht / 2
    port = {i: at(u_plug + 2, v, mid) for i, v in enumerate((-28.0, -14.0, 0.0, 14.0, 28.0))}
    pts = {"port": port,
           "hub_dc": at(u_hub + hd / 2 + e.hub_dc_plug - 2, 0.0, mid),
           "bd_lan": at(u_bd + bw / 2 + e.disp_plug, v_bd + 2.4, o_bd + 10.0),
           "bd_dc": at(u_bd - bw / 2 - 4, v_bd + 10.0, o_bd + 10.0),
           "dist_r": {i: at(u_dist + pw / 2 + 4, v, off + pt / 2) for i, v in enumerate((-18.0, -9.0, 0.0, 9.0, 18.0))},
           "dist_l": at(u_dist - pw / 2 - 5, -12.0, off + pt / 2),
           "dist_top": at(u_dist, ph / 2 + 4, off + pt / 2)}
    # 플러그(그림용): 선 끝 ~ 부품 면. 꽂을 자리(zones) 안이라 부딪힘은 zones 로 본다
    plugs = [(LAN, 10.0, port[i], at(u_hub - hd / 2, v, mid)) for i, v in enumerate((-28.0, -14.0, 0.0, 14.0, 28.0))]
    plugs += [(DC5, 9.0, pts["hub_dc"], at(u_hub + hd / 2, 0.0, mid)),
              (LAN, 10.0, pts["bd_lan"], at(u_bd + bw / 2, v_bd + 2.4, o_bd + 10.0))]
    zD = shell_mod.levels(prm)["D"][0]
    me = max(prm.mech.outer_w, prm.mech.outer_d) / 2
    return {"F": F, "bodies": bodies, "zones": zones, "pts": pts, "plugs": plugs, "u_hub": u_hub, "u_dist": u_dist, "u_plug": u_plug,
            "z_lan": zD + 28.0, "z_dc": zD + 14.0, "y_tr": -(me + 10.0), "me": me}


# ---------------------------------------------------------------- 만들기
def build(prm: Params) -> dict | None:
    """네 변 부품 · 선. 돌려주는 값:
    parts / zones [(이름, 입체)], trunk(나가는 선 · 이음선 · 위 카메라 선) · short(변 0 짧은 선) [(이름, 입체)],
    paths [{name, kind(랜/12V/5V), d, group, pts}] — 그림 · 길이용(네 변 모두), plugs [(kind, d, 점, 점)] — 그림용."""
    if not applies(prm):
        return None
    e = prm.elec
    S = seat0(prm)
    P = S["pts"]
    y, zl, zd, me = S["y_tr"], S["z_lan"], S["z_dc"], S["me"]
    fz, zb = felt_z(prm), box_bottom_z(prm)
    parts, zones = [], []
    for k in range(4):
        parts += [(f"변{k} {nm}", seat_rotate(s, k)) for nm, s in S["bodies"].items()]
        zones += [(f"변{k} {nm}", seat_rotate(s, k)) for nm, s in S["zones"].items()]

    paths: list[dict] = []

    def add(name, kind, d, group, pts, seat=0):
        M = seat_matrix(seat)
        paths.append({"name": name, "kind": kind, "d": d, "group": group, "seat": seat,
                      "pts": [M @ np.asarray(q, float) for q in pts]})

    # --- 변 사이 이음선(모서리 k: 변 k 의 오른쪽 끝 → 변 k+1 의 왼쪽 끝)
    def chain(k, a, b, z, kind, d):
        x = _corner_gap(prm, z)[1] - abs(y)                  # 모서리 틈 한가운데를 지나는 점
        M0, M1 = seat_matrix(k), seat_matrix(k + 1)
        seg0 = [M0 @ np.asarray(q, float) for q in a + [(x, y, z)]]
        seg1 = [M1 @ np.asarray(q, float) for q in [(-x, y, z)] + b]
        paths.append({"name": f"이음선 변{k}→변{k + 1} {kind}", "kind": kind, "d": d, "group": "이음선", "seat": k,
                      "pts": seg0 + seg1})

    up_x = S["u_plug"]
    for k in range(N_LINK):
        chain(k, [P["port"][1], (up_x - 4, y, zl)], [(up_x - 16, y, zl), P["port"][0]], zl, LAN, e.lan_d)
        xr = S["u_dist"] + e.dist_board[0] / 2 + 14
        xl = S["u_dist"] - e.dist_board[0] / 2 - 14
        chain(k, [P["dist_r"][0], (xr, y, zd)], [(xl, y, zd), P["dist_l"]], zd, DC12, e.dc_d)

    # --- 틀 밖으로 나가는 두 가닥(변 0 의 분배판 왼쪽 — 다른 변에서 앞 변 선이 들어오는 쪽): 틀 안은 둥근 선, 틈은 납작한 선
    out_parts = []
    y_gap = -(me + (shell_mod.levels(prm)["E"][1] - prm.shell.wall_t - me) / 2)
    z_gap = zb - prm.shell.floor_gap / 2
    y_hole = -(base_mod.pedestal_top_half(prm) + prm.shell.floor_hole_clear / 2)
    z_out = shell_mod.levels(prm)["F"][0] - 40.0
    z_top = zd - 14.0
    ends = {}
    x_out = S["u_dist"] - e.dist_board[0] / 2 - 34.0
    for name, kind, (w, t), x in (("나가는 랜선", LAN, e.lan_flat, x_out - 7.0), ("나가는 12V 선", DC12, e.dc_flat, x_out + 7.0)):
        strip = Pos(x, y_gap, (z_top + z_gap) / 2) * Box(w, t, z_top - z_gap + t)
        strip += Pos(x, (y_gap + y_hole) / 2, z_gap) * Box(w, abs(y_gap - y_hole) + t, t)
        strip += Pos(x, y_hole, (z_gap + z_out) / 2) * Box(w, t, z_gap - z_out + t)
        out_parts.append((name + "(틈)", strip))
        ends[kind] = (x, w, t)
        paths.append({"name": name + "(틈)", "kind": kind, "d": t, "w": w, "group": "나가는 선", "seat": 0, "flat": True,
                      "pts": [np.array(q, float) for q in ((x, y_gap, z_top), (x, y_gap, z_gap), (x, y_hole, z_gap),
                                                            (x, y_hole, z_out))]})
    add("나가는 랜선(틀 안)", LAN, e.lan_d, "나가는 선",
        [P["port"][0], (up_x - 16, y, zl), (ends[LAN][0] + 8, y, zl), (ends[LAN][0], y_gap - 1.5, z_top + (e.lan_flat[1] + e.lan_d) / 2 + 1)])
    add("나가는 12V 선(틀 안)", DC12, e.dc_d, "나가는 선",
        [P["dist_l"], (ends[DC12][0] + 5, y, zd), (ends[DC12][0], y_gap - 1.5, z_top + (e.dc_flat[1] + e.dc_d) / 2 + 1)])

    # --- 위 카메라 선: 기둥 속 → 받침 구멍 → 모서리 3 틈 → 변 3
    if prm.overhead.enabled:
        paths += _overhead_paths(prm, S)

    # --- 변마다 짧은 선
    for k in range(4):
        for nm, kind, d, pts in _short_paths(prm, S):
            add(f"변{k} {nm}", kind, d, "짧은 선", pts, k)

    trunk = [(p["name"], wire(p["pts"], p["d"])) for p in paths if p["group"] in ("이음선", "나가는 선", "위 카메라 선")
             and not p.get("flat")]
    trunk += out_parts
    short = [(p["name"], wire(p["pts"], p["d"])) for p in paths if p["group"] == "짧은 선" and p["seat"] == 0]
    # 틀 밖(받침대 안) 선 — 그림용 길. 부딪힘은 build 의 받침대 점검에서 같이 본다
    ext = _outside_paths(prm, ends, y_hole, z_out)
    trunk += [(p["name"], wire(p["pts"], p["d"])) for p in ext]
    paths += ext
    # 그림용: 네 변의 플러그, 나가는 두 가닥의 둥근 선 ~ 납작한 선 이음
    plugs = [(kind, d, seat_matrix(k) @ a, seat_matrix(k) @ b) for k in range(4) for kind, d, a, b in S["plugs"]]
    for kind, nm in ((LAN, "나가는 랜선"), (DC12, "나가는 12V 선")):
        a = next(p for p in paths if p["name"] == nm + "(틀 안)")
        plugs.append((kind, a["d"], a["pts"][-1], np.array([ends[kind][0], y_gap, z_top - 2.0])))
    return {"parts": parts, "plugs": plugs, "zones": zones, "trunk": trunk, "short": short, "paths": paths, "seat0": S,
            "corner_gap": {z: _corner_gap(prm, z)[0] for z in (zl, zd)}, "exit_gap": exit_gaps(prm)}


def exit_gaps(prm: Params) -> dict[str, float]:
    """나가는 두 가닥이 지나는 틈 셋(mm)."""
    me = max(prm.mech.outer_w, prm.mech.outer_d) / 2
    return {"기계부 옆": shell_mod.levels(prm)["E"][1] - prm.shell.wall_t - me, "기계부 밑": prm.shell.floor_gap,
            "받침대 윗판 둘레": prm.shell.floor_hole_clear}


def _short_paths(prm: Params, S: dict) -> list[tuple[str, str, float, list]]:
    """자리 0 의 짧은 선 [(이름, 종류, 지름, 점들)]."""
    e, c = prm.elec, prm.camera
    P, y, me = S["pts"], S["y_tr"], S["me"]
    fz = felt_z(prm)
    dl, dd = e.short_lan_d, e.short_dc_d
    inner = prm.rim.inner_half(prm.mech)
    zD = S["z_dc"] - 14.0
    out = []
    x_led, y_led = S["u_dist"], -(inner + prm.shell.inner_wall_t + 22)
    if c.layout == "rim_top_low":
        # 턱 속(보드 앞) → 선 구멍(랜 · 전원 나란히) → 윗띠 밑 속 → 기계부 옆 틈 → 허브 · 분배판(그 아래는 벽 속 배치와 같은 길)
        top, bot = cam_mod.pod_cable_axis(prm)
        for i, ps in enumerate(cam_mod.camera_poses_seat0(prm)):
            x, port, nm = float(ps.lens[0]), P["port"][3 + i], f"카메라({ps.name})"
            z1, z2 = zD + (42.0 if i == 0 else 84.0), zD + (68.0 if i == 0 else 56.0)
            down = lambda dx, sx: [(x + dx, -top[0], top[1]), (x + dx, -bot[0], bot[1]), (x + sx, y, fz + 6.0)]
            out.append((f"{nm} 랜선", LAN, dl, down(2.25, 7.0) + [(x + 7, y, z1), (S["u_plug"] - 12, y, z1), port]))
            out.append((f"{nm} 전원선", DC12, dd, down(-2.6, -7.0) + [(x - 7, y, z2), (S["u_dist"] + e.dist_board[0] / 2 + 16, y, z2),
                                                                   P["dist_r"][3 - i]]))
        x_led = min(x_led, -(c.notch_half + c.notch_ramp + 2 * prm.shell.wall_t + 5.0))      # 조명 선은 낮춘 벽 바깥에서 벽에 닿게
    if c.layout in ("center1", "two_per_side"):
        yb = -(inner + c.lens_recess + c.lens_len + c.board_t)          # 카메라 보드 뒷면
        zc = fz + c.mount_h_above_felt - 5
        poses = cam_mod.camera_poses_seat0(prm)
        if c.layout == "center1":                                       # 변 가운데 카메라는 화면 보드 바로 앞이라 기계부 쪽으로 붙여 내림
            y = -(me + 6.0)
        for i, ps in enumerate(poses):
            x, port = float(ps.lens[0]), P["port"][3 + i]
            nm = f"카메라({ps.name})"
            z1 = zD + (42.0 if i == 0 else 84.0)
            out.append((f"{nm} 랜선", LAN, dl, [(x + 7, yb - dl / 2 - 1, zc), (x + 7, y, fz - 10), (x + 7, y, z1),
                                                (S["u_plug"] - 12, y, z1), port]))
            z2 = zD + (68.0 if i == 0 else 56.0)
            out.append((f"{nm} 전원선", DC12, dd, [(x - 7, yb - dd / 2 - 1, zc), (x - 7, y, fz - 10), (x - 7, y, z2),
                                                  (S["u_dist"] + e.dist_board[0] / 2 + 16, y, z2), P["dist_r"][3 - i]]))
    out.append(("화면 랜선", LAN, dl, [P["bd_lan"], (P["bd_lan"] + P["port"][2]) / 2 + np.array([0.0, 4.0, 0.0]), P["port"][2]]))
    out.append(("화면 전원선", DC5, dd, [P["bd_dc"], (P["bd_dc"] + P["dist_r"][1]) / 2, P["dist_r"][1]]))
    x0 = S["u_dist"] + e.dist_board[0] / 2 + 14
    x1 = S["u_hub"] + e.hub[1] / 2 + e.hub_dc_plug + 6
    zl = zD + 6.0
    out.append(("허브 전원선", DC5, dd, [P["dist_r"][0] + np.array([0.0, -7.0, -4.0]), (x0, y - 8, zl), (x1, y - 8, zl), P["hub_dc"]]))
    out.append(("조명 전원선", DC12, dd, [P["dist_top"], (x_led, y_led, fz + 20),
                                         (x_led, -(inner + prm.shell.inner_wall_t + dd / 2 + 1), fz + 33)]))
    return out


def _overhead_paths(prm: Params, S: dict) -> list[dict]:
    """위 카메라 랜선 · 12V 선: 카메라 머리 → 기둥 관 속 → 받침 · 윗띠 구멍 → 모서리 틈 → 변 3 의 허브 · 분배판."""
    e, o = prm.elec, prm.overhead
    g = arch_mod.geometry(prm)
    p0, p1, _, p2, p3 = g["path"]
    u = g["u"]
    side = np.array([-u[1], u[0], 0.0])
    cen = g["base_c"] - u * o.bend_r + np.array([0, 0, g["z_tube"] - o.bend_r])
    arc = [cen + u * o.bend_r * math.cos(a) + np.array([0, 0, o.bend_r * math.sin(a)])
           for a in np.linspace(math.pi / 2, 0, 13)]
    k = o.corner                                       # 모서리 k 는 변 k 의 오른쪽 끝
    Mi = seat_matrix(k).T
    T, t = g["T"], prm.shell.wall_t
    P, y = S["pts"], S["y_tr"]
    out = []
    for kind, d, sg, z in ((LAN, e.short_lan_d, 1.0, S["z_lan"] + 30.0), (DC12, e.short_dc_d, -1.0, S["z_lan"] + 16.0)):
        world = [p3, *arc, p0, g["base_c"] + np.array([0, 0, T - t - 6])]
        world = [q + side * sg * 4.5 for q in world]
        loc = [Mi @ q for q in world]
        z1 = felt_z(prm) + 9.0
        xg = _corner_gap(prm, z1)[1] / 2
        shift = sg * 4.0                               # 모서리 틈 안에서 두 선을 앞뒤로 벌림
        loc += [np.array([xg + shift, -xg + shift, z1]), np.array([xg + shift, -xg + shift, z + 12]),
                np.array([_corner_gap(prm, z)[1] - abs(y) - 14, y, z])]
        if kind == LAN:
            loc += [np.array([S["u_plug"] - 6, y, z]), P["port"][1]]
        else:
            loc += [np.array([S["u_dist"] + e.dist_board[0] / 2 + 14, y, z]), P["dist_r"][4]]
        M = seat_matrix(k)
        out.append({"name": "위 카메라 랜선" if kind == LAN else "위 카메라 전원선", "kind": kind, "d": d,
                    "group": "위 카메라 선", "seat": k, "pts": [M @ q for q in loc]})
    return out


def _outside_paths(prm: Params, ends: dict, y_hole: float, z_out: float) -> list[dict]:
    """틀 밖: 껍데기 밑으로 나온 두 가닥이 받침대 점검 구멍으로 들어가 미니 PC · 12V 어댑터까지."""
    b = prm.base
    if b.type != "box_pedestal":
        return []
    zz = base_mod._ped_z(prm)
    hin, _ = base_mod._ped_inner(prm)
    comps = {nm: s for nm, s in base_mod.electronics_box(prm)[1]}
    z_open = zz["z0"] + b.ped_open_z + b.ped_open_h
    out = []
    for kind, target in ((LAN, "미니 PC"), (DC12, "12V 어댑터")):
        if target not in comps:
            continue
        bb = comps[target].bounding_box()
        x = ends[kind][0]
        xo = -64.0 if kind == LAN else -42.0             # 점검 구멍을 지나는 곳
        start = [(x, y_hole, z_out - 9), (x + 20, y_hole + 12, z_out - 38), (xo, -(b.ped_column_w / 2 + 26), z_open - 8),
                 (xo, -(b.ped_column_w / 2 + 8), z_open - 30), (xo, -(hin - 30), z_open - 60)]
        zc = (bb.min.Z + bb.max.Z) / 2
        if kind == LAN:
            tail = [(20.0, bb.min.Y + 20, bb.max.Z + 45), (bb.min.X - 24, bb.min.Y + 30, zc + 12), (bb.min.X - 3, bb.min.Y + 30, zc)]
        else:
            tail = [(bb.min.X - 22, bb.max.Y - 20, bb.max.Z + 50), (bb.min.X - 20, (bb.min.Y + bb.max.Y) / 2, zc + 10),
                    (bb.min.X - 4, (bb.min.Y + bb.max.Y) / 2, zc)]
        d = prm.elec.lan_d if kind == LAN else prm.elec.dc_d
        out.append({"name": "틀 밖 랜선" if kind == LAN else "틀 밖 12V 선", "kind": kind, "d": d, "group": "틀 밖", "seat": 0,
                    "pts": [np.array(q, float) for q in start + tail]})
    return out


# ---------------------------------------------------------------- 세기 · 전력(보고)
def camera_count(prm: Params) -> tuple[int, int]:
    """(손패 카메라 수, 위 카메라 수)."""
    return 4 * len(cam_mod.camera_poses_seat0(prm)), 1 if prm.overhead.enabled else 0


def wire_table(prm: Params) -> list[tuple[str, int, int, int, str]]:
    """선을 종류별로 전부 센다: (어디, 랜, 전원, 그 밖, 설명)."""
    n_hand, n_top = camera_count(prm)
    n = n_hand // 4
    return [("틀 밖으로", 1, 1, 0, "랜 → 미니 PC, 12V → 12V 어댑터"),
            ("변 사이 이음매 3곳", N_LINK, N_LINK, 0, "모서리마다 랜 1 + 12V 1"),
            ("위 카메라", n_top, n_top, 0, "기둥 속을 타고 내려와 끝 변으로"),
            ("변마다 짧은 선 × 4변", 4 * (n + 1), 4 * (n + 3), 0, f"카메라 {n}대와 화면에 랜 · 전원 하나씩, 허브 전원 1, 조명 전원 1"),
            ("화면 ↔ 화면 보드 × 4변", 0, 0, 8, "바로 뒤에 붙은 보드와 잇는 영상 리본 1 + 전원 · 터치 선 1")]


def power_budget(prm: Params) -> dict:
    """틀로 가는 12V 전력 · 전류 · 끝 변 전압(낮게 · 높게)."""
    e = prm.elec
    n_hand, n_top = camera_count(prm)
    res = {}
    for i, key in enumerate(("low", "high")):
        cam = e.cam_w[i]
        five = (e.panel_w + e.disp_board_w + e.hub_w) / e.dcdc_eff
        side = [n_hand / 4 * cam + e.led_w / 4 + five for _ in range(4)]
        side[prm.overhead.corner if n_top else 3] += n_top * cam
        amp = [w / 12.0 for w in side]
        total = sum(amp)
        r = 2 * 0.0175 / e.dc_mm2                        # Ω/m(왕복, 구리)
        drop = [total * r * e.dc_tail_m]                 # 변 0 에서
        for k in range(1, 4):
            drop.append(drop[-1] + sum(amp[k:]) * r * e.dc_link_m)
        res[key] = {"watt": sum(side), "amp": total, "side_amp": amp, "drop": drop, "v_end": 12.0 - drop[-1]}
    res["rows"] = [("카메라", n_hand + n_top, *[(n_hand + n_top) * w for w in e.cam_w]),
                   ("화면(패널 + 보드)", 4, *[4 * (e.panel_w + e.disp_board_w) / e.dcdc_eff] * 2),
                   ("랜 허브", 4, *[4 * e.hub_w / e.dcdc_eff] * 2), ("조명", 1, e.led_w, e.led_w)]
    res["load"] = res["high"]["amp"] / e.adapter12_a
    return res


def clearances(prm: Params, B: dict) -> list[tuple[str, str, float]]:
    """변 0 틀 안 부품에서 가장 가까운 것까지 거리(mm): (부품, 무엇, 거리)."""
    H = B["harness"]
    others = [("껍데기", [s for n, s in B["rim"] if n.startswith("껍데기_위")]), ("기계부", [B["mech"]]),
              ("화면", [d["panel"] for d in B["disp"] if d["seat"] == 0]),
              ("손패 카메라", [s for n, s in B["cams"] if "자리0" in n] or [s for _, s in B["cams"]])]
    rows = []
    for nm, s in H["parts"]:
        if not nm.startswith("변0"):
            continue
        for on, shapes in others:
            rows.append((nm.split(" ", 1)[1], on, min(float(s.distance_to(q)) for q in shapes)))
    return rows


def format_section(prm: Params, B: dict) -> list[str]:
    """report.txt [6]."""
    H, e = B.get("harness"), prm.elec
    if not H:
        return []
    L = ["[6] 틀 안 전자부품 · 선(보고) — 틀 밖으로 나가는 선은 랜 1 + 12V 1, 두 가닥"]
    tot = [0, 0, 0]
    for where, a, b, c, note in wire_table(prm):
        tot = [tot[0] + a, tot[1] + b, tot[2] + c]
        L.append(f"  {where}: {a + b + c}가닥(랜 {a} · 전원 {b}" + (f" · 그 밖 {c}" if c else "") + f") — {note}")
    L.append(f"  합계 {sum(tot)}가닥(랜 {tot[0]} · 전원 {tot[1]} · 그 밖 {tot[2]}), 그중 틀 밖으로 나가는 것 2")
    L.append("  부품에서 가장 가까운 것까지(변 0, mm):")
    rows = clearances(prm, B)
    for nm in dict.fromkeys(r[0] for r in rows):
        L.append(f"    {nm:<8}" + ", ".join(f"{on} {v:.1f}" for a, on, v in rows if a == nm))
    g = H["exit_gap"]
    L.append("  나가는 두 가닥이 지나는 틈: " + ", ".join(f"{k} {v:.0f}" for k, v in g.items())
             + f" mm / 납작한 선 두께 랜 {e.lan_flat[1]:g} · 12V {e.dc_flat[1]:g} mm(랜 플러그 두께 약 8 은 못 지나감 — 선을 먼저 깔고 조립)")
    L.append("  모서리 틈(이음선 두 가닥이 위아래로 지나감): " + ", ".join(f"높이 {z:.0f} 에서 {v:.1f} mm" for z, v in H["corner_gap"].items())
             + f" / 선 지름 랜 {e.lan_d:g} · 12V {e.dc_d:g}")
    ln = {p["kind"]: path_len(p["pts"]) for p in H["paths"] if p["group"] == "이음선"}
    L.append("  이음선 한 가닥 길이(직선으로 이은 모델): " + ", ".join(f"{k} {v / 1000:.2f} m" for k, v in ln.items()))
    pw = power_budget(prm)
    L.append("  12V 전력(어림): " + ", ".join(f"{nm} {a:.0f}" + (f" ~ {b:.0f}" if abs(b - a) > 0.5 else "") + " W" for nm, _, a, b in pw["rows"])
             + f" → 합 {pw['low']['watt']:.0f} ~ {pw['high']['watt']:.0f} W = {pw['low']['amp']:.1f} ~ {pw['high']['amp']:.1f} A"
             + f"(어댑터 {e.adapter12_a:g} A 의 {pw['load'] * 100:.0f}%)")
    L.append(f"  끝 변 전압(어림, 선 {e.dc_mm2:g} mm²): {pw['high']['v_end']:.2f} ~ {pw['low']['v_end']:.2f} V")
    L.append("")
    return L
