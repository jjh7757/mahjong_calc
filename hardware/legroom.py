"""다리 들어가는 폭 비교(12-21) — 개념도 껍데기의 치마가 바깥선까지 내려와 무릎이 탁자 밑으로 못 들어가는 문제.

  python legroom.py            # 안 여러 개를 만들고 점검해 표(마크다운)로 찍음 → out/legroom.md

허벅지는 바닥 seat_z(450) ~ thigh_z(600) mm 높이를 차지한다고 보고, 그 높이 구간에서 몸통 바깥 반폭의 최댓값을
'무릎이 닿는 곳'으로 잰다(build.knee_stop). 하한 = 기계 상자 옆면(407) + 틈 3 + 껍데기 벽 4 = 414 mm 는
이 기계부로 만든 어떤 탁자도 더 안으로는 못 가는 값이다(완성품 탁자도 기계부 바깥에 자기 몸통이 있다).
"""

from __future__ import annotations

import math
import sys
from pathlib import Path

import build
from params import make_params, old_wiring, wall_cam_1222

HERE = Path(__file__).resolve().parent


def min_face_h(prm, margin: float = 4.0) -> float:
    """화면 + 틀이 화면 면에 겨우 들어가는 face_h(세로)."""
    d = prm.display
    _, H = d.outer_wh
    th = H + 2 * d.flush_trim
    return math.ceil((th + margin) * math.cos(math.radians(prm.shell.face_tilt)) + 0.5)


def min_outer(prm) -> float:
    """화면 면 위끝(C)이 윗띠 깎음(B)보다 바깥이고, 화면 면 아래끝(D)이 기계 상자 모서리를 피하는 가장 작은 바깥 폭(10 mm 단위)."""
    s, r, m = prm.shell, prm.rim, prm.mech
    hB = r.inner_half(m) + s.top_band_w + s.edge_bevel_w
    need_c = hB + s.face_h * math.tan(math.radians(s.face_tilt))
    mech_diag = (max(m.outer_w, m.outer_d) / 2 + r.box_clearance) * math.sqrt(2)
    need_d = (mech_diag * math.sqrt(2) + s.c_max) / 2 + s.wall_t
    return math.ceil(2 * max(need_c, need_d) / 10 + 1e-9) * 10


def tuck(prm, gap: float = 4.0):
    """화면 면 아래끝(D) 바로 밑에서 기계 상자 쪽으로 깎아 넣기: 치마 아래끝 E 를 기계 상자 + 틈 + 벽 + gap 까지."""
    s, r, m = prm.shell, prm.rim, prm.mech
    hE = max(m.outer_w, m.outer_d) / 2 + r.box_clearance + s.wall_t + gap
    s.skirt_in = r.outer_half - hE
    s.skirt_h = 15.0
    s.bottom_step_in = 0.0
    # E · F 모서리: 기계 상자 모서리를 피하는 가장 큰 깎음
    mech_diag = (max(m.outer_w, m.outer_d) / 2 + r.box_clearance) * math.sqrt(2)
    c = math.floor(2 * (hE - s.wall_t) - mech_diag * math.sqrt(2) - 1)
    s.c_skirt = s.c_bottom = float(max(c, 0))


def original(prm):
    """개념도 원안(12-21 오후, Aotomo 치수 · 10.1인치 · 곧은 치마)으로 되돌린다. 12-21 저녁 기본값은 V5.

    비교표는 고를 때(12-21) 조건 그대로 둔다 — 화면은 안마다 베젤 8 · 두께 18 로 어림(실물 8인치 도면은 12-22 에 앎),
    전자 부품은 옛 배선(선반의 Jetson · PoE 스위치), 손패 카메라와 손패 자리도 그때 것(벽 속 2대 · 94 mm)."""
    old_wiring(prm)
    wall_cam_1222(prm)
    s = prm.shell
    prm.display.size_inch = 10.1
    prm.display.module_w = prm.display.module_h = 0.0
    prm.display.thickness = 18.0
    prm.rim.outer_w = 980.0
    s.face_top_drop, s.face_h, s.skirt_h, s.bottom_step_in = 20.0, 185.0, 85.0, 50.0
    s.skirt_in, s.c_skirt, s.c_bottom = 0.0, -1.0, 40.0
    return prm


