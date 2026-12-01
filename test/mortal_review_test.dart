// 패보 리뷰의 Mortal 등급 — 서버 응답 읽기 · 결정 ↔ 패보 사건 짝짓기 · 리뷰에 붙이기 · 글(설계서
// docs/mortal_review_design_1201.md 11절 2 · 3 · 7).
//
// 서버 응답은 녹음해 둔 파일(test/fixtures/mortal/*.json — tool/mortal_review_try.dart --record 로 노트북 2단계 서버에서 받음)을
// 쓴다. 네트워크는 쓰지 않는다. 각 파일: {"paifu": 패보 경로, "request": 보낸 본문, "response": 서버 응답}.
// 21판(assets/paifu · assets/paifu_h3, r20 빼고) + 시험용 깡 판 둘(test/fixtures/mortal_paifu, hero 안깡 · 가깡 · 대명깡 ·
// 린샨 화료와 남의 깡).
import 'dart:convert';
import 'dart:io';

import 'package:flutter_test/flutter_test.dart';
import 'package:mahjong_calc/paifu/mortal_review.dart';
import 'package:mahjong_calc/paifu/mortal_sentence.dart';
import 'package:mahjong_calc/paifu/paifu.dart';
import 'package:mahjong_calc/paifu/paifu_review.dart';
import 'package:mahjong_calc/paifu/tenhou6_export.dart';
import 'package:mahjong_calc/ui/paifu/review_view.dart' show PaifuReviewIndex;

class _Rec {
  final String name;
  final Paifu paifu;
  final Map<String, dynamic> request;
  final MortalResponse response;
  _Rec(this.name, this.paifu, this.request, this.response);
}

Map<String, dynamic> _json(String path) =>
    jsonDecode(File(path).readAsStringSync(encoding: utf8)) as Map<String, dynamic>;

List<_Rec> _load() {
  final files = Directory('test/fixtures/mortal').listSync().whereType<File>().map((f) => f.path).toList()..sort();
  return [
    for (final f in files)
      () {
        final j = _json(f);
        final name = f.replaceAll('\\', '/').split('/').last.replaceAll('.json', '');
        return _Rec(
          name,
          Paifu.fromJson(_json(j['paifu'] as String)),
          j['request'] as Map<String, dynamic>,
          MortalResponse.fromJson(j['response'] as Map<String, dynamic>)!,
        );
      }(),
  ];
}

