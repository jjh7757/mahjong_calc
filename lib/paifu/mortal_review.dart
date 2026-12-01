/// 패보 리뷰의 Mortal 등급: 판독 서버 `POST /v2/review/mortal`(딥러닝 마작 AI Mortal-S42) 응답을 읽고,
/// 서버 결정을 패보 사건에 하나씩 붙인다. 순수 Dart(웹 · `dart run` 둘 다).
///
/// 설계: `docs/mortal_review_design_1201.md` 5절(등급 규칙 — 서버가 매김, 여기서 다시 정하지 않음) · 10절(라우트 입출력) ·
/// 11절(앱 연결) · 12절(화면은 Mortal 만으로). 등급 · 최선의 수 · 숫자(고를 확률 · 순위)는 Mortal, Mortal 을 못 쓸 때만 엔진.
///
/// 짝짓기([matchMortal]): 서버는 tenhou6 를 mjai 사건으로 바꿔 hero 결정마다 `trigger`(`tsumo:1:8p` · `dahai:0:5p` ·
/// `reach:1:` · `pon:1:5p`)와 `actual` 을 준다. 여기서도 같은 tenhou6 를 서버(`app/mortal_review.py` `to_mjai` ·
/// `actual_of`)와 같은 규칙으로 사건 목록으로 펴고, 결정을 순서대로 `trigger` · `actual` 이 같은 사건에 붙인다.
/// 사건은 자리별 순번(그 자리의 몇 번째 버림 · 울기 · 깡)으로 패보 사건에 이어진다 — tenhou6 재생 순서가 패보 사건
/// 순서와 달라도(울기 앞뒤) 자리별 순서는 같다. 남의 버림에 대한 "넘김" 결정은 같은 패를 같은 자리가 두 번 버린 경우
/// 어느 버림인지 글만으로 갈리지 않아, hero 손패로 낼 수 있던 울기(퐁 · 치 · 깡)가 서버 합법수와 맞는 버림을 고른다.
library;

import '../engine/tile.dart';
import 'paifu.dart';
import 'paifu_review.dart';
import 'tenhou6_export.dart';

// ── 서버 응답 ──

/// 서버 등급(설계서 5절). forced = 합법수 1개, ruleViolation = 실제 수가 합법 밖(후리텐 론 등).
enum MortalGrade { best, good, inaccuracy, mistake, blunder, forced, ruleViolation }

/// 서버 글 → 등급. 모르는 글이면 null.
MortalGrade? mortalGradeOf(Object? s) => switch (s) {
      'best' => MortalGrade.best,
      'good' => MortalGrade.good,
      'inaccuracy' => MortalGrade.inaccuracy,
      'mistake' => MortalGrade.mistake,
      'blunder' => MortalGrade.blunder,
      'forced' => MortalGrade.forced,
      'rule_violation' => MortalGrade.ruleViolation,
      _ => null,
    };

/// 다섯 등급은 화면 등급([ReviewGrade])과 같은 이름 · 색을 쓴다. forced · ruleViolation 은 null.
ReviewGrade? reviewGradeOfMortal(MortalGrade g) => switch (g) {
      MortalGrade.best => ReviewGrade.best,
      MortalGrade.good => ReviewGrade.good,
      MortalGrade.inaccuracy => ReviewGrade.inaccuracy,
      MortalGrade.mistake => ReviewGrade.mistake,
      MortalGrade.blunder => ReviewGrade.blunder,
      MortalGrade.forced || MortalGrade.ruleViolation => null,
    };

/// 서버 `counts` 의 열쇠.
String mortalGradeKey(MortalGrade g) => g == MortalGrade.ruleViolation ? 'rule_violation' : g.name;

/// 후보 하나: 행동 이름(`3m` · `5mr` · `E` · `Riichi` · `Chi(low)` · `Pon` · `Kan` · `Hora` · `Pass` · `Ryukyoku`), Q, p.
class MortalOption {
  final String action;
  final double q;

  /// softmax(Q/τ) 의 확률(0~1).
  final double p;
  const MortalOption(this.action, this.q, this.p);
}

/// 서버 결정 하나(`decisions[]`).
class MortalDecision {
  /// 1부터.
  final int n;

  /// `종류:자리:패`(천봉 자리, 패는 mjai 이름 — 없으면 빈 글).
  final String trigger;
  final String actual;
  final String best;

  /// Q 큰 순 최대 5개.
  final List<MortalOption> top;

  /// Q(1위) − Q(실제). 실제 수가 합법 밖이면 null.
  final double? delta;

  /// 실제 수의 확률. 합법 밖이면 null.
  final double? pActual;
  final MortalGrade grade;
  final int? rank;
  final int? nLegal;
  final int? shanten;
  final bool? atFuriten;

  const MortalDecision({
    required this.n,
    required this.trigger,
    required this.actual,
    required this.best,
    required this.top,
    required this.delta,
    required this.pActual,
    required this.grade,
    this.rank,
    this.nLegal,
    this.shanten,
    this.atFuriten,
  });

  String get triggerType => trigger.split(':').first;

