"""손패 분류가 가장 잘 된 프레임 골라 겹쳐 그리기(2026-11-24). 정답 손패 상태는 model_acc 와 같은 방식(경계 ±10 뺌)."""
import json
from collections import Counter
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont
import handrow as hr
T = json.load(open('truth_r1.json', encoding='utf-8')); C = json.load(open('work/r1_c/answer.json', encoding='utf-8'))
NAME = hr.NAME
h = Counter(T['start_hand']); states = [(C['start_frame'], +h)]
for t, c in zip(T['turns'], C['turns']):
    if t.get('call'):
        h[t['call']['tile']] += 1
        for m in t['call']['meld']: h[m] -= 1
    else: h[t['draw']] += 1
    h[t['discard']] -= 1
    states.append((max(f for f in c['frames'] if f is not None), +h))
bounds = [s for s, _ in states]
cands = []
for l in open('work/det/r_0_156_s1.jsonl', encoding='utf-8'):
    d = json.loads(l); k = d['k']
    if k < bounds[0] + 10 or k > 650 or any(abs(k - b) <= 10 for b in bounds[1:]): continue
    st = [s for s in states if s[0] <= k][-1][1]
    row = hr.hand_of(d['tiles']); left = Counter(st); marks = []
    for t in row:
        nm = NAME.get(t['t'], t['t'])
        ok = left[nm] > 0
        if ok: left[nm] -= 1
        marks.append((t, nm, ok))
    good = sum(1 for t, nm, ok in marks if ok and t['c'] >= 0.8)
    cands.append((good, sum(st.values()), k, marks))
cands.sort(key=lambda x: (-x[0] / x[1], x[2]))
out = Path('work/best'); out.mkdir(parents=True, exist_ok=True)
font = ImageFont.truetype('arial.ttf', 30)
picked, last = [], -999
for good, n, k, marks in cands:
    if any(abs(k - p) < 60 for p in picked): continue
    picked.append(k)
    im = Image.open(f'frames/r_0_156/f{k:05d}.jpg').convert('RGB'); dr = ImageDraw.Draw(im)
    ys = [t['box'][1] for t, _, _ in marks] or [500]
    for t, nm, ok in marks:
        x, y, w, hh = t['box']
        col = (255, 140, 0) if t['c'] < 0.8 else (0, 200, 0) if ok else (230, 0, 0)
        dr.rectangle([x, y, x + w, y + hh], outline=col, width=4)
        dr.text((x + 2, y - 34), nm, fill=col, font=font)
    y0 = max(0, min(ys) - 120); crop = im.crop((300, y0, 1920, min(1080, y0 + 520)))
    p = out / f'best_{k:05d}_{good}of{n}.jpg'; crop.save(p, quality=88)
    print(p.name, f'확신 있게 맞음 {good}/{n} · 잡은 {len(marks)}')
    if len(picked) == 3: break
