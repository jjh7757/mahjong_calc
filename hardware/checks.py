"""점검: (1) 간섭(필수) (2) 카메라 손패 덮음(보고) (3) 화면 거리 · 각도(보고) (4) 넘어짐 여유(보고)
(5) 위 카메라 시야(보고, 아치가 있을 때) (6) 틀 안 전자부품 · 선(보고, harness.py). 카메라 덮개(joined)는 (2) 뒤에 [2-3] 으로 보고.

필수 점검은 간섭이다. 겹친 부피가 VOL_TOL(mm³) 을 넘으면 실패 → build.py 가 0 아닌 종료 코드를 낸다.
카메라 덮개(joined)가 있으면 둘 더: 뚜껑이 닫힌 곡면인가, 창 판을 끼운 채 나사 축 방향(+s)으로 안 걸리고 빠지는가(cover_fails).
"""

from __future__ import annotations

import copy
import math

import numpy as np

import camera as cam_mod
from params import Params
from table_envelope import hand_tile_centers_x, hand_tile_face

VOL_TOL = 1.0   # mm³
LIFT_TOL = 0.005   # mm³ — 덮개 들어 올리기에서 이보다 많이 겹치면 걸린 것
PANE_DENSITY = 1.19   # g/cm³ — 렌즈 앞 창 판(아크릴 짐작)


def _bbox_overlap(a, b, tol=1e-6, A=None, B=None) -> bool:
    A, B = A or a.bounding_box(), B or b.bounding_box()
    return (A.min.X < B.max.X - tol and B.min.X < A.max.X - tol and A.min.Y < B.max.Y - tol
            and B.min.Y < A.max.Y - tol and A.min.Z < B.max.Z - tol and B.min.Z < A.max.Z - tol)


def overlap_volume(a, b, A=None, B=None) -> float:
    """겹친 부피. A · B 는 미리 구해 둔 경계 상자(없으면 여기서 구함)."""
    if not _bbox_overlap(a, b, A=A, B=B):
        return 0.0
    r = a & b
    if r is None:
        return 0.0
    try:
        return abs(r.volume)
    except Exception:
        return 0.0


def interference(groups: dict[str, list[tuple[str, object]]], pairs: list[tuple[str, str]]) -> list[dict]:
    """groups 의 두 묶음끼리 모든 쌍의 겹친 부피. 같은 묶음끼리면 서로 다른 것끼리만."""
    rows = []
    boxes = {id(s): s.bounding_box() for lst in groups.values() for _, s in lst}      # 쌍마다 다시 구하지 않게
    for ga, gb in pairs:
        A, B = groups.get(ga, []), groups.get(gb, [])
        worst = 0.0
        worst_pair = ("-", "-")
        n = 0
        for i, (na, sa) in enumerate(A):
            for j, (nb, sb) in enumerate(B):
                if ga == gb and j <= i:
                    continue
                n += 1
                v = overlap_volume(sa, sb, boxes[id(sa)], boxes[id(sb)])
                if v > worst:
                    worst, worst_pair = v, (na, nb)
        rows.append({"a": ga, "b": gb, "pairs": n, "worst": worst, "worst_pair": worst_pair,
                     "ok": worst <= VOL_TOL})
    return rows


def coverage_summary(cov: dict[int, list[dict]], hand_count: int) -> list[dict]:
    rows = []
    for k, recs in cov.items():
        cv = [r for r in recs if r["covered"]]
        rows.append({
            "seat": k,
            "covered": len(cv),
            "full": sum(1 for r in cv if r["full"]),
            "occluded": sum(1 for r in recs if r["occluded"]),
            "low_hid": max((r["low_hid"] for r in cv), default=float("nan")),
            "n": hand_count,
            "worst_view": max((r["view_deg"] for r in cv), default=float("nan")),
            "min_px_w": min((r["px_w"] for r in cv), default=float("nan")),
            "min_px_h": min((r["px_h"] for r in cv), default=float("nan")),
        })
    return rows


GAPS_CAM = (15.0, 20.0, 25.0, 37.0, 53.0, 64.0, 75.0, 94.0)      # [2-1] 안쪽 벽 ~ 손패 앞면
GAPS_EYE = (25.0, 37.0, 53.0, 64.0)                              # [2-2]
HID_MIN = 0.3                                                    # [2-2] 이보다 많이 가려지면 "가려지는 패" 로 셈(mm)


