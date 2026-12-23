"""스마트 전탁 뼈대 만들기 · 점검 · 내보내기.

  python build.py                                  # 개념도(concept 프리셋) → out/concept/
  python build.py --preset legacy                  # 12-21 첫 뼈대(상자 위 테두리 · 7인치 모서리 화면 · 가운데 기둥)
  python build.py [--preset concept|legacy]
                  [--camera-layout rim_top_low|two_per_side|center1|rim_top_angled]
                  [--display side_flush|corner_top_tilt|corner_arm|side_face_tilt]
                  [--base box_pedestal|center_column|four_legs] [--rim-split one|four]
                  [--pod-style joined|separate]
                  [--no-arch] [--no-preview] [--no-lines] [--drawings]

결과 폴더: concept 프리셋 그대로면 out/concept/, legacy 는 out/<카메라>__<화면>__<받침대>/,
          concept 에 선택지를 바꾸면 out/concept__<카메라>__<화면>__<받침대>/ (덮개 모양을 바꾸면 끝에 __pod_separate).
종료 코드: 필수 점검에 실패가 있으면 1, 없으면 0. 필수 점검 = 간섭, 그리고 카메라 덮개(joined)가 있으면
          뚜껑이 닫힌 곡면인가 · 창 판을 끼운 채 나사 축 방향으로 안 걸리고 빠지는가.
"""

from __future__ import annotations

import argparse
import copy
import math
import sys
import time
from pathlib import Path

from build123d import Color, Compound, export_step

import base as base_mod
import camera as cam_mod
import checks
import harness
import render
import rim as rim_mod
import table_envelope as te
from params import (BASE_TYPES, CAMERA_LAYOUTS, DISPLAY_OPTIONS, POD_STYLES, PRESETS, RIM_SPLITS, Params, make_params,
                    params_markdown)

HERE = Path(__file__).resolve().parent
CONCEPT_IMG = HERE / "ref" / "concept.webp"

COL = {"mech": "#9aa0a6", "rim": "#c8a46e", "shell": "#e4e8ec", "base": "#5f6b7a", "elec": "#3d7fb8",
       "comp": "#e08a2e", "cam": "#d23c3c", "disp": "#202020", "mount": "#7a7a7a", "hand": "#f4f1e6",
       "wall": "#b5c99a", "arch": "#c2c8ce", "pad": "#aeb6bf",
       "hub": "#1f6fb2", "board": "#2e8b57", "dist": "#d98b1e", "lan": "#2f6fd0", "dc": "#c0392b",
       "cover": "#c3ccd6", "pane": "#9fd0e6"}
PIECE_EN = {"위": "upper", "아래": "lower", "남": "S", "동": "E", "북": "N", "서": "W"}


def build_all(prm: Params) -> dict:
    t0 = time.time()
    rim_pieces = rim_mod.build_rim(prm)
    base_body, base_info = base_mod.build_base(prm)
    ebox, comps, einfo = base_mod.electronics_box(prm)
    cams = cam_mod.camera_bodies(prm)
    covers, panes = cam_mod.camera_covers(prm)      # 카메라 덮개(joined): 뚜껑 · 투명 창
    disp = rim_mod.displays(prm)
    hands = [(f"손패{k}_{i}", s) for k in range(4) for i, s in enumerate(te.hand_tiles(prm, k))]
    walls = [(f"패산{k}_{i}", s) for k in range(4) for i, s in enumerate(te.wall_stacks(prm, k))]
    B = {"rim": rim_pieces, "base": base_body, "base_info": base_info, "ebox": ebox, "comps": comps,
         "einfo": einfo, "cams": cams, "covers": covers, "panes": panes, "disp": disp, "hands": hands, "walls": walls,
         "mech": te.mech_box(prm), "keepouts": te.keepouts(prm), "arch": [], "pads": []}
    if prm.overhead.enabled:
        import arch as arch_mod
        B["arch"] = arch_mod.build_arch(prm)
        B["arch_geo"] = arch_mod.geometry(prm)
    if prm.rim.style == "shell":
        import shell as shell_mod
        B["pads"] = shell_mod.corner_pads(prm, prm.overhead.corner if prm.overhead.enabled else None)
    B["harness"] = harness.build(prm)          # 틀 안 허브 · 화면 보드 · 분배판 · 선(two_wire 껍데기만)
    B["t_build"] = time.time() - t0
    return B


