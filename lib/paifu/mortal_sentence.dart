/// 복기 화면의 Mortal 글: 등급 · 최선의 수는 Mortal(판독 서버 Mortal-S42), 근거 숫자는 지금 엔진(유효패 · 샹텐 · 방총 위험).
///
/// 설계: `docs/mortal_review_design_1201.md` 11절 4. [review_sentence.dart] 와 같은 꼴의 순수 함수 — [TurnReview.mortal] ·
/// [MortalMove] 값을 글에 넣기만 한다. Mortal 은 이유를 말하지 않으므로 "왜" 는 엔진 숫자로만 적는다.
library;

import '../engine/efficiency.dart';
import '../engine/tile.dart';
import 'mortal_review.dart';
import 'paifu_review.dart';
import 'review_sentence.dart';

/// 등급 출처 표시.
const mortalSourceLabel = 'Mortal';
const engineSourceLabel = '엔진';

/// 규칙 위반 표시(설계서 9절 1).
const ruleViolationText = '규칙 위반(후리텐 론 등)';

/// 행동 이름 → 글: 패는 "3만"(적5 "적5만"), 그 밖은 리치 · 치 · 퐁 · 깡 · 화료 · 넘김 · 유국.
String mortalActionText(String a) {
  final t = paifuTileOfMjai(a);
  if (t != null) return tileText(t);
  return switch (a) {
    'Riichi' => '리치',
    'Chi(low)' || 'Chi(mid)' || 'Chi(high)' => '치',
    'Pon' => '퐁',
    'Kan' => '깡',
    'Hora' => '화료',
    'Pass' => '넘김',
    'Ryukyoku' => '유국(구종구패)',
    _ => a,
  };
}

/// 버림 행동이면 "3만 버림", 아니면 [mortalActionText].
String mortalMoveText(String a) => paifuTileOfMjai(a) != null ? '${mortalActionText(a)} 버림' : mortalActionText(a);

/// 이 차례 엔진 후보 중 [a](mjai 패 이름)의 항목. 패가 아니거나 후보에 없으면 null.
DiscardOption? _optionOf(TurnReview t, String a) {
  final k = tileOfMjai(a);
  if (k == null) return null;
  for (final o in t.options) {
    if (o.tile == k) return o;
  }
  return null;
}

/// 행동 [a] 의 엔진 근거 꼬리(" · 유효패 10장" · " · 1샹텐"). 리치는 실제 버림의 값. [other] 와 샹텐이 다르면 샹텐을 적는다.
String _evidence(TurnReview t, String a, DiscardOption? other) {
  final o = a == 'Riichi' ? _optionOf(t, mjaiTile(t.discard)) : _optionOf(t, a);
  if (o == null) return '';
  if (other != null && other.shanten != o.shanten) return ' · ${shantenText(o.shanten)}';
  return ' · ${ukeireWord(o.shanten)} ${o.ukeire.total}장';
}

/// 차례의 행동 글: 리치 선언 결정의 실제 수는 "리치(5만 버림)".
String _turnAction(TurnReview t, String a) {
  if (a == 'Riichi') return '리치(${tileText(t.discard)} 버림)';
  return mortalMoveText(a);
}

/// 제목 줄: "4만 버림 · 실수" / 최선이면 "4만 버림 · 최선입니다" / "… · 리치 중" · "… · 짐작 손패" · "… · 규칙 위반(…)".
/// 리치 선언 차례는 "4만 버림 · 리치 · 실수".
String mortalTurnTitle(TurnReview t) {
  final m = t.mortal!;
  final head = '${tileText(t.discard)} 버림${t.riichiDeclared ? ' · 리치' : ''}';
  if (m.guessed) return '$head · ${statusName(ReviewStatus.guessed)}';
  return switch (m.grade) {
    MortalGrade.forced => '$head · ${statusName(ReviewStatus.forced)}',
    MortalGrade.ruleViolation => '$head · $ruleViolationText',
    MortalGrade.best => '$head · 최선입니다',
    final g => '$head · ${gradeName(reviewGradeOfMortal(g)!)}',
  };
}

