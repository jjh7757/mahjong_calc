"""두 하위 에이전트 답(work/<국>_a · _b/answer.json) 맞춰 보기 + 손패 앞뒤 계산 검사(2026-11-24).

  python -X utf8 compare.py r1
정답이 없으므로 "두 읽기 일치 + 앞뒤 검사" 만 본다.
"""
from __future__ import annotations

import json
import sys
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent


def norm(t):
    if t is None:
        return None
    t = str(t).strip()
    return t


def check(ans, tag):
    """시작 13장 + 뽑기/울기 − 버림 을 따라가며 장수 · 4장 넘김 · 없는 패 버림을 센다."""
    hand = Counter(norm(x) for x in ans["start_hand"])
    probs = []
    if sum(hand.values()) != 13:
        probs.append(f"시작 손패 {sum(hand.values())}장")
    for tr in ans["turns"]:
        n = tr["n"]
        if tr.get("call"):
            c = tr["call"]
            meld = [norm(x) for x in c.get("meld", [])]
            got = norm(c.get("tile"))
            hand[got] += 1
            for m in meld:
                if hand[m] <= 0:
                    probs.append(f"{n}순 울기 {m} 손에 없음")
                hand[m] -= 1
            if c.get("type") == "kan":
                d = norm(tr.get("draw"))  # 영상패
                if d:
                    hand[d] += 1
        elif tr.get("draw"):
            hand[norm(tr["draw"])] += 1
        d = norm(tr.get("discard"))
        if d:
            if hand[d] <= 0:
                probs.append(f"{n}순 버림 {d} 손에 없음")
            hand[d] -= 1
    hand = +hand
    fin = ans.get("end", {}).get("final_hand") or []
    fin_c = Counter(norm(x) for x in fin)
    over = [k for k, v in (hand + Counter()).items() if v > 4]
    if over:
        probs.append(f"4장 넘김 {over}")
    return hand, fin_c, probs


def main(rid):
    A = json.loads((HERE / "work" / f"{rid}_a" / "answer.json").read_text(encoding="utf-8"))
    B = json.loads((HERE / "work" / f"{rid}_b" / "answer.json").read_text(encoding="utf-8"))
    print("시작 손패 A:", " ".join(A["start_hand"]))
    print("시작 손패 B:", " ".join(B["start_hand"]))
    print("시작 손패 같음(순서 무시):", Counter(A["start_hand"]) == Counter(B["start_hand"]))
    for tag, X in (("A", A), ("B", B)):
        hand, fin, probs = check(X, tag)
        print(f"{tag}: 차례 {len(X['turns'])} · 확신 없음 {sum(1 for t in X['turns'] if t.get('unsure'))} · 끝 {X.get('end', {}).get('how')}")
        print(f"   계산한 끝 손패 {' '.join(sorted(hand.elements()))}")
        if fin:
            print(f"   적은 끝 손패   {' '.join(sorted(fin.elements()))}  같음={hand == fin}")
        print("   앞뒤 검사 문제:", probs or "없음")
    n = max(len(A["turns"]), len(B["turns"]))
    same_d = same_x = both = 0
    print("\n순 | A 뽑기→버림 | B 뽑기→버림")
    for i in range(n):
        a = A["turns"][i] if i < len(A["turns"]) else None
        b = B["turns"][i] if i < len(B["turns"]) else None

        def s(t):
            if not t:
                return "-"
            dr = t.get("draw") or ("call:" + str((t.get("call") or {}).get("tile")))
            return f"{dr}→{t.get('discard')}{' (기리)' if t.get('tsumogiri') else ''}{' ?' if t.get('unsure') else ''}{' 리치' if t.get('riichi') else ''}"
        mark = ""
        if a and b:
            both += 1
            dd = norm(a.get("draw")) == norm(b.get("draw")) and norm(str(a.get("call") and a["call"].get("tile"))) == norm(str(b.get("call") and b["call"].get("tile")))
            xx = norm(a.get("discard")) == norm(b.get("discard"))
            same_d += dd
            same_x += xx
            mark = "" if dd and xx else "  ← 다름"
        print(f"{i + 1:2d} | {s(a):18s} | {s(b):18s}{mark}")
    print(f"\n일치: 뽑기 {same_d}/{both} · 버림 {same_x}/{both} (A {len(A['turns'])}순, B {len(B['turns'])}순)")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "r1")
