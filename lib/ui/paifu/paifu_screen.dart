import 'dart:async';
import 'dart:convert';
import 'dart:math' as math;

import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:shared_preferences/shared_preferences.dart';

import '../../engine/hand.dart';
import '../../engine/tile.dart';
import '../../paifu/agent_facts.dart';
import '../../paifu/hand_restore/restore_ui.dart';
import '../../paifu/hand_restore/restorer.dart';
import '../../paifu/mortal_sentence.dart';
import '../../paifu/paifu.dart';
import '../../paifu/paifu_review.dart';
import '../../paifu/paifu_score.dart';
import '../../paifu/paifu_store.dart';
import '../../paifu/review_chat.dart';
import '../../paifu/review_sentence.dart';
import '../../paifu/start_hand.dart';
import '../../services/mortal_review_client.dart';
import '../../services/review_ask_client.dart';
import '../kiosk.dart';
import '../result_screen.dart';
import '../settings_screen.dart';
import 'review_ask_panel.dart';
import 'review_summary_view.dart';
import 'review_view.dart';
import 'start_hand_sheet.dart';
import 'table_tilt.dart';
import '../tile_view.dart';

/// 복기 질문 창(단추 줄 "질문" · 요약 화면의 판 전체 질문 칩 → POST /v2/review/ask)을 보일지.
/// 11-24 사용자 결정으로 접음 — 서버 라우트도 내렸다(mahjong-recognizer chore/remove-review-ask). 코드(review_chat ·
/// review_ask_client · review_ask_panel · agent_facts)는 남겨 두어, 다시 켜려면 서버 라우트를 복구하고 이 값을 true 로.
const bool kReviewAskEnabled = false;

const _winds = ['동', '남', '서', '북'];

/// 복기 · 재생 화면 단축키(→ ← ↓ ↑ space).
enum _ReviewKey { next, prev, heroNext, heroPrev, playPause }

class _ReviewKeyIntent extends Intent {
  final _ReviewKey key;
  const _ReviewKeyIntent(this.key);
}

/// 글을 쓰는 중([typing])이면 꺼져서 키가 글 입력으로 넘어간다(Shortcuts 가 꺼진 행동의 키는 삼키지 않음).
class _ReviewKeyAction extends Action<_ReviewKeyIntent> {
  final void Function(_ReviewKey) onKey;
  final bool Function() typing;
  _ReviewKeyAction({required this.onKey, required this.typing});

  @override
  bool isEnabled(_ReviewKeyIntent intent) => !typing();

  @override
  Object? invoke(_ReviewKeyIntent intent) {
    onKey(intent.key);
    return null;
  }
}

const _tableFelt = Color(0xFF1F4D3A);
const _centerBg = Color(0xFF12241D);
const _backColor = Color(0xFFD8A23A);

/// 입체 탁자에서 패를 그리는 층: 평면(끔) · 앞면 층 · 두께 층(앞면 층 아래 같은 배치) · 한 층(패마다 두께를 붙임).
enum _Pass { flat, faces, slabs, single, hand }

String _tileName(PaifuTile t) => t.red ? '적${Tiles.name(t.tile)}' : Tiles.name(t.tile);

/// 묶음 그림(assets)에 든 패보 한 판을 읽어 재생 화면으로 연다.
class PaifuAssetScreen extends StatefulWidget {
  final String asset;
  const PaifuAssetScreen({super.key, required this.asset});

  static Future<Paifu> load(String asset, {AssetBundle? bundle}) async =>
      Paifu.fromJson(jsonDecode(await (bundle ?? rootBundle).loadString(asset)) as Map<String, dynamic>);

  @override
  State<PaifuAssetScreen> createState() => _PaifuAssetScreenState();
}

class _PaifuAssetScreenState extends State<PaifuAssetScreen> {
  late final Future<Paifu> _paifu = PaifuAssetScreen.load(widget.asset);

  @override
  Widget build(BuildContext context) {
    return FutureBuilder<Paifu>(
      future: _paifu,
      builder: (context, snap) {
        if (snap.hasData) return PaifuScreen(paifu: snap.data!);
        return kioskWrap(
          context,
          Scaffold(
            appBar: AppBar(title: const Text('패보')),
            body: Center(
              child: snap.hasError ? Text('패보를 읽지 못했습니다\n${snap.error}') : const CircularProgressIndicator(),
            ),
          ),
        );
      },
    );
  }
}

/// 패보 화면의 세 모습(설계서 `docs/paifu_review_ui_design_1121.md`).
/// summary = 판 요약(3-1), review = 복기(말풍선 · 탁자 · 수 띠 · 단추 줄, 3-2 · 3-7), play = 지금까지의 재생 화면
/// (자동 재생 · 사건 목록 · 시작 손패 입력 · 손패 복원 단추, 말풍선 없음).
enum PaifuView { summary, review, play }

/// 패보 재생: 한 사람(hero)의 매 순 손패 + 네 자리의 버림을 걸음마다 넘겨 본다.
///
/// 손패가 있는 패보(`Paifu.hasHeroHands`)는 판 요약을 먼저 띄우고(9절 ②), "복기 시작" 이면 복기 화면, "처음부터 보기" 면
/// 재생 화면으로 간다. 손패가 없는 판은 바로 재생 화면이다(시작 손패 입력 · 손패 복원 단추가 그 패널에 그대로 있다).
class PaifuScreen extends StatefulWidget {
  final Paifu paifu;

  /// 리뷰 카드의 엔진 참고값을 뒤에서 내는 함수(기본 [computeEngineReview]). 시험에서 바꿔 끼운다.
  final EngineReviewRunner engineReview;

  /// 이 패보가 든 대국([PaifuStore] 열쇠). 있으면(기기에 저장된 패보) 손패 복원 · 되돌리기를 낸다. 예시(asset)는 null.
  final String? gameId;

  /// 손패 복원(Claude API)에 쓰는 것(녹화 폴더 확인 · 실행기). 시험에서 바꿔 끼운다.
  final HandRestoreSetup restoreSetup;

  /// 복기 질문 창이 서버에 묻는 함수. null(기본)이면 화면이 [ReviewAskClient] 하나를 만들어 쓴다 — 그때 "키 있음" 은
  /// [ReviewConfig.isConfigured]. 시험에서 가짜를 넣으면 키가 있는 것으로 본다.
  final ReviewAsker? asker;

  /// Mortal 등급(판독 서버 `POST /v2/review/mortal`)을 받는 함수. null(기본)이면 서버 키가 있는 빌드에서만
  /// [MortalReviewService] 하나를 만들어 쓰고, 키가 없으면 Mortal 을 부르지 않는다(지금과 같은 엔진 등급).
  /// 시험에서 가짜를 넣는다.
  final MortalReviewer? mortalReview;

  /// 같은 반장의 패보(국 순서, 이 패보 포함). 있으면 복기 조작 줄의 국 ◀ ▶ 로 앞뒤 국으로 옮긴다(설계서
  /// mortal_review_design_1201.md 21절 1). 목록 화면이 넘긴다 — 저장 대국 목록은 그 대국의 패보 전부, 예시 목록은 같은 묶음
  /// (2반장 · 3반장). null 이면 ◀ ▶ 는 흐리게 국 이름만.
  final List<Paifu>? siblings;
  const PaifuScreen({
    super.key,
    required this.paifu,
    this.engineReview = computeEngineReview,
    this.gameId,
    this.restoreSetup = const HandRestoreSetup(),
    this.asker,
    this.mortalReview,
    this.siblings,
  });

  @override
  State<PaifuScreen> createState() => _PaifuScreenState();
}

class _PaifuScreenState extends State<PaifuScreen> {
  static const _rowH = 40.0;
  static const _speeds = [(2000, '느리게'), (1000, '보통'), (400, '빠르게')];

  int _step = 0;
  Timer? _timer;
  int _intervalMs = 1000;
  final _log = ScrollController();

  /// 지금 보는 패보(손패 복원 · 되돌리기로 바뀜).
  late Paifu _paifu = widget.paifu;
  Paifu get _p => _paifu;
  int get _last => _p.states.length - 1;
  bool get _playing => _timer != null;

  /// 끝 걸음의 점수 계산(화료로 끝났고 끝 손패가 적힌 패보만). 룰 설정을 읽으면 그 룰로 다시 낸다.
  RuleSet _rules = RuleSet.standard;
  late PaifuScore? _score = scoreOf(_p);
  bool _resultOpen = false;

  /// hero 버림마다의 평가. 숫자 있는 차례가 없는 판이면 리뷰 위젯을 그리지 않는다.
  /// 처음엔 엔진 없이(빠름) 그리고, 뒤에서 낸 엔진 포함 평가가 오면 바꾼다(등급은 같고 참고값만 더해짐).
  late PaifuReviewIndex _review = PaifuReviewIndex.of(_p);
  EngineReviewStatus _engine = EngineReviewStatus.off;
  Timer? _engineTimer;

  // ── Mortal 등급(설계서 docs/mortal_review_design_1201.md 11절) ──

  /// 서버 상태. off 면(키 없음 · 서버에 기능 없음) 화면은 지금과 같다.
  MortalLoadStatus _mortal = MortalLoadStatus.off;

  /// 받은 결과(ok 가 아니어도 상태 · 까닭을 들고 있다). 리뷰에 붙일 때 쓴다.
  MortalGame? _mortalGame;

  /// 대체(엔진 등급) 까닭 한 줄과 다시 불러오기로 나아질 수 있는지.
  String? _mortalWhy;
  bool _mortalRetry = false;

  /// [PaifuScreen.mortalReview] 가 없을 때 쓰는 서비스(dispose 에서 닫음).
  MortalReviewService? _mortalService;

  MortalReviewer? get _mortalReviewer {
    final w = widget.mortalReview;
    if (w != null) return w;
    if (!ReviewConfig.isConfigured) return null;
    return (_mortalService ??= MortalReviewService(MortalReviewClient())).review;
  }

  /// 리뷰 [r] 에 받은 Mortal 결과를 붙여 걸음 색인으로. Mortal 결과가 없으면 지금과 같다.
  PaifuReviewIndex _indexOf(PaifuReview r) {
    final g = _mortalGame;
    return PaifuReviewIndex.fromReview(g == null ? r : attachMortal(r, g));
  }

  // ── 복기 화면(설계서 3-1 ~ 3-9) ──

  /// 지금 보이는 모습. 손패가 있는 판은 요약부터.
  late PaifuView _view = _p.hasHeroHands ? PaifuView.summary : PaifuView.play;

  /// 단계 걸음(배패 · 리치 · 끝).
  late List<ReviewStage> _stages = reviewStages(_p);

  /// 단계 말풍선을 일부러 띄운 걸음("다음" · 단계 아이콘 · 복기 시작). 내 버림이 없는 단계 걸음은 이 값과 상관없이 단계 말풍선.
  int? _stageFor;

  /// 펼침: 최선 보기(막대) · 후보 · 참고값. 후보 · 참고값은 판을 보는 동안 펼친 채로 둔다.
  bool _bestView = false;
  bool _showCandidates = false;
  bool _showEngine = false;

  /// 가로 화면의 Mortal 차례: 후보 패널을 기본으로 펼친다(설계서 mortal_review_design_1201.md 13절 2). 사용자가 "후보" 로
  /// 닫으면 참(판을 보는 동안 닫힌 채). 엔진 차례 · 세로 화면은 지금처럼 [_showCandidates] 를 쓴다.
  bool _mortalPanelOff = false;

  /// 지금 복기 화면이 가로(탁자 왼쪽 + 오른쪽 패널)인가 — [_reviewBody] 가 그릴 때 정한다.
  bool _wide = false;

  /// 최선 보기에서 누른 막대의 패 종류.
  int? _barTile;

  /// 입체 탁자(설계서 mortal_review_design_1201.md 15절, ⚙ "입체 탁자"). 재생 · 복기 탁자 모두.
  bool _tilt = PaifuTiltStore.current;

  Future<void> _loadTilt() async {
    final on = await PaifuTiltStore.load();
    if (mounted && on != _tilt) setState(() => _tilt = on);
  }

  void _setTilt(bool on) {
    setState(() => _tilt = on);
    PaifuTiltStore.save(on);
  }

  /// 수 띠 칸(리뷰가 바뀌면 다시 만든다).
  List<StripEntry>? _stripCache;
  PaifuReviewIndex? _stripFor;

  // ── 복기 질문 창(설계서 docs/paifu_review_agent_app_design_1122.md 3절) ──

  /// "질문" 펼침. 후보 · 참고값과 같은 자리를 써서 한 번에 하나만 켠다.
  bool _askOpen = false;

  /// [PaifuScreen.asker] 가 없을 때 쓰는 서버 클라이언트(dispose 에서 닫음).
  ReviewAskClient? _askClient;

  /// 대화(창을 닫았다 열어도 · 걸음을 옮겨도 남음, 패보가 바뀌면 비움).
  late final ReviewAskController _ask = ReviewAskController(
    asker: ({required facts, required question, history = const []}) =>
        (widget.asker ?? (_askClient ??= ReviewAskClient()).ask)(facts: facts, question: question, history: history),
    facts: _askFacts,
    engine: () => _engine,
  );

  /// 사실표 캐시: 같은 리뷰 객체면 다시 만들지 않는다.
  Map<String, dynamic>? _factsCache;
  PaifuReviewIndex? _factsFor;

  Map<String, dynamic> _askFacts() {
    final cached = _factsCache;
    if (cached != null && identical(_factsFor, _review)) return cached;
    _factsFor = _review;
    return _factsCache = agentFacts(_p, _review.review);
  }

  /// 글자판이 올라와 있는가(build 에서 셈). 세로 질문 시트를 탁자 영역 전체까지 키운다.
  bool _keyboardUp = false;

  bool get _askConfigured => widget.asker != null || ReviewConfig.isConfigured;

  /// 복기 · 재생 화면의 방향키 · space 를 받는 자리. 입력 줄에서 빠져나오면 이리 되돌린다.
  final _keysFocus = FocusNode(debugLabel: 'paifu-keys');
  late final _keyAction = _ReviewKeyAction(onKey: _onReviewKey, typing: _typing);

  @override
  void initState() {
    super.initState();
    if (kReviewAskEnabled && widget.asker == null) _askClient = ReviewAskClient();
    _ask.inputFocus.addListener(_askFocusChanged);
    _loadRules();
    _loadTilt();
    _loadStartHand();
    _startEngineReview();
    _startMortal();
    _loadRestoreState();
  }

  /// 입력 줄이 포커스를 잃었는데 다른 자리가 받지 않았으면(창을 닫음 · 보냄) 방향키 자리로 되돌린다.
  void _askFocusChanged() {
    if (_ask.inputFocus.hasFocus) return;
    WidgetsBinding.instance.addPostFrameCallback((_) {
      if (!mounted || _ask.inputFocus.hasFocus) return;
      final f = FocusManager.instance.primaryFocus;
      if (f == null || f is FocusScopeNode) _keysFocus.requestFocus();
    });
  }

  /// 입력 줄에 글을 쓰는 중인가 — 그때는 복기 화면 단축키가 걸음을 옮기거나 재생을 켜지 않고 글 입력으로 넘긴다.
  bool _typing() {
    final f = FocusManager.instance.primaryFocus;
    if (f == null) return false;
    if (identical(f, _ask.inputFocus)) return true;
    final ctx = f.context;
    return ctx != null && (ctx.widget is EditableText || ctx.findAncestorStateOfType<EditableTextState>() != null);
  }

  void _onReviewKey(_ReviewKey k) {
    switch (k) {
      case _ReviewKey.next:
        _next();
      case _ReviewKey.prev:
        _go(_step - 1);
      case _ReviewKey.heroNext:
        _heroTurn(1);
      case _ReviewKey.heroPrev:
        _heroTurn(-1);
      case _ReviewKey.playPause:
        _playing ? _stop() : _play();
    }
  }

  void _setAskOpen(bool on) {
    setState(() {
      _askOpen = on;
      if (on) {
        _showCandidates = false;
        _showEngine = false;
      }
    });
    if (!on) _ask.inputFocus.unfocus();
  }

  /// 보낸 뒤: 글자판을 내려 답이 보이게 한다(방향키 자리는 [_askFocusChanged] 가 되돌림).
  void _askSent() => _ask.inputFocus.unfocus();

  /// "N순 보기": 그 차례의 걸음(창은 연 채로).
  void _askGoto(int turn) {
    final step = _askStepOf(turn);
    if (step == null) return;
    _stop();
    _go(step);
  }

  int? _askStepOf(int turn) {
    for (final t in _review.review.turns) {
      if (t.turn == turn) return t.eventIndex + 1;
    }
    return null;
  }

  /// 손패 복원: API 키가 있는지(키 자체는 다시 보여 주지 않음) · 되돌릴 원본이 있는지.
  bool _hasKey = false;
  bool _hasOriginal = false;
  bool _restoring = false;

  Future<void> _loadRestoreState() async {
    final gid = widget.gameId;
    if (gid == null) return;
    try {
      final key = await ClaudeKeyStore.load();
      final orig = await RestoreStore.hasOriginal(gid, _p.id);
      if (!mounted) return;
      setState(() {
        _hasKey = key != null;
        _hasOriginal = orig;
      });
    } catch (_) {}
  }

  /// 패보를 바꿔 끼우고(복원 · 되돌리기) 점수 · 리뷰 · 시작 손패를 다시 셈한다.
  void _replacePaifu(Paifu p) {
    setState(() => _resetFor(p));
    _loadRestoreState();
  }

  void _resetFor(Paifu p) {
    _engineTimer?.cancel();
    _engineTimer = null;
    _paifu = p;
    _step = _step.clamp(0, _last);
    _score = scoreOf(_p, rules: _rules);
    _mortalGame = null;
    _review = PaifuReviewIndex.of(_p);
    _engine = EngineReviewStatus.off;
    _startHand = const [];
    _infer = null;
    // 복기 화면: 단계 · 수 띠를 다시 셈. 손패가 없어진 판이면 재생 화면으로(보던 모습은 그대로 둔다).
    _stages = reviewStages(p);
    _stageFor = null;
    _barTile = null;
    _stripCache = null;
    if (!p.hasHeroHands) _view = PaifuView.play;
    // 질문 창: 오던 답은 버리고 대화를 비운 뒤 닫는다.
    _askOpen = false;
    _factsCache = null;
    _factsFor = null;
    _ask.clear();
    _startEngineReview();
    _startMortal();
    _loadStartHand();
  }

