// 앱 클라이언트(MortalReviewClient)로 판독 서버 Mortal 등급(`POST /v2/review/mortal`)을 불러 짝짓기 · 등급 셈을 찍는다
// (설계서 docs/mortal_review_design_1201.md 11절 5 — 노트북에서 띄운 2단계 worktree 서버 확인용).
//
//   dart run tool/mortal_review_try.dart <base url> <키 파일> [패보.json …] [--record <폴더>] [-v]
//
// 패보를 안 주면 assets/paifu · assets/paifu_h3 의 모든 판. 키 파일은 첫 줄이 키(ALLOW_NO_AUTH 서버면 아무 글).
// 판마다 상태 · 결정 수 · 붙은 곳(차례 / 남의 버림 / 쯔모 화료) · 못 짝지음 · 실제 수 다름 · 갈림 · 앱 등급 셈을, 끝에 합계를
// stdout(UTF-8)에. --record 면 판마다 요청 · 응답을 <폴더>/<파일 이름>.json 으로 남긴다(test/fixtures/mortal 녹음용).
// -v 면 결정마다 한 줄. 종료 코드: 모든 ok 판이 못 짝지은 결정 0 · 실제 수 다름 0 이면 0, 아니면 1, 쓰는 법이 틀리면 64.
// 운영 주소에 쓰면 요청 제한(분당 10)을 깎는다 — 개발 서버(MORTAL_RATE_* 를 넉넉히)에 쓴다.
import 'dart:convert';
import 'dart:io';

import 'package:mahjong_calc/paifu/paifu.dart';
import 'package:mahjong_calc/paifu/paifu_review.dart' show ReviewGrade;
import 'package:mahjong_calc/paifu/tenhou6_export.dart';
import 'package:mahjong_calc/services/mortal_review_client.dart';

void _out(String s) => stdout.add(utf8.encode('$s\n'));

