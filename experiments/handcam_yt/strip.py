import sys
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont
d = Path('frames/r_0_156'); a, b, st = int(sys.argv[1]), int(sys.argv[2]), int(sys.argv[3])
box = tuple(int(v) for v in sys.argv[4:8]); s = float(sys.argv[8]); cols = int(sys.argv[9])
ims = []
f = ImageFont.truetype('arial.ttf', 22)
for k in range(a, b + 1, st):
    im = Image.open(d / f'f{k:05d}.jpg').crop(box); im = im.resize((int(im.width * s), int(im.height * s)))
    ImageDraw.Draw(im).text((4, 4), f'#{k}', fill=(255, 0, 0), font=f); ims.append(im)
w, h = ims[0].size; rows = (len(ims) + cols - 1) // cols
out = Image.new('RGB', (w * cols, h * rows))
for i, im in enumerate(ims): out.paste(im, ((i % cols) * w, (i // cols) * h))
p = Path('work/me') / f'strip_{a}_{b}.jpg'; out.save(p, quality=88); print(p, out.size)
