/// 패보 판 요약 화면(설계서 `docs/paifu_review_ui_design_1121.md` 3-1): 패효율 큰 숫자, 등급별 개수 세로 표,
/// 평가 안 함 네 묶음, 배울 장면(최대 3), 판 전체 질문 칩(묻는 곳이 있을 때만), "복기 시작" · "처음부터 보기".
///
/// 손패가 있는 패보를 열면 재생 화면보다 먼저 보인다(9절 ②). 계산은 [PaifuReview] 의 getter 가 하고 여기서는 그리기만 한다.
library;

import 'package:flutter/material.dart';

import '../../paifu/mortal_match_rate.dart';
import '../../paifu/mortal_review.dart';
import '../../paifu/mortal_sentence.dart';
import '../../paifu/paifu.dart';
import '../../paifu/paifu_review.dart';
import '../../paifu/review_sentence.dart';
import 'review_view.dart';

/// 판 요약 화면의 몸통(앱 막대는 재생 화면 쪽이 그린다).
class PaifuReviewSummary extends StatelessWidget {
  final Paifu paifu;
  final PaifuReview review;

  /// 머리 줄 끝의 결과("론" · "쯔모" · "유국"). 빈 글이면 적지 않는다.
  final String result;

  /// 등급 문턱(도움말 "임시 기준" 줄에 그대로 적는다).
  final ReviewThresholds thresholds;

  /// 복기 시작(첫 걸음 + 배패 말풍선부터).
  final VoidCallback onStart;

  /// 처음부터 보기(말풍선 없는 재생 화면).
  final VoidCallback onPlay;

  /// 배울 장면을 눌렀을 때: 그 걸음(버린 뒤 걸음 = eventIndex + 1).
  final ValueChanged<int> onLesson;

  /// 판 전체 질문(복기 질문 창의 추천 질문과 같은 글). [onAsk] 가 있고 비어 있지 않을 때만 칩 줄을 그린다.
  final List<String> questions;

  /// 질문 칩을 눌렀을 때: 그 글(복기 화면의 질문 창에서 답한다). null 이면(키 없는 빌드) 칩 줄을 그리지 않는다.
  final ValueChanged<String>? onAsk;

  /// Mortal 등급 상태(설계서 docs/mortal_review_design_1201.md 11절 4). off 면 지금 화면 그대로.
  /// ready 이고 [review] 에 Mortal 결과가 붙어 있으면 등급 표 · 배울 장면 · 남의 버림 판단을 Mortal 로.
  final MortalLoadStatus mortal;

  /// fallback 의 까닭 한 줄.
  final String? mortalWhy;

  /// fallback 에서 다시 불러오기(나아질 수 있는 실패일 때만).
  final VoidCallback? onMortalRetry;

  /// 자리 이름(남의 버림 판단 줄). null 이면 "N번 자리".
  final String Function(int seat)? seatLabel;

  const PaifuReviewSummary({
    super.key,
    required this.paifu,
    required this.review,
    this.result = '',
    this.thresholds = const ReviewThresholds(),
    required this.onStart,
    required this.onPlay,
    required this.onLesson,
    this.questions = const [],
    this.onAsk,
    this.mortal = MortalLoadStatus.off,
    this.mortalWhy,
    this.onMortalRetry,
    this.seatLabel,
  });

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final scheme = theme.colorScheme;
    final r = review;
    final pct = r.efficiencyPct;
    final muted = theme.textTheme.bodySmall?.copyWith(color: scheme.onSurfaceVariant);
    final head = paifu.title.isNotEmpty ? paifu.title : paifu.round;
    final useMortal = mortal == MortalLoadStatus.ready && r.mortalUsable;
    final mg = useMortal ? r.mortal : null;
    final lessons = r.shownLessons();
    final ask = onAsk;

    Widget gradeRow(ReviewGrade g) {
      final n = r.shownGradeCount(g);
      final row = Padding(
        padding: const EdgeInsets.symmetric(vertical: 3),
        child: Row(
          children: [
            SizedBox(width: 72, child: Text(gradeName(g), style: theme.textTheme.bodyLarge)),
            ReviewGradeIcon(g, size: 24),
            const Spacer(),
            Text(
              '$n',
              key: ValueKey('paifu-summary-count-${g.name}'),
              style: theme.textTheme.titleMedium?.copyWith(fontWeight: FontWeight.w700),
            ),
          ],
        ),
      );
      // 0 인 줄도 지우지 않고 흐리게(판마다 표 모양이 같게).
      return Opacity(key: ValueKey('paifu-summary-grade-${g.name}'), opacity: n == 0 ? 0.38 : 1, child: row);
    }

