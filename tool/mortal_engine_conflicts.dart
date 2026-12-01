// Mortal 과 엔진(mahjong-helper 이식)이 엇갈린 차례를 자세히 꺼낸다(2026-12-01, 사용자 "엇갈리는 차례 분석해서 왜 엇갈리는지 추정해봐").
//
//   dart run tool/mortal_engine_conflicts.dart > out.txt
//
// 입력은 tool/mortal_vs_engine.dart 와 같다(test/fixtures/mortal 21판 녹음 + 앱 짝짓기 · 엔진).
// ① 엇갈림(Mortal 이 실제 수를 실수 · 큰 실수로 봤는데 엔진은 실제 수를 최선으로 본 차례) — 차례마다 손패 · 엔진 숫자 · 위험 · Mortal 후보.
// ② 최선이 갈린 차례 전체의 특징 셈(위협 · 위험 비교 · 자패 · 도라 · 샹텐 · 유효패).
import 'dart:convert';
import 'dart:io';

import 'package:mahjong_calc/engine/tile.dart';
import 'package:mahjong_calc/paifu/mortal_review.dart';
import 'package:mahjong_calc/paifu/paifu.dart';
import 'package:mahjong_calc/paifu/paifu_review.dart';
import 'package:mahjong_calc/paifu/tenhou6_export.dart';

void _out(String s) => stdout.add(utf8.encode('$s\n'));

Map<String, dynamic> _json(String path) => jsonDecode(File(path).readAsStringSync(encoding: utf8)) as Map<String, dynamic>;

String _hand(List<int>? c) {
  if (c == null) return '?';
  final b = StringBuffer();
  for (var t = 0; t < 34; t++) {
    for (var k = 0; k < c[t]; k++) {
      b.write(Tiles.toCode(t));
    }
    if (c[t] > 0) b.write(' ');
  }
  return b.toString().trim();
}

String _mh(RankedDiscard? r) => r == null
    ? '(엔진 목록에 없음)'
    : '샹텐 ${r.shanten} · 유효패 ${r.waitsCount} · 개량 뒤 평균 ${r.avgImproveWaitsCount.toStringAsFixed(1)} · 속도 ${r.speedScore.toStringAsFixed(1)}'
        ' · 화료율 ${r.agariRate.toStringAsFixed(1)} · 다마 ${r.damaPoint.round()} · 리치 ${r.riichiPoint.round()}';

int _doraOf(int ind) {
  if (ind >= 27) return ind < 31 ? 27 + (ind - 27 + 1) % 4 : 31 + (ind - 31 + 1) % 3;
  final s = ind ~/ 9, n = ind % 9;
  return s * 9 + (n + 1) % 9;
}

