import 'dart:math' as math;
import 'dart:typed_data';
import 'dart:ui' as ui;

import 'package:flutter/material.dart';
import 'package:flutter/rendering.dart';
import 'package:shared_preferences/shared_preferences.dart';

// 패보 탁자 입체(원근) 보기 — 설계서 docs/mortal_review_design_1201.md 15 · 16절.
// 탁자 평면(강 · 울기 · 리치봉 · 가운데 판 정보 · 남의 손패)을 아래 가장자리를 축으로 화면 안쪽으로 눕히고, 패에는 가까운
// 쪽 두께 면(흰 몸통 + 금색 뒷면 두 겹) · 위쪽 빛 · 부드러운 그림자를 붙인다. 남의 손패는 세운 뒷면, hero 손패는 원근 밖에서
// 세운 모양. 그림 파일 없이 그라데이션 · 그림자 · CustomPainter 로만 그린다. 값은 여기 상수만 바꾸면 된다.

/// 탁자 기울기(도). 0 이면 위에서 똑바로 내려다봄, 클수록 비스듬히. 패가 읽히는 범위 약 30 ~ 42°(19절: 낮은 카메라로 40).
const double kTableTiltDeg = 40;

/// 카메라 거리(탁자 평면 높이의 몇 배). 작을수록 원근이 세다(먼 쪽이 더 작아짐). 1.15 면 탁자 먼 가장자리가 가까운 쪽의 약 0.64배,
/// 경기 구역(가운데 정사각형)은 약 0.68배(19절: 참고 화면 경기 구역 0.67 에 맞춤).
const double kTableCameraDist = 1.15;

/// 탁자 위(눕힌) 패의 두께 면 — 패 너비의 몇 배(눕힌 평면 위 길이, 화면에서는 기울기만큼 줄어 보임).
/// 18절: 참고 화면(두께 면 / 앞면 높이 약 0.2 ~ 0.28)에 맞춰 0.22 → 0.36.
const double kTableTileDepth = 0.36;

/// 18절: 탁자 위 패 앞면 세움 — 탁자를 눕히면 앞면도 세로로 눌리므로(가까운 쪽 약 0.72배), 패마다 놓인 자리의 가까운
/// 가장자리를 축으로 먼 쪽으로 이만큼 늘려 그린다(자리 · 겹침 순서 · 두께 면 자리는 그대로, 먼 쪽 이웃 패 아래쪽을 살짝 덮음).
const double kTableFaceStretch = 1.36; // 19절: 40° · 카메라 1.15 로 더 눕혀 1.18 → 1.36

/// [kTableFaceStretch] 로 늘이는 변환(층 좌표에서 화면 아래 = [down] 쪽 가장자리가 축).
Matrix4 tableFaceStretch(Offset down, {double s = kTableFaceStretch}) =>
    down.dy != 0 ? Matrix4.diagonal3Values(1, s, 1) : Matrix4.diagonal3Values(s, 1, 1);

/// hero 손패(세운 패)의 아래 두께 면 — 패 너비의 몇 배(가운데 도라 · 오른쪽 칸 패).
const double kHandTileDepth = 0.13;

/// 19절: hero 손패(세운 패)의 윗면 두께 — 패 너비의 몇 배(위에서 살짝 내려다본 윗면).
const double kHandTopDepth = 0.09;

/// 남의 손패(세운 뒷면) — 세운 높이 · 두께(패 너비 배수).
const double kStandHeight = 1.3;
const double kStandThick = 0.72;

/// 패 옆면: 몸통(앞면 쪽, 밝은 · 그늘)과 뒷면 층(금색 밝은 · 그늘). 앱의 패 그림(크림색 몸통) · 패 뒷면 금색을 따른다.
const Color kTileSideBody = Color(0xFFEFE8DA);
const Color kTileSideBodyShade = Color(0xFFCFC4AF);
const Color kTileBackLight = Color(0xFFE6B24C);
const Color kTileBackShade = Color(0xFFA9791F);

/// 탁자 둘레(어두운 가죽 · 나무 느낌 — 앱 화면 갈색 계열)와 모서리 빛.
const Color kRimTop = Color(0xFF3B2E24);
const Color kRimDeep = Color(0xFF1E1712);
const Color kRimEdge = Color(0x66E2C178);

