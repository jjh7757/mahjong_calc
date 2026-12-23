"""REXX 계열 몸통에 우리 틀이 맞는지 계산(12-22 사용자 결정 "REXX 계열 넣기"). 기본 도면은 안 바꾼다.

  python rexx_fit.py                # 손패 카메라 표 + 그림 두 장 → ../reports/rexx_단면.png, rexx_손패카메라.png (약 5초)
  python rexx_fit.py --fit          # 입체로 만들어 겹침까지 본다: 윗부분 · 카메라 자리는 일반 전탁과 똑같이, 안쪽 벽과 아랫단만 REXX 용(약 20초)
  python rexx_fit.py --fit --shell  # 아랫단까지 일반 전탁 것을 그대로 쓴 경우(안쪽 벽만 바꿈)

REXX3 치수는 실측이 아니라 사진에서 잰 어림이다(근거: ../reports/틀 대상 기종 — 일반 전탁 · REXX 계열(12-22).md).
매장에서 재면 아래 숫자만 바꿔 다시 돌린다.
"""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np

import camera as cam
import shell as shell_mod
import table_envelope as te
from params import make_params, wall_cam_1222

HERE = Path(__file__).resolve().parent
REPORTS = HERE.parent / "reports"

# ---- REXX3 치수(mm) — 사진 어림. 길이는 가운데를 지나는 전체 폭
OPEN_W = 680.0        # 틀 안쪽 구멍 = 보이는 펠트 폭(위에서 찍은 사진, 패 13장 273mm 로 눈금)
PLATE_W = 710.0       # 천판(틀을 벗긴 사진)
BODY_W = 730.0        # 틀을 뺀 몸통에서 가장 넓은 곳 = 아래 쟁반 테두리(같은 사진, ±15)
BODY_H = 210.0        # 천판 윗면 ~ 조작 상자 밑(판매처 사양: 프레임 140 + 조작 상자 70)
FRAME_H = 140.0
SLOT = (306.0, 340.0) # 손패가 올라오는 구멍: 가운데에서 안쪽 선 · 바깥 선까지 — 바깥 선이 벽에 붙어 있다
WALL_C = 210.0        # 가운데 ~ 패산 구멍 중심선
TILE_T = 16.5         # 28mm 패 두께(제조사 글 28×21×16.5)
STAND_GAP = SLOT[1] - SLOT[0] - TILE_T - 1.0   # 올라온 패를 그 자리에서 세우면 벽 ~ 패 앞면(바깥 선 쪽을 들어 세움) = 16.5
PLAY_GAP, NEAR_GAP, FAR_GAP = 65.0, 33.0, 122.0   # 실제로 칠 때 벽 ~ 손패 앞면: 유튜브 대국 영상 8개 16장면의 가운데 · 가장 가까운 · 가장 먼 값 — ../experiments/rexx_hand/README.md

# ---- 손패 카메라는 일반 전탁용과 똑같은 자리(탁자 가운데에서 377, 좌우 ±80)에 둔다. REXX 는 벽이 35 안쪽이라 벽에서 보면 그만큼 뒤가 된다
# 12-23 에 기본 배치가 "테두리 위에 낮게"로 바뀌었다. 이 계산은 12-22 조건(벽 속 카메라 two_per_side · 렌즈 15×Ø14 · 세로 90° · 손패 중심선 272.9)으로 못 박아 둔다
NOW = wall_cam_1222(make_params("concept"))
BACK = NOW.rim.inner_half(NOW.mech) - OPEN_W / 2          # = 35
CAM_Y = NOW.rim.inner_half(NOW.mech) + NOW.camera.lens_recess   # = 377
WINDOW = (6.0, 29.0)  # 벽에 낼 긴 창의 아래 · 위 높이(펠트에서)