def mass_and_cog(prm: Params, B: dict) -> tuple[float, tuple[float, float], list[str]]:
    """shell 이면 부피 × 밀도로 질량 · 무게중심(xy)을 더한다. box_rim(legacy)은 total_mass 를 가운데에 둔다."""
    if prm.rim.style != "shell":
        return prm.base.total_mass, (0.0, 0.0), [f"질량은 base.total_mass {prm.base.total_mass:.0f}kg(추정)을 가운데에 둠"]
    rows = []   # (이름, kg, x, y)

    def add(name, shapes, dens):
        for s in shapes:
            v = s.volume
            c = s.center()
            rows.append((name, v * dens / 1e6, c.X, c.Y))

    add("껍데기", [s for _, s in B["rim"]], prm.shell.density)
    if B.get("covers"):
        add("카메라 덮개", [s for _, s in B["covers"]], prm.shell.density)
        add("카메라 덮개", [s for _, s in B["panes"]], checks.PANE_DENSITY)
    parts = B["base_info"].get("parts") or [("받침대", B["base"])]
    add("받침대(강)", [s for _, s in parts], prm.base.steel_density)
    if B["arch"]:
        add("아치(알루미늄)", [s for n, s in B["arch"] if "관" in n or "받침" in n], prm.overhead.density)
    rows.append(("기계부(Aotomo)", prm.base.mech_mass, 0.0, 0.0))
    rows.append(("전자 부품 · 화면 · 카메라", prm.base.elec_mass, 0.0, 0.0))
    M = sum(r[1] for r in rows)
    cx = sum(r[1] * r[2] for r in rows) / M
    cy = sum(r[1] * r[3] for r in rows) / M
    agg: dict[str, float] = {}
    for r in rows:
        agg[r[0]] = agg.get(r[0], 0.0) + r[1]
    lines = ["질량(부피 × 밀도, 추정): " + ", ".join(f"{k} {v:.1f}kg" for k, v in agg.items()) + f" → 합 {M:.0f}kg"]
    return M, (cx, cy), lines


def knee_stop(prm: Params) -> dict:
    """앉은 허벅지(높이 seat_z ~ thigh_z)가 탁자 몸통에 처음 닿는 반폭(탁자 중심에서).
    허벅지 높이 구간 안에서 몸통 바깥 반폭의 최댓값 — 그보다 안으로는 무릎이 못 들어간다.
    floor = 이 기계부로 만들 수 있는 가장 안쪽(기계 상자 옆면 + 틈 + 껍데기 벽)."""
    d, m = prm.display, prm.mech
    mech_half = max(m.outer_w, m.outer_d) / 2
    zs = [d.seat_z + (d.thigh_z - d.seat_z) * k / 30 for k in range(31)]
    if prm.rim.style == "shell":
        import shell as shell_mod
        L = shell_mod.levels(prm)
        zF, zA = L["F"][0], L["A"][0]
        ext = max((shell_mod._interp(L, min(z, zA))[0] if z >= zF else 0.0) for z in zs)
        floor = mech_half + prm.rim.box_clearance + prm.shell.wall_t
    else:
        ext = max((mech_half if z < m.felt_z - prm.rim.skirt_depth else prm.rim.outer_half) for z in zs)
        floor = mech_half
    wall = prm.rim.inner_half(m)
    hand_front = prm.tiles.hand_row_center_dist + prm.tiles.t / 2
    return {"ext": ext, "under": prm.rim.outer_half - ext, "floor": floor, "behind": ext - floor,
            "to_wall": ext - wall, "to_hand": ext - hand_front}


def thigh_room(prm: Params) -> str:
    """앉은 허벅지 높이에서 탁자 몸통 바깥 반폭 — 다리가 탁자 밑으로 들어가는 폭."""
    k = knee_stop(prm)
    d = prm.display
    return (f"허벅지(바닥 {d.seat_z:.0f} ~ {d.thigh_z:.0f}mm)가 닿는 몸통 반폭 {k['ext']:.0f}mm → 탁자 바깥선 밑으로 다리가 들어가는 폭 "
            f"{k['under']:.0f}mm, 기계부에 바로 붙인 몸통(하한 {k['floor']:.0f}mm)보다 {k['behind']:.0f}mm 뒤에 앉음, "
            f"무릎 ~ 안쪽 벽 {k['to_wall']:.0f}mm · 무릎 ~ 손패 앞면 {k['to_hand']:.0f}mm")


