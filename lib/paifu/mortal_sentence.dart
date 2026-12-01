/// 복기 화면의 Mortal 글: 등급 · 최선의 수 · 숫자 모두 Mortal(판독 서버 Mortal-S42).
///
/// 설계: `docs/mortal_review_design_1201.md` 11절 4 · 12절. [review_sentence.dart] 와 같은 꼴의 순수 함수 — [TurnReview.mortal] ·
/// [MortalMove] 값을 글에 넣기만 한다. Mortal 결정이 붙은 차례에는 엔진 숫자(유효패 · 샹텐 · 방총 위험 · 기대 타점)를 적지
/// 않고, Mortal 이 그 수를 고를 확률(서버 `top` 의 p · `p_actual`, 등급 규칙과 같은 τ 0.1 softmax)과 순위만 적는다(12절 1 —
/// 등급과 엔진 근거를 한 칸에 두면 거꾸로 읽히는 일이 생김). Mortal 을 못 쓰는 차례는 [review_sentence.dart] 의 엔진 글 그대로.
library;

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

/// 확률 글(12절 1): 1% 미만은 "1% 미만", 그 밖은 반올림 정수 "72%".
String mortalPctText(double p) => p < 0.01 ? '1% 미만' : '${(p * 100).round()}%';

/// 결정 [d] 에서 행동 [a] 를 Mortal 이 고를 확률: 후보(top 5)에 있으면 그 p, 없고 실제 수면 `p_actual`. 모르면 null
/// (실제 수가 규칙 밖이면 서버가 p 를 주지 않음).
double? mortalProbOf(MortalDecision d, String a) {
  for (final o in d.top) {
    if (o.action == a) return o.p;
  }
  return a == d.actual ? d.pActual : null;
}