  @override
  void didUpdateWidget(covariant PaifuScreen oldWidget) {
    super.didUpdateWidget(oldWidget);
    if (!identical(oldWidget.paifu, widget.paifu)) {
      _resetFor(widget.paifu);
      _loadRestoreState();
    }
  }

  Future<void> _restoreHands() async {
    final gid = widget.gameId;
    if (gid == null || _restoring) return;
    _stop();
    setState(() => _restoring = true);
    try {
      final p = await runHandRestore(context, paifu: _p, gameId: gid, setup: widget.restoreSetup);
      if (!mounted) return;
      if (p != null) _replacePaifu(p);
    } finally {
      if (mounted) setState(() => _restoring = false);
      await _loadRestoreState();
    }
  }

  Future<void> _revertRestore() async {
    final gid = widget.gameId;
    if (gid == null) return;
    _stop();
    final p = await RestoreStore.revert(gid, _p.id);
    if (!mounted) return;
    if (p != null) _replacePaifu(p);
    await _loadRestoreState();
  }

  /// 손패 복원 단추(또는 못 쓰는 까닭 한 줄). 기기에 저장된, 손패가 없는 패보에서만.
  Widget _restoreRow(ThemeData theme) {
    final why = restoreBlocker(_p, widget.restoreSetup);
    if (why != null) {
      return Text(why,
          key: const ValueKey('paifu-restore-why'),
          style: theme.textTheme.bodySmall?.copyWith(color: theme.colorScheme.onSurfaceVariant));
    }
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        OutlinedButton.icon(
          key: const ValueKey('paifu-restore'),
          icon: const Icon(Icons.auto_fix_high),
          label: const Text('손패 복원 (Claude API)'),
          onPressed: _restoring ? null : _restoreHands,
        ),
        if (!_hasKey)
          Text('Claude API 키가 없습니다 — 누르면 넣습니다',
              key: const ValueKey('paifu-restore-nokey'), style: theme.textTheme.bodySmall),
      ],
    );
  }

  /// 엔진 참고값 계산(한 판 수 초). 첫 화면을 그린 뒤 조금 있다 시작한다 — 웹은 compute 가 같은 스레드에서 돈다.
  /// 실패하면 조용히 "계산 중" 줄만 지우고, 화면을 떠났으면 결과를 버린다.
  void _startEngineReview() {
    if (!_review.hasNumbers) return;
    _engine = EngineReviewStatus.pending;
    WidgetsBinding.instance.addPostFrameCallback((_) {
      if (!mounted) return;
      _engineTimer = Timer(const Duration(milliseconds: 100), _runEngineReview);
    });
  }

  Future<void> _runEngineReview() async {
    _engineTimer = null;
    final p = _p;
    try {
      final r = await widget.engineReview(p);
      // 그새 패보가 바뀌었으면(손패 복원 · 되돌리기) 옛 판의 결과는 버린다.
      if (!mounted || !identical(p, _p)) return;
      setState(() {
        _review = _indexOf(r);
        _engine = EngineReviewStatus.ready;
      });
    } catch (_) {
      if (mounted && identical(p, _p)) setState(() => _engine = EngineReviewStatus.failed);
    }
    // 계산을 기다리던 질문을 보낸다(ready 면 수비 칸이 든 새 리뷰로).
    if (mounted && identical(p, _p)) _ask.engineSettled();
  }

  /// Mortal 등급을 서버에서 받는다(같은 패보면 서비스가 메모리에 둔 결과). 키가 없거나 손패가 없는 판이면 부르지 않는다.
  /// 받으면 리뷰에 붙이고, 못 쓰면(도라 모름 · 지원 안 함 · 오류) 엔진 등급 그대로에 까닭만 남긴다. 화면을 떠났거나 패보가
  /// 바뀌었으면 결과를 버린다.
  void _startMortal() {
    final run = _mortalReviewer;
    _mortalWhy = null;
    _mortalRetry = false;
    if (run == null || !_p.hasHeroHands) {
      _mortal = MortalLoadStatus.off;
      return;
    }
    _mortal = MortalLoadStatus.loading;
    final p = _p;
    run(p).then((g) {
      if (!mounted || !identical(p, _p)) return;
      setState(() {
        _mortalGame = g;
        _mortal = g.usable ? MortalLoadStatus.ready : MortalLoadStatus.fallback;
        if (!g.usable) _mortalWhy = mortalFallbackText(g);
        _review = _indexOf(_review.review);
      });
    }, onError: (Object e) {
      if (!mounted || !identical(p, _p)) return;
      setState(() {
        // 키가 없거나 서버에 기능이 없으면(운영 배포 전) 조용히 지금 화면 그대로.
        if (e is MortalReviewException &&
            (e.kind == MortalReviewError.notConfigured || e.kind == MortalReviewError.notFound)) {
          _mortal = MortalLoadStatus.off;
          return;
        }
        _mortal = MortalLoadStatus.fallback;
        _mortalWhy = e is MortalReviewException ? e.message : 'Mortal 등급을 받지 못했습니다.';
        _mortalRetry = e is! MortalReviewException || e.retryable;
      });
    });
  }

  void _retryMortal() => setState(_startMortal);

  /// 말풍선의 등급 출처 표시. Mortal 을 안 쓰는 빌드(off)는 null — 지금과 같다.
  String? _mortalSource(TurnReview? t) => switch (_mortal) {
        MortalLoadStatus.off => null,
        MortalLoadStatus.loading => '$mortalSourceLabel…',
        MortalLoadStatus.ready => t?.mortal != null ? mortalSourceLabel : engineSourceLabel,
        MortalLoadStatus.fallback => engineSourceLabel,
      };

  VoidCallback? get _mortalOnSource => _mortal == MortalLoadStatus.fallback && _mortalRetry ? _retryMortal : null;

  /// Mortal 남의 버림 · 쯔모 화료 결정 말풍선의 제목.
  String _mortalMoveTitle(MortalMove m) {
    final e = m.eventIndex >= 0 && m.eventIndex < _p.events.length ? _p.events[m.eventIndex] : null;
    final tile = e?.tile ?? (e != null && e.callTiles.isNotEmpty ? e.callTiles.first : null);
    final name = tile == null ? '패' : _tileName(tile);
    if (m.kind == MortalMoveKind.end) return mortalEndTitle(m, tile: name);
    return mortalCallTitle(m, who: e == null ? '' : _seatLabel(e.seat), tile: name);
  }

  /// 시작 손패(사람이 넣음)와 그것으로 헤아린 매 순 손패. 판 중 손패가 이미 적힌 패보에는 쓰지 않는다.
  List<PaifuTile> _startHand = const [];
  StartHandInference? _infer;
  String get _startKey => 'paifu.startHand.${_p.id}';

  Future<void> _loadStartHand() async {
    if (_p.hasHeroHands) return;
    try {
      final saved = (await SharedPreferences.getInstance()).getString(_startKey);
      if (saved == null || saved.isEmpty || !mounted) return;
      _applyStartHand([for (final c in saved.split(' ')) PaifuTile.parse(c)], save: false);
    } catch (_) {
      // 저장소를 못 읽거나 옛 값이 깨졌으면 없는 것으로.
    }
  }

  void _applyStartHand(List<PaifuTile> tiles, {bool save = true}) {
    setState(() {
      _startHand = tiles;
      _infer = tiles.isEmpty ? null : StartHandInference.infer(_p, tiles);
    });
    if (save) _saveStartHand(tiles);
  }

  Future<void> _saveStartHand(List<PaifuTile> tiles) async {
    try {
      final prefs = await SharedPreferences.getInstance();
      if (tiles.isEmpty) {
        await prefs.remove(_startKey);
      } else {
        await prefs.setString(_startKey, [for (final t in tiles) t.code].join(' '));
      }
    } catch (_) {}
  }

  Future<void> _editStartHand() async {
    _stop();
    final picked = await showStartHandSheet(context, initial: _startHand, who: _seatLabel(_p.hero));
    if (picked == null || !mounted) return;
    _applyStartHand(picked);
  }

  /// 지금 걸음의 손패 요약: 확정·모름·후보, 이 순에 뽑은 패(정해지면), 전체에서 다 정해진 순.
  String _startSummary(PaifuState state) {
    final inf = _infer!;
    final v = inf.viewAt(_p, state.step)!;
    final e = state.event;
    final mine = e != null && e.type == PaifuEventType.discard && e.seat == _p.hero;
    final parts = [
      v.complete ? '손패 13장 확정' : '확정 ${v.known.length}장 · 모름 ${v.unknown}장',
      if (v.candidates.isNotEmpty) '후보 ${v.candidates.map(_tileName).join(' ')}',
      if (mine && v.drew != null) '이 순에 뽑은 패 ${_tileName(v.drew!)}',
    ];
    final all = inf.exact
        ? '${inf.turns}순 중 ${inf.completeTurns}순은 손패가 다 정해짐'
        : '끝 손패가 없는 판이라 시작 패 가운데 아직 안 버린 패만 확정';
    return '${parts.join(' · ')}\n$all';
  }

  Future<void> _loadRules() async {
    try {
      final r = await RulesStore.load();
      if (!mounted) return;
      setState(() {
        _rules = r;
        _score = scoreOf(_p, rules: r);
      });
    } catch (_) {
      // 저장소를 못 읽으면 기본 룰 그대로.
    }
  }

  /// 점수 결과 화면(점수 계산기와 같은 화면, 보기 전용 — 지금 대국에 반영하지 않는다).
  Future<void> _showResult() async {
    final s = _score;
    // 화료형이 아니거나 역이 없는 기록(오독 등)은 결과 화면을 띄우지 않고 까닭만 옆에 적는다.
    if (s == null || !s.result.isValid || _resultOpen || !mounted) return;
    _resultOpen = true;
    await Navigator.of(context).push(MaterialPageRoute(
      builder: (_) => ResultScreen(
        result: s.result,
        hand: s.hand,
        situation: s.situation,
        isTsumo: s.situation.isTsumo,
        seatWind: s.situation.seatWind,
        winnerRiichi: s.situation.riichi || s.situation.doubleRiichi,
        rules: _rules,
        viewOnly: true,
      ),
    ));
    _resultOpen = false;
  }

  /// 한 걸음 앞으로. 이미 끝이면 점수 결과 화면.
  void _next() => _step == _last ? _showResult() : _go(_step + 1);

  @override
  void dispose() {
    _timer?.cancel();
    _engineTimer?.cancel();
    _log.dispose();
    _ask.inputFocus.removeListener(_askFocusChanged);
    _ask.dispose(); // 오던 답은 버린다
    _askClient?.close();
    _mortalService?.close();
    _keysFocus.dispose();
    super.dispose();
  }

  /// [step] 으로 간다. [stage] 가 그 걸음이면 단계 말풍선을 띄운다(복기 화면).
  void _go(int step, {int? stage}) {
    final s = step.clamp(0, _last);
    if (s == _step) {
      if (_stageFor != stage || _barTile != null) {
        setState(() {
          _stageFor = stage;
          _barTile = null;
        });
      }
      return;
    }
    setState(() {
      _step = s;
      _stageFor = stage;
      _barTile = null;
    });
    if (s == _last) {
      // 자동 재생이 끝까지 가면 점수를 계산해 결과 화면을 띄운다. 손으로 넘겨 온 끝 걸음에서는 단추·"다음" 으로.
      final played = _playing;
      _stop();
      if (played) _showResult();
    }
    if (_log.hasClients) {
      final target = ((s - 2) * _rowH).clamp(0.0, _log.position.maxScrollExtent);
      _log.animateTo(target, duration: const Duration(milliseconds: 150), curve: Curves.easeOut);
    }
  }

  void _stop() {
    if (_timer == null) return;
    _timer!.cancel();
    setState(() => _timer = null);
  }

  void _play() {
    _timer?.cancel();
    setState(() {
      if (_step == _last) _step = 0;
      _timer = Timer.periodic(Duration(milliseconds: _intervalMs), (_) => _go(_step + 1));
    });
  }

  void _setSpeed(int ms) {
    setState(() => _intervalMs = ms);
    if (_playing) _play();
  }

  /// 내 차례(hero 가 뽑은 걸음) 단위로 넘긴다.
  void _heroTurn(int dir) {
    final steps = _p.heroTurnSteps;
    if (dir > 0) {
      final next = steps.where((s) => s > _step);
      _go(next.isEmpty ? _last : next.first);
    } else {
      final prev = steps.where((s) => s < _step);
      _go(prev.isEmpty ? 0 : prev.last);
    }
  }

  String _seatLabel(int seat) {
    final name = _p.names[seat];
    return '${_winds[_p.windOf(seat)]}${name.isEmpty ? '' : ' $name'}';
  }

  /// 걸음 한 줄 설명.
  String _describe(PaifuState s) {
    final e = s.event;
    if (e == null) {
      if (!s.finished) return '시작';
      final r = _p.result!;
      final win = r.winTile == null ? '' : ' (${_tileName(r.winTile!)})';
      return switch (r.type) {
        'ron' => '론$win — ${_seatLabel(r.winner!)} ← ${_seatLabel(r.loser!)}',
        'tsumo' => '쯔모$win — ${_seatLabel(r.winner!)}',
        _ => '유국',
      };
    }
    final who = _seatLabel(e.seat);
    switch (e.type) {
      case PaifuEventType.draw:
        return '$who · ${e.tile == null ? '패' : _tileName(e.tile!)} 뽑음';
      case PaifuEventType.discard:
        final how = e.tsumogiri == null ? '' : (e.tsumogiri! ? ' (쯔모기리)' : ' (손에서)');
        return '$who · ${_tileName(e.tile!)} 버림$how${e.riichi ? ' · 리치' : ''}';
      case PaifuEventType.call:
        final kind = switch (e.callKind) { 'chi' => '치', 'pon' => '퐁', 'call' => '울기', _ => '깡' };
        return '$who · $kind ${e.callTiles.map(_tileName).join(' ')}';
    }
  }

  @override
  Widget build(BuildContext context) {
    // Scaffold 가 본문 MediaQuery 에서 글자판 높이를 지우므로 여기(Scaffold 바깥)에서 본다.
    _keyboardUp = MediaQuery.viewInsetsOf(context).bottom > 0;
    final state = _p.states[_step];
    final title = _p.title.isNotEmpty ? _p.title : '패보';
    final view = _view;
    final Widget body;
    if (view == PaifuView.summary) {
      body = PaifuReviewSummary(
        paifu: _p,
        review: _review.review,
        result: _resultShort(),
        onStart: _startReview,
        onPlay: _startPlay,
        // 판 전체 질문(복기 화면의 내 버림 아닌 걸음과 같은 글). 키 없는 빌드면 줄을 그리지 않는다.
        questions: suggestedQuestions(_p, _review.review, null),
        onAsk: kReviewAskEnabled && _askConfigured ? _askFromSummary : null,
        onLesson: (step) {
          setState(() => _view = PaifuView.review);
          _go(step);
        },
        mortal: _mortal,
        mortalWhy: _mortalWhy,
        onMortalRetry: _mortal == MortalLoadStatus.fallback && _mortalRetry ? _retryMortal : null,
        seatLabel: _seatLabel,
      );
    } else {
      // 방향키 · space. 질문 창 입력 줄에 글을 쓰는 중이면 행동을 끄고(_ReviewKeyAction.isEnabled) 키를 흘려보내
      // 글 입력 · 커서 이동(앱 위쪽의 기본 글 편집 단축키)이 받게 한다 — CallbackShortcuts 는 늘 키를 삼킨다.
      body = Shortcuts(
        shortcuts: const {
          SingleActivator(LogicalKeyboardKey.arrowRight): _ReviewKeyIntent(_ReviewKey.next),
          SingleActivator(LogicalKeyboardKey.arrowLeft): _ReviewKeyIntent(_ReviewKey.prev),
          SingleActivator(LogicalKeyboardKey.arrowDown): _ReviewKeyIntent(_ReviewKey.heroNext),
          SingleActivator(LogicalKeyboardKey.arrowUp): _ReviewKeyIntent(_ReviewKey.heroPrev),
          SingleActivator(LogicalKeyboardKey.space): _ReviewKeyIntent(_ReviewKey.playPause),
        },
        child: Actions(
          actions: {_ReviewKeyIntent: _keyAction},
          child: Focus(
            focusNode: _keysFocus,
            autofocus: true,
            child: SafeArea(
              child: LayoutBuilder(
                builder: (context, box) => view == PaifuView.review ? _reviewBody(context, state, box) : _playBody(context, state, box),
              ),
            ),
          ),
        ),
      );
    }
    return kioskWrap(
      context,
      Scaffold(
        appBar: AppBar(
          title: Text(view == PaifuView.play ? title : '복기'),
          actions: [
            if (view != PaifuView.summary && _p.hasHeroHands)
              TextButton(key: const ValueKey('paifu-open-summary'), onPressed: _openSummary, child: const Text('요약')),
            if (view == PaifuView.play && _p.hasHeroHands)
              TextButton(
                key: const ValueKey('paifu-open-review'),
                onPressed: () {
                  _stop();
                  setState(() => _view = PaifuView.review);
                },
                child: const Text('복기'),
              ),
            if (view == PaifuView.review)
              IconButton(
                key: const ValueKey('paifu-review-settings'),
                tooltip: '설정',
                icon: const Icon(Icons.settings_outlined),
                onPressed: _openSettings,
              ),
          ],
        ),
        body: body,
      ),
    );
  }

  /// 재생 화면(지금까지의 배치): 가로면 탁자 왼쪽 · 패널 오른쪽, 세로면 탁자 위 · 패널 아래.
  Widget _playBody(BuildContext context, PaifuState state, BoxConstraints box) {
    final table = PaifuTableView(paifu: _p, state: state, heroView: _infer?.viewAt(_p, state.step), tilted: _tilt);
    final wide = box.maxWidth > box.maxHeight * 1.2;
    if (wide) {
      final panelW = (box.maxWidth * 0.34).clamp(300.0, 460.0);
      return Row(
        children: [
          Expanded(child: Padding(padding: const EdgeInsets.all(8), child: Center(child: table))),
          SizedBox(width: panelW, child: _panel(context, state)),
        ],
      );
    }
    return Column(
      children: [
        Padding(
          padding: const EdgeInsets.all(6),
          child: SizedBox(height: box.maxHeight * 0.56, child: Center(child: table)),
        ),
        Expanded(child: _panel(context, state)),
      ],
    );
  }

  // ── 복기 화면 ──

  /// 머리 줄 · 끝 띠에 쓰는 결과 한 낱말.
  String _resultShort() => switch (_p.result?.type) {
        'ron' => '론',
        'tsumo' => '쯔모',
        'draw' => '유국',
        null => '',
        _ => '유국',
      };

  int? get _points {
    final s = _score;
    return s != null && s.result.isValid ? s.result.payment.total : null;
  }

  void _openSummary() {
    _stop();
    setState(() => _view = PaifuView.summary);
  }

  /// 요약의 "복기 시작": 첫 걸음 + 배패 말풍선(있으면).
  void _startReview() {
    setState(() => _view = PaifuView.review);
    final s0 = _stageAt(0);
    _go(0, stage: s0 == null ? null : 0);
  }

  /// 요약의 질문 칩: "복기 시작" 과 같은 첫 걸음으로 가서 질문 창을 열고 그 글을 그대로 보낸다(판 전체 질문이라 차례를
  /// 붙이지 않음). 엔진 계산 중이면 컨트롤러가 기다렸다 보낸다. 글자판은 띄우지 않는다. 앞 답을 기다리는 중이면(busy)
  /// 보내지 않고 창만 연다.
  void _askFromSummary(String q) {
    _startReview();
    _setAskOpen(true);
    _ask.send(q);
  }

  /// 요약의 "처음부터 보기": 말풍선 없는 재생 화면의 첫 걸음.
  void _startPlay() {
    setState(() => _view = PaifuView.play);
    _go(0);
  }

  ReviewStage? _stageAt(int step) {
    for (final s in _stages) {
      if (s.step == step) return s;
    }
    return null;
  }

  /// 이 걸음에 단계 말풍선이 보이는가: 단계 걸음이고, 일부러 띄웠거나 그 걸음에 내 버림 평가가 없을 때.
  bool _stageVisible(int step) => _stageAt(step) != null && (_stageFor == step || _review.byStep[step] == null);

  /// 큰 "다음"(3-2): 다음 내 버림 걸음으로. 그 사이 단계 걸음이 있으면 거기서 먼저 멈추고, 단계 말풍선 위에서 한 번 더
  /// 누르면 그 걸음의 수 말풍선. 마지막 내 버림 뒤에는 끝 걸음, 끝에서는 점수 결과 화면.
  void _reviewNext() {
    _stop();
    final here = _stageAt(_step);
    if (here != null && _stageFor == _step && _review.byStep[_step] != null) {
      setState(() => _stageFor = null);
      return;
    }
    int? target;
    for (final s in _review.turnSteps) {
      if (s > _step) {
        target = s;
        break;
      }
    }
    final limit = target ?? _last;
    for (final g in _stages) {
      if (g.step > _step && g.step <= limit) {
        _go(g.step, stage: g.step);
        return;
      }
    }
    if (target != null) {
      _go(target);
    } else if (_step < _last) {
      _go(_last);
    } else {
      _showResult();
    }
  }

  void _goStage(ReviewStage s) {
    _stop();
    _go(s.step, stage: s.step);
  }

  void _nextFlag() {
    final n = _review.nextFlagged(_step);
    if (n != null) _go(n);
  }

  /// 수 띠 칸들(걸음마다 하나).
  List<StripEntry> get _strip {
    final cached = _stripCache;
    if (cached != null && identical(_stripFor, _review)) return cached;
    _stripFor = _review;
    return _stripCache = [for (final s in _p.states) _stripEntry(s)];
  }

  StripEntry _stripEntry(PaifuState s) {
    final e = s.event;
    if (e == null) return StripEntry(s.finished ? _resultShort() : '배패');
    final w = _winds[_p.windOf(e.seat)];
    switch (e.type) {
      case PaifuEventType.draw:
        return StripEntry(e.tile == null ? '뽑기' : '뽑기 ${_tileName(e.tile!)}',
            grade: _review.mortalByStep[s.step]?.shownGrade);
      case PaifuEventType.discard:
        if (e.seat == _p.hero) {
          final t = _review.byStep[s.step];
          return StripEntry(
            '${t?.turn ?? ''}·${_tileName(e.tile!)}${t == null ? '' : mortalStripNote(t)}',
            mine: true,
            grade: t?.shownGrade,
          );
        }
        // Mortal: 이 버림에 대한 내 응답(넘김 · 울기)이 최선과 달랐으면 그 등급.
        return StripEntry('$w ${_tileName(e.tile!)}${e.riichi ? ' 리치' : ''}',
            grade: _review.mortalByStep[s.step]?.shownGrade);
      case PaifuEventType.call:
        final kind = switch (e.callKind) { 'chi' => '치', 'pon' => '퐁', 'call' => '울기', _ => '깡' };
        return StripEntry('$w $kind', grade: _review.mortalByStep[s.step]?.shownGrade);
    }
  }

  /// 지금 걸음의 말풍선: 단계 → 내 버림 → 그 밖(한 줄 회색).
  Widget _bubble(PaifuState state) {
    final st = _stageAt(_step);
    if (st != null && _stageVisible(_step)) {
      return ReviewBubble.stage(
        st,
        step: _step,
        // Mortal 등급을 쓰는 판은 남의 리치 단계에서 "수비 판단은 평가하지 않습니다" 를 뺀다(Mortal 은 수비 차례도 매김).
        sentence: (_review.review.mortalUsable ? mortalStageSentence : stageSentence)(
          st,
          seatLabel: _seatLabel,
          result: endResultText(_p.result, points: _points),
          efficiencyPct: _review.review.efficiencyPct,
        ),
      );
    }
    final t = _review.byStep[_step];
    if (t != null) return ReviewBubble.turn(t, step: _step, source: _mortalSource(t), onSource: _mortalOnSource);
    final mv = _review.mortalByStep[_step];
    if (mv != null) {
      return ReviewBubble.mortalMove(mv, step: _step, title: _mortalMoveTitle(mv), source: mortalSourceLabel);
    }
    return ReviewBubble.plain(_describe(state), step: _step);
  }

  /// 이 걸음에서 최선 보기를 켤 수 있는가(손패를 아는 내 버림 걸음).
  /// Mortal 결정이 붙은 차례는 끈다 — 막대 · ★ · 설명 줄이 엔진 유효패 · 엔진 최선이라(설계서 mortal_review_design_1201.md 12절).
  bool _bestAvailable(TurnReview? t) => t != null && t.mortal == null && t.options.isNotEmpty && t.before != null;

  /// 가로 화면의 Mortal 차례인가(후보 패널 기본 펼침 대상).
  bool _mortalPanelTurn(TurnReview? t) => _wide && t?.mortal != null;

  /// 후보 펼침을 보이는가: 가로 화면 Mortal 차례는 기본으로 펼침(질문 창을 열었거나 사용자가 닫았으면 아님), 그 밖은 [_showCandidates].
  bool _candidatesOn(TurnReview? t) => _mortalPanelTurn(t) ? !_mortalPanelOff && !_askOpen : _showCandidates;

  /// 참고값(mahjong-helper 엔진 값) 펼침을 보이는가: 켰고, 지금 걸음이 Mortal 차례가 아님(12절 — Mortal 차례는 숨김).
  bool _engineShown(TurnReview? t) => _showEngine && t?.mortal == null;

  void _snack(String text) => ScaffoldMessenger.of(context)
    ..hideCurrentSnackBar()
    ..showSnackBar(SnackBar(content: Text(text)));

  void _toggleBest(TurnReview? t) {
    if (!_bestAvailable(t)) {
      _snack(t?.mortal != null ? 'Mortal 등급 차례에는 최선 보기가 없습니다' : '이 걸음은 손패 기록이 없습니다');
      return;
    }
    setState(() {
      _bestView = !_bestView;
      _barTile = null;
    });
  }

  Widget _foldContent(TurnReview? t) => Column(
        key: const ValueKey('paifu-folds'),
        crossAxisAlignment: CrossAxisAlignment.stretch,
        mainAxisSize: MainAxisSize.min,
        children: [
          // Mortal 차례는 엔진 후보(샹텐 · 유효패 · 엔진 최선) 대신 Mortal 후보 순위만(설계서 mortal_review_design_1201.md 12절).
          // 가로 화면 Mortal 차례는 일번가 배치 패널(14절 1), 세로는 13절 패널.
          if (_candidatesOn(t))
            t?.mortal != null ? (_wide ? MortalTurnPanel(t!, polished: _tilt) : MortalCandidates(t)) : ReviewCandidates(t),
          if (_candidatesOn(t) && _engineShown(t)) const Divider(height: 16),
          if (_engineShown(t)) EngineReviewFold(turn: t, engine: _engine, seatLabel: _seatLabel),
        ],
      );

  /// 질문 창. 추천 질문 · 차례 칩은 지금 걸음에 맞춘다([t] = 지금 걸음의 내 버림 평가).
  Widget _askPanel(TurnReview? t, {bool fill = false, bool compact = false}) => ReviewAskPanel(
        controller: _ask,
        configured: _askConfigured,
        suggestions: suggestedQuestions(_p, _review.review, t),
        turn: t?.turn,
        canGoto: (n) => _askStepOf(n) != null,
        onGoto: _askGoto,
        onClose: () => _setAskOpen(false),
        onSent: _askSent,
        fill: fill,
        compact: compact,
      );

  Widget _barInfo(ThemeData theme, String text) => Container(
        key: const ValueKey('paifu-bar-info'),
        padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 6),
        decoration: BoxDecoration(
          color: theme.colorScheme.inverseSurface.withAlpha(235),
          borderRadius: BorderRadius.circular(8),
        ),
        child: Text(text,
            maxLines: 2,
            overflow: TextOverflow.ellipsis,
            style: theme.textTheme.bodySmall?.copyWith(color: theme.colorScheme.onInverseSurface)),
      );

  /// 단추 줄: 최선 보기 · 후보 · 참고값(펼침 토글) + 큰 "다음".
  Widget _reviewButtons(ThemeData theme, TurnReview? t) => SizedBox(
        height: 48,
        // 토글 넷이 기본 여백이면 시험 글꼴로 329px — 줄 폭이 440 보다 좁으면(폰 세로 · 가로 오른쪽 패널) 칩의 가로 여백만
        // 줄여 233px 로, "다음" 이 360 폭에서도 100px 넘게 남게 한다. 세로 여백은 기본값 그대로라 칩 높이는 넓은 폭과 같다.
        child: LayoutBuilder(builder: (context, box) => _reviewButtonRow(theme, t, tight: box.maxWidth < 440)),
      );

  Widget _reviewButtonRow(ThemeData theme, TurnReview? t, {required bool tight}) {
    return SizedBox(
      height: 48,
      child: Row(
        children: [
          ..._reviewToggles(theme, t, tight: tight),
          if (_playing)
            IconButton(tooltip: '멈춤', icon: const Icon(Icons.pause), onPressed: _stop),
          Expanded(
            child: FilledButton(
              key: const ValueKey('paifu-review-go'),
              style: FilledButton.styleFrom(minimumSize: const Size(0, 44)),
              onPressed: _reviewNext,
              child: const Text('다음', style: TextStyle(fontSize: 17, fontWeight: FontWeight.w700)),
            ),
          ),
        ],
      ),
    );
  }

  /// 펼침 토글(최선 보기 · 후보 · 참고값 · 질문). 세로 단추 줄과 가로 조작 줄(21절)이 같이 쓴다.
  List<Widget> _reviewToggles(ThemeData theme, TurnReview? t, {required bool tight}) {
    final scheme = theme.colorScheme;
    // 좁을 때 가로 여백만 0 으로. 세로는 칩 기본(테마 값, 없으면 M3 기본 8)을 그대로 둔다 — EdgeInsets.zero 를 주면
    // 세로 여백까지 없어져 칩 높이가 34 → 30 으로 납작해졌다(11-23).
    EdgeInsets? tightPad;
    if (tight) {
      final base = (theme.chipTheme.padding ?? const EdgeInsets.all(8)).resolve(Directionality.of(context));
      tightPad = EdgeInsets.only(top: base.top, bottom: base.bottom);
    }
    Widget toggle(String label, Key key, bool on, VoidCallback onTap, {bool dim = false}) => Padding(
          padding: const EdgeInsets.only(right: 6),
          child: FilterChip(
            key: key,
            label: Text(label, style: dim ? TextStyle(color: scheme.onSurface.withAlpha(97)) : null),
            selected: on && !dim,
            showCheckmark: false,
            visualDensity: VisualDensity.compact,
            materialTapTargetSize: MaterialTapTargetSize.shrinkWrap,
            padding: tightPad,
            labelPadding: tight ? const EdgeInsets.symmetric(horizontal: 4) : null,
            onSelected: (_) => onTap(),
          ),
        );
    return [
          toggle('최선 보기', const ValueKey('paifu-best-view'), _bestView, () => _toggleBest(t), dim: !_bestAvailable(t)),
          // 후보 · 참고값을 켜면 질문 창은 닫는다(같은 자리).
          toggle('후보', const ValueKey('paifu-fold-candidates-btn'), _candidatesOn(t), () {
            if (_mortalPanelTurn(t)) {
              final open = !_candidatesOn(t);
              if (open) _setAskOpen(false);
              setState(() => _mortalPanelOff = !open);
              return;
            }
            if (!_showCandidates) _setAskOpen(false);
            setState(() => _showCandidates = !_showCandidates);
          }),
          toggle('참고값', const ValueKey('paifu-fold-engine-btn'), _showEngine, () {
            if (t?.mortal != null) {
              _snack('Mortal 등급 차례에는 참고값이 없습니다');
              return;
            }
            if (!_showEngine) _setAskOpen(false);
            setState(() => _showEngine = !_showEngine);
          }, dim: t?.mortal != null),
          if (kReviewAskEnabled) toggle('질문', const ValueKey('paifu-ask-btn'), _askOpen, () => _setAskOpen(!_askOpen)),
    ];
  }

  // ── 21절: 일번가 꼴 아래 조작 줄 · 판 정보 칸 ──

  /// 같은 반장 패보 목록에서 지금 국의 자리(없으면 -1).
  int get _siblingIndex {
    final list = widget.siblings;
    if (list == null) return -1;
    return list.indexWhere((q) => q.id == _p.id);
  }

  /// 앞뒤 국으로([dir] −1 · +1). 같은 반장 목록을 모르거나 끝이면 아무것도 안 함.
  void _switchRound(int dir) {
    final list = widget.siblings;
    final i = _siblingIndex;
    if (list == null || i < 0) return;
    final j = i + dir;
    if (j < 0 || j >= list.length) return;
    _stop();
    setState(() {
      _resetFor(list[j]);
      _step = 0;
    });
    _loadRestoreState();
    final s0 = _stageAt(0);
    _go(0, stage: s0 == null ? null : 0);
  }

  /// 지금 걸음의 순(hero 버림 차례 번호): 지금 걸음까지의 마지막 내 차례. 없으면 null.
  int? get _turnNow {
    int? turn;
    for (final s in _review.turnSteps) {
      if (s > _step) break;
      turn = _review.byStep[s]?.turn ?? turn;
    }
    return turn;
  }

  /// 가로 복기 화면 탁자 아래 조작 줄(21절 1, 17절 `_controlBar` 를 대신): [국 ◀ 이름 ▶] · [이전 순 · N순 · 다음] ·
  /// [이전 걸음 · 다음 걸음] · [▶ 자동 재생 / ‖ 멈춤], 오른쪽 끝에 우리 단추(최선 보기 · 후보 · 참고값)를 작게. 수 띠는 넓으면
  /// 같은 줄 가운데, 좁으면 그 위 얇은 한 줄(등급 아이콘으로 실수 위치를 보는 기능 · 시험 키를 지키려고 남김).
  Widget _controlBar(ThemeData theme, TurnReview? t, Widget strip, {required bool typing}) {
    final scheme = theme.colorScheme;
    final list = widget.siblings;
    final i = _siblingIndex;
    final canPrevRound = list != null && i > 0;
    final canNextRound = list != null && i >= 0 && i < list.length - 1;
    final turn = _turnNow;
    Widget icon(IconData d, String tip, Key key, VoidCallback? onTap) => IconButton(
          key: key,
          tooltip: tip,
          visualDensity: VisualDensity.compact,
          padding: EdgeInsets.zero,
          constraints: const BoxConstraints(minWidth: 34, minHeight: 34),
          icon: Icon(d, size: 22),
          onPressed: onTap,
        );
    Widget group(List<Widget> children) => Container(
          padding: const EdgeInsets.symmetric(horizontal: 2),
          decoration: BoxDecoration(
            color: scheme.surfaceContainerHigh,
            borderRadius: BorderRadius.circular(10),
            border: Border.all(color: scheme.outlineVariant),
          ),
          child: Row(mainAxisSize: MainAxisSize.min, children: children),
        );
    final label = theme.textTheme.labelLarge?.copyWith(fontWeight: FontWeight.w700);
    final round = group([
      icon(Icons.chevron_left, '이전 국', const ValueKey('paifu-round-prev'), canPrevRound ? () => _switchRound(-1) : null),
      ConstrainedBox(
        constraints: const BoxConstraints(maxWidth: 90),
        child: Text(_p.round, key: const ValueKey('paifu-round-name'), maxLines: 1, overflow: TextOverflow.ellipsis, style: label),
      ),
      icon(Icons.chevron_right, '다음 국', const ValueKey('paifu-round-next'), canNextRound ? () => _switchRound(1) : null),
    ]);
    final turns = group([
      icon(Icons.keyboard_double_arrow_left, '이전 순', const ValueKey('paifu-turn-prev'), () {
        _stop();
        _heroTurn(-1);
      }),
      Padding(
        padding: const EdgeInsets.symmetric(horizontal: 4),
        child: Text(turn == null ? '배패' : '$turn순', key: const ValueKey('paifu-turn-now'), style: label),
      ),
      // 다음 순 = 지금의 큰 "다음"(다음 내 차례, 그 사이 단계 걸음에서 먼저 멈춤 — 키 · 동작 그대로).
      Padding(
        padding: const EdgeInsets.only(left: 2, right: 2),
        child: FilledButton.tonal(
          key: const ValueKey('paifu-review-go'),
          style: FilledButton.styleFrom(
            minimumSize: const Size(0, 34),
            padding: const EdgeInsets.symmetric(horizontal: 10),
            tapTargetSize: MaterialTapTargetSize.shrinkWrap,
            visualDensity: VisualDensity.compact,
          ),
          onPressed: _reviewNext,
          child: const Text('다음', style: TextStyle(fontWeight: FontWeight.w700)),
        ),
      ),
    ]);
    final steps = group([
      icon(Icons.chevron_left, '이전 걸음', const ValueKey('paifu-step-prev'), () {
        _stop();
        _go(_step - 1);
      }),
      icon(Icons.chevron_right, '다음 걸음', const ValueKey('paifu-step-next'), () {
        _stop();
        _next();
      }),
    ]);
    // 자동 재생: 재생 화면과 같은 타이머 · 속도(_play · _stop).
    final play = icon(_playing ? Icons.pause_circle : Icons.play_circle, _playing ? '멈춤' : '자동 재생',
        const ValueKey('paifu-review-play'), () => _playing ? _stop() : _play());
    final toggles = Flexible(
      flex: 2,
      child: FittedBox(
        fit: BoxFit.scaleDown,
        alignment: Alignment.centerRight,
        child: Row(mainAxisSize: MainAxisSize.min, children: _reviewToggles(theme, t, tight: true)),
      ),
    );
    const gap = SizedBox(width: 6);
    return LayoutBuilder(
      key: const ValueKey('paifu-control-bar'),
      builder: (context, box) {
        final inline = !typing && box.maxWidth >= 1000;
        final bar = SizedBox(
          height: 44,
          child: Row(
            mainAxisAlignment: MainAxisAlignment.spaceBetween,
            children: [
              // 좁으면 국 · 순 · 걸음 묶음이 먼저 자리를 갖고(3 : 2), 그래도 모자라면 글자째 줄어든다.
              Flexible(
                flex: 3,
                child: FittedBox(
                  fit: BoxFit.scaleDown,
                  alignment: Alignment.centerLeft,
                  child: Row(mainAxisSize: MainAxisSize.min, children: [round, gap, turns, gap, steps, gap, play]),
                ),
              ),
              if (inline) ...[gap, Expanded(flex: 4, child: strip)],
              gap,
              toggles,
            ],
          ),
        );
        if (inline || typing) return bar;
        return Column(mainAxisSize: MainAxisSize.min, children: [strip, bar]);
      },
    );
  }

  /// 왼쪽 위 판 정보 칸(21절 2): 판 종류 · 도라 표시패(+ 국 끝의 뒷도라, 그 전엔 빈 칸) · 리치봉 · 본장.
  Widget _tableInfoBox(ThemeData theme, PaifuState state) {
    final scheme = theme.colorScheme;
    final small = theme.textTheme.labelMedium?.copyWith(color: scheme.onSurface, fontWeight: FontWeight.w700);
    final sticks = (_p.kyotaku ?? 0) + state.riichi.where((r) => r).length;
    const tw = 18.0;
    Widget slot() => Container(
          width: tw,
          height: tw * 1.4,
          margin: const EdgeInsets.only(right: 2),
          decoration: BoxDecoration(
            borderRadius: BorderRadius.circular(3),
            border: Border.all(color: scheme.outline),
          ),
        );
    Widget bar(Color c, {bool dots = false}) => Container(
          width: 26,
          height: 7,
          decoration: BoxDecoration(color: const Color(0xFFF4F1EA), borderRadius: BorderRadius.circular(4)),
          alignment: Alignment.center,
          child: dots
              ? Row(mainAxisSize: MainAxisSize.min, children: [
                  for (var i = 0; i < 4; i++)
                    Container(
                      width: 3,
                      height: 3,
                      margin: const EdgeInsets.symmetric(horizontal: 1),
                      decoration: BoxDecoration(color: c, shape: BoxShape.circle),
                    ),
                ])
              : Container(width: 5, height: 5, decoration: BoxDecoration(color: c, shape: BoxShape.circle)),
        );
    final ura = state.finished ? _p.uraIndicators : const <PaifuTile>[];
    return IgnorePointer(
      child: Container(
        key: const ValueKey('paifu-info-box'),
        padding: const EdgeInsets.fromLTRB(8, 6, 8, 6),
        decoration: BoxDecoration(
          color: scheme.surfaceContainerHighest.withAlpha(225),
          borderRadius: BorderRadius.circular(10),
          border: Border.all(color: scheme.outlineVariant),
          boxShadow: const [BoxShadow(color: Color(0x4D000000), blurRadius: 6, offset: Offset(0, 2))],
        ),
        child: MediaQuery(
          data: MediaQuery.of(context).copyWith(textScaler: TextScaler.noScaling),
          child: Column(
            mainAxisSize: MainAxisSize.min,
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              // 기록에 판 종류(반장 · 동풍)가 없어 인원만.
              Text('4인', key: const ValueKey('paifu-info-kind'), style: small),
              const SizedBox(height: 4),
              Row(
                key: const ValueKey('paifu-info-dora'),
                mainAxisSize: MainAxisSize.min,
                children: [
                  for (final d in _p.doraIndicators)
                    Padding(padding: const EdgeInsets.only(right: 2), child: TileView(d.tile, red: d.red, width: tw)),
                  // 뒷도라 자리: 국 끝(기록에 있을 때)만 채우고 그 전엔 빈 칸.
                  const SizedBox(width: 4),
                  if (ura.isNotEmpty)
                    for (final d in ura)
                      Padding(padding: const EdgeInsets.only(right: 2), child: TileView(d.tile, red: d.red, width: tw))
                  else
                    for (var k = 0; k < (_p.doraIndicators.isEmpty ? 1 : _p.doraIndicators.length); k++) slot(),
                ],
              ),
              const SizedBox(height: 4),
              Row(
                mainAxisSize: MainAxisSize.min,
                children: [
                  bar(kioskRed),
                  const SizedBox(width: 3),
                  Text('×$sticks', key: const ValueKey('paifu-info-sticks'), style: small),
                  const SizedBox(width: 10),
                  bar(const Color(0xFF263238), dots: true),
                  const SizedBox(width: 3),
                  Text('×${_p.honba}', key: const ValueKey('paifu-info-honba'), style: small),
                ],
              ),
            ],
          ),
        ),
      ),
    );
  }

  /// 복기 화면(3-2 세로 · 3-7 가로): 말풍선 → 탁자 → 수 띠 → 단추 줄. 가로는 탁자 왼쪽, 오른쪽 패널에 같은 순서.
  Widget _reviewBody(BuildContext context, PaifuState state, BoxConstraints box) {
    final theme = Theme.of(context);
    final t = _review.byStep[_step];
    final wide = box.maxWidth > box.maxHeight * 1.2;
    _wide = wide;
    final bestOn = _bestView && _bestAvailable(t);
    // 가로 화면 Mortal 차례(14절 2): 최선 보기와 같은 버리기 전 줄([beforeHandOf])에 "나" · "AI" 꼬리표. 세로 · 엔진 차례 ·
    // 다른 걸음은 지금 그대로(버린 뒤 손패).
    final mortalHand = !bestOn && _mortalPanelTurn(t) ? beforeHandOf(_p, t!) : null;
    final before = bestOn ? beforeHandOf(_p, t!) : mortalHand;
    final scheme = theme.colorScheme;
    final table = PaifuTableView(
      paifu: _p,
      state: state,
      heroView: _infer?.viewAt(_p, state.step),
      lastGrade: t?.shownGrade,
      before: before,
      bars: bestOn && before != null ? handBars(t!) : null,
      selectedBar: _barTile,
      onBarTap: (tile) => setState(() => _barTile = _barTile == tile ? null : tile),
      marks: mortalHand == null ? null : heroHandMarksOf(mortalHand, t!),
      markColors: (scheme.error, scheme.onError, scheme.primary, scheme.onPrimary),
      tilted: _tilt,
    );
    final info = bestOn && before != null && _barTile != null ? barInfoLine(t!, _barTile!) : null;
    // 가로 화면 Mortal 차례에서 패널이 펼쳐져 있으면 말풍선을 그리지 않는다(같은 정보가 패널에 — 14절 1). 단계 말풍선은 그대로.
    final hideBubble = wide && t?.mortal != null && _candidatesOn(t) && !(_stageAt(_step) != null && _stageVisible(_step));
    final folded = !_candidatesOn(t) && !_engineShown(t);
    final strip = ReviewMoveStrip(
      entries: _strip,
      step: _step,
      onGo: (s) {
        _stop();
        _go(s);
      },
      stages: _stages,
      onStage: _goStage,
      onNextFlag: _review.nextFlagged(_step) == null ? null : _nextFlag,
    );
    final buttons = _reviewButtons(theme, t);
    if (wide) {
      // 17절: 오른쪽은 좁고 긴 기둥(화면 너비의 16%, 200 ~ 300), 수 띠 · 단추는 탁자 아래 조작 줄. 넓어진 왼쪽만큼 탁자가 커진다.
      final colW = reviewColumnWidth(box.maxWidth);
      // 질문 창 + 글자판: 기둥이 짧아지므로 말풍선 · 막대 설명 · 수 띠를 숨기고 추천 질문 줄도 접는다(단추 줄은 남김).
      final typing = _askOpen && _keyboardUp;
      // Mortal 차례 패널만 펼친 때: 좁은 기둥용 세로 쌓기(내 선택 → AI 선택, 등급 칸 없음).
      final mortalOnly = !_askOpen && !folded && t?.mortal != null && _candidatesOn(t) && !_engineShown(t);
      final Widget main;
      if (_askOpen) {
        main = Padding(padding: const EdgeInsets.only(top: 8), child: _askPanel(t, fill: true, compact: typing));
      } else if (folded) {
        main = const SizedBox.shrink();
      } else if (mortalOnly) {
        main = SingleChildScrollView(
          key: const ValueKey('paifu-fold-scroll'),
          padding: const EdgeInsets.only(top: 8),
          child: MortalTurnPanel(t!, polished: _tilt, stacked: true),
        );
      } else {
        main = SingleChildScrollView(
          key: const ValueKey('paifu-fold-scroll'),
          padding: const EdgeInsets.only(top: 8),
          child: _foldContent(t),
        );
      }
      return Row(
        children: [
          Expanded(
            child: Column(
              children: [
                Expanded(
                  child: Stack(
                    children: [
                      Positioned.fill(
                        child: Padding(padding: const EdgeInsets.fromLTRB(8, 8, 8, 4), child: Center(child: table)),
                      ),
                      // 21절 2: 탁자 왼쪽 위에 겹친 판 정보 칸.
                      Positioned(left: 14, top: 12, child: _tableInfoBox(theme, state)),
                    ],
                  ),
                ),
                Padding(
                  padding: const EdgeInsets.fromLTRB(8, 0, 8, 6),
                  child: _controlBar(theme, t, strip, typing: typing),
                ),
              ],
            ),
          ),
          SizedBox(
            key: const ValueKey('paifu-side-column'),
            width: colW,
            child: ReviewNarrowScope(
              narrow: true,
              child: Padding(
              padding: const EdgeInsets.fromLTRB(4, 8, 10, 8),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.stretch,
                children: [
                  if (!typing && !hideBubble) _bubble(state),
                  if (!typing && info != null)
                    Padding(padding: const EdgeInsets.only(top: 6), child: _barInfo(theme, info)),
                  // 키: 위아래 칸이 빠졌다 돌아와도 이 칸(질문 창 입력 줄)을 새로 만들지 않아 포커스 · 글자판이 유지된다.
                  Expanded(key: const ValueKey('paifu-wide-main'), child: main),
                ],
              ),
            ),
            ),
          ),
        ],
      );
    }
    return Column(
      children: [
        Padding(padding: const EdgeInsets.fromLTRB(8, 6, 8, 0), child: _bubble(state)),
        Expanded(
          child: LayoutBuilder(
            builder: (context, area) => Stack(
              children: [
                Positioned.fill(child: Padding(padding: const EdgeInsets.all(6), child: Center(child: table))),
                if (info != null) Positioned(top: 4, left: 8, right: 8, child: _barInfo(theme, info)),
                // 펼친 후보 · 참고값은 탁자를 밀어내지 않고 위를 덮는 아래 시트로.
                if (!folded)
                  Positioned(
                    left: 0,
                    right: 0,
                    bottom: 0,
                    child: ConstrainedBox(
                      constraints: BoxConstraints(maxHeight: area.maxHeight * 0.6),
                      child: Material(
                        elevation: 6,
                        color: theme.colorScheme.surfaceContainer,
                        borderRadius: const BorderRadius.vertical(top: Radius.circular(12)),
                        child: SingleChildScrollView(
                          key: const ValueKey('paifu-fold-scroll'),
                          padding: const EdgeInsets.fromLTRB(12, 10, 12, 10),
                          child: _foldContent(t),
                        ),
                      ),
                    ),
                  ),
                // 질문 창: 같은 자리의 아래 시트. 대화 목록이 따로 스크롤하고 입력 줄은 아래에 붙도록 fold-scroll 밖에 둔다.
                // 글자판이 올라오면(본문이 줄어든 만큼) 탁자 영역 전체까지 쓴다.
                if (_askOpen)
                  Positioned(
                    left: 0,
                    right: 0,
                    bottom: 0,
                    child: ConstrainedBox(
                      constraints: BoxConstraints(maxHeight: area.maxHeight * (_keyboardUp ? 1.0 : 0.7)),
                      child: Material(
                        key: const ValueKey('paifu-ask-sheet'),
                        elevation: 6,
                        color: theme.colorScheme.surfaceContainer,
                        borderRadius: const BorderRadius.vertical(top: Radius.circular(12)),
                        child: Padding(
                          padding: const EdgeInsets.fromLTRB(12, 2, 8, 8),
                          child: _askPanel(t, compact: _keyboardUp),
                        ),
                      ),
                    ),
                  ),
              ],
            ),
          ),
        ),
        Padding(padding: const EdgeInsets.symmetric(horizontal: 4), child: strip),
        Padding(padding: const EdgeInsets.fromLTRB(8, 0, 8, 6), child: buttons),
      ],
    );
  }

  /// 복기 화면 ⚙: 처음 · 이전/다음 내 차례 · 끝, 사건 목록, 재생 화면(자동 재생)으로, 손패 복원 되돌리기.
  Future<void> _openSettings() async {
    _stop();
    final canRevert = widget.gameId != null && _p.handSource == 'claude_api' && _hasOriginal;
    await showModalBottomSheet<void>(
      context: context,
      builder: (ctx) {
        void run(VoidCallback f) {
          Navigator.of(ctx).pop();
          f();
        }

        // 낮은 가로 화면(800×360 등)에서는 시트 높이 상한을 넘으므로 스크롤.
        return SafeArea(
          child: SingleChildScrollView(
            child: Column(
              key: const ValueKey('paifu-settings-sheet'),
              mainAxisSize: MainAxisSize.min,
              children: [
                Padding(
                  padding: const EdgeInsets.only(top: 12),
                  child: Text('$_step / $_last', style: Theme.of(ctx).textTheme.bodySmall),
                ),
                Row(
                  mainAxisAlignment: MainAxisAlignment.spaceEvenly,
                  children: [
                    IconButton(tooltip: '처음', icon: const Icon(Icons.first_page), onPressed: () => run(() => _go(0))),
                    IconButton(
                        tooltip: '이전 내 차례', icon: const Icon(Icons.fast_rewind), onPressed: () => run(() => _heroTurn(-1))),
                    IconButton(
                        tooltip: '다음 내 차례', icon: const Icon(Icons.fast_forward), onPressed: () => run(() => _heroTurn(1))),
                    IconButton(tooltip: '끝', icon: const Icon(Icons.last_page), onPressed: () => run(() => _go(_last))),
                  ],
                ),
                ListTile(
                  key: const ValueKey('paifu-settings-log'),
                  leading: const Icon(Icons.list),
                  title: const Text('사건 목록'),
                  onTap: () => run(_openLog),
                ),
                ListTile(
                  key: const ValueKey('paifu-settings-play'),
                  leading: const Icon(Icons.play_circle_outline),
                  title: const Text('재생 화면으로 (자동 재생)'),
                  onTap: () => run(() => setState(() => _view = PaifuView.play)),
                ),
                // 15절 5: 입체 탁자 켬/끔(시트는 열어 둔 채 바로 바뀜, 기기에 저장).
                StatefulBuilder(
                  builder: (ctx, setSheet) => SwitchListTile(
                    key: const ValueKey('paifu-settings-tilt'),
                    secondary: const Icon(Icons.view_in_ar_outlined),
                    title: const Text('입체 탁자'),
                    value: _tilt,
                    onChanged: (on) {
                      _setTilt(on);
                      setSheet(() {});
                    },
                  ),
                ),
                if (canRevert)
                  ListTile(
                    key: const ValueKey('paifu-settings-revert'),
                    leading: const Icon(Icons.undo),
                    title: const Text('손패 복원 되돌리기'),
                    onTap: () => run(_revertRestore),
                  ),
              ],
            ),
          ),
        );
      },
    );
  }

  /// ⚙ → 사건 목록(세로, 지금의 사건 목록과 같은 줄). 누르면 그 걸음으로.
  Future<void> _openLog() async {
    await showModalBottomSheet<void>(
      context: context,
      isScrollControlled: true,
      builder: (ctx) {
        final theme = Theme.of(ctx);
        final scheme = theme.colorScheme;
        return SizedBox(
          height: MediaQuery.of(ctx).size.height * 0.6,
          child: ListView.builder(
            key: const ValueKey('paifu-log-sheet'),
            itemExtent: _rowH,
            itemCount: _p.states.length,
            itemBuilder: (context, i) {
              final s = _p.states[i];
              final mine = s.event?.seat == _p.hero;
              final turn = _review.byStep[i];
              return InkWell(
                onTap: () {
                  Navigator.of(ctx).pop();
                  _go(i);
                },
                child: Container(
                  color: i == _step ? scheme.primary.withAlpha(46) : null,
                  padding: const EdgeInsets.symmetric(horizontal: 12),
                  child: Row(
                    children: [
                      SizedBox(width: 34, child: Text('$i', style: theme.textTheme.bodySmall)),
                      Expanded(
                        child: Text(
                          _describe(s),
                          maxLines: 1,
                          overflow: TextOverflow.ellipsis,
                          style: theme.textTheme.bodyMedium?.copyWith(
                            fontWeight: mine ? FontWeight.w700 : FontWeight.w400,
                            color: mine ? scheme.primary : null,
                          ),
                        ),
                      ),
                      if (turn != null && hasReviewBadge(turn)) ReviewBadge(turn),
                    ],
                  ),
                ),
              );
            },
          ),
        );
      },
    );
  }

  Widget _panel(BuildContext context, PaifuState state) {
    final theme = Theme.of(context);
    final scheme = theme.colorScheme;
    return Padding(
      padding: const EdgeInsets.fromLTRB(8, 8, 12, 8),
      child: _fitPanel(Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Text(
            '${_p.round}${_p.honba > 0 ? ' ${_p.honba}본장' : ''} · ${state.turn}순 · ${_p.hasHeroHands ? '내 자리' : '아래 자리'} ${_seatLabel(_p.hero)}',
            style: theme.textTheme.bodyMedium?.copyWith(color: scheme.onSurfaceVariant),
          ),
          const SizedBox(height: 4),
          Text(
            _describe(state),
            key: const ValueKey('paifu-now'),
            style: theme.textTheme.titleMedium?.copyWith(fontWeight: FontWeight.w700),
            maxLines: 2,
            overflow: TextOverflow.ellipsis,
          ),
          Slider(
            value: _step.toDouble(),
            max: _last.toDouble(),
            divisions: _last > 0 ? _last : null,
            label: '$_step',
            onChanged: (v) => _go(v.round()),
          ),
          Row(
            mainAxisAlignment: MainAxisAlignment.spaceBetween,
            children: [
              IconButton(tooltip: '처음', icon: const Icon(Icons.first_page), onPressed: () => _go(0)),
              IconButton(tooltip: '이전 내 차례', icon: const Icon(Icons.fast_rewind), onPressed: () => _heroTurn(-1)),
              IconButton(
                key: const ValueKey('paifu-prev'),
                tooltip: '이전',
                icon: const Icon(Icons.chevron_left),
                onPressed: () => _go(_step - 1),
              ),
              IconButton.filled(
                key: const ValueKey('paifu-play'),
                tooltip: _playing ? '멈춤' : '자동 재생',
                icon: Icon(_playing ? Icons.pause : Icons.play_arrow),
                onPressed: _playing ? _stop : _play,
              ),
              IconButton(
                key: const ValueKey('paifu-next'),
                tooltip: '다음',
                icon: const Icon(Icons.chevron_right),
                onPressed: _next,
              ),
              IconButton(tooltip: '다음 내 차례', icon: const Icon(Icons.fast_forward), onPressed: () => _heroTurn(1)),
              IconButton(tooltip: '끝', icon: const Icon(Icons.last_page), onPressed: () => _go(_last)),
            ],
          ),
          Row(
            children: [
              Text('$_step / $_last', style: theme.textTheme.bodySmall),
              const Spacer(),
              for (final (ms, label) in _speeds)
                Padding(
                  padding: const EdgeInsets.only(left: 4),
                  child: ChoiceChip(
                    label: Text(label),
                    selected: _intervalMs == ms,
                    visualDensity: VisualDensity.compact,
                    onSelected: (_) => _setSpeed(ms),
                  ),
                ),
            ],
          ),
          if (!_p.hasHeroHands)
            Padding(
              padding: const EdgeInsets.only(top: 6),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.stretch,
                children: [
                  OutlinedButton.icon(
                    key: const ValueKey('paifu-start-hand'),
                    icon: const Icon(Icons.style_outlined),
                    label: Text(_startHand.isEmpty ? '시작 손패 입력' : '시작 손패 고치기'),
                    onPressed: _editStartHand,
                  ),
                  if (_infer?.error != null)
                    Text(
                      _infer!.error!,
                      key: const ValueKey('paifu-start-error'),
                      style: theme.textTheme.bodySmall?.copyWith(color: scheme.error),
                    )
                  else if (_infer != null)
                    Text(
                      _startSummary(state),
                      key: const ValueKey('paifu-start-summary'),
                      style: theme.textTheme.bodySmall,
                    ),
                  if (widget.gameId != null) ...[
                    const SizedBox(height: 4),
                    _restoreRow(theme),
                  ],
                ],
              ),
            ),
          if (widget.gameId != null && _p.handSource == 'claude_api' && _hasOriginal)
            Padding(
              padding: const EdgeInsets.only(top: 6),
              child: OutlinedButton.icon(
                key: const ValueKey('paifu-restore-revert'),
                icon: const Icon(Icons.undo),
                label: const Text('손패 복원 되돌리기'),
                onPressed: _revertRestore,
              ),
            ),
          if (state.finished && _score != null)
            Padding(
              padding: const EdgeInsets.only(top: 6),
              child: _score!.result.isValid
                  ? FilledButton.icon(
                      key: const ValueKey('paifu-score'),
                      icon: const Icon(Icons.emoji_events_outlined),
                      label: Text('점수 결과 보기 · ${_score!.result.payment.total}점'),
                      onPressed: _showResult,
                    )
                  : Text(
                      '점수를 계산할 수 없는 기록입니다 — ${_score!.result.error}',
                      key: const ValueKey('paifu-score-error'),
                      style: theme.textTheme.bodySmall?.copyWith(color: scheme.error),
                    ),
            ),
          const SizedBox(height: 4),
          Text(
            '어두운 패 = 쯔모기리 · 누운 패 = 리치 선언 · 테두리 = 방금 버린 패',
            style: theme.textTheme.bodySmall?.copyWith(color: scheme.onSurfaceVariant),
          ),
          if (_p.note.isNotEmpty)
            Padding(
              padding: const EdgeInsets.only(top: 2),
              child: Text(
                _p.note,
                style: theme.textTheme.bodySmall?.copyWith(color: scheme.onSurfaceVariant),
                maxLines: 3,
                overflow: TextOverflow.ellipsis,
              ),
            ),
          const Divider(height: 12),
          Expanded(
            child: ListView.builder(
              controller: _log,
              itemExtent: _rowH,
              itemCount: _p.states.length,
              itemBuilder: (context, i) {
                final s = _p.states[i];
                final mine = s.event?.seat == _p.hero;
                final now = i == _step;
                return InkWell(
                  onTap: () => _go(i),
                  child: Container(
                    color: now ? scheme.primary.withAlpha(46) : null,
                    padding: const EdgeInsets.symmetric(horizontal: 8),
                    alignment: Alignment.centerLeft,
                    child: Row(
                      children: [
                        SizedBox(
                          width: 34,
                          child: Text('$i', style: theme.textTheme.bodySmall?.copyWith(color: scheme.onSurfaceVariant)),
                        ),
                        Expanded(
                          child: Text(
                            _describe(s),
                            maxLines: 1,
                            overflow: TextOverflow.ellipsis,
                            style: theme.textTheme.bodyMedium?.copyWith(
                              fontWeight: now || mine ? FontWeight.w700 : FontWeight.w400,
                              color: mine ? scheme.primary : null,
                            ),
                          ),
                        ),
                        if (_review.hasNumbers && _review.byStep[i] != null && hasReviewBadge(_review.byStep[i]!))
                          Padding(
                            padding: const EdgeInsets.only(left: 4),
                            child: ReviewBadge(_review.byStep[i]!, key: ValueKey('paifu-badge-$i')),
                          ),
                      ],
                    ),
                  ),
                );
              },
            ),
          ),
        ],
      )),
    );
  }

  /// 리뷰가 붙는 판: 패널의 끝 두 칸(구분선 + 사건 목록 Expanded) 위의 칸들을 높이 상한 + 스크롤로 묶는다.
  /// 카드가 들어가도 좁은 화면에서 넘치지 않고(위 칸을 스크롤해 카드에 닿음), 사건 목록은 적어도 두세 줄 남는다.
  /// 다 들어가면 위 칸은 제 높이 그대로라 스크롤이 생기지 않는다. 패널 폭이 단추 7개 줄보다 좁으면(넓은 배치의
  /// 최소 폭 300) 위 칸을 그 폭으로 그려 줄여 보인다.
  /// 리뷰 없는 판(손패 없는 판 — 시작 손패 입력 단추가 더 붙는다)도 높이 상한 + 스크롤만은 같게 건다: 400×800 세로에서
  /// r20 이 아래로 37px 넘쳤다(11-23). 다 들어가는 화면에서는 위 칸이 제 높이 그대로라 모양이 같다. 폭 줄이기는 리뷰 판만.
  Widget _fitPanel(Column panel) {
    const minW = 340.0;
    final n = panel.children.length;
    assert(panel.children.last is Expanded, '패널의 마지막 칸은 사건 목록(Expanded)이어야 합니다');
    final head = panel.children.sublist(0, n - 2);
    final tail = panel.children.sublist(n - 2);
    return LayoutBuilder(
      builder: (context, box) {
        final minLog = (box.maxHeight * 0.2).clamp(2 * _rowH, 4 * _rowH);
        Widget top = Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: head);
        if (_review.hasNumbers && box.maxWidth < minW) {
          top = FittedBox(
            fit: BoxFit.scaleDown,
            alignment: Alignment.topLeft,
            child: SizedBox(width: minW, child: top),
          );
        }
        return Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            ConstrainedBox(
              constraints: BoxConstraints(maxHeight: (box.maxHeight - 12 - minLog).clamp(0.0, double.infinity)),
              child: SingleChildScrollView(key: const ValueKey('paifu-panel-scroll'), child: top),
            ),
            ...tail,
          ],
        );
      },
    );
  }
}

