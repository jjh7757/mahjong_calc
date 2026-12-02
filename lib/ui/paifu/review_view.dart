/// 패보 복기 화면의 버림 평가(리뷰) 위젯: 수 말풍선 · 단계 말풍선, 등급 아이콘, 수 띠, 펼침(후보 · 참고값 · 자세히 표),
/// 최선 보기 막대 재료. 설계는 `docs/paifu_review_ui_design_1121.md`(3-2 ~ 3-9).
///
/// 계산은 [reviewPaifu] 가 하고, 글은 `lib/paifu/review_sentence.dart` 가 만든다. 여기서는 걸음에 붙이고 그림으로 바꾸기만 한다.
/// mahjong-helper 엔진 참고값은 한 판에 수 초가 걸려 [computeEngineReview] 로 뒤에서 낸 뒤 "참고값" 펼침에 붙인다.
library;

import 'dart:convert';

import 'package:flutter/foundation.dart' show compute;
import 'package:flutter/material.dart';

import '../../engine/efficiency.dart';
import '../../engine/risk_calibration.dart' show calibrateRisk;
import '../../engine/tile.dart';
import '../../paifu/mortal_review.dart';
import '../../paifu/mortal_sentence.dart';
import '../../paifu/paifu.dart';
import '../../paifu/paifu_review.dart';
import '../../paifu/review_sentence.dart';
import '../tile_view.dart';
import 'table_tilt.dart';

// ── 문구 ──

String reviewGradeName(ReviewGrade g) => gradeName(g);

String _tileName(PaifuTile t) => tileText(t);

// ── mahjong-helper 엔진 참고값 ──
//
// 등급 · 말풍선과 따로, "참고값" 단추를 눌렀을 때만 펼친다([EngineReviewFold], 11-21 설계서 3-9). 후퇴 권장
// (mhRecommendBackward)은 보이지 않는다 — 강한 AI 와 맞대 보니 6번 중 0번 맞았다(11-20). 그래서 추천은
// 「샹텐을 지키는 후보 중 엔진 1위」. 아래 engineLines 계열(실제 버림 · 추천 · 위험 줄)은 예전 상자의 글로, 시험과 사실 비교에 남긴다.

const engineReviewPending = '참고값 계산 중…';
const engineReviewTooltip = '화료율은 mahjong-helper 의 통계표로 낸 어림값입니다. '
    '방총 위험은 그 엔진 값을 천봉 고수 대국의 실제 방총률에 맞춰 고친 어림값이고, 모두에게 안전한 패는 "안전" 으로 적습니다. '
    '등급(패효율)과는 따로 셉니다. 국수지는 이 손의 화료 가치를 점수로 어림한 값입니다.';

/// 엔진 참고값 계산 상태. off = 계산하지 않는 판(숫자 있는 차례가 없음).
enum EngineReviewStatus { off, pending, ready, failed }

/// Mortal 등급 상태(설계서 docs/mortal_review_design_1201.md 11절 4). off = 부르지 않음(서버 키 없음 · 서버에 기능 없음 ·
/// 손패 없는 판 — 화면은 지금과 같다), loading = 받는 중(그동안 엔진 등급), ready = Mortal 등급, fallback = 못 씀(엔진 등급 +
/// 까닭 · 다시 불러오기).
enum MortalLoadStatus { off, loading, ready, fallback }

String _f1(double x) => x.toStringAsFixed(1);

bool _pos(double? x) => x != null && x.isFinite && x > 0;

/// 엔진 후보 하나의 숫자 요약. 텐파이면 개량 뒤 대기 · 화료율 · 기대 점수, 아니면 개량 뒤 유효패 · 속도.
/// [withRound] 면 국수지도.
String _mhStats(RankedDiscard d, {bool withRound = true}) {
  final tenpai = d.shanten <= 0;
  final parts = <String>[
    if (d.avgImproveWaitsCount.isFinite) '개량 뒤 ${tenpai ? '대기' : '유효패'} 평균 ${_f1(d.avgImproveWaitsCount)}장',
    if (!tenpai && d.speedScore.isFinite) '속도 ${_f1(d.speedScore)}',
    if (tenpai) '화료율 ${_f1(d.agariRate.isFinite ? d.agariRate : 0)}%',
    if (tenpai) ...[
      if (d.raw.result13.isNaki && _pos(d.damaPoint)) '기대 ${d.damaPoint.round()}점(다마)',
      if (!d.raw.result13.isNaki && _pos(d.riichiPoint)) '기대 ${d.riichiPoint.round()}점(리치 기준)',
    ],
    if (withRound && _pos(d.roundPoint)) '국수지 ${d.roundPoint.round()}',
  ];
  return parts.join(' · ');
}

/// 실제 버림 줄: "실제 버림 4만: 개량 뒤 유효패 평균 10.9장 · 속도 15.3 · 국수지 3132". 엔진 칸이 없으면 null.
String? engineActualLine(TurnReview t) {
  final a = t.mhActual;
  if (a == null) return null;
  final back = a.isBackward ? ' (샹텐 후퇴)' : '';
  return '실제 버림 ${_tileName(t.discard)}$back: ${_mhStats(a)}';
}

/// 「점수 · 화료까지 본 추천」 줄: 샹텐을 지키는 후보 중 엔진 1위. 실제 버림과 같으면 "실제 버림과 같음".
/// 엔진 칸이 없거나 지키는 후보가 없으면 null.
String? engineRecommendLine(TurnReview t) {
  final l = t.mh;
  if (l == null) return null;
  RankedDiscard? top;
  for (final d in l) {
    if (!d.isBackward) {
      top = d;
      break;
    }
  }
  if (top == null) return null;
  const head = '점수 · 화료까지 본 추천';
  if (top.tile == t.discard.tile) return '$head: 실제 버림과 같음';
  // 값이 모두 같고 원본이 패 위치로만 가른 동률이면 그렇게 적는다.
  final a = t.mhActual;
  if (a != null && _mhSameValues(top, a)) return '$head: ${Tiles.name(top.tile)} — 실제 버림과 값이 같음';
  return '$head: ${Tiles.name(top.tile)} (${_mhStats(top, withRound: false)})';
}

/// 원본 Sort 가 값으로는 가르지 못하는 두 후보(lib/paifu/paifu_review.dart `_mhTied` 와 같은 칸, 실수는 1e-5 안).
/// mhRankOfActual 은 후퇴 권장이 걸리면 후퇴 패를 1위로 두고 세어 여기 쓰지 않는다.
bool _mhSameValues(RankedDiscard a, RankedDiscard b) {
  bool eq(double x, double y) => (x.isNaN && y.isNaN) || (x - y).abs() < 1e-5;
  return a.isBackward == b.isBackward &&
      a.shanten == b.shanten &&
      a.waitsCount == b.waitsCount &&
      eq(a.speedScore, b.speedScore) &&
      eq(a.avgNextShantenWaitsCount, b.avgNextShantenWaitsCount) &&
      eq(a.agariRate, b.agariRate) &&
      eq(a.avgImproveWaitsCount, b.avgImproveWaitsCount) &&
      eq(a.roundPoint, b.roundPoint) &&
      a.raw.isIsolatedYaochuDiscardTile == b.raw.isIsolatedYaochuDiscardTile &&
      eq(a.raw.discardTileValue, b.raw.discardTileValue);
}

// ── 화면에 보이는 방총 위험(설계서 docs/risk_calibration_design_1123.md 6절) ──
//
// 엔진 값(TurnReview.riskOfActual · riskByKind)은 순서는 맞지만 값이 커서, 보일 때만 위협 종류(리치 / 울기만)별
// 보정표(lib/engine/risk_calibration.dart)를 거친다. 모두에게 안전패(RiskTable.safeForAll34)는 숫자 대신 "안전".
// "가장 안전" 패는 원래 값으로 고른다(보정이 단조라 순서가 같다). 복기 에이전트 사실표는 원래 값 그대로 쓴다.

/// 모두에게 안전패를 숫자 대신 적는 말.
const riskSafeWord = '안전';

/// 화면에 보이는 [tile] 의 방총 위험(%): 모두에게 안전패면 0, 아니면 엔진 값 [engine] 을 이 차례 위협 종류의 보정표로
/// 바꾼 값. 위협이 없는 차례(보정표를 못 고름)면 엔진 값 그대로.
double shownRisk(TurnReview t, int tile, double engine) {
  if (t.riskSafeForAll(tile)) return 0;
  final k = t.riskThreat;
  return k == null ? engine : calibrateRisk(engine, k);
}

/// 화면에 "가장 안전" 으로 보여 줄 패. 고르는 기준은 원래 값([TurnReview.minRiskTile] — 손 안에서 엔진 값이 가장 작은 패)
/// 그대로이고, 원래 값이 그와 같은 손 안 패들(동률 묶음) 중 모두에게 안전패가 있으면 그 패를 보여 준다 — 보정 뒤에는
/// 안전패만 0("안전")이고 나머지 엔진 0 패는 첫 점 값(0.1 ~ 0.2%)이라, 번호 순으로 고르면 "가장 안전: 2통 (0.2%)" 옆에
/// "안전" 패가 있는 모순이 생긴다(11-23). 안전패가 여럿이면 실제 버림을 먼저, 아니면 번호 작은 패. 안전패가 없으면
/// [TurnReview.minRiskTile]. minRiskTile · 사실표는 바꾸지 않는다(복기 에이전트는 원래 값으로 본다).
int? shownSafestTile(TurnReview t) {
  final m = t.minRiskTile;
  final byKind = t.riskByKind;
  if (m == null || byKind == null) return m;
  final w = byKind[m];
  if (w == null) return m;
  final d = t.discard.tile;
  if (byKind[d] == w && t.riskSafeForAll(d)) return d;
  if (t.riskSafeForAll(m)) return m;
  final ties = [
    for (final e in byKind.entries)
      if (e.value == w && t.riskSafeForAll(e.key)) e.key,
  ]..sort();
  return ties.isEmpty ? m : ties.first;
}

