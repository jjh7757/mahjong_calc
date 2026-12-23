"""카메라를 옆으로 벌리면 정한 자리(±80 mm)보다 손 · 팔에 얼마나 더 덮이나 — rim_hands.py 가 뽑아 둔 frames/store/rim_cov.npz 만 읽는다(2026-12-23).

  python -X utf8 wide_hands.py     → 표 + frames/store/wide_hands.json
x 는 앉은 사람의 오른쪽이 +(store_measure.SIDES 의 첫 벡터). 잰 띠는 벽에서 바깥으로 10 ~ 26 mm 의 테두리 윗면이다.
"""
import json
import sys

import numpy as np

import store_measure as sm
from store_calib import OUT

OFF, HALF, WIN = (80, 100, 125, 160, 200, 240), (15, 22), (10, 20, 30)
STEP, GAP = 2.0, 3000                                     # 장면 간격(초), 이보다 비면(ms) 끊긴 것으로 봄


def runs(q, ms, gi):
    """덮인 장면이 이어진 구간의 길이(초) — 한 장면만 덮이면 2초. 판이 바뀌거나 장면이 비면 끊는다."""
    out = []; cut = np.r_[True, (np.diff(gi) != 0) | (np.diff(ms) > GAP)]; a = None
    for i in range(len(q)):
        if a is not None and (cut[i] or not q[i]):
            out.append((ms[i - 1] - ms[a]) / 1000 + STEP); a = None
        if q[i] and a is None:
            a = i
    if a is not None:
        out.append((ms[len(q) - 1] - ms[a]) / 1000 + STEP)
    return out