/// 원근 행렬. [Transform] 의 alignment 를 [Alignment.bottomCenter] 로 두면 아래 가장자리는 그대로이고 위로 갈수록
/// 화면 안쪽으로 멀어진다. [height] = 눕히기 전 평면 높이(원근 세기를 크기와 상관없이 같게).
Matrix4 tableTiltMatrix(double height, {double deg = kTableTiltDeg, double dist = kTableCameraDist}) {
  final a = deg * math.pi / 180;
  return Matrix4.identity()
    ..setEntry(3, 2, 1 / (dist * height))
    ..rotateX(-a);
}

/// 눕힌 평면이 화면에서 차지하는 높이 / 눕히기 전 높이(아래 가장자리 축).
double tableTiltHeightFactor({double deg = kTableTiltDeg, double dist = kTableCameraDist}) {
  final a = deg * math.pi / 180;
  return math.cos(a) / (1 + math.sin(a) / dist);
}

/// 먼 가장자리 너비 / 가까운 가장자리 너비.
double tableTiltFarScale({double deg = kTableTiltDeg, double dist = kTableCameraDist}) =>
    1 / (1 + math.sin(deg * math.pi / 180) / dist);

/// 둘레가 [quarterTurns] 번(시계 방향) 돌아간 층 안에서, 화면 방향 [v] 가 가리키는 층 좌표 방향.
Offset tiltScreenIn(int quarterTurns, Offset v) {
  var o = v;
  for (var i = 0; i < quarterTurns % 4; i++) {
    o = Offset(o.dy, -o.dx); // 시계 방향 90° 의 거꾸로
  }
  return o;
}

/// 둘레가 [quarterTurns] 번 돌아간 층 안에서 화면의 "아래(가까운 쪽)" 방향(층 좌표 단위 벡터).
Offset tiltDownIn(int quarterTurns) => tiltScreenIn(quarterTurns, const Offset(0, 1));

/// 빛은 화면 왼쪽 위(먼 쪽)에서 — 그림자는 오른쪽 아래로.
const Offset _shadowDir = Offset(0.38, 1);

/// 패 한 장 자리([width] × [height])의 두께 면 + 바닥 그림자. 패 그림 아래에 깔아 [down] 쪽으로 [depth] 만큼 밀어
/// 그리므로 패 그림 밖으로 [depth] 만큼만 보인다(배치 크기는 패 그대로). 보이는 띠는 두 겹: 앞면 쪽 흰 몸통, 바닥 쪽 금색 뒷면 층.
class TileSlab extends StatelessWidget {
  final double width;
  final double height;
  final double depth;

  /// 층 좌표에서 화면 아래 방향(두께 면 쪽).
  final Offset down;

  /// 층이 돈 횟수(그림자 방향을 화면 기준으로 맞춤).
  final int quarterTurns;
  final double radius;

  const TileSlab({
    super.key,
    required this.width,
    required this.height,
    required this.depth,
    required this.down,
    this.quarterTurns = 0,
    required this.radius,
  });

  @override
  Widget build(BuildContext context) {
    final len = down.dy != 0 ? height : width;
    final f = (depth / len).clamp(0.0, 1.0);
    // 상자 [0, len] 이 depth 만큼 밀려 그려지고, 패 그림 밖으로 보이는 것은 마지막 f 몫.
    final s0 = 1 - f, s1 = 1 - 0.42 * f;
    final sh = tiltScreenIn(quarterTurns, _shadowDir);
    return IgnorePointer(
      child: Transform.translate(
        offset: down * depth,
        child: Container(
          width: width,
          height: height,
          decoration: BoxDecoration(
            borderRadius: BorderRadius.circular(radius),
            gradient: LinearGradient(
              begin: Alignment(-down.dx, -down.dy),
              end: Alignment(down.dx, down.dy),
              colors: const [kTileSideBody, kTileSideBody, kTileSideBodyShade, kTileBackLight, kTileBackShade],
              stops: [0, s0, s1, s1, 1],
            ),
            boxShadow: [
              // 붙은 짙은 그림자 + 넓게 퍼지는 옅은 그림자(한쪽 방향).
              BoxShadow(color: const Color(0x52000000), blurRadius: depth * 0.9, offset: sh * depth * 0.45),
              BoxShadow(color: const Color(0x30000000), blurRadius: depth * 3.2, offset: sh * depth * 1.4),
            ],
          ),
        ),
      ),
    );
  }
}

