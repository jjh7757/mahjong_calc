"""Mortal-S42 와 mahjong-helper 이식 엔진을 천봉 판으로 크게 비교 (설계서 docs/mortal_vs_engine_tenhou_design_1201.md 5절 1단계).

새로 돌리는 것은 없다 — mxfit 의 맞붙인 줄(joined)과 천봉 패보(보이는 장수 · 뒤 차례 추적용 재구성)를 읽기만 한다.

  python -X utf8 compare.py --part dev     # 개발 200판(results/mxfit/stage1/joined.jsonl.gz, split.log_path)
  python -X utf8 compare.py --part test    # 시험 400판 = 시험 200판(mxfit stage2 joined) + 새 시험 599판 ID 순 앞 200판
                                           #   (pushfold/test2_joined.jsonl.gz), 패보는 split.test200_path · test599_path
                                           # — 설계서 7절에 값을 얼린 뒤 한 번만. 1단계에서는 돌리지 않는다.
                                           #   stage3 joined 에는 S42 가 없어 쓰지 않는다(12-01).
  python -X utf8 compare.py --part dev --extra   # 덧셈(12-01): 갈린 차례를 수패·수패 / 자패·수패 / 자패·자패로 나눈
                                           #   f1 ~ f6 · 갈린 차례 나눔 → report_extra.md · .json(본 보고서는 안 씀)

결과: experiments/paifu_review/results/mortal_vs_engine/<part>/ 에 report.md · report.json · diverge_rows.jsonl.

정의(설계서 2 · 3절 그대로)
- 주 묶음: 자기 리치 뒤 아님 · 후보 패 종류 ≥ 2 · S42 결정 있음. 울기 뒤 차례도 넣고 따로 한 줄. 최선 비교는 패 종류(적5 접음).
- Mortal 최선 m = s42Discard, 엔진 최선 e = mhBest, 실제 a = actual.
- 등급: 판독 서버 app/mortal_review.py 의 grade() 를 글자 그대로 베낌(아래 BEGIN/END COPY, 실행 때 서버 소스와 글자 비교).
  합법 Q = s42.q 전부(적5 따로; 리치가 합법이면 s42.q 에 'Riichi' 가 이미 들어 있음 · 안깡 · 가깡이 되면 'Kan' 도 있음 —
  서버 review_kyoku 의 q_legal 과 같은 꼴). s42.reachQ 는 리치 선언 뒤 버림 결정의 Q(dict)라 합법 Q 에 더하지 않는다.
  실제 행동 = riichiDeclared 면 'Riichi', 아니면 실제 버린 패의 mjai 이름(actualRed 면 '5mr' 등).
- 보이는 장수: hero 시점의 모든 강(울어 간 패도 한 번) · 울기의 나머지 패(consumed) · 도라 표시패. 자기 손(숨긴 패)은 뺌.
  패보 재구성은 mortal_local.to_mjai 를 그대로 쓰고, 열쇠 (game, kyoku, seat, k) 는 tool/tenhou6_features.dart kyokuSeatRows
  와 같게 매긴다(kyoku = 판 안 국 번호, 깡 든 국 건너뜀, k = 그 국 hero 버림 번호 — 자기 리치 뒤 버림 포함).
- 4절 다듬을 거리는 후보 값마다 숫자만 낸다(고르지 않음).
"""
from __future__ import annotations

import argparse
import gzip
import inspect
import json
import math
import re
import subprocess
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
PR = ROOT / 'experiments' / 'paifu_review'
sys.path.insert(0, str(PR))
sys.path.insert(0, str(PR / 'mxfit'))
from mortal_local import to_mjai  # noqa: E402
import split  # noqa: E402

SERVER_REVIEW = Path(r'C:\Users\jjh7757\dev\mahjong-recognizer-mortal\app\mortal_review.py')
MXFIT = PR / 'results' / 'mxfit'
STAGE1 = MXFIT / 'stage1' / 'joined.jsonl.gz'
STAGE2 = MXFIT / 'stage2' / 'joined.jsonl.gz'
PUSHFOLD_TEST2 = PR / 'results' / 'pushfold' / 'test2_joined.jsonl.gz'   # 새 시험 599판 앞 200판 + S42
N_TEST599_HEAD = 200
OUT_ROOT = PR / 'results' / 'mortal_vs_engine'
ENGINE_CHECK_DIR = OUT_ROOT / 'enginecheck'
FIXTURE_GLOB = 'test/fixtures/mortal*/*.json'

SEED = 20261201
NB = 1000
STORE_MATCH = (113, 185)      # 매장 185차례 중 s42 == mh 최선(metrics 16-23)
STORE_MB = (13, 56)           # 매장 Mortal mistake · blunder 56 중 mhBest == actual 13
STORE_MB_TIE = (8, 13)        # 그 13 중 엔진 숫자 사실상 동률 8
B2_REF = (50720, 81229)       # mxfit stage1 baseline_dev200.md B2 주 묶음(울기 뒤 뺌)

HON = {'E': '1z', 'S': '2z', 'W': '3z', 'N': '4z', 'P': '5z', 'F': '6z', 'C': '7z'}
HON_INV = {v: k for k, v in HON.items()}
REQ_ROW = ('game', 'kyoku', 'seat', 'k', 'actual', 'actualRed', 'junme', 'afterCall', 'afterRiichi', 'riichiDeclared',
           'riskSeats', 'riichiSeats', 'shantenBefore', 'mhBest', 'candidates', 's42', 'heroMelds')
REQ_CAND = ('tile', 'n', 'b0Shanten', 'b0Ukeire', 'risk', 'safeAll', 'dora', 'red', 'yakuhai', 'roundPoint', 'honor',
            'terminal', 'guestWind', 'shanten', 'waits')
REQ_S42 = ('q', 'reachQ', 'topAction', 's42Discard', 'actualRiichi')

# ---------------------------------------------------------------- BEGIN COPY constants (server app/mortal_review.py 38~43 줄)
TAU = 0.1
GOOD_P = 0.10          # p ≥ 10% 면 good(1위가 아닐 때)
MISTAKE_DELTA = 0.5    # p < 10% 이고 Δ < 0.5 면 inaccuracy
BLUNDER_DELTA = 1.5    # 0.5 ≤ Δ < 1.5 mistake, Δ ≥ 1.5 blunder
GRADES = ("best", "good", "inaccuracy", "mistake", "blunder", "forced", "rule_violation")
GRADE_RULE = {"tau": TAU, "good_p": GOOD_P, "mistake_delta": MISTAKE_DELTA, "blunder_delta": BLUNDER_DELTA}
# ---------------------------------------------------------------- END COPY constants


def grade(q_legal: dict[str, float], act: str) -> dict:
    """합법 행동의 Q → 등급 · Δ · p. 합법수 1개 = forced, 실제 수가 합법 밖 = rule_violation(후리텐 론 등)."""
    names = sorted(q_legal, key=lambda n: -q_legal[n])
    mx = q_legal[names[0]]
    z = sum(math.exp((v - mx) / TAU) for v in q_legal.values())
    p = {n: math.exp((v - mx) / TAU) / z for n, v in q_legal.items()}
    legal = act in q_legal
    out = {"best": names[0],
           "top": [[n, round(q_legal[n], 4), round(p[n], 4)] for n in names[:5]],
           "delta": (mx - q_legal[act]) if legal else None,
           "p_actual": p[act] if legal else None,
           "rank": names.index(act) + 1 if legal else None}
    if not legal:
        out["grade"] = "rule_violation"
    elif len(q_legal) == 1:
        out["grade"] = "forced"
    elif names[0] == act:
        out["grade"] = "best"
    elif p[act] >= GOOD_P:
        out["grade"] = "good"
    elif out["delta"] < MISTAKE_DELTA:
        out["grade"] = "inaccuracy"
    elif out["delta"] < BLUNDER_DELTA:
        out["grade"] = "mistake"
    else:
        out["grade"] = "blunder"
    return out


# ---------------------------------------------------------------- 패 코드

def kind_of_mjai(n: str) -> str:
    """mjai 패 이름 → 우리 코드(적5 접음)."""
    return HON[n] if n in HON else n[:2]


def mjai_name(kind: str, red: bool) -> str:
    if kind in HON_INV:
        return HON_INV[kind]
    return kind + ('r' if red else '')


def kidx(kind: str) -> int:
    n, s = int(kind[0]), kind[1]
    return {'m': 0, 'p': 9, 's': 18, 'z': 27}[s] + n - 1


def is_honor(kind: str) -> bool:
    return kind[1] == 'z'


def is_yaochu(i: int) -> bool:
    return i >= 27 or i % 9 in (0, 8)


# ---------------------------------------------------------------- 1. 등급 함수 같음 확인

def _block(text: str, start: str, end_pred) -> str:
    lines = text.splitlines()
    i0 = next(i for i, l in enumerate(lines) if l.startswith(start))
    out = []
    for l in lines[i0:]:
        out.append(l)
        if end_pred(l):
            break
    return '\n'.join(out)


def check_grade_source() -> dict:
    srv = SERVER_REVIEW.read_text(encoding='utf-8')
    mine = Path(__file__).read_text(encoding='utf-8')
    srv_g = _block(srv, 'def grade(', lambda l: l == '    return out')
    my_g = inspect.getsource(grade).rstrip('\n')
    srv_c = _block(srv, 'TAU = ', lambda l: l.startswith('GRADE_RULE'))
    my_c = _block(mine, 'TAU = ', lambda l: l.startswith('GRADE_RULE'))
    res = {'server_file': str(SERVER_REVIEW), 'grade_same': srv_g == my_g, 'constants_same': srv_c == my_c}
    try:  # 서버 저장소 HEAD · 저장소 상태(읽기만)
        res['server_head'] = subprocess.run(['git', '-C', str(SERVER_REVIEW.parents[1]), 'rev-parse', 'HEAD'],
                                            capture_output=True, text=True).stdout.strip()
        res['server_file_dirty'] = bool(subprocess.run(
            ['git', '-C', str(SERVER_REVIEW.parents[1]), 'status', '--short', '--', 'app/mortal_review.py'],
            capture_output=True, text=True).stdout.strip())
    except OSError:
        pass
    if not (res['grade_same'] and res['constants_same']):
        raise SystemExit(f'등급 함수가 서버와 다름: {res}')
    return res


