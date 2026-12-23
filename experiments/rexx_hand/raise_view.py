"""카메라에 찍히는 모습을 나란히: 테두리 위에 낮게 얹은 것(②)과 벽 속 4 cm 뒤(③). 2026-12-23 사용자 "3번은 화면이 어둡지 않을까".

  SLOT=1 python -X utf8 raise_view.py → ../../reports/손패카메라_찍히는화면.png
모의 화면이라 밝기 · 그늘은 그리지 않는다. 무엇이 화면에 들어오는지만 본다(③ 은 벽의 창 밖이 벽 속이라 까맣게 찍힌다).
"""
import sys

import matplotlib
import numpy as np

import raise_read as rr
import sim_read as sr

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

plt.rcParams["font.family"] = ["Malgun Gothic", "DejaVu Sans"]; plt.rcParams["axes.unicode_minus"] = False; INK, SUB = "#191919", "#5c5c5c"

if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8"); assert rr.SLOT, "SLOT=1 로 돌릴 것"; g = np.load(sr.SIM / "geom.npz", allow_pickle=True); rows = g["rows"]; faces = np.load(sr.SIM / "faces.npz")["faces"]
    d = np.array([r[2] for r in rows]); r = int(np.argsort(d)[len(d) // 2]); row = rows[r]; rng = np.random.default_rng(3000 + r); tex = [faces[k].astype(np.float32) for k in rng.integers(0, len(faces), len(row[5]))]; T = sr.tiles(row, "wall")
    fig, ax = plt.subplots(1, 2, figsize=(14.5, 5.6), dpi=110); fig.subplots_adjust(0.012, 0.12, 0.988, 0.80, 0.03); fig.text(0.012, 0.94, "카메라에 찍히는 모습 — ③ 은 위아래가 까맣게 찍히지만 손패는 그대로다", fontsize=18, fontweight="bold", color=INK)
    fig.text(0.012, 0.885, "같은 손패 줄을 오른쪽 카메라로 본 것(계산으로 만든 화면이라 실제 밝기 · 그늘은 들어 있지 않다)", fontsize=11, color=SUB)
    for a, name, title, note in ((ax[0], "40_50_15_120", "② 테두리 위에 낮게 얹음", "화면 전체가 트여 있다. 손패를 조금 내려다본다."), (ax[1], "40_120", "③ 벽 속에 넣고 4 cm 뒤", "벽의 창으로 내다봐서 위아래는 벽 속(까만 부분)이 찍힌다.")):
        c = (g["cam_" + name] if name.count("_") == 1 else rr.cam(name))[1]; im = sr.spoil(rr.frame(c, T, tex, (120, 118, 165)), rng, "mid"); a.imshow(im); a.axis("off"); a.set_title(title, fontsize=14, fontweight="bold", color=INK, loc="left"); a.text(0, -0.04, note, transform=a.transAxes, fontsize=11.5, color=INK, va="top")
        dark = (im.max(-1) < 40).mean(); print(name, f"까만 부분 {100 * dark:.0f}% · 화면 전체 평균 밝기 {im.mean():.0f} · 손패가 있는 줄(가운데 띠) 평균 {im[(im.max(-1) > 150).any(1)].mean():.0f}")
    fig.savefig(sr.HERE.parents[1] / "reports" / "손패카메라_찍히는화면.png"); plt.close(fig)
