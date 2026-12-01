import sys
from pathlib import Path
from PIL import Image
d = Path('frames/r_0_156'); out = Path('work/me'); out.mkdir(parents=True, exist_ok=True)
k = int(sys.argv[1]); box = tuple(int(v) for v in sys.argv[2:6]); s = float(sys.argv[6]) if len(sys.argv) > 6 else 2
im = Image.open(d / f'f{k:05d}.jpg').crop(box)
im = im.resize((int(im.width * s), int(im.height * s)), Image.LANCZOS)
p = out / f'c{k:05d}_{box[0]}_{box[1]}.jpg'; im.save(p, quality=92); print(p)
