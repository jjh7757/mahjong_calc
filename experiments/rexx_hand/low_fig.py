"""정한 안(2026-12-23 사용자 결정: 손패 카메라를 테두리 위에 낮게 얹고, 변마다 두 대를 한 덮개로 감쌈)의 단면 + 정면 그림.

  python -X utf8 low_fig.py → ../../reports/손패카메라_정한안.png      (치수는 low_check.py 와 같은 값 = hardware/ 의 rim_top_low, 덮개는 pod_style = joined)
"""
from pathlib import Path

import matplotlib
import numpy as np

import low_check as lc

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.patches import Circle, Polygon  # noqa: E402

plt.rcParams["font.family"] = ["Malgun Gothic", "DejaVu Sans"]; plt.rcParams["axes.unicode_minus"] = False
INK, SUB, SHELL, FELT, BODY, BLUE, EYE, POD, TILE, GLASS, FACE = "#191919", "#5c5c5c", "#9aa7b3", "#2f8f5b", "#e2dccb", "#2b7de0", "#d9730d", "#c3cbd3", "#e6a5bd", "#7cc4ec", "#aab4be"
HAND = 53.0
FRONT, SF, PANE_T, PANE_TOP, PANE_HW, COVER_HW = -3.0, 13.75, 1.5, 11.75, 15.95, 102.0    # 한 덮개: 앞면(렌즈 끝보다 3 mm 앞) · 앞면 위끝 · 창 판 두께 · 위끝 · 반폭, 덮개 반폭


def foot_s(a):
    """카메라 좌표의 a 평면이 낮춘 테두리 윗면(뒤쪽 비탈)과 만나는 s."""
    h0, z0 = lc.l2w(a, 0.0); g = (lc.T - lc.NBH) / (lc.A[0] - lc.INNER - lc.NB); return (lc.NBH + (h0 - lc.INNER - lc.NB) * g - z0) / (lc.CT + g * lc.ST)


def pod_profile():
    """한 덮개의 단면 겉선(h, z): 앞면 아래 → 앞면 위 → 꼭대기 → 뒤끝 → 받침 → 화면 면 위끝."""
    P = [lc.l2w(FRONT, foot_s(FRONT)), lc.l2w(FRONT, SF), lc.l2w(lc.A1, lc.SQ), lc.l2w(*lc.CH[0]), lc.l2w(*lc.CH[1]), lc.l2w(lc.A2, -lc.SQ), lc.C, lc.l2w(lc.A1, -lc.SQ)]; return np.array(P)


def dim(ax, a, b, text, off=(0, 0), ha="center", va="bottom"):
    ax.annotate("", b, a, arrowprops=dict(arrowstyle="<->", color=INK, lw=1.2, shrinkA=0, shrinkB=0)); m = (np.array(a) + np.array(b)) / 2 + np.array(off); ax.text(m[0], m[1], text, fontsize=11.5, fontweight="bold", color=INK, ha=ha, va=va)


