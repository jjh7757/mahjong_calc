"""모의 시험: 매장에서 잰 손패 자리에 진짜 패 그림을 세워 손패 카메라 화면을 만들고, 패마다 지금 분류기가 읽는지 본다.

  python -X utf8 sim_read.py run [줄 수] [몫/나눔] [배치,…]     → frames/sim/read.csv(패마다 한 줄)
  python -X utf8 sim_read.py show               → 각도 · 배치별 표
  python -X utf8 sim_read.py sweep 10_140       → 각도마다 같은 수의 패로 읽는 한계
  · 어안 렌즈 화면을 그대로 만든 뒤(옆 패에 가리는 것 포함) 두 가지로 읽힌다: 그대로 오려서(raw) / 자리를 아니까 정면으로 펴서(flat)
  · 넣은 것: 옆 패와 앞뒤 어긋남(잰 값), 흐림 · 대비 · 잡음 · 압축 세 단계(good / mid / bad = SPOIL). 안 넣은 것: 빛 반사, 모서리 둥글림, 손, 패 찾기(자리는 안다고 침)
  · 낙관적인 시험이다: 찾기를 뺐으므로 60° 까지 거의 100% 로 나온다. 결론은 찾기까지 넣은 sim_full.py 로 낼 것(metrics 표 21).
"""
import csv
import io
import math
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import cv2
import numpy as np
from PIL import Image

HERE = Path(__file__).resolve().parent
SIM = HERE / "frames" / "sim"
TW, TH, TD, WALL, L_STORE, PAD = 21.0, 28.0, 16.5, 375.0, 353.0, 0.04
G = {}


def tiles(row, basis):
    """줄 → 패마다 (앞면 왼쪽 끝 A, 방향 e, 앞면이 향하는 쪽 n, 폭). y 는 벽이 -375, 탁자 가운데가 0."""
    _, _, d, s, e, off = row; xm = (e[0] + e[-1]) / 2; k = math.hypot(1, s); ex, n = np.array([1, s]) / k, np.array([s, -1]) / k; o = []
    for i in range(len(off)):
        D = d + s * (e[i] - xm); y = D - (WALL if basis == "wall" else L_STORE); o.append((np.array([e[i], y]) - n * off[i], ex, n, (e[i + 1] - e[i]) * k))
    return o


def project(c, P):
    L, r, u, f, fx, fy = c[:3], c[3:6], c[6:9], c[9:12], c[12], c[13]; d = P - L; x, y, z = d @ r, d @ u, d @ f; rho = np.hypot(x, y); t = np.arctan2(rho, z) / np.maximum(rho, 1e-9)
    return fx * t * x, fy * t * y


def face_points(t, fz, a, b):
    """앞면의 가로 a(mm, 왼쪽 0) · 세로 b(mm, 위 0) 자리 → 세계 점."""
    A, e, n, w = t; return np.stack([A[0] + a * e[0], A[1] + a * e[1], fz + TH - b], -1)


