"""매장(AMOS JP-COLOR) 헤드 녹화에서 벽(펠트 끝) 네 선을 찾아 카메라 자세를 푼다.

  python store_calib.py <녹화 폴더> <시작 번호> <끝 번호>     # 여러 장의 가운데 값(손이 지워진 그림)으로 벽 선 → frames/store/calib_<이름>.json
축: 원점 = 네 벽의 가운데, x 오른쪽 · y 아래(그림 기준) · z 탁자 속으로(위는 음수). 눈금은 패 한 장 폭 21 mm 로 뒤에 맞춘다(L = 가운데 ~ 벽).
"""
import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image

HERE = Path(__file__).resolve().parent
OUT = HERE / "frames" / "store"
F_PX = 6.3 / 0.0024 * 2992 / 3060 / 2        # S25 Ultra 초점 6.3 mm · 화소 2.4 µm(12MP), 2992 정사각 영상을 반으로 줄인 1496 그림 = 약 1283


def files(rec):
    return sorted(p for p in Path(rec).iterdir() if p.suffix == ".jpg")


def median_image(fs):
    return np.median(np.stack([np.asarray(Image.open(p).convert("RGB")) for p in fs]), axis=0).astype(np.float32)


def green(im):
    r, g, b = np.moveaxis(np.asarray(im, np.float32), -1, 0)      # uint8 그대로 빼면 넘친다
    return (g - r > 14) & (g - b > 4) & (g < 190)


def side_lines(im):
    """네 벽: 바깥에서 안으로 훑어 펠트(초록)가 처음 이어지는 자리 → 곧은 선. 돌려주는 것 {변: (a, b)}  세로변 x = a*y + b, 가로변 y = a*x + b."""
    G, n = green(im), im.shape[0]
    out = {}
    for side in ("left", "right", "top", "bottom"):
        P = []
        for t in range(230, n - 230, 4):
            v = G[t, :] if side in ("left", "right") else G[:, t]
            v = v if side in ("left", "top") else v[::-1]
            c = np.convolve(v.astype(float), np.ones(14), "valid")
            k = np.where(v[: len(c)] & (c >= 13))[0]
            if len(k) and k[0] < 260:
                P.append((t, k[0] if side in ("left", "top") else n - 1 - k[0]))
        P = np.array(P, float); m = np.ones(len(P), bool)
        for _ in range(8):
            a, b = np.polyfit(P[m, 0], P[m, 1], 1); r = np.abs(P[:, 1] - a * P[:, 0] - b); m = r < max(1.2, 2.5 * np.median(r[m]))
        out[side] = (float(a), float(b), int(m.sum()), float(np.median(r[m])))
    return out


def corners(L):
    def x(v, h):                                   # 세로변 v: x = a y + b,  가로변 h: y = c x + d
        a, b = L[v][:2]; c, d = L[h][:2]; y = (c * b + d) / (1 - a * c); return (a * y + b, y)
    return np.array([x("left", "top"), x("right", "top"), x("right", "bottom"), x("left", "bottom")])


def pose(C, f=F_PX, pp=747.5):
    """벽 네 모서리(±1, ±1) → 카메라 자세. 돌려주는 t 는 L 단위."""
    W = np.array([(-1, -1), (1, -1), (1, 1), (-1, 1)], float); A = []
    for (X, Y), (u, v) in zip(W, C):
        A += [[X, Y, 1, 0, 0, 0, -u * X, -u * Y, -u], [0, 0, 0, X, Y, 1, -v * X, -v * Y, -v]]
    H = np.linalg.svd(np.array(A))[2][-1].reshape(3, 3)
    M = np.diag([1 / f, 1 / f, 1]) @ np.array([[1, 0, -pp], [0, 1, -pp], [0, 0, 1]]) @ H
    M = M * np.sign(M[2, 2]); a, b = np.linalg.norm(M[:, 0]), np.linalg.norm(M[:, 1])
    U, _, V = np.linalg.svd(np.c_[M[:, 0] / a, M[:, 1] / b, np.cross(M[:, 0] / a, M[:, 1] / b)])
    R = U @ V; t = M[:, 2] / np.sqrt(a * b); return R, t, a / b, float(np.degrees(np.arccos(R[2, 2])))


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    fs = files(sys.argv[1]); i, j = int(sys.argv[2]), int(sys.argv[3]); pick = [fs[k] for k in np.linspace(i, min(j, len(fs) - 1), 31).astype(int)]
    im = median_image(pick); OUT.mkdir(parents=True, exist_ok=True); name = f"{Path(sys.argv[1]).name[-6:]}_{i}"
    Image.fromarray(im.astype("uint8")).save(OUT / f"median_{name}.jpg", quality=90)
    L = side_lines(im); C = corners(L); R, t, ratio, tilt = pose(C)
    json.dump({"lines": L, "corners": C.tolist(), "R": R.tolist(), "t": t.tolist(), "f": F_PX}, open(OUT / f"calib_{name}.json", "w"))
    print(name, {k: (round(v[0], 4), round(v[1], 1), v[2], round(v[3], 2)) for k, v in L.items()})
    print("   모서리", np.round(C, 1).tolist(), "| 가로세로 비 %.4f · 카메라 기울기 %.1f° · 높이 %.3f L" % (ratio, tilt, -(-R.T @ t)[2]))