    return SingleChildScrollView(
      key: const ValueKey('paifu-summary'),
      padding: const EdgeInsets.fromLTRB(16, 12, 16, 24),
      child: Center(
        child: ConstrainedBox(
          constraints: const BoxConstraints(maxWidth: 560),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              Text(result.isEmpty ? head : '$head · $result',
                  style: theme.textTheme.bodyMedium?.copyWith(color: scheme.onSurfaceVariant)),
              const SizedBox(height: 12),
              // Mortal 을 쓰는 판: 맨 위에 별점 · 일치율 · 의문수(13절 1 — 마작일번가 AI 패보 해석의 정보 짜임, 우리 테마).
              if (mg != null) _MortalStars(rate: mortalMatchRate(mg)),
              // 패효율(엔진 유효패 지표)은 Mortal 등급을 쓰는 판에서는 숨긴다(설계서 mortal_review_design_1201.md 12절).
              if (mg == null) ...[
                Row(
                  crossAxisAlignment: CrossAxisAlignment.center,
                  children: [
                    Text('패효율', style: theme.textTheme.titleLarge),
                    const Spacer(),
                    Container(
                      padding: const EdgeInsets.symmetric(horizontal: 18, vertical: 8),
                      decoration: BoxDecoration(
                        color: scheme.surfaceContainerHigh,
                        borderRadius: BorderRadius.circular(10),
                        border: Border.all(color: scheme.outlineVariant),
                      ),
                      child: Text(
                        pct == null ? '—' : '$pct',
                        key: const ValueKey('paifu-summary-pct'),
                        style: theme.textTheme.displaySmall?.copyWith(fontWeight: FontWeight.w800),
                      ),
                    ),
                  ],
                ),
                const SizedBox(height: 8),
                Text(
                  pct == null ? '평가할 버림이 없습니다' : '버림 ${r.turns.length}번 가운데 ${r.gradedCount}번을 평가했습니다.',
                  key: const ValueKey('paifu-summary-evaluated'),
                  style: theme.textTheme.bodyMedium,
                ),
                Text('유효패 수만 본 값입니다. 수비와 점수 판단은 들어 있지 않습니다.',
                    key: const ValueKey('paifu-summary-pct-note'), style: theme.textTheme.bodyMedium),
              ],
              if (mg == null)
                Text(
                  '등급 기준(최선보다 유효패가 ${thresholds.goodPct}% 이하로 적으면 좋음, '
                  '${thresholds.inaccuracyPct}% 이하면 부정확, 그보다 많으면 실수)은 임시 기준입니다.',
                  key: const ValueKey('paifu-summary-threshold'),
                  style: muted,
                ),
              if (mortal != MortalLoadStatus.off) ...[
                const SizedBox(height: 8),
                _MortalSourceBlock(mortal: mortal, game: mg, why: mortalWhy, onRetry: onMortalRetry),
              ],
              const Divider(height: 24),
              for (final g in ReviewGrade.values) gradeRow(g),
              const Divider(height: 24),
              Row(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  SizedBox(width: 72, child: Text('평가 안 함', style: muted)),
                  Expanded(
                    child: Text(
                      mg != null
                          ? '리치 중 ${mg.forcedCount} · 짐작 손패 ${mg.guessedCount} · $ruleViolationText ${mg.ruleViolationCount}'
                          : '리치 중 ${r.forcedCount} · 수비 ${r.defenseCount} · '
                              '화료 형태 ${r.completeCount} · 손패 모름 ${r.handUnknownCount}',
                      key: const ValueKey('paifu-summary-skip'),
                      style: muted,
                    ),
                  ),
                ],
              ),
              const Divider(height: 24),
              Text('배울 장면', style: theme.textTheme.titleMedium?.copyWith(fontWeight: FontWeight.w700)),
              const SizedBox(height: 4),
              if (lessons.isEmpty)
                Text(mg != null ? '이 판은 Mortal 이 지적한 버림이 없습니다' : '이 판은 유효패 수에서 지적할 곳이 없습니다',
                    key: const ValueKey('paifu-summary-nolesson'), style: theme.textTheme.bodyMedium)
              else
                for (final (i, t) in lessons.indexed)
                  InkWell(
                    key: ValueKey('paifu-summary-lesson-$i'),
                    onTap: () => onLesson(t.eventIndex + 1),
                    child: Padding(
                      padding: const EdgeInsets.symmetric(vertical: 8),
                      child: Row(
                        children: [
                          ReviewGradeIcon((t.shownGrade ?? t.grade)!, size: 22),
                          const SizedBox(width: 10),
                          Expanded(
                            child: Text('${t.turn}순 ${tileText(t.discard)} 버림',
                                maxLines: 1, overflow: TextOverflow.ellipsis, style: theme.textTheme.bodyLarge),
                          ),
                          Text(mg != null && t.mortal != null ? mortalLessonText(t) : lessonLossText(t),
                              style: theme.textTheme.bodyMedium),
                          const Icon(Icons.chevron_right),
                        ],
                      ),
                    ),
                  ),
              if (mg != null && mg.callDiffs.isNotEmpty) ...[
                const Divider(height: 24),
                Text('울기 · 론 판단', style: theme.textTheme.titleMedium?.copyWith(fontWeight: FontWeight.w700)),
                Text('남의 버림에 Mortal 과 다르게 응답한 곳(넘겨야 했는데 울었다 · 울어야 했는데 넘겼다)', style: muted),
                for (final (i, m) in mg.callDiffs.indexed)
                  InkWell(
                    key: ValueKey('paifu-summary-call-$i'),
                    onTap: () => onLesson(m.eventIndex + 1),
                    child: Padding(
                      padding: const EdgeInsets.symmetric(vertical: 8),
                      child: Row(
                        children: [
                          if (m.shownGrade != null)
                            ReviewGradeIcon(m.shownGrade!, size: 22)
                          else
                            Icon(Icons.gavel, size: 22, color: scheme.error),
                          const SizedBox(width: 10),
                          Expanded(
                            child: Text(_callLine(m),
                                maxLines: 1, overflow: TextOverflow.ellipsis, style: theme.textTheme.bodyLarge),
                          ),
                          Text('$mortalSourceLabel ${mortalActionText(m.decision.best)}', style: theme.textTheme.bodyMedium),
                          const Icon(Icons.chevron_right),
                        ],
                      ),
                    ),
                  ),
              ],
              if (ask != null && questions.isNotEmpty) ...[
                const SizedBox(height: 16),
                Column(
                  key: const ValueKey('paifu-summary-ask'),
                  crossAxisAlignment: CrossAxisAlignment.stretch,
                  children: [
                    Text('질문', style: theme.textTheme.titleSmall?.copyWith(fontWeight: FontWeight.w700)),
                    const SizedBox(height: 6),
                    Wrap(
                      spacing: 6,
                      runSpacing: 6,
                      children: [
                        for (final (i, q) in questions.indexed)
                          ActionChip(
                            key: ValueKey('paifu-summary-ask-$i'),
                            label: Text(q),
                            visualDensity: VisualDensity.compact,
                            onPressed: () => ask(q),
                          ),
                      ],
                    ),
                    const SizedBox(height: 4),
                    Text('누르면 복기 화면의 질문 창에서 답합니다.', style: muted),
                  ],
                ),
              ],
              const SizedBox(height: 20),
              FilledButton(
                key: const ValueKey('paifu-summary-start'),
                style: FilledButton.styleFrom(minimumSize: const Size.fromHeight(52)),
                onPressed: onStart,
                child: const Text('복기 시작', style: TextStyle(fontSize: 18)),
              ),
              const SizedBox(height: 4),
              TextButton(
                key: const ValueKey('paifu-summary-play'),
                onPressed: onPlay,
                child: const Text('처음부터 보기'),
              ),
            ],
          ),
        ),
      ),
    );
  }

  /// "남 플레이어 2 · 5통 → 넘김"(규칙 위반이면 "… → 화료 · 규칙 위반").
  String _callLine(MortalMove m) {
    final e = m.eventIndex >= 0 && m.eventIndex < paifu.events.length ? paifu.events[m.eventIndex] : null;
    final tile = e?.tile ?? (e != null && e.callTiles.isNotEmpty ? e.callTiles.first : null);
    final who = (seatLabel ?? (s) => '${s + 1}번 자리')(m.seat);
    final rv = m.grade == MortalGrade.ruleViolation ? ' · 규칙 위반' : '';
    return '$who · ${tile == null ? '' : tileText(tile)} → ${mortalActionText(m.decision.actual)}$rv';
  }
}