def render(c, T, tex, i, back):
    """패 i 둘레의 카메라 화면 조각. 돌려주는 것: (그림, 왼쪽 u, 위 v, 패 i 앞면이 맞은 화소 표)."""
    fz = c[16]; q = face_points(T[i], fz, np.array([-1.5, TW + 1.5, TW + 1.5, -1.5]), np.array([-1.5, -1.5, TH + 1.5, TH + 1.5])); u, v = project(c, q); u0, u1, v0, v1 = math.floor(u.min()) - 4, math.ceil(u.max()) + 4, math.floor(v.min()) - 4, math.ceil(v.max()) + 4
    U, V = np.meshgrid(np.arange(u0, u1 + 1.0), np.arange(v1, v0 - 1.0, -1)); xn, yn = U / c[12], V / c[13]; th = np.maximum(np.hypot(xn, yn), 1e-9); s = np.sin(th) / th; D = (xn * s)[..., None] * c[3:6] + (yn * s)[..., None] * c[6:9] + np.cos(th)[..., None] * c[9:12]
    best = np.full(U.shape, 1e9); im = np.empty(U.shape + (3,), np.float32); im[:] = (34, 84, 66); own = np.zeros(U.shape, bool); L = c[:3]
    for j in range(max(0, i - 2), min(len(T), i + 3)):
        A, e, n, w = T[j]; B = A + e * w; dn, de = D[..., :2] @ n, D[..., :2] @ e
        with np.errstate(divide="ignore", invalid="ignore"):
            t = ((A - L[:2]) @ n) / dn; X = L + t[..., None] * D; a = (X[..., :2] - A) @ e; b = fz + TH - X[..., 2]; hit = (t > 0) & (t < best) & (a >= 0) & (a <= w) & (b >= 0) & (b <= TH)
            f = cv2.remap(tex[j], (a / w * 84 - 0.5).astype(np.float32), (b / TH * 112 - 0.5).astype(np.float32), cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE); im[hit] = f[hit]; best[hit] = t[hit]; own[hit] = j == i
            for C, sg in ((A, 1), (B, -1)):                         # 옆면: 왼쪽 면은 카메라가 왼쪽에 있을 때만 보인다
                if ((C - L[:2]) @ e) * sg <= 0:
                    continue
                t = ((C - L[:2]) @ e) / de; X = L + t[..., None] * D; a = -((X[..., :2] - C) @ n); b = fz + TH - X[..., 2]; hit = (t > 0) & (t < best - 1e-6) & (a >= 0) & (a <= TD) & (b >= 0) & (b <= TH)
                im[hit & (a < 10)] = (206, 206, 202); im[hit & (a >= 10)] = back; best[hit] = t[hit]; own[hit] = False
    return im, u0, v1, own


SPOIL = {"good": (1.2, 1.0, 3, 85), "mid": (3.0, 0.6, 6, 70), "bad": (5.0, 0.5, 8, 60)}          # 흐림(화소) · 대비 · 잡음 · 압축 품질


def spoil(im, rng, how="good"):
    s, k, z, jq = SPOIL[how]; im = (cv2.GaussianBlur(im, (0, 0), s) - 128) * k + 128 * (0.5 + k / 2) + rng.normal(0, z, im.shape); b = io.BytesIO(); Image.fromarray(im.clip(0, 255).astype(np.uint8)).save(b, "JPEG", quality=jq); return np.asarray(Image.open(b).convert("RGB"))


def best_view(C, T, i):
    """네 모서리가 화면에 다 들어오는 카메라 중 더 정면인 것 → (번호, 각도, 가로 화소) 또는 None."""
    A, e, n, w = T[i]; got = None
    for k, c in enumerate(C):
        u, v = project(c, face_points(T[i], c[16], np.array([0, w, w, 0.0]), np.array([0, 0, TH, TH])))
        if (np.abs(u) > c[14] / 2).any() or (np.abs(v) > c[15] / 2).any():
            continue
        m = A + e * w / 2 - c[:2]; ang = math.degrees(math.acos(np.clip(-(m @ n) / np.hypot(*m), -1, 1)))
        if got is None or ang < got[1]:
            got = (k, ang, (abs(u[1] - u[0]) + abs(u[2] - u[3])) / 2)
    return got


def flat(im, u0, v1, c, t, err=(0.0, 0.0)):
    """화면 조각을 패 앞면이 정면이 되게 편다(자리 오차 err = 옆, 앞뒤 mm)."""
    A, e, n, w = t; t = (A + e * err[0] - n * err[1], e, n, w); a, b = np.meshgrid((np.arange(92) + 0.5) / 92 * w * (1 + 2 * PAD) - PAD * w, (np.arange(122) + 0.5) / 122 * TH * (1 + 2 * PAD) - PAD * TH)
    u, v = project(c, face_points(t, c[16], a, b).reshape(-1, 3)); return cv2.remap(im, (u - u0).reshape(a.shape).astype(np.float32), (v1 - v).reshape(a.shape).astype(np.float32), cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)


