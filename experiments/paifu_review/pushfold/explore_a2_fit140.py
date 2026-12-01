"""밀기 · 접기 넓히기 — 후보 조건 탐색 a2 (2026-11-24). 설계용 탐색 — 판정 아님. 맞춤 140판만 본다.

판: split.stage1_split()['fit'] = 개발 200판의 ID 순 앞 140판(explore_fit140*.py 의 sorted(games)[:140] 과 같음 — 대조함).
    split.fit_games() 는 개발 ID 순 앞 160판(1단계 고르기 20판 포함)이라 쓰지 않는다. 맞붙인 파일에서 이 140판 밖의 줄은
    읽는 즉시 버리고(json 을 풀기 전 game 칸만 보고), 140판 밖 줄이 결정에 하나라도 들면 멈춘다.
정의: pf_eval.extract() 를 그대로 쓴다(설계서 3절 — 대상 차례 · 위험 mixed34 · 효율 패 B1 · 갈리는 차례 5%p · 밀었다 ≥ 5 /
    접었다 < 2 · S42 접음). C3(울기 상대)은 riichiSeats 가 빈 줄에 riichiSeats := riskSeats 를 넣은 사본으로 같은 extract 를 부른다
    (거르기 · 위험 · 라벨 계산이 한 글자도 다르지 않게). 결정 행의 (game, kyoku, seat, k) 로 원래 줄의 칸(wallLeft 등)을 붙인다.
부트스트랩: pf_eval.boot(판 단위, 1,000번) — 씨만 20261124 로 바꿔 부름.

  python -X utf8 experiments/paifu_review/pushfold/explore_a2_fit140.py
  → experiments/paifu_review/results/pushfold/explore_a2_fit140.md · .json
"""
from __future__ import annotations

import gzip
import itertools
import json
import sys
import time
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import pf_eval  # noqa: E402  (pf_eval 이 mxfit 경로를 sys.path 에 넣음)
import split  # noqa: E402

pf_eval.SEED = 20261124
ROOT = Path(__file__).resolve().parents[3]
JOINED = ROOT / 'experiments' / 'paifu_review' / 'results' / 'mxfit' / 'stage1' / 'joined.jsonl.gz'
OUT = ROOT / 'experiments' / 'paifu_review' / 'results' / 'pushfold'
fold = pf_eval.fold

C1_RATE, C1_N = 0.92, 150
C1_NEAR = 0.88
C2_RATE, C2_N = 0.90, 100
C2_NEAR = 0.86
NEAR_TOP = 12
YN = {True: '예', False: '아니오'}


# ---------------------------------------------------------------- 읽기
def read_fit(games: set[str]) -> tuple[list[dict], dict]:
    rows, seen = [], Counter()
    with gzip.open(JOINED, 'rt', encoding='utf-8') as f:
        for line in f:
            if not line.strip():
                continue
            i = line.find('"game": "')
            g = line[i + 9:line.find('"', i + 9)]
            if g not in games:
                seen['outside(풀지 않고 버림)'] += 1
                continue
            r = json.loads(line)
            assert r['game'] == g
            seen['inside'] += 1
            rows.append(r)
    return rows, dict(seen)


def attach(ds: list[dict], rows: list[dict], games: set[str]) -> list[dict]:
    by = {(r['game'], r['kyoku'], r['seat'], r['k']): r for r in rows}
    out = []
    for d in ds:
        assert d['game'] in games, '맞춤 140판 밖의 결정'
        r = by[(d['game'], d['kyoku'], d['seat'], d['k'])]
        cand = {fold(c['tile']): c for c in r['candidates']}
        e = cand[d['effTile']]
        sc = r['scores']
        me = sc[r['seat']]
        rank = 1 + sum(1 for i, s in enumerate(sc) if s > me or (s == me and i < r['seat']))
        o = dict(d)
        o.update(wall=r['wallLeft'], junme=r['junme'], dealer=bool(r['dealer']), melds=r['heroMelds'],
                 menzen=bool(r['menzen']), nri=len(r.get('riichiSeats') or []), nrisk=len(r.get('riskSeats') or []),
                 maxTR=r.get('maxTenpaiRate'), rank=rank, riichiDeclared=bool(r.get('riichiDeclared')),
                 afterRiichi=bool(r.get('afterRiichi')), s42Top=r['s42'].get('topAction'),
                 effShanten=e.get('shanten'), effWaits=e.get('waits'), effDama=e.get('damaPoint'),
                 effRiichiPt=e.get('riichiPoint'), effAgari=e.get('agariRate'), effRound=e.get('roundPoint'),
                 riskAllZeroCands=all((c.get('risk') or 0) == 0 for c in r['candidates']))
        out.append(o)
    return out