/// 탁자 그림: 가운데 판 정보, 네 자리의 강·리치봉·울기, 아래에 hero 손패.
///
/// 주어진 칸 안에서 가장 크게 그린다(가로 22.5 : 세로 23.6 단위).
class PaifuTableView extends StatelessWidget {
  final Paifu paifu;
  final PaifuState state;

  /// 시작 손패로 헤아린 hero 손패(확정 패 + 모르는 장수). 패보에 그 걸음의 손패가 적혀 있으면 그쪽을 쓴다.
  final HeroHandView? heroView;

  /// 복기 화면: 방금 버린 hero 패(강의 마지막 패)에 붙이는 등급 아이콘(3절 탁자 배지). null 이면 없음.
  final ReviewGrade? lastGrade;

  /// 복기 화면 "최선 보기"(3-9): 손패 줄을 버리기 전 줄로 바꿔 그리고(버린 패는 제자리에 흐리게) [bars] 를 세운다.
  final BeforeHand? before;
  final Map<int, HandBar>? bars;

  /// 눌린 막대(패 종류)와 막대를 누를 때.
  final int? selectedBar;
  final ValueChanged<int>? onBarTap;

  /// 가로 화면 Mortal 차례(설계서 mortal_review_design_1201.md 14절 2): [before] 줄을 흐림 없이 그리고, 내가 버린 패에 오류색
  /// 테두리 + "나", Mortal 이 고른 패에 "AI" 꼬리표. [bars] 와 같이 쓰지 않는다(Mortal 차례는 최선 보기가 꺼짐).
  final HeroHandMarks? marks;