Future<void> main(List<String> argv) async {
  final args = [...argv];
  String? record;
  final ri = args.indexOf('--record');
  if (ri >= 0) {
    if (ri + 1 >= args.length) {
      stderr.writeln('--record 뒤에 폴더');
      exitCode = 64;
      return;
    }
    record = args[ri + 1];
    args.removeRange(ri, ri + 2);
  }
  final verbose = args.remove('-v');
  if (args.length < 2) {
    stderr.writeln('쓰는 법: dart run tool/mortal_review_try.dart <base url> <키 파일> [패보.json …] [--record <폴더>] [-v]');
    exitCode = 64;
    return;
  }
  final baseUrl = args[0];
  final key = File(args[1]).readAsLinesSync().first.trim();
  var files = args.sublist(2);
  if (files.isEmpty) {
    files = [
      for (final d in ['assets/paifu', 'assets/paifu_h3'])
        ...(Directory(d).listSync().whereType<File>().map((f) => f.path).where((p) => p.endsWith('.json')).toList()..sort()),
    ];
  }
  if (record != null) Directory(record).createSync(recursive: true);
  final client = MortalReviewClient(baseUrl: baseUrl, apiKey: key);
  var games = 0, ok = 0, decisions = 0, unmatched = 0, mismatch = 0, ambiguous = 0, resolved = 0;
  var problems = 0, turnsMissing = 0;
  final ms = <int>[];
  final tot = <String, int>{};
  var bad = false;
  try {
    for (final path in files) {
      final name = path.replaceAll('\\', '/').split('/').last.replaceAll('.json', '');
      final p = Paifu.fromJson(jsonDecode(File(path).readAsStringSync(encoding: utf8)) as Map<String, dynamic>);
      final Tenhou6Export ex;
      try {
        ex = toTenhou6(p);
      } on Tenhou6ExportError catch (e) {
        _out('$name: 내보내기 거절(서버에 안 보냄) — ${e.message}');
        continue;
      }
      games++;
      final sw = Stopwatch()..start();
      MortalResponse r;
      try {
        r = await client.review(tenhou6: ex.json, hero: ex.heroIndex);
      } on MortalReviewException catch (e) {
        _out('$name: 실패 ${e.kind.name} · ${e.message} · HTTP ${e.statusCode} · retryAfter ${e.retryAfter?.inSeconds}');
        bad = true;
        continue;
      }
      ms.add(sw.elapsedMilliseconds);
      if (record != null) {
        File('$record/$name.json').writeAsStringSync(
            '${jsonEncode({'paifu': path.replaceAll('\\', '/'), 'request': mortalRequestBody(ex), 'response': r.raw})}\n');
      }
      if (r.status != MortalStatus.ok) {
        _out('$name: ${r.status.name} — ${r.reason}');
        continue;
      }
      ok++;
      final g = mortalGameOf(p, ex, r);
      final m = g.match!;
      decisions += r.decisions.length;
      unmatched += m.unmatched;
      mismatch += m.actualMismatch;
      ambiguous += m.ambiguous;
      resolved += m.resolved;
      problems += m.problems.length;
      turnsMissing += m.problems.where((x) => x.contains('Mortal 결정이 없음')).length;
      if (m.unmatched > 0 || m.actualMismatch > 0 || m.problems.isNotEmpty) bad = true;
      int kind(MortalMoveKind k) => g.moves.where((x) => x.kind == k).length;
      final counts = [for (final gr in ReviewGradeNames.order) '${gr.$2} ${g.gradeCount(gr.$1)}'].join(' · ');
      for (final gr in ReviewGradeNames.order) {
        tot[gr.$2] = (tot[gr.$2] ?? 0) + g.gradeCount(gr.$1);
      }
      tot['규칙 위반'] = (tot['규칙 위반'] ?? 0) + g.ruleViolationCount;
      tot['리치 중'] = (tot['리치 중'] ?? 0) + g.forcedCount;
      tot['짐작 손패'] = (tot['짐작 손패'] ?? 0) + g.guessedCount;
      _out('$name: ok · 결정 ${r.decisions.length}(차례 ${kind(MortalMoveKind.turn)} · 남의 버림 ${kind(MortalMoveKind.call)} · '
          '쯔모 화료 ${kind(MortalMoveKind.end)}) · 못 짝지음 ${m.unmatched} · 실제 수 다름 ${m.actualMismatch} · 갈림 ${m.ambiguous} · '
          '등급 $counts · 규칙 위반 ${g.ruleViolationCount} · 리치 중 ${g.forcedCount} · 짐작 ${g.guessedCount} · '
          '남의 버림 다름 ${g.callDiffs.length} · ${sw.elapsedMilliseconds}ms');
      for (final x in m.problems) {
        _out('  문제: $x');
      }
      if (verbose) {
        for (final mv in g.moves) {
          final d = mv.decision;
          _out('  ${d.n} ${d.trigger} → ${d.actual} (패보 ${mv.expected}) · 최선 ${d.best} · ${d.grade.name} · '
              '${mv.kind.name} #${mv.eventIndex + 1}${mv.guessed ? ' · 짐작' : ''}');
        }
      }
    }
  } finally {
    client.close();
  }
  ms.sort();
  String sec(int v) => (v / 1000).toStringAsFixed(2);
  final timing = ms.isEmpty
      ? ''
      : ' · 왕복 중앙 ${sec(ms[ms.length ~/ 2])} / p90 ${sec(ms[((ms.length - 1) * 0.9).round()])} / 최대 ${sec(ms.last)}초';
  _out('합계: 판 $games(ok $ok) · 결정 $decisions · 못 짝지음 $unmatched · 실제 수 다름 $mismatch · '
      '같은 글 후보 여럿 $resolved(hero 손패로 낼 수 있던 울기로 가름, 그래도 갈림 $ambiguous) · '
      '문제 $problems(결정 없는 차례 $turnsMissing)$timing');
  _out('등급 셈(짐작 · 강제 · 규칙 위반 뺌): ${tot.entries.map((e) => '${e.key} ${e.value}').join(' · ')}');
  exitCode = bad ? 1 : 0;
}

/// 등급 이름(찍기용).
class ReviewGradeNames {
  static const order = [
    (ReviewGrade.best, '최선'),
    (ReviewGrade.good, '좋음'),
    (ReviewGrade.inaccuracy, '부정확'),
    (ReviewGrade.mistake, '실수'),
    (ReviewGrade.blunder, '큰 실수'),
  ];
}
