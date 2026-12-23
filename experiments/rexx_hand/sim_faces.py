"""모의 시험 준비 2: 테스트 사진(10-31 · 11-07 매장, B · C · D)의 화료 손패에서 정면으로 찍힌 패 그림을 이름과 함께 모은다.

  python -X utf8 sim_faces.py        → frames/sim/faces.npz
한 자리의 판독이 정답과 통째로 같은 사진만 써서 패마다 이름을 믿을 수 있게 한다(패 그림 84×112 = 4 화소/mm).
"""
import sys
from collections import Counter
from pathlib import Path

import cv2
import numpy as np
from PIL import Image

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parents[0] / "speed"), str(HERE.parents[0] / "tile_classifier")]
import seat_grow as sg  # noqa: E402
import v1114_draft as vd  # noqa: E402

OUT = HERE / "frames" / "sim"

if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True); rd = vd.lr.LocalReader(threads=6); F, N, S, ok = [], [], [], 0; sc = sg.eval_scenes()
    for s in sc:
        im = sg.crop(Image.open(s["path"]).convert("RGB"), sg.seat_box(s["grid"], s["side"], 40), s["side"]); p = OUT / "seat.png"; im.save(p); a = np.asarray(im); B = [b for b in vd.read_image(rd, p) if b["rect"]]
        want = Counter(s["hand"]) + Counter(t for m in s["melds"] for t in m.split() if len(m.split()) == 3); hand = Counter(s["hand"])
        med = np.median([min(b["rect"][1]) for b in B]) if B else 0; B = [b for b in B if b["c"] > 0.6 and 0.8 * med < min(b["rect"][1]) < 1.25 * med]; got = Counter(b["t"] for b in B)
        good = all(got[t] >= n for t, n in hand.items()) and sum((got - want).values()) == 0
        print(s["name"], s["side"], "상자", len(B), "맞음" if good else "빼놓음")
        if not good:
            continue
        ok += 1
        for b in B:
            (cx, cy), (w, h), ang = b["rect"]; q = cv2.boxPoints(((cx, cy), (w, h), ang)).astype(np.float32); up = a                # 네 모서리(차례는 각도에 따라 다름)
            c = q.mean(0); order = np.argsort(np.arctan2(q[:, 1] - c[1], q[:, 0] - c[0])); q = q[order]                                 # 왼위 → 오른위 → 오른아래 → 왼아래
            if np.linalg.norm(q[1] - q[0]) > np.linalg.norm(q[2] - q[1]):
                q = np.roll(q, 1, axis=0)
            f = cv2.warpPerspective(up, cv2.getPerspectiveTransform(q, np.float32([[0, 0], [84, 0], [84, 112], [0, 112]])), (84, 112), flags=cv2.INTER_AREA if min(w, h) > 84 else cv2.INTER_CUBIC)
            P = rd.probs([Image.fromarray(f), Image.fromarray(f[::-1, ::-1])]); f = f if P[0].max() >= P[1].max() else f[::-1, ::-1]; t = vd.lr.top2(P[int(P[1].max() > P[0].max())])[0]
            if t == b["t"]:
                F.append(f); N.append(t); S.append(s["name"])
    np.savez(OUT / "faces.npz", faces=np.array(F), names=np.array(N), scenes=np.array(S)); print("사진", ok, "/", len(sc), "· 패 그림", len(F), "· 종류", len(set(N)), Counter(N).most_common(40))