/// [shownRisk] 의 글: "안전" 또는 "1.2%".
String shownRiskText(TurnReview t, int tile, double engine) =>
    t.riskSafeForAll(tile) ? riskSafeWord : '${_f1(shownRisk(t, tile, engine))}%';

/// 말풍선의 밀기 · 접기 근거([pushFoldEvidence]): 위험 % 는 아래 위험 줄과 같은 꼴 — 보정값 "약 1.2%", 모두에게
/// 안전패면 "모두에게 안전", "가장 안전" 패는 [shownSafestTile]. 판정(밂 · 접음)은 보정 전 엔진 값으로 이미 정해져 있다.
String? pushFoldNoteDetail(TurnReview t) => pushFoldEvidence(
      t,
      riskText: (k, v) => t.riskSafeForAll(k) ? '모두에게 $riskSafeWord' : '약 ${shownRiskText(t, k, v)}',
      safest: shownSafestTile(t),
    );

/// 위협 차례의 위험 줄들: "위협 자리: 동 가 · 이 패 방총 위험 약 1.2%"(모두에게 안전패면 "… · 이 패는 모두에게 안전"),
/// "가장 안전: 5통 (0.2%)"(모두에게 안전패면 "(모두에게 안전)"). 숫자는 보정값. 위협이 없으면 빈 목록.
List<String> engineRiskLines(TurnReview t, {String Function(int seat)? seatLabel}) {
  final r = t.riskOfActual;
  if (r == null) return const [];
  final label = seatLabel ?? (s) => '${s + 1}번 자리';
  final seats = t.riskSeats.map(label).join(', ');
  final out = <String>[
    t.riskSafeForAll(t.discard.tile)
        ? '위협 자리: $seats · 이 패는 모두에게 $riskSafeWord'
        : '위협 자리: $seats · 이 패 방총 위험 약 ${shownRiskText(t, t.discard.tile, r)}',
  ];
  final m = shownSafestTile(t);
  final w = m == null ? null : t.riskByKind?[m];
  if (m != null && w != null) {
    final v = t.riskSafeForAll(m) ? '모두에게 $riskSafeWord' : shownRiskText(t, m, w);
    out.add('가장 안전: ${Tiles.name(m)} ($v)${m == t.discard.tile ? ' — 실제 버림' : ''}');
  }
  return out;
}

/// 엔진 참고값 줄 전부(실제 버림 · 추천 · 위험). 보일 것이 없으면 빈 목록.
List<String> engineLines(TurnReview t, {String Function(int seat)? seatLabel}) => [
      ?engineActualLine(t),
      ?engineRecommendLine(t),
      ...engineRiskLines(t, seatLabel: seatLabel),
    ];

/// 엔진 포함 리뷰를 내는 함수(재생 화면이 받는다 — 시험에서 바꿔 끼움).
typedef EngineReviewRunner = Future<PaifuReview> Function(Paifu p);

/// 엔진 포함 리뷰를 [compute] 로 따로 돌린다. 패보는 JSON 글로 넘기고(Paifu.toJson → fromJson),
/// 결과 [PaifuReview] 는 그대로 받는다(평범한 값 객체라 isolate 사이로 보낼 수 있음).
/// 웹에서는 compute 가 같은 스레드에서 돌아 그동안 화면이 멈춘다 — 부르는 쪽이 첫 화면을 그린 뒤 부른다.
Future<PaifuReview> computeEngineReview(Paifu p) =>
    compute(_engineReviewJob, jsonEncode(p.toJson()), debugLabel: 'paifu-engine-review');

PaifuReview _engineReviewJob(String json) =>
    reviewPaifu(Paifu.fromJson(jsonDecode(json) as Map<String, dynamic>), withEngine: true);

// ── 걸음에 붙이기 ──

/// 한 판의 평가를 재생 걸음에 붙인 것. 평가 건은 hero 가 버린 걸음(`eventIndex + 1`)에 붙는다.
class PaifuReviewIndex {
  final PaifuReview review;

  /// 걸음 → 그 걸음의 버림 평가.
  final Map<int, TurnReview> byStep;

  /// 숫자 있는 차례(graded · forced · defense · complete)가 하나라도 있는가. 없으면 리뷰 위젯을 그리지 않는다.
  final bool hasNumbers;

  /// 등급이 부정확 · 실수 · 큰 실수인 걸음(오름차순). Mortal 을 쓰면 Mortal 등급(남의 버림 결정 포함).
  final List<int> flaggedSteps;

  /// Mortal: 남의 버림(가깡) 걸음 · hero 쯔모 화료 뽑기 걸음 → 그 결정. 최선과 실제가 다르거나 규칙 위반일 때만
  /// (설계서 11절 4 — 넘겨야 했는데 울었다 / 울어야 했는데 넘겼다). Mortal 을 안 쓰면 빈 맵.
  final Map<int, MortalMove> mortalByStep;

  /// hero 가 버린 걸음 전부(평가가 붙는 걸음, 오름차순).
  late final List<int> turnSteps = [...byStep.keys]..sort();

  PaifuReviewIndex._(this.review, this.byStep, this.hasNumbers, this.flaggedSteps, [this.mortalByStep = const {}]);

  /// 엔진 없이(빠름) — 재생 화면이 처음 그릴 때.
  factory PaifuReviewIndex.of(Paifu p) => PaifuReviewIndex.fromReview(reviewPaifu(p));

  /// 이미 낸 평가(엔진 포함 등)를 걸음에 붙인다.
  factory PaifuReviewIndex.fromReview(PaifuReview r) {
    final by = {for (final t in r.turns) t.eventIndex + 1: t};
    const numbered = {ReviewStatus.graded, ReviewStatus.forced, ReviewStatus.defense, ReviewStatus.complete};
    const flagged = {ReviewGrade.inaccuracy, ReviewGrade.mistake, ReviewGrade.blunder};
    final mortal = <int, MortalMove>{};
    final g = r.mortal;
    if (g != null && r.mortalUsable) {
      for (final m in g.moves) {
        if (m.kind == MortalMoveKind.turn || m.eventIndex < 0) continue;
        if (m.differs || m.grade == MortalGrade.ruleViolation) mortal.putIfAbsent(m.eventIndex + 1, () => m);
      }
    }
    return PaifuReviewIndex._(
      r,
      by,
      r.turns.any((t) => numbered.contains(t.status)),
      {
        for (final t in r.turns)
          if (flagged.contains(t.shownGrade)) t.eventIndex + 1,
        for (final e in mortal.entries)
          if (flagged.contains(e.value.shownGrade)) e.key,
      }.toList()
        ..sort(),
      mortal,
    );
  }

  /// [step] 뒤의 첫 지적 걸음. 뒤에 없으면 처음 것으로 돌아간다. 지적이 없으면 null.
  int? nextFlagged(int step) {
    if (flaggedSteps.isEmpty) return null;
    for (final s in flaggedSteps) {
      if (s > step) return s;
    }
    return flaggedSteps.first;
  }
}

// ── 배지 ──

/// 등급 배지 색(배경, 글자). 채운 배지라 밝은·어두운 테마 모두 같은 짝을 쓴다.
(Color, Color) gradeColors(ReviewGrade g) => switch (g) {
      ReviewGrade.best => (const Color(0xFF2E7D32), Colors.white),
      ReviewGrade.good => (const Color(0xFF7CB342), Colors.black),
      ReviewGrade.inaccuracy => (const Color(0xFFFBC02D), Colors.black),
      ReviewGrade.mistake => (const Color(0xFFF57C00), Colors.black),
      ReviewGrade.blunder => (const Color(0xFFC62828), Colors.white),
    };

/// 배지가 붙는 차례인가: graded(등급) · defense(수비) · complete(화료 형태).
/// Mortal 결정이 붙은 차례는 Mortal 등급이 있거나 규칙 위반일 때(짐작 손패 · 리치 중은 배지 없음).
bool hasReviewBadge(TurnReview t) {
  final m = t.mortal;
  if (m != null) return m.shownGrade != null || (!m.guessed && m.grade == MortalGrade.ruleViolation);
  return t.status == ReviewStatus.graded || t.status == ReviewStatus.defense || t.status == ReviewStatus.complete;
}

/// 작은 배지. [hasReviewBadge] 가 거짓인 차례에는 빈 칸.
class ReviewBadge extends StatelessWidget {
  final TurnReview turn;
  const ReviewBadge(this.turn, {super.key});

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final scheme = theme.colorScheme;
    final t = turn;
    final grade = t.mortal != null ? t.shownGrade : t.grade;
    final String label;
    final Color bg, fg;
    if (t.mortal != null) {
      if (grade != null) {
        label = reviewGradeName(grade);
        (bg, fg) = gradeColors(grade);
      } else if (hasReviewBadge(t)) {
        (label, bg, fg) = ('규칙 위반', scheme.errorContainer, scheme.onErrorContainer);
      } else {
        return const SizedBox.shrink();
      }
    } else if (t.status == ReviewStatus.graded && grade != null) {
      label = reviewGradeName(grade);
      (bg, fg) = gradeColors(grade);
    } else if (t.status == ReviewStatus.defense) {
      (label, bg, fg) = ('수비', scheme.secondaryContainer, scheme.onSecondaryContainer);
    } else if (t.status == ReviewStatus.complete) {
      (label, bg, fg) = ('화료 형태', scheme.tertiaryContainer, scheme.onTertiaryContainer);
    } else {
      return const SizedBox.shrink();
    }
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 6, vertical: 2),
      decoration: BoxDecoration(color: bg, borderRadius: BorderRadius.circular(4)),
      child: Text(
        label,
        maxLines: 1,
        style: theme.textTheme.labelSmall?.copyWith(color: fg, fontWeight: FontWeight.w700, height: 1.2),
      ),
    );
  }
}