  /// 결정 사건의 천봉 자리(없으면 null).
  int? get triggerSeat {
    final parts = trigger.split(':');
    return parts.length < 2 ? null : int.tryParse(parts[1]);
  }

  /// 응답 한 칸 → 결정. 모양이 틀리면 null.
  static MortalDecision? fromJson(Object? j) {
    if (j is! Map) return null;
    final n = j['n'], trig = j['trigger'], act = j['actual'], best = j['best'], top = j['top'];
    final g = mortalGradeOf(j['grade']);
    if (n is! int || trig is! String || act is! String || best is! String || top is! List || g == null) return null;
    final opts = <MortalOption>[];
    for (final t in top) {
      if (t is! List || t.length < 3 || t[0] is! String || t[1] is! num || t[2] is! num) return null;
      opts.add(MortalOption(t[0] as String, (t[1] as num).toDouble(), (t[2] as num).toDouble()));
    }
    double? d(Object? x) => x is num ? x.toDouble() : null;
    final rank = j['rank'], nl = j['n_legal'], sh = j['shanten'], fu = j['at_furiten'];
    return MortalDecision(
      n: n,
      trigger: trig,
      actual: act,
      best: best,
      top: List.unmodifiable(opts),
      delta: d(j['delta']),
      pActual: d(j['p_actual']),
      grade: g,
      rank: rank is int ? rank : null,
      nLegal: nl is int ? nl : null,
      shanten: sh is int ? sh : null,
      atFuriten: fu is bool ? fu : null,
    );
  }
}

/// 판 상태: ok · 도라 모름(표시패 없음 · 5장째 표시패) · 지원 안 함(손패 없음 · 창깡 · 변환 못 함 · libriichi 거절).
enum MortalStatus { ok, doraUnknown, unsupported }

/// `POST /v2/review/mortal` 응답.
class MortalResponse {
  final MortalStatus status;
  final String? reason;
  final String? model;
  final String? onnxSha256;
  final int? hero;
  final List<MortalDecision> decisions;

  /// 서버가 센 등급 수(`best` · … · `rule_violation`).
  final Map<String, int> counts;

  /// 서버의 등급 규칙 상수(`tau` · `good_p` · `mistake_delta` · `blunder_delta`) — 화면 도움말에 그대로 적는다.
  final Map<String, num> gradeRule;
  final int? elapsedMs;

  /// 응답 JSON 통째(기록 · 디버그용).
  final Map<String, dynamic> raw;

  const MortalResponse({
    required this.status,
    required this.reason,
    required this.model,
    required this.onnxSha256,
    required this.hero,
    required this.decisions,
    required this.counts,
    required this.gradeRule,
    required this.elapsedMs,
    required this.raw,
  });

  /// 응답 JSON → 값. 모양이 틀리면(상태를 모름 · 결정 한 칸이라도 틀림) null.
  static MortalResponse? fromJson(Map<String, dynamic> j) {
    final status = switch (j['status']) {
      'ok' => MortalStatus.ok,
      'dora_unknown' => MortalStatus.doraUnknown,
      'unsupported' => MortalStatus.unsupported,
      _ => null,
    };
    if (status == null) return null;
    final ds = j['decisions'];
    if (ds != null && ds is! List) return null;
    final decisions = <MortalDecision>[];
    for (final x in (ds as List? ?? const [])) {
      final d = MortalDecision.fromJson(x);
      if (d == null) return null;
      decisions.add(d);
    }
    if (status == MortalStatus.ok && decisions.isEmpty) return null;
    final counts = <String, int>{};
    final c = j['counts'];
    if (c is Map) {
      for (final e in c.entries) {
        if (e.key is String && e.value is int) counts[e.key as String] = e.value as int;
      }
    }
    final rule = <String, num>{};
    final r = j['grade_rule'];
    if (r is Map) {
      for (final e in r.entries) {
        if (e.key is String && e.value is num) rule[e.key as String] = e.value as num;
      }
    }
    String? s(Object? x) => x is String ? x : null;
    final hero = j['hero'], el = j['elapsed_ms'];
    return MortalResponse(
      status: status,
      reason: s(j['reason']),
      model: s(j['model']),
      onnxSha256: s(j['onnx_sha256']),
      hero: hero is int ? hero : null,
      decisions: List.unmodifiable(decisions),
      counts: Map.unmodifiable(counts),
      gradeRule: Map.unmodifiable(rule),
      elapsedMs: el is int ? el : null,
      raw: j,
    );
  }
}

// ── 패 이름(mjai) ──

/// 천봉 패 번호 → mjai 이름(서버 `tile`): 적5 `5mr`, 자패 E S W N P F C.
String mjaiTileOfTenhou(int code) {
  if (code >= 51 && code <= 53) return '5${'mps'[code - 51]}r';
  if (code >= 41 && code <= 47) return 'ESWNPFC'[code - 41];
  return '${code % 10}${'mps'[code ~/ 10 - 1]}';
}

/// 패보 패 → mjai 이름.
String mjaiTile(PaifuTile t) => mjaiTileOfTenhou(tenhouTileNumber(t));