  /// [marks] 색(나 배경, 나 글자, AI 배경, AI 글자) — 화면 테마의 error / onError / primary / onPrimary 를 넘긴다.
  final (Color, Color, Color, Color) markColors;

  /// 입체 탁자(설계서 mortal_review_design_1201.md 15절): 탁자 평면을 원근으로 눕히고 패에 두께 면 · 그림자, hero 손패는
  /// 원근 밖 아래에 세운 모양. 끄면(기본값) 지금까지의 평면 그림 그대로. 기울기 · 원근 값은 table_tilt.dart 상수.
  final bool tilted;

  const PaifuTableView({
    super.key,
    required this.paifu,
    required this.state,
    this.heroView,
    this.lastGrade,
    this.before,
    this.bars,
    this.selectedBar,
    this.onBarTap,
    this.marks,
    this.markColors = (Colors.red, Colors.white, Colors.blue, Colors.white),
    this.tilted = false,
  });

  int _seatAt(int side) => (paifu.hero + side) % 4;

  // ── 입체 탁자의 단위(강의 패 너비 w 배수, 설계서 16절 4 — 빈 펠트를 줄여 강 · 가운데 판을 크게) ──

  /// 둘레 테 · 펠트 여백 · 남의 손패 띠 · 가운데 정사각형(강) · 가까운 쪽 펠트.
  static const _rim = 0.4;
  static const _feltPad = 0.2;
  static const _strip = 1.1;
  static const _coreT = 20.2; // 23절: 강 줄 간격을 벌려 18.2 → 20.2(맞은편 · 내 강 세 줄이 경기 구역 안에)
  static const _feltNear = 0.8;