/// 패 앞면 위에 얹는 빛: 먼 쪽(위)에서 옅은 흰 빛, 가장자리 그늘. 패 그림 위젯을 감싼다(배치 크기 그대로, 누르기 그대로).
class TileGloss extends StatelessWidget {
  final Widget child;
  final double radius;

  /// 층 좌표에서 화면 아래 방향.
  final Offset down;

  const TileGloss({super.key, required this.child, required this.radius, this.down = const Offset(0, 1)});

  @override
  Widget build(BuildContext context) {
    return DecoratedBox(
      position: DecorationPosition.foreground,
      decoration: BoxDecoration(
        borderRadius: BorderRadius.circular(radius),
        border: Border.all(color: const Color(0x2E5A4A30), width: radius * 0.22),
        gradient: LinearGradient(
          begin: Alignment(-down.dx, -down.dy),
          end: Alignment(down.dx, down.dy),
          colors: const [Color(0x47FFFFFF), Color(0x00FFFFFF), Color(0x00000000), Color(0x1A000000)],
          stops: const [0, 0.38, 0.72, 1],
        ),
      ),
      child: child,
    );
  }
}

/// 남의 손패 한 장: 탁자 위에 세운 패를 가운데 쪽에서 본 모양 — 금색 뒷면(세운 면) + 위 면(금색 뒷면 층 + 흰 몸통) + 카메라 쪽
/// 옆면. 층 좌표에서 아래(+y)가 그 자리 사람 쪽, 위(-y)가 탁자 가운데 쪽. 배치 크기는 [width] × [slot](눕힌 패 자리 그대로).
///
/// Flutter 의 Transform 은 겹친 3D 회전을 평면으로 눌러 버리므로, 세운 면을 탁자 평면 위에 "카메라에서 본 그림자"로 바꿔
/// 그린다: 높이 z 인 점은 카메라 발밑 점에서 멀어지는 쪽으로 z / (카메라 높이 − z) 배만큼 밀린 탁자 위 점과 화면에서 같은
/// 자리다(중심 투영). 그래서 탁자 원근 행렬을 지나면 실제로 세운 패처럼 보인다. 카메라 자리는 [tableTiltMatrix] 와 같은 값에서
/// 셈하고, 그리는 순간 이 패가 탁자 평면(원근 Transform 의 자식) 안 어디 있는지 물어 맞춘다.
class StandingTileBack extends LeafRenderObjectWidget {
  final double width;
  final double slot;

  /// 옆면을 그릴지(맞은편 자리는 이웃 패에 가려 그리는 순서가 어긋나므로 끔).
  final bool sides;

  const StandingTileBack({super.key, required this.width, required this.slot, this.sides = true});

  @override
  RenderObject createRenderObject(BuildContext context) => RenderStandingBack(width, slot, sides);

  @override
  void updateRenderObject(BuildContext context, RenderStandingBack renderObject) {
    renderObject
      ..tw = width
      ..slot = slot
      ..sides = sides;
  }
}

class RenderStandingBack extends RenderBox {
  double _tw;
  double _slot;
  bool _sides;
  RenderStandingBack(this._tw, this._slot, this._sides);

  set tw(double v) {
    if (v == _tw) return;
    _tw = v;
    markNeedsLayout();
  }

  set slot(double v) {
    if (v == _slot) return;
    _slot = v;
    markNeedsLayout();
  }

  set sides(bool v) {
    if (v == _sides) return;
    _sides = v;
    markNeedsPaint();
  }

  @override
  void performLayout() => size = constraints.constrain(Size(_tw, _slot));

  @override
  bool hitTestSelf(Offset position) => false;

  /// 탁자 평면(원근 Transform 의 자식) 상자. 없으면(평면 화면 · 시험 밖) null.
  RenderBox? _plane() {
    RenderObject? child = this;
    var p = parent;
    while (p != null) {
      if (p is RenderTransform) return child is RenderBox ? child : null;
      child = p;
      p = p.parent;
    }
    return null;
  }

