"""카메라를 테두리 위로 올리는 방식(2026-12-23 사용자 그림)을 벽 속 4 cm 안과 견준 단면 그림.

  ../../hardware/.venv/Scripts/python raise_fig.py → ../../reports/손패카메라_올린방식.png
치수는 hardware/params.py · shell.levels 에서, 카메라 자리는 raise_cam.py 에서 잰 배치 그대로(높이 올림 = 11_77, 낮게 얹음 = 40_50). 눈 자리는 raise_cam.EYES(도면의 짐작값).
"""
import math

import matplotlib
import numpy as np

import frame_fig as ff
import raise_cam as rc

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

sh, te = ff.sh, ff.te
INK, SUB, BLUE, SHELL, FELT, BODY, RED, EYE = ff.INK, ff.SUB, ff.BLUE, ff.SHELL, ff.FELT, ff.BODY, ff.RED, "#d9730d"
HAND, EYES = 53.0, {"보통 자세": rc.EYES["보통"], "기대앉은 자세": rc.EYES["기댐"]}


def body(tip, q):
    """렌즈 끝 tip, 아래로 q 만큼 숙인 카메라의 렌즈 · 보드 · 뒷부품 네모(가운데에서 거리, 펠트 위 높이)."""
    b, u = np.array([math.cos(q), math.sin(q)]), np.array([-math.sin(q), math.cos(q)]); r = lambda a0, a1, h: np.array([tip + b * a0 - u * h, tip + b * a1 - u * h, tip + b * a1 + u * h, tip + b * a0 + u * h])
    return r(0, ff.LENS, 8.2), r(ff.LENS, ff.LENS + ff.BOARD, 19), r(ff.LENS + ff.BOARD, ff.LENS + ff.BOARD + ff.REAR, 14)


def hull(P):
    P = sorted(map(tuple, P)); c = lambda o, a, b: (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0]); H = []
    for S in (P, P[::-1]):
        h = []
        for q in S:
            while len(h) > 1 and c(h[-2], h[-1], q) <= 0:
                h.pop()
            h.append(q)
        H += h[:-1]
    H = np.array(H); m = H.mean(0); d = H - m; return H + d / np.hypot(*d.T)[:, None] * 2.5          # 껍데기 두께만큼 부풀림