def run_checks(prm: Params, B: dict, preset: str) -> tuple[str, bool, dict]:
    groups = {
        "테두리": B["rim"],
        "금지구역": B["keepouts"],
        "받침대": [("받침대", B["base"])],
        "전자상자": [("전자 상자/선반", B["ebox"])],
        "전자부품": B["comps"],
        "카메라": B["cams"],
        "화면": [(f"자리{d['seat']} 화면", d["panel"]) for d in B["disp"]],
        "화면받침": [(f"자리{d['seat']} 받침/틀", d["mount"]) for d in B["disp"]],
        "아치": B["arch"],
        "장식판": B["pads"],
    }
    pairs = [("테두리", "금지구역"), ("테두리", "테두리"), ("받침대", "금지구역"), ("받침대", "테두리"),
             ("전자상자", "받침대"), ("전자상자", "금지구역"), ("전자부품", "전자상자"), ("전자부품", "받침대"),
             ("전자부품", "전자부품"),
             ("카메라", "금지구역"), ("카메라", "테두리"), ("화면", "금지구역"), ("화면", "테두리"),
             ("화면받침", "금지구역"), ("화면받침", "테두리"), ("화면", "화면받침"), ("화면", "카메라")]
    if B["arch"]:
        pairs += [("아치", "금지구역"), ("아치", "테두리"), ("아치", "화면"), ("아치", "아치")]
    if B["pads"]:
        pairs += [("장식판", "금지구역"), ("장식판", "테두리"), ("장식판", "아치")]
    H = B["harness"]
    if B.get("covers"):                         # 카메라 덮개(뚜껑)와 투명 창 판. 창은 부딪히는지만 보고 가림(Blocker)에는 안 넣음
        groups["덮개"] = B["covers"]
        pairs += [("덮개", b) for b in ("테두리", "카메라", "화면", "화면받침", "금지구역", "덮개")]
        if B["panes"]:
            groups["창"] = B["panes"]
            pairs += [("창", b) for b in ("덮개", "카메라", "테두리", "금지구역")]
    if H:
        # 꽂을자리 = 플러그를 꽂고 선이 굽을 빈자리. 짧은선은 네 변이 같은 모양이라 변 0 만
        groups.update({"틀속부품": H["parts"], "꽂을자리": H["zones"], "이음선": H["trunk"], "짧은선": H["short"]})
        for a in ("틀속부품", "꽂을자리"):
            pairs += [(a, b) for b in ("금지구역", "테두리", "화면", "화면받침", "카메라", "틀속부품")]
        pairs += [("이음선", b) for b in ("금지구역", "테두리", "받침대", "화면", "카메라", "틀속부품", "전자부품", "이음선")]
        pairs += [("짧은선", b) for b in ("금지구역", "테두리", "화면", "카메라", "틀속부품")]
        if B["arch"]:
            pairs += [("이음선", "아치")]
        if B.get("covers"):
            pairs += [("덮개", "틀속부품"), ("덮개", "짧은선")]
    inter = checks.interference(groups, pairs)
    blk = cam_mod.Blocker([s for _, s in B["rim"] + B.get("covers", [])])      # 가리는 것 = 테두리 + 덮개(투명 창은 안 가림)
    cov = cam_mod.coverage(prm, blk)
    cov_rows = checks.coverage_summary(cov, prm.tiles.hand_count)
    hfov_need = cam_mod.hfov_needed(prm)
    disp_rows = checks.display_report(prm, B["disp"])
    gap_rows = checks.gap_report(prm, blk) if prm.rim.style == "shell" else None
    sight_rows = None
    if prm.display.option == "side_flush":
        import shell as shell_mod
        sight_rows = checks.sight_report(prm, blk, shell_mod.flush_display_seat0(prm)["glass"])
    mass, cog, mass_lines = mass_and_cog(prm, B)
    cut = prm.shell.c_max if prm.rim.style == "shell" else 0.0
    tip_rows = base_mod.tip_safety(prm, B["base_info"]["support"], mass, cog, cut)
    oc = None
    if prm.overhead.enabled:
        import arch as arch_mod
        oc = arch_mod.overhead_check(prm)

    m, r = prm.mech, prm.rim
    ei = B["einfo"]
    top = m.felt_z + r.h_above_felt
    info = [
        f"펠트 높이 {m.felt_z:.0f} mm, 테두리 윗면 높이 {top:.0f} mm "
        f"(보통 완성품 탁 {prm.table.height:.0f} mm, 차이 {top - prm.table.height:+.0f} mm), 기계 상자 밑면 {te.box_bottom_z(prm):.0f} mm = 받침대 높이",
        f"바깥 {r.outer_w:.0f} mm, 테두리 폭(펠트 위) {r.outer_half - r.inner_half(m):.0f} mm, 안쪽 벽 ~ 손패 앞면 "
        f"{r.inner_half(m) - prm.tiles.hand_row_center_dist - prm.tiles.t / 2:.1f} mm, 손패 줄 길이 {prm.tiles.hand_len:.0f} mm",
        f"전자 상자/선반({ei['mode']}) {ei['outer'][0]:.0f}×{ei['outer'][1]:.0f}×{ei['outer'][2]:.0f} mm, "
        f"밑면 높이 {ei['z0']:.0f} mm, 부품: " + ", ".join(n for n, _ in B["comps"]),
        "몸통 조각 부피: " + ", ".join(f"{n} {s.volume / 1e6:.2f} L" for n, s in B["rim"]),
        thigh_room(prm),
        f"만들기 {B['t_build']:.1f} 초",
    ]
    if prm.rim.style == "shell":
        import shell as shell_mod
        L = shell_mod.levels(prm)
        info.insert(2, "껍데기 단계(z, 반폭, 모서리 깎음): " + ", ".join(
            f"{k} ({v[0]:.0f}, {v[1]:.0f}, {v[2]:.0f})" for k, v in L.items()))
    detail = cov[0]
    cover = checks.cover_report(prm, B)
    rep = checks.format_report(prm, inter, cov_rows, disp_rows, tip_rows,
                               {"tile_detail": detail, "support_note": B["base_info"]["support_note"], "info": info,
                                "preset": preset, "hfov_need": hfov_need, "gap_rows": gap_rows, "sight_rows": sight_rows, "cover": cover, "mass": mass, "cog": cog,
                                "mass_lines": mass_lines, "overhead": oc, "harness_lines": harness.format_section(prm, B)})
    ok = all(r["ok"] for r in inter) and not checks.cover_fails(cover)
    return rep, ok, {"cov": cov, "inter": inter, "cov_rows": cov_rows, "disp_rows": disp_rows,
                     "tip_rows": tip_rows, "overhead": oc, "hfov_need": hfov_need, "mass": mass}