def _with_gap(prm: Params, gap: float) -> Params:
    q = copy.deepcopy(prm)
    q.tiles.hand_row_center_dist = prm.rim.inner_half(prm.mech) - gap - prm.tiles.t / 2
    return q


def gap_report(prm: Params, blk: "cam_mod.Blocker") -> list[dict]:
    """손패가 안쪽 벽에서 떨어진 거리마다 자리 0 손패 덮음."""
    n = prm.tiles.hand_count
    return [{"gap": g, **coverage_summary(cam_mod.coverage(_with_gap(prm, g), blk, seats=(0,)), n)[0]} for g in GAPS_CAM]


def sight_report(prm: Params, blk: "cam_mod.Blocker", glass) -> list[dict]:
    """앉은 사람(자리 0, x = 0) 눈에서 자기 손패 아래쪽 · 자기 화면이 테두리(턱 · 덮개 포함)에 가려지는 정도. 자세 셋.
    손패는 패마다 앞면 세로선 다섯(왼끝 ~ 오른끝), 화면은 유효 화면 네 꼭짓점 사각형을 41 × 25 점으로 봄."""
    d, oh = prm.display, prm.rim.outer_half
    p0, p1, p2, p3 = (np.asarray(q, float) for q in glass)            # 왼아래 · 오른아래 · 오른위 · 왼위
    u, v = np.meshgrid(np.linspace(0, 1, 41), np.linspace(0, 1, 25))
    u, v = u.ravel()[:, None], v.ravel()[:, None]
    scr = p3 + (p2 - p3) * u + (p0 - p3) * v                          # v = 위끝에서 아래로
    tall = float(np.linalg.norm(p0 - p3))
    rows = []
    for name, back, h in (("보통", d.eye_back, d.eye_h), ("숙임", d.eye_fwd_back, d.eye_fwd_h), ("기댐", d.eye_lean_back, d.eye_lean_h)):
        eye = np.array([0.0, -(oh + back), h])
        hand = []
        for g in GAPS_EYE:
            q = _with_gap(prm, g)
            xs = hand_tile_centers_x(q)
            f = [hand_tile_face(q, x)["bottom"] for x in xs]
            pts = [b + np.array([dx, 0.0, 0.0]) for b in f for dx in np.linspace(-q.tiles.w / 2, q.tiles.w / 2, 5)]
            hid = np.array([cam_mod.hidden_from_bottom(blk, eye, b, q.tiles.h) for b in pts]).reshape(len(xs), 5).max(1)
            i = int(np.argmax(hid))
            hand.append({"gap": g, "hid": float(hid[i]), "n_hid": int((hid > HID_MIN).sum()), "n": len(xs), "x": [x for x, w in zip(xs, hid) if w > hid[i] - 0.05] if hid[i] > 0 else []})
        off = np.concatenate([blk.blocked(eye, row) for row in np.split(scr, 25)])
        down = 0.0                                                    # 가려진 칸만 0.1 mm 간격으로 다시 봐서 어디까지 내려오나
        fine = np.arange(0.0, 1.0, 0.1 / tall)[:, None]
        for uu in np.unique(u[off]):
            col = blk.blocked(eye, p3 + (p2 - p3) * uu + (p0 - p3) * fine)
            down = max(down, float(fine[col].max()) * tall if col.any() else 0.0)
        rows.append({"pose": name, "back": back, "h": h, "hand": hand, "scr": 100.0 * off.mean(), "scr_down": down,
                     "scr_x": (float(np.abs(scr[off, 0]).min()), float(np.abs(scr[off, 0]).max())) if off.any() else None})
    return rows