def init():
    sys.path.insert(0, str(HERE.parents[0] / "tile_classifier")); import v1114_draft as vd
    G["rd"], G["lr"] = vd.lr.LocalReader(threads=2), vd.lr; g = np.load(SIM / "geom.npz", allow_pickle=True); G["rows"] = g["rows"]; G["cam"] = {k[4:]: g[k] for k in g.files if k.startswith("cam_")}; f = np.load(SIM / "faces.npz"); G["f"], G["n"] = f["faces"], f["names"]


def read(crops):
    P = G["rd"].probs([Image.fromarray(x if k == 0 else x[::-1, ::-1]) for x in crops for k in (0, 1)]); o = []
    for i in range(len(crops)):
        q = max(P[2 * i], P[2 * i + 1], key=lambda p: p.max()); o.append(G["lr"].top2(q)[:2])
    return o


def work(a):
    r, opts, bases, hows = a; row = G["rows"][r]; rng = np.random.default_rng(1000 + r); out, crops = [], []; pick = rng.integers(0, len(G["f"]), len(row[5])); tex = [G["f"][k].astype(np.float32) for k in pick]; back = ((190, 120, 150), (120, 118, 165))[r % 2]
    for basis in bases:
        T = tiles(row, basis)
        for o in opts:
            C = G["cam"][o]
            for i in range(len(T)):
                b = best_view(C, T, i)
                if b is None:
                    out += [[r, basis, o, i, G["n"][pick[i]], "", "", "", h] for h in hows]; crops += [None] * len(hows); continue
                k, ang, w = b; im, u0, v1, own = render(C[k], T, tex, i, back); hid = 1 - (cv2.remap(own.astype(np.float32), *_map(C[k], T[i], u0, v1), cv2.INTER_NEAREST) > 0.5).mean()
                ys, xs = np.where(_box(C[k], T[i], u0, v1, im.shape)); err = (rng.normal(0, 0.4), rng.normal(0, 0.7))
                for h in hows:
                    z = spoil(im, rng, h); out.append([r, basis, o, i, G["n"][pick[i]], round(ang, 1), round(w, 1), round(float(hid), 3), h]); crops.append((flat(z, u0, v1, C[k], T[i], err), z[ys.min(): ys.max() + 1, xs.min(): xs.max() + 1]))
    m = [i for i, c in enumerate(crops) if c is not None]; A = [c for i in m for c in crops[i]]; R = []
    for s in range(0, len(A), 32):
        R += read(A[s: s + 32])
    for j, i in enumerate(m):
        out[i] += [*R[2 * j], *R[2 * j + 1]]
    return [q + [""] * (13 - len(q)) for q in out]


def _map(c, t, u0, v1):
    A, e, n, w = t; a, b = np.meshgrid(np.linspace(0.5, w - 0.5, 42), np.linspace(0.5, TH - 0.5, 56)); u, v = project(c, face_points(t, c[16], a, b).reshape(-1, 3)); return (u - u0).reshape(a.shape).astype(np.float32), (v1 - v).reshape(a.shape).astype(np.float32)


def _box(c, t, u0, v1, shape):
    A, e, n, w = t; u, v = project(c, face_points(t, c[16], np.array([0, w, w, 0, w / 2, w / 2]), np.array([0, 0, TH, TH, 0, TH]))); m = np.zeros(shape[:2], bool); p = 0.03 * (u.max() - u.min())
    m[max(0, int(v1 - v.max() - p)): int(v1 - v.min() + p) + 1, max(0, int(u.min() - u0 - p)): int(u.max() - u0 + p) + 1] = True; return m