# ---------------------------------------------------------------- 셈
def rate(xs, num) -> tuple[int, int, float | None]:
    n = len(xs)
    k = sum(1 for x in xs if num(x))
    return k, n, (k / n if n else None)


def bci(ds_all, games, num, den) -> list[float] | None:
    b = pf_eval.boot(ds_all, games, num, den)
    return b['ci95']


def pct(x) -> str:
    return '-' if x is None else f'{100 * x:.1f}%'


def cis(c) -> str:
    return '-' if not c else f'{100 * c[0]:.1f} ~ {100 * c[1]:.1f}'


# 차원: (이름, [(라벨, 술어)], 표에 보일 기본 칸 라벨 목록 — 나머지는 누적 칸이라 묶음 찾기에만)
def bins(name, key, edges, fmt=None, cum=True, show_all=False):
    """edges = 오름차순 경계. 칸 [e_i, e_{i+1}). 누적 칸: '< e' 와 '≥ e'."""
    preds, base = [], []
    lo = None
    for i in range(len(edges) + 1):
        a = edges[i - 1] if i > 0 else None
        b = edges[i] if i < len(edges) else None
        if a is None:
            lab = f'< {b}'
            p = (lambda b: lambda d: key(d) is not None and key(d) < b)(b)
        elif b is None:
            lab = f'≥ {a}'
            p = (lambda a: lambda d: key(d) is not None and key(d) >= a)(a)
        else:
            lab = f'{a} ~ {b}'
            p = (lambda a, b: lambda d: key(d) is not None and a <= key(d) < b)(a, b)
        preds.append((lab, p))
        base.append(lab)
    if cum:
        for e in edges[1:]:
            preds.append((f'< {e}', (lambda e: lambda d: key(d) is not None and key(d) < e)(e)))
        for e in edges[:-1]:
            preds.append((f'≥ {e}', (lambda e: lambda d: key(d) is not None and key(d) >= e)(e)))
    seen, uniq = set(), []
    for lab, p in preds:
        if lab not in seen:
            seen.add(lab)
            uniq.append((lab, p))
    return (name, uniq, base)


def cats(name, key, labels):
    preds = [(str(lab), (lambda lab: lambda d: key(d) == lab)(lab)) for lab in labels]
    return (name, preds, [str(lab) for lab in labels])


def single_tables(ds, games, num, dims):
    out = []
    for name, preds, base in dims:
        rows = []
        for lab, p in preds:
            if lab not in base:
                continue
            g = [d for d in ds if p(d)]
            k, n, r = rate(g, num)
            ci = bci(ds, games, num, p) if n else None
            rows.append({'label': lab, 'n': n, 'k': k, 'rate': r, 'ci95': ci})
        out.append({'dim': name, 'rows': rows})
    return out


def pair_search(ds, num, dims, min_rate, min_n, near_lo, also_single=True):
    hits, near = [], []
    cands = []
    if also_single:
        for name, preds, _ in dims:
            for lab, p in preds:
                cands.append(([(name, lab)], [p]))
    for (n1, p1, _), (n2, p2, _) in itertools.combinations(dims, 2):
        for (l1, f1), (l2, f2) in itertools.product(p1, p2):
            cands.append(([(n1, l1), (n2, l2)], [f1, f2]))
    for conds, fs in cands:
        g = [d for d in ds if all(f(d) for f in fs)]
        k, n, r = rate(g, num)
        if n >= min_n and r is not None:
            item = {'conds': conds, 'n': n, 'k': k, 'rate': r, 'fs': fs}
            if r >= min_rate:
                hits.append(item)
            elif r >= near_lo:
                near.append(item)
    hits.sort(key=lambda x: (-x['n'], -x['rate']))
    near.sort(key=lambda x: (-x['rate'], -x['n']))
    return hits, near, len(cands)


def cond_txt(conds) -> str:
    return ' · '.join(f'{a} {b}' for a, b in conds)