# ---------------------------------------------------------------- 카메라 덮개(pod_style = joined)
def wall_thickness(part, dens: float = 1.0, facing: float = 25.0, reach: float = 12.0) -> list[tuple[float, np.ndarray]]:
    """겉면 위 점(mm² 마다 dens 개, 삼각형마다 적어도 4개)마다 면에 수직으로 속을 향해 쏘아 맞은편 면까지 간 거리 [(mm, 점)](reach 보다 두꺼운 곳은 뺌).
    맞은편 면이 facing 도 안으로 나란한 곳만 센다(두 면이 비스듬히 만나는 모서리는 두께가 아니라 0 으로 줄어들므로 뺌)."""
    vs, ts = part.tessellate(0.05, 0.1)
    t = np.array([[v.X, v.Y, v.Z] for v in vs])[np.asarray(ts, int)]
    v0, e1, e2 = t[:, 0], t[:, 1] - t[:, 0], t[:, 2] - t[:, 0]
    nn = np.cross(e1, e2)
    area = np.linalg.norm(nn, axis=1)
    keep = area > 1e-9
    v0, e1, e2, nn = v0[keep], e1[keep], e2[keep], nn[keep] / area[keep][:, None]
    out = []
    tri = np.stack([v0, v0 + e1, v0 + e2])
    lo, hi = tri.min(0), tri.max(0)
    V0, E1, E2, NN = v0, e1, e2, nn
    for i in range(len(V0)):
        sw = np.stack([lo[i], hi[i], lo[i] - reach * NN[i], hi[i] - reach * NN[i]])      # 이 삼각형에서 쏜 선들이 지나는 상자와 닿는 면만
        near = np.all((hi >= sw.min(0) - 1e-6) & (lo <= sw.max(0) + 1e-6), axis=1)
        v0, e1, e2, nn = V0[near], E1[near], E2[near], NN[near]
        a1, a2 = E1[i], E2[i]
        k = np.arange(1, max(4, int(math.ceil(dens * np.linalg.norm(np.cross(a1, a2)) / 2))) + 1)
        uv = np.stack([(k * 0.7548776662) % 1.0, (k * 0.5698402910) % 1.0], 1)       # 고르게 흩어진 점(난수 아님)
        uv = np.where(uv.sum(1, keepdims=True) > 1.0, 1.0 - uv, uv)
        o = (V0[i] + uv[:, :1] * a1 + uv[:, 1:] * a2)[:, None, :]
        d = -NN[i]
        h = np.cross(d, e2)
        det = np.einsum("jk,jk->j", h, e1)
        with np.errstate(divide="ignore", invalid="ignore", over="ignore"):
            f = 1.0 / det
            s = o - v0
            u = f * np.einsum("ijk,jk->ij", s, h)
            q = np.cross(s, e1)
            v = f * np.einsum("k,ijk->ij", d, q)
            r = f * np.einsum("ijk,jk->ij", q, e2)
            hit = (np.abs(det) > 1e-9) & (u >= -1e-9) & (v >= -1e-9) & (u + v <= 1 + 1e-9) & (r > 1e-4)
        r = np.where(hit, r, np.inf)
        j = r.argmin(1)
        ok = (r[np.arange(len(j)), j] <= reach) & (nn[j] @ NN[i] < -math.cos(math.radians(facing)))
        out += [(float(r[a, j[a]]), o[a, 0]) for a in np.flatnonzero(ok)]
    return out