def show():
    Q = list(csv.DictReader(open(SIM / "read.csv", encoding="utf-8"))); ok = lambda q, k: q[k] == q["name"]
    for h in dict.fromkeys(q["how"] for q in Q):
        P = [q for q in Q if q["how"] == h]; V = [q for q in P if q["ang"]]; print(f"\n== 화질 {h} {SPOIL[h]} · 패 {len(P)} · 화면에 들어온 것 {len(V)}\n  각도      패 수 | 펴서 | 그대로 | 확신 0.8 이상으로 맞음(펴서)")
        for lo, hi in ((0, 20), (20, 30), (30, 40), (40, 45), (45, 50), (50, 55), (55, 60), (60, 65), (65, 75)):
            v = [q for q in V if lo <= float(q["ang"]) < hi]
            if v:
                print(f"  {lo:2d} ~ {hi:2d}°  {len(v):5d} | {100 * np.mean([ok(q, 'flat') for q in v]):5.1f}% | {100 * np.mean([ok(q, 'raw') for q in v]):5.1f}% | {100 * np.mean([ok(q, 'flat') and float(q['fc']) >= 0.8 for q in v]):5.1f}%")
        print("  배치(뒤로_화각) 기준 | 화면 안 | 읽음(펴서, 전체 패 중) | 줄 전체가 맞음(펴서) | 줄 전체(그대로)")
        for o in dict.fromkeys(q["opt"] for q in P):
            for b in dict.fromkeys(q["basis"] for q in P):
                v = [q for q in P if q["opt"] == o and q["basis"] == b]; R = {}
                for q in v:
                    R.setdefault(q["row"], []).append(q)
                if v:
                    print(f"  {o:7s} {b:6s} | {100 * np.mean([q['ang'] != '' for q in v]):5.1f}% | {100 * np.mean([ok(q, 'flat') for q in v]):5.1f}% | {100 * np.mean([all(ok(q, 'flat') for q in w) for w in R.values()]):5.1f}% | {100 * np.mean([all(ok(q, 'raw') for q in w) for w in R.values()]):5.1f}%   ({len(R)}줄 {len(v)}장)")


ANGS = (0, 30, 40, 45, 50, 55, 60, 65, 70)


def expect():
    """각도 → 확신(0.8) 있게 맞을 비율(sweep)을 매장 손패 3,169줄의 각도(store_angle.py 가 저장)에 입혀, 줄 전체를 읽을 확률을 낸다."""
    g = np.load(SIM / "angles.npz"); print("배치(뒤로_화각) 기준 | 줄 전체를 확신 있게 읽을 확률: 화질 " + " / ".join(SPOIL))
    for o in ("0_103", "0_120", "10_140", "20_120", "20_125", "20_130", "25_130", "30_130"):
        src = SIM / f"sweep_{'0_120' if o.startswith('0_') else '10_140' if o == '10_140' else '20_130'}.csv"; Q = list(csv.DictReader(open(src, encoding="utf-8")))
        for b in ("wall", "center"):
            row, a = g["row"], g[f"{o}_{b}"]; v = []
            for h in SPOIL:
                y = [np.mean([q["got"] == q["name"] and float(q["conf"]) >= 0.8 for q in Q if q["how"] == h and int(q["ang"]) == x]) for x in ANGS]; p = np.where(np.isfinite(a), np.interp(np.nan_to_num(a, nan=90), ANGS, y), 0.0); s = np.ones(row.max() + 1); np.multiply.at(s, row, p); v.append(100 * s.mean())
            print(f"  {o:7s} {b:6s} | " + " / ".join(f"{x:5.1f}%" for x in v))


