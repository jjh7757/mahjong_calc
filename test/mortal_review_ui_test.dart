// 패보 복기 화면의 Mortal 등급(설계서 docs/mortal_review_design_1201.md 11절 4 · 12절): 등급 배지 · 최선 · 숫자(고를 확률)는
// Mortal(출처 표시), 규칙 위반 · 남의 버림 결정 · 불러오는 중 · 실패(다시 불러오기). Mortal 이 없을 때(키 없음 · 서버에
// 기능 없음)는 지금 화면과 같다 — 그 밖의 화면 시험(paifu_review_ui_test 등)은 Mortal 없이 그대로 돈다.
// 서버 응답은 녹음 파일(test/fixtures/mortal), PaifuScreen.mortalReview 에 가짜를 넣는다.
import 'dart:async';
import 'dart:convert';
import 'dart:io';

import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:mahjong_calc/paifu/mortal_match_rate.dart';
import 'package:mahjong_calc/paifu/mortal_sentence.dart' show mortalActionText, mortalChoiceTexts;
import 'package:mahjong_calc/paifu/paifu.dart';
import 'package:mahjong_calc/paifu/paifu_review.dart';
import 'package:mahjong_calc/paifu/tenhou6_export.dart';
import 'package:mahjong_calc/services/mortal_review_client.dart';
import 'package:mahjong_calc/ui/paifu/paifu_screen.dart';
import 'package:mahjong_calc/ui/paifu/review_view.dart';
import 'package:shared_preferences/shared_preferences.dart';

Map<String, dynamic> _json(String path) =>
    jsonDecode(File(path).readAsStringSync(encoding: utf8)) as Map<String, dynamic>;

(Paifu, MortalGame) _rec(String name) {
  final j = _json('test/fixtures/mortal/$name.json');
  final p = Paifu.fromJson(_json(j['paifu'] as String));
  return (p, mortalGameOf(p, toTenhou6(p), MortalResponse.fromJson(j['response'] as Map<String, dynamic>)!));
}

const _go = ValueKey('paifu-review-go');
const _source = ValueKey('paifu-bubble-source');
final _bars = find.byWidgetPredicate(
    (w) => w.key is ValueKey<String> && (w.key! as ValueKey<String>).value.startsWith('paifu-bar-') &&
        (w.key! as ValueKey<String>).value != 'paifu-bar-info');

