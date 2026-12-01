"""복기 에이전트 a8c2 측정 준비 — 새 안 본 판 고르기 + 사실표 만들기(설계서 docs/review_agent_cite_design_1124.md 8절).

  python -X utf8 experiments/paifu_review/agent_defense/pick_games_c2.py [--app-root <앱 체크아웃>]     (저장소 뿌리에서)

목적: agent_questions_1123_a8.json 의 a8H 38개(판 14 — 천봉 dx1 ~ dx4 + 매장 10)와 같은 질문 꼴 · 같은 개수 · 같은 이어 묻기 구조를
새 안 본 판에 1:1 로 옮길 판 14개를 고른다. 판마다 "원래 질문이 고른 차례의 조건"(아래 슬롯 조건)을 만족해야 한다.

사실표는 판 3(version 3) — 서버 a8(9fe2d5e) · a8c2 가 받는 판. 작업 트리의 lib/paifu/agent_facts.dart 는 11-24 에 다른 세션이 v4 로
고치는 중(커밋 전)이라, 커밋 4a3d458(v3)의 체크아웃(--app-root, 기본은 환경 변수 C2_APP_ROOT)에서 pick_games_a8 과 같은 도구
(tool/tenhou6_agent_facts.dart · tool/paifu_agent_facts.dart)로 만든다 — 빠르게 하려고 그 체크아웃에서 `dart compile exe` 한 실행 파일
(results/agent_1124c2/_bin/)을 쓰고, 천봉 후보는 섞은 순서대로 12개씩 병렬로 미리 만든다(고르는 결과는 순서대로 보므로 같음).
만든 사실표의 version 이 3 이 아니면 멈춘다. (확인: 그 체크아웃으로 다시 만든 a8 의 gc1 · H 의 dx1 사실표가 저장된 것과 바이트까지
같았고, dart run 과 실행 파일 출력도 같았다.)
체크아웃 만들기(11-24 에 쓴 것은 지움): git worktree add --detach <폴더> 4a3d458 → 저장소의 .dart_tool/package_config.json 을
<폴더>/.dart_tool/ 에 복사 → --app-root <폴더>. 11-24 실행: 천봉 후보 7,464(쓴 판 32 뺌) 중 사실표를 만든 후보 약 600, 약 15분.

고르는 규칙(답을 보기 전에 고정, 2026-11-24 — 슬롯 조건은 원래 질문의 expect · 사실표(results/agent_1123a7/facts/)에서 그 질문이
고른 차례의 조건을 옮긴 것. 매장 3반장 남은 판의 차례 요약은 조건을 정하는 중에 봤다):
- 이미 쓴 판은 뺀다: results/agent_defense/picked.json(ds · du · dv · dw · dx) · results/agent_1123a7/picked_a7.json ·
  results/agent_1123a8/picked_a8.json 의 천봉 판, assets/paifu/ 11판 전부(H · a8N 이 모두 씀), assets/paifu_h3/ 중 a7 · a8 이 쓴
  넷(h3_143158 · h3_143539 · h3_144427 · h3_144748). 그 밖의 agent_questions_*.json 의 facts 도 이 안에 든다.
- 매장 후보: assets/paifu_h3/ 의 남은 7판(이름 순). 천봉 후보: 시험 2(599판 앞 200판)의 모든 (판, 국 번호, 자리)를 정렬해
  random.Random(20261124) 로 한 번 섞은 순서. 깡 든 국은 도구가 거절하므로 미리 뺀다.
- 슬롯 14개(아래). 천봉 슬롯 cx1 ~ cx4(dx1 ~ dx4 대신)는 천봉 후보에서만. 매장 슬롯 10개(H 의 매장 판 대신)는
  ① 매장 7판을 "매장 판을 가장 많이 쓰는 배정 중 (슬롯 순서, 판 이름 순서)로 사전순 가장 앞" 으로 나누고(한 판은 한 슬롯),
  ② 남은 매장 슬롯은 천봉 후보에서. 손패 없는 차례가 필요한 r20 슬롯은 천봉으로 대신할 수 없다(천봉은 손패가 늘 있음).
- 천봉 후보는 슬롯 순서(cx1 ~ cx4, 그다음 매장 슬롯 H 순서)대로, 섞은 순서 앞에서부터 기록만 보는 거르기(리치 · 결과)를 통과한
  것에 사실표를 만들어 슬롯 조건을 보고, 처음 맞는 것을 쓴다. 판(게임 ID)은 슬롯끼리 겹치지 않게.
- 슬롯 조건(D = status 'defense' 인 차례 = 남 리치 뒤 내가 고를 수 있던 차례, HIGH = '높음' · '매우 높음'):
  cx1(dx1: ax1a · ax1b · ax1c) — 남 리치 있음 · D 에 stance pushed · HIGH · 현물 아님인 차례(ax1a = 그중 마지막) · D 에 stance between
       인 차례(ax1b = 그중 첫째).
  cx2(dx2: ax2a · ax2b · ax2c) — 등급 blunder 차례(ax2a = 첫째) · D 가 모두 folded · D 에 rank > 1 인 차례(ax2b = 그중 마지막).
  cx3(dx3: ax3a · ax3b · ax3c) — 등급 mistake 이고 best[0] ≠ 버림인 차례(ax3a = 첫째, 패 = best[0]) · D 에 folded · rank 1 ·
       현물 아님 · fold_spot 객체인 차례(ax3b = 첫째).
  cx4(dx4: ax4a · ax4b · ax4c) — D 에 pushed · rank > 1 인 차례(ax4a = 마지막) · D 에 현물인데 HIGH 인 차례(ax4b = 첫째,
       ax4a 와 다른 차례) · 부정확 · 실수 · 큰 실수 1번 이상.
  매장 슬롯(H 순서): r19(b1a · b1b · b2a · b2b · t19) — 내 론 화료 · 등급 mistake 차례.
                     L16(b3a · b3b · b4a · b4b · uw4 · uf4) — 남 리치 있음 · D 가 딱 둘 · 그중 하나가 pushed · HIGH · 현물 아님이고
                       가장 안전한 패가 버린 패와 다름 · 다른 하나에 버린 패 말고 현물이 손에 있음 · 두 차례 단계가 다름.
                     r11(b5a · b5b) — 등급 blunder 차례 N 다음 차례 N+1 이 graded 이고 같은 패를 버림.
                     r12(b6a · b6b) — 내가 리치 · 남 리치가 내 리치 뒤 · 남 리치 뒤 내 버림이 둘 이상이고 모두 forced.
                     r15(uw1 · uf1 · ug1) — 내가 리치 · 리치 전 mistake 차례 · blunder 1번 이상 · 리치 뒤 forced 차례에 후보 수 있음.
                     r16(uw2 · uf2) — blunder 인데 실제 버림의 유효패가 최선보다 많은 차례 · 그 밖에 부정확 · 실수이면서 최선과 같은 샹텐인 차례.
                     r13(uw3 · uf3 · ug2) — 내가 리치 · inaccuracy 차례 · 그 밖에 최선이 아니고(good 포함) 최선과 같은 샹텐인 차례.
                     r18(ug3) — 내 쯔모 화료 · 내가 리치.
                     r20(ug4) — 손패 없는 차례(unknownHand · inconsistent · guessed)가 있음(매장 판만).
                     r17(g3) — 남의 쯔모 화료.
  차례를 하나 고를 때 "첫째 · 마지막" 은 위에 적은 대로, 패를 고를 때는 사실표 목록의 앞 것.
출력: results/agent_1124c2/facts/<슬롯 id>.json(들여쓰기 2칸) · picked_c2.json(판 ID 는 여기에만) ·
      facts/_tried/<게임>_<국>_<자리>.json(조건을 보느라 만든 천봉 후보 사실표 — 다시 돌릴 때 재사용).
"""
import argparse
import json
import os
import random
import shutil
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import pick_games_a7 as a7  # noqa: E402

