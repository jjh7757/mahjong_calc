"""밀기 · 접기 판정 넓히기(A-2) — 1단계(고르기) · 2단계(판정) 채점 (2026-11-24).

설계서: docs/push_fold_widen_design_1124.md (2절 후보 F1 ~ F3 · P1 ~ P3, 3절 기준). 정의는 docs/push_fold_design_1122.md 3절.
결정 뽑기 = pf_eval.extract()(1122 3절) + explore_a2_fit140.attach()(탐색과 같은 함수로 칸을 붙임). 조건식은 탐색 스크립트의
칸 술어와 같은 꼴(값이 None 이면 거짓, '< x' = 미만, '≥ x' = 이상)로 적었다.

  python -X utf8 pf_widen.py stage1                 # 개발 나머지 60판(stage1_split 의 select 20 + val 40) — 고르기
  python -X utf8 pf_widen.py stage1 --fit-check     # 자기 확인: 맞춤 140판 — 설계서 2절 표 숫자와 같아야 함(출력 widen_fitcheck.*)
  python -X utf8 pf_widen.py test --joined <시험 판 맞붙인 파일>   # 2단계: 고른 규칙만 판정 — 아직 돌리지 않음

후보(모두 대상 차례 · 갈리는 차례(효율 패 위험 − 최소 위험 ≥ 5)에 더해)
  R3 = 버리기 전 3샹텐 이상
  F1 = R3 ∪ (2샹텐 ∧ 최소 위험 < 1 ∧ 국수지 < 2000)       국수지 = 효율 패 후보의 roundPoint
  F2 = R3 ∪ (2샹텐 ∧ 최소 위험 < 1 ∧ 갈림 ≥ 12)            갈림 = 효율 패 위험 − 최소 위험
  F3 = R3 ∪ (2샹텐 ∧ 최소 위험 < 1 ∧ 순 ≥ 13)              순 = junme
  P 공통 = 버리기 전 텐파이(shantenBefore ≤ 0) ∧ 효율 패를 버려도 텐파이(효율 패 후보의 shanten == 0)
  P1 = P 공통 ∧ 울음(menzen 아님) ∧ 국수지 ≥ 1000
  P2 = P 공통 ∧ 대기(waits) ≥ 7 ∧ 다마 타점(damaPoint) ≥ 2000
  P3 = P1 ∪ P2
지표(1122 5-2 의 꼴, 규칙 쪽 = F 면 "접음", P 면 "밂")
  1 잡은 결정 중 S42 가 규칙 쪽인 비율(판 단위 부트스트랩 1,000번, 씨 20261124 — pf_eval.boot)
  2 넓이 = 잡음 / 리치 차례(대상 차례) 전체
  3 잡았고 플레이어가 반대쪽(F: 밂, P: 접음)으로 한 결정 중 S42 가 규칙 쪽인 비율
  4 잡았고 플레이어가 규칙 쪽으로 한 결정 중 S42 도 규칙 쪽인 비율
고르기(3절 — 결과 보기 전에 코드에 박음): F · P 갈래마다, n ≥ 50 이고 지표 1 점 추정 ≥ 0.90 인 후보 중 넓이 최대 하나.
  동률이면 지표 1 큰 것 → 번호 작은 것. 없으면 그 갈래는 접음(시험 판을 열지 않음). n < 50 = "표본 부족"(고르지 않음).
판정(3절): 지표 1 점 추정 ≥ 0.90 이고 구간 아래 끝 ≥ 0.87 이면 통과.
"""
from __future__ import annotations

import argparse
import gzip
import json
import sys
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import pf_eval  # noqa: E402  (mxfit 를 sys.path 에 넣음)
import split  # noqa: E402
from explore_a2_fit140 import attach  # noqa: E402

pf_eval.SEED = 20261124
ROOT = Path(__file__).resolve().parents[3]
RES = ROOT / 'experiments' / 'paifu_review' / 'results'
STAGE1_JOINED = RES / 'mxfit' / 'stage1' / 'joined.jsonl.gz'
OUT = RES / 'pushfold'

