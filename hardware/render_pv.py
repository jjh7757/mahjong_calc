"""제품 같은 미리보기(pyvista / VTK 화면 밖 그리기).

build123d 입체를 삼각형으로 쪼개(tessellate) pyvista 메시로 바꾼 뒤, 부드러운 음영 · 조명 · 재질 색으로 그린다.
  render_iso.png       — 등각(개념도처럼 앞 모서리가 보는 사람 쪽, 조금 위에서)
  render_cutaway.png   — 같은 방향, 껍데기 반투명 + 받침대 기둥 앞쪽 반을 잘라 전자 부품이 보이게
  render_top.png       — 위에서(평행 투영)
  render_section.png   — 자리 0 변을 x = 0(손패 카메라 자리)에서 CAD 로 자른 단면, +X 쪽에서 봄
  compare_concept.png  — 개념도와 등각 그림 나란히
글씨는 그린 뒤 PIL 로 얹는다(VTK 글꼴은 한글이 안 나옴).
"""

from __future__ import annotations

import math
from pathlib import Path

import numpy as np
import pyvista as pv
from PIL import Image, ImageDraw, ImageFont

pv.OFF_SCREEN = True
FONT = "C:/Windows/Fonts/malgun.ttf"
FONT_B = "C:/Windows/Fonts/malgunbd.ttf"

COL = {
    "shell": "#e4e8ec", "pad": "#aeb6bf", "felt": "#2e7d32", "felt_line": "#1d5e22",
    "console": "#263038", "dome": "#5ec8f2", "lamp": "#ff9f1c",
    "tile": "#f2ecdb", "bezel": "#1f2328", "trim": "#3a4047", "glass": "#0f2440",
    "cam": "#0d0d0d", "arch": "#c2c8ce", "head": "#d9dde1", "lens": "#151515",
    "col": "#cdd2d8", "plate": "#b9c0c7", "foot": "#30343a", "flange": "#aab1b9",
    "jetson": "#2e8b57", "poe": "#1f6fb2", "smps": "#4f7396", "fuse": "#2c9c8c", "shelf": "#7f8891",
    "cable": "#2f80ed", "mech": "#6f767d", "fov": "#fff1a8", "cut": "#8a939d",
}
SHINY = dict(specular=0.45, specular_power=28, ambient=0.22, diffuse=0.8)
MATTE = dict(specular=0.08, specular_power=5, ambient=0.25, diffuse=0.8)


# ---------------------------------------------------------------- 메시
def to_mesh(shape, tol=0.35, ang=0.15, feature=28.0) -> pv.PolyData | None:
    try:
        vs, tris = shape.tessellate(tol, ang)
    except Exception:
        return None
    if not tris:
        return None
    pts = np.array([[v.X, v.Y, v.Z] for v in vs], float)
    t = np.asarray(tris, dtype=np.int64)
    faces = np.hstack([np.full((len(t), 1), 3, dtype=np.int64), t]).ravel()
    m = pv.PolyData(pts, faces).clean(tolerance=1e-6, absolute=False)
    return m.compute_normals(split_vertices=True, feature_angle=feature, auto_orient_normals=False,
                             consistent_normals=True)


