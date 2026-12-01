// 판 요약의 Mortal 일치율 · 의문수 · 별점(설계서 docs/mortal_review_design_1201.md 13절 1 · 5).
// 21판 녹음 응답(test/fixtures/mortal, 네트워크 안 씀)으로 판마다 별 · 일치율을 지킨다.
import 'dart:convert';
import 'dart:io';

import 'package:flutter_test/flutter_test.dart';
import 'package:mahjong_calc/paifu/mortal_match_rate.dart';
import 'package:mahjong_calc/paifu/mortal_review.dart';
import 'package:mahjong_calc/paifu/paifu.dart';
import 'package:mahjong_calc/paifu/tenhou6_export.dart';

Map<String, dynamic> _json(String path) =>
    jsonDecode(File(path).readAsStringSync(encoding: utf8)) as Map<String, dynamic>;

MortalMove _mv(MortalMoveKind kind, MortalGrade g, {bool guessed = false}) => MortalMove(
      decision: MortalDecision(
          n: 1, trigger: 'tsumo:0:1m', actual: '1m', best: '1m', top: const [], delta: 0, pActual: 1, grade: g),
      kind: kind,
      eventIndex: 0,
      seat: 0,
      guessed: guessed,
      expected: '1m',
    );

MortalGame _game(List<MortalMove> moves) => MortalGame(
      MortalResponse.fromJson({
        'status': 'ok',
        'decisions': [
          {'n': 1, 'trigger': 'tsumo:0:1m', 'actual': '1m', 'best': '1m', 'top': <Object>[], 'grade': 'best'},
        ],
      })!,
      MortalMatch(moves, const [], 0, 0),
    );

