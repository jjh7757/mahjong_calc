"""Mortal-S42 1단계 검사 — PyTorch vs onnxruntime 대조 · 변환 정확성(실제 수 ∈ 합법 마스크) · 등급 미리보기. (2026-12-01)

입력: mortal_onnx/tenhou6/<판>_<가정>.json — tool/paifu_to_tenhou6.dart(앱이 서버에 보낼 꼴) 출력 그대로.
      옆의 .log 에서 heroIndex 를 읽는다. 변환 못 한 판(.json 없음)은 .log 의 까닭을 적는다.
변환 · 실행: ../mortal_local.py 의 to_mjai · ACTION_NAMES 를 그대로 쓴다. 이 파일에서 덧댄 것(실험 쪽 고침)은 셋:
  ① 도라 표시패가 비면(패보에 기록 없음) to_mjai 가 IndexError → 임시 표시패를 넣고 판에 표시(dora_placeholder)
  ② 실제 수 찾기: 치를 low/mid/high 로 나눔 · reach_accepted 는 건너뜀 · 사건 끝의 남은 결정은
     tenhou6 결과가 hero 화료일 때만 Hora(아니면 Pass) — mortal_local.actual_of 는 끝을 늘 Hora 로 봄
  ③ hero 가 한 행동 사건마다 그 앞에 Mortal 결정이 있었는지도 셈(결정 없이 한 행동 = 어긋남)

쓰기: python run_check.py [--assume tedashi tsumogiri] [--onnx s42.onnx] [--games h3_144748 ...]
결과: games/<판>.json(판마다) · summary.json(--games 를 주면 summary_<판>.json, summary.json 은 안 건드림)
깡(12-01): 안깡 · 가깡 · 대명깡은 mortal_local.to_mjai 가 ankan · kakan · daiminkan + 영상패 tsumo + dora 로 바꾼다. 실제 수는 'Kan'.
"""
from __future__ import annotations

import argparse
import json
import math
import sys
import time
from collections import Counter
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE))
import mortal_local as ml  # noqa: E402
from ort_engine import OrtEngine  # noqa: E402

TAU = 0.1
NAME_IDX = {n: i for i, n in enumerate(ml.ACTION_NAMES)}


# ---------- ① 도라 표시패 임시값 ----------
def _norm(c: int) -> int:
    return {51: 15, 52: 25, 53: 35}.get(c, c)


def placeholder_dora(log: list, hero: int) -> int:
    """표시패 기록이 없을 때: 판 끝까지 hero 에게 보인 장수가 가장 많은 종류를 도라로 삼는 표시패.
    보인 것 = hero 배패 · 뽑은 패 + 남의 버림(60 은 같은 차례 뽑은 패로 풀어서 — 가정과 무관하게) + 남의 울기에서 손에서 낸 패.
    도라의 영향을 줄이려는 임시값일 뿐 실제 표시패가 아니다."""
    cnt = Counter()
    for t in log[4 + 3 * hero]:
        cnt[_norm(t)] += 1
    for t in log[5 + 3 * hero]:
        if isinstance(t, int):
            cnt[_norm(t)] += 1
    for p in range(4):
        if p == hero:
            continue
        takes = log[5 + 3 * p]
        for t in takes:
            if isinstance(t, str):
                _, _, tiles, called = ml.split_call(t)
                rest = list(tiles)
                rest.remove(called)
                for x in rest:
                    cnt[_norm(x)] += 1
        for i, d in enumerate(log[6 + 3 * p]):
            if isinstance(d, str):
                d = int(d[1:]) if d.startswith('r') else None
            if d == 60:
                d = takes[i] if i < len(takes) and isinstance(takes[i], int) else None
            if d:
                cnt[_norm(d)] += 1
    def indicator(dora: int) -> int:
        if dora < 40:
            n, s = dora % 10, dora // 10
            return s * 10 + (9 if n == 1 else n - 1)
        grp = [41, 42, 43, 44] if dora <= 44 else [45, 46, 47]
        return grp[(grp.index(dora) - 1) % len(grp)]
    # 표시패 종류가 이미 4장 보였으면 5장째가 되어 libriichi 가 거절한다 → 그런 후보는 건너뜀
    for dora, _ in sorted(cnt.items(), key=lambda kv: (-kv[1], kv[0])):
        if cnt[indicator(dora)] <= 3:
            return indicator(dora)
    raise ValueError('임시 표시패를 고를 수 없음')


# ---------- ② 실제 수 ----------
def _num(p: str) -> int:
    return int(p[0])


