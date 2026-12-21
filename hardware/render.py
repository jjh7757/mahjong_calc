"""미리보기 그림: 숨은선 제거 선 그림(SVG + PNG), 면 칠한 등각 PNG, 자리 0 카메라 덮음 PNG, 자리 0 단면 PNG.

PNG 는 cairo 없이 matplotlib 로 그린다(Windows 에서 cairosvg 설치가 번거로움).
"""

from __future__ import annotations

import copy
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
from build123d import Box, Compound, ExportSVG, GeomType, LineType, Pos  # noqa: E402
from mpl_toolkits.mplot3d.art3d import Poly3DCollection  # noqa: E402

plt.rcParams["font.family"] = ["Malgun Gothic", "DejaVu Sans"]
plt.rcParams["axes.unicode_minus"] = False

VIEWS = {
    "top": ((0, 0, 5000), (0, 1, 0)),
    "front": ((0, -5000, 700), (0, 0, 1)),
    "iso": ((3000, -4000, 3500), (0, 0, 1)),
}
VIEW_KO = {"top": "위에서", "front": "앞(자리 0 쪽)에서", "iso": "등각"}


def _edge_xy(e, n=24):
    if e.geom_type == GeomType.LINE:
        pts = [e.start_point(), e.end_point()]
    else:
        pts = [e.position_at(t) for t in np.linspace(0, 1, n)]
    return np.array([[p.X, p.Y] for p in pts])


def hlr_views(shapes: list, out_dir: Path, stem: str, look_at=(0, 0, 600), title_suffix="") -> list[Path]:
    """숨은선 제거 선 그림. shapes 를 한 Compound 로 묶어 세 방향에서 본다."""
    comp = Compound(children=[copy.copy(s) for s in shapes])
    made = []
    for key, (vp, up) in VIEWS.items():
        vis, hid = comp.drawing_view(vp, up, look_at)
        svg = ExportSVG(margin=5, line_weight=0.25)
        svg.add_layer("hidden", line_color=(160, 160, 160), line_type=LineType.ISO_DASH, line_weight=0.12)
        svg.add_layer("visible", line_color=(0, 0, 0), line_weight=0.25)
        if hid:
            svg.add_shape(hid, layer="hidden")
        svg.add_shape(vis, layer="visible")
        p_svg = out_dir / f"{stem}_{key}.svg"
        svg.write(str(p_svg))
        made.append(p_svg)

        fig, ax = plt.subplots(figsize=(10, 10), dpi=130)
        for e in hid:
            xy = _edge_xy(e)
            ax.plot(xy[:, 0], xy[:, 1], color="#bbbbbb", lw=0.4, ls=(0, (3, 2)))
        for e in vis:
            xy = _edge_xy(e)
            ax.plot(xy[:, 0], xy[:, 1], color="black", lw=0.6)
        ax.set_aspect("equal")
        ax.axis("off")
        ax.set_title(f"{VIEW_KO[key]} — 숨은선 점선{title_suffix}")
        p_png = out_dir / f"{stem}_{key}.png"
        fig.savefig(p_png, bbox_inches="tight")
        plt.close(fig)
        made.append(p_png)
    return made


def shaded_iso(items: list[tuple[str, object, str]], path: Path, title: str,
               elev=28, azim=-62, tol=1.5) -> Path:
    """면 칠한 등각 그림. items = [(이름, 입체, 색)]."""
    light = np.array([0.4, -0.6, 0.7])
    light /= np.linalg.norm(light)
    polys, cols = [], []
    for _, shp, col in items:
        try:
            vs, tris = shp.tessellate(tol, 0.4)
        except Exception:
            continue
        V = np.array([[v.X, v.Y, v.Z] for v in vs])
        base = np.array(matplotlib.colors.to_rgb(col))
        for a, b, c in tris:
            tri = V[[a, b, c]]
            n = np.cross(tri[1] - tri[0], tri[2] - tri[0])
            nn = np.linalg.norm(n)
            if nn < 1e-9:
                continue
            s = 0.45 + 0.55 * abs(n @ light) / nn
            polys.append(tri)
            cols.append(np.clip(base * s, 0, 1))
    fig = plt.figure(figsize=(11, 10), dpi=130)
    ax = fig.add_subplot(111, projection="3d")
    pc = Poly3DCollection(polys, facecolors=cols, edgecolors="none", linewidths=0)
    ax.add_collection3d(pc)
    allp = np.concatenate(polys)
    lo, hi = allp.min(0), allp.max(0)
    ax.set_xlim(lo[0], hi[0]); ax.set_ylim(lo[1], hi[1]); ax.set_zlim(lo[2], hi[2])
    ax.set_box_aspect(hi - lo)
    ax.view_init(elev=elev, azim=azim)
    ax.set_axis_off()
    handles = []
    seen = set()
    for name, _, col in items:
        key = name.split("_")[0].split(" ")[0]
        if (key, col) in seen:
            continue
        seen.add((key, col))
        handles.append(plt.Line2D([], [], marker="s", ls="", color=col, label=key))
    ax.legend(handles=handles, loc="upper left", fontsize=8)
    ax.set_title(title)
    fig.savefig(path, bbox_inches="tight")
    plt.close(fig)
    return path


