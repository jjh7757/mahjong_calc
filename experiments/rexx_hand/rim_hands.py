"""매장 대국 녹화(위에서 찍음)에서 테두리 위에 손 · 팔이 얹혀 있는 자리와 시간을 잰다 — 테두리 위로 올린 카메라가 얼마나 가려질지 보려고(2026-12-23).

  python -X utf8 rim_hands.py [간격 초] [몫/나눔]     → frames/store/rim_<몫>.npz
  python -X utf8 rim_hands.py show
네 자리마다 벽에서 바깥으로 10 ~ 26 mm(네 변 모두 화면에 들어오는 폭)의 테두리 윗면을 변을 따라 5 mm 칸으로 나눠, 비어 있을 때 색과 다르면 덮였다고 본다. 카메라 턱은 이보다 더 사람 쪽이라 실제로는 더 자주 덮인다.
"""
import csv
import sys
import time
from concurrent.futures import ProcessPoolExecutor

import cv2
import numpy as np

import store_measure as sm
from store_calib import OUT

REC = OUT.parents[2] / "visit_20261114" / "head_rec" / "rec_20261114_125617"; XS = np.arange(-330, 331, 5.0); G = {}


def init():
    cal = sm.calib(); R, t, f = cal
    for s, (ex, ey) in sm.SIDES.items():
        X, D = np.meshgrid(XS, np.arange(10, 27, 2.0)); P = X[..., None] * ex + (sm.L0 + D)[..., None] * ey; q = np.c_[P.reshape(-1, 2), np.full(X.size, -11.0)] @ R.T + t * sm.L0; uv = f * q[:, :2] / q[:, 2:] + 747.5
        G[s] = (np.rint(uv[:, 0]).astype(int).reshape(X.shape), np.rint(uv[:, 1]).astype(int).reshape(X.shape))


def one(ms):
    im = cv2.imread(str(REC / f"f_{ms}.jpg")); return None if im is None else np.stack([np.median(im[v.clip(0, 1495), u.clip(0, 1495)][..., ::-1], axis=0) for u, v in G.values()])          # 자리 × 칸 × RGB