# ---------------------------------------------------------------- 갈래
def main():
    t0 = time.time()
    s1 = split.stage1_split()
    fit_list = s1['fit']
    fit = set(fit_list)
    assert len(fit) == 140
    assert not (fit & set(s1['select'])) and not (fit & set(s1['val']))
    fit160 = split.fit_games()
    rows, seen = read_fit(fit)
    games_in_file = sorted({r['game'] for r in rows})
    check = {'fitGames': len(fit_list), 'fitRange': [fit_list[0], fit_list[-1]],
             'split.fit_games()_len': len(fit160), 'fit140_is_prefix_of_fit_games()': fit160[:140] == fit_list,
             'joinedLines': seen, 'fitGamesInJoined': len(games_in_file)}

    # ---- 리치 차례(C1 · C2) — pf_eval.extract 그대로
    ds_r, excl_r = pf_eval.extract(rows)
    ds_r = attach(ds_r, rows, fit)
    tenp = lambda d: d['shantenBefore'] <= 0  # noqa: E731
    shb = lambda d: min(max(d['shantenBefore'], 0), 3)  # noqa: E731
    split_r = [d for d in ds_r if d['split']]
    fold_ = lambda d: d['s42'] == 'fold'  # noqa: E731
    push_ = lambda d: d['s42'] == 'push'  # noqa: E731
    selfcheck = {'riichiDecisions': len(ds_r), 'split': len(split_r), 'splitRate': len(split_r) / len(ds_r), 'byShanten': {}}
    for s in range(4):
        g = [d for d in split_r if shb(d) == s]
        k, n, r = rate(g, fold_)
        selfcheck['byShanten'][str(s)] = {'n': n, 's42Fold': r, 'ci95': bci(ds_r, fit_list, fold_, (lambda s: lambda d: d['split'] and shb(d) == s)(s))}
    g2p = [d for d in split_r if d['shantenBefore'] >= 2]
    selfcheck['R1'] = {'n': len(g2p), 's42Fold': rate(g2p, fold_)[2]}
    selfcheck['excluded'] = excl_r
    selfcheck['afterRiichiInDecisions'] = sum(d['afterRiichi'] for d in ds_r)
    check['selfcheck'] = selfcheck
    N_R = len(ds_r)

    # ================= C1
    c1 = [d for d in split_r if d['shantenBefore'] == 2]
    c1den = lambda d: d['split'] and d['shantenBefore'] == 2  # noqa: E731
    rp_edges = [0, 500, 1000, 2000]
    dims1 = [
        bins('최소 위험', lambda d: d['riskMin'], [1e-9, 1, 3]),
        cats('리치 인원', lambda d: '2+' if d['nri'] >= 2 else '1', ['1', '2+']),
        bins('남은 패', lambda d: d['wall'], [20, 30, 40, 50]),
        bins('순', lambda d: d['junme'], [7, 10, 13]),
        cats('hero 친', lambda d: YN[d['dealer']], ['예', '아니오']),
        cats('hero 울기 수', lambda d: '2+' if d['melds'] >= 2 else str(d['melds']), ['0', '1', '2+']),
        bins('효율 패 위험', lambda d: d['effRisk'], [3, 8, 18]),
        bins('갈림 크기', lambda d: d['gapEff'], [8, 12, 18]),
        bins('효율 패 국수지', lambda d: d['effRound'], rp_edges),
        cats('hero 순위', lambda d: d['rank'], [1, 2, 3, 4]),
    ]
    # 최소 위험 칸 라벨 정리: [1e-9 경계는 '0 초과'] — 표 라벨을 사람이 읽게 바꿈
    dims1[0] = relabel_rmin(dims1[0])
    c1_tab = single_tables(c1, fit_list, fold_, dims1)
    # 단일 표의 부트스트랩은 분모를 "c1 안의 그 칸" 으로 — single_tables 는 ds=c1 로 부르므로 c1 밖은 boot 에 안 들어감(판 목록은 140 전체)
    k, n, r = rate(c1, fold_)
    c1_head = {'n': n, 'k': k, 'rate': r, 'ci95': bci(ds_r, fit_list, fold_, c1den)}
    hits1, near1, ncand1 = pair_search(c1, fold_, dims1, C1_RATE, C1_N, C1_NEAR)
    r3 = lambda d: d['split'] and d['shantenBefore'] >= 3  # noqa: E731
    k3, n3, rr3 = rate([d for d in ds_r if r3(d)], fold_)
    r3_head = {'n': n3, 'k': k3, 'rate': rr3, 'ci95': bci(ds_r, fit_list, fold_, r3), 'breadthAll': n3 / N_R}

    def union_stats(item):
        fs = item['fs']
        u = lambda d: r3(d) or (c1den(d) and all(f(d) for f in fs))  # noqa: E731
        g = [d for d in ds_r if u(d)]
        k, n, r = rate(g, fold_)
        return {'n': n, 'k': k, 'rate': r, 'ci95': bci(ds_r, fit_list, fold_, u), 'breadthAll': n / N_R,
                'addOverR3': n - n3, 'condBreadthAll': item['n'] / N_R,
                'condCi95': bci(ds_r, fit_list, fold_, lambda d: c1den(d) and all(f(d) for f in fs))}

    for it in hits1 + near1[:NEAR_TOP]:
        it['union'] = union_stats(it)
    # 같은 조건을 3샹텐 이상에도 붙인 것(2샹텐 이상 ∧ 조건) — 참고
    for it in hits1 + near1[:NEAR_TOP]:
        fs = it['fs']
        g = [d for d in split_r if d['shantenBefore'] >= 2 and all(f(d) for f in fs)]
        k, n, r = rate(g, fold_)
        it['sh2plusAnd'] = {'n': n, 'rate': r, 'breadthAll': n / N_R}

    # ================= C2
    c2_all_tenpai = [d for d in split_r if tenp(d)]
    c2 = [d for d in c2_all_tenpai if d['effShanten'] == 0]
    c2den = lambda d: d['split'] and tenp(d) and d['effShanten'] == 0  # noqa: E731
    c2_info = {'tenpaiSplit': len(c2_all_tenpai), 'effKeepsTenpai': len(c2),
               'effBreaksTenpai': sum(1 for d in c2_all_tenpai if d['effShanten'] != 0),
               'effShantenNone': sum(1 for d in c2_all_tenpai if d['effShanten'] is None),
               'shantenBeforeNeg1': sum(1 for d in c2_all_tenpai if d['shantenBefore'] < 0),
               'afterRiichi': sum(d['afterRiichi'] for d in c2), 'riichiDeclared': sum(d['riichiDeclared'] for d in c2),
               's42TopRiichi': sum(1 for d in c2 if d['s42Top'] == 'Riichi'),
               'pushRateAllTenpaiSplit': rate(c2_all_tenpai, push_)[2], 'foldRateAllTenpaiSplit': rate(c2_all_tenpai, fold_)[2]}
    dims2 = [
        bins('효율 패 대기 장수', lambda d: d['effWaits'], [3, 5, 7, 9]),
        bins('다마 타점', lambda d: d['effDama'], [1, 2000, 4000, 8000]),
        bins('리치 타점', lambda d: d['effRiichiPt'], [1, 2000, 4000, 8000]),
        cats('역 없음(다마 0)', lambda d: YN[(d['effDama'] or 0) <= 0], ['예', '아니오']),
        bins('화료율', lambda d: d['effAgari'], [20, 30, 40, 50]),
        bins('순', lambda d: d['junme'], [7, 10, 13]),
        bins('남은 패', lambda d: d['wall'], [20, 30, 40, 50]),
        cats('hero 친', lambda d: YN[d['dealer']], ['예', '아니오']),
        cats('hero 멘젠', lambda d: YN[d['menzen']], ['예', '아니오']),
        cats('리치 인원', lambda d: '2+' if d['nri'] >= 2 else '1', ['1', '2+']),
        bins('효율 패 위험', lambda d: d['effRisk'], [3, 8, 18]),
        relabel_rmin(bins('최소 위험', lambda d: d['riskMin'], [1e-9, 1, 3])),
        bins('효율 패 국수지', lambda d: d['effRound'], [0, 1000, 2000, 4000]),
    ]
    c2_tab = single_tables(c2, fit_list, push_, dims2)
    k, n, r = rate(c2, push_)
    c2_head = {'n': n, 'k': k, 'rate': r, 'ci95': bci(ds_r, fit_list, push_, c2den),
               'foldRate': rate(c2, fold_)[2], 'midRate': rate(c2, lambda d: d['s42'] == 'mid')[2]}
    hits2, near2, ncand2 = pair_search(c2, push_, dims2, C2_RATE, C2_N, C2_NEAR)
    for it in hits2 + near2[:NEAR_TOP]:
        fs = it['fs']
        it['ci95'] = bci(ds_r, fit_list, push_, lambda d: c2den(d) and all(f(d) for f in fs))
        it['breadthAll'] = it['n'] / N_R

    # ================= C3 — 울기 상대(리치 없음)
    rows_m = []
    for r in rows:
        if not r.get('riichiSeats') and r.get('riskSeats'):
            rr = dict(r)
            rr['riichiSeats'] = list(r['riskSeats'])  # extract 의 "남 리치 있음" 거르기를 riskSeats 로 대신
            rr['_origRiichi'] = []
            rows_m.append(rr)
    ds_m, excl_m = pf_eval.extract(rows_m)
    ds_m = attach(ds_m, rows_m, fit)
    for d in ds_m:
        d['nri'] = 0  # 원래 riichiSeats 는 빔
    N_M = len(ds_m)
    split_m = [d for d in ds_m if d['split']]
    c3_sh = []
    for s in range(4):
        g = [d for d in split_m if shb(d) == s]
        k, n, r = rate(g, fold_)
        den = (lambda s: lambda d: d['split'] and shb(d) == s)(s)
        c3_sh.append({'shanten': s, 'all': sum(1 for d in ds_m if shb(d) == s), 'n': n, 'k': k, 'rate': r,
                      'ci95': bci(ds_m, fit_list, fold_, den), 'pushRate': rate(g, push_)[2]})
    dims3 = [
        bins('maxTenpaiRate', lambda d: d['maxTR'], [40, 55, 70, 85]),
        cats('울기 위협 자리 수', lambda d: '2+' if d['nrisk'] >= 2 else '1', ['1', '2+']),
        relabel_rmin(bins('최소 위험', lambda d: d['riskMin'], [1e-9, 1, 3])),
        bins('효율 패 위험', lambda d: d['effRisk'], [8, 18]),
        bins('남은 패', lambda d: d['wall'], [20, 30, 40]),
    ]
    c3_tabs = {}
    for lab, cond in (('3+', lambda d: d['shantenBefore'] >= 3), ('2', lambda d: d['shantenBefore'] == 2),
                      ('2+', lambda d: d['shantenBefore'] >= 2)):
        g = [d for d in split_m if cond(d)]
        c3_tabs[lab] = single_tables(g, fit_list, fold_, dims3)
    c3_info = {'meldThreatDecisions': N_M, 'split': len(split_m), 'splitRate': len(split_m) / N_M if N_M else None,
               'excluded': excl_m,
               'rowsNoRiichiWithRiskSeats': len(rows_m),
               'riskZeroAllCands': sum(1 for d in ds_m if d['riskAllZeroCands']),
               'maxTRle15': sum(1 for d in ds_m if (d['maxTR'] or 0) <= 15)}
    # 울기 위협 자리 외(멘젠 · 리치 없음 · 버림 16장 이상 → 다마 텐파이율 > 15)도 mixed34 에 섞이는지: riskSeats 가 비고 리치도 없는 줄 중
    # 위험이 0 아닌 후보가 있는 줄 수
    no_threat = [r for r in rows if not r.get('riichiSeats') and not r.get('riskSeats') and not r.get('afterRiichi') and r.get('candidates')]
    c3_info['noThreatRows'] = len(no_threat)
    c3_info['noThreatRowsWithNonzeroRisk'] = sum(1 for r in no_threat if any((c.get('risk') or 0) > 0 for c in r['candidates']))

    # ---- 3+ · 2 에서 묶음 찾기(참고, C1 과 같은 기준 92% · n ≥ 150 은 n 이 모자랄 수 있어 n ≥ 50 도)
    c3_pairs = {}
    for lab, cond in (('2+', lambda d: d['shantenBefore'] >= 2),):
        g = [d for d in split_m if cond(d)]
        h, nr, _ = pair_search(g, fold_, dims3, 0.90, 50, 0.85)
        for it in h + nr[:NEAR_TOP]:
            fs = it['fs']
            it['ci95'] = bci(ds_m, fit_list, fold_, (lambda fs, cond: lambda d: d['split'] and cond(d) and all(f(d) for f in fs))(fs, cond))
            it['breadthMeld'] = it['n'] / N_M
        c3_pairs[lab] = {'hits': h, 'near': nr[:NEAR_TOP]}

    elapsed = time.time() - t0
    res = {'check': check, 'N_riichi': N_R,
           'C1': {'head': c1_head, 'R3': r3_head, 'tables': c1_tab, 'hits': strip(hits1), 'near': strip(near1[:NEAR_TOP]),
                  'nCandidates': ncand1, 'criteria': {'rate': C1_RATE, 'n': C1_N, 'near': C1_NEAR}},
           'C2': {'info': c2_info, 'head': c2_head, 'tables': c2_tab, 'hits': strip(hits2), 'near': strip(near2[:NEAR_TOP]),
                  'nCandidates': ncand2, 'criteria': {'rate': C2_RATE, 'n': C2_N, 'near': C2_NEAR}},
           'C3': {'info': c3_info, 'byShanten': c3_sh, 'tables': c3_tabs,
                  'pairs2plus': {k: {'hits': strip(v['hits']), 'near': strip(v['near'])} for k, v in c3_pairs.items()}},
           'seconds': elapsed}
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / 'explore_a2_fit140.json').write_text(json.dumps(res, ensure_ascii=False, indent=1) + '\n', encoding='utf-8', newline='\n')
    text = render(res)
    (OUT / 'explore_a2_fit140.md').write_text(text, encoding='utf-8', newline='\n')
    print(text)
    print(f'걸린 시간 {elapsed:.1f}초')


