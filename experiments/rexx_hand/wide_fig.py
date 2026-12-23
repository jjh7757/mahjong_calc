"""카메라를 화면 양옆으로 벌리는 안(2026-12-23 사용자 그림)을 정한 안과 견준 그림 — 위에서 본 모습 + 그 카메라 화면을 편 모습.

  PYTHONDONTWRITEBYTECODE=1 python -X utf8 wide_fig.py → ../../reports/손패카메라_벌린방식.png
숫자는 wide_read.py(읽기 모의, frames/sim/wide_show.txt) · wide_geo.py(각도 · 화소 · 앉은 사람 시야) · wide_hands.py(손 · 팔 덮임)가
낸 값을 CASES 에 옮긴 것. 편 그림은 frames/sim/wide_peek/ 의 모의 화면(매장 줄 150번 — 변 가운데 · 벽에서 53 mm · 반듯한 13장)에서 오린다.
"""
import json
import sys
from pathlib import Path

import matplotlib
import numpy as np

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.patches import Polygon, Rectangle  # noqa: E402

plt.rcParams["font.family"] = ["Malgun Gothic", "DejaVu Sans"]; plt.rcParams["axes.unicode_minus"] = False
INK, SUB, SHELL, BLUE, POD, RED, GOOD, WARN = "#191919", "#5c5c5c", "#9aa7b3", "#2b7de0", "#c3cbd3", "#d64545", "#2f8f5b", "#b7791f"
HERE = Path(__file__).resolve().parent; PEEK = HERE / "frames" / "sim" / "wide_peek"; XS = [-144.5 + 21.5 * i for i in range(13)] + [144.5]; HAND, BACK, AIM = 53.0, 40.0, 78.0
BOX = (430, 278, 950, 402)          # 편 그림(1280 × 720, 1 mm = 3 화소)에서 왼쪽 카메라가 맡은 절반(7장)이 놓이는 자리
TITLE = "카메라를 화면 양옆으로 벌리면 — 정한 안과 견줌"
SUBTITLE = "위에서 본 모습(한 변). 파란 부채꼴 = 카메라가 맡은 절반, 빨간 선 = 가장 비스듬하게 보이는 패. 테두리의 주황 띠 = 그 자리가 손 · 팔에 덮였던 비율(11-14 대국, 짙을수록 자주)"
# (제목, 간격, 안쪽으로 조준?, 표시, 한 줄 평, 숫자 줄들, 편 그림 파일, 가장 비스듬한 각)
CASES = [
    ("① 정한 안 — 가운데에서 ±8 cm", 80.0, False, "○", "카메라가 맡은 절반의 한가운데 앞에 있다",
     ["다 읽은 줄   60 / 64", "가장 비스듬한 패   39° · 폭 124화소", "손 · 팔에 덮인 때   약 15%", "턱이 가리는 것   기대앉으면 패 밑동 0 ~ 12 mm"], "40_50_15_120_o80_s_row150_flat.jpg", "39°"),
    ("② 화면 바로 옆 — ±12.5 cm", 125.0, True, "△", "가운데 쪽 패가 비스듬해지기 시작한다",
     ["다 읽은 줄   38 / 64", "가장 비스듬한 패   52° · 폭 79화소", "손 · 팔에 덮인 때   약 25%", "턱이 가리는 것   ①과 비슷(패 밑동 0 ~ 14 mm)"], "40_50_15_120_o125_h_row150_flat.jpg", "52°"),
    ("③ 손패 줄 끝 앞 — ±16 cm", 160.0, True, "×", "가운데 패 열 장 가운데 여섯 장을 못 읽는다",
     ["다 읽은 줄   6 / 64  (렌즈를 90° 로 좁히면 29)", "가장 비스듬한 패   59° · 폭 55화소(90° 렌즈 74)", "손 · 팔에 덮인 때   약 37%", "턱이 가리는 것   없음"], "40_50_15_120_o160_h_row150_flat.jpg", "59°"),
    ("④ 그림 축척대로 — ±24 cm", 240.0, True, "×", "줄을 옆에서 훑어보게 되어 가운데 패가 뭉개진다",
     ["다 읽은 줄   0 / 64  (렌즈를 좁혀도 0)", "가장 비스듬한 패   68° · 폭 28화소(70° 렌즈 48)", "손 · 팔에 덮인 때   약 30 ~ 40%", "턱이 가리는 것   없음"], "40_50_15_120_o240_h_row150_flat.jpg", "68°"),
]
FOOT = ("패를 반씩 나눠 맡는 것은 정한 안도 이미 그렇게 읽는다(패마다 더 정면으로 보는 카메라의 답을 쓴다). 차이는 카메라 자리뿐이다.\n"
        "카메라는 맡은 절반의 한가운데 앞(±8 cm)에 있을 때 가장 덜 비스듬하고, 옆으로 갈수록 줄을 따라 훑어보게 된다. 오른쪽으로 갈수록 오른팔에 자주 덮인다.\n"
        "읽기는 모의(운영 검출기 · 분류기, 매장 손패 64줄, 화면을 펴서 읽음), 손 · 팔은 11-14 대국 녹화(손패가 서 있는 동안). 실물 렌즈 · 조명 · 초점은 아직 안 잼.")


