"""앱이 버림 · 울기를 이미 안다고 치고(정답 주입 = 앱 버림 기록기 · 울기 감지 흉내), 손패 차이로 '뽑은 패' 만 찾기(LLM 0, 2026-11-24).
뽑은 패 후보 = (차례 뒤 구간 손패 − 차례 전 구간 손패) + 버린 패 (울기면 + 버린 패 + 드러낸 2장, 가져온 패는 울기 감지에서). 차례 경계는 정답.
두 가지 구간 손패: (a) 구간 전체 확신 ≥ 0.8 최대 장수(diffonly 와 같음) (b) 경계 바로 앞뒤 2초만."""
import json
from collections import Counter
import handrow as hr
import diffonly as do  # noqa — 같은 states · bounds · est 재사용(출력은 무시)
T, rows, NAME = do.T, do.rows, do.NAME
bounds = do.bounds
def seg_win(lo, hi):
    mx = Counter()
    for d in rows:
        if lo <= d['k'] <= hi:
            c = Counter(NAME.get(t['t'], t['t']) for t in hr.hand_of(d['tiles']) if t['c'] >= 0.8)
            for k, v in c.items(): mx[k] = max(mx[k], v)
    return mx
for name, est in (("구간 전체", do.est), ("경계 앞뒤 2초", None)):
    ok = 0; amb = 0; out = []
    for i, t in enumerate(T['turns']):
        if t.get('call'):
            out.append(f"{t['n']}순 치 — 울기 감지 몫(뽑기 없음)"); continue
        if est is None:
            a = seg_win(bounds[i] - 20, bounds[i] - 5) if i else seg_win(bounds[0], bounds[0] + 15)
            b = seg_win(bounds[i + 1] + 5, bounds[i + 1] + 20)
        else:
            a, b = est[i], est[i + 1]
        cand = (b - a) + Counter([t['discard']])
        cand = +Counter({k: v for k, v in ((b + Counter([t['discard']])) - a).items()})
        top = cand.most_common()
        guess = top[0][0] if len(top) == 1 else None
        if guess == t['draw']: ok += 1
        if len(top) != 1: amb += 1
        out.append(f"{t['n']}순 정답 뽑기 {t['draw']} · 후보 {dict(cand) or '-'} → {'✓' if guess == t['draw'] else ('여럿' if len(top) > 1 else '✗')}")
    print(f"[{name}] 뽑기 맞음 {ok}/7(치 1순 뺌) · 후보 여럿 {amb}")
    print("  " + "\n  ".join(out))
