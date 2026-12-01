"""유튜브 손패 카메라 영상(PvStnMJgk48, 1080p) 프레임 뽑기(2026-11-24).

  python -X utf8 dump.py sheets            # 4초마다 1장 → 축소 모음판(판 경계 찾기용) frames/sheets/
  python -X utf8 dump.py range A B FPS     # A~B 초를 FPS 로 원본 크기 JPEG → frames/r_A_B/
"""
from __future__ import annotations

import sys
from pathlib import Path

import cv2

HERE = Path(__file__).resolve().parent
VID = HERE / "video" / "PvStnMJgk48.webm"
OUT = HERE / "frames"


def sheets(step=4.0, cols=6, rows=5, w=320):
    cap = cv2.VideoCapture(str(VID))
    fps = cap.get(cv2.CAP_PROP_FPS)
    n = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    dur = n / fps
    d = OUT / "sheets"
    d.mkdir(parents=True, exist_ok=True)
    import numpy as np
    tiles = []
    t = 0.0
    idx = 0
    while t < dur:
        cap.set(cv2.CAP_PROP_POS_MSEC, t * 1000)
        ok, fr = cap.read()
        if not ok:
            break
        h = int(fr.shape[0] * w / fr.shape[1])
        sm = cv2.resize(fr, (w, h))
        cv2.putText(sm, f"{int(t)//60}:{int(t)%60:02d}", (4, 18), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 0, 255), 2)
        tiles.append(sm)
        if len(tiles) == cols * rows:
            _save(tiles, cols, d / f"s{idx:03d}.jpg")
            idx += 1
            tiles = []
        t += step
    if tiles:
        _save(tiles, cols, d / f"s{idx:03d}.jpg")
    print("duration", dur, "fps", fps, "sheets", idx + 1)


def _save(tiles, cols, path):
    import numpy as np
    h, w = tiles[0].shape[:2]
    while len(tiles) % cols:
        tiles.append(np.zeros_like(tiles[0]))
    rows = [np.hstack(tiles[i:i + cols]) for i in range(0, len(tiles), cols)]
    cv2.imwrite(str(path), np.vstack(rows), [cv2.IMWRITE_JPEG_QUALITY, 80])


def rng(a, b, fps):
    cap = cv2.VideoCapture(str(VID))
    d = OUT / f"r_{int(a)}_{int(b)}"
    d.mkdir(parents=True, exist_ok=True)
    vfps = cap.get(cv2.CAP_PROP_FPS)
    cap.set(cv2.CAP_PROP_POS_MSEC, a * 1000)
    k = 0
    lines = []
    nxt = a
    while True:
        ok, fr = cap.read()
        if not ok:
            break
        t = cap.get(cv2.CAP_PROP_POS_MSEC) / 1000.0
        if t > b:
            break
        if t + 0.5 / vfps < nxt:
            continue
        p = d / f"f{k:05d}.jpg"
        cv2.imwrite(str(p), fr, [cv2.IMWRITE_JPEG_QUALITY, 92])
        lines.append(f"{k}\t{t:.2f}\t{p.name}")
        k += 1
        nxt += 1.0 / fps
    (d / "frames.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(d, k)


if __name__ == "__main__":
    if sys.argv[1] == "sheets":
        sheets()
    else:
        rng(float(sys.argv[2]), float(sys.argv[3]), float(sys.argv[4]))