def chi_kind(pai: str, consumed: list[str]) -> str:
    c = _num(pai)
    nums = sorted(_num(x) for x in consumed)
    if c < nums[0]:
        return 'Chi(low)'
    if c > nums[1]:
        return 'Chi(high)'
    return 'Chi(mid)'


def actual_of(events: list[dict], i: int, hero: int, hero_won: bool):
    """결정 사건 i 뒤 hero 가 실제로 한 것 → (행동 이름, 행동 사건 번호 또는 None)."""
    trig = events[i]
    for j in range(i + 1, len(events)):
        e = events[j]
        t = e['type']
        if t == 'reach_accepted':
            continue
        if e.get('actor') != hero:
            if trig['type'] in ('dahai', 'kakan') and trig['actor'] != hero:
                return 'Pass', None
            continue
        if t == 'dahai':
            return e['pai'], j
        if t == 'reach':
            return 'Riichi', j
        if t == 'pon':
            return 'Pon', j
        if t in ('daiminkan', 'ankan', 'kakan'):
            return 'Kan', j
        if t == 'chi':
            return chi_kind(e['pai'], e['consumed']), j
        if t == 'tsumo':
            return 'Pass', None
        return f'?{t}', j
    return ('Hora', 'end') if hero_won else ('Pass', None)


def hero_action_events(events: list[dict], hero: int) -> list[int]:
    return [j for j, e in enumerate(events)
            if e.get('actor') == hero and e['type'] in ('dahai', 'reach', 'pon', 'chi', 'daiminkan', 'ankan', 'kakan')]


# ---------- 등급(설계서 5절, 바꾸지 말 것) ----------
def grade(q_legal: dict[str, float], act: str) -> dict:
    names = sorted(q_legal, key=lambda n: -q_legal[n])
    mx = q_legal[names[0]]
    z = sum(math.exp((v - mx) / TAU) for v in q_legal.values())
    p = {n: math.exp((v - mx) / TAU) / z for n, v in q_legal.items()}
    out = {'rank': names.index(act) + 1 if act in q_legal else None,
           'p_actual': p.get(act), 'delta': (mx - q_legal[act]) if act in q_legal else None,
           'best': names[0], 'top5': [[n, round(q_legal[n], 4), round(p[n], 4)] for n in names[:5]]}
    if act not in q_legal:
        out['grade'] = 'illegal'
    elif len(q_legal) == 1:
        out['grade'] = 'forced'
    elif names[0] == act:
        out['grade'] = 'best'
    elif p[act] >= 0.10:
        out['grade'] = 'good'
    elif out['delta'] < 0.5:
        out['grade'] = 'inaccuracy'
    elif out['delta'] < 1.5:
        out['grade'] = 'mistake'
    else:
        out['grade'] = 'blunder'
    return out


# ---------- 기록하는 PyTorch 엔진 ----------
def torch_engine():
    sys.path.insert(0, str(ml.MORTAL))
    from inference import load_engine
    eng = load_engine('cpu')
    orig = eng.react_batch
    eng.calls = []

    def rec(obs, masks, invisible):
        a, q, m, g = orig(obs, masks, invisible)
        for k in range(len(obs)):
            eng.calls.append((np.array(obs[k], dtype=np.float32), np.array(masks[k], dtype=bool),
                              np.array(q[k], dtype=np.float32)))
        return a, q, m, g
    eng.react_batch = rec
    return eng


def replay(engine, events: list[dict], hero: int):
    """Session 으로 사건을 먹이고, meta 가 나온 사건 번호 · meta · 걸린 시간을 돌려준다."""
    from inference import Session
    s = Session(engine, hero)
    out, calls = [], []
    t0 = time.perf_counter()
    for i, e in enumerate(events):
        n0 = len(engine.calls)
        r = s.react(e)
        new = engine.calls[n0:]
        if r is not None and 'meta' in r:
            # 안깡 · 가깡이 되는 자리면 libriichi 가 [깡 고르기 관측, 본 관측] 둘을 한 배치로 보낸다(mortal.rs set_scene).
            # meta 의 Q 는 본 관측(배치 마지막) 것.
            assert 1 <= len(new) <= 2, (i, len(new))
            out.append((i, r['meta']))
            calls.append(new[-1])
        else:
            assert not new, (i, len(new))
    sec = time.perf_counter() - t0
    return out, calls, sec


