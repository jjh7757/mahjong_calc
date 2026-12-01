"""검출 결과(work/det/<폴더>_s1.jsonl)에서 촬영자 손패 줄만 골라 프레임마다 글 한 줄로(2026-11-24).

손패 줄 = 화면 아래쪽(중심 y > 0.5 H)의 큰 패(상자 높이 ≥ HMIN px). 왼쪽부터. 확신 < LOW 는 '?종류'.
바뀐 줄만 남겨(같은 줄이 이어지면 첫 프레임만) 글을 줄인다.

  python -X utf8 handrow.py r_0_156 [HMIN] [LOW]  → work/det/<폴더>_hand.txt
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
NAME = {**{f"{i}{s}": f"{i}{s}" for i in range(10) for s in "mps"},
        "1z": "E", "2z": "S", "3z": "W", "4z": "N", "5z": "P", "6z": "F", "7z": "C"}


def hand_of(tiles, H=1080, hmin=65):
    row = [t for t in tiles if t["box"][1] + t["box"][3] / 2 > 0.5 * H and t["box"][3] >= hmin]
    return sorted(row, key=lambda t: t["box"][0])


def fmt(row, low):
    return " ".join((NAME.get(t["t"], t["t"]) if t["c"] >= low else "?" + NAME.get(t["t"], t["t"])) for t in row)


def main(name, hmin=65, low=0.8):
    src = HERE / "work" / "det" / f"{name}_s1.jsonl"
    out = HERE / "work" / "det" / f"{name}_hand.txt"
    prev = None
    lines = []
    n = 0
    for l in src.read_text(encoding="utf-8").splitlines():
        d = json.loads(l)
        row = hand_of(d["tiles"], hmin=hmin)
        s = fmt(row, low)
        n += 1
        if s != prev:
            sure = sum(1 for t in row if t["c"] >= low)
            lines.append(f"#{d['k']} {d['t']:.1f}s [{len(row)}장 확신{sure}] {s}")
            prev = s
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(out, f"프레임 {n} → 줄 {len(lines)}, 글자 {sum(len(x) for x in lines)}")


if __name__ == "__main__":
    a = sys.argv[1:]
    main(a[0], int(a[1]) if len(a) > 1 else 65, float(a[2]) if len(a) > 2 else 0.8)