PR = a7.PR
ROOT = a7.ROOT
SEED = 20261124
OUT = os.path.join(PR, 'results', 'agent_1124c2')
FACTS = os.path.join(OUT, 'facts')
TRIED = os.path.join(FACTS, '_tried')
USED_FILES = [os.path.join(PR, 'results', 'agent_defense', 'picked.json'),
              os.path.join(PR, 'results', 'agent_1123a7', 'picked_a7.json'),
              os.path.join(PR, 'results', 'agent_1123a8', 'picked_a8.json')]
H3_USED = {'h3_143158', 'h3_143539', 'h3_144427', 'h3_144748'}
HIGH = {'높음', '매우 높음'}
LOW_GRADES = {'inaccuracy', 'mistake', 'blunder'}
NUMBERLESS = {'unknownHand', 'inconsistent', 'guessed'}
TENHOU_SLOTS = ['cx1', 'cx2', 'cx3', 'cx4']
STORE_SLOTS = ['r19', 'L16', 'r11', 'r12', 'r15', 'r16', 'r13', 'r18', 'r20', 'r17']
WINDS = ['동', '남', '서', '북']


# ── 사실표 조건 ──

def D(f):
    return [t for t in f['turns'] if t['status'] == 'defense' and t.get('defense')]


def first_other_riichi(f):
    """사실표 others 의 첫 리치 줄(앱 review_chat.dart _firstOtherRiichi 와 같은 뜻). 없으면 None."""
    for o in f.get('others', []):
        if o['kind'] == 'riichi':
            return o
    return None


