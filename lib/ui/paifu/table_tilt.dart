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

/// 남의 손패(세운 뒷면) — 세운 높이 · 두께(패 너비 배수). 22절: 실제 패(세로 : 가로 : 두께 ≈ 1.33 : 1 : 0.8).
const double kStandHeight = 1.33;
const double kStandThick = 0.8;

/// 22절: 세운 패 한 장 크기 단위(가로 너비 · 두께 · 높이의 기준) — 강 패 너비(w)의 몇 배. 좌우 줄은 줄 방향으로
/// [kStandDepthStretch] 배 늘려 줄 방향 패 간격이 강 패 간격과 거의 같다(참고 화면처럼; 전에는 0.62 라 가는 띠처럼 보임).
const double kStandWidth = 0.8;

/// 22절: 입체 탁자의 남의 울기 · 공개 손패(눕힌 패) 너비 — 강 패 너비(w)의 몇 배(평면은 0.62). 눕힌 깊이 1.4 배가 띠 깊이
/// 1.1w 안에 들게.
const double kStandLaidWidth = 0.76;

/// 22절: 좌우 줄(탁자 깊이 방향) 세운 패의 줄 방향 길이 늘림. 깊이 방향은 탁자 원근에 눌려(가까운 쪽 약 0.7배) 패가 줄 방향으로
/// 납작한 판처럼 보이므로, 18절 강 패 앞면 늘림([kTableFaceStretch])처럼 늘려 그린다(배치 간격도 같이).
const double kStandDepthStretch = 1.3;

/// 22절: 세운 패 사이 틈(패 너비 배수) — 패마다 갈려 보이게.
const double kStandGap = 0.07;

/// 22절: 남의 손패 줄을 띠 자리에서 탁자 가운데 쪽으로 들여 그리는 거리(강 패 너비 w 배수).
const double kStandInset = 0.6;

/// 23절: 남의 띠에서 세운 손패와 울기 사이(강 패 너비 w 배수). 울기 앞면을 늘린 만큼 띄우고, 오른쪽 자리(울기가 먼 쪽)는
/// 세운 패 윗면이 먼 쪽(울기 쪽)으로 기울어 보이는 만큼 더 띄운다 — 서로 가리지 않게.
const double kStandMeldGap = 0.5;
const double kStandMeldGapFar = 1.0;

/// 23절: 좌우 줄을 띠의 먼 끝에서 띄우는 거리(w 배수) — 먼 세운 패 윗면이 맞은편 띠(울기)를 가리지 않게.
const double kStandFarGap = 1.2;

/// 22절: 세운 패 윗면이 밀리는 양을 실제 투영(탁자 카메라)의 몇 배로 — 화면 가로 성분 · 세로(깊이) 성분. 탁자 카메라(19절)는
/// 낮고 가까워 그대로 세우면 패가 너무 높아 보이고(가까운 패 끝 옆면이 윗면 깊이의 1.7배) 좌우 줄 가운데 쪽 뒷면은 좁다.
/// 참고 화면은 더 높은 곳에서 넓은 화각으로 본 꼴 — 세로 0.75 · 가로 1.2 로 그 비율(가까운 패 끝 옆면 높이 / 패 간격 0.86,
/// 줄 너비 / 패 간격 1.37)에 맞춘다(시험 test/paifu_tilt_table_test.dart 22절).
const double kStandLeanX = 1.2;
const double kStandLeanY = 0.75;

/// 22절: 윗면에서 금색 뒷면 층이 차지하는 몫(가운데 쪽), 나머지는 흰 몸통.
const double kStandBackLayer = 0.36;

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