  /// 가운데 판 상자 · 판과 강 사이(19절: 강을 판에 바짝).
  static const _centerT = 5.8;
  static const _riverGapT = 0.26;

  /// 평면 너비 · 높이(눕히기 전).
  static const _planeW = 2 * _rim + 2 * _feltPad + 2 * _strip + _coreT;
  static const _planeH = 2 * _rim + _feltPad + _strip + _coreT + _feltNear;

  /// 테 앞쪽 옆면 높이.
  static const _rimFront = 0.45;

  /// 19절: 눕힌 평면의 화면 자리(w = 1 단위). 원근 축(아래 가운데)을 둔 행렬로 평면 점을 화면 점으로.
  static Offset _projUnit(double x, double y) {
    const wp = _planeW, hp = _planeH;
    final m = Matrix4.translationValues(wp / 2, hp, 0)
      ..multiply(tableTiltMatrix(hp))
      ..multiply(Matrix4.translationValues(-wp / 2, -hp, 0));
    return MatrixUtils.transformPoint(m, Offset(x, y));
  }

  /// 가운데 정사각형(경기 구역) 경계 · 위 자리 띠 윗변(평면 좌표, w 단위).
  static const _coreX0 = _rim + _feltPad + _strip;
  static const _coreY0 = _rim + _feltPad + _strip;
  static const _coreY1 = _coreY0 + _coreT;

  /// 화면에서 경기 구역의 좌우 강이 놓이는 깊이(가운데에서 가까운 쪽으로 4w — 좌우 강의 가까운 끝) 너비 ·
  /// 맨 위(세운 손패 위 여유 포함)부터 경기 구역 가까운 가장자리까지 높이(w 단위). 경기 구역 가까운 두 모서리는 강이 없는
  /// 빈 펠트라 칸 밖으로 잘려도 된다.
  static final double _coreNearW = _projUnit(_coreX0 + _coreT, _coreY0 + _coreT / 2 + 4).dx -
      _projUnit(_coreX0, _coreY0 + _coreT / 2 + 4).dx;
  /// 맨 위는 경기 구역 먼 가장자리(맞은편 강의 끝) — 맞은편 손패 줄은 칸 위로 잘려도 된다(19절 1).
  static final double _blockTop = _projUnit(_planeW / 2, _coreY0).dy - 0.3;
  static final double _blockH = _projUnit(_planeW / 2, _coreY1).dy - _blockTop;

  @override
  Widget build(BuildContext context) {
    return LayoutBuilder(
      builder: (context, box) {
        if (tilted) {
          // 19절: 입체 탁자는 주어진 칸을 꽉 채운다(카메라를 낮고 가깝게 — 테 · 남의 손패 끝은 잘려도 됨).
          return MediaQuery(
            data: MediaQuery.of(context).copyWith(textScaler: TextScaler.noScaling),
            child: _tiltedTable(
              box.maxWidth.isFinite ? box.maxWidth : 800,
              box.maxHeight.isFinite ? box.maxHeight : 600,
            ),
          );
        }
        // w = 강의 패 한 장 너비. 판 전체는 21.9w × 23w + 여백 0.3w.
        final byW = box.maxWidth.isFinite ? box.maxWidth / 22.5 : double.infinity;
        final byH = box.maxHeight.isFinite ? box.maxHeight / 23.6 : double.infinity;
        var w = byW < byH ? byW : byH;
        if (!w.isFinite) w = 28;
        final core = 19.7 * w;
        return MediaQuery(
          data: MediaQuery.of(context).copyWith(textScaler: TextScaler.noScaling),
          child: Container(
            width: 22.5 * w,
            height: 23.6 * w,
            padding: EdgeInsets.all(0.3 * w),
            decoration: BoxDecoration(color: _tableFelt, borderRadius: BorderRadius.circular(0.5 * w)),
            // hero 손패 띠는 맨 위 층에 바닥에 붙여 그린다: 최선 보기 막대가 띠 위(강 쪽)로 올라가도 탁자 크기는 그대로이고,
            // 막대를 누를 수 있게(띠의 칸 밖이면 눌리지 않음) 탁자 전체 층 안에 둔다.
            child: Stack(
              children: [
                Column(
                  children: [
                    SizedBox(
                      height: 1.1 * w,
                      child: Center(child: RotatedBox(quarterTurns: 2, child: _sideStrip(_seatAt(2), w, core))),
                    ),
                    Row(
                      mainAxisAlignment: MainAxisAlignment.center,
                      children: [
                        RotatedBox(quarterTurns: 1, child: _sideStrip(_seatAt(3), w, core)),
                        _core(w, core),
                        RotatedBox(quarterTurns: 3, child: _sideStrip(_seatAt(1), w, core)),
                      ],
                    ),
                    SizedBox(height: 2.2 * w),
                  ],
                ),
                Positioned(left: 0, right: 0, bottom: 0, child: _heroStrip(w)),
              ],
            ),
          ),
        );
      },
    );
  }