// ── 등급 아이콘(4절) ──

/// 등급 아이콘 글자: 최선 ★ · 좋음 ✓ · 부정확 ?! · 실수 ? · 큰 실수 ??. ★ · ✓ 는 Material 아이콘으로 그린다.
String gradeGlyph(ReviewGrade g) => switch (g) {
      ReviewGrade.best => '★',
      ReviewGrade.good => '✓',
      ReviewGrade.inaccuracy => '?!',
      ReviewGrade.mistake => '?',
      ReviewGrade.blunder => '??',
    };

/// 등급 색 동그라미 + 모양(색만으로 가르지 않음).
class ReviewGradeIcon extends StatelessWidget {
  final ReviewGrade grade;
  final double size;
  const ReviewGradeIcon(this.grade, {super.key, this.size = 20});

  @override
  Widget build(BuildContext context) {
    final (bg, fg) = gradeColors(grade);
    final Widget glyph = switch (grade) {
      ReviewGrade.best => Icon(Icons.star, size: size * 0.72, color: fg),
      ReviewGrade.good => Icon(Icons.check, size: size * 0.72, color: fg),
      _ => Text(
          gradeGlyph(grade),
          textScaler: TextScaler.noScaling,
          style: TextStyle(fontSize: size * 0.5, height: 1, fontWeight: FontWeight.w900, color: fg),
        ),
    };
    return Semantics(
      label: gradeName(grade),
      child: Container(
        width: size,
        height: size,
        alignment: Alignment.center,
        decoration: BoxDecoration(
          color: bg,
          shape: BoxShape.circle,
          border: Border.all(color: Colors.white, width: size * 0.06),
        ),
        child: glyph,
      ),
    );
  }
}

/// 단계 아이콘: 배패 깃발 · 리치 번개 · 끝 결승기.
IconData stageIcon(ReviewStageKind k) => switch (k) {
      ReviewStageKind.start => Icons.flag_outlined,
      ReviewStageKind.riichi => Icons.bolt,
      ReviewStageKind.end => Icons.sports_score,
    };

// ── 말풍선(3-3 · 3-4) ──

/// 탁자 위 말풍선. 높이가 늘 [heightOf] 라 걸음을 넘겨도 탁자가 흔들리지 않는다(글자 배율만 따름 — 태블릿 키오스크는 1.25배).
/// 줄은 제목 1 + 두 줄 비교 0~2 + 문장 최대 2(7절: 펼치기 전 다섯 줄 이하).
class ReviewBubble extends StatelessWidget {
  /// 다섯 줄(제목 줄 + 네 줄)이 들어가는 높이. 본문 한 줄 = 14 × 1.43(bodyMedium) × 글자 배율.
  /// 좁은 기둥([ReviewNarrowScope], 17절)에서는 글을 줄바꿈하므로 제목 두 줄 + 표시 줄 + 본문 여섯 줄.
  static double heightOf(BuildContext context) {
    final line = MediaQuery.textScalerOf(context).scale(14) * 1.43;
    final titleRow = line > 22 ? line : 22.0;
    if (ReviewNarrowScope.of(context)) {
      return (2 * titleRow + titleRow + 6 * line + 2 + 16 + 2 + 4).ceilToDouble();
    }
    return (titleRow + 4 * line + 2 + 16 + 2 + 4).ceilToDouble();
  }

  /// 이 말풍선이 보이는 걸음(시험용).
  final int step;
  final Widget? icon;
  final String title;

  /// 구석의 숫자 하나("−5장" · "샹텐 후퇴"). null 이면 비움.
  final String? corner;
  final List<String> lines;
  final String? sentence;

  /// 밀기 · 접기 한 줄(설계서 docs/push_fold_design_1122.md 7절 — 수비 제목 바로 아래): 앞말([pushFoldHeadline], 굵게)
  /// + 근거([pushFoldNoteDetail]). 접는 자리에서 밀었거나 접은 차례만, 그 밖은 null.
  final String? pushFoldNote;
  final String? pushFoldDetail;

  /// 밂: 앞말이 길어 좁은 화면에서 두 줄로 접히므로 근거까지 석 줄, 문장은 한 줄. 접음: 두 줄 · 문장 두 줄. 합은 늘 넷.
  final bool pushFoldLong;

  /// 내 버림이 아닌 걸음: 한 줄 회색.
  final bool muted;

  /// 등급 출처 표시("Mortal" · "엔진" · 불러오는 중이면 "Mortal…"). null 이면 그리지 않는다(Mortal 을 안 쓰는 빌드 — 지금과 같음).
  final String? source;

  /// 출처 표시를 눌렀을 때(Mortal 다시 불러오기). null 이면 누를 수 없음.
  final VoidCallback? onSource;

  const ReviewBubble({
    super.key,
    required this.step,
    this.icon,
    required this.title,
    this.corner,
    this.lines = const [],
    this.sentence,
    this.pushFoldNote,
    this.pushFoldDetail,
    this.pushFoldLong = false,
    this.muted = false,
    this.source,
    this.onSource,
  });

  /// 내 버림 걸음. [sentence] 를 주면(LLM 해설 등) 코드 문장 대신 그것을 쓴다.
  /// 접는 자리(밂 · 접음)면 밀기 · 접기 한 줄을 제목 아래 따로 보이고, 코드 문장에는 붙이지 않는다(겹치지 않게).
  /// Mortal 결정이 붙은 차례([TurnReview.mortal])는 등급 · 최선 · 숫자(순위 — 20절부터 확률은 안 보임) 모두 Mortal 로 쓰고 엔진 숫자 ·
  /// 밀기 · 접기 줄은 보이지 않는다(설계서 docs/mortal_review_design_1201.md 12절). [source] 는 출처 표시("Mortal" · "엔진").
  factory ReviewBubble.turn(TurnReview t,
      {Key? key, required int step, String? sentence, String? source, VoidCallback? onSource}) {
    final m = t.mortal;
    // 밀기 · 접기(엔진 위험 · 샹텐으로 낸 판정)는 Mortal 등급 옆에서 거꾸로 읽힐 수 있어 Mortal 차례에는 뺀다(12절 3).
    final pf = m != null ? null : pushFoldHeadline(t);
    final shown = t.shownGrade;
    return ReviewBubble(
      key: key,
      step: step,
      icon: shown != null ? ReviewGradeIcon(shown, size: 22) : null,
      title: m != null ? mortalTurnTitle(t) : reviewTitle(t),
      corner: m != null ? mortalTurnCorner(t) : reviewCorner(t),
      lines: m != null ? mortalTurnLines(t) : reviewCompareLines(t),
      sentence: sentence ?? (m != null ? mortalTurnSentence(t) : reviewSentence(t, withPushFold: false)),
      pushFoldNote: pf,
      pushFoldDetail: pf == null ? null : pushFoldNoteDetail(t),
      pushFoldLong: pf != null && t.pushFold?.action == PushFoldAction.push,
      source: source,
      onSource: onSource,
    );
  }

  /// Mortal: 남의 버림(가깡)에 대한 내 응답(넘김 · 울기 · 론) 또는 쯔모 화료 결정. 최선과 실제가 다를 때만 보인다.
  /// [title] 은 [mortalCallTitle] 등으로 화면이 만든다.
  factory ReviewBubble.mortalMove(MortalMove m,
          {Key? key, required int step, required String title, String? source, VoidCallback? onSource}) =>
      ReviewBubble(
        key: key,
        step: step,
        icon: m.shownGrade != null ? ReviewGradeIcon(m.shownGrade!, size: 22) : null,
        title: title,
        lines: mortalCallLines(m),
        sentence: mortalCallSentence(m),
        source: source,
        onSource: onSource,
      );

  /// 단계 걸음.
  factory ReviewBubble.stage(ReviewStage s, {Key? key, required int step, required String sentence}) => ReviewBubble(
        key: key,
        step: step,
        icon: Icon(stageIcon(s.kind), size: 22),
        title: stageName(s.kind),
        sentence: sentence,
      );