def check_grade_fixtures() -> dict:
    """매장 녹음 응답: top 에 모든 합법 Q 가 있는 결정(n_legal == len(top))은 Q(소수 4자리)로 다시 매겨 같은지,
    그 밖은 실제 수가 top 안에 있을 때 top 만으로 다시 매긴 근사(참고)."""
    full = Counter()
    approx = Counter()
    bad = []
    for p in sorted(ROOT.glob(FIXTURE_GLOB)):
        d = json.loads(p.read_text(encoding='utf-8'))
        resp = d.get('response') if isinstance(d, dict) else None
        if not isinstance(resp, dict) or not resp.get('decisions'):
            continue
        assert resp.get('grade_rule') == GRADE_RULE, (p, resp.get('grade_rule'))
        for x in resp['decisions']:
            q = {n: v for n, v, _p in x['top']}
            if x['n_legal'] == len(x['top']):
                g = grade(q, x['actual'])
                ok = g['grade'] == x['grade'] and g['best'] == x['best']
                full['same' if ok else 'diff'] += 1
                if not ok:
                    bad.append({'file': p.name, 'n': x['n'], 'rec': x['grade'], 'mine': g['grade']})
            elif x['actual'] in q:
                g = grade(q, x['actual'])
                approx['same' if g['grade'] == x['grade'] else 'diff'] += 1
            else:
                approx['actualNotInTop'] += 1
    return {'fullLegal': dict(full), 'fullLegalBad': bad[:20], 'top5Approx': dict(approx)}


# ---------------------------------------------------------------- 자료 읽기

def read_gz_rows(path: Path, keep: set[str]) -> list[dict]:
    out = []
    with gzip.open(path, 'rt', encoding='utf-8') as f:
        for line in f:
            if not line.strip():
                continue
            r = json.loads(line)
            if r['game'] in keep:
                out.append(r)
    return out


def check_fields(rows: list[dict], label: str) -> None:
    for i, r in enumerate(rows):
        miss = [k for k in REQ_ROW if k not in r]
        if not miss and isinstance(r['s42'], dict):
            miss += ['s42.' + k for k in REQ_S42 if k not in r['s42']]
        elif not miss and r['s42'] is not None:  # None 은 'S42 결정 없음' 으로 주 묶음에서 빠지고 수가 보고된다
            miss.append('s42(dict 아님)')
        if not miss:
            for c in r['candidates']:
                m2 = ['cand.' + k for k in REQ_CAND if k not in c]
                if m2:
                    miss += m2
                    break
        if miss:
            raise SystemExit(f'{label} {i}번째 줄({r.get("game")}, {r.get("kyoku")}, {r.get("seat")}, {r.get("k")}): '
                             f'없는 칸 {miss} — 멈춤')


def load_part(part: str):
    """→ (rows, games, log_opener). 시험 판 파일은 test 일 때만 연다."""
    if part == 'dev':
        games = split.dev_games()
        keep = set(games)
        rows = read_gz_rows(STAGE1, keep)
        opener = split.log_path
        check_fields(rows, 'stage1')
    elif part == 'test':
        # 시험 400판 = 시험 200판(stage2) + 새 시험 599판의 ID 순 앞 200판(pushfold test2, S42 맞붙임).
        # stage3 joined 에는 S42 가 없어 쓰지 않는다(12-01 지시).
        t200 = split.test200_games()
        t599a = split.test599_games()[:N_TEST599_HEAD]
        games = sorted(set(t200) | set(t599a))
        keep = set(games)
        assert len(games) == len(t200) + len(t599a) and not (keep & set(split.dev_games()))
        rows = []
        for label, path, want in (('stage2', STAGE2, set(t200)), ('pushfold test2', PUSHFOLD_TEST2, set(t599a))):
            rs = read_gz_rows(path, want)
            check_fields(rs, label)
            n_games = len({r['game'] for r in rs})
            print(f'{label}: {path.name} 줄 {len(rs)} · 판 {n_games}/{len(want)}')
            rows += rs
        t200s = set(t200)

        def opener(g: str) -> Path:
            return split.test200_path(g) if g in t200s else split.test599_path(g)
    else:
        raise SystemExit(f'모르는 part {part}')
    seen = sorted({r['game'] for r in rows})
    keys = Counter((r['game'], r['kyoku'], r['seat'], r['k']) for r in rows)
    dup = sum(1 for v in keys.values() if v > 1)
    if dup:
        raise SystemExit(f'같은 열쇠가 겹친 줄 {dup}')
    return rows, games, seen, opener


# ---------------------------------------------------------------- 패보 재구성

def has_kan(log: list) -> bool:
    for p in range(4):
        if any(isinstance(t, str) and 'm' in t for t in log[5 + 3 * p]):
            return True
        if any(isinstance(d, str) and ('a' in d or 'k' in d) for d in log[6 + 3 * p]):
            return True
    return False


def replay(log: list, hero: int) -> list[dict]:
    """hero 버림마다(자기 리치 뒤 포함) 그 버림 직전의 상태."""
    ev = to_mjai(log, hero)
    vis = [0] * 34
    hand = [0] * 34
    melds: list[list[int]] = []
    declared, accepted = set(), set()
    hero_after_riichi = False
    reach_pending = False
    last_hero = None
    snaps = []
    for e in ev:
        t = e['type']
        a = e.get('actor')
        if t == 'start_kyoku':
            vis[kidx(kind_of_mjai(e['dora_marker']))] += 1
            for x in e['tehais'][hero]:
                hand[kidx(kind_of_mjai(x))] += 1
        elif t == 'dora':
            vis[kidx(kind_of_mjai(e['dora_marker']))] += 1
        elif t == 'tsumo':
            if a == hero:
                hand[kidx(kind_of_mjai(e['pai']))] += 1
                last_hero = 'tsumo'
        elif t == 'reach':
            declared.add(a)
            if a == hero:
                reach_pending = True
        elif t == 'reach_accepted':
            accepted.add(a)
        elif t == 'dahai':
            ki = kidx(kind_of_mjai(e['pai']))
            if a == hero:
                snaps.append({'k': len(snaps), 'pai': e['pai'], 'kind': kind_of_mjai(e['pai']), 'vis': vis.copy(),
                              'hand': hand.copy(), 'melds': [m[:] for m in melds],
                              'decl': sorted(declared - {hero}), 'acc': sorted(accepted - {hero}),
                              'afterOwnRiichi': hero_after_riichi, 'riichiDecl': reach_pending,
                              'afterCall': last_hero == 'call'})
                hand[ki] -= 1
                if hand[ki] < 0:
                    raise ValueError('손에 없는 패를 버림')
                if reach_pending:
                    hero_after_riichi = True
                    reach_pending = False
            vis[ki] += 1
        elif t in ('chi', 'pon'):
            cons = [kidx(kind_of_mjai(x)) for x in e['consumed']]
            for c in cons:
                vis[c] += 1
            if a == hero:
                for c in cons:
                    hand[c] -= 1
                melds.append(cons + [kidx(kind_of_mjai(e['pai']))])
                last_hero = 'call'
        elif t in ('daiminkan', 'ankan', 'kakan'):
            raise ValueError('깡 국은 건너뛰어야 함')
    return snaps


def build_snaps(games: list[str], opener) -> tuple[dict, dict]:
    snaps = {}
    stat = Counter()
    for g in games:
        logs = json.loads(Path(opener(g)).read_text(encoding='utf-8'))['log']
        for ki, log in enumerate(logs):
            if has_kan(log):
                stat['kanKyoku'] += 1
                continue
            stat['kyoku'] += 1
            for seat in range(4):
                try:
                    snaps[(g, ki, seat)] = replay(log, seat)
                except (ValueError, IndexError, KeyError) as ex:
                    stat['replayError'] += 1
                    stat['err:' + str(ex)[:40]] += 1
    return snaps, dict(stat)


# ---------------------------------------------------------------- 정의

def safe_honor(kind: str, cand: dict, vis: list[int], threat: bool, thr: int, mode: str) -> bool:
    """안전 자패: 자패 · 손에 1장 · ((ㄱ) 보이는 같은 패 ≥ thr 또는 (ㄴ) 위협 있는 차례에서 safeAll(또는 위험 < 1%))."""
    if not is_honor(kind) or cand['n'] != 1:
        return False
    if vis[kidx(kind)] >= thr:
        return True
    if threat:
        return bool(cand['safeAll']) if mode == 'safeAll' else cand['risk'] < 1.0
    return False


SAFE_DEFS = [(thr, mode) for thr in (1, 2, 3) for mode in ('safeAll', 'risk<1%')]
DEFAULT_DEF = (2, 'safeAll')


def def_name(d) -> str:
    return f'보이는≥{d[0]}·{d[1]}'


def track(seq: list[dict], k0: int, hkind: str) -> tuple[str, str]:
    """k0 뒤 같은 국 hero 버림에서 H 종류의 끝 → (기본, 자기 리치 뒤도 버림으로 셈).
    u1 = 남이 리치한 뒤 버림 · u2 = 남 리치 없을 때 버림 · u3 = 국 끝까지 안 버림(기본에서는 자기 리치 뒤 버림도 u3)."""
    for s in seq[k0 + 1:]:
        if s['kind'] != hkind:
            continue
        cls = 'u1' if s['riichiOthers'] else 'u2'
        return ('u3' if s['afterOwnRiichi'] else cls), cls
    return 'u3', 'u3'


