"""우리 검출기(tile-obb-r8) + 분류기(tile-cls-mnv3s-v3)를 손패 카메라 프레임에 돌리기(2026-11-24).
읽기 규칙은 v1114_draft.read_image 그대로(사진 전체 회전 상자 검출 → 세운 크롭, 작으면 96 으로 키움 → 방향 후보 중 확신 최고).

  python -X utf8 detread.py overlay <frames 폴더> <번호...>   # 겹쳐 그린 그림 work/det/ov_<번호>.jpg
  python -X utf8 detread.py run <frames 폴더> [step]           # 프레임마다 결과 work/det/<폴더>.jsonl
"""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[0] / "tile_classifier"))
import v1114_draft as vd  # noqa: E402

lr = vd.lr
OUT = HERE / "work" / "det"
OUT.mkdir(parents=True, exist_ok=True)


def rows(d: Path):
    return [l.split("\t") for l in (d / "frames.txt").read_text(encoding="utf-8").split("\n") if l]


def overlay(d: Path, ids):
    rd = lr.LocalReader(threads=4)
    font = ImageFont.truetype("arial.ttf", 22)
    R = rows(d)
    for i in ids:
        k, t, f = R[int(i)]
        t0 = time.time()
        res = vd.read_image(rd, d / f)
        dt = time.time() - t0
        im = Image.open(d / f).convert("RGB")
        dr = ImageDraw.Draw(im)
        for r in res:
            x, y, w, h = r["box"]
            col = (0, 200, 0) if r["c"] >= 0.8 else (255, 140, 0) if r["c"] >= 0.5 else (255, 0, 0)
            dr.rectangle([x, y, x + w, y + h], outline=col, width=3)
            dr.text((x, y - 24), f"{r['t']} {r['c']:.2f}", fill=col, font=font)
        p = OUT / f"ov_{d.name}_{int(i):05d}.jpg"
        im.save(p, quality=85)
        print(p.name, len(res), f"{dt:.2f}s")


def run(d: Path, step=1):
    rd = lr.LocalReader(threads=4)
    R = rows(d)[::step]
    p = OUT / f"{d.name}_s{step}.jsonl"
    t0 = time.time()
    with p.open("w", encoding="utf-8") as fo:
        for k, t, f in R:
            res = vd.read_image(rd, d / f)
            fo.write(json.dumps({"k": int(k), "t": float(t), "tiles": res}, ensure_ascii=False) + "\n")
    print(p, len(R), f"{(time.time() - t0) / len(R):.2f}s/장")


if __name__ == "__main__":
    if sys.argv[1] == "overlay":
        overlay(Path(sys.argv[2]), sys.argv[3:])
    else:
        run(Path(sys.argv[2]), int(sys.argv[3]) if len(sys.argv) > 3 else 1)
