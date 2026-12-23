"""1차 레이아웃 도면 — A3 가로 5장(PDF 한 묶음 + 장마다 PNG · DXF).

  python drawings.py                  # concept 프리셋 → out/concept/drawings/
  python build.py --drawings          # 만들기 · 점검 · STEP 뒤에 도면까지

장: 1 외형도 / 2 단면도 / 3 배치도 / 4 받침대 · 전장도 / 5 표(BOM · 치수 상태 · 주기).
치수 숫자는 모두 params · 모델 형상에서 가져온다(손으로 친 숫자 없음). 치수 상태 표시:
  그냥 숫자        = 공개자료 · 설계 선택
  ≒숫자           = 추정(설계 초안값 · 짐작, DFM 에서 바뀔 수 있음)
  네모 친 숫자      = 실측 필요(기계부 외형도 · 실물로 확인할 값과 그 값에 딸린 치수)
상태는 그 치수를 정하는 params 꼬리표 중 가장 약한 것(실측 필요 > 추정 > 공개 · 선택)으로 정한다.

DXF 는 도면 종이 좌표(mm, 축척을 적용한 뒤)로 쓴다 — 모형 1:1 이 아니다. 글꼴은 맑은 고딕(malgun.ttf) 스타일.
"""

from __future__ import annotations

import argparse
import copy
import math
import re
import sys
import time
from dataclasses import fields
from functools import lru_cache
from pathlib import Path

import numpy as np
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.backends.backend_pdf import PdfPages  # noqa: E402
from matplotlib.font_manager import FontProperties  # noqa: E402
from matplotlib.patches import PathPatch  # noqa: E402
from matplotlib.path import Path as MPath  # noqa: E402
from matplotlib.textpath import TextPath  # noqa: E402

from build123d import Compound, GeomType, Plane, Pos, Rectangle  # noqa: E402

import arch as arch_mod  # noqa: E402
import base as base_mod  # noqa: E402
import camera as cam_mod  # noqa: E402
import harness as har_mod  # noqa: E402
import shell as shell_mod  # noqa: E402
import table_envelope as te  # noqa: E402
from params import CHOICE, ESTIMATE, MEASURE, PUBLIC, STATUS_KO, Params, make_params  # noqa: E402

HERE = Path(__file__).resolve().parent
FONT = Path("C:/Windows/Fonts/malgun.ttf")
FONT_B = Path("C:/Windows/Fonts/malgunbd.ttf")
DATE = "2026-12-22"
REV = "rev 1 (실측 전)"
PROJECT = "스마트 마작 전탁 시제품 — 1차 레이아웃"
N_SHEETS = 5
PAPER_W, PAPER_H = 420.0, 297.0          # A3 가로
TB_X0, TB_X1, TB_Y0, TB_Y1 = 240.0, 410.0, 10.0, 96.0   # 표제란 + 범례 칸

plt.rcParams["pdf.fonttype"] = 42
plt.rcParams["lines.scale_dashes"] = False
plt.rcParams["hatch.linewidth"] = 0.35

CAP = 0.72                     # 대문자 높이 / 글꼴 em — 글자 높이 h(mm) 를 em 으로 바꿀 때
PT = 72.0 / 25.4               # mm → pt


def _fp(bold=False):
    f = FONT_B if bold else FONT
    return FontProperties(fname=str(f)) if f.exists() else FontProperties(family="Malgun Gothic",
                                                                         weight="bold" if bold else "normal")


FP, FPB = _fp(False), _fp(True)


@lru_cache(maxsize=4096)
def text_w(s: str, h: float, bold: bool = False) -> float:
    """글자 높이 h(mm) 로 쓴 문자열 s 의 폭(mm)."""
    if not s:
        return 0.0
    ext = TextPath((0, 0), s, size=h / CAP, prop=FPB if bold else FP).get_extents()
    return float(ext.width) + 0.15 * h


# ================================================================ 상태 표시
RANK = {PUBLIC: 0, CHOICE: 0, ESTIMATE: 1, MEASURE: 2}
ST_COL = {PUBLIC: "#000000", CHOICE: "#000000", ESTIMATE: "#1f4e9c", MEASURE: "#c0262d"}
ST_MARK = {PUBLIC: "", CHOICE: "", ESTIMATE: "≒", MEASURE: ""}


def pstat(prm: Params, *names: str) -> str:
    """params 이름들의 상태 중 가장 약한 것(실측 필요 > 추정 > 공개 · 선택)."""
    out = PUBLIC
    for n in names:
        g, f = n.split(".")
        md = {fl.name: fl.metadata for fl in fields(getattr(prm, g))}[f]
        st = md["status"]
        if RANK[st] > RANK[out]:
            out = st
    return out


def disp_src(prm: Params) -> tuple[str, ...]:
    """화면 바깥 크기의 근거 이름 — 제품 도면(module_w · module_h)을 알면 그것, 모르면 대각 · 화면비 · 베젤 어림."""
    d = prm.display
    if d.module_w and d.module_h:
        return "display.module_w", "display.module_h"
    return "display.size_inch", "display.aspect_w", "display.bezel"


def fmtv(v: float, nd: int = 0) -> str:
    if nd == 0:
        return f"{v:.0f}"
    return f"{v:.{nd}f}"


# ================================================================ 종이 한 장(그릴 것 목록)
LAYERS = {   # 이름: (색, 굵기 mm, 점선 무늬 mm 또는 None, DXF ACI)
    "OUTLINE": ("#000000", 0.45, None, 7),
    "THIN": ("#000000", 0.25, None, 7),
    "HIDDEN": ("#6f6f6f", 0.20, (2.5, 1.2), 8),
    "MECH": ("#7b3fa0", 0.35, (4.0, 1.5), 6),
    "CENTER": ("#4a6fa5", 0.18, (9.0, 1.5, 1.5, 1.5), 5),
    "PHANTOM": ("#555555", 0.25, (7.0, 1.2, 1.2, 1.2, 1.2, 1.2), 8),
    "SECTION": ("#000000", 0.45, None, 7),
    "HATCH": ("#555555", 0.13, None, 8),
    "DIM": ("#000000", 0.18, None, 7),
    "TEXT": ("#000000", 0.25, None, 7),
    "BORDER": ("#000000", 0.70, None, 7),
    "CAM": ("#c0392b", 0.35, None, 1),
    "FOV": ("#1f5fbf", 0.18, (2.0, 1.0), 5),
    "DISP": ("#202020", 0.35, None, 7),
    "CABLE": ("#d9731a", 0.35, (3.5, 1.2), 30),
    "LAN": ("#1f5fd0", 0.40, None, 5),
    "DC12": ("#c0262d", 0.40, None, 1),
    "DC5": ("#c98a00", 0.30, None, 40),
    "OVERHEAD": ("#2e8b57", 0.35, (4.0, 1.5), 3),
    "TILE": ("#8a7a4a", 0.25, None, 42),
    "CUT": ("#000000", 0.70, None, 7),
}


class Sheet:
    def __init__(self, no: int, name: str, scale: str, projection: str = "제3각법"):
        self.no, self.name, self.scale, self.projection = no, name, scale, projection
        self.ents: list[dict] = []

    # 기본 그림 요소(종이 mm 좌표) ------------------------------------------
    def line(self, pts, layer="THIN", closed=False, color=None, lw=None):
        pts = [(float(p[0]), float(p[1])) for p in pts]
        if len(pts) >= 2:
            self.ents.append(dict(k="line", pts=pts, layer=layer, closed=closed, color=color, lw=lw))

    def rect(self, x0, y0, x1, y1, layer="THIN", color=None, lw=None):
        self.line([(x0, y0), (x1, y0), (x1, y1), (x0, y1)], layer, True, color, lw)

    def text(self, p, s, h=2.5, ha="left", va="bottom", rot=0.0, layer="TEXT", color=None, bold=False,
             box=False, bg=False):
        self.ents.append(dict(k="text", p=(float(p[0]), float(p[1])), s=s, h=h, ha=ha, va=va, rot=float(rot),
                              layer=layer, color=color, bold=bold, bg=bg))
        if box:
            w = text_w(s, h, bold)
            x0 = {"left": 0.0, "center": -w / 2, "right": -w}[ha]
            y0 = {"bottom": 0.0, "center": -h / 2, "top": -h, "baseline": 0.0}[va]
            m = 0.6
            loc = [(x0 - m, y0 - m), (x0 + w + m, y0 - m), (x0 + w + m, y0 + h + m), (x0 - m, y0 + h + m)]
            a = math.radians(rot)
            ca, sa = math.cos(a), math.sin(a)
            self.line([(p[0] + u * ca - v * sa, p[1] + u * sa + v * ca) for u, v in loc], layer, True, color, 0.18)

    def mtext(self, p, lines, h=2.2, gap=1.55, **kw):
        """여러 줄(위에서 아래로). p = 첫 줄 왼쪽 위."""
        y = p[1]
        for s in lines:
            if s:
                self.text((p[0], y), s, h, va="top", **kw)
            y -= h * gap
        return y

    def solid(self, pts, layer="DIM", color=None):
        self.ents.append(dict(k="solid", pts=[(float(a), float(b)) for a, b in pts], layer=layer, color=color))

    def hatch(self, loops, layer="HATCH", color="#555555", pattern="ANSI31", angle=0.0, fill=None, alpha=1.0,
              mpl_hatch="////"):
        loops = [[(float(a), float(b)) for a, b in lp] for lp in loops if len(lp) >= 3]
        if loops:
            self.ents.append(dict(k="hatch", loops=loops, layer=layer, color=color, pattern=pattern, angle=angle,
                                  fill=fill, alpha=alpha, mpl_hatch=mpl_hatch))

    def circle(self, c, r, layer="THIN", color=None, lw=None):
        self.ents.append(dict(k="circle", c=(float(c[0]), float(c[1])), r=float(r), layer=layer, color=color, lw=lw))

    def image(self, path: Path, extent, crop=None, caption="", mask=None):
        """mask = 원본 그림에서 배경색으로 덮을 칸들(비율) 목록 — 렌더 그림의 제목 글을 지울 때."""
        self.ents.append(dict(k="image", path=Path(path), extent=extent, crop=crop, caption=caption, mask=mask))


class View:
    """모형 2D 좌표(u, v, mm) → 종이(mm). 종이 (ox, oy) 가 모형 (mu, mv)."""

    def __init__(self, ox, oy, scale, mu=0.0, mv=0.0):
        self.ox, self.oy, self.s, self.mu, self.mv = ox, oy, scale, mu, mv

    def __call__(self, p):
        return np.array([self.ox + (p[0] - self.mu) / self.s, self.oy + (p[1] - self.mv) / self.s])

    def x(self, u):
        return self.ox + (u - self.mu) / self.s

    def y(self, v):
        return self.oy + (v - self.mv) / self.s

    def pts(self, pts):
        return [self(p) for p in pts]


# ================================================================ 치수 · 지시선 · 높이 표시
REG: list[dict] = []          # 치수 상태 표에 쓸 기록
ARW_L, ARW_W = 2.0, 0.38
GAP_EXT, OVER_EXT = 0.8, 1.5
DIM_H = 2.0


def reg(sh, key, val_txt, status, src):
    REG.append(dict(sheet=sh.no, key=key, val=val_txt, status=status, src=tuple(src)))


def _u(v):
    v = np.asarray(v, float)
    n = np.linalg.norm(v)
    return v / n if n > 1e-12 else v


def arrow(sh, tip, direction, color=None, layer="DIM", L=ARW_L, W=ARW_W):
    d = _u(direction)
    n = np.array([-d[1], d[0]])
    tip = np.asarray(tip, float)
    b = tip - d * L
    sh.solid([tip, b + n * W, b - n * W], layer, color)


def status_text(core: str, status: str, prefix: str = "") -> str:
    return prefix + ST_MARK[status] + core


def dim_draw(sh, fa, fb, la, lb, text, status, tshift=0.0, h=DIM_H, ext=True, flip_text=False):
    """fa, fb = 재는 점(종이), la, lb = 치수선 끝(종이). text 는 상태 표시를 붙인 뒤의 글."""
    color = ST_COL[status]
    fa, fb, la, lb = (np.asarray(q, float) for q in (fa, fb, la, lb))
    if ext:
        for f, l in ((fa, la), (fb, lb)):
            v = l - f
            L = np.linalg.norm(v)
            if L > GAP_EXT + 0.3:
                u = v / L
                sh.line([f + u * GAP_EXT, l + u * OVER_EXT], "DIM", color=color)
    d = lb - la
    L = float(np.linalg.norm(d))
    u = d / L
    w = text_w(text, h)
    inside = L >= 2 * ARW_L + 1.2
    if inside:
        sh.line([la, lb], "DIM", color=color)
        arrow(sh, la, -u, color)
        arrow(sh, lb, u, color)
    else:
        sh.line([la - u * (ARW_L + 2.5), lb + u * (ARW_L + 2.5)], "DIM", color=color)
        arrow(sh, la, u, color)
        arrow(sh, lb, -u, color)
    # 글 방향: 왼쪽→오른쪽 또는 아래→위로 읽히게
    ang = math.degrees(math.atan2(u[1], u[0]))
    ut = u.copy()
    if ang > 90.01 or ang <= -89.99:
        ang -= 180.0 if ang > 0 else -180.0
        ut = -u
    nup = np.array([-ut[1], ut[0]])
    if flip_text:
        nup = -nup
    mid = (la + lb) / 2
    if tshift == 0.0 and w > L - 2 * ARW_L - 0.6:
        # 자리가 모자라면 글을 오른쪽(또는 위쪽) 끝 바깥으로
        tshift = L / 2 + ARW_L + 1.2 + w / 2
        end = lb if np.dot(lb - la, ut) > 0 else la
        sh.line([end, end + ut * (ARW_L + 1.6 + w)], "DIM", color=color)
    pos = mid + ut * tshift + nup * 0.7
    va = "bottom" if not flip_text else "top"
    sh.text(pos, text, h, ha="center", va=va, rot=ang, layer="DIM", color=color, box=(status == MEASURE))


def hdim(sh, V, p1, p2, at, key, src, prm, label="", nd=0, tshift=0.0, value=None, flip_text=False, store=True):
    st = pstat(prm, *src) if src else PUBLIC
    v = abs(p2[0] - p1[0]) if value is None else value
    core = fmtv(v, nd)
    txt = status_text(core, st, label)
    fa, fb = V(p1), V(p2)
    yy = V.y(at)
    dim_draw(sh, fa, fb, (fa[0], yy), (fb[0], yy), txt, st, tshift, flip_text=flip_text)
    if store:
        reg(sh, key, core, st, src)
    return v


def vdim(sh, V, p1, p2, at, key, src, prm, label="", nd=0, tshift=0.0, value=None, flip_text=False, store=True):
    st = pstat(prm, *src) if src else PUBLIC
    v = abs(p2[1] - p1[1]) if value is None else value
    core = fmtv(v, nd)
    txt = status_text(core, st, label)
    fa, fb = V(p1), V(p2)
    xx = V.x(at)
    dim_draw(sh, fa, fb, (xx, fa[1]), (xx, fb[1]), txt, st, tshift, flip_text=flip_text)
    if store:
        reg(sh, key, core, st, src)
    return v


def adim(sh, V, p1, p2, off, key, src, prm, label="", nd=0, tshift=0.0):
    st = pstat(prm, *src) if src else PUBLIC
    v = float(np.linalg.norm(np.asarray(p2, float) - np.asarray(p1, float)))
    core = fmtv(v, nd)
    txt = status_text(core, st, label)
    fa, fb = V(p1), V(p2)
    u = _u(fb - fa)
    n = np.array([-u[1], u[0]])
    dim_draw(sh, fa, fb, fa + n * off, fb + n * off, txt, st, tshift)
    reg(sh, key, core, st, src)
    return v