def hand_after(hand: list[int], x: str) -> list[int]:
    h = hand[:]
    h[kidx(x)] -= 1
    assert h[kidx(x)] >= 0
    return h


def f1_suit_only(h: list[int]) -> int:
    """f1 변형(12-01 덧셈): 자패를 빼고 한 수트 장수 최댓값(숨긴 손)."""
    return max(sum(h[s * 9:(s + 1) * 9]) for s in range(3))


def f1(h: list[int], melds: list[list[int]], with_melds: bool) -> int:
    c = h[:]
    if with_melds:
        for m in melds:
            for t in m:
                c[t] += 1
    hon = sum(c[27:])
    return max(sum(c[s * 9:(s + 1) * 9]) + hon for s in range(3))


def f2(h: list[int]) -> int:
    return sum(v for i, v in enumerate(h) if is_yaochu(i))


def f5(h: list[int], melds: list[list[int]], mode: str, with_melds: bool) -> int:
    c = h[:]
    if with_melds:
        for m in melds:
            for t in m:
                c[t] += 1
    best = 0
    for s in range(3):
        n = 0
        for b in range(3):
            kinds = sum(1 for j in range(3) if c[s * 9 + b * 3 + j] > 0)
            if (mode == 'ge2' and kinds >= 2) or (mode == 'ge1' and kinds >= 1) or (mode == 'eq3' and kinds == 3):
                n += 1
        best = max(best, n)
    return best


def breaks_yakuhai_pair(x: str, cand: dict, mode: str) -> bool:
    if not is_honor(x) or cand['n'] < 2:
        return False
    if mode == 'yakuhai':
        return cand['yakuhai'] > 0
    if mode == 'dragons':
        return x in ('5z', '6z', '7z')
    return True  # 'allHonor'


def loses_dora(x: str, cand: dict, red_discard: bool) -> bool:
    return cand['dora'] > 0 or red_discard


def cmp_feature(vm, ve, higher_keeps: bool) -> str | None:
    """'M' = Mortal 쪽이 더 지킴, 'E' = 엔진 쪽, None = 같음."""
    if vm == ve:
        return None
    return ('M' if vm > ve else 'E') if higher_keeps else ('M' if vm < ve else 'E')


FEATS_DEFAULT = ('f1', 'f2', 'f3', 'f4', 'f5')
FEAT_VARIANTS = {
    'f1': ['concealed', 'withMelds', 'suitOnly'],
    'f3': ['yakuhai', 'dragons', 'allHonor'],
    'f5': ['ge2', 'ge1', 'eq3', 'ge2+withMelds'],
}


def features(r: dict, snap: dict, m: str, e: str, cand: dict) -> dict:
    """특징 값(m · e)과 M/E. 기본 = f1 concealed · f3 yakuhai · f5 ge2."""
    hand = snap['hand']
    melds = snap['melds']
    hm, he = hand_after(hand, m), hand_after(hand, e)
    q = r['s42']['q']
    # Mortal 이 적5 를 버리나: 그 종류로 접히는 이름 중 Q 가 큰 것이 'r' 로 끝남
    names = [n for n in q if n not in ('Riichi', 'Kan', 'Hora', 'Ryukyoku', 'Pass') and kind_of_mjai(n) == m]
    m_red = bool(names) and max(names, key=lambda n: q[n]).endswith('r')
    e_red = bool(cand[e]['red']) and cand[e]['n'] == 1
    v = {}
    v['f1'] = {'concealed': (f1(hm, melds, False), f1(he, melds, False)),
               'withMelds': (f1(hm, melds, True), f1(he, melds, True)),
               'suitOnly': (f1_suit_only(hm), f1_suit_only(he))}
    v['f2'] = {'default': (f2(hm), f2(he))}
    v['f3'] = {md: (breaks_yakuhai_pair(m, cand[m], md), breaks_yakuhai_pair(e, cand[e], md))
               for md in FEAT_VARIANTS['f3']}
    v['f4'] = {'default': (loses_dora(m, cand[m], m_red), loses_dora(e, cand[e], e_red))}
    v['f5'] = {'ge2': (f5(hm, melds, 'ge2', False), f5(he, melds, 'ge2', False)),
               'ge1': (f5(hm, melds, 'ge1', False), f5(he, melds, 'ge1', False)),
               'eq3': (f5(hm, melds, 'eq3', False), f5(he, melds, 'eq3', False)),
               'ge2+withMelds': (f5(hm, melds, 'ge2', True), f5(he, melds, 'ge2', True))}
    v['f6'] = {'default': (cand[m]['roundPoint'], cand[e]['roundPoint'])}
    res = {}
    for f, var in v.items():
        for name, (a, b) in var.items():
            if f in ('f1', 'f5', 'f6'):
                res[(f, name)] = cmp_feature(a, b, True)
            elif f == 'f2':
                res[(f, name)] = cmp_feature(a, b, False)
            else:  # f3 · f4: 깨거나 잃는 쪽이 짐 → 값 True 가 나쁨
                res[(f, name)] = cmp_feature(int(a), int(b), False)
    return {'values': v, 'cmp': res}


DEFAULT_FEAT_KEY = {'f1': ('f1', 'concealed'), 'f2': ('f2', 'default'), 'f3': ('f3', 'yakuhai'),
                    'f4': ('f4', 'default'), 'f5': ('f5', 'ge2'), 'f6': ('f6', 'default')}

# 설계서 7절(얼린 값): (나) 판정 묶음 — f1 · f2 · f5 는 두 후보 모두 수패인 갈림, f3 · f4 는 갈린 차례 전체.
FROZEN_FEATS = {'f1': ('(i) 둘 다 수패', 'f1:concealed'), 'f2': ('(i) 둘 다 수패', 'f2:default'),
                'f3': ('전체', 'f3:yakuhai'), 'f4': ('전체', 'f4:default'), 'f5': ('(i) 둘 다 수패', 'f5:ge2')}


def both_number(x: dict) -> bool:
    return not is_honor(x['m']) and not is_honor(x['e'])


def featM_frozen(x: dict) -> bool:
    """갈린 차례 나눔의 '(나) 특징 M'(7절 판정 묶음 기준): 둘 다 수패면 f1 · f2 · f5 · f3 · f4, 아니면 f3 · f4 중 하나라도 M."""
    fs = ('f1', 'f2', 'f3', 'f4', 'f5') if both_number(x) else ('f3', 'f4')
    return any(x['feat']['cmp'][DEFAULT_FEAT_KEY[f]] == 'M' for f in fs)


# ---------------------------------------------------------------- 부트스트랩

class Boot:
    def __init__(self, games: list[str]):
        self.games = games
        self.gi = {g: i for i, g in enumerate(games)}
        rng = np.random.default_rng(SEED)
        G = len(games)
        idx = rng.integers(0, G, (NB, G))
        self.C = np.zeros((NB, G))
        for b in range(NB):
            self.C[b] = np.bincount(idx[b], minlength=G)

    def vec(self, items, fn) -> np.ndarray:
        v = np.zeros(len(self.games))
        for it in items:
            v[self.gi[it['game']]] += fn(it)
        return v

    def ratio(self, items, num_fn, den_fn=lambda it: 1) -> dict:
        n, d = self.vec(items, num_fn), self.vec(items, den_fn)
        return self._ratio(n, d)

    def _ratio(self, n, d) -> dict:
        N, D = n.sum(), d.sum()
        out = {'num': int(N), 'den': int(D), 'rate': (N / D) if D else None, 'ci': None}
        if D:
            with np.errstate(invalid='ignore', divide='ignore'):
                rr = (self.C @ n) / (self.C @ d)
            rr = rr[np.isfinite(rr)]
            out['ci'] = [float(np.percentile(rr, 2.5)), float(np.percentile(rr, 97.5))]
        return out

    def diff(self, items1, num1, den1, items2, num2, den2) -> dict:
        n1, d1 = self.vec(items1, num1), self.vec(items1, den1)
        n2, d2 = self.vec(items2, num2), self.vec(items2, den2)
        r1, r2 = n1.sum() / d1.sum(), n2.sum() / d2.sum()
        with np.errstate(invalid='ignore', divide='ignore'):
            dd = (self.C @ n1) / (self.C @ d1) - (self.C @ n2) / (self.C @ d2)
        dd = dd[np.isfinite(dd)]
        return {'a': float(r1), 'b': float(r2), 'diff': float(r1 - r2),
                'ci': [float(np.percentile(dd, 2.5)), float(np.percentile(dd, 97.5))]}


def wilson(k: int, n: int, z: float = 1.959964) -> list[float]:
    p = k / n
    den = 1 + z * z / n
    c = (p + z * z / (2 * n)) / den
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / den
    return [c - h, c + h]


# ---------------------------------------------------------------- 2-2 순목 묶음

JMAX = 40


def junme_matrix(kind: str) -> np.ndarray:
    W = np.zeros((JMAX, JMAX))
    for a in range(1, JMAX):
        for b in range(1, JMAX):
            if kind.startswith('±'):
                ok = abs(a - b) <= int(kind[1:])
            elif kind == '3칸 묶음':
                ok = (a - 1) // 3 == (b - 1) // 3
            elif kind == '≤6/≥7':
                ok = (a <= 6) == (b <= 6)
            elif kind == '안 묶음(전체)':
                ok = True
            else:
                raise ValueError(kind)
            W[a, b] = ok
    return W


JUNME_KINDS = ['±0', '±1', '±2', '3칸 묶음', '≤6/≥7', '안 묶음(전체)']