/// 두 줄 비교: "내 수 4만 버림 · 유효패 10장" / "Mortal 3만 버림 · 유효패 15장". 최선이면 첫 줄만,
/// 짐작 손패 · 리치 중은 빈 목록. 숫자는 엔진 후보 값(손패를 모르는 차례면 숫자 없이).
List<String> mortalTurnLines(TurnReview t) {
  final m = t.mortal!;
  if (m.guessed || m.grade == MortalGrade.forced) return const [];
  final d = m.headline.decision;
  final oa = d.actual == 'Riichi' ? _optionOf(t, mjaiTile(t.discard)) : _optionOf(t, d.actual);
  final ob = d.best == 'Riichi' ? _optionOf(t, mjaiTile(t.discard)) : _optionOf(t, d.best);
  final diff = mortalTurnDiff(t);
  final mine = diff == MortalTurnDiff.redFive ? '${_fiveWord(d.actual)} 버림' : _turnAction(t, d.actual);
  final first = '내 수 $mine${_evidence(t, d.actual, ob)}';
  if (d.best == d.actual) return [first];
  final best = switch (diff) {
    MortalTurnDiff.addRiichi => '리치',
    MortalTurnDiff.redFive => '${_fiveWord(d.best)} 버림',
    MortalTurnDiff.skipRiichi => '${mortalMoveText(d.best)}(리치 안 함)',
    _ => d.best == 'Riichi' ? '리치' : mortalMoveText(d.best),
  };
  // Mortal 이 리치하며 무엇을 버릴지는 다음 결정이라 모른다 — 엔진 숫자를 붙이지 않는다.
  final ev = diff == MortalTurnDiff.addRiichi ? '' : _evidence(t, d.best, oa);
  return [first, '$mortalSourceLabel $best$ev'];
}

/// 내 수와 Mortal 최선이 어떻게 갈렸나. 버린 패 이름만 보면 같아 보이는 경우를 따로 말하려고 나눈다.
/// skipRiichi = 나는 리치, Mortal 은 리치하지 않고 버림(같은 패든 다른 패든) · addRiichi = 나는 리치 없이 버림, Mortal 은 리치 ·
/// redFive = 같은 종류의 5 인데 적5 / 보통 5 만 다름 · other = 그 밖 · same = 같음.
enum MortalTurnDiff { same, skipRiichi, addRiichi, redFive, other }

MortalTurnDiff mortalTurnDiff(TurnReview t) {
  final d = t.mortal!.headline.decision;
  if (d.best == d.actual) return MortalTurnDiff.same;
  if (d.actual == 'Riichi' && paifuTileOfMjai(d.best) != null) return MortalTurnDiff.skipRiichi;
  if (d.best == 'Riichi' && paifuTileOfMjai(d.actual) != null) return MortalTurnDiff.addRiichi;
  final a = tileOfMjai(d.actual), b = tileOfMjai(d.best);
  if (a != null && a == b) return MortalTurnDiff.redFive;
  return MortalTurnDiff.other;
}

/// 5 패 이름: 적5 는 "적5통", 보통 5 는 "보통 5통"(적5 와 견줄 때만 쓴다).
String _fiveWord(String a) => a.endsWith('r') ? mortalActionText(a) : '보통 ${mortalActionText(a)}';

/// Mortal 이 고른 패가 이 차례 실제 버림과 같은 종류인가.
bool _sameTileAsDiscard(TurnReview t, String a) => tileOfMjai(a) == t.discard.tile;

/// 리치 여부가 갈렸을 때의 엔진 근거. [sameTile](같은 패를 버림 — 나는 리치, Mortal 은 다마)이면 유효패가 같다는 것과
/// 엔진 기대 타점(리치 / 다마), 아니면(Mortal 은 리치 — 무엇을 버릴지는 모름) 내 버림 뒤 엔진 기대 타점만.
String? _riichiEvidence(TurnReview t, {required bool sameTile}) {
  final a = t.mhActual;
  final o = _optionOf(t, mjaiTile(t.discard));
  final pts = a != null && a.riichiPoint.isFinite && a.riichiPoint > 0 && a.damaPoint.isFinite && a.damaPoint > 0
      ? '리치 ${a.riichiPoint.round()}점 · 다마 ${a.damaPoint.round()}점'
      : null;
  if (!sameTile) return pts == null ? null : '${tileText(t.discard)} 버림 뒤 계산 엔진 기대 타점 $pts';
  final parts = <String>[
    if (o != null) '버린 패가 같아 ${ukeireWord(o.shanten)}는 ${o.ukeire.total}장으로 같습니다',
    if (pts != null) '계산 엔진 기대 타점 $pts',
  ];
  return parts.isEmpty ? null : parts.join(' · ');
}