PICK_MIN = 0.90
MIN_N = 50
PASS_POINT = 0.90
PASS_LOW = 0.87
FOLD_RULES = ('F1', 'F2', 'F3')
PUSH_RULES = ('P1', 'P2', 'P3')
RULES = FOLD_RULES + PUSH_RULES
RULE_TEXT = {
    'F1': 'R3 ∪ (2샹텐 ∧ 최소 위험 < 1 ∧ 국수지 < 2000)',
    'F2': 'R3 ∪ (2샹텐 ∧ 최소 위험 < 1 ∧ 갈림 ≥ 12)',
    'F3': 'R3 ∪ (2샹텐 ∧ 최소 위험 < 1 ∧ 순 ≥ 13)',
    'P1': '텐파이 유지 ∧ 울음 ∧ 국수지 ≥ 1000',
    'P2': '텐파이 유지 ∧ 대기 ≥ 7 ∧ 다마 타점 ≥ 2000',
    'P3': 'P1 ∪ P2',
}
# 맞춤 140판 자기 확인 기대값(설계서 2절 표): (n, 지표 1 소수 첫째 자리 %, 넓이 %)
FIT_EXPECT = {'F1': (821, 92.3, 8.2), 'F2': (665, 92.6, 6.6), 'F3': (530, 93.2, 5.3),
              'P1': (181, 90.6, 1.8), 'P2': (127, 90.6, 1.3)}


def lt(v, x) -> bool:
    return v is not None and v < x


def ge(v, x) -> bool:
    return v is not None and v >= x


def rule_flags(d: dict) -> dict[str, bool]:
    sp = d['split']
    sh = d['shantenBefore']
    r3 = sp and sh >= 3
    sh2safe = sp and sh == 2 and lt(d['riskMin'], 1)
    f1 = r3 or (sh2safe and lt(d['effRound'], 2000))
    f2 = r3 or (sh2safe and ge(d['gapEff'], 12))
    f3 = r3 or (sh2safe and ge(d['junme'], 13))
    tk = sp and sh <= 0 and d['effShanten'] == 0
    p1 = tk and not d['menzen'] and ge(d['effRound'], 1000)
    p2 = tk and ge(d['effWaits'], 7) and ge(d['effDama'], 2000)
    return {'R3': r3, 'F1': f1, 'F2': f2, 'F3': f3, 'P1': p1, 'P2': p2, 'P3': p1 or p2}


def side(R: str) -> tuple[str, str]:
    """(규칙 쪽 라벨, 반대쪽 라벨)."""
    return ('fold', 'push') if R in FOLD_RULES else ('push', 'fold')


def read_rows(path: Path, games: set[str]) -> tuple[list[dict], dict]:
    """games 밖의 줄은 json 을 풀기 전에 game 칸만 보고 버린다."""
    rows, seen = [], Counter()
    op = gzip.open if str(path).endswith('.gz') else open
    with op(path, 'rt', encoding='utf-8') as f:
        for line in f:
            if not line.strip():
                continue
            i = line.find('"game": "')
            g = line[i + 9:line.find('"', i + 9)]
            if g not in games:
                seen['outside'] += 1
                continue
            r = json.loads(line)
            assert r['game'] == g
            seen['inside'] += 1
            rows.append(r)
    return rows, dict(seen)


def decisions(rows: list[dict], games: set[str]) -> tuple[list[dict], dict]:
    ds, excl = pf_eval.extract(rows)
    ds = attach(ds, rows, games)
    for d in ds:
        d.update(rule_flags(d))
    return ds, excl