/// mjai 패 이름 → 패 종류(0~33). 패 이름이 아니면 null.
int? tileOfMjai(String s) {
  const honors = 'ESWNPFC';
  if (s.length == 1) {
    final k = honors.indexOf(s);
    return k < 0 ? null : Tiles.east + k;
  }
  if (s.length < 2 || s.length > 3) return null;
  final n = int.tryParse(s[0]);
  final suit = 'mps'.indexOf(s[1]);
  if (n == null || n < 1 || suit < 0) return null;
  if (s.length == 3 && (s[2] != 'r' || n != 5)) return null;
  return suit * 9 + n - 1;
}

/// mjai 패 이름 → 패보 패(적5 포함). 패 이름이 아니면 null.
PaifuTile? paifuTileOfMjai(String s) {
  final t = tileOfMjai(s);
  return t == null ? null : PaifuTile(t, red: s.length == 3);
}

// ── 짝지은 결과 ──

/// 결정이 붙는 곳. turn = hero 의 한 차례(뽑기 · 울기 · 리치 뒤 결정 → 그 차례의 버림 [TurnReview]),
/// call = 남의 버림(또는 가깡)에 대한 응답(넘김 · 치 · 퐁 · 대명깡 · 론), end = hero 쯔모 화료(뒤에 버림 없음).
enum MortalMoveKind { turn, call, end }

/// 패보 사건에 붙인 결정 하나.
class MortalMove {
  final MortalDecision decision;
  final MortalMoveKind kind;

  /// turn: 그 차례 hero 버림 사건(= [TurnReview.eventIndex]) · call: 남의 버림(가깡) 사건 · end: hero 의 마지막 뽑기 사건
  /// (없으면 −1).
  final int eventIndex;

  /// call: 결정 사건을 낸 우리 자리(0~3). 그 밖은 hero.
  final int seat;

  /// 그때 hero 손패가 짐작(패보 `guess` · 손패 모름 — tenhou6 가 녹화 전 순을 쯔모기리로 지어 채운 차례 포함).
  /// 등급 셈에서 뺀다.
  final bool guessed;

  /// 패보 사건에서 읽은 실제 수(mjai 행동 이름). [decision] 의 actual 과 같아야 한다.
  final String expected;

  const MortalMove({
    required this.decision,
    required this.kind,
    required this.eventIndex,
    required this.seat,
    required this.guessed,
    required this.expected,
  });

  MortalGrade get grade => decision.grade;

  bool get actualMatches => decision.actual == expected;

  /// 판 등급 셈에 넣는가: 짐작 손패 · 강제 수 · 규칙 위반은 뺀다.
  bool get counted => !guessed && grade != MortalGrade.forced && grade != MortalGrade.ruleViolation;

  /// 화면 등급(배지 · 아이콘). 짐작 · 강제 · 규칙 위반은 null.
  ReviewGrade? get shownGrade => guessed ? null : reviewGradeOfMortal(grade);

  /// 최선과 실제가 다른가(남의 버림 결정은 이때만 목록에 보인다).
  bool get differs => decision.best != decision.actual;
}

/// [matchMortal] 결과.
class MortalMatch {
  final List<MortalMove> moves;

  /// 짝짓지 못한 결정 · 결정 없는 hero 차례 등(사람 말 한 줄씩). 비어 있어야 정상.
  final List<String> problems;

  /// 못 짝지은 결정 수.
  final int unmatched;

  /// 같은 글 · 같은 실제 수의 후보가 둘 이상이고 울기 가능성으로도 갈리지 않아 앞의 것을 고른 결정 수.
  final int ambiguous;

  /// 같은 글 · 같은 실제 수의 후보가 둘 이상이던 남의 버림 결정 수(울기 가능성으로 가른 것 포함).
  final int resolved;

  const MortalMatch(this.moves, this.problems, this.unmatched, this.ambiguous, [this.resolved = 0]);

  /// 실제 수가 패보 사건과 다른 결정 수.
  int get actualMismatch => moves.where((m) => !m.actualMatches).length;
}

/// 한 hero 차례의 Mortal 결정(순서대로: 깡 → 영상패 뒤 버림, 리치 선언 → 리치 버림 등).
class MortalTurn {
  final List<MortalMove> moves;
  const MortalTurn(this.moves);

  static const _severity = {
    MortalGrade.ruleViolation: 6,
    MortalGrade.blunder: 5,
    MortalGrade.mistake: 4,
    MortalGrade.inaccuracy: 3,
    MortalGrade.good: 2,
    MortalGrade.best: 1,
    MortalGrade.forced: 0,
  };

  /// 등급을 대표하는 결정: 가장 나쁜 등급(같으면 앞의 것).
  MortalMove get headline {
    var h = moves.first;
    for (final m in moves.skip(1)) {
      if (_severity[m.grade]! > _severity[h.grade]!) h = m;
    }
    return h;
  }

  MortalGrade get grade => headline.grade;
  bool get guessed => moves.any((m) => m.guessed);