/// 남의 손패 한 장(22절): 탁자 위에 세운 패 하나를 상자(너비 [width] × 두께 [kStandThick] · 높이 [kStandHeight] 배)로 보고,
/// 카메라에서 보이는 면만 그린다 — 가운데 쪽 금색 뒷면, 윗면(가운데 쪽 금색 층 + 사람 쪽 흰 몸통), 카메라 쪽 끝 옆면.
/// 층 좌표에서 아래(+y)가 그 자리 사람 쪽, 위(-y)가 탁자 가운데 쪽, 패는 배치 상자([width] × [slot]) 가운데에 선다.
///
/// Flutter 의 Transform 은 겹친 3D 회전을 평면으로 눌러 버리므로, 세운 점을 탁자 평면 위 "카메라에서 본 그림자" 점으로 바꿔
/// 그린다: 높이 z 인 점은 카메라 발밑 점에서 멀어지는 쪽으로 z / (카메라 높이 − z) 배만큼 밀린 탁자 위 점과 화면에서 같은
/// 자리다(중심 투영). 그래서 탁자 원근 행렬을 지나면 실제로 세운 상자처럼 보인다. 카메라 자리는 [tableTiltMatrix] 와 같은 값에서
/// 셈하고, 그리는 순간 이 패가 탁자 평면(원근 Transform 의 자식) 안 어디 있는지 물어 맞춘다.
///
/// 상자 그림자 윤곽(투영한 8 꼭짓점의 볼록 껍질)을 둥근 모서리로 잘라 그 안에 면을 칠하고, 윤곽에 어두운 가는 선을 둘러
/// 이웃 패와 갈리게 한다. 빛은 왼쪽 위(윗면 가장 밝음, 옆면 어둡게). 이웃 패와의 앞뒤는 그리는 순서(먼 패 먼저)로 맞추고,
/// 순서를 못 맞추는 맞은편 줄은 이웃이 있는 쪽 끝 옆면을 그리지 않는다([endLo] · [endHi]).
class StandingTileBack extends LeafRenderObjectWidget {
  /// 패 크기 단위(가로 너비) — 두께 · 높이 · 모서리가 이것의 배수.
  final double width;

  /// 줄 방향 길이(배치 너비). 좌우 줄은 깊이 방향이라 탁자 원근에 눌려 보이므로 [kStandDepthStretch] 배로 늘려 준다
  /// (18절 강 패 앞면 늘림과 같은 생각). 없으면 [width].
  final double? length;
  final double slot;

  /// 층이 시계 방향으로 돈 횟수(면 밝기를 화면 빛 방향에 맞춤).
  final int quarterTurns;

  /// 층 좌표 왼쪽(x = 0) · 오른쪽(x = [width]) 끝 옆면을 그려도 되는지(그 쪽 이웃 패가 나중에 그려지거나 없을 때).
  final bool endLo;
  final bool endHi;

  const StandingTileBack({
    super.key,
    required this.width,
    this.length,
    required this.slot,
    this.quarterTurns = 0,
    this.endLo = true,
    this.endHi = true,
  });

  @override
  RenderObject createRenderObject(BuildContext context) =>
      RenderStandingBack(width, length ?? width, slot, quarterTurns, endLo, endHi);

  @override
  void updateRenderObject(BuildContext context, RenderStandingBack renderObject) {
    renderObject
      ..tw = width
      ..len = length ?? width
      ..slot = slot
      ..quarterTurns = quarterTurns
      ..endLo = endLo
      ..endHi = endHi;
  }
}

/// 층 좌표 방향 [v] 가 [q] 번 시계 방향으로 돈 화면에서 가리키는 방향([tiltScreenIn] 의 거꾸로).
Offset _toScreen(int q, Offset v) {
  var o = v;
  for (var i = 0; i < q % 4; i++) {
    o = Offset(-o.dy, o.dx);
  }
  return o;
}

