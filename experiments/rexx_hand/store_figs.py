"""매장 실측 그림 두 장: python store_figs.py
  frames/store/잰_모습.jpg          실제 장면에 네 자리 거리를 적은 것(손이 나오므로 git 에 안 올림)
  ../../reports/손패_매장실측.png   거리 비교(매장 · REXX · 유튜브 사진)와, 잰 손패를 틀 도면에 놓았을 때 카메라 두 대에 안 보이는 패
"""
import csv
import sys
from pathlib import Path

import matplotlib
import numpy as np
from PIL import Image

import store_cover as sc
import store_measure as sm

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

plt.rcParams["font.family"] = ["Malgun Gothic", "DejaVu Sans"]; plt.rcParams["axes.unicode_minus"] = False
HERE = Path(__file__).resolve().parent; REC = HERE.parent / "visit_20261114" / "head_rec" / "rec_20261114_125617"
INK, SUB, GRID = "#191919", "#5c5c5c", "#e4e4e4"
BLUE, ORANGE, GRAY = "#257de0", "#f47230", "#8a8a8a"           # 매장 · REXX · 유튜브 사진
GREEN, RED = "#1f9d3a", "#d93025"                             # 보임 · 안 보임(글로도 적음)
NEW = (40, 120)                                              # 견줄 안: 카메라를 40 mm 뒤로 · 가로 화각 120°
LENS, CAM = 24, 32                                           # 실제 카메라: 렌즈 끝 ~ 보드 · 전체 두께(hardware/side_rig 의 부품 치수)
REXX = (69, 79, 63, 58, 68, 54, 62, 57, 69, 74, 108, 110, 122, 47, 44, 33)      # README 의 REXX 계열 16장면
CLIP = (89, 98)                                              # 유튜브 사진 한 장(photo94.py)


def photo(ms="1794634577388"):
    sm.init(sm.L0); R, t, f = sm.CAL; im = np.asarray(Image.open(REC / f"f_{ms}.jpg").convert("RGB")); L = sm.L0
    px = lambda P, h: (lambda q: (f * q[:, :2] / q[:, 2:] + 747.5))(np.c_[np.atleast_2d(P), np.full(len(np.atleast_2d(P)), -h)] @ R.T + t * L)
    fig = plt.figure(figsize=(9.2, 9.2), dpi=110); ax = fig.add_axes([0, 0, 1, 1]); ax.imshow(im); ax.axis("off")
    for s, (ex, ey) in sm.SIDES.items():
        q = sm.hand(im, sm.G[s]); xm = (q["x0"] + q["x1"]) / 2; d = lambda x: q["d"] + q["slope"] * (x - xm)
        e = px([x * ex + (L - d(x)) * ey for x in (q["x0"], q["x1"])], sm.TILE_H); ax.plot(e[:, 0], e[:, 1], color=BLUE, lw=3)
        w = px([x * ex + L * ey for x in (-L, L)], 0); ax.plot(w[:, 0], w[:, 1], color="#ffd400", lw=1.6, ls="--")
        x = q["x0"] + 0.25 * (q["x1"] - q["x0"]); a = px([x * ex + L * ey, x * ex + (L - d(x)) * ey], 0); m = a.mean(0)
        ax.annotate("", a[1], a[0], arrowprops=dict(arrowstyle="<->", color="#ffd400", lw=2.2, shrinkA=0, shrinkB=0))
        ax.text(*(m + (ex if s in ("아래", "위") else 0 * ex) * 62 + (0 if s in ("아래", "위") else 1) * np.array([0, -34])), f"{d(x):.0f} mm", color="white", fontsize=15, fontweight="bold", ha="center", va="center",
                bbox=dict(fc="#000000cc", ec="none", boxstyle="round,pad=0.25"), zorder=9)
    fig.savefig(HERE / "frames" / "store" / "잰_모습.jpg"); plt.close(fig)


def photo_distances():
    """낱장 사진의 거리. 같은 장면을 다시 찍은 것(같은 자리 · 2.5 mm 안)은 한 번만."""
    last, out = {}, []
    for q in csv.DictReader(open(HERE / "frames" / "store" / "photos.csv", encoding="utf-8")):
        k, v = (q["photo"][:8], q["side"]), [float(q[x]) for x in ("d", "x0", "x1")]
        if not (k in last and all(abs(a - b) < c for a, b, c in zip(v, last[k], (2.5, 5, 5)))):
            out.append(v[0])
        last[k] = v
    return np.array(out)


