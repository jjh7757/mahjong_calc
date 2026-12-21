"""손패 카메라: 자리 채움 입체 · 시야 사각뿔 · 손패 덮음 계산.

투영 모델(params.Camera.projection):
  equidistant(기본) = 등거리 어안 근사. 광축에서 벗어난 각 θ 에 대해 상 반지름 r = f·θ.
                      가로 f = (가로 화소/2) / (가로 화각/2 [rad]), 세로도 따로 잡는다.
  pinhole           = 핀홀. r = f·tanθ, f = (가로 화소/2) / tan(가로 화각/2).
'시야 안' 판정은 점을 화소 좌표 (u, v) 로 옮긴 뒤 |u| ≤ 가로/2, |v| ≤ 세로/2 로 본다
(직사각 센서를 가정한 근사 — 실제 렌즈 왜곡 · 비네팅은 반영 안 함).
패 화소 폭 = 패 앞면 왼쪽 끝 · 오른쪽 끝 가운데 점을 투영한 u 의 차.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np
from build123d import Align, Box, Cylinder, Part, Plane, Pos, Solid, Wire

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
    """테두리에서 빼낼 것: 주머니 · 시야 창 · 선 구멍(자리 0 기준으로 만든 뒤 네 자리로 돌림)."""
    c = prm.camera
    fz = felt_z(prm)
    cuts0: list = []
    for ps in camera_poses_seat0(prm):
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
        return (c.h_px / 2) / math.radians(c.hfov / 2), (c.v_px / 2) / math.radians(c.vfov / 2)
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
def _occluded(a: np.ndarray, b: np.ndarray, blockers, n: int = 40) -> bool:
    """렌즈 a → 점 b 선분이 막는 입체(테두리 조각들) 안을 지나는지 표본 점으로 본다."""
    for i in range(1, n):
        q = a + (b - a) * (i / n)
        for s, bb in blockers:
            if (bb.min.X <= q[0] <= bb.max.X and bb.min.Y <= q[1] <= bb.max.Y
                    and bb.min.Z <= q[2] <= bb.max.Z and s.is_inside(tuple(q))):
                return True
    return False


def coverage(prm: Params, blockers: list | None = None) -> dict[int, list[dict]]:
    """자리마다 손패 14장 각각에 대해 가장 좋은 카메라(시야 안 · 안 가림 · 시선각 최소)를 고른 기록.

    기록: x, covered(중심이 영상 안 · 안 가림), full(앞면 위·아래·왼·오른 끝 모두 영상 안),
          occluded, view_deg(앞면 법선과 시선 사이 각), px_w, px_h, cam
    """
    blk = [(s, s.bounding_box()) for s in (blockers or [])]
    poses0 = camera_poses_seat0(prm)
    out: dict[int, list[dict]] = {}
    for k in range(4):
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
                if blk and _occluded(ps.lens, f["center"], blk):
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
                       "px_w": pw, "px_h": ph, "cam": ps.name}
                if best is None or view < best["view_deg"]:
                    best = rec
            if best is None:
                best = {"x": x, "covered": False, "full": False, "occluded": any_inside and any_occ,
                        "view_deg": float("nan"), "px_w": float("nan"), "px_h": float("nan"), "cam": "-"}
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
    세로 화각 · 화소 수는 그대로 두고 가로 화각만 키운다(가로 화소가 넓은 각에 퍼져 패 화소 폭은 줄어든다).
    테두리 가림은 계산에서 뺀다(벽 매립 카메라는 가림이 거의 없음). 핀홀은 180° 미만까지만 본다."""
    import copy
    q = copy.deepcopy(prm)
    top = min(hi, 179.0) if q.camera.projection == "pinhole" else hi
    h = q.camera.hfov
    while h <= top + 1e-9:
        q.camera.hfov = h
        recs = coverage(q)[0]
        if all(r["full"] for r in recs):
            return {"hfov": h, "min_px_w": min(r["px_w"] for r in recs),
                    "worst_view": max(r["view_deg"] for r in recs)}
        h += step
    return {"hfov": None, "min_px_w": float("nan"), "worst_view": float("nan")}
