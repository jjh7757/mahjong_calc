"""벽을 탁자 가운데에서 바라본 모습: 지금 도면(렌즈 구멍) · 벽 속 4 cm 뒤(긴 창) · 테두리 위에 낮게(구멍 없음). 2026-12-23 사용자 "벽쪽이 길게 뚫려 있어야 될거 같은데".

  python -X utf8 slot_fig.py → ../../reports/손패카메라_벽창.png      (치수는 slot_calc.py 와 같은 값)
"""
from pathlib import Path

import matplotlib

import slot_calc as sc

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.patches import Circle, Polygon, Rectangle  # noqa: E402

plt.rcParams["font.family"] = ["Malgun Gothic", "DejaVu Sans"]; plt.rcParams["axes.unicode_minus"] = False
INK, SUB, SHELL, FELT, HOLE, LED = "#191919", "#5c5c5c", "#9aa7b3", "#2f8f5b", "#20242a", "#e9c46a"


def base(ax, title, note, wall=None):
    ax.add_patch(Polygon(wall or [(-375, 0), (375, 0), (375, 45), (-375, 45)], fc=SHELL, ec="none")); ax.plot([-375, 375], [0, 0], color=FELT, lw=4, solid_capstyle="butt")
    for i in range(13):                                    # 손패 13장이 서는 자리(벽에서 5 cm 앞이라 벽을 가리지는 않는다 — 자리만 점선으로)
        ax.add_patch(Rectangle((-136.5 + 21 * i, 0), 21, 28, fc="none", ec="white", lw=0.9, ls=(0, (3, 2)), zorder=6))
    ax.text(-375, 97, title, fontsize=14, fontweight="bold", color=INK, va="bottom"); ax.text(-375, -12, note, fontsize=11.5, color=INK, va="top", linespacing=1.55)
    ax.set_xlim(-380, 380); ax.set_ylim(-4, 96); ax.set_aspect("equal"); ax.axis("off")


def dim(ax, a, b, z, text):
    ax.annotate("", (b, z), (a, z), arrowprops=dict(arrowstyle="<->", color=INK, lw=1.4, shrinkA=0, shrinkB=0)); ax.text((a + b) / 2, z + 3, text, fontsize=11.5, fontweight="bold", color=INK, ha="center", va="bottom")


if __name__ == "__main__":
    fig, ax = plt.subplots(3, 1, figsize=(13.2, 10.8), dpi=110); fig.subplots_adjust(0.03, 0.08, 0.97, 0.86, hspace=1.25); fig.text(0.03, 0.95, "벽 속에 넣으면 벽에 긴 창이 뚫린다", fontsize=19, fontweight="bold", color=INK)
    fig.text(0.03, 0.915, "탁자 가운데에서 한 변의 벽을 바라본 모습(벽 폭 75 cm). 흰 점선 = 손패 13장이 서는 자리, 노란 띠 = LED", fontsize=11, color=SUB)
    led = lambda a: a.add_patch(Rectangle((-240, 33), 480, 8, fc=LED, ec="none", alpha=0.9))
    base(ax[0], "지금 도면 — 카메라가 벽에 바짝", "렌즈 머리만 내다보는 지름 2 cm 구멍 둘."); led(ax[0])
    for x in (-80, 80):
        ax[0].add_patch(Circle((x, 22), 9.75, fc=HOLE, ec="none", zorder=5))
    a, b = sc.window(120); base(ax[1], "③ 벽 속에 넣고 4 cm 뒤 — 긴 창 둘", "그대로 열어 두면 점봉 · 먼지 · 튄 음료 · 손가락이 들어간다 → 투명 덮개가 필요하다.\n덮개를 똑바로 세우면 검은 거울이 되어 맞은편에 내 패 아랫부분이 비친다 → 10 ~ 15° 숙여 단다.\n가운데 기둥은 남겨야 한다. 없애면 팔로 눌렀을 때 창 위가 1 cm 쯤 휜다(어림)."); led(ax[1])
    for s in (-1, 1):
        ax[1].add_patch(Rectangle((min(s * a, s * b), sc.LO), b - a, sc.HI - sc.LO, fc=HOLE, ec="none", zorder=5))
    dim(ax[1], a, b, 50, f"창 하나 {(b - a) / 10:.1f} cm × 2 cm"); dim(ax[1], -b, b, 72, f"끝에서 끝 {2 * b / 10:.1f} cm")
    base(ax[2], "② 테두리 위에 낮게 얹음 — 벽에 구멍 없음", "구멍은 없다. 대신 카메라 앞 30 cm 쯤은 벽을 2 cm 로 낮추고, 그 뒤에 카메라 턱 둘이 솟는다.", [(-375, 0), (375, 0), (375, 45), (172, 45), (150, 18), (-150, 18), (-172, 45), (-375, 45)])
    for x in (-80, 80):
        ax[2].add_patch(Rectangle((x - 22.5, 18), 45, 62, fc="#c3cbd3", ec="none", zorder=2)); ax[2].add_patch(Circle((x, 50), 8.2, fc=HOLE, ec="none", zorder=5))
    dim(ax[2], -150, 150, 84, "낮춘 벽 30 cm")
    fig.savefig(Path(__file__).resolve().parents[2] / "reports" / "손패카메라_벽창.png"); plt.close(fig)