def evaluate(ds: list[dict], games: list[str]) -> dict:
    n_all = len(ds)
    res = {'games': len(games), 'gamesWithTargets': len({d['game'] for d in ds}), 'targets': n_all,
           'splitDecisions': sum(d['split'] for d in ds), 'rules': {}}
    for R in RULES + ('R3',):
        rs, opp = side(R) if R != 'R3' else ('fold', 'push')
        caught = [d for d in ds if d[R]]
        res['rules'][R] = {
            'caught': len(caught),
            'm1': pf_eval.boot(ds, games, (lambda rs: lambda d: d['s42'] == rs)(rs), (lambda R: lambda d: d[R])(R)),
            'm2_breadthAll': len(caught) / n_all if n_all else None,
            'm3_playerOpp': pf_eval.boot(ds, games, (lambda rs: lambda d: d['s42'] == rs)(rs),
                                         (lambda R, opp: lambda d: d[R] and d['player'] == opp)(R, opp)),
            'm4_playerSame': pf_eval.boot(ds, games, (lambda rs: lambda d: d['s42'] == rs)(rs),
                                          (lambda R, rs: lambda d: d[R] and d['player'] == rs)(R, rs)),
            'ruleSide': rs,
            'playerLabels': dict(Counter(d['player'] for d in caught)),
            's42Labels': dict(Counter(d['s42'] for d in caught)),
        }
    return res


def pick(res: dict, group: tuple[str, ...]) -> dict:
    short = [R for R in group if res['rules'][R]['caught'] < MIN_N]
    ok = [R for R in group if R not in short and res['rules'][R]['m1']['rate'] is not None
          and res['rules'][R]['m1']['rate'] >= PICK_MIN]
    if not ok:
        return {'chosen': None, 'eligible': [], 'smallSample': short, 'verdict': '없음 → 접음(시험 판을 열지 않음)'}
    ok.sort(key=lambda R: (-res['rules'][R]['m2_breadthAll'], -res['rules'][R]['m1']['rate'], group.index(R)))
    return {'chosen': ok[0], 'eligible': ok, 'smallSample': short, 'verdict': f'{ok[0]} 고름'}


def pct(x) -> str:
    return '-' if x is None else f'{100 * x:.1f}%'


def ci(b: dict) -> str:
    return '-' if b['ci95'] is None else f"{pct(b['ci95'][0])} ~ {pct(b['ci95'][1])}"


def frac(b: dict) -> str:
    return f"{b['num']}/{b['den']} = {pct(b['rate'])} ({ci(b)})"


def md(title: str, res: dict, excl: dict, extra: list[str]) -> str:
    L = [f'# {title}', '',
         f"판 {res['games']}판(대상 차례 있는 판 {res['gamesWithTargets']}) · 리치 차례(대상 차례) {res['targets']} · "
         f"갈리는 결정 {res['splitDecisions']}", '',
         '거른 줄(앞 사유부터 하나만): ' + ' · '.join(f'{k} {v}' for k, v in excl.items()), '',
         f'부트스트랩: 판 단위 {pf_eval.NB}번, 씨 {pf_eval.SEED}. 규칙 쪽 = F 는 S42 접음(위험 차 < 2), P 는 S42 밂(위험 차 ≥ 5).', '',
         '| 후보 | 조건 | n | 지표 1 S42 규칙 쪽 (95% 구간) | 넓이(리치 차례 중) | 지표 3 플레이어 반대쪽 중 S42 규칙 쪽 (구간) | 지표 4 플레이어 규칙 쪽 중 S42 도 (구간) |',
         '| --- | --- | --- | --- | --- | --- | --- |']
    for R in RULES + ('R3',):
        m = res['rules'][R]
        txt = RULE_TEXT.get(R, '(참고) 버리기 전 3샹텐 이상 — F1 ~ F3 에 들어 있음')
        L.append(f"| {R} | {txt} | {m['caught']} | {frac(m['m1'])} | {pct(m['m2_breadthAll'])} | {frac(m['m3_playerOpp'])} | {frac(m['m4_playerSame'])} |")
    L += ['', '| 후보 | 플레이어 밂 · 접음 · 중간 | S42 밂 · 접음 · 중간 |', '| --- | --- | --- |']
    for R in RULES + ('R3',):
        m = res['rules'][R]
        f = lambda c: f"{c.get('push', 0)} · {c.get('fold', 0)} · {c.get('mid', 0)}"  # noqa: E731
        L.append(f"| {R} | {f(m['playerLabels'])} | {f(m['s42Labels'])} |")
    return '\n'.join(L + [''] + extra) + '\n'


