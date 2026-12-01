// 복기 화면은 Mortal 만으로(설계서 docs/mortal_review_design_1201.md 12절): Mortal 결정이 붙은 차례의 글에는 엔진 숫자
// (유효패 · 샹텐 · 방총 위험 · 기대 타점)가 없고 Mortal 이 고를 확률 · 순위만 있다. Mortal 을 못 쓰는 대신 길(엔진 등급)의
// 글은 바뀌기 전과 같다.
//
// 대신 길 기준 글은 test/fixtures/mortal_fallback_bubbles.json(12절 구현 전 코드로 만든 말풍선 글). 일부러 엔진 글을 바꿨으면
// `MORTAL_GOLDEN=1 flutter test test/mortal_only_text_test.dart` 로 다시 쓴다.
import 'dart:convert';
import 'dart:io';

import 'package:flutter_test/flutter_test.dart';
import 'package:mahjong_calc/paifu/mortal_review.dart';
import 'package:mahjong_calc/paifu/mortal_sentence.dart';
import 'package:mahjong_calc/paifu/paifu.dart';
import 'package:mahjong_calc/paifu/paifu_review.dart';
import 'package:mahjong_calc/paifu/review_sentence.dart' show stageSentence;
import 'package:mahjong_calc/paifu/tenhou6_export.dart';
import 'package:mahjong_calc/ui/paifu/review_view.dart';

Map<String, dynamic> _json(String path) =>
    jsonDecode(File(path).readAsStringSync(encoding: utf8)) as Map<String, dynamic>;

class _Rec {
  final String name;
  final Paifu paifu;
  final MortalResponse response;
  _Rec(this.name, this.paifu, this.response);
}

/// 21판 녹음(assets/paifu · paifu_h3, r20 빼고). 깡 시험 판(k*)은 뺀다.
List<_Rec> _load() {
  final files = Directory('test/fixtures/mortal').listSync().whereType<File>().map((f) => f.path).toList()..sort();
  final out = <_Rec>[];
  for (final f in files) {
    final name = f.replaceAll('\\', '/').split('/').last.replaceAll('.json', '');
    if (name.startsWith('k')) continue;
    final j = _json(f);
    out.add(_Rec(
      name,
      Paifu.fromJson(_json(j['paifu'] as String)),
      MortalResponse.fromJson(j['response'] as Map<String, dynamic>)!,
    ));
  }
  return out;
}

/// 말풍선이 보이는 글 전부(제목 · 구석 · 두 줄 · 밀기 · 접기 · 문장).
Map<String, Object?> _bubbleTexts(ReviewBubble b) => {
      'title': b.title,
      'corner': b.corner,
      'lines': b.lines,
      'pushFold': b.pushFoldNote,
      'pushFoldDetail': b.pushFoldDetail,
      'sentence': b.sentence,
    };

const _goldenPath = 'test/fixtures/mortal_fallback_bubbles.json';