  /// 화면 등급. 짐작 손패 · 강제 수(리치 중) · 규칙 위반은 null.
  ReviewGrade? get shownGrade => guessed ? null : reviewGradeOfMortal(grade);
}

/// 한 판의 Mortal 결과(서버 상태 + 짝지은 결정).
class MortalGame {
  final MortalResponse response;

  /// status ok 일 때만.
  final MortalMatch? match;

  const MortalGame(this.response, this.match);

  MortalStatus get status => response.status;
  String? get reason => response.reason;

  /// 등급을 Mortal 로 보이는가(ok 이고 짝짓기가 깨끗함).
  bool get usable => status == MortalStatus.ok && match != null && match!.unmatched == 0 && match!.actualMismatch == 0;

  List<MortalMove> get moves => match?.moves ?? const [];

  /// 남의 버림 결정(넘김 · 울기 · 론).
  List<MortalMove> get callMoves => [for (final m in moves) if (m.kind == MortalMoveKind.call) m];

  /// hero 쯔모 화료 결정.
  List<MortalMove> get endMoves => [for (final m in moves) if (m.kind == MortalMoveKind.end) m];

  /// 남의 버림 결정 중 최선과 실제가 다른 것(넘겨야 했는데 울었다 · 울어야 했는데 넘겼다 · 규칙 위반 론).
  List<MortalMove> get callDiffs => [for (final m in callMoves) if (m.differs || m.grade == MortalGrade.ruleViolation) m];

  /// 판 등급 셈(짐작 손패 · 강제 수 · 규칙 위반 뺌).
  int gradeCount(ReviewGrade g) => moves.where((m) => m.counted && reviewGradeOfMortal(m.grade) == g).length;

  int get countedTotal => moves.where((m) => m.counted).length;
  int get ruleViolationCount => moves.where((m) => m.grade == MortalGrade.ruleViolation).length;
  int get forcedCount => moves.where((m) => m.grade == MortalGrade.forced && !m.guessed).length;
  int get guessedCount => moves.where((m) => m.guessed).length;
}

/// 짝지은 결정을 리뷰에 붙인다: 차례 결정은 그 차례 [TurnReview.mortal] 로, 판 전체는 [PaifuReview.mortal].
/// [g] 가 null 이거나 등급을 쓸 수 없으면(ok 아님 · 짝짓기 문제) 차례에는 붙이지 않고 판 상태만 남긴다.
PaifuReview attachMortal(PaifuReview r, MortalGame? g) {
  if (g == null) return PaifuReview(r.turns);
  if (!g.usable) return PaifuReview(r.turns, mortal: g);
  final byEvent = <int, List<MortalMove>>{};
  for (final m in g.moves) {
    if (m.kind == MortalMoveKind.turn) (byEvent[m.eventIndex] ??= []).add(m);
  }
  return PaifuReview(
    List.unmodifiable([
      for (final t in r.turns)
        byEvent[t.eventIndex] == null ? t.withMortal(null) : t.withMortal(MortalTurn(List.unmodifiable(byEvent[t.eventIndex]!))),
    ]),
    mortal: g,
  );
}

// ── tenhou6 → 사건(서버 to_mjai 와 같은 규칙, 표시패 사건은 결정과 상관없어 뺌) ──

class _Ev {
  final String type; // tsumo dahai reach reach_accepted chi pon daiminkan ankan kakan
  final int actor; // 천봉 자리
  final String pai; // mjai 이름, 남의 뽑기는 '?', 없으면 ''
  final List<String> consumed;

  /// dahai: 그 자리 몇 번째 버림 · ankan/kakan: 몇 번째 제 차례 깡 · chi/pon/daiminkan: 몇 번째 울기(0부터).
  final int ordinal;
  _Ev(this.type, this.actor, this.pai, {this.consumed = const [], this.ordinal = -1});

  String get trigger => '$type:$actor:$pai';
}

class _Fail implements Exception {
  final String message;
  _Fail(this.message);
}

/// '4646p46' → (글자, 글자 위치, 패 번호들, 부른 패).
(String, int, List<int>, int) _splitCall(String s) {
  var pos = -1;
  for (var i = 0; i < s.length; i++) {
    final c = s.codeUnitAt(i);
    if (c >= 97 && c <= 122) {
      pos = i;
      break;
    }
  }
  if (pos < 0) throw _Fail('울기 표기 $s 에 글자가 없음');
  final nums = s.substring(0, pos) + s.substring(pos + 1);
  final tiles = [for (var k = 0; k + 2 <= nums.length; k += 2) int.parse(nums.substring(k, k + 2))];
  return (s[pos], pos, tiles, int.parse(s.substring(pos + 1, pos + 3)));
}

int _normRed(int x) => switch (x) { 51 => 15, 52 => 25, 53 => 35, _ => x };

