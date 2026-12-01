// 사실표 4 의 `options[j].value`(docs/review_agent_value_design_1124.md 2절 · 4절 시험 ①~⑧).
//
// 기대 점수는 모두 손으로 센 값이다(구현에 맞춰 바꾸지 않는다 — 다르면 멈추고 보고).
// 판 · 부 · 기본점 셈은 각 시험 주석에 적었다. 자(子) 론 = 기본점 × 4, 자 쯔모 = 자에게 기본점 · 친에게 기본점 × 2(각 100 올림)의 합,
// 친 론 = 기본점 × 6, 친 쯔모 = 세 자리에게 기본점 × 2(100 올림)씩. 기본점 = 부 × 2^(판 + 2).
import 'dart:convert';

import 'package:flutter_test/flutter_test.dart';
import 'package:mahjong_calc/engine/tile.dart';
import 'package:mahjong_calc/paifu/agent_facts.dart';
import 'package:mahjong_calc/paifu/paifu.dart';
import 'package:mahjong_calc/paifu/paifu_review.dart';
import 'package:mahjong_calc/paifu/review_chat.dart';
import 'package:mahjong_calc/paifu/tenpai_value.dart';

/// '123m11z' → ['1m', '2m', '3m', '1z', '1z'] (적5 는 '0p' 처럼).
List<String> h(String s) {
  final out = <String>[];
  final buf = <String>[];
  for (final ch in s.split('')) {
    if ('mpsz'.contains(ch)) {
      for (final d in buf) {
        out.add('$d$ch');
      }
      buf.clear();
    } else {
      buf.add(ch);
    }
  }
  return out;
}

Map<String, dynamic> draw(int seat, String hand, String tile) =>
    {'type': 'draw', 'seat': seat, 'tile': tile, 'hand': h(hand)};

Map<String, dynamic> discard(int seat, String tile, {String? hand, bool riichi = false, bool tsumogiri = false}) => {
      'type': 'discard',
      'seat': seat,
      'tile': tile,
      'tsumogiri': tsumogiri,
      'riichi': riichi,
      'hand': ?(hand == null ? null : h(hand)),
    };

Paifu paifu(List<Map<String, dynamic>> events,
        {int dealer = 0, int hero = 1, String round = '동1국', List<String> dora = const ['1z']}) =>
    Paifu.fromJson({
      'version': 1,
      'id': 'v',
      'round': round,
      'dealer': dealer,
      'hero': hero,
      'dora_indicators': dora,
      'events': events,
    });

Map<String, dynamic> facts(Paifu p) {
  final f = agentFacts(p, reviewPaifu(p));
  expect(jsonDecode(jsonEncode(f)), f);
  expect(f['version'], 4);
  return f;
}

Map<String, dynamic> turnOf(Map<String, dynamic> f, int n) =>
    (f['turns'] as List).cast<Map<String, dynamic>>().firstWhere((t) => t['turn'] == n);

Map<String, dynamic> optionOf(Map<String, dynamic> turn, String code) =>
    (turn['options'] as List).cast<Map<String, dynamic>>().firstWhere((o) => o['discard'] == code);

/// 점수 칸 기대: 역은 순서 없이 비교.
Matcher score(int points, int han, int fu, List<String> yaku, {int dora = 0, String? limit}) => isA<Map>()
    .having((m) => m['points'], 'points', points)
    .having((m) => m['han'], 'han', han)
    .having((m) => m['fu'], 'fu', fu)
    .having((m) => m['yaku'], 'yaku', unorderedEquals(yaku))
    .having((m) => m['dora'], 'dora', dora)
    .having((m) => m['limit'], 'limit', limit)
    .having((m) => m.keys.toList(), 'keys', ['points', 'han', 'fu', 'yaku', 'dora', 'limit']);

/// 자(hero 1 = 남, dealer 0) 동1국 · 도라 표시패 동(1z → 도라 2z, 손에 없음).
/// 버린 뒤 13장 234m 456m 567p 66p 67s — 67s 양면(5s · 8s), 머리 66p, 모두 슌쯔 → 핑후 · 탕야오.
const pinfuTanyao = '234456m567p66p67s';