def windows():
    """판마다 [처음, 끝] ms — 손패를 잰 첫 장면에서 마지막 장면까지."""
    W = []
    for n in ("h2", "h3"):
        ms = sorted({int(q["ms"]) for q in csv.DictReader(open(OUT / f"{n}.csv", encoding="utf-8"))}); a = [ms[0]]
        for p, q in zip(ms, ms[1:]):
            if q - p > 60000:                                 # 1분 넘게 비면 다른 판(패 섞는 시간)
                W.append((a[0], p)); a = [q]
        W.append((a[0], ms[-1]))
    return W


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    if sys.argv[1:2] != ["show"]:
        t0 = time.time(); step = float(sys.argv[1]) if len(sys.argv) > 1 else 5; k, n = [int(x) for x in (sys.argv[2] if len(sys.argv) > 2 else "0/1").split("/")]; F = np.array(sorted(int(p.name[2:-4]) for p in REC.glob("f_*.jpg"))); pick = []
        for i, (a, b) in enumerate(windows()):
            want = np.arange(a, b, step * 1000); j = np.searchsorted(F, want).clip(0, len(F) - 1); pick += [(int(F[q]), i) for q in np.unique(j)]
        pick = pick[k::n]
        with ProcessPoolExecutor(2, initializer=init) as ex:
            Q = list(ex.map(one, [p[0] for p in pick], chunksize=16))
        m = [i for i, q in enumerate(Q) if q is not None]; np.savez(OUT / f"rim_{k}.npz", rgb=np.array([Q[i] for i in m], np.float32), ms=np.array([pick[i][0] for i in m]), win=np.array([pick[i][1] for i in m])); print(len(m), "장면", len(windows()), "구간", round(time.time() - t0), "초")
    else:
        Z = [np.load(p) for p in sorted(OUT.glob("rim_?.npz"))]; rgb, ms = np.concatenate([z["rgb"] for z in Z]), np.concatenate([z["ms"] for z in Z]); o = np.argsort(ms); rgb, ms = rgb[o], ms[o]
        import datetime as dt
        import json
        games = [g for q in ("h2_1114", "h3_1114") for g in json.load(open(OUT.parents[2] / "paifu_frames" / "hanchan" / f"{q}.json", encoding="utf-8"))["games"]]; st = np.sort([dt.datetime.strptime("20261114" + g.split("_")[1], "%Y%m%d%H%M%S").timestamp() * 1000 for g in games])
        M = np.array(sorted({int(q["ms"]) for n in ("h2", "h3") for q in csv.DictReader(open(OUT / f"{n}.csv", encoding="utf-8"))})); g = np.searchsorted(st, M) - 1; gi = np.searchsorted(st, ms) - 1; keep = np.zeros(len(ms), bool)
        for k in np.unique(g):
            keep |= (ms >= M[g == k].min()) & (ms <= M[g == k].max()) & (gi == k)          # 판마다 손패가 서 있는 동안만
        rgb, ms, gi = rgb[keep], ms[keep], gi[keep]; cov = np.zeros(rgb.shape[:3], bool)
        for s in range(4):
            a = rgb[:, s]; b = a.sum(-1); hi = np.percentile(b, 70, axis=0); bg = np.array([np.median(a[b[:, j] >= hi[j], j], axis=0) for j in range(a.shape[1])]); L = b / bg.sum(-1); dc = np.abs(a / np.maximum(b[..., None], 1) - bg / bg.sum(-1, keepdims=True)).sum(-1)
            orange = (a[..., 0] > 150) & (a[..., 2] < 90) & (a[..., 0] - a[..., 1] > 70)          # 친 표시(주황)는 손이 아님
            cov[:, s] = ((L < 0.72) | (dc > 0.06)) & ~orange
        np.savez(OUT / "rim_cov.npz", cov=cov, ms=ms, gi=gi, xs=XS); N = list(sm.SIDES); at = lambda x0: (np.abs(XS - x0) <= 15); l, r = cov[..., at(-80)].any(-1), cov[..., at(80)].any(-1); print(f"판 {len(np.unique(gi))}개 · {len(ms)}장면 × 네 자리 = {l.size}")
        p = lambda v: f"{100 * np.mean(v):4.1f}%"
        print("손 · 팔이 테두리 어딘가에", p(cov.any(-1)), "· 가운데 40 cm 안에", p(cov[..., np.abs(XS) <= 200].any(-1)), "| 카메라 자리(±8 cm): 왼쪽", p(l), "오른쪽", p(r), "둘 중 하나라도", p(l | r), "둘 다", p(l & r))
        for s in range(4):
            print(f"  {N[s]:4s} 어딘가 {p(cov[:, s].any(-1))} · 왼 {p(l[:, s])} · 오 {p(r[:, s])} · 하나라도 {p((l | r)[:, s])}")
        for w in (10, 20, 30):
            miss = []
            for k in np.unique(gi):
                m = gi == k; t = ((ms[m] - ms[m][0]) // (w * 1000)).astype(int)
                for q in range(t.max() + 1):
                    i = t == q
                    if i.sum() >= w // 4:
                        miss.append(l[m][i].all(0) | r[m][i].all(0))
            print(f"  {w}초 동안 두 카메라 중 하나라도 한 번도 트이지 않은 때 {p(np.array(miss))}")
        run = []
        for s in range(4):
            for q in (l[:, s], r[:, s]):
                e = np.flatnonzero(np.diff(np.r_[0, q.astype(int), 0])); run += list((e[1::2] - e[::2]) * float(np.median(np.diff(ms))) / 1000)
        print("한 번 가려지면(초) 가운데 · 90% · 최대", np.percentile(run, (50, 90, 100)).round(), "번", len(run))
        print("변을 따라 5 cm 칸마다 덮인 시간:", {int(x): p(cov[..., np.abs(XS - x) <= 25].any(-1)) for x in range(-300, 301, 50)})
