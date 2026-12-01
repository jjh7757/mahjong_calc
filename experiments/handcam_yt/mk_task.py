from pathlib import Path
h = Path(__file__).resolve().parent
t = (h / 'task_r1.md').read_text(encoding='utf-8')
for s in 'ab':
    w = h / 'work' / f'r1_{s}'
    w.mkdir(parents=True, exist_ok=True)
    (w / 'TASK.md').write_text(t.format(frames=(h / 'frames' / 'r_0_156').as_posix(), work=w.as_posix()), encoding='utf-8')
print((h / 'work' / 'r1_a' / 'TASK.md').read_text(encoding='utf-8')[:300])