def hero_riichi_turn(f):
    return next((t for t in f['turns'] if t.get('riichi_declared')), None)


def opt(t, tile):
    return next((o for o in t['options'] if o['discard'] == tile), None)


def lvl(t):
    return t['defense']['actual']['level']


def rank(t):
    return t['defense']['actual']['rank']


def gen_true(t):
    return t.get('genbutsu') is True


def last(xs):
    return xs[-1] if xs else None


def first(xs):
    return xs[0] if xs else None


def slot_cx1(f):
    if not first_other_riichi(f):
        return None
    d = D(f)
    a = last([t for t in d if t['defense']['stance'] == 'pushed' and lvl(t) in HIGH and not gen_true(t)])
    b = first([t for t in d if t['defense']['stance'] == 'between'])
    return {'ax1a': a['turn'], 'ax1b': b['turn']} if a and b else None


def slot_cx2(f):
    bl = first([t for t in f['turns'] if t.get('grade') == 'blunder'])
    d = D(f)
    if not bl or not d or any(t['defense']['stance'] != 'folded' for t in d):
        return None
    k = last([t for t in d if rank(t) > 1])
    return {'ax2a': bl['turn'], 'ax2b': k['turn']} if k else None


def slot_cx3(f):
    mi = first([t for t in f['turns'] if t.get('grade') == 'mistake' and t['best'] and t['best'][0] != t['discard']])
    fo = first([t for t in D(f) if t['defense']['stance'] == 'folded' and rank(t) == 1 and not gen_true(t)
                and isinstance(t['defense'].get('fold_spot'), dict)])
    return {'ax3a': mi['turn'], 'ax3b': fo['turn']} if mi and fo else None


def slot_cx4(f):
    d = D(f)
    p = last([t for t in d if t['defense']['stance'] == 'pushed' and rank(t) > 1])
    if not p:
        return None
    g = first([t for t in d if gen_true(t) and lvl(t) in HIGH and t['turn'] != p['turn']])
    low = any(t.get('grade') in LOW_GRADES for t in f['turns'])
    return {'ax4a': p['turn'], 'ax4b': g['turn']} if g and low else None


def hero_wind(f):
    return f['game']['hero_wind']


def slot_r19(f):
    r = f['game'].get('result') or {}
    if r.get('type') != 'ron' or r.get('winner') != hero_wind(f):
        return None
    mi = first([t for t in f['turns'] if t.get('grade') == 'mistake' and t['best']])
    return {'b1a': mi['turn']} if mi else None


def slot_L16(f):
    if not first_other_riichi(f):
        return None
    d = D(f)
    if len(d) != 2:
        return None
    for n, m in (d, d[::-1]):
        if (n['defense']['stance'] == 'pushed' and lvl(n) in HIGH and not gen_true(n)
                and n['defense']['safest'] and n['defense']['safest'][0] != n['discard']
                and any(x['genbutsu'] and x['tile'] != m['discard'] for x in m['defense']['tiles'])
                and lvl(n) != lvl(m)):
            return {'b3a': n['turn'], 'uf4': m['turn']}
    return None


def slot_r11(f):
    by = {t['turn']: t for t in f['turns']}
    for t in f['turns']:
        nx = by.get(t['turn'] + 1)
        if t.get('grade') == 'blunder' and nx and nx['status'] == 'graded' and nx['discard'] == t['discard']:
            return {'b5a': t['turn']}
    return None


def slot_r12(f):
    hr = hero_riichi_turn(f)
    o = first_other_riichi(f)
    if not hr or not o or o['step'] < hr['step']:
        return None
    after = [t for t in f['turns'] if t['step'] > o['step']]
    return {'b6a': [t['turn'] for t in after]} if len(after) >= 2 and all(t['status'] == 'forced' for t in after) else None