/// 구석 숫자: Mortal 최선 패와 내 버림의 엔진 차(샹텐이 뒤로 갔으면 "샹텐 후퇴", 유효패가 적으면 "−5장").
/// 최선 · 등급 없음 · 패끼리 비교가 아니거나 내 버림이 더 많으면 null.
String? mortalTurnCorner(TurnReview t) {
  final m = t.mortal!;
  if (m.shownGrade == null || m.shownGrade == ReviewGrade.best) return null;
  final d = m.headline.decision;
  final oa = _optionOf(t, d.actual), ob = _optionOf(t, d.best);
  if (oa == null || ob == null) return null;
  final sl = oa.shanten - ob.shanten;
  if (sl > 0) return sl >= 2 ? '$sl샹텐 후퇴' : '샹텐 후퇴';
  if (sl < 0) return null;
  final diff = ob.ukeire.total - oa.ukeire.total;
  return diff > 0 ? '−$diff장' : null;
}

String _eul(String word) => withEul(word);

/// 위험 글(기본: 엔진 값 "약 9.6%"). 화면은 보정값 글을 넘긴다.
String _riskPlain(int tile, double risk) => '약 ${risk.toStringAsFixed(1)}%';

/// 본문 한 문장: Mortal 의 판단 + 엔진 근거.
/// 예 "Mortal 은 3만을 골랐습니다. 차이가 큽니다. 3만을 버리면 유효패 15장(내 버림 10장)."
/// 위협이 있는 차례(방총 위험 값이 있음)는 근거에 위험을 더한다. [riskText] 는 패 하나의 위험 글.
String mortalTurnSentence(TurnReview t, {String Function(int tile, double risk)? riskText}) {
  final m = t.mortal!;
  final d = m.headline.decision;
  final rt = riskText ?? _riskPlain;
  if (m.guessed) {
    final best = d.best == d.actual ? '' : ' Mortal 최선은 ${d.best == 'Riichi' ? '리치' : mortalMoveText(d.best)}.';
    return '이 순의 손패는 짐작이라 등급을 세지 않습니다.$best';
  }
  switch (m.grade) {
    case MortalGrade.forced:
      return '리치 중이라 뽑은 패를 그대로 버립니다.';
    case MortalGrade.ruleViolation:
      return '$ruleViolationText이라 등급에서 뺍니다.';
    default:
  }
  final bestText = d.best == 'Riichi' ? '리치' : mortalActionText(d.best);
  final diff = mortalTurnDiff(t);
  final howBad = switch (m.grade) {
    MortalGrade.good => ' 이 수도 자주 고르는 수입니다.',
    MortalGrade.inaccuracy => ' 차이는 작습니다.',
    MortalGrade.mistake => ' 차이가 큽니다.',
    _ => ' 차이가 아주 큽니다.',
  };
  // 버린 패 이름만으로는 같아 보이는 경우: 리치 여부 · 적5 여부가 갈렸다고 말한다.
  switch (diff) {
    case MortalTurnDiff.skipRiichi:
      final same = _sameTileAsDiscard(t, d.best);
      final head = same
          ? 'Mortal 은 리치하지 않고 ${_eul(bestText)} 버렸습니다(다마).$howBad'
          : 'Mortal 은 리치하지 않고 ${_eul(bestText)} 버렸습니다.$howBad';
      final ev = same ? _riichiEvidence(t, sameTile: true) : null;
      if (ev != null) return '$head $ev.';
      if (same) return head;
    case MortalTurnDiff.addRiichi:
      final head = 'Mortal 은 여기서 리치했습니다(내 수는 리치 없이 ${mortalMoveText(d.actual)}).$howBad';
      final ev = _riichiEvidence(t, sameTile: false);
      return ev == null ? head : '$head $ev.';
    case MortalTurnDiff.redFive:
      return 'Mortal 은 ${_fiveWord(d.actual)} 대신 ${_eul(_fiveWord(d.best))} 버렸습니다(같은 5, 적5 여부만 다름).$howBad';
    case MortalTurnDiff.same || MortalTurnDiff.other:
  }
  final head = diff == MortalTurnDiff.skipRiichi
      ? 'Mortal 은 리치하지 않고 ${_eul(bestText)} 버렸습니다.$howBad'
      : switch (m.grade) {
          MortalGrade.best => 'Mortal 도 이 수를 골랐습니다.',
          MortalGrade.good => 'Mortal 은 ${_eul(bestText)} 조금 더 높게 봤지만 이 수도 자주 고르는 수입니다.',
          _ => 'Mortal 은 ${_eul(bestText)} 골랐습니다.${howBad.trimRight()}',
        };
  // 근거: 패끼리면 유효패(샹텐) 비교, 위협이 있으면 위험.
  final parts = <String>[];
  final oa = _optionOf(t, d.actual == 'Riichi' ? mjaiTile(t.discard) : d.actual);
  final ob = d.best == d.actual ? null : _optionOf(t, d.best);
  if (ob != null && oa != null) {
    final name = mortalActionText(d.best);
    if (ob.shanten != oa.shanten) {
      parts.add('${_eul(name)} 버리면 ${shantenText(ob.shanten)}(내 버림 ${shantenText(oa.shanten)})');
    } else {
      final w = ukeireWord(ob.shanten);
      parts.add('${_eul(name)} 버리면 $w ${ob.ukeire.total}장(내 버림 ${oa.ukeire.total}장)');
    }
  }
  final r = t.riskOfActual, byKind = t.riskByKind;
  if (r != null) {
    final kb = tileOfMjai(d.best);
    final rb = kb == null || ob == null ? null : byKind?[kb];
    parts.add(
      rb == null
          ? '이 패 방총 위험 ${rt(t.discard.tile, r)}'
          : '방총 위험 내 버림 ${rt(t.discard.tile, r)} · ${Tiles.name(kb!)} ${rt(kb, rb)}',
    );
  }
  return parts.isEmpty ? head : '$head ${parts.join(' · ')}.';
}