  /// 입체 탁자: 위 = 원근으로 눕힌 탁자 평면(아래 가장자리 축이라 너비 [_planeW]w 안), 아래 = 세운 hero 손패(원근 밖).
  /// 평면의 배치 상자는 화면 위로 넘쳐 있지만 그려지는 사다리꼴은 이 상자 안이라 누르기도 이 상자 안에서 받는다
  /// (Transform 은 누른 점을 거꾸로 옮겨 평면 위 패에 맞춘다).
  Widget _tiltedTable(double boxW, double boxH) {
    // 손패: 칸 너비를 거의 다 쓰는 큰 패(14장 + 뽑은 패 + 깡 울기까지 15.3 장 폭), 높이는 칸의 26% 까지.
    final tw = math.min(boxW * 0.97 / 15.3, boxH * (boxH < 500 ? 0.21 : 0.26) / 1.48);
    final hw = tw / 1.38;
    final handPad = 0.2 * hw;
    final handTop = boxH - handPad - 1.4 * tw - 0.1 * tw;
    // 탁자: 경기 구역(가운데 정사각형)이 칸 너비에 들고, 맨 위(맞은편 손패)부터 경기 구역 가까운 가장자리까지가 손패 위에 들게.
    final w = math.max(4.0, math.min(boxW * 0.98 / _coreNearW, handTop / _blockH));
    final planeW = _planeW * w, planeH = _planeH * w;
    final left = (boxW - planeW) / 2;
    // 경기 구역 가까운 가장자리를 손패 바로 위에 붙인다(칸이 남으면 위쪽이 비고, 탁자는 손패 뒤로 이어짐).
    final top = handTop - (_blockTop + _blockH) * w;
    final core = _coreT * w;
    final feltR = BorderRadius.circular(0.45 * w);
    final felt = Stack(
      children: [
        // 펠트 바탕(조명 · 결 · 안쪽 그림자)은 걸음마다 다시 그리지 않게 따로 층.
        Positioned.fill(
          child: RepaintBoundary(child: CustomPaint(painter: FeltPainter(base: _tableFelt, radius: 0.45 * w))),
        ),
        // 입체 탁자(19절): 펠트 안쪽 경기 구역 테두리선(옅은 선, 가운데 정사각형 둘레). 22절: 들여 그린 왼쪽 자리 세운 손패가
        // 경기 구역 안으로 들어오므로 선은 펠트 바탕 층에(패 아래).
        Positioned(
          left: (_feltPad + _strip) * w,
          top: (_feltPad + _strip) * w,
          width: core,
          height: core,
          child: IgnorePointer(
            child: DecoratedBox(
              key: const ValueKey('paifu-play-area'),
              decoration: BoxDecoration(
                borderRadius: BorderRadius.circular(0.3 * w),
                border: Border.all(color: const Color(0x2EE8F2EC), width: 0.045 * w),
              ),
            ),
          ),
        ),
        // 펠트 가장자리 금빛 선 — 세운 손패(22절)가 테 쪽으로 기울어 그려지므로 패 아래 층에 둔다.
        Positioned.fill(
          child: IgnorePointer(
            child: DecoratedBox(
              decoration: BoxDecoration(
                borderRadius: feltR,
                border: Border.all(color: kRimEdge, width: 0.05 * w),
              ),
            ),
          ),
        ),
        Padding(
          padding: EdgeInsets.fromLTRB(_feltPad * w, _feltPad * w, _feltPad * w, 0),
          child: Column(
            children: [
              SizedBox(
                height: _strip * w,
                child: Center(child: RotatedBox(quarterTurns: 2, child: _sideStrip(_seatAt(2), w, core, q: 2))),
              ),
              Row(
                mainAxisAlignment: MainAxisAlignment.center,
                children: [
                  RotatedBox(quarterTurns: 1, child: _sideStrip(_seatAt(3), w, core, q: 1)),
                  _core(w, core, c: _centerT, gap: _riverGapT),
                  RotatedBox(quarterTurns: 3, child: _sideStrip(_seatAt(1), w, core, q: 3)),
                ],
              ),
            ],
          ),
        ),
      ],
    );
    // 둘레 테: 위 면(먼 쪽이 밝은 가죽 · 나무 느낌 그라데이션) + 바깥 모서리 빛.
    final plane = Container(
      width: planeW,
      height: planeH,
      decoration: BoxDecoration(
        borderRadius: BorderRadius.circular(0.8 * w),
        gradient: const LinearGradient(
          begin: Alignment.topCenter,
          end: Alignment.bottomCenter,
          colors: [Color(0xFF4C3B2E), kRimTop, Color(0xFF2B211A)],
        ),
      ),
      // 바깥 모서리 빛: 배치 여백을 먹지 않게 따로 DecoratedBox(뒤 장식 — 22절 세운 손패가 그 위로 그려지게).
      child: DecoratedBox(
        decoration: BoxDecoration(
          borderRadius: BorderRadius.circular(0.8 * w),
          border: Border.all(color: const Color(0x40E2C178), width: 0.04 * w),
        ),
        child: Padding(padding: EdgeInsets.all(_rim * w), child: felt),
      ),
    );
    return SizedBox(
      key: const ValueKey('paifu-table-tilted'),
      width: boxW,
      height: boxH,
      child: ClipRect(
        child: Stack(
        clipBehavior: Clip.none,
        children: [
          // 테 앞쪽 옆면(가까운 가장자리 아래 — 원근 밖, 축이라 크기 그대로) + 탁자 그림자.
          Positioned(
            left: left,
            top: top + planeH - 0.5 * w,
            width: planeW,
            height: (0.5 + _rimFront) * w,
            child: DecoratedBox(
              decoration: BoxDecoration(
                borderRadius: BorderRadius.vertical(bottom: Radius.circular(0.8 * w)),
                gradient: const LinearGradient(
                  begin: Alignment.topCenter,
                  end: Alignment.bottomCenter,
                  colors: [kRimTop, kRimDeep, Color(0xFF120D0A)],
                  stops: [0.5, 0.8, 1],
                ),
                boxShadow: [BoxShadow(color: const Color(0x99000000), blurRadius: 0.6 * w, offset: Offset(0, 0.25 * w))],
              ),
            ),
          ),
          Positioned(
            left: left,
            top: top,
            width: planeW,
            height: planeH,
            child: Transform(
              key: const ValueKey('paifu-table-plane'),
              alignment: Alignment.bottomCenter,
              transform: tableTiltMatrix(planeH),
              child: plane,
            ),
          ),
          Positioned(left: 0, right: 0, bottom: handPad, child: _heroStrip(hw)),
        ],
      ),
      ),
    );
  }

  /// 패 한 장([face] 는 앞면 그림, 자리 [bw] × [bh], 두께는 [unit] × 배수). [pass] 에 따라 평면 그대로 · 앞면만 ·
  /// 두께 면만(같은 크기 자리) · 앞면 + 두께 면. [q] = 이 패를 담은 층이 시계 방향으로 돈 횟수(두께 면이 늘 화면 아래쪽).
  Widget _piece(Widget Function() face, double bw, double bh, double unit, _Pass pass, {int q = 0}) {
    switch (pass) {
      case _Pass.flat:
        return face();
      case _Pass.faces:
        return _standUp(TileGloss(radius: unit * 0.14, down: tiltDownIn(q), child: face()), q);
      case _Pass.slabs:
        return SizedBox(width: bw, height: bh, child: _slab(bw, bh, unit, kTableTileDepth, q));
      case _Pass.single:
        return Stack(
          clipBehavior: Clip.none,
          children: [
            Positioned(left: 0, top: 0, width: bw, height: bh, child: _slab(bw, bh, unit, kHandTileDepth, q)),
            TileGloss(radius: unit * 0.14, down: tiltDownIn(q), child: face()),
          ],
        );
      case _Pass.hand:
        // 19절: 세운 손패 — 윗면 두께(몸통 + 금색 뒷면 층)가 패 위로 살짝, 그림자는 아래로.
        return Stack(
          clipBehavior: Clip.none,
          children: [
            Positioned(
              left: 0,
              top: 0,
              width: bw,
              height: bh,
              child: TileSlab(
                width: bw,
                height: bh,
                depth: kHandTopDepth * unit,
                down: const Offset(0, -1),
                radius: unit * 0.14,
              ),
            ),
            TileGloss(radius: unit * 0.14, child: face()),
          ],
        );
    }
  }

  /// 입체 탁자 강의 등급 배지(18절): 늘린 앞면 Transform 밖에서 패 칸의 오른쪽 위(평면과 같은 배치 자리)에 얹는다 —
  /// 배지 가운데가 패 칸 안이라 원근 · 늘림 뒤에도 그 자리를 누르면 배지가 맞는다. [badge] 가 null 이면 [tile] 그대로.
  Widget _withBadge(ReviewGrade? badge, double w, Widget tile) {
    if (badge == null) return tile;
    return Stack(
      clipBehavior: Clip.none,
      children: [
        tile,
        Positioned(
          top: -0.32 * w,
          right: -0.32 * w,
          child: ReviewGradeIcon(badge, key: const ValueKey('paifu-river-badge'), size: 0.72 * w),
        ),
      ],
    );
  }

  /// 18절: 탁자 위 패 앞면을 가까운 가장자리 축으로 먼 쪽으로 늘려 눌림을 되돌린다(배치 · 누르기 칸은 Transform 이 같이 옮김).
  Widget _standUp(Widget tile, int q) {
    final d = tiltDownIn(q);
    return Transform(alignment: Alignment(d.dx, d.dy), transform: tableFaceStretch(d), child: tile);
  }

  /// 먼 패부터 그리는 줄: 층 좌표 오른쪽이 화면 먼 쪽인 자리(q 3)의 앞면 층은 같은 배치를 거꾸로 깐다(오른→왼 + 순서 뒤집기).
  /// 앞면을 늘린 패(18절)가 먼 쪽 이웃 패를 덮어야 해서.
  Widget _depthRow(_Pass pass, int q, List<Widget> children,
      {CrossAxisAlignment cross = CrossAxisAlignment.center, MainAxisSize size = MainAxisSize.min}) {
    final rev = pass == _Pass.faces && q == 3;
    return Row(
      mainAxisSize: size,
      crossAxisAlignment: cross,
      textDirection: rev ? TextDirection.rtl : null,
      children: rev ? children.reversed.toList() : children,
    );
  }

  /// 23절: 입체 탁자에서 한 줄 안 이웃 패 사이(층 x 방향) 여백. 좌우 자리(q 1 · 3)는 줄 방향이 화면 깊이라 앞면을 먼 쪽으로
  /// [kTableFaceStretch] 배 늘린 만큼(먼 쪽) + 두께 면(가까운 쪽)을 띄워 앞면끼리 안 겹치게 한다(두께 면만 맞닿음). 그 밖은
  /// 평면과 같은 오른쪽 틈 [base]. [along] = 이 패 칸의 층 x 길이, [unit] = 패 너비(두께 면 깊이 단위).
  EdgeInsets _alongPad(double along, double unit, int q, double base) {
    if (!tilted || q.isEven) return EdgeInsets.only(right: base);
    final spill = (kTableFaceStretch - 1) * along, slab = (kTableTileDepth + 0.03) * unit;
    // q 1: 층 왼쪽(−x)이 화면 먼 쪽, q 3: 층 오른쪽(+x)이 먼 쪽.
    return q == 1 ? EdgeInsets.only(left: spill, right: slab) : EdgeInsets.only(left: slab, right: spill);
  }

  /// 23절: 강 줄 사이(층 y 방향) 여백. 내 자리 · 맞은편(q 0 · 2)은 줄 간격이 화면 깊이라 늘린 앞면 + 두께 면만큼 벌린다.
  /// [depth] = 줄 칸의 층 y 길이(세운 패 1.4w).
  EdgeInsets _depthPad(double depth, double unit, int q, double base) {
    if (!tilted || q.isOdd) return EdgeInsets.only(bottom: base);
    final spill = (kTableFaceStretch - 1) * depth, slab = (kTableTileDepth + 0.03) * unit;
    // q 0: 층 위(−y)가 먼 쪽(가운데 판 쪽), q 2: 층 아래(+y)가 먼 쪽.
    return q == 0 ? EdgeInsets.only(top: spill, bottom: slab) : EdgeInsets.only(top: slab, bottom: spill);
  }

  Widget _slab(double bw, double bh, double unit, double k, int q) => TileSlab(
        width: bw,
        height: bh,
        depth: k * unit,
        down: tiltDownIn(q),
        quarterTurns: q,
        radius: unit * 0.14,
      );

  /// 이웃 패와 줄이 닿는 묶음(강 · 남의 손패 띠): 두께 층을 먼저 다 그리고 그 위에 앞면 층을 같은 배치로 그린다 — 앞쪽
  /// 패의 앞면이 뒤쪽 패의 두께 면을 덮도록(자리마다 화면 아래 방향이 달라 그리는 순서로는 못 맞춤).
  Widget _layered(Widget Function(_Pass pass) build) {
    if (!tilted) return build(_Pass.flat);
    return Stack(
      clipBehavior: Clip.none,
      children: [IgnorePointer(child: build(_Pass.slabs)), build(_Pass.faces)],
    );
  }

  // ── 가운데 정사각형: 판 정보 + 네 자리의 강 ──

  /// [c] = 가운데 판 상자, [gap] = 판과 강 사이(w 배수, 평면 6.6 · 0.6).
  Widget _core(double w, double side, {double c = 6.6, double gap = 0.6}) {
    final cw = c * w;
    return SizedBox(
      key: tilted ? const ValueKey('paifu-core') : null,
      width: side,
      height: side,
      child: Stack(
        children: [
          // 입체 탁자(18절): 판 상자를 먼저, 강은 먼 자리부터 — 세운 앞면 · 배지가 판이나 먼 패에 덮이지 않게.
          if (tilted)
            Positioned(left: (side - cw) / 2, top: (side - cw) / 2, width: cw, height: cw, child: _center(w, cw)),
          for (final s in tilted ? const [2, 1, 3, 0] : const [0, 1, 2, 3])
            Positioned.fill(
              // 아래 자리 기준으로 그린 층을 자리 쪽으로 돌린다(오른쪽 = 반시계 90°).
              child: RotatedBox(
                  quarterTurns: (4 - s) % 4, child: _riverLayer(_seatAt(s), w, side, cw, gap * w, (4 - s) % 4)),
            ),
          if (!tilted)
            Positioned(left: (side - cw) / 2, top: (side - cw) / 2, width: cw, height: cw, child: _center(w, cw)),
        ],
      ),
    );
  }

  Widget _riverLayer(int seat, double w, double side, double c, double gap, int q) {
    // 리치봉은 판과 강 사이 가운데(평면: 판에서 0.15w, 높이 0.3w, 강은 0.6w).
    final stickH = gap >= 0.6 * w ? 0.3 * w : 0.24 * w;
    return Stack(
      children: [
        if (state.riichi[seat])
          Positioned(
            top: side / 2 + c / 2 + (gap >= 0.6 * w ? 0.15 * w : (gap - stickH) / 2),
            left: (side - 3.4 * w) / 2,
            width: 3.4 * w,
            height: stickH,
            child: _stick(w),
          ),
        Positioned(
          top: side / 2 + c / 2 + gap,
          left: (side - c) / 2,
          child: _layered((pass) => _river(seat, w, pass: pass, q: q)),
        ),
      ],
    );
  }

  Widget _stick(double w) => Container(
        decoration: BoxDecoration(
          color: const Color(0xFFF4F1EA),
          borderRadius: BorderRadius.circular(0.15 * w),
          boxShadow: const [BoxShadow(color: Color(0x55000000), blurRadius: 2, offset: Offset(0, 1))],
        ),
        alignment: Alignment.center,
        child: Container(
          width: 0.16 * w,
          height: 0.16 * w,
          decoration: const BoxDecoration(color: kioskRed, shape: BoxShape.circle),
        ),
      );

  Widget _river(int seat, double w, {_Pass pass = _Pass.flat, int q = 0}) {
    final all = state.rivers[seat];
    final shown = [
      for (final r in all)
        if (!r.called) r,
    ];
    final e = state.event;
    final r = paifu.result;
    // 방금 버린 패(울려 나가지 않았을 때), 또는 론 당한 패.
    final markLast = all.isNotEmpty &&
        !all.last.called &&
        ((e != null && e.type == PaifuEventType.discard && e.seat == seat) ||
            (state.finished && r != null && r.type == 'ron' && r.loser == seat));
    // 복기 화면 배지: hero 가 방금 버린 걸음의 hero 강 마지막 패에만.
    final heroJustDiscarded = markLast &&
        seat == paifu.hero &&
        e != null &&
        e.type == PaifuEventType.discard &&
        e.seat == seat &&
        lastGrade != null;
    // 맞은편(q 2)은 줄이 위로 갈수록 화면에서 먼 쪽 — 앞면 층은 먼 줄부터 그리게 같은 배치를 아래→위로 깐다(18절).
    final upward = pass == _Pass.faces && q == 2;
    // 23절: 입체 탁자의 내 자리 · 맞은편(줄이 깊이 방향으로 쌓임)은 셋째 줄이 넘치면 넷째 줄 대신 셋째 줄을 잇는다(실제
    // 대국처럼 — 줄 간격을 벌려 깊이가 모자라서). 좌우 자리는 줄 방향이 깊이라 지금대로 넷째 줄(가로로는 자리가 남음).
    final extend = tilted && q.isEven;
    int rowEnd(int row) => extend && row == 2 ? shown.length : math.min(shown.length, row * 6 + 6);
    final rows = <Widget>[
        for (var row = 0; row * 6 < shown.length && (!extend || row < 3); row++)
          Padding(
            padding: _depthPad(1.4 * w, w, q, 0.05 * w),
            child: _depthRow(
              cross: CrossAxisAlignment.end,
              pass,
              q,
              [
                for (var i = row * 6; i < rowEnd(row); i++)
                  Padding(
                    padding: _alongPad(shown[i].riichi ? 1.4 * w : w, w, q, 0.04 * w),
                    child: _withBadge(
                      pass == _Pass.faces && heroJustDiscarded && i == shown.length - 1 ? lastGrade : null,
                      w,
                      _piece(
                      () => _riverTile(
                        shown[i],
                        w,
                        markLast && i == shown.length - 1,
                        // 입체 탁자는 배지를 늘린 앞면 밖(아래 [_withBadge])에 — 평면과 같은 배치 자리, 누르기 칸 안.
                        badge: !tilted && heroJustDiscarded && i == shown.length - 1 ? lastGrade : null,
                      ),
                      shown[i].riichi ? 1.4 * w : w,
                      shown[i].riichi ? w : 1.4 * w,
                      w,
                      pass,
                      q: q,
                    ),
                    ),
                  ),
              ],
            ),
          ),
    ];
    return Column(
      mainAxisSize: MainAxisSize.min,
      crossAxisAlignment: CrossAxisAlignment.start,
      verticalDirection: upward ? VerticalDirection.up : VerticalDirection.down,
      children: upward ? rows.reversed.toList() : rows,
    );
  }

