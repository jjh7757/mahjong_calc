/// 복기 에이전트 사실표 4 의 `options[j].value`: 버린 뒤 텐파이인 후보마다 대기별 역 · 판 · 부 · 점수.
///
/// 규격은 `docs/review_agent_value_design_1124.md` 2절. 앱 엔진([findWaits] → `calculate`)을 그대로 부르고 엔진은 고치지 않는다.
///
/// - 재료: 버리기 전 손패([TurnReview.before]), hero 울기 전부를 엔진 묶음으로 바꿀 수 있음([engineMeldOf]),
///   국 이름에서 장풍(첫 글자가 동 · 남 · 서 · 북). 하나라도 없으면 값을 만들지 않는다(null → 사실표에 칸 없음).
///   대기가 하나도 없는 텐파이(자기 손에 4장 다 든 패만 기다림 등)도 값을 만들지 않는다.
/// - 상황: 자풍 = hero 바람, 장풍 = [roundWindOf], 도라 표시패 = [Paifu.doraIndicators](뒷도라 없음), 본장 0 · 공탁 없음.
///   일발 · 해저 · 영상 · 창깡 · 더블 리치 · 천화 · 지화는 모두 거짓.
/// - 적5: 버리기 전 손패 줄(리뷰와 같은 길 — 뽑기 → 울기 → 버림 사건)의 적5 + hero 울기 묶음의 적5. 실제 버림은 패보의 `red`
///   그대로, 다른 후보로 5 를 버릴 때는 보통 5 가 손에 있으면 보통 5 를 버린 것으로 친다(적5 뿐이면 적5 를 버림).
///   화료패 자신은 적5 가 아닌 것으로 친다.
/// - 리치: `already_riichi` = [TurnReview.status] 가 forced(이 버림 직전 탁자에서 hero 가 이미 리치 — 리치 선언 차례 자신은
///   선언 전이라 forced 가 아니다). `can_riichi` = 이미 리치가 아니고 멘젠(안깡만 허용).
/// - 후리텐: 대기 중 하나라도 이 버림 직전 hero 강(울려 나간 것 포함)에 있거나 이 후보 자신이면 참. 동순 · 리치 후 후리텐은 안 본다.
library;

import '../engine/calculator.dart';
import '../engine/efficiency.dart' show DiscardOption;
import '../engine/waits.dart';
import 'mh_context.dart' show engineMeldOf;
import 'paifu.dart';
import 'paifu_review.dart';
import 'paifu_score.dart' show roundWindOf;

/// 이 차례의 텐파이 후보(버린 뒤 샹텐 0)마다 값. 키는 후보 패 종류(0~33). 재료가 없으면 빈 맵.
Map<int, Map<String, dynamic>> tenpaiValues(Paifu p, TurnReview t) {
  final ctx = _Ctx.of(p, t);
  if (ctx == null) return const {};
  final out = <int, Map<String, dynamic>>{};
  for (final o in t.options) {
    if (o.shanten != 0) continue;
    final v = ctx.value(o);
    if (v != null) out[o.tile] = v;
  }
  return out;
}

/// 후보 [tile] 하나의 값. 텐파이 후보가 아니거나 재료가 없으면 null.
Map<String, dynamic>? tenpaiValueOf(Paifu p, TurnReview t, int tile) {
  DiscardOption? o;
  for (final x in t.options) {
    if (x.tile == tile) {
      o = x;
      break;
    }
  }
  if (o == null || o.shanten != 0) return null;
  return _Ctx.of(p, t)?.value(o);
}

bool _valid(int t) => t >= 0 && t < Tiles.count;

/// 패 종류가 적5 가 될 수 있는 5 이면 그 수트(0 만 · 1 통 · 2 삭), 아니면 null.
int? _fiveSuit(int t) => t < 27 && t % 9 == 4 ? t ~/ 9 : null;

/// 리뷰([reviewPaifu] 의 `_review`)와 같은 길로 찾은 버리기 전 닫힌 손패 줄(적5 표시 포함). 모르면 null.
List<PaifuTile>? _beforeTiles(Paifu p, int i) {
  final hero = p.hero;
  final e = p.events[i];
  PaifuEvent? draw;
  PaifuEvent? call;
  for (var j = i - 1; j >= 0; j--) {
    final f = p.events[j];
    if (f.seat != hero) continue;
    if (f.type == PaifuEventType.draw) {
      draw = f;
    } else if (f.type == PaifuEventType.call) {
      call = f;
    }
    break;
  }
  if (draw != null && draw.hand != null && draw.tile != null) return [...draw.hand!, draw.tile!];
  if (call != null && call.hand != null) return call.hand!;
  if (e.hand != null && e.tile != null) return [...e.hand!, e.tile!];
  return null;
}

/// 한 차례에서 후보마다 같은 재료.
class _Ctx {
  final TurnReview t;
  final List<int> before;
  final List<Meld> melds;
  final int meldRed;

  /// 버리기 전 닫힌 손의 적5 수(수트별).
  final List<int> handRed;
  final Situation dama;
  final bool already;
  final bool canRiichi;
  final Set<int> river;

  _Ctx(this.t, this.before, this.melds, this.meldRed, this.handRed, this.dama, this.already, this.canRiichi, this.river);