def u_compare(boot: Boot, A: list[dict], base: list[dict], key: str, W: np.ndarray) -> dict:
    """u1 등을 A 와 기준선(A 의 순목 분포로 맞춤)에서. key = 'cls' 또는 'clsAlt'."""
    G = len(boot.games)

    def mat(items, cls):
        M = np.zeros((G, JMAX))
        for it in items:
            if cls is None or it[key] == cls:
                M[boot.gi[it['game']], min(it['junme'], JMAX - 1)] += 1
        return M

    An = mat(A, None)
    Bn = mat(base, None)
    out = {'nA': len(A), 'nBase': len(base)}

    def std_rate(an, au, bu, bn):
        # an, au, bu, bn: (..., J) — 기준선 비율을 A 의 순목 분포로 가중. 기준선이 없는 순목의 A 는 양쪽에서 뺀다.
        num = bu @ W.T
        den = bn @ W.T
        with np.errstate(invalid='ignore', divide='ignore'):
            rate = np.where(den > 0, num / den, 0.0)
            keep = den > 0
            w = np.where(keep, an, 0)
            rb = (w * rate).sum(axis=-1) / w.sum(axis=-1)
            ra = np.where(keep, au, 0).sum(axis=-1) / w.sum(axis=-1)
        return ra, rb, (an.sum(axis=-1) - w.sum(axis=-1))

    for cls in ('u1', 'u2', 'u3'):
        Au, Bu = mat(A, cls), mat(base, cls)
        a_rate, b_rate, dropped = std_rate(An.sum(0), Au.sum(0), Bu.sum(0), Bn.sum(0))
        rA, rB, _ = std_rate(boot.C @ An, boot.C @ Au, boot.C @ Bu, boot.C @ Bn)
        dd = rA - rB
        dd = dd[np.isfinite(dd)]
        out[cls] = {'A': float(a_rate), 'base': float(b_rate), 'diff': float(a_rate - b_rate),
                    'ci': [float(np.percentile(dd, 2.5)), float(np.percentile(dd, 97.5))] if len(dd) else None,
                    'A_k': int(Au.sum()), 'droppedA': int(dropped)}
    return out


# ---------------------------------------------------------------- 엔진 같음(1절)

def check_engine(rows_by_key: dict) -> dict:
    files = sorted(ENGINE_CHECK_DIR.glob('*.jsonl'))
    if not files:
        return {'status': '다시 뽑은 파일 없음'}
    res = Counter()
    diffs = []
    for p in files:
        for line in p.read_text(encoding='utf-8').splitlines():
            if not line.strip():
                continue
            x = json.loads(line)
            if 'summary' in x:
                res['errors'] += x['summary']['errors']
                continue
            key = (x['game'], x['kyoku'], x['seat'], x['k'])
            r = rows_by_key.get(key)
            if x.get('afterRiichi'):
                res['afterRiichiRows'] += 1
                continue
            if r is None:
                res['newOnlyRows'] += 1
                continue
            res['compared'] += 1
            same_mh = x['mhBest'] == r['mhBest']
            ca = {c['tile']: (c['b0Shanten'], c['b0Ukeire']) for c in x['candidates']}
            cb = {c['tile']: (c['b0Shanten'], c['b0Ukeire']) for c in r['candidates']}
            same_b0 = ca == cb
            xa = {k: v for k, v in x.items() if k not in ('secs', 's42')}
            rb = {k: v for k, v in r.items() if k not in ('secs', 's42')}
            res['mhBestSame'] += same_mh
            res['b0Same'] += same_b0
            res['allFieldsSame'] += xa == rb
            if not (same_mh and same_b0) and len(diffs) < 10:
                diffs.append(key)
    games = {p.stem for p in files}
    res['stage1RowsInGames'] = sum(1 for k in rows_by_key if k[0] in games)
    out = dict(res)
    out['games'] = sorted(games)
    out['diffKeys'] = diffs
    out['ok'] = res['compared'] > 0 and res['compared'] == res['mhBestSame'] == res['b0Same'] \
        and res['compared'] == out['stage1RowsInGames'] and res['newOnlyRows'] == 0
    return out


# ---------------------------------------------------------------- 본체