def _labeled(shape, label, color):
    s = copy.copy(shape)
    s.label = label
    s.color = Color(color)
    return s


def _piece_file(name: str) -> str:
    if name.startswith("껍데기"):
        parts = name.split("_")[1:]
        return "shell_" + "_".join(PIECE_EN.get(p, p) for p in parts) + ".step"
    tail = name.split("_")[-1]
    return f"rim_{PIECE_EN.get(tail, 'one')}.step"


def export_all(prm: Params, B: dict, out: Path) -> list[Path]:
    made = []
    rim_col = COL["shell"] if prm.rim.style == "shell" else COL["rim"]
    children = [_labeled(B["mech"], "기계상자(자리채움)", COL["mech"])]
    children += [_labeled(s, n, rim_col) for n, s in B["rim"]]
    children += [_labeled(s, n, COL["pad"]) for n, s in B["pads"]]
    parts = B["base_info"].get("parts")
    if parts:
        children += [_labeled(s, n, COL["base"]) for n, s in parts]
    else:
        children.append(_labeled(B["base"], "받침대", COL["base"]))
    children.append(_labeled(B["ebox"], "전자상자_선반", COL["elec"]))
    children += [_labeled(s, n, COL["comp"]) for n, s in B["comps"]]
    children += [_labeled(s, n, COL["cam"]) for n, s in B["cams"]]
    children += [_labeled(s, n.replace(" ", "_"), COL["cover"]) for n, s in B.get("covers", [])]
    children += [_labeled(s, n.replace(" ", "_"), COL["pane"]) for n, s in B.get("panes", [])]
    children += [_labeled(s, n, COL["arch"]) for n, s in B["arch"]]
    H = B["harness"]
    if H:
        kinds = {"랜 허브": "hub", "화면 보드": "board", "분배판": "dist"}
        children += [_labeled(s, n.replace(" ", "_"), COL[kinds[n.split(" ", 1)[1]]]) for n, s in H["parts"]]
        children += [_labeled(s, n.replace(" ", "_"), COL["lan" if "랜" in n else "dc"]) for n, s in H["trunk"]]
        children += [_labeled(te.seat_rotate(s, k), f"변{k}" + n[2:].replace(" ", "_"), COL["lan" if "랜선" in n else "dc"])
                     for k in range(4) for n, s in H["short"]]
    for d in B["disp"]:
        children.append(_labeled(d["panel"], f"자리{d['seat']}_화면", COL["disp"]))
        children.append(_labeled(d["mount"], f"자리{d['seat']}_화면틀" if prm.display.option == "side_flush"
                                 else f"자리{d['seat']}_화면받침", COL["mount"]))
    children += [_labeled(s, n, COL["hand"]) for n, s in B["hands"]]
    children += [_labeled(s, n, COL["wall"]) for n, s in B["walls"]]
    asm = Compound(children=children, label="스마트전탁_뼈대")
    p = out / "assembly.step"
    export_step(asm, str(p)); made.append(p)
    for n, s in B["rim"]:
        p = out / _piece_file(n)
        export_step(s, str(p)); made.append(p)
    name = "pedestal.step" if prm.base.type == "box_pedestal" else "base.step"
    p = out / name; export_step(B["base"], str(p)); made.append(p)
    name = "electronics_shelf.step" if prm.base.type == "box_pedestal" else "electronics_box.step"
    p = out / name; export_step(B["ebox"], str(p)); made.append(p)
    if prm.display.option == "side_flush":
        p = out / "display_bezel_seat0.step"
        export_step(Compound(children=[_labeled(B["disp"][0]["mount"], "화면틀", COL["mount"]),
                                       _labeled(B["disp"][0]["panel"], "화면모듈", COL["disp"])]), str(p))
    else:
        p = out / "display_mount_seat0.step"; export_step(B["disp"][0]["mount"], str(p))
    made.append(p)
    if B.get("covers"):
        p = out / "camera_cover_seat0.step"
        export_step(Compound(children=[_labeled(B["covers"][0][1], "덮개", COL["cover"])]
                             + [_labeled(s, n.split(" ", 1)[1], COL["pane"]) for n, s in B["panes"] if n.startswith("자리0 ")],
                             label="카메라덮개"), str(p))
        made.append(p)
    if B["arch"]:
        p = out / "arch.step"
        export_step(Compound(children=[_labeled(s, n, COL["arch"]) for n, s in B["arch"]], label="위카메라아치"), str(p))
        made.append(p)
    return made