/// 요약 화면 맨 위 Mortal 별점 칸: 별 1 ~ 5(분모 6 미만이면 "결정이 적어 별점 없음") + "천봉 고단자 국 기준"(누르면 한 줄
/// 설명), "Mortal 일치율 72%(18 / 25)", "의문수 7(28%)".
class _MortalStars extends StatelessWidget {
  final MortalMatchRate rate;
  const _MortalStars({required this.rate});

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final scheme = theme.colorScheme;
    final muted = theme.textTheme.bodySmall?.copyWith(color: scheme.onSurfaceVariant);
    final stars = rate.stars;
    return Column(
      key: const ValueKey('paifu-summary-stars'),
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        Row(
          children: [
            if (stars != null)
              Semantics(
                key: ValueKey('paifu-summary-stars-$stars'),
                label: '별 $stars개',
                excludeSemantics: true,
                child: Row(
                  mainAxisSize: MainAxisSize.min,
                  children: [
                    for (var i = 0; i < 5; i++)
                      Icon(i < stars ? Icons.star : Icons.star_border, size: 30, color: scheme.primary),
                  ],
                ),
              )
            else
              Text('결정이 적어 별점 없음', key: const ValueKey('paifu-summary-stars-none'), style: theme.textTheme.bodyLarge),
            const SizedBox(width: 8),
            Flexible(
              child: Tooltip(
                message: mortalStarBasisHelp,
                triggerMode: TooltipTriggerMode.tap,
                child: Text.rich(
                  TextSpan(children: [
                    TextSpan(text: mortalStarBasisLabel, style: muted),
                    WidgetSpan(
                      alignment: PlaceholderAlignment.middle,
                      child: Padding(
                        padding: const EdgeInsets.only(left: 2),
                        child: Icon(Icons.info_outline, size: 14, color: scheme.onSurfaceVariant),
                      ),
                    ),
                  ]),
                  key: const ValueKey('paifu-summary-stars-basis'),
                ),
              ),
            ),
          ],
        ),
        const SizedBox(height: 4),
        Text(rate.rateText,
            key: const ValueKey('paifu-summary-match'),
            style: theme.textTheme.titleMedium?.copyWith(fontWeight: FontWeight.w700)),
        Text(rate.doubtfulText, key: const ValueKey('paifu-summary-doubt'), style: theme.textTheme.bodyMedium),
      ],
    );
  }
}