def relabel_rmin(dim):
    name, preds, base = dim
    m = {'< 1e-09': '0', '1e-09 ~ 1': '0 초과 ~ 1', '1 ~ 3': '1 ~ 3', '≥ 3': '≥ 3', '< 1': '< 1', '< 3': '< 3',
         '≥ 1e-09': '> 0', '≥ 1': '≥ 1'}
    return (name, [(m.get(l, l), p) for l, p in preds], [m.get(l, l) for l in base])


def strip(items):
    return [{k: v for k, v in it.items() if k != 'fs'} for it in items]


# ---------------------------------------------------------------- 글
def tab_md(tables, what):
    L = []
    for t in tables:
        L.append(f"| **{t['dim']}** | | | |")
        for r in t['rows']:
            L.append(f"| {r['label']} | {r['n']} | {pct(r['rate'])} | {cis(r['ci95'])} |")
    return [f'| 조건 · 칸 | n | {what} | 95% 구간 |', '| --- | --- | --- | --- |'] + L


def render(res):
    ck = res['check']
    sc = ck['selfcheck']
    L = ['# 밀기 · 접기 넓히기 — 후보 조건 탐색 a2 (맞춤 140판, 2026-11-24)', '',
         '설계용 탐색 — 판정 아님. 맞춤 140판(`split.stage1_split()["fit"]`, 개발 ID 순 앞 140판)만 읽음. 정의는 `pf_eval.extract()` 그대로(설계서 3절).',
         f"부트스트랩: 판 단위 1,000번, 씨 20261124(`pf_eval.boot`), 판 목록 = 맞춤 140판 전체. 표의 % 는 S42 라벨 비율.", '',
         '## 0. 자기 확인', '',
         f"- 판: 맞춤 {ck['fitGames']}판({ck['fitRange'][0]} ~ {ck['fitRange'][1]}), 맞붙인 파일에서 찾은 판 {ck['fitGamesInJoined']} · 줄 {ck['joinedLines']}.",
         f"- `split.fit_games()` 는 {ck['split.fit_games()_len']}판(개발 ID 순 앞 160 — 1단계 고르기 20판 포함)이라 쓰지 않음. 앞 140 = 맞춤 140: {ck['fit140_is_prefix_of_fit_games()']}.",
         f"- 리치 차례 {sc['riichiDecisions']}결정(설계서 10,030) · 갈리는 결정 {sc['split']}({pct(sc['splitRate'])}, 설계서 43%).",
         f"- 거른 줄: {sc['excluded']}", f"- 대상 결정 중 afterRiichi: {sc['afterRiichiInDecisions']}", '',
         '| 버리기 전 샹텐 | 갈리는 결정 | S42 접음 | 95% 구간 | 설계서 2절 |', '| --- | --- | --- | --- | --- |']
    ref = {'0': '843 · 22%', '1': '1,964 · 64%', '2': '1,181 · 87%', '3': '279 · 92%'}
    for s, v in sc['byShanten'].items():
        L.append(f"| {'텐파이(≤0)' if s == '0' else (s + '샹텐' if s != '3' else '3샹텐 이상')} | {v['n']} | {pct(v['s42Fold'])} | {cis(v['ci95'])} | {ref[s]} |")
    L.append(f"| (R1 2샹텐 이상) | {sc['R1']['n']} | {pct(sc['R1']['s42Fold'])} | | 1,460 · 88% |")

    c1 = res['C1']
    N = res['N_riichi']
    L += ['', '## C1 — 2샹텐 + 조건 (리치 상대)', '',
          f"대상 = 리치 차례 · 갈리는 차례 · 버리기 전 정확히 2샹텐: **n {c1['head']['n']} · S42 접음 {pct(c1['head']['rate'])} ({cis(c1['head']['ci95'])})** · 리치 차례 전체 중 {pct(c1['head']['n'] / N)}.",
          f"R3(3샹텐 이상) 참고: n {c1['R3']['n']} · {pct(c1['R3']['rate'])} ({cis(c1['R3']['ci95'])}) · 넓이 {pct(c1['R3']['breadthAll'])}.", '',
          '최소 위험 칸: "0" = 정확히 0, "0 초과 ~ 1" = (0, 1). 순위 = 국 시작 `scores`(같으면 자리 번호 작은 쪽이 위 — explore_fit140_b 와 같음). 효율 패 국수지 = 효율 패 후보의 `roundPoint`.', '']
    L += tab_md(c1['tables'], 'S42 접음')
    L += ['', f"### C1 묶음 — S42 접음 ≥ {int(c1['criteria']['rate'] * 100)}% 이고 n ≥ {c1['criteria']['n']} (조건 하나 또는 둘; 찾아본 묶음 {c1['nCandidates']}개, 누적 칸 '< x' · '≥ x' 포함)", '']
    L += union_table(c1['hits'], N)
    L += ['', f"### C1 근처 — {int(c1['criteria']['near'] * 100)} ~ {int(c1['criteria']['rate'] * 100)}%, n ≥ {c1['criteria']['n']}, 비율 높은 순 상위 {len(c1['near'])}", '']
    L += union_table(c1['near'], N)

    c2 = res['C2']
    i2 = c2['info']
    L += ['', '## C2 — 텐파이 · 보통 미는 자리 (리치 상대)', '',
          f"텐파이 판단: 버리기 전 `shantenBefore` ≤ 0 이고, 효율 패(B1) 후보 줄의 `shanten`(그 패를 버린 뒤 샹텐)이 0. 리치 차례 · 갈리는 차례의 텐파이 {i2['tenpaiSplit']}결정 중 효율 패를 버려도 텐파이 유지 {i2['effKeepsTenpai']} · 깨짐 {i2['effBreaksTenpai']} · shanten 없음 {i2['effShantenNone']} · 버리기 전 −1(화료형) {i2['shantenBeforeNeg1']}.",
          f"이미 리치 아님: 대상 중 afterRiichi {i2['afterRiichi']}(pf_eval.extract 가 뺌). 이 버림으로 플레이어가 리치 선언 {i2['riichiDeclared']} · S42 첫째 행동이 리치 {i2['s42TopRiichi']}(S42 버림은 리치 제외 정의라 그대로 셈).",
          f"(참고) 텐파이 갈리는 결정 전체 {i2['tenpaiSplit']}: S42 밂 {pct(i2['pushRateAllTenpaiSplit'])} · 접음 {pct(i2['foldRateAllTenpaiSplit'])}.",
          f"대상: **n {c2['head']['n']} · S42 밂 {pct(c2['head']['rate'])} ({cis(c2['head']['ci95'])})** · 접음 {pct(c2['head']['foldRate'])} · 중간 {pct(c2['head']['midRate'])} · 리치 차례 전체 중 {pct(c2['head']['n'] / N)}.", '',
          '대기 장수 = 효율 패 후보의 `waits`, 다마 · 리치 타점 = `damaPoint` · `riichiPoint`(울었으면 리치 타점 0), 화료율 = `agariRate`(%).', '']
    L += tab_md(c2['tables'], 'S42 밂')
    L += ['', f"### C2 묶음 — S42 밂 ≥ {int(c2['criteria']['rate'] * 100)}% 이고 n ≥ {c2['criteria']['n']} (찾아본 묶음 {c2['nCandidates']}개)", '']
    L += simple_table(c2['hits'], 'S42 밂', 'breadthAll', '리치 차례 전체 중')
    L += ['', f"### C2 근처 — {int(c2['criteria']['near'] * 100)} ~ {int(c2['criteria']['rate'] * 100)}%, n ≥ {c2['criteria']['n']}, 상위 {len(c2['near'])}", '']
    L += simple_table(c2['near'], 'S42 밂', 'breadthAll', '리치 차례 전체 중')

    c3 = res['C3']
    i3 = c3['info']
    L += ['', '## C3 — 울기 상대 (리치 없음)', '',
          '대상 = `riichiSeats` 가 비고 `riskSeats` 가 있는 줄, hero 리치 전(나머지 거르기 · 위험 · 라벨은 pf_eval.extract 그대로 — riichiSeats 자리에 riskSeats 를 넣어 부름).',
          f"위험 칸: 같은 `risk`(= 엔진 `mixed34`). `mixedRisk34` 는 텐파이율 > 15 인 **모든** 상대를 합친다 — 울기 위협 자리(riskSeats = 리치 또는 안깡 아닌 울기 · 텐파이율 > 15)에 더해, 리치 · 울기 없는 멘젠 상대도 버림 16장 이상이면(다마 텐파이율 = 버림 수) 섞인다. 리치도 위협도 없는 줄 {i3['noThreatRows']} 중 위험이 0 아닌 후보가 있는 줄 {i3['noThreatRowsWithNonzeroRisk']}(= 멘젠 후반 상대가 섞인 줄).",
          f"울기 위협 차례 {i3['meldThreatDecisions']}결정(위협 있는 줄 {i3['rowsNoRiichiWithRiskSeats']}에서 거른 뒤; 거른 줄 {i3['excluded']}) · 갈리는 결정 {i3['split']}({pct(i3['splitRate'])}) · 모든 후보 위험 0 인 결정 {i3['riskZeroAllCands']}.", '',
          '| 버리기 전 샹텐 | 울기 위협 결정 | 갈리는 결정 | S42 접음 | 95% 구간 | S42 밂 | 넓이(울기 위협 차례 중) |', '| --- | --- | --- | --- | --- | --- | --- |']
    for v in c3['byShanten']:
        s = v['shanten']
        L.append(f"| {['텐파이(≤0)', '1샹텐', '2샹텐', '3샹텐 이상'][s]} | {v['all']} | {v['n']} | {pct(v['rate'])} | {cis(v['ci95'])} | {pct(v['pushRate'])} | {pct(v['n'] / i3['meldThreatDecisions'])} |")
    for lab in ('3+', '2', '2+'):
        L += ['', f'### C3 · 갈리는 차례 · {lab}샹텐 — 조건별 S42 접음', '']
        L += tab_md(c3['tables'][lab], 'S42 접음')
    p = c3['pairs2plus']['2+']
    L += ['', '### C3 · 2샹텐 이상 묶음(참고) — S42 접음 ≥ 90% 이고 n ≥ 50', '']
    L += simple_table(p['hits'], 'S42 접음', 'breadthMeld', '울기 위협 차례 중')
    L += ['', '### C3 · 2샹텐 이상 근처 — 85 ~ 90%, n ≥ 50, 상위', '']
    L += simple_table(p['near'], 'S42 접음', 'breadthMeld', '울기 위협 차례 중')
    L += ['', f"걸린 시간 {res['seconds']:.1f}초."]
    return '\n'.join(L) + '\n'