void main() {
  setUp(() => SharedPreferences.setMockInitialValues({}));

  Future<PaifuReview> never(Paifu p) => Completer<PaifuReview>().future;

  Future<void> pump(WidgetTester tester, Paifu p, {MortalReviewer? mortal}) async {
    tester.view.physicalSize = const Size(1280, 800);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.reset);
    await tester.pumpWidget(
      MaterialApp(
        home: PaifuScreen(paifu: p, engineReview: never, mortalReview: mortal),
      ),
    );
    await tester.pump();
  }

  Future<void> tap(WidgetTester tester, Key key) async {
    await tester.ensureVisible(find.byKey(key));
    await tester.tap(find.byKey(key));
    await tester.pumpAndSettle();
  }

  int step(WidgetTester tester) => tester.widget<ReviewBubble>(find.byType(ReviewBubble)).step;
  String title(WidgetTester tester) => tester.widget<Text>(find.byKey(const ValueKey('paifu-bubble-title'))).data!;
  String? source(WidgetTester tester) {
    final f = find.descendant(of: find.byKey(_source), matching: find.byType(Text));
    return f.evaluate().isEmpty ? null : tester.widget<Text>(f).data;
  }

  Future<void> goTo(WidgetTester tester, int target) async {
    while (step(tester) != target) {
      await tester.sendKeyEvent(step(tester) < target ? LogicalKeyboardKey.arrowRight : LogicalKeyboardKey.arrowLeft);
      await tester.pump();
    }
    await tester.pumpAndSettle();
  }

  String count(WidgetTester tester, ReviewGrade g) =>
      tester.widget<Text>(find.byKey(ValueKey('paifu-summary-count-${g.name}'))).data!;

  group('Mortal 등급 — h3_151410(후리텐 론 규칙 위반 · 남의 버림 판단)', () {
    late Paifu p;
    late MortalGame g;
    setUpAll(() => (p, g) = _rec('h3_151410'));

    testWidgets('요약: 등급 표는 Mortal 셈, 출처 · 규칙 줄, 평가 안 함에 규칙 위반, 울기 · 론 판단 목록', (tester) async {
      await pump(tester, p, mortal: (_) async => g);
      await tester.pumpAndSettle();
      expect(find.byKey(const ValueKey('paifu-summary-mortal-ready')), findsOneWidget);
      expect(find.text('등급: Mortal-S42(딥러닝 마작 AI) · 숫자: Mortal 이 그 수를 고를 확률'), findsOneWidget);
      expect(find.byKey(const ValueKey('paifu-summary-threshold')), findsNothing); // 엔진 임시 기준 줄 대신 Mortal 규칙
      // 12절: 패효율(엔진 유효패 지표) 칸은 Mortal 을 쓰는 판에서 숨김.
      expect(find.byKey(const ValueKey('paifu-summary-pct')), findsNothing);
      expect(find.byKey(const ValueKey('paifu-summary-evaluated')), findsNothing);
      expect(find.byKey(const ValueKey('paifu-summary-pct-note')), findsNothing);
      expect(find.text('패효율'), findsNothing);
      // 13절 1: 맨 위 별점 · 일치율 · 의문수(hero 자기 차례 결정만).
      final rate = mortalMatchRate(g);
      expect(rate.stars, isNotNull);
      expect(find.byKey(ValueKey('paifu-summary-stars-${rate.stars}')), findsOneWidget);
      final starsBox = find.byKey(const ValueKey('paifu-summary-stars'));
      expect(find.descendant(of: starsBox, matching: find.byIcon(Icons.star)), findsNWidgets(rate.stars!));
      expect(find.descendant(of: starsBox, matching: find.byIcon(Icons.star_border)), findsNWidgets(5 - rate.stars!));
      expect(tester.widget<Text>(find.byKey(const ValueKey('paifu-summary-match'))).data,
          'Mortal 일치율 ${rate.pct}%(${rate.matched} / ${rate.total})');
      expect(tester.widget<Text>(find.byKey(const ValueKey('paifu-summary-doubt'))).data,
          '의문수 ${rate.doubtful}(${rate.doubtfulPct}%)');
      expect(find.byKey(const ValueKey('paifu-summary-stars-basis')), findsOneWidget);
      // 별점 칸이 등급 표보다 위.
      expect(tester.getTopLeft(find.byKey(const ValueKey('paifu-summary-stars'))).dy,
          lessThan(tester.getTopLeft(find.byKey(const ValueKey('paifu-summary-grade-best'))).dy));
      expect(tester.widget<Text>(find.byKey(const ValueKey('paifu-summary-mortal-rule'))).data, contains('서버 기준'));
      for (final gr in ReviewGrade.values) {
        expect(count(tester, gr), '${g.gradeCount(gr)}', reason: gr.name);
      }
      expect(
        tester.widget<Text>(find.byKey(const ValueKey('paifu-summary-skip'))).data,
        '리치 중 ${g.forcedCount} · 짐작 손패 ${g.guessedCount} · 규칙 위반(후리텐 론 등) 1',
      );
      // 울기 · 론 판단: 최선과 실제가 다른 남의 버림 결정(규칙 위반 포함).
      expect(g.callDiffs.length, 2);
      expect(find.byKey(const ValueKey('paifu-summary-call-0')), findsOneWidget);
      expect(find.byKey(const ValueKey('paifu-summary-call-1')), findsOneWidget);
      expect(tester.takeException(), isNull);
    });

    testWidgets('복기: 내 버림 말풍선은 Mortal 등급 · 출처 "Mortal", 규칙 위반 버림 걸음은 Mortal 말풍선', (tester) async {
      await pump(tester, p, mortal: (_) async => g);
      await tester.pumpAndSettle();
      await tap(tester, const ValueKey('paifu-summary-start'));
      final review = attachMortal(reviewPaifu(p), g);
      final idx = PaifuReviewIndex.fromReview(review);
      // 첫 Mortal 등급이 있는 내 버림.
      final t = review.turns.firstWhere((t) => t.shownGrade != null);
      await goTo(tester, t.eventIndex + 1);
      expect(source(tester), 'Mortal');
      expect(title(tester), contains(t.shownGrade == ReviewGrade.best ? '최선입니다' : ''));
      expect(find.byKey(const ValueKey('paifu-bubble-line-0')), findsOneWidget);
      // 규칙 위반 결정이 붙은 남의 버림 걸음.
      final rv = g.moves.firstWhere((m) => m.grade == MortalGrade.ruleViolation);
      expect(idx.mortalByStep.containsKey(rv.eventIndex + 1), isTrue);
      await goTo(tester, rv.eventIndex + 1);
      expect(title(tester), endsWith('→ 화료 · 규칙 위반(후리텐 론 등)'));
      expect(find.text('규칙 위반(후리텐 론 등) — 이 결정은 등급에서 뺍니다.'), findsOneWidget);
      expect(tester.takeException(), isNull);
    });

    testWidgets('최선 보기 · 참고값: Mortal 차례에서는 꺼짐(막대 · 참고값 칸 없음, 누르면 까닭 한 줄)', (tester) async {
      await pump(tester, p, mortal: (_) async => g);
      await tester.pumpAndSettle();
      await tap(tester, const ValueKey('paifu-summary-start'));
      final t = attachMortal(reviewPaifu(p), g).turns.firstWhere((t) => t.shownGrade != null);
      expect(t.options, isNotEmpty); // 엔진 후보가 있는 차례(Mortal 이 없으면 최선 보기가 켜짐)
      await goTo(tester, t.eventIndex + 1);
      await tap(tester, const ValueKey('paifu-best-view'));
      expect(find.text('Mortal 등급 차례에는 최선 보기가 없습니다'), findsOneWidget);
      expect(_bars, findsNothing);
      expect(tester.widget<FilterChip>(find.byKey(const ValueKey('paifu-best-view'))).selected, isFalse);
      // 알림 줄이 단추 줄을 덮지 않게 사라질 때까지.
      await tester.pump(const Duration(seconds: 5));
      await tester.pumpAndSettle();
      await tap(tester, const ValueKey('paifu-fold-engine-btn'));
      expect(find.text('Mortal 등급 차례에는 참고값이 없습니다'), findsOneWidget);
      expect(find.byKey(const ValueKey('paifu-review-engine')), findsNothing);
      expect(tester.widget<FilterChip>(find.byKey(const ValueKey('paifu-fold-engine-btn'))).selected, isFalse);
      expect(tester.takeException(), isNull);
    });

    // 13절 2: 가로 화면의 Mortal 차례는 후보 패널을 기본으로 펼친다("후보" 를 누르지 않아도).
    String textOf(WidgetTester tester, Key k) {
      final f = find.descendant(of: find.byKey(k), matching: find.byType(Text));
      return [for (final e in f.evaluate()) (e.widget as Text).data ?? (e.widget as Text).textSpan!.toPlainText()].join(' | ');
    }

    testWidgets('후보 패널 기본 펼침: 머리 "AI 선택 참고 순위 / 합법 수", 1 ~ 5위, 내 수 강조, 내 선택 · AI 선택', (tester) async {
      await pump(tester, p, mortal: (_) async => g);
      await tester.pumpAndSettle();
      await tap(tester, const ValueKey('paifu-summary-start'));
      final review = attachMortal(reviewPaifu(p), g);
      // 최선이 아닌 첫 차례(내 수가 top 5 안).
      final t = review.turns.firstWhere((t) =>
          t.shownGrade != null &&
          t.shownGrade != ReviewGrade.best &&
          t.mortal!.headline.decision.top.any((o) => o.action == t.mortal!.headline.decision.actual));
      final d = t.mortal!.headline.decision;
      await goTo(tester, t.eventIndex + 1);
      expect(find.byKey(const ValueKey('paifu-fold-mortal')), findsOneWidget); // 누르지 않아도
      expect(tester.widget<FilterChip>(find.byKey(const ValueKey('paifu-fold-candidates-btn'))).selected, isTrue);
      expect(tester.widget<Text>(find.byKey(const ValueKey('paifu-mortal-head'))).data, 'AI 선택 참고 ${d.rank} / ${d.nLegal}');
      // 1 ~ 5위 한 줄씩 — 내 수 줄만 강조 키 · "내 수".
      expect(find.byKey(const ValueKey('paifu-mortal-mine')), findsOneWidget);
      expect(textOf(tester, const ValueKey('paifu-mortal-mine')), contains('${d.rank} | ${mortalActionText(d.actual)} · 내 수'));
      expect(
        find.byWidgetPredicate(
            (w) => w.key is ValueKey<String> && (w.key! as ValueKey<String>).value.startsWith('paifu-mortal-row-')),
        findsNWidgets(d.top.length - 1),
      );
      final (mine, ai) = mortalChoiceTexts(t);
      expect(textOf(tester, const ValueKey('paifu-mortal-my-choice')), '내 선택 | $mine');
      expect(textOf(tester, const ValueKey('paifu-mortal-ai-choice')), 'AI 선택 | $ai');
      // 12절: 엔진 후보(샹텐 · 유효패)는 없음, 말풍선은 그대로(두 줄은 확률로 끝남).
      expect(find.byKey(const ValueKey('paifu-fold-candidates')), findsNothing);
      final line0 = tester.widget<Text>(find.byKey(const ValueKey('paifu-bubble-line-0'))).data!;
      expect(line0, matches(RegExp(r' · (\d+%|1% 미만)$')));
      // "후보" 로 닫으면 접히고(다른 차례로 가도 닫힌 채), 다시 누르면 돌아온다.
      await tap(tester, const ValueKey('paifu-fold-candidates-btn'));
      expect(find.byKey(const ValueKey('paifu-fold-mortal')), findsNothing);
      await tap(tester, _go);
      expect(find.byKey(const ValueKey('paifu-fold-mortal')), findsNothing);
      await goTo(tester, t.eventIndex + 1);
      await tap(tester, const ValueKey('paifu-fold-candidates-btn'));
      expect(find.byKey(const ValueKey('paifu-fold-mortal')), findsOneWidget);
      expect(tester.takeException(), isNull);
    });

    testWidgets('내 수가 top 5 밖(3순 8통 6위): 맨 끝에 "6 8통 · 내 수"', (tester) async {
      await pump(tester, p, mortal: (_) async => g);
      await tester.pumpAndSettle();
      await tap(tester, const ValueKey('paifu-summary-start'));
      final t = attachMortal(reviewPaifu(p), g).turns.firstWhere((t) => t.turn == 3);
      final d = t.mortal!.headline.decision;
      expect(d.rank, 6);
      expect(d.top.any((o) => o.action == d.actual), isFalse);
      await goTo(tester, t.eventIndex + 1);
      expect(tester.widget<Text>(find.byKey(const ValueKey('paifu-mortal-head'))).data, 'AI 선택 참고 6 / ${d.nLegal}');
      expect(textOf(tester, const ValueKey('paifu-mortal-mine')), '6 | 8통 · 내 수 | 1% 미만');
      expect(
        find.byWidgetPredicate(
            (w) => w.key is ValueKey<String> && (w.key! as ValueKey<String>).value.startsWith('paifu-mortal-row-')),
        findsNWidgets(5),
      );
      // 내 수 줄이 목록 맨 끝(5위 줄보다 아래).
      expect(tester.getTopLeft(find.byKey(const ValueKey('paifu-mortal-mine'))).dy,
          greaterThan(tester.getTopLeft(find.byKey(const ValueKey('paifu-mortal-row-4'))).dy));
      expect(textOf(tester, const ValueKey('paifu-mortal-ai-choice')), 'AI 선택 | 2삭 버림');
    });

    // 태블릿 가로(SM-X236N 1920×1200, 키오스크 글자 1.25배) · 작은 가로(1024×600) · 폰 가로(800×360)에서 넘치지 않음.
    for (final (w, h, scale) in [(1920.0, 1200.0, 1.25), (1024.0, 600.0, 1.25), (800.0, 360.0, 1.0)]) {
      testWidgets('후보 패널이 가로 ${w.toInt()}×${h.toInt()} · 글자 $scale배에서 넘치지 않음', (tester) async {
        tester.view.physicalSize = Size(w, h);
        tester.view.devicePixelRatio = 1;
        addTearDown(tester.view.reset);
        tester.platformDispatcher.textScaleFactorTestValue = scale;
        addTearDown(tester.platformDispatcher.clearTextScaleFactorTestValue);
        await tester.pumpWidget(
            MaterialApp(home: PaifuScreen(paifu: p, engineReview: never, mortalReview: (_) async => g)));
        await tester.pumpAndSettle();
        await tap(tester, const ValueKey('paifu-summary-start'));
        final review = attachMortal(reviewPaifu(p), g);
        // 결정이 둘인 차례(리치 선언 → 리치 버림)가 있으면 그 차례 — 패널이 가장 길다. 없으면 3순(top 5 밖, 여섯 줄).
        final t = review.turns.firstWhere((t) => t.mortal!.moves.length > 1, orElse: () => review.turns.firstWhere((t) => t.turn == 3));
        await goTo(tester, t.eventIndex + 1);
        expect(find.byKey(const ValueKey('paifu-fold-mortal')), findsOneWidget);
        expect(tester.takeException(), isNull);
        final t3 = review.turns.firstWhere((t) => t.turn == 3);
        await goTo(tester, t3.eventIndex + 1);
        expect(find.byKey(const ValueKey('paifu-mortal-mine')), findsOneWidget);
        expect(tester.takeException(), isNull);
      });
    }

    testWidgets('세로 화면은 지금처럼 접힘 기본(누르면 아래 시트로 같은 패널)', (tester) async {
      tester.view.physicalSize = const Size(800, 1280);
      tester.view.devicePixelRatio = 1;
      addTearDown(tester.view.reset);
      await tester.pumpWidget(MaterialApp(home: PaifuScreen(paifu: p, engineReview: never, mortalReview: (_) async => g)));
      await tester.pumpAndSettle();
      await tap(tester, const ValueKey('paifu-summary-start'));
      final t = attachMortal(reviewPaifu(p), g).turns.firstWhere((t) => t.shownGrade != null);
      await goTo(tester, t.eventIndex + 1);
      expect(find.byKey(const ValueKey('paifu-fold-mortal')), findsNothing);
      await tap(tester, const ValueKey('paifu-fold-candidates-btn'));
      expect(find.byKey(const ValueKey('paifu-fold-mortal')), findsOneWidget);
      expect(tester.takeException(), isNull);
    });

    testWidgets('엔진 등급 판(Mortal 없음)의 후보 펼침은 엔진 후보 그대로', (tester) async {
      await pump(tester, p);
      await tester.pumpAndSettle();
      await tap(tester, const ValueKey('paifu-summary-start'));
      final t = reviewPaifu(p).turns.firstWhere((t) => t.status == ReviewStatus.graded);
      await goTo(tester, t.eventIndex + 1);
      await tap(tester, const ValueKey('paifu-fold-candidates-btn'));
      expect(find.byKey(const ValueKey('paifu-fold-candidates')), findsOneWidget);
      expect(find.byKey(const ValueKey('paifu-fold-mortal')), findsNothing);
    });
  });

  testWidgets('r13 9순(5통 리치 ↔ Mortal 다마): 문장 · 수 띠가 리치 여부를 말함', (tester) async {
    final (p, g) = _rec('r13_132644');
    await pump(tester, p, mortal: (_) async => g);
    await tester.pumpAndSettle();
    await tap(tester, const ValueKey('paifu-summary-start'));
    final t = attachMortal(reviewPaifu(p), g).turns.firstWhere((t) => t.turn == 9);
    await goTo(tester, t.eventIndex + 1);
    expect(title(tester), '5통 버림 · 리치 · 큰 실수');
    final sentence = tester.widget<Text>(find.byKey(const ValueKey('paifu-bubble-sentence'))).data!;
    expect(sentence, startsWith('Mortal 은 리치하지 않고 5통을 버렸습니다(다마).'));
    expect(find.text('9·5통 리치'), findsOneWidget);
  });

  group('불러오는 중 · 실패 · 다시 불러오기', () {
    late Paifu p;
    late MortalGame g;
    setUpAll(() => (p, g) = _rec('r19_142013'));

    testWidgets('불러오는 중: 요약 한 줄, 말풍선 출처 "Mortal…", 등급은 엔진 그대로', (tester) async {
      final wait = Completer<MortalGame>();
      await pump(tester, p, mortal: (_) => wait.future);
      expect(find.byKey(const ValueKey('paifu-summary-mortal-loading')), findsOneWidget);
      expect(count(tester, ReviewGrade.best), '5'); // 엔진 등급(paifu_review_ui_test 와 같음)
      expect(find.byKey(const ValueKey('paifu-summary-pct')), findsOneWidget); // 불러오는 중은 패효율 그대로
      expect(find.byKey(const ValueKey('paifu-summary-stars')), findsNothing); // 별점은 Mortal 을 쓰는 판만
      await tap(tester, const ValueKey('paifu-summary-start'));
      await goTo(tester, 29);
      expect(title(tester), '4만 버림 · 실수');
      expect(source(tester), 'Mortal…');
      wait.complete(g);
      await tester.pumpAndSettle();
      expect(source(tester), 'Mortal');
    });

    testWidgets('실패(네트워크): 엔진 등급 + 출처 "엔진", 요약에 까닭과 다시 불러오기 → 다시 부르면 Mortal', (tester) async {
      var calls = 0;
      await pump(
        tester,
        p,
        mortal: (_) async {
          calls++;
          if (calls == 1) throw const MortalReviewException(MortalReviewError.network, '서버에 연결할 수 없습니다.');
          return g;
        },
      );
      await tester.pumpAndSettle();
      expect(find.byKey(const ValueKey('paifu-summary-mortal-fallback')), findsOneWidget);
      expect(find.text('등급: 계산 엔진 — 서버에 연결할 수 없습니다.'), findsOneWidget);
      expect(count(tester, ReviewGrade.best), '5');
      expect(find.byKey(const ValueKey('paifu-summary-pct')), findsOneWidget); // 대신 길은 패효율 그대로
      expect(find.byKey(const ValueKey('paifu-summary-stars')), findsNothing); // 별점은 Mortal 을 쓰는 판만
      await tap(tester, const ValueKey('paifu-summary-mortal-retry'));
      expect(calls, 2);
      expect(find.byKey(const ValueKey('paifu-summary-mortal-ready')), findsOneWidget);
      expect(count(tester, ReviewGrade.best), '${g.gradeCount(ReviewGrade.best)}');
    });

    testWidgets('dora_unknown: 엔진 등급 + 까닭(다시 불러오기 없음), 말풍선 출처 "엔진"', (tester) async {
      final resp = MortalResponse.fromJson({'status': 'dora_unknown', 'reason': '도라 표시패 기록 없음', 'decisions': []})!;
      await pump(tester, p, mortal: (pp) async => mortalGameOf(pp, toTenhou6(pp), resp));
      await tester.pumpAndSettle();
      expect(find.byKey(const ValueKey('paifu-summary-mortal-fallback')), findsOneWidget);
      expect(find.textContaining('도라 표시패 기록이 없어'), findsOneWidget);
      expect(find.byKey(const ValueKey('paifu-summary-mortal-retry')), findsNothing);
      await tap(tester, const ValueKey('paifu-summary-start'));
      await goTo(tester, 29);
      expect(title(tester), '4만 버림 · 실수');
      expect(source(tester), '엔진');
    });

    testWidgets('서버에 기능 없음(404): 조용히 지금 화면 그대로(출처 표시 없음)', (tester) async {
      await pump(
        tester,
        p,
        mortal: (_) async => throw const MortalReviewException(MortalReviewError.notFound, '없음', statusCode: 404),
      );
      await tester.pumpAndSettle();
      expect(find.byKey(const ValueKey('paifu-summary-mortal-off')), findsNothing);
      expect(find.byKey(const ValueKey('paifu-summary-mortal-fallback')), findsNothing);
      expect(find.byKey(const ValueKey('paifu-summary-threshold')), findsOneWidget);
      await tap(tester, const ValueKey('paifu-summary-start'));
      await goTo(tester, 29);
      expect(find.byKey(_source), findsNothing);
    });
  });

  testWidgets('Mortal 없음(키 없는 빌드 = 기본): 출처 표시 · Mortal 칸 없음', (tester) async {
    final (p, _) = _rec('r19_142013');
    await pump(tester, p);
    await tester.pumpAndSettle();
    for (final s in MortalLoadStatus.values) {
      expect(find.byKey(ValueKey('paifu-summary-mortal-${s.name}')), findsNothing);
    }
    expect(find.byKey(const ValueKey('paifu-summary-pct')), findsOneWidget);
    expect(find.byKey(const ValueKey('paifu-summary-stars')), findsNothing); // 별점은 Mortal 을 쓰는 판만
    await tap(tester, const ValueKey('paifu-summary-start'));
    await goTo(tester, 29);
    expect(title(tester), '4만 버림 · 실수');
    expect(find.byKey(_source), findsNothing);
    // 최선 보기 · 참고값은 지금처럼 켜진다.
    await tap(tester, const ValueKey('paifu-best-view'));
    expect(_bars, findsWidgets);
    await tap(tester, const ValueKey('paifu-best-view'));
    await tap(tester, const ValueKey('paifu-fold-engine-btn'));
    expect(find.byKey(const ValueKey('paifu-review-engine')), findsOneWidget);
    await tap(tester, const ValueKey('paifu-fold-engine-btn'));
    await tap(tester, _go);
    expect(find.byKey(_source), findsNothing);
  });
}
