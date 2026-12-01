"""11-14 3반장의 빈 앱 촬영 기록을 채운 대역 폴더를 만든다(2026-11-25, 사용자 "반장전3은 오류로 앱기록이 없는데 너가 채워줄래?"
→ "패보 자동 에이전트를 위한 앱 기록에서 판 목록 · 국 · 본장 · 선 · 결과 · 닻 시각을 모음이 필요한거야").

왜: 자동 패보 에이전트(paifu_auto.py)의 앱 기록 길(W1 = app_record.py collect)은 태블릿 촬영 기록 폴더에서 판 목록 · 국 · 본장 · 선 · 결과 · 닻 시각을
모은다. 3반장은 태블릿 기록이 앞 세 판(동1국 ~ 동2국 1본장)뿐이고 그마저 결과(label.json)가 없다 — 14:35 뒤 추적이 동1국 열쇠로 동2국 프레임을 계속
찍었고, 14:46 뒤에는 "자체 판독(이 기기) 모드라 서버를 부르지 않습니다" 오류 폴더 둘이 마지막이다. 그래서 같은 꼴의 폴더를 따로 만들어
app_record.py 를 고치지 않고 그대로 읽힌다.

무엇을 넣나(판마다 끝 폴더 하나 — 추적 폴더 · 버림 기록은 넣지 않음 → W2 버림 출처는 헤드 녹화 재생, 11-23 복구와 같은 길):
  - 화료 `<YYYYMMDD_HHMMSS>/` : meta.json(game: round · honba · dealer · bottom_seat · names) + label.json(winner · is_tsumo · loser · closed · win_tile ·
    melds · red_count · riichi · riichi_seats · dora · ura)
  - 유국 `<YYYYMMDD_HHMMSS>_draw/` : chosen.json(tenpai_seats) + reveal.json(round · honba · revealed)
  값의 출처 = assets/paifu_h3/h3_<HHMMSS>.json(11-23 헤드 녹화 복구 + 사용자 확인 — 뒷도라 2 · 해저 2 · 여섯 차례 반영본). 진짜 앱 값이 아니다.
  자리 번호 = 앱 자리(아래 = 0, 기동 동가 = 아래 · 동1국 선 0 — 태블릿 meta 의 bottom_seat 0 · dealer 0 과 같음).
닻 시각(폴더 이름 = end 닻, 태블릿 시계):
  - 태블릿 끝 폴더가 남은 판(동1국 14:34:25 · 동2국 1본장 14:46:53)은 그 폴더 시각 그대로(진짜 닻).
  - 나머지는 헤드 녹화 공개 시각(results/auto_h3_1123_replay/s1/rounds.json 의 t_reveal) − clock offset(−414 ms, 녹화 − 태블릿) → 태블릿 시계,
    초 아래 버림. 진짜 앱 폴더는 공개보다 6 ~ 43초 늦으므로 이 닻은 실제보다 정확하다(W5 · S1 창 시험으로는 쉬운 쪽) — meta.filled.anchor 에 적음.
모든 파일에 "filled" 칸(출처 · 닻 종류)을 넣는다. 진짜 촬영 기록 폴더(experiments/visit_20261114/captures)는 건드리지 않는다.

  python -X utf8 experiments/paifu_frames/app_fill_h3.py [--out experiments/visit_20261114/captures_h3fill] [--force]
(저장소 루트에서)
"""
from __future__ import annotations

import argparse
import json
import shutil
import sys
from datetime import datetime, timedelta
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
SIDES = ["bottom", "right", "top", "left"]
ASSETS = ROOT / "assets/paifu_h3"
ROUNDS = HERE / "results/auto_h3_1123_replay/s1/rounds.json"
REAL_CAPS = ROOT / "experiments/visit_20261114/captures"
DATE = "2026-11-14"
OFFSET_MS = -414   # 녹화 − 태블릿(hanchan/h2_1114.json app_record.clock_ref — 같은 녹화 rec_20261114_125617)

# 헤드 녹화 판 id(hanchan/h3_1123.json games) ↔ 앱 예시 파일(시작 시각이 같음)
GAMES = ["p01_143158", "p02_143539", "p03_144427", "n01_144748", "n02_145625", "n03_150528",
         "n04_151410", "n05_151953", "n06_152545", "n07_153010", "n08_153825"]
# 태블릿 끝 폴더가 남은 판 — 그 폴더 시각을 닻으로(app_record collect 가 고를 폴더와 같음: merge.winner 있는 마지막 · 마지막)
REAL_END = {"p01_143158": "20261114_143425", "p03_144427": "20261114_144653"}
# 유국 판 텐파이 자리(test/paifu_h3_test.dart draws)
DRAW_TENPAI = {"p02_143539": [1]}


def jl(p):
    return json.loads(Path(p).read_text(encoding="utf-8"))


def wj(p, o):
    p = Path(p)
    p.parent.mkdir(parents=True, exist_ok=True)
    with open(p, "w", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps(o, ensure_ascii=False, indent=1))


def meld_str(m: dict) -> str:
    """패보 울기 → label.json 울기 글('[a b c]' 남의 패 · '(a b c d)' 안깡)."""
    t = " ".join(m["tiles"])
    return f"({t})" if m.get("kind") == "ankan" else f"[{t}]"