def summary():
    R, A, gi, side = sc.load(); T = sc.tiles(A); W = lambda D: 375 - D; M = lambda D: sc.L_STORE - D; pick, med = [], []
    for k in sorted(set(zip(gi, side))):
        i = np.where((gi == k[0]) & (side == k[1]))[0]
        if len(i) >= 3:
            pick.append(i[np.argsort(A[i, 0])[len(i) // 2]]); med.append(np.median(A[i, 0]))       # 판 · 자리마다 가운데 값인 장면 하나
    fig = plt.figure(figsize=(10.4, 12.3), dpi=120); rng = np.random.default_rng(3); P = photo_distances()
    ax = fig.add_axes([0.285, 0.7585, 0.555, 0.187]); ax.set_xlim(0, 130); ax.set_ylim(-0.55, 3.6)
    rows = ((3, "우리 매장 · 11-14 대국", f"{len(med)}개(20판 × 네 자리)", med, np.median(A[:, 0]), BLUE), (2, "우리 매장 · 10-31, 11-07 사진", f"손패 {len(P)}개", P, np.median(P), BLUE),
            (1, "REXX 계열 · 대국 영상", f"{len(REXX)}장면", REXX, np.median(REXX), ORANGE))
    for y, name, sub, v, m, col in rows:
        ax.scatter(v, y + rng.uniform(-0.17, 0.17, len(v)), s=34, color=col, alpha=0.55, lw=0, zorder=3); ax.plot([m, m], [y - 0.3, y + 0.3], color=INK, lw=2.4, zorder=4)
        ax.text(133, y, f"가운데 {m:.0f} mm", ha="left", va="center", fontsize=12, fontweight="bold", color=INK)
        ax.text(-3, y + 0.1, name, ha="right", va="center", fontsize=11.5, color=INK); ax.text(-3, y - 0.2, sub, ha="right", va="center", fontsize=9.5, color=SUB)
    ax.plot(CLIP, [0, 0], color=GRAY, lw=9, solid_capstyle="round", zorder=3); ax.text(133, 0, "약 94 mm", ha="left", va="center", fontsize=12, fontweight="bold", color=INK)
    ax.text(-3, 0.1, "유튜브 사진 한 장", ha="right", va="center", fontsize=11.5, color=INK); ax.text(-3, -0.2, "지금 도면이 기준으로 삼은 값", ha="right", va="center", fontsize=9.5, color=SUB)
    ax.set_yticks([]); ax.set_xticks(range(0, 131, 20)); ax.grid(axis="x", color=GRID, lw=0.8); ax.set_axisbelow(True); ax.tick_params(length=0, labelsize=10, colors=SUB)
    for s in ax.spines.values():
        s.set_visible(False)
    ax.set_xlabel("벽에서 세워 둔 손패까지(mm)", fontsize=10, color=SUB); fig.text(0.02, 0.9675, "손패는 벽에서 보통 5 ~ 6 cm 에 있다", fontsize=16, fontweight="bold", color=INK)
    for y0, title, b, h in ((0.3813, "지금 도면 — 카메라를 벽에 바짝, 화각 120°", 0, 120), (0.0419, f"새로 권하는 안 — 카메라를 {NEW[0] / 10:g} cm 뒤로, 화각 {NEW[1]}°", *NEW)):
        ax = fig.add_axes([0.02, y0, 0.96, 0.2987]); p = sc.make(b, 80, h); full, ok = sc.visible(p, T, W); full2, _ = sc.visible(p, T, M); c = p.camera.lens_recess; u = np.tan(np.radians(h / 2)); top = 104
        ax.axhspan(-80, 0, color="#eef1f4", zorder=0); ax.axhspan(0, top, color="#eaf4ee", zorder=0); ax.plot([-250, 250], [-2.5, -2.5], color="#9aa7b3", lw=7, solid_capstyle="butt", zorder=2)
        for x in (-80, 80):
            w = c * u + 4; ax.plot([x - w, x + w], [-2.5, -2.5], color="#eef1f4", lw=7.4, solid_capstyle="butt", zorder=3)
            ax.add_patch(plt.Polygon([(x, -c), (x - (top + c) * u, top), (x + (top + c) * u, top)], fc=BLUE, alpha=0.10, lw=0, zorder=1))
            ax.add_patch(plt.Rectangle((x - 19, -c - CAM), 38, CAM - LENS, fc=INK, zorder=5)); ax.add_patch(plt.Rectangle((x - 8.2, -c - LENS), 16.4, LENS, fc=INK, zorder=5))
        for good in (True, False):
            for i in pick:
                for j in np.where((T[0] == i) & (ok == good))[0]:
                    ax.plot(T[1][j] + [0.6, -0.6], T[2][j], color=GREEN if good else RED, lw=1.5 if good else 2.2, alpha=0.45 if good else 0.8, solid_capstyle="butt", zorder=4 if good else 6)
        lo, hi = sorted((100 * full.mean(), 100 * full2.mean())); fig.text(0.02, y0 + 0.3085, title, fontsize=14, fontweight="bold", color=INK)
        fig.text(0.98, y0 + 0.3085, f"손패가 끝까지 다 보임 {lo:.0f} ~ {hi:.0f}%", fontsize=14, fontweight="bold", color=INK, ha="right")
        ax.text(-245, 4, "펠트", fontsize=10, color=SUB); ax.text(-245, -76, "틀 속", fontsize=10, color=SUB); ax.text(0, -76, "카메라 두 대", fontsize=10, color=SUB, ha="center"); ax.set_xlim(-250, 250); ax.set_ylim(-80, top); ax.set_aspect("equal"); ax.axis("off")
    fig.text(0.02, 0.0106, f"위에서 본 모습(아래가 앉은 사람 쪽). 선 한 줄 = 11-14 에 잰 손패 하나(판 · 자리마다 하나, {len(pick)}줄). 초록 = 보이는 패, 빨강 = 두 카메라 모두에서 벗어나는 패.\n비율은 잰 {len(A):,}번 전부로 계산 — 낮은 쪽은 새 탁자에서도 벽에서 같은 거리에 둘 때, 높은 쪽은 탁자 가운데에서 같은 거리에 둘 때.", fontsize=9.5, color=SUB, linespacing=1.5)
    fig.savefig(HERE.parents[1] / "reports" / "손패_매장실측.png"); plt.close(fig); print("놓은 손패", len(pick), "사진 손패", len(P), "가운데", np.median(A[:, 0]).round(1), np.median(P).round(1), np.median(REXX))


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8"); photo(); summary()