def cover_report(prm: Params, B: dict) -> dict | None:
    """자리 0 카메라 덮개: 크기 · 부피 · 가장 얇은 벽 · 창 · 나사 · 들어 올리기(창 판을 끼운 채). 덮개가 없는 배치면 None."""
    if not B.get("covers"):
        return None
    from build123d import Box, Pos
    from table_envelope import felt_z
    c, d = prm.camera, cam_mod.cover_dims(prm)
    lid = B["covers"][0][1]
    panes = [s for n, s in B["panes"] if n.startswith("자리0 ")]
    bb = lid.bounding_box()
    # 가장 얇은 벽: 창 둘레(홈 뒤 턱 · 홈 위 띠)와 나머지를 따로
    pose = cam_mod.camera_poses_seat0(prm)[0]
    near_win, rest = [], []
    for t, q in wall_thickness(lid):
        v = q - pose.lens
        a, s, dx = -float(v @ pose.fwd), float(v @ pose.up), abs(abs(q[0]) - c.two_offset)
        win = a < 0.01 and dx < d["pane_hw"] + 0.5 and s < d["pane_top"] + 0.5 and c.pod_pane_t > 0
        (near_win if win else rest).append((t, a, s, float(q[0])))
    # 들어 올리기: 뚜껑에 창 판을 끼운 채로, 카메라 두 대와 테두리(덮개 둘레만 잘라 씀)에 걸리는지
    cams = [s for n, s in B["cams"] if n.startswith("자리0-")]
    crop = Pos(0, -(prm.rim.inner_half(prm.mech) + 45), felt_z(prm) + 50) * Box(2 * d["half_x"] + 40, 110, 110)
    rim = [r for _, s in B["rim"] if _bbox_overlap(s, crop) and (r := s & crop) is not None and r.solids()]
    steps = [1.0 * i for i in range(61)]
    lift = {}
    lift_s = f"나사 축 방향(+s, 수직에서 탁자 가운데 쪽으로 {c.low_tilt:g}°)"      # 이쪽은 필수(cover_fails), 똑바로 위는 보고만
    for name, v in ((lift_s, pose.up), ("똑바로 위(+z)", np.array([0.0, 0.0, 1.0]))):
        worst = {f"{a} × {b}": (0.0, 0.0, None) for a in (("뚜껑", "창 판") if panes else ("뚜껑",)) for b in ("카메라", "테두리")}      # (최대 겹침, 그 높이, 처음 걸린 높이)
        for h in steps:
            for a, parts in (("뚜껑", [lid]), ("창 판", panes)):
                moved = [Pos(*(v * h)) * s for s in parts]
                for b, others in (("카메라", cams), ("테두리", rim)):
                    w = max((overlap_volume(m, o) for m in moved for o in others), default=0.0)
                    if w > LIFT_TOL:
                        w0, h0, first = worst[f"{a} × {b}"]
                        worst[f"{a} × {b}"] = (max(w, w0), h if w > w0 else h0, h if first is None else first)
        lift[name] = worst
    down = Pos(*(-pose.up * 1.0)) * lid                               # 셈이 되는지 확인: 1 mm 내리면 겹쳐야 함
    return {"half_x": d["half_x"], "top_felt": bb.max.Z - felt_z(prm), "top_rim": bb.max.Z - felt_z(prm) - prm.rim.h_above_felt,
            "h_range": (-bb.max.Y, -bb.min.Y), "volume": lid.volume, "solids": len(lid.solids()),
            "closed": bool(lid.is_valid and lid.is_manifold),
            "mass_g": lid.volume * prm.shell.density / 1000.0, "pane_g": [s.volume * PANE_DENSITY / 1000.0 for s in panes],
            "thin": min(rest), "thin_win": min(near_win) if near_win else None, "dims": d,
            "pane_vol": [s.volume for s in panes],
            "pane_hit": max((overlap_volume(s, o) for s in panes for o in [lid, *rim, *cams]), default=0.0),
            "screws": cam_mod.cover_screws(prm), "lift": lift, "lift_s": lift_s, "steps": steps, "down": max(overlap_volume(down, o) for o in rim)}


def cover_fails(r: dict | None) -> list[str]:
    """덮개 필수 점검에서 실패한 까닭들(빈 목록이면 통과). r = cover_report 의 답, 덮개가 없는 배치면 None."""
    if not r:
        return []
    out = []
    if not r["closed"]:
        out.append("뚜껑이 닫힌 곡면이 아님(보스 · 벽이 선으로만 닿는 곳이 있는지 볼 것)")
    bad = [f"{k} {v:.2f} mm³({first:.0f} mm 부터)" for k, (v, _, first) in r["lift"][r["lift_s"]].items() if v > LIFT_TOL]
    if bad:
        out.append(f"나사 축 방향으로 들어 올릴 때 걸림: {', '.join(bad)}")
    return out


