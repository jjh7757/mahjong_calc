"""제품 같은 미리보기(pyvista / VTK 화면 밖 그리기).

build123d 입체를 삼각형으로 쪼개(tessellate) pyvista 메시로 바꾼 뒤, 부드러운 음영 · 조명 · 재질 색으로 그린다.
  render_iso.png       — 등각(개념도처럼 앞 모서리가 보는 사람 쪽, 조금 위에서)
  render_cutaway.png   — 같은 방향, 껍데기 반투명 + 받침대 기둥 앞쪽 반을 잘라 전자 부품이 보이게
  render_top.png       — 위에서(평행 투영)
  render_section.png   — 자리 0 변을 CAD 로 자른 단면, +X 쪽에서 봄(테두리 위 카메라 배치 rim_top_low 는 카메라 자리 x = 80, 나머지는 x = 0)
  render_wiring.png    — 틀 안 배선: 비스듬히 위에서 본 네 변(껍데기 반투명, 기계부 뺌) + 밖으로 나가는 두 가닥
  render_wiring_side.png — 틀 안 배선: 변 0 을 탁자 가운데 쪽에서 바깥으로 본 모습(화면 뒤 · 허브 · 분배판)
  render_wiring_front.png — 앞에서 똑바로: 틀은 좌우가 같고 미니 PC · 어댑터는 탁자 한가운데 밑 받침대 속
  render_cover.png     — 변 0 의 카메라 덮개를 가까이(joined 만): 왼쪽 = 탁자 가운데 쪽 위에서(창 둘 · 손패), 오른쪽 = 앉은 사람 쪽 위에서(화면 위쪽 · 덮개 뒤 · 손패)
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
    "shell": "#e4e8ec", "cover": "#b9c4d0", "pane": "#8fd3f0", "pad": "#aeb6bf", "felt": "#2e7d32", "felt_line": "#1d5e22",
    "console": "#263038", "dome": "#5ec8f2", "lamp": "#ff9f1c",
    "tile": "#f2ecdb", "bezel": "#1f2328", "trim": "#3a4047", "glass": "#0f2440",
    "cam": "#0d0d0d", "arch": "#c2c8ce", "head": "#d9dde1", "lens": "#151515",
    "col": "#cdd2d8", "plate": "#b9c0c7", "foot": "#30343a", "flange": "#aab1b9",
    "jetson": "#2e8b57", "poe": "#1f6fb2", "smps": "#4f7396", "fuse": "#2c9c8c", "shelf": "#7f8891",
    "cable": "#2f80ed", "mech": "#6f767d", "fov": "#fff1a8", "cut": "#8a939d",
    "hub": "#1f6fb2", "board": "#2e8b57", "dist": "#e08a2e", "lan": "#2f80ed", "dc12": "#d0342c", "dc5": "#f2b21b",
    "minipc": "#6a4fb3", "adapter": "#a8323e", "pcadapter": "#7d8793", "outlet": "#c7ced6",
}
COMP_COL = {"엣지 컴퓨터(Jetson)": "jetson", "PoE 스위치": "poe", "12V SMPS": "smps", "퓨즈 · 스위치": "fuse",
            "미니 PC": "minipc", "12V 어댑터": "adapter", "PC 어댑터": "pcadapter", "콘센트 · 스위치": "outlet"}
PART_COL = {"랜 허브": "hub", "화면 보드": "board", "분배판": "dist"}
WIRE_COL = {"랜": "lan", "12V": "dc12", "5V": "dc5"}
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


def wire_mesh(path, d: float) -> pv.PolyData:
    """꺾은선을 둥근 관으로(그림용). 마디를 조금 둥글린다."""
    pts = [np.asarray(q, float) for q in path]
    out = [pts[0]]
    for a, b, c in zip(pts, pts[1:], pts[2:]):         # 마디마다 짧은 곡선으로 깎음
        r = min(10.0, 0.4 * np.linalg.norm(b - a), 0.4 * np.linalg.norm(c - b))
        if r < 0.5:
            out.append(b)
            continue
        q0, q1 = b + (a - b) / np.linalg.norm(a - b) * r, b + (c - b) / np.linalg.norm(c - b) * r
        out += [(1 - t) ** 2 * q0 + 2 * t * (1 - t) * b + t ** 2 * q1 for t in np.linspace(0, 1, 6)]
    out.append(pts[-1])
    return pv.lines_from_points(np.array(out)).tube(radius=d / 2, n_sides=12, capping=True)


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
        add(s, COL["shell"], "shell_lo" if "아래" in n else "shell", SHINY, tol=0.25, ang=0.1)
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
    for n, s in B.get("covers", []):
        add(s, COL["cover"], "cover", SHINY, tol=0.1, ang=0.08, feature=15.0)
    for n, s in B.get("panes", []):
        add(s, COL["pane"], "pane", dict(opacity=0.32, specular=0.9, specular_power=60, ambient=0.3, diffuse=0.6))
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
    for n, s in B["comps"]:
        add(s, COL[COMP_COL[n]], "elec", SHINY)
    H = B.get("harness")
    if H:                                              # 틀 안 부품 · 선(harness.py)
        for n, s in H["parts"]:
            add(s, COL[PART_COL[n.split(" ", 1)[1]]], "inrim", SHINY)
        for w in H["paths"]:
            if not w.get("flat"):
                items.append({"mesh": wire_mesh(w["pts"], w["d"]), "color": COL[WIRE_COL[w["kind"]]],
                              "tag": {"틀 밖": "wire_ext", "나가는 선": "wire_out"}.get(w["group"], "wire"), "opts": dict(MATTE)})
        for kind, d, a, b in H["plugs"]:
            items.append({"mesh": pv.Line(a, b).tube(radius=d / 2, n_sides=16, capping=True),
                          "color": COL[WIRE_COL[kind]], "tag": "wire", "opts": dict(MATTE)})
        for n, s in H["trunk"]:
            if n.endswith("(틈)"):
                add(s, COL["lan" if "랜선" in n else "dc12"], "wire_out", MATTE)
    # 옛 구성: 기둥 안 LAN · 전원 선(꾸밈) — 부품 윗면 → 기둥 가운데 → 윗판 구멍 → 기계 상자 밑
    if parts and not H:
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
        o.update(override.get(it["tag"], override.get("shell", {}) if it["tag"] == "shell_lo" else {}))
        if o.pop("hide", False):
            continue
        mesh = it["mesh"]
        clip = o.pop("clip", None)
        if clip is not None:
            mesh = mesh.clip(normal=clip[0], origin=clip[1])
            if mesh.n_points == 0:
                continue
        kw = dict(color=it["color"], smooth_shading=True, **o)
        if clip is not None:
            kw["split_sharp_edges"] = True             # 자르면 꺾인 면의 법선이 뭉개져 검은 얼룩이 생김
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
          ("화면(매립)", COL["glass"]), ("손패 카메라", COL["cam"]), ("위 카메라 아치", COL["arch"]), ("받침대", COL["col"])]
LEGEND_POE = LEGEND + [("엣지 컴퓨터", COL["jetson"]), ("PoE 스위치", COL["poe"]), ("LAN 선", COL["cable"])]
LEGEND_WIRE = [("랜선", COL["lan"]), ("12V 선", COL["dc12"]), ("5V 선", COL["dc5"]), ("랜 허브(변마다 1)", COL["hub"]),
               ("화면 보드(화면 뒤)", COL["board"]), ("분배판(12V 나눔 · 5V)", COL["dist"])]
LEGEND_TWO = LEGEND + LEGEND_WIRE + [("미니 PC", COL["minipc"]), ("12V 어댑터", COL["adapter"])]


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
    _caption(p, f"{title} — 등각", [sub], LEGEND[:5] + [("카메라 덮개", COL["cover"])] + LEGEND[5:] if B.get("covers") else LEGEND)
    two = bool(B.get("harness"))
    made.append(p)
    if B.get("covers"):
        made.append(render_cover(prm, B, out / "render_cover.png", items))
    # (b) 잘라 보기: 껍데기 반투명, 기둥 앞쪽 반 자름
    p = out / "render_cutaway.png"
    pl = _plotter((1600, 1500))
    _floor(pl, prm)
    nrm = (1 / math.sqrt(2), -1 / math.sqrt(2), 0)
    _add_items(pl, items, {"shell": {"opacity": 0.22, "specular": 0.2}, "cover": {"opacity": 0.35, "specular": 0.2}, "pad": {"opacity": 0.3},
                           "col": {"clip": (nrm, (0, 0, 0))}, "mech": {"opacity": 0.55},
                           "fov": {"hide": True}})
    pl.enable_depth_peeling(number_of_peels=8)
    _iso_camera(pl, zoom=1.0)
    pl.reset_camera_clipping_range()
    pl.screenshot(str(p))
    pl.close()
    leg = LEGEND_TWO if two else LEGEND_POE
    _caption(p, f"{title} — 속 보기",
             ["껍데기 반투명 · 받침대 기둥 앞쪽 반을 잘라냄",
              "기둥 안: 미니 PC(+X) · 12V 어댑터(-Y) · PC 어댑터(+Y) · 콘센트(-X). 틀에서 나오는 선은 랜 1 + 12V 1" if two else
              "기둥 안: 엣지 컴퓨터(+X) · PoE 스위치(-Y) · SMPS(+Y) · 퓨즈(-X), 파란 관 = LAN · 전원 선",
              "회색 상자 = 기계부(자리 채움)"], leg[:5] + [("카메라 덮개", COL["cover"])] + leg[5:] if B.get("covers") else leg)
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
    _caption(p, f"{title} — 위에서", ["아래쪽이 자리 0(남). 화면은 " + ("변 가운데" if prm.display.option == "side_flush" and not prm.display.flush_offset
                                      else "각 자리 오른쪽으로 치우침")])
    made.append(p)
    # (d) 단면
    made.append(render_section(prm, B, out / "render_section.png", title))
    # (e) 틀 안 배선
    if two:
        made += render_wiring(prm, B, out, title, items)
    return made


def _project(pl, p) -> tuple[float, float]:
    """세계 좌표 → 그림 화소(왼쪽 위가 원점)."""
    r = pl.renderer
    r.SetWorldPoint(float(p[0]), float(p[1]), float(p[2]), 1.0)
    r.WorldToDisplay()
    x, y, _ = r.GetDisplayPoint()
    return x, pl.window_size[1] - y


def _tags(path: Path, tags: list[tuple[str, tuple[float, float], tuple[float, float]]]):
    """이름표: (글, 가리킬 화소, 글 상자 왼쪽 위 화소) — 흰 상자 + 지시선."""
    im = Image.open(path).convert("RGB")
    dr = ImageDraw.Draw(im)
    f = ImageFont.truetype(FONT_B, 25)
    for txt, (px, py), (tx, ty) in tags:
        lines = txt.split("\n")
        w = max(dr.textlength(s, font=f) for s in lines) + 18
        h = 32 * len(lines) + 8
        cx, cy = min(max(px, tx), tx + w), min(max(py, ty), ty + h)
        dr.line([(cx, cy), (px, py)], fill=(30, 35, 45), width=3)
        dr.ellipse([px - 5, py - 5, px + 5, py + 5], fill=(30, 35, 45))
        dr.rectangle([tx, ty, tx + w, ty + h], fill=(255, 255, 255), outline=(30, 35, 45), width=2)
        for i, s in enumerate(lines):
            dr.text((tx + 9, ty + 3 + 32 * i), s, font=f, fill=(20, 26, 36))
    im.save(path)


def _dims(path: Path, segs, axis=None):
    """길이 표시: [(시작 화소, 끝 화소, 글)], axis = 가운데 점선(위 화소, 아래 화소)."""
    im = Image.open(path).convert("RGB")
    dr = ImageDraw.Draw(im)
    f = ImageFont.truetype(FONT_B, 25)
    col = (30, 80, 160)
    if axis:
        (x0, y0), (x1, y1) = axis
        n = int(abs(y1 - y0) // 22)
        for i in range(n):
            ya, yb = y0 + (y1 - y0) * i / n, y0 + (y1 - y0) * (i + 0.55) / n
            dr.line([(x0, ya), (x1, yb)], fill=col, width=2)
    for (x0, y0), (x1, y1), s in segs:
        dr.line([(x0, y0), (x1, y1)], fill=col, width=3)
        for x, sg in ((x0, 1), (x1, -1)):
            dr.line([(x, y0 - 14), (x, y0 + 14)], fill=col, width=3)
            dr.polygon([(x, y0), (x + sg * 16, y0 - 6), (x + sg * 16, y0 + 6)], fill=col)
        w = dr.textlength(s, font=f)
        dr.text(((x0 + x1) / 2 - w / 2, y0 - 38), s, font=f, fill=col)
    im.save(path)


def render_wiring(prm, B, out: Path, title: str, items: list[dict] | None = None) -> list[Path]:
    """틀 안 배선 세 장: 틀만 비스듬히 위에서 / 변 0 을 탁자 가운데 쪽에서 / 앞에서 똑바로(미니 PC · 어댑터 자리)."""
    items = items if items is not None else scene(prm, B)
    H = B["harness"]
    mid = lambda s: np.array([s.center().X, s.center().Y, s.center().Z])
    P = {n: mid(s) for n, s in H["parts"]}
    way = {w["name"]: w["pts"] for w in H["paths"]}
    comps = {n: mid(s) for n, s in B["comps"]}
    tags_all = {it["tag"] for it in items}
    made = []
    # (1) 틀만 비스듬히 위에서: 받침대 · 선반 부품은 빼고(같이 그리면 한쪽으로 튀어나온 것처럼 보임) 껍데기는 흐리게
    p = out / "render_wiring.png"
    pl = _plotter((1600, 1250))
    keep = {"shell", "inrim", "wire", "wire_out", "cam", "cover", "disp", "glass", "arch"}
    ov = {k: {"hide": True} for k in tags_all - keep}
    ov.update({"shell": {"opacity": 0.13, "specular": 0.1}, "cover": {"opacity": 0.13, "specular": 0.1}, "shell_lo": {"hide": True}, "arch": {"opacity": 0.35}})
    _add_items(pl, items, ov)
    pl.enable_depth_peeling(number_of_peels=8)
    pl.enable_anti_aliasing("ssaa")
    pl.enable_parallel_projection()
    el = math.radians(48.0)
    f = np.array([0.0, 0.0, 828.0])
    pl.camera_position = [tuple(f + 4000 * np.array([0.0, -math.cos(el), math.sin(el)])), tuple(f), (0, 0, 1)]
    pl.camera.parallel_scale = 587
    pl.reset_camera_clipping_range()
    pl.screenshot(str(p))
    pj = lambda q: _project(pl, q)
    tags = [("변마다 랜 허브 1", pj(P["변2 랜 허브"]), (130, 330)),
            ("화면 보드(화면 뒤)", pj(P["변2 화면 보드"]), (560, 245)),
            ("분배판(12V 나눔 · 5V)", pj(P["변2 분배판"]), (1010, 245)),
            ("모서리마다 두 가닥으로 이음\n(랜 1 + 12V 1)", pj(way["이음선 변1→변2 랜"][2]), (1240, 360))]
    if "나가는 랜선(틈)" in way:
        q = np.asarray(way["나가는 랜선(틈)"][0]) - np.array([0, 0, 90.0])
        tags.append(("틀 밖으로 나가는 두 가닥\n(탁자 밑 받침대로)", pj(q), (150, 930)))
    if "위 카메라 랜선" in way:
        tags.append(("위 카메라 선 2가닥은\n카메라 기둥 속으로 내려옴", pj(way["위 카메라 랜선"][8]), (560, 550)))
    pl.close()
    _caption(p, "틀 안 배선 — 네 변이 똑같고, 밖으로는 두 가닥만",
             ["틀만 그린 그림(껍데기는 비치게).", "미니 PC 와 어댑터는 틀 안에 없음"], LEGEND_WIRE)
    _tags(p, tags)
    made.append(p)
    # (2) 변 0 을 탁자 가운데 쪽에서 바깥으로
    p = out / "render_wiring_side.png"
    pl = _plotter((1800, 900))
    me = max(prm.mech.outer_w, prm.mech.outer_d) / 2
    near = {"clip": ((0, 1, 0), (0, -(me - 60), 0))}         # 변 0 쪽만 남김
    ov = {k: {"hide": True} for k in tags_all - {"shell", "inrim", "wire", "wire_out", "cam", "disp"}}
    ov.update({k: near for k in ("inrim", "wire", "wire_out", "cam", "disp")})
    ov["shell"] = {"clip": ((0, 1, 0), (0, -(prm.rim.inner_half(prm.mech) + prm.shell.inner_wall_t + 1), 0))}
    ov["shell_lo"] = {"hide": True}
    _add_items(pl, items, ov)
    pl.enable_anti_aliasing("ssaa")
    pl.enable_parallel_projection()
    zc = 702.0 if prm.camera.layout == "rim_top_low" else 688.0
    pl.camera_position = [(0, 3000, zc + 700), (0, -me - 30, zc), (0, 0, 1)]
    pl.camera.parallel_scale = 150
    pl.add_light(pv.Light(position=(0, 1500, 1500), focal_point=(0, -me, zc), color="white", intensity=0.6))
    pl.reset_camera_clipping_range()
    pl.screenshot(str(p))
    cams = [mid(s) for n, s in B["cams"] if "자리0" in n]
    tags = [("랜 허브(단자 5개)", pj(P["변0 랜 허브"]), (90, 170)), ("화면 보드(화면 바로 뒤)", pj(P["변0 화면 보드"]), (700, 740)),
            ("분배판(12V 나눔 · 5V)", pj(P["변0 분배판"]), (1330, 170))]
    if "나가는 랜선(틈)" in way:
        tags.append(("틀 밖으로 나가는 두 가닥", pj(np.asarray(way["나가는 랜선(틈)"][0]) - np.array([0, 0, 25.0])), (1130, 800)))
    if cams:
        tags.append((f"손패 카메라 {len(cams)}대", pj(cams[0]), (900, 130)))
    pl.close()
    _caption(p, "변 하나의 배선 — 탁자 가운데 쪽에서 본 모습",
             ["기계부와 안쪽 벽" + ("과 카메라 덮개를" if B.get("covers") else "을") + " 치우고 바깥쪽으로 본 그림(왼쪽 · 오른쪽이 앉은 사람과 반대)"], None)
    _tags(p, tags)
    made.append(p)
    # (3) 앞에서 똑바로: 틀은 좌우가 같고, 미니 PC · 어댑터는 탁자 한가운데 밑 받침대 속
    if "틀 밖 랜선" not in way:
        return made
    p = out / "render_wiring_front.png"
    pl = _plotter((1600, 1300))
    keep = {"shell", "shell_lo", "inrim", "wire", "wire_out", "wire_ext", "cam", "cover", "disp", "glass", "arch", "col", "base", "elec"}
    ov = {k: {"hide": True} for k in tags_all - keep}
    cut = ((0, 0, 1), (0, 0, 800))                       # 위 카메라 기둥은 틀 바로 위까지만
    ov.update({"shell": {"opacity": 0.30, "specular": 0.1}, "shell_lo": {"opacity": 0.16, "specular": 0.1}, "cover": {"opacity": 0.30, "specular": 0.1}, "col": {"opacity": 0.22},
               "base": {"opacity": 0.6}, "arch": {"opacity": 0.5, "clip": cut}, "wire": {"clip": cut}})
    _add_items(pl, items, ov)
    pl.enable_depth_peeling(number_of_peels=8)
    pl.enable_anti_aliasing("ssaa")
    pl.enable_parallel_projection()
    el = math.radians(6.0)
    f = np.array([0.0, 0.0, 440.0])
    pl.camera_position = [tuple(f + 4000 * np.array([0.0, -math.cos(el), math.sin(el)])), tuple(f), (0, 0, 1)]
    pl.camera.parallel_scale = 520
    pl.reset_camera_clipping_range()
    pl.screenshot(str(p))
    hw = max(s.bounding_box().max.X for _, s in B["rim"])
    w1, w2 = (np.asarray(way["틀 밖 랜선"][i]) for i in (1, 2))
    dims = [(pj((-hw, 0, 830)), pj((0, 0, 830)), f"{hw:.0f} mm"), (pj((0, 0, 830)), pj((hw, 0, 830)), f"{hw:.0f} mm")]
    axis = (pj((0, 0, 560)), pj((0, 0, 0)))
    tags = [("틀: 네 변이 모두 같은 두께", pj((hw - 40, -hw, 690)), (1200, 500)),
            ("기계부 자리(그림에서 뺌)", pj((-60, -407, 560)), (560, 560)),
            ("탁자 밑으로 가는 선은\n이 두 가닥뿐", pj((w1 + w2) / 2), (90, 760)),
            ("미니 PC", pj(comps["미니 PC"]), (1190, 900)), ("12V 어댑터", pj(comps["12V 어댑터"]), (180, 1000)),
            ("받침대(탁자 한가운데)", pj((prm.base.ped_column_w / 2, -prm.base.ped_column_w / 2, 330)), (1190, 760))]
    pl.close()
    _caption(p, "앞에서 본 모습 — 미니 PC 와 어댑터는 받침대 속",
             ["틀과 받침대는 비치게 그리고, 기계부 · 천판 · 패는 뺌"], None)
    _dims(p, dims, axis)
    _tags(p, tags)
    made.append(p)
    return made


def render_cover(prm, B, path: Path, items: list[dict] | None = None) -> Path:
    """변 0 의 카메라 덮개를 가까이 본 두 장을 나란히. 화면은 바깥으로 75° 서 있어 가운데 쪽에서는 안 보이므로 앉은 사람 쪽 그림을 붙인다."""
    from table_envelope import felt_z
    items = items if items is not None else scene(prm, B)
    fz = felt_z(prm)
    y0 = -(prm.rim.inner_half(prm.mech) + prm.camera.low_setback)
    size = (1000, 900)
    shots = []
    for eye, focus, ang in (
            ((-120.0, y0 + 400.0, fz + 230.0), (0.0, y0 + 60.0, fz + 18.0), 46),
            ((-190.0, y0 - 420.0, fz + 330.0), (0.0, y0 - 5.0, fz + 5.0), 34)):
        pl = _plotter(size)
        _add_items(pl, items, {"mech": {"hide": True}, "fov": {"hide": True}, "arch": {"hide": True}, "wire_ext": {"hide": True}})
        pl.enable_depth_peeling(number_of_peels=6)
        pl.enable_anti_aliasing("ssaa")
        pl.camera_position = [eye, focus, (0, 0, 1)]
        pl.camera.view_angle = ang
        pl.reset_camera_clipping_range()
        shots.append(Image.fromarray(pl.screenshot(return_img=True)).convert("RGB"))
        pl.close()
    top = 110
    im = Image.new("RGB", (2 * size[0] + 20, size[1] + top), (245, 247, 250))
    for i, s in enumerate(shots):
        im.paste(s, (i * (size[0] + 20), top))
    dr = ImageDraw.Draw(im)
    f_t, f_s = ImageFont.truetype(FONT_B, 32), ImageFont.truetype(FONT, 24)
    dr.text((24, 14), "카메라 덮개 — 두 카메라를 한 번에 감싸는 뚜껑(변마다 1개, 나사 축 방향으로 들어 뗌)", font=f_t, fill=(25, 35, 50))
    dr.text((24, 66), "탁자 가운데 쪽에서: 투명 창 둘 뒤에 카메라, 앞은 손패 14장", font=f_s, fill=(60, 70, 85))
    dr.text((size[0] + 44, 66), "앉은 사람 쪽에서: 화면 위쪽과 덮개 뒷면, 너머에 손패", font=f_s, fill=(60, 70, 85))
    im.save(path)
    return path


def render_section(prm, B, path: Path, title: str) -> Path:
    """자리 0 변을 x = xc 평면에서 CAD 로 잘라(x < xc 쪽만 남김) +X 에서 평행 투영으로 본다. 잘린 면은 진하게.
    xc 는 rim_top_low 면 오른쪽 카메라 가운데(턱 · 낮춘 벽이 잘린 모습이 보이게), 나머지는 0."""
    from build123d import Box, Pos
    from table_envelope import felt_z
    fz = felt_z(prm)
    inner = prm.rim.inner_half(prm.mech)
    c = prm.camera
    low = c.layout == "rim_top_low"
    xc = c.two_offset if low else 0.0
    keep = Pos(xc - 1500, 0, 1000) * Box(3000, 6000, 4000)

    def cut(shape):
        bb = shape.bounding_box()
        if bb.min.X >= xc:
            return None
        if bb.max.X <= xc:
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
    sel += [(s, COL["cover"]) for n, s in B.get("covers", []) if n.startswith("자리0 ")]
    sel += [(s, COL["pane"]) for n, s in B.get("panes", []) if n.startswith("자리0 ")]
    sel += [(s, COL["tile"]) for n, s in B["hands"] if n.startswith("손패0_")]
    sel += [(s, COL["tile"]) for n, s in B["walls"] if n.startswith("패산0_")]
    for d in B["disp"]:
        if d["seat"] == 0:
            sel += [(d["panel"], COL["bezel"]), (d["mount"], COL["trim"])]
    parts = B["base_info"].get("parts") or [("받침대", B["base"])]
    sel += [(s, COL["col"]) for _, s in parts]

    pl = _plotter((1700, 1150))
    for shp, col in sel:
        part = cut(shp)
        if part is None:
            continue
        m = to_mesh(part, tol=0.15, ang=0.08)
        if m is None:
            continue
        # 잘린 면(x ≈ xc, 법선 ±X) 따로 진하게
        cc = m.cell_centers().points
        nn = m.compute_normals(cell_normals=True, point_normals=False)["Normals"]
        on_cut = (np.abs(cc[:, 0] - xc) < 0.05) & (np.abs(nn[:, 0]) > 0.99)
        rest = m.extract_cells(np.where(~on_cut)[0])
        if rest.n_points:
            pl.add_mesh(rest, color=col, smooth_shading=True, **SHINY)
        if on_cut.any():
            dark = tuple(int(int(col[i:i + 2], 16) * 0.72) for i in (1, 3, 5))
            pl.add_mesh(m.extract_cells(np.where(on_cut)[0]), color=dark, ambient=0.6, diffuse=0.4, specular=0.0)
    pl.add_mesh(pv.Box(bounds=(-500, xc + 1.0, -inner, inner, fz - 4, fz + 0.5)), color=COL["felt"], **MATTE)
    pl.enable_anti_aliasing("ssaa")
    pl.enable_parallel_projection()
    yc, zc = -300.0, fz - (75 if low else 115)           # 카메라 턱이 위 글씨에 안 가리게
    pl.camera_position = [(4000, yc, zc), (0, yc, zc), (0, 0, 1)]
    pl.camera.parallel_scale = 245
    pl.reset_camera_clipping_range()
    pl.screenshot(str(path))
    pl.close()
    t = prm.tiles
    gap = inner - t.hand_row_center_dist - t.t / 2
    if low:
        cam_ln = (f"손패 카메라(검정, {c.layout})는 테두리 위 {'덮개(하늘색 = 투명 창)' if B.get('covers') else '작은 턱'} 속: 렌즈 끝이 벽면에서 {c.low_setback:.0f} mm 뒤 · 펠트 위 {c.low_h:.0f} mm, "
                  f"{c.low_tilt:g}° 내려봄. 앞 벽은 {c.notch_wall_h:.0f} mm 로 낮춤")
        h_ln = f"안쪽 벽 ~ 손패 앞면 {gap:.1f} mm(매장 대국에서 잰 가운데 값)"
    else:
        cam_ln = (f"손패 카메라(검정, {c.layout})는 안쪽 벽(두께 {prm.shell.inner_wall_t:.0f} mm) 안에 매립, 렌즈 끝이 벽면보다 {c.lens_recess:.0f} mm 안쪽"
                  if prm.rim.style == "shell" else f"box_rim 테두리(legacy), 손패 카메라 {c.layout}")
        h_ln = f"안쪽 벽 ~ 손패 앞면 {gap:.1f} mm(추정), 렌즈 높이 펠트 위 {c.mount_h_above_felt:.0f} mm"
    _caption(path, f"{title} — 자리 0 단면(x = {xc:.0f}" + (")" if low else ", 손패 카메라 자리)"),
             ["왼쪽이 플레이어 쪽(-Y). 오른쪽 회색 = 재사용 기계 상자(자리 채움), 초록 = 펠트, 상아색 = 손패 · 패산(진한 면 = 잘린 면)",
              cam_ln, h_ln])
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
