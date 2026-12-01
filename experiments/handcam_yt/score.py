"""work/r1_<x>/answer.json 을 truth_r1.json 에 채점(시작 손패 순서 무시 · 1~8순 뽑기/울기 패 · 버림)."""
import json, sys
from collections import Counter
T = json.load(open('truth_r1.json', encoding='utf-8'))
def tile(t): return t.get('draw') or ((t.get('call') or {}).get('tile'))
for x in sys.argv[1:]:
    A = json.load(open(f'work/r1_{x}/answer.json', encoding='utf-8'))
    s = sum((Counter(A['start_hand']) & Counter(T['start_hand'])).values())
    d = x_ = 0; bad = []
    for i, t in enumerate(T['turns']):
        a = A['turns'][i] if i < len(A['turns']) else {}
        if tile(a) == tile(t): d += 1
        else: bad.append(f"{t['n']}순 뽑기 {tile(a)}(정답 {tile(t)})")
        if a.get('discard') == t['discard']: x_ += 1
        else: bad.append(f"{t['n']}순 버림 {a.get('discard')}(정답 {t['discard']})")
    n = len(T['turns'])
    print(f"{x}: 시작 {s}/13 · 뽑기 {d}/{n} · 버림 {x_}/{n} · 차례 수 {len(A['turns'])} · 틀림 {bad or '없음'}")