def format_cover(prm: Params, r: dict) -> list[str]:
    c, d = prm.camera, r["dims"]
    h_in, h_out = d["hole_in"], d["hole"](c.pod_recess)
    L = [f"[2-3] 카메라 덮개(변마다 1개, 자리 0 기준, 보고) — 두 카메라를 한 번에 감싸는 뚜껑({c.pod_style}), 아래가 트인 캡을 받침(껍데기와 한 몸) 위에 얹음",
         f"  크기: 폭 {2 * r['half_x']:.0f} mm(|x| {r['half_x']:.0f} 까지), 가운데에서 {r['h_range'][0]:.1f} ~ {r['h_range'][1]:.1f} mm, "
         f"꼭대기 펠트 위 {r['top_felt']:.1f} · 테두리 윗면 위 {r['top_rim']:.1f} mm, 양끝 모서리 둥글림 {c.pod_round:g} mm",
         f"  뚜껑: 부피 {r['volume'] / 1000:.1f} cm³ · 어림 {r['mass_g']:.0f} g(밀도 {prm.shell.density:g}), 덩어리 {r['solids']}개, 닫힌 곡면 {'예' if r['closed'] else '아니오(실패)'}"]
    t, a, s, x = r["thin"]
    ln = f"  가장 얇은 벽: 창 둘레 말고 {t:.2f} mm(x {x:.0f} · 렌즈 끝에서 뒤로 {a:.1f} · 위로 {s:.1f})"
    if r["thin_win"]:
        t, a, s, x = r["thin_win"]
        ln += f", 창 둘레 {t:.2f} mm(x {x:.0f} · 뒤로 {a:.1f} · 위로 {s:.1f})"
    L += [ln, "    구한 방법: 겉면 위 점(1 mm² 에 하나꼴)에서 면에 수직으로 속을 향해 맞은편 면까지 잰 거리, 두 면이 25° 안으로 나란한 곳만"
              + (". 홈 뒤 턱은 홈 바닥 크기로 곧게 뚫어 끝까지 같은 두께" if c.pod_pane_t > 0 else
                 f". 창 구멍은 화각대로 {c.hfov / 2:g}° 벌어지게 뚫려 앞벽 안쪽 끝이 날처럼 0 까지 얇아지는데 이 셈에서는 뺌")]
    ln = (f"  창 구멍(카메라마다): 앞벽 안쪽 폭 {2 * h_in[0]:.1f} · 위끝 {h_in[1]:.1f} → 바깥쪽 폭 {2 * h_out[0]:.1f} · 위끝 {h_out[1]:.1f} mm(위끝은 광축에서), 아래는 테두리 면까지 트임")
    if c.pod_pane_t > 0:
        ln += (f" / 창 판(변마다 {len(r['pane_vol'])}장): 폭 {2 * d['pane_hw']:.1f} · 위끝 {d['pane_top']:.2f} · 두께 {c.pod_pane_t:g} mm, 한 장 {r['pane_g'][0]:.1f} g, "
               f"덮개 · 테두리 · 카메라와 겹침 {r['pane_hit']:.2f} mm³")
    L.append(ln)
    if r["screws"]:
        w = r["screws"][0]
        L.append(f"  나사: M3×{c.pod_screw_len:g} 둘, x = ±{c.pod_screw_x:g} · 렌즈 끝에서 뒤로 {w['a']:g} mm(낮춘 테두리 윗면에서 가운데로부터 {w['hz'][0]:.1f} · 바닥에서 {w['hz'][1]:.1f}), 광축에 수직으로 위에서 조임 / "
                 f"머리 자리 Ø{c.pod_screw_head_d:g} 깊이 {w['s_top'] - w['s_seat']:.1f}, 밑구멍 Ø{c.pod_screw_pilot_d:g} 깊이 {c.pod_screw_pilot_len:g}, 물리는 길이 {c.pod_screw_grip:g} mm")
    else:
        L.append("  나사: 없음")
    for name, w in r["lift"].items():
        bad = [k for k, (v, _, _) in w.items() if v > LIFT_TOL]
        L.append(f"  들어 올리기({'창 판을 끼운 채' if r['pane_vol'] else '창 판 없음'}) {name}, {r['steps'][1]:g} mm 씩 {r['steps'][-1]:.0f} mm 까지, 겹침 mm³: " + " · ".join(
            f"{k} {v:.2f}" + (f"({first:.0f} mm 부터 걸림, {h:.0f} mm 에서 최대)" if v > LIFT_TOL else "") for k, (v, h, first) in w.items())
            + (f" → 걸림({', '.join(bad)}) — 이쪽으로는 못 뺌" if bad else " → 안 걸림"))
    L.append(f"    (셈 확인: 1 mm 아래로 누르면 테두리와 {r['down']:.0f} mm³ 겹침)")
    return L


