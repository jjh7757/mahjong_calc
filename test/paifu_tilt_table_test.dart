// 패보 입체 탁자(설계서 docs/mortal_review_design_1201.md 15 · 16절): 탁자 평면을 원근으로 눕히고 패에 두께 면 · 그림자,
// hero 손패는 원근 밖에서 세운 모양. ⚙ "입체 탁자" 켬/끔(기본 켬, 기기 저장). 그 밖의 화면 시험은
// test/flutter_test_config.dart 가 끔(평면)으로 돌린다 — 끔 = 지금 화면은 그 시험들이 본다.
import 'dart:async';
import 'dart:convert';
import 'dart:io';
import 'dart:math' as math;

import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:mahjong_calc/engine/tile.dart';
import 'package:mahjong_calc/paifu/paifu.dart';
import 'package:mahjong_calc/paifu/paifu_review.dart';
import 'package:mahjong_calc/paifu/tenhou6_export.dart';
import 'package:mahjong_calc/services/mortal_review_client.dart';
import 'package:mahjong_calc/ui/paifu/paifu_screen.dart';
import 'package:mahjong_calc/ui/paifu/review_view.dart';
import 'package:mahjong_calc/ui/paifu/table_tilt.dart';
import 'package:mahjong_calc/ui/tile_view.dart';
import 'package:shared_preferences/shared_preferences.dart';

Map<String, dynamic> _json(String path) =>
    jsonDecode(File(path).readAsStringSync(encoding: utf8)) as Map<String, dynamic>;

(Paifu, MortalGame) _rec(String name) {
  final j = _json('test/fixtures/mortal/$name.json');
  final p = Paifu.fromJson(_json(j['paifu'] as String));
  return (p, mortalGameOf(p, toTenhou6(p), MortalResponse.fromJson(j['response'] as Map<String, dynamic>)!));
}

List<File> _assets() => [
      for (final dir in ['assets/paifu', 'assets/paifu_h3'])
        ...(Directory(dir).listSync().whereType<File>().where((f) => f.path.endsWith('.json')).toList()
          ..sort((a, b) => a.path.compareTo(b.path))),
    ];

Future<PaifuReview> _never(Paifu p) => Completer<PaifuReview>().future;

const _tilted = ValueKey('paifu-table-tilted');
const _plane = ValueKey('paifu-table-plane');

/// [body] 동안 난 Flutter 오류(넘침 포함).
Future<List<String>> _collectErrors(Future<void> Function() body) async {
  final errors = <String>[];
  final old = FlutterError.onError;
  FlutterError.onError = (d) => errors.add(d.toString());
  try {
    await body();
  } finally {
    FlutterError.onError = old;
  }
  return errors;
}

/// 화면 위 네 모서리(원근 · 회전 반영).
List<Offset> _corners(WidgetTester tester, Finder f) {
  final box = tester.renderObject<RenderBox>(f);
  final s = box.size;
  return [for (final c in [Offset.zero, Offset(s.width, 0), Offset(0, s.height), Offset(s.width, s.height)]) box.localToGlobal(c)];
}

/// 패 앞면 위 가장자리(자기 좌표의 (0,0) → (너비,0))가 화면에서 보이는 길이.
double _topEdge(WidgetTester tester, Element e) {
  final box = e.renderObject! as RenderBox;
  return (box.localToGlobal(Offset(box.size.width, 0)) - box.localToGlobal(Offset.zero)).distance;
}