/// 요약 화면의 등급 출처 칸:Mortal 이면 출처 · 규칙 · 센 결정 수, 받는 중이면 한 줄, 못 쓰면 까닭 + 다시 불러오기.
class _MortalSourceBlock extends StatelessWidget {
  final MortalLoadStatus mortal;
  final MortalGame? game;
  final String? why;
  final VoidCallback? onRetry;
  const _MortalSourceBlock({required this.mortal, required this.game, required this.why, required this.onRetry});

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final muted = theme.textTheme.bodySmall?.copyWith(color: theme.colorScheme.onSurfaceVariant);
    final g = game;
    final List<Widget> children;
    if (g != null) {
      children = [
        Text('등급: Mortal-S42(딥러닝 마작 AI) · 숫자: Mortal 이 그 수를 고를 확률', style: theme.textTheme.bodyMedium),
        Text('결정 ${g.moves.length}번 가운데 ${g.countedTotal}번을 셌습니다(남의 버림에 대한 넘김 · 울기 포함).',
            key: const ValueKey('paifu-summary-mortal-count'), style: muted),
        Text(mortalRuleText(g.response.gradeRule), key: const ValueKey('paifu-summary-mortal-rule'), style: muted),
      ];
    } else if (mortal == MortalLoadStatus.loading) {
      children = [Text('Mortal 등급 불러오는 중… 지금은 계산 엔진 등급입니다.', style: muted)];
    } else {
      children = [
        Text('등급: 계산 엔진${why == null ? '' : ' — $why'}', style: muted),
        if (onRetry != null)
          Align(
            alignment: Alignment.centerLeft,
            child: TextButton.icon(
              key: const ValueKey('paifu-summary-mortal-retry'),
              icon: const Icon(Icons.refresh, size: 18),
              label: const Text('Mortal 다시 불러오기'),
              onPressed: onRetry,
            ),
          ),
      ];
    }
    return Column(
      key: ValueKey('paifu-summary-mortal-${mortal.name}'),
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: children,
    );
  }
}