def display_report(prm: Params, disp: list[dict]) -> list[dict]:
    d, oh = prm.display, prm.rim.outer_half
    rows = []
    for item in disp:
        k = item["seat"]
        a = math.radians(90 * k)
        R = np.array([[math.cos(a), -math.sin(a), 0], [math.sin(a), math.cos(a), 0], [0, 0, 1]])
        eye = R @ np.array([0.0, -(oh + d.eye_back), d.eye_h])
        sh = R @ np.array([d.shoulder_side, -(oh + d.eye_back), d.eye_h - d.shoulder_drop])
        c, n = item["center"], item["normal"]
        v = eye - c
        dist = float(np.linalg.norm(v))
        ang = math.degrees(math.acos(np.clip(v @ n / dist, -1, 1)))
        reach = float(np.linalg.norm(sh - c))
        bb = item["panel"].bounding_box()
        protrude = max(0.0, max(abs(bb.min.X), abs(bb.max.X), abs(bb.min.Y), abs(bb.max.Y)) - oh)
        rows.append({"seat": k, "dist": dist, "angle": ang, "reach": reach,
                     "reach_ok": reach <= d.reach, "angle_ok": ang <= 45.0,
                     "protrude": protrude, "center_z": float(c[2])})
    return rows


# ---------------------------------------------------------------- 출력
def _f(x, nd=1):
    if x is None or (isinstance(x, float) and (math.isnan(x) or math.isinf(x))):
        return "-" if (x is None or math.isnan(x)) else "∞"
    return f"{x:.{nd}f}"


