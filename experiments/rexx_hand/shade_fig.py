"""카메라가 벽 속(그늘)에 있어도 찍히는 손패 밝기는 그대로라는 것을 단면으로. 2026-12-23 사용자 "벽안에 있으니까 카메라가 그늘안에 있다고".

  ../../hardware/.venv/Scripts/python shade_fig.py → ../../reports/손패카메라_그늘.png
"""
import matplotlib

import frame_fig as ff
import raise_fig as rf

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

INK, SUB, BLUE, LIGHT = ff.INK, ff.SUB, ff.BLUE, "#e0a100"

if __name__ == "__main__":
    fig, ax = plt.subplots(figsize=(10.4, 8.6), dpi=110); fig.subplots_adjust(0.02, 0.2, 0.98, 0.86); p = ff.frame(980, 11.4, True); rf.draw(ax, p, "wall", "", "", "", eyes=False); inner = p.rim.inner_half(p.mech); f = inner - rf.HAND
    ax.fill([inner + 6, inner + 82, inner + 82, inner + 6], [1, 1, 41, 41], color="#000000", alpha=0.2, lw=0, zorder=1.5); ax.annotate("벽 속 = 그늘", (inner + 70, 33), (inner + 112, 62), fontsize=12.5, fontweight="bold", color=INK, ha="center", arrowprops=dict(arrowstyle="-", color=SUB, lw=1))
    arrow = lambda a, b, c, lw=2.4: ax.annotate("", b, a, arrowprops=dict(arrowstyle="-|>", color=c, lw=lw, shrinkA=0, shrinkB=0, mutation_scale=16), zorder=9)
    arrow((inner + 28, 112), (f + 1.5, 23), LIGHT); arrow((inner + 6, 112), (f + 1.5, 9), LIGHT); arrow((inner - 1, 37), (f + 1.5, 17), LIGHT, 1.8)          # 천장 조명 둘 · 벽 안쪽 LED
    arrow((f + 1.5, 24), (inner + 41, 22.6), BLUE); arrow((f + 1.5, 5), (inner + 41, 21.4), BLUE)                                                             # 손패에서 튕겨 나와 렌즈로
    for (y, z), n in (((inner + 22, 102), "①"), ((inner - 22, 6.5), "②"), ((inner + 72, 6), "③")):
        ax.text(y, z, n, fontsize=15, fontweight="bold", color=INK, ha="center", va="center", zorder=10, bbox=dict(boxstyle="circle,pad=0.12", fc="white", ec="none"))
    ax.set_ylim(-70, 120); ax.set_xlim(512, 296)
    fig.text(0.03, 0.945, "카메라는 그늘 속에 있어도 된다", fontsize=19, fontweight="bold", color=INK); fig.text(0.03, 0.905, "사진에 찍히는 것은 손패에서 렌즈로 들어온 빛이다. 벽 속에 넣는 안을 옆에서 자른 모습(앉은 사람이 왼쪽)", fontsize=11, color=SUB)
    fig.text(0.03, 0.15, "①  조명 빛(천장, 벽 안쪽 LED)이 손패 앞면에 닿는다.\n②  그 빛이 튕겨 나와 벽의 창을 지나 렌즈로 들어간다. 사진의 밝기는 이것이 정한다.\n③  카메라 몸통은 그늘 속에 있지만, 몸통에 닿는 빛은 사진에 들어가지 않는다.", fontsize=12.5, color=INK, va="top", linespacing=1.7)
    fig.savefig(ff.HERE.parents[1] / "reports" / "손패카메라_그늘.png"); plt.close(fig)
