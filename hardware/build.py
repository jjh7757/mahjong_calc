"""스마트 전탁 뼈대 만들기 · 점검 · 내보내기.

  python build.py [--camera-layout center1|two_per_side|rim_top_angled]
                  [--display corner_top_tilt|corner_arm|side_face_tilt]
                  [--base center_column|four_legs] [--rim-split one|four] [--no-preview]

결과는 out/<카메라>__<화면>__<받침대>/ 에 쌓인다:
  assembly.step, rim_*.step, base.step, electronics_box.step, report.txt, params.md, 미리보기 그림(svg · png)
종료 코드: 간섭(필수 점검) 실패가 있으면 1, 없으면 0.
"""

from __future__ import annotations

import argparse
import copy
import sys
import time
from pathlib import Path

from build123d import Color, Compound, export_step

import base as base_mod
import camera as cam_mod
import checks
import render
import rim as rim_mod
import table_envelope as te
from params import (BASE_TYPES, CAMERA_LAYOUTS, DISPLAY_OPTIONS, RIM_SPLITS, Params, params_markdown)

HERE = Path(__file__).resolve().parent

COL = {"mech": "#9aa0a6", "rim": "#c8a46e", "base": "#5f6b7a", "elec": "#3d7fb8", "comp": "#e08a2e",
       "cam": "#d23c3c", "disp": "#202020", "mount": "#7a7a7a", "hand": "#f4f1e6", "wall": "#b5c99a"}


def build_all(prm: Params) -> dict:
    t0 = time.time()
    rim_pieces = rim_mod.build_rim(prm)
    base_body, base_info = base_mod.build_base(prm)
    ebox, comps, einfo = base_mod.electronics_box(prm)
    cams = cam_mod.camera_bodies(prm)
    disp = rim_mod.displays(prm)
    hands = [(f"손패{k}_{i}", s) for k in range(4) for i, s in enumerate(te.hand_tiles(prm, k))]
    walls = [(f"패산{k}_{i}", s) for k in range(4) for i, s in enumerate(te.wall_stacks(prm, k))]
    return {"rim": rim_pieces, "base": base_body, "base_info": base_info, "ebox": ebox, "comps": comps,
            "einfo": einfo, "cams": cams, "disp": disp, "hands": hands, "walls": walls,
            "mech": te.mech_box(prm), "keepouts": te.keepouts(prm), "t_build": time.time() - t0}


def run_checks(prm: Params, B: dict) -> tuple[str, bool, dict]:
    groups = {
        "테두리": B["rim"],
        "금지구역": B["keepouts"],
        "받침대": [("받침대", B["base"])],
        "전자상자": [("전자 상자", B["ebox"])],
        "전자부품": B["comps"],
        "카메라": B["cams"],
        "화면": [(f"자리{d['seat']} 화면", d["panel"]) for d in B["disp"]],
        "화면받침": [(f"자리{d['seat']} 받침", d["mount"]) for d in B["disp"]],
    }
    pairs = [("테두리", "금지구역"), ("테두리", "테두리"), ("받침대", "금지구역"), ("받침대", "테두리"),
             ("전자상자", "받침대"), ("전자상자", "금지구역"), ("전자부품", "전자상자"), ("전자부품", "받침대"),
             ("카메라", "금지구역"), ("카메라", "테두리"), ("화면", "금지구역"), ("화면", "테두리"),
             ("화면받침", "금지구역"), ("화면받침", "테두리"), ("화면", "화면받침"), ("화면", "카메라")]
    inter = checks.interference(groups, pairs)
    cov = cam_mod.coverage(prm, [s for _, s in B["rim"]])
    cov_rows = checks.coverage_summary(cov, prm.tiles.hand_count)
    disp_rows = checks.display_report(prm, B["disp"])
    tip_rows = base_mod.tip_safety(prm, B["base_info"]["support"])

    m, r = prm.mech, prm.rim
    ei = B["einfo"]
    info = [
        f"펠트 높이 {m.felt_z:.0f} mm, 테두리 윗면 높이 {m.felt_z + r.h_above_felt:.0f} mm "
        f"(원래 {prm.table.model} {prm.table.height:.0f} mm), 기계 상자 밑면 {te.box_bottom_z(prm):.0f} mm = 받침대 높이",
        f"테두리 폭(펠트 위) {r.outer_half - r.inner_half(m):.0f} mm, 안쪽 벽 ~ 손패 앞면 "
        f"{r.inner_half(m) - prm.tiles.hand_row_center_dist - prm.tiles.t / 2:.1f} mm, 손패 줄 길이 {prm.tiles.hand_len:.0f} mm",
        f"전자 상자({ei['mode']}) 바깥 {ei['outer'][0]:.0f}×{ei['outer'][1]:.0f}×{ei['outer'][2]:.0f} mm, "
        f"밑면 높이 {ei['z0']:.0f} mm, 부품: " + ", ".join(n for n, _ in B["comps"]),
        f"테두리 조각 부피(꽉 찬 덩어리 기준): " + ", ".join(f"{n} {s.volume / 1e6:.2f} L" for n, s in B["rim"]),
        f"만들기 {B['t_build']:.1f} 초",
    ]
    detail = cov[0]
    rep = checks.format_report(prm, inter, cov_rows, disp_rows, tip_rows,
                               {"tile_detail": detail, "support_note": B["base_info"]["support_note"], "info": info})
    ok = all(r["ok"] for r in inter)
    return rep, ok, {"cov": cov, "inter": inter, "cov_rows": cov_rows}


def _labeled(shape, label, color):
    s = copy.copy(shape)
    s.label = label
    s.color = Color(color)
    return s