def section(ax):
    I, f = lc.INNER, lc.INNER - HAND
    ax.fill([268, 407, 407, 268], [-125, -125, -1, -1], color=BODY, lw=0); ax.plot([268, I], [0, 0], color=FELT, lw=5, solid_capstyle="butt")
    ax.plot([I, I, lc.A[0]], [lc.NW, lc.T, lc.T], color=SUB, lw=1.2, ls=(0, (4, 3)), zorder=1.5)                                   # 낮추기 전 윗면(점선)
    out = np.array([(I, lc.NW), (I + lc.NB, lc.NBH), lc.A, lc.B, lc.C, lc.D, (418.0, -118.0)]); ax.fill([I, I + 6, I + 6, I], [0, 0, lc.NW + 4, lc.NW], color=SHELL, lw=0, zorder=2); ax.plot(out[:, 0], out[:, 1], color=SHELL, lw=7, solid_joinstyle="miter", zorder=2)
    pp = pod_profile(); ax.add_patch(Polygon(pp, closed=True, fc=POD, ec=SHELL, lw=2, zorder=3))
    tip = np.array([I + lc.SET, lc.HIGH]); b, u = np.array([lc.CT, lc.ST]), np.array([-lc.ST, lc.CT]); r = lambda a0, a1, h: np.array([tip + b * a0 - u * h, tip + b * a1 - u * h, tip + b * a1 + u * h, tip + b * a0 + u * h])
    for P in (r(0, 24, 8.25), r(24, 32, 19)):
        ax.add_patch(Polygon(P, closed=True, fc=INK, ec="none", zorder=5))
    a2 = FRONT + PANE_T; ax.add_patch(Polygon([lc.l2w(FRONT, foot_s(FRONT)), lc.l2w(FRONT, PANE_TOP), lc.l2w(a2, PANE_TOP), lc.l2w(a2, foot_s(a2))], closed=True, fc=GLASS, ec="none", zorder=5.5))      # 렌즈 앞 투명 창
    C, D = np.array(lc.C), np.array(lc.D); uf = (D - C) / np.hypot(*(D - C)); n = np.array([uf[1], -uf[0]]); m = (C + D) / 2; q = np.array([m - uf * 59.5, m + uf * 59.5, m + uf * 59.5 - n * 11.6, m - uf * 59.5 - n * 11.6]); ax.add_patch(Polygon(q, closed=True, fc=BLUE, ec="none", zorder=4)); ax.text(m[0] + 14, m[1], "화면", fontsize=11.5, color=INK, ha="right", va="center")
    ax.fill([f, f - 16.2, f - 16.2, f], [0, 0, 28, 28], color="#ffffff", ec=INK, lw=1.4, zorder=5); ax.fill([f - 10, f - 16.2, f - 16.2, f - 10], [0, 0, 28, 28], color=TILE, ec=INK, lw=0.8, zorder=5); ax.text(f - 8, -13, "손패", ha="center", fontsize=11, color=INK)
    for z in (0.5, 27.5):
        ax.plot([tip[0], f], [tip[1], z], color=BLUE, lw=1.3, ls=(0, (4, 3)), zorder=6)
    for (name, (eh, ez)), ls, (lab, ha, dx, top) in zip(lc.EYES.items(), ("-", (0, (2, 2)), (0, (7, 3))), (("보통 자세", "center", 0, 126), ("숙인 자세", "left", -3, 112), ("기대앉은 자세", "right", 3, 112))):
        t = top / ez; ax.plot([f, f + (eh - f) * t], [0, top], color=EYE, lw=1.8, ls=ls, zorder=6); ax.text(f + (eh - f) * t + dx, top + 2, lab, fontsize=10.5, color=EYE, ha=ha, va="bottom")
    ax.annotate("카메라", tuple(tip + b * 26 + u * 4), (492, 92), fontsize=11.5, color=INK, ha="center", arrowprops=dict(arrowstyle="-", color=SUB, lw=1), zorder=8)
    ax.annotate("카메라 덮개(뚜껑)", tuple(pp[5] + np.array([-2.0, 6.0])), (497, 58), fontsize=11.5, color=INK, ha="center", arrowprops=dict(arrowstyle="-", color=SUB, lw=1), zorder=8)
    ax.annotate("낮춘 벽", (I - 1, lc.NW - 3), (300, 60), fontsize=11.5, color=INK, ha="left", arrowprops=dict(arrowstyle="-", color=SUB, lw=1), zorder=8); ax.text(300, 50, "점선 = 원래 높이", fontsize=10, color=SUB, ha="left")
    ax.text(400, -30, "벽에서 4 cm 뒤 · 렌즈 높이 5 cm(펠트 위)\n21° 내려봄 · 가로 120° 렌즈\n카메라 앞 벽은 4.5 → 1.5 cm 로 낮춤\n덮개 꼭대기 8.3 cm · 렌즈 앞은 투명 창(하늘색)", fontsize=12, color=INK, ha="left", va="top", linespacing=1.6)
    ax.text(290, -105, "탁자 몸통", ha="center", fontsize=11, color=SUB)
    ax.set_xlim(520, 262); ax.set_ylim(-122, 136); ax.set_aspect("equal"); ax.axis("off")
    ax.text(0, 1.0, "옆에서 자른 모습 (카메라 자리, 앉은 사람이 왼쪽)", transform=ax.transAxes, fontsize=13.5, fontweight="bold", color=INK)