void main() {
  final files = Directory('test/fixtures/mortal').listSync().whereType<File>().map((f) => f.path).toList()..sort();
  var nDiff = 0, diffThreat = 0, mortalSaferUnderThreat = 0, engineSaferUnderThreat = 0;
  var mortalKeepsHonorEngineCutsHonor = 0, mortalCutsHonor = 0, engineCutsHonor = 0;
  var mortalLowerUkeire = 0, sameShanten = 0, mortalKeepsDora = 0, mortalCutsDora = 0, backward = 0;
  var earlyDiff = 0;
  final conflicts = <String>[];
  for (final f in files) {
    final name = f.replaceAll('\\', '/').split('/').last.replaceAll('.json', '');
    if (name.startsWith('k')) continue;
    final j = _json(f);
    final p = Paifu.fromJson(_json(j['paifu'] as String));
    final resp = MortalResponse.fromJson(j['response'] as Map<String, dynamic>)!;
    final g = mortalGameOf(p, toTenhou6(p), resp);
    if (!g.usable) continue;
    final dora = {for (final d in p.doraIndicators) _doraOf(d.tile)};
    final r = attachMortal(reviewPaifu(p, withEngine: true), g);
    for (final t in r.turns) {
      final mt = t.mortal;
      if (mt == null || mt.guessed || t.mhBest == null || t.mh == null) continue;
      MortalMove? pick;
      for (final m in mt.moves) {
        if (paifuTileOfMjai(m.decision.actual) != null) pick = m;
      }
      if (pick == null || pick.grade == MortalGrade.forced) continue;
      final best = paifuTileOfMjai(pick.decision.best);
      if (best == null) continue;
      final mb = best.tile, eb = t.mhBest!, act = t.discard.tile;
      RankedDiscard? mhOf(int k) {
        for (final x in t.mh!) {
          if (x.tile == k) return x;
        }
        return null;
      }

      if (mb != eb) {
        nDiff++;
        if (t.turn <= 6) earlyDiff++;
        final rm = mhOf(mb), re = mhOf(eb);
        if (rm != null && re != null) {
          if (rm.shanten == re.shanten) sameShanten++;
          if (rm.waitsCount < re.waitsCount) mortalLowerUkeire++;
        }
        if (t.mhRecommendBackward == true) backward++;
        if (eb >= 27 && mb < 27) mortalKeepsHonorEngineCutsHonor++;
        if (mb >= 27) mortalCutsHonor++;
        if (eb >= 27) engineCutsHonor++;
        if (dora.contains(eb)) mortalKeepsDora++;
        if (dora.contains(mb)) mortalCutsDora++;
        if (t.riskByKind != null && t.riskSeats.isNotEmpty) {
          diffThreat++;
          final a = t.riskByKind![mb], b = t.riskByKind![eb];
          if (a != null && b != null) {
            if (a < b) mortalSaferUnderThreat++;
            if (b < a) engineSaferUnderThreat++;
          }
        }
      }
      final bad = pick.grade == MortalGrade.mistake || pick.grade == MortalGrade.blunder;
      if (bad && act == eb) {
        final d = pick.decision;
        final sb = StringBuffer()
          ..writeln('■ $name ${t.turn}순 · ${p.title} · hero 자리 ${p.hero} · 도라 표시패 ${p.doraIndicators.map((x) => x.code).join(',')} · 울기 ${t.melds} · 버림 전 샹텐 ${t.shantenBefore}')
          ..writeln('  손패(버리기 전): ${_hand(t.before)} · 뽑은 패 ${t.drawn?.code ?? '?'}')
          ..writeln('  실제 = 엔진 최선: ${t.discard.code} → ${_mh(mhOf(act))}')
          ..writeln('  Mortal 최선: ${best.code} → ${_mh(mhOf(mb))}')
          ..writeln('  Mortal ${d.grade.name} · Δ ${d.delta?.toStringAsFixed(2)} · 실제 수 순위 ${d.rank}/${d.nLegal} · 후보 ${d.top.map((o) => '${o.action} ${o.q.toStringAsFixed(2)}').join(' / ')}')
          ..writeln('  엔진 후퇴 권장 ${t.mhRecommendBackward} · 위협 자리 ${t.riskSeats}'
              '${t.riskByKind == null ? '' : ' · 위험(%) 실제 ${t.riskByKind![act]?.toStringAsFixed(1)} · Mortal 패 ${t.riskByKind![mb]?.toStringAsFixed(1)} · 가장 안전 ${t.minRiskTile == null ? '-' : Tiles.toCode(t.minRiskTile!)}'}');
        conflicts.add(sb.toString());
      }
    }
  }
  _out('① 엇갈림 ${conflicts.length}차례');
  for (final c in conflicts) {
    _out(c);
  }
  _out('② 최선이 갈린 차례 $nDiff(6순 이하 $earlyDiff)');
  _out('  둘 다 엔진 목록에 있는 것 중 같은 샹텐 $sameShanten · Mortal 패가 유효패가 더 적음 $mortalLowerUkeire');
  _out('  엔진은 자패를 버리고 Mortal 은 수패 $mortalKeepsHonorEngineCutsHonor · Mortal 이 자패를 버림 $mortalCutsHonor · 엔진이 자패를 버림 $engineCutsHonor');
  _out('  엔진 최선이 도라(= Mortal 은 도라를 남김) $mortalKeepsDora · Mortal 최선이 도라 $mortalCutsDora · 엔진 후퇴 권장 $backward');
  _out('  위협 있는 차례 $diffThreat 중 Mortal 패가 더 안전 $mortalSaferUnderThreat · 엔진 패가 더 안전 $engineSaferUnderThreat');
}