def union_table(items, N):
    if not items:
        return ['(없음)']
    L = ['| 조건(2샹텐에 더해) | n | S42 접음 | 95% 구간 | 넓이(리치 차례 중) | 2샹텐 이상 ∧ 조건: n · 접음 · 넓이 | R3 ∪ 조건: n (R3 대비 +) · 접음 (구간) · 넓이 |',
         '| --- | --- | --- | --- | --- | --- | --- |']
    for it in items:
        u = it['union']
        s = it['sh2plusAnd']
        L.append(f"| {cond_txt(it['conds'])} | {it['n']} | {pct(it['rate'])} | {cis(u['condCi95'])} | {pct(u['condBreadthAll'])} | "
                 f"{s['n']} · {pct(s['rate'])} · {pct(s['breadthAll'])} | {u['n']} (+{u['addOverR3']}) · {pct(u['rate'])} ({cis(u['ci95'])}) · {pct(u['breadthAll'])} |")
    return L


def simple_table(items, what, bkey, blab):
    if not items:
        return ['(없음)']
    L = [f'| 조건 | n | {what} | 95% 구간 | 넓이({blab}) |', '| --- | --- | --- | --- | --- |']
    for it in items:
        L.append(f"| {cond_txt(it['conds'])} | {it['n']} | {pct(it['rate'])} | {cis(it.get('ci95'))} | {pct(it.get(bkey))} |")
    return L


if __name__ == '__main__':
    main()