  /// 남의 걸음 · 뽑는 걸음: 한 줄만 회색.
  factory ReviewBubble.plain(String text, {Key? key, required int step}) =>
      ReviewBubble(key: key, step: step, title: text, muted: true);

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final scheme = theme.colorScheme;
    final body = theme.textTheme.bodyMedium;
    final muteStyle = body?.copyWith(color: scheme.onSurfaceVariant);
    final c = corner;
    final narrow = ReviewNarrowScope.of(context);
    final cornerTag = c == null
        ? null
        : Container(
            key: const ValueKey('paifu-bubble-corner'),
            margin: const EdgeInsets.only(left: 6),
            padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 2),
            decoration: BoxDecoration(color: scheme.inverseSurface, borderRadius: BorderRadius.circular(6)),
            child: Text(c,
                maxLines: 1,
                overflow: TextOverflow.ellipsis,
                style: theme.textTheme.labelMedium?.copyWith(color: scheme.onInverseSurface, fontWeight: FontWeight.w700)),
          );
    final titleText = Text(
      title,
      key: const ValueKey('paifu-bubble-title'),
      maxLines: narrow ? 2 : 1,
      overflow: TextOverflow.ellipsis,
      style: muted ? muteStyle : theme.textTheme.titleSmall?.copyWith(fontWeight: FontWeight.w700),
    );
    // 좁은 기둥: 제목은 두 줄까지, 출처 · 구석 표시는 그 아래 줄, 본문 글은 줄바꿈.
    final head = narrow
        ? <Widget>[
            Row(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                if (icon != null) ...[icon!, const SizedBox(width: 6)],
                Expanded(child: titleText),
              ],
            ),
            if (source != null || cornerTag != null)
              Padding(
                padding: const EdgeInsets.only(top: 2, bottom: 2),
                child: Wrap(
                  spacing: 0,
                  runSpacing: 2,
                  children: [
                    if (source != null) _SourceTag(source!, onTap: onSource),
                    ?cornerTag,
                  ],
                ),
              ),
          ]
        : <Widget>[
            Row(
              children: [
                if (icon != null) ...[icon!, const SizedBox(width: 8)],
                Expanded(child: titleText),
                if (source != null) _SourceTag(source!, onTap: onSource),
                ?cornerTag,
              ],
            ),
          ];
    return Container(
      key: const ValueKey('paifu-bubble'),
      height: heightOf(context),
      padding: const EdgeInsets.fromLTRB(12, 8, 12, 8),
      decoration: BoxDecoration(
        color: scheme.surfaceContainerHigh,
        borderRadius: BorderRadius.circular(12),
        border: Border.all(color: scheme.outlineVariant),
      ),
      // 글꼴이 달라 한 줄이 넘쳐도 오류 대신 잘라 보인다(높이는 그대로).
      child: SingleChildScrollView(
        physics: const NeverScrollableScrollPhysics(),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            ...head,
            for (final (i, l) in lines.indexed)
              Text(l,
                  key: ValueKey('paifu-bubble-line-$i'),
                  maxLines: narrow ? 2 : 1,
                  overflow: TextOverflow.ellipsis,
                  style: body?.copyWith(fontWeight: FontWeight.w500)),
            if (pushFoldNote != null)
              Text.rich(
                TextSpan(children: [
                  TextSpan(text: pushFoldNote, style: const TextStyle(fontWeight: FontWeight.w700)),
                  if (pushFoldDetail != null)
                    TextSpan(text: ' $pushFoldDetail', style: TextStyle(color: scheme.onSurfaceVariant)),
                ]),
                key: const ValueKey('paifu-bubble-pushfold'),
                maxLines: narrow ? 4 : (pushFoldLong ? 3 : 2),
                overflow: TextOverflow.ellipsis,
                style: body,
              ),
            if (sentence != null)
              Padding(
                padding: const EdgeInsets.only(top: 2),
                child: Text(
                  sentence!,
                  key: const ValueKey('paifu-bubble-sentence'),
                  maxLines: narrow ? 4 : (pushFoldNote == null ? 2 : (pushFoldLong ? 1 : 2)),
                  overflow: TextOverflow.ellipsis,
                  style: body,
                ),
              ),
          ],
        ),
      ),
    );
  }
}

/// 가로 복기 화면의 좁은 오른쪽 기둥(설계서 17절) 안인지 — 그 안의 말풍선은 글을 줄바꿈하고 키가 크다.
class ReviewNarrowScope extends InheritedWidget {
  final bool narrow;
  const ReviewNarrowScope({super.key, required this.narrow, required super.child});

  static bool of(BuildContext context) =>
      context.dependOnInheritedWidgetOfExactType<ReviewNarrowScope>()?.narrow ?? false;

  @override
  bool updateShouldNotify(ReviewNarrowScope old) => old.narrow != narrow;
}

/// 말풍선 제목 줄 끝의 등급 출처 표시(작은 테두리 글). 누를 수 있으면 다시 불러오기 아이콘.
class _SourceTag extends StatelessWidget {
  final String text;
  final VoidCallback? onTap;
  const _SourceTag(this.text, {this.onTap});

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final scheme = theme.colorScheme;
    final tag = Container(
      key: const ValueKey('paifu-bubble-source'),
      margin: const EdgeInsets.only(left: 6),
      padding: const EdgeInsets.symmetric(horizontal: 6, vertical: 1),
      decoration: BoxDecoration(
        border: Border.all(color: scheme.outline),
        borderRadius: BorderRadius.circular(6),
      ),
      child: Row(
        mainAxisSize: MainAxisSize.min,
        children: [
          // 좁은 기둥(17절)에서는 칸이 좁아 글이 줄어든다(넘치지 않음).
          Flexible(
            child: Text(text,
                maxLines: 1,
                overflow: TextOverflow.ellipsis,
                style: theme.textTheme.labelSmall?.copyWith(color: scheme.onSurfaceVariant)),
          ),
          if (onTap != null) ...[
            const SizedBox(width: 2),
            Icon(Icons.refresh, size: 12, color: scheme.onSurfaceVariant),
          ],
        ],
      ),
    );
    final t = onTap;
    return t == null ? tag : Tooltip(message: 'Mortal 등급 다시 불러오기', child: InkWell(onTap: t, child: tag));
  }
}

// ── 펼침: Mortal 후보 순위(11절 4) ──

/// Mortal 후보 패널(설계서 docs/mortal_review_design_1201.md 13절 2 — 마작일번가 AI 패보 해석의 정보 짜임, 우리 테마):
/// 머리 "AI 선택 참고 2 / 10"(내 수 순위 / 합법 행동 수), 대표 결정의 후보 1 ~ 5위(한 줄에 하나 — 순위 · 행동, 20절부터 확률 없음,
/// 내 수 줄은 강조 + "내 수", top 5 밖이면 맨 끝에 "7 북 · 내 수"), 그 아래 "내 선택" · "AI 선택" 두 칸. 같은 차례에 결정이
/// 더 있으면(리치 선언 → 리치 버림, 깡 → 영상패 뒤 버림) 그 후보 순위를 한 줄씩 덧붙인다. Mortal 이 없는 차례는 그리지 않는다.
/// Mortal 차례의 "후보" 펼침은 엔진 후보([ReviewCandidates]) 대신 이것만 보인다(12절).
class MortalCandidates extends StatelessWidget {
  final TurnReview? turn;
  const MortalCandidates(this.turn, {super.key});

  @override
  Widget build(BuildContext context) {
    final t = turn;
    final m = t?.mortal;
    if (t == null || m == null) return const SizedBox.shrink();
    final theme = Theme.of(context);
    final scheme = theme.colorScheme;
    final small = theme.textTheme.bodySmall;
    final body = theme.textTheme.bodyMedium;
    final head = m.headline;
    final d = head.decision;
    final (mine, ai) = mortalChoiceTexts(t);

    Widget row(int rank, String action, double? p, {required bool isMine, Key? key}) => Container(
          key: key,
          margin: const EdgeInsets.only(top: 2),
          padding: const EdgeInsets.symmetric(horizontal: 6, vertical: 3),
          decoration: isMine
              ? BoxDecoration(color: scheme.primaryContainer, borderRadius: BorderRadius.circular(6))
              : null,
          child: Row(
            children: [
              SizedBox(width: 22, child: Text('$rank', style: body?.copyWith(fontWeight: FontWeight.w700))),
              Expanded(
                child: Text(
                  isMine ? '$action · 내 수' : action,
                  maxLines: 1,
                  overflow: TextOverflow.ellipsis,
                  style: body?.copyWith(
                    fontWeight: isMine ? FontWeight.w700 : FontWeight.w400,
                    color: isMine ? scheme.onPrimaryContainer : null,
                  ),
                ),
              ),
            ],
          ),
        );

    Widget choice(String label, String text, Key key) => Expanded(
          child: Container(
            key: key,
            padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 6),
            decoration: BoxDecoration(
              border: Border.all(color: scheme.outlineVariant),
              borderRadius: BorderRadius.circular(8),
            ),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(label, style: small?.copyWith(color: scheme.onSurfaceVariant)),
                Text(text,
                    maxLines: 1,
                    overflow: TextOverflow.ellipsis,
                    style: body?.copyWith(fontWeight: FontWeight.w700)),
              ],
            ),
          ),
        );

    final inTop = d.top.any((o) => o.action == d.actual);
    return Column(
      key: const ValueKey('paifu-fold-mortal'),
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        Text(mortalPanelHead(d),
            key: const ValueKey('paifu-mortal-head'),
            style: theme.textTheme.titleSmall?.copyWith(fontWeight: FontWeight.w700)),
        for (final (i, o) in d.top.indexed)
          row(i + 1, mortalActionText(o.action), o.p,
              isMine: o.action == d.actual,
              key: ValueKey(o.action == d.actual ? 'paifu-mortal-mine' : 'paifu-mortal-row-$i')),
        if (!inTop && d.rank != null)
          row(d.rank!, mortalActionText(d.actual), d.pActual, isMine: true, key: const ValueKey('paifu-mortal-mine')),
        const SizedBox(height: 6),
        Row(
          children: [
            choice('내 선택', mine, const ValueKey('paifu-mortal-my-choice')),
            const SizedBox(width: 6),
            choice('AI 선택', ai, const ValueKey('paifu-mortal-ai-choice')),
          ],
        ),
        for (final mv in m.moves)
          if (!identical(mv, head))
            Padding(
              padding: const EdgeInsets.only(top: 4),
              child: Text('${mortalTriggerText(mv.decision)}: ${mortalTopLine(mv.decision)}', style: small),
            ),
      ],
    );
  }
}

// ── 수 띠(3-5) ──

/// 띠의 한 칸. [grade] 는 등급이 매겨진 내 버림에만.
class StripEntry {
  final String label;
  final bool mine;
  final ReviewGrade? grade;
  const StripEntry(this.label, {this.mine = false, this.grade});
}

