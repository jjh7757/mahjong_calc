/// 판(국) 요약의 Mortal 일치율 · 의문수 · 별점(설계서 `docs/mortal_review_design_1201.md` 13절 1). 순수 Dart.
///
/// 일치율 = hero 자기 차례 결정([MortalMoveKind.turn] — 뽑은 뒤 · 울기 뒤 · 리치 선언 뒤 결정) 중 짐작 손패 · 강제 수(forced) ·
/// 규칙 위반을 뺀 것에서 등급 best 의 비율. 남의 버림에 대한 넘김 · 울기 결정은 넣지 않는다(천봉 기준값이 버림 결정이라 같게).
/// 별점 경계는 천봉 鳳凰卓 개발 200판의 국 · 자리 6,947개(결정 6개 이상)를 같은 정의의 일치율로 다섯 등분한 값
/// 90% · 83.3% · 75% · 66.7% — 분수 9/10 · 5/6 · 3/4 · 2/3 으로 정수 비교한다(5/6 = 83.33…% 가 부동소수 오차로 밀리지 않게).
library;

import 'mortal_review.dart';

/// 별점을 매기는 최소 결정 수(이보다 적으면 별 없음).
const mortalStarMinDecisions = 6;

/// 별점 기준 설명(요약 화면의 작은 글 · 누르면 보이는 한 줄).
const mortalStarBasisLabel = '천봉 고단자 국 기준';
const mortalStarBasisHelp = '천봉 鳳凰卓 국을 일치율로 다섯 등분한 기준입니다';

/// 일치 [matched] / 결정 [total] 의 별 1 ~ 5: ≥ 9/10 ★5 · ≥ 5/6 ★4 · ≥ 3/4 ★3 · ≥ 2/3 ★2 · 그 아래 ★1.
/// [total] 이 [mortalStarMinDecisions] 보다 적으면 null.
int? mortalStarsOf(int matched, int total) {
  if (total < mortalStarMinDecisions) return null;
  final m = matched, n = total;
  if (m * 10 >= 9 * n) return 5;
  if (m * 6 >= 5 * n) return 4;
  if (m * 4 >= 3 * n) return 3;
  if (m * 3 >= 2 * n) return 2;
  return 1;
}

/// 정수 % 반올림(반은 올림): [a] / [b] × 100. [b] 가 0 이면 null.
int? _pct(int a, int b) => b == 0 ? null : (200 * a + b) ~/ (2 * b);

/// 한 판의 일치율 셈.
class MortalMatchRate {
  /// 등급 best 인 결정 수.
  final int matched;

  /// 센 결정 수(분모).
  final int total;

  const MortalMatchRate(this.matched, this.total);

  /// 의문수(AI 와 다른 수) = 분모 − 일치.
  int get doubtful => total - matched;

  /// 일치율 %(반올림 정수). 분모가 0 이면 null.
  int? get pct => _pct(matched, total);

  /// 의문수 비율 % = 100 − 일치율(둘을 더하면 100). 분모가 0 이면 null.
  int? get doubtfulPct => total == 0 ? null : 100 - pct!;

  /// 별 1 ~ 5. 분모가 6 미만이면 null.
  int? get stars => mortalStarsOf(matched, total);

  /// "Mortal 일치율 72%(18 / 25)". 분모가 0 이면 "Mortal 일치율 —".
  String get rateText => total == 0 ? 'Mortal 일치율 —' : 'Mortal 일치율 $pct%($matched / $total)';

  /// "의문수 7(28%)".
  String get doubtfulText => total == 0 ? '의문수 —' : '의문수 $doubtful($doubtfulPct%)';
}

/// 판의 일치율: hero 자기 차례 결정 중 짐작 · 강제 · 규칙 위반을 뺀 것([MortalMove.counted])에서 best 의 비율.
MortalMatchRate mortalMatchRate(MortalGame g) {
  var m = 0, n = 0;
  for (final x in g.moves) {
    if (x.kind != MortalMoveKind.turn || !x.counted) continue;
    n++;
    if (x.grade == MortalGrade.best) m++;
  }
  return MortalMatchRate(m, n);
}
