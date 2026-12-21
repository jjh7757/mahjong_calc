"""점검: (1) 간섭(필수) (2) 카메라 손패 덮음(보고) (3) 화면 거리 · 각도(보고) (4) 넘어짐 여유(보고)
(5) 위 카메라 시야(보고, 아치가 있을 때).

필수 점검은 간섭뿐이다. 겹친 부피가 VOL_TOL(mm³) 을 넘으면 실패 → build.py 가 0 아닌 종료 코드를 낸다.
"""

from __future__ import annotations

import math

import numpy as np

from params import Params

VOL_TOL = 1.0   # mm³


def _bbox_overlap(a, b, tol=1e-6) -> bool:
    A, B = a.bounding_box(), b.bounding_box()
    return (A.min.X < B.max.X - tol and B.min.X < A.max.X - tol and A.min.Y < B.max.Y - tol
            and B.min.Y < A.max.Y - tol and A.min.Z < B.max.Z - tol and B.min.Z < A.max.Z - tol)


def overlap_volume(a, b) -> float:
    if not _bbox_overlap(a, b):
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
                v = overlap_volume(sa, sb)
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
            "n": hand_count,
            "worst_view": max((r["view_deg"] for r in cv), default=float("nan")),
            "min_px_w": min((r["px_w"] for r in cv), default=float("nan")),
            "min_px_h": min((r["px_h"] for r in cv), default=float("nan")),
        })
    return rows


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
    L.append(f"[2] 카메라 손패 덮음(보고) — 화각 {c.hfov:.0f}°×{c.vfov:.0f}°, {c.h_px}×{c.v_px}화소, 투영 {proj}")
    L.append("    중심 = 패 앞면 중심이 영상 안 · 테두리에 안 가림, 온전 = 앞면 위·아래·왼·오른 끝도 영상 안")
    L.append("    시선각 = 패 앞면 법선과 카메라 시선 사이 각(0° 가 정면), 화소 = 패 한 장 앞면 가로 · 세로 화소")
    L.append(f"  {'자리':<6}{'중심':>8}{'온전':>8}{'가림':>6}{'최악 시선각°':>14}{'최소 가로px':>12}{'최소 세로px':>12}")
    for r in cov_rows:
        L.append(f"  {r['seat']:<6}{str(r['covered']) + '/' + str(r['n']):>8}{str(r['full']) + '/' + str(r['n']):>8}"
                 f"{r['occluded']:>6}{_f(r['worst_view']):>14}{_f(r['min_px_w']):>12}{_f(r['min_px_h']):>12}")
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
        L.append(f"[5] 위 카메라 시야(보고) — 핀홀 {o.hfov:.0f}°×{o.vfov:.0f}°, {o.h_px}×{o.v_px}화소, 렌즈 높이 펠트 위 {oc['lens_h']:.0f}mm(추정)")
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
    if extra.get("info"):
        L.append("[참고]")
        for s in extra["info"]:
            L.append("  " + s)
        L.append("")
    ok = all(r["ok"] for r in inter)
    L.append("필수 점검(간섭): " + ("모두 통과" if ok else "실패 있음"))
    return "\n".join(L)
