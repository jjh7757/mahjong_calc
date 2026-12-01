// 사실표 4(`options[j].value`, docs/review_agent_value_design_1124.md 2절)의 크기 · 개수 보고.
//
//   dart run tool/agent_value_size.dart [패보 폴더 …]   (기본: assets/paifu assets/paifu_h3)
//
// 판마다 엔진 리뷰(`reviewPaifu(withEngine: true)` — 앱이 사실표를 만드는 길과 같음)로 사실표 4 를 만들고
// 텐파이 후보 수(버린 뒤 샹텐 0 인 후보, 모든 차례 합) · value 가 붙은 후보 수 · 압축 JSON 크기 · gzip 크기를 낸다.
// 판 3 크기는 같은 사실표에서 value 칸을 빼고 version 을 3 으로 둔 것(판 3 과 판 4 는 value 칸만 다르다).
// 화면 없이 도는 순수 Dart. 출력은 stdout 표(탭 구분).
import 'dart:convert';
import 'dart:io';

import 'package:mahjong_calc/paifu/agent_facts.dart';
import 'package:mahjong_calc/paifu/paifu.dart';
import 'package:mahjong_calc/paifu/paifu_review.dart';

/// 판 4 사실표 → 판 3 꼴(value 칸 빼고 version 3).
Map<String, dynamic> asV3(Map<String, dynamic> f) {
  final g = jsonDecode(jsonEncode(f)) as Map<String, dynamic>;
  g['version'] = 3;
  for (final t in (g['turns'] as List).cast<Map<String, dynamic>>()) {
    for (final o in (t['options'] as List).cast<Map<String, dynamic>>()) {
      o.remove('value');
    }
  }
  return g;
}

void main(List<String> argv) {
  final dirs = argv.isEmpty ? ['assets/paifu', 'assets/paifu_h3'] : argv;
  stdout.writeln(['판', '텐파이 후보', 'value', '판4 JSON', '판4 gzip', '판3 JSON', '판3 gzip', 'JSON 차', 'gzip 차'].join('\t'));
  var maxGz = 0;
  for (final d in dirs) {
    final files = [
      for (final f in Directory(d).listSync().whereType<File>())
        if (f.path.endsWith('.json')) f,
    ]..sort((a, b) => a.path.compareTo(b.path));
    for (final file in files) {
      final p = Paifu.fromJson(jsonDecode(file.readAsStringSync(encoding: utf8)) as Map<String, dynamic>);
      final f = agentFacts(p, reviewPaifu(p, withEngine: true));
      var tenpai = 0, valued = 0;
      for (final t in (f['turns'] as List).cast<Map<String, dynamic>>()) {
        for (final o in (t['options'] as List).cast<Map<String, dynamic>>()) {
          if (o['shanten'] == 0) tenpai++;
          if (o.containsKey('value')) valued++;
        }
      }
      final j4 = utf8.encode(jsonEncode(f)), j3 = utf8.encode(jsonEncode(asV3(f)));
      final g4 = gzip.encode(j4).length, g3 = gzip.encode(j3).length;
      if (g4 > maxGz) maxGz = g4;
      final name = file.uri.pathSegments.last.replaceAll('.json', '');
      stdout.writeln([name, tenpai, valued, j4.length, g4, j3.length, g3, j4.length - j3.length, g4 - g3].join('\t'));
    }
  }
  stdout.writeln('가장 큰 판 4 gzip: $maxGz bytes (60KB = ${60 * 1024})');
}