def rexx(gap: float, back: float = BACK, outer: float = 950.0, same_shell: bool = False):
    """지금 기본 도면(concept)에 REXX3 몸통 치수를 넣은 치수 묶음. gap = 벽 ~ 세운 손패 앞면, back = 0 이면 카메라를 벽에 바짝 붙인 것.
    same_shell = 아랫단까지 일반 전탁 것 그대로(몸통 깊이도 더 깊은 일반 전탁 값으로 두고 본다)."""
    p = wall_cam_1222(make_params("concept"))
    m, r, s, c = p.mech, p.rim, p.shell, p.camera
    m.outer_w = m.outer_d = BODY_W
    m.height, m.wall_center_dist, m.lift_len, m.lift_depth, m.turntable_r = BODY_H, WALL_C, 390.0, 180.0, 250.0
    p.tiles.t = TILE_T
    r.lip_overhang = (BODY_W - OPEN_W) / 2
    r.outer_w = outer
    if same_shell:
        m.height = NOW.mech.height
    else:
        s.skirt_in = r.outer_half - (BODY_W / 2 + r.box_clearance + s.wall_t + 4)  # 아랫단은 몸통 옆에 붙임(V5 와 같은 규칙)
    s.top_band_w += back                                                           # 카메라가 물러난 만큼 윗띠도 넓힘
    c.lens_recess += back
    c.window_len += back + 4
    c.vfov = c.hfov * c.v_px / c.h_px                                              # 화소가 네모인 어안이면 세로는 가로에 맞물림(120° → 67.5°). 도면의 90° 는 짐작값
    p.tiles.hand_row_center_dist = OPEN_W / 2 - gap - TILE_T / 2
    return p


def seen(p, window=None) -> list[bool]:
    """손패마다: 카메라 한 대라도 앞면 네 모서리를 모두 담는가. window = 벽 창의 (아래, 위) — 시선이 그 사이로 지나야 함."""
    inner, fz = p.rim.inner_half(p.mech), te.felt_z(p)
    out = []
    for x in te.hand_tile_centers_x(p):
        f = te.hand_tile_face(p, x)
        q = [f[a] + f[b] - f["center"] for a in ("left", "right") for b in ("top", "bottom")]
        ok = False
        for ps in cam.camera_poses_seat0(p):
            if not all(cam.inside_image(p, cam.project(p, ps, v)) for v in q):
                continue
            if window:
                zs = [ps.lens[2] + (v[2] - ps.lens[2]) * (w - ps.lens[1]) / (v[1] - ps.lens[1]) - fz
                      for v in q for w in (-inner, -inner - p.shell.inner_wall_t)]
                if min(zs) < window[0] or max(zs) > window[1]:
                    continue
            ok = True
        out.append(ok)
    return out


def table() -> str:
    gaps = (STAND_GAP, 25, NEAR_GAP, 44, 47, PLAY_GAP, 80, 94, 110, FAR_GAP)
    rows = ["| 벽 ~ 손패 앞면 | " + " | ".join(f"{g:g}" for g in gaps) + " |", "|---|" + "---|" * len(gaps)]
    rows.append("| 벽에 바짝 붙인 자리 | " + " | ".join(f"{sum(seen(rexx(g, 0)))}" for g in gaps) + " |")
    rows.append("| 일반 전탁과 같은 자리 | " + " | ".join(f"{sum(seen(rexx(g), WINDOW))}" for g in gaps) + " |")
    return "\n".join(rows)


# ---------------------------------------------------------------- 입체 겹침
def fit(p, back: float) -> bool:
    import build
    import harness
    from build123d import Box, Pos

    lw, sp = cam.lens_window, harness._short_paths
    if back:
        z = te.felt_z(p)
        cam.lens_window = lambda q, pose: lw(q, pose) & (Pos(0, 0, z + sum(WINDOW) / 2) * Box(3000, 3000, WINDOW[1] - WINDOW[0]))
        y = -(OPEN_W / 2 + p.camera.lens_recess + p.camera.lens_len + p.camera.board_t + 8)   # 짧은 선은 카메라 뒤로 내려보낸다
        harness._short_paths = lambda q, S: sp(q, {**S, "y_tr": y})
    try:
        B = build.build_all(p)
        _, ok, d = build.run_checks(p, B, "concept")
    finally:
        cam.lens_window, harness._short_paths = lw, sp
    print(f"바깥 {p.rim.outer_w:g} · 카메라 {back:g} mm 뒤로 → 겹침 {'없음' if ok else '있음'}", flush=True)
    for r in d["inter"]:
        if not r["ok"]:
            print("   ", {k: v for k, v in r.items() if k != "ok"})
    return ok