  @override
  void paint(PaintingContext context, Offset offset) {
    final plane = _plane();
    final h = _tw * kStandHeight, t = _tw * kStandThick;
    final hinge = (_slot - t) / 2;
    // 카메라 발밑 점(이 패 좌표) · 카메라 높이. 평면이 없으면 바로 앞 아래에 멀리 있는 것으로.
    var cg = Offset(_tw / 2, _slot + 1e4);
    var camH = 1e4;
    if (plane != null && plane.hasSize) {
      final ps = plane.size;
      final a = kTableTiltDeg * math.pi / 180;
      final groundPlane = Offset(ps.width / 2, ps.height + kTableCameraDist * ps.height * math.sin(a));
      camH = kTableCameraDist * ps.height * math.cos(a);
      final m = getTransformTo(plane);
      final inv = Matrix4.tryInvert(m);
      if (inv != null) cg = MatrixUtils.transformPoint(inv, groundPlane);
    }
    final k = h / (camH - h);
    Offset up(Offset p) => p + (p - cg) * k; // 높이 h 의 점이 탁자 위에서 보이는 자리
    final canvas = context.canvas;
    canvas.save();
    canvas.translate(offset.dx, offset.dy);
    final b0 = Offset(0, hinge), b1 = Offset(_tw, hinge); // 가운데 쪽 바닥 모서리
    final o0 = Offset(0, hinge + t), o1 = Offset(_tw, hinge + t); // 사람 쪽 바닥 모서리
    final p0 = up(b0), p1 = up(b1), q0 = up(o0), q1 = up(o1);
    Path quad(Offset a, Offset b, Offset c, Offset d) => Path()
      ..moveTo(a.dx, a.dy)
      ..lineTo(b.dx, b.dy)
      ..lineTo(c.dx, c.dy)
      ..lineTo(d.dx, d.dy)
      ..close();
    // 옆면(카메라 쪽 끝): 가운데 쪽 금색 층 + 사람 쪽 흰 몸통.
    if (_sides && (cg.dx < 0 || cg.dx > _tw)) {
      final x = cg.dx < 0 ? 0.0 : _tw;
      final mid = Offset(x, hinge + t * 0.42), bIn = Offset(x, hinge), bOut = Offset(x, hinge + t);
      canvas.drawPath(quad(bIn, mid, up(mid), up(bIn)), Paint()..color = kTileBackShade);
      canvas.drawPath(quad(mid, bOut, up(bOut), up(mid)), Paint()..color = kTileSideBodyShade);
    }
    // 세운 뒷면(가운데 쪽 면): 위가 밝은 금색.
    final face = quad(b0, b1, p1, p0);
    final fb = face.getBounds();
    canvas.drawPath(
      face,
      Paint()
        ..shader = ui.Gradient.linear(
          Offset(0, fb.bottom),
          Offset(0, fb.top),
          [kTileBackShade, kTileBackLight, const Color(0xFFF2C866)],
          [0, 0.55, 1],
        ),
    );
    canvas.drawPath(
      face,
      Paint()
        ..color = const Color(0x598A6A1F)
        ..style = PaintingStyle.stroke
        ..strokeWidth = _tw * 0.035,
    );
    // 위 면: 가운데 쪽 금색 뒷면 층 → 사람 쪽 흰 몸통.
    final m0 = Offset(0, hinge + t * 0.42), m1 = Offset(_tw, hinge + t * 0.42);
    canvas.drawPath(quad(p0, p1, up(m1), up(m0)), Paint()..color = kTileBackLight);
    canvas.drawPath(quad(up(m0), up(m1), q1, q0), Paint()..color = kTileSideBody);
    canvas.drawPath(
      quad(p0, p1, q1, q0),
      Paint()
        ..color = const Color(0x40FFFFFF)
        ..style = PaintingStyle.stroke
        ..strokeWidth = _tw * 0.03,
    );
    canvas.restore();
  }
}

/// 세운 패의 바닥 그림자(두께 층에 깜).
class StandingTileShadow extends StatelessWidget {
  final double width;
  final double slot;
  final int quarterTurns;

  const StandingTileShadow({super.key, required this.width, required this.slot, this.quarterTurns = 0});