def format_report(prm: Params, inter, cov_rows, disp_rows, tip_rows, extra: dict) -> str:
    c = prm.camera
    L = []
    L.append("=" * 78)
    L.append(f"점검 결과  — 프리셋 {extra.get('preset', '-')} · 몸통 {prm.rim.style} · 손패 카메라 {c.layout} · 화면 {prm.display.option}"
             f" · 받침대 {prm.base.type} · 나누기 {prm.rim.split} · 위 카메라 아치 {'있음' if prm.overhead.enabled else '없음'}")
    L.append("=" * 78)
    L.append("")
    L.append("[1] 간섭(필수) — 겹친 부피가 %.1f mm³ 이하면 통과" % VOL_TOL)
    L.append(f"  {'묶음 A':<12}{'묶음 B':<12}{'쌍 수':>6}{'최대 겹침 mm³':>16}  결과  최대 쌍")
    for r in inter:
        L.append(f"  {r['a']:<12}{r['b']:<12}{r['pairs']:>6}{r['worst']:>16.2f}  "
                 f"{'통과' if r['ok'] else '실패'}  {r['worst_pair'][0]} × {r['worst_pair'][1]}")
    L.append("")
    proj = "등거리 어안(r=f·θ)" if c.projection == "equidistant" else "핀홀(r=f·tanθ)"
    L.append(f"[2] 카메라 손패 덮음(보고) — 화각 {c.hfov:g}°×{c.vfov:g}°, {c.h_px}×{c.v_px}화소, 투영 {proj}")
    L.append("    중심 = 패 앞면 중심이 영상 안 · 테두리에 안 가림, 온전 = 앞면 위·아래·왼·오른 끝도 영상 안")
    L.append("    시선각 = 패 앞면 법선과 카메라 시선 사이 각(0° 가 정면), 화소 = 패 한 장 앞면 가로 · 세로 화소")
    low = extra.get("gap_rows") is not None          # 껍데기 몸통만(옛 box_rim 보고서는 그때 꼴 그대로)
    pod = "덮개 포함" if extra.get("cover") else "턱 포함"
    if low:
        L.append(f"    아래 가림 = 고른 카메라에서 볼 때 패 앞면 가운데 세로선의 아래쪽이 테두리({pod})에 가려지는 높이, 자리별 최대")
    L.append(f"  {'자리':<6}{'중심':>8}{'온전':>8}{'가림':>6}{'최악 시선각°':>14}{'최소 가로px':>12}{'최소 세로px':>12}" + (f"{'아래 가림 mm':>12}" if low else ""))
    for r in cov_rows:
        L.append(f"  {r['seat']:<6}{str(r['covered']) + '/' + str(r['n']):>8}{str(r['full']) + '/' + str(r['n']):>8}"
                 f"{r['occluded']:>6}{_f(r['worst_view']):>14}{_f(r['min_px_w']):>12}{_f(r['min_px_h']):>12}" + (f"{_f(r['low_hid']):>12}" if low else ""))
    hn = extra.get("hfov_need")
    if hn:
        if hn["hfov"] is None:
            L.append("  14/14 온전에 필요한 가로 화각: 240° 까지 키워도 안 됨")
        else:
            L.append(f"  지금 거리에서 14/14 온전에 필요한 가로 화각(같은 투영 · 같은 화소, 가림 제외): {hn['hfov']:.0f}° "
                     f"→ 그때 최소 가로 {_f(hn['min_px_w'])}px, 최악 시선각 {_f(hn['worst_view'])}°")
    if extra.get("tile_detail"):
        L.append("  자리 0 패별: x(mm) / 카메라 / 시선각° / 가로px")
        for t in extra["tile_detail"]:
            L.append(f"    x={t['x']:7.1f}  {t['cam']:<14} {_f(t['view_deg']):>6}  {_f(t['px_w']):>6}"
                     f"  {'온전' if t['full'] else ('중심만' if t['covered'] else ('가림' if t['occluded'] else '밖'))}")
    if low:
        L.append("")
        L.append("[2-1] 손패 거리별 덮음(자리 0, 보고) — 거리 = 안쪽 벽 ~ 손패 앞면")
        L.append(f"  {'거리 mm':<8}{'중심':>8}{'온전':>8}{'아래 가림 최대 mm':>16}{'최소 가로px':>12}{'최악 시선각°':>14}")
        for r in extra["gap_rows"]:
            L.append(f"  {r['gap']:<8.0f}{str(r['covered']) + '/' + str(r['n']):>8}{str(r['full']) + '/' + str(r['n']):>8}"
                     f"{_f(r['low_hid']):>16}{_f(r['min_px_w']):>12}{_f(r['worst_view']):>14}")
    if extra.get("sight_rows"):
        L.append("")
        L.append(f"[2-2] 앉은 사람 시야(자리 0, 보고) — 테두리({pod})가 가리는 정도. 눈 자리는 짐작, x = 0")
        L.append("  자기 손패: 패 앞면 아래쪽이 가려지는 높이의 최대 mm(그만큼 가려지는 패의 |x|) / 거리 = 안쪽 벽 ~ 손패 앞면")
        L.append(f"  {'자세':<5}{'눈(바깥선 뒤 · 바닥에서)':<20}" + "".join(f"{f'거리 {g:.0f}':>20}" for g in GAPS_EYE))
        for r in extra["sight_rows"]:
            cell = [_f(q["hid"]) + (f"(|x| {min(map(abs, q['x'])):.0f} ~ {max(map(abs, q['x'])):.0f})" if q["x"] else "") for q in r["hand"]]
            eye = f"{r['back']:.0f} · {r['h']:.0f}"
            L.append(f"  {r['pose']:<5}{eye:<22}" + "".join(f"{s:>20}" for s in cell))
        L.append(f"  가려지는 패 수({HID_MIN:g} mm 넘게, 거리 {' · '.join(f'{g:.0f}' for g in GAPS_EYE)} 순): " + " / ".join(
            f"{r['pose']} " + " · ".join(f"{q['n_hid']}/{q['n']}" for q in r["hand"]) for r in extra["sight_rows"]))
        L.append("  자기 화면(유효 화면 41 × 25 점): " + " / ".join(
            f"{r['pose']} {_f(r['scr'])}%" + (f"(화면 위끝에서 {_f(r['scr_down'])} mm 까지, |x| {r['scr_x'][0]:.0f} ~ {r['scr_x'][1]:.0f})" if r["scr_x"] else "")
            for r in extra["sight_rows"]))
    if extra.get("cover"):
        L.append("")
        L += format_cover(prm, extra["cover"])
    L.append("")
    d = prm.display
    w, h = d.outer_wh
    L.append(f"[3] 화면(보고) — {d.option} {d.size_inch:.1f}인치 {d.aspect_w:.0f}:{d.aspect_h:.0f}, 바깥 {w:.0f}×{h:.0f}mm, "
             f"기울기 {d.tilt(prm.shell.face_tilt):.0f}°(수평 기준)"
             + (f", 변 가운데에서 플레이어 오른쪽으로 {d.flush_offset:.0f}mm" if d.option == "side_flush" else ""))
    L.append(f"    눈: 테두리 바깥 선 뒤 {d.eye_back:.0f}mm · 높이 {d.eye_h:.0f}mm / 손 닿음 기준 {d.reach:.0f}mm / 보는 각 45° 이하 권장")
    L.append(f"  {'자리':<6}{'눈~화면 mm':>12}{'보는 각°':>10}{'어깨~화면 mm':>14}{'바깥 돌출 mm':>14}{'중심 높이 mm':>14}")
    for r in disp_rows:
        reach = f"{r['reach']:.0f}" + ("" if r["reach_ok"] else "(멂)")
        L.append(f"  {r['seat']:<6}{r['dist']:>12.0f}{r['angle']:>10.1f}{reach:>14}"
                 f"{r['protrude']:>14.0f}{r['center_z']:>14.0f}")
    L.append("")
    mass = extra.get("mass", prm.base.total_mass)
    cog = extra.get("cog", (0.0, 0.0))
    L.append(f"[4] 넘어짐 여유(보고) — 무게 {mass:.0f}kg(무게중심 x {cog[0]:.0f} · y {cog[1]:.0f} mm), 기대는 힘 {prm.base.lean_force:.0f}N, "
             f"받침 {extra.get('support_note', '')}, 네 변 · 네 모서리 중 가장 나쁜 값")
    for ln in extra.get("mass_lines", []):
        L.append("    " + ln)
    for r in tip_rows:
        L.append(f"  {r['where']:<8} 넘어지는 힘 {_f(r['F_c'], 0)} N → 여유 {_f(r['safety'], 2)} 배")
    L.append("")
    oc = extra.get("overhead")
    if oc:
        o = prm.overhead
        L.append(f"[5] 위 카메라 시야(보고) — 핀홀 {o.hfov:g}°×{o.vfov:g}°, {o.h_px}×{o.v_px}화소, 렌즈 높이 펠트 위 {oc['lens_h']:.0f}mm(추정)")
        L.append(f"  덮을 곳: 펠트 전체 + 테두리 안쪽 윗모서리(±{prm.rim.inner_half(prm.mech):.0f}mm) → "
                 f"{'덮음' if oc['ok'] else '못 덮음'}")
        L.append(f"  펠트 높이에서 영상이 덮는 반폭 X {oc['foot'][0]:.0f} · Y {oc['foot'][1]:.0f} mm, 펠트 가운데 {oc['mm_per_px']:.2f} mm/화소")
        L.append(f"  필요 화각: 정사각 센서면 {oc['need_square_fov']:.1f}°, {o.h_px}:{o.v_px} 비율이면 세로 {oc['need_v_fov_aspect']:.1f}° "
                 f"· 가로 {oc['need_h_fov_aspect']:.1f}° 이상")
        L.append(f"  지금 화각으로 덮으려면 렌즈 높이(펠트 위) {oc['need_lens_h']:.0f}mm 이상")
        L.append(f"  아치(받침 · 관)가 영상에 들어옴: {'예' if oc['arch_in_view'] else '아니오'}"
                 + (f"(모서리 쪽 펠트 밖, 가장 낮은 점 {oc['arch_in_view_min_z']:.0f}mm)" if oc['arch_in_view'] else "")
                 + f" / 펠트를 가림: {'예' if oc['arch_blocks_felt'] else '아니오'}")
        L.append("")
    L += extra.get("harness_lines", [])
    if extra.get("info"):
        L.append("[참고]")
        for s in extra["info"]:
            L.append("  " + s)
        L.append("")
    ok = all(r["ok"] for r in inter)
    L.append("필수 점검(간섭): " + ("모두 통과" if ok else "실패 있음"))
    L += [f"필수 점검(덮개): 실패 — {s}" for s in cover_fails(extra.get("cover"))]
    return "\n".join(L)