def export_all(prm: Params, B: dict, out: Path) -> list[Path]:
    made = []
    children = [_labeled(B["mech"], "기계상자(자리채움)", COL["mech"])]
    children += [_labeled(s, n, COL["rim"]) for n, s in B["rim"]]
    children.append(_labeled(B["base"], "받침대", COL["base"]))
    children.append(_labeled(B["ebox"], "전자상자", COL["elec"]))
    children += [_labeled(s, n, COL["comp"]) for n, s in B["comps"]]
    children += [_labeled(s, n, COL["cam"]) for n, s in B["cams"]]
    for d in B["disp"]:
        children.append(_labeled(d["panel"], f"자리{d['seat']}_화면", COL["disp"]))
        children.append(_labeled(d["mount"], f"자리{d['seat']}_화면받침", COL["mount"]))
    children += [_labeled(s, n, COL["hand"]) for n, s in B["hands"]]
    children += [_labeled(s, n, COL["wall"]) for n, s in B["walls"]]
    asm = Compound(children=children, label="스마트전탁_뼈대")
    p = out / "assembly.step"
    export_step(asm, str(p)); made.append(p)
    for i, (n, s) in enumerate(B["rim"]):
        p = out / f"rim_{['S', 'E', 'N', 'W'][i] if len(B['rim']) == 4 else 'one'}.step"
        export_step(s, str(p)); made.append(p)
    p = out / "base.step"; export_step(B["base"], str(p)); made.append(p)
    p = out / "electronics_box.step"; export_step(B["ebox"], str(p)); made.append(p)
    p = out / "display_mount_seat0.step"; export_step(B["disp"][0]["mount"], str(p)); made.append(p)
    return made


def previews(prm: Params, B: dict, cov: dict, out: Path) -> list[Path]:
    made = []
    items = [("기계상자", B["mech"], COL["mech"])]
    items += [(n, s, COL["rim"]) for n, s in B["rim"]]
    items += [("받침대", B["base"], COL["base"]), ("전자상자", B["ebox"], COL["elec"])]
    items += [("카메라", s, COL["cam"]) for _, s in B["cams"]]
    for d in B["disp"]:
        items += [("화면", d["panel"], COL["disp"]), ("화면받침", d["mount"], COL["mount"])]
    items += [("손패", s, COL["hand"]) for _, s in B["hands"]]
    items += [("패산", s, COL["wall"]) for _, s in B["walls"]]
    made.append(render.shaded_iso(items, out / "preview_shaded_iso.png",
                                  f"스마트 전탁 뼈대 — {prm.camera.layout} · {prm.display.option} · {prm.base.type}"))
    # 선 그림은 기계 상자 · 테두리 · 받침대 · 전자 상자 · 카메라 · 화면 · 손패(패산은 빼서 가볍게)
    line_shapes = [B["mech"]] + [s for _, s in B["rim"]] + [B["base"], B["ebox"]] + [s for _, s in B["cams"]]
    line_shapes += [d["panel"] for d in B["disp"]] + [d["mount"] for d in B["disp"]] + [s for _, s in B["hands"]]
    made += render.hlr_views(line_shapes, out, "view")
    made.append(render.coverage_plot(prm, cov[0], out / "coverage_seat0.png"))
    x_sec = float(cam_mod.camera_poses_seat0(prm)[0].lens[0])
    sec_items = [(n, s, COL["rim"]) for n, s in B["rim"]] + [("기계상자", B["mech"], COL["mech"])]
    sec_items += [("카메라", s, COL["cam"]) for _, s in B["cams"]] + [("손패", s, "#c9c2a5") for _, s in B["hands"]]
    sec_items += [("패산", s, COL["wall"]) for _, s in B["walls"]]
    made.append(render.section_seat0(sec_items, x_sec, out / "section_seat0.png",
                                     f"자리 0 단면(x = {x_sec:.0f} mm, ±12 mm 두께를 옆에서 봄)",
                                     xlim=(-prm.rim.outer_half - 20, -prm.mech.wall_center_dist + 30),
                                     ylim=(prm.mech.felt_z - prm.rim.skirt_depth - 40,
                                           prm.mech.felt_z + prm.rim.h_above_felt + 60)))
    return made


def main(argv=None) -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description="스마트 전탁 테두리 · 받침대 뼈대 만들기")
    ap.add_argument("--camera-layout", choices=CAMERA_LAYOUTS)
    ap.add_argument("--display", choices=DISPLAY_OPTIONS)
    ap.add_argument("--base", choices=BASE_TYPES)
    ap.add_argument("--rim-split", choices=RIM_SPLITS)
    ap.add_argument("--no-preview", action="store_true", help="그림 만들기 건너뜀(빠름)")
    ap.add_argument("--out", default=str(HERE / "out"))
    a = ap.parse_args(argv)

    prm = Params()
    if a.camera_layout:
        prm.camera.layout = a.camera_layout
    if a.display:
        prm.display.option = a.display
    if a.base:
        prm.base.type = a.base
    if a.rim_split:
        prm.rim.split = a.rim_split
    prm.validate()

    out = Path(a.out) / f"{prm.camera.layout}__{prm.display.option}__{prm.base.type}"
    out.mkdir(parents=True, exist_ok=True)
    (out / "params.md").write_bytes((params_markdown(prm) + "\n").encode("utf-8"))

    B = build_all(prm)
    rep, ok, res = run_checks(prm, B)
    print(rep)
    (out / "report.txt").write_bytes((rep + "\n").encode("utf-8"))

    files = export_all(prm, B, out)
    if not a.no_preview:
        files += previews(prm, B, res["cov"], out)
    print("\n내보낸 파일:")
    for f in files + [out / "report.txt", out / "params.md"]:
        print(f"  {f}")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
