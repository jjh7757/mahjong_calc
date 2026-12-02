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
import 'package:mahjong_calc/engine/tile.dart';
import 'package:mahjong_calc/paifu/mortal_match_rate.dart';
import 'package:mahjong_calc/paifu/mortal_sentence.dart' show mortalActionText, mortalTurnSentence;
import 'package:mahjong_calc/paifu/paifu.dart';
import 'package:mahjong_calc/paifu/review_sentence.dart' show gradeName;
import 'package:mahjong_calc/ui/tile_view.dart';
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
const _panel = ValueKey('paifu-mortal-panel');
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

  // 지금 걸음: 수 띠의 지금 칸(14절부터 가로 Mortal 차례에는 말풍선이 없어 말풍선 걸음으로 못 읽음).
  int step(WidgetTester tester) => tester.widget<ReviewMoveStrip>(find.byType(ReviewMoveStrip)).step;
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

  // 칸 안 글 전부(" | " 로 이음).
  String textOf(WidgetTester tester, Key k) {
    final f = find.descendant(of: find.byKey(k), matching: find.byType(Text));
    return [for (final e in f.evaluate()) (e.widget as Text).data ?? (e.widget as Text).textSpan!.toPlainText()].join(' | ');
  }

  // 넓은 패널(좁은 기둥이 아닌 꼴)의 등급 칸 — 좁은 기둥에서는 등급 칸을 빼므로(12-02) 패널만 따로 그려 본다.
  Future<void> pumpPanel(WidgetTester tester, TurnReview t) async {
    await tester.pumpWidget(MaterialApp(home: Scaffold(body: SingleChildScrollView(child: MortalTurnPanel(t)))));
    await tester.pump();
  }

  // 14절 2 손패 칸(버리기 전 줄 + 꼬리표를 그릴 때만 있음).
  bool isCell(Widget w) => w.key is ValueKey<String> && (w.key! as ValueKey<String>).value.startsWith('paifu-hand-cell-');
  Finder handCells() => find.byWidgetPredicate(isCell);
  String cellOf(WidgetTester tester, Key tag) =>
      (tester.widget(find.ancestor(of: find.byKey(tag), matching: find.byWidgetPredicate(isCell)).first).key!
              as ValueKey<String>)
          .value;
  int cellTile(WidgetTester tester, Key tag) => tester
      .widget<TileView>(find.descendant(
          of: find.ancestor(of: find.byKey(tag), matching: find.byWidgetPredicate(isCell)).first,
          matching: find.byType(TileView)))
      .tile;

  group('Mortal 등급 — h3_151410(후리텐 론 규칙 위반 · 남의 버림 판단)', () {
    late Paifu p;
    late MortalGame g;
    setUpAll(() => (p, g) = _rec('h3_151410'));

    testWidgets('요약: 등급 표는 Mortal 셈, 출처 · 규칙 줄, 평가 안 함에 규칙 위반, 울기 · 론 판단 목록', (tester) async {
      await pump(tester, p, mortal: (_) async => g);
      await tester.pumpAndSettle();
      expect(find.byKey(const ValueKey('paifu-summary-mortal-ready')), findsOneWidget);
      expect(find.text('등급: Mortal-S42(딥러닝 마작 AI) · 순위: Mortal 이 매긴 후보 순서'), findsOneWidget);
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

    testWidgets('복기(가로): Mortal 차례는 말풍선 없이 패널, "후보" 로 닫으면 말풍선(출처 Mortal), 규칙 위반 남의 버림 걸음은 말풍선',
        (tester) async {
      await pump(tester, p, mortal: (_) async => g);
      await tester.pumpAndSettle();
      await tap(tester, const ValueKey('paifu-summary-start'));
      final review = attachMortal(reviewPaifu(p), g);
      final idx = PaifuReviewIndex.fromReview(review);
      // 첫 Mortal 등급이 있는 내 버림.
      final t = review.turns.firstWhere((t) => t.shownGrade != null);
      await goTo(tester, t.eventIndex + 1);
      expect(find.byType(ReviewBubble), findsNothing); // 14절 1: 같은 정보가 패널에
      expect(find.byKey(_panel), findsOneWidget);
      // 패널을 닫으면 말풍선이 돌아온다(정보가 사라지지 않게).
      await tap(tester, const ValueKey('paifu-fold-candidates-btn'));
      expect(find.byKey(_panel), findsNothing);
      expect(source(tester), 'Mortal');
      expect(title(tester), contains(t.shownGrade == ReviewGrade.best ? '최선입니다' : ''));
      expect(find.byKey(const ValueKey('paifu-bubble-line-0')), findsOneWidget);
      await tap(tester, const ValueKey('paifu-fold-candidates-btn'));
      // 규칙 위반 결정이 붙은 남의 버림 걸음 — 내 차례가 아니라 말풍선 그대로.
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

    // 14절 1: 가로 화면의 Mortal 차례 오른쪽 칸 — 머리 → 후보 줄(패 그림) → 내 선택 → AI 선택 → 등급 칸.
    testWidgets('패널(가로 기본 펼침): 순서 머리 → 후보 → 내 선택 → AI 선택 → 등급, 후보 줄 패 그림, 닫기 · 다시 열기', (tester) async {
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
      expect(find.byKey(_panel), findsOneWidget); // 누르지 않아도
      expect(tester.widget<FilterChip>(find.byKey(const ValueKey('paifu-fold-candidates-btn'))).selected, isTrue);
      // 좁은 기둥(17 · 21절): 머리 "AI 참고" + 순위 알약 "#순위/합법 수".
      expect(tester.widget<Text>(find.byKey(const ValueKey('paifu-mortal-head'))).data, 'AI 참고');
      expect(tester.widget<Text>(find.byKey(const ValueKey('paifu-mortal-rank-pill-text'))).data, '#${d.rank}/${d.nLegal}');
      // 순서.
      double y(Key k) => tester.getTopLeft(find.byKey(k)).dy;
      final rows = [
        for (var i = 0; i < d.top.length; i++)
          d.top[i].action == d.actual ? const ValueKey('paifu-mortal-mine') : ValueKey('paifu-mortal-row-$i'),
      ];
      expect(y(const ValueKey('paifu-mortal-head')), lessThan(y(rows.first)));
      for (var i = 1; i < rows.length; i++) {
        expect(y(rows[i - 1]), lessThan(y(rows[i])));
      }
      expect(y(rows.last), lessThan(y(const ValueKey('paifu-mortal-my-choice'))));
      // 17절 · 12-02: 좁은 세로 기둥 — 내 선택 위 · AI 선택 아래(같은 왼쪽 끝), 등급 칸 없음.
      expect(y(const ValueKey('paifu-mortal-my-choice')), lessThan(y(const ValueKey('paifu-mortal-ai-choice'))));
      expect(tester.getTopLeft(find.byKey(const ValueKey('paifu-mortal-my-choice'))).dx,
          tester.getTopLeft(find.byKey(const ValueKey('paifu-mortal-ai-choice'))).dx);
      expect(find.byKey(const ValueKey('paifu-mortal-grade')), findsNothing);
      final column = tester.getRect(find.byKey(const ValueKey('paifu-side-column')));
      expect(column.width, closeTo(reviewColumnWidth(1280), 0.01));
      // 후보 줄: 버림이면 패 그림 하나(앱의 TileView), 아니면 글.
      for (final (i, o) in d.top.indexed) {
        final tv = find.descendant(of: find.byKey(rows[i]), matching: find.byType(TileView));
        if (paifuTileOfMjai(o.action) != null) {
          expect(tv, findsOneWidget);
          expect(tester.widget<TileView>(tv).tile, paifuTileOfMjai(o.action)!.tile);
        } else {
          expect(tv, findsNothing);
          expect(textOf(tester, rows[i]), contains(mortalActionText(o.action)));
        }
      }
      // 좁은 기둥(17절 · 12-02): "내 수" · "버림" 글 없이 줄 강조 색만.
      expect(find.descendant(of: find.byKey(const ValueKey('paifu-mortal-mine')), matching: find.text('내 수')), findsNothing);
      expect(find.descendant(of: find.byKey(const ValueKey('paifu-mortal-mine')), matching: find.textContaining('버림')),
          findsNothing);
      expect(tester.widget<Container>(find.byKey(const ValueKey('paifu-mortal-mine'))).decoration, isNotNull);
      // 내 선택 · AI 선택 칸.
      expect(textOf(tester, const ValueKey('paifu-mortal-my-choice')), startsWith('내 선택'));
      expect(textOf(tester, const ValueKey('paifu-mortal-ai-choice')), startsWith('AI 선택'));
      for (final (k, a) in [(const ValueKey('paifu-mortal-my-choice'), d.actual), (const ValueKey('paifu-mortal-ai-choice'), d.best)]) {
        final pt = paifuTileOfMjai(a);
        final tv = find.descendant(of: find.byKey(k), matching: find.byType(TileView));
        if (pt != null) {
          expect(tester.widget<TileView>(tv).tile, pt.tile);
        } else {
          expect(tv, findsNothing);
        }
      }
      // 12절: 엔진 후보 칸 없음.
      expect(find.byKey(const ValueKey('paifu-fold-candidates')), findsNothing);
      // "후보" 로 닫으면 접히고(다른 차례로 가도 닫힌 채), 다시 누르면 돌아온다.
      await tap(tester, const ValueKey('paifu-fold-candidates-btn'));
      expect(find.byKey(_panel), findsNothing);
      await tap(tester, _go);
      expect(find.byKey(_panel), findsNothing);
      await goTo(tester, t.eventIndex + 1);
      await tap(tester, const ValueKey('paifu-fold-candidates-btn'));
      expect(find.byKey(_panel), findsOneWidget);
      expect(tester.takeException(), isNull);
      // 넓은 패널 꼴의 등급 칸: 등급 이름 + 문장.
      await pumpPanel(tester, t);
      expect(tester.widget<Text>(find.byKey(const ValueKey('paifu-mortal-grade-title'))).data, gradeName(t.shownGrade!));
      expect(tester.widget<Text>(find.byKey(const ValueKey('paifu-mortal-grade-sentence'))).data, mortalTurnSentence(t));
    });

    testWidgets('최선 차례의 등급 칸은 "최선입니다"(문장 없음 — 넓은 패널 꼴)', (tester) async {
      final t = attachMortal(reviewPaifu(p), g).turns.firstWhere((t) => t.shownGrade == ReviewGrade.best);
      await pumpPanel(tester, t);
      expect(tester.widget<Text>(find.byKey(const ValueKey('paifu-mortal-grade-title'))).data, '최선입니다');
      expect(find.byKey(const ValueKey('paifu-mortal-grade-sentence')), findsNothing);
    });

    testWidgets('내 수가 top 5 밖(3순 8통 6위): 맨 끝 줄 "6 버림 [8통] 내 수", AI 선택 [2삭]', (tester) async {
      await pump(tester, p, mortal: (_) async => g);
      await tester.pumpAndSettle();
      await tap(tester, const ValueKey('paifu-summary-start'));
      final t = attachMortal(reviewPaifu(p), g).turns.firstWhere((t) => t.turn == 3);
      final d = t.mortal!.headline.decision;
      expect(d.rank, 6);
      expect(d.top.any((o) => o.action == d.actual), isFalse);
      await goTo(tester, t.eventIndex + 1);
      expect(tester.widget<Text>(find.byKey(const ValueKey('paifu-mortal-head'))).data, 'AI 참고');
      expect(tester.widget<Text>(find.byKey(const ValueKey('paifu-mortal-rank-pill-text'))).data, '#6/${d.nLegal}');
      expect(textOf(tester, const ValueKey('paifu-mortal-mine')), '6'); // 좁은 기둥: 순위 · 패 그림만(20절 — 확률 없음)
      expect(tester.widget<TileView>(find.descendant(of: find.byKey(const ValueKey('paifu-mortal-mine')), matching: find.byType(TileView))).tile,
          Tiles.parse('8p'));
      expect(
        find.byWidgetPredicate(
            (w) => w.key is ValueKey<String> && (w.key! as ValueKey<String>).value.startsWith('paifu-mortal-row-')),
        findsNWidgets(5),
      );
      expect(tester.getTopLeft(find.byKey(const ValueKey('paifu-mortal-mine'))).dy,
          greaterThan(tester.getTopLeft(find.byKey(const ValueKey('paifu-mortal-row-4'))).dy));
      expect(tester.widget<TileView>(find.descendant(of: find.byKey(const ValueKey('paifu-mortal-ai-choice')), matching: find.byType(TileView))).tile,
          Tiles.parse('2s'));
    });

    // 14절 2: 손패는 버리기 전 줄, 내 버림 "나", Mortal 고른 패 "AI".
    testWidgets('손패 꼬리표: 다른 패(3순 내 8통 · AI 2삭), 같은 패(최선), 꼬리표는 버리기 전 줄 칸에', (tester) async {
      await pump(tester, p, mortal: (_) async => g);
      await tester.pumpAndSettle();
      await tap(tester, const ValueKey('paifu-summary-start'));
      final review = attachMortal(reviewPaifu(p), g);
      final t3 = review.turns.firstWhere((t) => t.turn == 3);
      await goTo(tester, t3.eventIndex + 1);
      final b = beforeHandOf(p, t3)!;
      expect(handCells(), findsNWidgets(b.all.length)); // 버리기 전 줄(버린 뒤 손패보다 한 장 많음)
      expect(find.byKey(const ValueKey('paifu-hand-tag-me')), findsOneWidget);
      expect(find.byKey(const ValueKey('paifu-hand-tag-ai')), findsOneWidget);
      expect(cellTile(tester, const ValueKey('paifu-hand-tag-me')), Tiles.parse('8p'));
      expect(cellTile(tester, const ValueKey('paifu-hand-tag-ai')), Tiles.parse('2s'));
      expect(cellOf(tester, const ValueKey('paifu-hand-tag-me')), isNot(cellOf(tester, const ValueKey('paifu-hand-tag-ai'))));
      // 같은 패(최선): 한 칸에 둘 다.
      final tb = review.turns.firstWhere((t) => t.shownGrade == ReviewGrade.best && paifuTileOfMjai(t.mortal!.headline.decision.best) != null);
      await goTo(tester, tb.eventIndex + 1);
      expect(cellOf(tester, const ValueKey('paifu-hand-tag-me')), cellOf(tester, const ValueKey('paifu-hand-tag-ai')));
      expect(cellTile(tester, const ValueKey('paifu-hand-tag-me')), tb.discard.tile);
      expect(tester.takeException(), isNull);
    });

    // 태블릿 가로(SM-X236N 1920×1200, 키오스크 글자 1.25배) · 작은 가로(1024×600) · 폰 가로(800×360)에서 넘치지 않음.
    for (final (w, h, scale) in [(1920.0, 1200.0, 1.25), (1024.0, 600.0, 1.25), (800.0, 360.0, 1.25)]) {
      testWidgets('패널 · 손패 꼬리표가 가로 ${w.toInt()}×${h.toInt()} · 글자 $scale배에서 넘치지 않음', (tester) async {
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
        // 결정이 둘인 차례(리치 선언 → 리치 버림)가 있으면 그 차례 — 패널이 가장 길다. 그리고 3순(top 5 밖, 여섯 줄).
        final t = review.turns.firstWhere((t) => t.mortal!.moves.length > 1, orElse: () => review.turns.firstWhere((t) => t.turn == 3));
        await goTo(tester, t.eventIndex + 1);
        expect(find.byKey(_panel), findsOneWidget);
        expect(find.byKey(const ValueKey('paifu-mortal-grade')), findsNothing); // 좁은 기둥은 등급 칸 없음
        expect(tester.takeException(), isNull);
        final t3 = review.turns.firstWhere((t) => t.turn == 3);
        await goTo(tester, t3.eventIndex + 1);
        expect(find.byKey(const ValueKey('paifu-mortal-mine')), findsOneWidget);
        expect(find.byKey(const ValueKey('paifu-hand-tag-me')), findsOneWidget);
        expect(tester.takeException(), isNull);
      });
    }

    testWidgets('세로 화면은 13절 그대로: 말풍선 · 버린 뒤 손패(꼬리표 없음), 접힘 기본, 누르면 13절 패널', (tester) async {
      tester.view.physicalSize = const Size(800, 1280);
      tester.view.devicePixelRatio = 1;
      addTearDown(tester.view.reset);
      await tester.pumpWidget(MaterialApp(home: PaifuScreen(paifu: p, engineReview: never, mortalReview: (_) async => g)));
      await tester.pumpAndSettle();
      await tap(tester, const ValueKey('paifu-summary-start'));
      final t = attachMortal(reviewPaifu(p), g).turns.firstWhere((t) => t.shownGrade != null);
      await goTo(tester, t.eventIndex + 1);
      expect(find.byType(ReviewBubble), findsOneWidget);
      expect(handCells(), findsNothing);
      expect(find.byKey(const ValueKey('paifu-hand-tag-me')), findsNothing);
      expect(find.byKey(const ValueKey('paifu-fold-mortal')), findsNothing);
      await tap(tester, const ValueKey('paifu-fold-candidates-btn'));
      expect(find.byKey(const ValueKey('paifu-fold-mortal')), findsOneWidget);
      expect(find.byKey(_panel), findsNothing);
      expect(tester.takeException(), isNull);
    });

    testWidgets('엔진 등급 판(Mortal 없음, 가로)은 그대로: 말풍선 · 꼬리표 없음 · 후보 펼침은 엔진 후보', (tester) async {
      await pump(tester, p);
      await tester.pumpAndSettle();
      await tap(tester, const ValueKey('paifu-summary-start'));
      final t = reviewPaifu(p).turns.firstWhere((t) => t.status == ReviewStatus.graded);
      await goTo(tester, t.eventIndex + 1);
      expect(find.byType(ReviewBubble), findsOneWidget);
      expect(handCells(), findsNothing);
      expect(find.byKey(_panel), findsNothing);
      await tap(tester, const ValueKey('paifu-fold-candidates-btn'));
      expect(find.byKey(const ValueKey('paifu-fold-candidates')), findsOneWidget);
      expect(find.byKey(const ValueKey('paifu-fold-mortal')), findsNothing);
    });
  });

  testWidgets('r13 9순(5통 리치 ↔ Mortal 다마): 등급 칸 · 선택 칸 · 수 띠 · 손패(같은 패에 나 · AI)', (tester) async {
    final (p, g) = _rec('r13_132644');
    await pump(tester, p, mortal: (_) async => g);
    await tester.pumpAndSettle();
    await tap(tester, const ValueKey('paifu-summary-start'));
    final t = attachMortal(reviewPaifu(p), g).turns.firstWhere((t) => t.turn == 9);
    await goTo(tester, t.eventIndex + 1);
    expect(find.byType(ReviewBubble), findsNothing);
    expect(find.byKey(const ValueKey('paifu-mortal-grade')), findsNothing); // 좁은 기둥은 등급 칸 없음
    expect(textOf(tester, const ValueKey('paifu-mortal-my-choice')), '내 선택 | 리치(5통 버림)');
    expect(tester.widget<TileView>(find.descendant(of: find.byKey(const ValueKey('paifu-mortal-ai-choice')), matching: find.byType(TileView))).tile,
        Tiles.parse('5p'));
    expect(find.text('9·5통 리치'), findsOneWidget);
    expect(cellOf(tester, const ValueKey('paifu-hand-tag-me')), cellOf(tester, const ValueKey('paifu-hand-tag-ai')));
    expect(cellTile(tester, const ValueKey('paifu-hand-tag-me')), Tiles.parse('5p'));
    // 넓은 패널 꼴의 등급 칸.
    await pumpPanel(tester, t);
    expect(tester.widget<Text>(find.byKey(const ValueKey('paifu-mortal-grade-title'))).data, '큰 실수');
    expect(tester.widget<Text>(find.byKey(const ValueKey('paifu-mortal-grade-sentence'))).data,
        startsWith('Mortal 은 리치하지 않고 5통을 버렸습니다(다마).'));
  });

  testWidgets('h3_145625 6순(4통 다마 ↔ Mortal 리치): AI 선택은 "리치" 글, 손패는 "나" 만', (tester) async {
    final (p, g) = _rec('h3_145625');
    await pump(tester, p, mortal: (_) async => g);
    await tester.pumpAndSettle();
    await tap(tester, const ValueKey('paifu-summary-start'));
    final t = attachMortal(reviewPaifu(p), g).turns.firstWhere((t) => t.turn == 6);
    expect(t.mortal!.headline.decision.best, 'Riichi');
    await goTo(tester, t.eventIndex + 1);
    expect(textOf(tester, const ValueKey('paifu-mortal-ai-choice')), 'AI 선택 | 리치');
    expect(find.byKey(const ValueKey('paifu-hand-tag-me')), findsOneWidget);
    expect(find.byKey(const ValueKey('paifu-hand-tag-ai')), findsNothing);
    expect(cellTile(tester, const ValueKey('paifu-hand-tag-me')), Tiles.parse('4p'));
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
      expect(find.byKey(_panel), findsNothing); // 불러오는 중은 지금 화면 그대로(말풍선 · 버린 뒤 손패)
      expect(find.byKey(const ValueKey('paifu-hand-tag-me')), findsNothing);
      wait.complete(g);
      await tester.pumpAndSettle();
      // 받으면 가로 Mortal 차례 배치(14절): 말풍선 대신 패널, 손패 꼬리표. 패널을 닫으면 말풍선 출처 "Mortal".
      expect(find.byType(ReviewBubble), findsNothing);
      expect(find.byKey(_panel), findsOneWidget);
      expect(find.byKey(const ValueKey('paifu-hand-tag-me')), findsOneWidget);
      await tap(tester, const ValueKey('paifu-fold-candidates-btn'));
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