  static _Ctx? of(Paifu p, TurnReview t) {
    final before = t.before;
    if (before == null || before.length != Tiles.count) return null;
    final hero = p.hero;
    if (hero < 0 || hero > 3) return null;
    const winds = ['동', '남', '서', '북'];
    if (!winds.any(p.round.startsWith)) return null;
    final List<PaifuState> states;
    try {
      states = p.states;
    } catch (_) {
      return null;
    }
    if (t.eventIndex < 0 || t.eventIndex >= states.length) return null;
    final st = states[t.eventIndex];

    final melds = <Meld>[];
    var meldRed = 0;
    for (final m in st.melds[hero]) {
      final e = engineMeldOf(m, hero);
      if (e == null) return null;
      melds.add(e);
      for (final x in m.tiles) {
        if (x.red && _fiveSuit(x.tile) != null) meldRed++;
      }
    }
    if (melds.length != t.melds) return null;

    final handRed = [0, 0, 0];
    final tiles = _beforeTiles(p, t.eventIndex);
    if (tiles != null) {
      for (final x in tiles) {
        final s = _fiveSuit(x.tile);
        if (x.red && s != null) handRed[s]++;
      }
    }
    for (var s = 0; s < 3; s++) {
      final five = s * 9 + 4;
      if (handRed[s] > before[five]) handRed[s] = before[five];
    }

    final already = t.status == ReviewStatus.forced;
    final closed = melds.every((m) => !m.isOpen);
    return _Ctx(
      t,
      before,
      melds,
      meldRed,
      handRed,
      Situation(
        isTsumo: false,
        seatWind: Tiles.east + p.windOf(hero),
        roundWind: roundWindOf(p.round),
        doraIndicators: [
          for (final d in p.doraIndicators)
            if (_valid(d.tile)) d.tile,
        ],
      ),
      already,
      !already && closed,
      {
        for (final r in st.rivers[hero])
          if (_valid(r.tile.tile)) r.tile.tile,
      },
    );
  }

  /// 후보 [o](버린 뒤 샹텐 0) 의 값. 대기가 없거나 엔진이 손을 받지 않으면 null.
  Map<String, dynamic>? value(DiscardOption o) {
    final c = o.tile;
    if (!_valid(c) || before[c] == 0) return null;
    final counts = [...before];
    counts[c]--;
    final closed = [
      for (var k = 0; k < Tiles.count; k++)
        for (var n = 0; n < counts[k]; n++) k,
    ];
    if (closed.length != 13 - 3 * melds.length) return null;

    // 적5: 실제 버림은 기록 그대로, 다른 후보는 보통 5 가 있으면 보통 5 를 버린 것으로.
    final red = [...handRed];
    final s = _fiveSuit(c);
    if (s != null && red[s] > 0) {
      final bool removedRed;
      if (c == t.discard.tile) {
        removedRed = t.discard.red;
      } else {
        removedRed = before[c] <= red[s]; // 보통 5 가 없다.
      }
      if (removedRed) red[s]--;
      if (red[s] > counts[c]) red[s] = counts[c];
    }
    final redCount = red[0] + red[1] + red[2] + meldRed;

    final List<Wait> damaWaits, riichiWaits;
    try {
      damaWaits = already ? const [] : findWaits(closed, melds, dama, redCount: redCount);
      riichiWaits = (already || canRiichi) ? findWaits(closed, melds, dama.copyWith(riichi: true), redCount: redCount) : const [];
    } on ArgumentError {
      return null;
    }
    final base = already ? riichiWaits : damaWaits;
    if (base.isEmpty) return null;
    final riichiBy = {for (final w in riichiWaits) w.tile: w};
    final left = {for (final u in o.ukeire.tiles) u.tile: u.left};
    return {
      'already_riichi': already,
      'can_riichi': canRiichi,
      'furiten': base.any((w) => w.tile == c || river.contains(w.tile)),
      'waits': [
        for (final w in base)
          {
            'tile': Tiles.toCode(w.tile),
            'left': left[w.tile] ?? 0,
            'dama_ron': already ? null : _score(w.ron, ron: true),
            'dama_tsumo': already ? null : _score(w.tsumo, ron: false),
            'riichi_ron': _score(riichiBy[w.tile]?.ron, ron: true),
            'riichi_tsumo': _score(riichiBy[w.tile]?.tsumo, ron: false),
          },
      ],
    };
  }
}

/// 엔진 결과 → 칸 하나. 역이 없으면(또는 계산하지 않았으면) null.
/// 론은 방총자가 내는 값, 쯔모는 세 자리에게 받는 합계(본장 0). 도라 · 적도라는 `yaku` 에서 빼 `dora` 에 판 수 합.
Map<String, dynamic>? _score(ScoreResult? r, {required bool ron}) {
  if (r == null || !r.isValid) return null;
  var dora = 0;
  final yaku = <String>[];
  for (final y in r.yaku) {
    switch (y.yaku) {
      case Yaku.dora || Yaku.akaDora:
        dora += y.han;
      case Yaku.uraDora:
        break; // 뒷도라 표시패를 넣지 않으므로 나오지 않는다.
      default:
        yaku.add(y.yaku.label);
    }
  }
  return {
    'points': ron ? r.payment.ron : r.payment.total,
    'han': r.han,
    'fu': r.fu.total,
    'yaku': yaku,
    'dora': dora,
    'limit': r.limit == Limit.none ? null : r.limit.label,
  };
}
