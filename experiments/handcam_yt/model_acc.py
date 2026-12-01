"""모델(검출+분류) 손패 줄 판독을 정답 손패 상태와 프레임마다 대조(2026-11-24).
정답 상태 = truth_r1.json 을 차례마다 굴린 손패(버린 뒤), 차례 경계 프레임은 C 답의 frames(판정에서 확인한 값과 같은 순) — 경계 ±10 프레임은 뺌."""
import json
from collections import Counter
import handrow as hr
T = json.load(open('truth_r1.json', encoding='utf-8'))
C = json.load(open('work/r1_c/answer.json', encoding='utf-8'))
NAME = hr.NAME
states = []  # (시작 프레임, 손패 Counter)
h = Counter(T['start_hand']); states.append((C['start_frame'], +h))
for t, c in zip(T['turns'], C['turns']):
    if t.get('call'):
        h[t['call']['tile']] += 1
        for m in t['call']['meld']: h[m] -= 1
    else: h[t['draw']] += 1
    h[t['discard']] -= 1
    states.append((max(f for f in c['frames'] if f is not None), +h))
end = 650
bounds = [s for s, _ in states]
tot = det = conf = conf_ok = any_ok = 0; nfr = 0; full = 0
for l in open('work/det/r_0_156_s1.jsonl', encoding='utf-8'):
    d = json.loads(l); k = d['k']
    if k < bounds[0] + 10 or k > end: continue
    if any(abs(k - b) <= 10 for b in bounds[1:]): continue
    st = [s for s in states if s[0] <= k][-1][1]
    n_true = sum(st.values())
    row = hr.hand_of(d['tiles'])
    nfr += 1; tot += n_true; det += min(len(row), n_true)
    left = Counter(st); okc = 0
    for t in row:
        nm = NAME.get(t['t'], t['t'])
        if left[nm] > 0:
            left[nm] -= 1; any_ok += 1
            if t['c'] >= 0.8: conf_ok += 1
        if t['c'] >= 0.8: conf += 1
    if len(row) == n_true and all(t['c'] >= 0.8 for t in row) and Counter(NAME.get(t['t'], t['t']) for t in row) == st: full += 1
print(f"프레임 {nfr}, 정답 패 {tot}: 잡은 패 {det} ({det/tot:.0%}) · 확신≥0.8 {conf} 중 맞음 {conf_ok} ({conf_ok/max(conf,1):.1%}) · 확신 무관 맞음 {any_ok}/{tot} ({any_ok/tot:.0%})")
print(f"손패 줄 전체를 확신 있게 맞힌 프레임 {full}/{nfr}")