void main() {
  setUp(() {
    SharedPreferences.setMockInitialValues({});
    PaifuTiltStore.resetForTest(); // 앱과 같은 기본 켬
  });

  Future<void> pump(WidgetTester tester, Paifu p,
      {MortalReviewer? mortal, Size size = const Size(1280, 800), double scale = 1.0}) async {
    tester.view.physicalSize = size;
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.reset);
    if (scale != 1.0) {
      tester.platformDispatcher.textScaleFactorTestValue = scale;
      addTearDown(tester.platformDispatcher.clearTextScaleFactorTestValue);
    }
    await tester.pumpWidget(MaterialApp(home: PaifuScreen(paifu: p, engineReview: _never, mortalReview: mortal)));
    await tester.pumpAndSettle();
  }

  Future<void> tap(WidgetTester tester, Key key) async {
    await tester.ensureVisible(find.byKey(key));
    await tester.tap(find.byKey(key));
    await tester.pumpAndSettle();
  }

  int step(WidgetTester tester) => tester.widget<ReviewMoveStrip>(find.byType(ReviewMoveStrip)).step;

  Future<void> goTo(WidgetTester tester, int target) async {
    while (step(tester) != target) {
      await tester.sendKeyEvent(step(tester) < target ? LogicalKeyboardKey.arrowRight : LogicalKeyboardKey.arrowLeft);
      await tester.pump();
    }
    await tester.pumpAndSettle();
  }

  bool isCell(Widget w) => w.key is ValueKey<String> && (w.key! as ValueKey<String>).value.startsWith('paifu-hand-cell-');
  Finder cellOfTag(Key tag) => find.ancestor(of: find.byKey(tag), matching: find.byWidgetPredicate(isCell)).first;

  test('상수: 기울기 30 ~ 42°, 먼 가장자리가 가까운 쪽보다 작고 탁자 높이가 줄어듦', () {
    expect(kTableTiltDeg, inInclusiveRange(30, 42));
    expect(tableTiltFarScale(), inExclusiveRange(0.6, 0.95));
    expect(tableTiltHeightFactor(), inExclusiveRange(0.4, 0.9));
    // 행렬: 아래 가장자리(축)는 그대로, 위 가장자리는 줄어들고 높이도 줄어듦.
    const h = 1000.0;
    final m = Matrix4.translationValues(500, h, 0)
      ..multiply(tableTiltMatrix(h))
      ..multiply(Matrix4.translationValues(-500, -h, 0));
    Offset at(double x, double y) => MatrixUtils.transformPoint(m, Offset(x, y));
    expect(at(0, h).dx, closeTo(0, 1e-6));
    expect(at(1000, h).dx, closeTo(1000, 1e-6));
    expect(at(1000, 0).dx - at(0, 0).dx, closeTo(1000 * tableTiltFarScale(), 1e-6));
    expect(h - at(0, 0).dy, closeTo(h * tableTiltHeightFactor(), 1e-6));
  });

  group('h3_151410(Mortal 녹음)', () {
    late Paifu p;
    late MortalGame g;
    setUpAll(() => (p, g) = _rec('h3_151410'));

    testWidgets('켬/끔 전환: 기본 켬 → ⚙ "입체 탁자" 끄면 평면 · 저장, 다시 켜면 입체, 재생 화면도 같은 값', (tester) async {
      await pump(tester, p, mortal: (_) async => g);
      await tap(tester, const ValueKey('paifu-summary-start'));
      expect(find.byKey(_tilted), findsOneWidget);
      expect(find.byType(TileSlab), findsWidgets);

      await tap(tester, const ValueKey('paifu-review-settings'));
      expect(tester.widget<SwitchListTile>(find.byKey(const ValueKey('paifu-settings-tilt'))).value, isTrue);
      await tap(tester, const ValueKey('paifu-settings-tilt'));
      // 시트는 열린 채 스위치만 바뀌고 뒤 탁자는 평면.
      expect(tester.widget<SwitchListTile>(find.byKey(const ValueKey('paifu-settings-tilt'))).value, isFalse);
      expect(find.byKey(_tilted), findsNothing);
      expect(find.byType(TileSlab), findsNothing);
      expect((await SharedPreferences.getInstance()).getBool(PaifuTiltStore.key), isFalse);

      await tap(tester, const ValueKey('paifu-settings-tilt'));
      expect(find.byKey(_tilted), findsOneWidget);
      expect((await SharedPreferences.getInstance()).getBool(PaifuTiltStore.key), isTrue);

      // 같은 시트의 "재생 화면으로": 재생 탁자도 입체.
      await tap(tester, const ValueKey('paifu-settings-play'));
      expect(find.byKey(_tilted), findsOneWidget);
      expect(tester.takeException(), isNull);
    });

    testWidgets('저장값 끔이면 처음부터 평면(지금 화면 — 원근 · 두께 층 없음)', (tester) async {
      SharedPreferences.setMockInitialValues({PaifuTiltStore.key: false});
      PaifuTiltStore.resetForTest();
      await pump(tester, p, mortal: (_) async => g);
      await tap(tester, const ValueKey('paifu-summary-start'));
      expect(find.byKey(_tilted), findsNothing);
      expect(find.byKey(_plane), findsNothing);
      expect(find.byType(TileSlab), findsNothing);
      expect(tester.widget<PaifuTableView>(find.byType(PaifuTableView)).tilted, isFalse);
    });

    testWidgets('원근: 탁자는 사다리꼴(먼 가장자리 좁음), 맞은편 강 패가 hero 강 패보다 작게, 두께 층은 앞면 아래', (tester) async {
      await pump(tester, p, mortal: (_) async => g);
      await tap(tester, const ValueKey('paifu-summary-start'));
      final review = attachMortal(reviewPaifu(p), g);
      await goTo(tester, review.turns.last.eventIndex + 1);

      // 평면 상자(배치 22.5w 너비)의 네 모서리: 위 가장자리 / 아래 가장자리 = tableTiltFarScale.
      final plane = find.byKey(_plane);
      // 펠트 상자(Transform 아래 첫 Container)의 모서리 — Transform 자기 좌표에는 원근이 아직 안 걸려 있다.
      final c = _corners(tester, find.descendant(of: plane, matching: find.byType(Container)).first);
      final top = c[1].dx - c[0].dx, bottom = c[3].dx - c[2].dx;
      expect(top / bottom, closeTo(tableTiltFarScale(), 0.01));
      // 19절: 카메라가 가까워 탁자 테 · 바깥 모서리는 칸 밖으로 잘려도 되지만, 탁자 위 패(강 · 울기 · 가운데 도라)와
      // 경기 구역 먼 두 모서리는 입체 탁자 칸 안.
      final outer = tester.getRect(find.byKey(_tilted));
      final cc = _corners(tester, find.byKey(const ValueKey('paifu-core')));
      for (final o in cc.take(2)) {
        expect(outer.inflate(0.5).contains(o), isTrue, reason: '경기 구역 $o 가 $outer 밖');
      }
      for (final e in find.descendant(of: plane, matching: find.byType(TileView)).evaluate()) {
        final r = tester.getRect(find.byElementPredicate((x) => identical(x, e)));
        expect(outer.contains(r.center), isTrue, reason: '패 $r 가 $outer 밖');
      }

      // 탁자 위 강 패(너비 w): 가로로 놓인(맞은편 · hero) 패 중 가장 위 줄이 가장 아래 줄보다 작다.
      final riverTiles = find.descendant(of: plane, matching: find.byType(TileView)).evaluate().where((e) {
        final box = e.renderObject! as RenderBox;
        final d = box.localToGlobal(Offset(box.size.width, 0)) - box.localToGlobal(Offset.zero);
        return d.dy.abs() < d.dx.abs() * 0.2; // 가로로 놓임(맞은편 · hero 자리)
      }).toList();
      expect(riverTiles.length, greaterThan(10));
      final widest = riverTiles.map((e) => (e.widget as TileView).width).reduce(math.max);
      final rt = riverTiles.where((e) => (e.widget as TileView).width == widest).toList();
      double cy(Element e) => tester.getCenter(find.byElementPredicate((x) => identical(x, e))).dy;
      rt.sort((a, b) => cy(a).compareTo(cy(b)));
      expect(_topEdge(tester, rt.first), lessThan(_topEdge(tester, rt.last) * 0.95));

      // 두께 층(TileSlab)은 같은 자리 앞면보다 먼저 그려짐(앞면이 덮음) — 강 패 수만큼 있음.
      expect(find.descendant(of: plane, matching: find.byType(TileSlab)), findsWidgets);
      expect(tester.takeException(), isNull);
    });

    testWidgets('누르기: 원근 뒤에도 강의 등급 배지 · 맞은편 강 패 자리를 누르면 그 위젯이 맞음', (tester) async {
      await pump(tester, p, mortal: (_) async => g);
      await tap(tester, const ValueKey('paifu-summary-start'));
      final turns = attachMortal(reviewPaifu(p), g).turns;
      final t = turns.firstWhere((t) => t.shownGrade != null && t.turn >= 6, orElse: () => turns.firstWhere((t) => t.shownGrade != null));
      await goTo(tester, t.eventIndex + 1);
      final badge = find.byKey(const ValueKey('paifu-river-badge'));
      expect(badge, findsOneWidget);
      final at = tester.getCenter(badge);
      final hit = tester.hitTestOnBinding(at);
      // ignore: avoid_print
      expect(hit.path.any((e) => identical(e.target, tester.renderObject(badge))), isTrue);
      // 배지는 hero 강의 마지막 패 오른쪽 위 — 화면에서도 탁자 아래쪽 절반.
      final table = tester.getRect(find.byKey(_tilted));
      expect(at.dy, greaterThan(table.center.dy - table.height * 0.2));

      // 맞은편(가장 먼) 강 패: 화면 가운데 점을 누르면 바로 그 패(이웃 패 아님).
      final plane = find.byKey(_plane);
      final tiles = find.descendant(of: plane, matching: find.byType(TileView)).evaluate().toList()
        ..sort((a, b) => tester.getCenter(find.byElementPredicate((x) => identical(x, a))).dy.compareTo(
            tester.getCenter(find.byElementPredicate((x) => identical(x, b))).dy));
      final far = tiles.firstWhere((e) => (e.widget as TileView).width > 0 && e.renderObject is RenderBox);
      final farFinder = find.byElementPredicate((x) => identical(x, far));
      final p0 = tester.getCenter(farFinder);
      final path = tester.hitTestOnBinding(p0).path.map((e) => e.target).toList();
      expect(path.contains(far.renderObject), isTrue);
      expect(tester.takeException(), isNull);
    });

    testWidgets('손패: 원근 밖 아래에 세운 모양, "나" · "AI" 꼬리표는 그 패 바로 위, 두께 층이 패마다', (tester) async {
      await pump(tester, p, mortal: (_) async => g);
      await tap(tester, const ValueKey('paifu-summary-start'));
      final review = attachMortal(reviewPaifu(p), g);
      final t3 = review.turns.firstWhere((t) => t.turn == 3);
      await goTo(tester, t3.eventIndex + 1);
      final b = beforeHandOf(p, t3)!;
      expect(find.byWidgetPredicate(isCell), findsNWidgets(b.all.length));
      // 손패는 원근 평면 밖.
      expect(find.descendant(of: find.byKey(_plane), matching: find.byKey(const ValueKey('paifu-hero-hand'))), findsNothing);
      for (final (tag, tile) in [(const ValueKey('paifu-hand-tag-me'), '8p'), (const ValueKey('paifu-hand-tag-ai'), '2s')]) {
        final cell = cellOfTag(tag);
        final tv = find.descendant(of: cell, matching: find.byType(TileView));
        expect(tester.widget<TileView>(tv).tile, Tiles.parse(tile));
        final tagR = tester.getRect(find.byKey(tag)), tileR = tester.getRect(tv);
        expect(tagR.bottom, lessThanOrEqualTo(tileR.top + 0.5));
        expect(tileR.top - tagR.bottom, lessThan(tileR.height * 0.5));
        expect(tagR.center.dx, inInclusiveRange(tileR.left, tileR.right));
        // 세운 패: 화면에서 직사각형(원근 없음) — 위 · 아래 가장자리 길이 같음.
        final c = _corners(tester, tv);
        expect((c[1].dx - c[0].dx) - (c[3].dx - c[2].dx), closeTo(0, 0.01));
        expect(find.descendant(of: cell, matching: find.byType(TileSlab)), findsOneWidget);
      }
      // 손패 아래 끝은 화면(탁자 칸) 안.
      final hand = tester.getRect(find.byKey(const ValueKey('paifu-hero-hand')));
      expect(hand.bottom, lessThanOrEqualTo(tester.getRect(find.byKey(_tilted)).bottom));
      expect(tester.takeException(), isNull);
    });

    // 18절: 탁자 위 패가 납작해 보이지 않게 — 화면에서 잰 강 패 앞면 세로 / 가로와 두께 면 높이 / 앞면 높이.
    // 참고 화면(작혼 패보): 앞면 세로 / 가로 가까운 자리 약 1.0 · 맞은편 1.04, 두께 / 앞면 0.28 · 0.19(12-02 그림에서 잼).
    for (final (w, h) in [(1920.0, 1200.0), (1280.0, 800.0)]) {
      testWidgets('18절 ${w.toInt()}×${h.toInt()}: 강 패 앞면 세로 / 가로 · 두께 비율이 목표 범위', (tester) async {
        await pump(tester, p, mortal: (_) async => g, size: Size(w, h));
        await tap(tester, const ValueKey('paifu-summary-start'));
        final review = attachMortal(reviewPaifu(p), g);
        await goTo(tester, review.turns.last.eventIndex + 1);
        final plane = find.byKey(_plane);
        final table = tester.getRect(find.byKey(_tilted));
        Rect bbox(Element e) {
          final c = _corners(tester, find.byElementPredicate((x) => identical(x, e)));
          final xs = c.map((o) => o.dx), ys = c.map((o) => o.dy);
          return Rect.fromLTRB(xs.reduce(math.min), ys.reduce(math.min), xs.reduce(math.max), ys.reduce(math.max));
        }

        // 강 패(너비 w, 가로로 놓인 hero · 맞은편 자리).
        final faces = find.descendant(of: plane, matching: find.byType(TileView)).evaluate().where((e) {
          final box = e.renderObject! as RenderBox;
          final d = box.localToGlobal(Offset(box.size.width, 0)) - box.localToGlobal(Offset.zero);
          return d.dy.abs() < d.dx.abs() * 0.2 && box.size.height > box.size.width;
        }).toList();
        final widest = faces.map((e) => (e.widget as TileView).width).reduce(math.max);
        final river = faces.where((e) => (e.widget as TileView).width == widest).map(bbox).toList();
        final slabs = find
            .descendant(
                of: find.descendant(of: plane, matching: find.byType(TileSlab)), matching: find.byType(Container))
            .evaluate()
            .map(bbox)
            .toList();
        final out = <String, (double, double)>{};
        for (final (name, side) in [('가까운', river.where((r) => r.center.dy > table.center.dy)), ('맞은편', river.where((r) => r.center.dy < table.center.dy))]) {
          final rs = side.toList();
          expect(rs, isNotEmpty, reason: name);
          var ratio = 0.0, band = 0.0;
          for (final r in rs) {
            ratio += r.height / r.width;
            // 같은 자리 두께 층: 가로 가운데가 맞고 위가 앞면 안쪽에서 시작하는 상자 — 앞면 아래로 나온 만큼이 두께 면.
            final sl = slabs.where((x) => (x.center.dx - r.center.dx).abs() < r.width * 0.15 && x.bottom > r.bottom && x.top < r.bottom).toList()
              ..sort((a, b) => a.bottom.compareTo(b.bottom));
            band += sl.isEmpty ? 0 : (sl.first.bottom - r.bottom) / r.height;
          }
          out[name] = (ratio / rs.length, band / rs.length);
        }
        // ignore: avoid_print
        print('18절 ${w.toInt()}×${h.toInt()}: 앞면 세로/가로 · 두께/앞면 = '
            '${out.entries.map((e) => '${e.key} ${e.value.$1.toStringAsFixed(2)} · ${e.value.$2.toStringAsFixed(2)}').join(', ')}');
        final (nearRatio, nearBand) = out['가까운']!;
        final (farRatio, farBand) = out['맞은편']!;
        expect(nearRatio, inInclusiveRange(1.05, 1.3));
        expect(farRatio, inInclusiveRange(0.95, 1.3)); // 19절 강한 원근(카메라 1.15)에서 맞은편 0.99 — 18절 전 0.92
        expect(nearBand, inInclusiveRange(0.18, 0.34));
        expect(farBand, inInclusiveRange(0.14, 0.34));
        expect(tester.takeException(), isNull);
      });
    }

    // 19절: 일번가 대국 화면 품질 — 경기 구역 먼/가까운 비율(참고 0.67), 손패 세로로 긴 큰 패 · 칸 너비 거의 다,
    // 가운데 팔각 판의 네 변 점수(기록에 있을 때) · 네 모서리 바람.
    testWidgets('19절 1280×800: 경기 구역 원근 · 손패 크기 · 팔각 판 점수 · 모서리 바람', (tester) async {
      await pump(tester, p, mortal: (_) async => g, size: const Size(1280, 800));
      await tap(tester, const ValueKey('paifu-summary-start'));
      final t9 = attachMortal(reviewPaifu(p), g).turns.firstWhere((t) => t.turn == 9);
      await goTo(tester, t9.eventIndex + 1);
      final cc = _corners(tester, find.byKey(const ValueKey('paifu-core')));
      final farNear = (cc[1].dx - cc[0].dx) / (cc[3].dx - cc[2].dx);
      final box = tester.getRect(find.byKey(_tilted));
      final hand = find.descendant(of: find.byKey(const ValueKey('paifu-hero-hand')), matching: find.byType(TileView));
      final hr = tester.getRect(hand.first);
      // 손패 줄 전체(울기 포함) — 탁자 평면 밖 TileView 중 손패 줄 높이에 있는 것.
      final row = tester.getRect(find.byKey(const ValueKey('paifu-hero-hand')));
      final inHand = find.byType(TileView).evaluate().map((e) => tester.getRect(find.byElementPredicate((x) => identical(x, e))))
          .where((r) => r.center.dy > row.top && r.right <= box.right + 1).toList();
      final span = inHand.map((r) => r.right).reduce(math.max) - inHand.map((r) => r.left).reduce(math.min);
      // 강 패(탁자 위 가로로 놓인 가장 넓은 패) 화면 너비 / 화면 너비 — 가장 가까운 줄 · 가장 먼 줄.
      final river = find.descendant(of: find.byKey(_plane), matching: find.byType(TileView)).evaluate().where((e) {
        final b = e.renderObject! as RenderBox;
        final d = b.localToGlobal(Offset(b.size.width, 0)) - b.localToGlobal(Offset.zero);
        return d.dy.abs() < d.dx.abs() * 0.2 && b.size.height > b.size.width;
      }).toList();
      final rw = river.map((e) => (e.widget as TileView).width).reduce(math.max);
      final rr = river.where((e) => (e.widget as TileView).width == rw).map((e) => tester.getRect(find.byElementPredicate((x) => identical(x, e)))).toList()
        ..sort((a, b) => a.center.dy.compareTo(b.center.dy));
      // ignore: avoid_print
      print('19절 1280×800: 경기 구역 먼/가까운 ${farNear.toStringAsFixed(2)} · 손패 앞면 ${(hr.height / hr.width).toStringAsFixed(2)} '
          '· 손패 줄 / 칸 너비 ${(span / box.width).toStringAsFixed(2)} · 손패 줄 / 화면 ${(span / 1280).toStringAsFixed(2)} '
          '· 강 패 / 화면 가까운 ${(rr.last.width / 1280).toStringAsFixed(3)} 먼 ${(rr.first.width / 1280).toStringAsFixed(3)}');
      expect(farNear, inInclusiveRange(0.64, 0.78));
      expect(hr.height / hr.width, closeTo(1.4, 0.01));
      expect(span / box.width, greaterThan(0.85));
      // 팔각 판: 네 변 점수(국 시작 점수), 네 모서리 바람.
      expect(p.startScores, isNotNull);
      expect(find.byKey(const ValueKey('paifu-board')), findsOneWidget);
      for (var side = 0; side < 4; side++) {
        final seat = (p.hero + side) % 4;
        expect(tester.widget<Text>(find.byKey(ValueKey('paifu-board-score-$side'))).data, '${p.startScores![seat]}');
      }
      expect(find.descendant(of: find.byKey(const ValueKey('paifu-board')), matching: find.text('동')), findsOneWidget);
      expect(tester.takeException(), isNull);
    });

        // 17절: 가로 복기 화면 — 오른쪽 좁은 기둥(16%, 200 ~ 300) · 탁자 아래 조작 줄. 켬 · 끔 둘 다 같은 짜임.
    for (final tilt in [true, false]) {
      for (final (w, h) in [(1920.0, 1200.0), (1280.0, 800.0), (1024.0, 600.0), (800.0, 360.0)]) {
        testWidgets('17절 ${tilt ? '켬' : '끔'} ${w.toInt()}×${h.toInt()} · 글자 1.25배: 기둥 너비 · 조작 줄 자리 · 모든 걸음 넘침 없음',
            (tester) async {
          PaifuTiltStore.resetForTest(defaultOn: tilt);
          final errors = await _collectErrors(() async {
            await pump(tester, p, mortal: (_) async => g, size: Size(w, h), scale: 1.25);
            await tap(tester, const ValueKey('paifu-summary-start'));
            expect(find.byKey(_tilted), tilt ? findsOneWidget : findsNothing);
            final column = tester.getRect(find.byKey(const ValueKey('paifu-side-column')));
            expect(column.width, closeTo((w * 0.09).clamp(120.0, 200.0), 0.01));
            expect(column.right, closeTo(w, 0.01));
            final last = p.states.length - 1;
            for (var i = 0; i < last; i++) {
              await tester.sendKeyEvent(LogicalKeyboardKey.arrowRight);
              await tester.pump();
              final table = tester.getRect(find.byType(PaifuTableView));
              for (final k in [const ValueKey('paifu-strip'), const ValueKey('paifu-review-go')]) {
                final r = tester.getRect(find.byKey(k));
                expect(r.top, greaterThanOrEqualTo(table.bottom - 1), reason: '$k 걸음 ${i + 1}');
                expect(r.right, lessThanOrEqualTo(column.left + 1), reason: '$k 걸음 ${i + 1}');
                expect(r.bottom, lessThanOrEqualTo(h + 0.01), reason: '$k 걸음 ${i + 1}');
              }
              expect(table.right, lessThanOrEqualTo(column.left + 1));
            }
            // 조작 줄 동작: 수 띠 칸 · "다음" 이 그대로 걸음을 옮긴다.
            await goTo(tester, 0);
            await tap(tester, const ValueKey('paifu-review-go'));
            expect(step(tester), greaterThan(0));
          });
          expect(errors, isEmpty);
        });
      }
    }

    // 16절: 펠트(조명 · 결) · 테 · 남의 손패 세운 뒷면 · 가운데 판 입체 테 · 오른쪽 칸 다듬기. 끔이면 하나도 없음.
    testWidgets('16절 품질: 펠트 · 세운 뒷면(남의 손패 장수 그대로) · 패 빛 · 다듬은 패널(패 28), 끔이면 없음', (tester) async {
      await pump(tester, p, mortal: (_) async => g, size: const Size(1920, 1200));
      await tap(tester, const ValueKey('paifu-summary-start'));
      final review = attachMortal(reviewPaifu(p), g);
      final t3 = review.turns.firstWhere((t) => t.turn == 3);
      await goTo(tester, t3.eventIndex + 1);
      final plane = find.byKey(_plane);
      bool felt(Widget w) => w is CustomPaint && w.painter is FeltPainter;
      expect(find.descendant(of: plane, matching: find.byWidgetPredicate(felt)), findsOneWidget);
      // 남의 손패: 세 자리 손패 장수(울기 뺀 13 − 3·울기)만큼 세운 뒷면, 바닥 그림자도 같은 수.
      final state = p.states[t3.eventIndex + 1];
      var backs = 0;
      for (var s = 0; s < 4; s++) {
        if (s != p.hero) backs += 13 - 3 * state.melds[s].length;
      }
      expect(find.byType(StandingTileBack), findsNWidgets(backs));
      expect(find.byType(StandingTileShadow), findsNWidgets(backs));
      // 탁자 위 앞면 패마다 빛(TileGloss).
      final planeTiles = find.descendant(of: plane, matching: find.byType(TileView)).evaluate().length;
      expect(find.descendant(of: plane, matching: find.byType(TileGloss)).evaluate().length, planeTiles);
      // 오른쪽 칸: 다듬은 패널(패 28, 두께 · 빛).
      expect(tester.widget<MortalTurnPanel>(find.byType(MortalTurnPanel)).polished, isTrue);
      final mineTile = tester.widget<TileView>(
          find.descendant(of: find.byKey(const ValueKey('paifu-mortal-mine')), matching: find.byType(TileView)));
      expect(mineTile.width, MortalTurnPanel.polishedTileWidth);
      expect(find.descendant(of: find.byKey(const ValueKey('paifu-mortal-panel')), matching: find.byType(TileSlab)),
          findsWidgets);
      expect(tester.takeException(), isNull);

      // 끔: 펠트 그림 · 세운 뒷면 · 빛 · 다듬은 패널 모두 없음(지금 평면 화면).
      await tap(tester, const ValueKey('paifu-review-settings'));
      await tap(tester, const ValueKey('paifu-settings-tilt'));
      await tester.tapAt(const Offset(20, 300));
      await tester.pumpAndSettle();
      expect(find.byWidgetPredicate(felt), findsNothing);
      expect(find.byType(StandingTileBack), findsNothing);
      expect(find.byType(TileGloss), findsNothing);
      expect(tester.widget<MortalTurnPanel>(find.byType(MortalTurnPanel)).polished, isFalse);
      expect(
          tester
              .widget<TileView>(
                  find.descendant(of: find.byKey(const ValueKey('paifu-mortal-mine')), matching: find.byType(TileView)))
              .width,
          MortalTurnPanel.tileWidth);
      expect(tester.takeException(), isNull);
    });

    // 22절: 남의 손패(세운 패 줄)를 일번가 대국 화면(images/8.webp)처럼 — 패마다 갈린 상자, 실제 패 비율, 강 패와 같은 크기,
    // 강 · 가운데 판과 안 겹침. 참고 화면 오른쪽 줄 가까운 패(12-02 그림에서 잼): 끝 옆면 화면 높이 / 패 간격 0.86(30 / 35px),
    // 줄 너비(가로로 자른 길이) / 패 간격 1.37(48 / 35), 가까운 / 먼 패 간격 1.40(35 / 25), 줄 방향 패 간격 / 옆 강 패 간격 약 1.0.
    // 22절 전 우리: 줄 방향 패 간격이 강의 0.63 · 패 사이 갈림 없음(한 띠).
    for (final (w, h) in [(1280.0, 800.0), (1920.0, 1200.0)]) {
      testWidgets('22절 ${w.toInt()}×${h.toInt()}: 세운 패 줄 비율 · 크기 · 갈림 · 안 겹침', (tester) async {
        await pump(tester, p, mortal: (_) async => g, size: Size(w, h));
        await tap(tester, const ValueKey('paifu-summary-start'));
        final t9 = attachMortal(reviewPaifu(p), g).turns.firstWhere((t) => t.turn == 9);
        await goTo(tester, t9.eventIndex + 1);
        final state = p.states[t9.eventIndex + 1];
        final table = tester.getRect(find.byKey(_tilted));
        final backs = find.byType(StandingTileBack).evaluate().toList();
        // 상자 꼴: 실제 패 비율(세로 : 가로 : 두께 ≈ 1.33 : 1 : 0.8).
        expect(kStandHeight, closeTo(1.33, 0.05));
        expect(kStandThick, closeTo(0.8, 0.05));
        // 패마다 갈림: 이웃 사이 틈.
        expect(kStandGap, greaterThanOrEqualTo(0.05));
        // 크기: 좌우 줄 세운 패의 줄 방향 간격(평면 좌표) ≈ 강 패 간격(패 너비 + 0.04w) — 22절 전 0.63 배.
        final riverW = find
            .descendant(of: find.byKey(const ValueKey('paifu-core')), matching: find.byType(TileView))
            .evaluate()
            .map((e) => (e.widget as TileView).width)
            .reduce(math.max);
        final side = backs.map((e) => e.widget as StandingTileBack).firstWhere((b) => b.quarterTurns == 1);
        final sidePitch = side.length! + side.width * kStandGap;
        expect(sidePitch / (riverW * 1.04), inInclusiveRange(0.9, 1.2));
        final out = <String>[];
        for (final (name, q) in [('왼쪽', 1), ('오른쪽', 3)]) {
          final row = [
            for (final e in backs)
              if ((e.widget as StandingTileBack).quarterTurns == q) e.renderObject! as RenderStandingBack,
          ]..sort((a, b) => a.screenBaseCenter.dy.compareTo(b.screenBaseCenter.dy));
          final seat = (p.hero + (q == 1 ? 3 : 1)) % 4;
          expect(row.length, 13 - 3 * state.melds[seat].length, reason: name);
          final pitch = [for (var i = 1; i < row.length; i++) (row[i].screenBaseCenter - row[i - 1].screenBaseCenter).distance];
          final near = row.last;
          final hull = near.screenHull;
          final xs = hull.map((o) => o.dx);
          // 줄 너비: 가까운 패 발자국 가운데 높이에서 윤곽을 가로로 자른 길이(참고 화면은 같은 높이의 패 색 가로 구간으로 잼).
          final cy = near.screenBaseCenter.dy;
          final cut = <double>[];
          for (var i = 0; i < hull.length; i++) {
            final a = hull[i], b = hull[(i + 1) % hull.length];
            if ((a.dy - cy) * (b.dy - cy) <= 0 && a.dy != b.dy) cut.add(a.dx + (b.dx - a.dx) * (cy - a.dy) / (b.dy - a.dy));
          }
          final rowW = cut.reduce(math.max) - cut.reduce(math.min);
          final standH = near.screenStandHeight / pitch.last;
          final widthR = rowW / pitch.last;
          final nearFar = pitch.last / pitch.first;
          out.add('$name 끝 옆면/간격 ${standH.toStringAsFixed(2)} · 줄 너비/간격 ${widthR.toStringAsFixed(2)} · '
              '가까운/먼 간격 ${nearFar.toStringAsFixed(2)}');
          expect(standH, inInclusiveRange(0.7, 1.0), reason: name); // 참고 0.86, 22절 전 약 1.6(한 띠라 간격은 추정)
          expect(widthR, inInclusiveRange(1.2, 1.7), reason: name); // 참고 1.37
          expect(nearFar, inInclusiveRange(1.3, 1.9), reason: name); // 참고 1.40(우리 탁자 카메라가 더 낮고 가까움 — 19절)
          // 가까운 끝 패는 탁자 칸 안(잘리지 않음) — 1280×800 기준, 1920×1200 은 가로 끝에 닿을 수 있어 칸 너비 2% 까지.
          final slack = w > 1500 ? table.width * 0.02 : 0.0;
          expect(xs.reduce(math.min), greaterThanOrEqualTo(table.left - slack), reason: name);
          expect(xs.reduce(math.max), lessThanOrEqualTo(table.right + slack), reason: name);
        }
        // 안 겹침: 세운 패 윤곽이 강 · 가운데 판 패(경기 구역 안 TileView)와 겹치지 않는다(볼록 다각형 분리축).
        List<Offset> quad(Element e) {
          final b = e.renderObject! as RenderBox;
          final s = b.size;
          return [for (final c in [Offset.zero, Offset(s.width, 0), Offset(s.width, s.height), Offset(0, s.height)]) b.localToGlobal(c)];
        }

        bool apart(List<Offset> a, List<Offset> b) {
          for (final poly in [a, b]) {
            for (var i = 0; i < poly.length; i++) {
              final d = poly[(i + 1) % poly.length] - poly[i];
              final n = Offset(-d.dy, d.dx);
              double dot(Offset o) => o.dx * n.dx + o.dy * n.dy;
              final pa = a.map(dot), pb = b.map(dot);
              if (pa.reduce(math.max) <= pb.reduce(math.min) || pb.reduce(math.max) <= pa.reduce(math.min)) return true;
            }
          }
          return false;
        }

        final coreTiles = find
            .descendant(of: find.byKey(const ValueKey('paifu-core')), matching: find.byType(TileView))
            .evaluate()
            .map(quad)
            .toList();
        expect(coreTiles, isNotEmpty);
        for (final e in backs) {
          final hull = (e.renderObject! as RenderStandingBack).screenHull;
          for (final t in coreTiles) {
            expect(apart(hull, t), isTrue);
          }
        }
        // ignore: avoid_print
        print('22절 ${w.toInt()}×${h.toInt()}: ${out.join(' / ')}');
        expect(tester.takeException(), isNull);
      });
    }

    testWidgets('16절 6: 낮은 화면(1024×600)의 다듬은 패널은 패 22 · 좁은 간격', (tester) async {
      await pump(tester, p, mortal: (_) async => g, size: const Size(1024, 600), scale: 1.25);
      await tap(tester, const ValueKey('paifu-summary-start'));
      final t3 = attachMortal(reviewPaifu(p), g).turns.firstWhere((t) => t.turn == 3);
      await goTo(tester, t3.eventIndex + 1);
      expect(tester.widget<MortalTurnPanel>(find.byType(MortalTurnPanel)).polished, isTrue);
      expect(
          tester
              .widget<TileView>(
                  find.descendant(of: find.byKey(const ValueKey('paifu-mortal-mine')), matching: find.byType(TileView)))
              .width,
          MortalTurnPanel.tileWidth);
      expect(tester.takeException(), isNull);
    });

    // 15절 6 · 7: 원근 켬에서 넘침 없음 — 가로 태블릿(1.25배) · 1024×600 · 800×360, 세로 800×1280. 복기 모든 걸음.
    for (final (w, h, scale) in [
      (1920.0, 1200.0, 1.25),
      (1024.0, 600.0, 1.25),
      (800.0, 360.0, 1.25),
      (800.0, 1280.0, 1.0),
    ]) {
      testWidgets('넘침 없음: ${w.toInt()}×${h.toInt()} · 글자 $scale배, 복기 모든 걸음 + ⚙ 시트', (tester) async {
        final errors = await _collectErrors(() async {
          await pump(tester, p, mortal: (_) async => g, size: Size(w, h), scale: scale);
          await tap(tester, const ValueKey('paifu-summary-start'));
          expect(find.byKey(_tilted), findsOneWidget);
          final last = p.states.length - 1;
          for (var i = 0; i < last; i++) {
            await tester.sendKeyEvent(LogicalKeyboardKey.arrowRight);
            await tester.pump();
          }
          expect(step(tester), last);
          // 가로면 Mortal 3순 꼬리표가 화면 안.
          if (w > h) {
            final t3 = attachMortal(reviewPaifu(p), g).turns.firstWhere((t) => t.turn == 3);
            await goTo(tester, t3.eventIndex + 1);
            final tag = tester.getRect(find.byKey(const ValueKey('paifu-hand-tag-me')));
            expect(Rect.fromLTWH(0, 0, w, h).contains(tag.center), isTrue);
          }
          await tap(tester, const ValueKey('paifu-review-settings'));
          expect(find.byKey(const ValueKey('paifu-settings-tilt')), findsOneWidget);
        });
        expect(errors, isEmpty);
      });
    }
  });

  testWidgets('최선 보기 막대(원근 밖 손패 위): 막대를 누르면 한 줄 — r19 29걸음', (tester) async {
    final p = Paifu.fromJson(_json('assets/paifu/r19_142013.json'));
    await pump(tester, p);
    await tap(tester, const ValueKey('paifu-summary-start'));
    await goTo(tester, 29);
    await tap(tester, const ValueKey('paifu-best-view'));
    await tap(tester, const ValueKey('paifu-bar-2'));
    expect(
      tester.widget<Text>(find.descendant(of: find.byKey(const ValueKey('paifu-bar-info')), matching: find.byType(Text))).data,
      '3만을 버리면 유효패: 2만 5만 3삭 4삭 8삭 (15장)',
    );
    // 막대는 탁자 평면 위로 겹쳐 그려지지만 평면(원근) 밖.
    expect(find.descendant(of: find.byKey(_plane), matching: find.byKey(const ValueKey('paifu-bar-2'))), findsNothing);
    expect(tester.takeException(), isNull);
  });

  // 묶어 둔 예시 22판 전부, 재생 화면 모든 걸음을 끔(평면) · 켬(입체) 두 번 넘긴다. 켬이 끔보다 오류를 더 내지 않아야 한다.
  // 가로 1024×600(글자 1.25배) · 800×360 에서는 재생 패널(오른쪽)의 단추 · 속도 칩 줄이 평면에서도 넘친다 — 탁자와 상관없는
  // 그 전부터의 일(12-01 확인)이라 같은 수인지만 본다. 세로 400×800 은 둘 다 0.
  for (final (size, scale) in [(const Size(1024, 600), 1.25), (const Size(800, 360), 1.0), (const Size(400, 800), 1.0)]) {
    final tag = '${size.width.toInt()}×${size.height.toInt()}';
    testWidgets('예시 22판 재생 화면 $tag · 글자 $scale배: 켬이 끔보다 넘침이 늘지 않음', (tester) async {
      Future<(List<String>, double)> sweep(bool tilt) async {
        final sw = Stopwatch();
        var steps = 0;
        final errors = await _collectErrors(() async {
          for (final f in _assets()) {
            SharedPreferences.setMockInitialValues({});
            PaifuTiltStore.resetForTest(defaultOn: tilt);
            final p = Paifu.fromJson(_json(f.path));
            await pump(tester, p, size: size, scale: scale);
            final play = find.byKey(const ValueKey('paifu-summary-play'));
            if (play.evaluate().isNotEmpty) await tap(tester, const ValueKey('paifu-summary-play'));
            expect(find.byKey(_tilted), tilt ? findsOneWidget : findsNothing, reason: f.path);
            sw.start();
            for (var i = 0; i < p.events.length; i++) {
              await tester.tap(find.byKey(const ValueKey('paifu-next')), warnIfMissed: false);
              await tester.pump();
              steps++;
            }
            sw.stop();
            await tester.pumpWidget(const SizedBox());
          }
        });
        // 오류 한 줄 요약: 무엇이 · 어디서(파일:줄).
        String brief(String e) {
          final what = RegExp(r'(A RenderFlex overflowed[^\n.]*|[A-Z][A-Za-z]+(Error|Exception)[^\n]*)').firstMatch(e)?.group(0) ?? e.split('\n').first;
          final where = RegExp(r'paifu_screen\.dart:\d+').firstMatch(e)?.group(0) ?? '';
          return '$what @ $where';
        }

        return ([for (final e in errors) brief(e)]..sort(), sw.elapsedMicroseconds / steps / 1000);
      }

      final (flat, flatMs) = await sweep(false);
      final (tilt, tiltMs) = await sweep(true);
      expect(tilt, flat);
      if (size.width < size.height) expect(tilt, isEmpty);
      // 성능 참고(시험 환경 — 배치 · 그리기 기록만, 래스터 없음): 걸음 하나 평균.
      // ignore: avoid_print
      print('tilt $tag: 걸음당 끔 ${flatMs.toStringAsFixed(2)} ms · 켬 ${tiltMs.toStringAsFixed(2)} ms, 오류 끔 ${flat.length} · 켬 ${tilt.length}');
    });
  }

  testWidgets('19절: 점수 없는 판(r19)은 팔각 판 네 변에 이름만(점수 칸 없음), 넘침 없음', (tester) async {
    final p = Paifu.fromJson(_json('assets/paifu/r19_142013.json'));
    expect(p.startScores, isNull);
    await pump(tester, p, scale: 1.25);
    await tap(tester, const ValueKey('paifu-summary-start'));
    expect(find.byKey(const ValueKey('paifu-board')), findsOneWidget);
    for (var side = 0; side < 4; side++) {
      expect(find.byKey(ValueKey('paifu-board-side-$side')), findsOneWidget);
      expect(find.byKey(ValueKey('paifu-board-score-$side')), findsNothing);
    }
    expect(tester.takeException(), isNull);
  });

  // 21절: 가로 복기 화면 아래 조작 줄(국 · 순 · 걸음 · 자동 재생) · 왼쪽 위 판 정보 칸. 켬/끔 같은 짜임.
  // 23절: 일번가 대국 화면처럼 탁자 위 패끼리 가리지 않게 — 강 줄 간격(깊이)을 늘린 앞면 + 두께 면만큼 벌림. 모든 예시 패보의
  // 모든 걸음에서 탁자 평면 위 앞면 패(강 · 울기 · 가운데 판 도라 · 공개 손패) 사각형끼리 겹침 0, 남의 세운 손패와 앞면 패 겹침 0.
  testWidgets('23절: 모든 예시 패보 · 모든 걸음 — 탁자 위 앞면 패끼리 · 세운 손패와 겹침 0', (tester) async {
    tester.view.physicalSize = const Size(1150, 720);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.reset);
    List<Offset> quad(Element e) {
      final b = e.renderObject! as RenderBox;
      final s = b.size;
      return [for (final c in [Offset.zero, Offset(s.width, 0), Offset(s.width, s.height), Offset(0, s.height)]) b.localToGlobal(c)];
    }

    // 볼록 다각형 분리축: [tol] 픽셀보다 깊게 겹치면 겹침.
    bool overlap(List<Offset> a, List<Offset> b, {double tol = 0.5}) {
      for (final poly in [a, b]) {
        for (var i = 0; i < poly.length; i++) {
          final d = poly[(i + 1) % poly.length] - poly[i];
          final len = d.distance;
          if (len < 1e-9) continue;
          final n = Offset(-d.dy / len, d.dx / len);
          double dot(Offset o) => o.dx * n.dx + o.dy * n.dy;
          final pa = a.map(dot), pb = b.map(dot);
          if (pa.reduce(math.max) <= pb.reduce(math.min) + tol || pb.reduce(math.max) <= pa.reduce(math.min) + tol) {
            return false;
          }
        }
      }
      return true;
    }

    var steps = 0, faces = 0, maxRiver = 0;
    final bad = <String>[];
    for (final f in _assets()) {
      final p = Paifu.fromJson(jsonDecode(f.readAsStringSync(encoding: utf8)) as Map<String, dynamic>);
      final name = f.uri.pathSegments.last;
      for (var i = 0; i < p.states.length; i++) {
        await tester.pumpWidget(MaterialApp(
            home: Scaffold(body: PaifuTableView(paifu: p, state: p.states[i], tilted: true))));
        steps++;
        for (var s = 0; s < 4; s++) {
          maxRiver = math.max(maxRiver, p.states[i].rivers[s].where((r) => !r.called).length);
        }
        final tiles = find
            .descendant(of: find.byKey(_plane), matching: find.byType(TileView))
            .evaluate()
            .map(quad)
            .toList();
        faces += tiles.length;
        for (var a = 0; a < tiles.length; a++) {
          for (var b = a + 1; b < tiles.length; b++) {
            if (overlap(tiles[a], tiles[b])) {
              bad.add('$name 걸음 $i: 앞면 ${tiles[a].first.dx.toInt()},${tiles[a].first.dy.toInt()} · ${tiles[b].first.dx.toInt()},${tiles[b].first.dy.toInt()}');
            }
          }
        }
        for (final e in find.byType(StandingTileBack).evaluate()) {
          final hull = (e.renderObject! as RenderStandingBack).screenHull;
          for (final t in tiles) {
            if (overlap(hull, t)) bad.add('$name 걸음 $i: 세운 손패 ${hull.first.dx.toInt()},${hull.first.dy.toInt()} · 앞면 ${t.first.dx.toInt()},${t.first.dy.toInt()}');
          }
        }
      }
    }
    // 예시에 없는 꼴: 네 자리 강 21장(리치 눕힌 패 포함 — 내 자리 · 맞은편은 셋째 줄 9장, 좌우는 넷째 줄) · 남 세 자리
    // 울기 두 묶음(퐁 + 안깡).
    {
      final p = Paifu.fromJson(jsonDecode(_assets().first.readAsStringSync(encoding: utf8)) as Map<String, dynamic>);
      final st = p.states.last;
      List<PaifuRiverTile> longRiver(int s) => [
            for (var k = 0; k < 21; k++)
              PaifuRiverTile(st.rivers[s].isEmpty ? st.rivers[(s + 1) % 4].first.tile : st.rivers[s][k % st.rivers[s].length].tile,
                  riichi: k == 13),
          ];
      final t = st.rivers.firstWhere((r) => r.isNotEmpty).first.tile;
      final long = PaifuState(
        step: st.step,
        rivers: [for (var s = 0; s < 4; s++) longRiver(s)],
        melds: [
          for (var s = 0; s < 4; s++)
            if (s == p.hero) st.melds[s] else [PaifuMeld('pon', [t, t, t], (s + 1) % 4), PaifuMeld('ankan', [t, t, t, t], s)],
        ],
        riichi: [true, true, true, true],
        heroHand: st.heroHand,
        hasDrawn: false,
        drawn: null,
        event: null,
        finished: false,
        draws: st.draws,
      );
      await tester.pumpWidget(MaterialApp(home: Scaffold(body: PaifuTableView(paifu: p, state: long, tilted: true))));
      final tiles = find.descendant(of: find.byKey(_plane), matching: find.byType(TileView)).evaluate().map(quad).toList();
      for (var a = 0; a < tiles.length; a++) {
        for (var b = a + 1; b < tiles.length; b++) {
          if (overlap(tiles[a], tiles[b])) bad.add('긴 강: 앞면 ${tiles[a].first} · ${tiles[b].first}');
        }
      }
      for (final e in find.byType(StandingTileBack).evaluate()) {
        final hull = (e.renderObject! as RenderStandingBack).screenHull;
        for (final t in tiles) {
          if (overlap(hull, t)) bad.add('긴 강: 세운 손패 · 앞면 ${t.first}');
        }
      }
      // 넘침 없음.
      expect(tester.takeException(), isNull);
    }
    // ignore: avoid_print
    print('23절: ${_assets().length}판 $steps걸음 · 앞면 패 $faces장 · 가장 긴 강 $maxRiver장 · 겹침 ${bad.length}');
    expect(bad.take(10).toList(), isEmpty);
    expect(tester.takeException(), isNull);
  });

  group('21절 조작 줄 · 판 정보 칸', () {
    List<Paifu> h3List() => [
          for (final f in Directory('assets/paifu_h3').listSync().whereType<File>().where((f) => f.path.endsWith('.json')).toList()
            ..sort((a, b) => a.path.compareTo(b.path)))
            Paifu.fromJson(_json(f.path)),
        ];
    int stepOf(WidgetTester tester) => tester.widget<ReviewMoveStrip>(find.byType(ReviewMoveStrip)).step;
    String textOfKey(WidgetTester tester, String k) => tester.widget<Text>(find.byKey(ValueKey(k))).data!;

    Future<void> pumpWith(WidgetTester tester, Paifu p, {List<Paifu>? siblings, bool tilt = true}) async {
      PaifuTiltStore.resetForTest(defaultOn: tilt);
      tester.view.physicalSize = const Size(1280, 800);
      tester.view.devicePixelRatio = 1;
      addTearDown(tester.view.reset);
      await tester.pumpWidget(MaterialApp(home: PaifuScreen(paifu: p, engineReview: _never, siblings: siblings)));
      await tester.pumpAndSettle();
      await tap(tester, const ValueKey('paifu-summary-start'));
    }

    for (final tilt in [true, false]) {
      testWidgets('국 ◀ ▶: 같은 반장 목록이 있으면 앞뒤 국으로(첫 걸음), 없으면 흐림 — ${tilt ? '켬' : '끔'}', (tester) async {
        final list = h3List();
        final i = list.indexWhere((q) => q.id == 'h3_151410');
        await pumpWith(tester, list[i], siblings: list, tilt: tilt);
        expect(textOfKey(tester, 'paifu-round-name'), list[i].round);
        await tester.sendKeyEvent(LogicalKeyboardKey.arrowRight);
        await tester.pump();
        await tap(tester, const ValueKey('paifu-round-next'));
        expect(textOfKey(tester, 'paifu-round-name'), list[i + 1].round);
        expect(stepOf(tester), 0);
        await tap(tester, const ValueKey('paifu-round-prev'));
        await tap(tester, const ValueKey('paifu-round-prev'));
        expect(textOfKey(tester, 'paifu-round-name'), list[i - 1].round);
        expect(tester.takeException(), isNull);

        // 목록 없음: ◀ ▶ 흐림(누를 수 없음), 국 이름만.
        await tester.pumpWidget(const SizedBox());
        await pumpWith(tester, list[i], tilt: tilt);
        expect(tester.widget<IconButton>(find.byKey(const ValueKey('paifu-round-prev'))).onPressed, isNull);
        expect(tester.widget<IconButton>(find.byKey(const ValueKey('paifu-round-next'))).onPressed, isNull);
        expect(textOfKey(tester, 'paifu-round-name'), list[i].round);
      });
    }

    testWidgets('순 · 걸음 이동, 자동 재생 시작 · 멈춤(가짜 시계, 재생 화면과 같은 1초 간격)', (tester) async {
      final p = Paifu.fromJson(_json('assets/paifu/r19_142013.json'));
      await pumpWith(tester, p);
      final s0 = stepOf(tester);
      await tap(tester, const ValueKey('paifu-step-next'));
      expect(stepOf(tester), s0 + 1);
      await tap(tester, const ValueKey('paifu-step-prev'));
      expect(stepOf(tester), s0);
      // 다음 순(= 큰 "다음" 키) → 순 글이 숫자, 이전 순으로 되돌아감.
      await tap(tester, const ValueKey('paifu-review-go'));
      final s1 = stepOf(tester);
      expect(s1, greaterThan(s0));
      await tap(tester, const ValueKey('paifu-review-go'));
      expect(textOfKey(tester, 'paifu-turn-now'), matches(RegExp(r'^\d+순$')));
      final s2 = stepOf(tester);
      await tap(tester, const ValueKey('paifu-turn-prev'));
      expect(stepOf(tester), lessThan(s2));
      // 자동 재생: 누르면 1초마다 한 걸음, 다시 누르면 멈춤.
      final a = stepOf(tester);
      await tester.tap(find.byKey(const ValueKey('paifu-review-play')));
      await tester.pump();
      await tester.pump(const Duration(milliseconds: 1000));
      await tester.pump(const Duration(milliseconds: 1000));
      expect(stepOf(tester), a + 2);
      await tester.tap(find.byKey(const ValueKey('paifu-review-play')));
      await tester.pump();
      await tester.pump(const Duration(milliseconds: 3000));
      expect(stepOf(tester), a + 2);
      expect(tester.takeException(), isNull);
    });

    testWidgets('판 정보 칸: 4인 · 도라 표시패 + 빈 뒷도라 칸 · 리치봉(공탁 + 리치 수) · 본장', (tester) async {
      final list = h3List();
      final p = list.firstWhere((q) => q.id == 'h3_151410');
      await pumpWith(tester, p);
      expect(textOfKey(tester, 'paifu-info-kind'), '4인');
      final dora = find.descendant(of: find.byKey(const ValueKey('paifu-info-dora')), matching: find.byType(TileView));
      expect(dora, findsNWidgets(p.doraIndicators.length));
      expect(textOfKey(tester, 'paifu-info-honba'), '×${p.honba}');
      // 끝 걸음까지: 리치봉 = 국 시작 공탁 + 그 걸음까지 리치한 자리 수.
      final last = p.states.length - 1;
      while (stepOf(tester) != last) {
        await tester.sendKeyEvent(LogicalKeyboardKey.arrowRight);
        await tester.pump();
      }
      await tester.pumpAndSettle();
      final st = p.states[last];
      expect(textOfKey(tester, 'paifu-info-sticks'), '×${(p.kyotaku ?? 0) + st.riichi.where((r) => r).length}');
      expect(tester.takeException(), isNull);
    });
  });
}