def _ui_texture(seat: int) -> pv.Texture:
    """화면 유리에 붙일 점수 화면 그림(꾸밈)."""
    W, H = 640, 400
    im = Image.new("RGB", (W, H), (12, 30, 58))
    dr = ImageDraw.Draw(im)
    for y in range(H):          # 위 → 아래 옅은 그라디언트
        c = int(12 + 18 * y / H)
        dr.line([(0, y), (W, y)], fill=(c, c + 22, 58 + 30 * y // H))
    f_s, f_m, f_b = ImageFont.truetype(FONT, 26), ImageFont.truetype(FONT_B, 34), ImageFont.truetype(FONT_B, 96)
    winds = ["東", "南", "西", "北"]
    dr.rounded_rectangle([16, 14, W - 16, 64], 10, fill=(25, 60, 100))
    dr.text((32, 22), f"{winds[seat]}家 · 東1局 0本場", font=f_s, fill=(210, 230, 255))
    dr.text((W - 170, 22), "도라 표시", font=f_s, fill=(160, 200, 240))
    score = [25000, 25000, 25000, 25000][seat]
    dr.text((40, 92), f"{score:,}", font=f_b, fill=(255, 255, 255))
    dr.text((44, 210), "대기 판정 중 · 손패 14장 인식", font=f_s, fill=(140, 210, 160))
    for i, (lab, col) in enumerate((("리치", (214, 48, 49)), ("쯔모", (39, 174, 96)), ("론", (243, 156, 18)))):
        x0 = 40 + i * 190
        dr.rounded_rectangle([x0, 290, x0 + 170, 370], 14, fill=col)
        dr.text((x0 + 85, 330), lab, font=f_m, fill=(255, 255, 255), anchor="mm")
    return pv.Texture(np.array(im))


def _glass_mesh(quad) -> pv.PolyData:
    q = np.array(quad, float)
    m = pv.PolyData(q, np.array([4, 0, 1, 2, 3]))
    m.active_texture_coordinates = np.array([[0, 0], [1, 0], [1, 1], [0, 1]], float)
    return m


def _felt_lines(inner: float, fz: float) -> list[pv.PolyData]:
    """펠트 가는 안내선(꾸밈): 가운데 둘레 네모, 두 겹 네모(변 가운데 끊김), 모서리 대각선."""
    z = fz + 0.4
    lines = []

    def seg(a, b):
        lines.append(pv.Line((a[0], a[1], z), (b[0], b[1], z)).tube(radius=1.4, n_sides=6))

    for h, gap in ((115, 0), (205, 40), (300, 70)):
        for k in range(4):
            a = math.radians(90 * k)
            R = np.array([[math.cos(a), -math.sin(a)], [math.sin(a), math.cos(a)]])
            if gap:
                seg(R @ (-h, -h), R @ (-gap, -h))
                seg(R @ (gap, -h), R @ (h, -h))
            else:
                seg(R @ (-h, -h), R @ (h, -h))
            seg(R @ (h * 1.0, -h * 1.0) * (115 / h), R @ (205, -205))     # 안 → 가운데 네모 대각선
    return lines


# ---------------------------------------------------------------- 장면
def scene(prm, B) -> list[dict]:
    """[{mesh, color, opts, tag}] — 그리기 공통 장면."""
    from table_envelope import felt_z
    fz = felt_z(prm)
    inner = prm.rim.inner_half(prm.mech)
    items: list[dict] = []

    def add(shape_or_mesh, color, tag, opts=None, **kw):
        m = shape_or_mesh if isinstance(shape_or_mesh, pv.DataSet) else to_mesh(shape_or_mesh, **kw)
        if m is not None and m.n_points:
            items.append({"mesh": m, "color": color, "tag": tag, "opts": dict(opts or SHINY)})

    add(B["mech"], COL["mech"], "mech", MATTE)
    for n, s in B["rim"]:
        add(s, COL["shell"], "shell", SHINY, tol=0.25, ang=0.1)
    for n, s in B.get("pads", []):
        add(s, COL["pad"], "pad", SHINY)
    add(pv.Box(bounds=(-inner, inner, -inner, inner, fz - 4, fz)), COL["felt"], "felt", MATTE)
    for ln in _felt_lines(inner, fz):
        add(ln, COL["felt_line"], "felt", MATTE)
    # 가운데 조작부(꾸밈): 네모 판 + 주사위 돔 + 바람 표시 등
    add(pv.Box(bounds=(-72, 72, -72, 72, fz, fz + 9)), COL["console"], "console", SHINY)
    add(pv.Box(bounds=(-60, 60, -60, 60, fz + 9, fz + 11)), "#38434d", "console", SHINY)
    dome = pv.Sphere(radius=34, center=(0, 0, fz + 2), theta_resolution=48, phi_resolution=48).clip(
        normal=(0, 0, -1), origin=(0, 0, fz + 11))
    add(dome, COL["dome"], "console", dict(specular=0.9, specular_power=60, ambient=0.35, diffuse=0.7))
    for k in range(4):   # 자리마다 바람 표시 등(가운데 조작부 각 변)
        lamp = pv.Box(bounds=(-12, 12, -56, -48, fz + 11, fz + 13)).rotate_z(90 * k, point=(0, 0, 0))
        add(lamp, COL["lamp"], "console", SHINY)
    for n, s in B["hands"]:
        add(s, COL["tile"], "tile", SHINY)
    for n, s in B["walls"]:
        add(s, COL["tile"], "tile", SHINY)
    for n, s in B["cams"]:
        add(s, COL["cam"], "cam", SHINY)
    for d in B["disp"]:
        add(d["panel"], COL["bezel"], "disp", SHINY)
        add(d["mount"], COL["trim"], "disp", SHINY)
        if "glass" in d:
            items.append({"mesh": _glass_mesh(d["glass"]), "color": "white", "tag": "glass",
                          "opts": dict(specular=0.6, specular_power=80, ambient=0.55, diffuse=0.6),
                          "texture": _ui_texture(d["seat"])})
    for n, s in B.get("arch", []):
        col = COL["lens"] if "렌즈" in n else (COL["head"] if "머리" in n else COL["arch"])
        add(s, col, "arch", SHINY, tol=0.2, ang=0.08)
    if B.get("arch_geo"):
        g = B["arch_geo"]
        lz = g["lens_z"]
        T = g["T"]
        apex = (0, 0, lz)
        quad = [(-inner, -inner, T), (inner, -inner, T), (inner, inner, T), (-inner, inner, T)]
        pts = np.array([apex] + quad, float)
        cone = pv.PolyData(pts, np.array([3, 0, 1, 2, 3, 0, 2, 3, 3, 0, 3, 4, 3, 0, 4, 1]))
        items.append({"mesh": cone, "color": COL["fov"], "tag": "fov",
                      "opts": dict(opacity=0.10, ambient=1.0, diffuse=0.0, specular=0.0)})
    parts = B["base_info"].get("parts")
    if parts:
        for n, s in parts:
            col = COL["col"] if "기둥" in n else COL["plate"] if "바닥판" in n else COL["flange"] if "윗판" in n else COL["foot"]
            add(s, col, "col" if "기둥" in n else "base", SHINY)
    else:
        add(B["base"], COL["col"], "col", SHINY)
    add(B["ebox"], COL["shelf"], "elec", MATTE)
    ecol = [COL["jetson"], COL["poe"], COL["smps"], COL["fuse"]]
    for (n, s), c in zip(B["comps"], ecol):
        add(s, c, "elec", SHINY)
    # 기둥 안 LAN · 전원 선(꾸밈): 부품 윗면 → 기둥 가운데 → 윗판 구멍 → 기계 상자 밑
    if parts:
        top = B["base_info"]["top_z"]
        for n, s in B["comps"]:
            bb = s.bounding_box()
            c = np.array([(bb.min.X + bb.max.X) / 2, (bb.min.Y + bb.max.Y) / 2, bb.max.Z])
            mid = np.array([c[0] * 0.25, c[1] * 0.25, top - 60])
            path = np.array([c, c + [0, 0, 40], mid, [mid[0] * 0.2, mid[1] * 0.2, top + 2]])
            spline = pv.Spline(path, 40).tube(radius=3.0, n_sides=10)
            items.append({"mesh": spline, "color": COL["cable"], "tag": "elec", "opts": dict(MATTE)})
    return items


# ---------------------------------------------------------------- 그리기
def _plotter(size):
    pl = pv.Plotter(off_screen=True, window_size=size, lighting="none")
    pl.set_background("#f5f7fa", top="#d9e1ea")
    key = pv.Light(position=(2500, -3200, 4200), focal_point=(0, 0, 500), color="white", intensity=0.85)
    fill = pv.Light(position=(-3000, -1000, 1800), focal_point=(0, 0, 500), color="#dfe8ff", intensity=0.38)
    rim = pv.Light(position=(-500, 3500, 2500), focal_point=(0, 0, 500), color="white", intensity=0.32)
    head = pv.Light(light_type="headlight", intensity=0.18)
    for L in (key, fill, rim, head):
        pl.add_light(L)
    return pl


def _add_items(pl, items, override=None):
    override = override or {}
    for it in items:
        o = dict(it["opts"])
        o.update(override.get(it["tag"], {}))
        if o.pop("hide", False):
            continue
        mesh = it["mesh"]
        clip = o.pop("clip", None)
        if clip is not None:
            mesh = mesh.clip(normal=clip[0], origin=clip[1])
            if mesh.n_points == 0:
                continue
        kw = dict(color=it["color"], smooth_shading=True, **o)
        if "texture" in it:
            kw.pop("color")
            kw["texture"] = it["texture"]
        pl.add_mesh(mesh, **kw)


def _floor(pl, prm, size=1500):
    fl = pv.Plane(center=(0, 0, -0.5), direction=(0, 0, 1), i_size=2 * size, j_size=2 * size)
    pl.add_mesh(fl, color="#e8ecf0", ambient=0.5, diffuse=0.5, specular=0.0)


def _iso_camera(pl, focus_z=700, dist=4300, azim_dir=(1.0, -1.0), elev=0.78, zoom=1.0):
    d = np.array([azim_dir[0], azim_dir[1], elev])
    d /= np.linalg.norm(d)
    f = np.array([0, 0, focus_z])
    pl.camera_position = [tuple(f + d * dist), tuple(f), (0, 0, 1)]
    pl.camera.view_angle = 24
    pl.camera.zoom(zoom)


def _caption(path: Path, title: str, lines: list[str] | None = None, legend: list[tuple[str, str]] | None = None):
    im = Image.open(path).convert("RGB")
    dr = ImageDraw.Draw(im)
    f_t, f_s = ImageFont.truetype(FONT_B, 34), ImageFont.truetype(FONT, 22)
    dr.text((28, 20), title, font=f_t, fill=(25, 35, 50))
    y = 66
    for ln in lines or []:
        dr.text((30, y), ln, font=f_s, fill=(60, 70, 85))
        y += 30
    if legend:
        x0, y0 = 30, im.height - 30 * len(legend) - 24
        for i, (lab, col) in enumerate(legend):
            yy = y0 + i * 30
            dr.rectangle([x0, yy + 4, x0 + 22, yy + 24], fill=col, outline=(90, 90, 90))
            dr.text((x0 + 32, yy), lab, font=f_s, fill=(40, 50, 60))
    im.save(path)


LEGEND = [("껍데기 · 테두리(흰 · 은색)", COL["shell"]), ("펠트", COL["felt"]), ("패", COL["tile"]),
          ("화면(매립)", COL["glass"]), ("손패 카메라", COL["cam"]), ("위 카메라 아치", COL["arch"]),
          ("받침대", COL["col"]), ("엣지 컴퓨터", COL["jetson"]), ("PoE 스위치", COL["poe"]), ("LAN 선", COL["cable"])]


def render_all(prm, B, out: Path, title: str) -> list[Path]:
    items = scene(prm, B)
    made = []
    # (a) 등각
    p = out / "render_iso.png"
    pl = _plotter((1600, 1500))
    _floor(pl, prm)
    shell = prm.rim.style == "shell"
    _add_items(pl, items, {"mech": {"hide": True}} if shell else {})
    pl.enable_anti_aliasing("ssaa")
    _iso_camera(pl, zoom=1.0)
    pl.reset_camera_clipping_range()
    pl.screenshot(str(p))
    pl.close()
    sub = "앞 모서리(자리 0 오른쪽)가 보는 쪽" + (", 아치는 자리 0 왼쪽 모서리" if prm.overhead.enabled else "")
    if not shell:
        sub += " · 회색 상자 = 재사용 기계 상자(옛 뼈대는 겉으로 보임)"
    _caption(p, f"{title} — 등각", [sub], LEGEND)
    made.append(p)
    # (b) 잘라 보기: 껍데기 반투명, 기둥 앞쪽 반 자름
    p = out / "render_cutaway.png"
    pl = _plotter((1600, 1500))
    _floor(pl, prm)
    nrm = (1 / math.sqrt(2), -1 / math.sqrt(2), 0)
    _add_items(pl, items, {"shell": {"opacity": 0.22, "specular": 0.2}, "pad": {"opacity": 0.3},
                           "col": {"clip": (nrm, (0, 0, 0))}, "mech": {"opacity": 0.55},
                           "fov": {"hide": True}})
    pl.enable_depth_peeling(number_of_peels=8)
    _iso_camera(pl, zoom=1.0)
    pl.reset_camera_clipping_range()
    pl.screenshot(str(p))
    pl.close()
    _caption(p, f"{title} — 속 보기", ["껍데기 반투명 · 받침대 기둥 앞쪽 반을 잘라냄",
                                     "기둥 안: 엣지 컴퓨터(+X) · PoE 스위치(-Y) · SMPS(+Y) · 퓨즈(-X), 파란 관 = LAN · 전원 선",
                                     "회색 상자 = 재사용 기계 상자(자리 채움)"], LEGEND)
    made.append(p)
    # (c) 위에서
    p = out / "render_top.png"
    pl = _plotter((1400, 1400))
    _add_items(pl, items, {"fov": {"hide": True}})
    pl.enable_anti_aliasing("ssaa")
    pl.enable_parallel_projection()
    pl.camera_position = [(0, 0, 5000), (0, 0, 0), (0, 1, 0)]
    pl.reset_camera()
    pl.camera.zoom(1.05)
    pl.screenshot(str(p))
    pl.close()
    _caption(p, f"{title} — 위에서", ["아래쪽이 자리 0(남). 화면은 각 자리 오른쪽으로 치우침"])
    made.append(p)
    # (d) 단면
    made.append(render_section(prm, B, out / "render_section.png", title))
    return made


def render_section(prm, B, path: Path, title: str) -> Path:
    """자리 0 변을 x = 0 평면에서 CAD 로 잘라(x < 0 쪽만 남김) +X 에서 평행 투영으로 본다. 잘린 면은 진하게."""
    from build123d import Box, Pos
    from table_envelope import felt_z
    fz = felt_z(prm)
    inner = prm.rim.inner_half(prm.mech)
    keep = Pos(-1500, 0, 1000) * Box(3000, 6000, 4000)

    def cut(shape):
        bb = shape.bounding_box()
        if bb.min.X >= 0:
            return None
        if bb.max.X <= 0:
            return shape
        try:
            r = shape & keep
            return r if r is not None and r.solids() else None
        except Exception:
            return None

    sel = []   # (shape, color)
    sel += [(s, COL["shell"]) for n, s in B["rim"] if s.bounding_box().min.Y < -200 and s.bounding_box().max.Y < 200]
    sel += [(B["mech"], "#a7adb3")]
    sel += [(s, COL["cam"]) for n, s in B["cams"] if s.bounding_box().max.Y < -200]
    sel += [(s, COL["tile"]) for n, s in B["hands"] if n.startswith("손패0_")]
    sel += [(s, COL["tile"]) for n, s in B["walls"] if n.startswith("패산0_")]
    for d in B["disp"]:
        if d["seat"] == 0:
            sel += [(d["panel"], COL["bezel"]), (d["mount"], COL["trim"])]
    parts = B["base_info"].get("parts") or [("받침대", B["base"])]
    sel += [(s, COL["col"]) for _, s in parts]

    pl = _plotter((1700, 1150))
    for shp, col in sel:
        c = cut(shp)
        if c is None:
            continue
        m = to_mesh(c, tol=0.15, ang=0.08)
        if m is None:
            continue
        # 잘린 면(x ≈ 0, 법선 ±X) 따로 진하게
        cc = m.cell_centers().points
        nn = m.compute_normals(cell_normals=True, point_normals=False)["Normals"]
        on_cut = (np.abs(cc[:, 0]) < 0.05) & (np.abs(nn[:, 0]) > 0.99)
        rest = m.extract_cells(np.where(~on_cut)[0])
        if rest.n_points:
            pl.add_mesh(rest, color=col, smooth_shading=True, **SHINY)
        if on_cut.any():
            dark = tuple(int(int(col[i:i + 2], 16) * 0.72) for i in (1, 3, 5))
            pl.add_mesh(m.extract_cells(np.where(on_cut)[0]), color=dark, ambient=0.6, diffuse=0.4, specular=0.0)
    pl.add_mesh(pv.Box(bounds=(-500, 1.0, -inner, inner, fz - 4, fz + 0.5)), color=COL["felt"], **MATTE)
    pl.enable_anti_aliasing("ssaa")
    pl.enable_parallel_projection()
    yc, zc = -300.0, fz - 115
    pl.camera_position = [(4000, yc, zc), (0, yc, zc), (0, 0, 1)]
    pl.camera.parallel_scale = 245
    pl.reset_camera_clipping_range()
    pl.screenshot(str(path))
    pl.close()
    t = prm.tiles
    gap = inner - t.hand_row_center_dist - t.t / 2
    _caption(path, f"{title} — 자리 0 단면(x = 0, 손패 카메라 자리)",
             ["왼쪽이 플레이어 쪽(-Y). 오른쪽 회색 = 재사용 기계 상자(자리 채움), 초록 = 펠트, 상아색 = 손패 · 패산(진한 면 = 잘린 면)",
              (f"손패 카메라(검정, {prm.camera.layout})는 안쪽 벽(두께 {prm.shell.inner_wall_t:.0f} mm) 안에 매립, 렌즈 끝이 벽면보다 {prm.camera.lens_recess:.0f} mm 안쪽"
               if prm.rim.style == "shell" else f"box_rim 테두리(legacy), 손패 카메라 {prm.camera.layout}"),
              f"안쪽 벽 ~ 손패 앞면 {gap:.1f} mm(추정), 렌즈 높이 펠트 위 {prm.camera.mount_h_above_felt:.0f} mm"])
    return path


def compare_concept(concept: Path, iso: Path, path: Path) -> Path:
    a = Image.open(concept).convert("RGB")
    b = Image.open(iso).convert("RGB")
    # 개념도 왼쪽 절반(하드웨어 그림)만
    a = a.crop((0, 0, a.width // 2, a.height))
    H = 1100
    a = a.resize((int(a.width * H / a.height), H))
    b = b.resize((int(b.width * H / b.height), H))
    top = 70
    im = Image.new("RGB", (a.width + b.width + 30, H + top), (245, 247, 250))
    im.paste(a, (0, top))
    im.paste(b, (a.width + 30, top))
    dr = ImageDraw.Draw(im)
    f = ImageFont.truetype(FONT_B, 34)
    dr.text((20, 16), "개념도(사용자 그림)", font=f, fill=(20, 30, 45))
    dr.text((a.width + 50, 16), "뼈대 렌더(concept 프리셋, build123d → pyvista)", font=f, fill=(20, 30, 45))
    im.save(path)
    return path