def fwd(off, aim):
    """왼쪽 카메라(x = −off)의 수평 광축 단위 벡터 — y 는 탁자 가운데 쪽."""
    v = np.array([-AIM + off, BACK + HAND]) if aim else np.array([0.0, 1.0]); return v / np.hypot(*v)


def plan(ax, off, aim, cover, ang, legend):
    ax.add_patch(Rectangle((-330, 0), 660, 135, fc="#e9f3ec", ec="none")); ax.add_patch(Rectangle((-330, -100), 660, 100, fc="#dfe4e8", ec="none")); ax.plot([-330, 330], [0, 0], color=SHELL, lw=2.5, zorder=3)
    if cover is not None:
        x, v = cover; cm = matplotlib.colormaps["Oranges"]
        for a, c in zip(x, v):
            ax.add_patch(Rectangle((a - 2.5, -26), 5, 16, fc=cm(min(c / 30.0, 1.0) * 0.85), ec="none", zorder=2))
    ax.add_patch(Rectangle((-97, -100), 194, 34, fc=BLUE, ec="none", zorder=3)); ax.text(0, -83, "화면", fontsize=10.5, color="white", ha="center", va="center", zorder=4)
    for x in XS:
        ax.add_patch(Rectangle((x - 10.5, HAND), 21, 16.2, fc="#ffffff", ec=INK, lw=0.9, zorder=5))
    for sg in (-1, 1):
        f = fwd(off, aim) * np.array([-sg, 1.0]); r = np.array([f[1], -f[0]]); tip = np.array([sg * off, -BACK]); b = -f
        ax.add_patch(Polygon([tip + r * 11.75, tip + b * 21 + r * 22, tip + b * 35.5 + r * 22, tip + b * 35.5 - r * 22, tip + b * 21 - r * 22, tip - r * 11.75], closed=True, fc=POD, ec=INK, lw=1.2, zorder=6))
        ax.add_patch(Polygon([tip + r * 8.25, tip + b * 22 + r * 8.25, tip + b * 22 - r * 8.25, tip - r * 8.25], closed=True, fc=INK, ec="none", zorder=7))
        mine = [x for i, x in enumerate(XS) if (i < 7) == (sg < 0)]; a, c = np.array([min(mine) - 10.5, HAND]), np.array([max(mine) + 10.5, HAND]); ax.add_patch(Polygon([tip, a, c], closed=True, fc=BLUE, ec="none", alpha=0.14, zorder=2))
        worst = max(mine, key=lambda x: (round(abs(x - sg * off), 3), -abs(x))); ax.plot([tip[0], worst], [tip[1], HAND], color=RED, lw=1.6, zorder=8); ax.add_patch(Rectangle((worst - 10.5, HAND), 21, 16.2, fc="none", ec=RED, lw=2.2, zorder=9))
    ax.text(0, 87, ang, fontsize=15, fontweight="bold", color=RED, ha="center", va="bottom", zorder=9); ax.text(0, 84, "정면에서 벗어난 각", fontsize=9.5, color=RED, ha="center", va="top", zorder=9)
    ax.text(-322, 108, "펠트", fontsize=9.5, color=SUB, va="top"); ax.text(-322, -92, "테두리(앉은 사람 쪽)", fontsize=9.5, color=SUB, va="bottom")
    if legend:
        cm = matplotlib.colormaps["Oranges"]
        for i in range(30):
            ax.add_patch(Rectangle((176 + i * 3, 100), 3, 9, fc=cm(i / 29 * 0.85), ec="none", zorder=6))
        ax.text(172, 104.5, "손 · 팔 덮임 0%", fontsize=9, color=SUB, ha="right", va="center"); ax.text(270, 104.5, "30%", fontsize=9, color=SUB, ha="left", va="center")
    ax.set_xlim(-330, 330); ax.set_ylim(-104, 122); ax.set_aspect("equal"); ax.axis("off")


