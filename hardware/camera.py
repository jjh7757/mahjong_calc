"""손패 카메라: 자리 채움 입체 · 시야 사각뿔 · 손패 덮음 계산.

투영 모델(params.Camera.projection):
  equidistant(기본) = 등거리 어안 근사. 광축에서 벗어난 각 θ 에 대해 상 반지름 r = f·θ.
                      f = (가로 화소/2) / (가로 화각/2 [rad]).
  pinhole           = 핀홀. r = f·tanθ, f = (가로 화소/2) / tan(가로 화각/2).
'시야 안' 판정은 점을 화소 좌표 (u, v) 로 옮긴 뒤 |u| ≤ 가로/2, |v| ≤ 세로/2 로 본다
(직사각 센서를 가정한 근사 — 실제 렌즈 왜곡 · 비네팅은 반영 안 함).
세로 초점거리: camera.square_px(기본)면 가로와 같다(화소가 네모). 아니면 세로 화각으로 따로 잡는다(12-22 까지의 조건).
패 화소 폭 = 패 앞면 왼쪽 끝 · 오른쪽 끝 가운데 점을 투영한 u 의 차.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np
from build123d import Align, Box, Cylinder, Edge, Part, Plane, Pos, Solid, Wire

from params import Params
from table_envelope import felt_z, hand_tile_centers_x, hand_tile_face, seat_matrix, seat_rotate

A_MAX = (Align.CENTER, Align.CENTER, Align.MAX)


@dataclass
class CamPose:
    """자리 0 기준 카메라 자세. lens = 렌즈 끝 점, fwd = 광축, right/up = 화면 가로/세로."""
    name: str
    lens: np.ndarray
    fwd: np.ndarray
    right: np.ndarray
    up: np.ndarray

    def world(self, seat: int) -> "CamPose":
        m = seat_matrix(seat)
        return CamPose(f"자리{seat}-{self.name}", m @ self.lens, m @ self.fwd, m @ self.right, m @ self.up)

    def plane(self) -> Plane:
        return Plane(origin=tuple(self.lens), x_dir=tuple(self.right), z_dir=tuple(self.fwd))


def _pose(name, lens, tilt_deg) -> CamPose:
    t = math.radians(tilt_deg)
    fwd = np.array([0.0, math.cos(t), -math.sin(t)])
    right = np.cross(fwd, [0.0, 0.0, 1.0])
    right /= np.linalg.norm(right)
    up = np.cross(right, fwd)
    return CamPose(name, np.asarray(lens, float), fwd, right, up)


# ---------------------------------------------------------------- 입체
def camera_body(prm: Params, pose: CamPose) -> Part:
    c = prm.camera
    pl = pose.plane()
    lens = pl * Cylinder(c.lens_d / 2, c.lens_len, align=A_MAX)
    board = pl * (Pos(0, 0, -c.lens_len) * Box(c.board_w, c.board_w, c.board_t, align=A_MAX))
    return lens + board


def pocket_depth(prm: Params) -> float:
    c = prm.camera
    return c.lens_len + c.board_t + c.pocket_clear


def camera_pocket(prm: Params, pose: CamPose) -> Part:
    """테두리에서 파낼 카메라 주머니(몸통 + 사방 여유)."""
    c = prm.camera
    w = c.board_w + 2 * c.pocket_clear
    return pose.plane() * Box(w, w, pocket_depth(prm), align=A_MAX)


def _frustum(prm: Params, pose: CamPose, length: float, near: float) -> Solid:
    """광축 방향 사각뿔대. 가로 반각 = 가로 화각/2, 세로 반각 = 세로 화각/2 (축 방향 극값만 맞춘 근사)."""
    c = prm.camera
    hx = math.tan(math.radians(min(c.hfov, 170) / 2))
    hy = math.tan(math.radians(min(c.vfov, 170) / 2))
    pl = pose.plane()
    w0 = Wire.make_rect(near, near, pl)
    w1 = Wire.make_rect(near + 2 * length * hx, near + 2 * length * hy, pl.offset(length))
    return Solid.make_loft([w0, w1])


def fov_frustum(prm: Params, pose: CamPose) -> Solid:
    return _frustum(prm, pose, prm.camera.frustum_len, 0.5)


def lens_window(prm: Params, pose: CamPose) -> Solid:
    """렌즈 앞 시야 창: 화각 모양으로 벽을 파낸다(창 때문에 시야가 가리지 않게)."""
    c = prm.camera
    return _frustum(prm, pose, c.window_len, c.lens_d + 2 * c.pocket_clear)


# ---------------------------------------------------------------- 카메라 턱(rim_top_low)
def _pod_dims(prm: Params) -> dict:
    """턱 치수. a = 렌즈 끝에서 광축 뒤쪽으로, s = 광축에 수직 위쪽(카메라 좌표)."""
    c = prm.camera
    w, cl = c.pod_wall, c.pod_clear
    room, box = c.board_w + 2 * cl, c.board_w + 2 * (cl + w)
    a_back = c.lens_len + c.board_t + cl + w
    d = {"r_lens": c.lens_d / 2 + c.pocket_clear, "r_nose": c.lens_d / 2 + c.pocket_clear + w, "room": room, "box": box,
         "a_seat": 12.0, "seat": 23.0,                        # 렌즈 받침 자리(정사각)
         "a_box": c.lens_len - cl - w, "a_back": a_back, "a_room": a_back - w}
    # 뒤 위 모서리 깎음: 설계는 (뒤끝 - 8, 꼭대기) ~ (뒤끝, 꼭대기 - 6). 보드 방 모서리 위 껍질이 pod_wall 보다 얇아지면 같은 기울기로 바깥으로 민다
    da, ds = 8.0, 6.0
    g = ds / da
    s_top = box / 2
    s_design = s_top + g * (a_back - da)                      # 깎은 면: s + g·a = 상수
    s_need = room / 2 + g * d["a_room"] + w * math.hypot(1.0, g)
    k = max(s_design, s_need)
    d["chamfer"] = [((k - s_top) / g, s_top), (a_back, k - g * a_back)]
    d["chamfer_moved"] = max(0.0, s_need - s_design) / math.hypot(1.0, g)
    return d


def _pod_point(prm: Params, a: float, s: float) -> tuple[float, float]:
    """카메라 좌표 (a, s) → 자리 0 단면 (가운데에서 바깥 거리 h, 높이 z)."""
    c = prm.camera
    t = math.radians(c.low_tilt)
    return (prm.rim.inner_half(prm.mech) + c.low_setback + a * math.cos(t) - s * math.sin(t),
            felt_z(prm) + c.low_h + a * math.sin(t) + s * math.cos(t))


def pod_cable_axis(prm: Params) -> tuple[np.ndarray, np.ndarray]:
    """턱 속 → 껍데기 속 선 구멍의 축 [(h, z) 위, (h, z) 아래]. 렌즈 받침 자리 뒤쪽에서 앞 아래로 비스듬히 내려가 윗띠 바로 밑 속으로 나온다
    (화면 면 위끝 C 와 받침 밑면을 피하는 길)."""
    from shell import levels
    top = np.array(_pod_point(prm, 20.8, -11.3))
    zC, hC, _ = levels(prm)["C"]
    return top, np.array([hC - 13.0, zC - 3.0])


def _foot_points(prm: Params) -> dict:
    """받침 단면(자리 0, (h, z)): foot = 다각형, q · n1 = 윗선이 윗띠 깎은 면과 만나는 점 · 상자 앞끝, back = 윗선 뒤끝."""
    from shell import levels
    d = _pod_dims(prm)
    P = lambda a, s: _pod_point(prm, a, s)
    half = d["box"] / 2
    L = levels(prm)
    (zA, hA, _), (zB, hB, _), (zC, hC, _) = L["A"], L["B"], L["C"]
    over = 2.5                                               # 받침 윗선: 주둥이 밑면은 가운데가 처지고 양옆이 둥글게 들리므로 이만큼 파고들게 해 틈을 없앰
    n0, n1 = np.array(P(0.0, over - d["r_nose"])), np.array(P(d["a_box"], over - half))
    A, B = np.array([hA, zA]), np.array([hB, zB])
    q = n0 + (n1 - n0) * np.linalg.solve(np.array([n1 - n0, A - B]).T, A - n0)[0]      # 윗선이 깎은 면과 만나는 점
    back = P(d["a_back"], over - half)
    return {"foot": [P(d["a_back"], -half), (hC, zC), (hC - 1.5, zC), (hB - 1.5, zB), (q[0] - 1.5, q[1]), (q[0], q[1]),
                     P(d["a_box"], over - half), back],
            "q": (q[0], q[1]), "n1": P(d["a_box"], over - half), "back": back}


def camera_pod(prm: Params, pose: CamPose) -> tuple[Part, list[Part]]:
    """자리 0 카메라 하나의 턱: (더할 겉 덩어리, 파낼 것들). 껍데기와 한 몸으로 합친 뒤 파낸다."""
    from shell import side_prism
    c, d, x0 = prm.camera, _pod_dims(prm), float(pose.lens[0])
    P = lambda a, s: _pod_point(prm, a, s)
    pl = pose.plane()
    half = d["box"] / 2
    # 주둥이: 원을 네 모서리 방향에서 나눠 정사각형의 변과 하나씩 곧게 이음(그냥 이으면 시작점이 어긋나 면이 비틀림)
    ring = Wire([Edge.make_circle(d["r_nose"], pl, start_angle=q, end_angle=q + 90) for q in (45, 135, 225, 315)])
    pb = pl.offset(-d["a_box"])
    sq = Wire([Edge.make_line(pb.from_local_coords(u), pb.from_local_coords(v)) for u, v in (
        ((half, half), (-half, half)), ((-half, half), (-half, -half)), ((-half, -half), (half, -half)), ((half, -half), (half, half)))])
    nose = Part() + Solid.make_loft([ring, sq], ruled=True)
    box = side_prism([P(d["a_box"], -half), P(d["a_box"], half), *[P(*q) for q in d["chamfer"]], P(d["a_back"], -half)], half, x0)
    # 받침: 상자 밑면과 화면 면 위끝 C 사이 삼각형 + 주둥이 밑과 윗띠 깎은 면(A ~ B ~ C) 사이 쐐기 틈
    foot = side_prism(_foot_points(prm)["foot"], half, x0)
    lens = pl * Cylinder(d["r_lens"], d["a_seat"], align=A_MAX)
    seat = pl.offset(-d["a_seat"]) * Box(d["seat"], d["seat"], d["a_box"] - d["a_seat"], align=A_MAX)
    room = pl.offset(-d["a_box"]) * Box(d["room"], d["room"], d["a_room"] - d["a_box"], align=A_MAX)
    top, bot = pod_cable_axis(prm)
    v = top - bot
    n = float(np.linalg.norm(v))
    hole = Plane(origin=(x0, -bot[0], bot[1]), z_dir=(0.0, -v[0] / n, v[1] / n)) * Cylinder(
        c.cable_hole_d / 2, n, align=(Align.CENTER, Align.CENTER, Align.MIN))
    return nose + box + foot, [lens, seat, room, hole]


# ---------------------------------------------------------------- 두 카메라를 한 번에 감싸는 덮개(rim_top_low · pod_style = joined)
# 받침(껍데기와 한 몸) + 나사 축 방향(+s)으로 들어 떼는 뚜껑 + 렌즈 앞 투명 창 둘. 뚜껑은 아래가 트인 캡이고 속은 두 카메라가 같이 쓰는 한 칸.
def _clip_half(poly: list, n: tuple[float, float], k: float) -> list:
    """볼록 다각형에서 n·p ≤ k 쪽만 남긴다."""
    out = []
    for i, p1 in enumerate(poly):
        p0 = poly[i - 1]
        f0, f1 = n[0] * p0[0] + n[1] * p0[1] - k, n[0] * p1[0] + n[1] * p1[1] - k
        if (f0 < -1e-9 < 1e-9 < f1) or (f1 < -1e-9 < 1e-9 < f0):
            t = f0 / (f0 - f1)
            out.append((p0[0] + t * (p1[0] - p0[0]), p0[1] + t * (p1[1] - p0[1])))
        if f1 <= 1e-9:
            out.append(p1)
    return [q for i, q in enumerate(out) if math.dist(q, out[i - 1]) > 1e-3]


def cover_dims(prm: Params) -> dict:
    """joined 덮개 치수(카메라 좌표 a · s, 창은 광축 가운데에서)."""
    c, d = prm.camera, _pod_dims(prm)
    near = c.lens_d / 2 + c.pocket_clear                              # lens_window 가 렌즈 끝에서 시작하는 반폭
    tx, ty = math.tan(math.radians(c.hfov / 2)), math.tan(math.radians(c.vfov / 2))
    a_step = c.pod_recess - c.pod_pane_t                              # 홈 바닥 평면(a = -a_step)
    hole = lambda a: (near + a * tx, near + a * ty)
    hw, hs = hole(a_step)
    if c.pod_pane_t > 0:                                              # 옆은 뚜껑 앞면에서의 구멍보다 넓게(홈 바닥 기준이면 창 판 옆에 빈 V 홈이 남음)
        hw, hs = c.pod_pane_half(), hs + c.pod_pane_lip
    s_front = hs + 2.0                                                # 앞면 위끝 = 창 홈 위끝 + 2
    return {**d, "half_x": c.two_offset + d["box"] / 2, "s_front": s_front, "a_front": -c.pod_recess, "a_step": a_step,
            "pane_hw": hw, "pane_top": hs, "hole": hole,
            # 앞벽 안쪽 면의 구멍: 창이 있으면 홈 뒤 턱은 홈 바닥 크기로 곧게 뚫음(화각대로 두면 턱 끝이 날처럼 0 까지 얇아짐)
            "hole_in": hole(a_step if c.pod_pane_t > 0 else c.pod_recess - c.pod_wall)}


def _cover_outline(prm: Params, inset: float, s_low: float = -60.0) -> list[tuple[float, float]]:
    """덮개 옆 단면 [(h, z)] — 앞 · 위 · 뒤 면을 inset 만큼 안으로 들인 볼록 다각형, 아래는 s_low 까지(받침 · 껍데기 속)."""
    d = cover_dims(prm)
    f, b = (d["a_front"], d["s_front"]), (d["a_box"], d["box"] / 2)   # 비스듬한 윗면의 앞끝 · 뒤끝
    (a1, s1), (a2, s2) = d["chamfer"]
    planes = [((-1.0, 0.0), -d["a_front"]), ((1.0, 0.0), d["a_back"]), ((0.0, 1.0), d["box"] / 2)]
    for (u0, v0), (u1, v1) in ((f, b), ((a1, s1), (a2, s2))):         # 두 점을 지나는 선, 바깥쪽 법선은 위
        n = math.hypot(u1 - u0, v1 - v0)
        nn = (-(v1 - v0) / n, (u1 - u0) / n)
        planes.append((nn, nn[0] * u0 + nn[1] * v0))
    poly = [(-100.0, s_low), (100.0, s_low), (100.0, 100.0), (-100.0, 100.0)]
    for n, k in planes:
        poly = _clip_half(poly, n, k - inset)
    return [_pod_point(prm, a, s) for a, s in poly]


def round_limit(prm: Params) -> float:
    """pod_round 가 이 값 이상이면 덮개 옆 단면의 짧은 변(뒤 위 깎은 면)이 둥글림에 먹혀 없어진다."""
    p = [np.array(q) for q in _cover_outline(prm, 0.0)]
    n = len(p)
    u = [(p[(i + 1) % n] - p[i]) / np.linalg.norm(p[(i + 1) % n] - p[i]) for i in range(n)]
    half = [math.tan(math.acos(float(np.clip(u[i - 1] @ u[i], -1.0, 1.0))) / 2) for i in range(n)]      # 꼭짓점 i 에서 꺾이는 각의 절반
    return min(float(np.linalg.norm(p[(i + 1) % n] - p[i])) / (half[i] + half[(i + 1) % n]) for i in range(n))


def _cover_outer(prm: Params) -> Part:
    """덮개 겉 덩어리(받침 · 껍데기 속까지 내려감). 양끝 면 둘레는 pod_round 로 둥글림."""
    from build123d import fillet
    from shell import side_prism
    d = cover_dims(prm)
    body = side_prism(_cover_outline(prm, 0.0), d["half_x"])
    r = prm.camera.pod_round
    if r > 0:
        lim = round_limit(prm)
        if r >= lim - 0.01:
            raise ValueError(f"camera.pod_round {r:g} 로는 덮개 양끝을 둥글릴 수 없음 — 옆 단면의 짧은 변이 사라짐. {lim:.2f} mm 보다 작게(0 이면 안 둥글림)")
        ends = [e for e in body.edges() if abs(abs(e.center().X) - d["half_x"]) < 1e-6]
        low = min(ends, key=lambda e: e.center().Z).center().Z
        ends = [e for e in ends if e.center().Z > low + 1e-6]         # 맨 아래(껍데기 속) 모서리는 뺌
        body = fillet(ends, r)
    return body


def _floor_prism(prm: Params) -> Part:
    """뚜껑 밑에 있는 것(낮춘 테두리 윗면 + 받침 윗면) 아래를 통째로 채운 기둥 — 뚜껑에서 빼면 밑 가장자리가 꼭 맞닿는다."""
    from shell import low_surface, side_prism
    f = _foot_points(prm)
    d = _pod_dims(prm)
    surf = low_surface(prm)
    far = _pod_point(prm, d["a_back"] + 20.0, 2.5 - d["box"] / 2)     # 받침 윗선을 뒤로 더 늘인 점
    zb = surf[0][1] - 80.0
    return side_prism([*surf, f["q"], f["n1"], far, (far[0], zb), (surf[0][0], zb)], cover_dims(prm)["half_x"] + 10.0)


def cover_screws(prm: Params) -> list[dict]:
    """덮개 나사 둘(자리 0): 축은 -s 방향. s_floor = 받침 윗면(낮춘 테두리)과 만나는 곳, s_seat = 머리 밑면, s_top = 뚜껑 윗면."""
    from shell import low_surface
    c = prm.camera
    if not c.pod_screw_x:
        return []
    d, a = cover_dims(prm), c.pod_screw_a
    p0, p1 = np.array(_pod_point(prm, a, 0.0)), np.array(_pod_point(prm, a, -1.0))
    (h0, z0), (h1, z1) = low_surface(prm)[1:]
    g = (z1 - z0) / (h1 - h0)
    v = p1 - p0
    t = float((z0 + g * (p0[0] - h0) - p0[1]) / (v[1] - g * v[0]))
    hit = p0 + t * v
    assert h0 < hit[0] < h1, "덮개 나사가 낮춘 테두리의 평평한 윗면 밖에 섬 — pod_screw_a 확인"
    slope = (d["box"] / 2 - d["s_front"]) / (d["a_box"] - d["a_front"])
    top = d["s_front"] + slope * (a - d["a_front"])
    seat = -t + c.pod_screw_len - c.pod_screw_grip
    assert seat < top - 2.5, "덮개 나사가 길어 머리가 덮개 위로 나옴 — pod_screw_len 을 줄일 것"
    return [{"x": sx * c.pod_screw_x, "a": a, "s_floor": -t, "s_seat": seat, "s_top": top, "hz": (float(hit[0]), float(hit[1]))}
            for sx in (-1.0, 1.0)]


def _screw_cyl(prm: Params, w: dict, dia: float, s0: float, s1: float) -> Part:
    """나사 축 위 s0 ~ s1 의 원기둥(자리 0)."""
    h0, z0 = _pod_point(prm, w["a"], s0)
    h1, z1 = _pod_point(prm, w["a"], s1)
    n = s1 - s0
    return Plane(origin=(w["x"], -h0, z0), z_dir=(0.0, -(h1 - h0) / n, (z1 - z0) / n)) * Cylinder(
        dia / 2, n, align=(Align.CENTER, Align.CENTER, Align.MIN))


def _cover_seat(prm: Params) -> list[Part]:
    """자리 0 에서 껍데기에 더할 것: 받침(두 카메라 밑을 잇는 쐐기) + 껍데기 속 나사 보스."""
    from shell import side_prism
    c = prm.camera
    foot = side_prism(_foot_points(prm)["foot"], cover_dims(prm)["half_x"]) & _cover_outer(prm)     # 양끝 둥근 모서리를 뚜껑과 맞춤
    # 보스는 윗면 1 mm 아래부터(윗면이 축에 조금 비스듬해 딱 맞추면 가장자리가 솟음)
    return [foot] + [_screw_cyl(prm, w, c.pod_screw_boss_d, w["s_floor"] - c.pod_screw_pilot_len - 2.0, w["s_floor"] - 1.0)
                     for w in cover_screws(prm)]


def _cover_seat_cuts(prm: Params) -> list[Part]:
    """자리 0 의 받침 · 껍데기에서 팔 나사 밑구멍."""
    c = prm.camera
    return [_screw_cyl(prm, w, c.pod_screw_pilot_d, w["s_floor"] - c.pod_screw_pilot_len, w["s_floor"] + 1.0) for w in cover_screws(prm)]


def camera_cover_seat0(prm: Params) -> dict:
    """자리 0 덮개: lid = 뚜껑(나사 축 방향 +s 로 들어 떼는 부품), panes = [(카메라 이름, 투명 창 판)]."""
    from shell import side_prism
    c, d = prm.camera, cover_dims(prm)
    outer, floor = _cover_outer(prm), _floor_prism(prm)
    lid = outer - side_prism(_cover_outline(prm, c.pod_wall), d["half_x"] - c.pod_wall)
    screws = cover_screws(prm)
    for w in screws:                                                  # 보스: 아래는 pod_screw_boss_d, 머리 자리 둘레는 벽이 얇아지지 않게 더 굵게
        collar = c.pod_screw_head_d + 4.0
        lid += (_screw_cyl(prm, w, c.pod_screw_boss_d, w["s_floor"] - 3.0, w["s_top"] + 5.0)
                + _screw_cyl(prm, w, collar, w["s_seat"] - 2.0, w["s_top"] + 5.0)) & outer
    lid -= floor
    for w in screws:
        lid -= _screw_cyl(prm, w, c.pod_screw_clear_d, w["s_floor"] - 3.0, w["s_top"] + 5.0)
        lid -= _screw_cyl(prm, w, c.pod_screw_head_d, w["s_seat"], w["s_top"] + 5.0)
    panes = []
    for ps in camera_poses_seat0(prm):
        lid -= lens_window(prm, ps)
        if c.pod_pane_t > 0:
            # ps.plane() 의 세로 축은 아래쪽이 + (z = 광축, x = 오른쪽)
            bar = lambda w0, w1, hw, top: ps.plane() * (Pos(0, (60.0 - top) / 2, (w0 + w1) / 2) * Box(2 * hw, top + 60.0, w1 - w0))
            pane = (d["pane_hw"], d["pane_top"])
            lid -= bar(0.0, d["a_step"], *d["hole_in"])                                   # 홈 뒤 턱은 곧게
            lid -= bar(d["a_step"], c.pod_recess + 5.0, *pane)
            panes.append((ps.name, bar(d["a_step"], c.pod_recess, *pane) - floor))
    return {"lid": lid, "panes": panes}


def has_covers(prm: Params) -> bool:
    return prm.camera.layout == "rim_top_low" and prm.camera.pod_style == "joined"


def camera_covers(prm: Params) -> tuple[list[tuple[str, Part]], list[tuple[str, Part]]]:
    """네 자리 (뚜껑들, 창 판들). joined 가 아니면 둘 다 빈 목록."""
    if not has_covers(prm):
        return [], []
    c0 = camera_cover_seat0(prm)
    return ([(f"자리{k} 덮개", seat_rotate(c0["lid"], k)) for k in range(4)],
            [(f"자리{k} 창({n})", seat_rotate(s, k)) for k in range(4) for n, s in c0["panes"]])


def camera_pods(prm: Params) -> list[Part]:
    """껍데기에 더할 카메라 턱 겉 덩어리(네 자리). joined 면 받침과 나사 보스만(뚜껑은 camera_covers). 다른 배치는 빈 목록."""
    if prm.camera.layout != "rim_top_low":
        return []
    if prm.camera.pod_style == "joined":
        return [seat_rotate(s, k) for k in range(4) for s in _cover_seat(prm)]
    pods0 = [camera_pod(prm, ps)[0] for ps in camera_poses_seat0(prm)]
    return [seat_rotate(s, k) for k in range(4) for s in pods0]


# ---------------------------------------------------------------- 배치
def camera_poses_seat0(prm: Params) -> list[CamPose]:
    """선택한 배치(layout)에 따른 자리 0 카메라 자세 목록."""
    c, r = prm.camera, prm.rim
    inner = r.inner_half(prm.mech)
    fz = felt_z(prm)
    if c.layout in ("center1", "two_per_side"):
        y = -inner - c.lens_recess
        z = fz + c.mount_h_above_felt
        xs = [0.0] if c.layout == "center1" else [-c.two_offset, c.two_offset]
        names = ["가운데"] if c.layout == "center1" else ["왼쪽", "오른쪽"]
        return [_pose(n, (x, y, z), c.wall_tilt) for n, x in zip(names, xs)]
    if c.layout == "rim_top_low":      # 테두리 위에 낮게: 렌즈 끝이 벽에서 low_setback 뒤 · 펠트 위 low_h
        lens = lambda x: (x, -(inner + c.low_setback), fz + c.low_h)
        return [_pose(n, lens(x), c.low_tilt) for n, x in (("왼쪽", -c.two_offset), ("오른쪽", c.two_offset))]
    # rim_top_angled: 테두리 윗면 위에 얹고 비스듬히 내려본다. 몸통 최저점이 윗면 + top_lift 가 되게 올림.
    y = -inner - c.top_setback
    rim_top = fz + r.h_above_felt
    pose = _pose("윗면", (0.0, y, rim_top), c.top_tilt)
    zmin = camera_body(prm, pose).bounding_box().min.Z
    pose.lens = pose.lens + np.array([0.0, 0.0, rim_top + c.top_lift - zmin])
    return [pose]


def all_poses(prm: Params) -> list[tuple[int, CamPose]]:
    out = []
    for k in range(4):
        for ps in camera_poses_seat0(prm):
            out.append((k, ps.world(k)))
    return out


def rim_cuts_for_cameras(prm: Params) -> list[Part]:
    """테두리에서 빼낼 것: 주머니 · 시야 창 · 선 구멍(자리 0 기준으로 만든 뒤 네 자리로 돌림). rim_top_low 는 턱 속."""
    c = prm.camera
    fz = felt_z(prm)
    cuts0: list = []
    for ps in camera_poses_seat0(prm):
        if c.layout == "rim_top_low":
            cuts0 += camera_pod(prm, ps)[1]
            continue
        if c.layout == "rim_top_angled":
            hole_xy = ps.lens[:2] - ps.fwd[:2] / max(np.linalg.norm(ps.fwd[:2]), 1e-9) * (c.lens_len / 2)
            top = fz + prm.rim.h_above_felt + 1
        else:
            cuts0.append(camera_pocket(prm, ps))
            cuts0.append(lens_window(prm, ps))
            hole_xy = ps.lens[:2] - ps.fwd[:2] * (pocket_depth(prm) - c.cable_hole_d / 2 - 1)
            top = ps.lens[2]
        bottom = fz - 15
        cuts0.append(Pos(hole_xy[0], hole_xy[1], bottom) * Cylinder(
            c.cable_hole_d / 2, top - bottom, align=(Align.CENTER, Align.CENTER, Align.MIN)))
    if has_covers(prm):
        cuts0 += _cover_seat_cuts(prm)
    out = []
    for k in range(4):
        out.extend(seat_rotate(s, k) for s in cuts0)
    return out


def camera_bodies(prm: Params) -> list[tuple[str, Part]]:
    return [(ps.name, camera_body(prm, ps)) for _, ps in all_poses(prm)]


def camera_frustums(prm: Params) -> list[tuple[str, Solid]]:
    return [(ps.name, fov_frustum(prm, ps)) for _, ps in all_poses(prm)]


# ---------------------------------------------------------------- 투영
def _focal(prm: Params) -> tuple[float, float]:
    c = prm.camera
    if c.projection == "equidistant":
        fx = (c.h_px / 2) / math.radians(c.hfov / 2)
        return fx, fx if c.square_px else (c.v_px / 2) / math.radians(c.vfov / 2)
    return (c.h_px / 2) / math.tan(math.radians(c.hfov / 2)), (c.v_px / 2) / math.tan(math.radians(c.vfov / 2))


def project(prm: Params, pose: CamPose, pt) -> tuple[float, float] | None:
    """세계 점 → 화소 (u 오른쪽, v 위쪽, 영상 중심 0). 투영 불가(핀홀에서 뒤쪽)면 None."""
    d = np.asarray(pt, float) - pose.lens
    x, y, z = d @ pose.right, d @ pose.up, d @ pose.fwd
    fx, fy = _focal(prm)
    if prm.camera.projection == "equidistant":
        rho = math.hypot(x, y)
        th = math.atan2(rho, z)
        if rho < 1e-12:
            return 0.0, 0.0
        return fx * th * x / rho, fy * th * y / rho
    if z <= 1e-9:
        return None
    return fx * x / z, fy * y / z


def unproject(prm: Params, pose: CamPose, u: float, v: float) -> np.ndarray:
    """화소 → 세계 방향(단위 벡터)."""
    fx, fy = _focal(prm)
    xn, yn = u / fx, v / fy
    if prm.camera.projection == "equidistant":
        th = math.hypot(xn, yn)
        if th < 1e-12:
            loc = np.array([0.0, 0.0, 1.0])
        else:
            s = math.sin(th) / th
            loc = np.array([xn * s, yn * s, math.cos(th)])
    else:
        loc = np.array([xn, yn, 1.0])
        loc /= np.linalg.norm(loc)
    return loc[0] * pose.right + loc[1] * pose.up + loc[2] * pose.fwd


def inside_image(prm: Params, uv) -> bool:
    c = prm.camera
    return uv is not None and abs(uv[0]) <= c.h_px / 2 + 1e-6 and abs(uv[1]) <= c.v_px / 2 + 1e-6


# ---------------------------------------------------------------- 덮음 계산
class Blocker:
    """막는 입체(테두리 조각들)를 삼각형으로 쪼개 둔 것. 선분이 그 면을 하나라도 지나면 가림(평면은 정확, 굽은 면은 0.05 mm 안)."""

    def __init__(self, shapes, tol: float = 0.05):
        tris = []
        for s in shapes:
            vs, ts = s.tessellate(tol, 0.1)
            tris.append(np.array([[v.X, v.Y, v.Z] for v in vs])[np.asarray(ts, int)])
        t = np.concatenate(tris)
        self.lo, self.hi, self.v0, self.e1, self.e2 = t.min(1), t.max(1), t[:, 0], t[:, 1] - t[:, 0], t[:, 2] - t[:, 0]

    def blocked(self, a, b, end: float = 0.01) -> np.ndarray:
        """선분 a[i] → b[i] 가 막히는지. 양끝 end mm 안에서 닿는 것은 안 침."""
        b = np.atleast_2d(np.asarray(b, float))
        a = np.broadcast_to(np.asarray(a, float), b.shape)
        lo, hi = np.minimum(a, b).min(0), np.maximum(a, b).max(0)
        m = np.all((self.hi >= lo - 1e-6) & (self.lo <= hi + 1e-6), axis=1)
        v0, e1, e2 = self.v0[m], self.e1[m], self.e2[m]
        out = np.zeros(len(b), bool)
        if not len(v0):
            return out
        step = max(1, 2_000_000 // len(v0))
        for i in range(0, len(b), step):
            o, d = a[i:i + step, None, :], (b - a)[i:i + step, None, :]
            h = np.cross(d, e2)
            det = np.einsum("ijk,jk->ij", h, e1)
            with np.errstate(divide="ignore", invalid="ignore", over="ignore"):      # 나란한 면(det = 0)은 아래에서 거름
                f = 1.0 / det
                s = o - v0
                u = f * np.einsum("ijk,ijk->ij", s, h)
                q = np.cross(s, e1)
                v = f * np.einsum("ijk,ijk->ij", np.broadcast_to(d, q.shape), q)
                t = f * np.einsum("ijk,jk->ij", q, e2)
                eps = end / np.linalg.norm(d, axis=2)
                hit = (np.abs(det) > 1e-12) & (u >= -1e-9) & (v >= -1e-9) & (u + v <= 1 + 1e-9) & (t > eps) & (t < 1 - eps)
            out[i:i + step] = hit.any(1)
        return out


def hidden_from_bottom(blk: Blocker, eye, bottom, h: float) -> float:
    """밑점 bottom 에서 위로 선 높이 h 의 세로선이 eye 에서 볼 때 아래에서부터 가려지는 높이(mm). 가려진 점 중 가장 높은 것
    (0.5 mm 간격으로 본 뒤 끝을 0.02 mm 간격으로 다시 봄)."""
    def worst(zs):
        off = blk.blocked(eye, np.asarray(bottom, float) + zs[:, None] * np.array([0.0, 0.0, 1.0]))
        return float(zs[off].max()) if off.any() else None

    z = worst(np.append(np.arange(0.0, h, 0.5), h))
    if z is None:
        return 0.0
    return max(z, worst(np.linspace(z, min(z + 0.5, h), 26)) or 0.0)


def coverage(prm: Params, blockers: list | Blocker | None = None, seats=range(4)) -> dict[int, list[dict]]:
    """자리마다 손패 14장 각각에 대해 가장 좋은 카메라(시야 안 · 안 가림 · 시선각 최소)를 고른 기록.

    기록: x, covered(중심이 영상 안 · 안 가림), full(앞면 위·아래·왼·오른 끝 모두 영상 안),
          occluded, view_deg(앞면 법선과 시선 사이 각), px_w, px_h, cam,
          low_hid(고른 카메라에서 앞면 가운데 세로선의 아래쪽이 테두리에 가려지는 높이 mm)
    """
    blk = blockers if isinstance(blockers, Blocker) or not blockers else Blocker(blockers)
    poses0 = camera_poses_seat0(prm)
    out: dict[int, list[dict]] = {}
    for k in seats:
        m = seat_matrix(k)
        poses = [ps.world(k) for ps in poses0]
        recs = []
        for x in hand_tile_centers_x(prm):
            f0 = hand_tile_face(prm, x)
            f = {key: m @ v for key, v in f0.items()}
            best = None
            any_inside = False
            any_occ = False
            for ps in poses:
                uv = project(prm, ps, f["center"])
                if not inside_image(prm, uv):
                    continue
                any_inside = True
                if blk and blk.blocked(ps.lens, f["center"])[0]:
                    any_occ = True
                    continue
                to_cam = ps.lens - f["center"]
                view = math.degrees(math.acos(np.clip(to_cam @ f["normal"] / np.linalg.norm(to_cam), -1, 1)))
                ul, ur = project(prm, ps, f["left"]), project(prm, ps, f["right"])
                ut, ub = project(prm, ps, f["top"]), project(prm, ps, f["bottom"])
                full = all(inside_image(prm, q) for q in (ul, ur, ut, ub))
                pw = abs(ur[0] - ul[0]) if ul and ur else float("nan")
                ph = abs(ut[1] - ub[1]) if ut and ub else float("nan")
                rec = {"x": x, "covered": True, "full": full, "occluded": False, "view_deg": view,
                       "px_w": pw, "px_h": ph, "cam": ps.name, "low_hid": 0.0, "_eye": ps.lens, "_bottom": f["bottom"]}
                if best is None or view < best["view_deg"]:
                    best = rec
            if best is None:
                best = {"x": x, "covered": False, "full": False, "occluded": any_inside and any_occ,
                        "view_deg": float("nan"), "px_w": float("nan"), "px_h": float("nan"), "cam": "-", "low_hid": float("nan")}
            eye, bottom = best.pop("_eye", None), best.pop("_bottom", None)
            if blk and eye is not None:
                best["low_hid"] = hidden_from_bottom(blk, eye, bottom, prm.tiles.h)
            recs.append(best)
        out[k] = recs
    return out


def fov_footprint_seat0(prm: Params, z_plane: float, n: int = 60) -> list[np.ndarray]:
    """자리 0 카메라마다 영상 테두리 광선이 높이 z_plane 평면과 만나는 점들(그림용, 위로 가는 광선은 생략)."""
    c = prm.camera
    out = []
    for ps in camera_poses_seat0(prm):
        W, H = c.h_px / 2, c.v_px / 2
        border = ([(u, -H) for u in np.linspace(-W, W, n)] + [(W, v) for v in np.linspace(-H, H, n)]
                  + [(u, H) for u in np.linspace(W, -W, n)] + [(-W, v) for v in np.linspace(H, -H, n)])
        pts = []
        for u, v in border:
            d = unproject(prm, ps, u, v)
            if d[2] < -1e-9 and ps.lens[2] > z_plane or d[2] > 1e-9 and ps.lens[2] < z_plane:
                t = (z_plane - ps.lens[2]) / d[2]
                if t < 2000:
                    pts.append(ps.lens + t * d)
                    continue
            # 평면과 안 만나면 멀리(400mm) 수평 투영으로 대신
            h = d.copy(); h[2] = 0
            if np.linalg.norm(h) > 1e-9:
                pts.append(ps.lens + 400 * h / np.linalg.norm(h))
        out.append(np.array(pts))
    return out


def hfov_needed(prm: Params, hi: float = 240.0, step: float = 1.0) -> dict:
    """지금 배치 · 거리에서 손패 14장이 모두 '온전'(앞면 네 끝까지 영상 안)이 되는 가장 작은 가로 화각.
    화소 수는 그대로 두고 가로 화각만 키운다(가로 화소가 넓은 각에 퍼져 패 화소 폭은 줄어든다. 네모 화소면 세로도 같이 넓어짐).
    테두리 가림은 계산에서 뺀다(벽 매립 카메라는 가림이 거의 없음). 핀홀은 180° 미만까지만 본다."""
    import copy
    q = copy.deepcopy(prm)
    top = min(hi, 179.0) if q.camera.projection == "pinhole" else hi
    h = q.camera.hfov
    while h <= top + 1e-9:
        q.camera.hfov = h
        recs = coverage(q, seats=(0,))[0]
        if all(r["full"] for r in recs):
            return {"hfov": h, "min_px_w": min(r["px_w"] for r in recs),
                    "worst_view": max(r["view_deg"] for r in recs)}
        h += step
    return {"hfov": None, "min_px_w": float("nan"), "worst_view": float("nan")}
