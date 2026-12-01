"""리치 화료 표시패 "남는 패" 규칙 L 시험(2026-11-29, `docs/leftover_dora_plan_1129.md` — 재기 전에 고정한 계획 그대로). 학습 없음, 유료 API 없음.

  python -I -X utf8 experiments/tile_classifier/leftover_dora_eval.py run

한 실행 안에서(67번 2단계 role_pair_eval2.py 를 고치지 않고 불러 씀):
  1. A  = 서버 read_wall 응답을 새로 받음(role_pair_eval2.cmd_run 의 A 토막과 같은 모델 고르기 rd.get) → wall_responses.json
  2. A  = Dart 앱 규칙(localPairIndicators, tool/role_pair_rule_test.dart)을 role_pair_eval2.cmd_rule 로(출력 폴더만 이 폴더) → rule_answers.json
  3. 화료자 기준 read_roles 한 번(roles.read_roles(reader, jpeg, 화료자, 격자, "hybrid", net=M0 가중치, grid_src="saved")) → 패마다 역할 전부 + separate_tile
  4. L  = 규칙 L(계획서 "규칙 L" 1~5): 남는 패 = 역할 pair·loose, 서버 separate_tile 상자를 빼고, 리치일 때만, 2~4장이면 read_turned, 모두 확신 0.7 이상이면 답
  5. A+L = A 답이 있으면 A, 없으면 L
  6. 채점: role_pair_scenes.json 그대로(E2 = eval E2 이면서 리치 18장면, 연출 k25·k28 따로, E4 20장면), 맞음 = rpe.judge(적5 = 5)
  참고(판정 밖): 11-14 r11 1장(20261114_131625, 화료자 right, 리치, 정답 5m·3p, 역할 가중치 all.pt).

separate_tile 상자(계획서 3 "상자로 맞춤"): 서버 응답의 separate_tile 은 _loose_outside 경로(크롭 밖·lone_pair)일 때만 box 가 있고,
자리 틀 경로(fr.separate·strays)일 때는 box 가 없다. 그때는 서버가 그 패를 고를 때 쓴 상자를 같은 호출 안에서 가로채(roles.frame_from_roles·
local_read.strays 를 감싸 반환값만 엿봄 — 값은 바꾸지 않음) 그 상자의 faces 번호 = roles 번호로 원본 상자를 얻는다. 가로챈 장면은
감싸지 않은 read_roles 를 한 번 더 돌려 roles·separate_tile 이 같은지 확인해 남긴다.

결과: data/role/pair/leftover_1129/(gitignore). 결과 파일이 하나라도 있으면 아무것도 돌리지 않고 멈춘다.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import statistics
import subprocess
import sys
import time
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import role_pair_eval as rpe  # noqa: E402  (환경 변수·sys.path)
import role_pair_eval2 as rpe2  # noqa: E402

ROOT = rpe.ROOT
V2 = rpe.V2
OUT = rpe2.PAIR / "leftover_1129"
TAG = rpe2.TAGS["M0"]  # _v3r15d_rerun1116
LEFT_ROLES = ("pair", "loose")  # 계획서 2: hand·meld·river·wall 이 아닌 앞면 패
N_MIN, N_MAX, CONF_MIN = 2, 4, 0.7  # 계획서 5
REF = {"name": "20261114_131625", "path": ROOT / "experiments" / "visit_20261114" / "captures" / "20261114_131625" / "original.jpg",
       "side": "right", "riichi": True, "grid": {"x1": 346, "x2": 852, "y1": 206, "y2": 711}, "table_pair": ["5m", "3p"],
       "weights": V2 / f"role_v2_nostaged{TAG}_all.pt", "note": "11-14 r11 참고(판정 밖), 역할 all.pt(11-14 를 안 배움)"}


def files_of(out: Path) -> dict:
    return {"wall": out / "wall_responses.json", "rule": out / "rule_answers.json", "log_rule": out / "log_rule.txt",
            "roles": out / "role_responses.json", "raw": out / "leftover_raw.json", "result": out / "leftover_result.json",
            "table": out / "scene_table.md", "summary": out / "summary_table.md"}


def now() -> str:
    return time.strftime("%Y-%m-%d %H:%M:%S")


def server_state() -> dict:
    rec = str(rpe.REC)
    g = lambda *a: subprocess.run(["git", "-C", rec, *a], capture_output=True, text=True, encoding="utf-8", errors="replace").stdout
    diff = g("diff", "HEAD")
    st = g("status", "--short")
    return {"sha": g("rev-parse", "--short", "HEAD").strip(), "branch": g("branch", "--show-current").strip(),
            "git_sha_rpe": rpe.git_sha(rpe.REC), "dirty": bool(st.strip()), "status_short": st.splitlines(),
            "diff_head_sha256": hashlib.sha256(diff.encode("utf-8")).hexdigest()[:16], "diff_head_lines": len(diff.splitlines())}


# ---------------------------------------------------------------- separate_tile 상자 가로채기
class SepSpy:
    """roles.frame_from_roles·local_read.strays 를 감싸 서버가 고른 떼어 둔 패 상자(자리 크롭 좌표)와 그 faces 번호를 엿본다. 반환값은 그대로."""

    def __init__(self, roles_mod, lr_mod):
        self.roles, self.lr = roles_mod, lr_mod
        self.orig_ffr, self.orig_strays = roles_mod.frame_from_roles, lr_mod.strays
        self.on = False
        self.reset()

    def reset(self):
        self.faces = None
        self.fr = None
        self.added = None
        self.strays = None

    def __enter__(self):
        spy = self

        def ffr(rgb, faces, roles_, split, mode):
            fr, added = spy.orig_ffr(rgb, faces, roles_, split, mode)
            if spy.on:
                spy.faces, spy.fr, spy.added = faces, fr, added
            return fr, added

        def strays(fr, faces, rgb):
            got = spy.orig_strays(fr, faces, rgb)
            if spy.on:
                spy.strays = list(got)
            return got

        self.roles.frame_from_roles, self.lr.strays = ffr, strays
        self.on = True
        return self

    def __exit__(self, *exc):
        self.roles.frame_from_roles, self.lr.strays = self.orig_ffr, self.orig_strays
        self.on = False

    def sep_index(self) -> tuple[int | None, str]:
        """서버 _read_roles 와 같은 순서: fr.separate 가 있으면 그것, 없고 strays 가 딱 1장이면 그것. faces 번호(= roles 번호) 또는 None."""
        if self.fr is None:
            return None, "틀 없음"
        if self.fr.separate is not None:
            box, src = self.fr.separate, "fr.separate"
        elif self.strays is not None and len(self.strays) == 1:
            box, src = self.strays[0], "strays"
        else:
            return None, "틀에 떼어 둔 패 없음"
        for i, f in enumerate(self.faces):
            if f is box or tuple(f) == tuple(box):
                return i, src
        return None, f"{src} 상자가 faces 에 없음(白 채우기 상자)"


def sep_box(o: dict, spy: SepSpy) -> dict:
    """응답 separate_tile 의 원본 상자. 응답에 box 가 있으면 그것, 없으면 가로챈 faces 번호의 roles 상자."""
    s = o.get("separate_tile")
    if not s:
        return {"box": None, "src": "separate_tile 없음"}
    if s.get("box") is not None:
        return {"box": list(s["box"]), "src": f"응답 box({s.get('from')})"}
    i, why = spy.sep_index()
    if i is None:
        return {"box": None, "src": f"응답 box 없음, 가로채기 실패: {why}"}
    r = o["roles"][i]
    assert r["in_seat"], (i, r)
    return {"box": list(r["box"]), "src": f"가로챔({why}, roles 번호 {i})", "roles_index": i}


# ---------------------------------------------------------------- 규칙 L
def rule_l(o: dict, sep: dict, riichi: bool, reader, rgb, tw: float, th: float) -> dict:
    tiles = [{"i": i, "box": r["box"], "role": r["role"], "role_conf": r["conf"], "in_seat": r["in_seat"]} for i, r in enumerate(o["roles"])]
    left = [t for t in tiles if t["role"] in LEFT_ROLES]
    removed = [t for t in left if sep["box"] is not None and list(t["box"]) == list(sep["box"])]
    keep = [t for t in left if t not in removed]
    out = {"tiles": tiles, "leftover_before": [t["i"] for t in left], "removed_separate": [t["i"] for t in removed],
           "leftover": [{"i": t["i"], "box": t["box"], "role": t["role"], "role_conf": t["role_conf"]} for t in keep],
           "n_leftover": len(keep), "reads": [], "answer": None, "why": None}
    if not riichi:
        out["why"] = "리치 아님"
        return out
    if not (N_MIN <= len(keep) <= N_MAX):
        out["why"] = f"남는 패 {len(keep)}장({N_MIN}~{N_MAX} 밖)"
        return out
    reads = [reader.read_turned(rgb, tuple(t["box"]), tw, th) for t in keep]
    out["reads"] = [{"i": t["i"], "tile": a, "conf": c} for t, (a, c) in zip(keep, reads)]
    if all(c >= CONF_MIN for _, c in reads):
        out["answer"] = [a for a, _ in reads]
    else:
        out["why"] = f"확신 {CONF_MIN} 미만"
    return out


# ---------------------------------------------------------------- run
SMOKE_SCENES = ("20261031_183627", "20261031_143104")  # 연기: 응답 box 없는 separate_tile · 있는 separate_tile 각 하나 + r11


def cmd_run(a) -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    out = OUT / "smoke" if a.smoke else OUT
    F = files_of(out)
    exist = [str(p) for p in F.values() if p.exists()]
    if exist:
        raise SystemExit("결과 파일이 이미 있음 — 덮지 않고 멈춤:\n  " + "\n  ".join(exist))
    need = [rpe2.V2 / f"role_v2_nostaged{TAG}_all.pt", *(p for p in rpe2.weight_files(TAG) if p.suffix == ".pt"), REF["path"], rpe.SCENES]
    missing = [str(p) for p in need if not p.exists()]
    if missing:
        raise SystemExit("파일 없음 — 아무것도 돌리지 않음:\n  " + "\n  ".join(missing))
    tl = subprocess.run(["tasklist"], capture_output=True, text=True, errors="replace").stdout.lower()
    if "flutter_tester" in tl:
        raise SystemExit("다른 flutter test(flutter_tester)가 돌고 있음 — 아무것도 돌리지 않음, 끝난 뒤 다시")

    import torch

    torch.set_num_threads(2)
    import robust_suite as rsu
    from app import local_read as lr
    from app import obb
    from app import roles
    from app.recognizer import prepare_image

    t_all = time.perf_counter()
    truth, scenes = rpe.load_scenes()
    if a.smoke:
        scenes = [s for s in scenes if s["name"] in SMOKE_SCENES]
        truth = dict(truth, scenes=[r for r in truth["scenes"] if r["name"] in SMOKE_SCENES])
    ref = {"name": REF["name"], "path": str(REF["path"]), "side": REF["side"], "grid": dict(REF["grid"]),
           "truth": {"name": REF["name"], "eval": "REF", "riichi": REF["riichi"], "winner": REF["side"], "table_pair": REF["table_pair"], "wall": []}}
    allsc = scenes + [ref]
    rd = rsu.Readers("fold", 2)
    meta = {"started": now(), "plan": "docs/leftover_dora_plan_1129.md", "server": server_state(), "scenes_file_made": truth["made"],
            "scenes_file_mtime": time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(rpe.SCENES.stat().st_mtime)),
            "rule_L": {"left_roles": list(LEFT_ROLES), "n_min": N_MIN, "n_max": N_MAX, "conf_min": CONF_MIN, "riichi_only": True},
            "role_tag": TAG, "smoke": a.smoke, "ref": {k: str(v) for k, v in REF.items()}}
    out.mkdir(parents=True, exist_ok=True)

    # ---- 1. A: 서버 read_wall
    wall = {"_meta": meta, "scenes": {}}
    meta["A_start"] = now()
    jpegs = {}
    for s in allsc:
        n = s["name"]
        (reader, _), files = rd.get(n)
        jpegs[n] = prepare_image(Path(s["path"]).read_bytes(), 4080)
        t0 = time.perf_counter()
        o = reader.read_wall(jpegs[n], None, dict(s["grid"]), "saved")
        wall["scenes"][n] = {"winner": s["side"], "grid": s["grid"], "wall": o, "models": {k: files[k] for k in ("det", "seat", "cls")},
                             "secs": round(time.perf_counter() - t0, 2)}
        rpe.dump(F["wall"], wall)
        print("A", n, "pairs", [[p["tile"] for p in g] for g in o["pairs"]], "패산", [i["tile"] for i in o["indicators"]], flush=True)
    meta["A_end"] = now()
    rpe.dump(F["wall"], wall)

    # ---- 2. A: Dart 앱 규칙(role_pair_eval2.cmd_rule, 폴더만 이곳)
    meta["rule_start"] = now()
    rpe2.cmd_rule(argparse.Namespace(smoke=False, dir=str(out)))
    meta["rule_end"] = now()
    rlog = F["log_rule"].read_text(encoding="utf-8")
    meta["rule_log_check"] = {"has_test_name": "read_wall 응답 → localPairIndicators" in rlog, "has_rule_answers_line": "rule_answers " in rlog,
                              "all_passed": "All tests passed" in rlog}
    print("rule 로그 확인", meta["rule_log_check"], flush=True)
    if not all(meta["rule_log_check"].values()):
        rpe.dump(F["wall"], wall)
        raise SystemExit(f"flutter 로그에서 시험이 돈 줄을 못 찾음 — {F['log_rule']}")
    rule = json.loads(F["rule"].read_text(encoding="utf-8"))

    # ---- 3·4. read_roles(화료자 기준 1회) → 규칙 L
    meta["roles_start"] = now()
    spy = SepSpy(roles, lr)
    nets: dict = {}
    resp = {"_meta": meta, "scenes": {}}
    raw = {"_meta": meta, "scenes": {}}
    for s in allsc:
        n = s["name"]
        tr = s["truth"]
        (reader, _), files = rd.get(n)
        if n == REF["name"]:
            wpath, note = REF["weights"], "all(11-14 는 이 가중치가 안 배움)"
        else:
            wpath, note = rpe2.role_weights(n, TAG)
        if wpath not in nets:
            nets[wpath] = rpe.CvNet(wpath)
        jpeg = jpegs[n]
        t0 = time.perf_counter()
        spy.reset()
        with spy:
            o = roles.read_roles(reader, jpeg, s["side"], dict(s["grid"]), "hybrid", net=nets[wpath], grid_src="saved")
        secs = round(time.perf_counter() - t0, 2)
        sep = sep_box(o, spy)
        if sep["src"].startswith("가로챔"):  # 감싸지 않은 호출과 같은 답인지
            o2 = roles.read_roles(reader, jpeg, s["side"], dict(s["grid"]), "hybrid", net=nets[wpath], grid_src="saved")
            sep["spy_check"] = {"same_roles": [(x["box"], x["role"], x["conf"]) for x in o["roles"]] == [(x["box"], x["role"], x["conf"]) for x in o2["roles"]],
                                "same_separate_tile": o.get("separate_tile") == o2.get("separate_tile")}
        rgb = lr.decode_rgb(jpeg)
        with obb.session():
            faces = reader.detect_other(rgb)
        tw = statistics.median(min(f[2], f[3]) for f in faces) if faces else 1
        th = statistics.median(max(f[2], f[3]) for f in faces) if faces else 1
        L = rule_l(o, sep, bool(tr["riichi"]), reader, rgb, tw, th)
        ra = rule["scenes"][n]
        a_ans = [x["tile"] for x in ra["tiles"]] or None
        al_ans = a_ans if a_ans is not None else L["answer"]
        resp["scenes"][n] = {"read_roles": o, "role_weights": wpath.name, "secs": secs}
        raw["scenes"][n] = {
            "eval": tr["eval"], "winner": s["side"], "riichi": tr["riichi"], "truth_pair": tr["table_pair"], "truth_wall": tr.get("wall"),
            "models": {k: files[k] for k in ("det", "seat", "cls")}, "role_weights": wpath.name, "role_note": note, "tw_th": [tw, th],
            "tiles": L["tiles"], "separate_tile": o.get("separate_tile"), "separate_box": sep,
            "leftover_before_removal": L["leftover_before"], "removed_separate": L["removed_separate"], "leftover": L["leftover"],
            "n_leftover": L["n_leftover"], "L_reads": L["reads"], "L_answer": L["answer"], "L_why": L["why"],
            "A_answer": a_ans, "A_pairs": ra["pairs"], "A_wall_indicators": [i["tile"] for i in wall["scenes"][n]["wall"]["indicators"]],
            "AL_answer": al_ans, "AL_from": "A" if a_ans is not None else ("L" if L["answer"] is not None else None),
            "counts": o.get("counts"), "wall_frame": o.get("wall_frame"), "secs_read_roles": secs}
        rpe.dump(F["roles"], resp)
        rpe.dump(F["raw"], raw)
        print("L", n, "남는", L["leftover_before"], "뺀", L["removed_separate"], "→", L["n_leftover"], L["answer"], L["why"] or "",
              [(x["tile"], x["conf"]) for x in L["reads"]], "| sep", sep["src"], "| A", a_ans, flush=True)
    meta["roles_end"] = now()

    # ---- 5·6. 채점
    res = score(truth, raw["scenes"], rule)
    meta["ended"] = now()
    meta["secs"] = round(time.perf_counter() - t_all, 1)
    res["_meta"] = meta
    for f, obj in ((F["wall"], wall), (F["roles"], resp), (F["raw"], raw), (F["result"], res)):
        rpe.dump(f, obj)
    F["table"].write_text(scene_table(res), encoding="utf-8")
    F["summary"].write_text(summary_table(res), encoding="utf-8")
    print(F["summary"].read_text(encoding="utf-8"))
    print("끝", meta["ended"], f"{meta['secs']}초 →", out)


# ---------------------------------------------------------------- 채점
def score(truth: dict, raw: dict, rule: dict) -> dict:
    keys = ("A", "L", "A+L")
    ans_key = {"A": "A_answer", "L": "L_answer", "A+L": "AL_answer"}
    tot = {k: Counter() for k in keys}
    staged = {k: Counter() for k in keys}
    rows = []
    for r in truth["scenes"] + [{"name": REF["name"], "eval": "REF", "riichi": REF["riichi"], "winner": REF["side"], "table_pair": REF["table_pair"], "wall": []}]:
        n = r["name"]
        x = raw[n]
        jt = dict(r, eval="E2") if r["eval"] == "REF" else r
        row = {"name": n, "eval": r["eval"], "riichi": r["riichi"], "winner": r["winner"], "truth_pair": r["table_pair"],
               "judged": r["eval"] == "E4" or (r["eval"] == "E2" and r["riichi"]), "n_leftover": x["n_leftover"],
               "removed_separate": x["removed_separate"], "L_reads": x["L_reads"], "L_why": x["L_why"]}
        for k in keys:
            row[k] = rpe.judge(x[ans_key[k]], jt)
        rows.append(row)
        if r["eval"] == "REF":
            continue
        bucket = tot if row["judged"] else staged
        for k in keys:
            c = bucket[k]
            c[r["eval"]] += 1
            if r["eval"] == "E2":
                c["ok"] += row[k]["ok"]
                c["ok_strict"] += row[k]["ok_strict"]
                c["wrong"] += row[k]["wrong"]
                c["none"] += row[k]["answer"] is None
            else:
                c["false"] += row[k]["false"]
    summary = {k: {"E2_ok": f"{c['ok']}/{c['E2']}", "E2_ok_strict": f"{c['ok_strict']}/{c['E2']}", "E2_wrong": c["wrong"], "E2_none": c["none"],
                   "E4_false": f"{c['false']}/{c['E4']}"} for k, c in tot.items()}
    staged_sum = {k: {"ok": f"{c['ok']}/{c['E2']}", "wrong": c["wrong"], "none": c["none"], "names": [r["name"] for r in rows if r["eval"] == "E2" and not r["judged"]]}
                  for k, c in staged.items()}
    denom = {"E2": tot["A"]["E2"], "E4": tot["A"]["E4"]}
    crit = {"denominators": denom, "judged": denom == {"E2": rpe2.DENOM["E2"], "E4": rpe2.DENOM["E4"]}}
    if crit["judged"]:
        A, AL = tot["A"], tot["A+L"]
        crit["c1"] = {"ok": AL["ok"] > A["ok"], "why": f"A+L E2 맞음 {AL['ok']} > A {A['ok']}"}
        crit["c2"] = {"ok": AL["wrong"] <= A["wrong"], "why": f"A+L E2 틀린 답 {AL['wrong']} ≤ A {A['wrong']}"}
        crit["c3"] = {"ok": AL["false"] <= A["false"], "why": f"A+L E4 헛 표시패 {AL['false']} ≤ A {A['false']}"}
        crit["candidate"] = all(crit[c]["ok"] for c in ("c1", "c2", "c3"))
    norm = lambda v: None if v is None else rpe.norm(v, True)
    diff = [{"name": r["name"], "eval": r["eval"] + ("" if r["judged"] or r["eval"] == "REF" else " 연출(판정 밖)"), "truth": r["truth_pair"],
             "A": r["A"]["answer"], "L": r["L"]["answer"], "L_why": r["L_why"], "n_leftover": r["n_leftover"], "A+L": r["A+L"]["answer"]}
            for r in rows if norm(r["A"]["answer"]) != norm(r["L"]["answer"])]
    return {"made": now(), "rule_made": rule["made"], "rule_source": rule["source"], "summary": summary, "staged_k25_k28": staged_sum,
            "criteria": crit, "A_vs_L_diff": diff, "rows": rows}


# ---------------------------------------------------------------- 표
def _mark(x: dict, ev: str) -> str:
    if ev in ("E2", "REF"):
        return "✅" if x["ok"] else ("❌ 틀림" if x["wrong"] else "— 답 없음")
    return "⚠ 헛 표시패" if x["false"] else "·"


def _ts(ts) -> str:
    return " ".join(ts) if ts else "-"


def scene_table(res: dict) -> str:
    head = ["장면", "E", "화료자", "리치", "정답(탁자 위 짝)", "A 답", "A 판정", "L 남는 패 수", "L 답(읽기 확신 / 답 없는 까닭)", "L 판정", "A+L 답", "A+L 판정"]
    out = [f"# 장면표 — 남는 패 규칙 L ({res['made']})", "", "| " + " | ".join(head) + " |", "| " + " | ".join("---" for _ in head) + " |"]
    for r in res["rows"]:
        ev = r["eval"] + ("" if r["judged"] else (" 참고(판정 밖)" if r["eval"] == "REF" else " 연출(판정 밖)"))
        rd = ", ".join(f"{x['tile']} {x['conf']:.3f}" for x in r["L_reads"])
        la = (_ts(r["L"]["answer"]) + f" ({rd})") if r["L"]["answer"] else ((r["L_why"] or "") + (f" ({rd})" if rd else ""))
        nl = str(r["n_leftover"]) + (f" (떼어 둔 화료패 {len(r['removed_separate'])}장 뺌)" if r["removed_separate"] else "")
        cells = [r["name"], ev, r["winner"], "리치" if r["riichi"] else "-", _ts(r["truth_pair"]),
                 _ts(r["A"]["answer"]) if r["A"]["answer"] else "없음", _mark(r["A"], r["eval"]), nl, la, _mark(r["L"], r["eval"]),
                 _ts(r["A+L"]["answer"]) if r["A+L"]["answer"] else "없음", _mark(r["A+L"], r["eval"])]
        out.append("| " + " | ".join(cells) + " |")
    return "\n".join(out) + "\n"


def summary_table(res: dict) -> str:
    m = res["_meta"]
    sv = m["server"]
    L = [f"# 요약표 — 리치 화료 표시패 남는 패 규칙 L ({res['made']})", "",
         f"- 계획: `{m['plan']}`(규칙·기준은 재기 전에 고정, 바꾸지 않음)",
         f"- 실행: 시작 {m['started']} · A read_wall {m['A_start']}~{m['A_end']} · Dart 규칙 {m['rule_start']}~{m['rule_end']} · read_roles + L {m['roles_start']}~{m['roles_end']} · 끝 {m['ended']} ({m['secs']}초)",
         f"- 서버 저장소: {sv['branch']} {sv['sha']} · 작업 트리 변경 {'있음' if sv['dirty'] else '없음'} ({'; '.join(sv['status_short']) or '-'}) · git diff HEAD sha256 {sv['diff_head_sha256']} ({sv['diff_head_lines']}줄)",
         f"- 역할 가중치: role_v2_nostaged{m['role_tag']} — 장면을 안 배운 겹(k 장면·r11 은 all). 규칙 L: 역할 {'·'.join(m['rule_L']['left_roles'])}, 리치만, {m['rule_L']['n_min']}~{m['rule_L']['n_max']}장, 확신 {m['rule_L']['conf_min']}, 적5 = 5",
         f"- A = `{res['rule_source']}` 에 localPairIndicators ({res['rule_made']}), Dart 로그 확인 {m['rule_log_check']}", "",
         "## E2(리치 화료 + 탁자 위 짝)·E4(짝 없는 장면)", "",
         "| 답 | E2 맞음 | E2 맞음(적5 가름) | E2 틀린 답 | E2 답 없음 | E4 헛 표시패 |", "| --- | --- | --- | --- | --- | --- |"]
    for k, v in res["summary"].items():
        L.append(f"| {k} | {v['E2_ok']} | {v['E2_ok_strict']} | {v['E2_wrong']} | {v['E2_none']} | {v['E4_false']} |")
    L += ["", "연출 " + "·".join(res["staged_k25_k28"]["A"]["names"]) + "(리치 아님, 판정 밖): "
          + " · ".join(f"{k} 맞음 {v['ok']}(틀림 {v['wrong']}, 없음 {v['none']})" for k, v in res["staged_k25_k28"].items()), ""]
    c = res["criteria"]
    L += ["## 합격 기준", ""]
    if not c["judged"]:
        L.append(f"- 판정 안 함 — 분모가 다름: {c['denominators']}")
    else:
        for k in ("c1", "c2", "c3"):
            L.append(f"- ({k}) {'참' if c[k]['ok'] else '거짓'}: {c[k]['why']}")
        L.append(f"- 결론: {'셋 다 참 → 채택 후보(바로 배포하지 않음)' if c['candidate'] else '하나 이상 거짓 → ❌ 미채택'}")
    L += ["", "## A 와 L 이 다르게 답한 장면", "", "| 장면 | E | 정답 | A 답 | L 남는 패 수 | L 답 / 까닭 | A+L |", "| --- | --- | --- | --- | --- | --- | --- |"]
    for d in res["A_vs_L_diff"]:
        L.append(f"| {d['name']} | {d['eval']} | {_ts(d['truth'])} | {_ts(d['A']) if d['A'] else '없음'} | {d['n_leftover']} | "
                 f"{_ts(d['L']) if d['L'] else '없음 — ' + (d['L_why'] or '')} | {_ts(d['A+L']) if d['A+L'] else '없음'} |")
    ref = next(r for r in res["rows"] if r["eval"] == "REF")
    L += ["", f"## 참고(판정 밖) 11-14 r11 {ref['name']} — 정답 {_ts(ref['truth_pair'])}", "",
          f"- A: {_ts(ref['A']['answer']) if ref['A']['answer'] else '없음'} ({_mark(ref['A'], 'REF')})",
          f"- L: 남는 패 {ref['n_leftover']}장 → {_ts(ref['L']['answer']) if ref['L']['answer'] else '없음 — ' + (ref['L_why'] or '')} ({_mark(ref['L'], 'REF')}) "
          + ", ".join(f"{x['tile']} {x['conf']:.3f}" for x in ref["L_reads"]),
          f"- A+L: {_ts(ref['A+L']['answer']) if ref['A+L']['answer'] else '없음'} ({_mark(ref['A+L'], 'REF')})"]
    return "\n".join(L) + "\n"


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["run"])
    ap.add_argument("--smoke", action="store_true", help="장면 2개 + r11, 출력 leftover_1129/smoke/(판정 아님)")
    a = ap.parse_args()
    {"run": cmd_run}[a.cmd](a)