def draw(ax, p, kind, title, mark, note, eyes=True):
    fz = te.felt_z(p); L = {k: np.array((v[1], v[0] - fz)) for k, v in sh.levels(p).items()}; inner, w, d = p.rim.inner_half(p.mech), p.shell.inner_wall_t, p.display; H = p.rim.h_above_felt; f = inner - HAND; block = []
    ax.fill([290, 407, 407, 290], [-125, -125, -1, -1], color=BODY, lw=0); ax.plot([290, inner], [0, 0], color=FELT, lw=5, solid_capstyle="butt")
    C, D = L["C"], L["D"]; u = (D - C) / np.hypot(*(D - C)); n = np.array([u[1], -u[0]]); m = C + (D - C) * d.flush_pos; h, k = d.outer_wh[1] / 2, d.thickness; q = np.array([m - u * h, m + u * h, m + u * h + n * k, m - u * h + n * k]); ax.fill(q[:, 0], q[:, 1], color=BLUE, lw=0, zorder=3)
    ax.text(*(m - n * 8), "화면", fontsize=11.5, color=INK, ha="right", va="center")
    if kind == "low":                                       # 윗면을 벽 쪽으로 비스듬히 깎고(벽에서 18 mm) 그 위쪽 끝에 카메라 턱
        tip, ang = np.array([inner + 40.0, 50.0]), math.atan2(50 - 14, 40 + HAND); parts = body(tip, ang); pod = hull(np.vstack(parts)); out = np.array([(inner, 18), (inner + 34, 40), L["A"], L["B"], L["C"], L["D"], L["E"]])
        ax.fill([inner, inner + w, inner + w, inner], [0, 0, 18, 18], color=SHELL, lw=0, zorder=2); ax.fill(pod[:, 0], pod[:, 1], color=SHELL, lw=0, zorder=2.5); block = [tuple(x) for x in pod] + [(inner, 18)]
    else:
        out = np.array([(inner, H), L["A"], L["B"], L["C"], L["D"], L["E"]]); block = [(inner, H), tuple(L["A"])]
        if kind == "high":                                  # 바깥 모서리에서 안쪽으로 기울여 올린 판, 그 끝에 카메라
            tip, ang = np.array([inner + 11.0, 77.0]), math.atan2(77 - 14, 11 + HAND); top = np.array([inner + 11.0, 89.0]); ax.plot([L["B"][0] - 4, top[0]], [L["B"][1] + 6, top[1]], color=SHELL, lw=7, solid_capstyle="butt", zorder=2); block.append(tuple(top))
            ax.fill([inner, inner + w, inner + w, inner], [0, 0, H, H], color=SHELL, lw=0, zorder=2); b, v = np.array([math.cos(ang), math.sin(ang)]), np.array([-math.sin(ang), math.cos(ang)]); parts = (np.array([tip - v * 5, tip + b * 6 - v * 5, tip + b * 6 + v * 5, tip + v * 5]), np.array([tip + b * 6 - v * 8, tip + b * 17 - v * 8, tip + b * 17 + v * 8, tip + b * 6 + v * 8]))
        else:                                               # 벽 속(앞서 권한 안): 창만 비움
            tip, ang = np.array([inner + p.camera.lens_recess + 40.0, p.camera.mount_h_above_felt]), 0.0; parts = body(tip, ang)
            for a, b in ((0, 6), (29, H)):
                ax.fill([inner, inner + w, inner + w, inner], [a, a, b, b], color=SHELL, lw=0, zorder=2)
            ax.fill([inner, inner + w, inner + w, inner], [6, 6, 29, 29], color=BLUE, alpha=0.25, lw=0, zorder=2)
    ax.plot(out[:, 0], out[:, 1], color=SHELL, lw=7, solid_joinstyle="miter", zorder=2)
    for i, P in enumerate(parts):
        ax.fill(P[:, 0], P[:, 1], color="#555555" if i == 2 else INK, lw=0, zorder=5)
    ax.fill([f, f - 16.2, f - 16.2, f], [0, 0, 28, 28], color="#ffffff", ec=INK, lw=1.4, zorder=5); ax.fill([f - 10, f - 16.2, f - 16.2, f - 10], [0, 0, 28, 28], color="#e6a5bd", ec=INK, lw=0.8, zorder=5)
    for b in (0.5, 27.5):
        ax.plot([tip[0], f], [tip[1], b], color=BLUE, lw=1.2, ls=(0, (4, 3)), zorder=4)
    worst = 0.0
    for (name, (ey, ez)), ls in (zip(EYES.items(), ("-", (0, (6, 3)))) if eyes else ()):          # 눈에서 걸리는 것 위를 스쳐 손패 면에 닿는 높이
        hid = max(ez + (z - ez) * (f - ey) / (y - ey) for y, z in block); hid = float(np.clip(hid, 0, 60)); t = (116 - hid) / (ez - hid); ax.plot([f, f + (ey - f) * t], [hid, 116], color=EYE, lw=2, ls=ls, zorder=6); worst = max(worst, min(hid, 28)) if name == "보통 자세" else worst
    if worst > 1:
        ax.fill([f + 1.2, f + 1.2, f - 16.2, f - 16.2], [0, worst, worst, 0], color=RED, alpha=0.45, lw=0, zorder=7); ax.annotate(f"패 높이 2.8 cm 중\n{worst / 10:.1f} cm 가 안 보임", (f - 8, 14), (f - 44, 62), fontsize=11.5, color=INK, ha="center", va="center", linespacing=1.4, arrowprops=dict(arrowstyle="-", color=SUB, lw=1), zorder=8)
    ax.text(f - 8, -13, "손패", ha="center", fontsize=11, color=INK); ax.text(350, -45, "탁자 몸통", ha="center", fontsize=11, color=SUB); ax.annotate("카메라", tuple(parts[0].mean(0)), {"high": (tip[0] + 44, 104), "low": (tip[0] + 58, 96), "wall": (tip[0] + 30, 84)}[kind], fontsize=11.5, color=INK, ha="center", arrowprops=dict(arrowstyle="-", color=SUB, lw=1), zorder=8)
    if title:
        ax.text(0, 1.13, title, transform=ax.transAxes, fontsize=14.5, fontweight="bold", color=INK); ax.plot([0.012], [1.073], marker="o" if mark[0] == "○" else "X", ms=9, color="#2f8f5b" if mark[0] == "○" else RED, transform=ax.transAxes, clip_on=False); ax.text(0.04, 1.073, mark[2:], transform=ax.transAxes, fontsize=12, color=INK, va="center")
    ax.text(0, -0.03, note, transform=ax.transAxes, fontsize=11.5, color=INK, va="top", linespacing=1.55); ax.set_xlim(512, 296); ax.set_ylim(-118, 120); ax.set_aspect("equal"); ax.axis("off")


if __name__ == "__main__":
    fig, ax = plt.subplots(1, 3, figsize=(15.5, 8.6), dpi=105); fig.subplots_adjust(0.015, 0.16, 0.985, 0.79, 0.05); fig.text(0.015, 0.955, "카메라를 테두리 위로 올리는 방식 — 낮게 얹으면 된다", fontsize=19, fontweight="bold", color=INK)
    fig.text(0.015, 0.918, "옆에서 자른 모습, 앉은 사람이 왼쪽. 주황 선 = 앉은 사람이 자기 손패를 보는 시선(실선 보통 · 점선 기대앉음), 파란 점선 = 카메라가 보는 범위", fontsize=11, color=SUB)
    draw(ax[0], ff.frame(), "high", "① 높이 올리면 — 펠트 위 8 cm", "× 내 손패가 가려짐", "올린 판이 눈과 손패 사이에 낀다.\n바짝 당겨 앉지 않으면 패가 가려진다.\n읽기(64줄): 그대로 0 · 펴서 56")
    draw(ax[1], ff.frame(), "low", "② 낮게 얹으면 — 펠트 위 5 cm, 4 cm 뒤", "○ 됨 · 틀 95 cm 그대로", "기대앉아도 내 패가 다 보인다.\n카메라 앞 테두리를 2 cm 로 낮춰야 한다(지금 4.5 cm).\n읽기(64줄): 그대로 35 · 펴서 61")
    draw(ax[2], ff.frame(980, 11.4, True), "wall", "③ 벽 속에 넣고 4 cm 뒤 (앞서 권한 안)", "○ 됨 · 틀을 98 cm 로 넓혀야 함", "튀어나온 것이 없다.\n대신 틀을 3 cm 넓히고 화면을 4° 세워야 한다.\n읽기(64줄): 그대로 51 · 펴서 58")
    fig.savefig(ff.HERE.parents[1] / "reports" / "손패카메라_올린방식.png"); plt.close(fig)