def previews(prm: Params, B: dict, cov: dict, out: Path, title: str, lines: bool) -> list[Path]:
    made = []
    try:
        import render_pv
        made += render_pv.render_all(prm, B, out, title)
        if CONCEPT_IMG.exists() and prm.rim.style == "shell":
            made.append(render_pv.compare_concept(CONCEPT_IMG, out / "render_iso.png", out / "compare_concept.png"))
    except Exception as ex:   # pyvista 가 안 되면 matplotlib 그림으로
        print(f"[경고] pyvista 그리기 실패 → matplotlib 로 대신: {type(ex).__name__}: {ex}")
        items = [("기계상자", B["mech"], COL["mech"])]
        items += [(n, s, COL["rim"]) for n, s in B["rim"]]
        items += [("받침대", B["base"], COL["base"]), ("전자상자", B["ebox"], COL["elec"])]
        items += [("카메라", s, COL["cam"]) for _, s in B["cams"]] + [("카메라 덮개", s, COL["cover"]) for _, s in B.get("covers", [])]
        items += [("아치", s, COL["arch"]) for _, s in B["arch"]]
        for d in B["disp"]:
            items += [("화면", d["panel"], COL["disp"]), ("화면받침", d["mount"], COL["mount"])]
        items += [("손패", s, COL["hand"]) for _, s in B["hands"]]
        made.append(render.shaded_iso(items, out / "preview_shaded_iso.png", title))
    if lines:
        line_shapes = [s for _, s in B["rim"]] + [B["base"], B["ebox"]] + [s for _, s in B["cams"] + B.get("covers", [])]
        line_shapes += [d["panel"] for d in B["disp"]] + [d["mount"] for d in B["disp"]] + [s for _, s in B["arch"]]
        made += render.hlr_views(line_shapes, out, "view")
    made.append(render.coverage_plot(prm, cov[0], out / "coverage_seat0.png"))
    x_sec = float(cam_mod.camera_poses_seat0(prm)[0].lens[0])
    rim_col = "#c9ced4" if prm.rim.style == "shell" else COL["rim"]
    sec_items = [(n, s, rim_col) for n, s in B["rim"]] + [("기계상자", B["mech"], COL["mech"])]
    sec_items += [("카메라", s, COL["cam"]) for _, s in B["cams"]] + [("손패", s, "#c9c2a5") for _, s in B["hands"]]
    sec_items += [("덮개", s, "#7a5fb0") for _, s in B.get("covers", [])] + [("창", s, "#35b6e6") for _, s in B.get("panes", [])]      # 껍데기와 뚜렷이 다른 색, 범례는 첫 낱말만 씀
    sec_items += [("패산", s, COL["wall"]) for _, s in B["walls"]]
    sec_items += [("화면", d["panel"], COL["disp"]) for d in B["disp"]]
    lo = te.box_bottom_z(prm) - 30 if prm.rim.style == "shell" else prm.mech.felt_z - prm.rim.skirt_depth - 40
    made.append(render.section_seat0(sec_items, x_sec, out / "section_seat0.png",
                                     f"자리 0 단면(x = {x_sec:.0f} mm, ±12 mm 두께를 옆에서 봄)",
                                     xlim=(-prm.rim.outer_half - 20, -prm.mech.wall_center_dist + 30),
                                     ylim=(lo, prm.mech.felt_z + prm.rim.h_above_felt + 60)))
    return made


