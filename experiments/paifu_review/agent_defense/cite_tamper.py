"""a8c 변조 시험(LLM 호출 없음) — 설계서 docs/review_agent_cite_design_1124.md 5절 "변조 시험".

a8c 결과 폴더(agent_run_1124_cite.py 의 results/agent_1124cite_a8c{_fake}/)에서 검증을 통과한(verified) 답을 읽어,
숫자 · 패가 있는 문장마다 그 값 하나를 "이번 evidence 어딘가에는 있지만 그 문장의 근거 안에는 없는 값" 으로 바꾼다(그런 값이
없으면 건너뜀). 바꾼 답을
  - 옛 전체 대조: verify_answer(이어 붙인 글, evidence 전체, 질문, history)
  - 문장별 대조: verify_sentences(바꾼 sentences, evidence 전체, 질문, history)
로 돌려 각각 몇 개를 잡는지 센다. **합성 변조라 "실제 틀림을 잡았다" 와 다르다** — 문장별 대조가 더 잡는 힘을 숫자로 볼 뿐.

evidence: 응답에는 evidence 가 없어서, 질문의 사실표(agent_questions_1123_a8.json 의 facts 칸)와 응답의 tool_calls 로 서버
(mahjong-recognizer-cite)의 run_tool 을 다시 불러 만든다. 재구성이 맞는지는 원래 sentences 가 verify_sentences 를 그대로
통과하는지로 확인한다(어긋나면 그 답은 "재구성 어긋남" 으로 세고 변조하지 않는다).

값 고르기: 문장 글에서 대괄호 패 · N장 · N종 · N샹텐 · N순(N번째) · N위 · N% · N점을 앞에서부터 보며, 같은 종류의 "전체 허용 −
그 문장 허용" 값이 있는 첫 토큰을 바꾼다. 숫자는 원래 값에 가장 가까운 값(같으면 작은 값), 패는 패 순서로 첫 패.

  python -X utf8 experiments/paifu_review/agent_defense/cite_tamper.py [--fake] [--dir 결과 폴더 이름] [--server 폴더]
                                                                      [--qfile 질문 파일]
--qfile: 질문(사실표 경로 · 질문 글)을 읽을 파일(experiments/paifu_review 기준 상대 경로, 기본 agent_questions_1123_a8.json).
  a8c2 새 묶음이면 --qfile agent_questions_1124_c2.json --dir agent_1124c2_a8c.

출력: 요약을 찍고, 변조마다의 줄을 결과 폴더의 cite_tamper.json 에 쓴다.
"""
import argparse
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
PR = HERE.parent                      # experiments/paifu_review
ROOT = PR.parents[1]                  # 저장소 뿌리(질문의 facts 상대 경로 기준)
QFILE = PR / "agent_questions_1123_a8.json"
SERVER = Path(r"C:\Users\jjh7757\dev\mahjong-recognizer-cite")


def load_server(path: Path):
    sys.path.insert(0, str(path))
    from app import review as rv  # noqa: E402
    from app import review_agent as ra  # noqa: E402
    if not hasattr(ra, "verify_sentences"):
        sys.exit(f"이 서버에는 verify_sentences 가 없다(a8c 가 아님): {path}")
    return rv, ra


def evidence_of(ra, facts: dict, tool_calls: list[dict]) -> list[dict]:
    """응답의 tool_calls → evidence(서버 act 와 같게: args 가 객체가 아니면 {"_": args} 로 왔으니 run_tool 도 그대로)."""
    out = []
    for c in tool_calls:
        args = c.get("args")
        call_args = args if isinstance(args, dict) and set(args) != {"_"} else (args or {}).get("_")
        out.append({"tool": c.get("tool"), "args": args, "result": ra.run_tool(facts, c.get("tool"), call_args)})
    return out


def tokens(rv, ra, text: str) -> list[tuple[int, int, str, int | str]]:
    """문장 글의 토큰 (시작, 끝, 종류, 값) — 앞에서부터. 숫자의 (시작, 끝)은 숫자 부분만. 패는 대괄호 통째."""
    masked = rv._BRACKET.sub(lambda m: "□" * len(m.group(0)), text)
    out: list[tuple[int, int, str, int | str]] = []
    for m in rv._BRACKET.finditer(text):
        code = rv.NAME_TO_CODE.get(m.group(1))
        if code:
            out.append((m.start(), m.end(), "tile", code))
    for kind, pat in (("jang", rv._N_JANG), ("jong", rv._N_JONG), ("shanten", rv._N_SHANTEN), ("jun", rv._N_JUN),
                      ("rank", rv._N_RANK), ("pct", ra._PCT)):
        for m in pat.finditer(masked):
            out.append((m.start(1), m.end(1), kind, int(m.group(1))))
    for m in rv._N_POINT.finditer(ra._KO_POINT.sub(lambda x: "□" * len(x.group(0)), masked)):
        digits = m.group(0).rstrip("점").rstrip()
        if ra._POINT_COMMA_OK.fullmatch(digits):
            out.append((m.start(), m.start() + len(digits), "point", int(digits.replace(",", ""))))
    return sorted(out)