def sweep_one(a):
    """패 하나를 정한 각도에 세워 세 화질로 읽는다. 옆 패의 앞뒤 어긋남은 잰 줄에서 뽑는다."""
    k, angs, opt = a; rng = np.random.default_rng(7000 + k); c = G["cam"][opt][1].copy(); c[0] = 0.0; D = float(np.median([r[2] for r in G["rows"]])) - (WALL + c[1]); out, crops = [], []
    for ang in angs:
        row = G["rows"][rng.integers(0, len(G["rows"]))]; off = np.r_[row[5], row[5], row[5]]; j = rng.integers(2, len(off) - 2); off = off[j - 2: j + 3] - off[j]; X = D * math.tan(math.radians(ang)); e, n = np.array([1.0, 0]), np.array([0, -1.0])
        T = [(np.array([X + (m - 2.5) * TW, c[1] + D]) - n * off[m], e, n, TW) for m in range(5)]; pick = rng.integers(0, len(G["f"]), 5); pick[2] = k; im, u0, v1, own = render(c, T, [G["f"][q].astype(np.float32) for q in pick], 2, ((190, 120, 150), (120, 118, 165))[k % 2])
        u, _ = project(c, face_points(T[2], c[16], np.array([0, TW]), np.array([14.0, 14.0]))); err = (rng.normal(0, 0.4), rng.normal(0, 0.7))
        for h in SPOIL:
            crops.append(flat(spoil(im, rng, h), u0, v1, c, T[2], err)); out.append([opt, ang, h, G["n"][k], round(float(abs(u[1] - u[0])), 1)])
    R = [q for s in range(0, len(crops), 32) for q in read(crops[s: s + 32])]; return [o + [q[0], q[1]] for o, q in zip(out, R)]


def sweep(opts):
    angs = ANGS; n = len(np.load(SIM / "faces.npz")["names"])
    with ProcessPoolExecutor(6, initializer=init) as ex:
        Q = [q for w in ex.map(sweep_one, [(k, angs, o) for o in opts for k in range(n)], chunksize=6) for q in w]
    with open(SIM / f"sweep_{opts[0]}.csv", "w", newline="\n", encoding="utf-8") as f:
        w = csv.writer(f, lineterminator="\n"); w.writerow(["opt", "ang", "how", "name", "w", "got", "conf"]); w.writerows(Q)
    for o in opts:
        print(f"\n{o} · 각도마다 {n}장 — 가로 화소 | 맞음 good/mid/bad | 확신 0.8 이상으로 맞음 good/mid/bad")
        for a in angs:
            v = {h: [q for q in Q if q[0] == o and q[1] == a and q[2] == h] for h in SPOIL}; print(f"  {a:2d}° {np.median([q[4] for q in v['good']]):4.0f} | " + " / ".join(f"{100 * np.mean([q[5] == q[3] for q in v[h]]):5.1f}" for h in SPOIL) + " | " + " / ".join(f"{100 * np.mean([q[5] == q[3] and q[6] >= 0.8 for q in v[h]]):5.1f}" for h in SPOIL))


if __name__ == "__main__":
    if sys.argv[1] == "expect":
        expect(); sys.exit()
    if sys.argv[1] == "sweep":
        sweep(sys.argv[2].split(",")); sys.exit()
    if sys.argv[1] == "show":
        show(); sys.exit()
    n = int(sys.argv[2]) if len(sys.argv) > 2 else 164; part = [int(x) for x in sys.argv[3].split("/")] if len(sys.argv) > 3 else [0, 1]; g = np.load(SIM / "geom.npz", allow_pickle=True); opts = sys.argv[4].split(",") if len(sys.argv) > 4 else [k[4:] for k in g.files if k.startswith("cam_")]; idx = np.random.default_rng(5).permutation(len(g["rows"]))[:n][part[0]::part[1]]
    with ProcessPoolExecutor(6, initializer=init) as ex:
        Q = [q for w in ex.map(work, [(int(r), opts, ("wall",), tuple(SPOIL)) for r in idx]) for q in w]
    with open(SIM / "read.csv", "w", newline="\n", encoding="utf-8") as f:
        w = csv.writer(f, lineterminator="\n"); w.writerow(["row", "basis", "opt", "i", "name", "ang", "w", "hid", "how", "flat", "fc", "raw", "rc"]); w.writerows(Q)
    show()
