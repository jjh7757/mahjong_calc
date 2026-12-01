// Mortal 등급 서버 호출(lib/services/mortal_review_client.dart) — 오류 종류 · 응답 읽기 · 같은 패보 다시 부르지 않기.
// 네트워크는 쓰지 않는다(package:http/testing.dart MockClient). 응답 본문은 녹음 파일 test/fixtures/mortal/*.json.
import 'dart:async';
import 'dart:convert';
import 'dart:io';

import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:mahjong_calc/paifu/paifu.dart';
import 'package:mahjong_calc/services/mortal_review_client.dart';

Map<String, dynamic> _json(String path) => jsonDecode(File(path).readAsStringSync(encoding: utf8)) as Map<String, dynamic>;

void main() {
  final rec = _json('test/fixtures/mortal/h3_151410.json');
  final paifu = Paifu.fromJson(_json(rec['paifu'] as String));
  final okBody = jsonEncode(rec['response']);

  MortalReviewClient client(http.Response Function(http.Request) h, {String key = 'k'}) =>
      MortalReviewClient(baseUrl: 'http://srv', apiKey: key, httpClient: MockClient((r) async => h(r)));

  Future<MortalReviewException> fails(MortalReviewClient c) async {
    try {
      await c.review(tenhou6: (rec['request'] as Map)['tenhou6'] as Map<String, dynamic>, hero: 1);
    } on MortalReviewException catch (e) {
      return e;
    }
    fail('실패해야 함');
  }

  setUp(MortalReviewService.clearCache);

  test('보내는 것: 주소 · 키 · 본문 {"tenhou6", "hero"}', () async {
    late http.Request seen;
    final c = client((r) {
      seen = r;
      return http.Response.bytes(utf8.encode(okBody), 200);
    });
    final req = rec['request'] as Map<String, dynamic>;
    final r = await c.review(tenhou6: req['tenhou6'] as Map<String, dynamic>, hero: req['hero'] as int);
    expect(seen.url.toString(), 'http://srv/v2/review/mortal');
    expect(seen.method, 'POST');
    expect(seen.headers['X-Api-Key'], 'k');
    expect(jsonDecode(seen.body), req);
    expect(r.status, MortalStatus.ok);
    expect(r.decisions.length, (rec['response']['decisions'] as List).length);
  });

  test('키가 없으면 보내지 않음', () async {
    var calls = 0;
    final e = await fails(client((r) {
      calls++;
      return http.Response('', 200);
    }, key: ''));
    expect(e.kind, MortalReviewError.notConfigured);
    expect(calls, 0);
  });

  test('본문이 32KB 를 넘으면 보내지 않음', () async {
    var calls = 0;
    final c = client((r) {
      calls++;
      return http.Response('', 200);
    });
    try {
      await c.review(tenhou6: {'log': 'x' * (40 * 1024)}, hero: 0);
      fail('실패해야 함');
    } on MortalReviewException catch (e) {
      expect(e.kind, MortalReviewError.tooLarge);
    }
    expect(calls, 0);
  });

  group('HTTP 오류', () {
    for (final (code, kind, retry) in [
      (401, MortalReviewError.auth, false),
      (404, MortalReviewError.notFound, false),
      (413, MortalReviewError.tooLarge, false),
      (422, MortalReviewError.badRequest, false),
      (503, MortalReviewError.unavailable, true),
      (500, MortalReviewError.server, true),
    ]) {
      test('$code', () async {
        final e = await fails(client((r) => http.Response('{"detail":"x"}', code)));
        expect(e.kind, kind);
        expect(e.statusCode, code);
        expect(e.retryable, retry);
      });
    }

    test('429 + Retry-After', () async {
      final e = await fails(client((r) => http.Response('', 429, headers: {'retry-after': '7'})));
      expect(e.kind, MortalReviewError.rateLimited);
      expect(e.retryAfter, const Duration(seconds: 7));
      expect(e.message, contains('7초'));
      expect(e.retryable, isTrue);
    });

    test('잘못된 답(JSON 아님 · 모양 틀림)', () async {
      expect((await fails(client((r) => http.Response('not json', 200)))).kind, MortalReviewError.badResponse);
      expect((await fails(client((r) => http.Response('{"status":"ok","decisions":[]}', 200)))).kind,
          MortalReviewError.badResponse);
      expect((await fails(client((r) => http.Response('[1]', 200)))).kind, MortalReviewError.badResponse);
    });
  });

  test('네트워크 · 시간 초과', () async {
    final down = MortalReviewClient(
        baseUrl: 'http://srv', apiKey: 'k', httpClient: MockClient((r) async => throw http.ClientException('down')));
    expect((await fails(down)).kind, MortalReviewError.network);
    final slow = MortalReviewClient(
        baseUrl: 'http://srv',
        apiKey: 'k',
        timeout: const Duration(milliseconds: 20),
        httpClient: MockClient((r) => Completer<http.Response>().future));
    final e = await fails(slow);
    expect(e.kind, MortalReviewError.timeout);
    expect(e.retryable, isTrue);
  });

  test('dora_unknown · unsupported 는 오류가 아니라 상태', () async {
    for (final s in ['dora_unknown', 'unsupported']) {
      final c = client((r) => http.Response.bytes(utf8.encode(jsonEncode({'status': s, 'reason': '까닭', 'decisions': [], 'counts': {}})), 200));
      final r = await c.review(tenhou6: {}, hero: 0);
      expect(r.status.name, s == 'dora_unknown' ? 'doraUnknown' : 'unsupported');
      expect(r.reason, '까닭');
    }
  });

  group('MortalReviewService', () {
    test('같은 패보는 서버를 한 번만 부르고(메모리), 결과는 짝지어 돌려준다', () async {
      var calls = 0;
      final svc = MortalReviewService(client((r) {
        calls++;
        return http.Response.bytes(utf8.encode(okBody), 200);
      }));
      final a = await svc.review(paifu);
      final b = await svc.review(paifu);
      expect(calls, 1);
      expect(MortalReviewService.cacheSize, 1);
      expect(a.usable, isTrue);
      expect(b.moves.length, a.moves.length);
      expect(a.ruleViolationCount, 1);
    });

    test('실패는 두지 않음 — 다시 부르면 서버로', () async {
      var calls = 0;
      final svc = MortalReviewService(client((r) {
        calls++;
        return calls == 1 ? http.Response('', 503) : http.Response.bytes(utf8.encode(okBody), 200);
      }));
      await expectLater(svc.review(paifu), throwsA(isA<MortalReviewException>()));
      final g = await svc.review(paifu);
      expect(calls, 2);
      expect(g.usable, isTrue);
    });

    test('손패 없는 패보(r20)는 내보내기 실패 — 서버에 보내지 않음', () async {
      var calls = 0;
      final svc = MortalReviewService(client((r) {
        calls++;
        return http.Response('', 200);
      }));
      final r20 = Paifu.fromJson(_json('assets/paifu/r20_143236.json'));
      try {
        await svc.review(r20);
        fail('실패해야 함');
      } on MortalReviewException catch (e) {
        expect(e.kind, MortalReviewError.export);
        expect(e.retryable, isFalse);
      }
      expect(calls, 0);
    });
  });
}