  Widget _riverTile(PaifuRiverTile r, double w, bool last, {ReviewGrade? badge}) {
    Widget t = TileView(r.tile.tile, red: r.tile.red, width: w, highlighted: last);
    if (r.tsumogiri == true) {
      t = Container(
        foregroundDecoration: BoxDecoration(color: const Color(0x52000000), borderRadius: BorderRadius.circular(w * 0.14)),
        child: t,
      );
    }
    if (last) t = _glow(t, w);
    if (badge != null) {
      t = Stack(
        clipBehavior: Clip.none,
        children: [
          t,
          Positioned(
            top: -0.32 * w,
            right: -0.32 * w,
            child: ReviewGradeIcon(badge, key: const ValueKey('paifu-river-badge'), size: 0.72 * w),
          ),
        ],
      );
    }
    if (r.riichi) t = RotatedBox(quarterTurns: 1, child: t);
    return t;
  }

  /// 방금 움직인 패에 두르는 금색 빛.
  Widget _glow(Widget tile, double width) => DecoratedBox(
        decoration: BoxDecoration(
          borderRadius: BorderRadius.circular(width * 0.14),
          boxShadow: [BoxShadow(color: kioskGold, blurRadius: width * 0.22, spreadRadius: width * 0.07)],
        ),
        child: tile,
      );

  Widget _center(double w, double c) {
    final acting = state.event?.seat;
    final r = paifu.result;
    Widget windBadge(int seat) => Container(
              width: 0.62 * w,
              height: 0.62 * w,
              alignment: Alignment.center,
              decoration: tilted
                  // 입체 탁자(16절 5): 바람 글자 칸도 위가 밝은 볼록한 칸.
                  ? BoxDecoration(
                      borderRadius: BorderRadius.circular(0.14 * w),
                      gradient: LinearGradient(
                        begin: Alignment.topCenter,
                        end: Alignment.bottomCenter,
                        colors: paifu.dealer == seat
                            ? const [Color(0xFFE0524F), kioskRed, Color(0xFF8E1B1B)]
                            : const [Color(0xFF55675F), Color(0xFF3A4A43), Color(0xFF26322D)],
                      ),
                      border: Border.all(color: const Color(0x33FFFFFF), width: 0.025 * w),
                      boxShadow: [BoxShadow(color: const Color(0x80000000), blurRadius: 0.1 * w, offset: Offset(0, 0.05 * w))],
                    )
                  : BoxDecoration(
                      color: paifu.dealer == seat ? kioskRed : const Color(0xFF3A4A43),
                      borderRadius: BorderRadius.circular(0.12 * w),
                    ),
              child: Text(
                _winds[paifu.windOf(seat)],
                style: TextStyle(fontSize: 0.4 * w, height: 1, fontWeight: FontWeight.w700, color: Colors.white),
              ),
            );
    String nameOf(int seat) {
      final name = paifu.names[seat];
      return seat == paifu.hero && paifu.hasHeroHands ? (name.isEmpty ? '나' : '$name(나)') : name;
    }

    bool onOf(int seat) => acting == seat || (state.finished && r?.winner == seat);
    Widget label(int side) {
      final seat = _seatAt(side);
      final on = onOf(seat);
      return ConstrainedBox(
        constraints: BoxConstraints(maxWidth: c - 1.6 * w),
        child: Row(
          mainAxisSize: MainAxisSize.min,
          children: [
            windBadge(seat),
            SizedBox(width: 0.15 * w),
            Flexible(
              child: Text(
                nameOf(seat),
                maxLines: 1,
                overflow: TextOverflow.ellipsis,
                style: TextStyle(
                  fontSize: 0.36 * w,
                  height: 1.1,
                  fontWeight: on ? FontWeight.w800 : FontWeight.w500,
                  color: on ? kioskGold : const Color(0xFFCFD8D3),
                ),
              ),
            ),
          ],
        ),
      );
    }

    Widget indicators(String title, List<PaifuTile> tiles) => Row(
          mainAxisSize: MainAxisSize.min,
          children: [
            Text('$title ', style: TextStyle(fontSize: 0.32 * w, color: const Color(0xFF9FB0A8))),
            for (final t in tiles)
              Padding(
                padding: EdgeInsets.only(right: 0.04 * w),
                child: _piece(() => TileView(t.tile, red: t.red, width: 0.66 * w), 0.66 * w, 0.924 * w, 0.66 * w,
                    tilted ? _Pass.single : _Pass.flat),
              ),
          ],
        );

    final resultText = !state.finished || r == null
        ? null
        : switch (r.type) { 'ron' => '론', 'tsumo' => '쯔모', _ => '유국' };

    final info = Stack(
      children: [
        Align(alignment: Alignment.bottomCenter, child: label(0)),
        Align(alignment: Alignment.topCenter, child: label(2)),
        Align(alignment: Alignment.centerRight, child: RotatedBox(quarterTurns: 3, child: label(1))),
        Align(alignment: Alignment.centerLeft, child: RotatedBox(quarterTurns: 1, child: label(3))),
        Center(
          child: Column(
            mainAxisSize: MainAxisSize.min,
            children: [
              Text(
                '${paifu.round}${paifu.honba > 0 ? ' ${paifu.honba}본장' : ''}',
                style: TextStyle(fontSize: 0.56 * w, height: 1.15, fontWeight: FontWeight.w800, color: kioskGold),
              ),
              Text(
                resultText ?? '남은 패 ${state.wallLeft}',
                key: const ValueKey('paifu-wall'),
                style: TextStyle(
                  fontSize: (resultText != null ? 0.5 : 0.34) * w,
                  height: 1.3,
                  fontWeight: resultText != null ? FontWeight.w800 : FontWeight.w500,
                  color: resultText != null ? Colors.white : const Color(0xFFCFD8D3),
                ),
              ),
              SizedBox(height: 0.12 * w),
              if (paifu.doraIndicators.isNotEmpty) indicators('도라', paifu.doraIndicators),
              if (state.finished && paifu.uraIndicators.isNotEmpty)
                Padding(
                  padding: EdgeInsets.only(top: 0.08 * w),
                  child: indicators('뒷도라', paifu.uraIndicators),
                ),
            ],
          ),
        ),
      ],
    );
    if (!tilted) {
      return Container(
        decoration: BoxDecoration(
          color: _centerBg,
          borderRadius: BorderRadius.circular(0.35 * w),
          border: Border.all(color: const Color(0xFF2F5C49), width: 0.06 * w),
        ),
        padding: EdgeInsets.all(0.14 * w),
        child: info,
      );
    }
    // 입체 탁자(16 · 19절): 모서리 깎은 팔각 판 — 경사 테(왼쪽 위 빛 → 오른쪽 아래 그늘) + 펠트에 떨어지는 그림자, 안쪽은 어두운
    // 판과 금빛 가는 선. 네 변에 자리 이름 · 국 시작 점수(기록에 있을 때), 네 모서리에 자리 바람(선은 빨강), 가운데 국 · 남은 패 · 도라.
    final scores = paifu.startScores;
    Widget sideLabel(int side) {
      final seat = _seatAt(side);
      final on = onOf(seat);
      final sc = scores != null && seat < scores.length ? scores[seat] : null;
      return ConstrainedBox(
        key: ValueKey('paifu-board-side-$side'),
        constraints: BoxConstraints(maxWidth: c - 2.2 * w),
        child: Row(
          mainAxisSize: MainAxisSize.min,
          crossAxisAlignment: CrossAxisAlignment.center,
          children: [
            Flexible(
              child: Text(
                nameOf(seat),
                maxLines: 1,
                overflow: TextOverflow.ellipsis,
                style: TextStyle(
                  fontSize: 0.3 * w,
                  height: 1.1,
                  fontWeight: on ? FontWeight.w800 : FontWeight.w500,
                  color: on ? kioskGold : const Color(0xFFB9C6BF),
                ),
              ),
            ),
            if (sc != null) ...[
              SizedBox(width: 0.14 * w),
              Text(
                '$sc',
                key: ValueKey('paifu-board-score-$side'),
                style: TextStyle(
                  fontSize: 0.4 * w,
                  height: 1.1,
                  fontWeight: FontWeight.w800,
                  color: on ? kioskGold : const Color(0xFFE9D9A6),
                  fontFeatures: const [FontFeature.tabularFigures()],
                ),
              ),
            ],
          ],
        ),
      );
    }

    final cut = BeveledRectangleBorder(borderRadius: BorderRadius.circular(1.0 * w));
    final cutIn = BeveledRectangleBorder(
      borderRadius: BorderRadius.circular(0.85 * w),
      side: BorderSide(color: const Color(0x4DE2C178), width: 0.03 * w),
    );
    final board = Stack(
      children: [
        Align(alignment: Alignment.bottomCenter, child: sideLabel(0)),
        Align(alignment: Alignment.topCenter, child: RotatedBox(quarterTurns: 2, child: sideLabel(2))),
        Align(alignment: Alignment.centerRight, child: RotatedBox(quarterTurns: 3, child: sideLabel(1))),
        Align(alignment: Alignment.centerLeft, child: RotatedBox(quarterTurns: 1, child: sideLabel(3))),
        // 모서리 바람: 각 자리의 왼쪽 모서리(그 자리 쪽으로 돌려서).
        for (final (side, align) in const [
          (0, Alignment.bottomLeft),
          (1, Alignment.bottomRight),
          (2, Alignment.topRight),
          (3, Alignment.topLeft),
        ])
          Align(
            alignment: align,
            child: Padding(
              padding: EdgeInsets.all(0.12 * w),
              child: RotatedBox(quarterTurns: (4 - side) % 4, child: windBadge(_seatAt(side))),
            ),
          ),
        Center(
          child: Column(
            mainAxisSize: MainAxisSize.min,
            children: [
              Text(
                '${paifu.round}${paifu.honba > 0 ? ' ${paifu.honba}본장' : ''}',
                style: TextStyle(fontSize: 0.56 * w, height: 1.15, fontWeight: FontWeight.w800, color: kioskGold),
              ),
              Text(
                resultText ?? '남은 패 ${state.wallLeft}',
                key: const ValueKey('paifu-wall'),
                style: TextStyle(
                  fontSize: (resultText != null ? 0.5 : 0.34) * w,
                  height: 1.3,
                  fontWeight: resultText != null ? FontWeight.w800 : FontWeight.w500,
                  color: resultText != null ? Colors.white : const Color(0xFFCFD8D3),
                ),
              ),
              SizedBox(height: 0.12 * w),
              if (paifu.doraIndicators.isNotEmpty) indicators('도라', paifu.doraIndicators),
              if (state.finished && paifu.uraIndicators.isNotEmpty)
                Padding(
                  padding: EdgeInsets.only(top: 0.08 * w),
                  child: indicators('뒷도라', paifu.uraIndicators),
                ),
            ],
          ),
        ),
      ],
    );
    return Container(
      key: const ValueKey('paifu-board'),
      decoration: ShapeDecoration(
        shape: cut,
        gradient: const LinearGradient(
          begin: Alignment.topLeft,
          end: Alignment.bottomRight,
          colors: [Color(0xFF61766B), Color(0xFF2A3D34), Color(0xFF0B1410)],
          stops: [0, 0.42, 1],
        ),
        shadows: [BoxShadow(color: const Color(0x8C000000), blurRadius: 0.5 * w, offset: Offset(0.1 * w, 0.28 * w))],
      ),
      padding: EdgeInsets.all(0.13 * w),
      child: Container(
        decoration: ShapeDecoration(
          shape: cutIn,
          gradient: const RadialGradient(
            center: Alignment(0, -0.15),
            radius: 0.85,
            colors: [Color(0xFF1C352B), _centerBg, Color(0xFF09130F)],
            stops: [0, 0.6, 1],
          ),
        ),
        padding: EdgeInsets.all(0.1 * w),
        child: board,
      ),
    );
  }

  // ── 가장자리: 손패·울기 ──

  /// 그 자리의 울기. 끝 걸음의 화료자는 결과에 적힌 묶음으로(버림만 적은 패보는 판 중 울기가 가져간 한 장뿐이다).
  List<PaifuMeld> _meldsOf(int seat) {
    final r = paifu.result;
    if (state.finished && r != null && r.winner == seat && r.melds.isNotEmpty) {
      return [
        for (final m in r.melds) PaifuMeld(m.kind, m.tiles, m.kind == 'ankan' ? seat : (seat + 3) % 4),
      ];
    }
    return state.melds[seat];
  }

  Widget _back(double width, {_Pass pass = _Pass.flat, int q = 0}) {
    Widget face() => Container(
          width: width,
          height: width * 1.4,
          decoration: BoxDecoration(
            color: _backColor,
            borderRadius: BorderRadius.circular(width * 0.14),
            border: Border.all(color: const Color(0xFF8A6A1F), width: 1),
          ),
        );
    return Padding(
      padding: _alongPad(width, width, q, width * 0.06),
      child: _piece(face, width, width * 1.4, width, pass, q: q),
    );
  }

  /// 울기 묶음. 가져온 패는 준 자리 쪽 칸에 눕힌다. 안깡은 양 끝을 덮는다.
  Widget _meld(PaifuMeld m, int seat, double width, {_Pass pass = _Pass.flat, int q = 0}) {
    final n = m.tiles.length;
    final from = m.from;
    final closed = from == null || from == seat;
    // 준 자리가 왼쪽(상가)이면 첫 칸, 맞은편이면 가운데, 오른쪽(하가)이면 끝 칸.
    final lay = closed
        ? -1
        : switch ((from - seat) % 4) { 3 => 0, 2 => n > 1 ? 1 : 0, _ => n - 1 };
    return Padding(
      padding: EdgeInsets.only(left: width * 0.3),
      child: _depthRow(
        pass,
        q,
        cross: CrossAxisAlignment.end,
        [
          for (final (i, t) in m.tiles.indexed)
            if (closed && n == 4 && (i == 0 || i == 3))
              _back(width, pass: pass, q: q)
            else
              Padding(
                padding: _alongPad(i == lay ? 1.4 * width : width, width, q, width * 0.06),
                child: _piece(
                  () => i == lay
                      ? RotatedBox(quarterTurns: 1, child: TileView(t.tile, red: t.red, width: width))
                      : TileView(t.tile, red: t.red, width: width),
                  i == lay ? 1.4 * width : width,
                  i == lay ? width : 1.4 * width,
                  width,
                  pass,
                  q: q,
                ),
              ),
        ],
      ),
    );
  }

  /// 다른 자리의 가장자리 띠(아래 자리 기준으로 그리고 밖에서 돌린다). 손패는 뒷면, 끝 공개 손패가 있으면 앞면.
  /// 입체 탁자면 [q] = 띠를 돌린 횟수(두께 면 방향), 두께 층 · 앞면 층 두 겹.
  /// 22절: 입체 탁자는 띠(손패 + 울기)를 가운데 쪽으로 [kStandInset]w 들여 그린다 — 세운 패 윗면이 사람 쪽(테 쪽)으로
  /// 기울어 보이므로, 들이지 않으면 패가 테 위에 선 것처럼 보임. 경기 구역 가장자리 안쪽 빈 펠트(강 셋째 줄 밖)로 들어간다.
  /// Transform 이 아닌 FractionalTranslation 이라 세운 패가 탁자 평면(원근 Transform)을 그대로 찾는다.
  Widget _sideStrip(int seat, double w, double length, {int q = 0}) {
    final strip = _layered((pass) => _sideStripPass(seat, w, length, pass, q));
    // 23절: 맞은편(q 2)은 들이지 않는다 — 벌어진 맞은편 강 셋째 줄이 경기 구역 끝까지 오므로.
    return tilted && q.isOdd
        ? FractionalTranslation(translation: const Offset(0, -kStandInset / _strip), child: strip)
        : strip;
  }

  Widget _sideStripPass(int seat, double w, double length, _Pass pass, int q) {
    // 22절: 입체 탁자는 울기 · 공개 손패(눕힌 패)도 세운 패에 가깝게 키운다(띠 깊이 1.1w 안 — 눕힌 깊이 1.4 × 0.76 = 1.06w).
    final tw = (tilted ? kStandLaidWidth : 0.62) * w;
    final melds = _meldsOf(seat);
    final r = paifu.result;
    final open = state.finished && r != null && r.winner == seat && seat != paifu.hero ? r.hand : null;
    final count = 13 - 3 * melds.length;
    // 입체 탁자(16절 3 · 22절): 손패는 세운 패 상자(앞면 층) + 바닥 그림자(두께 층). 장수는 눕힌 패와 같고, 크기는 강 패와
    // 거의 같게(kStandWidth) — 띠 깊이(1.1w) 안에 두께 0.8 로 선다. 맞은편(q 2)은 그리는 순서로 이웃과 앞뒤를 못 맞추므로
    // 줄 양 끝 패만 끝 옆면을 그린다.
    final sw = kStandWidth * w;
    // 좌우 줄은 깊이 방향이라 줄 방향 길이를 늘린다(kStandDepthStretch — 강 패 앞면 늘림과 같은 생각).
    final sl = q == 2 ? sw : sw * kStandDepthStretch;
    Widget backTile(int i) => switch (pass) {
          _Pass.faces => Padding(
              padding: EdgeInsets.only(right: sw * kStandGap),
              child: StandingTileBack(
                width: sw,
                length: sl,
                slot: _strip * w,
                quarterTurns: q,
                endLo: q != 2 || i == 0,
                endHi: q != 2 || i == count - 1,
              ),
            ),
          _Pass.slabs => Padding(
              padding: EdgeInsets.only(right: sw * kStandGap),
              child: StandingTileShadow(width: sw, length: sl, slot: _strip * w, quarterTurns: q),
            ),
          _ => _back(tw, pass: pass, q: q),
        };
    final hand = <Widget>[
      if (open != null)
        for (final t in open)
          Padding(
            padding: _alongPad(tw, tw, q, tw * 0.06),
            child: _piece(() => TileView(t.tile, red: t.red, width: tw), tw, 1.4 * tw, tw, pass, q: q),
          )
      else
        for (var i = 0; i < count; i++) backTile(i),
    ];
    // 오른쪽 자리(q 3)는 띠의 오른쪽이 화면 먼 쪽이라, 먼 패부터 그리게 같은 배치를 거꾸로 깐다(오른→왼 + 순서 뒤집기).
    // 22절: 입체 탁자의 좌우 자리는 손패 + 울기를 띠의 먼 쪽 끝에 붙인다(세운 패가 커져 가까운 끝이 화면 밖으로 잘리지 않게,
    // 참고 화면처럼 줄이 탁자 먼 쪽에 놓임). 맞은편 · 평면은 지금대로 가운데.
    final handRow = _depthRow(pass, q, hand);
    // 23절: 손패와 울기 사이 — 울기 앞면을 늘린 만큼 · 세운 패가 먼 쪽(오른쪽 자리는 울기 쪽)으로 기울어 보이는 만큼 띄운다.
    final meldWs = [
      if (tilted && melds.isNotEmpty) SizedBox(width: (q == 3 ? kStandMeldGapFar : kStandMeldGap) * w),
      for (final m in melds) _meld(m, seat, tw, pass: pass, q: q),
    ];
    return SizedBox(
      width: length,
      height: 1.1 * w,
      child: _depthRow(
        pass,
        q,
        size: MainAxisSize.max,
        switch (q) {
          // 23절: 먼 끝은 [kStandFarGap]w 띄운다 — 먼 세운 패가 맞은편 띠의 울기 쪽으로 기울어 보여 가리지 않게.
          1 when tilted => [SizedBox(width: kStandFarGap * w), handRow, ...meldWs, const Spacer()],
          // 오른쪽 자리는 먼 끝이 울기(눕힌 패)면 띄우지 않는다(가까운 끝이 화면 밖으로 밀리지 않게).
          3 when tilted => [const Spacer(), handRow, ...meldWs, if (melds.isEmpty) SizedBox(width: kStandFarGap * w)],
          // 맞은편은 울기가 많으면 손패가 오른쪽(화면) 모서리로 밀려 오른쪽 자리 울기를 가리므로 그쪽 끝도 띄운다.
          2 when tilted => [SizedBox(width: kStandFarGap * w), Expanded(child: Center(child: handRow)), ...meldWs],
          _ => [Expanded(child: Center(child: handRow)), ...meldWs],
        },
      ),
    );
  }