void main() {
  group('별 경계(분수로 정확히: 9/10 · 5/6 · 3/4 · 2/3, 분모 6 미만은 없음)', () {
    test('경계값', () {
      expect(mortalStarsOf(9, 10), 5); // 90%
      expect(mortalStarsOf(26, 29), 4); // 89.7%
      expect(mortalStarsOf(5, 6), 4); // 83.33…% = 5/6
      expect(mortalStarsOf(10, 12), 4);
      expect(mortalStarsOf(15, 18), 4);
      expect(mortalStarsOf(24, 29), 3); // 82.8%
      expect(mortalStarsOf(3, 4), null); // 분모 4 < 6
      expect(mortalStarsOf(6, 8), 3); // 75%
      expect(mortalStarsOf(9, 12), 3);
      expect(mortalStarsOf(14, 19), 2); // 73.7%
      expect(mortalStarsOf(4, 6), 2); // 66.66…% = 2/3
      expect(mortalStarsOf(20, 30), 2);
      expect(mortalStarsOf(13, 20), 1); // 65%
      expect(mortalStarsOf(0, 6), 1);
      expect(mortalStarsOf(6, 6), 5);
    });

    test('분모 6 미만이면 별 없음(5/5 도)', () {
      for (var n = 0; n < 6; n++) {
        for (var m = 0; m <= n; m++) {
          expect(mortalStarsOf(m, n), isNull, reason: '$m/$n');
        }
      }
    });

    test('경계를 부동소수로 비교했을 때 밀릴 수 있는 분모 전부(6 ~ 300)에서 분수 정의와 같음', () {
      for (var n = 6; n <= 300; n++) {
        for (var m = 0; m <= n; m++) {
          final want = 10 * m >= 9 * n
              ? 5
              : 6 * m >= 5 * n
                  ? 4
                  : 4 * m >= 3 * n
                      ? 3
                      : 3 * m >= 2 * n
                          ? 2
                          : 1;
          expect(mortalStarsOf(m, n), want);
        }
      }
    });
  });

  group('일치율 · 의문수', () {
    test('hero 자기 차례 결정만, 짐작 · 강제 · 규칙 위반 뺌, 남의 버림 · 쯔모 화료 결정 뺌', () {
      final g = _game([
        _mv(MortalMoveKind.turn, MortalGrade.best),
        _mv(MortalMoveKind.turn, MortalGrade.best),
        _mv(MortalMoveKind.turn, MortalGrade.good),
        _mv(MortalMoveKind.turn, MortalGrade.blunder),
        _mv(MortalMoveKind.turn, MortalGrade.best, guessed: true),
        _mv(MortalMoveKind.turn, MortalGrade.forced),
        _mv(MortalMoveKind.turn, MortalGrade.ruleViolation),
        _mv(MortalMoveKind.call, MortalGrade.best),
        _mv(MortalMoveKind.call, MortalGrade.mistake),
        _mv(MortalMoveKind.end, MortalGrade.best),
      ]);
      final r = mortalMatchRate(g);
      expect((r.matched, r.total, r.doubtful), (2, 4, 2));
      expect(r.pct, 50);
      expect(r.doubtfulPct, 50);
      expect(r.stars, isNull); // 분모 4
      expect(r.rateText, 'Mortal 일치율 50%(2 / 4)');
      expect(r.doubtfulText, '의문수 2(50%)');
    });

    test('반올림(반은 올림) · 일치율 + 의문수 비율 = 100 · 분모 0', () {
      expect(const MortalMatchRate(18, 25).rateText, 'Mortal 일치율 72%(18 / 25)');
      expect(const MortalMatchRate(18, 25).doubtfulText, '의문수 7(28%)');
      expect(const MortalMatchRate(1, 8).pct, 13); // 12.5 → 13
      expect(const MortalMatchRate(1, 8).doubtfulPct, 87);
      expect(const MortalMatchRate(2, 3).pct, 67);
      expect(const MortalMatchRate(0, 0).pct, isNull);
      expect(const MortalMatchRate(0, 0).rateText, 'Mortal 일치율 —');
      expect(const MortalMatchRate(0, 0).stars, isNull);
    });
  });

  test('21판 녹음 응답: 판마다 일치 / 분모 · 별', () {
    final files = Directory('test/fixtures/mortal').listSync().whereType<File>().map((f) => f.path).toList()..sort();
    final got = <String, String>{};
    for (final f in files) {
      final name = f.replaceAll('\\', '/').split('/').last.replaceAll('.json', '');
      if (name.startsWith('k')) continue;
      final j = _json(f);
      final p = Paifu.fromJson(_json(j['paifu'] as String));
      final g = mortalGameOf(p, toTenhou6(p), MortalResponse.fromJson(j['response'] as Map<String, dynamic>)!);
      final r = mortalMatchRate(g);
      // 서버 등급으로 따로 셈: hero 자기 차례 결정 = 남의 버림 · 쯔모 화료 결정이 아닌 것.
      final own = g.moves.where((m) => m.kind == MortalMoveKind.turn && m.counted).toList();
      expect(r.total, own.length);
      expect(r.matched, own.where((m) => m.decision.best == m.decision.actual).length, reason: name);
      got[name] = '${r.matched}/${r.total} ${r.pct}% ★${r.stars ?? '-'}';
    }
    if (Platform.environment['MORTAL_DUMP'] == '1') {
      // ignore: avoid_print
      got.forEach((k, v) => print('$k $v'));
    }
    expect(got.length, 21);
    expect(got, _want);
  });
}

// 12-01 녹음 응답 기준. 분모 6 미만(h3_143158 · h3_144427 · h3_152545 · r14_133610)은 별 없음.
const _want = <String, String>{
  'L16_135321': '10/17 59% ★1',
  'h3_143158': '2/4 50% ★-',
  'h3_143539': '6/10 60% ★1',
  'h3_144427': '4/4 100% ★-',
  'h3_144748': '7/10 70% ★2',
  'h3_145625': '3/6 50% ★1',
  'h3_150528': '11/16 69% ★2',
  'h3_151410': '3/7 43% ★1',
  'h3_151953': '11/12 92% ★5',
  'h3_152545': '5/5 100% ★-',
  'h3_153010': '12/15 80% ★3',
  'h3_153825': '6/12 50% ★1',
  'r11_130921': '4/8 50% ★1',
  'r12_131655': '7/7 100% ★5',
  'r13_132644': '2/8 25% ★1',
  'r14_133610': '1/1 100% ★-',
  'r15_134151': '10/17 59% ★1',
  'r16_135321': '5/17 29% ★1',
  'r17_140450': '8/11 73% ★2',
  'r18_141259': '5/7 71% ★2',
  'r19_142013': '5/7 71% ★2',
};