def sh_bin(s: int) -> str:
    return '-1' if s < 0 else ('3+' if s >= 3 else str(s))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--part', choices=('dev', 'test'), required=True)
    ap.add_argument('--extra', action='store_true', help='덧셈 보고서만(report_extra.*)')
    a = ap.parse_args()
    t0 = time.perf_counter()
    out_dir = OUT_ROOT / a.part
    out_dir.mkdir(parents=True, exist_ok=True)
    R: dict = {'part': a.part, 'seed': SEED, 'nb': NB}

    # 자기 확인 — 등급 함수
    R['gradeSource'] = check_grade_source()
    R['gradeFixtures'] = check_grade_fixtures()

    rows, games, seen, opener = load_part(a.part)
    R['rowsLoaded'] = len(rows)
    R['gamesExpected'] = len(games)
    R['gamesInRows'] = len(seen)
    rows_by_key = {(r['game'], r['kyoku'], r['seat'], r['k']): r for r in rows}
    if a.part == 'dev':
        R['engineCheck'] = check_engine(rows_by_key)
        if not R['engineCheck'].get('ok'):
            print('엔진 확인 실패 또는 없음:', R['engineCheck'])
            if R['engineCheck'].get('status') is None:
                raise SystemExit('엔진 값이 stage1 과 다름 — 멈춤')

    # 패보 재구성
    snaps, rstat = build_snaps(seen, opener)
    R['replay'] = rstat
    for seq in snaps.values():
        for s in seq:
            s['riichiOthersDecl'] = s['decl']
            s['riichiOthersAcc'] = s['acc']
    # 열쇠 · actual · 손 · 리치 자리 맞춤
    chk = Counter()
    for r in rows:
        seq = snaps.get((r['game'], r['kyoku'], r['seat']))
        if seq is None or r['k'] >= len(seq):
            chk['missingSnap'] += 1
            continue
        s = seq[r['k']]
        chk['rows'] += 1
        red = s['pai'].endswith('r')
        if s['kind'] != r['actual'] or red != bool(r['actualRed']):
            chk['actualMismatch'] += 1
        hand = {c['tile']: c['n'] for c in r['candidates']}
        mine = {Tkind: v for Tkind, v in ((kind_name(i), s['hand'][i]) for i in range(34)) if v}
        if hand != mine:
            chk['handMismatch'] += 1
        if s['afterCall'] != bool(r['afterCall']):
            chk['afterCallMismatch'] += 1
        if s['afterOwnRiichi'] != bool(r['afterRiichi']):
            chk['afterRiichiMismatch'] += 1
        if s['riichiDecl'] != bool(r['riichiDeclared']):
            chk['riichiDeclMismatch'] += 1
        chk['riichiSeatsEqDecl'] += s['decl'] == sorted(r['riichiSeats'])
        chk['riichiSeatsEqAcc'] += s['acc'] == sorted(r['riichiSeats'])
        if len(s['melds']) != r['heroMelds']:
            chk['meldMismatch'] += 1
        if any(s['vis'][i] + s['hand'][i] > 4 for i in range(34)):
            chk['visPlusHandOver4'] += 1
    R['alignCheck'] = dict(chk)
    if chk['actualMismatch'] or chk['missingSnap'] or chk['handMismatch']:
        raise SystemExit(f'재구성 어긋남: {dict(chk)}')
    riichi_key = 'riichiOthersDecl' if chk['riichiSeatsEqDecl'] >= chk['riichiSeatsEqAcc'] else 'riichiOthersAcc'
    R['riichiSeatsRule'] = riichi_key
    for seq in snaps.values():
        for s in seq:
            s['riichiOthers'] = s[riichi_key]

    # 주 묶음
    excl = Counter()
    D = []   # 결정 기록
    for r in rows:
        s42 = r['s42']
        if r['afterRiichi']:
            excl['afterRiichi'] += 1
            continue
        if len(r['candidates']) < 2:
            excl['candidates<2'] += 1
            continue
        if not s42 or not s42.get('q') or not s42.get('s42Discard'):
            excl['noS42Decision'] += 1
            continue
        D.append(r)
    R['mainSet'] = {'n': len(D), 'excluded': dict(excl), 'afterCall': sum(1 for r in D if r['afterCall']),
                    'games': len({r['game'] for r in D})}

    boot = Boot(seen)
    recs = []
    for r in D:
        seq = snaps[(r['game'], r['kyoku'], r['seat'])]
        s = seq[r['k']]
        cand = {c['tile']: c for c in r['candidates']}
        m, e, act = r['s42']['s42Discard'], r['mhBest'], r['actual']
        threat = bool(r['riskSeats'])
        riichi_act = bool(r['riichiDeclared'] or r['s42'].get('actualRiichi'))
        act_name = 'Riichi' if riichi_act else mjai_name(act, bool(r['actualRed']))
        g = grade(dict(r['s42']['q']), act_name)
        rec = {'game': r['game'], 'kyoku': r['kyoku'], 'seat': r['seat'], 'k': r['k'], 'junme': r['junme'],
               'm': m, 'e': e, 'a': act, 'actName': act_name, 'afterCall': bool(r['afterCall']), 'threat': threat,
               'shBin': sh_bin(r['shantenBefore']), 'jun': '≤6' if r['junme'] <= 6 else '≥7',
               'topRiichi': r['s42']['topAction'] == 'Riichi', 'riichiAct': riichi_act,
               'grade': g['grade'], 'delta': g['delta'], 'best': g['best'],
               'kanInQ': 'Kan' in r['s42']['q'], 'horaInQ': 'Hora' in r['s42']['q'],
               'ryukyokuInQ': 'Ryukyoku' in r['s42']['q']}
        cm, ce, ca = cand[m], cand[e], cand[act]
        rec['tieME'] = cm['b0Shanten'] == ce['b0Shanten'] and cm['b0Ukeire'] == ce['b0Ukeire']
        rec['tieAM'] = ca['b0Shanten'] == cm['b0Shanten'] and ca['b0Ukeire'] == cm['b0Ukeire']
        rec['nearAM'] = ca['b0Shanten'] == cm['b0Shanten'] and abs(ca['b0Ukeire'] - cm['b0Ukeire']) <= 1
        rec['safe'] = {}
        for d in SAFE_DEFS:
            rec['safe'][d] = {'m': safe_honor(m, cm, s['vis'], threat, *d), 'e': safe_honor(e, ce, s['vis'], threat, *d)}
        # 2-2 추적: A 에서 실제도 H(=e) 를 남김
        rec['track'] = {}
        if m != e and act != e and is_honor(e) and not is_honor(m):
            rec['track']['A'] = track(seq, r['k'], e)
        # 기준선: 두 판단 · 실제가 같은 수패를 버림 → 손에 남은 안전 자패마다
        rec['baseH'] = {}
        if m == e == act and not is_honor(act):
            for d in SAFE_DEFS:
                hs = [c['tile'] for c in r['candidates'] if c['tile'] != act and safe_honor(c['tile'], c, s['vis'], threat, *d)]
                rec['baseH'][d] = [(h, track(seq, r['k'], h)) for h in hs]
        if m != e:
            rec['feat'] = features(r, s, m, e, cand)
            rec['vals'] = {'m': {'b0Shanten': cm['b0Shanten'], 'b0Ukeire': cm['b0Ukeire'], 'risk': cm['risk'],
                                 'safeAll': cm['safeAll'], 'visible': s['vis'][kidx(m)], 'n': cm['n'],
                                 'roundPoint': cm['roundPoint']},
                           'e': {'b0Shanten': ce['b0Shanten'], 'b0Ukeire': ce['b0Ukeire'], 'risk': ce['risk'],
                                 'safeAll': ce['safeAll'], 'visible': s['vis'][kidx(e)], 'n': ce['n'],
                                 'roundPoint': ce['roundPoint']}}
        recs.append(rec)

    # ------------------------------------------------ 물음 1
    def split_ratio(items, num_fn):
        out = {'전체': boot.ratio(items, num_fn)}
        groups = [('순목 ≤6', lambda x: x['jun'] == '≤6'), ('순목 ≥7', lambda x: x['jun'] == '≥7')]
        groups += [(f'샹텐 {b}', (lambda b: lambda x: x['shBin'] == b)(b)) for b in ('-1', '0', '1', '2', '3+')]
        groups += [('위협 없음', lambda x: not x['threat']), ('위협 있음', lambda x: x['threat']),
                   ('울기 뒤 뺌', lambda x: not x['afterCall']), ('울기 뒤(따로)', lambda x: x['afterCall'])]
        for name, f in groups:
            sub = [x for x in items if f(x)]
            out[name] = boot.ratio(sub, num_fn) if sub else {'num': 0, 'den': 0, 'rate': None, 'ci': None}
        return out

    Q1 = {'match': split_ratio(recs, lambda x: x['m'] == x['e']),
          'matchOrTie': split_ratio(recs, lambda x: x['m'] == x['e'] or x['tieME'])}
    Q1['topRiichi'] = {'n': sum(x['topRiichi'] for x in recs),
                       'match': boot.ratio([x for x in recs if x['topRiichi']], lambda x: x['m'] == x['e'])}
    sw = wilson(*STORE_MATCH)
    pt = Q1['match']['전체']['rate']
    Q1['store'] = {'k': STORE_MATCH[0], 'n': STORE_MATCH[1], 'rate': STORE_MATCH[0] / STORE_MATCH[1], 'wilson95': sw}
    Q1['verdict'] = ('매장 값은 일반적(매장 Wilson 구간이 천봉 점 추정을 품음)' if sw[0] <= pt <= sw[1]
                     else ('매장이 다름 — 천봉이 매장 구간보다 위' if pt > sw[1] else '매장이 다름 — 천봉이 매장 구간보다 아래'))
    noc = [x for x in recs if not x['afterCall']]
    b2 = sum(x['m'] == x['e'] for x in noc)
    Q1['b2Check'] = {'mine_noAfterCall': [b2, len(noc)], 'ref': list(B2_REF), 'same': [b2, len(noc)] == list(B2_REF)}
    R['Q1'] = Q1

    # ------------------------------------------------ 물음 2
    div = [x for x in recs if x['m'] != x['e']]
    Q2 = {'nDiverged': len(div), 'defs': {}}

    def q21(items, d):
        A = [x for x in items if x['safe'][d]['e'] and not is_honor(x['m'])]
        B = [x for x in items if x['safe'][d]['m'] and not is_honor(x['e'])]
        AB = A + B
        return {'A': len(A), 'B': len(B), 'ratio': boot.ratio(AB, lambda x: x['safe'][d]['e'] and not is_honor(x['m']))}

    def q21_ref(items):
        A = [x for x in items if is_honor(x['e']) and not is_honor(x['m'])]
        B = [x for x in items if is_honor(x['m']) and not is_honor(x['e'])]
        return {'A': len(A), 'B': len(B), 'ratio': boot.ratio(A + B, lambda x: is_honor(x['e']))}

    splits = [('전체', lambda x: True), ('위협 없음', lambda x: not x['threat']), ('위협 있음', lambda x: x['threat']),
              ('순목 ≤6', lambda x: x['jun'] == '≤6'), ('순목 ≥7', lambda x: x['jun'] == '≥7')]
    Q2['honorVsNumber'] = {name: q21_ref([x for x in div if f(x)]) for name, f in splits}
    for d in SAFE_DEFS:
        dd = {'2-1': {name: q21([x for x in div if f(x)], d) for name, f in splits}}
        # 2-2
        A_units, base_units = [], []
        for x in div:
            if x['safe'][d]['e'] and not is_honor(x['m']) and 'A' in x['track']:
                A_units.append({'game': x['game'], 'junme': x['junme'], 'cls': x['track']['A'][0],
                                'clsAlt': x['track']['A'][1]})
        for x in recs:
            for h, (c1, c2) in x['baseH'].get(d, []):
                base_units.append({'game': x['game'], 'junme': x['junme'], 'cls': c1, 'clsAlt': c2})
        nA_all = sum(1 for x in div if x['safe'][d]['e'] and not is_honor(x['m']))
        dd['2-2'] = {'A_total': nA_all, 'A_kept': len(A_units), 'baseUnits': len(base_units),
                     'baseDecisions': sum(1 for x in recs if x['baseH'].get(d)), 'byJunme': {}}
        for jk in JUNME_KINDS:
            W = junme_matrix(jk)
            dd['2-2']['byJunme'][jk] = {'기본(자기 리치 뒤 = u3)': u_compare(boot, A_units, base_units, 'cls', W),
                                        '자기 리치 뒤도 버림으로 셈': u_compare(boot, A_units, base_units, 'clsAlt', W)}
        Q2['defs'][def_name(d)] = dd
    # 7절 얼린 주: 안전 자패 = 보이는 ≥ 2 · safeAll, 2-2 = 순목 ±1 · 자기 리치 뒤 = u3
    fd = Q2['defs'][def_name(DEFAULT_DEF)]
    r21 = fd['2-1']['전체']['ratio']
    u22 = fd['2-2']['byJunme']['±1']['기본(자기 리치 뒤 = u3)']['u1']
    ok21 = r21['rate'] is not None and r21['rate'] >= 0.60 and r21['ci'][0] > 0.50
    ok22 = u22['diff'] >= 0.05 and u22['ci'] is not None and u22['ci'][0] > 0
    Q2['frozen'] = {'def': def_name(DEFAULT_DEF), 'junme': '±1', 'count': '기본(자기 리치 뒤 = u3)',
                    '2-1': r21, '2-1 방향 맞음': ok21, '2-2': u22, '2-2 접는 데 더 씀': ok22}
    Q2['verdict'] = '(가) ✅' if ok21 and ok22 else ('(가) △(방향은 맞으나 접기로 쓰이는지 모름)' if ok21 else '(가) ❌')
    R['Q2'] = Q2

    # ------------------------------------------------ 물음 3
    Q3 = {'nDiverged': len(div), 'groups': {}}
    fkeys = [('f1', v) for v in FEAT_VARIANTS['f1']] + [('f2', 'default')] + \
            [('f3', v) for v in FEAT_VARIANTS['f3']] + [('f4', 'default')] + \
            [('f5', v) for v in FEAT_VARIANTS['f5']] + [('f6', 'default')]
    def feat_stat(sub, fk):
        M = sum(1 for x in sub if x['feat']['cmp'][fk] == 'M')
        E = sum(1 for x in sub if x['feat']['cmp'][fk] == 'E')
        rr = boot.ratio([x for x in sub if x['feat']['cmp'][fk] is not None], lambda x: x['feat']['cmp'][fk] == 'M')
        ci = rr['ci']
        return {'M': M, 'E': E, 'ratio': rr['rate'], 'ci': ci, 'width': (M + E) / len(sub) if sub else None,
                'pass': bool(rr['rate'] is not None and rr['rate'] >= 0.6 and ci and ci[0] > 0.5 and (M + E) / len(sub) >= 0.03),
                'opposite': bool(rr['rate'] is not None and rr['rate'] <= 0.4 and ci and ci[1] < 0.5)}

    for gname, f in (('전체', lambda x: True), ('울기 뒤 뺌', lambda x: not x['afterCall']),
                     ('울기 뒤만', lambda x: x['afterCall']),
                     ('(i) 둘 다 수패', both_number),
                     ('(ii) 하나 자패 · 하나 수패', lambda x: is_honor(x['m']) != is_honor(x['e'])),
                     ('(iii) 둘 다 자패', lambda x: is_honor(x['m']) and is_honor(x['e']))):
        sub = [x for x in div if f(x)]
        Q3['groups'][gname] = {'n': len(sub), **{f'{fk[0]}:{fk[1]}': feat_stat(sub, fk) for fk in fkeys}}
    # 얼린 판정 묶음(설계서 7절): f1 · f2 · f5 = 둘 다 수패인 갈림, f3 · f4 = 갈린 차례 전체.
    Q3['frozen'] = {f: {'group': g, 'key': k, **Q3['groups'][g][k]} for f, (g, k) in FROZEN_FEATS.items()}
    npass = sum(v['pass'] for v in Q3['frozen'].values())
    Q3['frozenPass'] = [f for f, v in Q3['frozen'].items() if v['pass']]
    Q3['frozenOpposite'] = [f for f, v in Q3['frozen'].items() if v['opposite']]
    Q3['verdict'] = '(나) ✅' if npass >= 2 else ('(나) △' if npass == 1 else '(나) ❌')
    # 분류
    d0 = DEFAULT_DEF
    cls_cnt = Counter()
    combo = Counter()
    v1 = Counter()
    for x in div:
        tie = x['tieME']
        A = x['safe'][d0]['e'] and not is_honor(x['m'])
        Nm = featM_frozen(x)
        Nm_v1 = any(x['feat']['cmp'][DEFAULT_FEAT_KEY[f]] == 'M' for f in FEATS_DEFAULT)
        v1['엔진 동률' if tie else ('(가) A' if A else ('(나) 특징 M' if Nm_v1 else '남음(가를 수 없음)'))] += 1
        combo[(tie, A, Nm)] += 1
        c = '엔진 동률' if tie else ('(가) A' if A else ('(나) 특징 M' if Nm else '남음(가를 수 없음)'))
        x['class'] = c
        x['flags'] = {'tieME': tie, 'A': A, 'featM': Nm}
        cls_cnt[c] += 1
    Q3['classes'] = {k: {'n': v, 'share': v / len(div)} for k, v in cls_cnt.items()}
    Q3['overlap'] = [{'엔진 동률': k[0], '(가) A': k[1], '(나) 특징 M': k[2], 'n': v} for k, v in sorted(combo.items())]
    Q3['classesBoot'] = {c: boot.ratio(div, (lambda c: lambda x: x['class'] == c)(c))
                         for c in ('엔진 동률', '(가) A', '(나) 특징 M', '남음(가를 수 없음)')}
    Q3['classesV1'] = dict(v1)  # 참고: 1단계 꼴((나) = 갈린 차례 전체에서 f1 ~ f5 기본 중 하나라도 M)
    subI = [x for x in div if both_number(x)]
    Q3['classesBootI'] = {c: boot.ratio(subI, (lambda c: lambda x: x['class'] == c)(c))
                          for c in ('엔진 동률', '(가) A', '(나) 특징 M', '남음(가를 수 없음)')}
    R['Q3'] = Q3
    if a.extra:
        write_extra(boot, div, out_dir, R)
        return

    # ------------------------------------------------ 물음 4
    G_ORDER = ['best', 'good', 'inaccuracy', 'mistake', 'blunder', 'forced', 'rule_violation']
    ne = [x for x in recs if x['a'] != x['m']]
    cats = {'동률': [x for x in ne if x['tieAM']],
            '거의 동률(차 1장, 동률 뺌)': [x for x in ne if x['nearAM'] and not x['tieAM']],
            '거의 동률(≤1장, 동률 포함)': [x for x in ne if x['nearAM']],
            '그 밖(샹텐 다름 또는 유효패 차 ≥2)': [x for x in ne if not x['nearAM']],
            '실제 ≠ Mortal 전체': ne}
    Q4 = {'cats': {}}
    for name, items in cats.items():
        cnt = Counter(x['grade'] for x in items)
        Q4['cats'][name] = {'n': len(items), 'grades': {g: cnt.get(g, 0) for g in G_ORDER},
                            'mistake+blunder': boot.ratio(items, lambda x: x['grade'] in ('mistake', 'blunder')),
                            'blunder': boot.ratio(items, lambda x: x['grade'] == 'blunder'),
                            'riichiAct': sum(x['riichiAct'] for x in items)}
    tie_mb = Q4['cats']['동률']['mistake+blunder']['rate']
    Q4['verdict'] = ('엔진 숫자가 같아도 Mortal 은 자주 크게 매긴다 → 동률 표시가 필요' if tie_mb >= 0.30 else
                     ('드물다 → 표시 안 바꿔도 됨' if tie_mb < 0.10 else '가끔'))
    mb = [x for x in recs if x['grade'] in ('mistake', 'blunder')]
    mb_eng = [x for x in mb if x['e'] == x['a']]
    Q4['screen'] = {'mistakeBlunder': len(mb),
                    'mhBestEqActual': boot.ratio(mb, lambda x: x['e'] == x['a']),
                    'ofThoseTieAM': boot.ratio(mb_eng, lambda x: x['tieAM']),
                    'ofThoseNearAM': boot.ratio(mb_eng, lambda x: x['nearAM']),
                    'store': {'mhBestEqActual': list(STORE_MB), 'tie': list(STORE_MB_TIE),
                              'wilsonMhBestEqActual': wilson(*STORE_MB)},
                    'riichiAct': sum(x['riichiAct'] for x in mb), 'aEqM': sum(x['a'] == x['m'] for x in mb)}
    # 7절: 실제 패 ≠ Mortal 패 로 좁힌 값(리치 여부만 갈린 것 등 빼고)
    mbn = [x for x in mb if x['a'] != x['m']]
    mbn_eng = [x for x in mbn if x['e'] == x['a']]
    Q4['screenNarrow'] = {'mistakeBlunder': len(mbn),
                          'mhBestEqActual': boot.ratio(mbn, lambda x: x['e'] == x['a']),
                          'ofThoseTieAM': boot.ratio(mbn_eng, lambda x: x['tieAM']),
                          'ofThoseNearAM': boot.ratio(mbn_eng, lambda x: x['nearAM'])}
    Q4['allGrades'] = dict(Counter(x['grade'] for x in recs))
    R['Q4'] = Q4

    # ------------------------------------------------ 물음 5
    Q5 = {'actualEqMortal': split_ratio(recs, lambda x: x['a'] == x['m']),
          'actualEqEngine': split_ratio(recs, lambda x: x['a'] == x['e']), 'diff': {}}
    gsplits = [('전체', lambda x: True), ('순목 ≤6', lambda x: x['jun'] == '≤6'), ('순목 ≥7', lambda x: x['jun'] == '≥7')]
    gsplits += [(f'샹텐 {b}', (lambda b: lambda x: x['shBin'] == b)(b)) for b in ('-1', '0', '1', '2', '3+')]
    gsplits += [('위협 없음', lambda x: not x['threat']), ('위협 있음', lambda x: x['threat']),
                ('울기 뒤 뺌', lambda x: not x['afterCall']), ('울기 뒤(따로)', lambda x: x['afterCall'])]
    for name, f in gsplits:
        sub = [x for x in recs if f(x)]
        if sub:
            Q5['diff'][name] = boot.diff(sub, lambda x: x['a'] == x['m'], lambda x: 1,
                                         sub, lambda x: x['a'] == x['e'], lambda x: 1)
    R['Q5'] = Q5

    # ------------------------------------------------ 7. 깡 Q
    R['kanQ'] = {'kanInQ': sum(x['kanInQ'] for x in recs), 'bestIsKan': sum(x['best'] == 'Kan' for x in recs),
                 'horaInQ': sum(x['horaInQ'] for x in recs), 'ryukyokuInQ': sum(x['ryukyokuInQ'] for x in recs),
                 'bestIsHora': sum(x['best'] == 'Hora' for x in recs),
                 'bestIsRyukyoku': sum(x['best'] == 'Ryukyoku' for x in recs),
                 'gradeWhenKanInQ': dict(Counter(x['grade'] for x in recs if x['kanInQ']))}
    R['secs'] = time.perf_counter() - t0

    # ------------------------------------------------ 쓰기
    with (out_dir / 'diverge_rows.jsonl').open('w', encoding='utf-8', newline='\n') as fo:
        for x in div:
            o = {k: x[k] for k in ('game', 'kyoku', 'seat', 'k', 'junme')}
            o.update({'actual': x['a'], 'actualAction': x['actName'], 'mortal': x['m'], 'engine': x['e'],
                      'grade': x['grade'], 'delta': x['delta'], 'mortalBestAction': x['best'],
                      'afterCall': x['afterCall'], 'threat': x['threat'], 'shBin': x['shBin'],
                      'mortalCand': x['vals']['m'], 'engineCand': x['vals']['e'],
                      'features': {f'{f}:{n}': list(v) for f, var in x['feat']['values'].items() for n, v in var.items()},
                      'featCmp': {f'{k[0]}:{k[1]}': v for k, v in x['feat']['cmp'].items()},
                      'safeHonor': {def_name(d): v for d, v in x['safe'].items()},
                      'honorVsNumber': ('A' if is_honor(x['e']) and not is_honor(x['m']) else
                                        ('B' if is_honor(x['m']) and not is_honor(x['e']) else None)),
                      'trackA': x['track'].get('A'), 'class': x['class'], 'flags': x['flags']})
            fo.write(json.dumps(o, ensure_ascii=False) + '\n')
    (out_dir / 'report.json').write_text(json.dumps(R, ensure_ascii=False, indent=1, default=str),
                                         encoding='utf-8', newline='\n')
    (out_dir / 'report.md').write_text(render_md(R), encoding='utf-8', newline='\n')
    print(f'끝: {len(recs)}결정 · 갈림 {len(div)} · {R["secs"]:.0f}초 → {out_dir}')