def front(ax):
    wall = [(-375, 0), (375, 0), (375, 45), (172, 45), (150, 15), (-150, 15), (-172, 45), (-375, 45)]; ax.add_patch(Polygon(wall, fc=SHELL, ec="none")); ax.plot([-375, 375], [0, 0], color=FELT, lw=4, solid_capstyle="butt")
    ax.add_patch(Polygon([(-150, 15), (150, 15), (172, 45), (-172, 45)], fc="#b9c2cb", ec="none", zorder=1.5))          # 낮춘 면(뒤로 올라가는 비탈)
    zb, zt, zp = lc.l2w(FRONT, foot_s(FRONT))[1], lc.l2w(FRONT, SF)[1], lc.l2w(FRONT, PANE_TOP)[1]                      # 앞면 아래 · 위, 창 위끝(펠트 위)
    ax.add_patch(Polygon([(-COVER_HW, 37), (-COVER_HW, 82.6), (COVER_HW, 82.6), (COVER_HW, 37)], fc=POD, ec=SHELL, lw=1.5, zorder=2)); ax.add_patch(plt.Rectangle((-COVER_HW, zb), 2 * COVER_HW, zt - zb, fc=FACE, ec="none", zorder=2.5))
    for x in (-80, 80):
        ax.add_patch(plt.Rectangle((x - PANE_HW, zb), 2 * PANE_HW, zp - zb, fc=GLASS, ec="none", zorder=3)); ax.add_patch(Circle((x, 50), 8.25, fc=INK, ec="none", zorder=4))
    for i in range(13):
        ax.add_patch(plt.Rectangle((-155 + 21.5 * i, 0), 21, 28, fc="none", ec="white", lw=0.9, ls=(0, (3, 2)), zorder=6))
    ax.add_patch(plt.Rectangle((134, 0), 21, 28, fc="none", ec="white", lw=0.9, ls=(0, (3, 2)), zorder=6))
    for a, b, z, s in ((-150, 150, 96, "낮춘 벽 30 cm"), (-80, 80, 112, "카메라 사이 16 cm")):
        ax.annotate("", (b, z), (a, z), arrowprops=dict(arrowstyle="<->", color=INK, lw=1.2, shrinkA=0, shrinkB=0)); ax.text(0, z + 3, s, fontsize=11.5, fontweight="bold", color=INK, ha="center", va="bottom")
    ax.annotate("덮개 하나 · 폭 20 cm · 높이 8.3 cm", (102, 70), (262, 84), fontsize=11.5, color=INK, ha="center", arrowprops=dict(arrowstyle="-", color=SUB, lw=1)); ax.text(-365, 52, "원래 벽 4.5 cm", fontsize=11, color=SUB, va="bottom")
    ax.set_xlim(-380, 380); ax.set_ylim(-6, 128); ax.set_aspect("equal"); ax.axis("off")
    ax.text(0, 1.1, "탁자 가운데에서 본 모습 (한 변, 폭 75 cm) — 흰 점선 = 손패 14장", transform=ax.transAxes, fontsize=13.5, fontweight="bold", color=INK)


if __name__ == "__main__":
    fig = plt.figure(figsize=(13.4, 11.4), dpi=110); fig.text(0.035, 0.965, "정한 안 — 손패 카메라를 테두리 위에 낮게 얹는다", fontsize=19, fontweight="bold", color=INK)
    fig.text(0.035, 0.94, "변마다 카메라 2대 · 덮개 하나. 파란 점선 = 카메라가 보는 범위, 주황 선 = 앉은 사람이 자기 손패 밑동을 보는 시선(자세 셋)", fontsize=11, color=SUB)
    section(fig.add_axes([0.035, 0.36, 0.93, 0.545])); front(fig.add_axes([0.035, 0.115, 0.93, 0.19]))
    fig.text(0.035, 0.078, "틀 폭 95 cm · 화면 기울기 그대로다. 벽에 구멍이 없다. 읽기(모의 64줄): 화면을 펴서 61 · 그대로 35 → 펴서 읽는 처리가 꼭 있어야 한다.", fontsize=11.5, color=INK)
    fig.text(0.035, 0.052, "기대앉으면 덮개 뒤의 패 밑동이 조금 가려진다(14장 중 12장): 손패가 벽에서 3.7 cm 일 때 2.5 mm, 2.5 cm 일 때 12.7 mm. 보통 · 숙인 자세와 5 cm 이상은 0.", fontsize=11.5, color=INK)
    fig.savefig(Path(__file__).resolve().parents[2] / "reports" / "손패카메라_정한안.png"); plt.close(fig)