/// 띠의 칸 위젯(시험에서 지금 걸음을 찾을 때 [current] 를 본다).
class ReviewStripItem extends StatelessWidget {
  final int step;
  final StripEntry entry;
  final bool current;
  final VoidCallback onTap;
  const ReviewStripItem({super.key, required this.step, required this.entry, required this.current, required this.onTap});

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final scheme = theme.colorScheme;
    final e = entry;
    final style = theme.textTheme.labelMedium?.copyWith(
      fontWeight: e.mine ? FontWeight.w700 : FontWeight.w400,
      color: e.mine ? scheme.onSurface : scheme.onSurfaceVariant.withAlpha(160),
    );
    return InkWell(
      onTap: onTap,
      child: Container(
        decoration: BoxDecoration(
          color: current ? scheme.primary.withAlpha(30) : null,
          border: Border(bottom: BorderSide(color: current ? scheme.primary : Colors.transparent, width: 3)),
        ),
        padding: const EdgeInsets.symmetric(horizontal: 4),
        alignment: Alignment.center,
        child: Row(
          mainAxisSize: MainAxisSize.min,
          children: [
            Flexible(child: Text(e.label, maxLines: 1, overflow: TextOverflow.clip, style: style)),
            if (e.grade != null) ...[const SizedBox(width: 3), ReviewGradeIcon(e.grade!, size: 16)],
          ],
        ),
      ),
    );
  }
}

/// 아래 가로 수 띠: ‹ [걸음들] › + 단계 아이콘 + "다음 지적". 지금 걸음은 가운데로 굴린다.
class ReviewMoveStrip extends StatefulWidget {
  static const itemWidth = 74.0;
  static const barHeight = 44.0;

  final List<StripEntry> entries;
  final int step;
  final ValueChanged<int> onGo;
  final List<ReviewStage> stages;
  final ValueChanged<ReviewStage> onStage;

  /// "다음 지적"(null 이면 비활성).
  final VoidCallback? onNextFlag;

  const ReviewMoveStrip({
    super.key,
    required this.entries,
    required this.step,
    required this.onGo,
    this.stages = const [],
    required this.onStage,
    this.onNextFlag,
  });

  @override
  State<ReviewMoveStrip> createState() => _ReviewMoveStripState();
}

class _ReviewMoveStripState extends State<ReviewMoveStrip> {
  final _scroll = ScrollController();

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addPostFrameCallback((_) => _center(animate: false));
  }

  @override
  void didUpdateWidget(covariant ReviewMoveStrip old) {
    super.didUpdateWidget(old);
    if (old.step != widget.step) WidgetsBinding.instance.addPostFrameCallback((_) => _center());
  }

  void _center({bool animate = true}) {
    if (!mounted || !_scroll.hasClients) return;
    final pos = _scroll.position;
    final target = (widget.step * ReviewMoveStrip.itemWidth + ReviewMoveStrip.itemWidth / 2 - pos.viewportDimension / 2)
        .clamp(0.0, pos.maxScrollExtent);
    if (animate) {
      _scroll.animateTo(target, duration: const Duration(milliseconds: 150), curve: Curves.easeOut);
    } else {
      _scroll.jumpTo(target);
    }
  }

  @override
  void dispose() {
    _scroll.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final w = widget;
    final n = w.entries.length;
    // 단계 아이콘은 종류마다 하나(같은 종류가 둘이면 앞의 것).
    final byKind = <ReviewStageKind, ReviewStage>{};
    for (final s in w.stages) {
      byKind.putIfAbsent(s.kind, () => s);
    }
    const dense = VisualDensity(horizontal: -4, vertical: -4);
    return SizedBox(
      key: const ValueKey('paifu-strip'),
      height: ReviewMoveStrip.barHeight,
      child: Row(
        children: [
          IconButton(
            key: const ValueKey('paifu-strip-prev'),
            tooltip: '이전',
            visualDensity: dense,
            icon: const Icon(Icons.chevron_left),
            onPressed: w.step > 0 ? () => w.onGo(w.step - 1) : null,
          ),
          Expanded(
            child: ListView.builder(
              controller: _scroll,
              scrollDirection: Axis.horizontal,
              itemExtent: ReviewMoveStrip.itemWidth,
              itemCount: n,
              itemBuilder: (context, i) => ReviewStripItem(
                key: ValueKey('paifu-strip-$i'),
                step: i,
                entry: w.entries[i],
                current: i == w.step,
                onTap: () => w.onGo(i),
              ),
            ),
          ),
          IconButton(
            key: const ValueKey('paifu-strip-next'),
            tooltip: '다음 걸음',
            visualDensity: dense,
            icon: const Icon(Icons.chevron_right),
            onPressed: w.step < n - 1 ? () => w.onGo(w.step + 1) : null,
          ),
          for (final k in ReviewStageKind.values)
            if (byKind[k] != null)
              IconButton(
                key: ValueKey('paifu-stage-${k.name}'),
                tooltip: stageName(k),
                visualDensity: dense,
                iconSize: 20,
                icon: Icon(stageIcon(k)),
                onPressed: () => w.onStage(byKind[k]!),
              ),
          IconButton(
            key: const ValueKey('paifu-review-next'),
            tooltip: '다음 지적',
            visualDensity: dense,
            iconSize: 20,
            icon: const Icon(Icons.flag),
            onPressed: w.onNextFlag,
          ),
        ],
      ),
    );
  }
}

// ── 펼침: 후보(3-9) ──

/// 후보 목록: 위에서 3개 + 실제 버림이 그 안에 없으면 실제 버림. 패 · 샹텐 · 장수와 "실제" · "최선" 표시.
class ReviewCandidates extends StatelessWidget {
  final TurnReview? turn;
  const ReviewCandidates(this.turn, {super.key});

  static List<DiscardOption> candidatesOf(TurnReview t) {
    final top = t.options.take(3).toList();
    final a = t.actual;
    if (a != null && !top.any((o) => o.tile == a.tile)) top.add(a);
    return top;
  }

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final scheme = theme.colorScheme;
    final t = turn;
    final small = theme.textTheme.bodySmall;
    final head = Text('후보', style: theme.textTheme.titleSmall?.copyWith(fontWeight: FontWeight.w700));
    if (t == null || t.options.isEmpty) {
      return Column(
        key: const ValueKey('paifu-fold-candidates'),
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [head, Text('이 걸음은 후보가 없습니다', style: small?.copyWith(color: scheme.onSurfaceVariant))],
      );
    }
    final bests = bestTiles(t).toSet();
    return Column(
      key: const ValueKey('paifu-fold-candidates'),
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        head,
        for (final o in candidatesOf(t))
          Padding(
            padding: const EdgeInsets.only(top: 3),
            child: Row(
              children: [
                TileView(o.tile,
                    red: o.tile == t.discard.tile && t.discard.red, width: 20, highlighted: o.tile == t.discard.tile),
                const SizedBox(width: 6),
                Flexible(
                  child: Text(
                    '${shantenText(o.shanten)} · ${ukeireWord(o.shanten)} ${o.ukeire.total}장',
                    maxLines: 1,
                    overflow: TextOverflow.ellipsis,
                    style: small?.copyWith(fontWeight: o.tile == t.discard.tile ? FontWeight.w700 : FontWeight.w400),
                  ),
                ),
                if (o.tile == t.discard.tile)
                  Padding(
                    padding: const EdgeInsets.only(left: 6),
                    child: Text('실제', style: small?.copyWith(color: scheme.primary, fontWeight: FontWeight.w700)),
                  ),
                if (bests.contains(o.tile))
                  Padding(
                    padding: const EdgeInsets.only(left: 6),
                    child: Text('최선',
                        style: small?.copyWith(color: const Color(0xFF2E7D32), fontWeight: FontWeight.w700)),
                  ),
              ],
            ),
          ),
      ],
    );
  }
}

// ── 펼침: 참고값(3-9) ──

/// 참고값 제목(공개 도구 이름 + 등급과 따로 셈).
const engineFoldTitle = '참고값 (공개 마작 도구 mahjong-helper 계산 · 등급과 따로 셈)';

/// 참고값 세 줄: 점수 · 화료까지 본 추천 / 이 패 방총 위험(위협이 있을 때 — 보정값, 모두에게 안전패면 "안전") /
/// 가장 안전한 패(위협이 있을 때).
/// 추천은 샹텐을 지키는 후보 중 엔진 1위(후퇴 권장은 보이지 않음 — [engineRecommendLine] 과 같은 고름).
/// 그 패가 말풍선의 최선(동률 포함 — Mortal 차례면 Mortal 최선 패)과 같으면 "말풍선의 최선과 같음". 엔진 칸이 없으면 빈 목록.
List<String> engineFoldLines(TurnReview t, {String Function(int seat)? seatLabel}) {
  final out = <String>[];
  final l = t.mh;
  if (l != null) {
    RankedDiscard? top;
    for (final d in l) {
      if (!d.isBackward) {
        top = d;
        break;
      }
    }
    if (top != null) {
      final m = t.mortal;
      final bubbleBest = m == null ? bestTiles(t) : [?tileOfMjai(m.headline.decision.best)];
      final note = bubbleBest.contains(top.tile)
          ? ' — 말풍선의 최선과 같음'
          : (top.tile == t.discard.tile ? ' — 실제 버림과 같음' : '');
      out.add('점수 · 화료까지 본 추천: ${Tiles.name(top.tile)}$note');
    }
  }
  final r = t.riskOfActual;
  if (r != null) {
    final label = seatLabel ?? (s) => '${s + 1}번 자리';
    final v = t.riskSafeForAll(t.discard.tile) ? riskSafeWord : '약 ${shownRiskText(t, t.discard.tile, r)}';
    out.add('이 패 방총 위험: $v (위협: ${t.riskSeats.map(label).join(', ')})');
    final m = shownSafestTile(t);
    if (m != null) out.add('가장 안전한 패: ${Tiles.name(m)}${m == t.discard.tile ? ' — 실제 버림' : ''}');
  }
  return out;
}