def run_game(name: str, t6: Path, eng_t, eng_o, ort_sess) -> dict:
    data = json.loads(t6.read_text(encoding='utf-8'))
    hero = int(t6.with_suffix('.log').read_text(encoding='utf-8').split('heroIndex: ')[1].split()[0])
    res = {'tenhou6': t6.name, 'hero_tenhou_seat': hero, 'kyoku': []}
    for log in data['log']:
        k = {'dora_placeholder': None}
        if not log[2]:
            ind = placeholder_dora(log, hero)
            log = list(log)
            log[2] = [ind]
            k['dora_placeholder'] = ml.tile(ind)
        result = log[16] if len(log) > 16 else None
        hero_won = bool(result and result[0] == '和了' and any(
            result[w][0] == hero for w in range(2, len(result), 2)))
        k['result'] = result[0] if result else None
        k['hero_won'] = hero_won
        try:
            events = ml.to_mjai(log, hero)
        except Exception as ex:  # noqa: BLE001
            k['error'] = f'to_mjai: {ex}'
            res['kyoku'].append(k)
            continue
        try:
            dec_t, calls_t, sec_t = replay(eng_t, events, hero)
            dec_o, calls_o, sec_o = replay(eng_o, events, hero)
        except Exception as ex:  # noqa: BLE001
            k['error'] = f'libriichi: {str(ex).splitlines()[0]}'
            res['kyoku'].append(k)
            continue
        assert [i for i, _ in dec_t] == [i for i, _ in dec_o]
        # 배치로도 한 번(서버가 한 판을 묶어 돌릴 때)
        O = np.stack([c[0] for c in calls_t])
        M = np.stack([c[1] for c in calls_t])
        tb = time.perf_counter()
        Qb = ort_sess.run(['q'], {'obs': O, 'mask': M})[0]
        sec_batch = time.perf_counter() - tb
        rows, covered = [], set()
        for n, ((i, meta), ct, co) in enumerate(zip(dec_t, calls_t, calls_o)):
            ot, mt, qt = ct
            oo, mo, qo = co
            assert np.array_equal(ot, oo) and np.array_equal(mt, mo), f'{name} 결정 {n}: 관측이 다름'
            bits = meta['mask_bits']
            assert all(bool(bits >> a & 1) == bool(mt[a]) for a in range(46))
            legal = [a for a in range(46) if mt[a]]
            d1 = float(np.max(np.abs(qt[legal] - qo[legal])))
            d2 = float(np.max(np.abs(qt[legal] - Qb[n][legal])))
            top_same = int(np.argmax(qt)) == int(np.argmax(qo)) == int(np.argmax(Qb[n]))
            act, j = actual_of(events, i, hero, hero_won)
            if j is not None and j != 'end':
                covered.add(j)
            q_legal = {ml.ACTION_NAMES[a]: float(qt[a]) for a in legal}
            g = grade(q_legal, act)
            e = events[i]
            rows.append({'n': n + 1, 'event': i, 'trigger': f"{e['type']}:{e.get('actor')}:{e.get('pai', '')}",
                         'actual': act, 'legal': act in q_legal, 'n_legal': len(legal),
                         'shanten': meta.get('shanten'), 'at_furiten': meta.get('at_furiten'), **g,
                         'ort_maxdiff_loop': d1, 'ort_maxdiff_batch': d2, 'top1_same': top_same})
        missed = [j for j in hero_action_events(events, hero) if j not in covered]
        hora_rows = [r for r in rows if r['actual'] == 'Hora']
        k.update({
            'n_events': len(events), 'decisions': rows,
            'hero_actions_without_decision': [
                {'event': j, 'what': f"{events[j]['type']}:{events[j].get('pai', '')}"} for j in missed],
            'hero_won_but_no_hora_decision': hero_won and not hora_rows,
            'sec_replay_torch': sec_t, 'sec_replay_ort': sec_o, 'sec_ort_batch': sec_batch,
        })
        res['kyoku'].append(k)
    return res


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--assume', nargs='+', default=['tedashi', 'tsumogiri'])
    ap.add_argument('--onnx', default=str(HERE / 's42.onnx'))
    ap.add_argument('--games', nargs='+', help='이 판들만(예 h3_144748). 주면 요약은 summary_<판>.json 에 따로 씀(summary.json 은 그대로)')
    a = ap.parse_args()
    eng_t = torch_engine()
    eng_o = OrtEngine(a.onnx, record=True)
    import onnxruntime as ort
    ort_sess = ort.InferenceSession(a.onnx, providers=['CPUExecutionProvider'])
    t6dir = HERE / 'tenhou6'
    names = sorted({p.name.rsplit('_', 1)[0] for p in t6dir.glob('*.log')})
    if a.games:
        missing = [g for g in a.games if g not in names]
        assert not missing, f'tenhou6 에 없는 판: {missing}'
        names = [n for n in names if n in a.games]
    summary_path = HERE / ('summary.json' if not a.games else f"summary_{'_'.join(names)}.json")
    (HERE / 'games').mkdir(exist_ok=True)
    summary = {'assumptions': {}, 'games': names}
    for u in a.assume:
        S = {'converted': [], 'conversion_failed': {}, 'errors': {}, 'decisions': 0, 'legal': 0,
             'illegal': [], 'actions_without_decision': [], 'hora_missing': [],
             'ort_maxdiff_loop': 0.0, 'ort_maxdiff_batch': 0.0, 'top1_same': 0,
             'grades': Counter(), 'grades_dora_known': Counter(), 'per_game': {}}
        for name in names:
            t6 = t6dir / f'{name}_{u}.json'
            gpath = HERE / 'games' / f'{name}.json'
            gres = json.loads(gpath.read_text(encoding='utf-8')) if gpath.exists() else {'game': name}
            if not t6.exists():
                why = (t6dir / f'{name}_{u}.log').read_text(encoding='utf-8').strip()
                S['conversion_failed'][name] = why
                gres[u] = {'conversion_failed': why}
                gpath.write_text(json.dumps(gres, ensure_ascii=False, indent=1), encoding='utf-8')
                continue
            r = run_game(name, t6, eng_t, eng_o, ort_sess)
            gres[u] = r
            gpath.write_text(json.dumps(gres, ensure_ascii=False, indent=1), encoding='utf-8')
            S['converted'].append(name)
            gc = Counter()
            for k in r['kyoku']:
                if 'error' in k:
                    S['errors'][name] = k['error']
                    continue
                for row in k['decisions']:
                    S['decisions'] += 1
                    S['legal'] += row['legal']
                    if not row['legal']:
                        S['illegal'].append({'game': name, **{x: row[x] for x in ('n', 'trigger', 'actual', 'top5')}})
                    S['ort_maxdiff_loop'] = max(S['ort_maxdiff_loop'], row['ort_maxdiff_loop'])
                    S['ort_maxdiff_batch'] = max(S['ort_maxdiff_batch'], row['ort_maxdiff_batch'])
                    S['top1_same'] += row['top1_same']
                    S['grades'][row['grade']] += 1
                    if not k['dora_placeholder']:
                        S['grades_dora_known'][row['grade']] += 1
                    gc[row['grade']] += 1
                for m in k['hero_actions_without_decision']:
                    S['actions_without_decision'].append({'game': name, **m})
                if k['hero_won_but_no_hora_decision']:
                    S['hora_missing'].append(name)
                S['per_game'][name] = {'decisions': len(k['decisions']), 'dora_placeholder': k['dora_placeholder'],
                                       'result': k['result'], 'hero_won': k['hero_won'], 'grades': dict(gc),
                                       'sec_replay_ort': round(k['sec_replay_ort'], 3),
                                       'sec_replay_torch': round(k['sec_replay_torch'], 3)}
            print(u, name, S['per_game'].get(name), S['errors'].get(name, ''), flush=True)
        S['grades'] = dict(S['grades'])
        S['grades_dora_known'] = dict(S['grades_dora_known'])
        # 합격 기준(재기 전에 정함): ONNX 최대 차 < 1e-3 · 1위 일치 100% · 실제 수 합법 100%
        S['criteria'] = {
            'onnx_maxdiff': {'value': max(S['ort_maxdiff_loop'], S['ort_maxdiff_batch']), 'limit': 1e-3,
                             'pass': max(S['ort_maxdiff_loop'], S['ort_maxdiff_batch']) < 1e-3},
            'top1_agree': {'value': f"{S['top1_same']}/{S['decisions']}", 'pass': S['top1_same'] == S['decisions']},
            'legal': {'value': f"{S['legal']}/{S['decisions']}",
                      'pass': S['legal'] == S['decisions'] and not S['actions_without_decision']
                      and not S['conversion_failed'] and not S['errors']},
        }
        summary['assumptions'][u] = S
    summary_path.write_text(json.dumps(summary, ensure_ascii=False, indent=1), encoding='utf-8')
    for u, S in summary['assumptions'].items():
        print(f"[{u}] 판 {len(S['converted'])} · 변환 실패 {len(S['conversion_failed'])} · 오류 {len(S['errors'])} · "
              f"결정 {S['decisions']} · 합법 {S['legal']} · 결정 없는 행동 {len(S['actions_without_decision'])} · "
              f"ONNX 최대차 loop {S['ort_maxdiff_loop']:.2e} batch {S['ort_maxdiff_batch']:.2e} · "
              f"1위 같음 {S['top1_same']}/{S['decisions']} · 등급 {S['grades']}")


if __name__ == '__main__':
    main()
