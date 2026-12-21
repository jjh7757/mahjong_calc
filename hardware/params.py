"""스마트 전탁 뼈대 설계 — 모든 치수의 단일 출처(single source of truth).

단위: 길이 mm, 각도 도(deg), 질량 kg, 힘 N.
좌표: 원점 = 탁자 중심의 바닥, Z 위쪽.
      자리 0 = 남(플레이어가 -Y 쪽에 앉아 +Y 를 봄), 1 = 동(+X), 2 = 북(+Y), 3 = 서(-X).
      자리 k 의 물체는 자리 0 기준으로 만든 뒤 Z 축으로 k*90° 돌린다.

모든 값에는 상태 꼬리표가 붙는다.
  public   = 공개자료(제품 사양서 · 규격)
  estimate = 추정(우리가 정한 설계값 또는 짐작, 나중에 바꿔도 됨)
  measure  = 실측 필요(지금 값은 자리만 채운 짐작, 원래 테두리를 뜯고 재야 함)
  choice   = 설계 선택지(문자열 옵션)

`python params.py` 를 돌리면 값 · 상태 · 메모 · 출처 표를 마크다운으로 찍는다.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field, fields, is_dataclass

PUBLIC = "public"
ESTIMATE = "estimate"
MEASURE = "measure"
CHOICE = "choice"

STATUS_KO = {PUBLIC: "공개자료", ESTIMATE: "추정", MEASURE: "실측 필요", CHOICE: "설계 선택"}


def p(value, status: str, note: str, source: str = ""):
    """값 + 상태 꼬리표 + 한국어 메모 + 출처를 dataclass 필드 메타데이터로 붙인다."""
    assert status in STATUS_KO, status
    if isinstance(value, (list, tuple, dict)):
        return field(default_factory=lambda v=value: type(v)(v),
                     metadata={"status": status, "note": note, "source": source})
    return field(default=value, metadata={"status": status, "note": note, "source": source})


# ---------------------------------------------------------------- 선택지
CAMERA_LAYOUTS = ("center1", "two_per_side", "rim_top_angled")
DISPLAY_OPTIONS = ("corner_top_tilt", "corner_arm", "side_face_tilt")
BASE_TYPES = ("center_column", "four_legs")
RIM_SPLITS = ("one", "four")
PROJECTIONS = ("equidistant", "pinhole")
EDGE_COMPUTERS = ("jetson", "minipc")


# ---------------------------------------------------------------- 기준 탁자(사서 쓸 전탁)
@dataclass
class TableRef:
    model: str = p("AMOS JP2", CHOICE, "기계 상자를 가져다 쓸 후보 전탁", "AMOS JP2 제품 사양 / 대안 MJ-REVO Pro")
    outer_w: float = p(830.0, PUBLIC, "원래 탁자 바깥 가로 = 세로(정사각)", "AMOS JP2 사양 830×830×760")
    height: float = p(760.0, PUBLIC, "원래 탁자 높이(테두리 윗면까지로 봄)", "AMOS JP2 사양")
    mass: float = p(42.0, PUBLIC, "원래 탁자 전체 질량", "AMOS JP2 사양")
    power_w: float = p(180.0, PUBLIC, "원래 탁자 소비전력(AC100V)", "AMOS JP2 사양")
    alt_outer_w: float = p(890.0, PUBLIC, "대안 MJ-REVO Pro 바깥 가로(참고용, 계산에 안 씀)", "MJ-REVO Pro 사양 890×890×770")
    alt_height: float = p(770.0, PUBLIC, "대안 MJ-REVO Pro 높이(참고용)", "MJ-REVO Pro 사양")


# ---------------------------------------------------------------- 기계 상자(그대로 재사용)
@dataclass
class MechBox:
    outer_w: float = p(700.0, MEASURE, "기계 상자 바깥 가로(X)", "짐작: 830 - 테두리 폭 65×2")
    outer_d: float = p(700.0, MEASURE, "기계 상자 바깥 세로(Y)", "짐작")
    height: float = p(280.0, MEASURE, "기계 상자 높이(밑면 ~ 펠트 윗면)", "짐작")
    corner_r: float = p(10.0, MEASURE, "기계 상자 바깥 모서리 반지름(지금 모델엔 반영 안 함 — 직각 상자)", "짐작")
    felt_z: float = p(735.0, MEASURE, "바닥 ~ 펠트 윗면 높이(우리 받침대 높이를 이 값에 맞춤)", "짐작: 760 - 원래 테두리 턱 25")
    lift_len: float = p(380.0, MEASURE, "패산 올림판 구멍 길이(패산 방향)", "짐작: 17더미 357 + 여유")
    lift_w: float = p(40.0, MEASURE, "패산 올림판 구멍 폭", "짐작: 패 높이 28 + 여유")
    lift_depth: float = p(200.0, MEASURE, "올림판 구동부가 펠트 아래로 차지하는 깊이", "짐작")
    wall_center_dist: float = p(215.0, MEASURE, "탁자 중심 ~ 패산 중심선 거리(올림판 구멍 중심)", "짐작")
    console_r: float = p(80.0, MEASURE, "가운데 조작부(주사위 · 버튼) 원기둥 반지름", "짐작")
    console_h: float = p(20.0, MEASURE, "가운데 조작부가 펠트 위로 솟은 높이", "짐작")
    turntable_r: float = p(270.0, MEASURE, "안쪽 회전판(섞는 부분) 부피 반지름", "짐작")
    turntable_top_below_felt: float = p(40.0, MEASURE, "회전판 부피 윗면이 펠트보다 낮은 정도", "짐작")
    turntable_bottom_above_box_bottom: float = p(20.0, MEASURE, "회전판 부피 밑면이 상자 밑면보다 높은 정도", "짐작")
    bottom_protrusion_h: float = p(0.0, MEASURE, "상자 밑면 아래로 튀어나온 것(모터 · 다리 자리) 높이, 0 이면 없음", "짐작")
    bottom_protrusion_r: float = p(150.0, MEASURE, "상자 밑 돌출 반지름(높이 0 이면 무시)", "짐작")


# ---------------------------------------------------------------- 패 · 손패 줄
@dataclass
class Tiles:
    h: float = p(28.0, PUBLIC, "28mm 리치 마작패 높이", "28 사이즈 패 규격")
    w: float = p(21.0, PUBLIC, "패 폭", "28 사이즈 패 규격")
    t: float = p(16.5, PUBLIC, "패 두께", "28 사이즈 패 규격")
    hand_count: int = p(14, PUBLIC, "세운 손패 장수(13 + 뽑은 패 1)", "리치 마작 규칙")
    tile_gap: float = p(0.5, ESTIMATE, "손패 사이 틈", "짐작")
    drawn_gap: float = p(10.0, ESTIMATE, "뽑은 패를 떼어 두는 틈", "사용자 설명(약 10mm)")
    hand_row_center_dist: float = p(280.0, MEASURE, "탁자 중심 ~ 세운 손패 중심선 거리", "짐작 — 매장 사진 · 실측으로 고칠 것")
    wall_stacks: int = p(17, PUBLIC, "한 변 패산 더미 수(2단)", "리치 마작 136장")
    wall_layers: int = p(2, PUBLIC, "패산 단 수", "리치 마작")

    @property
    def hand_len(self) -> float:
        n = self.hand_count
        return n * self.w + (n - 2) * self.tile_gap + self.drawn_gap

    @property
    def wall_len(self) -> float:
        return self.wall_stacks * self.w


# ---------------------------------------------------------------- 테두리(우리가 새로 만듦)
@dataclass
class Rim:
    outer_w: float = p(830.0, ESTIMATE, "새 테두리 바깥 가로 = 세로(원래 탁자와 같게 둠)", "AMOS JP2 830 을 따름")
    corner_r: float = p(20.0, ESTIMATE, "테두리 바깥 모서리 반지름", "짐작")
    h_above_felt: float = p(50.0, ESTIMATE, "테두리 윗면이 펠트보다 높은 정도 — 카메라 보드 38mm 를 세워 넣으려고 잡음(원래 테두리보다 높을 수 있음)", "설계값")
    lip_overhang: float = p(15.0, MEASURE, "테두리 안쪽 턱이 기계 상자 윗면 가장자리를 덮는 폭(펠트 밖 테두리 자리)", "짐작")
    box_clearance: float = p(3.0, ESTIMATE, "치마(아래로 내린 부분) 안쪽 벽과 기계 상자 옆면 틈", "설계값")
    skirt_depth: float = p(80.0, MEASURE, "치마가 펠트 아래로 내려가는 깊이(상자 체결점 높이에 맞출 것)", "짐작")
    skirt_t_in: float = p(6.0, ESTIMATE, "치마 안쪽 벽 두께(상자 체결 볼트가 지나감)", "설계값")
    skirt_t_out: float = p(6.0, ESTIMATE, "치마 바깥 벽 두께", "설계값")
    split: str = p("four", CHOICE, "one = 한 덩어리, four = 모서리 45° 로 네 조각(3D 프린트 · 가공 크기 때문)", "설계 선택")
    led_groove_h: float = p(8.0, ESTIMATE, "LED 띠 홈 높이(안쪽 벽)", "10mm 폭 LED 띠 기준 짐작")
    led_groove_depth: float = p(4.0, ESTIMATE, "LED 띠 홈 깊이", "설계값")
    led_groove_from_top: float = p(4.0, ESTIMATE, "테두리 윗면 ~ LED 홈 윗변 거리", "설계값")
    play_zone_h: float = p(80.0, ESTIMATE, "펠트 위 손 작업 구역 높이(간섭 금지 구역)", "짐작")
    hand_zone_margin: float = p(40.0, ESTIMATE, "손패 줄 양끝 · 뒤로 더 잡는 작업 구역 여유", "짐작")

    def inner_half(self, mb: MechBox) -> float:
        """펠트 위 테두리 안쪽 벽의 중심~벽 거리."""
        return min(mb.outer_w, mb.outer_d) / 2 - self.lip_overhang

    @property
    def outer_half(self) -> float:
        return self.outer_w / 2


# ---------------------------------------------------------------- 카메라
@dataclass
class Camera:
    layout: str = p("center1", CHOICE, "center1 = 변 가운데 1대, two_per_side = 변마다 ±간격 2대, rim_top_angled = 테두리 윗면에서 비스듬히 내려봄", "설계 선택")
    board_w: float = p(38.0, ESTIMATE, "카메라 보드 가로 = 세로(흔한 USB 카메라 보드 38×38)", "흔한 규격, 모듈 확정 뒤 공개자료로")
    board_t: float = p(8.0, ESTIMATE, "보드 + 부품 두께", "짐작")
    lens_len: float = p(15.0, ESTIMATE, "렌즈 길이(보드 ~ 렌즈 끝)", "M12 렌즈 짐작")
    lens_d: float = p(14.0, ESTIMATE, "렌즈 지름", "M12 렌즈 짐작")
    hfov: float = p(120.0, ESTIMATE, "가로 화각", "광각 모듈 짐작 — 데이터시트로 바꿀 것")
    vfov: float = p(90.0, ESTIMATE, "세로 화각", "짐작")
    h_px: int = p(1920, ESTIMATE, "가로 화소(가로 화각 전체)", "짐작")
    v_px: int = p(1080, ESTIMATE, "세로 화소(세로 화각 전체)", "짐작")
    projection: str = p("equidistant", CHOICE, "equidistant = 등거리 어안(r = f·θ), pinhole = 핀홀(r = f·tanθ)", "설계 선택(광각은 어안에 가까움)")
    mount_h_above_felt: float = p(22.0, ESTIMATE, "벽 카메라 렌즈 중심 높이(펠트 위)", "설계값: 패 높이 28 의 중간쯤")
    wall_tilt: float = p(0.0, ESTIMATE, "벽 카메라 아래로 숙임(도)", "설계값")
    lens_recess: float = p(2.0, ESTIMATE, "렌즈 끝이 안쪽 벽면보다 들어간 정도", "설계값")
    two_offset: float = p(80.0, ESTIMATE, "two_per_side 에서 변 가운데로부터 카메라 간격(±)", "설계값")
    top_setback: float = p(8.0, ESTIMATE, "rim_top_angled 렌즈가 안쪽 벽 선보다 뒤(바깥)로 물러난 정도", "설계값")
    top_tilt: float = p(40.0, ESTIMATE, "rim_top_angled 아래로 숙임(도)", "설계값")
    top_lift: float = p(2.0, ESTIMATE, "rim_top_angled 카메라 몸통 최저점과 테두리 윗면 틈", "설계값")
    pocket_clear: float = p(1.0, ESTIMATE, "카메라 주머니 여유(사방)", "설계값")
    window_len: float = p(8.0, ESTIMATE, "렌즈 앞 시야 창(화각 모양으로 파냄) 길이", "설계값")
    cable_hole_d: float = p(10.0, ESTIMATE, "카메라 선 구멍 지름", "USB 선 짐작")
    frustum_len: float = p(120.0, ESTIMATE, "그림용 시야 사각뿔 길이", "그림용")


# ---------------------------------------------------------------- 화면
@dataclass
class Display:
    option: str = p("corner_top_tilt", CHOICE, "corner_top_tilt = 모서리 테두리 위 낮게 기울임, corner_arm = 모서리 기둥 위, side_face_tilt = 자기 변 오른쪽 끝 바깥 면에 덧댐", "설계 선택(위치 미정)")
    size_inch: float = p(7.0, CHOICE, "화면 대각(인치) — 원래 LCD 보다 커야 함, 7인치 이상", "사용자 요구")
    aspect_w: float = p(16.0, ESTIMATE, "화면비 가로", "흔한 7인치 터치 화면")
    aspect_h: float = p(9.0, ESTIMATE, "화면비 세로", "흔한 7인치 터치 화면")
    bezel: float = p(8.0, ESTIMATE, "테두리(베젤) 폭", "짐작")
    thickness: float = p(18.0, ESTIMATE, "화면 + 뒷면 하우징 두께", "짐작")
    tilt_corner_top: float = p(35.0, ESTIMATE, "corner_top_tilt 기울기(수평에서, 0 = 눕힘, 90 = 세움)", "설계값")
    tilt_corner_arm: float = p(60.0, ESTIMATE, "corner_arm 기울기", "설계값")
    tilt_side_face: float = p(50.0, ESTIMATE, "side_face_tilt 기울기", "설계값")
    corner_offset_x: float = p(0.0, ESTIMATE, "모서리 테두리 중심선에서 화면 중심 X 옮김(자리 0 기준)", "설계값")
    corner_offset_y: float = p(0.0, ESTIMATE, "모서리 테두리 중심선에서 화면 중심 Y 옮김", "설계값")
    low_clear: float = p(8.0, ESTIMATE, "corner_top_tilt 화면 최저점과 테두리 윗면 틈", "설계값")
    arm_clear: float = p(120.0, ESTIMATE, "corner_arm 화면 최저점과 테두리 윗면 틈(기둥 높이)", "설계값")
    ledge_depth: float = p(90.0, ESTIMATE, "side_face_tilt 바깥 받침 선반 깊이(플레이어 쪽 돌출)", "설계값")
    ledge_below_felt: float = p(30.0, ESTIMATE, "side_face_tilt 선반 밑면이 펠트보다 낮은 정도", "설계값")
    ledge_t: float = p(12.0, ESTIMATE, "side_face_tilt 선반 두께", "설계값")
    post_w: float = p(30.0, ESTIMATE, "받침 기둥 가로 = 세로", "설계값")
    post_recess: float = p(3.0, ESTIMATE, "받침 기둥 자리 홈 깊이(테두리 윗면)", "설계값")
    cable_hole_d: float = p(15.0, ESTIMATE, "화면 선 구멍 지름", "HDMI/USB 짐작")
    eye_back: float = p(250.0, ESTIMATE, "앉은 눈 위치가 테두리 바깥 선보다 뒤로 떨어진 거리", "짐작")
    eye_h: float = p(1150.0, ESTIMATE, "앉은 눈높이(바닥에서)", "짐작: 의자 450 + 앉은 눈높이 700")
    shoulder_drop: float = p(250.0, ESTIMATE, "눈 ~ 어깨 높이 차", "짐작")
    shoulder_side: float = p(180.0, ESTIMATE, "몸 중심 ~ 오른 어깨 옆 거리", "짐작")
    reach: float = p(600.0, ESTIMATE, "앉아서 편히 닿는 팔 길이(어깨에서)", "짐작")

    def tilt(self) -> float:
        return {"corner_top_tilt": self.tilt_corner_top,
                "corner_arm": self.tilt_corner_arm,
                "side_face_tilt": self.tilt_side_face}[self.option]

    @property
    def active_wh(self) -> tuple[float, float]:
        d = self.size_inch * 25.4
        k = math.hypot(self.aspect_w, self.aspect_h)
        return d * self.aspect_w / k, d * self.aspect_h / k

    @property
    def outer_wh(self) -> tuple[float, float]:
        w, h = self.active_wh
        return w + 2 * self.bezel, h + 2 * self.bezel


# ---------------------------------------------------------------- 전자 상자 · 받침대
@dataclass
class Electronics:
    edge_computer: str = p("jetson", CHOICE, "jetson = Jetson Orin Nano 개발 키트, minipc = 미니 PC", "설계 선택")
    jetson: tuple = p((100.0, 79.0, 21.0), PUBLIC, "Jetson Orin Nano 개발 키트 보드 가로·세로·높이(방열판 · 팬 높이는 따로)", "NVIDIA 개발 키트 보드 치수")
    jetson_cooler_h: float = p(30.0, MEASURE, "Jetson 방열판 · 팬이 더하는 높이", "짐작")
    minipc: tuple = p((130.0, 130.0, 50.0), ESTIMATE, "미니 PC 크기", "흔한 미니 PC 짐작")
    poe_switch: tuple = p((160.0, 100.0, 30.0), ESTIMATE, "5~8구 PoE 스위치", "흔한 제품 짐작")
    smps: tuple = p((160.0, 98.0, 38.0), ESTIMATE, "12V SMPS", "흔한 제품 짐작")
    fuse_switch: tuple = p((80.0, 50.0, 40.0), ESTIMATE, "퓨즈 · 전원 스위치 · 인렛 묶음", "짐작")
    gap: float = p(15.0, ESTIMATE, "부품 사이 · 벽과의 여유(바람길)", "설계값")
    wall_t: float = p(2.0, ESTIMATE, "전자 상자 벽 두께(판금)", "설계값")
    vent_w: float = p(40.0, ESTIMATE, "환기 구멍 길이", "설계값")
    vent_h: float = p(5.0, ESTIMATE, "환기 구멍 폭", "설계값")
    vent_pitch: float = p(10.0, ESTIMATE, "환기 구멍 간격", "설계값")
    cable_hole_d: float = p(40.0, ESTIMATE, "전자 상자 윗면 선 구멍", "설계값")

    def components(self) -> list[tuple[str, tuple[float, float, float]]]:
        if self.edge_computer == "jetson":
            jw, jd, jh = self.jetson
            comp = ("엣지 컴퓨터(Jetson)", (jw, jd, jh + self.jetson_cooler_h))
        else:
            comp = ("엣지 컴퓨터(미니 PC)", tuple(self.minipc))
        return [comp,
                ("PoE 스위치", tuple(self.poe_switch)),
                ("12V SMPS", tuple(self.smps)),
                ("퓨즈 · 스위치", tuple(self.fuse_switch))]


@dataclass
class Base:
    type: str = p("center_column", CHOICE, "center_column = 가운데 기둥 + X 발, four_legs = 네 다리 + 가로대", "설계 선택")
    top_plate_t: float = p(12.0, ESTIMATE, "윗판 두께(기계 상자 밑면과 볼트 체결)", "설계값")
    top_plate_inset: float = p(30.0, ESTIMATE, "윗판이 기계 상자 밑면보다 안쪽으로 들어간 폭", "설계값")
    column_w: float = p(260.0, ESTIMATE, "가운데 기둥 바깥 가로 = 세로(각관)", "전자 상자 탑이 들어가게 잡음")
    column_t: float = p(3.0, ESTIMATE, "기둥 벽 두께", "설계값")
    foot_span: float = p(800.0, ESTIMATE, "X 발 끝 ~ 끝 거리(대각선 방향)", "설계값")
    foot_w: float = p(80.0, ESTIMATE, "X 발 폭", "설계값")
    foot_h: float = p(40.0, ESTIMATE, "X 발 높이", "설계값")
    leg_w: float = p(50.0, ESTIMATE, "네 다리 각관 가로 = 세로", "설계값")
    leg_inset: float = p(40.0, ESTIMATE, "다리 바깥 면이 윗판 끝보다 안쪽으로 들어간 폭", "설계값")
    stretcher_z: float = p(120.0, ESTIMATE, "다리 가로대 높이(바닥에서)", "설계값")
    stretcher_w: float = p(40.0, ESTIMATE, "가로대 각관 크기", "설계값")
    bolt_pattern: float = p(500.0, MEASURE, "윗판 ~ 기계 상자 밑면 볼트 4개 정사각 간격", "짐작 — 상자 밑면 체결점 실측")
    cable_hole_d: float = p(60.0, ESTIMATE, "윗판 가운데 선 통과 구멍", "설계값")
    column_elec_z: float = p(120.0, ESTIMATE, "기둥 안 전자 상자 밑면 높이(바닥에서)", "설계값")
    total_mass: float = p(55.0, ESTIMATE, "조립된 탁자 전체 질량(기계 상자 + 새 테두리 · 받침대)", "JP2 42kg + 추가분 짐작")
    lean_force: float = p(300.0, ESTIMATE, "테두리 끝에 사람이 기대는 힘(아래로)", "짐작 약 30kgf")


@dataclass
class Fasteners:
    rim_bolt: str = p("M5", ESTIMATE, "테두리 ~ 기계 상자 볼트", "자리만 잡음")
    rim_bolt_clear_d: float = p(5.5, PUBLIC, "M5 통과 구멍(중간 등급)", "ISO 273")
    rim_bolt_x: tuple = p((-250.0, 0.0, 250.0), MEASURE, "변마다 체결 구멍 위치(변 가운데 기준)", "짐작 — 원래 테두리 체결점 실측")
    base_bolt: str = p("M5", ESTIMATE, "윗판 ~ 기계 상자 밑면 볼트(하중 보고 M6·M8 로 올릴 수 있음)", "자리만 잡음")
    base_bolt_clear_d: float = p(5.5, PUBLIC, "M5 통과 구멍", "ISO 273")


@dataclass
class Params:
    table: TableRef = field(default_factory=TableRef)
    mech: MechBox = field(default_factory=MechBox)
    tiles: Tiles = field(default_factory=Tiles)
    rim: Rim = field(default_factory=Rim)
    camera: Camera = field(default_factory=Camera)
    display: Display = field(default_factory=Display)
    elec: Electronics = field(default_factory=Electronics)
    base: Base = field(default_factory=Base)
    fast: Fasteners = field(default_factory=Fasteners)

    def validate(self) -> None:
        assert self.camera.layout in CAMERA_LAYOUTS, self.camera.layout
        assert self.display.option in DISPLAY_OPTIONS, self.display.option
        assert self.base.type in BASE_TYPES, self.base.type
        assert self.rim.split in RIM_SPLITS, self.rim.split
        assert self.camera.projection in PROJECTIONS, self.camera.projection
        assert self.elec.edge_computer in EDGE_COMPUTERS, self.elec.edge_computer
        assert self.display.size_inch >= 7.0, "화면은 7인치 이상이어야 함"


# ---------------------------------------------------------------- 표 찍기
GROUP_KO = {"table": "기준 탁자", "mech": "기계 상자", "tiles": "패 · 손패", "rim": "테두리",
            "camera": "카메라", "display": "화면", "elec": "전자 상자", "base": "받침대",
            "fast": "체결"}


def param_rows(prm: Params):
    for g in fields(prm):
        grp = getattr(prm, g.name)
        for f in fields(grp):
            md = f.metadata
            yield (GROUP_KO.get(g.name, g.name), f"{g.name}.{f.name}", getattr(grp, f.name),
                   md.get("status", ""), md.get("note", ""), md.get("source", ""))


def params_markdown(prm: Params | None = None) -> str:
    prm = prm or Params()
    out = ["| 묶음 | 이름 | 값 | 상태 | 메모 | 출처 |", "|---|---|---|---|---|---|"]
    for grp, name, val, st, note, src in param_rows(prm):
        out.append(f"| {grp} | `{name}` | {val} | {STATUS_KO.get(st, st)} | {note} | {src} |")
    return "\n".join(out)


if __name__ == "__main__":
    import sys
    sys.stdout.reconfigure(encoding="utf-8")
    print(params_markdown())
