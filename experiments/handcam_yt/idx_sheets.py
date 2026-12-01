"""뽑은 프레임 폴더에서 1초 간격 번호 붙은 모음판(6x4, 폭 480) 만들기 — 하위 에이전트 길 찾기용."""
import sys
from pathlib import Path
import cv2, numpy as np
d = Path(sys.argv[1]); step = int(sys.argv[2]) if len(sys.argv) > 2 else 5
rows = [l.split("\t") for l in (d / "frames.txt").read_text(encoding="utf-8").split("\n") if l]
pick = rows[::step]
out = d / "index"; out.mkdir(exist_ok=True)
cols, rr, w = 6, 4, 480
for s in range(0, len(pick), cols * rr):
    tiles = []
    for k, t, f in pick[s:s + cols * rr]:
        im = cv2.imread(str(d / f)); h = int(im.shape[0] * w / im.shape[1]); im = cv2.resize(im, (w, h))
        cv2.putText(im, f"#{k} {float(t):.1f}s", (6, 26), cv2.FONT_HERSHEY_SIMPLEX, 0.8, (0, 0, 255), 2)
        tiles.append(im)
    while len(tiles) % cols: tiles.append(np.zeros_like(tiles[0]))
    g = np.vstack([np.hstack(tiles[i:i + cols]) for i in range(0, len(tiles), cols)])
    p = out / f"idx_{s // (cols * rr):02d}.jpg"; cv2.imwrite(str(p), g, [cv2.IMWRITE_JPEG_QUALITY, 82]); print(p.name)