void main() {
  final recs = _load();
  // 엔진 포함 리뷰(재생 화면이 참고값 계산을 마친 뒤와 같음 — 위험 · 밀기 · 접기 · 엔진 후보가 다 있음).
  late Map<String, PaifuReview> engine;
  setUpAll(() {
    engine = {for (final r in recs) r.name: reviewPaifu(r.paifu, withEngine: true)};
  });
  MortalGame game(_Rec r) => mortalGameOf(r.paifu, toTenhou6(r.paifu), r.response);

  test('21판', () => expect(recs.length, 21));

  group('대신 길(Mortal 없음 · 못 씀)은 바뀌기 전 글 그대로', () {
    Map<String, Object?> textsOf(PaifuReview review) => {
          for (final t in review.turns) '${t.eventIndex}': _bubbleTexts(ReviewBubble.turn(t, step: t.eventIndex + 1)),
        };

    test('Mortal 없음(attachMortal(null)) · dora_unknown 응답 — 21판 모든 차례 말풍선', () {
      final got = <String, Object?>{};
      for (final r in recs) {
        final base = engine[r.name]!;
        final none = attachMortal(base, null);
        final resp = MortalResponse.fromJson({'status': 'dora_unknown', 'reason': '도라 표시패 기록 없음', 'decisions': []})!;
        final fallback = attachMortal(base, mortalGameOf(r.paifu, toTenhou6(r.paifu), resp));
        expect(fallback.turns.every((t) => t.mortal == null), isTrue);
        final a = textsOf(none), b = textsOf(fallback);
        expect(jsonEncode(b), jsonEncode(a), reason: r.name);
        got[r.name] = a;
      }
      final enc = const JsonEncoder.withIndent(' ').convert(got);
      if (Platform.environment['MORTAL_GOLDEN'] == '1') {
        File(_goldenPath).writeAsStringSync('$enc\n', encoding: utf8);
      }
      final want = jsonDecode(File(_goldenPath).readAsStringSync(encoding: utf8));
      expect(jsonEncode(got), jsonEncode(want));
    });
  });

  group('Mortal 차례 글에 엔진 숫자 없음(12절 5 훑기)', () {
    // 엔진 숫자 글: 유효패 · 대기(장수) · 샹텐 · 방총 위험 · 기대 타점(점) · 엔진 구석("−5장").
    final banned = RegExp(r'유효패|샹텐|방총|위험|점|\d장');

    test('21판 모든 Mortal 차례: 제목 · 구석 · 두 줄 · 밀기 · 접기 · 문장 · 후보 순위', () {
      var turns = 0, texts = 0, withProb = 0;
      final dump = Platform.environment['MORTAL_DUMP'] == '1';
      for (final r in recs) {
        final review = attachMortal(engine[r.name]!, game(r));
        expect(review.mortalUsable, isTrue, reason: r.name);
        for (final t in review.turns) {
          expect(t.mortal, isNotNull, reason: '${r.name} ${t.turn}순');
          turns++;
          final b = ReviewBubble.turn(t, step: t.eventIndex + 1);
          expect(b.pushFoldNote, isNull);
          expect(b.pushFoldDetail, isNull);
          final all = <String>[
            b.title,
            ?b.corner,
            ...b.lines,
            ?b.sentence,
            for (final mv in t.mortal!.moves) '${mortalTriggerText(mv.decision)}: ${mortalTopLine(mv.decision)}',
          ];
          for (final s in all) {
            texts++;
            expect(banned.hasMatch(s), isFalse, reason: '${r.name} ${t.turn}순: $s');
          }
          // 두 줄은 모두 확률로 끝난다(" · 72%" · " · 1% 미만").
          for (final l in b.lines) {
            expect(RegExp(r' · (\d+%|1% 미만)$').hasMatch(l), isTrue, reason: '${r.name} ${t.turn}순: $l');
          }
          if (b.lines.isNotEmpty) withProb++;
          // 문장에는 확률 꼬리 없음 · 구석은 "N위"(출처 표시가 이미 "Mortal") — 고정 높이 말풍선에서 안 잘리게(12-01 웹 확인).
          expect(b.sentence, isNot(contains('%')), reason: '${r.name} ${t.turn}순');
          if (b.corner != null) expect(b.corner, matches(RegExp(r'^\d+위$')));
          if (dump) {
            // ignore: avoid_print
            print('${r.name} ${t.turn}순 [${mortalTurnDiff(t).name}/${t.mortal!.grade.name}] ${all.join(' | ')}');
          }
        }
      }
      // hero 버림 차례 275(짐작 · 리치 중 83 은 두 줄이 비어 확률 없음).
      expect(turns, 275);
      expect(withProb, 192);
      expect(texts, greaterThan(turns * 3));
    });

    test('남의 버림 결정 글(제목 · 두 줄 · 문장)에도 엔진 숫자 없음', () {
      var n = 0;
      for (final r in recs) {
        for (final m in game(r).moves) {
          if (m.kind != MortalMoveKind.call) continue;
          n++;
          for (final s in [
            mortalCallTitle(m, who: '남 A', tile: '5통'),
            ...mortalCallLines(m),
            mortalCallSentence(m),
            mortalTopLine(m.decision),
          ]) {
            expect(banned.hasMatch(s), isFalse, reason: '${r.name} 결정 ${m.decision.n}: $s');
          }
        }
      }
      expect(n, greaterThan(0));
    });

    test('밀기 · 접기 판정이 있는 차례도 Mortal 이 붙으면 그 줄을 빼고, 없으면 그대로', () {
      // 21판에는 밀기 · 접기 차례가 없어(위 기준 글의 pushFold 가 모두 null) 손으로 만든 차례에 Mortal 결정을 끼운다.
      final r = recs.firstWhere((r) => r.name == 'h3_144748');
      final withM = attachMortal(engine[r.name]!, game(r)).turns.firstWhere((t) => t.mortal!.headline.decision.n == 10);
      final spot = PushFoldSpot(
        action: PushFoldAction.push,
        shantenBefore: 3,
        discard: withM.discard.tile,
        discardRisk: 13.39,
        minRisk: 0,
        safest: [withM.discard.tile == 0 ? 1 : 0],
        efficient: withM.discard.tile,
        efficientRisk: 13.39,
      );
      TurnReview pf(TurnReview t, MortalTurn? m) => TurnReview(
            eventIndex: t.eventIndex,
            turn: t.turn,
            discard: t.discard,
            drawn: t.drawn,
            tsumogiri: t.tsumogiri,
            riichiDeclared: t.riichiDeclared,
            status: ReviewStatus.defense,
            melds: t.melds,
            shantenBefore: 3,
            riichiSeats: const [1],
            pushFold: spot,
            mortal: m,
          );
      final engineOnly = ReviewBubble.turn(pf(withM, null), step: 1);
      expect(engineOnly.pushFoldNote, startsWith('보통은 접는 자리입니다.'));
      expect(engineOnly.pushFoldDetail, contains('샹텐'));
      expect(engineOnly.pushFoldLong, isTrue);
      final mortal = ReviewBubble.turn(pf(withM, withM.mortal), step: 1);
      expect(mortal.pushFoldNote, isNull);
      expect(mortal.pushFoldDetail, isNull);
      expect(mortal.pushFoldLong, isFalse);
    });
  });

  group('확률 · 순위 꼴(12절 1)', () {
    late List<TurnReview> h3;
    setUpAll(() {
      final r = recs.firstWhere((r) => r.name == 'h3_144748');
      h3 = attachMortal(engine[r.name]!, game(r)).turns;
    });

    test('확률 글: 반올림 정수 %, 1% 미만', () {
      expect(mortalPctText(0.6227), '62%');
      expect(mortalPctText(1.0), '100%');
      expect(mortalPctText(0.0), '1% 미만');
      expect(mortalPctText(0.0099), '1% 미만');
      expect(mortalPctText(0.01), '1%');
      expect(mortalPctText(0.025), '3%');
    });

    test('보통(h3_144748 결정 10: 실제 7통 · 최선 3만 · 큰 실수 · 2위)', () {
      final t = h3.firstWhere((t) => t.mortal!.headline.decision.n == 10);
      expect(mortalTurnTitle(t), '7통 버림 · 큰 실수');
      expect(mortalTurnLines(t), ['내 수 7통 버림 · 1% 미만', 'Mortal 3만 버림 · 100%']);
      expect(mortalTurnCorner(t), '2위');
      // 확률은 두 줄에만(문장에 붙이면 고정 높이 말풍선에서 잘림 — 12-01 웹 확인).
      expect(mortalTurnSentence(t), 'Mortal 은 3만을 골랐습니다. 차이가 아주 큽니다.');
      expect(
        mortalTopLine(t.mortal!.headline.decision),
        '1 3만 100% · 2 7통(실제) 1% 미만 · 3 6통 1% 미만 · 4 5만 1% 미만 · 5 3통 1% 미만',
      );
    });

    test('최선(결정 7: 8만 62%) — 첫 줄만 · 구석 없음 · 확률 꼬리 없는 문장', () {
      final t = h3.firstWhere((t) => t.mortal!.headline.decision.n == 7);
      expect(mortalTurnTitle(t), '8만 버림 · 최선입니다');
      expect(mortalTurnLines(t), ['내 수 8만 버림 · 62%']);
      expect(mortalTurnCorner(t), isNull);
      expect(mortalTurnSentence(t), 'Mortal 도 이 수를 골랐습니다.');
      expect(mortalTopLine(t.mortal!.headline.decision), startsWith('1 8만(실제) 62% · 2 7통 38% · 3 4삭 1% 미만'));
    });

    test('내 수가 후보(top 5) 밖이면 p_actual · 순위를 씀', () {
      const d = MortalDecision(
        n: 1,
        trigger: 'tsumo:0:1m',
        actual: 'N',
        best: '3m',
        top: [
          MortalOption('3m', 1, 0.7),
          MortalOption('4m', 0.9, 0.2),
          MortalOption('5m', 0.8, 0.05),
          MortalOption('6m', 0.7, 0.03),
          MortalOption('7m', 0.6, 0.015),
        ],
        delta: 2,
        pActual: 0.004,
        grade: MortalGrade.blunder,
        rank: 7,
      );
      expect(mortalProbOf(d, 'N'), 0.004);
      expect(mortalProbOf(d, '9m'), isNull);
      expect(mortalTopLine(d), '1 3만 70% · 2 4만 20% · 3 5만 5% · 4 6만 3% · 5 7만 2% · 7 북(실제) 1% 미만');
      final base = h3.firstWhere((t) => t.mortal!.headline.decision.n == 10);
      final t = base.withMortal(MortalTurn([
        MortalMove(
          decision: d,
          kind: MortalMoveKind.turn,
          eventIndex: base.eventIndex,
          seat: 0,
          guessed: false,
          expected: 'N',
        ),
      ]));
      expect(mortalTurnLines(t), ['내 수 북 버림 · 1% 미만', 'Mortal 3만 버림 · 70%']);
      expect(mortalTurnCorner(t), '7위');
      expect(mortalTurnSentence(t), 'Mortal 은 3만을 골랐습니다. 차이가 아주 큽니다.');
    });

    test('적5 여부만 갈림(손으로 만든 결정 — 21판에는 없음)', () {
      final base = h3.firstWhere((t) => t.mortal!.headline.decision.n == 10);
      const d = MortalDecision(
        n: 1,
        trigger: 'tsumo:0:1m',
        actual: '5p',
        best: '5pr',
        top: [MortalOption('5pr', 1, 0.81), MortalOption('5p', 0.2, 0.19)],
        delta: 0.8,
        pActual: 0.19,
        grade: MortalGrade.mistake,
        rank: 2,
      );
      final t = base.withMortal(MortalTurn([
        MortalMove(decision: d, kind: MortalMoveKind.turn, eventIndex: base.eventIndex, seat: 0, guessed: false, expected: '5p'),
      ]));
      expect(mortalTurnLines(t), ['내 수 보통 5통 버림 · 19%', 'Mortal 적5통 버림 · 81%']);
      expect(mortalTurnCorner(t), '2위');
      expect(mortalTurnSentence(t), 'Mortal 은 보통 5통 대신 적5통을 버렸습니다(같은 5, 적5 여부만 다름). 차이가 큽니다.');
      expect(mortalTopLine(d), '1 적5통 81% · 2 5통(실제) 19%');
    });

    test('단계 문장: Mortal 을 쓰는 판은 남의 리치 "수비 판단은 평가하지 않습니다" · 끝 "이 판 패효율 N" 을 뺌, 배패 · 내 리치는 같음', () {
      const other = ReviewStage(kind: ReviewStageKind.riichi, step: 20, seat: 2);
      expect(stageSentence(other, seatLabel: (s) => '서 다'), endsWith('여기부터 수비 판단은 평가하지 않습니다.'));
      expect(mortalStageSentence(other, seatLabel: (s) => '서 다'), '서 다 자리가 리치했습니다.');
      const end = ReviewStage(kind: ReviewStageKind.end, step: 90);
      expect(stageSentence(end, result: '론 · 8,000점', efficiencyPct: 94), '론 · 8,000점\n이 판 패효율 94');
      expect(mortalStageSentence(end, result: '론 · 8,000점', efficiencyPct: 94), '론 · 8,000점');
      expect(mortalStageSentence(end), '결과 기록 없음');
      for (final s in const [
        ReviewStage(kind: ReviewStageKind.start, step: 0, startShanten: 3), // 배패 N샹텐은 사실이라 그대로
        ReviewStage(kind: ReviewStageKind.riichi, step: 38, seat: 0, riichiTurn: 8, afterRiichi: 2),
      ]) {
        expect(mortalStageSentence(s, result: '론', efficiencyPct: 90), stageSentence(s, result: '론', efficiencyPct: 90));
      }
    });

    test('남의 버림 결정 두 줄에 고를 확률(h3_150528 결정 7: 넘김 5% ↔ Mortal 퐁 95%), 규칙 위반은 꼬리 없음', () {
      MortalMove move(String name, int n) =>
          game(recs.firstWhere((r) => r.name == name)).moves.firstWhere((m) => m.decision.n == n);
      final m = move('h3_150528', 7);
      expect(m.kind, MortalMoveKind.call);
      expect(mortalCallLines(m), ['내 수 넘김 · 5%', 'Mortal 퐁 · 95%']);
      expect(mortalCallTitle(m, who: '남 A', tile: '3통'), '남 A · 3통 버림 → 넘김 · 부정확');
      expect(mortalCallSentence(m), '울어야 했는데 넘겼습니다 — Mortal 은 퐁을 골랐습니다.');
      final rv = move('h3_151410', 12);
      expect(rv.grade, MortalGrade.ruleViolation);
      expect(mortalCallLines(rv), ['내 수 화료', 'Mortal 넘김 · 100%']);
    });

    test('규칙 위반(p_actual 없음)은 확률 꼬리 없이', () {
      const d = MortalDecision(
        n: 1,
        trigger: 'tsumo:0:1m',
        actual: 'Hora',
        best: '3m',
        top: [MortalOption('3m', 1, 0.9)],
        delta: null,
        pActual: null,
        grade: MortalGrade.ruleViolation,
      );
      expect(mortalTopLine(d), '1 3만 90%');
    });
  });
}