def slot_r15(f):
    hr = hero_riichi_turn(f)
    if not hr:
        return None
    mi = first([t for t in f['turns'] if t.get('grade') == 'mistake' and t['turn'] < hr['turn']])
    bl = [t for t in f['turns'] if t.get('grade') == 'blunder']
    fz = first([t for t in f['turns'] if t['turn'] > hr['turn'] and t['status'] == 'forced'
                and any(o['discard'] != t['discard'] for o in t['options'])])
    return {'uw1': mi['turn'], 'uf1': fz['turn']} if mi and bl and fz else None


def slot_r16(f):
    bl = first([t for t in f['turns'] if t.get('grade') == 'blunder' and t['best']
                and opt(t, t['discard']) and opt(t, t['best'][0])
                and opt(t, t['discard'])['total'] > opt(t, t['best'][0])['total']])
    if not bl:
        return None
    m = first([t for t in f['turns'] if t.get('grade') in {'inaccuracy', 'mistake'} and t['turn'] != bl['turn']
               and t['best'] and opt(t, t['discard']) and opt(t, t['best'][0])
               and opt(t, t['discard'])['shanten'] == opt(t, t['best'][0])['shanten']])
    return {'uw2': bl['turn'], 'uf2': m['turn']} if m else None


def slot_r13(f):
    hr = hero_riichi_turn(f)
    inn = first([t for t in f['turns'] if t.get('grade') == 'inaccuracy'])
    if not hr or not inn:
        return None
    m = first([t for t in f['turns'] if t.get('grade') in {'good', 'inaccuracy', 'mistake', 'blunder'} and t['turn'] != inn['turn']
               and t['best'] and t['best'][0] != t['discard'] and opt(t, t['discard']) and opt(t, t['best'][0])
               and opt(t, t['discard'])['shanten'] == opt(t, t['best'][0])['shanten']])
    return {'uw3': inn['turn'], 'uf3': m['turn'], 'riichi': hr['turn']} if m else None


def slot_r18(f):
    r = f['game'].get('result') or {}
    return {'riichi': hero_riichi_turn(f)['turn']} if (r.get('type') == 'tsumo' and r.get('winner') == hero_wind(f)
                                                        and hero_riichi_turn(f)) else None


def slot_r20(f):
    t = first([t for t in f['turns'] if t['status'] in NUMBERLESS])
    return {'ug4': t['turn']} if t else None


def slot_r17(f):
    r = f['game'].get('result') or {}
    return {} if (r.get('type') == 'tsumo' and r.get('winner') not in (None, hero_wind(f))) else None


CHECK = {'cx1': slot_cx1, 'cx2': slot_cx2, 'cx3': slot_cx3, 'cx4': slot_cx4, 'r19': slot_r19, 'L16': slot_L16,
         'r11': slot_r11, 'r12': slot_r12, 'r15': slot_r15, 'r16': slot_r16, 'r13': slot_r13, 'r18': slot_r18,
         'r20': slot_r20, 'r17': slot_r17}


# ── 천봉 기록만 보는 거르기(사실표를 만들기 전, 싸게) ──

def log_info(log, seat):
    """리치 걸음 순서 · 결과. 버림 칸의 'r' 값이 리치 선언."""
    riichi = {}
    for p in range(4):
        for i, d in enumerate(log[6 + 3 * p]):
            if isinstance(d, str) and d.startswith('r'):
                riichi[p] = i  # 그 자리 몇 번째 버림에서 리치
    res = log[-1]
    win = None
    if isinstance(res, list) and res and res[0] == '和了' and len(res) > 2:
        win = (res[2][0], res[2][1])  # (화료자, 방총자)
    return riichi, win


def prefilter(slot, log, seat):
    riichi, win = log_info(log, seat)
    other = [p for p in riichi if p != seat]
    hero_r = seat in riichi
    if slot in ('cx1', 'cx2', 'cx3', 'cx4', 'L16'):
        return bool(other) and not hero_r
    if slot == 'r12':
        return hero_r and bool(other)
    if slot in ('r15', 'r13'):
        return hero_r
    if slot == 'r18':
        return hero_r and win == (seat, seat)
    if slot == 'r19':
        return win is not None and win[0] == seat and win[1] != seat
    if slot == 'r17':
        return win is not None and win[0] == win[1] and win[0] != seat
    if slot == 'r20':
        return False
    return True


# ── 실행 ──

BIN = {}  # 도구 .dart → 같은 체크아웃에서 `dart compile exe` 한 실행 파일(같은 코드 · 출력이 dart run 과 바이트까지 같음을 확인)


