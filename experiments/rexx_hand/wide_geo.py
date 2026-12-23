"""손패 카메라 두 대를 화면 양옆으로 벌리고 안쪽으로 돌린 배치(2026-12-23 사용자 그림)를 정한 안(±80)과 숫자로만 견준다.

  PYTHONDONTWRITEBYTECODE=1 python -X utf8 wide_geo.py      → 표 + frames/sim/wide_geo.json
재는 것: (1) 매장 손패 줄 덮음 (2) 비스듬한 각 · 가로 화소 (3) 낮춰야 하는 벽의 길이 (4) 앉은 사람의 자기 손패 · 자기 화면.
조준 s = raise_cam.cams 그대로(정면). 조준 h = 렌즈 끝 (∓off, -(375+back), 펠트+high) 에서 (∓78, -(375-53), 펠트+14) 를 본다.
hardware/ 는 읽지 않는다: store_cover 가 맨 위에서 부르는 hardware 모듈은 빈 것으로 바꿔 끼운다(load · tiles 는 그 모듈을 안 쓴다).
"""
import json
import math
import sys
import time
import types

import numpy as np

for _m in ("camera", "table_envelope", "params"):
    sys.modules[_m] = types.ModuleType(_m)
sys.modules["params"].make_params = None
_path = list(sys.path)
import low_check as lc  # noqa: E402
import raise_cam as rc  # noqa: E402
import store_cover as sc  # noqa: E402

sys.path[:] = _path
WALL, FZ, W, H, RIM = rc.WALL, rc.FZ, rc.W, rc.H, 15.0
SETUPS = [(40, 50, 120, o, a) for o, a in ((80, "s"), (100, "h"), (125, "h"), (160, "h"), (200, "h"), (240, "h"))] + [(40, 50, 90, o, "h") for o in (160, 200, 240)] + [(40, 50, 70, 240, "h"), (70, 50, 90, 240, "h")]
FRONT = lc.R0                                              # 주둥이 앞 반지름 = 렌즈 자리의 반폭


def name(s):
    return f"뒤{s[0]} 높{s[1]} ±{s[3]}{s[4]} {s[2]}°"


def cams(back, high, hfov, off, aim):
    if aim == "s":
        return rc.cams(back, high, hfov, off)
    f = W / math.radians(hfov); o = []
    for sg in (-1, 1):
        L = np.array([sg * off, -(WALL + back), FZ + high]); T = np.array([sg * 78.0, -(WALL - 53), FZ + 14]); d = T - L; d /= np.linalg.norm(d); r = np.cross(d, (0, 0, 1)); r /= np.linalg.norm(r)
        o.append(np.r_[L, r, np.cross(r, d), d, f, f, W, H, FZ])
    return np.array(o)


def aim_deg(c):
    """(안쪽으로 돈 각, 숙인 각)."""
    return math.degrees(math.atan2(-np.sign(c[0]) * c[9], c[10])), math.degrees(-math.asin(c[11]))


def project(c, P):
    d = P - c[:3]; x, y, z = d @ c[3:6], d @ c[6:9], d @ c[9:12]; r = np.hypot(x, y); t = np.arctan2(r, z) / np.maximum(r, 1e-9); return c[12] * t * x, c[13] * t * y