/// 볼록 껍질(시계 · 반시계 상관없이 한 바퀴).
List<Offset> _hull(List<Offset> pts) {
  final p = [...pts]..sort((a, b) => a.dx != b.dx ? a.dx.compareTo(b.dx) : a.dy.compareTo(b.dy));
  double cross(Offset o, Offset a, Offset b) => (a.dx - o.dx) * (b.dy - o.dy) - (a.dy - o.dy) * (b.dx - o.dx);
  final lo = <Offset>[], hi = <Offset>[];
  for (final q in p) {
    while (lo.length >= 2 && cross(lo[lo.length - 2], lo.last, q) <= 0) {
      lo.removeLast();
    }
    lo.add(q);
  }
  for (final q in p.reversed) {
    while (hi.length >= 2 && cross(hi[hi.length - 2], hi.last, q) <= 0) {
      hi.removeLast();
    }
    hi.add(q);
  }
  return [...lo.sublist(0, lo.length - 1), ...hi.sublist(0, hi.length - 1)];
}

/// 꼭짓점마다 [r] 만큼(변 길이의 0.45 까지) 깎아 2차 곡선으로 둥글린 닫힌 길.
Path _roundPoly(List<Offset> pts, double r) {
  final n = pts.length;
  final path = Path();
  for (var i = 0; i < n; i++) {
    final prev = pts[(i - 1 + n) % n], cur = pts[i], next = pts[(i + 1) % n];
    final a = cur - prev, b = next - cur;
    final ra = math.min(r, a.distance * 0.45), rb = math.min(r, b.distance * 0.45);
    final s = cur - a / a.distance * ra, e = cur + b / b.distance * rb;
    if (i == 0) {
      path.moveTo(s.dx, s.dy);
    } else {
      path.lineTo(s.dx, s.dy);
    }
    path.quadraticBezierTo(cur.dx, cur.dy, e.dx, e.dy);
  }
  return path..close();
}

Path _poly(List<Offset> pts) => Path()..addPolygon(pts, true);

/// [c] 를 [t](−1 ~ 1)만큼 밝게(+) · 어둡게(−).
Color _shade(Color c, double t) =>
    t >= 0 ? Color.lerp(c, Colors.white, t)! : Color.lerp(c, Colors.black, -t)!;

class RenderStandingBack extends RenderBox {
  double _tw;
  double _len;
  double _slot;
  int _q;
  bool _endLo;
  bool _endHi;
  RenderStandingBack(this._tw, this._len, this._slot, this._q, this._endLo, this._endHi);

  set len(double v) {
    if (v == _len) return;
    _len = v;
    markNeedsLayout();
  }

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

  set quarterTurns(int v) {
    if (v == _q) return;
    _q = v;
    markNeedsPaint();
  }

  set endLo(bool v) {
    if (v == _endLo) return;
    _endLo = v;
    markNeedsPaint();
  }

  set endHi(bool v) {
    if (v == _endHi) return;
    _endHi = v;
    markNeedsPaint();
  }

  @override
  void performLayout() => size = constraints.constrain(Size(_len, _slot));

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

  /// 카메라 발밑 점(이 패 좌표) · 카메라 높이. 평면이 없으면 바로 앞 아래에 멀리 있는 것으로.
  (Offset, double) _camera() {
    final plane = _plane();
    if (plane == null || !plane.hasSize) return (Offset(_len / 2, _slot + 1e4), 1e4);
    final ps = plane.size;
    final a = kTableTiltDeg * math.pi / 180;
    final groundPlane = Offset(ps.width / 2, ps.height + kTableCameraDist * ps.height * math.sin(a));
    final camH = kTableCameraDist * ps.height * math.cos(a);
    final inv = Matrix4.tryInvert(getTransformTo(plane));
    return (inv == null ? Offset(_len / 2, _slot + 1e4) : MatrixUtils.transformPoint(inv, groundPlane), camH);
  }