# ---------------------------------------------------------------- 그림
INK, GREEN, RED, BLUE = "#26323d", "#2e9e4f", "#d23c3c", "#2f6fd0"


def _plt():
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    plt.rcParams["font.family"] = ["Malgun Gothic", "DejaVu Sans"]
    plt.rcParams["axes.unicode_minus"] = False
    return plt


def _section(ax, p, title, is_rexx, gap, note):
    """한 변을 옆에서 자른 그림: 가로 = 탁자 가운데에서 바깥쪽 거리, 세로 = 바닥에서 높이."""
    s, L, fz = p.shell, shell_mod.levels(p), te.felt_z(p)
    inner, t, x0 = p.rim.inner_half(p.mech), s.wall_t, 170
    T = L["A"][0]
    out = [(L[k][1], L[k][0]) for k in "ABCDEF"]
    end = [(L["F"][1] - t, L["F"][0])] if is_rexx else [(x0, L["F"][0]), (x0, L["F"][0] + t), (L["F"][1] - t, L["F"][0] + t)]
    poly = [(inner, fz), (inner, T)] + out + end + [(L[k][1] - t, L[k][0]) for k in "EDCB"] + \
           [(L["A"][1] - t, T - t), (inner + s.inner_wall_t, T - t), (inner + s.inner_wall_t, fz)]
    ax.add_patch(_plt().Polygon(poly, closed=True, fc="#bcd4ec", ec=INK, lw=1.0, zorder=3))
    # 몸통
    body = dict(fc="#c9cdd2", ec="#8a9299", lw=0.8, zorder=1)
    R = _plt().Rectangle
    if is_rexx:
        ax.add_patch(R((x0, fz - FRAME_H), PLATE_W / 2 - x0, FRAME_H, **body))
        ax.add_patch(R((x0, fz - FRAME_H), BODY_W / 2 - x0, 6, **body))
        ax.add_patch(R((x0, fz - BODY_H), 90, BODY_H - FRAME_H, fc="#dfe2e6", ec="#8a9299", ls="--", lw=0.8, zorder=1))
        ax.add_patch(R((SLOT[0], fz - 26), SLOT[1] - SLOT[0], 26, fc="#f2b45a", ec="none", zorder=2))
        ax.annotate("손패가 올라오는 구멍\n(벽에 붙어 있음)", (SLOT[0] + 12, fz - 26), (216, fz - 78), fontsize=9.5, color="#9a5a00",
                    ha="center", arrowprops=dict(arrowstyle="-", color="#9a5a00", lw=0.8), zorder=6)
    else:
        ax.add_patch(R((x0, fz - p.mech.height), p.mech.outer_w / 2 - x0, p.mech.height, **body))
    ax.plot([x0, inner], [fz, fz], color="#1d7f74", lw=3.5, solid_capstyle="butt", zorder=2)
    # 세운 손패 · 카메라 · 시선
    y1 = inner - gap
    ax.add_patch(R((y1 - p.tiles.t, fz + 1), p.tiles.t, 28, fc="#fffdf2", ec=INK, lw=1.0, zorder=5))
    lx, lz = inner + p.camera.lens_recess, fz + p.camera.mount_h_above_felt
    if is_rexx:
        ax.add_patch(R((inner - 0.6, fz + WINDOW[0]), s.inner_wall_t + 1.2, WINDOW[1] - WINDOW[0], fc="white", ec="none", zorder=4))
    for zt in (fz + 1, fz + 29):
        ax.plot([lx, y1], [lz, zt], color=RED, lw=0.9, zorder=5)
    ax.add_patch(R((lx, lz - 6), p.camera.lens_len, 12, fc=RED, ec="none", zorder=6))
    ax.add_patch(R((lx + p.camera.lens_len, lz - 19), p.camera.board_t, 38, fc=RED, ec="none", zorder=6))
    # 화면
    F = shell_mod.face_frame(p)
    c0 = F["top"] + (F["bot"] - F["top"]) * p.display.flush_pos
    up, n, h = F["up"], F["n"], p.display.outer_wh[1] / 2
    q = [c0 + up * h, c0 - up * h, c0 - up * h - n * p.display.thickness, c0 + up * h - n * p.display.thickness]
    ax.add_patch(_plt().Polygon([(-v[1], v[2]) for v in q], closed=True, fc=INK, ec="none", zorder=5))

    def dim(xa, xb, z, txt, col=INK, dy=5):
        ax.annotate("", (xa, z), (xb, z), arrowprops=dict(arrowstyle="<->", color=col, lw=1.1), zorder=7)
        ax.text((xa + xb) / 2, z + dy, txt, ha="center", va="bottom", fontsize=10, color=col, zorder=7)
    dim(y1, inner, fz + 62, "", RED)
    ax.text(y1 - 4, fz + 62, f"벽 ~ 손패 {gap:g}", ha="right", va="center", fontsize=10.5, color=RED, zorder=7)
    for x, z, txt in ((inner, 822, f"안쪽 구멍 {2 * inner:.0f}"), (p.rim.outer_half, 596, f"바깥 {p.rim.outer_w:.0f}")):
        ax.plot([x, x], [z - 4 if z > T else z + 3, T if z > T else L["D"][0]], color=INK, lw=0.7, ls=":", zorder=2)
        ax.text(x, z, txt, ha="center", va="bottom" if z > T else "top", fontsize=10.5, fontweight="bold", color=INK)
    ax.text(180, fz - 128 if is_rexx else fz - 150, note, fontsize=10, va="center", color="#4a545d")
    ax.text(lx + 27, lz - 6, "카메라", fontsize=9.5, color=RED, va="center", zorder=7)
    ax.text(170, 828, f"카메라는 가운데에서 {lx:.0f}", fontsize=10.5, color=RED, va="center")
    ax.text(p.rim.outer_half - 3, 700, "화면", fontsize=9.5, color=INK, va="center")
    ax.set_xlim(165, 505); ax.set_ylim(408, 846); ax.set_aspect("equal"); ax.axis("off")
    ax.set_title(title, fontsize=13, fontweight="bold", color=INK)