/// "참고값" 펼침: 제목(누르면 도움말) + [engineFoldLines] + "자세히"(후보 표). 계산 중이면 한 줄.
class EngineReviewFold extends StatefulWidget {
  final TurnReview? turn;
  final EngineReviewStatus engine;
  final String Function(int seat)? seatLabel;
  const EngineReviewFold({super.key, required this.turn, required this.engine, this.seatLabel});

  @override
  State<EngineReviewFold> createState() => _EngineReviewFoldState();
}

class _EngineReviewFoldState extends State<EngineReviewFold> {
  bool _detail = false;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final scheme = theme.colorScheme;
    final small = theme.textTheme.bodySmall;
    final muted = small?.copyWith(color: scheme.onSurfaceVariant);
    final t = widget.turn;
    final children = <Widget>[
      Tooltip(
        message: engineReviewTooltip,
        triggerMode: TooltipTriggerMode.tap,
        child: Text.rich(
          TextSpan(children: [
            TextSpan(text: engineFoldTitle, style: small?.copyWith(fontWeight: FontWeight.w700)),
            WidgetSpan(
              alignment: PlaceholderAlignment.middle,
              child: Padding(
                padding: const EdgeInsets.only(left: 2),
                child: Icon(Icons.info_outline, size: 14, color: scheme.onSurfaceVariant),
              ),
            ),
          ]),
        ),
      ),
    ];
    var lines = const <String>[];
    if (t == null || t.status == ReviewStatus.forced) {
      children.add(Text('이 걸음은 참고값이 없습니다', style: muted));
    } else {
      switch (widget.engine) {
        case EngineReviewStatus.pending:
          children.add(Text(engineReviewPending, key: const ValueKey('paifu-review-engine-pending'), style: muted));
        case EngineReviewStatus.off:
        case EngineReviewStatus.failed:
          children.add(Text('이 걸음은 참고값이 없습니다', style: muted));
        case EngineReviewStatus.ready:
          lines = engineFoldLines(t, seatLabel: widget.seatLabel);
          if (lines.isEmpty) children.add(Text('이 걸음은 참고값이 없습니다', style: muted));
      }
    }
    for (final l in lines) {
      children.add(Padding(padding: const EdgeInsets.only(top: 2), child: Text(l, style: small)));
    }
    final mh = t?.mh;
    if (t != null && lines.isNotEmpty && mh != null && mh.isNotEmpty) {
      children.add(Align(
        alignment: Alignment.centerRight,
        child: TextButton(
          key: const ValueKey('paifu-engine-detail'),
          style: TextButton.styleFrom(visualDensity: VisualDensity.compact),
          onPressed: () => setState(() => _detail = !_detail),
          child: Text(_detail ? '자세히 접기' : '자세히'),
        ),
      ));
      if (_detail) children.add(EngineCandidateTable(t));
    }
    return Column(
      key: const ValueKey('paifu-review-engine'),
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: children,
    );
  }
}

/// "자세히": 엔진 후보마다 한 줄인 표(숙련자용). 열은 버릴 패 · 샹텐 · 유효패 · 개량 뒤 평균 · 화료율(텐파이 후보가
/// 있을 때) · 이 패 방총 위험(위협이 있을 때 — 보정값, 모두에게 안전패면 "안전") · 국수지. AI 선택 확률 열은 없다.
class EngineCandidateTable extends StatelessWidget {
  final TurnReview turn;
  const EngineCandidateTable(this.turn, {super.key});

  /// 머리 줄(시험용).
  static List<String> headOf(TurnReview t) {
    final list = t.mh ?? const <RankedDiscard>[];
    return [
      '버릴 패',
      '샹텐',
      '유효패',
      '개량 뒤 평균',
      if (list.any((d) => d.shanten <= 0)) '화료율',
      if (t.riskByKind != null) '방총 위험',
      '국수지',
    ];
  }

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final small = theme.textTheme.bodySmall;
    final bold = small?.copyWith(fontWeight: FontWeight.w700);
    final t = turn;
    final list = t.mh ?? const <RankedDiscard>[];
    final tenpai = list.any((d) => d.shanten <= 0);
    final risk = t.riskByKind;
    String num1(double x) => x.isFinite ? _f1(x) : '—';
    Widget cell(String s, {TextStyle? style}) =>
        Padding(padding: const EdgeInsets.symmetric(horizontal: 6, vertical: 2), child: Text(s, style: style ?? small));
    return SingleChildScrollView(
      key: const ValueKey('paifu-engine-table'),
      scrollDirection: Axis.horizontal,
      child: Table(
        defaultColumnWidth: const IntrinsicColumnWidth(),
        children: [
          TableRow(children: [for (final h in headOf(t)) cell(h, style: bold)]),
          for (final d in list)
            TableRow(
              children: [
                cell('${Tiles.name(d.tile)}${d.tile == t.discard.tile ? ' (실제)' : ''}',
                    style: d.tile == t.discard.tile ? bold : null),
                cell('${shantenText(d.shanten)}${d.isBackward ? ' (후퇴)' : ''}'),
                cell('${d.waitsCount}장'),
                cell(num1(d.avgImproveWaitsCount)),
                if (tenpai) cell(d.shanten <= 0 ? '${num1(d.agariRate)}%' : '—'),
                if (risk != null) cell(risk[d.tile] == null ? '—' : shownRiskText(t, d.tile, risk[d.tile]!)),
                cell(d.roundPoint.isFinite && d.roundPoint > 0 ? '${d.roundPoint.round()}' : '—'),
              ],
            ),
        ],
      ),
    );
  }
}

// ── 최선 보기: 손패 위 막대(3-9) ──

/// 손패 한 종류 위 막대. [frac] 은 샹텐을 지키는 후보 중 가장 많은 유효패를 1 로 둔 비율(뒤로 가는 후보는 0).
class HandBar {
  final int tile;
  final int total;
  final double frac;

  /// 최선 후보(동률 모두).
  final bool best;

  /// 실제로 버린 패.
  final bool actual;

  /// 샹텐이 뒤로 가는 후보: 막대 대신 회색 점.
  final bool backward;

  const HandBar({
    required this.tile,
    required this.total,
    required this.frac,
    required this.best,
    required this.actual,
    required this.backward,
  });
}

/// 차례 하나의 막대들(패 종류 → 막대). 숫자 없는 차례는 빈 맵.
Map<int, HandBar> handBars(TurnReview t) {
  final b = t.best;
  if (b == null || t.options.isEmpty) return const {};
  var max = 0;
  for (final o in t.options) {
    if (o.shanten == b.shanten && o.ukeire.total > max) max = o.ukeire.total;
  }
  final bests = bestTiles(t).toSet();
  return {
    for (final o in t.options)
      o.tile: HandBar(
        tile: o.tile,
        total: o.ukeire.total,
        frac: o.shanten > b.shanten || max == 0 ? 0 : o.ukeire.total / max,
        best: bests.contains(o.tile),
        actual: o.tile == t.discard.tile,
        backward: o.shanten > b.shanten,
      ),
  };
}

/// 버리기 전 손패 줄: [row](손패 기록 순서, 적5 표시 그대로) + 떼어 둔 뽑은 패 [drawn] + 흐리게 되돌린 버림의 자리 [ghost]
/// (row 의 인덱스, −1 이면 [drawn]).
class BeforeHand {
  final List<PaifuTile> row;
  final PaifuTile? drawn;
  final int ghost;
  const BeforeHand(this.row, this.drawn, this.ghost);

  /// 그리는 순서대로 전부(row 다음 drawn).
  List<PaifuTile> get all => [...row, ?drawn];
}

/// 차례 [t] 의 버리기 전 손패 줄. 평가는 버린 뒤 걸음에 붙어 있어 그때 탁자 손패는 13장이라, 최선 보기 때는 이것으로
/// 바꿔 그린다. 줄은 직전 뽑기 사건(손패 + 뽑은 패) → 직전 울기 사건 → 버림 사건(버린 뒤 손패 + 버린 패를 오른쪽에)
/// 순으로 찾고, 적5 는 그 손패 기록의 표시를 그대로 쓴다. 기록 줄이 [TurnReview.before] 와 맞지 않으면 before 를 패 번호
/// 순으로 펴고 적5 는 버림 사건 쪽 기록에서 옮긴다. 숫자 없는 차례는 null.
BeforeHand? beforeHandOf(Paifu p, TurnReview t) {
  final before = t.before;
  if (before == null || t.eventIndex < 0 || t.eventIndex >= p.events.length) return null;
  final e = p.events[t.eventIndex];
  final d = t.discard;
  PaifuEvent? prev;
  for (var j = t.eventIndex - 1; j >= 0; j--) {
    if (p.events[j].seat == p.hero) {
      prev = p.events[j];
      break;
    }
  }
  List<PaifuTile>? row;
  PaifuTile? drawn;
  var rightIsDiscard = false;
  if (prev != null && prev.type == PaifuEventType.draw && prev.hand != null && prev.tile != null) {
    row = prev.hand;
    drawn = prev.tile;
  } else if (prev != null && prev.type == PaifuEventType.call && prev.hand != null) {
    row = prev.hand;
  } else if (e.hand != null) {
    row = e.hand;
    drawn = d;
    rightIsDiscard = true;
  }

  bool matches(List<PaifuTile> ts) {
    final c = List<int>.filled(Tiles.count, 0);
    for (final x in ts) {
      if (x.tile < 0 || x.tile >= Tiles.count) return false;
      c[x.tile]++;
    }
    for (var k = 0; k < Tiles.count; k++) {
      if (c[k] != before[k]) return false;
    }
    return true;
  }

  if (row == null || !matches([...row, ?drawn])) {
    // 기록 줄을 못 쓰면 34칸을 펴고, 적5 는 버린 뒤 손패 + 버린 패에서 옮긴다.
    final reds = <int>{
      for (final x in [...?e.hand, d])
        if (x.red) x.tile,
    };
    final flat = <PaifuTile>[
      for (var k = 0; k < Tiles.count; k++)
        for (var n = 0; n < before[k]; n++) PaifuTile(k, red: n == 0 && reds.contains(k)),
    ];
    var g = flat.indexWhere((x) => x == d);
    if (g < 0) g = flat.indexWhere((x) => x.tile == d.tile);
    return BeforeHand(flat, null, g);
  }

  if (rightIsDiscard) return BeforeHand(row, drawn, -1);
  // 버린 패의 자리: 쯔모기리(또는 쯔모기리 여부를 모르고 뽑은 패와 같음)면 뽑은 패, 아니면 손패 줄에서 같은 패.
  final dr = drawn;
  if (dr != null && dr.tile == d.tile && (e.tsumogiri == true || (e.tsumogiri == null && dr == d))) {
    return BeforeHand(row, drawn, -1);
  }
  var g = row.indexWhere((x) => x == d);
  if (g < 0) g = row.indexWhere((x) => x.tile == d.tile);
  if (g < 0 && dr != null && dr.tile == d.tile) return BeforeHand(row, drawn, -1);
  return BeforeHand(row, drawn, g);
}