def reveal_time(r: dict) -> datetime:
    t = r["t_reveal"]
    d = datetime.fromisoformat(t) if "T" in t else datetime.fromisoformat(f"{DATE}T{t}")
    return d.replace(tzinfo=None) - timedelta(milliseconds=OFFSET_MS)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="experiments/visit_20261114/captures_h3fill")
    ap.add_argument("--force", action="store_true", help="있는 출력 폴더를 지우고 다시")
    a = ap.parse_args()
    out = Path(a.out)
    out = out if out.is_absolute() else ROOT / out
    if out.exists():
        if not a.force:
            sys.exit(f"{out} 가 이미 있다 — --force 로 다시")
        if not (out / "_fill.json").exists():
            sys.exit(f"{out} 에 _fill.json 이 없다 — 이 스크립트가 만든 폴더가 아니라 지우지 않음")
        shutil.rmtree(out)
    rounds = {r["id"]: r for r in jl(ROUNDS)["rounds"]}
    made = []
    for gid in GAMES:
        hhmmss = gid.split("_")[1]
        p = jl(ASSETS / f"h3_{hhmmss}.json")
        res = p["result"]
        label = p["round"] + (f" {p['honba']}본장" if p["honba"] else "")
        if gid in REAL_END:
            fname = REAL_END[gid]
            real_meta = jl(REAL_CAPS / fname / "meta.json")
            when = datetime.fromisoformat(real_meta["time"])
            anchor = {"kind": "tablet_folder", "note": f"태블릿 끝 폴더 {fname} 시각(진짜 닻 — 그 폴더에는 결과가 없음)"}
            t_end = datetime.strptime(fname, "%Y%m%d_%H%M%S")
        else:
            t_end = reveal_time(rounds[gid])
            when = t_end
            anchor = {"kind": "headrec_reveal", "t_reveal_headrec": rounds[gid]["t_reveal"], "offset_ms": OFFSET_MS,
                      "note": "헤드 녹화 공개 시각을 태블릿 시계로 옮긴 값(초 아래 버림) — 진짜 앱 폴더는 공개보다 6 ~ 43초 늦음"}
        filled = {"source": f"assets/paifu_h3/h3_{hhmmss}.json(11-23 헤드 녹화 복구 + 사용자 확인 반영)", "game": gid, "anchor": anchor,
                  "made_by": "experiments/paifu_frames/app_fill_h3.py", "not_app": "진짜 앱 기록이 아님 — 3반장은 앱 기록이 없어 채운 대역"}
        names = list(p["names"])
        if res["type"] == "draw":
            d = out / f"{t_end:%Y%m%d_%H%M%S}_draw"
            tp = DRAW_TENPAI[gid]
            rv = rounds[gid].get("revealed_sides") or [SIDES[s] for s in tp]
            wj(d / "chosen.json", {"tenpai_seats": tp, "canceled_or_abortive": False, "filled": filled})
            wj(d / "reveal.json", {"round": p["round"], "honba": p["honba"], "revealed": rv, "filled": filled})
            # 진짜 유국 폴더에는 meta.json 이 없고 아래 자리를 추적 폴더에서 얻는다 — 대역은 추적 폴더가 없어 meta 로 아래 자리만 준다
            # (없으면 collect 가 "아래 자리를 이웃 판에서 가져옴" 경고 → S0 질문이 됨).
            wj(d / "meta.json", {"time": when.isoformat(timespec="microseconds"),
                                 "game": {"round": label, "names": names, "bottom_seat": 0, "dealer": p["dealer"], "honba": p["honba"], "riichi_seats": []},
                                 "merge": None, "error": None, "filled": filled})
        else:
            d = out / f"{t_end:%Y%m%d_%H%M%S}"
            hand = list(res["hand"])
            closed = hand + [res["win_tile"]]
            melds = [meld_str(m) for m in res.get("melds") or []]
            all_t = closed + [t for m in res.get("melds") or [] for t in m["tiles"]]
            riichi_seats = sorted({e["seat"] for e in p["events"] if e.get("type") == "discard" and e.get("riichi")})
            game = {"round": label, "names": names, "bottom_seat": 0, "dealer": p["dealer"], "honba": p["honba"], "riichi_seats": []}
            wj(d / "meta.json", {"time": when.isoformat(timespec="microseconds"), "game": game, "merge": None, "error": None, "filled": filled})
            wj(d / "label.json", {"time": when.isoformat(timespec="microseconds"), "round": label, "honba": p["honba"],
                                  "winner": res["winner"], "is_tsumo": res["type"] == "tsumo", "loser": res.get("loser"),
                                  "closed": closed, "win_tile": res["win_tile"], "melds": melds,
                                  "red_count": sum(1 for t in all_t if t[0] == "0"), "riichi": bool((res.get("flags") or {}).get("riichi")),
                                  "dora_indicators": list(p.get("dora_indicators") or []), "ura_indicators": list(p.get("ura_indicators") or []),
                                  "riichi_seats": riichi_seats, "auto_riichi_seats": riichi_seats, "filled": filled})
        made.append({"game": gid, "folder": d.name, "round": label, "dealer": p["dealer"], "end": "draw" if res["type"] == "draw" else res["type"],
                     "anchor": anchor["kind"]})
        print(f"{gid}  {label:<10} 선 {p['dealer']}  {made[-1]['end']:<5} → {d.name}  ({anchor['kind']})")
    wj(out / "_fill.json", {"_note": __doc__.strip().splitlines()[0], "made": datetime.now().isoformat(timespec="seconds"), "rounds": made})
    print(f"→ {out}  판 {len(made)}")


if __name__ == "__main__":
    main()