List<_Ev> _toEvents(List<dynamic> log, int hero) {
  final kidx = (log[0] as List)[0] as int;
  final takes = [for (var p = 0; p < 4; p++) log[5 + 3 * p] as List];
  final discs = [for (var p = 0; p < 4; p++) log[6 + 3 * p] as List];
  final oya = kidx % 4;
  final ev = <_Ev>[];
  final ti = [0, 0, 0, 0], di = [0, 0, 0, 0];
  final nDahai = [0, 0, 0, 0], nSelfKan = [0, 0, 0, 0], nCall = [0, 0, 0, 0];
  var actor = oya;
  var calledIn = false;
  for (var guard = 0; guard < 1000; guard++) {
    int? drawn;
    if (!calledIn) {
      if (ti[actor] >= takes[actor].length) break;
      final t = takes[actor][ti[actor]++];
      if (t is! int || t == 0 || t == 60) throw _Fail('순서 어긋남: 자리 $actor 의 뽑기 자리에 $t');
      drawn = t;
      ev.add(_Ev('tsumo', actor, actor == hero ? mjaiTileOfTenhou(t) : '?'));
    }
    if (di[actor] >= discs[actor].length) break;
    Object d = discs[actor][di[actor]++];
    if (d is String && (d.contains('a') || d.contains('k'))) {
      if (calledIn || drawn == null) throw _Fail('자리 $actor 가 뽑지 않고 깡 $d');
      final (letter, _, tiles, called) = _splitCall(d);
      if (letter == 'a') {
        ev.add(_Ev('ankan', actor, '', consumed: [for (final x in tiles) mjaiTileOfTenhou(x)], ordinal: nSelfKan[actor]++));
      } else {
        final rest = [...tiles]..remove(called);
        ev.add(_Ev('kakan', actor, mjaiTileOfTenhou(called),
            consumed: [for (final x in rest) mjaiTileOfTenhou(x)], ordinal: nSelfKan[actor]++));
      }
      if (ti[actor] >= takes[actor].length) break;
      calledIn = false;
      continue;
    }
    if (d == 0) throw _Fail('자리 $actor: 대명깡 뒤가 아닌데 버림 0');
    var reach = false;
    if (d is String) {
      if (!d.startsWith('r')) throw _Fail('모르는 버림 표기 $d');
      reach = true;
      d = int.parse(d.substring(1));
      ev.add(_Ev('reach', actor, ''));
    }
    final int pai;
    if (d == 60) {
      if (drawn == null) throw _Fail('자리 $actor: 뽑지 않았는데 쯔모기리(60)');
      pai = drawn;
    } else {
      pai = d as int;
    }
    ev.add(_Ev('dahai', actor, mjaiTileOfTenhou(pai), ordinal: nDahai[actor]++));
    (int, String, List<int>, int)? caller;
    for (final off in [1, 2, 3]) {
      final p = (actor + off) % 4;
      if (ti[p] < takes[p].length && takes[p][ti[p]] is String) {
        final (letter, pos, tiles, called) = _splitCall(takes[p][ti[p]] as String);
        final src = letter == 'c' ? 3 : const {0: 3, 2: 2, 4: 1, 6: 1}[pos];
        if (src == null) throw _Fail('자리 $p 울기 표기의 글자 위치');
        if ((p + src) % 4 == actor && _normRed(called) == _normRed(pai)) {
          if (caller == null || letter != 'c') caller = (p, letter, tiles, called);
        }
      }
    }
    if (reach) {
      var ended = caller == null;
      for (var q = 0; q < 4; q++) {
        if (q != actor && ti[q] < takes[q].length) ended = false;
      }
      if (!(ended && di[actor] >= discs[actor].length)) ev.add(_Ev('reach_accepted', actor, ''));
    }
    if (caller != null) {
      final (p, letter, tiles, called) = caller;
      ti[p]++;
      final rest = [...tiles]..remove(called);
      final kind = switch (letter) { 'c' => 'chi', 'p' => 'pon', 'm' => 'daiminkan', _ => throw _Fail('울기 글자 $letter') };
      ev.add(_Ev(kind, p, mjaiTileOfTenhou(called),
          consumed: [for (final x in rest) mjaiTileOfTenhou(x)], ordinal: nCall[p]++));
      if (kind == 'daiminkan') {
        if (di[p] >= discs[p].length || discs[p][di[p]] != 0) throw _Fail('자리 $p 대명깡 뒤 버림 목록이 0 이 아님');
        di[p]++;
        actor = p;
        calledIn = false;
        continue;
      }
      actor = p;
      calledIn = true;
      continue;
    }
    final nxt = (actor + 1) % 4;
    if (ti[nxt] >= takes[nxt].length) break;
    actor = nxt;
    calledIn = false;
  }
  return ev;
}

String _chiKind(String pai, List<String> consumed) {
  final c = int.parse(pai[0]);
  final nums = [for (final x in consumed) int.parse(x[0])]..sort();
  if (c < nums[0]) return 'Chi(low)';
  if (c > nums[1]) return 'Chi(high)';
  return 'Chi(mid)';
}

