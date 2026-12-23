"""카메라 둘을 한 덮개로 감싸면(2026-12-23 사용자 그림) — 덮개 둘이던 때(12-23 오전까지의 모델)와 견준 그림.

  PYTHONDONTWRITEBYTECODE=1 python -X utf8 cover_one_fig.py → ../../reports/손패카메라_한덮개.png
모양 · 치수는 low_check.py 의 상수(= hardware/camera.py 의 턱)에서 온다. 숫자 줄: 내 패 · 화면 가림은 hardware 모델 보고서 [2-2]
(--pod-style separate / joined) 값이다 — cover_bar_check.py 는 가림 높이를 0.25 mm 단위로 내려 적어 12.2 · 12.5 로 나온다.
패 앞면 빛은 face_light.py 의 계산, 테두리 위 손 · 팔은 frames/store/rim_cov.npz(손패가 선 때만)에서 옮겨 적은 값이다.
"""
from pathlib import Path

import matplotlib

import low_check as lc

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.patches import Circle, Polygon, Rectangle  # noqa: E402

plt.rcParams["font.family"] = ["Malgun Gothic", "DejaVu Sans"]; plt.rcParams["axes.unicode_minus"] = False
INK, SUB, SHELL, FELT, POD, FACE, BLUE, LOW = "#191919", "#5c5c5c", "#9aa7b3", "#2f8f5b", "#c3cbd3", "#aab4be", "#2b7de0", "#b9c2cb"
TOP, BOT, FT, FB = 82.6, 42.1, 61.7, 39.0                     # 덮개 꼭대기 · 뒤끝 아래 · 앞면 위 · 앞면 아래(펠트 위 mm)
HALF = lc.OFF + lc.SQ                                        # 한 덮개 반폭 102
CASES = (("오전까지 — 덮개 둘 (4.4 cm 씩)", [(-lc.OFF - lc.SQ, -lc.OFF + lc.SQ), (lc.OFF - lc.SQ, lc.OFF + lc.SQ)],
          ("안 가림 (어느 자세든)", "7장의 밑동, 최대 12.5 mm", "덮개 뒤만, 맨 위 1 mm", "매장 탁자의 81%", "16%")),
         ("그림대로(지금 모델) — 한 덮개 (20 cm)", [(-HALF, HALF)],
          ("안 가림 (어느 자세든) — 같음", "12장의 밑동, 최대 12.7 mm — 깊이는 거의 같고 장수가 늚", "화면 폭 전체, 맨 위 1 mm", "매장 탁자의 81% — 같음", "17% — 거의 같음")))
ROWS = ("내 패 — 매장에서 잰 자리(벽에서 5.3 cm)", "내 패 — 벽에 바짝(2.5 cm) 붙이고 기대앉을 때", "내 화면 — 앞으로 숙일 때", "패 앞면에 드는 빛", "이 자리 테두리에 손 · 팔이 올라와 있던 때")


def inner(ax, spans):
    """탁자 가운데에서 본 모습(안쪽): 낮춘 벽 · 손패 · 덮개 · 렌즈."""
    wall = [(-375, 0), (375, 0), (375, 45), (172, 45), (150, 15), (-150, 15), (-172, 45), (-375, 45)]; ax.add_patch(Polygon(wall, fc=SHELL, ec="none")); ax.plot([-375, 375], [0, 0], color=FELT, lw=4, solid_capstyle="butt")
    ax.add_patch(Polygon([(-150, 15), (150, 15), (172, 45), (-172, 45)], fc=LOW, ec="none", zorder=1.5))
    for a, b in spans:
        ax.add_patch(Rectangle((a, 37), b - a, TOP - 37, fc=POD, ec=INK, lw=1.4, zorder=2))
        if len(spans) == 1:
            ax.add_patch(Rectangle((a, FB), b - a, FT - FB, fc=FACE, ec="none", zorder=2.5))
    for x in (-lc.OFF, lc.OFF):
        if len(spans) == 2:
            ax.add_patch(Circle((x, 50), lc.R0, fc=FACE, ec=INK, lw=1.0, zorder=3))
        ax.add_patch(Circle((x, 50), 8.25, fc=INK, ec="none", zorder=4))
    for i in range(14):
        ax.add_patch(Rectangle((-150.5 + 21.5 * i, 0), 21, 28, fc="none", ec="white", lw=1.0, ls=(0, (3, 2)), zorder=6))
    ax.set_xlim(-250, 250); ax.set_ylim(-8, 100); ax.set_aspect("equal"); ax.axis("off")


