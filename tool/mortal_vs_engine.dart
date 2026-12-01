// Mortal(딥러닝) 최선과 mahjong-helper 이식 엔진 최선(`TurnReview.mhBest`)이 같은 차례에서 얼마나 같은가(2026-12-01).
//
//   dart run tool/mortal_vs_engine.dart [-v]
//
// 입력: test/fixtures/mortal/*.json(21판 녹음 응답, 깡 시험 판 k* 는 뺌) — 앱 짝짓기(mortalGameOf · attachMortal)로 차례에 붙인다.
// 비교 대상: hero 버림 차례 중 짐작 손패가 아니고, 엔진 값(mhBest)이 있고, Mortal 의 "버릴 패 고르기" 결정이 있는 차례.
// 리치 차례는 리치 선언 결정이 아니라 그 뒤 버릴 패 결정을 쓴다(엔진은 리치 여부를 판단하지 않음). 합법수 1개(강제)는 뺀다.
// 패는 종류(0~33)로만 견준다(적5 · 보통 5 구분 안 함).
import 'dart:convert';
import 'dart:io';

import 'package:mahjong_calc/engine/tile.dart';
import 'package:mahjong_calc/paifu/mortal_review.dart';
import 'package:mahjong_calc/paifu/paifu.dart';
import 'package:mahjong_calc/paifu/paifu_review.dart';
import 'package:mahjong_calc/paifu/tenhou6_export.dart';

void _out(String s) => stdout.add(utf8.encode('$s\n'));

Map<String, dynamic> _json(String path) => jsonDecode(File(path).readAsStringSync(encoding: utf8)) as Map<String, dynamic>;

void main(List<String> argv) {
  final verbose = argv.contains('-v');
  final files = Directory('test/fixtures/mortal').listSync().whereType<File>().map((f) => f.path).toList()..sort();
  var total = 0, same = 0, mortalNonDiscard = 0, games = 0;
  var backN = 0, backFollowed = 0;
  var threatN = 0, threatSame = 0, calmN = 0, calmSame = 0;
  var playerMortal = 0, playerEngine = 0;
  var badN = 0, badEngineOk = 0, badEngineOkThreat = 0, badEngineOkHonor = 0;
  final byMortalGrade = <String, List<int>>{};
  final diffs = <String>[];
  for (final f in files) {
    final name = f.replaceAll('\\', '/').split('/').last.replaceAll('.json', '');
    if (name.startsWith('k')) continue;
    final j = _json(f);
    final p = Paifu.fromJson(_json(j['paifu'] as String));
    final resp = MortalResponse.fromJson(j['response'] as Map<String, dynamic>)!;
    final ex = toTenhou6(p);
    final g = mortalGameOf(p, ex, resp);
    if (!g.usable) {
      _out('$name: Mortal 쓸 수 없음 — ${g.status.name}');
      continue;
    }
    games++;
    final r = attachMortal(reviewPaifu(p, withEngine: true), g);
    for (final t in r.turns) {
      final mt = t.mortal;
      if (mt == null || mt.guessed || t.mhBest == null) continue;
      // 버릴 패 고르기 결정: 실제 수가 패인 결정 중 마지막
      MortalMove? pick;
      for (final m in mt.moves) {
        if (paifuTileOfMjai(m.decision.actual) != null) pick = m;
      }
      if (pick == null || pick.grade == MortalGrade.forced) continue;
      final bestTile = paifuTileOfMjai(pick.decision.best);
      total++;
      final actualKind = t.discard.tile;
      if (bestTile == null) {
        mortalNonDiscard++;
        diffs.add('$name ${t.turn}순: Mortal 최선이 버림 아님(${pick.decision.best}) · 엔진 ${Tiles.toCode(t.mhBest!)} · 실제 ${t.discard.code}');
        continue;
      }
      final eq = bestTile.tile == t.mhBest;
      if (eq) same++;
      final gk = pick.grade.name;
      (byMortalGrade[gk] ??= [0, 0])[0]++;
      if (eq) byMortalGrade[gk]![1]++;
      if (t.riskSeats.isNotEmpty) {
        threatN++;
        if (eq) threatSame++;
      } else {
        calmN++;
        if (eq) calmSame++;
      }
      if (t.mhRecommendBackward == true) {
        backN++;
        if (eq) backFollowed++;
      }
      if (actualKind == bestTile.tile) playerMortal++;
      if (actualKind == t.mhBest) playerEngine++;
      if (pick.grade == MortalGrade.mistake || pick.grade == MortalGrade.blunder) {
        badN++;
        if (actualKind == t.mhBest) {
          badEngineOk++;
          if (t.riskSeats.isNotEmpty) badEngineOkThreat++;
          if (const {27, 28, 29, 30, 31, 32, 33}.contains(actualKind)) badEngineOkHonor++;
        }
      }
      if (!eq) {
        diffs.add('$name ${t.turn}순: 실제 ${t.discard.code} · Mortal ${bestTile.code}(${pick.grade.name}) · 엔진 ${Tiles.toCode(t.mhBest!)}'
            '${t.mhRecommendBackward == true ? ' · 엔진 후퇴 권장' : ''}${t.riskSeats.isNotEmpty ? ' · 위협 있음' : ''}');
      }
    }
  }
  String pct(int a, int b) => b == 0 ? '-' : '${(100 * a / b).toStringAsFixed(1)}%';
  _out('판 $games · 비교한 차례 $total');
  _out('최선이 같음: $same / $total (${pct(same, total)}) · Mortal 최선이 버림이 아닌 차례 $mortalNonDiscard');
  _out('위협(남의 리치 · 울기) 있는 차례: $threatSame / $threatN (${pct(threatSame, threatN)}) · 없는 차례: $calmSame / $calmN (${pct(calmSame, calmN)})');
  _out('엔진 "샹텐 후퇴 권장" 차례: $backN 중 Mortal 도 같은 패 $backFollowed');
  _out('실제로 둔 패와 같음: Mortal $playerMortal / $total (${pct(playerMortal, total)}) · 엔진 $playerEngine / $total (${pct(playerEngine, total)})');
  _out('Mortal 이 실수 · 큰 실수라 한 차례 $badN 중 엔진은 실제 수를 최선으로 봄 $badEngineOk(그중 위협 있음 $badEngineOkThreat · 버린 패가 자패 $badEngineOkHonor)');
  _out('실제 수의 Mortal 등급별(같음/차례):${byMortalGrade.entries.map((e) => '${e.key} ${e.value[1]}/${e.value[0]}').join(' · ')}');
  if (verbose) {
    _out('--- 갈린 차례 ${diffs.length}');
    for (final d in diffs) {
      _out('  $d');
    }
  }
}
