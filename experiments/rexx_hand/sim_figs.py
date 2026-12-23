"""모의 시험 그림: python -X utf8 sim_figs.py → ../../reports/손패카메라_끝패.png
같은 손패(오른쪽으로 치우친 줄 하나)에서 오른쪽 카메라가 맡는 패들을 지금 모델이 찾는지 + 배치마다 한 줄을 통째로 맞힌 수(sim_full.py 의 64줄, 화질 보통)."""
import csv
import sys

import matplotlib
import numpy as np
from PIL import Image

import sim_full as sf
import sim_read as sr

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.patches import FancyBboxPatch, Rectangle  # noqa: E402

plt.rcParams["font.family"] = ["Malgun Gothic", "DejaVu Sans"]
INK, SUB, OK, NG, GRAY, BLUE = "#191919", "#5c5c5c", "#1f9d55", "#d64545", "#c4c4c4", "#257de0"
W, H = 11.6, 13.4                                           # 그림 크기(인치)
FIRST = 5                                                  # 오른쪽 카메라가 맡는 첫 패(세 배치 모두 같음)


def scene(opt, flat):
    """오른쪽 카메라 화면(또는 편 그림)과 패마다 (네 모서리, 찾아서 맞혔나)."""
    G = sr.G; R = sorted((r for r in G["rows"] if len(r[5]) >= 13), key=lambda r: (r[4][0] + r[4][-1]) / 2); row = R[int(len(R) * 0.85)]; pick = np.random.default_rng(2).integers(0, len(G["f"]), len(row[5])); tex = [G["f"][k].astype(np.float32) for k in pick]; T = sr.tiles(row, "wall"); c = G["cam"][opt][1]
    z = sr.spoil(sf.frame(c, T, tex, (190, 120, 150)), np.random.default_rng(1), "mid"); q = sr.SIM / "fig_tmp.jpg"; Dk = row[2] + 4; ang = [sr.best_view(G["cam"][opt], T, i) for i in range(len(T))]
    P = np.array([sr.face_points(t, c[16], np.array([0, t[3], t[3], 0]), np.array([0, 0, sr.TH, sr.TH])) for t in T])          # 패 × 4 × 3
    if flat:
        im = sf.unwarp(z, c, Dk); k = (-sr.WALL + Dk - c[1]) / (P[..., 1] - c[1]); X, Y = k * (P[..., 0] - c[0]) * sf.PPM + sf.CW / 2, (c[16] + sr.TH - (c[2] + k * (P[..., 2] - c[2]))) * sf.PPM + sf.CY; s = 1.0
    else:
        im = z; u, v = sr.project(c, P.reshape(-1, 3)); X, Y, s = (u + c[14] / 2).reshape(-1, 4), (c[15] / 2 - v).reshape(-1, 4), 0.4
    J = Image.fromarray(im); B0 = np.zeros(2)
    if s != 1:                                                                            # sim_full 의 pad40 과 같게: 0.4 배로 줄여 1280×720 바탕 가운데에
        m = J.resize((768, 432), Image.LANCZOS); J = Image.new("RGB", (sf.CW, sf.CH), (114, 114, 114)); B0 = np.array([(sf.CW - 768) // 2, (sf.CH - 432) // 2]); J.paste(m, tuple(int(x) for x in B0))
    J.save(q, quality=92); D = G["vd"].read_image(G["rd"], q); q.unlink(); B = np.array([[d["box"][0] + d["box"][2] / 2, d["box"][1] + d["box"][3] / 2] for d in D]).reshape(-1, 2); B = (B - B0) / s; hit = []
    for i in range(len(T)):
        w = np.ptp(X[i]); d = np.hypot(B[:, 0] - X[i].mean(), B[:, 1] - Y[i].mean()); j = int(d.argmin()); hit.append(bool(d[j] < 0.35 * w + 3 / s and D[j]["t"] == G["n"][pick[i]]))
    return im, X, Y, hit, ang


def full(opt, way, how="mid"):
    """배치 · 방법마다 손패 한 줄을 통째로 맞힌 수(sim_full.py 가 남긴 64줄)."""
    E = {}
    for p in sr.SIM.glob("full_*_64_*.csv"):
        if not p.stem.rsplit("_", 1)[-1].isdigit():          # 거리를 틀리게 알려 준 시험(DERR) · 손패를 옮긴 시험(SHIFT)은 따로
            continue
        for q in csv.DictReader(open(p, encoding="utf-8")):
            if (q["opt"], q["way"], q["how"]) == (opt, way, how):
                E.setdefault(q["row"], []).append(q["got"] == q["name"])
    return sum(all(v) for v in E.values()), len(E)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8"); sf.init(); fig = plt.figure(figsize=(W, H), dpi=110)
    fig.text(0.02, 0.968, "뒤로 물리고 각도를 줄이면 끝 패가 덜 눌린다 — 4 cm 까지 이득이 크다", fontsize=17, fontweight="bold", color=INK)
    fig.text(0.02, 0.948, "같은 손패에서 오른쪽 카메라가 맡는 패들, 찍힌 그대로. 매장에서 잰 자리에 매장 패 사진을 세워 계산으로 만든 그림이다(실제 카메라 사진 아님, 화질 보통).", fontsize=10, color=SUB)
    top = 0.932; w = 0.80; span = 1580                    # 세 그림을 같은 배율로
    for name, opt in (("1.5 cm 뒤로 · 130° — 지금 틀에 실제 카메라를 넣으면 여기까지", "15_130"), ("4 cm 뒤로 · 120°", "40_120"), ("5 cm 뒤로 · 110°", "50_110")):
        im, X, Y, hit, ang = scene(opt, False); n = len(hit); x1 = X[-1].max() + 30; x0 = x1 - span; g = 26; y0, y1 = Y[FIRST:].min() - g, Y[FIRST:].max() + g; h = w * W * (y1 - y0) / span / H; ax = fig.add_axes([0.02, top - 0.025 - h, w, h]); ax.imshow(im, extent=(0, im.shape[1], im.shape[0], 0), aspect="auto"); ax.set_xlim(x0, x1); ax.set_ylim(y1, y0); ax.axis("off"); ax.set_facecolor("white"); fig.text(0.02, top - 0.016, name, fontsize=13, fontweight="bold", color=INK); got = sum(hit[FIRST:])
        for i in range(FIRST, n):
            a, b, c, d = X[i].min(), X[i].max(), Y[i].min(), Y[i].max(); ax.add_patch(Rectangle((a, c), b - a, d - c, fill=False, ec=OK if hit[i] else NG, lw=2.2, ls="-" if hit[i] else (0, (3, 2))))
        y = top - 0.025 - h / 2; fig.text(0.835, y + 0.010, f"{n - FIRST}장 중 {got}장 맞힘", fontsize=13.5, fontweight="bold", color=INK, va="center"); fig.text(0.835, y - 0.013, f"맨 끝 패 {ang[-1][1]:.0f}° 비스듬" if ang[-1] else "맨 끝 패는 화면 밖", fontsize=10.5, color=SUB, va="center"); print(name, got, n - FIRST, [None if a is None else (a[0], round(a[1]), round(float(a[2]))) for a in ang[FIRST:]])
        top -= 0.025 + h + 0.016
    fig.text(0.02, top - 0.006, "■", fontsize=11, color=OK, va="center"); fig.text(0.037, top - 0.006, "찾아서 맞힘", fontsize=10.5, color=INK, va="center"); fig.text(0.125, top - 0.006, "■", fontsize=11, color=NG, va="center"); fig.text(0.142, top - 0.006, "못 찾거나 틀림(점선)", fontsize=10.5, color=INK, va="center"); top -= 0.042
    fig.text(0.02, top, "손패 한 줄을 통째로 맞힌 수 — 매장에서 잰 64줄(화질 보통)", fontsize=13, fontweight="bold", color=INK, va="center"); fig.text(0.60, top, "■", fontsize=11, color=BLUE, va="center"); fig.text(0.617, top, "찍힌 그대로 읽음", fontsize=10.5, color=INK, va="center"); fig.text(0.745, top, "■", fontsize=11, color=GRAY, va="center"); fig.text(0.762, top, "정면처럼 펴서 읽음", fontsize=10.5, color=INK, va="center")
    R = (("0_120", "지금 도면\n벽에 바짝 · 120°"), ("15_130", "1.5 cm 뒤로 · 130°"), ("25_130", "2.5 cm 뒤로 · 130°"), ("40_120", "4 cm 뒤로 · 120°"), ("50_110", "5 cm 뒤로 · 110°")); b0 = 0.028; ax = fig.add_axes([0.205, b0, 0.73, top - 0.018 - b0]); ax.set_xlim(0, 68); ax.set_ylim(len(R), -0.1); ax.axis("off")
    for i, (o, name) in enumerate(R):
        ax.text(-1.0, i + 0.42, name, ha="right", va="center", fontsize=11, color=INK, linespacing=1.3, fontweight="bold" if o == "40_120" else "normal")
        for j, (way, col) in enumerate((("pad40", BLUE), ("flat", GRAY))):
            k, n = full(o, way); ax.add_patch(Rectangle((0, i + 0.08 + 0.36 * j), k, 0.31, color=col, lw=0)); ax.text(k + 0.6, i + 0.08 + 0.36 * j + 0.155, f"{k}줄", va="center", fontsize=11, color=INK, fontweight="bold" if (o, way) == ("40_120", "pad40") else "normal"); print(o, way, k, n)
    e = len(R) - 0.12; ax.plot([0, 0], [-0.02, e], color="#9a9a9a", lw=1); ax.plot([64, 64], [-0.02, e], color="#d9d9d9", lw=1); ax.text(64, e + 0.02, "64", ha="center", va="top", fontsize=9.5, color=SUB)
    fig.savefig(sr.HERE.parents[1] / "reports" / "손패카메라_끝패.png"); plt.close(fig)