def coverage_plot(prm, cov0: list[dict], path: Path) -> Path:
    """자리 0 위에서 본 카메라 덮음: 패 색(초록 온전 / 노랑 중심만 / 회색 가림 / 빨강 밖), 시야 발자국."""
    from camera import camera_poses_seat0, fov_footprint_seat0
    from table_envelope import felt_z

    t, r = prm.tiles, prm.rim
    inner, oh = r.inner_half(prm.mech), r.outer_half
    fig, ax = plt.subplots(figsize=(11, 6), dpi=130)
    ax.add_patch(plt.Rectangle((-oh, -oh), 2 * oh, oh - inner, color="#d9c7a7", alpha=0.6, label="테두리(자리 0 변)"))
    ax.add_patch(plt.Rectangle((-t.wall_len / 2, -prm.mech.wall_center_dist - t.h / 2), t.wall_len, t.h,
                               color="#8fa3b8", alpha=0.6, label="패산"))
    for rec in cov0:
        col = "#2e9e4f" if rec["full"] else ("#e0b400" if rec["covered"] else ("#888888" if rec["occluded"] else "#d23c3c"))
        ax.add_patch(plt.Rectangle((rec["x"] - t.w / 2, -t.hand_row_center_dist - t.t / 2), t.w, t.t,
                                   color=col, ec="black", lw=0.4))
        if rec["covered"]:
            ax.text(rec["x"], -t.hand_row_center_dist + t.t / 2 + 4, f"{rec['view_deg']:.0f}°\n{rec['px_w']:.0f}px",
                    ha="center", va="bottom", fontsize=6)
    zmid = felt_z(prm) + t.h / 2
    for ps, fp in zip(camera_poses_seat0(prm), fov_footprint_seat0(prm, zmid)):
        ax.plot(fp[:, 0], fp[:, 1], color="#3060c0", lw=0.8)
        ax.plot(ps.lens[0], ps.lens[1], "o", color="#3060c0")
        ax.annotate("", xy=(ps.lens[0] + 30 * ps.fwd[0], ps.lens[1] + 30 * ps.fwd[1]),
                    xytext=(ps.lens[0], ps.lens[1]), arrowprops=dict(arrowstyle="->", color="#3060c0"))
    for lab, col in (("온전", "#2e9e4f"), ("중심만", "#e0b400"), ("가림", "#888888"), ("밖", "#d23c3c")):
        ax.plot([], [], "s", color=col, label=f"손패: {lab}")
    ax.plot([], [], color="#3060c0", label="시야 발자국(패 중간 높이 평면)")
    ax.set_xlim(-oh - 10, oh + 10)
    ax.set_ylim(-oh - 10, -prm.mech.wall_center_dist + 40)
    ax.set_aspect("equal")
    ax.legend(loc="upper right", fontsize=7)
    ax.set_title(f"자리 0 손패 덮음 — {prm.camera.layout}, 화각 {prm.camera.hfov:.0f}°×{prm.camera.vfov:.0f}° "
                 f"(패 위 숫자: 시선각 / 가로 화소)")
    ax.set_xlabel("X (mm)"); ax.set_ylabel("Y (mm)")
    fig.savefig(path, bbox_inches="tight")
    plt.close(fig)
    return path


def section_seat0(items: list[tuple[str, object, str]], x: float, path: Path, title: str, half=12.0,
                  xlim=None, ylim=None) -> Path:
    """자리 0 변을 x 위치에서 얇게(±half) 잘라 옆(+X)에서 본 그림 — 테두리 단면 · 카메라 · 손패."""
    slab = Pos(x, -300, 600) * Box(2 * half, 400, 500)
    from matplotlib.collections import PolyCollection
    fig, ax = plt.subplots(figsize=(10, 6), dpi=140)
    seen = set()
    for name, shp, col in items:
        bb = shp.bounding_box()
        if bb.max.Y < -500 or bb.min.Y > -100 or bb.max.X < x - half or bb.min.X > x + half:
            continue
        try:
            cut = shp & slab
        except Exception:
            continue
        if cut is None or not cut.solids():
            continue
        for sol in cut.solids():
            vs, tris = sol.tessellate(0.5, 0.3)
            V = np.array([[v.Y, v.Z] for v in vs])
            ax.add_collection(PolyCollection([V[list(t)] for t in tris], facecolors=col, edgecolors="none"))
        key = name.split("_")[0].split(" ")[0]
        if key not in seen:
            seen.add(key)
            ax.plot([], [], "s", color=col, label=key)
    ax.autoscale_view()
    if xlim:
        ax.set_xlim(*xlim)
    if ylim:
        ax.set_ylim(*ylim)
    ax.legend(loc="lower right", fontsize=7)
    ax.set_aspect("equal")
    ax.set_xlabel("Y (mm, 왼쪽이 플레이어)"); ax.set_ylabel("Z (mm, 바닥에서)")
    ax.set_title(title)
    fig.savefig(path, bbox_inches="tight")
    plt.close(fig)
    return path