def strip(ax, path):
    p = PEEK / path
    if not p.exists():
        ax.axis("off"); ax.text(0.5, 0.5, "(그림 없음)", transform=ax.transAxes, ha="center", color=SUB); return
    import cv2
    im = cv2.imdecode(np.fromfile(str(p), np.uint8), cv2.IMREAD_COLOR)[..., ::-1]; x0, y0, x1, y1 = BOX; ax.imshow(im[y0:y1, x0:x1]); ax.set_xticks([]); ax.set_yticks([])
    for s in ax.spines.values():
        s.set_color(SUB)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8"); n = len(CASES); RH, TOP, BOT = 2.8, 1.15, 1.25; H = RH * n + TOP + BOT; cover = None; q = HERE / "frames" / "store" / "wide_hands.json"
    if q.exists():
        j = json.loads(q.read_text(encoding="utf-8"))["profile"]; cover = (j["x"], j["all"])
    fig = plt.figure(figsize=(13.8, H), dpi=110); fig.text(0.03, 1 - 0.42 / H, TITLE, fontsize=19, fontweight="bold", color=INK); fig.text(0.03, 1 - 0.80 / H, SUBTITLE, fontsize=10.5, color=SUB)
    for k, (title, off, aim, mark, line, nums, path, ang) in enumerate(CASES):
        y0 = (BOT + RH * (n - 1 - k)) / H; h = RH / H; col = {"○": GOOD, "△": WARN, "×": RED}[mark]
        fig.text(0.03, y0 + 0.885 * h, title, fontsize=14.5, fontweight="bold", color=INK); fig.text(0.305, y0 + 0.885 * h, mark, fontsize=16, fontweight="bold", color=col); fig.text(0.325, y0 + 0.89 * h, line, fontsize=12, color=INK)
        plan(fig.add_axes([0.03, y0 + 0.03 * h, 0.55, 0.80 * h]), off, aim, cover, ang, k == 0)
        fig.text(0.605, y0 + 0.775 * h, "왼쪽 카메라가 맡은 절반을 편 모습(모의 — 이 그림으로 읽는다)", fontsize=10, color=SUB); strip(fig.add_axes([0.605, y0 + 0.47 * h, 0.37, 0.29 * h]), path)
        for i, s in enumerate(nums):
            a, b = s.split("   ", 1); fig.text(0.605, y0 + (0.37 - 0.095 * i) * h, a, fontsize=11.5, color=SUB); fig.text(0.735, y0 + (0.37 - 0.095 * i) * h, b, fontsize=12, color=INK if i else col, fontweight="bold" if i == 0 else "normal")
    fig.text(0.03, 0.22 / H, FOOT, fontsize=10.8, color=INK, va="bottom", linespacing=1.6)
    out = HERE.parents[1] / "reports" / "손패카메라_벌린방식.png"; fig.savefig(out); plt.close(fig); print(out)
