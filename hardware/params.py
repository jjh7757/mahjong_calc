"""스마트 전탁 뼈대 설계 — 모든 치수의 단일 출처(single source of truth).

단위: 길이 mm, 각도 도(deg), 질량 kg, 힘 N.
좌표: 원점 = 탁자 중심의 바닥, Z 위쪽.
      자리 0 = 남(플레이어가 -Y 쪽에 앉아 +Y 를 봄), 1 = 동(+X), 2 = 북(+Y), 3 = 서(-X).
      자리 k 의 물체는 자리 0 기준으로 만든 뒤 Z 축으로 k*90° 돌린다.

모든 값에는 상태 꼬리표가 붙는다.
  public   = 공개자료(제품 사양서 · 규격)
  estimate = 추정(우리가 정한 설계값 또는 짐작, 나중에 바꿔도 됨)
  measure  = 실측 필요(지금 값은 자리만 채운 짐작이거나 아직 못 믿는 공급사 답 — 외형도 · 실물로 확인해야 함)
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
# 각 묶음의 첫 값이 개념도(concept 프리셋) 기본값이다.
PRESETS = ("concept", "legacy")
RIM_STYLES = ("shell", "box_rim")
CAMERA_LAYOUTS = ("rim_top_low", "two_per_side", "center1", "rim_top_angled")
DISPLAY_OPTIONS = ("side_flush", "corner_top_tilt", "corner_arm", "side_face_tilt")
BASE_TYPES = ("box_pedestal", "center_column", "four_legs")
RIM_SPLITS = ("one", "four")
PROJECTIONS = ("equidistant", "pinhole")
EDGE_COMPUTERS = ("minipc", "jetson")
WIRINGS = ("two_wire", "poe_star")
POD_STYLES = ("joined", "separate")


# ---------------------------------------------------------------- 기준 탁자(사서 쓸 전탁)
@dataclass
class TableRef:
    model: str = p("Aotomo 리치 28mm", CHOICE, "기계부를 사 올 탁(12-21 사용자 결정, 기본형 기계부 단품 · 杭州兆丰娱乐用品厂) — 높이 비교 · 부품표에 씀", "reports/기계부 단품 문의서.md / 옛 기준 AMOS JP2 830×830×760")
    outer_w: float = p(800.0, PUBLIC, "같은 회사 완성품 탁 바깥 가로 = 세로(참고용 — 계산에 안 씀)", "npmahjong 사용기 80×80×76cm, 판매처마다 95×95 표기도 있음 — 기계부 81.4 보다 작아 표기가 의심스러움")
    height: float = p(760.0, PUBLIC, "보통 완성품 탁 높이(테두리 윗면까지로 봄) — 우리 윗면 높이와 견줌", "Aotomo 완성품 76cm(npmahjong) · AMOS JP2 76cm 같음")
    mass: float = p(75.0, PUBLIC, "같은 회사 완성품 탁 전체 질량(참고용)", "npmahjong 사용기")
    power_w: float = p(180.0, PUBLIC, "기계부 소비전력", "공급사 답(Aotomo, 12-21 Alibaba): 220V/60Hz 정격 180W")
    supply_v: float = p(220.0, PUBLIC, "기계부 전원 전압(AC)", "공급사 답(Aotomo, 12-21 Alibaba): 220V 60Hz 가능")
    mech_price_usd: float = p(299.0, PUBLIC, "기계부 견본 1세트 값(달러, 공장 인도 EXW — 운송 · 관세 별도)", "공급사 답(Aotomo, 12-21): 견본 299, 125대 이상 244")
    alt_outer_w: float = p(890.0, PUBLIC, "대안 MJ-REVO Pro 바깥 가로(참고용, 계산에 안 씀)", "MJ-REVO Pro 사양 890×890×770")
    alt_height: float = p(770.0, PUBLIC, "대안 MJ-REVO Pro 높이(참고용)", "MJ-REVO Pro 사양")


# ---------------------------------------------------------------- 기계 상자(그대로 재사용)
@dataclass
class MechBox:
    outer_w: float = p(814.0, MEASURE, "기계 상자 바깥 가로(X)", "공급사 답(Aotomo 28mm 기본형 기계부, 12-21 Alibaba): 81.4×81.4×30cm — 같은 답의 포장 크기도 81.4×81.4×30cm 로 똑같아 기계부만의 크기인지 확인 필요(12-22). 설치 구멍 도면은 주문 뒤")
    outer_d: float = p(814.0, MEASURE, "기계 상자 바깥 세로(Y)", "공급사 답(위와 같음) — 포장 크기와 같은 숫자라 확인 필요(12-22)")
    height: float = p(300.0, MEASURE, "기계 상자 높이(밑면 ~ 펠트 윗면)", "공급사 답(위와 같음): 30cm — 포장 높이와 같은 숫자라 실제 기계부는 더 낮을 수 있음(12-22), 펠트 윗면까지인지도 확인 필요. 받침대 윗면 · 다리 공간이 이 값에 딸림")
    corner_r: float = p(10.0, MEASURE, "기계 상자 바깥 모서리 반지름(지금 모델엔 반영 안 함 — 직각 상자)", "짐작")
    felt_z: float = p(735.0, MEASURE, "바닥 ~ 펠트 윗면 높이(우리 받침대 높이를 이 값에 맞춤)", "짐작: 760 - 원래 테두리 턱 25")
    lift_len: float = p(380.0, MEASURE, "패산 올림판 구멍 길이(패산 방향)", "짐작: 17더미 357 + 여유")
    lift_w: float = p(40.0, MEASURE, "패산 올림판 구멍 폭", "짐작: 패 높이 28 + 여유")
    lift_depth: float = p(200.0, MEASURE, "올림판 구동부가 펠트 아래로 차지하는 깊이", "짐작")
    wall_center_dist: float = p(224.0, MEASURE, "탁자 중심 ~ 패산 중심선 거리(올림판 구멍 중심)", "12-21 유튜브 AMOS 탁 사진 원근 추정: 벽 ~ 올림판 가장자리 약 137mm → 375 - 137 - 14 — Aotomo 올림판 위치는 공급사 답에 없음, 도면 받고 고칠 것")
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
    t: float = p(16.2, PUBLIC, "패 두께", "공급사 답(Aotomo 28mm 기본형 기계부, 12-21 Alibaba): 28×21×16.2mm(AMOS 는 16.5)")
    hand_count: int = p(14, PUBLIC, "세운 손패 장수(13 + 뽑은 패 1)", "리치 마작 규칙")
    tile_gap: float = p(0.5, ESTIMATE, "손패 사이 틈", "짐작")
    drawn_gap: float = p(10.0, ESTIMATE, "뽑은 패를 떼어 두는 틈", "사용자 설명(약 10mm)")
    hand_row_center_dist: float = p(313.9, MEASURE, "탁자 중심 ~ 세운 손패 중심선 거리 — 안쪽 벽 ~ 손패 앞면 53 이 되게(375 - 53 - 8.1, 벽 375 는 Aotomo 천판 750 기준)", "11-14 매장 대국 3,169번에서 잰 안쪽 벽 ~ 손패 앞면 가운데 값 53 mm, 82% 가 40 ~ 70 mm — 12-21 유튜브 사진 추정 94 를 바꿈")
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
    style: str = p("shell", CHOICE, "shell = 개념도처럼 기계 상자를 통째로 감싸는 껍데기(윗띠 · 비스듬한 면 · 치마 · 모서리 큰 깎은 면), box_rim = 옛 뼈대(상자 위 테두리 + 짧은 치마, 상자가 보임)", "개념도(12-21 사용자 그림)")
    outer_w: float = p(950.0, ESTIMATE, "바깥 가로 = 세로(껍데기 가장 넓은 곳). legacy 프리셋은 830", "12-21 사용자 결정 V5(legroom.py): 8인치 화면 · 화면 면 최소일 때 화면 면 위끝이 윗띠와 안 부딪히는 가장 작은 값(10.1인치 개념도 원안은 980)")
    corner_r: float = p(20.0, ESTIMATE, "box_rim 바깥 모서리 반지름(shell 은 깎은 면이라 안 씀)", "짐작")
    h_above_felt: float = p(45.0, ESTIMATE, "테두리 윗면(안쪽 낮은 벽)이 펠트보다 높은 정도 — 카메라 보드 38mm 를 벽 안에 세워 넣으려고 잡음. legacy 는 50", "설계값")
    lip_overhang: float = p(32.0, MEASURE, "테두리 안쪽 턱이 기계 상자 윗면 가장자리를 덮는 폭(펠트 밖 테두리 자리)", "공급사 답(Aotomo 28mm 기본형 기계부, 12-21 Alibaba): 천판 75×75cm → (814 - 750)/2 = 32, 천판이 곧 펠트 면인지 확인 필요")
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


# ---------------------------------------------------------------- 껍데기(rim.style = shell, 개념도)
@dataclass
class Shell:
    """개념도의 한 덩어리 바깥 껍데기. 단면(바깥 → 아래):
    안쪽 낮은 벽 → 평평한 윗띠 → 작은 모서리 깎음 → 화면이 박히는 비스듬한 면 → 곧은 치마 → 안으로 들어가는 밑 깎음 → 바닥판.
    평면은 모서리를 크게 깎은 팔각형이고, 높이마다 깎은 크기가 달라 모서리에 삼각 면이 생긴다(개념도처럼)."""
    top_band_w: float = p(50.0, ESTIMATE, "평평한 윗띠 폭(안쪽 벽 ~ 윗띠 바깥 끝)", "개념도 비율 짐작")
    edge_bevel_w: float = p(13.0, ESTIMATE, "윗띠 바깥 작은 깎음 가로", "설계값")
    edge_bevel_h: float = p(10.0, ESTIMATE, "윗띠 바깥 작은 깎음 세로", "설계값")
    face_top_drop: float = p(12.0, ESTIMATE, "윗면 ~ 화면 면 위끝 높이 차(윗띠 깎음 높이 10 보다 커야 함)", "12-21 V5: 화면 면을 위로 붙임(원안 20)")
    face_h: float = p(136.0, ESTIMATE, "화면이 박히는 비스듬한 면 높이(세로)", "12-21 V5: 8인치 화면 + 틀이 겨우 들어가는 높이 — 화면 면 아래끝을 허벅지(600)보다 위(632)로(원안 10.1인치 185). 실물 화면은 세로 119 라 131 까지 줄일 수 있음(12-22, 모양은 그대로 둠)")
    face_tilt: float = p(15.0, ESTIMATE, "화면 면 기울기(수직에서, 위가 안쪽으로 눕는 각)", "개념도 짐작")
    skirt_h: float = p(15.0, ESTIMATE, "화면 면 아래끝(D) ~ 치마 아래끝(E) 높이 — V5 는 짧은 비탈로 바로 안으로 꺾임", "12-21 V5(원안 곧은 치마 85)")
    bottom_step_in: float = p(0.0, ESTIMATE, "밑 깎음이 안으로 들어가는 폭(바닥판 가장자리, 치마 아래끝 E 반폭에서)", "12-21 V5: 0(이미 기계부에 붙음), 원안 50")
    skirt_in: float = p(57.0, ESTIMATE, "치마 아래끝(E)을 바깥 반폭에서 안으로 들이는 폭 — 0 = 개념도 원안(치마가 바깥선까지), 크게 하면 화면 면 아래끝(D) 밑을 기계 상자 쪽으로 깎아 넣어 무릎이 들어감", "12-21 사용자 결정 V5(legroom.py): E 반폭 418 = 기계부 407 + 틈 3 + 벽 4 + 4")
    c_skirt: float = p(6.0, ESTIMATE, "치마 아래끝(E) 모서리 깎은 크기 — 음수면 c_max 를 씀. skirt_in 을 크게 하면 기계 상자 모서리를 피하려고 작게", "12-21 V5: 기계부 모서리를 피하는 가장 큰 값")
    floor_gap: float = p(8.0, ESTIMATE, "기계 상자 밑면 ~ 껍데기 바닥판 윗면 틈", "설계값")
    wall_t: float = p(4.0, ESTIMATE, "껍데기 벽 두께(FRP · ABS 짐작)", "설계값")
    inner_wall_t: float = p(6.0, ESTIMATE, "펠트 쪽 안쪽 벽 두께(카메라 창이 뚫림)", "설계값")
    c_top: float = p(40.0, ESTIMATE, "윗띠 바깥 끝 모서리 깎은 크기(평면 45° 깎음의 다리 길이)", "개념도 짐작")
    c_bevel: float = p(55.0, ESTIMATE, "작은 깎음 아래 끝 모서리 깎은 크기", "개념도 짐작")
    c_face_top: float = p(40.0, ESTIMATE, "화면 면 위끝 모서리 깎은 크기", "12-21: 기계부 81.4cm 모서리를 피하려고 75 → 40")
    c_max: float = p(115.0, ESTIMATE, "가장 넓은 곳(화면 면 아래끝 · 치마) 모서리 깎은 크기", "개념도 짐작")
    c_bottom: float = p(6.0, ESTIMATE, "바닥판 가장자리 모서리 깎은 크기", "12-21 V5: E 와 같게(원안 90 → Aotomo 40 → 6)")
    floor_hole_clear: float = p(5.0, ESTIMATE, "바닥판 가운데 구멍과 받침대 윗판 사이 틈(사방)", "설계값")
    pad_len: float = p(60.0, ESTIMATE, "모서리 윗띠 장식 판 길이(개념도의 작은 네모 판, 꾸밈)", "개념도")
    pad_w: float = p(14.0, ESTIMATE, "장식 판 폭", "개념도")
    pad_h: float = p(1.5, ESTIMATE, "장식 판 두께", "개념도")
    density: float = p(1.35, ESTIMATE, "껍데기 재료 밀도 g/cm³(FRP · ABS)", "짐작")


# ---------------------------------------------------------------- 위 카메라 아치(개념도)
@dataclass
class Overhead:
    enabled: bool = p(True, CHOICE, "위에서 내려보는 카메라 아치를 넣을지(legacy 는 False)", "개념도")
    corner: int = p(3, CHOICE, "아치를 세울 모서리: 0 = (+X,-Y) 자리0 오른쪽, 1 = (+X,+Y), 2 = (-X,+Y), 3 = (-X,-Y) 자리0 왼쪽", "개념도(보는 사람 쪽에서 왼쪽 모서리)")
    tube_d: float = p(30.0, ESTIMATE, "아치 관 바깥 지름", "개념도 짐작")
    tube_wall: float = p(3.0, ESTIMATE, "아치 관 두께(속으로 선 통과)", "설계값")
    bend_r: float = p(260.0, ESTIMATE, "관이 수직에서 수평으로 휘는 반지름(관 중심선)", "개념도 짐작")
    base_d: float = p(56.0, ESTIMATE, "모서리 받침 원기둥 지름", "개념도 짐작")
    base_h: float = p(40.0, ESTIMATE, "모서리 받침 높이", "개념도 짐작")
    cable_hole_d: float = p(20.0, ESTIMATE, "받침과 윗띠를 뚫는 선 구멍 지름(위 카메라 랜선 · 12V 선이 틀 안으로 내려감)", "설계값: 랜 플러그 11.7×8 의 대각 약 14 가 지나가게(12-22)")
    cam_h_above_felt: float = p(750.0, ESTIMATE, "위 카메라 렌즈 높이(펠트 위)", "짐작 — 머리에 안 닿고 펠트 전체가 들어오게")
    head_w: float = p(90.0, ESTIMATE, "카메라 머리 가로(관 방향)", "개념도 짐작")
    head_d: float = p(70.0, ESTIMATE, "카메라 머리 세로", "개념도 짐작")
    head_h: float = p(45.0, ESTIMATE, "카메라 머리 높이", "개념도 짐작")
    lens_d: float = p(32.0, ESTIMATE, "렌즈 통 지름", "짐작")
    lens_len: float = p(15.0, ESTIMATE, "렌즈 통 길이(머리 밑으로)", "짐작")
    hfov: float = p(90.0, ESTIMATE, "위 카메라 가로 화각(핀홀)", "흔한 광각 IP 카메라 짐작 — 데이터시트로 바꿀 것")
    vfov: float = p(58.7, ESTIMATE, "위 카메라 세로 화각(핀홀)", "가로 90° · 16:9 화소면 저절로 정해지는 값 2·atan(9/16 × tan 45°) — 가로를 바꾸면 같이 바꿀 것. 12-22 까지 70 이었는데 16:9 에서 90°×70° 는 나올 수 없는 조합")
    h_px: int = p(3840, ESTIMATE, "가로 화소", "4K 짐작")
    v_px: int = p(2160, ESTIMATE, "세로 화소", "4K 짐작")
    density: float = p(2.7, ESTIMATE, "아치 재료 밀도 g/cm³(알루미늄)", "짐작")


# ---------------------------------------------------------------- 카메라
@dataclass
class Camera:
    layout: str = p("rim_top_low", CHOICE, "rim_top_low = 변마다 2대를 테두리 위에 낮게 얹고(덮개 속, pod_style) 앞 벽을 낮춤, two_per_side = 안쪽 벽 속에 변마다 ±간격 2대(12-22 까지 기본), center1 = 벽 속 변 가운데 1대, rim_top_angled = 테두리 윗면에서 비스듬히 내려봄", "12-23 사용자 결정: 테두리 위에 낮게 얹기(한 변 2대는 12-21 결정 그대로)")
    board_w: float = p(38.0, ESTIMATE, "카메라 보드 가로 = 세로(38×38 랜 카메라 보드)", "흔한 규격, 모듈 확정 뒤 공개자료로")
    board_t: float = p(8.0, ESTIMATE, "보드 + 부품 두께", "짐작")
    lens_len: float = p(24.0, ESTIMATE, "렌즈 길이(보드 ~ 렌즈 끝)", "시험틀 조사: 같은 크기 보드 3종 도면 22.6 ~ 25.8 의 가운데 — 12-22 까지 15(짐작)")
    lens_d: float = p(16.5, ESTIMATE, "렌즈 지름", "시험틀 조사: 2.8 mm M12 렌즈 도면 — 12-22 까지 14(짐작)")
    hfov: float = p(120.0, ESTIMATE, "가로 화각", "광각 모듈 짐작 — 데이터시트로 바꿀 것")
    vfov: float = p(67.5, ESTIMATE, "세로 화각", "가로 120° · 16:9 · 등거리 투영에서 같은 초점거리면 저절로 정해지는 값 120 × 9/16 — 가로를 바꾸면 같이 바꿀 것. 12-22 까지 90 이었는데 16:9 에서 나올 수 없는 조합")
    square_px: bool = p(True, CHOICE, "화소가 네모(가로 · 세로 초점거리가 같음). False = 세로 초점거리를 vfov 로 따로 잡음 — 12-22 까지의 120°×90° 를 그대로 두는 곳(legacy · legroom.py · rexx_fit.py)만", "12-23")
    h_px: int = p(1920, ESTIMATE, "가로 화소(가로 화각 전체)", "짐작")
    v_px: int = p(1080, ESTIMATE, "세로 화소(세로 화각 전체)", "짐작")
    projection: str = p("equidistant", CHOICE, "equidistant = 등거리 어안(r = f·θ), pinhole = 핀홀(r = f·tanθ)", "설계 선택(광각은 어안에 가까움)")
    mount_h_above_felt: float = p(22.0, ESTIMATE, "벽 카메라 렌즈 중심 높이(펠트 위)", "설계값: 패 높이 28 의 중간쯤")
    wall_tilt: float = p(0.0, ESTIMATE, "벽 카메라 아래로 숙임(도)", "설계값")
    lens_recess: float = p(2.0, ESTIMATE, "렌즈 끝이 안쪽 벽면보다 들어간 정도", "설계값")
    two_offset: float = p(80.0, ESTIMATE, "변마다 2대인 배치(rim_top_low · two_per_side)에서 변 가운데로부터 카메라 간격(±)", "설계값")
    low_setback: float = p(40.0, ESTIMATE, "rim_top_low 렌즈 끝이 안쪽 벽면에서 바깥(앉은 사람 쪽)으로 물러난 거리", "12-23 설계값")
    low_h: float = p(50.0, ESTIMATE, "rim_top_low 렌즈 끝 가운데 높이(펠트 위)", "12-23 설계값")
    low_tilt: float = p(21.2, ESTIMATE, "rim_top_low 아래로 숙임(도)", "12-23 설계값: atan2(50 - 14, 40 + 53) — 벽에서 53 mm 인 손패 가운데를 봄")
    pod_wall: float = p(2.5, ESTIMATE, "rim_top_low 카메라 덮개(턱) 껍질 두께", "12-23 설계값")
    pod_clear: float = p(0.5, ESTIMATE, "rim_top_low 카메라 덮개(턱) 속 보드 여유(사방)", "12-23 설계값")
    pod_style: str = p("joined", CHOICE, "rim_top_low 카메라 덮개 모양: joined = 변마다 카메라 2대를 한 덩어리로 감싸는 떼는 뚜껑(받침은 껍데기와 한 몸, 렌즈 앞은 투명 창), separate = 카메라마다 껍데기와 한 몸인 턱(12-23 오전까지)", "12-23 사용자: 카메라를 보호할 덮개가 필요하고, 두 개를 한 번에 감싸는 모양이 좋다")
    pod_recess: float = p(3.0, ESTIMATE, "joined 덮개 앞면이 렌즈 끝보다 앞으로 나온 거리(앞벽 두께 pod_wall + 렌즈 끝 틈 pod_clear 이상)", "12-23 설계값")
    pod_pane_t: float = p(1.5, ESTIMATE, "joined 렌즈 앞 투명 창 판 두께 = 앞벽 바깥쪽 홈 깊이(0 이면 홈도 판도 없음)", "12-23 설계값: 앞벽 2.5 가운데 뒤에 1.0 을 턱으로 남김")
    pod_pane_lip: float = p(1.5, ESTIMATE, "joined 창 판이 화각 구멍보다 더 큰 폭(붙이는 자리). 좌 · 우는 뚜껑 앞면에서의 구멍, 위는 홈 바닥에서의 구멍이 기준", "12-23 설계값: 좌 · 우도 홈 바닥 기준이면 앞면 구멍이 창 판보다 넓어 옆에 V 홈이 남음")
    pod_round: float = p(2.0, ESTIMATE, "joined 덮개 양끝 면 둘레 모서리 둥글림 반지름(0 이면 안 둥글림)", "12-23 설계값: 3 으로 하려 했으나 뒤 위 깎은 면이 2.1 mm 로 짧음. 한계는 camera.round_limit 가 구하고(기본 치수에서 2.50) 그 이상이면 오류로 멈춤")
    pod_screw_x: float = p(40.0, ESTIMATE, "joined 덮개 나사 둘의 자리: 변 가운데에서 ±(0 이면 나사 없음)", "12-23 설계값: 두 카메라 사이")
    pod_screw_a: float = p(3.0, ESTIMATE, "joined 덮개 나사 축이 렌즈 끝 평면보다 뒤(앉은 사람 쪽)로 물러난 거리", "12-23 설계값: 보스(지름 8)가 앞벽에 0.5 mm 파묻히고 밑면은 낮춘 테두리의 평평한 윗면 안에 다 앉는 자리(5 면 바깥 깎은 면에 1 mm 걸침, 3.5 면 앞벽에 한 줄로만 닿아 닫힌 곡면이 안 됨)")
    pod_screw_clear_d: float = p(3.4, PUBLIC, "M3 통과 구멍(중간 등급)", "ISO 273")
    pod_screw_pilot_d: float = p(2.5, ESTIMATE, "M3 나사 밑구멍 지름(받침 쪽)", "12-23 설계값: M3 탭 밑구멍")
    pod_screw_pilot_len: float = p(8.0, ESTIMATE, "밑구멍 깊이(낮춘 테두리 윗면에서)", "12-23 설계값")
    pod_screw_boss_d: float = p(8.0, ESTIMATE, "나사 보스 바깥지름(덮개 속 · 껍데기 속)", "12-23 설계값")
    pod_screw_head_d: float = p(6.5, ESTIMATE, "나사 머리 자리 지름", "12-23 설계값: M3 렌치볼트 머리 지름 5.5 + 여유")
    pod_screw_len: float = p(25.0, ESTIMATE, "덮개 나사 길이(머리 밑 ~ 끝)", "12-23 설계값: 규격 길이")
    pod_screw_grip: float = p(7.0, ESTIMATE, "덮개 나사가 받침에 물리는 길이(머리 자리 깊이가 여기서 정해짐)", "12-23 설계값")
    notch_half: float = p(150.0, ESTIMATE, "rim_top_low 낮춘 벽의 반폭(바닥 쪽)", "12-23 설계값")
    notch_ramp: float = p(22.0, ESTIMATE, "rim_top_low 낮춘 곳 양끝이 위로 가며 벌어지는 폭(위끝 반폭 = notch_half + 이 값)", "12-23 설계값")
    notch_wall_h: float = p(15.0, ESTIMATE, "rim_top_low 낮춘 안쪽 벽 높이(펠트 위)", "12-23 설계값")
    notch_back: float = p(34.0, ESTIMATE, "rim_top_low 낮춘 면이 꺾이는 곳(안쪽 벽면에서 뒤로)", "12-23 설계값")
    notch_back_h: float = p(40.0, ESTIMATE, "rim_top_low 낮춘 면이 꺾이는 곳의 높이(펠트 위) — 여기서 윗띠 바깥 끝 A 까지 곧게 이음", "12-23 설계값")
    top_setback: float = p(8.0, ESTIMATE, "rim_top_angled 렌즈가 안쪽 벽 선보다 뒤(바깥)로 물러난 정도", "설계값")
    top_tilt: float = p(40.0, ESTIMATE, "rim_top_angled 아래로 숙임(도)", "설계값")
    top_lift: float = p(2.0, ESTIMATE, "rim_top_angled 카메라 몸통 최저점과 테두리 윗면 틈", "설계값")
    pocket_clear: float = p(1.0, ESTIMATE, "카메라 주머니 여유(사방), rim_top_low 는 렌즈 둘레 여유", "설계값")
    window_len: float = p(8.0, ESTIMATE, "렌즈 앞 시야 창(화각 모양으로 파냄) 길이", "설계값")
    cable_hole_d: float = p(10.0, ESTIMATE, "카메라 선 구멍 지름", "선 짐작")
    frustum_len: float = p(120.0, ESTIMATE, "그림용 시야 사각뿔 길이", "그림용")

    def pod_pane_half(self) -> float:
        """joined 창 판 · 창 홈의 반폭(카메라마다): 뚜껑 앞면(렌즈 끝 앞 pod_recess)에서의 화각 구멍 + pod_pane_lip."""
        return self.lens_d / 2 + self.pocket_clear + self.pod_recess * math.tan(math.radians(self.hfov / 2)) + self.pod_pane_lip


# ---------------------------------------------------------------- 화면
@dataclass
class Display:
    option: str = p("side_flush", CHOICE, "side_flush = 껍데기의 비스듬한 면에 매립(개념도), corner_top_tilt = 모서리 테두리 위 낮게 기울임, corner_arm = 모서리 기둥 위, side_face_tilt = 자기 변 오른쪽 끝 바깥 면에 덧댐(box_rim 만)", "개념도 / 설계 선택")
    size_inch: float = p(8.0, CHOICE, "화면 대각(인치) — 원래 LCD 보다 커야 함, 7인치 이상. 개념도 원안 10.1, legacy 는 7", "12-21 사용자 결정 V5: 무릎이 탁자 밑으로 들어가게 8인치(legroom.py)")
    aspect_w: float = p(16.0, PUBLIC, "화면비 가로", "Waveshare 8-DSI-TOUCH-A 800×1280(세로가 기본이라 눕혀 씀)")
    aspect_h: float = p(10.0, PUBLIC, "화면비 세로(legacy 는 9)", "위와 같음")
    flush_offset: float = p(0.0, CHOICE, "side_flush 화면 중심을 변 가운데에서 플레이어 오른쪽으로 옮긴 거리(네 자리 같은 회전 방향)", "설계 선택(12-21 사용자: 변 가운데, 개념도는 약 180 오른쪽)")
    flush_pos: float = p(0.5, ESTIMATE, "side_flush 화면 중심 위치(화면 면 위끝 0 ~ 아래끝 1)", "설계값")
    flush_trim: float = p(6.0, ESTIMATE, "side_flush 화면 둘레 틀(트림) 폭", "설계값")
    flush_trim_t: float = p(3.0, ESTIMATE, "side_flush 틀 두께(면과 같은 높이로 박힘)", "설계값")
    flush_clear: float = p(0.5, ESTIMATE, "side_flush 화면 · 틀 · 주머니 틈", "설계값")
    module_w: float = p(194.0, PUBLIC, "화면 모듈 바깥 가로(강화유리 끝 ~ 끝). module_w · module_h 가 0 이면 대각 · 화면비 · 베젤로 어림(legacy, legroom.py 비교표)", "Waveshare 8-DSI-TOUCH-A 제조사 도면 194.00×119.00×11.60 mm(12-22 확인) https://files.waveshare.com/wiki/8-DSI-TOUCH-A/8-DSI-LCD-A-Size-20251025.pdf — 앞서 넣었던 HDMI 판 8DP-CAPLCD 와 가로 · 세로가 같음")
    module_h: float = p(119.0, PUBLIC, "화면 모듈 바깥 세로(강화유리 끝 ~ 끝)", "위와 같은 도면")
    bezel: float = p(8.0, ESTIMATE, "테두리(베젤) 폭 — module_w · module_h 가 0 일 때만 씀", "짐작")
    thickness: float = p(11.6, PUBLIC, "화면 모듈 두께(유리 앞면 ~ 뒤 받침 끝). 뒤에 붙는 화면 보드는 elec.disp_board. legacy 는 18", "위와 같은 도면(유리 + 패널만은 7.40)")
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
    cable_hole_d: float = p(15.0, ESTIMATE, "화면 선 구멍 지름", "선 짐작")
    eye_back: float = p(250.0, ESTIMATE, "앉은 눈 위치가 테두리 바깥 선보다 뒤로 떨어진 거리", "짐작")
    eye_h: float = p(1150.0, ESTIMATE, "앉은 눈높이(바닥에서)", "짐작: 의자 450 + 앉은 눈높이 700")
    eye_fwd_back: float = p(130.0, ESTIMATE, "숙인 자세의 눈: 테두리 바깥 선보다 뒤로 떨어진 거리", "짐작(12-23 손패 카메라 검토에서 쓴 값)")
    eye_fwd_h: float = p(1100.0, ESTIMATE, "숙인 자세의 눈높이(바닥에서)", "짐작(12-23 손패 카메라 검토에서 쓴 값)")
    eye_lean_back: float = p(380.0, ESTIMATE, "기대앉은 자세의 눈: 테두리 바깥 선보다 뒤로 떨어진 거리", "짐작(12-23 손패 카메라 검토에서 쓴 값)")
    eye_lean_h: float = p(1180.0, ESTIMATE, "기대앉은 자세의 눈높이(바닥에서)", "짐작(12-23 손패 카메라 검토에서 쓴 값)")
    shoulder_drop: float = p(250.0, ESTIMATE, "눈 ~ 어깨 높이 차", "짐작")
    shoulder_side: float = p(180.0, ESTIMATE, "몸 중심 ~ 오른 어깨 옆 거리", "짐작")
    reach: float = p(600.0, ESTIMATE, "앉아서 편히 닿는 팔 길이(어깨에서)", "짐작")
    thigh_z: float = p(600.0, ESTIMATE, "앉은 허벅지 윗면 높이(바닥에서) — 다리가 탁자 밑으로 들어가는 폭을 볼 때 씀", "짐작: 의자 450 + 허벅지 150")
    seat_z: float = p(450.0, ESTIMATE, "의자 앉는 면 높이(바닥에서) — 허벅지는 seat_z ~ thigh_z 를 차지한다고 봄", "짐작")

    def tilt(self, face_tilt_from_vertical: float = 15.0) -> float:
        if self.option == "side_flush":    # 껍데기 면을 따름: 수평에서 = 90 - 수직에서
            return 90.0 - face_tilt_from_vertical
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
        if self.module_w and self.module_h:      # 제품 도면을 아는 화면
            return self.module_w, self.module_h
        w, h = self.active_wh
        return w + 2 * self.bezel, h + 2 * self.bezel


# ---------------------------------------------------------------- 전자 상자 · 받침대
@dataclass
class Electronics:
    """wiring = two_wire(12-22 사용자 결정): 틀 밖으로 랜선 1 + 12V 전원선 1 만 나간다. 틀 안에는 변마다 랜 허브 · 화면 보드 · 분배판(harness.py),
    틀 밖(받침대 선반)에는 미니 PC · 12V 어댑터 · PC 어댑터 · 콘센트. poe_star = 옛 구성(선반의 PoE 스위치에서 카메라 · 화면마다 선이 나감, legacy)."""
    wiring: str = p("two_wire", CHOICE, "two_wire = 틀 밖으로 랜선 1 + 12V 전원선 1(두 가닥), poe_star = 옛 구성(PoE 스위치에서 카메라 · 화면마다 선, legacy)", "12-22 사용자 결정 \"2가닥으로 정해\"")
    edge_computer: str = p("minipc", CHOICE, "minipc = 미니 PC(패 읽기 · 화면 내용), jetson = Jetson Orin Nano 개발 키트(legacy)", "12-22 사용자: 미니 PC 한 대로")
    # -- 틀 밖
    minipc: tuple = p((117.0, 112.0, 39.0), ESTIMATE, "미니 PC 크기(기종은 아직 안 정함)", "후보 GEEKOM A5 Pro 117×112×38.6(Neowin 사용기, 검색 결과)")
    adapter12: tuple = p((175.0, 72.0, 35.0), PUBLIC, "12V 어댑터 — 틀로 가는 전원선이 여기서 나감(12V 11.5A · 138 W)", "Mean Well GST160A12-R7B 사양서(2026-04-03) 175×72×35 mm https://www.meanwell.com/Upload/PDF/GST160A/GST160A-SPEC.PDF")
    pc_adapter: tuple = p((110.0, 50.0, 32.0), ESTIMATE, "미니 PC 에 딸려 오는 어댑터", "짐작(후보 기종은 19V 3.42A)")
    outlet: tuple = p((200.0, 60.0, 40.0), ESTIMATE, "콘센트 3구 · 스위치(기계부 · 12V 어댑터 · PC 어댑터를 꽂음)", "흔한 3구 멀티탭 짐작")
    # -- 틀 안(변마다 하나씩)
    hub: tuple = p((90.0, 72.0, 23.0), PUBLIC, "랜 허브(기가비트 5구, 팬 없음): 단자 쪽 길이 · 깊이 · 두께", "TP-Link LS1005G 사양 90×72×23 mm https://www.tp-link.com/en/home-networking/soho-switch/ls1005g/")
    hub_plug: float = p(40.0, ESTIMATE, "허브 랜 단자 앞에 비워 둘 길이(플러그 + 선 굽힘)", "설계값")
    hub_dc_plug: float = p(30.0, ESTIMATE, "허브 전원 단자 앞에 비워 둘 길이(랜 단자 반대쪽)", "설계값 — 단자 방향은 같은 설치 안내서의 8구 그림(LS1008G)으로 짐작")
    disp_board: tuple = p((68.0, 55.0), PUBLIC, "화면 보드 가로 · 세로(랜으로 그림을 받아 화면에 띄움, 랜 단자는 55 변)", "Waveshare ESP32-P4-WIFI6-POE-ETH 제조사 도면 55×68 mm https://www.waveshare.com/w/upload/a/a2/ESP32-P4-WIFI6-POE-ETH-details-size.jpg")
    disp_board_h: float = p(20.0, ESTIMATE, "화면 보드 높이(랜 단자 포함)", "짐작 — 제조사 도면에 높이가 없음")
    disp_standoff: float = p(3.0, ESTIMATE, "화면 뒤 받침 끝 ~ 화면 보드 틈", "설계값")
    disp_plug: float = p(35.0, ESTIMATE, "화면 보드 랜 단자 앞에 비워 둘 길이", "설계값")
    dist_board: tuple = p((80.0, 50.0, 20.0), ESTIMATE, "분배판 — 12V 를 카메라 · 조명으로 나누고 5V 3A 로 낮춰 화면 · 허브에 줌, 퓨즈", "짐작(5V 강압 모듈 + 단자 + 퓨즈)")
    part_gap: float = p(2.0, ESTIMATE, "틀 안 부품과 껍데기 속면 틈(붙임판 두께)", "설계값")
    # -- 선
    lan_d: float = p(6.0, ESTIMATE, "이음 랜선 지름(둥근 선)", "흔한 랜선 짐작")
    dc_d: float = p(7.0, ESTIMATE, "이음 12V 선 지름(2심)", "짐작(1.5 mm² 2심)")
    lan_flat: tuple = p((6.5, 2.0), ESTIMATE, "틀 밖으로 나가는 납작한 랜선 폭 · 두께", "흔한 납작 랜선 짐작")
    dc_flat: tuple = p((7.5, 3.7), ESTIMATE, "틀 밖으로 나가는 납작한 12V 2심 폭 · 두께", "짐작(1.5 mm² 2심 납작 선)")
    short_lan_d: float = p(5.0, ESTIMATE, "변 안 짧은 랜선 지름", "짐작(가는 랜선)")
    short_dc_d: float = p(4.0, ESTIMATE, "변 안 짧은 전원선 지름", "짐작")
    dc_mm2: float = p(1.5, ESTIMATE, "12V 이음선 구리 단면적(mm²)", "설계값: 끝 변에서 전압이 0.7 V 넘게 안 떨어지게")
    dc_tail_m: float = p(2.0, ESTIMATE, "12V 어댑터 선 끝 ~ 틀 첫 변 전원선 길이(m)", "짐작")
    dc_link_m: float = p(1.0, ESTIMATE, "변 하나를 건너는 이음선 길이(m)", "모델에서 약 0.9 m")
    # -- 전력(틀로 가는 12V)
    cam_w: tuple = p((2.0, 5.0), ESTIMATE, "카메라 한 대 전력(W, 낮게 · 높게)", "검색 요약: 38×38 IP 보드 DC12V 약 2 W — 샘플로 잴 것")
    panel_w: float = p(4.0, PUBLIC, "화면 패널 전력(W, 5V 0.8A)", "Waveshare 8-DSI-TOUCH-A 위키: 5.0V, 0.8A 이상")
    disp_board_w: float = p(1.5, ESTIMATE, "화면 보드 전력(W)", "짐작 — 샘플로 잴 것")
    hub_w: float = p(3.7, PUBLIC, "랜 허브 최대 전력(W, 5V)", "TP-Link LS1005G 사양 3.7 W")
    led_w: float = p(14.4, ESTIMATE, "LED 띠 전력(W, 네 변 합, 12V)", "어림: 3 m × 4.8 W")
    dcdc_eff: float = p(0.9, ESTIMATE, "12V → 5V 강압 효율", "흔한 값 짐작")
    adapter12_a: float = p(11.5, PUBLIC, "12V 어댑터 정격 전류(A)", "Mean Well GST160A12 사양서")
    # -- 옛 구성(poe_star · legacy)
    jetson: tuple = p((100.0, 79.0, 21.0), PUBLIC, "[옛 구성] Jetson Orin Nano 개발 키트 보드 가로·세로·높이(방열판 · 팬 높이는 따로)", "NVIDIA 개발 키트 보드 치수")
    jetson_cooler_h: float = p(30.0, ESTIMATE, "[옛 구성] Jetson 방열판 · 팬이 더하는 높이", "짐작 — 안 쓰게 되어 잴 필요 없음(12-22)")
    poe_switch: tuple = p((286.0, 112.0, 25.4), PUBLIC, "[옛 구성] PoE 스위치(PoE+ 16포트 · 120 W)", "TP-Link TL-SG116P 사양 286×111.7×25.4 mm(12-21 부품 조사, 값은 확인 못 함)")
    smps: tuple = p((159.0, 97.0, 30.0), PUBLIC, "[옛 구성] 12V SMPS 150 W", "Mean Well LRS-150-12 사양 159×97×30 mm(12-21 부품 조사)")
    fuse_switch: tuple = p((80.0, 50.0, 40.0), ESTIMATE, "[옛 구성] 퓨즈 · 전원 스위치 · 인렛 묶음", "짐작")
    gap: float = p(15.0, ESTIMATE, "부품 사이 · 벽과의 여유(바람길)", "설계값")
    wall_t: float = p(2.0, ESTIMATE, "전자 상자 벽 두께(판금)", "설계값")
    vent_w: float = p(40.0, ESTIMATE, "환기 구멍 길이", "설계값")
    vent_h: float = p(5.0, ESTIMATE, "환기 구멍 폭", "설계값")
    vent_pitch: float = p(10.0, ESTIMATE, "환기 구멍 간격", "설계값")
    cable_hole_d: float = p(40.0, ESTIMATE, "전자 상자 윗면 선 구멍", "설계값")

    def components(self) -> list[tuple[str, tuple[float, float, float]]]:
        """틀 밖(받침대 선반 · 전자 상자)에 놓는 부품. 선반에선 순서대로 +X · -Y · +Y · -X 면 쪽."""
        if self.edge_computer == "jetson":
            jw, jd, jh = self.jetson
            comp = ("엣지 컴퓨터(Jetson)", (jw, jd, jh + self.jetson_cooler_h))
        else:
            comp = ("미니 PC", tuple(self.minipc))
        if self.wiring == "two_wire":
            return [comp,
                    ("12V 어댑터", tuple(self.adapter12)),
                    ("PC 어댑터", tuple(self.pc_adapter)),
                    ("콘센트 · 스위치", tuple(self.outlet))]
        return [comp,
                ("PoE 스위치", tuple(self.poe_switch)),
                ("12V SMPS", tuple(self.smps)),
                ("퓨즈 · 스위치", tuple(self.fuse_switch))]


@dataclass
class Base:
    type: str = p("box_pedestal", CHOICE, "box_pedestal = 넓은 네모 속 빈 기둥 + 큰 점검 구멍 + 넓은 바닥판 · 작은 발 4개(개념도), center_column = 가운데 기둥 + X 발, four_legs = 네 다리 + 가로대", "개념도 / 설계 선택")
    ped_column_w: float = p(380.0, ESTIMATE, "box_pedestal 기둥 바깥 가로 = 세로(탁자 폭의 약 42%)", "개념도 비율 짐작")
    ped_column_t: float = p(3.0, ESTIMATE, "box_pedestal 기둥 벽 두께(강판)", "설계값")
    ped_column_chamfer: float = p(25.0, ESTIMATE, "box_pedestal 기둥 세로 모서리 깎음", "개념도")
    ped_plate_w: float = p(600.0, ESTIMATE, "box_pedestal 바닥판 가로 = 세로", "개념도 짐작 · 넘어짐 여유")
    ped_plate_t: float = p(12.0, ESTIMATE, "box_pedestal 바닥판 두께(강판)", "설계값")
    ped_plate_chamfer: float = p(30.0, ESTIMATE, "바닥판 평면 모서리 깎음", "개념도")
    ped_foot_d: float = p(50.0, ESTIMATE, "작은 발 지름", "개념도")
    ped_foot_h: float = p(15.0, ESTIMATE, "작은 발 높이", "개념도")
    ped_foot_inset: float = p(45.0, ESTIMATE, "발 중심이 바닥판 끝에서 안쪽으로 들어간 거리", "설계값")
    ped_flange_margin: float = p(30.0, ESTIMATE, "기둥 윗판이 볼트 자리 밖으로 더 나간 폭(윗판 = 볼트 간격 + 2×이 값)", "설계값")
    ped_flange_t: float = p(10.0, ESTIMATE, "기둥 윗판(고리) 두께(기계 상자 밑면과 볼트 체결)", "설계값")
    ped_open_w: float = p(240.0, ESTIMATE, "기둥 네 면 점검 구멍 가로", "개념도(안의 전자 부품이 보임)")
    ped_open_h: float = p(220.0, ESTIMATE, "점검 구멍 세로", "개념도")
    ped_open_z: float = p(30.0, ESTIMATE, "점검 구멍 밑변 높이(바닥판 윗면에서)", "설계값")
    ped_shelf_z: float = p(40.0, ESTIMATE, "전자 부품 선반 높이(바닥판 윗면에서)", "설계값")
    ped_shelf_t: float = p(3.0, ESTIMATE, "전자 부품 선반 두께", "설계값")
    steel_density: float = p(7.85, PUBLIC, "강 밀도 g/cm³", "일반 강")
    mech_mass: float = p(45.0, PUBLIC, "기계 상자만의 질량", "공급사 답(Aotomo 28mm 기본형 기계부, 12-21 Alibaba): 45kg(포장 50kg)")
    elec_mass: float = p(4.0, ESTIMATE, "전자 부품 · 화면 · 카메라 · 선 질량 합", "짐작")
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
    total_mass: float = p(55.0, ESTIMATE, "조립된 탁자 전체 질량 — box_rim(legacy) 일 때만 씀. shell 은 부피 × 밀도로 계산", "JP2 42kg + 추가분 짐작")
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
    shell: Shell = field(default_factory=Shell)
    camera: Camera = field(default_factory=Camera)
    display: Display = field(default_factory=Display)
    overhead: Overhead = field(default_factory=Overhead)
    elec: Electronics = field(default_factory=Electronics)
    base: Base = field(default_factory=Base)
    fast: Fasteners = field(default_factory=Fasteners)

    def validate(self) -> None:
        assert self.rim.style in RIM_STYLES, self.rim.style
        assert self.camera.layout in CAMERA_LAYOUTS, self.camera.layout
        assert self.display.option in DISPLAY_OPTIONS, self.display.option
        assert self.base.type in BASE_TYPES, self.base.type
        assert self.rim.split in RIM_SPLITS, self.rim.split
        assert self.camera.projection in PROJECTIONS, self.camera.projection
        assert self.elec.edge_computer in EDGE_COMPUTERS, self.elec.edge_computer
        assert self.elec.wiring in WIRINGS, self.elec.wiring
        assert self.camera.pod_style in POD_STYLES, self.camera.pod_style
        assert self.display.size_inch >= 7.0, "화면은 7인치 이상이어야 함"
        assert self.overhead.corner in (0, 1, 2, 3), self.overhead.corner
        c = self.camera
        if c.projection == "equidistant" and c.square_px:      # 등거리(r = f·θ) + 네모 화소면 세로 화각은 화소 비율로 정해짐
            v_max = c.hfov * c.v_px / c.h_px
            assert c.vfov <= v_max + 0.5, \
                f"손패 카메라 세로 화각 {c.vfov:g}° 는 가로 {c.hfov:g}° · {c.h_px}×{c.v_px} 화소에서 나올 수 없음(최대 {v_max:.1f}°)"
        if c.layout == "rim_top_low":
            assert self.rim.style == "shell", "rim_top_low 카메라는 껍데기(rim.style=shell)에만 얹을 수 있음"
            if c.pod_style == "joined":
                assert c.pod_recess >= c.pod_wall + c.pod_clear - 1e-9, "덮개 앞벽이 렌즈 끝에 닿음 — pod_recess 를 pod_wall + pod_clear 이상으로"
                assert 0.0 <= c.pod_pane_t < c.pod_wall, "창 홈이 덮개 앞벽을 뚫음 — pod_pane_t 를 pod_wall 보다 작게"
                assert c.pod_pane_lip >= 0.0 and c.pod_round >= 0.0, "pod_pane_lip · pod_round 는 0 이상"
                end = c.two_offset + c.board_w / 2 + c.pod_clear + c.pod_wall
                assert end <= c.notch_half, f"덮개 끝(|x| = {end:.0f}mm)이 낮춘 벽(반폭 {c.notch_half:.0f}mm) 밖으로 나감"
                if c.pod_pane_t > 0:
                    left = end - c.pod_wall - (c.two_offset + c.pod_pane_half())      # 창 홈 바깥 끝 ~ 덮개 끝벽 안쪽 면
                    assert left >= 1.0 - 1e-9, \
                        f"창 홈 바깥 끝과 덮개 끝벽 안쪽 면 사이에 살이 {left:.2f}mm 뿐(1mm 이상이어야 함) — pod_pane_lip 이나 pod_recess 를 줄일 것"
                if c.pod_screw_x:
                    assert c.pod_screw_grip < c.pod_screw_pilot_len, "덮개 나사 끝이 밑구멍 바닥에 닿음"
                    room = c.two_offset - c.board_w / 2 - c.pod_clear
                    assert c.pod_screw_boss_d / 2 + 1.0 <= c.pod_screw_x <= room - c.pod_screw_head_d / 2 - 2.0, "덮개 나사가 카메라 방이나 서로와 겹침 — pod_screw_x 확인"
                    sink = c.pod_screw_boss_d / 2 - c.pod_screw_a - (c.pod_recess - c.pod_wall)      # 보스가 앞벽 안쪽 면에 파묻힌 깊이(-면 떨어진 틈)
                    # 떨어뜨리는 쪽은 받지 않는다: 머리 둘레 굵은 부분(pod_screw_head_d + 4)이 앞벽에 닿거나 실틈을 남기고, 기본 치수에서는 보스 밑면이 낮춘 테두리의 평평한 윗면을 벗어난다
                    assert sink > 0.3 + 1e-9, \
                        (f"덮개 나사 보스와 앞벽이 {f'{sink:.2f}mm 만 파묻힘' if sink > 1e-9 else f'{-sink:.2f}mm 틈으로 떨어짐' if sink < -1e-9 else '한 줄로 딱 닿음'}"
                         " — 찍거나 깎을 수 없는 꼴. 0.3mm 넘게 파묻히게 pod_screw_a 를 줄일 것")
        d, o = self.display, self.overhead
        aw, ah = d.active_wh
        assert d.outer_wh[0] >= aw and d.outer_wh[1] >= ah, \
            "화면 모듈 바깥 크기가 화면 대각 · 화면비보다 작음 — module_w · module_h 를 그 제품 도면 값으로(모르면 둘 다 0)"
        # 왜곡 없는 렌즈에서 가로 화각이 정해지면 세로 화각은 화소 비율로 정해짐. 실제 광각은 이보다 작을 수만 있음(통형 왜곡).
        v_max = 2 * math.degrees(math.atan(math.tan(math.radians(o.hfov / 2)) * o.v_px / o.h_px))
        assert o.vfov <= v_max + 0.5, \
            f"위 카메라 세로 화각 {o.vfov:g}° 는 가로 {o.hfov:g}° · {o.h_px}×{o.v_px} 화소에서 나올 수 없음(최대 {v_max:.1f}°)"
        if self.display.option == "side_flush":
            assert self.rim.style == "shell", "side_flush 화면은 껍데기(rim.style=shell)의 비스듬한 면이 있어야 함"
        if self.display.option == "side_face_tilt":
            assert self.rim.style == "box_rim", "side_face_tilt 는 box_rim 에만(껍데기 바깥에 선반을 덧댈 수 없음)"


def old_wiring(prm: Params) -> Params:
    """12-22 이전 배선(선반의 Jetson · PoE 스위치 · SMPS)으로 되돌린다 — legacy 프리셋과 12-21 다리 비교(legroom.py)를 그때 조건 그대로 두려고."""
    prm.elec.wiring = "poe_star"
    prm.elec.edge_computer = "jetson"
    return prm


def wall_cam_1222(prm: Params) -> Params:
    """12-22 까지의 손패 카메라 조건(벽 속 2대 · 렌즈 15×Ø14 · 세로 90° · 손패 앞면 벽에서 94 mm)으로 되돌린다 —
    legacy 프리셋, 12-21 다리 비교(legroom.py), 12-22 REXX 계산(rexx_fit.py)을 그때 결과 그대로 두려고."""
    c = prm.camera
    c.layout, c.lens_len, c.lens_d, c.vfov, c.square_px = "two_per_side", 15.0, 14.0, 90.0, False
    prm.tiles.hand_row_center_dist = 272.9
    return prm


def make_params(preset: str = "concept") -> Params:
    """프리셋. concept = 개념도 구조(기본값 그대로), legacy = 12-21 첫 뼈대(상자 위 테두리 · 7인치 모서리 화면 · 가운데 기둥)."""
    assert preset in PRESETS, preset
    prm = Params()
    if preset == "legacy":
        wall_cam_1222(prm)
        prm.camera.layout = "center1"
        prm.rim.style = "box_rim"
        prm.rim.outer_w = 830.0
        prm.rim.h_above_felt = 50.0
        prm.display.option = "corner_top_tilt"
        prm.display.size_inch = 7.0
        prm.display.aspect_h = 9.0
        prm.display.module_w = prm.display.module_h = 0.0   # 7인치는 제품을 안 골라 베젤 8 로 어림(첫 뼈대 때 그대로)
        prm.display.thickness = 18.0
        prm.base.type = "center_column"
        prm.overhead.enabled = False
        old_wiring(prm)
        prm.elec.poe_switch = (160.0, 100.0, 30.0)   # 첫 뼈대 때 짐작 크기(지금 기본은 TL-SG116P 실제 크기 — 가운데 기둥 전자 상자엔 안 들어감)
        prm.elec.smps = (160.0, 98.0, 38.0)
    return prm


# ---------------------------------------------------------------- 표 찍기
GROUP_KO = {"table": "기준 탁자", "mech": "기계 상자", "tiles": "패 · 손패", "rim": "테두리",
            "shell": "껍데기", "camera": "손패 카메라", "display": "화면", "overhead": "위 카메라 아치",
            "elec": "전자 부품", "base": "받침대",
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