def view(C, X, D):
    """패마다: 카메라별 보임(n, 2), 각도, 가로 화소, 고른 카메라(없으면 -1). X · D = (왼쪽 끝, 오른쪽 끝)의 옆 자리 · 벽에서 거리."""
    y = -(WALL - D); q = lambda z: np.stack([X, y, np.full_like(X, FZ + z)], -1); e = np.stack([X[:, 1] - X[:, 0], y[:, 1] - y[:, 0]], -1); w = np.hypot(*e.T); nn = np.stack([e[:, 1], -e[:, 0]], -1) / w[:, None]; m = np.stack([X.mean(1), y.mean(1)], -1); O, A, P = [], [], []
    for c in C:
        # 아래 모서리 z 는 seen 과 같이 0.5, 크기는 best_view 와 같이 0 · 28
        a = [project(c, q(z)) for z in (0.5, 28.0)]; ins = np.all([(np.abs(u) <= W / 2).all(1) & (np.abs(v) <= H / 2).all(1) for u, v in a], 0); O.append(ins & (rc.hidden(D, -WALL - c[1], c[2] - FZ, 0, RIM) <= 2).all(1))
        g = m - c[:2]; A.append(np.degrees(np.arccos(np.clip(-(g * nn).sum(1) / np.hypot(*g.T), -1, 1)))); P.append(np.mean([np.abs(np.diff(project(c, q(z))[0], axis=1))[:, 0] for z in (0.0, 28.0)], 0))
    O, A, P = (np.stack(v, 1) for v in (O, A, P)); k = np.where(O, A, 999).argmin(1); i = np.arange(len(k)); none = ~O.any(1)
    return O, np.where(none, np.nan, A[i, k]), np.where(none, np.nan, P[i, k]), np.where(none, -1, k)


def pod(P, C, tilt=None):
    """low_check.in_pod 를 카메라 자리 · 방향으로 옮긴 것. 받침은 돌리지 않고 상자 가운데 밑으로 x 만 옮긴다. tilt 를 주면 숙임만 그 값으로 바꾼다."""
    out = np.zeros(P.shape[:-1], bool); R0, SQ, A1, A2, CH = lc.R0, lc.SQ, lc.A1, lc.A2, lc.CH
    for c in C:
        yaw, tl = aim_deg(c); tl = math.radians(tl if tilt is None else tilt); ct, st = math.cos(tl), math.sin(tl); fh = c[9:11] / np.hypot(*c[9:11]); set_, high = -WALL - c[1], c[2] - FZ
        dx, dh, dz = P[..., 0] - c[0], P[..., 1] - (lc.INNER + set_), P[..., 2] - high; bk = -dx * fh[0] + dh * fh[1]; x = dx * fh[1] + dh * fh[0]; a, s = bk * ct + dz * st, -bk * st + dz * ct
        t = np.clip(a / A1, 0, 1); snout = (a >= 0) & (a <= A1) & (np.hypot(np.maximum(np.abs(x) - SQ * t, 0), np.maximum(np.abs(s) - SQ * t, 0)) <= (1 - t) * R0 + 1e-9)
        box = (a >= A1) & (a <= A2) & (np.abs(x) <= SQ) & (np.abs(s) <= SQ) & (s <= CH[0][1] - np.maximum(a - CH[0][0], 0) * (CH[0][1] - CH[1][1]) / (CH[1][0] - CH[0][0]))
        g0, g1 = [(lc.INNER + set_ + u * ct + SQ * st, high + u * st - SQ * ct) for u in (A1, A2)]; cr = lambda u, v: (v[0] - u[0]) * (P[..., 2] - u[1]) - (v[1] - u[1]) * (P[..., 1] - u[0]); d = [cr(g0, g1), cr(g1, lc.C), cr(lc.C, g0)]
        base = np.abs(P[..., 0] - (c[0] - (A1 + A2) / 2 * ct * fh[0])) <= SQ
        out |= snout | box | (base & (((d[0] >= 0) & (d[1] >= 0) & (d[2] >= 0)) | ((d[0] <= 0) & (d[1] <= 0) & (d[2] <= 0))))
    return out


def behind(C, nhalf, X, D, step=0.6):
    """매장 손패의 패마다(가운데) 자세별로 아래 2 mm 를 넘게 가려지는지 — 높이 2.25 mm 점으로 가는 시선이 막히는가."""
    x, d = X.mean(1), D.mean(1); out = {}; far = max(lc.D[0], lc.INNER + 80 + lc.SET) + 1
    for nm, (eh, ez) in lc.EYES.items():
        eye = np.array([0.0, eh, ez]); b = np.stack([x, lc.INNER - d, np.full_like(x, 2.25)], -1); hit = np.zeros(len(x), bool); hs = np.arange(lc.INNER - 1, far, step)
        for i in range(0, len(x), 4000):
            q = b[i:i + 4000]; k = (eh - hs) / (eh - q[:, 1:2]); P = eye + (q - eye)[:, None] * k[..., None]; hit[i:i + 4000] = (rim(P, nhalf) | pod(P, C)).any(1)
        out[nm] = hit
    return out