/// 서버 `actual_of` 그대로: 결정 사건 [i] 뒤 hero 가 한 것.
String _actualOf(List<_Ev> ev, int i, int hero, bool heroWon) {
  final trig = ev[i];
  for (var j = i + 1; j < ev.length; j++) {
    final e = ev[j];
    if (e.type == 'reach_accepted') continue;
    if (e.actor != hero) {
      if ((trig.type == 'dahai' || trig.type == 'kakan') && trig.actor != hero) return 'Pass';
      continue;
    }
    switch (e.type) {
      case 'dahai':
        return e.pai;
      case 'reach':
        return 'Riichi';
      case 'pon':
        return 'Pon';
      case 'daiminkan' || 'ankan' || 'kakan':
        return 'Kan';
      case 'chi':
        return _chiKind(e.pai, e.consumed);
      case 'tsumo':
        return 'Pass';
    }
    return '?${e.type}';
  }
  return heroWon ? 'Hora' : 'Pass';
}

bool _heroWonOf(List<dynamic> log, int hero) {
  if (log.length <= 16) return false;
  final r = log[16];
  if (r is! List || r.isEmpty || r[0] != '和了') return false;
  for (var w = 2; w < r.length; w += 2) {
    final x = r[w];
    if (x is List && x.isNotEmpty && x[0] == hero) return true;
  }
  return false;
}

// ── 짝짓기 ──

bool _isSelfKan(PaifuEvent e) {
  if (e.type != PaifuEventType.call) return false;
  final k = e.callKind ?? 'call';
  final kan = k.contains('kan') || (k == 'call' && e.callTiles.length == 4);
  return kan && (e.from == null || e.from == e.seat);
}

/// 서버 결정 목록 [r] 을 패보 [p] 사건에 붙인다. [ex] 는 서버에 보낸 그 tenhou6(`toTenhou6(p)`).
/// 어떤 입력에도 예외를 내지 않는다 — 못 붙인 것은 [MortalMatch.problems] 로.
MortalMatch matchMortal(Paifu p, Tenhou6Export ex, MortalResponse r) {
  try {
    return _match(p, ex, r);
  } catch (e) {
    return MortalMatch(const [], ['짝짓기 실패: $e'], r.decisions.length, 0);
  }
}