// ── Mortal 차례 화면 배치(설계서 docs/mortal_review_design_1201.md 14절 — 마작일번가 AI 패보 해석의 배치, 우리 테마 · 패 그림) ──

/// 버리기 전 손패 줄([BeforeHand.all] 의 칸 번호)에 다는 꼬리표: 내가 버린 패 [mine] 에 "나"(오류색 테두리), Mortal 이 고른 패
/// [ai] 에 "AI". Mortal 최선이 패가 아니면(리치 · 깡 등) [ai] 는 null.
class HeroHandMarks {
  final int mine;
  final int? ai;
  const HeroHandMarks(this.mine, this.ai);
}

/// 차례 [t] 의 버리기 전 손패 [b] 에서 "나" · "AI" 칸. 내 칸은 [BeforeHand.ghost](−1 이면 떼어 둔 패 = row 끝 다음 칸).
/// AI 칸은 Mortal 대표 결정의 최선 패: 내 버림과 같은 패(적5 여부까지)면 같은 칸, 아니면 적5 여부까지 같은 패의 맨 오른쪽,
/// 없으면 같은 종류(내 버림과 같은 종류면 내 칸). Mortal 이 없거나 [b] 의 내 칸을 모르면 null.
HeroHandMarks? heroHandMarksOf(BeforeHand b, TurnReview t) {
  final m = t.mortal;
  if (m == null) return null;
  final all = b.all;
  final mine = b.ghost == -1 ? b.row.length : b.ghost;
  if (mine < 0 || mine >= all.length) return null;
  final pt = paifuTileOfMjai(m.headline.decision.best);
  if (pt == null) return HeroHandMarks(mine, null);
  if (all[mine] == pt) return HeroHandMarks(mine, mine);
  final exact = [
    for (final (i, x) in all.indexed)
      if (x == pt) i,
  ];
  if (exact.isNotEmpty) return HeroHandMarks(mine, exact.last);
  if (all[mine].tile == pt.tile) return HeroHandMarks(mine, mine);
  final kind = [
    for (final (i, x) in all.indexed)
      if (x.tile == pt.tile) i,
  ];
  return HeroHandMarks(mine, kind.isEmpty ? null : kind.last);
}

/// 가로 화면 Mortal 차례의 오른쪽 칸(14절 1, 말풍선 대신): 머리 "AI 선택 참고 2 / 10" → 후보 줄("1  버림 [패]  72%", 패가 아닌
/// 행동은 글, 내 수 줄 강조, top 5 밖이면 끝에) → "내 선택" 칸(머리 띠 오류색) · "AI 선택" 칸(머리 띠 primary) → 맨 아래
/// 등급 칸(등급 아이콘 + 등급 이름 + 문장, 최선이면 "최선입니다"). 패 그림은 앱의 [TileView].
class MortalTurnPanel extends StatelessWidget {
  final TurnReview turn;

  /// 입체 탁자를 켰을 때(설계서 16절 6): 카드 모양 · 머리 띠 그라데이션 · 간격 정돈, 패 그림을 키우고 탁자 패와 같은
  /// 두께 · 빛을 붙인다. 끄면(기본) 지금 그대로.
  final bool polished;

  /// 좁은 세로 기둥(설계서 17절 2 · 12-02): 내 선택 → AI 선택을 위아래로 쌓고 등급 칸 · 다른 결정 줄 · "버림" · "내 수" 글은 뺀다.
  final bool stacked;
  const MortalTurnPanel(this.turn, {super.key, this.polished = false, this.stacked = false});

  static const tileWidth = 22.0;
  static const polishedTileWidth = 28.0;

