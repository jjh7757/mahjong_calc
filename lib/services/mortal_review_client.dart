/// 패보 리뷰 등급 서버 호출(`POST /v2/review/mortal`, 판독 서버의 Mortal-S42): 패보 한 국(tenhou6) + hero → 결정별 등급.
///
/// 규격은 `docs/mortal_review_design_1201.md` 10절(서버 입출력) · 11절(앱 연결). 서버는 mahjong-recognizer
/// `app/mortal_review.py` · `app/main.py` `review_mortal`. 주소 · 키는 [ReviewConfig] 그대로(따로 주지 않으면 판독 서버와 같은 곳).
/// 웹 빌드와 `dart run` 둘 다에서 돌아야 해서 `dart:io` · Flutter 를 쓰지 않는다([ReviewAskClient] 와 같은 꼴).
library;

import 'dart:async';
import 'dart:convert';

import 'package:http/http.dart' as http;

import '../paifu/mortal_review.dart';
import '../paifu/paifu.dart';
import '../paifu/tenhou6_export.dart';
import 'review_ask_client.dart' show ReviewConfig;

export '../paifu/mortal_review.dart';

/// 서버 본문 상한(`mortal_review.MAX_REQUEST_BYTES`, 32KB). 넘으면 보내지 않는다.
const mortalMaxRequestBytes = 32 * 1024;

enum MortalReviewError {
  notConfigured,

  /// 패보를 tenhou6 로 내보내지 못함(서버에 보내지 않음).
  export,
  network,
  timeout,
  auth,

  /// 404 — 이 서버에는 Mortal 라우트가 없음(운영 배포 전 등).
  notFound,
  tooLarge,
  badRequest,
  rateLimited,

  /// 503 — 서버에 Mortal 런타임이 없음.
  unavailable,
  server,
  badResponse,
}

/// Mortal 리뷰 실패. [message] 는 화면에 그대로 보일 한 줄.
class MortalReviewException implements Exception {
  final MortalReviewError kind;
  final String message;

  /// 429 의 `Retry-After`(초). 없거나 숫자가 아니면 null.
  final Duration? retryAfter;

  /// 서버가 답한 HTTP 상태(서버까지 못 갔으면 null).
  final int? statusCode;

  const MortalReviewException(this.kind, this.message, {this.retryAfter, this.statusCode});

  /// 다시 불러오기로 나아질 수 있는 실패인가(네트워크 · 시간 초과 · 429 · 5xx).
  bool get retryable => const {
        MortalReviewError.network,
        MortalReviewError.timeout,
        MortalReviewError.rateLimited,
        MortalReviewError.unavailable,
        MortalReviewError.server,
      }.contains(kind);

  @override
  String toString() => message;
}

/// 요청 본문(설계서 11절 1): 남의 쯔모기리 모름은 tedashi 가정(`toTenhou6` 기본값, 1 · 2단계와 같음).
Map<String, dynamic> mortalRequestBody(Tenhou6Export ex) => {'tenhou6': ex.json, 'hero': ex.heroIndex};

/// `POST /v2/review/mortal` 를 부른다. 시험에서는 [httpClient] 로 가짜를 넣는다.
class MortalReviewClient {
  final String baseUrl;
  final String apiKey;

  /// 응답 본문까지 통째로의 시간 제한. 서버 한 판 1초 안팎(ARM 0.45초, metrics 16-20) + 줄 서기 여유.
  final Duration timeout;
  final http.Client _http;

  MortalReviewClient({
    this.baseUrl = ReviewConfig.baseUrl,
    this.apiKey = ReviewConfig.apiKey,
    this.timeout = const Duration(seconds: 30),
    http.Client? httpClient,
  }) : _http = httpClient ?? http.Client();