def allowed(ra, ev: list[dict]) -> dict[str, set]:
    a, pct = ra.evidence_allow(ev)
    return {"tile": set(a.tiles), "jang": set(a.jang), "jong": set(a.jong), "shanten": set(a.shanten), "jun": set(a.jun),
            "rank": set(a.rank), "pct": set(pct), "point": set(ra.evidence_points(ev))}


def pick(rv, kind: str, value, cands: set):
    cands = {c for c in cands if c != value}
    if not cands:
        return None
    if kind == "tile":
        return sorted(cands, key=rv._tile_key)[0]
    return min(cands, key=lambda c: (abs(c - value), c))


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("--fake", action="store_true", help="results/agent_1124cite_a8c_fake 를 읽음")
    ap.add_argument("--dir", default="", help="results/ 아래 폴더 이름(기본 agent_1124cite_a8c{_fake})")
    ap.add_argument("--server", default=str(SERVER))
    ap.add_argument("--qfile", default=QFILE.name, help="질문 파일(experiments/paifu_review 기준 상대 경로 또는 절대 경로)")
    args = ap.parse_args()
    rv, ra = load_server(Path(args.server))
    folder = PR / "results" / (args.dir or ("agent_1124cite_a8c" + ("_fake" if args.fake else "")))
    if not folder.exists():
        sys.exit(f"결과 폴더 없음: {folder}")
    qfile = PR / args.qfile
    if not qfile.exists():
        sys.exit(f"질문 파일 없음: {qfile}")
    by_id = {q["id"]: q for q in json.loads(qfile.read_text(encoding="utf-8"))["questions"]}
    rows: list[dict] = []
    n = {"answers": 0, "verified_with_sentences": 0, "rebuild_mismatch": 0, "sentences": 0, "sentences_with_tokens": 0,
         "tampered": 0, "no_candidate": 0, "caught_old": 0, "caught_new": 0, "both": 0, "only_new": 0, "only_old": 0,
         "neither": 0}
    for f in sorted(folder.glob("*.json")):
        if f.name.endswith(".history.json") or f.name in ("summary.json", "cite_tamper.json"):
            continue
        r = json.loads(f.read_text(encoding="utf-8"))
        q = by_id.get(f.stem)
        if q is None or "outcome" not in r:
            continue
        n["answers"] += 1
        if r["outcome"] != "verified" or not r.get("sentences"):
            continue
        n["verified_with_sentences"] += 1
        facts = json.loads((ROOT / q["facts"]).read_text(encoding="utf-8"))
        hist_file = folder / f"{f.stem}.history.json"
        history = json.loads(hist_file.read_text(encoding="utf-8")) if hist_file.exists() else []
        ev = evidence_of(ra, facts, r["tool_calls"])
        sents = r["sentences"]
        if ra.verify_sentences(sents, ev, q["q"], history)[0]:
            n["rebuild_mismatch"] += 1
            rows.append({"id": f.stem, "skip": "재구성 어긋남(원래 답이 다시 검증을 통과하지 않음)"})
            continue
        whole = allowed(ra, ev)
        for i, s in enumerate(sents):
            n["sentences"] += 1
            toks = tokens(rv, ra, s["text"])
            if not toks:
                continue
            n["sentences_with_tokens"] += 1
            sub, _, _ = ra.cite_evidence(s["cite"], ev)
            mine = allowed(ra, sub)
            choice = None
            for start, end, kind, value in toks:
                new = pick(rv, kind, value, whole[kind] - mine[kind])
                if new is not None:
                    choice = (start, end, kind, value, new)
                    break
            if choice is None:
                n["no_candidate"] += 1
                continue
            start, end, kind, value, new = choice
            rep = f"[{rv.tile_name(new)}]" if kind == "tile" else str(new)
            text2 = s["text"][:start] + rep + s["text"][end:]
            t_sents = [dict(x) for x in sents]
            t_sents[i] = {"text": text2, "cite": s["cite"]}
            old_v = ra.verify_answer(ra.join_sentences(t_sents), ev, q["q"], history)
            new_v = ra.verify_sentences(t_sents, ev, q["q"], history)[0]
            n["tampered"] += 1
            co, cn = bool(old_v), bool(new_v)
            n["caught_old"] += co
            n["caught_new"] += cn
            n["both" if co and cn else "only_new" if cn else "only_old" if co else "neither"] += 1
            rows.append({"id": f.stem, "sentence": i + 1, "cite": s["cite"], "kind": kind, "from": value, "to": new,
                         "text": s["text"], "tampered": text2, "old": old_v, "new": new_v})
    out = {"note": "합성 변조(값 하나를 evidence 의 다른 곳 값으로 바꿈) — 실제 틀림을 잡은 수와 다르다",
           "folder": str(folder), "server": str(Path(args.server)), "counts": n, "rows": rows}
    (folder / "cite_tamper.json").write_text(json.dumps(out, ensure_ascii=False, indent=1) + "\n", encoding="utf-8",
                                             newline="\n")
    print(json.dumps(n, ensure_ascii=False))
    print(f"변조 {n['tampered']}개 중 옛 전체 대조가 잡음 {n['caught_old']} · 문장별 대조가 잡음 {n['caught_new']} "
          f"(문장별만 {n['only_new']} · 옛만 {n['only_old']} · 둘 다 못 잡음 {n['neither']}) — 합성 변조")
    print(f"→ {folder / 'cite_tamper.json'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