  /// 최선 보기 막대 하나(3-9): 위에서부터 ★ · "버림" 표시, 유효패 수, 막대(샹텐이 뒤로 가면 회색 점). 폭은 패 한 장.
  Widget _bar(HandBar h, double w, double tw, double barH) {
    final Color color;
    if (h.best) {
      color = const Color(0xFF2E7D32);
    } else if (h.actual) {
      color = lastGrade != null ? gradeColors(lastGrade!).$1 : const Color(0xFFB0BEC5);
    } else {
      color = const Color(0xFF9E9E9E);
    }
    final labelH = 0.42 * w;
    final labels = [if (h.best) '★', if (h.actual) '버림'];
    final maxBar = barH - 3 * labelH - 0.1 * w;
    final selected = selectedBar == h.tile;
    Widget label(String s, {Color c = Colors.white}) => SizedBox(
          width: tw,
          height: labelH,
          child: FittedBox(
            fit: BoxFit.scaleDown,
            child: Text(s, style: TextStyle(fontSize: 0.36 * w, height: 1.1, fontWeight: FontWeight.w800, color: c)),
          ),
        );
    return GestureDetector(
      key: ValueKey('paifu-bar-${h.tile}'),
      behavior: HitTestBehavior.opaque,
      onTap: onBarTap == null ? null : () => onBarTap!(h.tile),
      child: SizedBox(
        width: tw,
        height: barH,
        child: Column(
          mainAxisAlignment: MainAxisAlignment.end,
          children: [
            for (final l in labels) label(l, c: l == '★' ? const Color(0xFF9CE59F) : Colors.white),
            if (h.backward)
              Container(
                width: 0.32 * w,
                height: 0.32 * w,
                margin: EdgeInsets.only(bottom: 0.1 * w),
                decoration: const BoxDecoration(color: Color(0xFF9E9E9E), shape: BoxShape.circle),
              )
            else ...[
              label('${h.total}'),
              Container(
                width: tw * 0.72,
                height: (h.frac * maxBar).clamp(0.08 * w, maxBar),
                decoration: BoxDecoration(
                  color: color,
                  borderRadius: BorderRadius.vertical(top: Radius.circular(0.1 * w)),
                  border: selected ? Border.all(color: kioskGold, width: 0.08 * w) : null,
                ),
              ),
            ],
          ],
        ),
      ),
    );
  }

  /// hero 손패(앞면, 크게). 뽑은 패는 오른쪽에 떼어 둔다. 손패를 모르는 걸음은 뒷면.
  /// [before] 가 있으면(최선 보기) 버리기 전 줄을 그리고, 버린 패는 제자리에 흐리게, 같은 종류의 맨 오른쪽 패 위에 막대.
  Widget _heroStrip(double w) {
    final tw = 1.38 * w;
    final seat = paifu.hero;
    final melds = _meldsOf(seat);
    final hand = state.heroHand;
    final r = paifu.result;
    final won = state.finished && r != null && r.winner == seat ? r.winTile : null;
    final b = before;
    final barMap = b == null ? null : bars;
    final mk = b == null || barMap != null ? null : marks;
    final barH = barMap != null ? 2.6 * w : (mk != null ? 0.9 * w : 0.0);
    // 입체 탁자: 세운 패마다 아래 두께 면 · 그림자(버려서 흐리게 둔 패는 없이).
    final hp = tilted ? _Pass.hand : _Pass.flat;
    Widget stand(Widget tile) => _piece(() => tile, tw, 1.4 * tw, tw, hp);
    Widget face(PaifuTile t, {bool mark = false, bool ghost = false}) => Padding(
          padding: EdgeInsets.only(right: tw * 0.05),
          child: ghost
              ? TileView(t.tile, red: t.red, width: tw, dimmed: true)
              : mark
                  ? stand(_glow(TileView(t.tile, red: t.red, width: tw, highlighted: true), tw * 0.6))
                  : stand(TileView(t.tile, red: t.red, width: tw)),
        );
    // 막대 칸 + 패. 막대는 그 종류의 맨 오른쪽 패 위에만([barKind] 가 null 이면 빈 칸).
    Widget slot(Widget tile, int? barKind) {
      final h = barKind == null ? null : barMap?[barKind];
      return Column(
        mainAxisSize: MainAxisSize.min,
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          SizedBox(width: tw, height: barH, child: h == null ? null : _bar(h, w, tw, barH)),
          tile,
        ],
      );
    }

    final List<Widget> tiles;
    if (b != null && mk != null) {
      // 14절 2: 버리기 전 줄 그대로(흐림 없음), 내 버림 오류색 테두리 + "나", Mortal 이 고른 패 "AI"(primary).
      final all = b.all;
      Widget tag(String s, Color bg, Color fg, Key key) => Container(
            key: key,
            margin: EdgeInsets.symmetric(horizontal: 0.04 * w),
            padding: EdgeInsets.symmetric(horizontal: 0.14 * w),
            decoration: BoxDecoration(color: bg, borderRadius: BorderRadius.circular(0.15 * w)),
            child: Text(s, style: TextStyle(fontSize: 0.5 * w, height: 1.2, fontWeight: FontWeight.w800, color: fg)),
          );
      Widget cell(int i) {
        final t = all[i];
        final isMine = i == mk.mine, isAi = i == mk.ai;
        Widget tile = TileView(t.tile, red: t.red, width: tw);
        if (isMine) {
          tile = DecoratedBox(
            position: DecorationPosition.foreground,
            decoration: BoxDecoration(
              border: Border.all(color: markColors.$1, width: 0.12 * w),
              borderRadius: BorderRadius.circular(0.12 * w),
            ),
            child: tile,
          );
        }
        tile = stand(tile);
        return Padding(
          key: ValueKey('paifu-hand-cell-$i'),
          padding: EdgeInsets.only(right: tw * 0.05),
          child: Column(
            mainAxisSize: MainAxisSize.min,
            children: [
              SizedBox(
                width: tw,
                height: barH,
                child: isMine || isAi
                    ? FittedBox(
                        fit: BoxFit.scaleDown,
                        alignment: Alignment.bottomCenter,
                        child: Row(
                          mainAxisSize: MainAxisSize.min,
                          children: [
                            if (isMine) tag('나', markColors.$1, markColors.$2, const ValueKey('paifu-hand-tag-me')),
                            if (isAi) tag('AI', markColors.$3, markColors.$4, const ValueKey('paifu-hand-tag-ai')),
                          ],
                        ),
                      )
                    : null,
              ),
              tile,
            ],
          ),
        );
      }

      tiles = [
        for (var i = 0; i < b.row.length; i++) cell(i),
        if (b.drawn != null) ...[SizedBox(width: tw * 0.35), cell(b.row.length)],
      ];
    } else if (b != null) {
      final all = b.all;
      final rightmost = <int, int>{for (final (i, t) in all.indexed) t.tile: i};
      tiles = [
        for (final (i, t) in b.row.indexed) slot(face(t, ghost: b.ghost == i), rightmost[t.tile] == i ? t.tile : null),
        if (b.drawn != null) ...[
          SizedBox(width: tw * 0.35),
          slot(
            face(b.drawn!, mark: b.ghost != -1, ghost: b.ghost == -1),
            rightmost[b.drawn!.tile] == b.row.length ? b.drawn!.tile : null,
          ),
        ],
      ];
    } else {
      tiles = _heroTiles(w, tw, hand, melds, won, face);
    }
    return SizedBox(
      height: 2.2 * w + barH,
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.end,
        children: [
          Expanded(
            child: Stack(
              alignment: Alignment.bottomCenter,
              children: [
                if (barMap != null)
                  Positioned(
                    top: 0,
                    left: 0,
                    right: 0,
                    height: barH,
                    child: DecoratedBox(
                      decoration: BoxDecoration(
                        color: const Color(0xC0000000),
                        borderRadius: BorderRadius.circular(0.3 * w),
                      ),
                    ),
                  ),
                Row(
                  key: const ValueKey('paifu-hero-hand'),
                  mainAxisSize: MainAxisSize.min,
                  crossAxisAlignment: CrossAxisAlignment.end,
                  children: tiles,
                ),
                if (b == null && hand == null && paifu.hasHeroHands)
                  Positioned(
                    bottom: tw * 0.5,
                    child: Container(
                      padding: EdgeInsets.symmetric(horizontal: 0.3 * w, vertical: 0.08 * w),
                      decoration: BoxDecoration(color: const Color(0xCC000000), borderRadius: BorderRadius.circular(0.2 * w)),
                      child: Text(
                        '이 순의 손패는 기록에 없습니다',
                        style: TextStyle(fontSize: 0.4 * w, color: Colors.white),
                      ),
                    ),
                  ),
              ],
            ),
          ),
          for (final m in melds) _meld(m, seat, 1.05 * w, pass: hp),
        ],
      ),
    );
  }

  /// 평소의 hero 손패 줄(앞면 · 헤아린 손패 · 뒷면 + 뽑은 패 · 화료패).
  List<Widget> _heroTiles(double w, double tw, List<PaifuTile>? hand, List<PaifuMeld> melds, PaifuTile? won,
      Widget Function(PaifuTile t, {bool mark, bool ghost}) face) {
    return <Widget>[
      if (hand != null)
        for (final t in hand) face(t)
      else if (heroView != null) ...[
        // 어느 뽑기 순서로 봐도 있는 패는 앞면, 그 순에 안 정해지는 패는 뒷면.
        for (final t in heroView!.known) face(t),
        for (var i = 0; i < heroView!.unknown; i++) _back(tw, pass: tilted ? _Pass.hand : _Pass.flat),
      ] else
        for (var i = 0; i < 13 - 3 * melds.length; i++) _back(tw, pass: tilted ? _Pass.hand : _Pass.flat),
      if (state.hasDrawn || won != null) SizedBox(width: tw * 0.35),
      if (won != null)
        face(won, mark: true)
      else if (state.hasDrawn)
        state.drawn != null ? face(state.drawn!, mark: true) : _back(tw, pass: tilted ? _Pass.hand : _Pass.flat),
    ];
  }
}

/// 한 대국에 적힌 패보(국 단위) 목록. 고르면 재생 화면.
class PaifuListScreen extends StatefulWidget {
  final String gameId;
  final String title;
  const PaifuListScreen({super.key, required this.gameId, this.title = '패보'});

  @override
  State<PaifuListScreen> createState() => _PaifuListScreenState();
}

class _PaifuListScreenState extends State<PaifuListScreen> {
  late Future<List<Paifu>> _list = PaifuStore.list(widget.gameId);

  /// 재생 화면에서 손패를 복원 · 되돌렸을 수 있어 돌아오면 다시 읽는다.
  void _reload() => setState(() => _list = PaifuStore.list(widget.gameId));

  @override
  Widget build(BuildContext context) {
    return kioskWrap(
      context,
      Scaffold(
        appBar: AppBar(title: Text(widget.title)),
        body: kioskPage(
          context,
          FutureBuilder<List<Paifu>>(
            future: _list,
            builder: (context, snap) {
              final list = snap.data;
              if (list == null) return const Center(child: CircularProgressIndicator());
              if (list.isEmpty) {
                return const Center(
                  child: Padding(
                    padding: EdgeInsets.all(24),
                    child: Text('이 대국에는 적힌 패보가 없습니다\n(테이블 화면 더보기 → "패보: 버림 기록" 을 켜고 둔 판만 남습니다)', textAlign: TextAlign.center),
                  ),
                );
              }
              return ListView.separated(
                itemCount: list.length,
                separatorBuilder: (_, _) => const Divider(height: 1),
                // 저장 대국의 패보는 한 반장 — 국 ◀ ▶ 로 앞뒤 국(21절 1).
                itemBuilder: (context, i) => _PaifuTile(list[i], gameId: widget.gameId, onReturn: _reload, siblings: list),
              );
            },
          ),
        ),
      ),
    );
  }
}

/// 목록의 한 줄: 제목, 버림 수 · 결과 · 손패 기록이 있는지. 누르면 재생 화면.
class _PaifuTile extends StatelessWidget {
  final Paifu p;

  /// 기기에 저장된 패보면 그 대국(재생 화면에 넘겨 손패 복원을 낸다). 예시는 null.
  final String? gameId;
  final VoidCallback? onReturn;

  /// 같은 반장 패보(국 순서) — 재생 · 복기 화면의 국 ◀ ▶(21절 1).
  final List<Paifu>? siblings;
  const _PaifuTile(this.p, {this.gameId, this.onReturn, this.siblings});

  @override
  Widget build(BuildContext context) {
    final r = p.result;
    final discards = p.events.where((e) => e.type == PaifuEventType.discard).length;
    String who(int? seat) => seat == null || p.names[seat].isEmpty ? '' : ' ${p.names[seat]}';
    final end = r == null
        ? '결과 기록 없음'
        : switch (r.type) {
            'ron' => '론${who(r.winner)}',
            'tsumo' => '쯔모${who(r.winner)}',
            _ => '유국',
          };
    return ListTile(
      leading: const Icon(Icons.slideshow),
      title: Text(p.title.isNotEmpty ? p.title : p.round),
      subtitle: Text('버림 $discards장 · $end · ${p.hasHeroHands ? (p.handSource == 'claude_api' ? '손패 복원함' : '손패 있음') : '버림만'}'),
      onTap: () async {
        await Navigator.of(context)
            .push(MaterialPageRoute(builder: (_) => PaifuScreen(paifu: p, gameId: gameId, siblings: siblings)));
        onReturn?.call();
      },
    );
  }
}

/// 앱에 묶어 둔 패보 예시(assets/paifu/*.json · assets/paifu_h3/*.json) 목록.
class PaifuAssetListScreen extends StatefulWidget {
  const PaifuAssetListScreen({super.key});

  /// 패보 예시를 담은 묶음 폴더. 경로 순으로 읽으므로 2반장(assets/paifu/) 뒤에 3반장(assets/paifu_h3/, 11-23 헤드 녹화로 복구).
  static const folders = ['assets/paifu/', 'assets/paifu_h3/'];

  /// 예시 패보의 반장 묶음: 3반장(h3_ 로 시작하는 id)과 그 밖(2반장).
  static String groupOf(Paifu p) => p.id.startsWith('h3_') ? 'h3' : 'h2';

  /// 묶음에 든 패보를 경로 순으로 읽는다. 못 읽는 파일은 건너뛴다.
  /// 같은 제목의 패보가 여럿이고 그중 손패가 있는 판이 있으면 손패 없는(버림만) 판은 뺀다
  /// — 옛 버림만 3반장 동1국(r20_143236)이 손패까지 복구한 판에 가려진다.
  static Future<List<Paifu>> load({AssetBundle? bundle}) async {
    final b = bundle ?? rootBundle;
    final manifest = await AssetManifest.loadFromAssetBundle(b);
    final paths = [
      for (final a in manifest.listAssets())
        if (a.endsWith('.json') && folders.any(a.startsWith)) a,
    ]..sort();
    final out = <Paifu>[];
    for (final a in paths) {
      try {
        out.add(await PaifuAssetScreen.load(a, bundle: b));
      } catch (_) {}
    }
    final withHands = {
      for (final p in out)
        if (p.title.isNotEmpty && p.hasHeroHands) p.title,
    };
    return [
      for (final p in out)
        if (p.hasHeroHands || !withHands.contains(p.title)) p,
    ];
  }

  @override
  State<PaifuAssetListScreen> createState() => _PaifuAssetListScreenState();
}

class _PaifuAssetListScreenState extends State<PaifuAssetListScreen> {
  late final Future<List<Paifu>> _list = PaifuAssetListScreen.load();

  @override
  Widget build(BuildContext context) {
    return kioskWrap(
      context,
      Scaffold(
        appBar: AppBar(title: const Text('패보 예시')),
        body: kioskPage(
          context,
          FutureBuilder<List<Paifu>>(
            future: _list,
            builder: (context, snap) {
              final list = snap.data;
              if (list == null) return const Center(child: CircularProgressIndicator());
              if (list.isEmpty) return const Center(child: Text('묶어 둔 패보가 없습니다'));
              return ListView.separated(
                itemCount: list.length,
                separatorBuilder: (_, _) => const Divider(height: 1),
                // 예시 묶음은 폴더가 반장 하나(2반장 assets/paifu · 3반장 assets/paifu_h3, id 앞머리 h3_) — 같은 묶음끼리 국 ◀ ▶.
                itemBuilder: (context, i) => _PaifuTile(list[i],
                    siblings: [for (final q in list) if (PaifuAssetListScreen.groupOf(q) == PaifuAssetListScreen.groupOf(list[i])) q]),
              );
            },
          ),
        ),
      ),
    );
  }
}
