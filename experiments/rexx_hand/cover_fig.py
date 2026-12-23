"""손패 카메라 덮개(턱)를 크게 그린 단면 — 지금 모델에 있는 것과, 더하자고 한 것(스케치)(2026-12-23 사용자 "카메라를 보호해줄 덮개가 필요하지 않을까").

  PYTHONDONTWRITEBYTECODE=1 python -X utf8 cover_fig.py → ../../reports/손패카메라_덮개.png
왼쪽 칸의 모양 · 치수는 hardware/camera.py 의 camera_pod 와 같은 값(low_check.py 의 상수)이다. 오른쪽 칸은 제안 스케치라 치수는 어림이고 모델에는 아직 없다.
"""
import sys
from pathlib import Path

import matplotlib
import numpy as np

import low_check as lc

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.patches import Polygon  # noqa: E402

plt.rcParams["font.family"] = ["Malgun Gothic", "DejaVu Sans"]; plt.rcParams["axes.unicode_minus"] = False
INK, SUB, SHELL, POD, CAP, RED, GLASS, GOOD = "#191919", "#5c5c5c", "#9aa7b3", "#c3cbd3", "#e3e8ec", "#d64545", "#2b7de0", "#2f8f5b"
HERE = Path(__file__).resolve().parent; W = lambda a, s: lc.l2w(a, s)          # 카메라 좌표(렌즈 끝에서 뒤로 a, 광축 위로 s) → 단면(h, z)


def outline():
    return [W(0, -lc.R0), W(0, lc.R0), W(lc.A1, lc.SQ), W(*lc.CH[0]), W(*lc.CH[1]), W(lc.A2, -lc.SQ), lc.C, W(lc.A1, -lc.SQ)]


def box(a0, a1, h):
    return [W(a0, -h), W(a1, -h), W(a1, h), W(a0, h)]


def base(ax):
    I = lc.INNER; out = np.array([(I, 0.0), (I, lc.NW), (I + lc.NB, lc.NBH), lc.A, lc.B, lc.C, (lc.C[0] + 9.6, lc.C[1] - 36.0)]); ax.plot(out[:, 0], out[:, 1], color=SHELL, lw=9, solid_joinstyle="miter", solid_capstyle="butt", zorder=2)
    ax.plot([I - 30, I], [0, 0], color="#2f8f5b", lw=5, solid_capstyle="butt", zorder=1)


def camera(ax, back=0.0):
    for P in (box(back, back + 24, 8.25), box(back + 24, back + 32, 19)):
        ax.add_patch(Polygon(P, closed=True, fc=INK, ec="none", zorder=6))


def now(ax):
    base(ax); ax.add_patch(Polygon(outline(), closed=True, fc=POD, ec=INK, lw=1.6, zorder=3))
    for P in (box(0, 12, 9.25), box(12, 21, 11.5), box(21, 32.5, 19.5)):          # 속: 렌즈 구멍 · 렌즈 받침 자리 · 보드 방
        ax.add_patch(Polygon(P, closed=True, fc="#ffffff", ec="none", zorder=4))
    camera(ax)
    a, b = np.array(W(0, -9.25)), np.array(W(0, 9.25)); ax.plot([a[0], b[0]], [a[1], b[1]], color=RED, lw=3.2, zorder=8)
    ax.annotate("렌즈 앞이 열려 있다\n(지름 1.85 cm 구멍)", tuple((a + b) / 2), (376, 86), fontsize=11.5, color=RED, ha="right", va="center", arrowprops=dict(arrowstyle="-", color=RED, lw=1.2), zorder=9)
    ax.annotate("덮개 — 틀과 한 몸\n(껍질 두께 2.5 mm)", W(28, 21.2), (455, 92), fontsize=11.5, color=INK, ha="center", va="center", arrowprops=dict(arrowstyle="-", color=SUB, lw=1), zorder=9)
    ax.annotate("카메라\n(렌즈 + 보드)", W(27, 6), (466, 66), fontsize=11.5, color=INK, ha="center", va="center", arrowprops=dict(arrowstyle="-", color=SUB, lw=1), zorder=9)
    ax.text(499, 16, "통짜라 열 수 없다\n→ 카메라를 넣고 뺄\n   뚜껑이 없다", fontsize=11.5, color=RED, ha="left", va="center", linespacing=1.5)
    ax.text(399, 22, "낮춘 벽", fontsize=10.5, color=SUB, ha="left"); ax.text(383, 4, "펠트", fontsize=10.5, color=SUB, ha="center")