def write_extra(boot: Boot, div: list[dict], out_dir: Path, R: dict) -> None:
    """덧셈(12-01): 갈린 차례를 (i) m · e 둘 다 수패 (ii) 하나 자패 · 하나 수패 (iii) 둘 다 자패로 나눠 f1 ~ f6(변형 포함)
    M · E · M/(M+E) · 구간 · 넓이(분모 = 그 묶음의 갈린 차례 수), 그리고 (i) 에서 갈린 차례 나눔."""
    groups = {'(i) 둘 다 수패': lambda x: not is_honor(x['m']) and not is_honor(x['e']),
              '(ii) 하나 자패 · 하나 수패': lambda x: is_honor(x['m']) != is_honor(x['e']),
              '(iii) 둘 다 자패': lambda x: is_honor(x['m']) and is_honor(x['e'])}
    fkeys = [(f, v) for f in ('f1', 'f2', 'f3', 'f4', 'f5', 'f6')
             for v in (FEAT_VARIANTS.get(f) or ['default'])]
    X = {'part': R['part'], 'nDiverged': len(div), 'groups': {}, 'classesI': {}}
    for gname, gf in groups.items():
        sub = [x for x in div if gf(x)]
        g = {'n': len(sub), 'feats': {}}
        for fk in fkeys:
            M = sum(1 for x in sub if x['feat']['cmp'][fk] == 'M')
            E = sum(1 for x in sub if x['feat']['cmp'][fk] == 'E')
            r = boot.ratio([x for x in sub if x['feat']['cmp'][fk] is not None], lambda x: x['feat']['cmp'][fk] == 'M')
            ci = r['ci']
            g['feats'][f'{fk[0]}:{fk[1]}'] = {
                'M': M, 'E': E, 'ratio': r['rate'], 'ci': ci, 'width': (M + E) / len(sub) if sub else None,
                'pass': bool(r['rate'] is not None and r['rate'] >= 0.6 and ci and ci[0] > 0.5 and (M + E) / len(sub) >= 0.03),
                'opposite': bool(r['rate'] is not None and r['rate'] <= 0.4 and ci and ci[1] < 0.5)}
        X['groups'][gname] = g
    sub = [x for x in div if groups['(i) 둘 다 수패'](x)]
    for c in ('엔진 동률', '(가) A', '(나) 특징 M', '남음(가를 수 없음)'):
        X['classesI'][c] = boot.ratio(sub, (lambda c: lambda x: x['class'] == c)(c))
    combo = Counter((x['flags']['tieME'], x['flags']['A'], x['flags']['featM']) for x in sub)
    X['overlapI'] = [{'엔진 동률': k[0], '(가) A': k[1], '(나) 특징 M': k[2], 'n': v} for k, v in sorted(combo.items())]
    (out_dir / 'report_extra.json').write_text(json.dumps(X, ensure_ascii=False, indent=1), encoding='utf-8', newline='\n')
    L = [f"# 덧셈 — 갈린 차례를 패 종류로 나눈 (나) 특징 ({R['part']}, 갈린 차례 {len(div)})", '',
         '기본 = f1 concealed · f3 yakuhai · f5 ge2. f1 suitOnly = 자패를 빼고 한 수트 장수 최댓값. 넓이 분모 = 그 묶음의 갈린 차례 수.',
         '통과 = M/(M+E) ≥ 60% · 아래 끝 > 50% · 넓이 ≥ 3%, 반대 = ≤ 40% · 위 끝 < 50%(참고). 판 단위 부트스트랩 1,000번 · 씨 20261201.', '']
    for gname, g in X['groups'].items():
        L += [f"## {gname} (n {g['n']})", '', '| 특징 | M | E | M/(M+E) | 95% 구간 | 넓이 | 통과 | 반대 |',
              '| --- | --- | --- | --- | --- | --- | --- | --- |']
        for fk, v in g['feats'].items():
            L.append(f"| {fk} | {v['M']} | {v['E']} | {pct(v['ratio'])} | {ci_s(v['ci'])} | {pct(v['width'])} | "
                     f"{'예' if v['pass'] else ''} | {'예' if v['opposite'] else ''} |")
        L.append('')
    L += ['## (i) 둘 다 수패에서 갈린 차례 나눔(앞 분류 우선, f1 ~ f5 기본)', '', '| 분류 | n | 몫 | 95% 구간 |',
          '| --- | --- | --- | --- |']
    for c, v in X['classesI'].items():
        L.append(f"| {c} | {v['num']} | {pct(v['rate'])} | {ci_s(v['ci'])} |")
    L += ['', '| 엔진 동률 | (가) A | (나) 특징 M | n |', '| --- | --- | --- | --- |']
    for o in X['overlapI']:
        L.append(f"| {o['엔진 동률']} | {o['(가) A']} | {o['(나) 특징 M']} | {o['n']} |")
    (out_dir / 'report_extra.md').write_text('\n'.join(L) + '\n', encoding='utf-8', newline='\n')
    print(f'덧셈 끝 → {out_dir / "report_extra.md"}')


