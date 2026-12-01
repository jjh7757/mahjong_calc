"""best_frames 와 같은 프레임을 '종류 맞음 = 초록' 기준으로(확신 무관) 다시 그림. 틀린 패가 있으면 알림."""
import json, sys
from collections import Counter
from PIL import Image, ImageDraw, ImageFont
import best_frames as bf  # noqa: 다시 계산(출력 무시)
font = ImageFont.truetype('arial.ttf', 30)
for good, n, k, marks in bf.cands:
    if k not in (141, 202): continue
    wrong = [nm for t, nm, ok in marks if not ok]
    im = Image.open(f'frames/r_0_156/f{k:05d}.jpg').convert('RGB'); dr = ImageDraw.Draw(im)
    for t, nm, ok in marks:
        x, y, w, hh = t['box']
        col = (0, 200, 0) if ok else (230, 0, 0)
        dr.rectangle([x, y, x + w, y + hh], outline=col, width=4)
        dr.text((x + 2, y - 34), nm, fill=col, font=font)
    y0 = max(0, min(t['box'][1] for t, _, _ in marks) - 120)
    p = f'work/best/green_{k:05d}.jpg'; im.crop((300, y0, 1920, min(1080, y0 + 520))).save(p, quality=88)
    print(p, '잡은', len(marks), '/ 정답', n, '· 틀림', wrong or '없음')