def blocked(l, r, ms, gi, w):
    """rim_hands.show 의 miss 와 같은 정의 — w초 창 내내 덮여 있던 카메라가 하나라도 있나(창 × 자리)."""
    miss = []
    for k in np.unique(gi):
        m = gi == k; t = ((ms[m] - ms[m][0]) // (w * 1000)).astype(int); a, b = l[m], r[m]
        for q in range(t.max() + 1):
            i = t == q
            if i.sum() >= w // 4:
                miss.append((a[i].all(0), b[i].all(0)))
    return np.array(miss)                                  # 창 × (왼, 오) × 자리


def wide_only(cov, n=5):
    """이어진 폭이 n칸(25 mm) 이하인 덮임을 뺀다 — +240 근처 홈에 놓인 주황 친 표시의 가장자리 · 글자가 한두 칸씩 '덮임' 으로 잡힌 것을 거르는 참고용."""
    C = cov.reshape(-1, cov.shape[-1]); out = C.copy(); d = np.diff(np.pad(C.astype(np.int8), ((0, 0), (1, 1))), axis=1); (i, a), (_, b) = np.nonzero(d == 1), np.nonzero(d == -1)
    for q in np.flatnonzero(b - a <= n):
        out[i[q], a[q]:b[q]] = False
    return out.reshape(cov.shape)


def main():
    Z = np.load(OUT / "rim_cov.npz"); cov, xs, ms, gi = Z["cov"], Z["xs"], Z["ms"], Z["gi"]; N = list(sm.SIDES)
    pc = lambda v: round(100 * float(np.mean(v)), 2); four = lambda l, r: dict(left=pc(l), right=pc(r), any=pc(l | r), both=pc(l & r))
    J = dict(scenes=len(ms), sides=N, games=int(len(np.unique(gi))), band_mm=[10, 26], x_plus="앉은 사람의 오른쪽", rows=[], rows_wide_only=[])
    print(f"{len(ms)}장면 × 네 자리 = {len(ms) * 4} · 판 묶음 {J['games']}개 · x+ = 앉은 사람의 오른쪽\n")
    for h, C, key in [(h, C, key) for C, key in ((cov, "rows"), (wide_only(cov), "rows_wide_only")) for h in HALF]:
        for x0 in OFF:
            at = lambda c: np.abs(xs - c) <= h; l, r = C[..., at(-x0)].any(-1), C[..., at(x0)].any(-1)
            R = {k: [t for s in range(4) for t in runs(q[:, s], ms, gi)] for k, q in (("left", l), ("right", r))}; R["all"] = R["left"] + R["right"]
            st = {k: dict(n=len(v), median=round(float(np.median(v)), 1), p90=round(float(np.percentile(v, 90)), 1), max=round(float(max(v)), 1)) for k, v in R.items()}
            W = {}
            for w in WIN:
                m = blocked(l, r, ms, gi, w); W[str(w)] = dict(windows=int(m.shape[0] * 4), any=pc(m.any(1)), left=pc(m[:, 0]), right=pc(m[:, 1]), any_count=int(m.any(1).sum()))
            J[key].append(dict(x0=x0, half=h, cells=int(at(x0).sum()), all=four(l, r), by_side={N[s]: four(l[:, s], r[:, s]) for s in range(4)}, runs=st, windows=W))
    for h in HALF:
        Q = [q for q in J["rows"] if q["half"] == h]; b = Q[0]
        print(f"### 창 ±{h} mm({Q[0]['cells']}칸) — 덮인 때 %(네 자리 합)\n\n| 자리 ±mm | 왼쪽 | 오른쪽 | 하나라도 | 둘 다 | 하나라도(±80 대비) |\n|---|---|---|---|---|---|")
        for q in Q:
            a = q["all"]; print(f"| {q['x0']} | {a['left']:.1f} | {a['right']:.1f} | {a['any']:.1f} | {a['both']:.1f} | {a['any'] / b['all']['any']:.2f}배 |")
        print("\n자리별 — 왼 / 오 / 하나라도 / 둘 다 %\n\n| 자리 ±mm | " + " | ".join(N) + " |\n|---|" + "---|" * 4)
        for q in Q:
            print(f"| {q['x0']} | " + " | ".join(" / ".join(f"{q['by_side'][n][k]:.1f}" for k in ("left", "right", "any", "both")) for n in N) + " |")
        print("\n한 번 덮이면 이어지는 시간(초) — 가운데 / 90% / 최대 (번 수)\n\n| 자리 ±mm | 왼쪽 | 오른쪽 | 합쳐서 |\n|---|---|---|---|")
        for q in Q:
            print(f"| {q['x0']} | " + " | ".join("{median:.0f} / {p90:.0f} / {max:.0f} ({n})".format(**q["runs"][k]) for k in ("left", "right", "all")) + " |")
        print("\n창 내내 한 번도 트이지 않은 때 % — 하나라도 (왼 · 오)\n\n| 자리 ±mm | " + " | ".join(f"{w}초(창 {b['windows'][str(w)]['windows']})" for w in WIN) + " |\n|---|---|---|---|")
        for q in Q:
            print(f"| {q['x0']} | " + " | ".join("{any:.1f} ({left:.1f} · {right:.1f})".format(**q["windows"][str(w)]) for w in WIN) + " |")
        print()
    print("### 참고 — 이어진 폭 25 mm 이하인 덮임(친 표시 가장자리 따위)을 뺀 값, 창 ±15 mm\n\n| 자리 ±mm | 왼쪽 | 오른쪽 | 하나라도 | 둘 다 | " + " | ".join(f"{n} 하나라도" for n in N) + " | 이어지는 시간 가운데 / 90% / 최대 | 10초 | 20초 | 30초 |\n|---|---|---|---|---|" + "---|" * 8)
    for q in [q for q in J["rows_wide_only"] if q["half"] == 15]:
        print(f"| {q['x0']} | " + " | ".join(f"{q['all'][k]:.1f}" for k in ("left", "right", "any", "both")) + " | " + " | ".join(f"{q['by_side'][n]['any']:.1f}" for n in N) + " | {median:.0f} / {p90:.0f} / {max:.0f} | ".format(**q["runs"]["all"]) + " | ".join(f"{q['windows'][str(w)]['any']:.1f}" for w in WIN) + " |")
    print(); J["profile"] = dict(x=[int(x) for x in xs], all=[pc(cov[..., i]) for i in range(len(xs))], by_side={N[s]: [pc(cov[:, s, i]) for i in range(len(xs))] for s in range(4)})
    J["bins_2cm"] = []
    print("### 변을 따라 2 cm 마다 덮인 비율 %(그 안 5 mm 칸들의 평균 / 한 칸이라도)\n\n| 가운데 x mm | 평균 | 한 칸이라도 | " + " | ".join(N) + " (평균) |\n|---|---|---|" + "---|" * 4)
    for c in range(-320, 321, 20):
        i = (xs >= c - 10) & (xs < c + 10); q = dict(x=c, mean=pc(cov[..., i]), any=pc(cov[..., i].any(-1)), by_side=[pc(cov[:, s][:, i]) for s in range(4)]); J["bins_2cm"].append(q)
        print(f"| {c:+d} | {q['mean']:.1f} | {q['any']:.1f} | " + " | ".join(f"{v:.1f}" for v in q["by_side"]) + " |")
    (OUT / "wide_hands.json").write_text(json.dumps(J, ensure_ascii=False, indent=1), encoding="utf-8", newline="\n"); print("\n저장", OUT / "wide_hands.json")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8"); main()