  /// 상자의 보이는 면들(층 좌표 다각형) — 그리기 · 시험이 같이 쓴다.
  ({
    List<Offset> hull,
    List<Offset>? back,
    List<Offset> topGold,
    List<Offset> topBody,
    List<Offset>? endGold,
    List<Offset>? endBody,
    double height,
  }) _faces() {
    final (cg, camH) = _camera();
    final w = _len, t = _tw * kStandThick, h = _tw * kStandHeight;
    final y0 = (_slot - t) / 2, y1 = y0 + t, ym = y0 + t * kStandBackLayer;
    final k = h / math.max(camH - h, h * 0.5);
    // 높이 h 의 점이 탁자 위에서 보이는 자리. 화면 가로 성분은 [kStandLeanX] 배, 세로(깊이) 성분은 [kStandLeanY] 배(22절).
    final ex = tiltScreenIn(_q, const Offset(1, 0)), ey = tiltScreenIn(_q, const Offset(0, 1));
    Offset up(Offset p) {
      final d = (p - cg) * k;
      return p + ex * ((d.dx * ex.dx + d.dy * ex.dy) * kStandLeanX) + ey * ((d.dx * ey.dx + d.dy * ey.dy) * kStandLeanY);
    }

    final base = [Offset(0, y0), Offset(w, y0), Offset(w, y1), Offset(0, y1)];
    final top = [for (final p in base) up(p)];
    List<Offset>? endGold, endBody;
    final endX = cg.dx < 0 && _endLo ? 0.0 : (cg.dx > w && _endHi ? w : null);
    if (endX != null) {
      Offset b(double y) => Offset(endX, y);
      endGold = [b(y0), b(ym), up(b(ym)), up(b(y0))];
      endBody = [b(ym), b(y1), up(b(y1)), up(b(ym))];
    }
    return (
      hull: _hull([...base, ...top]),
      // 가운데 쪽 면은 카메라가 가운데 쪽에 있을 때만 보인다(남의 손패는 늘 그렇다).
      back: cg.dy < y0 ? [base[0], base[1], top[1], top[0]] : null,
      topGold: [top[0], top[1], up(Offset(w, ym)), up(Offset(0, ym))],
      topBody: [up(Offset(0, ym)), up(Offset(w, ym)), top[2], top[3]],
      endGold: endGold,
      endBody: endBody,
      height: h,
    );
  }

  /// 시험용: 이 패가 화면에서 차지하는 윤곽(볼록 껍질, 전역 좌표).
  @visibleForTesting
  List<Offset> get screenHull => [for (final p in _faces().hull) localToGlobal(p)];

  /// 시험용: 바닥 발자국 가운데(전역 좌표) — 줄의 패 간격을 잰다.
  @visibleForTesting
  Offset get screenBaseCenter => localToGlobal(Offset(_len / 2, _slot / 2));

  /// 시험용: 화면에서 본 세운 높이 — 카메라 쪽 끝 옆면의 바닥 → 위 모서리가 화면 세로로 차지하는 길이(끝 옆면이 없으면
  /// 뒷면 왼쪽 모서리).
  @visibleForTesting
  double get screenStandHeight {
    final f = _faces();
    final e = f.endGold ?? f.back!;
    return (localToGlobal(e[e.length - 1]).dy - localToGlobal(e[0]).dy).abs();
  }