  @override
  Widget build(BuildContext context) {
    final t = width * kStandThick;
    final sh = tiltScreenIn(quarterTurns, _shadowDir);
    return IgnorePointer(
      child: SizedBox(
        width: width,
        height: slot,
        child: Center(
          child: Container(
            width: width,
            height: t,
            decoration: BoxDecoration(
              borderRadius: BorderRadius.circular(width * 0.12),
              boxShadow: [
                BoxShadow(color: const Color(0x66000000), blurRadius: width * 0.25, offset: sh * width * 0.12),
                BoxShadow(color: const Color(0x2E000000), blurRadius: width * 0.9, offset: sh * width * 0.6),
              ],
            ),
          ),
        ),
      ),
    );
  }
}

/// 펠트: 가운데가 밝고 가장자리가 어두운 방사 빛 + 아주 옅은 결(점 무늬, 고정 씨앗) + 안쪽 그림자. [base] = 펠트 색.
class FeltPainter extends CustomPainter {
  final Color base;
  final double radius;

  const FeltPainter({required this.base, required this.radius});

  static Float32List? _light;
  static Float32List? _dark;

  /// 0 ~ 1 단위의 점 자리(한 번만 만듦).
  static Float32List _dots(int n, int seed) {
    final r = math.Random(seed);
    final l = Float32List(n * 2);
    for (var i = 0; i < l.length; i++) {
      l[i] = r.nextDouble();
    }
    return l;
  }

  @override
  void paint(Canvas canvas, Size size) {
    final rect = Offset.zero & size;
    final rr = RRect.fromRectAndRadius(rect, Radius.circular(radius));
    final hsl = HSLColor.fromColor(base);
    final light = hsl.withLightness((hsl.lightness + 0.07).clamp(0.0, 1.0)).toColor();
    final dark = hsl.withLightness((hsl.lightness - 0.08).clamp(0.0, 1.0)).toColor();
    canvas.drawRRect(
      rr,
      Paint()
        ..shader = ui.Gradient.radial(
          rect.center.translate(0, -size.height * 0.04),
          size.longestSide * 0.62,
          [light, base, dark],
          [0, 0.55, 1],
        ),
    );
    // 결: 밝은 점 · 어두운 점을 아주 옅게(크기에 비례한 점 굵기).
    canvas.save();
    canvas.clipRRect(rr);
    canvas.scale(size.width, size.height);
    final dot = 1.6 / size.width;
    void dots(Float32List l, Color c) {
      canvas.drawRawPoints(
        ui.PointMode.points,
        l,
        Paint()
          ..color = c
          ..strokeWidth = dot
          ..strokeCap = StrokeCap.round,
      );
    }

    dots(_light ??= _dots(2600, 7), const Color(0x0FFFFFFF));
    dots(_dark ??= _dots(2600, 11), const Color(0x14000000));
    canvas.restore();
    // 안쪽 그림자: 둘레를 따라 흐린 어두운 띠.
    final edge = size.shortestSide * 0.035;
    canvas.save();
    canvas.clipRRect(rr);
    canvas.drawRRect(
      rr.deflate(-edge * 0.2),
      Paint()
        ..color = const Color(0x8C000000)
        ..style = PaintingStyle.stroke
        ..strokeWidth = edge
        ..maskFilter = MaskFilter.blur(BlurStyle.normal, edge * 0.9),
    );
    canvas.restore();
  }

  @override
  bool shouldRepaint(FeltPainter old) => old.base != base || old.radius != radius;
}

/// "입체 탁자" 켬/끔(복기 화면 ⚙). 기기 저장소(SharedPreferences)에 둔다. 기본 켬.
class PaifuTiltStore {
  static const key = 'paifu.tiltTable';

  /// 저장값이 없을 때. 시험(test/flutter_test_config.dart)은 끔으로 넘겨 평면 기준 시험을 그대로 돌린다.
  @visibleForTesting
  static bool defaultOn = true;

  /// 마지막으로 읽거나 쓴 값(화면을 다시 열 때 첫 그림부터 맞게).
  static bool? _last;

  static bool get current => _last ?? defaultOn;

  static Future<bool> load() async {
    try {
      final p = await SharedPreferences.getInstance();
      return _last = p.getBool(key) ?? defaultOn;
    } catch (_) {
      return current;
    }
  }

  static Future<void> save(bool on) async {
    _last = on;
    try {
      final p = await SharedPreferences.getInstance();
      await p.setBool(key, on);
    } catch (_) {}
  }

  @visibleForTesting
  static void resetForTest({bool defaultOn = true}) {
    _last = null;
    PaifuTiltStore.defaultOn = defaultOn;
  }
}