/// 배울 장면 줄의 꼬리: "Mortal 3만".
/// 리치 여부만 다르면 "Mortal 리치 안 함" · "Mortal 리치 안 함 · 3만" · "Mortal 리치", 적5 여부만 다르면 "Mortal 적5통" · "Mortal 보통 5통".
String mortalLessonText(TurnReview t) {
  final d = t.mortal!.headline.decision;
  final what = switch (mortalTurnDiff(t)) {
    MortalTurnDiff.skipRiichi => _sameTileAsDiscard(t, d.best) ? '리치 안 함' : '리치 안 함 · ${mortalActionText(d.best)}',
    MortalTurnDiff.addRiichi => '리치',
    MortalTurnDiff.redFive => _fiveWord(d.best),
    _ => d.best == 'Riichi' ? '리치' : mortalActionText(d.best),
  };
  return '$mortalSourceLabel $what';
}

/// 수 띠 칸 꼬리: 리치 여부가 Mortal 과 갈린 내 버림이면 내 수가 리치였는지(" 리치") 다마였는지(" 다마"),
/// 적5 여부만 갈렸으면 " 적5?"(내 버림 패 이름엔 이미 적5 표시가 있다). 그 밖은 빈 글.
String mortalStripNote(TurnReview t) {
  if (t.mortal == null || t.mortal!.guessed) return '';
  return switch (mortalTurnDiff(t)) {
    MortalTurnDiff.skipRiichi => ' 리치',
    MortalTurnDiff.addRiichi => ' 다마',
    MortalTurnDiff.redFive => t.discard.red ? ' (적)' : ' (보통)',
    _ => '',
  };
}

// ── 남의 버림에 대한 결정(넘김 · 울기 · 론) ──

/// 제목: "남 플레이어 2 · 5통 버림 → 넘김 · 실수" / 규칙 위반이면 "… → 화료 · 규칙 위반(후리텐 론 등)".
/// [who] 는 버린 자리 이름, [tile] 은 버린 패 글.
String mortalCallTitle(MortalMove m, {required String who, required String tile}) {
  final head = '$who · $tile 버림 → ${mortalActionText(m.decision.actual)}';
  if (m.guessed) return '$head · ${statusName(ReviewStatus.guessed)}';
  return switch (m.grade) {
    MortalGrade.ruleViolation => '$head · $ruleViolationText',
    MortalGrade.forced => head,
    MortalGrade.best => '$head · 최선입니다',
    final g => '$head · ${gradeName(reviewGradeOfMortal(g)!)}',
  };
}