  @override
  Widget build(BuildContext context) {
    final t = turn;
    final m = t.mortal;
    if (m == null) return const SizedBox.shrink();
    final theme = Theme.of(context);
    final scheme = theme.colorScheme;
    final small = theme.textTheme.bodySmall;
    final body = theme.textTheme.bodyMedium;
    final head = m.headline;
    final d = head.decision;
    final (mineText, aiText) = mortalChoiceTexts(t);
    // 다듬은 모양은 패를 키우되, 낮은 화면(1280×800 · 1024×600 등)에서는 기둥이 한 화면에 들게 지금 크기 · 좁은 간격.
    final roomy = polished && MediaQuery.sizeOf(context).height >= 900;
    final tw = roomy ? polishedTileWidth : tileWidth;

    // 패 그림: 다듬은 모양이면 탁자 패와 같은 두께 면 · 빛.
    Widget tile(int kind, bool red) {
      final v = TileView(kind, red: red, width: tw);
      if (!polished) return v;
      return Padding(
        padding: EdgeInsets.only(bottom: roomy ? tw * kHandTileDepth : 0),
        child: Stack(
          clipBehavior: Clip.none,
          children: [
            Positioned(
              left: 0,
              top: 0,
              width: tw,
              height: tw * 1.4,
              child: TileSlab(
                  width: tw, height: tw * 1.4, depth: tw * kHandTileDepth, down: const Offset(0, 1), radius: tw * 0.14),
            ),
            TileGloss(radius: tw * 0.14, child: v),
          ],
        ),
      );
    }

    // 행동 → "버림 [패]" 또는 글.
    Widget action(String a, {TextStyle? style}) {
      final pt = paifuTileOfMjai(a);
      if (pt == null) return Text(mortalActionText(a), maxLines: 1, overflow: TextOverflow.ellipsis, style: style);
      return Row(
        mainAxisSize: MainAxisSize.min,
        children: [
          Flexible(child: Text('버림 ', maxLines: 1, overflow: TextOverflow.clip, softWrap: false, style: style)),
          tile(pt.tile, pt.red),
        ],
      );
    }

    // 좁은 기둥(17절)의 후보 줄: 순위 · 패 그림만(20절 — 확률 없음).
    Widget narrowRow(int rank, String a, double? p, {required bool isMine, Color? fg}) {
      final pt = paifuTileOfMjai(a);
      final st = body?.copyWith(fontWeight: isMine ? FontWeight.w700 : FontWeight.w400, color: fg);
      // "버림" · "내 수" 글은 빼고(내 수는 줄 강조 색만, 읽기 프로그램에는 "내 수").
      return Semantics(
        label: isMine ? '내 수' : null,
        child: Row(
        children: [
          SizedBox(width: 20, child: Text('$rank', style: body?.copyWith(fontWeight: FontWeight.w700, color: fg))),
          if (pt == null)
            Flexible(child: Text(mortalActionText(a), maxLines: 1, overflow: TextOverflow.ellipsis, style: st))
          else
            tile(pt.tile, pt.red),
        ],
      ),
      );
    }

    Widget row(int rank, String a, double? p, {required bool isMine, required Key key}) {
      final fg = isMine ? scheme.onPrimaryContainer : null;
      final Decoration? deco;
      if (!polished) {
        deco = isMine ? BoxDecoration(color: scheme.primaryContainer, borderRadius: BorderRadius.circular(6)) : null;
      } else {
        // 줄마다 옅은 칸, 내 수는 위가 밝은 강조 칸.
        deco = BoxDecoration(
          borderRadius: BorderRadius.circular(8),
          gradient: isMine
              ? LinearGradient(
                  begin: Alignment.topCenter,
                  end: Alignment.bottomCenter,
                  colors: [Color.lerp(scheme.primaryContainer, Colors.white, 0.12)!, scheme.primaryContainer],
                )
              : null,
          color: isMine ? null : scheme.surfaceContainerHigh.withAlpha(150),
          border: Border.all(color: isMine ? scheme.primary.withAlpha(140) : scheme.outlineVariant.withAlpha(90)),
        );
      }
      return Container(
        key: key,
        margin: EdgeInsets.only(top: roomy ? 4 : 2),
        padding: EdgeInsets.symmetric(horizontal: polished ? 8 : 6, vertical: roomy ? 3 : (polished ? 1 : 2)),
        decoration: deco,
        child: stacked ? narrowRow(rank, a, p, isMine: isMine, fg: fg) : Row(
          children: [
            SizedBox(width: 22, child: Text('$rank', style: body?.copyWith(fontWeight: FontWeight.w700, color: fg))),
            // 행동 + "내 수" 가 남는 폭을 다 쓰고, 좁으면 글이 잘린다(넘치지 않음). 확률은 없음(20절).
            Expanded(
              child: Row(
                children: [
                  Flexible(
                    child: action(a,
                        style: body?.copyWith(fontWeight: isMine ? FontWeight.w700 : FontWeight.w400, color: fg)),
                  ),
                  if (isMine)
                    Padding(
                      padding: const EdgeInsets.only(left: 6),
                      child: Text('내 수', style: small?.copyWith(color: fg, fontWeight: FontWeight.w700)),
                    ),
                ],
              ),
            ),
          ],
        ),
      );
    }

    // 내 선택 · AI 선택 칸: 머리 띠 + "버림 [패]" 또는 글(리치 등).
    Widget choice(String label, String a, String text, Color band, Color onBand, Key key) => _Grow(
          grow: !stacked,
          child: Container(
            key: key,
            clipBehavior: Clip.antiAlias,
            decoration: polished
                ? BoxDecoration(
                    border: Border.all(color: band.withAlpha(200)),
                    borderRadius: BorderRadius.circular(10),
                    color: scheme.surfaceContainerHigh,
                    boxShadow: const [BoxShadow(color: Color(0x59000000), blurRadius: 6, offset: Offset(0, 2))],
                  )
                : BoxDecoration(border: Border.all(color: band), borderRadius: BorderRadius.circular(8)),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                Container(
                  color: polished ? null : band,
                  decoration: polished
                      ? BoxDecoration(
                          gradient: LinearGradient(
                            begin: Alignment.topCenter,
                            end: Alignment.bottomCenter,
                            colors: [Color.lerp(band, Colors.white, 0.18)!, band, Color.lerp(band, Colors.black, 0.18)!],
                          ),
                        )
                      : null,
                  padding: EdgeInsets.symmetric(horizontal: 8, vertical: roomy ? 3 : 2),
                  child: Text(label, style: small?.copyWith(color: onBand, fontWeight: FontWeight.w700)),
                ),
                Padding(
                  padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 4),
                  child: Align(
                    alignment: Alignment.centerLeft,
                    child: paifuTileOfMjai(a) != null
                        // 좁은 기둥: "버림" 글 없이 패 그림만.
                        ? (stacked
                            ? tile(paifuTileOfMjai(a)!.tile, paifuTileOfMjai(a)!.red)
                            : action(a, style: body?.copyWith(fontWeight: FontWeight.w700)))
                        : Text(text,
                            maxLines: 1, overflow: TextOverflow.ellipsis, style: body?.copyWith(fontWeight: FontWeight.w700)),
                  ),
                ),
              ],
            ),
          ),
        );

    // 맨 아래 등급 칸(캐릭터 말 자리).
    final g = m.shownGrade;
    final String gradeTitle;
    if (m.guessed) {
      gradeTitle = statusName(ReviewStatus.guessed);
    } else {
      gradeTitle = switch (m.grade) {
        MortalGrade.forced => statusName(ReviewStatus.forced),
        MortalGrade.ruleViolation => ruleViolationText,
        MortalGrade.best => '최선입니다',
        _ => g == null ? '' : gradeName(g),
      };
    }
    final showSentence = m.guessed || m.grade != MortalGrade.best;
    final gradeBox = Container(
      key: const ValueKey('paifu-mortal-grade'),
      margin: EdgeInsets.only(top: roomy ? 10 : 8),
      padding: EdgeInsets.all(roomy ? 10 : 8),
      decoration: BoxDecoration(
        color: polished ? null : scheme.surfaceContainerHigh,
        gradient: polished
            ? LinearGradient(
                begin: Alignment.topCenter,
                end: Alignment.bottomCenter,
                colors: [scheme.surfaceContainerHighest, scheme.surfaceContainerHigh],
              )
            : null,
        borderRadius: BorderRadius.circular(polished ? 12 : 10),
        border: Border.all(color: scheme.outlineVariant),
        boxShadow: polished ? const [BoxShadow(color: Color(0x59000000), blurRadius: 8, offset: Offset(0, 3))] : null,
      ),
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          if (g != null) ...[ReviewGradeIcon(g, size: 22), const SizedBox(width: 8)],
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                Text(gradeTitle,
                    key: const ValueKey('paifu-mortal-grade-title'),
                    style: theme.textTheme.titleSmall?.copyWith(fontWeight: FontWeight.w700)),
                if (showSentence)
                  Text(mortalTurnSentence(t), key: const ValueKey('paifu-mortal-grade-sentence'), style: body),
              ],
            ),
          ),
        ],
      ),
    );

    final inTop = d.top.any((o) => o.action == d.actual);
    final headStyle = theme.textTheme.titleSmall
        ?.copyWith(fontWeight: FontWeight.w700, color: polished ? scheme.onSecondaryContainer : null);
    // 좁은 기둥(17 · 21절): 머리 "AI 참고" 한 줄 + 그 아래 순위 알약 "#2/10"(내 수 순위 / 합법 수 — 모르면 알약 없음).
    final Widget headText = stacked
        ? Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            mainAxisSize: MainAxisSize.min,
            children: [
              FittedBox(
                fit: BoxFit.scaleDown,
                alignment: Alignment.centerLeft,
                child: Text('AI 참고',
                    key: const ValueKey('paifu-mortal-head'), maxLines: 1, softWrap: false, style: headStyle),
              ),
              if (d.rank != null && d.nLegal != null)
                Padding(
                  padding: const EdgeInsets.only(top: 4),
                  child: Container(
                    key: const ValueKey('paifu-mortal-rank-pill'),
                    padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 2),
                    decoration: BoxDecoration(
                      color: scheme.primary,
                      borderRadius: BorderRadius.circular(999),
                    ),
                    child: FittedBox(
                      fit: BoxFit.scaleDown,
                      child: Text(
                        '#${d.rank}/${d.nLegal}',
                        key: const ValueKey('paifu-mortal-rank-pill-text'),
                        maxLines: 1,
                        style: theme.textTheme.labelLarge
                            ?.copyWith(color: scheme.onPrimary, fontWeight: FontWeight.w800),
                      ),
                    ),
                  ),
                ),
            ],
          )
        : Text(mortalPanelHead(d), key: const ValueKey('paifu-mortal-head'), style: headStyle);
    return Column(
      key: const ValueKey('paifu-mortal-panel'),
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        if (polished)
          // 머리 띠: 위가 밝은 그라데이션 카드.
          Container(
            padding: EdgeInsets.symmetric(horizontal: 10, vertical: roomy ? 6 : 2),
            decoration: BoxDecoration(
              borderRadius: BorderRadius.circular(10),
              gradient: LinearGradient(
                begin: Alignment.topCenter,
                end: Alignment.bottomCenter,
                colors: [Color.lerp(scheme.secondaryContainer, Colors.white, 0.1)!, scheme.secondaryContainer],
              ),
              boxShadow: const [BoxShadow(color: Color(0x4D000000), blurRadius: 6, offset: Offset(0, 2))],
            ),
            child: headText,
          )
        else
          headText,
        for (final (i, o) in d.top.indexed)
          row(i + 1, o.action, o.p,
              isMine: o.action == d.actual,
              key: ValueKey(o.action == d.actual ? 'paifu-mortal-mine' : 'paifu-mortal-row-$i')),
        if (!inTop && d.rank != null)
          row(d.rank!, d.actual, d.pActual, isMine: true, key: const ValueKey('paifu-mortal-mine')),
        // 같은 차례의 다른 결정(리치 선언 → 리치 버림 등) 한 줄: 좁은 기둥(17절)에서는 뺀다(사용자 12-02).
        if (!stacked)
          for (final mv in m.moves)
            if (!identical(mv, head))
              Padding(
                padding: const EdgeInsets.only(top: 4),
                child: Text('${mortalTriggerText(mv.decision)}: ${mortalTopLine(mv.decision)}', style: small),
              ),
        SizedBox(height: roomy ? 10 : 8),
        if (stacked) ...[
          choice('내 선택', d.actual, mineText, scheme.error, scheme.onError, const ValueKey('paifu-mortal-my-choice')),
          SizedBox(height: polished ? 8 : 6),
          choice('AI 선택', d.best, aiText, scheme.primary, scheme.onPrimary, const ValueKey('paifu-mortal-ai-choice')),
        ] else
          Row(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              choice('내 선택', d.actual, mineText, scheme.error, scheme.onError, const ValueKey('paifu-mortal-my-choice')),
              SizedBox(width: polished ? 8 : 6),
              choice('AI 선택', d.best, aiText, scheme.primary, scheme.onPrimary, const ValueKey('paifu-mortal-ai-choice')),
            ],
          ),
        // 좁은 기둥(12-02 사용자 "이것도 제거해서 가로 크기 줄여"): 등급 칸은 뺀다 — 등급은 강 패 배지 · 수 띠 아이콘에 남음.
        if (!stacked) gradeBox,
      ],
    );
  }
}

/// [grow] 면 [Expanded](가로 줄 안), 아니면 그대로(세로로 쌓을 때).
class _Grow extends StatelessWidget {
  final bool grow;
  final Widget child;
  const _Grow({required this.grow, required this.child});

  @override
  Widget build(BuildContext context) => grow ? Expanded(child: child) : child;
}

/// 가로 복기 화면 오른쪽 기둥 너비(설계서 17절 2, 12-02 사용자 "더 좁게" 두 번): 화면 너비의 9%, 120 ~ 200 논리 px — 좁은 기둥의
/// Mortal 패널은 머리 "AI 참고 2/3" · 후보 줄(순위 · 패) · 내 선택 / AI 선택(패 그림만)뿐이라 글자 1.25배에서도 넘치지
/// 않는 가장 좁은 폭(시험으로 찾음). 말풍선 등 다른 걸음은 같은 기둥에서 줄바꿈.
double reviewColumnWidth(double screenWidth) => (screenWidth * 0.09).clamp(120.0, 200.0);