def main(argv=None) -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description="스마트 전탁 몸통(껍데기 · 테두리) · 받침대 · 아치 뼈대 만들기")
    ap.add_argument("--preset", choices=PRESETS, default="concept")
    ap.add_argument("--camera-layout", choices=CAMERA_LAYOUTS)
    ap.add_argument("--pod-style", choices=POD_STYLES, help="테두리 위 카메라 덮개: joined = 두 대를 한 번에 감싸는 뚜껑(기본), separate = 카메라마다 턱")
    ap.add_argument("--display", choices=DISPLAY_OPTIONS)
    ap.add_argument("--base", choices=BASE_TYPES)
    ap.add_argument("--rim-split", choices=RIM_SPLITS)
    ap.add_argument("--no-arch", action="store_true", help="위 카메라 아치 빼기")
    ap.add_argument("--no-preview", action="store_true", help="그림 만들기 건너뜀(빠름)")
    ap.add_argument("--no-lines", action="store_true", help="숨은선 선 그림(SVG) 건너뜀")
    ap.add_argument("--drawings", action="store_true",
                    help="1차 레이아웃 도면(A3 5장 PDF · PNG · DXF)을 <결과 폴더>/drawings/ 에 만듦(concept 프리셋 기준)")
    ap.add_argument("--out", default=str(HERE / "out"))
    a = ap.parse_args(argv)

    prm = make_params(a.preset)
    changed = False
    if a.camera_layout:
        changed |= a.camera_layout != prm.camera.layout
        prm.camera.layout = a.camera_layout
    if a.pod_style:
        prm.camera.pod_style = a.pod_style
    if a.display:
        changed |= a.display != prm.display.option
        prm.display.option = a.display
    if a.base:
        changed |= a.base != prm.base.type
        prm.base.type = a.base
    if a.rim_split:
        prm.rim.split = a.rim_split
    if a.no_arch:
        changed |= prm.overhead.enabled
        prm.overhead.enabled = False
    prm.validate()

    combo = f"{prm.camera.layout}__{prm.display.option}__{prm.base.type}"
    pod = f"__pod_{prm.camera.pod_style}" if prm.camera.layout == "rim_top_low" and prm.camera.pod_style != POD_STYLES[0] else ""
    if a.preset == "concept":
        sub = "concept" if not (changed or pod) else f"concept__{combo}" + ("" if prm.overhead.enabled else "__no_arch") + pod
    else:
        sub = combo
    out = Path(a.out) / sub
    out.mkdir(parents=True, exist_ok=True)
    (out / "params.md").write_bytes((params_markdown(prm) + "\n").encode("utf-8"))

    B = build_all(prm)
    rep, ok, res = run_checks(prm, B, a.preset)
    print(rep)
    (out / "report.txt").write_bytes((rep + "\n").encode("utf-8"))

    files = export_all(prm, B, out)
    if not a.no_preview:
        title = f"스마트 전탁 뼈대 [{a.preset}] {prm.camera.layout} · {prm.display.option} · {prm.base.type}"
        files += previews(prm, B, res["cov"], out, title, not a.no_lines)
    if a.drawings:
        import drawings
        files += drawings.make_drawings(prm, B, out, rep)
    print("\n내보낸 파일:")
    for f in files + [out / "report.txt", out / "params.md"]:
        print(f"  {f}")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