def clip(P, s0, keep_above):
    """카메라 좌표 다각형을 s = s0 선으로 자른 한쪽."""
    out = []
    for i in range(len(P)):
        p, q = P[i], P[(i + 1) % len(P)]; ip, iq = (p[1] >= s0) == keep_above, (q[1] >= s0) == keep_above
        if ip:
            out.append(p)
        if ip != iq:
            t = (s0 - p[1]) / (q[1] - p[1]); out.append((p[0] + t * (q[0] - p[0]), s0))
    return out


def plan(ax):
    base(ax)
    L = [(0, -lc.R0), (0, lc.R0), (lc.A1, lc.SQ), lc.CH[0], lc.CH[1], (lc.A2, -lc.SQ), (lc.A1, -lc.SQ)]; S0 = -13.0
    ax.add_patch(Polygon(outline(), closed=True, fc=POD, ec=INK, lw=1.6, zorder=3))                                   # 밑받침(틀과 한 몸)
    ax.add_patch(Polygon([W(*p) for p in clip(L, S0, True)], closed=True, fc=CAP, ec=INK, lw=1.6, zorder=3.5))          # 뚜껑(떼어 냄)
    for P in (box(2.5, 12, 9.25), box(12, 21, 11.5), box(21, 32.5, 19.5)):
        ax.add_patch(Polygon(P, closed=True, fc="#ffffff", ec="none", zorder=4))
    camera(ax, 2.5)
    ax.add_patch(Polygon(box(0.4, 2.1, 10.6), closed=True, fc=GLASS, ec="none", alpha=0.85, zorder=8))                   # 투명 창
    a, b = np.array(W(-0.5, S0)), np.array(W(lc.A2 + 0.5, S0)); ax.plot([a[0], b[0]], [a[1], b[1]], color=GOOD, lw=2.2, ls=(0, (5, 3)), zorder=9)
    ax.annotate("렌즈 앞 투명 창\n(더러워지면 갈아 끼움)", W(1.2, 0), (376, 86), fontsize=11.5, color=GLASS, ha="right", va="center", arrowprops=dict(arrowstyle="-", color=GLASS, lw=1.2), zorder=9)
    ax.annotate("뚜껑 — 나사 둘로 떼어 냄\n(모서리는 둥글게)", W(26, 21.2), (455, 92), fontsize=11.5, color=INK, ha="center", va="center", arrowprops=dict(arrowstyle="-", color=SUB, lw=1), zorder=9)
    ax.annotate("나뉘는 선", W(33, S0), (499, 44), fontsize=11.5, color=GOOD, ha="left", va="center", arrowprops=dict(arrowstyle="-", color=GOOD, lw=1.2), zorder=9)
    ax.text(499, 16, "밑받침은 틀과 한 몸\n(카메라를 여기 얹고\n 뚜껑을 덮는다)", fontsize=11.5, color=INK, ha="left", va="center", linespacing=1.5)
    ax.text(399, 22, "낮춘 벽", fontsize=10.5, color=SUB, ha="left"); ax.text(383, 4, "펠트", fontsize=10.5, color=SUB, ha="center")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8"); fig = plt.figure(figsize=(13.6, 6.9), dpi=110)
    fig.text(0.03, 0.935, "손패 카메라 덮개 — 지금 모델과 더하자는 것", fontsize=19, fontweight="bold", color=INK); fig.text(0.03, 0.885, "카메라 자리를 옆에서 자른 모습(앉은 사람이 왼쪽, 손패는 오른쪽 바깥). 검정 = 카메라, 회색 = 덮개, 굵은 회색 선 = 틀", fontsize=11, color=SUB)
    for k, (f, title, col) in enumerate(((now, "지금 모델 — 몸통은 덮개 속, 렌즈 앞은 열림", INK), (plan, "더하자는 것 — 스케치(아직 모델에 없음, 치수는 어림)", INK))):
        ax = fig.add_axes([0.03 + 0.485 * k, 0.11, 0.465, 0.70]); f(ax); ax.set_xlim(502, 372); ax.set_ylim(-4, 104); ax.set_aspect("equal"); ax.axis("off"); fig.text(0.03 + 0.485 * k, 0.825, title, fontsize=13.5, fontweight="bold", color=col)
    fig.text(0.03, 0.035, "창을 넣으려면 렌즈를 2 ~ 3 mm 물리거나 덮개 앞을 그만큼 내야 한다 → 모델을 다시 맞추고 가림 · 겹침을 다시 봐야 한다. 창에 조명이 비치는지는 실물로만 알 수 있다.", fontsize=11.3, color=INK)
    out = HERE.parents[1] / "reports" / "손패카메라_덮개.png"; fig.savefig(out); plt.close(fig); print(out)
