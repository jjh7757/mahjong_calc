"""onnxruntime 만으로(PyTorch 안 씀) 한 판 hero 결정 추론 시간 · 프로세스 메모리 참고값. (2026-12-01, 1단계)

노트북(x86-64 Windows) 값이라 운영(ARM64 t4g.small 2코어)과 다르다 — 참고값만.
한 판 = tenhou6 한 국을 libriichi Bot 에 처음부터 끝까지 먹인 시간(인코딩 + 추론 + mjai 처리),
그중 추론만 = OrtEngine.react_batch 안의 sess.run 시간, 나머지 = 인코딩 등.

쓰기: python bench_ort.py [--threads 0 2] [--repeat 3]
결과: bench.json(--out) — 메모리는 스레드 설정마다 프로세스를 따로 띄워 잰다
"""
from __future__ import annotations

import argparse
import json
import platform
import statistics
import sys
import time
from pathlib import Path

import psutil

HERE = Path(__file__).resolve().parent
PROC = psutil.Process()


def mem():
    mi = PROC.memory_info()
    return {'rss_mb': round(mi.rss / 2**20, 1), 'peak_mb': round(getattr(mi, 'peak_wset', mi.rss) / 2**20, 1)}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--threads', type=int, nargs='+', default=[0, 2])
    ap.add_argument('--repeat', type=int, default=3)
    ap.add_argument('--assume', default='tedashi')
    ap.add_argument('--out', default='bench.json')
    a = ap.parse_args()
    out = {'machine': {'platform': platform.platform(), 'processor': platform.processor(),
                       'logical_cpus': psutil.cpu_count(), 'physical_cpus': psutil.cpu_count(logical=False)},
           'mem': {'start': mem()}}
    t0 = time.perf_counter()
    import numpy as np  # noqa: F401
    import onnxruntime as ort
    sys.path.insert(0, str(HERE.parent))
    sys.path.insert(0, str(HERE))
    import run_check as rc  # torch 는 torch_engine() 을 부를 때만 들어온다
    from ort_engine import OrtEngine
    sys.path.insert(0, str(rc.ml.MORTAL))
    from inference import Session
    out['import_sec'] = round(time.perf_counter() - t0, 3)
    out['ort_version'] = ort.__version__
    out['mem']['after_import'] = mem()

    games = []
    for t6 in sorted((HERE / 'tenhou6').glob(f'*_{a.assume}.json')):
        data = json.loads(t6.read_text(encoding='utf-8'))
        hero = int(t6.with_suffix('.log').read_text(encoding='utf-8').split('heroIndex: ')[1].split()[0])
        log = list(data['log'][0])
        if not log[2]:
            log[2] = [rc.placeholder_dora(log, hero)]
        games.append((t6.name.rsplit('_', 1)[0], hero, rc.ml.to_mjai(log, hero)))

    out['runs'] = {}
    for th in a.threads:
        t0 = time.perf_counter()
        eng = OrtEngine(str(HERE / 's42.onnx'), threads=th or None)
        load = time.perf_counter() - t0
        m_load = mem()
        per = {}
        for name, hero, events in games:
            tot, inf, nd = [], [], 0
            for _ in range(a.repeat):
                eng.infer_sec = 0.0
                s = Session(eng, hero)
                n = 0
                t1 = time.perf_counter()
                for e in events:
                    r = s.react(e)
                    if r is not None and 'meta' in r:
                        n += 1
                tot.append(time.perf_counter() - t1)
                inf.append(eng.infer_sec)
                nd = n
            tm, im = statistics.median(tot), statistics.median(inf)
            per[name] = {'decisions': nd, 'events': len(events), 'total_sec': round(tm, 4),
                         'infer_sec': round(im, 4), 'encode_other_sec': round(tm - im, 4)}
        tots = sorted(v['total_sec'] for v in per.values())
        infs = sorted(v['infer_sec'] for v in per.values())
        encs = sorted(v['encode_other_sec'] for v in per.values())
        dec = sum(v['decisions'] for v in per.values())

        def stat(xs):
            return {'median': round(statistics.median(xs), 3), 'p90': round(xs[int(0.9 * (len(xs) - 1) + 0.5)], 3),
                    'max': round(xs[-1], 3)}
        out['runs'][f'threads={th or "default"}'] = {
            'session_load_sec': round(load, 3), 'mem_after_load': m_load, 'mem_after_games': mem(),
            'games': len(per), 'decisions': dec,
            'per_game_total_sec': stat(tots), 'per_game_infer_sec': stat(infs), 'per_game_encode_other_sec': stat(encs),
            'per_decision_infer_ms': round(sum(infs) / dec * 1000, 2),
            'per_decision_total_ms': round(sum(tots) / dec * 1000, 2),
            'per_game': per}
        del eng
    out['torch_loaded'] = 'torch' in sys.modules
    out['mem']['end'] = mem()
    (HERE / a.out).write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding='utf-8')
    print(json.dumps({k: v for k, v in out.items() if k != 'runs'}, ensure_ascii=False))
    for k, v in out['runs'].items():
        print(k, {x: y for x, y in v.items() if x != 'per_game'})


if __name__ == '__main__':
    main()