  /// tenhou6 한 국 + 천봉 hero 자리 → 서버 응답. 실패는 전부 [MortalReviewException].
  Future<MortalResponse> review({required Map<String, dynamic> tenhou6, required int hero}) async {
    if (apiKey.isEmpty) {
      throw const MortalReviewException(MortalReviewError.notConfigured, '이 빌드에는 서버 키가 없어 Mortal 등급을 받을 수 없습니다.');
    }
    final bytes = utf8.encode(jsonEncode({'tenhou6': tenhou6, 'hero': hero}));
    if (bytes.length > mortalMaxRequestBytes) {
      throw const MortalReviewException(MortalReviewError.tooLarge, '패보가 너무 커서 보낼 수 없습니다.');
    }
    final http.Response res;
    try {
      res = await _http
          .post(
            Uri.parse('$baseUrl/v2/review/mortal'),
            headers: {'Content-Type': 'application/json; charset=utf-8', 'X-Api-Key': apiKey},
            body: bytes,
          )
          .timeout(timeout);
    } on TimeoutException {
      throw MortalReviewException(MortalReviewError.timeout, '응답이 없습니다(${timeout.inSeconds}초).');
    } on http.ClientException {
      throw const MortalReviewException(MortalReviewError.network, '서버에 연결할 수 없습니다.');
    } on Exception {
      // dart:io 를 안 써서 이름으로 못 잡는 연결 오류(TLS 등).
      throw const MortalReviewException(MortalReviewError.network, '서버에 연결할 수 없습니다.');
    }
    return parse(res);
  }

  /// 응답 → 값(시험에서 바로 부른다).
  static MortalResponse parse(http.Response res) {
    final code = res.statusCode;
    switch (code) {
      case 200:
        break;
      case 401:
        throw const MortalReviewException(MortalReviewError.auth, 'API 키가 맞지 않습니다.', statusCode: 401);
      case 404:
        throw const MortalReviewException(MortalReviewError.notFound, '이 서버에는 Mortal 등급 기능이 없습니다.', statusCode: 404);
      case 413:
        throw const MortalReviewException(MortalReviewError.tooLarge, '패보가 너무 커서 서버가 받지 않았습니다.', statusCode: 413);
      case 422:
        throw const MortalReviewException(MortalReviewError.badRequest, '서버가 패보를 받지 못했습니다(규격 밖).', statusCode: 422);
      case 429:
        final s = int.tryParse((res.headers['retry-after'] ?? '').trim());
        final after = s != null && s >= 0 ? Duration(seconds: s) : null;
        final when = after == null ? '잠시 뒤에' : '$s초 뒤에';
        throw MortalReviewException(MortalReviewError.rateLimited, '요청이 많습니다. $when 다시 시도하세요.',
            retryAfter: after, statusCode: 429);
      case 503:
        throw const MortalReviewException(MortalReviewError.unavailable, '서버에 Mortal 이 준비되어 있지 않습니다.', statusCode: 503);
      default:
        throw MortalReviewException(MortalReviewError.server, 'Mortal 등급 실패 (HTTP $code)', statusCode: code);
    }
    const bad = MortalReviewException(MortalReviewError.badResponse, '서버 응답을 읽지 못했습니다.', statusCode: 200);
    final Object? j;
    try {
      j = jsonDecode(utf8.decode(res.bodyBytes));
    } on FormatException {
      throw bad;
    }
    if (j is! Map<String, dynamic>) throw bad;
    return MortalResponse.fromJson(j) ?? (throw bad);
  }

  void close() => _http.close();
}

/// 패보 한 판 → Mortal 결과를 내는 함수(재생 화면이 받는다 — 시험에서 바꿔 끼움).
typedef MortalReviewer = Future<MortalGame> Function(Paifu p);

/// 패보 → tenhou6 → 서버 → 짝짓기. 같은 패보(같은 tenhou6 · hero)면 메모리에 둔 결과를 쓴다(다시 열 때 서버를 또 부르지 않음).
/// 서버가 판을 받아 준 답(ok · dora_unknown · unsupported)만 둔다 — 실패는 두지 않아 다시 불러오기가 서버를 부른다.
class MortalReviewService {
  final MortalReviewClient client;
  MortalReviewService(this.client);

  /// 열쇠 = hero + tenhou6 글(2KB 안팎). 앱이 켜져 있는 동안만.
  static final Map<String, MortalResponse> _cache = {};

  /// 시험용.
  static void clearCache() => _cache.clear();

  static int get cacheSize => _cache.length;

  Future<MortalGame> review(Paifu p) async {
    final Tenhou6Export ex;
    try {
      ex = toTenhou6(p);
    } on Tenhou6ExportError catch (e) {
      throw MortalReviewException(MortalReviewError.export, '패보를 서버 형식으로 바꾸지 못했습니다: ${e.message}');
    }
    final key = '${ex.heroIndex}|${jsonEncode(ex.json['log'])}';
    final r = _cache[key] ?? await client.review(tenhou6: ex.json, hero: ex.heroIndex);
    _cache[key] = r;
    return mortalGameOf(p, ex, r);
  }

  void close() => client.close();
}