def leader(sh, target, tpos, text, h=2.0, ha="left", color=None, status=None, dot=False, lines=None):
    """지시선: 글 자리 tpos(종이) → 가리키는 점 target(종이). lines 가 있으면 여러 줄."""
    target, tpos = np.asarray(target, float), np.asarray(tpos, float)
    col = color if color is not None else (ST_COL[status] if status else "#000000")
    w = max(text_w(s, h) for s in (lines or [text]))
    xl = tpos[0] - (w if ha == "right" else 0.0)
    xr = xl + w
    # 가리키는 점에 가까운 쪽 글 끝에서 선을 뺀다
    knee = np.array([xr + 1.0, tpos[1]]) if target[0] > xr else np.array([xl - 1.0, tpos[1]])
    sh.line([knee, target], "DIM", color=col)
    if dot:
        sh.circle(target, 0.45, "DIM", color=col)
    else:
        arrow(sh, target, target - knee, col, L=1.6, W=0.32)
    if lines:
        y = tpos[1]
        for i, s in enumerate(lines):
            sh.text((tpos[0], y - i * h * 1.5), s, h, ha=ha, va="center", color=col,
                    box=(status == MEASURE and i == 0))
    else:
        sh.text(tpos, text, h, ha=ha, va="center", color=col, box=(status == MEASURE))


def level(sh, V, z, u_at, label, key, src, prm, dx=0.0, h=1.9, length=None, below=False):
    """높이 표시: ▽숫자 설명. u_at = 표시를 시작할 모형 가로 위치."""
    st = pstat(prm, *src) if src else PUBLIC
    col = ST_COL[st]
    x, y = V.x(u_at), V.y(z)
    core = fmtv(z)
    num = status_text(core, st)
    wnum = text_w(num, h)
    L = length if length is not None else 6.0 + dx + wnum + text_w(label, h) + 2.5
    sh.line([(x, y), (x + L, y)], "DIM", color=col)
    tx = x + 2.2 + dx
    if below:   # 바로 위 표시와 겹칠 때 글을 선 아래로(▲)
        sh.solid([(tx, y), (tx - 0.9, y - 1.5), (tx + 0.9, y - 1.5)], "DIM", col)
        ty, va = y - 0.75, "top"
    else:
        sh.solid([(tx, y), (tx - 0.9, y + 1.5), (tx + 0.9, y + 1.5)], "DIM", col)
        ty, va = y + 0.75, "bottom"
    sh.text((tx + 1.8, ty), num, h, ha="left", va=va, color=col, box=(st == MEASURE))
    sh.text((tx + 2.6 + wnum + 0.8, ty), label, h, ha="left", va=va, color="#000000")
    reg(sh, key, core, st, src)


def angle_mark(sh, c, r, a0, a1, text, status, tpos=None, key=None, src=(), prm=None, value_txt=None):
    col = ST_COL[status]
    c = np.asarray(c, float)
    ts = np.linspace(math.radians(a0), math.radians(a1), 24)
    pts = [c + r * np.array([math.cos(t), math.sin(t)]) for t in ts]
    sh.line(pts, "DIM", color=col)
    t0, t1 = ts[0], ts[-1]
    arrow(sh, pts[0], np.array([math.sin(t0), -math.cos(t0)]), col, L=1.6, W=0.32)
    arrow(sh, pts[-1], np.array([-math.sin(t1), math.cos(t1)]), col, L=1.6, W=0.32)
    if tpos is None:
        tm = (t0 + t1) / 2
        tpos = c + (r + 2.0) * np.array([math.cos(tm), math.sin(tm)])
    sh.text(tpos, text, DIM_H, ha="left", va="center", color=col)
    if key and prm is not None:
        reg(sh, key, value_txt or text, status, src)


# ================================================================ 모형 → 2D 선
def _edge_pts3(e):
    if e.geom_type == GeomType.LINE:
        return [e.start_point(), e.end_point()]
    n = int(min(120, max(10, e.length / 3.0)))
    return [e.position_at(t) for t in np.linspace(0, 1, n)]


VIEWDIR = {"top": ((0, 0, 5000), (0, 1, 0)), "front": ((0, -5000, 0), (0, 0, 1)),
           "right": ((5000, 0, 0), (0, 0, 1))}


def hlr(shapes, key):
    """숨은선 제거. 반환 (보이는 선들, 숨은 선들) — 각 선은 모형 2D 점 목록.
    좌표: top = (X, Y), front(남에서) = (X, Z), right(동에서) = (Y, Z)."""
    vp, up = VIEWDIR[key]
    comp = Compound(children=[copy.copy(s) for s in shapes])
    vis, hid = comp.drawing_view(vp, up, (0, 0, 0))

    def ok(e):
        # 숨은선 제거 뒤 합치기에서 가끔 아치 관 휨에 '닫힌 큰 타원' 이 잘못 생긴다(앞에서 볼 때 길이 1347).
        # 모형에 600mm 넘는 닫힌 곡선은 없으므로 버린다.
        return not (e.geom_type != GeomType.LINE and e.length > 600
                    and (e.start_point() - e.end_point()).length < 1e-3)

    conv = lambda es: [[(p.X, p.Y) for p in _edge_pts3(e)] for e in es if ok(e)]  # noqa: E731
    return conv(vis), conv(hid)


def _dist(a, b):
    return math.hypot(a[0] - b[0], a[1] - b[1])


def _wire_loop(w, proj):
    segs = [[proj(p) for p in _edge_pts3(e)] for e in w.edges()]
    if not segs:
        return []
    loop = list(segs.pop(0))
    while segs:
        end = loop[-1]
        i = min(range(len(segs)), key=lambda k: min(_dist(end, segs[k][0]), _dist(end, segs[k][-1])))
        s = segs.pop(i)
        if _dist(end, s[-1]) < _dist(end, s[0]):
            s = s[::-1]
        loop.extend(s[1:])
    return loop


def _area(lp):
    a = 0.0
    for (x0, y0), (x1, y1) in zip(lp, lp[1:] + lp[:1]):
        a += x0 * y1 - x1 * y0
    return a / 2


def section(shape, axis: str, val: float, clip):
    """평면으로 자른 면 → [면마다 [바깥 고리(반시계), 안 고리(시계)…]].
    axis 'x' = x=val 평면, 좌표 (Y, Z) / 'z' = z=val 평면, 좌표 (X, Y).
    clip = (u0, u1, v0, v1) 2D 자르기 범위."""
    u0, u1, v0, v1 = clip
    if axis == "x":
        pl, proj = Plane.YZ.offset(val), (lambda p: (p.Y, p.Z))
    else:
        pl, proj = Plane.XY.offset(val), (lambda p: (p.X, p.Y))
    face = pl * Pos((u0 + u1) / 2, (v0 + v1) / 2) * Rectangle(u1 - u0, v1 - v0)
    try:
        res = shape & face
    except Exception:
        return []
    if res is None:
        return []
    out = []
    for f in res.faces():
        if f.area < 0.5:
            continue
        outer = _wire_loop(f.outer_wire(), proj)
        if _area(outer) < 0:
            outer = outer[::-1]
        loops = [outer]
        for w in f.inner_wires():
            lp = _wire_loop(w, proj)
            if _area(lp) > 0:
                lp = lp[::-1]
            loops.append(lp)
        out.append(loops)
    return out


SHELL_FILL, STEEL_FILL = "#dfe3e8", "#c3c8cf"


def draw_section(sh, V, faces, pattern="ANSI31", angle=0.0, color="#555555", fill=None, mpl_hatch="////",
                 outline="SECTION", lw=None):
    for loops in faces:
        pl = [V.pts(lp) for lp in loops]
        sh.hatch(pl, color=color, pattern=pattern, angle=angle, fill=fill, mpl_hatch=mpl_hatch)
        for lp in pl:
            sh.line(lp, outline, closed=True, lw=lw)


def draw_lines(sh, V, lines, layer, lw=None):
    for ln in lines:
        sh.line(V.pts(ln), layer, lw=lw)


def bbox_of(shapes):
    bb = Compound(children=[copy.copy(s) for s in shapes]).bounding_box()
    return bb


# ================================================================ 테두리 · 표제란 · 범례
def frame(sh: Sheet):
    sh.rect(20, 10, 410, 287, "BORDER")
    for x, y0, y1 in ((215, 287, 292), (215, 5, 10)):          # 가운데 표시
        sh.line([(x, y0), (x, y1)], "BORDER", lw=0.5)
    for y, x0, x1 in ((148.5, 15, 20), (148.5, 410, 415)):
        sh.line([(x0, y), (x1, y)], "BORDER", lw=0.5)
    _title_block(sh)
    _legend(sh)


def _cell(sh, x0, y0, x1, y1, cap, val, h=2.6, bold=False, color=None):
    sh.rect(x0, y0, x1, y1, "THIN", lw=0.35)
    sh.text((x0 + 1.0, y1 - 0.8), cap, 1.5, va="top", color="#555555")
    sh.text((x0 + 1.5, y0 + 1.2), val, h, va="bottom", bold=bold, color=color)


def _projection_symbol(sh, x, y):
    """제3각법 기호: 왼쪽 동심원, 오른쪽 사다리꼴(좁은 쪽이 원 쪽)."""
    sh.circle((x, y), 2.4, "THIN", lw=0.3)
    sh.circle((x, y), 1.2, "THIN", lw=0.3)
    sh.line([(x - 3.4, y), (x + 13.0, y)], "CENTER")
    sh.line([(x + 5.0, y - 1.2), (x + 11.0, y - 2.4), (x + 11.0, y + 2.4), (x + 5.0, y + 1.2)], "THIN",
            closed=True, lw=0.3)


def _title_block(sh: Sheet):
    x0, x1, y0 = TB_X0, TB_X1, TB_Y0
    w = x1 - x0
    c3 = [x0, x0 + w * 0.36, x0 + w * 0.68, x1]
    _cell(sh, c3[0], y0, c3[1], y0 + 8, "날짜", DATE, 2.3)
    _cell(sh, c3[1], y0, c3[2], y0 + 8, "개정", REV, 2.3)
    _cell(sh, c3[2], y0, c3[3], y0 + 8, "장", f"{sh.no} / {N_SHEETS}", 2.3)
    _cell(sh, c3[0], y0 + 8, c3[1], y0 + 17, "축척", sh.scale, 2.0 if len(sh.scale) > 12 else 2.3)
    _cell(sh, c3[1], y0 + 8, c3[2], y0 + 17, "투상법", sh.projection, 2.3)
    if sh.projection.startswith("제3각"):
        _projection_symbol(sh, c3[1] + 37.5, y0 + 12.3)
    _cell(sh, c3[2], y0 + 8, c3[3], y0 + 17, "단위", "mm · 도(°)", 2.3)
    _cell(sh, x0, y0 + 17, x0 + w * 0.5, y0 + 27, "도면 번호", f"SMT-LAYOUT-{sh.no:02d}", 3.0, bold=True)
    _cell(sh, x0 + w * 0.5, y0 + 27 - 10, x1, y0 + 27, "도면명", sh.name, 3.0, bold=True)
    _cell(sh, x0, y0 + 27, x1, y0 + 41, "프로젝트", PROJECT, 3.2, bold=True)
    sh.rect(x0, y0 + 41, x1, y0 + 49, "THIN", lw=0.35)
    sh.text((x0 + 1.5, y0 + 43.0), "제작용 아님 — 실측 전 1차 레이아웃(견적 · 지원 사업 신청용).", 2.0,
            color=ST_COL[MEASURE], bold=True)
    sh.text((x0 + 1.5, y0 + 41.0 + 0.6), "", 1.0)
    sh.text((x1 - 1.0, y0 + 43.0), "모델: params.py concept · build123d", 1.6, ha="right", color="#555555")


def _legend(sh: Sheet):
    x0, x1, y0, y1 = TB_X0, TB_X1, TB_Y0 + 49, TB_Y1
    sh.rect(x0, y0, x1, y1, "THIN", lw=0.35)
    sh.text((x0 + 1.5, y1 - 1.0), "치수 표시(모든 장 같음)", 2.0, va="top", bold=True)
    y = y1 - 7.6
    h = 2.0
    rows = [("735", PUBLIC, "공개자료 · 설계 선택"),
            ("≒900", ESTIMATE, "추정 — 설계 초안값 · 짐작(DFM 에서 바뀔 수 있음)"),
            ("735", MEASURE, "실측 필요 — 기계부 외형도 · 실물로 확인해야 정해짐(그 값에 딸린 치수 포함)")]
    for s, st, desc in rows:
        sh.text((x0 + 9, y), s, h, ha="center", va="center", color=ST_COL[st], box=(st == MEASURE))
        sh.text((x0 + 17, y), desc, h, va="center")
        y -= 5.2
    sh.line([(x0 + 3, y), (x0 + 15, y)], "MECH")
    sh.text((x0 + 17, y), "보라 점선 = 기계부(Aotomo 28mm 기본형 단품, 자리 채움 — 바깥 치수는 공급사 답, 확인 필요)", h, va="center")
    y -= 5.0
    sh.text((x0 + 3, y), "단면 해칭: 껍데기 = 오른쪽 위 빗금, 받침대 강판 = 왼쪽 위 빗금 — 공차 · 재질 · 표면처리는 DFM 에서 정함", 1.7,
            va="center", color="#333333")