  @override
  void paint(PaintingContext context, Offset offset) {
    final f = _faces();
    final w = _tw;
    final canvas = context.canvas;
    canvas.save();
    canvas.translate(offset.dx, offset.dy);
    final sil = _roundPoly(f.hull, w * 0.16);
    // 면 밝기: 빛은 화면 왼쪽 위. 가운데 쪽 면 · 끝 옆면은 화면에서 향한 쪽에 따라 조금 밝게 · 어둡게.
    double lit(Offset localNormal) {
      final n = _toScreen(_q, localNormal);
      return (-n.dx * 0.6 - n.dy * 0.35) * 0.09;
    }

    canvas.save();
    canvas.clipPath(sil);
    // 바탕(면 사이 틈이 비지 않게): 뒷면 그늘색.
    canvas.drawPath(sil, Paint()..color = kTileBackShade);
    if (f.back != null) {
      final b = f.back!;
      canvas.drawPath(
        _poly(b),
        Paint()
          ..shader = ui.Gradient.linear(
            (b[2] + b[3]) / 2,
            (b[0] + b[1]) / 2,
            [_shade(const Color(0xFFEBB851), lit(const Offset(0, -1))), _shade(const Color(0xFFCF9835), lit(const Offset(0, -1)))],
          ),
      );
    }
    if (f.endGold != null) {
      final e = f.endGold!;
      final n = e[0].dx == 0 ? const Offset(-1, 0) : const Offset(1, 0);
      canvas.drawPath(_poly(e), Paint()..color = _shade(const Color(0xFFB4842A), lit(n) - 0.06));
      canvas.drawPath(_poly(f.endBody!), Paint()..color = _shade(const Color(0xFFD9D0BE), lit(n) - 0.08));
      // 금색 층 · 몸통 경계.
      canvas.drawLine(
        e[1],
        e[2],
        Paint()
          ..color = const Color(0x40000000)
          ..strokeWidth = w * 0.02,
      );
    }
    // 윗면(가장 밝음): 가운데 쪽 금색 층 → 사람 쪽 흰 몸통.
    final tg = f.topGold, tb = f.topBody;
    canvas.drawPath(
      _poly(tg),
      Paint()
        ..shader = ui.Gradient.linear((tg[0] + tg[1]) / 2, (tg[2] + tg[3]) / 2, const [Color(0xFFF8D47C), Color(0xFFEDBB57)]),
    );
    canvas.drawPath(
      _poly(tb),
      Paint()
        ..shader = ui.Gradient.linear((tb[0] + tb[1]) / 2, (tb[2] + tb[3]) / 2, const [Color(0xFFF9F5EC), Color(0xFFE9E1D0)]),
    );
    canvas.drawLine(
      tg[2],
      tg[3],
      Paint()
        ..color = const Color(0x268A6A1F)
        ..strokeWidth = w * 0.02,
    );
    // 둥근 모서리 빛: 윗면 가운데 쪽 가장자리(뒷면과 만나는 모서리)에 옅은 흰 선.
    canvas.drawLine(
      tg[0],
      tg[1],
      Paint()
        ..color = const Color(0x8CFFF4D6)
        ..strokeWidth = w * 0.07
        ..maskFilter = MaskFilter.blur(BlurStyle.normal, w * 0.02),
    );
    canvas.restore();
    // 윤곽: 어두운 가는 선(이웃 패와 갈림).
    canvas.drawPath(
      sil,
      Paint()
        ..color = const Color(0x8C3A2608)
        ..style = PaintingStyle.stroke
        ..strokeWidth = w * 0.035,
    );
    canvas.restore();
  }
}

/// 세운 패의 바닥 그림자(두께 층에 깜): 발자국 둘레 붙은 짙은 그림자 + 빛 반대쪽(화면 오른쪽 아래)으로 길게 퍼지는 옅은 그림자.
class StandingTileShadow extends StatelessWidget {
  final double width;

  /// 줄 방향 길이(배치 너비, [StandingTileBack.length] 와 같게). 없으면 [width].
  final double? length;
  final double slot;
  final int quarterTurns;

  const StandingTileShadow({super.key, required this.width, this.length, required this.slot, this.quarterTurns = 0});

  @override
  Widget build(BuildContext context) {
    final t = width * kStandThick;
    final sh = tiltScreenIn(quarterTurns, _shadowDir);
    return IgnorePointer(
      child: SizedBox(
        width: length ?? width,
        height: slot,
        child: Center(
          child: Container(
            width: length ?? width,
            height: t,
            decoration: BoxDecoration(
              borderRadius: BorderRadius.circular(width * 0.16),
              boxShadow: [
                BoxShadow(color: const Color(0x73000000), blurRadius: width * 0.12, offset: sh * width * 0.06),
                BoxShadow(color: const Color(0x40000000), blurRadius: width * 0.35, offset: sh * width * 0.3),
                BoxShadow(color: const Color(0x1F000000), blurRadius: width * 0.8, offset: sh * width * 0.75),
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