MortalMatch _match(Paifu p, Tenhou6Export ex, MortalResponse r) {
  final problems = <String>[];
  final hero = ex.heroIndex;
  final List<_Ev> ev;
  final List<dynamic> log;
  try {
    log = (ex.json['log'] as List).first as List;
    ev = _toEvents(log, hero);
  } catch (e) {
    final msg = e is _Fail ? e.message : '$e';
    return MortalMatch(const [], ['tenhou6 를 사건으로 펴지 못함: $msg'], r.decisions.length, 0);
  }
  final heroWon = _heroWonOf(log, hero);
  // 천봉 자리 ↔ 우리 자리.
  int seatOf(int t) => (t - hero + p.hero + 8) % 4;

  // 자리별 패보 사건 목록.
  final pDiscards = [for (var s = 0; s < 4; s++) <int>[]];
  final pSelfKans = [for (var s = 0; s < 4; s++) <int>[]];
  final pCalls = [for (var s = 0; s < 4; s++) <int>[]];
  for (final (i, e) in p.events.indexed) {
    if (e.seat < 0 || e.seat > 3) continue;
    if (e.type == PaifuEventType.discard) pDiscards[e.seat].add(i);
    if (e.type == PaifuEventType.call) (_isSelfKan(e) ? pSelfKans : pCalls)[e.seat].add(i);
  }
  int? paifuIndexOf(_Ev e) {
    final s = seatOf(e.actor);
    final list = switch (e.type) {
      'dahai' => pDiscards[s],
      'ankan' || 'kakan' => pSelfKans[s],
      'chi' || 'pon' || 'daiminkan' => pCalls[s],
      _ => null,
    };
    if (list == null || e.ordinal < 0 || e.ordinal >= list.length) return null;
    return list[e.ordinal];
  }

  // hero 손패(34칸) · 리치 — 남의 버림마다 낼 수 있던 울기를 셈(넘김 결정이 어느 버림인지 가를 때).
  final heroCalls = List<Set<String>?>.filled(ev.length, null);
  {
    final hand = List<int>.filled(Tiles.count, 0);
    for (final x in (log[4 + 3 * hero] as List)) {
      final t = tileOfMjai(mjaiTileOfTenhou(x as int));
      if (t != null) hand[t]++;
    }
    var riichi = false;
    void take(String s, int d) {
      final t = tileOfMjai(s);
      if (t != null) hand[t] += d;
    }

    for (final (j, e) in ev.indexed) {
      if (e.actor == hero) {
        switch (e.type) {
          case 'tsumo':
            take(e.pai, 1);
          case 'dahai':
            take(e.pai, -1);
          case 'reach':
            riichi = true;
          case 'kakan':
            take(e.pai, -1); // 퐁 석 장은 이미 뺐다
          case 'chi' || 'pon' || 'daiminkan' || 'ankan':
            for (final c in e.consumed) {
              take(c, -1);
            }
        }
      } else if (e.type == 'dahai') {
        final f = <String>{};
        final k = tileOfMjai(e.pai);
        if (!riichi && k != null) {
          if (hand[k] >= 2) f.add('Pon');
          if (hand[k] >= 3) f.add('Kan');
          if (e.actor == (hero + 3) % 4 && k < Tiles.east) {
            final n = Tiles.number(k);
            bool has(int dn) => hand[k + dn] > 0;
            if (n <= 7 && has(1) && has(2)) f.add('Chi(low)');
            if (n >= 2 && n <= 8 && has(-1) && has(1)) f.add('Chi(mid)');
            if (n >= 3 && has(-2) && has(-1)) f.add('Chi(high)');
          }
        }
        heroCalls[j] = f;
      }
    }
  }

  final actualAt = [for (var j = 0; j < ev.length; j++) _actualOf(ev, j, hero, heroWon)];
  bool heroAct(_Ev e) => e.actor == hero && const {'tsumo', 'chi', 'pon', 'daiminkan'}.contains(e.type);
  final matchedAt = List<int>.filled(r.decisions.length, -1);
  var ptr = 0, unmatched = 0, ambiguous = 0, multi = 0;
  for (final (k, d) in r.decisions.indexed) {
    final heroTrig = d.triggerSeat == hero;
    var limit = ev.length;
    if (!heroTrig) {
      for (var j = ptr; j < ev.length; j++) {
        if (heroAct(ev[j])) {
          limit = j;
          break;
        }
      }
    }
    final cands = [
      for (var j = ptr; j < limit; j++)
        if (ev[j].trigger == d.trigger && actualAt[j] == d.actual) j,
    ];
    if (cands.isEmpty) {
      unmatched++;
      problems.add('결정 ${d.n}(${d.trigger} → ${d.actual}) 을 붙일 사건이 없음');
      continue;
    }
    var pick = cands.first;
    if (!heroTrig && cands.length > 1) {
      // 서버 합법수 중 울기(넘김 · 론 뺌)가 hero 손패로 낼 수 있던 울기와 맞는 버림을 고른다.
      final legal = {for (final o in d.top) o.action}..removeAll(const ['Pass', 'Hora']);
      final complete = d.nLegal != null && d.nLegal == d.top.length;
      int score(int j) {
        final f = heroCalls[j];
        if (f == null) return 0;
        if (complete && f.length == legal.length && f.containsAll(legal)) return 2;
        return f.containsAll(legal) ? 1 : 0;
      }

      multi++;
      final best = cands.map(score).reduce((a, b) => a > b ? a : b);
      final top = [for (final j in cands) if (score(j) == best) j];
      pick = top.first;
      if (top.length > 1) ambiguous++;
    }
    matchedAt[k] = pick;
    ptr = pick + 1;
  }

  // hero 가 뽑은 · 울은 · 리치한 사건마다 결정이 있어야 한다.
  final decided = matchedAt.where((j) => j >= 0).toSet();
  for (final (j, e) in ev.indexed) {
    if (e.actor == hero && const {'tsumo', 'reach', 'chi', 'pon'}.contains(e.type) && !decided.contains(j)) {
      problems.add('hero ${e.trigger} 에 결정이 없음');
    }
  }

  // ── 짐작 손패 · 패보에서 읽은 실제 수 ──
  final heroSeat = p.hero;
  bool unknownHand(PaifuEvent e) => e.guess || e.hand == null;
  // 패보 사건 i 직전(포함 안 함) hero 손패가 짐작인가.
  bool guessedBefore(int i) {
    for (var j = i - 1; j >= 0; j--) {
      final e = p.events[j];
      if (e.seat == heroSeat) return unknownHand(e);
    }
    if (p.startHand != null) return false;
    for (var j = i; j < p.events.length; j++) {
      final e = p.events[j];
      if (e.seat == heroSeat) return unknownHand(e);
    }
    return true;
  }

  int? prevHeroEvent(int i) {
    for (var j = i - 1; j >= 0; j--) {
      if (p.events[j].seat == heroSeat) return j;
    }
    return null;
  }

  final heroDiscards = pDiscards[heroSeat];
  int? lastHeroDraw;
  for (final (i, e) in p.events.indexed) {
    if (e.seat == heroSeat && e.type == PaifuEventType.draw) lastHeroDraw = i;
  }

  // 패보 사건으로 읽은 실제 수: 결정 사건 뒤 hero 의 다음 사건을 패보에서 찾아 그 값으로.
  String expectedOf(int j) {
    final trig = ev[j];
    for (var x = j + 1; x < ev.length; x++) {
      final e = ev[x];
      if (e.type == 'reach_accepted') continue;
      if (e.actor != hero) {
        if ((trig.type == 'dahai' || trig.type == 'kakan') && trig.actor != hero) return 'Pass';
        continue;
      }
      switch (e.type) {
        case 'tsumo':
          return 'Pass';
        case 'reach':
        case 'dahai':
          // 다음 hero 버림의 패보 사건.
          var y = x;
          while (y < ev.length && !(ev[y].actor == hero && ev[y].type == 'dahai')) {
            y++;
          }
          if (y >= ev.length) return '?버림 없음';
          final pi = paifuIndexOf(ev[y]);
          if (pi == null) return '?패보 버림 없음';
          final pe = p.events[pi];
          if (pe.tile == null) return '?패 없음';
          if (e.type == 'reach' || (trig.type == 'tsumo' && pe.riichi)) return pe.riichi ? 'Riichi' : '?리치 아님';
          return mjaiTile(pe.tile!);
        case 'ankan' || 'kakan':
          final pi = paifuIndexOf(e);
          return pi != null && _isSelfKan(p.events[pi]) ? 'Kan' : '?깡 없음';
        case 'chi' || 'pon' || 'daiminkan':
          final pi = paifuIndexOf(e);
          if (pi == null) return '?울기 없음';
          final pe = p.events[pi];
          final k = pe.callKind ?? 'call';
          final tiles = pe.callTiles;
          if (tiles.length == 4 || k.contains('kan')) return 'Kan';
          final same = tiles.isNotEmpty && tiles.every((t) => t.tile == tiles.first.tile);
          if (k == 'pon' || (k == 'call' && same)) return 'Pon';
          // 치: 가져온 패(직전 남의 버림)와 내 두 장.
          final taken = paifuTileOfMjai(trig.pai);
          if (taken == null) return '?치 패';
          final own = [...tiles];
          final at = own.indexWhere((t) => t.tile == taken.tile);
          if (at < 0) return '?치 묶음';
          own.removeAt(at);
          return _chiKind(trig.pai, [for (final t in own) mjaiTile(t)]);
      }
      return '?${e.type}';
    }
    // 끝: hero 화료면 Hora(패보 결과로 확인).
    final res = p.result;
    if (res == null || res.winner != heroSeat) return 'Pass';
    if (trig.actor != hero && trig.type == 'dahai' && res.type == 'ron' && res.loser == seatOf(trig.actor)) return 'Hora';
    if (trig.actor == hero && trig.type == 'tsumo' && res.type == 'tsumo') return 'Hora';
    return 'Pass';
  }

  final moves = <MortalMove>[];
  for (final (k, d) in r.decisions.indexed) {
    final j = matchedAt[k];
    if (j < 0) continue;
    final trig = ev[j];
    final expected = expectedOf(j);
    if (trig.actor == hero) {
      // 이 결정 뒤 hero 의 다음 버림 = 그 차례.
      var y = j + 1;
      while (y < ev.length && !(ev[y].actor == hero && ev[y].type == 'dahai')) {
        y++;
      }
      final pi = y < ev.length ? paifuIndexOf(ev[y]) : null;
      if (pi == null && y < ev.length) {
        problems.add('결정 ${d.n}(${d.trigger}): 뒤 hero 버림의 패보 사건이 없음');
        unmatched++;
        continue;
      }
      if (pi != null) {
        final e = p.events[pi];
        final prev = prevHeroEvent(pi);
        // [TurnReview] 의 짐작 판정(버림 또는 직전 뽑기 · 울기 사건이 guess)과 같게 + 손패 모름.
        final g = unknownHand(e) || (prev != null && p.events[prev].type != PaifuEventType.discard && p.events[prev].guess);
        moves.add(MortalMove(
            decision: d, kind: MortalMoveKind.turn, eventIndex: pi, seat: heroSeat, guessed: g, expected: expected));
      } else {
        final at = lastHeroDraw ?? -1;
        moves.add(MortalMove(
            decision: d,
            kind: MortalMoveKind.end,
            eventIndex: at,
            seat: heroSeat,
            guessed: at >= 0 ? unknownHand(p.events[at]) : guessedBefore(p.events.length),
            expected: expected));
      }
    } else {
      final pi = paifuIndexOf(trig);
      if (pi == null) {
        problems.add('결정 ${d.n}(${d.trigger}): 패보 사건이 없음');
        unmatched++;
        continue;
      }
      moves.add(MortalMove(
          decision: d,
          kind: MortalMoveKind.call,
          eventIndex: pi,
          seat: seatOf(trig.actor),
          guessed: guessedBefore(pi),
          expected: expected));
    }
  }
  for (final m in moves) {
    if (!m.actualMatches) {
      problems.add('결정 ${m.decision.n}(${m.decision.trigger}): 서버 실제 수 ${m.decision.actual} ≠ 패보 ${m.expected}');
    }
  }
  // hero 버림 차례마다 결정이 하나 이상.
  final turnEvents = {for (final m in moves) if (m.kind == MortalMoveKind.turn) m.eventIndex};
  for (final i in heroDiscards) {
    if (!turnEvents.contains(i)) problems.add('hero 버림 사건 #${i + 1} 에 Mortal 결정이 없음');
  }
  return MortalMatch(List.unmodifiable(moves), List.unmodifiable(problems), unmatched, ambiguous, multi);
}

/// 서버 응답 → 판 결과(ok 면 짝짓기까지).
MortalGame mortalGameOf(Paifu p, Tenhou6Export ex, MortalResponse r) =>
    MortalGame(r, r.status == MortalStatus.ok ? matchMortal(p, ex, r) : null);