void main() {
  group('① 멘젠 핑후 · 탕야오', () {
    test('자: 다마 론 2,000 · 다마 쯔모 2,700 · 리치 론 3,900 · 리치 쯔모 5,200', () {
      final p = paifu([draw(1, pinfuTanyao, '1z'), discard(1, '1z', hand: pinfuTanyao, tsumogiri: true)]);
      final x = turnOf(facts(p), 1);
      final v = optionOf(x, '1z')['value'] as Map<String, dynamic>;
      expect(v.keys, ['already_riichi', 'can_riichi', 'furiten', 'waits']);
      expect([v['already_riichi'], v['can_riichi'], v['furiten']], [false, true, false]);
      final waits = (v['waits'] as List).cast<Map<String, dynamic>>();
      expect([for (final w in waits) w['tile']], ['5s', '8s']);
      // 남은 장수: 5s · 8s 모두 손 · 강 · 표시패에 없어 4(옵션 tiles 와 같은 값).
      expect([for (final w in waits) w['left']], [4, 4]);
      expect((optionOf(x, '1z')['tiles'] as Map), {'5s': 4, '8s': 4});
      for (final w in waits) {
        expect(w.keys, ['tile', 'left', 'dama_ron', 'dama_tsumo', 'riichi_ron', 'riichi_tsumo']);
        // 다마 론: 핑후 · 탕야오 2판 30부 → 30 × 2^4 = 480 × 4 = 1,920 → 2,000.
        expect(w['dama_ron'], score(2000, 2, 30, ['핑후', '탕야오']), reason: '${w['tile']}');
        // 다마 쯔모: 멘젠 쯔모 · 핑후 · 탕야오 3판 20부 → 20 × 2^5 = 640 → 자 700 · 친 1,300 = 2,700.
        expect(w['dama_tsumo'], score(2700, 3, 20, ['멘젠 쯔모', '핑후', '탕야오']), reason: '${w['tile']}');
        // 리치 론: 3판 30부 → 960 × 4 = 3,840 → 3,900.
        expect(w['riichi_ron'], score(3900, 3, 30, ['리치', '핑후', '탕야오']), reason: '${w['tile']}');
        // 리치 쯔모: 4판 20부 → 1,280 → 자 1,300 · 친 2,600 = 5,200.
        expect(w['riichi_tsumo'], score(5200, 4, 20, ['리치', '멘젠 쯔모', '핑후', '탕야오']), reason: '${w['tile']}');
      }
    });

    test('친(hero 0 = 동): 다마 론 2,900 · 다마 쯔모 3,900 · 리치 론 5,800 · 리치 쯔모 7,800', () {
      final p = paifu([draw(0, pinfuTanyao, '1z'), discard(0, '1z', hand: pinfuTanyao, tsumogiri: true)], hero: 0);
      final w = ((optionOf(turnOf(facts(p), 1), '1z')['value'] as Map)['waits'] as List).first as Map;
      // 2판 30부 480 × 6 = 2,880 → 2,900 · 3판 20부 640 × 2 = 1,280 → 1,300 올 = 3,900 ·
      // 3판 30부 960 × 6 = 5,760 → 5,800 · 4판 20부 1,280 × 2 = 2,560 → 2,600 올 = 7,800.
      // 친의 동(1z)은 버렸고 도라 표시패 동 → 도라 남(2z) 은 손에 없다.
      expect(w['dama_ron'], score(2900, 2, 30, ['핑후', '탕야오']));
      expect(w['dama_tsumo'], score(3900, 3, 20, ['멘젠 쯔모', '핑후', '탕야오']));
      expect(w['riichi_ron'], score(5800, 3, 30, ['리치', '핑후', '탕야오']));
      expect(w['riichi_tsumo'], score(7800, 4, 20, ['리치', '멘젠 쯔모', '핑후', '탕야오']));
    });
  });

  test('② 역 없는 멘젠: 다마 론 null · 다마 쯔모 1,100 · 리치 론 1,300 · 리치 쯔모 2,000', () {
    // 버린 뒤 123m 99m 456p 789s 46s — 5s 간짱, 1m · 9m 이 있어 탕야오 없음, 간짱이라 핑후 없음.
    const hand = '12399m456p789s46s';
    final p = paifu([draw(1, hand, '1z'), discard(1, '1z', hand: hand, tsumogiri: true)]);
    final v = optionOf(turnOf(facts(p), 1), '1z')['value'] as Map<String, dynamic>;
    expect([v['already_riichi'], v['can_riichi'], v['furiten']], [false, true, false]);
    final w = (v['waits'] as List).single as Map<String, dynamic>;
    expect([w['tile'], w['left']], ['5s', 4]);
    expect(w['dama_ron'], isNull);
    // 다마 쯔모: 멘젠 쯔모 1판, 부 20 + 쯔모 2 + 간짱 2 = 24 → 30부, 240 → 자 300 · 친 500 = 1,100.
    expect(w['dama_tsumo'], score(1100, 1, 30, ['멘젠 쯔모']));
    // 리치 론: 1판, 부 20 + 멘젠 론 10 + 간짱 2 = 32 → 40부, 320 × 4 = 1,280 → 1,300.
    expect(w['riichi_ron'], score(1300, 1, 40, ['리치']));
    // 리치 쯔모: 2판 30부, 480 → 자 500 · 친 1,000 = 2,000.
    expect(w['riichi_tsumo'], score(2000, 2, 30, ['리치', '멘젠 쯔모']));
  });

  test('③ 울어서 역 있음(백 퐁): 리치 칸 null · 다마 론 1,000 · 다마 쯔모 1,100', () {
    // 자리 0 이 백(5z)을 버리고 hero(1) 가 퐁. 버린 뒤 닫힌 10장 234m 567p 22s 67s — 5s · 8s 양면.
    final p = paifu([
      discard(0, '5z'),
      {'type': 'call', 'seat': 1, 'kind': 'pon', 'from': 0, 'tiles': h('555z'), 'hand': h('234m567p2267s9m')},
      discard(1, '9m', hand: '234m567p2267s'),
    ]);
    final x = turnOf(facts(p), 1);
    expect(x['melds'], 1);
    final v = optionOf(x, '9m')['value'] as Map<String, dynamic>;
    expect([v['already_riichi'], v['can_riichi'], v['furiten']], [false, false, false]);
    final waits = (v['waits'] as List).cast<Map<String, dynamic>>();
    expect([for (final w in waits) w['tile']], ['5s', '8s']);
    for (final w in waits) {
      // 론: 백 1판, 부 20 + 명각 자패 4 = 24 → 30부, 240 × 4 = 960 → 1,000.
      expect(w['dama_ron'], score(1000, 1, 30, ['백']), reason: '${w['tile']}');
      // 쯔모: 1판, 부 20 + 쯔모 2 + 4 = 26 → 30부, 240 → 자 300 · 친 500 = 1,100.
      expect(w['dama_tsumo'], score(1100, 1, 30, ['백']), reason: '${w['tile']}');
      expect(w['riichi_ron'], isNull);
      expect(w['riichi_tsumo'], isNull);
    }
  });

  test('③-2 안깡은 멘젠: 리치 가능 · 닫힌 10장으로 대기를 찾음(다마 론 1,600 · 쯔모 2,700 · 리치 론 3,200 · 리치 쯔모 5,200)', () {
    // 2m 안깡 뒤 영상패 1z 를 뽑아 버림. 버린 뒤 닫힌 10장 345m 567p 66p 67s + 안깡 2222m.
    final p = paifu([
      draw(1, '222345m567p66p67s', '2m'),
      {'type': 'call', 'seat': 1, 'kind': 'ankan', 'tiles': h('2222m'), 'hand': h('345m567p66p67s')},
      draw(1, '345m567p66p67s', '1z'),
      discard(1, '1z', hand: '345m567p66p67s', tsumogiri: true),
    ]);
    final x = turnOf(facts(p), 1);
    expect(x['melds'], 1);
    final v = optionOf(x, '1z')['value'] as Map<String, dynamic>;
    expect([v['already_riichi'], v['can_riichi'], v['furiten']], [false, true, false]);
    final waits = (v['waits'] as List).cast<Map<String, dynamic>>();
    expect([for (final w in waits) w['tile']], ['5s', '8s']);
    for (final w in waits) {
      // 탕야오(안깡 2m 도 중장패) · 핑후 아님(깡). 론 부 20 + 멘젠 론 10 + 중장 안깡 16 = 46 → 50부.
      // 다마 론 1판 50부 400 × 4 = 1,600. 쯔모 부 20 + 2 + 16 = 38 → 40부, 2판 640 → 700 · 1,300 = 2,700.
      // 리치 론 2판 50부 800 × 4 = 3,200. 리치 쯔모 3판 40부 1,280 → 1,300 · 2,600 = 5,200.
      expect(w['dama_ron'], score(1600, 1, 50, ['탕야오']), reason: '${w['tile']}');
      expect(w['dama_tsumo'], score(2700, 2, 40, ['멘젠 쯔모', '탕야오']), reason: '${w['tile']}');
      expect(w['riichi_ron'], score(3200, 2, 50, ['리치', '탕야오']), reason: '${w['tile']}');
      expect(w['riichi_tsumo'], score(5200, 3, 40, ['리치', '멘젠 쯔모', '탕야오']), reason: '${w['tile']}');
    }
  });

  test('④ 이미 리치: 선언 차례는 선언 전(already false · can true), 다음 차례는 already true · dama null', () {
    final p = paifu([
      draw(1, pinfuTanyao, '1z'),
      discard(1, '1z', hand: pinfuTanyao, riichi: true, tsumogiri: true),
      discard(2, '9p'),
      discard(3, '9p'),
      draw(1, pinfuTanyao, '9m'),
      discard(1, '9m', hand: pinfuTanyao, tsumogiri: true),
    ]);
    final f = facts(p);
    final t1 = turnOf(f, 1), t2 = turnOf(f, 2);
    expect(t1['riichi_declared'], isTrue);
    expect(t1['status'], isNot('forced'));
    expect(t2['status'], 'forced');
    final v1 = optionOf(t1, '1z')['value'] as Map<String, dynamic>;
    expect([v1['already_riichi'], v1['can_riichi']], [false, true]);
    final w1 = (v1['waits'] as List).first as Map;
    expect(w1['dama_ron'], score(2000, 2, 30, ['핑후', '탕야오']));
    expect(w1['riichi_ron'], score(3900, 3, 30, ['리치', '핑후', '탕야오']));

    final v2 = optionOf(t2, '9m')['value'] as Map<String, dynamic>;
    // 이미 리치: can_riichi 는 "아직 리치 전" 이 아니라 거짓, 리치 칸은 리치 붙인 값.
    expect([v2['already_riichi'], v2['can_riichi'], v2['furiten']], [true, false, false]);
    for (final w in (v2['waits'] as List).cast<Map<String, dynamic>>()) {
      expect(w['dama_ron'], isNull);
      expect(w['dama_tsumo'], isNull);
      expect(w['riichi_ron'], score(3900, 3, 30, ['리치', '핑후', '탕야오']));
      expect(w['riichi_tsumo'], score(5200, 4, 20, ['리치', '멘젠 쯔모', '핑후', '탕야오']));
    }
  });

  test('⑤ 후리텐: 후보 자신이 대기(8s) · 앞서 버린 패(강)가 대기', () {
    // 1번째: 234m 456m 567p 66p 678s(화료 꼴)에서 8s 를 버림 → 5s · 8s 대기에 8s 자신 → 후리텐.
    // 2번째: 1z 를 뽑아 버림 → 강에 8s → 후리텐.
    final p = paifu([
      draw(1, '234456m567p66p67s', '8s'),
      discard(1, '8s', hand: pinfuTanyao, tsumogiri: true),
      discard(2, '9p'),
      discard(3, '9p'),
      draw(1, pinfuTanyao, '1z'),
      discard(1, '1z', hand: pinfuTanyao, tsumogiri: true),
    ]);
    final f = facts(p);
    final v1 = optionOf(turnOf(f, 1), '8s')['value'] as Map<String, dynamic>;
    expect([for (final w in v1['waits'] as List) w['tile']], ['5s', '8s']);
    expect(v1['furiten'], isTrue);
    final v2 = optionOf(turnOf(f, 2), '1z')['value'] as Map<String, dynamic>;
    expect([for (final w in v2['waits'] as List) w['tile']], ['5s', '8s']);
    expect(v2['furiten'], isTrue);
    // 후리텐이어도 점수 칸은 그대로(론 가능 여부는 판정하지 않음).
    expect(((v2['waits'] as List).first as Map)['dama_ron'], score(2000, 2, 30, ['핑후', '탕야오']));
    // 같은 손 · 강이 비면 후리텐 아님(① 과 같은 손, 1z 는 대기가 아님).
    final q = paifu([draw(1, pinfuTanyao, '1z'), discard(1, '1z', hand: pinfuTanyao, tsumogiri: true)]);
    expect((optionOf(turnOf(facts(q), 1), '1z')['value'] as Map)['furiten'], isFalse);
  });

  test('⑥ 텐파이 아닌 후보에는 value 칸 자체가 없음 · 텐파이 후보에만', () {
    final p = paifu([draw(1, pinfuTanyao, '1z'), discard(1, '1z', hand: pinfuTanyao, tsumogiri: true)]);
    final x = turnOf(facts(p), 1);
    final opts = (x['options'] as List).cast<Map<String, dynamic>>();
    expect(opts.length, greaterThan(1));
    for (final o in opts) {
      expect(o.containsKey('value'), o['shanten'] == 0, reason: '${o['discard']}');
    }
    expect([for (final o in opts) if (o.containsKey('value')) o['discard']], ['1z']);
    // 판 3 칸 순서는 그대로, value 는 맨 뒤.
    expect(optionOf(x, '1z').keys, ['discard', 'shanten', 'total', 'kinds', 'tiles', 'value']);
    expect(optionOf(x, '2m').keys, ['discard', 'shanten', 'total', 'kinds', 'tiles']);

    // 재료 없음: 국 이름에서 장풍을 못 읽으면 텐파이 후보라도 칸 없음.
    final bad = paifu([draw(1, pinfuTanyao, '1z'), discard(1, '1z', hand: pinfuTanyao, tsumogiri: true)], round: '?');
    expect(optionOf(turnOf(facts(bad), 1), '1z').containsKey('value'), isFalse);
  });

  group('⑦ 적5 · 도라', () {
    test('적5(567p 의 0p) + 도라 1(표시패 5s → 6s): 다마 론 7,700 · 쯔모 만관 8,000 · 리치 론 만관 8,000 · 리치 쯔모 하네만 12,000', () {
      const hand = '234456m067p66p67s';
      final p = paifu([draw(1, hand, '1z'), discard(1, '1z', hand: hand, tsumogiri: true)], dora: ['5s']);
      final waits = ((optionOf(turnOf(facts(p), 1), '1z')['value'] as Map)['waits'] as List).cast<Map<String, dynamic>>();
      expect([for (final w in waits) w['tile']], ['5s', '8s']);
      for (final w in waits) {
        // 도라 6s 1 + 적도라 1 = 2. 다마 론 4판 30부 1,920 × 4 = 7,680 → 7,700.
        expect(w['dama_ron'], score(7700, 4, 30, ['핑후', '탕야오'], dora: 2), reason: '${w['tile']}');
        // 다마 쯔모 5판 20부 → 만관(자 2,000 · 친 4,000 = 8,000).
        expect(w['dama_tsumo'], score(8000, 5, 20, ['멘젠 쯔모', '핑후', '탕야오'], dora: 2, limit: '만관'),
            reason: '${w['tile']}');
        // 리치 론 5판 30부 → 만관 8,000.
        expect(w['riichi_ron'], score(8000, 5, 30, ['리치', '핑후', '탕야오'], dora: 2, limit: '만관'), reason: '${w['tile']}');
        // 리치 쯔모 6판 → 하네만(자 3,000 · 친 6,000 = 12,000).
        expect(w['riichi_tsumo'], score(12000, 6, 20, ['리치', '멘젠 쯔모', '핑후', '탕야오'], dora: 2, limit: '하네만'),
            reason: '${w['tile']}');
      }
    });

    // 버리기 전 234m 456m 0p 5p 666p 7p 67s — 5p 를 버리면 ① 과 같은 꼴(567p 66p). 적5 가 남는지는 버린 5 가 적5 인가로.
    test('실제 버림이 적5(0p): 5p 후보의 값에서 적5 가 빠짐(다마 론 2,000 · 도라 0)', () {
      final p = paifu([draw(1, '234456m05p666p67s', '7p'), discard(1, '0p', hand: '234456m5666p7p67s')]);
      final x = turnOf(facts(p), 1);
      expect(x['discard'], '5p');
      final w = ((optionOf(x, '5p')['value'] as Map)['waits'] as List).first as Map;
      expect(w['dama_ron'], score(2000, 2, 30, ['핑후', '탕야오']));
    });
    test('실제 버림이 다른 패: 5p 후보는 보통 5p 를 버린 것으로 → 적5 남음(다마 론 3판 30부 3,900 · 도라 1)', () {
      // 실제로는 6p 를 버림(버린 뒤 1샹텐). 5p 후보 값만 본다.
      final p = paifu([draw(1, '234456m05p666p67s', '7p'), discard(1, '6p', hand: '234456m05p667p67s')]);
      final x = turnOf(facts(p), 1);
      expect(optionOf(x, '6p').containsKey('value'), isFalse);
      final w = ((optionOf(x, '5p')['value'] as Map)['waits'] as List).first as Map;
      // 핑후 · 탕야오 · 적도라 1 = 3판 30부, 960 × 4 = 3,840 → 3,900.
      expect(w['dama_ron'], score(3900, 3, 30, ['핑후', '탕야오'], dora: 1));
    });
  });

  group('⑧ 질문 칩: 실제 버림 뒤 텐파이이고 value 가 있으면 "N순 텐파이는 몇 점짜리였어?"', () {
    final chip = tenpaiValueQuestion(1);
    List<String> chips(Paifu p, int n) {
      final r = reviewPaifu(p);
      return suggestedQuestions(p, r, r.turns.firstWhere((t) => t.turn == n));
    }

    test('텐파이(① 손) → 칩 하나(다른 차례 질문이 없으면 그것만)', () {
      final p = paifu([draw(1, pinfuTanyao, '1z'), discard(1, '1z', hand: pinfuTanyao, tsumogiri: true)]);
      expect(chip, '1순 텐파이는 몇 점짜리였어?');
      expect(chips(p, 1), [chip]);
      expect(questionTurns(chip), [1]);
      final r = reviewPaifu(p);
      expect(tenpaiValueOf(p, r.turns.single, Tiles.parse('1z')), isNotNull);
    });
    test('실제 버림 뒤 텐파이가 아님 → 칩 없음(다른 후보가 텐파이여도)', () {
      final p = paifu([draw(1, '234456m05p666p67s', '7p'), discard(1, '6p', hand: '234456m05p667p67s')]);
      expect(chips(p, 1), isNot(contains(chip)));
    });
    test('텐파이지만 value 가 없음(장풍 모름) → 칩 없음', () {
      final p = paifu([draw(1, pinfuTanyao, '1z'), discard(1, '1z', hand: pinfuTanyao, tsumogiri: true)], round: '?');
      expect(chips(p, 1), isNot(contains(chip)));
    });
    test('남 리치 차례(수비 질문 둘) + 텐파이 → 맨 뒤에 붙어 셋', () {
      final p = paifu([
        discard(2, '9p', riichi: true),
        draw(1, pinfuTanyao, '1z'),
        discard(1, '1z', hand: pinfuTanyao, tsumogiri: true),
      ]);
      expect(chips(p, 1), ['1순에 버린 동 위험했어?', '1순에 뭘 버리면 제일 안전했어?', chip]);
    });
  });

  test('tenpaiValues: 텐파이 후보 전부 · tenpaiValueOf 와 같은 값', () {
    final p = paifu([draw(1, '234456m567p66p67s', '8s'), discard(1, '8s', hand: pinfuTanyao, tsumogiri: true)]);
    final r = reviewPaifu(p);
    final t = r.turns.single;
    final all = tenpaiValues(p, t);
    expect(all.keys.toSet(), {for (final o in t.options) if (o.shanten == 0) o.tile});
    for (final e in all.entries) {
      expect(tenpaiValueOf(p, t, e.key), e.value);
    }
  });
}
