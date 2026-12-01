"""'순마다 검출해 사라진 패 · 생긴 패로 뽑기 · 버림 알기' 를 모델 판독만으로(LLM 0, 2026-11-24 사용자 제안).
차례 경계는 정답(C 답 frames)을 그대로 씀 = 경계를 완벽히 안다고 친 위쪽 한계. 구간마다 손패 = 확신 ≥ 0.8 패의 종류별 '프레임 최대 장수'."""
import json
from collections import Counter
import handrow as hr
T = json.load(open('truth_r1.json', encoding='utf-8')); C = json.load(open('work/r1_c/answer.json', encoding='utf-8'))
NAME = hr.NAME
rows = [json.loads(l) for l in open('work/det/r_0_156_s1.jsonl', encoding='utf-8')]
bounds = [C['start_frame']] + [max(f for f in c['frames'] if f is not None) for c in C['turns']] + [650]
def seg(a, b, margin=10):
    mx = Counter()
    for d in rows:
        if a + margin <= d['k'] <= b - margin:
            c = Counter(NAME.get(t['t'], t['t']) for t in hr.hand_of(d['tiles']) if t['c'] >= 0.8)
            for k, v in c.items(): mx[k] = max(mx[k], v)
    return mx
# 정답 손패 상태
h = Counter(T['start_hand']); states = [+h]
for t in T['turns']:
    if t.get('call'):
        h[t['call']['tile']] += 1
        for m in t['call']['meld']: h[m] -= 1
    else: h[t['draw']] += 1
    h[t['discard']] -= 1
    states.append(+h)
est = [seg(bounds[i], bounds[i + 1]) for i in range(len(bounds) - 1)]
for i, (e, s) in enumerate(zip(est, states)):
    miss = s - e; extra = e - s
    print(f"구간 {i}(#{bounds[i]}~{bounds[i+1]}): 정답 {sum(s.values())}장 · 추정 {sum(e.values())}장 · 빠짐 {dict(miss) or '-'} · 헛것 {dict(extra) or '-'}")
print()
for i, t in enumerate(T['turns']):
    a, b = est[i], est[i + 1]
    gone, new = a - b, b - a
    td = t.get('draw') or t['call']['tile']
    print(f"{t['n']}순 정답 {td}→{t['discard']}{' (기리)' if t.get('tsumogiri') else ''}{' 치' if t.get('call') else ''} | 차이: 사라짐 {dict(gone) or '-'} · 생김 {dict(new) or '-'}")