void main() {
  final recs = _load();
  final assets = [
    for (final r in recs)
      if (!r.name.startsWith('k')) r,
  ];

  test('녹음: 21판(r20 빼고) + 깡 시험 판 2', () {
    expect(assets.length, 21);
    expect(recs.length, 23);
    final names = {for (final r in assets) r.name};
    for (final d in ['assets/paifu', 'assets/paifu_h3']) {
      for (final f in Directory(d).listSync().whereType<File>()) {
        final n = f.path.replaceAll('\\', '/').split('/').last.replaceAll('.json', '');
        if (n == 'r20_143236') continue; // 손패 없는 판 — 리뷰 대상 아님(설계서 9절 3)
        expect(names, contains(n));
      }
    }
  });

  test('r20(손패 없음)은 내보내기가 거절 — 서버에 보내지 않는다', () {
    final p = Paifu.fromJson(_json('assets/paifu/r20_143236.json'));
    expect(() => toTenhou6(p), throwsA(isA<Tenhou6ExportError>()));
  });

  group('녹음한 요청이 지금 내보내기와 같음(내보내기가 바뀌면 다시 녹음)', () {
    for (final r in recs) {
      test(r.name, () {
        final ex = toTenhou6(r.paifu);
        expect(jsonEncode({'tenhou6': ex.json, 'hero': ex.heroIndex}), jsonEncode(r.request));
      });
    }
  });

  group('짝짓기(합격: 못 짝지은 hero 결정 0 · 실제 수 일치 100%)', () {
    for (final r in recs) {
      test(r.name, () {
        expect(r.response.status, MortalStatus.ok);
        final ex = toTenhou6(r.paifu);
        final g = mortalGameOf(r.paifu, ex, r.response);
        final m = g.match!;
        expect(m.problems, isEmpty);
        expect(m.unmatched, 0);
        expect(m.actualMismatch, 0);
        expect(m.moves.length, r.response.decisions.length);
        expect(g.usable, isTrue);
        // 결정 순서대로 하나씩.
        expect([for (final x in m.moves) x.decision.n], [for (final d in r.response.decisions) d.n]);
        // 서버 등급 수 = 붙인 결정의 등급 수(서버 counts 와 같은 셈 — 짐작 손패도 넣고).
        for (final gr in MortalGrade.values) {
          expect(
            m.moves.where((x) => x.grade == gr).length,
            r.response.counts[mortalGradeKey(gr)] ?? 0,
            reason: gr.name,
          );
        }
        // hero 버림마다 Mortal 결정이 붙는다.
        final review = attachMortal(reviewPaifu(r.paifu), g);
        expect(review.turns.every((t) => t.mortal != null), isTrue);
        expect(review.mortalUsable, isTrue);
        // 차례 결정은 그 차례 버림 사건, 남의 버림 결정은 남의 버림(가깡) 사건에.
        for (final x in m.moves) {
          final e = x.eventIndex >= 0 ? r.paifu.events[x.eventIndex] : null;
          switch (x.kind) {
            case MortalMoveKind.turn:
              expect(e!.seat, r.paifu.hero);
              expect(e.type, PaifuEventType.discard);
            case MortalMoveKind.call:
              expect(e!.seat, isNot(r.paifu.hero));
              expect(e.type == PaifuEventType.discard || e.type == PaifuEventType.call, isTrue);
              expect(x.seat, e.seat);
            case MortalMoveKind.end:
              expect(r.paifu.result!.type, 'tsumo');
              expect(r.paifu.result!.winner, r.paifu.hero);
              expect(x.decision.actual, 'Hora');
          }
        }
      });
    }
    test('21판 합계: 결정 371 모두 짝지음 · 실제 수 다름 0', () {
      var decisions = 0, moves = 0, mismatch = 0, unmatched = 0;
      for (final r in assets) {
        final m = matchMortal(r.paifu, toTenhou6(r.paifu), r.response);
        decisions += r.response.decisions.length;
        moves += m.moves.length;
        mismatch += m.actualMismatch;
        unmatched += m.unmatched;
      }
      expect(decisions, 371);
      expect(moves, 371);
      expect(unmatched, 0);
      expect(mismatch, 0);
    });
  });

  group('판마다 특징', () {
    _Rec rec(String n) => recs.firstWhere((r) => r.name == n);
    MortalGame game(String n) {
      final r = rec(n);
      return mortalGameOf(r.paifu, toTenhou6(r.paifu), r.response);
    }

    test('h3_151410 후리텐 론: 남의 버림 결정 하나가 규칙 위반(실제 Hora) — 등급 셈에서 빠짐', () {
      final g = game('h3_151410');
      final rv = g.moves.where((m) => m.grade == MortalGrade.ruleViolation).toList();
      expect(rv.length, 1);
      expect(rv.single.kind, MortalMoveKind.call);
      expect(rv.single.decision.actual, 'Hora');
      expect(rv.single.counted, isFalse);
      expect(rv.single.shownGrade, isNull);
      expect(g.ruleViolationCount, 1);
      expect(g.callDiffs, contains(rv.single));
      // 화면: 그 버림 걸음에 Mortal 말풍선이 붙는다.
      final idx = PaifuReviewIndex.fromReview(attachMortal(reviewPaifu(rec('h3_151410').paifu), g));
      expect(idx.mortalByStep[rv.single.eventIndex + 1], same(rv.single));
      expect(mortalCallTitle(rv.single, who: '서 B', tile: '5만'), '서 B · 5만 버림 → 화료 · 규칙 위반(후리텐 론 등)');
    });

    test('k2 hero 깡: 안깡 · 가깡 결정은 영상패 뒤 버림 차례에, 대명깡 · 퐁은 남의 버림 결정, 린샨 화료는 end', () {
      final g = game('k2_hero_kans');
      final acts = [for (final m in g.moves) '${m.kind.name}:${m.decision.trigger}:${m.decision.actual}'];
      expect(acts, [
        'turn:tsumo:0:1m:Kan',
        'turn:tsumo:0:N:N',
        'call:dahai:1:P:Pon',
        'turn:pon:0:P:9s',
        'turn:tsumo:0:P:Kan',
        'turn:tsumo:0:9p:9p',
        'call:dahai:3:6s:Kan',
        'end:tsumo:0:9s:Hora',
      ]);
      // 안깡 결정과 영상패 뒤 버림 결정이 같은 차례(안깡 뒤 첫 버림)에 붙는다.
      final p = rec('k2_hero_kans').paifu;
      final review = attachMortal(reviewPaifu(p), g);
      final first = review.turns.first;
      expect([for (final m in first.mortal!.moves) m.decision.actual], ['Kan', 'N']);
      // 대표 등급은 더 나쁜 쪽(blunder).
      expect(first.mortal!.grade, MortalGrade.blunder);
      expect(first.shownGrade, ReviewGrade.blunder);
    });

    test('짐작 손패(guess) 차례의 결정은 guessed — 등급 셈에서 빠지고 화면 등급 없음', () {
      final r = rec('L16_135321');
      final g = game('L16_135321');
      final guessed = g.moves.where((m) => m.guessed).toList();
      expect(guessed, isNotEmpty);
      for (final m in guessed) {
        expect(m.counted, isFalse);
        expect(m.shownGrade, isNull);
      }
      final review = attachMortal(reviewPaifu(r.paifu), g);
      for (final t in review.turns.where((t) => t.status == ReviewStatus.guessed)) {
        expect(t.mortal!.guessed, isTrue);
        expect(t.shownGrade, isNull);
        expect(mortalTurnTitle(t), endsWith('짐작 손패'));
      }
    });

    test('리치 중 강제 수(합법수 1개)는 forced — 배지 없음 · "리치 중"', () {
      final r = rec('r11_130921');
      final review = attachMortal(reviewPaifu(r.paifu), game('r11_130921'));
      final forced = review.turns.where((t) => t.mortal!.grade == MortalGrade.forced && !t.mortal!.guessed).toList();
      expect(forced, isNotEmpty);
      for (final t in forced) {
        expect(t.shownGrade, isNull);
        expect(mortalTurnTitle(t), endsWith('리치 중'));
        expect(mortalTurnSentence(t), '리치 중이라 뽑은 패를 그대로 버립니다.');
      }
    });

    test('판 등급 셈 = 센 결정(짐작 · 강제 · 규칙 위반 뺌), 화면 셈은 Mortal 을 쓸 때만 바뀜', () {
      final r = rec('h3_153825');
      final g = game('h3_153825');
      final base = reviewPaifu(r.paifu);
      final with_ = attachMortal(base, g);
      var sum = 0;
      for (final gr in ReviewGrade.values) {
        final n = g.moves.where((m) => m.counted && reviewGradeOfMortal(m.grade) == gr).length;
        expect(with_.shownGradeCount(gr), n);
        expect(base.shownGradeCount(gr), base.gradeCount(gr));
        sum += n;
      }
      expect(sum, g.countedTotal);
      expect(g.countedTotal + g.forcedCount + g.guessedCount + g.ruleViolationCount, g.moves.length);
    });
  });

  group('Mortal 을 못 쓰면 지금과 같음', () {
    final r = recs.firstWhere((r) => r.name == 'r19_142013');
    final base = reviewPaifu(r.paifu);

    void unchanged(PaifuReview got) {
      expect(got.turns.length, base.turns.length);
      for (var i = 0; i < base.turns.length; i++) {
        expect(got.turns[i].mortal, isNull);
        expect(got.turns[i].shownGrade, base.turns[i].status == ReviewStatus.graded ? base.turns[i].grade : null);
      }
      final a = PaifuReviewIndex.fromReview(base), b = PaifuReviewIndex.fromReview(got);
      expect(b.flaggedSteps, a.flaggedSteps);
      expect(b.mortalByStep, isEmpty);
      for (final g in ReviewGrade.values) {
        expect(got.shownGradeCount(g), base.gradeCount(g));
      }
      expect([for (final t in got.shownLessons()) t.turn], [for (final t in base.lessons()) t.turn]);
    }

    test('attachMortal(null)', () => unchanged(attachMortal(base, null)));

    for (final (status, reason) in [('dora_unknown', '도라 표시패 기록 없음'), ('unsupported', '창깡으로 끝난 판은 지원 안 함')]) {
      test(status, () {
        final resp = MortalResponse.fromJson({
          'status': status,
          'reason': reason,
          'model': 'mortal-s42',
          'decisions': <Object>[],
          'counts': <String, int>{},
        })!;
        final g = mortalGameOf(r.paifu, toTenhou6(r.paifu), resp);
        expect(g.usable, isFalse);
        expect(g.match, isNull);
        final got = attachMortal(base, g);
        expect(got.mortal, same(g));
        expect(got.mortalUsable, isFalse);
        unchanged(got);
        expect(mortalFallbackText(g), status == 'dora_unknown' ? contains('도라 표시패') : contains(reason));
      });
    }

    test('짝짓기가 깨지면(결정 하나를 엉뚱한 패로) 등급을 쓰지 않음', () {
      final raw = jsonDecode(jsonEncode(r.response.raw)) as Map<String, dynamic>;
      final d0 = (raw['decisions'] as List).first as Map<String, dynamic>;
      d0['trigger'] = 'tsumo:${r.request['hero']}:9z';
      final g = mortalGameOf(r.paifu, toTenhou6(r.paifu), MortalResponse.fromJson(raw)!);
      expect(g.match!.unmatched, greaterThan(0));
      expect(g.usable, isFalse);
      unchanged(attachMortal(base, g));
    });
  });

  group('응답 읽기', () {
    test('모양이 틀리면 null', () {
      expect(MortalResponse.fromJson({'status': 'what'}), isNull);
      expect(MortalResponse.fromJson({'status': 'ok', 'decisions': <Object>[]}), isNull); // ok 인데 결정 없음
      expect(
        MortalResponse.fromJson({
          'status': 'ok',
          'decisions': [
            {'n': 1, 'trigger': 'tsumo:0:1m', 'actual': '1m', 'best': '1m', 'top': 'x', 'grade': 'best'},
          ],
        }),
        isNull,
      );
      expect(
        MortalResponse.fromJson({
          'status': 'ok',
          'decisions': [
            {'n': 1, 'trigger': 'tsumo:0:1m', 'actual': '1m', 'best': '1m', 'top': <Object>[], 'grade': 'great'},
          ],
        }),
        isNull,
      );
    });

    test('규칙 상수 · 등급 수 · 모델', () {
      final r = recs.first.response;
      expect(r.model, 'mortal-s42');
      expect(r.onnxSha256, isNotNull);
      expect(r.gradeRule['tau'], 0.1);
      expect(r.gradeRule['good_p'], 0.1);
      expect(r.gradeRule['mistake_delta'], 0.5);
      expect(r.gradeRule['blunder_delta'], 1.5);
      expect(mortalRuleText(r.gradeRule), contains('10% 이상'));
      expect(mortalRuleText(r.gradeRule), contains('0.5 미만'));
      expect(mortalRuleText(r.gradeRule), contains('1.5 미만'));
    });

    test('패 이름', () {
      expect(mjaiTileOfTenhou(51), '5mr');
      expect(mjaiTileOfTenhou(45), 'P');
      expect(mjaiTileOfTenhou(39), '9s');
      expect(mjaiTile(PaifuTile.parse('0p')), '5pr');
      expect(mjaiTile(PaifuTile.parse('7z')), 'C');
      expect(paifuTileOfMjai('5sr'), PaifuTile.parse('0s'));
      expect(paifuTileOfMjai('E'), PaifuTile.parse('1z'));
      expect(paifuTileOfMjai('Pass'), isNull);
      expect(mortalActionText('5mr'), '적5만');
      expect(mortalActionText('Chi(mid)'), '치');
      expect(mortalActionText('Pass'), '넘김');
      expect(mortalMoveText('3p'), '3통 버림');
    });
  });

  group('버린 패 이름으로는 같아 보이는 차례 — 리치 여부 · 적5 여부만 갈림(세션 검토 12-01)', () {
    // 21판 녹음에서 대표 결정이 이런 차례: 나는 리치 · Mortal 은 다마 4(같은 패 3 · 다른 패 1), 나는 다마 · Mortal 은 리치 4,
    // 적5 / 보통 5 만 다름 0(그래서 적5 는 손으로 만든 결정으로 본다).
    late Map<String, List<TurnReview>> byGame;
    setUpAll(() {
      byGame = {
        for (final r in assets)
          r.name: attachMortal(
            reviewPaifu(r.paifu, withEngine: true),
            mortalGameOf(r.paifu, toTenhou6(r.paifu), r.response),
          ).turns,
      };
    });
    TurnReview turn(String game, int n) => byGame[game]!.firstWhere((t) => t.turn == n);

    test('21판 셈', () {
      final kinds = [
        for (final ts in byGame.values)
          for (final t in ts) mortalTurnDiff(t),
      ];
      expect(kinds.where((k) => k == MortalTurnDiff.skipRiichi).length, 4);
      expect(kinds.where((k) => k == MortalTurnDiff.addRiichi).length, 4);
      expect(kinds.where((k) => k == MortalTurnDiff.redFive).length, 0);
      final sameTile = [
        for (final ts in byGame.values)
          for (final t in ts)
            if (mortalTurnDiff(t) == MortalTurnDiff.skipRiichi &&
                tileOfMjai(t.mortal!.headline.decision.best) == t.discard.tile)
              t,
      ];
      expect(sameTile.length, 3);
    });

    test('r13 9순: 5통 리치 ↔ Mortal 은 5통 다마', () {
      final t = turn('r13_132644', 9);
      expect(mortalTurnDiff(t), MortalTurnDiff.skipRiichi);
      expect(mortalTurnLines(t), ['내 수 리치(5통 버림) · 1% 미만', 'Mortal 5통 버림(리치 안 함) · 100%']);
      expect(mortalTurnSentence(t),
          'Mortal 은 리치하지 않고 5통을 버렸습니다(다마). 차이가 아주 큽니다.');
      expect(mortalLessonText(t), 'Mortal 리치 안 함');
      expect(mortalStripNote(t), ' 리치');
    });

    test('h3_143158 4순: 3통 리치 ↔ Mortal 은 리치하지 않고 7삭', () {
      final t = turn('h3_143158', 4);
      expect(mortalTurnSentence(t), startsWith('Mortal 은 리치하지 않고 7삭을 버렸습니다. 차이가 큽니다.'));
      expect(mortalLessonText(t), 'Mortal 리치 안 함 · 7삭');
    });

    test('h3_145625 6순: 4통 다마 ↔ Mortal 은 리치(리치 행동의 고를 확률)', () {
      final t = turn('h3_145625', 6);
      expect(mortalTurnDiff(t), MortalTurnDiff.addRiichi);
      expect(mortalTurnLines(t), ['내 수 4통 버림 · 1% 미만', 'Mortal 리치 · 100%']);
      expect(mortalTurnSentence(t), startsWith('Mortal 은 여기서 리치했습니다(내 수는 리치 없이 4통 버림). 차이가 아주 큽니다.'));
      expect(mortalTurnSentence(t), isNot(contains('버린 패가 같아')));
      expect(mortalLessonText(t), 'Mortal 리치');
      expect(mortalStripNote(t), ' 다마');
    });

    test('적5 / 보통 5 만 다름(손으로 만든 결정)', () {
      final base = turn('r13_132644', 9); // 버린 패 보통 5통
      MortalTurn one(String actual, String best) => MortalTurn([
        MortalMove(
          decision: MortalDecision(
            n: 1,
            trigger: 'tsumo:0:1m',
            actual: actual,
            best: best,
            top: const [],
            delta: 0.8,
            pActual: 0.01,
            grade: MortalGrade.mistake,
          ),
          kind: MortalMoveKind.turn,
          eventIndex: base.eventIndex,
          seat: 0,
          guessed: false,
          expected: actual,
        ),
      ]);
      final t = base.withMortal(one('5p', '5pr'));
      expect(mortalTurnDiff(t), MortalTurnDiff.redFive);
      expect(mortalTurnLines(t)[0], startsWith('내 수 보통 5통 버림'));
      expect(mortalTurnLines(t)[1], startsWith('Mortal 적5통 버림'));
      expect(mortalTurnSentence(t), 'Mortal 은 보통 5통 대신 적5통을 버렸습니다(같은 5, 적5 여부만 다름). 차이가 큽니다.');
      expect(mortalLessonText(t), 'Mortal 적5통');
      expect(mortalStripNote(t), ' (보통)');
      // 패 종류가 다르면 갈림 표시 없음 · Mortal 이 없으면 수 띠 꼬리 없음(지금 화면 그대로).
      expect(mortalTurnDiff(base.withMortal(one('5p', '3m'))), MortalTurnDiff.other);
      expect(mortalStripNote(base.withMortal(one('5p', '3m'))), '');
      expect(mortalStripNote(base.withMortal(null)), '');
    });
  });

  group('글', () {
    MortalMove mv(String actual, String best, MortalGrade g, {bool guessed = false}) => MortalMove(
      decision: MortalDecision(
        n: 1,
        trigger: 'dahai:1:5p',
        actual: actual,
        best: best,
        top: const [],
        delta: 1,
        pActual: 0.01,
        grade: g,
      ),
      kind: MortalMoveKind.call,
      eventIndex: 0,
      seat: 1,
      guessed: guessed,
      expected: actual,
    );

    test('남의 버림 결정 문장', () {
      expect(mortalCallSentence(mv('Pass', 'Pon', MortalGrade.mistake)), '울어야 했는데 넘겼습니다 — Mortal 은 퐁을 골랐습니다.');
      expect(mortalCallSentence(mv('Chi(low)', 'Pass', MortalGrade.blunder)), '넘겨야 했는데 울었습니다 — Mortal 은 넘김을 골랐습니다.');
      expect(mortalCallSentence(mv('Pass', 'Hora', MortalGrade.blunder)), '론할 수 있었습니다 — Mortal 은 화료를 골랐습니다.');
      // 고를 확률 꼬리(12절): 손으로 만든 결정은 top 이 비어 내 수만 p_actual(0.01).
      expect(mortalCallLines(mv('Pass', 'Pon', MortalGrade.mistake)), ['내 수 넘김 · 1%', 'Mortal 퐁']);
      expect(mortalCallTitle(mv('Pass', 'Pon', MortalGrade.mistake), who: '남 A', tile: '5통'), '남 A · 5통 버림 → 넘김 · 실수');
    });

    test('차례 글: 등급 · 최선 · 숫자(고를 확률) 모두 Mortal', () {
      final r = recs.firstWhere((r) => r.name == 'h3_144748');
      final review = attachMortal(reviewPaifu(r.paifu), mortalGameOf(r.paifu, toTenhou6(r.paifu), r.response));
      // 서버 결정 10: 실제 7통 · 최선 3만 · blunder.
      final t = review.turns.firstWhere((t) => t.mortal!.headline.decision.n == 10);
      expect(t.shownGrade, ReviewGrade.blunder);
      expect(mortalTurnTitle(t), '7통 버림 · 큰 실수');
      final lines = mortalTurnLines(t);
      expect(lines.length, 2);
      expect(lines[0], startsWith('내 수 7통 버림'));
      expect(lines[1], startsWith('Mortal 3만 버림'));
      expect(mortalTurnSentence(t), startsWith('Mortal 은 3만을 골랐습니다. 차이가 아주 큽니다.'));
      // 리치 선언 차례: 결정 15(리치, best) + 16(리치 뒤 7통, best).
      final rt = review.turns.firstWhere((t) => t.riichiDeclared);
      expect([for (final m in rt.mortal!.moves) m.decision.actual], ['Riichi', '7p']);
      expect(mortalTurnTitle(rt), '7통 버림 · 리치 · 최선입니다');
      expect(mortalTurnLines(rt).single, startsWith('내 수 리치(7통 버림)'));
    });
  });
}