ROW_KEYS = ('game', 'kyoku', 'seat', 'k', 'shantenBefore', 'riskMin', 'effTile', 'effRisk', 's42Tile', 's42Risk',
            'actualTile', 'actualRisk', 'gapEff', 'gapS42', 'gapActual', 'split', 's42', 'player', 'effRound', 'junme',
            'effShanten', 'menzen', 'effWaits', 'effDama') + ('R3',) + RULES


def write_rows(path: Path, ds: list[dict], part_of=None):
    with open(path, 'w', encoding='utf-8', newline='\n') as f:
        for d in ds:
            o = {k: d[k] for k in ROW_KEYS}
            if part_of:
                o['part'] = part_of(d['game'])
            f.write(json.dumps(o, ensure_ascii=False) + '\n')


def cmd_stage1(a):
    s1 = split.stage1_split()
    parts = ['fit'] if a.fit_check else ['select', 'val']
    games = sorted(g for p in parts for g in s1[p])
    assert len(games) == (140 if a.fit_check else 60)
    gs = set(games)
    if not a.fit_check:
        assert not (gs & set(s1['fit'])), '맞춤 140판이 섞임'
    rows, seen = read_rows(Path(a.joined), gs)
    ds, excl = decisions(rows, gs)
    res = evaluate(ds, games)
    res['part'] = '+'.join(parts)
    res['joined'] = str(a.joined)
    res['joinedLines'] = seen
    res['excluded'] = excl
    out = Path(a.out_dir)
    out.mkdir(parents=True, exist_ok=True)
    part_map = {g: p for p, v in s1.items() for g in v}
    extra = []
    if a.fit_check:
        tag = 'widen_fitcheck'
        chk, okall = {}, True
        for R, (n, r, b) in FIT_EXPECT.items():
            m = res['rules'][R]
            got = (m['caught'], round(100 * m['m1']['rate'], 1), round(100 * m['m2_breadthAll'], 1))
            ok = got == (n, r, b)
            okall &= ok
            chk[R] = {'expect': [n, r, b], 'got': list(got), 'same': ok}
        chk['targets'] = {'expect': 10030, 'got': res['targets'], 'same': res['targets'] == 10030}
        okall &= res['targets'] == 10030
        res['fitCheck'] = {'pass': okall, 'items': chk}
        extra += ['## 자기 확인(맞춤 140판 — 설계서 2절 표)', '', '| 후보 | 기대 n · 지표 1 · 넓이 | 이번 | 같음 |', '| --- | --- | --- | --- |']
        for R, v in chk.items():
            extra.append(f"| {R} | {v['expect']} | {v['got']} | {v['same']} |")
        extra += ['', f"**통과: {okall}**"]
        title = '밀기 · 접기 넓히기 — 자기 확인(맞춤 140판, 탐색에 쓴 판)'
    else:
        tag = 'widen_stage1'
        res['pick'] = {'F': pick(res, FOLD_RULES), 'P': pick(res, PUSH_RULES)}
        extra += ['## 1단계 고르기(설계서 3절 — 결과 보기 전 코드에 박음)', '',
                  f'- 기준: 갈래마다 n ≥ {MIN_N} 이고 지표 1 점 추정 ≥ 90% 인 후보 중 넓이(리치 차례 중) 최대. 동률이면 지표 1 큰 것 → 번호 작은 것.']
        for g, name in (('F', '접는 자리'), ('P', '미는 자리')):
            pk = res['pick'][g]
            extra.append(f"- {name}({g}): 지표 1 ≥ 90% · n ≥ {MIN_N} 인 후보 {', '.join(pk['eligible']) or '없음'} · "
                         f"표본 부족(n < {MIN_N}) {', '.join(pk['smallSample']) or '없음'} → **{pk['verdict']}**")
        title = '밀기 · 접기 넓히기 1단계 — 개발 나머지 60판(고르기 20 + 검증 40)'
    (out / f'{tag}.json').write_text(json.dumps(res, ensure_ascii=False, indent=1) + '\n', encoding='utf-8', newline='\n')
    write_rows(out / f'{tag}_rows.jsonl', ds, part_map.__getitem__)
    text = md(title, res, excl, extra)
    (out / f'{tag}.md').write_text(text, encoding='utf-8', newline='\n')
    print(text)
    if a.fit_check and not res['fitCheck']['pass']:
        sys.exit(1)