def kind_name(i: int) -> str:
    if i >= 27:
        return f'{i - 26}z'
    return f'{i % 9 + 1}{"mps"[i // 9]}'


# ---------------------------------------------------------------- 보고서

def pct(x) -> str:
    return '-' if x is None else f'{100 * x:.1f}%'


def ci_s(ci) -> str:
    return '-' if not ci else f'{100 * ci[0]:.1f} ~ {100 * ci[1]:.1f}%'


def pp(x) -> str:
    return f'{100 * x:+.1f}%p'


def rr(r: dict) -> str:
    return f"{r['num']}/{r['den']} ({pct(r['rate'])}) | {ci_s(r['ci'])}"


def render_md(R: dict) -> str:
    L = [f"# Mortal-S42 대 엔진 — 천봉 {R['part']} ({R['gamesInRows']}판)", '',
         '설계서 docs/mortal_vs_engine_tenhou_design_1201.md 3절. 판 단위 부트스트랩 1,000번 · 씨 20261201 의 95% 구간.',
         f"{'개발 판이라 판정은 참고(판정 문턱은 시험 판용).' if R['part'] == 'dev' else '판정은 설계서 3절 문턱 · 7절 얼린 값 그대로.'}", '',
         '## 자기 확인', '']
    tag = '판정(참고)' if R['part'] == 'dev' else '판정'
    gs = R['gradeSource']
    gf = R['gradeFixtures']
    L.append(f"- 등급 함수: 서버 소스와 글자 같음 grade {gs['grade_same']} · 상수 {gs['constants_same']} "
             f"(서버 저장소 HEAD {gs.get('server_head', '?')[:7]}, 파일 고침 있음 {gs.get('server_file_dirty')})")
    L.append(f"- 매장 녹음 응답: 모든 합법 Q 가 있는 결정 {gf['fullLegal']} · top5 근사(참고) {gf['top5Approx']}")
    ec = R.get('engineCheck')
    if ec:
        L.append(f"- 엔진 같음(지금 코드로 개발 {len(ec.get('games', []))}판 다시 뽑기): {ec}")
    L.append(f"- 줄 {R['rowsLoaded']} · 판 {R['gamesInRows']}/{R['gamesExpected']} · 재구성 {R['replay']}")
    L.append(f"- 열쇠 맞춤: {R['alignCheck']} · 리치 자리 규칙 {R['riichiSeatsRule']}")
    L.append(f"- 주 묶음 {R['mainSet']}")
    b2 = R['Q1']['b2Check']
    if R['part'] == 'dev':
        L.append(f"- B2 맞춤(울기 뒤 뺀 주 묶음 = mxfit 정의): {b2['mine_noAfterCall'][0]}/{b2['mine_noAfterCall'][1]} "
                 f"= {pct(b2['mine_noAfterCall'][0] / b2['mine_noAfterCall'][1])} · 기준 {b2['ref'][0]}/{b2['ref'][1]} · 같음 {b2['same']}")
    else:
        L.append(f"- 울기 뒤 뺀 주 묶음 일치(mxfit B2 꼴): {b2['mine_noAfterCall'][0]}/{b2['mine_noAfterCall'][1]} "
                 f"= {pct(b2['mine_noAfterCall'][0] / b2['mine_noAfterCall'][1])} (개발 판 기준값과는 견주지 않음)")
    L += ['', '## 물음 1. 일치율(s42Discard == mhBest)', '',
          '| 묶음 | 일치 | 95% 구간 | 동률 포함 일치 | 95% 구간 |', '| --- | --- | --- | --- | --- |']
    for k, v in R['Q1']['match'].items():
        t = R['Q1']['matchOrTie'][k]
        L.append(f"| {k} | {v['num']}/{v['den']} ({pct(v['rate'])}) | {ci_s(v['ci'])} | "
                 f"{t['num']}/{t['den']} ({pct(t['rate'])}) | {ci_s(t['ci'])} |")
    st = R['Q1']['store']
    L += ['', f"- S42 1위 행동이 리치: {R['Q1']['topRiichi']['n']}차례(그중 버림 1위끼리 일치 {rr(R['Q1']['topRiichi']['match'])})",
          f"- 매장 {st['k']}/{st['n']} = {pct(st['rate'])}, Wilson 95% {ci_s(st['wilson95'])} → {tag}: **{R['Q1']['verdict']}**"]
    # 물음 2
    Q2 = R['Q2']
    fz = Q2['frozen']
    u = fz['2-2']
    L += ['', f"## 물음 2. 가설 (가) 안전 자패 아껴 둠 (갈린 차례 {Q2['nDiverged']})", '',
          f"**7절 얼린 주:** 안전 자패 {fz['def']} · 2-2 순목 {fz['junme']} · {fz['count']}", '',
          f"- 2-1 A/(A+B) {rr(fz['2-1'])} → 방향 맞음 {fz['2-1 방향 맞음']}",
          f"- 2-2 u1 A {pct(u['A'])} · 기준 {pct(u['base'])} · 차이 {pp(u['diff'])} "
          f"({100 * u['ci'][0]:+.1f} ~ {100 * u['ci'][1]:+.1f}%p) → 접는 데 더 씀 {fz['2-2 접는 데 더 씀']}",
          f"- {tag}: **{Q2['verdict']}**", '',
          '### 2-1 참고: 자패 대 수패(안전 무관) — A = 엔진 자패 · Mortal 수패, B = 반대', '',
          '| 나눔 | A | B | A/(A+B) | 95% 구간 |', '| --- | --- | --- | --- | --- |']
    for k, v in Q2['honorVsNumber'].items():
        L.append(f"| {k} | {v['A']} | {v['B']} | {pct(v['ratio']['rate'])} | {ci_s(v['ratio']['ci'])} |")
    L += ['', '### 2-1 안전 자패 정의별(4절 다듬을 거리 — 고르지 않음)', '',
          '| 정의 | 나눔 | A | B | A/(A+B) | 95% 구간 |', '| --- | --- | --- | --- | --- | --- |']
    for dn, dd in Q2['defs'].items():
        for k, v in dd['2-1'].items():
            L.append(f"| {dn} | {k} | {v['A']} | {v['B']} | {pct(v['ratio']['rate'])} | {ci_s(v['ratio']['ci'])} |")
    L += ['', '### 2-2 남긴 안전패의 끝 — u1(남 리치 뒤 버림) · u2(위협 없을 때 버림) · u3(국 끝까지 안 버림)', '',
          'A 남김 = A 중 실제도 H 를 안 버린 차례. 기준선 = 두 판단 · 실제가 같은 수패를 버린 차례의 손에 남은 안전 자패(같은 정의)'
          ', A 의 순목 분포로 가중. 지표 = u1(A) − u1(기준선).', '',
          '| 정의 | 순목 묶음 | 셈 | A 전체 | A 남김 | 기준선 단위 | 뺀 A(기준선 없는 순목) | u1 A | u1 기준 | 차이 | 95% 구간 | u2 A/기준 | u3 A/기준 |',
          '| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |']
    for dn, dd in Q2['defs'].items():
        t = dd['2-2']
        for jk, vv in t['byJunme'].items():
            for cnt_name, u in vv.items():
                ci = u['u1']['ci']
                L.append(f"| {dn} | {jk} | {cnt_name} | {t['A_total']} | {t['A_kept']} | {t['baseUnits']} | {u['u1']['droppedA']} | "
                         f"{pct(u['u1']['A'])} | {pct(u['u1']['base'])} | {pp(u['u1']['diff'])} | "
                         f"{'-' if not ci else f'{100 * ci[0]:+.1f} ~ {100 * ci[1]:+.1f}%p'} | "
                         f"{pct(u['u2']['A'])}/{pct(u['u2']['base'])} | {pct(u['u3']['A'])}/{pct(u['u3']['base'])} |")
    # 물음 3
    Q3 = R['Q3']
    L += ['', f"## 물음 3. 가설 (나) 역 · 타점 모양 (갈린 차례 {Q3['nDiverged']})", '',
          '기본 = f1 concealed · f3 yakuhai · f5 ge2(그 밖은 4절 변형). 통과 = M/(M+E) ≥ 60% · 아래 끝 > 50% · 넓이 ≥ 3%. '
          '반대 = ≤ 40% · 위 끝 < 50%. f6 은 참고(엔진 자신의 값).', '']
    L += ['### 7절 판정 묶음(f1 · f2 · f5 = 둘 다 수패인 갈림, f3 · f4 = 갈린 차례 전체)', '',
          '| 특징 | 묶음 | 열쇠 | M | E | M/(M+E) | 95% 구간 | 넓이 | 통과 | 반대 |',
          '| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |']
    for f, v in Q3['frozen'].items():
        L.append(f"| {f} | {v['group']} | {v['key']} | {v['M']} | {v['E']} | {pct(v['ratio'])} | {ci_s(v['ci'])} | "
                 f"{pct(v['width'])} | {'예' if v['pass'] else ''} | {'예' if v['opposite'] else ''} |")
    L += ['', f"- 통과 {len(Q3['frozenPass'])}개 {Q3['frozenPass']} · 반대 방향 {Q3['frozenOpposite']} → {tag}: **{Q3['verdict']}**", '',
          '아래는 참고 줄(갈린 차례 전체 · 울기 나눔 · 패 종류 나눔 · 변형 ge1 · eq3 · suitOnly · withMelds · f6).', '']
    for gname, gres in Q3['groups'].items():
        gres = {k: v for k, v in gres.items() if k != 'n'}
        L += [f"### 참고: {gname} (n {Q3['groups'][gname]['n']})", '', '| 특징 | M | E | M/(M+E) | 95% 구간 | 넓이 | 통과 | 반대 |',
              '| --- | --- | --- | --- | --- | --- | --- | --- |']
        for fk, v in gres.items():
            L.append(f"| {fk} | {v['M']} | {v['E']} | {pct(v['ratio'])} | {ci_s(v['ci'])} | {pct(v['width'])} | "
                     f"{'예' if v['pass'] else ''} | {'예' if v['opposite'] else ''} |")
        L.append('')
    L += ['### 갈린 차례 나눔(앞 분류 우선, (나) M = 7절 판정 묶음 기준)', '',
          '| 분류 | 갈린 차례 전체 n | 몫 | 95% 구간 | 둘 다 수패 n | 몫 | 95% 구간 |',
          '| --- | --- | --- | --- | --- | --- | --- |']
    for c, v in Q3['classesBoot'].items():
        w = Q3['classesBootI'][c]
        L.append(f"| {c} | {v['num']} | {pct(v['rate'])} | {ci_s(v['ci'])} | {w['num']}/{w['den']} | {pct(w['rate'])} | {ci_s(w['ci'])} |")
    L += ['', f"- 참고(1단계 꼴, (나) = 갈린 차례 전체에서 f1 ~ f5 기본 중 하나라도 M): {Q3['classesV1']}"]
    L += ['', '| 엔진 동률 | (가) A | (나) 특징 M | n |', '| --- | --- | --- | --- |']
    for o in Q3['overlap']:
        L.append(f"| {o['엔진 동률']} | {o['(가) A']} | {o['(나) 특징 M']} | {o['n']} |")
    # 물음 4
    Q4 = R['Q4']
    L += ['', '## 물음 4. 등급 엄격성(실제 a ≠ Mortal m)', '',
          '| 묶음 | n | best | good | inaccuracy | mistake | blunder | rule_violation | mistake+blunder | 95% 구간 | blunder | 95% 구간 | 리치 결정 |',
          '| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |']
    for name, v in Q4['cats'].items():
        g = v['grades']
        L.append(f"| {name} | {v['n']} | {g['best']} | {g['good']} | {g['inaccuracy']} | {g['mistake']} | {g['blunder']} | "
                 f"{g['rule_violation']} | {pct(v['mistake+blunder']['rate'])} | {ci_s(v['mistake+blunder']['ci'])} | "
                 f"{pct(v['blunder']['rate'])} | {ci_s(v['blunder']['ci'])} | {v['riichiAct']} |")
    sc = Q4['screen']
    sn = Q4['screenNarrow']
    L += ['', f"- {tag}: 동률 차례 mistake+blunder {pct(Q4['cats']['동률']['mistake+blunder']['rate'])} → **{Q4['verdict']}**",
          f"- 화면에 걸리는 몫: Mortal mistake · blunder {sc['mistakeBlunder']}차례 중 mhBest == actual {rr(sc['mhBestEqActual'])}"
          f" (매장 {sc['store']['mhBestEqActual'][0]}/{sc['store']['mhBestEqActual'][1]}, Wilson {ci_s(sc['store']['wilsonMhBestEqActual'])})",
          f"- 그중 a · m 동률 {rr(sc['ofThoseTieAM'])} · 거의 동률(≤1장) {rr(sc['ofThoseNearAM'])}"
          f" (매장 엔진 숫자 사실상 동률 {sc['store']['tie'][0]}/{sc['store']['tie'][1]})",
          f"- 좁힌 값(실제 패 ≠ Mortal 패): mistake · blunder {sn['mistakeBlunder']}차례 중 mhBest == actual {rr(sn['mhBestEqActual'])}"
          f" · 그중 a · m 동률 {rr(sn['ofThoseTieAM'])} · 거의 동률(≤1장) {rr(sn['ofThoseNearAM'])}",
          f"- 등급 전체 분포(주 묶음): {Q4['allGrades']}"]
    # 물음 5
    Q5 = R['Q5']
    L += ['', '## 물음 5. 실제 고단자 수와의 일치', '',
          '| 묶음 | 실제 = Mortal | 95% 구간 | 실제 = 엔진 | 95% 구간 | 차이 | 95% 구간 |', '| --- | --- | --- | --- | --- | --- | --- |']
    for k, v in Q5['actualEqMortal'].items():
        w = Q5['actualEqEngine'][k]
        d = Q5['diff'].get(k)
        dci = '-' if not d else f"{100 * d['ci'][0]:+.1f} ~ {100 * d['ci'][1]:+.1f}%p"
        L.append(f"| {k} | {v['num']}/{v['den']} ({pct(v['rate'])}) | {ci_s(v['ci'])} | {w['num']}/{w['den']} ({pct(w['rate'])}) | "
                 f"{ci_s(w['ci'])} | {pp(d['diff']) if d else '-'} | {dci} |")
    L += ['', '한계: Mortal 은 천봉류 고단자 패보로 배운 모델일 가능성이 커 이 비교는 Mortal 에 유리하다. "고단자를 더 닮았다" 이지 "더 강하다" 가 아니다.',
          '', '## 7. 깡 · 화료 · 유국 Q', '', f"- {R['kanQ']}", '', f"돈 시간 {R['secs']:.0f}초", '']
    return '\n'.join(L)


if __name__ == '__main__':
    main()