def base():
    return original(make_params("concept"))


def variants():
    V = []
    p = base(); V.append(("V0", "개념도 원안(화면 10.1인치)", p))

    p = base(); tuck(p)
    V.append(("V1", "치마만 안으로(화면 면 아래끝 575 그대로)", p))

    p = base(); p.shell.face_h = min_face_h(p); tuck(p)
    V.append(("V2", "화면 면을 10.1인치 최소로 줄여 위로 + 치마 안으로", p))

    p = base(); p.shell.face_top_drop = 12.0; p.shell.face_h = min_face_h(p); tuck(p)
    V.append(("V3", "V2 + 화면 면 위끝을 8 mm 올림", p))

    p = base(); p.display.size_inch = 8.0; p.shell.face_top_drop = 12.0
    p.shell.face_h = min_face_h(p); tuck(p)
    V.append(("V4", "화면 8인치 16:10 + 화면 면 최소 + 치마 안으로", p))

    p = base(); p.display.size_inch = 8.0; p.shell.face_top_drop = 12.0
    p.shell.face_h = min_face_h(p); p.rim.outer_w = min_outer(p); tuck(p)
    V.append(("V5", "V4 + 바깥 폭을 가장 작게 — 12-21 기본값으로 채택", p))

    p = base(); p.shell.face_top_drop = 12.0; p.shell.face_h = min_face_h(p)
    p.rim.outer_w = min_outer(p); tuck(p)
    V.append(("V6", "V3 + 바깥 폭을 가장 작게(화면 10.1인치)", p))
    for key, tilt in (("V7", 25.0), ("V8", 30.0)):
        p = base(); p.shell.face_tilt = tilt; p.shell.face_top_drop = 12.0
        p.shell.face_h = min_face_h(p); p.rim.outer_w = min_outer(p); tuck(p)
        V.append((key, f"V6 + 화면 면을 수직에서 {tilt:.0f}° 로 더 눕힘(바깥 폭 다시 최소)", p))
    return V


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    rows = []
    for key, name, prm in variants():
        import shell as shell_mod
        B = build.build_all(prm)
        rep, ok, data = build.run_checks(prm, B, "concept")
        k = build.knee_stop(prm)
        t0 = prm.display.thigh_z; prm.display.thigh_z = t0 + 20; k620 = build.knee_stop(prm); prm.display.thigh_z = t0
        L = shell_mod.levels(prm)
        dr = data["disp_rows"][0]
        rows.append((key, name, prm.rim.outer_w, prm.display.size_inch, L["D"][0], L["E"][0], L["E"][1],
                     k["ext"], k["under"], k["behind"], k["to_hand"], dr["angle"], dr["dist"], dr["center_z"],
                     data["mass"], ok, k620["behind"]))
        print(key, "끝", "간섭 통과" if ok else "간섭 실패", flush=True)
    head = ["안", "내용", "바깥 mm", "화면 인치", "화면 면 아래끝 z", "치마 아래끝 z", "치마 반폭",
            "무릎 닿는 반폭", "바깥선 밑 다리", "하한보다 뒤", "무릎~손패 앞면", "허벅지 620 이면 하한보다 뒤", "화면 보는 각°", "눈~화면", "화면 중심 z",
            "무게 kg", "간섭"]
    out = ["| " + " | ".join(head) + " |", "|" + "---|" * len(head)]
    for r in rows:
        cells = [r[0], r[1], f"{r[2]:.0f}", f"{r[3]:.1f}", f"{r[4]:.0f}", f"{r[5]:.0f}", f"{r[6]:.0f}", f"{r[7]:.0f}",
                 f"{r[8]:.0f}", f"{r[9]:.0f}", f"{r[10]:.0f}", f"{r[16]:.0f}", f"{r[11]:.1f}", f"{r[12]:.0f}",
                 "-" if math.isnan(r[13]) else f"{r[13]:.0f}", f"{r[14]:.0f}", "통과" if r[15] else "실패"]
        out.append("| " + " | ".join(cells) + " |")
    txt = "\n".join(out)
    print(txt)
    (HERE / "out").mkdir(exist_ok=True)
    (HERE / "out" / "legroom.md").write_text(txt + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