def draw_section(path: Path) -> Path:
    plt = _plt()
    fig, ax = plt.subplots(1, 2, figsize=(12.6, 8.2), dpi=130)
    _section(ax[0], NOW, "지금 도면 — 일반 전탁", False, 94, "몸통 폭 814 · 두께 300\n(공급사 답, 확인 필요)")
    _section(ax[1], rexx(PLAY_GAP), "REXX 계열용 — 안쪽 벽과 아랫단만 바꿈(계산)", True, PLAY_GAP, "몸통 폭 약 730 · 두께 210")
    fig.text(0.5, 0.03, "틀 한 변을 옆에서 자른 그림(왼쪽이 탁자 가운데, 같은 축척, mm). REXX 치수는 사진 어림이라 매장에서 재야 한다.",
             ha="center", fontsize=10, color="#5a646d")
    fig.subplots_adjust(left=0.01, right=0.99, top=0.94, bottom=0.06, wspace=0.02)
    fig.savefig(path); plt.close(fig)
    return path


def draw_cams(path: Path) -> Path:
    """한 자리를 위에서 본 그림. 세 칸 모두 탁자 가운데에서 잰 거리로 맞춰, 카메라는 같은 줄에 있고 벽만 들어온 것이 보이게 한다."""
    plt = _plt()
    cases = (("일반 전탁\n손패가 벽에서 94 mm", NOW, None),
             (f"REXX 계열 · 보통\n손패가 벽에서 {PLAY_GAP:g} mm", rexx(PLAY_GAP), WINDOW),
             (f"REXX 계열 · 가장 가깝게 놓은 사람\n손패가 벽에서 {NEAR_GAP:g} mm", rexx(NEAR_GAP), WINDOW))
    fig, axs = plt.subplots(1, 3, figsize=(15, 4.5), dpi=130)
    for ax, (title, p, win) in zip(axs, cases):
        inner, ok = p.rim.inner_half(p.mech), seen(p, win)
        face = -(p.tiles.hand_row_center_dist + p.tiles.t / 2)                  # 손패 앞면(가운데에서 아래쪽으로)
        ax.axhspan(-440, -inner, color="#dce8f4", zorder=0); ax.axhspan(-inner, -225, color="#e3f1ee", zorder=0)
        half, wy = np.tan(np.radians(p.camera.hfov / 2)), -inner - p.shell.inner_wall_t / 2
        ax.plot([-200, 200], [wy] * 2, color="#7d93a8", lw=5, solid_capstyle="butt", zorder=2)
        for ps in cam.camera_poses_seat0(p):
            x, y = ps.lens[0], ps.lens[1]
            w, d = (-inner - y) * half + 6, face - y
            ax.plot([x - w, x + w], [wy] * 2, color="#f4f8fc", lw=5, solid_capstyle="butt", zorder=3)
            ax.add_patch(plt.Polygon([(x, y), (x - d * half, face), (x + d * half, face)], fc=BLUE, alpha=0.20, ec=BLUE, lw=1, zorder=4))
            ax.add_patch(plt.Rectangle((x - 19, y - 23), 38, 8, fc=RED, ec="none", zorder=5))
            ax.add_patch(plt.Rectangle((x - 6, y - 15), 12, 15, fc=RED, ec="none", zorder=5))
        for x, v in zip(te.hand_tile_centers_x(p), ok):
            ax.add_patch(plt.Rectangle((x - p.tiles.w / 2, face), p.tiles.w, p.tiles.t, fc=GREEN if v else "#f3f3f3",
                                       ec=INK if v else RED, lw=0.8, zorder=5))
        ax.axhline(-CAM_Y, color=RED, lw=1, ls=(0, (5, 4)), zorder=6)
        n = sum(ok)
        ax.text(0, -240, "14장 다 보임" if n == 14 else f"14장 중 {n}장만 보임", ha="center", va="center", fontsize=15,
                fontweight="bold", color=GREEN if n == 14 else RED)
        ax.text(-196, -434, "틀 속", fontsize=9.5, color="#5a7288"); ax.text(196, -inner + 5, "벽", fontsize=9.5, color=INK, ha="right")
        ax.text(196, -CAM_Y - 5, f"카메라 줄 {CAM_Y:.0f}", fontsize=9.5, color=RED, ha="right", va="top", zorder=6)
        ax.set_xlim(-200, 200); ax.set_ylim(-440, -225); ax.set_aspect("equal"); ax.axis("off")
        ax.set_title(title, fontsize=12.5, color=INK)
    fig.text(0.5, 0.03, "한 자리를 위에서 본 그림(아래가 앉은 사람 쪽, 세 칸 모두 탁자 가운데에서 잰 자리로 맞춤). 카메라 줄은 같고 벽만 35 mm 들어온다.",
             ha="center", fontsize=10.5, color="#5a646d")
    fig.subplots_adjust(left=0.01, right=0.99, top=0.87, bottom=0.09, wspace=0.04)
    fig.savefig(path); plt.close(fig)
    return path


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    if "--fit" in sys.argv:
        raise SystemExit(0 if fit(rexx(40, same_shell="--shell" in sys.argv), BACK) else 1)
    print(table())
    for q in (draw_section(REPORTS / "rexx_단면.png"), draw_cams(REPORTS / "rexx_손패카메라.png")):
        print(q)