/// 두 줄: "내 수 넘김" / "Mortal 퐁".
List<String> mortalCallLines(MortalMove m) {
  final d = m.decision;
  return [
    '내 수 ${mortalActionText(d.actual)}',
    if (d.best != d.actual) '$mortalSourceLabel ${mortalActionText(d.best)}',
  ];
}

bool _isCall(String a) => a == 'Pon' || a == 'Kan' || a.startsWith('Chi(');

/// 문장: 넘겨야 했는데 울었다 · 울어야 했는데 넘겼다 · 론 · 규칙 위반.
String mortalCallSentence(MortalMove m) {
  final d = m.decision;
  if (m.grade == MortalGrade.ruleViolation) return '$ruleViolationText — 이 결정은 등급에서 뺍니다.';
  final a = d.actual, b = d.best;
  final tail = m.guessed ? ' 손패가 짐작이라 등급은 세지 않습니다.' : '';
  if (a == b) return 'Mortal 도 같은 수를 골랐습니다.$tail';
  final bt = mortalActionText(b);
  final s = switch ((a, b)) {
    (_, 'Hora') => '론할 수 있었습니다 — Mortal 은 화료를 골랐습니다.',
    ('Pass', _) when _isCall(b) => '울어야 했는데 넘겼습니다 — Mortal 은 ${_eul(bt)} 골랐습니다.',
    (_, 'Pass') when _isCall(a) => '넘겨야 했는데 울었습니다 — Mortal 은 넘김을 골랐습니다.',
    _ => 'Mortal 은 ${_eul(bt)} 골랐습니다.',
  };
  return '$s$tail';
}

/// Mortal 후보 순위 한 줄: "1 3만 · 2 4만 · 3 리치"(실제 수에 "(실제)"). 확률은 적지 않는다.
String mortalTopLine(MortalDecision d) =>
    [for (final (i, o) in d.top.indexed) '${i + 1} ${mortalActionText(o.action)}${o.action == d.actual ? '(실제)' : ''}']
        .join(' · ');

/// 결정이 난 때: "뽑은 뒤" · "리치 뒤" · "울기 뒤" · "남의 버림" · "깡".
String mortalTriggerText(MortalDecision d) => switch (d.triggerType) {
  'tsumo' => '뽑은 뒤',
  'reach' => '리치 선언 뒤',
  'chi' || 'pon' => '울기 뒤',
  'dahai' => '남의 버림',
  'kakan' || 'ankan' => '남의 깡',
  _ => d.triggerType,
};

/// 등급 규칙 한 줄(서버 grade_rule 값 그대로): "Mortal 1위면 최선, 고를 확률 10% 이상 좋음, Q 차 0.5 미만 부정확, 1.5 미만 실수,
/// 그 이상 큰 실수".
String mortalRuleText(Map<String, num> rule) {
  String n(String k, String fallback) {
    final v = rule[k];
    if (v == null) return fallback;
    return v == v.roundToDouble() ? v.toInt().toString() : v.toString();
  }

  final gp = rule['good_p'];
  final pct = gp == null ? '10' : (gp * 100).round().toString();
  return 'Mortal 이 1위로 고른 수면 최선, 고를 확률 $pct% 이상이면 좋음, Q 값 차 ${n('mistake_delta', '0.5')} 미만이면 부정확, '
      '${n('blunder_delta', '1.5')} 미만이면 실수, 그 이상이면 큰 실수(서버 기준).';
}

/// hero 쯔모 화료 결정 제목: "쯔모 4삭 → 화료 · 최선입니다".
String mortalEndTitle(MortalMove m, {required String tile}) {
  final head = '쯔모 $tile → ${mortalActionText(m.decision.actual)}';
  if (m.guessed) return '$head · ${statusName(ReviewStatus.guessed)}';
  final g = m.shownGrade;
  if (g == null) return head;
  return g == ReviewGrade.best ? '$head · 최선입니다' : '$head · ${gradeName(g)}';
}

/// Mortal 을 못 쓴 까닭 한 줄(등급은 엔진으로 대신).
String mortalFallbackText(MortalGame g) => switch (g.status) {
  MortalStatus.doraUnknown => '도라 표시패 기록이 없어 Mortal 등급을 낼 수 없습니다.',
  MortalStatus.unsupported => 'Mortal 이 이 판을 지원하지 않습니다${g.reason == null ? '' : '(${g.reason})'}.',
  MortalStatus.ok => 'Mortal 결정을 패보에 붙이지 못했습니다.',
};
