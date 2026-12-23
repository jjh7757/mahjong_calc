"""틀 단면 그림: ../../hardware/.venv/Scripts/python frame_fig.py → ../../reports/손패카메라_틀단면.png
실제 카메라 두께(약 32 mm)를 넣었을 때 지금 틀(95 cm)에서 물릴 수 있는 한계와, 틀을 98 cm 로 되돌렸을 때. 치수는 hardware/params.py 와 shell.levels 에서 읽는다."""
import math
import sys
from pathlib import Path

import matplotlib
import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "hardware"))
import shell as sh  # noqa: E402
import table_envelope as te  # noqa: E402
from params import make_params  # noqa: E402

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

plt.rcParams["font.family"] = ["Malgun Gothic", "DejaVu Sans"]; plt.rcParams["axes.unicode_minus"] = False
INK, SUB, BLUE, SHELL, FELT, BODY, RED = "#191919", "#5c5c5c", "#257de0", "#9aa7b3", "#2f8f5b", "#e2dccd", "#d64545"
LENS, BOARD, REAR, HAND = 24.0, 1.6, 6.4, 53.0            # 실제 카메라(보드 앞 ~ 렌즈 끝 · 보드 · 뒷부품), 매장에서 잰 벽 ~ 손패


def frame(outer=950.0, tilt=15.0, wide=False):
    p = make_params("concept"); s, r = p.shell, p.rim; r.outer_w = outer; s.face_tilt = tilt; s.skirt_in = 57.0 + (outer - 950) / 2
    if wide:                                              # 화면이 물러난 만큼 윗띠를 넓힘
        s.top_band_w = r.outer_half - s.face_h * math.tan(math.radians(tilt)) - 0.6 - s.edge_bevel_w - r.inner_half(p.mech)
    return p


def draw(ax, p, back, title, sub, note):
    fz = te.felt_z(p); L = {k: (v[1], v[0] - fz) for k, v in sh.levels(p).items()}; inner, w, s, d = p.rim.inner_half(p.mech), p.shell.inner_wall_t, p.shell, p.display; H = p.rim.h_above_felt
    ax.fill([290, 407, 407, 290], [-125, -125, -1, -1], color=BODY, lw=0); ax.plot([290, inner], [0, 0], color=FELT, lw=5, solid_capstyle="butt")
    out = np.array([(inner, H), L["A"], L["B"], L["C"], L["D"], L["E"]]); t = s.wall_t
    ax.plot(out[:, 0], out[:, 1], color=SHELL, lw=7, solid_joinstyle="miter", zorder=2)
    for a, b in ((0, 6), (29, H)):                        # 안쪽 벽: 창(6 ~ 29)만 비움
        ax.fill([inner, inner + w, inner + w, inner], [a, a, b, b], color=SHELL, lw=0, zorder=2)
    ax.fill([inner, inner + w, inner + w, inner], [6, 6, 29, 29], color=BLUE, alpha=0.25, lw=0, zorder=2)
    C, D = np.array(L["C"]), np.array(L["D"]); u = (D - C) / np.hypot(*(D - C)); n = np.array([u[1], -u[0]]); m = C + (D - C) * d.flush_pos; h, k = d.outer_wh[1] / 2, d.thickness; q = np.array([m - u * h, m + u * h, m + u * h + n * k, m - u * h + n * k]); ax.fill(q[:, 0], q[:, 1], color=BLUE, lw=0, zorder=3)
    z, y = p.camera.mount_h_above_felt, inner + p.camera.lens_recess + back; ax.fill([y, y + LENS, y + LENS, y], [z - 8.2, z - 8.2, z + 8.2, z + 8.2], color=INK, zorder=5); ax.fill(np.array([0, BOARD, BOARD, 0]) + y + LENS, [z - 19, z - 19, z + 19, z + 19], color=INK, zorder=5); ax.fill(np.array([0, REAR, REAR, 0]) + y + LENS + BOARD, [z - 14, z - 14, z + 14, z + 14], color="#555555", zorder=5)
    f = inner - HAND; ax.fill([f, f - 16.2, f - 16.2, f], [0, 0, 28, 28], color="#ffffff", ec=INK, lw=1.4, zorder=5); ax.fill([f - 10, f - 16.2, f - 16.2, f - 10], [0, 0, 28, 28], color="#e6a5bd", ec=INK, lw=0.8, zorder=5)
    for b in (0.5, 27.5):
        ax.plot([y, f], [z, b], color=BLUE, lw=1.2, ls=(0, (4, 3)), zorder=4)
    y0 = inner + p.camera.lens_recess; ax.plot([y0, y0], [47, 62], color=SUB, lw=1); ax.plot([y, y], [47, 62], color=SUB, lw=1); ax.annotate("", (y, 57), (y0, 57), arrowprops=dict(arrowstyle="<->", color=INK, lw=1.6, shrinkA=0, shrinkB=0)); ax.text(y + 3, 57, f"{back / 10:g} cm 뒤로", fontsize=12.5, fontweight="bold", color=INK, va="center")
    ax.text(f - 8, 33, "손패", ha="center", fontsize=11, color=INK); ax.text(345, -14, "탁자 몸통", ha="center", fontsize=11, color=SUB); g = m + n * 5.8; ax.text(*(m - n * 9 + u * 6), "화면", fontsize=11.5, color=INK, ha="left", va="center"); ax.text(300, 100, title, fontsize=15, fontweight="bold", color=INK); ax.text(300, 86, sub, fontsize=11, color=SUB)
    ax.annotate("카메라", (y + 12, z - 8), (y - 6, -44), fontsize=11.5, color=INK, ha="center", arrowprops=dict(arrowstyle="-", color=SUB, lw=1)); ax.text(300, -140, note, fontsize=11.5, color=INK, va="top", linespacing=1.5); ax.set_xlim(296, 508); ax.set_ylim(-172, 108); ax.set_aspect("equal"); ax.axis("off")


if __name__ == "__main__":
    fig, ax = plt.subplots(1, 2, figsize=(14, 9.4), dpi=105); fig.subplots_adjust(0.01, 0.01, 0.99, 0.93, 0.03); fig.text(0.02, 0.955, "더 물리려면 카메라 뒤의 화면을 바깥으로 비켜야 한다", fontsize=18, fontweight="bold", color=INK)
    draw(ax[0], frame(), 15, "지금 틀 — 폭 95 cm, 화면 15° 기울기", "앉은 사람이 오른쪽. 옆에서 자른 모습", "실제 카메라는 두께가 약 3.2 cm 라\n1.5 cm 쯤 물리면 뒤가 화면에 거의 닿는다.")
    draw(ax[1], frame(980, 11.4, True), 40, "고친 틀 — 폭 98 cm, 화면 11° 기울기", "처음 콘셉트의 폭으로 되돌리고 화면을 4° 더 세움", "4 cm 물려도 화면까지 4 mm 가 남는다.\n무릎이 들어가는 자리는 지금과 같다.")
    fig.savefig(HERE.parents[1] / "reports" / "손패카메라_틀단면.png"); plt.close(fig)