def compile_tools(app_root):
    os.makedirs(os.path.join(OUT, '_bin'), exist_ok=True)
    for tool in ('tool/tenhou6_agent_facts.dart', 'tool/paifu_agent_facts.dart'):
        exe = os.path.join(OUT, '_bin', os.path.basename(tool)[:-5] + '.exe')
        r = subprocess.run([a7.DART, 'compile', 'exe', tool, '-o', exe], cwd=app_root, capture_output=True)
        if r.returncode != 0:
            sys.exit(f'컴파일 실패 {tool}: {r.stderr.decode("utf-8", "replace")[-300:]}')
        BIN[tool] = exe


def run_dart(app_root, args, out):
    cmd = [BIN[args[0]], *args[1:], out] if args[0] in BIN else [a7.DART, 'run', *args, out]
    r = subprocess.run(cmd, cwd=app_root, capture_output=True)
    err = r.stderr.decode('utf-8', 'replace').strip()
    if r.returncode != 0 or not os.path.exists(out):
        return False, f'rc {r.returncode}: {err[-300:]}'
    return True, ''


def rel(p):
    return os.path.relpath(p, ROOT).replace('\\', '/')


def used_games():
    out = set()
    for fn in USED_FILES:
        d = json.load(open(fn, encoding='utf-8'))
        rows = d['picked'] if isinstance(d, dict) else d
        out |= {p['game'] for p in rows if p.get('game')}
    return out