# ================================================================ 장 1 — 외형도
def sheet1(prm: Params, B: dict, G: dict) -> Sheet:
    sh = Sheet(1, "외형도", "1:15 (등각 그림 제외)")
    S = 15.0
    VF = View(95, 85, S)          # 정면도 (X, Z)
    VT = View(95, 235, S)         # 평면도 (X, Y)
    VR = View(205, 85, S)         # 우측면도 (Y, Z)
    m, r = prm.mech, prm.rim
    fz = te.felt_z(prm)
    body = G["body"]
    # 평면도: 기계 상자(펠트 면)를 넣어 펠트 구멍 안을 막는다
    vis_t, _ = hlr(body + [B["mech"]], "top")
    vis_f, _ = hlr(body, "front")
    vis_r, _ = hlr(body, "right")
    draw_lines(sh, VT, vis_t, "OUTLINE", lw=0.3)
    draw_lines(sh, VF, vis_f, "OUTLINE", lw=0.3)
    draw_lines(sh, VR, vis_r, "OUTLINE", lw=0.3)
    zb = te.box_bottom_z(prm)
    for V in (VF, VR):            # 기계 상자(숨음) 보라 점선
        sh.rect(*V((-m.outer_w / 2, zb)), *V((m.outer_w / 2, fz)), "MECH")
    # 중심선
    sh.line([VF((0, -40)), VF((0, G["top_z"] + 40))], "CENTER")
    sh.line([VR((0, -40)), VR((0, G["top_z"] + 40))], "CENTER")
    sh.line([VT((-520, 0)), VT((520, 0))], "CENTER")
    sh.line([VT((0, -520)), VT((0, 520))], "CENTER")

    oh = G["outer_half"]
    inner = G["inner"]
    # ---- 평면도 치수
    hdim(sh, VT, (-oh, oh), (oh, oh), oh + 8 * S, "바깥 가로(X)", ["rim.outer_w"], prm)
    vdim(sh, VT, (-oh, -oh), (-oh, oh), -oh - 8 * S, "바깥 세로(Y)", ["rim.outer_w"], prm)
    vdim(sh, VT, (oh, inner), (oh, oh), oh + 7 * S, "테두리 폭(안쪽 벽 ~ 바깥 끝)",
         ["rim.outer_w", "mech.outer_w", "rim.lip_overhang"], prm)
    vdim(sh, VT, (inner, -inner), (inner, inner), oh + 15 * S, "펠트 구멍(안쪽 벽 사이)",
         ["mech.outer_w", "rim.lip_overhang"], prm)
    bc = G["arch_base"]
    adim(sh, VT, (bc[0], bc[1]), (0.0, 0.0), 5.0, "아치 수평 거리(받침 중심 ~ 위 카메라 중심)",
         ["mech.outer_w", "rim.lip_overhang", "overhead.base_d", "overhead.corner"], prm, tshift=-4.0)
    sh.text((VT.x(0), VT.y(-oh) - 3.2), "↓ 자리 0 (남) — 정면도 쪽", 2.0, ha="center", va="top")
    sh.text((24, 272), "평면도 (위에서 봄)", 3.0, bold=True)
    sh.text((24, 267.5), "아치: 모서리 3(자리 0 왼쪽)", 2.0, color="#333333")

    # ---- 정면도 치수
    top_z = G["top_z"]
    vdim(sh, VF, (-prm.base.ped_plate_w / 2, 0), (-oh, G["rim_top"]), -oh - 7 * S, "높이: 테두리 윗면",
         ["mech.felt_z", "rim.h_above_felt"], prm)
    vdim(sh, VF, (-prm.base.ped_plate_w / 2, 0), (G["head_x0"], top_z), -oh - 15 * S, "높이: 최고점(위 카메라 머리 윗면)",
         ["mech.felt_z", "overhead.cam_h_above_felt", "overhead.lens_len", "overhead.head_h"], prm)
    vdim(sh, VF, (m.outer_w / 2, fz), (G["lens_r"], G["lens_z"]), oh + 6 * S, "위 카메라 렌즈 높이(펠트 위)",
         ["overhead.cam_h_above_felt"], prm, label="렌즈 ")
    hdim(sh, VF, (-prm.base.ped_plate_w / 2, 0), (prm.base.ped_plate_w / 2, 0), -7 * S, "받침대 바닥판(가로 = 세로)",
         ["base.ped_plate_w"], prm)
    cw = G["col_w"]
    hdim(sh, VF, (-cw / 2, 360), (cw / 2, 360), 360, "받침대 기둥 바깥(가로 = 세로)", ["base.ped_column_w"], prm)
    leader(sh, VF((m.outer_w / 2, 500)), (137, 104), "", lines=["기계부(Aotomo 단품)", "(공급사 치수, 숨음)"],
           color=LAYERS["MECH"][0], h=1.9)
    leader(sh, VF((110, G["disp_z"] - 40)), (137, 124), "", lines=[f"화면 {prm.display.size_inch:g}인치 매립", "(변 가운데, 네 변)"], h=1.9)
    sh.text((VF.x(0), 69), "정면도 (자리 0 쪽, 남에서 봄)", 3.0, ha="center", bold=True)

    # ---- 우측면도 높이 표시
    ua = oh + 1.0 * S
    lv = [(top_z, "최고점(위 카메라 머리)", ["mech.felt_z", "overhead.cam_h_above_felt", "overhead.lens_len",
                                          "overhead.head_h"]),
          (G["rim_top"], "테두리 윗면", ["mech.felt_z", "rim.h_above_felt"]),
          (fz, "펠트 윗면", ["mech.felt_z"]),
          (G["L"]["D"][0], "화면 면 아래끝 · 조각 나눔", ["mech.felt_z", "rim.h_above_felt", "shell.face_top_drop",
                                                 "shell.face_h"]),
          (G["L"]["E"][0], "치마 끝", ["mech.felt_z", "rim.h_above_felt", "shell.face_top_drop", "shell.face_h",
                                       "shell.skirt_h"]),
          (zb, "받침대 윗면 = 기계 상자 밑면", ["mech.felt_z", "mech.height"])]
    keys = {top_z: "높이: 최고점(위 카메라 머리 윗면)", G["rim_top"]: "높이: 테두리 윗면", fz: "높이: 펠트 윗면",
            G["L"]["D"][0]: "높이: 화면 면 아래끝(조각 나눔)", G["L"]["E"][0]: "높이: 치마 아래끝",
            zb: "높이: 받침대 윗면 = 기계 상자 밑면"}
    prev_y, prev_dx, prev_w = None, 0.0, 0.0
    for z, lab, src in lv:
        y = VR.y(z)
        close = prev_y is not None and prev_y - y < 3.5 and prev_dx == 0.0
        dx = prev_w + 4.0 if close else 0.0            # 가까우면 바로 위 표시 글 끝 너머로 비켜 씀
        level(sh, VR, z, ua, lab, keys[z], src, prm, dx=dx)
        prev_y, prev_dx, prev_w = y, dx, 6.0 + text_w(fmtv(z), 1.9) + text_w(lab, 1.9)
    sh.text((VR.x(0), 69), "우측면도 (자리 1 쪽, 동에서 봄)", 3.0, ha="center", bold=True)

    # ---- 등각 참고 그림
    iso = G["out"] / "render_iso.png"
    if iso.exists():
        sh.image(iso, (290, 403, 108, 108 + 113 * 1.30), crop=(0.21, 0.84, 0.035, 0.94), mask=[(0.0, 0.8, 0.0, 0.046), (0.0, 0.45, 0.0, 0.07)],
                 caption="참고 그림(렌더, 축척 없음) — 화면 그림 · 펠트 무늬는 꾸밈")
    return sh


# ================================================================ 장 2 — 단면도
def sheet2(prm: Params, B: dict, G: dict) -> Sheet:
    sh = Sheet(2, "단면도 A-A · 상세 B", "A-A 1:5 · 상세 B 1:2", projection="제3각법")
    m, r, t, c = prm.mech, prm.rim, prm.tiles, prm.camera
    fz = te.felt_z(prm)
    zb = te.box_bottom_z(prm)
    inner = G["inner"]
    oh = G["outer_half"]
    L = G["L"]
    # -------------------------------------------------- A-A (x = 0), 모형 (Y, Z)
    VA = View(180, 40, 5.0)
    LX = 24.0                     # 왼쪽 설명 글 줄
    clip = (-600.0, 0.0, -50.0, 850.0)
    shell_sec = [f for _, s in B["rim"] for f in section(s, "x", 0.0, clip)]
    draw_section(sh, VA, shell_sec, "ANSI31", 0.0, "#666666", fill=SHELL_FILL, mpl_hatch="////")
    ped_parts = B["base_info"]["parts"]
    for _, s in ped_parts:
        draw_section(sh, VA, section(s, "x", 0.0, clip), "ANSI31", 90.0, "#444444", fill=STEEL_FILL,
                     mpl_hatch="\\\\\\\\")
    draw_section(sh, VA, section(B["ebox"], "x", 0.0, clip), "ANSI31", 90.0, "#444444", fill=STEEL_FILL,
                 mpl_hatch="\\\\\\\\", lw=0.3)
    for n, s in B["comps"]:
        fc = section(s, "x", 0.0, clip)
        draw_section(sh, VA, fc, "SOLID", 0, "#f0c27a", fill="#f6dcae", mpl_hatch="", lw=0.3)
    d0 = B["disp"][0]
    draw_section(sh, VA, section(d0["panel"], "x", 0.0, clip), "SOLID", 0, "#202020", fill="#3a3f4a",
                 mpl_hatch="", lw=0.3)
    draw_section(sh, VA, section(d0["mount"], "x", 0.0, clip), "SOLID", 0, "#7a7a7a", fill="#9a9a9a",
                 mpl_hatch="", lw=0.3)
    HN = B["harness"]
    bd0 = next(s for n, s in HN["parts"] if n == "변0 화면 보드")
    draw_section(sh, VA, section(bd0, "x", 0.0, clip), "SOLID", 0, "#2e8b57", fill="#a9d6bb", mpl_hatch="", lw=0.3)
    for n, s in HN["trunk"]:
        if n.startswith("이음선 변0") or n == "나가는 랜선(틀 안)":
            col_ = LAYERS["LAN" if "랜" in n else "DC12"][0]
            draw_section(sh, VA, section(s, "x", 0.0, clip), "SOLID", 0, col_, fill=col_, mpl_hatch="", lw=0.2)
    tile0 = _tile_at(B["hands"], 0, 0.0)
    wall0 = _tile_at(B["walls"], 0, 0.0, prefix="패산0_")
    for s in (tile0, wall0):
        if s is not None:
            draw_section(sh, VA, section(s, "x", 0.0, clip), "SOLID", 0, "#c9c2a5", fill="#efe9d2", mpl_hatch="",
                         lw=0.3)
    # 기계 상자 · 올림판 · 회전판(보라 점선)
    sh.rect(*VA((-m.outer_w / 2, zb)), *VA((0, fz)), "MECH")
    yl0, yl1 = -m.wall_center_dist - m.lift_w / 2, -m.wall_center_dist + m.lift_w / 2
    sh.rect(*VA((yl0, fz - m.lift_depth)), *VA((yl1, fz)), "MECH", lw=0.25)
    tt0 = zb + m.turntable_bottom_above_box_bottom
    tt1 = fz - m.turntable_top_below_felt
    sh.rect(*VA((-m.turntable_r, tt0)), *VA((0, tt1)), "MECH", lw=0.2)
    sh.text(VA((-m.outer_w / 2 + 12, zb + 30)), f"기계부(Aotomo 단품 — 답 {m.outer_w:.0f}×{m.outer_d:.0f}×{m.height:.0f}, 확인 필요)", 2.2, color=LAYERS["MECH"][0], bold=True)
    sh.text(VA((-m.outer_w / 2 + 12, zb + 5)), "회전판 · 올림판 자리(점선)는 짐작 — 외형도 받은 뒤 고침", 1.7, color=LAYERS["MECH"][0])
    # 중심선
    sh.line([VA((0, -30)), VA((0, 870))], "CENTER")
    sh.text(VA((4, 845)), "탁자 중심(대칭)", 1.8, color=LAYERS["CENTER"][0])
    # 바닥선
    sh.line([VA((-560, 0)), VA((40, 0))], "THIN")
    # 위쪽 가로 치수
    src_in = ["mech.outer_w", "rim.lip_overhang"]
    hA = L["A"][1]
    hdim(sh, VA, (-hA, L["A"][0]), (-inner, L["A"][0]), 805, "윗띠 폭", ["shell.top_band_w"], prm)
    hdim(sh, VA, (-oh, L["D"][0]), (-inner, L["A"][0]), 840, "테두리 폭(안쪽 벽 ~ 바깥 끝)",
         ["rim.outer_w"] + src_in, prm, store=False)
    hdim(sh, VA, (-inner, fz), (0, fz), 875, "탁자 중심 ~ 안쪽 벽", src_in, prm)
    hdim(sh, VA, (-oh, L["D"][0]), (0, fz), 910, "바깥 반폭", ["rim.outer_w"], prm)
    # 왼쪽 세로 치수
    vdim(sh, VA, (-oh, L["E"][0]), (-oh, L["D"][0]), -oh - 30, "치마 높이", ["shell.skirt_h"], prm)
    vdim(sh, VA, (-oh, L["D"][0]), (-L["C"][1], L["C"][0]), -oh - 30, "화면 면 높이", ["shell.face_h"], prm)
    dc = G["disp_center"]
    vdim(sh, VA, (-prm.base.ped_plate_w / 2, 0), (dc[1], dc[2]), -oh - 70, "화면 중심 높이(바닥에서)",
         ["mech.felt_z", "rim.h_above_felt", "shell.face_top_drop", "shell.face_h", "display.flush_pos"], prm,
         label="화면 중심 ")
    # 화면 기울기
    D = VA((-oh, L["D"][0]))
    sh.line([D, D + np.array([0, 22])], "DIM", color=ST_COL[ESTIMATE])
    tilt_v = G["face_tilt_from_vertical"]
    angle_mark(sh, D, 17.0, 90.0 - tilt_v, 90.0, "", pstat(prm, "shell.face_tilt"))
    st_t = pstat(prm, "shell.face_tilt")
    sh.text((LX, VA.y(737)), f"화면 면 기울기 ≒{90 - tilt_v:.0f}°(수평 기준)", 1.9, color=ST_COL[st_t])
    sh.text((LX, VA.y(723)), f"= 수직에서 ≒{tilt_v:.0f}° 눕힘 →", 1.9, color=ST_COL[st_t])
    reg(sh, "화면 면 기울기(수평 기준)", f"{90 - tilt_v:.0f}°", st_t, ("shell.face_tilt",))
    # 지시선
    st_d = pstat(prm, *disp_src(prm))
    leader(sh, VA((dc[1] + 2, dc[2] + 30)), (LX, VA.y(772)), "",
           lines=[f"화면 {prm.display.size_inch:g}인치(16:10) 매립",
                  f"바깥 {ST_MARK[st_d]}{G['disp_wh'][0]:.0f}×{G['disp_wh'][1]:.0f}×{prm.display.thickness:g}, 틀 ≒{prm.display.flush_trim:.0f}"],
           h=1.8)
    reg(sh, "화면 바깥 크기(가로 × 세로)", f"{G['disp_wh'][0]:.0f}×{G['disp_wh'][1]:.0f}", st_d, disp_src(prm))
    leader(sh, VA((-L["E"][1] + prm.shell.wall_t / 2, (L["E"][0] + L["F"][0]) / 2)), (LX, VA.y(L["E"][0] - 40)),
           f"껍데기 두께 ≒{prm.shell.wall_t:.0f}", h=1.8, status=ESTIMATE)
    reg(sh, "껍데기 벽 두께", fmtv(prm.shell.wall_t), ESTIMATE, ("shell.wall_t",))
    leader(sh, VA((-L["F"][1] + 30, L["F"][0] + 2)), (LX, VA.y(L["F"][0] - 25)), "",
           lines=["껍데기 바닥판", f"(바닥 깎음 ≒{prm.shell.bottom_step_in:.0f})"], h=1.8)
    leader(sh, VA((-L["D"][1] + 1, L["D"][0])), (LX, VA.y(L["D"][0] - 22)), "조각 나눔(위 · 아래)",
           h=1.8, dot=True)
    leader(sh, VA((-prm.base.ped_column_w / 2 + 1, 350)), (LX, VA.y(260)), "",
           lines=["받침대 기둥(강판 추정)", "가운데는 점검 구멍 자리"],
           h=1.8)
    pc = [s for n, s in B["comps"] if n == "12V 어댑터"]
    if pc:
        bbp = pc[0].bounding_box()
        leader(sh, VA((bbp.center().Y, bbp.center().Z)), (LX, VA.y(110)), "12V 어댑터(선반 위)",
               h=1.8, dot=True)
    bbd = bd0.bounding_box()
    leader(sh, VA((bbd.center().Y, bbd.center().Z)), (LX, VA.y(690)), "화면 보드(랜으로 그림을 받음)", h=1.8, dot=True)
    leader(sh, VA((HN["seat0"]["y_tr"], HN["seat0"]["z_dc"])), (LX, VA.y(657)), "이음선(랜 · 12V)", h=1.8, dot=True)
    if tile0 is not None:
        tb = tile0.bounding_box()
        leader(sh, VA((tb.center().Y, tb.min.Z + 8)), (VA.x(-330), VA.y(712)), "손패", h=1.8, dot=True)
    if wall0 is not None:
        wb = wall0.bounding_box()
        leader(sh, VA((wb.center().Y, wb.min.Z + 8)), (VA.x(-150), VA.y(712)), "패산 2단", h=1.8, dot=True)
    leader(sh, VA((-inner - prm.shell.inner_wall_t / 2, fz + 25)), (LX, VA.y(805)),
           f"안쪽 벽 두께 ≒{prm.shell.inner_wall_t:.0f}", h=1.8, status=ESTIMATE)
    reg(sh, "안쪽 벽 두께", fmtv(prm.shell.inner_wall_t), ESTIMATE, ("shell.inner_wall_t",))
    # 높이 표시(중심선 오른쪽)
    lv = [(G["rim_top"], "테두리 윗면", "높이: 테두리 윗면", ["mech.felt_z", "rim.h_above_felt"], 0.0),
          (L["C"][0], "화면 면 위끝", "높이: 화면 면 위끝", ["mech.felt_z", "rim.h_above_felt", "shell.face_top_drop"], 0.0),
          (fz, "펠트 윗면", "높이: 펠트 윗면", ["mech.felt_z"], 0.0),
          (L["D"][0], "화면 면 아래끝 · 조각 나눔", "높이: 화면 면 아래끝(조각 나눔)",
           ["mech.felt_z", "rim.h_above_felt", "shell.face_top_drop", "shell.face_h"], 0.0),
          (L["E"][0], "치마 아래끝", "높이: 치마 아래끝",
           ["mech.felt_z", "rim.h_above_felt", "shell.face_top_drop", "shell.face_h", "shell.skirt_h"], 0.0),
          (zb, "기계 상자 밑면 = 받침대 윗면", "높이: 받침대 윗면 = 기계 상자 밑면", ["mech.felt_z", "mech.height"], 0.0),
          (L["F"][0], "껍데기 바닥판 밑면", "높이: 껍데기 바닥판 밑면",
           ["mech.felt_z", "mech.height", "shell.floor_gap", "shell.wall_t"], 0.0)]
    prev_y, prev_dx = None, 0.0
    for z, lab, key, src, dx in lv:
        y = VA.y(z)
        below = z == L["F"][0]
        if not below and prev_y is not None and prev_y - y < 3.5 and prev_dx == 0.0:
            dx = 32.0          # 바로 위 표시와 너무 가까우면 글을 오른쪽으로 비켜 씀
        level(sh, VA, z, 1.0, lab, key, src, prm, dx=dx, below=below)
        prev_y, prev_dx = y, dx
    sh.text((VA.x(-300), 252), "단면 A-A  (x = 0, 자리 0 변 가운데 — 동쪽에서 봄)  1:5", 3.0, ha="center", bold=True)
    sh.text((VA.x(-300), 247), "자른 면만 그림(너머 보이는 선 생략) · 이 단면엔 손패 카메라 없음 → 상세 B · 아치 1장 · 받침대 4장 · 단면 위치 3장", 1.8,
            ha="center", color="#333333")

    # -------------------------------------------------- 상세 B (x = 카메라), 모형 (Y, Z)
    pose = cam_mod.camera_poses_seat0(prm)[0]
    xb = float(pose.lens[0])
    VB = View(275, 160, 2.0, -400.0, 700.0)
    clipB = (-420.0, -140.0, 690.0, 822.0)
    for _, s in B["rim"]:
        draw_section(sh, VB, section(s, "x", xb, clipB), "ANSI31", 0.0, "#666666", fill=SHELL_FILL, mpl_hatch="////")
    cam0 = [s for n, s in B["cams"] if n == pose.world(0).name]
    for s in cam0:
        draw_section(sh, VB, section(s, "x", xb, clipB), "SOLID", 0, "#c0392b", fill="#e8a39b", mpl_hatch="", lw=0.3)
    tB = _tile_at(B["hands"], 0, xb)
    wB = _tile_at(B["walls"], 0, xb, prefix="패산0_")
    for s in (tB, wB):
        if s is not None:
            draw_section(sh, VB, section(s, "x", xb, clipB), "SOLID", 0, "#c9c2a5", fill="#efe9d2", mpl_hatch="",
                         lw=0.3)
    # 펠트 · 기계 상자 윗면 · 올림판(점선)
    sh.line([VB((-m.outer_w / 2, fz)), VB((-140, fz))], "MECH")
    sh.line([VB((-m.outer_w / 2, fz)), VB((-m.outer_w / 2, 690))], "MECH")
    sh.line([VB((yl0, 690)), VB((yl0, fz))], "MECH", lw=0.25)
    sh.line([VB((yl1, 690)), VB((yl1, fz))], "MECH", lw=0.25)
    sh.text(VB((yl0 + 2, 701)), "올림판 구멍(실측)", 1.6, color=LAYERS["MECH"][0])
    sh.text(VB((-290, 693)), "기계 상자 윗면 = 펠트(실측 필요)", 1.8, color=LAYERS["MECH"][0])
    # 시야(세로 화각) 선
    lens = np.array([pose.lens[1], pose.lens[2]])
    hv = math.radians(c.vfov / 2)
    tilt = math.radians(c.wall_tilt)
    for sgn in (1, -1):
        a = -tilt + sgn * hv
        dvec = np.array([math.cos(a), math.sin(a)])
        if dvec[1] < 0:
            k = (fz - lens[1]) / dvec[1]
        else:
            k = (815 - lens[1]) / dvec[1]
        sh.line([VB(lens), VB(lens + dvec * k)], "FOV")
    sh.line([VB(lens), VB(lens + np.array([150.0, 0.0]))], "CENTER")
    angle_mark(sh, VB(lens), 18.0, 0.0, math.degrees(hv), "", pstat(prm, "camera.vfov"))
    sh.text(VB(lens) + np.array([22.0, 9.0]), f"세로 화각 ≒{c.vfov:.0f}°(위아래 각 {c.vfov / 2:.0f}°)", 1.8,
            color=ST_COL[ESTIMATE])
    reg(sh, "손패 카메라 세로 화각", f"{c.vfov:.0f}°", pstat(prm, "camera.vfov"), ("camera.vfov",))
    sh.text(VB(lens) + np.array([12.0, -1.0]), f"광축 수평(숙임 ≒{c.wall_tilt:.0f}°)", 1.6, va="top",
            color=ST_COL[ESTIMATE])
    reg(sh, "손패 카메라 숙임", f"{c.wall_tilt:.0f}°", pstat(prm, "camera.wall_tilt"), ("camera.wall_tilt",))
    # 치수
    vdim(sh, VB, (-inner, fz), (lens[0], lens[1]), -318, "손패 카메라 렌즈 중심 높이(펠트 위)",
         ["camera.mount_h_above_felt"], prm, tshift=0.0)
    vdim(sh, VB, (-m.outer_w / 2, fz), (-hA, G["rim_top"]), -410, "테두리 윗면 높이(펠트 위)", ["rim.h_above_felt"], prm)
    if tB is not None:
        tb = tB.bounding_box()
        vdim(sh, VB, (tb.max.Y, tb.min.Z), (tb.max.Y, tb.max.Z), tb.max.Y + 7, "패 높이", ["tiles.h"], prm)
        hand_front = tb.min.Y
    else:
        hand_front = -(t.hand_row_center_dist + t.t / 2)
    wall_front = -(m.wall_center_dist + t.h / 2)
    hdim(sh, VB, (-inner, G["rim_top"]), (hand_front, fz + t.h), 797, "안쪽 벽 ~ 손패 앞면",
         ["tiles.hand_row_center_dist", "mech.outer_w", "rim.lip_overhang"], prm)
    hdim(sh, VB, (-inner, G["rim_top"]), (wall_front, fz + 2 * t.t), 812, "안쪽 벽 ~ 패산(올림판) 가장자리",
         ["mech.wall_center_dist", "mech.outer_w", "rim.lip_overhang"], prm)
    # 지시선
    leader(sh, VB((lens[0] - c.lens_len - c.board_t / 2, lens[1] - 12)), (VB.x(-400) + 28, VB.y(714)), "",
           lines=["손패 카메라(벽 안 매립)", f"보드 ≒{c.board_w:.0f}×{c.board_w:.0f} · 렌즈 Ø{c.lens_d:.0f}"], h=1.8,
           color=LAYERS["CAM"][0])
    leader(sh, VB((-inner - 1.0, lens[1] + c.lens_d / 2 + 2)), (VB.x(-306), VB.y(724)), "시야 창", h=1.7, dot=True)
    reg(sh, "렌즈 끝 들어감(벽면에서)", fmtv(c.lens_recess), pstat(prm, "camera.lens_recess"), ("camera.lens_recess",))
    sh.text((VB.x(-275), 226), f"상세 B — B-B 단면 (x = {xb:.0f}, 자리 0 왼쪽 손패 카메라 자리)  1:2", 3.0, ha="center",
            bold=True)
    # 카메라 설명
    y = sh.mtext((250, 150), [
        "손패 카메라 8대 — 네 변 안쪽 벽에 변마다 2대, 변 가운데에서 ±" + f"{c.two_offset:.0f}(≒) — 3장 배치도.",
        f"화각 ≒{c.hfov:.0f}°×{c.vfov:.0f}°, {c.h_px}×{c.v_px}화소(추정, 모듈 데이터시트로 바꿀 것).",
        "점검 결과(report.txt [2]): 네 자리 모두 손패 14/14 온전, 최악 시선각 "
        f"{G['cov_worst']:.1f}°, 최소 {G['cov_minpx']:.0f}화소/패.",
        f"렌즈 앞 안쪽 벽에 화각 모양 시야 창(길이 ≒{c.window_len:.0f}), 렌즈 끝은 벽면에서 ≒{c.lens_recess:.0f} 들어감.",
        "벽 ~ 손패 · 벽 ~ 올림판 은 12-21 사진 원근 추정(범위 80~110) — 실측으로 고칠 것.",
    ], h=1.85)
    return sh


