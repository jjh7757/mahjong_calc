"""눈으로 다시 잰 네 손패에 자를 얹은 그림 + 11-14 에 잰 값의 분포: python -X utf8 recheck_fig.py → ../../reports/손패거리_다시재기.png
사진은 recheck_hand.py 가 푼 자세로 펠트 바닥에 맞춰 편 것이다(바닥 위의 거리가 어디서나 같은 눈금). 사람 손이 안 나오는 자리만 잘랐다."""
import csv
from pathlib import Path

import cv2
import matplotlib
import numpy as np

import recheck_hand as rh

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.patches import Rectangle  # noqa: E402

plt.rcParams["font.family"] = ["Malgun Gothic", "DejaVu Sans"]; plt.rcParams["axes.unicode_minus"] = False
HERE = Path(__file__).resolve().parent; EXP = HERE.parent; INK, SUB, BLUE, PALE, RED = "#191919", "#5c5c5c", "#257de0", "#b9d3f3", "#d64545"; Z = 6        # 1 mm = 6 화소
PICK = (("20261031_170105", "위", "10-31 사진", 5), ("20261107_153311", "왼쪽", "11-07 사진", -20), ("20261107_154417", "오른쪽", "11-07 사진", 25), ("f_1794635907414", "왼쪽", "11-14 대국", 20))


def photo(name):
    return cv2.imread(str(EXP / "visit_20261114" / "head_rec" / "rec_20261114_125617" / f"{name}.jpg" if name[:2] == "f_" else EXP / f"visit_{name[:8]}" / "captures" / name / "original.jpg"))[..., ::-1]


def plan(name, side, x0, w=112, d0=-14, d1=88):
    """그 자리의 벽을 아래로 두고 펠트 바닥에 맞춰 편 그림. 가로 = 변을 따라 mm, 세로 = 벽에서 안쪽으로 mm."""
    p = rh.P[name]; L = rh.gauge(p); at = rh.solve(p, L)[0]; e = np.array(rh.OUT[side], float); a = np.array([-e[1], e[0]]); q = np.array([(500, 500), (1000, 500), (1000, 1000), (500, 1000)], float)
    H, _ = cv2.findHomography(np.array([at(v, 0) for v in q]), q); X, D = np.meshgrid(np.arange(x0 - w / 2, x0 + w / 2, 1 / Z), np.arange(d1, d0, -1 / Z)); P = X[..., None] * a + (L - D)[..., None] * e
    uv = np.c_[P.reshape(-1, 2), np.ones(X.size)] @ H.T; uv = (uv[:, :2] / uv[:, 2:]).astype(np.float32); im = cv2.remap(photo(name), uv[:, 0].reshape(X.shape), uv[:, 1].reshape(X.shape), cv2.INTER_CUBIC)
    hand = next(h for h in p["hands"] if h[0] == side); d = np.mean([L - at(v, rh.H) @ e for v in hand[1]]); return im, d, (x0 - w / 2, x0 + w / 2, d0, d1)


if __name__ == "__main__":
    fig = plt.figure(figsize=(13.2, 8.5), dpi=110); fig.text(0.02, 0.952, "우리 매장 손패는 벽에서 5 cm 남짓 — 눈으로 다시 재도 같다", fontsize=19, fontweight="bold", color=INK)
    fig.text(0.02, 0.917, "사진을 펠트 바닥에 맞춰 펴고 자를 얹었다. 파란 점선 = 손패 앞면이 바닥에 닿는 자리. 패가 서 있어서 윗면은 그보다 벽 쪽으로 약 1 cm 밀려 보인다.", fontsize=11, color=SUB)
    for i, (name, side, day, x0) in enumerate(PICK):
        im, d, box = plan(name, side, x0); ax = fig.add_axes([0.02 + 0.243 * i, 0.535, 0.231, 0.335]); ax.imshow(im, extent=box, aspect="equal"); ax.axis("off"); l, r = box[:2]; x = l + 15
        ax.plot([l, r], [0, 0], color="#ffd400", lw=2); ax.text(r - 2, -3, "벽", color=INK, fontsize=11, ha="right", va="top", fontweight="bold"); ax.plot([l, r], [d, d], color=BLUE, lw=2.2, ls=(0, (4, 3)))
        ax.add_patch(Rectangle((x - 5, 0), 10, 80, fc="white", ec=INK, lw=0.8, alpha=0.93, zorder=4))
        for k in range(0, 81, 5):
            ax.plot([x - 5, x - (0 if k % 10 == 0 else 2.5)], [k, k], color=INK, lw=0.9, zorder=5)
            if k % 10 == 0 and 0 < k < 80:
                ax.text(x + 0.6, k, f"{k // 10}", fontsize=9, color=INK, ha="left", va="center", zorder=5)
        ax.annotate("", (x + 12, d), (x + 12, 0), arrowprops=dict(arrowstyle="<->", color="white", lw=2.2, shrinkA=0, shrinkB=0), zorder=6); ax.text(x + 16, d * 0.42, f"{d / 10:.1f} cm", color="white", fontsize=17, fontweight="bold", va="center", zorder=6)
        ax.set_xlim(l, r); ax.set_ylim(box[2], box[3]); ax.set_title(day, fontsize=12, color=INK, loc="left", fontweight="bold")
    A = np.array([float(q["d"]) for f in ("h2", "h3") for q in csv.DictReader(open(HERE / "frames" / "store" / f"{f}.csv", encoding="utf-8"))]); b = np.arange(15, 105, 5); n = np.histogram(A, b)[0] / len(A) * 100; ax = fig.add_axes([0.05, 0.065, 0.90, 0.375])
    for x, v in zip(b, n):
        ax.add_patch(Rectangle((x + 0.25, 0), 4.5, v, fc=BLUE if 40 <= x < 70 else PALE, lw=0))
    m = np.median(A); s = 100 * np.mean((A >= 40) & (A < 70)); ax.set_xlim(10, 105); ax.set_ylim(0, n.max() * 1.18); ax.set_yticks([]); ax.set_xticks(range(20, 101, 10)); ax.set_xticklabels([f"{k // 10} cm" for k in range(20, 101, 10)], fontsize=11); ax.tick_params(length=0, colors=SUB)
    for k in ("left", "right", "top"):
        ax.spines[k].set_visible(False)
    ax.spines["bottom"].set_color("#b5b5b5"); ax.text(55, n.max() * 1.09, f"열 번 중 여덟 번은 4 ~ 7 cm ({s:.0f}%), 한가운데 {m / 10:.1f} cm", ha="center", fontsize=13, fontweight="bold", color=INK)
    ax.plot([94, 94], [0, n.max() * 0.42], color=RED, lw=2.2); ax.text(94, n.max() * 0.45, "지금 도면이\n가정한 9.4 cm", ha="center", va="bottom", fontsize=11.5, color=INK, linespacing=1.3)
    fig.text(0.02, 0.472, f"11-14 대국 20판에서 10초마다 잰 {len(A):,}번 — 벽에서 손패 앞면까지", fontsize=13.5, fontweight="bold", color=INK); fig.savefig(HERE.parents[1] / "reports" / "손패거리_다시재기.png"); plt.close(fig); print(f"가운데 {m:.1f}, 4 ~ 7 cm {s:.0f}%")