/// 행동 [a] 의 확률 꼬리(" · 72%"). 모르면 빈 글.
String _pTail(MortalDecision d, String a) {
  final p = mortalProbOf(d, a);
  return p == null ? '' : ' · ${mortalPctText(p)}';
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

/// 두 줄 비교: "내 수 4만 버림 · 3%" / "Mortal 3만 버림 · 72%"(Mortal 이 그 수를 고를 확률). 최선이면 첫 줄만(확률 붙임),
/// 짐작 손패 · 리치 중은 빈 목록. 내 수가 후보(top 5) 밖이면 `p_actual`.
List<String> mortalTurnLines(TurnReview t) {
  final m = t.mortal!;
  if (m.guessed || m.grade == MortalGrade.forced) return const [];
  final d = m.headline.decision;
  final (mine, best) = mortalChoiceTexts(t);
  final first = '내 수 $mine${_pTail(d, d.actual)}';
  if (d.best == d.actual) return [first];
  return [first, '$mortalSourceLabel $best${_pTail(d, d.best)}'];
}

/// 대표 결정의 (내 선택, AI 선택) 글: "4만 버림" · "리치(4만 버림)" · "리치" · "3만 버림(리치 안 함)" · "보통 5통 버림" / "적5통 버림".
/// 두 줄([mortalTurnLines])과 후보 패널의 "내 선택 · AI 선택" 칸(13절 2)이 같이 쓴다. 같은 수면 둘이 같은 글.
(String, String) mortalChoiceTexts(TurnReview t) {
  final d = t.mortal!.headline.decision;
  final diff = mortalTurnDiff(t);
  final mine = diff == MortalTurnDiff.redFive ? '${_fiveWord(d.actual)} 버림' : _turnAction(t, d.actual);
  if (d.best == d.actual) return (mine, mine);
  final best = switch (diff) {
    MortalTurnDiff.addRiichi => '리치',
    MortalTurnDiff.redFive => '${_fiveWord(d.best)} 버림',
    MortalTurnDiff.skipRiichi => '${mortalMoveText(d.best)}(리치 안 함)',
    _ => d.best == 'Riichi' ? '리치' : mortalMoveText(d.best),
  };
  return (mine, best);
}

/// 후보 패널 머리(13절 2): "AI 선택 참고 2 / 10"(내 수 순위 / 합법 행동 수). 순위나 합법 수를 모르면 "AI 선택 참고".
String mortalPanelHead(MortalDecision d) {
  final r = d.rank, n = d.nLegal;
  return r == null || n == null ? 'AI 선택 참고' : 'AI 선택 참고 $r / $n';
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

/// 구석 글: 최선이 아니면 내 수의 Mortal 순위 "3위"(바로 옆 출처 표시가 이미 "Mortal" — 제목 자리를 덜 먹게).
/// 최선 · 등급 없음(짐작 · 리치 중 · 규칙 위반) · 순위 모름이면 null.
String? mortalTurnCorner(TurnReview t) {
  final m = t.mortal!;
  if (m.shownGrade == null || m.shownGrade == ReviewGrade.best) return null;
  final r = m.headline.decision.rank;
  return r == null ? null : '$r위';
}

String _eul(String word) => withEul(word);

/// 본문 한 문장: Mortal 의 판단만. 예 "Mortal 은 3만을 골랐습니다. 차이가 큽니다."
/// 고를 확률은 바로 위 두 줄에 있어 문장에는 적지 않는다(말풍선 높이가 고정이라 문장 두 줄에서 잘림 — 12-01 웹 확인).
/// 최선이면 "Mortal 도 이 수를 골랐습니다.".
String mortalTurnSentence(TurnReview t) {
  final m = t.mortal!;
  final d = m.headline.decision;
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
  final String head;
  switch (diff) {
    case MortalTurnDiff.same:
      return 'Mortal 도 이 수를 골랐습니다.';
    case MortalTurnDiff.skipRiichi:
      head = _sameTileAsDiscard(t, d.best)
          ? 'Mortal 은 리치하지 않고 ${_eul(bestText)} 버렸습니다(다마).$howBad'
          : 'Mortal 은 리치하지 않고 ${_eul(bestText)} 버렸습니다.$howBad';
    case MortalTurnDiff.addRiichi:
      head = 'Mortal 은 여기서 리치했습니다(내 수는 리치 없이 ${mortalMoveText(d.actual)}).$howBad';
    case MortalTurnDiff.redFive:
      head = 'Mortal 은 ${_fiveWord(d.actual)} 대신 ${_eul(_fiveWord(d.best))} 버렸습니다(같은 5, 적5 여부만 다름).$howBad';
    case MortalTurnDiff.other:
      head = m.grade == MortalGrade.good
          ? 'Mortal 은 ${_eul(bestText)} 조금 더 높게 봤지만 이 수도 자주 고르는 수입니다.'
          : 'Mortal 은 ${_eul(bestText)} 골랐습니다.$howBad';
  }
  return head;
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

/// 두 줄: "내 수 넘김 · 5%" / "Mortal 퐁 · 95%"(차례 글과 같은 고를 확률 꼬리 — 규칙 위반처럼 확률을 모르면 없음).
List<String> mortalCallLines(MortalMove m) {
  final d = m.decision;
  return [
    '내 수 ${mortalActionText(d.actual)}${_pTail(d, d.actual)}',
    if (d.best != d.actual) '$mortalSourceLabel ${mortalActionText(d.best)}${_pTail(d, d.best)}',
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

/// Mortal 후보 순위 한 줄(고를 확률 붙임): "1 3만 72% · 2 4만(실제) 3% · 3 리치 1% 미만". 실제 수가 후보(top 5) 밖이면
/// 끝에 그 순위 · 확률("7 북(실제) 1% 미만")을 붙인다(순위 · 확률을 알 때만).
String mortalTopLine(MortalDecision d) {
  final parts = [
    for (final (i, o) in d.top.indexed)
      '${i + 1} ${mortalActionText(o.action)}${o.action == d.actual ? '(실제)' : ''} ${mortalPctText(o.p)}',
  ];
  final r = d.rank, pa = d.pActual;
  if (!d.top.any((o) => o.action == d.actual) && r != null && pa != null) {
    parts.add('$r ${mortalActionText(d.actual)}(실제) ${mortalPctText(pa)}');
  }
  return parts.join(' · ');
}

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

/// 단계 문장(Mortal 등급을 쓰는 판): [stageSentence] 와 같되 엔진 등급의 말을 뺀다(12절) — 남의 리치 단계의 "여기부터
/// 수비 판단은 평가하지 않습니다"(Mortal 은 수비 차례에도 등급을 매김), 끝 단계의 "이 판 패효율 N"(엔진 유효패 지표 — 결과
/// 줄만 남김). [efficiencyPct] 는 [stageSentence] 와 같은 꼴로 받기만 하고 쓰지 않는다.
String mortalStageSentence(
  ReviewStage s, {
  String Function(int seat)? seatLabel,
  String? result,
  int? efficiencyPct,
}) {
  switch (s.kind) {
    case ReviewStageKind.riichi when !s.heroRiichi:
      final seat = s.seat ?? 0;
      final who = seatLabel?.call(seat) ?? '${seat + 1}번';
      return '$who 자리가 리치했습니다.';
    case ReviewStageKind.end:
      return result ?? '결과 기록 없음';
    default:
      return stageSentence(s, seatLabel: seatLabel, result: result);
  }
}

/// Mortal 을 못 쓴 까닭 한 줄(등급은 엔진으로 대신).
String mortalFallbackText(MortalGame g) => switch (g.status) {
  MortalStatus.doraUnknown => '도라 표시패 기록이 없어 Mortal 등급을 낼 수 없습니다.',
  MortalStatus.unsupported => 'Mortal 이 이 판을 지원하지 않습니다${g.reason == null ? '' : '(${g.reason})'}.',
  MortalStatus.ok => 'Mortal 결정을 패보에 붙이지 못했습니다.',
};