def _tile_at(named, seat, x, prefix=None):
    pre = prefix or f"손패{seat}_"
    for n, s in named:
        if not n.startswith(pre):
            continue
        bb = s.bounding_box()
        if bb.min.X - 1e-6 <= x <= bb.max.X + 1e-6 and bb.max.Y < 0:
            return s
    return None


# ================================================================ 장 3 — 배치도
def sheet3(prm: Params, B: dict, G: dict) -> Sheet:
    sh = Sheet(3, "배치도(위에서)", "1:5 (작은 그림 1:20)", projection="제3각법")
    S = 5.0
    V = View(135, 166, S)
    m, r, t, c, e = prm.mech, prm.rim, prm.tiles, prm.camera, prm.elec
    L = G["L"]
    inner = G["inner"]
    oh = G["outer_half"]
    # 껍데기 외곽(가장 넓은 곳 D) · 윗띠 바깥(A) · 안쪽 벽
    sh.line(V.pts(shell_mod.octagon(L["D"][1], L["D"][2])), "OUTLINE", closed=True)
    sh.line(V.pts(shell_mod.octagon(L["A"][1], L["A"][2])), "THIN", closed=True)
    sh.line(V.pts(shell_mod.octagon(L["C"][1], L["C"][2])), "THIN", closed=True, lw=0.15)
    sh.rect(*V((-inner, -inner)), *V((inner, inner)), "OUTLINE")
    # 손패 · 패산 · 올림판 · 조작부
    for n, s in B["hands"]:
        bb = s.bounding_box()
        sh.rect(*V((bb.min.X, bb.min.Y)), *V((bb.max.X, bb.max.Y)), "TILE", lw=0.15)
    for n, s in B["walls"]:
        bb = s.bounding_box()
        sh.rect(*V((bb.min.X, bb.min.Y)), *V((bb.max.X, bb.max.Y)), "TILE", lw=0.12, color="#a8b88a")
    for k in range(4):
        M = te.seat_matrix(k)[:2, :2]
        q = [(-m.lift_len / 2, -m.wall_center_dist - m.lift_w / 2), (m.lift_len / 2, -m.wall_center_dist - m.lift_w / 2),
             (m.lift_len / 2, -m.wall_center_dist + m.lift_w / 2), (-m.lift_len / 2, -m.wall_center_dist + m.lift_w / 2)]
        sh.line(V.pts([M @ np.array(p) for p in q]), "MECH", closed=True, lw=0.2)
    sh.circle(V((0, 0)), m.console_r / S, "MECH", lw=0.2)
    # 받침대 기둥(아래, 숨음) · 윗판 구멍
    hw = prm.base.ped_column_w / 2
    sh.line(V.pts(shell_mod.octagon(hw, prm.base.ped_column_chamfer)), "HIDDEN", closed=True)
    # 화면 4대
    d0 = shell_mod.flush_display_seat0(prm)
    W, H = prm.display.outer_wh
    tw, th = W + 2 * prm.display.flush_trim, H + 2 * prm.display.flush_trim
    cf, rt, up = d0["center"], d0["right"], d0["up"]
    quad0 = [cf + rt * a * tw / 2 + up * b * th / 2 for a, b in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
    for k in range(4):
        M = te.seat_matrix(k)
        qd = [(M @ q)[:2] for q in quad0]
        sh.hatch([V.pts(qd)], color="#202020", pattern="SOLID", fill="#3a3f4a", mpl_hatch="")
        sh.line(V.pts(qd), "DISP", closed=True)
    # 손패 카메라 8대 + 가로 화각 쐐기
    R = 140.0
    half = math.radians(c.hfov / 2)
    for k, ps in cam_mod.all_poses(prm):
        p = ps.lens[:2]
        f = _u(ps.fwd[:2])
        rgt = np.array([f[1], -f[0]])
        a0 = math.atan2(f[1], f[0])
        arc = [p + R * np.array([math.cos(a0 + s), math.sin(a0 + s)]) for s in np.linspace(-half, half, 30)]
        wedge = [p] + arc
        sh.hatch([V.pts(wedge)], color="#1f5fbf", pattern="SOLID", fill="#1f5fbf", alpha=0.07, mpl_hatch="")
        sh.line(V.pts(wedge), "FOV", closed=True)
        bw = c.board_w
        body = [p + rgt * a * bw / 2 - f * b for a, b in ((-1, 0), (1, 0), (1, c.lens_len + c.board_t),
                                                         (-1, c.lens_len + c.board_t))]
        sh.hatch([V.pts(body)], color="#c0392b", pattern="SOLID", fill="#c0392b", mpl_hatch="")
        sh.line(V.pts(body), "CAM", closed=True)
    # 위 카메라 아치(받침 · 관 · 머리)
    ag = G["arch_geo"]
    o = prm.overhead
    u2 = _u(ag["u"][:2])
    nrm = np.array([-u2[1], u2[0]])
    bc = ag["base_c"][:2]
    sh.circle(V(bc), o.base_d / 2 / S, "OVERHEAD", lw=0.35)
    tip = u2 * (o.head_w / 2)
    for sg in (1, -1):
        sh.line([V(bc + nrm * sg * o.tube_d / 2), V(tip + nrm * sg * o.tube_d / 2)], "OVERHEAD", lw=0.3)
    hd = [u2 * a * o.head_w / 2 + nrm * b * o.head_d / 2 for a, b in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
    sh.line(V.pts(hd), "OVERHEAD", closed=True, lw=0.35)
    sh.circle(V((0, 0)), o.lens_d / 2 / S, "OVERHEAD", lw=0.35)
    # 틀 안 부품 · 선(harness.py 의 실제 자리)
    HN = B["harness"]
    fills = {"랜 허브": ("#1f5fd0", "#a9c6f2"), "화면 보드": ("#2e8b57", "#a9d6bb"), "분배판": ("#c98a00", "#f3d9a4")}
    for nm, s in HN["seat0"]["bodies"].items():
        bb = s.bounding_box()
        q0 = [(bb.min.X, bb.min.Y), (bb.max.X, bb.min.Y), (bb.max.X, bb.max.Y), (bb.min.X, bb.max.Y)]
        for k in range(4):
            q = [te.seat_matrix(k)[:2, :2] @ np.array(w) for w in q0]
            sh.hatch([V.pts(q)], color=fills[nm][0], pattern="SOLID", fill=fills[nm][1], alpha=0.85, mpl_hatch="")
            sh.line(V.pts(q), "THIN", closed=True, color=fills[nm][0], lw=0.25)
    lay = {har_mod.LAN: "LAN", har_mod.DC12: "DC12", har_mod.DC5: "DC5"}
    for w in HN["paths"]:
        if w["group"] == "틀 밖":
            continue
        shift = np.zeros(2)
        if w["group"] == "이음선" and w["kind"] == har_mod.DC12:      # 위에서 보면 랜선 바로 밑이라 안쪽으로 조금 비켜 그림
            shift = None
        pts = [np.asarray(q)[:2] for q in w["pts"]]
        if shift is None:
            pts = [q * (1 - 8.0 / max(np.linalg.norm(q), 1.0)) for q in pts]
        sh.line(V.pts(pts), lay[w["kind"]], lw=0.18 if w["group"] == "짧은 선" else None)
    xo = [w["pts"][0][0] for w in HN["paths"] if w.get("flat")]
    ex = V((sum(xo) / 2, -(prm.mech.outer_d / 2)))
    sh.circle(ex, 2.6, "CUT", lw=0.4)
    fhole = base_mod.flange_half(prm) + prm.shell.floor_hole_clear
    sh.rect(*V((-fhole, -fhole)), *V((fhole, fhole)), "CABLE", lw=0.2)
    # 자리 번호 · 플레이어
    names = ["남", "동", "북", "서"]
    for k in range(4):
        M = te.seat_matrix(k)[:2, :2]
        pc = M @ np.array([0.0, -(oh + (62 if k % 2 == 0 else 52))])
        sh.circle(V(pc), 4.2, "THIN", lw=0.35)
        sh.text(V(pc), str(k), 4.0, ha="center", va="center", bold=True)
        if k % 2 == 0:
            sh.text(V(pc) + np.array([6.0, 0]), f"자리 {k} ({names[k]}) 플레이어", 2.3, va="center")
        else:
            sh.text(V(pc) + np.array([0, -5.5]), f"자리 {k} ({names[k]})", 2.2, ha="center", va="top")
            sh.text(V(pc) + np.array([0, -9.0]), "플레이어", 2.2, ha="center", va="top")
    # 단면 자리 표시(A-A x=0, B-B x=카메라)
    xb = float(cam_mod.camera_poses_seat0(prm)[0].lens[0])
    for xx, letter in ((0.0, "A"), (xb, "B")):
        y0, y1 = -oh - 18, -m.wall_center_dist + t.h / 2 + 22
        for yy in (y0, y1):
            p = V((xx, yy))
            sh.line([p, p + np.array([0, 3.5 if yy == y0 else -3.5])], "CUT")
            arrow(sh, p + np.array([-5.0, 0.0]), np.array([-1.0, 0.0]), "#000000", L=1.8, W=0.5)
            sh.line([p, p + np.array([-4.0, 0.0])], "CUT", lw=0.5)
            sh.text(p + np.array([-6.5, 0.0]), letter, 2.8, ha="right", va="center", bold=True)
    # 치수
    pses = cam_mod.camera_poses_seat0(prm)
    xL, xR = float(pses[0].lens[0]), float(pses[1].lens[0])
    yc = float(pses[0].lens[1])
    hdim(sh, V, (xL, yc), (0, yc), -inner + 52, "손패 카메라 간격(변 가운데에서 ±)", ["camera.two_offset"], prm,
         store=True)
    hdim(sh, V, (0, yc), (xR, yc), -inner + 52, "손패 카메라 간격(변 가운데에서 ±)", ["camera.two_offset"], prm,
         store=False)
    adim(sh, V, (bc[0], bc[1]), (0.0, 0.0), -6.0, "아치 수평 거리(받침 중심 ~ 위 카메라 중심)",
         ["mech.outer_w", "rim.lip_overhang", "overhead.base_d", "overhead.corner"], prm, tshift=-6.0)
    # 화면 가로 길이(자리 2, 위쪽 변)
    M2 = te.seat_matrix(2)
    qd2 = [(M2 @ q)[:2] for q in quad0]
    xs = sorted(q[0] for q in qd2)
    hdim(sh, V, (xs[0], oh), (xs[-1], oh), oh + 3 * S, "화면 틀 바깥 가로",
         [*disp_src(prm), "display.flush_trim"], prm)
    # 그림 제목
    sh.text((V.x(0), 281), "배치도 — 카메라 · 화면 · 틀 안 허브와 선(위에서 봄)  1:5", 3.0, ha="center", bold=True)

    # ---- 오른쪽: 기호 설명
    x0, y = 253, 197
    sh.text((x0, y + 4), "기호", 2.6, bold=True)
    items = [
        ("cam", f"손패 카메라 8대 — 안쪽 벽 매립, 변마다 2대(변 가운데 ±{c.two_offset:.0f} ≒), 렌즈 펠트 위 ≒{c.mount_h_above_felt:.0f}"),
        ("fov", f"손패 카메라 가로 화각 ≒{c.hfov:.0f}°(그림 길이 {R:.0f}은 표시용)"),
        ("disp", f"화면 {prm.display.size_inch:g}인치 16:10 매립 4대 — 변 가운데(옮김 {prm.display.flush_offset:.0f}), 바깥 "
                 f"{ST_MARK[pstat(prm, *disp_src(prm))]}{W:.0f}×{H:.0f}×{prm.display.thickness:g}"),
        ("ovh", f"위 카메라 아치 — 모서리 {o.corner} 받침 Ø{o.base_d:.0f} → 관 Ø{o.tube_d:.0f} → 가운데 머리, 렌즈 펠트 위 ≒{o.cam_h_above_felt:.0f}"),
        ("inrim", f"변마다 하나씩: 랜 허브 {e.hub[0]:.0f}×{e.hub[1]:.0f}×{e.hub[2]:.0f}(파랑) · 화면 보드(초록) · 분배판(노랑)"),
        ("wires", "선: 파랑 = 랜, 빨강 = 12V, 노랑 = 5V. 변 0 → 1 → 2 → 3 을 랜 1 + 12V 1 로 이음"),
        ("exit", "틀 밖으로 나가는 두 가닥(랜 1 + 12V 1)이 내려가는 곳 → 바닥판 구멍(주황 네모) → 받침대"),
        ("hid", f"받침대 기둥 □{prm.base.ped_column_w:.0f}(아래, 숨은선)"),
        ("mech", "올림판 · 가운데 조작부(기계부 — 자리는 짐작, 외형도 받은 뒤 고침)"),
        ("tile", "손패 14장 · 패산 17더미 2단(28 패)"),
    ]
    for kind, txt in items:
        y -= 6.0
        sx = x0 + 1
        if kind == "cam":
            sh.hatch([[(sx, y - 1.0), (sx + 5, y - 1.0), (sx + 5, y + 1.0), (sx, y + 1.0)]], color="#c0392b",
                     pattern="SOLID", fill="#c0392b", mpl_hatch="")
        elif kind == "fov":
            sh.line([(sx, y - 1.5), (sx + 6, y), (sx, y + 1.5)], "FOV")
        elif kind == "disp":
            sh.hatch([[(sx, y - 1.2), (sx + 6, y - 1.2), (sx + 6, y + 1.2), (sx, y + 1.2)]], color="#202020",
                     pattern="SOLID", fill="#3a3f4a", mpl_hatch="")
        elif kind == "ovh":
            sh.line([(sx, y), (sx + 6, y)], "OVERHEAD")
        elif kind == "inrim":
            for i, (c0_, c1_) in enumerate(fills.values()):
                sh.hatch([[(sx + 2.1 * i, y - 1.1), (sx + 2.1 * i + 1.8, y - 1.1), (sx + 2.1 * i + 1.8, y + 1.1),
                           (sx + 2.1 * i, y + 1.1)]], color=c0_, pattern="SOLID", fill=c1_, mpl_hatch="")
        elif kind == "wires":
            for i, ly in enumerate(("LAN", "DC12", "DC5")):
                sh.line([(sx, y + 1.2 - 1.2 * i), (sx + 6, y + 1.2 - 1.2 * i)], ly)
        elif kind == "exit":
            sh.circle((sx + 3, y), 1.6, "CUT", lw=0.4)
        elif kind == "hid":
            sh.line([(sx, y), (sx + 6, y)], "HIDDEN")
        elif kind == "mech":
            sh.line([(sx, y), (sx + 6, y)], "MECH")
        else:
            sh.rect(sx, y - 1.0, sx + 6, y + 1.0, "TILE")
        sh.text((x0 + 9, y), txt, 1.8, va="center")
    y -= 7
    oc = G["oc"]
    sh.mtext((x0, y), [
        "단면 A-A · B-B 자리(화살표 = 보는 방향) → 2장.",
        f"위 카메라: 펠트 + 안쪽 벽 윗모서리(±{inner:.0f}) 덮음 — 필요 화각 정사각 {oc['need_square_fov']:.1f}°,",
        f"  지금 화각이면 렌즈 높이(펠트 위) {oc['need_lens_h']:.0f} 이상이면 됨(report.txt [5]).",
    ], h=1.8)
    # ---- 작은 그림: 위 카메라 영상 범위 1:20
    VI = View(330, 238, 20.0)
    fx, fy = oc["foot"]
    sh.line(VI.pts(shell_mod.octagon(L["D"][1], L["D"][2])), "OUTLINE", closed=True, lw=0.3)
    sh.rect(*VI((-inner, -inner)), *VI((inner, inner)), "THIN")
    sh.rect(*VI((-fx, -fy)), *VI((fx, fy)), "OVERHEAD")
    sh.hatch([VI.pts([(-fx, -fy), (fx, -fy), (fx, fy), (-fx, fy)])], color="#2e8b57", pattern="SOLID",
             fill="#2e8b57", alpha=0.06, mpl_hatch="")
    st_o = pstat(prm, "overhead.hfov", "overhead.vfov", "overhead.cam_h_above_felt")
    hdim(sh, VI, (-fx, fy), (fx, fy), fy + 6 * 20, "위 카메라 영상 가로 범위(펠트 높이)",
         ["overhead.hfov", "overhead.cam_h_above_felt"], prm, value=2 * fx)
    vdim(sh, VI, (fx, -fy), (fx, fy), fx + 6 * 20, "위 카메라 영상 세로 범위(펠트 높이)",
         ["overhead.vfov", "overhead.cam_h_above_felt"], prm, value=2 * fy)
    sh.text((VI.x(0), VI.y(fy) + 12.5), "작은 그림: 위 카메라 영상 범위(펠트 높이, 핀홀 "
            f"≒{o.hfov:g}°×{o.vfov:g}°)  1:20", 2.2, ha="center", bold=True)
    sh.text((VI.x(0), VI.y(-max(fy, L["D"][1])) - 2.0), f"영상 가운데 {oc['mm_per_px']:.2f} mm/화소(4K 추정) · 탁자 외곽 · 펠트 함께 그림",
            1.7, ha="center", va="top", color=ST_COL[st_o])
    return sh


# ================================================================ 장 4 — 받침대 · 전장도
def sheet4(prm: Params, B: dict, G: dict) -> Sheet:
    sh = Sheet(4, "받침대 · 전장도", "1:5", projection="제3각법")
    S = 5.0
    b, e, m = prm.base, prm.elec, prm.mech
    VF = View(110, 160, S)       # 정면도 (X, Z)
    VR = View(300, 160, S)       # 우측면도 (Y, Z)
    VP = View(100, 80, S)        # 평면 단면 C-C (X, Y)
    parts = [s for _, s in B["base_info"]["parts"]]
    comps = [s for _, s in B["comps"]]
    shapes = parts + [B["ebox"]] + comps
    for V, key in ((VF, "front"), (VR, "right")):
        vis, hid = hlr(shapes, key)
        draw_lines(sh, V, hid, "HIDDEN")
        draw_lines(sh, V, vis, "OUTLINE", lw=0.35)
    zz = B["base_info"]["z"]
    zb = te.box_bottom_z(prm)
    Lf = G["L"]["F"]
    for V in (VF, VR):
        sh.line([V((-330, zb)), V((330, zb))], "MECH")
        sh.line([V((-330, Lf[0])), V((330, Lf[0]))], "PHANTOM")
        sh.line([V((0, -20)), V((0, zb + 30))], "CENTER")
        sh.line([V((-330, 0)), V((330, 0))], "THIN", lw=0.25)
    sh.text((22, VF.y(zb) + 3.4), "보라 = 기계 상자 밑면", 1.6, color=LAYERS["MECH"][0])
    sh.text((22, VF.y(zb) + 1.0), "(실측 필요)", 1.6, color=LAYERS["MECH"][0])
    sh.text((22, VF.y(Lf[0]) - 1.0), "가상선 = 껍데기 바닥판", 1.6, va="top", color="#555555")
    # 정면도 치수
    fh = b.bolt_pattern / 2 + b.ped_flange_margin
    hp = b.bolt_pattern / 2
    hdim(sh, VF, (-hp, zz["top"]), (hp, zz["top"]), zz["top"] + 5 * S, "윗판 볼트 간격(기계 상자 밑면 체결)",
         ["base.bolt_pattern"], prm)
    hdim(sh, VF, (-fh, zz["top"]), (fh, zz["top"]), zz["top"] + 11 * S, "받침대 윗판 바깥(가로 = 세로)",
         ["base.bolt_pattern", "base.ped_flange_margin"], prm)
    cw = b.ped_column_w
    hdim(sh, VF, (-cw / 2, 380), (cw / 2, 380), 380, "받침대 기둥 바깥(가로 = 세로)", ["base.ped_column_w"], prm)
    zo0 = zz["z0"] + b.ped_open_z
    zo1 = zo0 + b.ped_open_h
    hdim(sh, VF, (-b.ped_open_w / 2, 200), (b.ped_open_w / 2, 200), 200, "점검 구멍 가로", ["base.ped_open_w"], prm)
    vdim(sh, VF, (-b.ped_open_w / 2, zo0), (-b.ped_open_w / 2, zo1), -b.ped_open_w / 2 + 14, "점검 구멍 세로",
         ["base.ped_open_h"], prm)
    # 정면도 높이 표시(오른쪽)
    shelf_top = B["einfo"]["z0"] + b.ped_shelf_t
    lv = [(zz["top"], "받침대 윗면(= 기계 상자 밑면)", "높이: 받침대 윗면 = 기계 상자 밑면", ["mech.felt_z", "mech.height"], 0.0),
          (zo1, "점검 구멍 윗변", "높이: 점검 구멍 윗변", ["base.ped_foot_h", "base.ped_plate_t", "base.ped_open_z",
                                                     "base.ped_open_h"], 0.0),
          (shelf_top, "선반 윗면", "높이: 전자 부품 선반 윗면", ["base.ped_foot_h", "base.ped_plate_t", "base.ped_shelf_z",
                                                       "base.ped_shelf_t"], 0.0),
          (zo0, "점검 구멍 밑변", "높이: 점검 구멍 밑변", ["base.ped_foot_h", "base.ped_plate_t", "base.ped_open_z"], 0.0),
          (b.ped_foot_h, "발 높이(바닥판 밑면)", "높이: 발(바닥판 밑면)", ["base.ped_foot_h"], 0.0)]
    for z, lab, key, src, dx in lv:
        level(sh, VF, z, b.ped_plate_w / 2 + 4, lab, key, src, prm, dx=dx, h=1.7,
              below=z in (zo0, b.ped_foot_h))
    sh.text((VF.x(0), 274), "정면도 (자리 0 쪽에서, 숨은선 = 점선)", 2.8, ha="center", bold=True)
    sh.text((VR.x(0), 274), "우측면도 (자리 1 쪽에서)", 2.8, ha="center", bold=True)
    sh.text((VR.x(0), 269.5), "구멍 안 앞 = 미니 PC(+X), 점선 = 뒤쪽 콘센트(-X) · 양옆 어댑터 둘", 1.7,
            ha="center", color="#333333")
    for w in B["harness"]["paths"]:                 # 틀에서 내려오는 두 가닥
        if w["group"] == "틀 밖" or w.get("flat"):
            ly = "LAN" if w["kind"] == har_mod.LAN else "DC12"
            sh.line([VF((q[0], q[2])) for q in w["pts"] if q[2] <= zb + 25], ly)
            sh.line([VR((q[1], q[2])) for q in w["pts"] if q[2] <= zb + 25], ly)
    vdim(sh, VR, (b.ped_open_w / 2, zo0), (b.ped_open_w / 2, zo1), b.ped_plate_w / 2 + 30, "점검 구멍 세로",
         ["base.ped_open_h"], prm, store=False)

    # -------------------------------------------------- 평면 단면 C-C (z = 선반 위)
    zc = shelf_top + 20.0
    clip = (-330.0, 330.0, -330.0, 330.0)
    for s in parts:
        draw_section(sh, VP, section(s, "z", zc, clip), "ANSI31", 90.0, "#444444", mpl_hatch="\\\\\\\\")
    for n, s in B["comps"]:
        draw_section(sh, VP, section(s, "z", zc, clip), "SOLID", 0, "#f0c27a", fill="#f6dcae", mpl_hatch="", lw=0.3)
    # 아래에 보이는 것: 선반 · 바닥판, 숨은 발, 위(가상선) 윗판 · 볼트 · 선 구멍
    hin = b.ped_column_w / 2 - b.ped_column_t
    cin = b.ped_column_chamfer - (math.sqrt(2) - 1) * b.ped_column_t
    sh.line(VP.pts(shell_mod.octagon(hin - 2, cin + 2)), "THIN", closed=True, lw=0.2)
    sh.line(VP.pts(shell_mod.octagon(b.ped_plate_w / 2, b.ped_plate_chamfer)), "OUTLINE", closed=True, lw=0.35)
    fp = b.ped_plate_w / 2 - b.ped_foot_inset
    for sx in (-1, 1):
        for sy in (-1, 1):
            sh.circle(VP((sx * fp, sy * fp)), b.ped_foot_d / 2 / S, "HIDDEN")
            sh.circle(VP((sx * hp, sy * hp)), prm.fast.base_bolt_clear_d / 2 / S + 0.3, "PHANTOM")
            pc = VP((sx * hp, sy * hp))
            sh.line([pc - (1.6, 0), pc + (1.6, 0)], "CENTER")
            sh.line([pc - (0, 1.6), pc + (0, 1.6)], "CENTER")
    sh.rect(*VP((-fh, -fh)), *VP((fh, fh)), "PHANTOM")
    ring = shell_mod.octagon(hin - 20, cin + 10)
    sh.line(VP.pts(ring), "PHANTOM", closed=True)
    sh.line([VP((-330, 0)), VP((330, 0))], "CENTER")
    sh.line([VP((0, -330)), VP((0, 330))], "CENTER")
    # 부품 지시선
    lab = {"미니 PC": ["미니 PC"], "12V 어댑터": ["12V 어댑터"], "PC 어댑터": ["PC 어댑터"], "콘센트 · 스위치": ["콘센트"]}
    comp_bb = {n: next(sv for nn, sv in B["comps"] if nn == n).bounding_box() for n, _ in e.components()}
    for n, (w_, d_, h_) in e.components():        # 이름은 부품 칸 안에, 크기는 오른쪽 글에
        bb = comp_bb[n]
        k = next(kk for kk in lab if kk in n)
        c_ = VP((bb.center().X, bb.center().Y))
        ls = lab[k]
        for i, t_ in enumerate(ls):
            sh.text(c_ + (0, (len(ls) - 1) * 1.3 - i * 2.6), t_, 1.6, ha="center", va="center")
    ty = 136
    sh.text((168, ty), "선반 위 부품(가로 × 세로 × 높이)", 1.8, va="top", bold=True)
    for n, (w_, d_, h_) in e.components():
        ty -= 3.3
        side = dict(zip(lab, ("+X 면", "-Y 면", "+Y 면", "-X 면")))[n]
        sh.text((170, ty), f"· {n} {w_:.0f}×{d_:.0f}×{h_:.0f} — {side} 점검 구멍 쪽", 1.7, va="top")
    sh.mtext((170, ty - 3.3), ["  (12V 어댑터 GST160A12 는 사양서 값, 나머지는 추정 —", "   미니 PC 기종은 아직 안 정함)"], h=1.6, color="#444444")
    # 평면 치수
    vdim(sh, VP, (-fp, -fp), (-fp, fp), -b.ped_plate_w / 2 - 7 * S, "발 중심 간격(가로 = 세로)",
         ["base.ped_plate_w", "base.ped_foot_inset"], prm)
    vdim(sh, VP, (-b.ped_plate_w / 2, -b.ped_plate_w / 2), (-b.ped_plate_w / 2, b.ped_plate_w / 2),
         -b.ped_plate_w / 2 - 13 * S, "받침대 바닥판(가로 = 세로)", ["base.ped_plate_w"], prm, store=False)
    hdim(sh, VP, (-(hin - 20), -50), ((hin - 20), -50), -50, "윗판 가운데 구멍(팔각)",
         ["base.ped_column_w", "base.ped_column_t"], prm, label="윗판 구멍 ", tshift=0.0)
    hole = fh + prm.shell.floor_hole_clear
    reg(sh, "껍데기 바닥판 구멍(가로 = 세로)", fmtv(2 * hole), pstat(prm, "base.bolt_pattern", "base.ped_flange_margin",
                                                           "shell.floor_hole_clear"),
        ("base.bolt_pattern", "base.ped_flange_margin", "shell.floor_hole_clear"))
    reg(sh, "발 지름 · 높이", f"Ø{b.ped_foot_d:.0f} · {b.ped_foot_h:.0f}", pstat(prm, "base.ped_foot_d", "base.ped_foot_h"),
        ("base.ped_foot_d", "base.ped_foot_h"))
    reg(sh, "받침대 기둥 · 바닥판 · 윗판 두께", f"{b.ped_column_t:.0f} · {b.ped_plate_t:.0f} · {b.ped_flange_t:.0f}",
        pstat(prm, "base.ped_column_t", "base.ped_plate_t", "base.ped_flange_t"),
        ("base.ped_column_t", "base.ped_plate_t", "base.ped_flange_t"))
    sh.text((VP.x(0), 146), f"평면 단면 C-C (z = {zc:.0f}, 선반 위 — 위에서 봄)", 2.8, ha="center", bold=True)
    # 설명 글
    eg = B["harness"]["exit_gap"]                    # 두 가닥이 지나는 틈
    sh.mtext((168, 109), [
        "기호: 가상선(2점 쇄선) = 위쪽 윗판 □" + f"{2 * fh:.0f} · 볼트 {prm.fast.base_bolt} 4개",
        f"  (볼트 간격 {b.bolt_pattern:.0f} 은 실측 필요), 숨은선 = 발 Ø{b.ped_foot_d:.0f}.",
        "선 길: 틀에서 나오는 랜 1(파랑) · 12V 1(빨강)만 지나감.",
        f"  납작한 선이 기계부 옆 {eg['기계부 옆']:.0f} · 밑 {eg['기계부 밑']:.0f} · 윗판 둘레 {eg['받침대 윗판 둘레']:.0f} 틈으로",
        "  내려와 점검 구멍으로. 플러그는 못 지나감(선 먼저 깖).",
        "환기: 지금 모델은 네 면 점검 구멍이 열린 채(덮개 없음).",
        "  덮개 · 환기 구멍 · 팬은 DFM 단계에서 정함.",
        f"두께(≒): 기둥 {b.ped_column_t:.0f} · 바닥판 {b.ped_plate_t:.0f} · 윗판 {b.ped_flange_t:.0f} · 선반 {b.ped_shelf_t:.0f}",
        f"  (강판 추정, 받침대만 약 {G['ped_mass']:.0f} kg — 재료 미정).",
        f"발 Ø{b.ped_foot_d:.0f} × 높이 {b.ped_foot_h:.0f}(≒) 4개.",
    ], h=1.8)
    # -------------------------------------------------- 전원 · 신호 개략(안)
    _block_diagram(sh, prm, 244, 101, 406, 153)
    return sh


def _block_diagram(sh, prm, x0, y0, x1, y1):
    """전원 · 신호 개략 — 12-22 사용자 결정(2가닥): 틀 밖(미니 PC · 12V 어댑터)과 틀 안(변마다 랜 허브 · 분배판)을 잇는 선은
    랜 1 + 12V 1 뿐이다. reports/스마트 전탁 부품 · 예산표.md 와 같게 그린다."""
    e, v = prm.elec, prm.table.supply_v
    red, blue, amber, black = LAYERS["DC12"][0], LAYERS["LAN"][0], LAYERS["DC5"][0], "#000000"
    sh.rect(x0, y0, x1, y1, "THIN", lw=0.3)
    sh.text((x0 + 1.5, y1 - 1.0), "전원 · 신호 개략(안) — 틀 밖으로 나가는 선은 랜 1 + 12V 1, 두 가닥", 2.2, va="top", bold=True)

    def box(cx, cy, w, h, s1, s2="", col="#000000"):
        sh.rect(cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2, "THIN", color=col, lw=0.3)
        if s2:
            sh.text((cx, cy + 0.35), s1, 1.6, ha="center", va="bottom")
            sh.text((cx, cy - 0.45), s2, 1.35, ha="center", va="top", color="#444444")
        else:
            sh.text((cx, cy), s1, 1.6, ha="center", va="center")
        return {"c": np.array([cx, cy]), "l": np.array([cx - w / 2, cy]), "r": np.array([cx + w / 2, cy]),
                "t": np.array([cx, cy + h / 2]), "b": np.array([cx, cy - h / 2])}

    def link(pts, col, lab="", at=None, h=1.35):
        pts = [np.asarray(q, float) for q in pts]
        sh.line(pts, "DIM", color=col, lw=0.28)
        arrow(sh, pts[-1], pts[-1] - pts[-2], col, L=1.3, W=0.32)
        if lab:
            sh.text(at if at is not None else (pts[0] + pts[-1]) / 2 + (-2.4, 0.5), lab, h, color=col)

    yh, yd, yp = y1 - 13.0, y1 - 24.0, y1 - 35.0            # 허브 줄 · 장치 줄 · 분배판 줄
    # 틀 밖
    wl, xa, xb = 20.0, x0 + 12.5, x0 + 37.0
    out = box(xa, yd, wl, 7.0, "콘센트 3구", f"AC {v:.0f}V 하나")
    mech = box(xa, yp, wl, 7.0, "기계부", f"{v:.0f}V {prm.table.power_w:.0f}W 바로")
    pca = box(xa, yh, wl, 7.0, "PC 어댑터", "19V")
    pc = box(xb, yh, wl, 7.0, "미니 PC", "패 읽기 · 화면 내용")
    ad = box(xb, yp, wl, 7.0, "12V 어댑터", f"{e.adapter12_a:g}A")
    link([out["t"], pca["b"]], black)
    link([out["b"], mech["t"]], black)
    link([out["r"], (xb, yd), ad["t"]], black, f"{v:.0f}V", (xa + wl / 2 + 1.2, yd + 0.5))
    link([pca["r"], pc["l"]], black)
    # 경계
    xc = x0 + 52.5
    sh.line([(xc, y1 - 6.0), (xc, y0 + 8.2)], "HIDDEN", color="#444444", lw=0.35)
    sh.text((xc - 0.8, yd + 1.2), "틀 밖", 1.7, ha="right", bold=True)
    sh.text((xc + 0.8, yd + 1.2), "틀 안", 1.7, bold=True)
    # 틀 안: 변 넷
    w = 20.0
    cx = [xc + 18.5 + i * 24.4 for i in range(4)]
    hubs = [box(x, yh, w, 6.6, f"변{k} 랜 허브", "5구", blue) for k, x in enumerate(cx)]
    devs = [box(x, yd, w, 6.6, "카메라 2 · 화면 1", "조명") for x in cx]
    dist = [box(x, yp, w, 6.6, f"변{k} 분배판", "12V 나눔 · 5V", red) for k, x in enumerate(cx)]
    link([pc["r"], hubs[0]["l"]], blue, "랜 1", (xc + 1.4, yh + 0.6), 1.5)
    link([ad["r"], dist[0]["l"]], red, "12V 1", (xc + 1.4, yp + 0.6), 1.5)
    for k in range(4):
        if k < 3:
            link([hubs[k]["r"], hubs[k + 1]["l"]], blue)
            link([dist[k]["r"], dist[k + 1]["l"]], red)
        dx = np.array([3.4, 0.0])
        link([hubs[k]["b"], devs[k]["t"]], blue, "랜 3" if k == 0 else "", (cx[k] - 5.8, (yh + yd) / 2 - 0.6))
        link([dist[k]["t"] - dx, devs[k]["b"] - dx], red, "12V 3" if k == 0 else "", (cx[k] - 9.8, (yd + yp) / 2 - 0.6))
        link([dist[k]["t"] + (0, 0), devs[k]["b"] + (0, 0)], amber, "5V" if k == 0 else "", (cx[k] + 0.5, (yd + yp) / 2 - 0.6))
        xr = cx[k] + w / 2 + 1.1                            # 허브 전원(5V): 장치 칸 오른쪽을 돌아 올라감
        link([(cx[k] + 6.5, yp + 3.3), (cx[k] + 6.5, yp + 4.9), (xr, yp + 4.9), (xr, yh - 5.0), (cx[k] + 6.5, yh - 5.0),
              (cx[k] + 6.5, yh - 3.3)], amber)
    # 위 카메라: 변 3 의 허브 · 분배판에서
    top = box(cx[3], y0 + 5.2, w, 4.6, "위 카메라 1")
    xr = cx[3] + w / 2 + 2.6
    link([dist[3]["b"] - (4.0, 0), top["t"] - (4.0, 0)], red)
    link([hubs[3]["r"], (xr, yh), (xr, y0 + 5.2), top["r"]], blue)
    n = har_mod.wire_table(prm)
    tot = sum(a_ + b_ + c_ for _, a_, b_, c_, _ in n)
    sh.text((x0 + 2, y0 + 5.0), f"파랑 = 랜, 빨강 = 12V, 노랑 = 5V, 검정 = {v:.0f}V. 선은 모두 {tot}가닥이고 그중 2가닥만 틀 밖으로 나감", 1.4,
            color="#444444")
    sh.text((x0 + 2, y0 + 2.2), "(변마다 8 + 화면과 화면 보드 사이 2, 변 사이 6, 위 카메라 2). 기계부 신호는 답이 없어 안 그림.", 1.4,
            color="#444444")


# ================================================================ 장 5 — 표
def sheet5(prm: Params, B: dict, G: dict) -> Sheet:
    sh = Sheet(5, "부품표(BOM 초안) · 치수 상태 · 주기", "없음", projection="제3각법")
    c, d, o, e, b, s = prm.camera, prm.display, prm.overhead, prm.elec, prm.base, prm.shell
    n_pads = len(B["pads"])
    size = lambda q: "×".join(f"{v_:.0f}" for v_ in q)  # noqa: E731
    bom = [
        ("1", "껍데기 윗조각(남 · 동 · 북 · 서)", "4", "제작", f"미정(DFM) · FRP/ABS 추정 t≒{s.wall_t:.0f}", "shell_upper_S/E/N/W.step"),
        ("2", "껍데기 아랫조각(남 · 동 · 북 · 서)", "4", "제작", "미정(DFM) · 위와 같음", "shell_lower_S/E/N/W.step"),
        ("3", "모서리 장식 판", str(n_pads), "제작", "미정(DFM) · 꾸밈", f"{s.pad_len:.0f}×{s.pad_w:.0f}×{s.pad_h}"),
        ("4", "화면 틀(트림)", "4", "제작", "미정(DFM)", "display_bezel_seat0.step"),
        ("5", "받침대 기둥(속 빈 팔각, 점검 구멍 4)", "1", "제작", f"미정(DFM) · 강판 t≒{b.ped_column_t:.0f} 추정",
         "pedestal.step"),
        ("6", "받침대 바닥판(팔각)", "1", "제작", f"미정(DFM) · 강판 t≒{b.ped_plate_t:.0f} 추정", f"□{b.ped_plate_w:.0f}"),
        ("7", "받침대 윗판(고리)", "1", "제작", f"미정(DFM) · 강판 t≒{b.ped_flange_t:.0f} 추정", "기계 상자 밑면 체결"),
        ("8", "받침대 발", "4", "구매/제작", "미정", f"Ø{b.ped_foot_d:.0f}×{b.ped_foot_h:.0f} · 수평 조절 검토"),
        ("9", "전자 부품 선반", "1", "제작", f"미정(DFM) · t≒{b.ped_shelf_t:.0f}", "electronics_shelf.step"),
        ("10", "위 카메라 아치(받침 · 관 · 머리)", "1", "제작", f"미정(DFM) · 알루미늄 관 Ø{o.tube_d:.0f} 추정", f"arch.step · 선 구멍 Ø{o.cable_hole_d:.0f}"),
        ("11", "손패 카메라 모듈", "8", "구매", f"랜(IP) 보드 {c.board_w:.0f}×{c.board_w:.0f} · 12V + M12 광각 ≒{c.hfov:.0f}°", "샘플 시험 뒤 확정"),
        ("12", "위 카메라", "1", "구매", f"4K 랜(IP) · 12V · ≒{o.hfov:g}°×{o.vfov:g}° 추정", "샘플 시험 뒤 확정"),
        ("13", "화면(터치)", "4", "구매", f"Waveshare 8-DSI-TOUCH-A {d.size_inch:g}인치 1280×800",
         f"{d.outer_wh[0]:.0f}×{d.outer_wh[1]:.0f}×{d.thickness:g}(제조사 도면)"),
        ("14", "화면 보드(랜으로 그림을 받아 띄움)", "4", "구매", "Waveshare ESP32-P4-WIFI6-POE-ETH", f"{size(e.disp_board)} · 화면 뒤 · 프로그램은 새로 짬"),
        ("15", "랜 허브(기가비트 5구)", "4", "구매", "TP-Link LS1005G(5V, 팬 없음)", f"{size(e.hub)} · 변마다 1"),
        ("16", "분배판(12V 나눔 · 5V 3A · 퓨즈)", "4", "제작/구매", f"≒{size(e.dist_board)} 추정", "변마다 1"),
        ("17", "틀 안 선(랜 · 12V · 5V)", "1식", "구매/제작", "변마다 10 · 변 사이 6 · 위 카메라 2", "틀 밖으로는 랜 1 + 12V 1"),
        ("18", "미니 PC(딸린 19V 어댑터 포함)", "1", "구매", "기종 미정(후보 GEEKOM A5 Pro)", f"≒{size(e.minipc)} · 패 읽기 · 화면 내용"),
        ("19", "12V 어댑터", "1", "구매", f"Mean Well GST160A12-R7B({e.adapter12_a:g} A)", f"{size(e.adapter12)} · 틀로 가는 전원"),
        ("20", "콘센트 3구 · 스위치", "1", "구매", "기성품(기계부 · 12V 어댑터 · PC 어댑터)", f"≒{size(e.outlet)}"),
        ("21", f"자동 탁 기계부({prm.table.model} 기본형 단품)", "1", "구매(공급사 단품)",
         f"견본 {prm.table.mech_price_usd:.0f}달러 EXW · 천판 · 패 2세트 포함",
         f"{prm.mech.outer_w:.0f}×{prm.mech.outer_d:.0f}×{prm.mech.height:.0f}(확인 필요) · {prm.base.mech_mass:.0f}kg(답)"),
        ("22", "체결 부품 · 브래킷(껍데기 ~ 기계 상자 등)", "1식", "구매/제작", "미정(실측 뒤 설계)", f"윗판 {prm.fast.base_bolt} 자리만"),
        ("23", "LED 띠", "1식", "구매", f"12V · 약 3 m({e.led_w:.0f} W)", "모델에 LED 홈 없음"),
        ("24", "손패 카메라 렌즈 창 덮개", "8", "구매/제작", "미정 · 투명판(먼지 · 손가락 막이)", "모델에 없음 · 넣을지 검토"),
        ("25", "받침대 점검 구멍 덮개", "4", "제작", "미정(DFM) · 바람구멍 · 잠금", "모델에 없음"),
        ("26", "틀을 들 때 뽑는 커넥터(랜 1 · 12V 1)", "1식", "구매", "미정", "모델에 없음 · 틀 아래쪽에 둘 것"),
    ]
    cols = [("번호", 9), ("품목", 60), ("수량", 10), ("제작/구매", 24), ("공법 · 재질", 54), ("비고 · 모델 파일", 53)]
    y, _ = _table(sh, 24, 282, "부품표(BOM 초안) — 1 ~ 21 은 concept 프리셋 모델 기준, 22 ~ 26 은 모델에 아직 없거나 자리만 있는 것", cols, bom, h=1.85, rh=4.6)
    # 주기
    notes = [
        "1. 단위 mm, 각도 도(°). 이 도면은 견적 · 지원 사업 신청용 1차 레이아웃이며 제작 도면이 아님.",
        f"2. 기계부 바깥 {prm.mech.outer_w:.0f}×{prm.mech.outer_d:.0f}×{prm.mech.height:.0f} 은 공급사 답(12-21)인데 포장 크기 답과 똑같음 — 기계부만의 크기인지 확인 필요(받침대 높이 · 껍데기 아랫단이 딸려 바뀜).",
        f"   천판 개구 {prm.rim.inner_half(prm.mech) * 2:.0f} 도 공급사 답. 펠트 높이 · 체결점 · 올림판 자리는 외형도 받기 전 짐작이고, 높이는 모두 펠트 높이에 딸려 함께 바뀜 — 네모 친 값.",
        "3. 벽 ~ 손패 앞면 · 벽 ~ 올림판(패산) 가장자리는 12-21 사진 원근 추정(범위 80~110) — 실측으로 고칠 것.",
        "4. ≒ 값은 개념도 비율 · 흔한 부품 크기로 잡은 초안값. 공차 · 재질 · 표면처리 · 조각 이음 · 체결 브래킷은 DFM 단계에서 정함.",
        "5. 모든 치수의 단일 출처는 hardware/params.py(값마다 상태 꼬리표). 3D: out/concept/*.step(build123d).",
        "6. 지금 모델에 없는 것: 패가 걸렸을 때 윗판을 여는 구조, 아치를 받칠 금속 뼈대, 껍데기 · 받침대의 바람구멍과 덮개, 껍데기 체결 브래킷, 조각 맞춤,",
        "   화면 · 허브 · 보드 고정구, 선 묶는 자리, 뽑는 커넥터. 간섭 점검은 이것들을 넣지 않고 통과한 것임. 틀 안 열은 안 봄(허브는 40°C 까지).",
        "7. 검토 과제(report.txt): 화면 보는 각 " + f"{G['disp_view']:.1f}°(45° 권장 경계), 허벅지 높이에서 다리 들어가는 폭 " +
        f"{G['thigh_under']:.0f} mm,",
        f"   넘어짐 여유 변 가운데 {G['tip_side']:.2f} 배(질량 {G['mass']:.0f} kg 추정).",
    ]
    y = sh.mtext((24, y - 5), ["주기"], h=2.6, bold=True)
    y = sh.mtext((24, y), notes, h=1.85, gap=1.6)
    sh.text((24, y - 2.5), "확인 목록(기계부 외형도 · 실물 받은 뒤 — 전체 목록은 hardware/README.md):", 1.85, va="top",
            bold=True)
    left = ["□ 포장을 뺀 기계부만의 크기(답 814×814×300 은 포장과 같음) · 모서리 반지름", "□ 천판 75cm 가 펠트 면인지, 천판 아래 여유 15.5cm 뜻",
            "□ 올림판 4개 길이 · 폭 · 중심 거리 · 구동부 깊이", "□ 손패 앞면 ~ 안쪽 벽 거리(대국 사진 여러 장)",
            "□ 전원 인렛 · 스위치 · 신호 단자 위치", "□ 카메라 보드 두께 · 선 나오는 쪽, 허브 전원 단자 쪽(샘플)"]
    right = ["□ 바닥 ~ 펠트 윗면 높이", "□ 껍데기 · 받침대를 붙일 체결점 위치 · 나사 · 방향",
             "□ 가운데 조작부 지름 · 높이, 회전판 부피", "□ 상자 밑면 체결점 · 볼트 · 밑 돌출(모터)",
             "□ 기계부 무게(답 45kg) · 무게중심"]
    y1 = sh.mtext((26, y - 6.5), left, h=1.8, gap=1.6)
    sh.mtext((122, y - 6.5), right, h=1.8, gap=1.6)
    # 치수 상태 표(오른쪽 칸에 다 안 들어가면 나머지는 왼쪽 아래로)
    rows = _status_rows()
    cols2 = [("치수(장)", 70), ("값", 17), ("상태", 15), ("근거(params)", 64)]
    _, rest = _table(sh, 242, 282, "주요 치수 상태 표 — 1~4장에 적은 치수", cols2, rows, h=1.55, rh=3.5,
                     y_min=TB_Y1 + 3)
    if rest:
        _table(sh, 24, y1 - 3, "주요 치수 상태 표(이어서)", cols2, rest, h=1.55, rh=3.5, y_min=14)
    return sh


def _status_rows():
    seen = {}
    for r_ in REG:
        k = r_["key"]
        if k in seen:
            if r_["sheet"] not in seen[k]["sheets"]:
                seen[k]["sheets"].append(r_["sheet"])
            continue
        seen[k] = dict(r_, sheets=[r_["sheet"]])
    order = {MEASURE: 0, ESTIMATE: 1, PUBLIC: 2, CHOICE: 2}
    rows = sorted(seen.values(), key=lambda q: (order[q["status"]], min(q["sheets"]), q["key"]))
    out = []
    for q in rows:
        src = ", ".join(q["src"])
        if len(src) > 46:
            src = src[:44] + "…"
        out.append((f"{q['key']} ({','.join(map(str, sorted(q['sheets'])))})", q["val"], STATUS_KO[q["status"]], src,
                    q["status"]))
    return out


def _table(sh, x0, y0, title, cols, rows, h=1.9, rh=5.0, y_min=None):
    """표 그리기. y_min 아래로 내려가면 남은 줄을 돌려준다. 반환 (마지막 y, 남은 줄)."""
    if y_min is not None:
        fit = int((y0 - 5.0 - rh - y_min) // rh)
        rows, rest = list(rows[:fit]), list(rows[fit:])
    else:
        rest = []
    sh.text((x0, y0), title, 2.6, va="top", bold=True)
    y = y0 - 5.0
    W = sum(w for _, w in cols)
    sh.hatch([[(x0, y - rh), (x0 + W, y - rh), (x0 + W, y), (x0, y)]], color="#dddddd", pattern="SOLID",
             fill="#e9e9e9", mpl_hatch="")
    x = x0
    for name, w in cols:
        sh.text((x + 1.0, y - rh / 2), name, h, va="center", bold=True)
        x += w
    sh.line([(x0, y), (x0 + W, y)], "THIN", lw=0.35)
    y -= rh
    sh.line([(x0, y), (x0 + W, y)], "THIN", lw=0.35)
    top = y0 - 5.0
    for row in rows:
        st = row[4] if len(row) > len(cols) else None
        x = x0
        for i, (name, w) in enumerate(cols):
            s = str(row[i])
            col = ST_COL[st] if (st and i in (1, 2)) else None
            sh.text((x + 1.0, y - rh / 2), s, h, va="center", color=col, box=(st == MEASURE and i == 1))
            x += w
        y -= rh
        sh.line([(x0, y), (x0 + W, y)], "THIN", lw=0.15)
    x = x0
    for _, w in cols:
        sh.line([(x, top), (x, y)], "THIN", lw=0.2)
        x += w
    sh.line([(x, top), (x, y)], "THIN", lw=0.2)
    sh.line([(x0, top), (x0 + W, top)], "THIN", lw=0.35)
    sh.line([(x0, y), (x0 + W, y)], "THIN", lw=0.35)
    return y, rest


# ================================================================ 그리기: matplotlib
def _style(layer, color=None, lw=None):
    c, w, dash, _ = LAYERS[layer]
    ls = "-" if dash is None else (0, tuple(x * PT for x in dash))
    return (color or c), (lw if lw is not None else w) * PT, ls


def render_mpl(sh: Sheet):
    fig = plt.figure(figsize=(PAPER_W / 25.4, PAPER_H / 25.4))
    ax = fig.add_axes([0, 0, 1, 1])
    ax.set_xlim(0, PAPER_W)
    ax.set_ylim(0, PAPER_H)
    ax.axis("off")
    for e in sh.ents:
        k = e["k"]
        if k == "line":
            col, lw, ls = _style(e["layer"], e["color"], e["lw"])
            pts = e["pts"] + ([e["pts"][0]] if e["closed"] else [])
            xy = np.array(pts)
            ax.plot(xy[:, 0], xy[:, 1], color=col, lw=lw, ls=ls, solid_capstyle="butt", zorder=3)
        elif k == "solid":
            col = e["color"] or LAYERS[e["layer"]][0]
            ax.add_patch(plt.Polygon(e["pts"], closed=True, fc=col, ec="none", zorder=4))
        elif k == "circle":
            col, lw, ls = _style(e["layer"], e["color"], e["lw"])
            ax.add_patch(plt.Circle(e["c"], e["r"], fill=False, ec=col, lw=lw, ls=ls, zorder=3))
        elif k == "hatch":
            verts, codes = [], []
            for lp in e["loops"]:
                verts += lp + [lp[0]]
                codes += [MPath.MOVETO] + [MPath.LINETO] * (len(lp) - 1) + [MPath.CLOSEPOLY]
            path = MPath(verts, codes)
            if e["fill"]:
                ax.add_patch(PathPatch(path, fc=e["fill"], ec="none", alpha=e["alpha"], zorder=1))
            if e["mpl_hatch"]:
                ax.add_patch(PathPatch(path, fc="none", ec=e["color"], lw=0, hatch=e["mpl_hatch"], zorder=1.5))
            if not e["fill"] and not e["mpl_hatch"]:
                ax.add_patch(PathPatch(path, fc=e["color"], ec="none", alpha=e["alpha"], zorder=1))
        elif k == "text":
            col = e["color"] or LAYERS[e["layer"]][0]
            fp = (FPB if e["bold"] else FP).copy()
            fp.set_size(e["h"] / CAP * PT)
            kw = {}
            if e["bg"]:
                kw["bbox"] = dict(fc="white", ec="none", pad=0.2)
            ax.text(e["p"][0], e["p"][1], e["s"], fontproperties=fp, color=col, ha=e["ha"], va=e["va"],
                    rotation=e["rot"], rotation_mode="anchor", zorder=5, **kw)
        elif k == "image":
            img = plt.imread(str(e["path"])).copy()
            for mx0, mx1, my0, my1 in (e.get("mask") or []):
                H_, W_ = img.shape[:2]
                ys, ye, xs_, xe = int(my0 * H_), int(my1 * H_), int(mx0 * W_), int(mx1 * W_)
                img[ys:ye, xs_:xe] = img[min(ye + 3, H_ - 1), xs_:xe][None, :, :]
            if e["crop"]:
                x0f, x1f, y0f, y1f = e["crop"]
                H_, W_ = img.shape[:2]
                img = img[int(y0f * H_):int(y1f * H_), int(x0f * W_):int(x1f * W_)]
            x0, x1, y0, y1 = e["extent"]
            # 그림 비율 유지: 폭에 맞춰 높이를 정하고 위쪽에 붙임
            ar = img.shape[0] / img.shape[1]
            hh = (x1 - x0) * ar
            if hh > (y1 - y0):
                ww = (y1 - y0) / ar
                cx = (x0 + x1) / 2
                x0, x1, hh = cx - ww / 2, cx + ww / 2, y1 - y0
            ax.imshow(img, extent=(x0, x1, y1 - hh, y1), zorder=0.5, interpolation="antialiased")
            ax.add_patch(plt.Rectangle((x0, y1 - hh), x1 - x0, hh, fill=False, ec="#999999", lw=0.3, zorder=3))
            if e["caption"]:
                fp = FP.copy()
                fp.set_size(1.9 / CAP * PT)
                ax.text((x0 + x1) / 2, y1 - hh - 1.5, e["caption"], fontproperties=fp, ha="center", va="top",
                        zorder=5)
    ax.set_xlim(0, PAPER_W)
    ax.set_ylim(0, PAPER_H)
    return fig


# ================================================================ 그리기: DXF
ALIGN = {("left", "bottom"): "BOTTOM_LEFT", ("center", "bottom"): "BOTTOM_CENTER", ("right", "bottom"): "BOTTOM_RIGHT",
         ("left", "center"): "MIDDLE_LEFT", ("center", "center"): "MIDDLE_CENTER", ("right", "center"): "MIDDLE_RIGHT",
         ("left", "top"): "TOP_LEFT", ("center", "top"): "TOP_CENTER", ("right", "top"): "TOP_RIGHT",
         ("left", "baseline"): "LEFT", ("center", "baseline"): "CENTER", ("right", "baseline"): "RIGHT"}


def _rgb(hexs):
    hexs = hexs.lstrip("#")
    return tuple(int(hexs[i:i + 2], 16) for i in (0, 2, 4))


def render_dxf(sh: Sheet, path: Path):
    import ezdxf
    from ezdxf.enums import TextEntityAlignment

    ezdxf.options.write_fixed_meta_data_for_testing = True     # 저장 시각 · GUID 고정 → 같은 입력이면 같은 파일
    doc = ezdxf.new("R2018", units=4)
    doc.header["$INSUNITS"] = 4
    doc.header["$MEASUREMENT"] = 1
    doc.styles.new("MALGUN", dxfattribs={"font": "malgun.ttf"})
    doc.styles.new("MALGUN_B", dxfattribs={"font": "malgunbd.ttf"})
    for name, (col, lw, dash, aci) in LAYERS.items():
        lt = "CONTINUOUS"
        if dash:
            lt = f"LT_{name}"
            pat = [sum(dash)] + [v if i % 2 == 0 else -v for i, v in enumerate(dash)]
            doc.linetypes.add(lt, pattern=pat, description=name)
        lwv = int(round(lw * 100))
        allowed = [0, 5, 9, 13, 15, 18, 20, 25, 30, 35, 40, 50, 53, 60, 70, 80, 90, 100]
        lwv = min(allowed, key=lambda a: abs(a - lwv))
        doc.layers.add(name, color=aci, linetype=lt, lineweight=lwv)
    doc.layers.add("IMAGE_FRAME", color=8)
    msp = doc.modelspace()

    def attrs(e, layer=None):
        a = {"layer": layer or e["layer"]}
        if e.get("color"):
            a["true_color"] = ezdxf.rgb2int(_rgb(e["color"]))
        return a

    for e in sh.ents:
        k = e["k"]
        if k == "line":
            a = attrs(e)
            if e.get("lw") is not None:
                allowed = [0, 5, 9, 13, 15, 18, 20, 25, 30, 35, 40, 50, 53, 60, 70, 80, 90, 100]
                a["lineweight"] = min(allowed, key=lambda v: abs(v - e["lw"] * 100))
            msp.add_lwpolyline(e["pts"], close=e["closed"], dxfattribs=a)
        elif k == "solid":
            p = e["pts"]
            msp.add_solid([p[0], p[1], p[2], p[2]] if len(p) == 3 else p[:4], dxfattribs=attrs(e))
        elif k == "circle":
            msp.add_circle(e["c"], e["r"], dxfattribs=attrs(e))
        elif k == "hatch":
            a = {"layer": e["layer"]}
            hs = []
            if e["fill"] or not e["mpl_hatch"]:
                h = msp.add_hatch(dxfattribs=a)
                h.set_solid_fill(color=7, rgb=_rgb(e["fill"] or e["color"]))
                if e["alpha"] < 1.0:
                    h.transparency = 1.0 - e["alpha"]
                hs.append(h)
            if e["mpl_hatch"]:
                h = msp.add_hatch(color=8, dxfattribs=a)
                h.set_pattern_fill("ANSI31", scale=0.6, angle=e["angle"])
                h.rgb = _rgb(e["color"])
                hs.append(h)
            for h in hs:
                for i, lp in enumerate(e["loops"]):
                    h.paths.add_polyline_path(lp, is_closed=True, flags=1 if i == 0 else 0)
        elif k == "text":
            a = attrs(e, e["layer"])
            a["style"] = "MALGUN_B" if e["bold"] else "MALGUN"
            a["rotation"] = e["rot"]
            t = msp.add_text(e["s"], height=e["h"], dxfattribs=a)
            t.set_placement(e["p"], align=TextEntityAlignment[ALIGN[(e["ha"], e["va"])]])
        elif k == "image":
            x0, x1, y0, y1 = e["extent"]
            msp.add_lwpolyline([(x0, y0), (x1, y0), (x1, y1), (x0, y1)], close=True,
                               dxfattribs={"layer": "IMAGE_FRAME"})
            t = msp.add_text("등각 참고 그림 자리 — PDF · PNG 를 볼 것(DXF 에는 그림 없음)", height=2.0,
                             dxfattribs={"layer": "TEXT", "style": "MALGUN"})
            t.set_placement(((x0 + x1) / 2, (y0 + y1) / 2), align=TextEntityAlignment.MIDDLE_CENTER)
    doc.saveas(str(path))


# ================================================================ 모형 값 모으기 · 대조
def gather(prm: Params, B: dict, out: Path) -> dict:
    m, r = prm.mech, prm.rim
    L = shell_mod.levels(prm)
    shells = [s for _, s in B["rim"]]
    body = shells + [s for _, s in B["pads"]] + [s for _, s in B["arch"]] + [s for _, s in B["base_info"]["parts"]]
    body += [d["panel"] for d in B["disp"]] + [d["mount"] for d in B["disp"]]
    bb_all = bbox_of(body)
    bb_shell = bbox_of(shells)
    head = [s for n, s in B["arch"] if "머리" in n][0].bounding_box()
    lens = [s for n, s in B["arch"] if "렌즈" in n][0].bounding_box()
    base = [s for n, s in B["arch"] if "받침" in n][0].bounding_box()
    col = [s for n, s in B["base_info"]["parts"] if "기둥" in n][0].bounding_box()
    n0 = np.asarray(B["disp"][0]["normal"])
    tilt_v = math.degrees(math.asin(abs(n0[2])))          # 면 법선이 수평에서 든 각 = 면이 수직에서 눕힌 각
    cov = cam_mod.coverage(prm, shells)
    rec = cov[0]
    oc = arch_mod.overhead_check(prm)
    G = {"L": L, "body": body, "out": out, "inner": r.inner_half(m), "outer_half": bb_shell.max.X,
         "rim_top": bb_shell.max.Z, "top_z": bb_all.max.Z, "head_x0": head.min.X, "lens_z": lens.min.Z,
         "lens_r": lens.max.X, "arch_base": np.array([base.center().X, base.center().Y]), "col_w": col.max.X - col.min.X,
         "disp_center": np.asarray(B["disp"][0]["center"]), "disp_z": float(B["disp"][0]["center"][2]),
         "face_tilt_from_vertical": tilt_v, "disp_wh": prm.display.outer_wh, "arch_geo": B["arch_geo"], "oc": oc,
         "cov_worst": max(q["view_deg"] for q in rec), "cov_minpx": min(q["px_w"] for q in rec),
         "ped_mass": B["base_info"]["mass"]}
    return G


def report_extras(G: dict, txt: str):
    """점검 보고서 글(report.txt 와 같은 내용)에서 검토 과제 숫자를 읽는다(없으면 nan)."""

    def grab(pat, default=float("nan")):
        mm = re.search(pat, txt)
        return float(mm.group(1)) if mm else default

    G["disp_view"] = grab(r"\n\s+0\s+\d+\s+([\d.]+)\s+\d+\s+\d+\s+\d+")
    G["thigh_under"] = grab(r"들어가는 폭 (\d+)mm")
    G["tip_side"] = grab(r"변 가운데.*?여유 ([\d.]+) 배")
    G["mass"] = grab(r"→ 합 (\d+)kg")
    return txt


def crosscheck(txt: str) -> list[str]:
    """도면에 적은 값(REG)을 report.txt 숫자와 맞춰 본다."""
    reg_v = {}
    for q in REG:
        reg_v.setdefault(q["key"], q["val"])

    def grab(pat):
        mm = re.search(pat, txt)
        return mm.group(1) if mm else None

    seat0 = re.search(r"\n\s+0\s+(\d+)\s+([\d.]+)\s+(\d+)\s+(\d+)\s+(\d+)", txt)
    pairs = [
        ("바깥 가로(X)", grab(r"바깥 (\d+) mm"), "report [참고] 바깥"),
        ("높이: 펠트 윗면", grab(r"펠트 높이 (\d+) mm"), "report [참고] 펠트 높이"),
        ("높이: 테두리 윗면", grab(r"테두리 윗면 높이 (\d+) mm"), "report [참고] 테두리 윗면 높이"),
        ("높이: 받침대 윗면 = 기계 상자 밑면", grab(r"기계 상자 밑면 (\d+) mm"), "report [참고] 기계 상자 밑면"),
        ("테두리 폭(안쪽 벽 ~ 바깥 끝)", grab(r"테두리 폭\(펠트 위\) (\d+) mm"), "report [참고] 테두리 폭"),
        ("안쪽 벽 ~ 손패 앞면", grab(r"손패 앞면 ([\d.]+) mm"), "report [참고] 안쪽 벽 ~ 손패 앞면"),
        ("화면 중심 높이(바닥에서)", seat0.group(5) if seat0 else None, "report [3] 자리 0 중심 높이"),
        ("화면 면 기울기(수평 기준)", grab(r"기울기 (\d+)°\(수평 기준\)"), "report [3] 기울기"),
        ("화면 바깥 크기(가로 × 세로)", grab(r"바깥 (\d+×\d+)mm"), "report [3] 화면 바깥"),
        ("높이: 화면 면 아래끝(조각 나눔)", grab(r"D \((\d+),"), "report [참고] 껍데기 단계 D"),
        ("높이: 치마 아래끝", grab(r"E \((\d+),"), "report [참고] 껍데기 단계 E"),
        ("높이: 껍데기 바닥판 밑면", grab(r"F \((\d+),"), "report [참고] 껍데기 단계 F"),
    ]
    out = []
    for key, rv, where in pairs:
        dv = reg_v.get(key)
        if rv is None or dv is None:
            out.append(f"  ?  {key}: 도면 {dv} / {where} {rv} — 비교 못 함")
            continue
        try:
            same = abs(float(dv.rstrip("°")) - float(rv)) <= 0.5
        except ValueError:
            same = dv.replace(" ", "") == rv.replace(" ", "")
        out.append(f"  {'같음' if same else '다름'}  {key}: 도면 {dv} / {where} {rv}")
    return out


# ================================================================ 입구
def make_drawings(prm: Params, B: dict, out: Path, report_txt: str) -> list[Path]:
    """도면 5장을 out/drawings/ 에 만든다. report_txt = 같은 prm · B 로 만든 점검 보고서 글(대조 · 검토 과제용)."""
    ok = (prm.rim.style == "shell" and prm.display.option == "side_flush" and prm.base.type == "box_pedestal"
          and prm.overhead.enabled and prm.camera.layout in ("two_per_side", "center1") and prm.elec.wiring == "two_wire")
    if not ok:
        raise SystemExit("도면은 개념도 구조(shell · side_flush · box_pedestal · 아치 있음 · 벽 카메라 · two_wire)에서만 만든다 — "
                         "지금 선택지는 도면 배치가 맞지 않음")
    REG.clear()
    t0 = time.time()
    ddir = out / "drawings"
    ddir.mkdir(parents=True, exist_ok=True)
    G = gather(prm, B, out)
    rep_txt = report_txt
    report_extras(G, rep_txt)
    sheets = [sheet1(prm, B, G), sheet2(prm, B, G), sheet3(prm, B, G), sheet4(prm, B, G)]
    sheets.append(sheet5(prm, B, G))
    made = []
    pdf_path = ddir / "layout_drawings.pdf"
    with PdfPages(pdf_path, metadata={"Title": f"{PROJECT} (SMT-LAYOUT-01~05)", "Author": "drawings.py",
                                      "CreationDate": None, "ModDate": None}) as pdf:
        for sh in sheets:
            frame(sh)
            fig = render_mpl(sh)
            pdf.savefig(fig)
            png = ddir / f"SMT-LAYOUT-{sh.no:02d}.png"
            fig.savefig(png, dpi=150)
            plt.close(fig)
            dxf = ddir / f"SMT-LAYOUT-{sh.no:02d}.dxf"
            render_dxf(sh, dxf)
            made += [png, dxf]
    made.insert(0, pdf_path)
    cc = crosscheck(rep_txt)
    lines = ["도면 치수 ↔ report.txt 대조(같음 = 0.5 mm · 0.5° 안)"] + cc
    (ddir / "crosscheck.txt").write_bytes(("\n".join(lines) + "\n").encode("utf-8"))
    made.append(ddir / "crosscheck.txt")
    print("\n".join(lines))
    print(f"도면 만들기 {time.time() - t0:.1f} 초")
    return made


def main(argv=None) -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description="1차 레이아웃 도면(A3 5장) — concept 프리셋")
    ap.add_argument("--out", default=str(HERE / "out" / "concept"))
    a = ap.parse_args(argv)
    import build
    prm = make_params("concept")
    prm.validate()
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    B = build.build_all(prm)
    rep, _, _ = build.run_checks(prm, B, "concept")      # 늘 새로 계산(옛 report.txt 를 믿지 않음)
    if not (out / "render_iso.png").exists():
        print("[알림] render_iso.png 가 없어 1장 등각 그림 자리를 비움 — build.py 를 먼저 돌리면 채워짐")
    files = make_drawings(prm, B, out, rep)
    print("\n내보낸 파일:")
    for f in files:
        print(f"  {f}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