def outer(ax, spans):
    """앉은 사람 쪽에서 본 모습(바깥): 화면 면 · 화면 · 그 위의 덮개."""
    ax.add_patch(Polygon([(-475, -112), (475, -112), (475, 33), (-475, 33)], fc=SHELL, ec="none")); ax.add_patch(Polygon([(-475, 33), (475, 33), (462, 45), (-462, 45)], fc=LOW, ec="none"))
    ax.add_patch(Rectangle((-97, -92.5), 194, 115, fc=BLUE, ec="none", zorder=3)); ax.text(0, -35, "화면", color="white", fontsize=12, fontweight="bold", ha="center", va="center", zorder=4)
    for a, b in spans:
        ax.add_patch(Polygon([(a, 33), (a, TOP - 3), (a + 3, TOP), (b - 3, TOP), (b, TOP - 3), (b, 33)], fc=POD, ec=INK, lw=1.4, zorder=2))
    ax.set_xlim(-250, 250); ax.set_ylim(-116, 100); ax.set_aspect("equal"); ax.axis("off")


def dim(ax, a, b, z, text):
    ax.annotate("", (b, z), (a, z), arrowprops=dict(arrowstyle="<->", color=INK, lw=1.2, shrinkA=0, shrinkB=0)); ax.text((a + b) / 2, z + 3, text, fontsize=11.5, fontweight="bold", color=INK, ha="center", va="bottom")


if __name__ == "__main__":
    fig = plt.figure(figsize=(13.6, 10.9), dpi=110)
    fig.text(0.03, 0.962, "카메라 둘을 한 덮개로 감싸면 — 덮개 둘이던 때와 견줌", fontsize=19, fontweight="bold", color=INK)
    fig.text(0.03, 0.936, "한 변의 가운데 50 cm 를 안쪽 · 바깥쪽에서 본 모습. 검정 원 = 렌즈, 회색 = 덮개, 흰 점선 = 손패 14장. 카메라 자리 · 높이 · 방향은 둘이 같다.", fontsize=11, color=SUB)
    for k, (title, spans, vals) in enumerate(CASES):
        x0 = 0.03 + 0.485 * k
        fig.text(x0, 0.895, title, fontsize=14.5, fontweight="bold", color=INK)
        fig.text(x0, 0.868, "탁자 가운데에서 본 모습", fontsize=11.5, color=SUB); a1 = fig.add_axes([x0, 0.728, 0.455, 0.132]); inner(a1, spans)
        fig.text(x0, 0.698, "앉은 사람 쪽에서 본 모습", fontsize=11.5, color=SUB); a2 = fig.add_axes([x0, 0.436, 0.455, 0.255]); outer(a2, spans)
        if k == 0:
            dim(a1, -lc.OFF, lc.OFF, 86, "카메라 사이 16 cm")
        else:
            dim(a1, -HALF, HALF, 86, "덮개 20 cm"); a2.text(0, 87, "화면(19.4 cm)과 폭이 거의 같다 · 테두리 위로 3.8 cm", fontsize=11, color=INK, ha="center", va="bottom")
        for i, (row, val) in enumerate(zip(ROWS, vals)):
            y = 0.405 - 0.064 * i; fig.text(x0, y, row, fontsize=11, color=SUB); fig.text(x0, y - 0.027, val, fontsize=13, fontweight="bold", color=INK)
    fig.text(0.03, 0.062, "카메라가 손패를 보는 것은 둘이 같다(14장 모두, 가림 0). 덮개 바깥 끝이 덮개 둘이던 때와 같은 자리라 사이 12 cm 만 메워진다 — 그 틈에만 손이 있던 때는 0.6% 였다.", fontsize=11.3, color=INK)
    fig.text(0.03, 0.036, "숫자는 입체 모델 · 계산 · 매장 녹화에서 온 값이고 실물로 잰 것은 아니다. 덮개 속 구조(뚜껑 · 렌즈 앞 창)는 입체 그림(손패카메라_한덮개_입체.png)에 있다.", fontsize=11.3, color=SUB)
    out = Path(__file__).resolve().parents[2] / "reports" / "손패카메라_한덮개.png"; fig.savefig(out); plt.close(fig); print(out)