def test_games() -> list[str]:
    """2단계 시험 판 — 설계서 4절 제안(599판 ID 순 201 ~ 400번째). 사용자 결정 전 제안 값."""
    return split.test599_games()[200:400]


def cmd_test(a):
    games = test_games()
    gs = set(games)
    s1 = split.stage1_split()
    assert not (gs & {g for v in s1.values() for g in v}), '개발 판이 섞임'
    assert not (gs & set(split.test599_games()[:200])), 'R3 판정에 쓴 시험 2 판이 섞임'
    rows, seen = read_rows(Path(a.joined), gs)
    if seen.get('outside'):
        raise SystemExit(f"시험 판 밖의 줄 {seen['outside']} — 맞붙인 파일이 잘못됨")
    s1j = json.loads(Path(a.stage1_json).read_text(encoding='utf-8'))
    chosen = [s1j['pick'][g]['chosen'] for g in ('F', 'P') if s1j['pick'][g]['chosen']]
    if not chosen:
        raise SystemExit('1단계에서 고른 규칙이 없음 — 시험 판을 채점하지 않는다')
    ds, excl = decisions(rows, gs)
    res = evaluate(ds, games)
    res['part'] = 'test(599판 ID 순 201 ~ 400)'
    res['joined'] = str(a.joined)
    res['joinedLines'] = seen
    res['excluded'] = excl
    res['chosen'] = chosen
    res['judge'] = {}
    extra = ['## 2단계 판정(설계서 3절) — 고른 규칙만 판정, 나머지 줄은 참고', '']
    for R in chosen:
        m1 = res['rules'][R]['m1']
        ok = m1['rate'] is not None and m1['ci95'] is not None and m1['rate'] >= PASS_POINT and m1['ci95'][0] >= PASS_LOW
        res['judge'][R] = {'pass': ok}
        extra.append(f"- {R}({RULE_TEXT[R]}): 지표 1 {pct(m1['rate'])}, 구간 아래 끝 {pct(m1['ci95'][0] if m1['ci95'] else None)} → "
                     f"**{'통과' if ok else '접음'}**(기준: 점 추정 ≥ 90% · 아래 끝 ≥ 87%)")
    out = Path(a.out_dir)
    out.mkdir(parents=True, exist_ok=True)
    (out / 'widen_test.json').write_text(json.dumps(res, ensure_ascii=False, indent=1) + '\n', encoding='utf-8', newline='\n')
    write_rows(out / 'widen_test_rows.jsonl', ds)
    text = md('밀기 · 접기 넓히기 2단계 — 시험 판', res, excl, extra)
    (out / 'widen_test.md').write_text(text, encoding='utf-8', newline='\n')
    print(text)


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest='cmd', required=True)
    p1 = sub.add_parser('stage1')
    p1.add_argument('--joined', default=str(STAGE1_JOINED))
    p1.add_argument('--fit-check', action='store_true', help='맞춤 140판으로 설계서 2절 숫자 대조(출력 widen_fitcheck.*)')
    p1.add_argument('--out-dir', default=str(OUT))
    p2 = sub.add_parser('test')
    p2.add_argument('--joined', required=True)
    p2.add_argument('--stage1-json', default=str(OUT / 'widen_stage1.json'))
    p2.add_argument('--out-dir', default=str(OUT))
    a = ap.parse_args()
    {'stage1': cmd_stage1, 'test': cmd_test}[a.cmd](a)


if __name__ == '__main__':
    main()