def rim(P, nhalf):
    old = lc.NHALF; lc.NHALF = nhalf
    try:
        return lc.in_rim(P)
    finally:
        lc.NHALF = old


def seat(C, nhalf, tilt=None, step=0.4):
    """앉은 사람: 자세 → {거리: (아래 가림 최대 mm, 그 패 x, 어디든 가려진 높이의 최대 mm)}, 화면 가려진 %."""
    zz = np.arange(0.25, 28.0, 0.25); far = max(lc.D[0], lc.INNER + 80 + lc.SET) + 1; out = {}
    for nm, (eh, ez) in lc.EYES.items():
        eye = np.array([0.0, eh, ez]); r = {}
        for d in (25, 37, 53, 64):
            v = []
            for x in lc.XS:
                lo = al = 0.0
                for dx in (-10.5, 0, 10.5):
                    b = np.stack([np.full_like(zz, x + dx), np.full_like(zz, lc.INNER - d), zz], -1); n = int(np.linalg.norm(b - eye, axis=1).max() / step) + 1; k = np.linspace(0, 1, n)[1:-1]; h = eye[1] + (b[0, 1] - eye[1]) * k; k = k[(h > lc.INNER - 1) & (h < far)]
                    P = eye + (b - eye)[:, None] * k[:, None]; hit = (rim(P, nhalf) | pod(P, C, tilt)).any(1); lo = max(lo, 28.0 if hit.all() else zz[np.argmin(hit)] - 0.25); al = max(al, hit.sum() * 0.25)
                v.append((lo, x, al))
            m = max(v); r[d] = (float(m[0]), float(m[1]), float(max(q[2] for q in v)))
        aw, ah = 172.3, 107.7; uf = np.array([lc.C[0] - lc.D[0], lc.C[1] - lc.D[1]]); uf /= np.hypot(*uf); mid = (np.array(lc.C) + np.array(lc.D)) / 2; hid = 0
        for v in np.linspace(ah / 2, -ah / 2, 25):
            q = mid + uf * v + np.array([uf[1], -uf[0]]) * 0.4; b = np.array([(u, *q) for u in np.linspace(-aw / 2, aw / 2, 41)]); n = int(np.linalg.norm(b - eye, axis=1).max() / step) + 1; k = np.linspace(0, 1, n)[1:-1]
            P = eye + (b - eye)[:, None] * k[:, None]; use = (np.linalg.norm(P - b[:, None], axis=2) > 2.0) & (P[..., 1] < lc.D[0] + 40); hid += int((use & (pod(P, C, tilt) | (rim(P, nhalf) & (P[..., 1] <= lc.C[0])))).any(1).sum())
        out[nm] = {"hand": r, "screen_pct": 100 * hid / (41 * 25)}
    return out


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8"); t0 = time.time(); R, A, *_ = sc.load(); T = sc.tiles(A); row, X, D = T; nr = len(A); J = {"rows": nr, "tiles": len(row), "setups": {}}
    xs = np.array(lc.XS); SX, SD = np.stack([xs - 10.5, xs + 10.5], 1), np.full((14, 2), 53.0); print(f"손패 줄 {nr} · 패 {len(row)}장 · 줄 가운데 x 1/50/99% {np.percentile((A[:, 2] + A[:, 3]) / 2, (1, 50, 99)).round(1).tolist()} mm")
    for s in SETUPS:
        C = cams(*s); O, ang, px, k = view(C, X, D); full = np.ones(nr, bool); np.logical_and.at(full, row, O.any(1)); j = J["setups"][name(s)] = {"back": s[0], "high": s[1], "hfov": s[2], "off": s[3], "aim": s[4]}
        j["yaw"], j["tilt"] = aim_deg(C[0]); j["cover_pct"] = 100 * full.mean(); j["cover_seen"] = float(rc.seen(C, T, RIM)); j["tile_pct"] = 100 * O.any(1).mean()
        wa, wp = np.zeros(nr), np.full(nr, 9e9); np.maximum.at(wa, row, np.nan_to_num(ang, nan=999.0)); np.minimum.at(wp, row, np.nan_to_num(px, nan=0.0))          # 안 보이는 패가 낀 줄 = 가장 나쁨
        j["ang_all"] = np.percentile(wa, (50, 90)).tolist(); j["px_all"] = np.percentile(wp, (50, 10)).tolist(); j["ang_full"] = np.percentile(wa[full], (50, 90)).tolist(); j["px_full"] = np.percentile(wp[full], (50, 10)).tolist()
        so, sa, sp, sk = view(C, SX, SD); j["row53"] = [{"x": float(x), "cam": "LR-"[int(q)], "ang": float(a), "px": float(p)} for x, q, a, p in zip(xs, sk, sa, sp)]
        l7 = view(C[:1], SX[:7], SD[:7]); j["left7"] = [float(np.nanmax(l7[1])), float(np.nanmin(l7[2])), int(l7[0].sum())]
        for lim in (40, 60, 80, 100):
            j[f"cover_px{lim}"] = 100 * float((wp >= lim).mean())
        far_side = (np.sign(X.mean(1)) == np.where(k == 0, 1, -1)) & (k >= 0) & (np.abs(X.mean(1)) > 21.5); j["cross_side_rows_pct"] = 100 * len(np.unique(row[far_side])) / nr
        fr = np.stack([rc.hidden(D, s[0], s[1], 0, RIM) > 2]).any(0).any(1) & ~O.any(1); j["miss_rows"] = {"벽에 가림": 100 * len(np.unique(row[fr])) / nr, "화면 밖": 100 * len(np.unique(row[~O.any(1) & ~fr])) / nr}
        wx = {}
        for i, c in enumerate(C):
            m = k == i; wx[i] = (c[0] + (X[m] - c[0]) * s[0] / (s[0] + D[m])).ravel()
        al = np.concatenate(list(wx.values())); p = lambda v: [float(q) for q in (v.min(), *np.percentile(v, (1, 99)), v.max())]; e = s[3] + FRONT; j["cross"] = p(al); j["cross_L"], j["cross_R"] = p(wx[0]), p(wx[1])
        j["low"] = [min(al.min(), -e), max(al.max(), e)]; j["low99"] = [min(j["cross"][1], -e), max(j["cross"][2], e)]
        j["seg_L"], j["seg_R"] = [[float(min(a, c0 - FRONT)), float(max(b, c0 + FRONT))] for (a, b), c0 in ((j["cross_L"][1:3], -s[3]), (j["cross_R"][1:3], s[3]))]; j["low"], j["low99"] = [[float(v) for v in q] for q in (j["low"], j["low99"])]
        # 아래 시선이 낮춘 면 비탈 끝(뒤로 34, 높이 40)을 넘는가 — 정한 안의 테두리 모양을 그대로 쓸 수 있는지
        j["ramp_z"] = s[1] * (53 + lc.NB) / (53 + s[0])
    V = list(J["setups"].items())
    print("\n[1 · 2] 매장 손패 줄 " + str(nr) + "개 — 줄 전체 보임 %(괄호 = raise_cam.seen) · 패 낱장 % | 줄마다 가장 나쁜 패: 각도 가운데/90% · 가로 화소 가운데/10% (전체 줄, 안 보이는 패가 낀 줄은 각 999 · 0 px) | 다 보인 줄만")
    print("| 배치 | 안쪽 회전 · 숙임 | 줄 전체 | 패 낱장 | 각도 50/90 | 화소 50/10 | 다 보인 줄 각도 50/90 | 화소 50/10 |\n|---|---|---|---|---|---|---|---|")
    for n, j in V:
        print(f"| {n} | {j['yaw']:.1f}° · {j['tilt']:.1f}° | {j['cover_pct']:.1f} ({j['cover_seen']:.1f}) | {j['tile_pct']:.1f} | " + " | ".join(f"{j[a][0]:.{q}f} / {j[a][1]:.{q}f}" for a, q in (("ang_all", 1), ("px_all", 0), ("ang_full", 1), ("px_full", 0))) + " |")
    print("\n줄에서 가장 좁게 찍힌 패가 이 화소를 넘는 줄 % · 반대쪽 카메라로 읽는 패(가운데에서 한 장 넘게 건너편)가 낀 줄 % · 다 안 보이는 줄의 까닭 %\n| 배치 | 40 px | 60 px | 80 px | 100 px | 건너편 카메라가 낀 줄 | 벽 15 mm 에 가림 | 화면 밖 |\n|---|---|---|---|---|---|---|---|")
    for n, j in V:
        print(f"| {n} | " + " | ".join(f"{j[f'cover_px{q}']:.1f}" for q in (40, 60, 80, 100)) + f" | {j['cross_side_rows_pct']:.1f} | {j['miss_rows']['벽에 가림']:.1f} | {j['miss_rows']['화면 밖']:.1f} |")
    print("\n[2 이어] 손패가 변 가운데 · 벽에서 53 mm 에 반듯이 — 패 자리별 고른 카메라 · 각도° / 가로 화소\n| 배치 | " + " | ".join(f"{x:+.1f}" for x in xs) + " | 14장 최대 각 / 최소 px | 왼쪽 카메라 · 왼쪽 7장 |\n|" + "---|" * 17)
    for n, j in V:
        r = j["row53"]; print(f"| {n} | " + " | ".join(f"{q['cam']} {q['ang']:.0f}/{q['px']:.0f}" for q in r) + f" | {max(q['ang'] for q in r):.1f} / {min(q['px'] for q in r):.0f} | {j['left7'][0]:.1f} / {j['left7'][1]:.0f} ({j['left7'][2]}/7 보임) |")
    print(f"\n[3] 패 밑동으로 가는 시선이 벽 자리를 지나는 x(mm), 낮춘 벽이 필요한 x 범위(렌즈 자리 ±{FRONT} 포함)\n| 배치 | 시선 최소 / 1% / 99% / 최대 | 합친 범위(최소 ~ 최대) · 길이 | 합친 범위(1 ~ 99%) · 길이 | 카메라마다 따로 낮출 때(1 ~ 99%) 왼 · 오른 | 53 mm 시선이 비탈 끝(높이 40)을 지나는 높이 |\n|---|---|---|---|---|---|")
    for n, j in V:
        g = lambda q: f"{q[0]:+.0f} ~ {q[1]:+.0f}"; print(f"| {n} | " + " / ".join(f"{q:+.0f}" for q in j["cross"]) + f" | {g(j['low'])} · {j['low'][1] - j['low'][0]:.0f} | {g(j['low99'])} · {j['low99'][1] - j['low99'][0]:.0f} | {g(j['seg_L'])} ({j['seg_L'][1] - j['seg_L'][0]:.0f}) · {g(j['seg_R'])} ({j['seg_R'][1] - j['seg_R'][0]:.0f}) | {j['ramp_z']:.1f} |")
    print(f"  ({time.time() - t0:.0f}초)\n\n[4] 앉은 사람(눈 x = 0) — 자기 손패 아래 가림 최대 mm(그 패의 x), 벽 ~ 손패 25 / 37 / 53 / 64 mm · 자기 화면 가려진 % | 매장 줄 = 매장 손패 줄 가운데 아래가 2 mm 넘게 가려지는 패가 낀 줄 %\n| 배치 | 턱 숙임 | 낮춘 벽 반폭 | " + " | ".join(lc.EYES) + " | 매장 줄 " + " / ".join(lc.EYES) + " |\n|---|---|---|---|---|---|---|")
    done = {}
    for s in SETUPS:
        key = (s[0], s[1], s[3], s[4]); j = J["setups"][name(s)]
        if key in done:
            j["seat"] = done[key]; continue                 # 화각만 다르면 턱이 같다
        C = cams(*s); nh = lc.NHALF if s[4] == "s" else max(lc.NHALF, math.ceil(j["low99"][1])); j["seat"] = done[key] = {"nhalf": nh}; bh = j["seat"]["store_rows_pct"] = {nm: 100 * len(np.unique(row[h])) / nr for nm, h in behind(C, nh, X, D).items()}
        for lab, tl in (("광축대로", None),) + ((("21.2° 고정", 21.2),) if s[4] == "h" else ()):
            q = j["seat"][lab] = seat(C, nh, tl); cell = lambda r: " / ".join(f"{h[0]:.1f}" + (f"(x {h[1]:+.1f})" if h[0] else "") + (f"(중간 {h[2]:.1f})" if h[2] > h[0] else "") for h in r["hand"].values()) + f" · 화면 {r['screen_pct']:.1f}%"
            print(f"| 뒤{s[0]} 높{s[1]} ±{s[3]}{s[4]} | {lab} | {nh:.0f} | " + " | ".join(cell(r) for r in q.values()) + " | " + (" / ".join(f"{v:.1f}" for v in bh.values()) if tl is None else "") + " |")
    print(f"  ({time.time() - t0:.0f}초)\n\n[맞춰 볼 값]"); S = J["setups"]; ck = J["checks"] = []; near = lambda a, b, p: abs(round(a, p) - b) < 1e-6
    def chk(what, exp, act, ok):
        ck.append({"what": what, "expected": exp, "actual": act, "ok": bool(ok)}); print(("맞음" if ok else "안 맞음") + f" | {what} | 기대 {exp} | 잰 값 {act}")
    for n, j in V:
        chk(f"줄 덮음 = raise_cam.seen: {n}", f"{j['cover_seen']:.4f}", f"{j['cover_pct']:.4f}", round(j["cover_seen"], 1) == round(j["cover_pct"], 1))
    c1 = cams(40, 50, 120, 80, "h")[0]
    for o, (y, t), c in ((240, (60.1, 10.9), cams(40, 50, 120, 240, "h")[0]), (125, (26.8, 19.1), cams(40, 50, 120, 125, "h")[0]), (80, (1.2, 21.2), c1)):
        a = aim_deg(c); chk(f"조준 h ±{o} 방향", f"{y} · {t}", f"{a[0]:.1f} · {a[1]:.1f}", near(a[0], y, 1) and near(a[1], t, 1))
    for o, (a, p) in {80: (34.7, 136), 125: (49.7, 86), 160: (57.2, 61), 200: (63.2, 42), 240: (67.5, 30)}.items():
        v = S[f"뒤40 높50 ±{o}{'s' if o == 80 else 'h'} 120°"]["left7"]; chk(f"반듯한 줄 자기 쪽 7장 ±{o}", f"{a}° / {p} px", f"{v[0]:.1f}° / {v[1]:.1f} px", near(v[0], a, 1) and near(v[1], p, 0))
    for o in (80, 240):                                     # 턱을 돌린 방향 검사: 광축 뒤 28 mm 는 턱 속, 앞 1 mm 는 밖
        c = cams(40, 50, 120, o, "h"); g = np.array([[(q[0] + k * q[9], -(q[1] + k * q[10]), q[2] + k * q[11] - FZ) for k in (-28, 1)] for q in c]); v = pod(g, c); chk(f"턱 방향 ±{o}h", "[속, 밖] 둘 다", str(v.tolist()), v[:, 0].all() and not v[:, 1].any())
    q = S["뒤40 높50 ±80s 120°"]["seat"]["광축대로"]
    for nm, e, sp in (("보통", (0, 0, 0, 0), 0.0), ("숙임", (0, 0, 0, 0), 1.2), ("기댐", (12.2, 2.0, 0, 0), 0.0)):
        v = [h[0] for h in q[nm]["hand"].values()]; chk(f"앉은 사람 ±80 {nm}", f"손패 {e} · 화면 {sp}%", f"손패 {tuple(v)} · 화면 {q[nm]['screen_pct']:.1f}%", all(abs(a - b) <= 0.051 for a, b in zip(v, e)) and near(q[nm]["screen_pct"], sp, 1))
    json.dump(J, open(sc.HERE / "frames" / "sim" / "wide_geo.json", "w", encoding="utf-8", newline="\n"), ensure_ascii=False, indent=1); print(f"{sum(c['ok'] for c in ck)}/{len(ck)} 맞음 · {time.time() - t0:.0f}초")