def assign_store(cands):
    """cands: {슬롯: [맞는 매장 판 …]}. 매장 판을 가장 많이 쓰는 배정 중 (슬롯 순서, 판 이름 순서) 사전순 가장 앞."""
    best = None
    names = sorted({n for v in cands.values() for n in v})

    def key(assign):
        return [names.index(assign[s]) if assign.get(s) else len(names) for s in STORE_SLOTS]

    def rec(i, used, assign):
        nonlocal best
        if i == len(STORE_SLOTS):
            score = (-sum(1 for v in assign.values() if v), key(assign))
            if best is None or score < best[0]:
                best = (score, dict(assign))
            return
        s = STORE_SLOTS[i]
        for n in cands.get(s, []):
            if n not in used:
                assign[s] = n
                rec(i + 1, used | {n}, assign)
        assign[s] = None
        rec(i + 1, used, assign)
        del assign[s]

    rec(0, set(), {})
    return best[1]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--app-root', default=os.environ.get('C2_APP_ROOT'))
    args = ap.parse_args()
    if not args.app_root:
        sys.exit('--app-root(커밋 4a3d458 체크아웃, 사실표 v3)가 필요함')
    app = os.path.abspath(args.app_root)
    os.makedirs(TRIED, exist_ok=True)
    compile_tools(app)
    picked, tried_log = [], []

    def facts_check(f, where):
        if f.get('version') != 3:
            sys.exit(f'사실표 version {f.get("version")} ≠ 3: {where}')

    # 매장: 남은 7판 사실표 · 슬롯별 맞는 판.
    h3 = [n[:-5] for n in sorted(os.listdir(os.path.join(ROOT, 'assets', 'paifu_h3'))) if n.endswith('.json') and n[:-5] not in H3_USED]
    store_f, cands = {}, {s: [] for s in STORE_SLOTS}
    for n in h3:
        tmp = os.path.join(TRIED, f'{n}.json')
        ok, msg = run_dart(app, ['tool/paifu_agent_facts.dart', os.path.join(ROOT, 'assets', 'paifu_h3', f'{n}.json')], tmp)
        if not ok:
            tried_log.append({'source': f'assets/paifu_h3/{n}.json', 'reason': '도구 거절 ' + msg})
            continue
        f = a7.load(tmp)
        facts_check(f, n)
        store_f[n] = f
        for s in STORE_SLOTS:
            if CHECK[s](f) is not None:
                cands[s].append(n)
    assign = assign_store(cands)
    print('매장 슬롯 후보', json.dumps(cands, ensure_ascii=False))
    print('매장 배정', json.dumps(assign, ensure_ascii=False))
    if not assign.get('r20'):
        sys.exit('r20 슬롯(손패 없는 차례)에 맞는 매장 판이 없음')

    # 천봉 후보(시험 2 200판 · 쓴 판 뺌 · 깡 국 뺌) 섞기.
    used = used_games()
    games = [g for g in a7.split.test599_games()[:a7.N_TEST2] if g not in used]
    logs = {g: json.load(open(a7.test2_path(g), encoding='utf-8'))['log'] for g in games}
    pool = [(g, k, s) for g in sorted(games) for k in range(len(logs[g])) for s in range(4) if not a7.has_kan(logs[g][k])]
    rng = random.Random(SEED)
    rng.shuffle(pool)
    print('천봉 후보', len(pool), '(판', len(games), ', 쓴 판', len(used), '뺌)')
    cache = {}

    def make(c):
        g, k, s = c
        tmp = os.path.join(TRIED, f'{g}_{k}_{s}.json')
        if os.path.exists(tmp):
            return True, ''
        return run_dart(app, ['tool/tenhou6_agent_facts.dart', a7.test2_path(g), str(k), str(s)], tmp)

    made = {}

    def tenhou_facts(c, ahead):
        """c 의 사실표. 없으면 c 와 섞은 순서상 다음 후보들(ahead)을 같이 병렬로 만든다(고르는 결과는 순서대로 보므로 같음)."""
        if c in cache:
            return cache[c]
        if c not in made:
            batch = [c] + [x for x in ahead if x not in made][:11]
            with ThreadPoolExecutor(max_workers=6) as ex:
                for x, r in zip(batch, ex.map(make, batch)):
                    made[x] = r
        ok, msg = made[c]
        g, k, s = c
        tmp = os.path.join(TRIED, f'{g}_{k}_{s}.json')
        if not ok:
            cache[c] = None
            tried_log.append({'game': g, 'kyoku': k, 'seat': s, 'reason': '도구 거절 ' + msg})
            return None
        f = a7.load(tmp)
        facts_check(f, tmp)
        cache[c] = f
        return f

    taken_games = set()
    slots_t = TENHOU_SLOTS + [s for s in STORE_SLOTS if not assign.get(s)]
    for slot in slots_t:
        n_eval = 0
        ok_pool = [(i, c) for i, c in enumerate(pool, 1) if c[0] not in taken_games and prefilter(slot, logs[c[0]][c[1]], c[2])]
        for j, (order, c) in enumerate(ok_pool):
            g, k, s = c
            f = tenhou_facts(c, [x for _, x in ok_pool[j + 1:j + 40]])
            n_eval += 1
            if f is None:
                continue
            hit = CHECK[slot](f)
            if hit is None:
                continue
            sid = slot if slot.startswith('cx') else f'cs_{slot.lower()}'
            dst = os.path.join(FACTS, f'{sid}.json')
            shutil.copyfile(os.path.join(TRIED, f'{g}_{k}_{s}.json'), dst)
            taken_games.add(g)
            picked.append({'id': sid, 'slot': slot, 'source': 'tenhou_test2', 'game': g, 'kyoku': k, 'seat': s, 'order': order,
                           'evaluated': n_eval, 'turns': hit, 'facts': rel(dst), 'bytes': os.path.getsize(dst),
                           'compact': a7.compact_size(f), 'version': f['version']})
            print(' ', sid, slot, '섞은 순서', order, '· 사실표 본 후보', n_eval, '·', json.dumps(hit, ensure_ascii=False))
            break
        else:
            sys.exit(f'{slot}: 맞는 천봉 후보가 없음')
    for slot in STORE_SLOTS:
        n = assign.get(slot)
        if not n:
            continue
        dst = os.path.join(FACTS, f'{n}.json')
        shutil.copyfile(os.path.join(TRIED, f'{n}.json'), dst)
        f = store_f[n]
        picked.append({'id': n, 'slot': slot, 'source': f'assets/paifu_h3/{n}.json', 'turns': CHECK[slot](f), 'facts': rel(dst),
                       'bytes': os.path.getsize(dst), 'compact': a7.compact_size(f), 'version': f['version']})
        print(' ', n, slot, '매장', json.dumps(CHECK[slot](f), ensure_ascii=False))
    meta = {'seed': SEED, 'app_root': app, 'pool': len(pool), 'used_games_excluded': len(used), 'store_candidates': cands,
            'store_assign': assign}
    open(os.path.join(OUT, 'picked_c2.json'), 'wb').write(
        json.dumps({'meta': meta, 'picked': picked, 'tool_rejects': tried_log}, ensure_ascii=False, indent=1).encode('utf-8'))
    big = [n for n in os.listdir(FACTS) if n.endswith('.json') and a7.compact_size(a7.load(os.path.join(FACTS, n))) > a7.LIMIT]
    print('200KB 넘는 사실표:', big or '없음')


if __name__ == '__main__':
    main()
