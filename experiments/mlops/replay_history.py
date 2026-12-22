"""과거 학습 후보를 날짜 순서대로 지금 MLOps 파이프라인에 다시 넣어 본다(replay, 2026-12-21). 새 학습 없음 — 남아 있는 ONNX/.pt 만 쓴다.

"처음부터 MLOps(게이트)를 만들었다면 과거 후보마다 게이트가 무엇이라 했을까" 를, history-* 실험(mlflow_history.py)의 후보와
사람 결정(tag adopted)에 나란히 놓는다.

후보마다
  1. 그 시점 운영 조합(ERAS) — 후보 학습이 끝난 시각 직전에 운영 서버에 있던 모델. 근거는 서버 커밋(등록부 provenance introduced_commit)과
     docs/metrics.md 의 운영 배포 머리말(아래 ERAS 의 basis). 그 조합으로 평가 세트 v1 을 한 번 재서 "그 시점 기준" 을 만든다(같은 조합이면 재사용).
  2. 판정 ① 지금 게이트 그대로: 후보 final 만 그 슬롯(env)에 끼워 eval.gate 의 읽기 · 채점 · verdict 를 그 시점 기준과 비교.
     게이트의 "판독에 쓴 모델 파일이 등록부에 있을 것" 이유는 후보 슬롯의 파일에 대해서만 뺀다(후보는 아직 등록 전이므로) — 뺀 이유는 결과에 남긴다.
  3. 판정 ② 학습 안 본 장면 비교: 후보와 그 시점 운영 모델을 각자 "그 장면을 학습에 안 쓴 모델" 로 채점해 같은 장면에서 비교.
     장면마다 쓸 모델(미리 정한 규칙, 결과를 본 뒤 안 바꿈):
        final 이 그 장면을 학습에 안 쓴 것이 코드 · 데이터로 확인되면 final, 아니면 나눔 목록 순서대로 그 장면을 뺀 첫 나눔 모델, 둘 다 없으면 그 장면은 뺌.
        후보 · 운영 둘 다 모델이 있는 장면만 비교한다(장면 무게는 게이트와 같음 — B·C·D 2).
     판정 규칙(게이트와 같은 꼴, eval/scoring.decide 그대로 — 운영 모델 결과를 기준으로): 후보 맞음 ≥ 운영 · unsafe · 틀린 자동 반영 · 앱 기준 둘 ≤ 운영 ·
        패 단위 ≥ 운영 − 0.02 · 후보 오류 0 → 통과.
     덧붙임(판정에 안 씀, 미리 정함): improved = 통과이면서 맞음 · 패 단위 중 하나가 운영보다 높거나 unsafe · 틀린 자동 중 하나가 운영보다 낮음.
     ② 에서 바꾸는 것은 후보 슬롯뿐이다 — 다른 슬롯은 그 시점 운영 모델(평가 세트 사진을 학습한 것) 그대로.
  4. 사람 결정(history tag adopted yes/no)과 ①·② 를 나란히. unknown 은 일치 집계에서 뺀다. 통과 ↔ yes, 실패 ↔ no 이면 일치.
  5. MLflow 실험 "replay-pipeline" 에 후보마다 run(start_time = 원래 후보 학습 끝 시각, tag source_key 로 중복 없음). 다른 실험은 안 건드림.

나눔(fold) 근거(코드 · 데이터에서 확인한 것만):
  검출기 r1~r9  det_kernel*/train_det*.py: part(name) = B·C·D 여섯 장 / 10-31 오전(< 20261031_14) / 오후, fold_a 는 오후 + B·C·D 를, fold_b 는 오전 + B·C·D 를 뺌.
                데이터셋 사진은 data/det/boxes_final.json 의 35장(10-31 · k*) — 11-07 사진은 어느 회차에도 없음(캐글 로그 train/val 장 수가 35장 규칙과 맞음).
  검출기 fb·fb2  det_kernel_fb/train_det_fb.py: fold_am = 오후(+배경)로만 학습(오전 · k 뺌), fold_pm = 오전으로만(오후 · k 뺌), fold_k = 오전 + 오후(k 뺌). 로그 장 수 일치.
  분류기 cls·cls2~7  train.py / det_eval.classifiers: <tag>_<part> = part(bcd · am · pm) 사진을 뺀 묶음, _all = 전부. 합성 재료(data/synth/mat) · 세운 크롭 ·
                review.extra 에 11-07 사진 없음(코드 주석 "11-06·11-07 사진은 … 어느 나눔에도 없어"). cls7 만 --red5 로 11-06 · 11-07 크롭을 모든 묶음에 더함 → cls7 은 11-07 장면 ② 에서 뺌.
  역할 v2 계열  role_v2_train.cv: fold_<1031am|1031pm|1107am|1107pm> = fold_of(name) 이 그것인 장면을 뺌, _all = 전부. 라벨(labels_v2.json)에 B·C·D(k*) 없음 → B·C·D 는 final.
  역할 rot(운영 11-05~11-09)  role_set.py --save-folds: role_fold_<am|pmA|pmB>_synth3_rot_folds.pt = rs.folds(labels.json 25장)의 그 묶음을 뺌 → tile-roles-rot_fold_*.onnx.
                라벨 labels.json 은 10-31 25장뿐(11-05 학습) → B·C·D · 11-07 은 final.
  역할 .pt → ONNX 는 role_export.py --seeds-out(운영 v3r15d 와 같은 경로 — _all · fold_1031am 을 내보내 운영 ONNX 와 출력 차 0 · argmax 차 0 확인).

  python -X utf8 experiments/mlops/replay_history.py plan                 후보 · 시점 조합 · 장면별 모델 · 할 일 수
  python -X utf8 experiments/mlops/replay_history.py run [--only det,cls,role]   빠진 판독만 차례로(하나씩, 결과는 replay_runs/cache/ 에 — 다시 돌리면 건너뜀)
  python -X utf8 experiments/mlops/replay_history.py judge                판정 → replay_runs/results.json · results.md
  python -X utf8 experiments/mlops/replay_history.py log                  MLflow "replay-pipeline" 에 기록(있는 run 은 건너뜀, --reset 이면 이 실험 run 만 지우고 다시)

서버 코드는 시험 worktree(C:/Users/jjh7757/dev/mahjong-recognizer-replay, origin/master 0fe4784 detached)에서 읽는다 — 원래 체크아웃은 읽기만.
그 worktree 의 app/assets 에 등록부 파일을 sha256 확인 뒤 복사한다(.gitignore 대상, 커밋 없음). Claude API 등 외부 호출 · 캐글 · S3 없음.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
TC = REPO / "experiments" / "tile_classifier"
DET = TC / "data" / "det"
SB = TC / "server_bench" / "models"
ROLE_V2 = TC / "data" / "role" / "v2"
EVALSET = HERE / "evalset_v1"
OUT = HERE / "replay_runs"
CACHE = OUT / "cache"
MODELS = OUT / "models"
SERVER_MAIN = Path("C:/Users/jjh7757/dev/mahjong-recognizer")
SERVER_WT = Path(os.environ.get("REPLAY_SERVER_WORKTREE", "C:/Users/jjh7757/dev/mahjong-recognizer-replay"))
TRACKING = "sqlite:///" + (HERE / "mlflow.db").as_posix()
ARTIFACTS = HERE / "mlartifacts"
EXP = "replay-pipeline"
THREADS = 2  # 게이트 기본과 같음
SLOTS = {"det": "LOCAL_DET_MODEL", "seat": "LOCAL_SEAT_MODEL", "cls": "LOCAL_CLS_MODEL", "cls2": "LOCAL_ALT_CLS_MODEL", "role": "LOCAL_ROLE_MODEL"}
NONE = "NONE"  # 그 슬롯 모델 없음(파일이 없으면 서버가 끈다: seat → 검출기 DET 로, cls2 → 2순위 신호 없음)
BORROWED_D = HERE / "retrain_runs" / "test-a-r8" / "gate.json"  # 운영 조합 D(= 지금 등록부 active)로 잰 게이트 — 다시 안 돌리고 베껴 씀
os.environ.setdefault("MLFLOW_DISABLE_AGENT_HINT", "1")


def sha256_file(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


_SHA: dict = {}


def fsha(p: str) -> str | None:
    if p == NONE:
        return None
    if p not in _SHA:
        _SHA[p] = sha256_file(Path(p))
    return _SHA[p]


def write_json(p: Path, obj) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    with open(p, "w", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps(obj, ensure_ascii=False, indent=1) + "\n")


def rel(p) -> str:
    try:
        return Path(p).resolve().relative_to(REPO).as_posix()
    except ValueError:
        return Path(p).as_posix()


# ---------------------------------------------------------------- 등록부 파일(시험 worktree app/assets)
def registry() -> dict:
    return {m["name"]: m for m in json.loads((SERVER_WT / "models" / "registry.json").read_text(encoding="utf-8"))["models"]}


def asset(name: str) -> str:
    """등록부 이름 → 시험 worktree app/assets 의 파일(없으면 원래 체크아웃 app/assets 에서 sha256 같을 때만 복사)."""
    m = registry()[name]
    dst = SERVER_WT / m["file"]
    if not (dst.exists() and dst.stat().st_size == m["bytes"] and sha256_file(dst) == m["sha256"]):
        src = SERVER_MAIN / m["file"]
        if not (src.exists() and sha256_file(src) == m["sha256"]):
            raise SystemExit(f"{name} 파일을 로컬에서 sha256 맞게 못 찾음: {src}")
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(src, dst)
    return str(dst)


# ---------------------------------------------------------------- 그 시점 운영 조합
ERAS = {
    "A": dict(slots={"det": "tile-yolo26n", "seat": None, "cls": "tile-cls-mnv3s", "cls2": None, "role": "tile-roles"},
              span="11-02 ~ 11-05 오전",
              basis="11-02 운영 33f60ee(자체 모델 전용 판독 API) — 모델 파일은 80d48ac(11-02 11:57)가 넣은 tile-yolo26n(2회차) · tile-cls-mnv3s(v1), "
                    "자리 검출기(회전 상자) · 역할 모델은 11-05 b57e2ce 배포 전이라 없음. 역할 슬롯은 지금 게이트 경로(read_roles)가 역할 모델을 요구해 "
                    "가장 이른 운영 역할 모델 tile-roles(9칸, b57e2ce)를 대역으로 씀(그 시점엔 없던 것 — 후보와 운영이 같은 대역을 씀)",
              standin=["role"]),
    "B": dict(slots={"det": "tile-yolo26n", "seat": "tile-obb-r8", "cls": "tile-cls-mnv3s", "cls2": None, "role": "tile-roles-rot"},
              span="11-05 14시 ~ 11-07 07:30",
              basis="11-05 운영 b57e2ce(tile-obb-r8) → bacd3f6(14:09, 역할 tile-roles-rot) 배포(metrics 머리말 '2026-11-05 운영 bacd3f6 배포'). "
                    "분류기는 v1 그대로(v2 는 11-07 08e44b0 배포), 2순위 분류기 tile-cls-alt(c4484dd)는 feat/cls-alt 에만 있고 운영 미반영 → 없음"),
    "C": dict(slots={"det": "tile-yolo26n", "seat": "tile-obb-r8", "cls": "tile-cls-mnv3s-v2", "cls2": "tile-cls-alt-v2", "role": "tile-roles-rot"},
              span="11-07 07:30 ~ 11-08",
              basis="metrics 머리말 '2026-11-07 07:30 운영 08e44b0 배포' — v2 분류기(cls4_all) · 2순위 alt-v2, 역할은 tile-roles-rot 그대로"),
    "C2": dict(slots={"det": "tile-yolo26n", "seat": "tile-obb-r8", "cls": "tile-cls-mnv3s-v3", "cls2": "tile-cls-alt-v3", "role": "tile-roles-rot"},
               span="11-08 ~ 11-09 20:19",
               basis="metrics 머리말 '2026-11-08 운영 641681b 배포'(분류기 v3 = cls6) — 역할 v3r15d 는 11-09 20:19 596101e 배포 전이라 tile-roles-rot"),
    "D": dict(slots={"det": "tile-yolo26n", "seat": "tile-obb-r8", "cls": "tile-cls-mnv3s-v3", "cls2": "tile-cls-alt-v3", "role": "tile-roles-v3r15d"},
              span="11-09 20:19 ~ 지금",
              basis="metrics 머리말 '2026-11-09 20:19 운영 596101e 배포'(역할 v3r15d) 뒤 판독 모델은 바뀌지 않음 = 지금 등록부 active"),
}


def era_env(era: str) -> dict:
    return {SLOTS[k]: (asset(v) if v else NONE) for k, v in ERAS[era]["slots"].items()}


# ---------------------------------------------------------------- 장면 나눔
def scenes() -> list[dict]:
    return json.loads((EVALSET / "manifest.json").read_text(encoding="utf-8"))["scenes"]


BCD = {"k25", "k28", "k15", "k26", "k12", "k16"}


def half(name: str) -> str:
    """bcd / 1031am / 1031pm / 1107am / 1107pm (det·cls 의 part 와 같은 경계: 10-31 은 이름 < 20261031_14 이면 오전)."""
    if name in BCD:
        return "bcd"
    day = name[:8]
    return ("1031" if day == "20261031" else "1107" if day == "20261107" else day) + ("am" if name[9:11] < "14" else "pm")


DET_PHOTOS = set(json.loads((DET / "boxes_final.json").read_text(encoding="utf-8")))  # 검출기 데이터셋 사진 35장(2회차부터, 1회차 boxes.json 도 같은 35장)
ROT_LABELS = sorted(json.loads((TC / "data" / "role" / "labels.json").read_text(encoding="utf-8")))  # 역할 rot 학습 사진 25장


def rot_fold(name: str) -> str | None:
    """role_set.folds 와 같음: 오전 / 오후 앞 절반 pmA / 뒤 절반 pmB(labels.json 25장 기준)."""
    am = sorted(n for n in ROT_LABELS if n[9:11] < "14")
    pm = sorted(n for n in ROT_LABELS if n[9:11] >= "14")
    for k, ns in (("am", am), ("pmA", pm[: len(pm) // 2]), ("pmB", pm[len(pm) // 2:])):
        if name in ns:
            return k
    return None


def fam_det_r(name: str) -> tuple[bool, list[tuple[str, bool]]]:
    """(final 이 안 본 장면인가, [(나눔, 이 장면을 뺐나)]) — det_kernel*/train_det*.py FOLDS = fold_a: (pm, bcd) · fold_b: (am, bcd)."""
    h = half(name)
    return name not in DET_PHOTOS, [("fold_a", h in ("1031pm", "bcd")), ("fold_b", h in ("1031am", "bcd"))]


def fam_det_fb(name: str) -> tuple[bool, list[tuple[str, bool]]]:
    """det_kernel_fb/train_det_fb.py FOLDS — fold_am 학습 = 오후(+배경), fold_pm 학습 = 오전, fold_k 학습 = 오전 + 오후. k = B·C·D + k00·k04·k20·k24."""
    h = half(name)
    return name not in DET_PHOTOS, [("fold_am", h in ("1031am", "bcd")), ("fold_pm", h in ("1031pm", "bcd")), ("fold_k", h == "bcd")]


def fam_cls(seen_1107: bool):
    def f(name: str) -> tuple[bool, list[tuple[str, bool]]]:
        h = half(name)
        unseen = h.startswith("1107") and not seen_1107
        return unseen, [("am", h == "1031am"), ("pm", h == "1031pm"), ("bcd", h == "bcd")]
    return f


def fam_role_v2(name: str) -> tuple[bool, list[tuple[str, bool]]]:
    h = half(name)
    return h == "bcd", [(f"fold_{k}", h == k) for k in ("1031am", "1031pm", "1107am", "1107pm")]


def fam_role_rot(name: str) -> tuple[bool, list[tuple[str, bool]]]:
    k = rot_fold(name)
    return name not in ROT_LABELS, [(f"fold_{x}", k == x) for x in ("am", "pmA", "pmB")]


def pick(fam, files: dict, name: str) -> tuple[str, str] | None:
    """미리 정한 규칙: final 이 안 본 장면이면 final, 아니면 그 장면을 뺀 첫 나눔, 없으면 None. (모델 키, 파일)."""
    unseen, folds = fam(name)
    if unseen and files.get("final"):
        return "final", files["final"]
    for k, held in folds:
        if held and files.get(k):
            return k, files[k]
    return None


# ---------------------------------------------------------------- 후보
def det_files(d: str, folds: tuple) -> dict:
    o = DET / d / "out"
    return {"final": str(o / "final.onnx"), **{k: str(o / f"{k}.onnx") for k in folds}}


def cls_files(tag: str) -> dict:
    return {"final": str(SB / f"{tag}_all.onnx"), **{k: str(SB / f"{tag}_{k}.onnx") for k in ("am", "pm", "bcd")}}


def role_files(tag: str, root: Path = ROLE_V2) -> dict:
    """역할 v2 계열 .pt → replay_runs/models/<tag>_<fold>.onnx(내보내기는 ensure_role_onnx)."""
    out = {"final": f"pt:{root / f'role_v2_{tag}_all.pt'}"}
    for k in ("1031am", "1031pm", "1107am", "1107pm"):
        out[f"fold_{k}"] = f"pt:{root / f'role_v2_{tag}_fold_{k}.pt'}"
    return out


R = "fold_a", "fold_b"
FB = "fold_am", "fold_pm", "fold_k"
INCUMBENT = {  # 그 시점 운영 모델의 final + 나눔(② 의 운영 쪽) — (나눔 규칙, 파일, 설명[, 끼울 슬롯 — 없으면 후보와 같은 슬롯])
    ("det", "A"): (fam_det_r, det_files("kaggle_out_r2", R), "tile-yolo26n(2회차, kaggle_out_r2)"),
    ("seat", "A"): (fam_det_r, det_files("kaggle_out_r2", R), "자리 검출기 없음 → 2회차 검출기(tile-yolo26n, kaggle_out_r2)가 자리 판독(LOCAL_DET_MODEL 자리)", "det"),
    ("seat", "B"): (fam_det_r, det_files("kaggle_out_r8", R), "tile-obb-r8(8회차, kaggle_out_r8)"),
    ("cls", "B"): (fam_cls(False), {"final": "reg:tile-cls-mnv3s", **{k: str(SB / f"cls_{k}.onnx") for k in ("am", "pm", "bcd")}},
                   "tile-cls-mnv3s(v1 = cls_all, 나눔 cls_am·pm·bcd — det_eval.classifiers)"),
    ("cls", "C"): (fam_cls(False), cls_files("cls4"), "tile-cls-mnv3s-v2(cls4_all, 나눔 cls4_*)"),
    ("cls", "D"): (fam_cls(False), cls_files("cls6"), "tile-cls-mnv3s-v3(cls6_all, 나눔 cls6_*)"),
    ("role", "C2"): (fam_role_rot, {"final": "reg:tile-roles-rot", **{f"fold_{k}": str(SB / f"tile-roles-rot_fold_{k}.onnx") for k in ("am", "pmA", "pmB")}},
                     "tile-roles-rot(나눔 tile-roles-rot_fold_am·pmA·pmB — role_fold_*_synth3_rot_folds.pt)"),
    ("role", "D"): (fam_role_v2, role_files("nostaged_v3r15d") | {"final": "reg:tile-roles-v3r15d"}, "tile-roles-v3r15d(나눔 role_v2_nostaged_v3r15d_fold_*)"),
}


def incumbent(c: dict) -> tuple:
    t = INCUMBENT[(c["slot"], c["era"])]
    return t[0], t[1], t[2], (t[3] if len(t) > 3 else c["slot"])


def C(group, hkey, label, slot, era, fam, files, note=None):
    return dict(group=group, history_key=hkey, label=label, slot=slot, era=era, fam=fam, files=files, note=note)


CANDIDATES = [
    # 검출기(축 상자 YOLO26n, 자리 판독 검출 슬롯이 비어 있던 때 → LOCAL_DET_MODEL 자리)
    C("det", "det/kaggle_out_fb", "앞면·뒷면 2종 1차(fb)", "det", "A", fam_det_fb, det_files("kaggle_out_fb", FB),
      "출력 1×6×N(앞면·뒷면 2종) — 지금 detect() 는 4번 칸(앞면 점수)만 읽고 뒷면 칸은 안 씀(코드 고침 없음)"),
    C("det", "det/kaggle_out_fb2_v1data", "앞면·뒷면 2종 2차 첫 제출(1차 데이터로 돈 무효판)", "det", "A", fam_det_fb, det_files("kaggle_out_fb2_v1data", FB),
      "출력 1×6×N — 앞면 점수만"),
    C("det", "det/kaggle_out_fb2", "앞면·뒷면 2종 2차(fb2)", "det", "A", fam_det_fb, det_files("kaggle_out_fb2", FB), "출력 1×6×N — 앞면 점수만"),
    C("det", "det/kaggle_out_r3", "3회차(白 붙여넣기 __b)", "det", "A", fam_det_r, det_files("kaggle_out_r3", R),
      "__b 증강이 시험 사진 白 을 학습 사본에 붙인 누수(det_kernel 주석) — ② 가 낙관적일 수 있음"),
    C("det", "det/kaggle_out_r4_stale", "4회차 첫 제출(3회차 데이터로 돈 판)", "det", "A", fam_det_r, det_files("kaggle_out_r4_stale", R),
      "3회차와 같은 데이터(__b 누수 같음)"),
    C("det", "det/kaggle_out_r4", "4회차(테두리 白 __ra·__rb)", "det", "A", fam_det_r, det_files("kaggle_out_r4", R)),
    C("det", "det/kaggle_out_r5", "5회차(+ 흰 물체)", "det", "A", fam_det_r, det_files("kaggle_out_r5", R)),
    C("det", "det/kaggle_out_r6", "6회차(앞면·뒷면 2종 축 상자)", "det", "A", fam_det_r, det_files("kaggle_out_r6", R), "출력 1×6×N — 앞면 점수만"),
    # 자리 검출기(회전 상자 OBB) — LOCAL_SEAT_MODEL
    C("det", "det/kaggle_out_r7", "7회차(OBB)", "seat", "A", fam_det_r, det_files("kaggle_out_r7", R)),
    C("det", "det/kaggle_out_r8", "8회차(OBB + 재색칠)", "seat", "A", fam_det_r, det_files("kaggle_out_r8", R)),
    C("det", "det/kaggle_out_r9", "9회차(장면 합성 사전학습)", "seat", "B", fam_det_r, det_files("kaggle_out_r9", R),
      "사전학습 합성 풀 a·b 는 그 나눔이 뺀 사진의 재료를 뺌(scene_synth.POOLS) · final 은 풀 all"),
    # 분류기 — LOCAL_CLS_MODEL(2순위 alt 슬롯은 답에 영향 없음 — signals 만, 그 시점 운영 그대로)
    C("cls", "cls/harvest_obb/results.json", "cls2 세운 크롭", "cls", "B", fam_cls(False), cls_files("cls2")),
    C("cls", "cls/synth/results.json", "cls3 장면 합성 사전학습", "cls", "B", fam_cls(False), cls_files("cls3")),
    C("cls", "cls/synth/results_cls4.json", "cls4 합성 사전학습 새 씨드", "cls", "B", fam_cls(False), cls_files("cls4")),
    C("cls", "cls/synth/results_cls5.json", "cls5 180° 뒤집기", "cls", "C", fam_cls(False), cls_files("cls5")),
    C("cls", "cls/synth/results_cls6.json", "cls6 180° 뒤집기 + 라벨 고침", "cls", "C", fam_cls(False), cls_files("cls6")),
    C("cls", "cls/synth/results_cls7.json", "cls7 매장 적5 크롭 더함", "cls", "D", fam_cls(True), cls_files("cls7"),
      "--red5 로 11-06·11-07 5 계열 크롭을 모든 묶음(나눔 포함)에 더함 → 11-07 장면은 ② 에서 뺌"),
    # 역할 모델 — LOCAL_ROLE_MODEL
    C("role", "roles/v2/cv_staged.json", "역할 v2 staged", "role", "C2", fam_role_v2, role_files("staged")),
    C("role", "roles/v2/cv_nostaged.json", "역할 v2 nostaged", "role", "C2", fam_role_v2, role_files("nostaged")),
    C("role", "roles/v2/cv_nostaged_syn5000.json", "역할 v2 합성 5000", "role", "C2", fam_role_v2, role_files("nostaged_syn5000")),
    C("role", "roles/v2/kaggle_v3/out/cv_nostaged_v3pre.json", "역할 v3pre(캐글)", "role", "C2", fam_role_v2,
      role_files("nostaged_v3pre", ROLE_V2 / "kaggle_v3" / "out")),
    C("role", "roles/v2/cv_nostaged_v3r15.json", "역할 v3r15", "role", "C2", fam_role_v2, role_files("nostaged_v3r15")),
    C("role", "roles/v2/cv_nostaged_v3r15b.json", "역할 v3r15b", "role", "C2", fam_role_v2, role_files("nostaged_v3r15b")),
    C("role", "roles/v2/cv_nostaged_v3r15c.json", "역할 v3r15c", "role", "C2", fam_role_v2, role_files("nostaged_v3r15c")),
    C("role", "roles/v2/cv_nostaged_v3r15d.json", "역할 v3r15d", "role", "C2", fam_role_v2, role_files("nostaged_v3r15d")),
    C("role", "roles/v2/cv_nostaged_v3r15d_s10.json", "역할 v3r15d 씨드 10(잡음 확인)", "role", "C2", fam_role_v2, role_files("nostaged_v3r15d_s10")),
    C("role", "roles/v2/cv_nostaged_v3r15d_s20.json", "역할 v3r15d 씨드 20(잡음 확인)", "role", "C2", fam_role_v2, role_files("nostaged_v3r15d_s20")),
    C("role", "roles/v2/cv_nostaged_v3r15dfix.json", "역할 v3r15dfix", "role", "D", fam_role_v2, role_files("nostaged_v3r15dfix")),
    C("role", "roles/v2/cv_nostaged_v3r15d_rerun1116.json", "역할 v3r15d 지금 라벨로 다시(M0)", "role", "D", fam_role_v2, role_files("nostaged_v3r15d_rerun1116")),
    C("role", "roles/v2/cv_nostaged_pairM1.json", "역할 짝 M1", "role", "D", fam_role_v2, role_files("nostaged_pairM1")),
    C("role", "roles/v2/cv_nostaged_pairM2.json", "역할 짝 M2", "role", "D", fam_role_v2, role_files("nostaged_pairM2")),
]
SKIPPED = [  # 재생 못 한 후보와 이유(history 키, 이름, 사람 결정은 history 에서 읽음)
    ("det/kaggle_out", "검출기 1회차", "그 시점(11-02 00시) 운영에 자체 판독 모델이 없었다(Gemini 판독) — 바꿔 끼울 운영 모델 · 기준이 없음"),
    ("det/kaggle_out_r2", "검출기 2회차", "그 시점(11-02 09시) 운영에 자체 판독 모델이 없었다 — 이 후보가 첫 자체 모델(11-02 80d48ac)이라 기준이 없음"),
    ("roles/v2/cv_nostaged_v3r15e.json", "역할 v3r15e", "출력 7칸(7번째 역할 none, ROLE_NONE=1 — role_v3r15e_run.py) — 지금 서버 roles.ROLES 는 6칸이라 "
     "argmax 7번째가 나오면 색인 오류. 서버 코드를 고쳐야 해서 재생 안 함(내보낸 ONNX tile-roles-v3r15e.onnx 도 probs [.., n, 7])"),
    ("roles/cv.json", "패치 역할 분류기(role_train.py)", "그림 패치 분류기 — 지금 서버 RoleNet 은 상자 토큰 집합 ONNX(x[1,N,feat])만 받고 이 모델의 ONNX · 내보내기 경로가 없음"),
    ("roles/set_cv*.json", "집합 역할 모델 set_cv 20개(role_set.py)", "history adopted=unknown(실행별 채택 판정 없음) · 실행별 final 가중치가 남은 것은 일부(role_all*.pt)라 "
                                                                     "어느 결과 파일의 모델인지 이름으로 확정할 수 없음 — 운영에 들어간 tile-roles · tile-roles-rot 은 운영 조합(A · B · C)으로만 씀"),
]


# ---------------------------------------------------------------- 파일 해석(reg: 등록부, pt: 역할 .pt → ONNX)
def ensure_role_onnx(pt: Path) -> str:
    dst = MODELS / (pt.stem + ".onnx")
    if not dst.exists():
        if not pt.exists():
            raise FileNotFoundError(pt)
        print(f"  역할 내보내기 {rel(pt)} → {rel(dst)}", flush=True)
        r = subprocess.run([sys.executable, "-I", "-X", "utf8", str(TC / "role_export.py"), str(pt), str(dst), "--seeds-out"],
                           capture_output=True, text=True, encoding="utf-8", errors="replace")
        if r.returncode != 0 or not dst.exists():
            raise SystemExit(f"역할 내보내기 실패 {pt}\n{r.stdout[-2000:]}\n{r.stderr[-2000:]}")
    return str(dst)


def resolve(f: str | None) -> str | None:
    if f is None:
        return None
    if f.startswith("reg:"):
        return asset(f[4:])
    if f.startswith("pt:"):
        p = Path(f[3:])
        return ensure_role_onnx(p) if p.exists() else None
    return f if Path(f).exists() else None


# ---------------------------------------------------------------- 판독 일(job) — 조합 × 장면
def job_key(env: dict, names: list[str]) -> str:
    sig = {k: fsha(v) for k, v in sorted(env.items())}
    return hashlib.sha256(json.dumps([sig, sorted(names)], sort_keys=True).encode()).hexdigest()[:20]


def cached(env: dict, names: list[str]) -> dict | None:
    p = CACHE / f"{job_key(env, names)}.json"
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else None


def run_job(env: dict, names: list[str], label: str) -> dict:
    key = job_key(env, names)
    out = CACHE / f"{key}.json"
    if out.exists():
        return json.loads(out.read_text(encoding="utf-8"))
    jobf = CACHE / f"{key}.job.json"
    write_json(jobf, {"env": env, "names": names, "out": str(out), "label": label})
    cenv = {k: v for k, v in os.environ.items() if k not in SLOTS.values() and k != "MLFLOW_TRACKING_URI" and not k.startswith("LOCAL_")}
    cenv.update(env)
    cenv["PYTHONIOENCODING"] = "utf-8"
    t0 = time.time()
    print(f"[판독] {label} · 장면 {len(names)} · {key}", flush=True)
    logf = CACHE / f"{key}.log"
    with open(logf, "w", encoding="utf-8") as f:
        r = subprocess.run([sys.executable, "-X", "utf8", str(Path(__file__).resolve()), "_read", str(jobf)], cwd=SERVER_WT, env=cenv,
                           stdout=f, stderr=subprocess.STDOUT)
    if r.returncode != 0 or not out.exists():
        raise SystemExit(f"판독 실패({r.returncode}) — {logf}")
    res = json.loads(out.read_text(encoding="utf-8"))
    print(f"   {time.time() - t0:.0f}초 · 맞음 {sum(x['ok'] * x['w'] for x in res['rows'])}/{sum(x['w'] for x in res['rows'])}", flush=True)
    return res


def child_read(jobf: str) -> None:
    """시험 worktree 에서: eval.gate 의 read_all 을 장면 부분 집합으로(판독기 한 번 만들기 · 읽기 경로 · 채점은 게이트 그대로)."""
    job = json.loads(Path(jobf).read_text(encoding="utf-8"))
    sys.path.insert(0, str(SERVER_WT))
    from eval import gate

    manifest, bad = gate.load_evalset(EVALSET)
    if bad:
        raise SystemExit(f"평가 세트 확인 실패: {bad}")
    want = set(job["names"])
    sub = {**manifest, "scenes": [s for s in manifest["scenes"] if s["name"] in want]}
    assert len(sub["scenes"]) == len(want), "평가 세트에 없는 장면"
    t0 = time.time()
    rows, models = gate.read_all(EVALSET, sub, THREADS, False)
    write_json(Path(job["out"]), {"label": job["label"], "env": {k: (rel(v) if v != NONE else NONE) for k, v in job["env"].items()},
                                  "env_sha256": {k: fsha(v) for k, v in job["env"].items()}, "names": sorted(want), "rows": rows, "models": models,
                                  "git_sha": gate.git_sha(), "measured_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "duration_s": round(time.time() - t0, 1),
                                  "threads": THREADS})


def borrow_d(env: dict, names: list[str]) -> None:
    """운영 조합 D 전체 판독은 retrain 시험 A(test-a-r8, 같은 모델 sha256 · 읽기 경로 같은 d159260)의 게이트 보고서를 베껴 캐시에 둔다."""
    out = CACHE / f"{job_key(env, names)}.json"
    if out.exists() or not BORROWED_D.exists():
        return
    g = json.loads(BORROWED_D.read_text(encoding="utf-8"))
    want = {SLOTS[k]: v["sha256"] for k, v in g["models"].items() if v}
    have = {k: fsha(v) for k, v in env.items()}
    if want != have or sorted(r["name"] for r in g["scenes"]) != sorted(names) or g["config"]["threads"] != THREADS:
        print("  test-a-r8 게이트 보고서가 조합 D 와 안 맞아 베끼지 않음", flush=True)
        return
    write_json(out, {"label": "era D 전체(베낌)", "env": {k: rel(v) for k, v in env.items()}, "env_sha256": have, "names": sorted(names), "rows": g["scenes"],
                     "models": g["models"], "git_sha": g["git_sha"], "measured_at": g["measured_at"], "borrowed_from": rel(BORROWED_D),
                     "borrow_note": "retrain.py 시험 A(후보 = 운영 r8, 등록부 · 코드 그대로)의 게이트 — d159260 과 0fe4784 의 app/ 차이는 main.py 접근 로그뿐(읽기 경로 같음)"})


# ---------------------------------------------------------------- 계획
def plan_jobs(only: set[str] | None = None) -> list[tuple[dict, list[str], str]]:
    names = [s["name"] for s in scenes()]
    jobs: list = []
    seen = set()

    def add(env, ns, label):
        k = job_key(env, ns)
        if k not in seen:
            seen.add(k)
            jobs.append((env, ns, label))

    for c in CANDIDATES:
        if only and c["group"] not in only:
            continue
        base = era_env(c["era"])
        add(base, names, f"시점 {c['era']} 운영 조합 전체")
        final = resolve(c["files"]["final"])
        if final:
            add({**base, SLOTS[c["slot"]]: final}, names, f"{c['label']} final(①)")
        inc_fam, inc_files, _, inc_slot = incumbent(c)
        for side, fam, files, slot in (("후보", c["fam"], c["files"], c["slot"]), ("운영", inc_fam, inc_files, inc_slot)):
            by: dict = {}
            for n in names:
                p = pick(fam, files, n)
                if p and p[0] != "final":
                    by.setdefault(p, []).append(n)
            for (k, f), ns in by.items():
                fp = resolve(f)
                if fp:
                    add({**base, SLOTS[slot]: fp}, ns, f"{c['label'] if side == '후보' else '운영 ' + c['era'] + ' ' + c['slot']} {k}(②)")
    return jobs


def cmd_plan(a) -> None:
    names = [s["name"] for s in scenes()]
    for c in CANDIDATES:
        inc_fam, inc_files, inc_note, _ = incumbent(c)
        print(f"{c['history_key']:52s} {c['label']} · 슬롯 {c['slot']} · 시점 {c['era']} · 운영 쪽 {inc_note}")
        cnt: dict = {}
        for n in names:
            pc, pi = pick(c["fam"], c["files"], n), pick(inc_fam, inc_files, n)
            key = (pc[0] if pc else "-", pi[0] if pi else "-")
            cnt[key] = cnt.get(key, 0) + 1
        print("    장면별(후보 모델, 운영 모델):", cnt)
    jobs = plan_jobs(set(a.only.split(",")) if a.only else None)
    todo = [j for j in jobs if cached(j[0], j[1]) is None]
    print(f"판독 일 {len(jobs)} · 남은 것 {len(todo)} · 남은 장면-판독 {sum(len(j[1]) for j in todo)}")


def cmd_run(a) -> None:
    only = set(a.only.split(",")) if a.only else None
    names = [s["name"] for s in scenes()]
    borrow_d(era_env("D"), names)
    jobs = plan_jobs(only)
    todo = [j for j in jobs if cached(j[0], j[1]) is None]
    print(f"판독 일 {len(jobs)} · 남은 것 {len(todo)}", flush=True)
    t0 = time.time()
    for i, (env, ns, label) in enumerate(todo, 1):
        print(f"({i}/{len(todo)}) 지난 {time.time() - t0:.0f}초", flush=True)
        run_job(env, ns, label)
    print(f"끝 {time.time() - t0:.0f}초")


# ---------------------------------------------------------------- 판정
def history_runs() -> dict:
    from mlflow.tracking import MlflowClient
    import mlflow

    mlflow.set_tracking_uri(TRACKING)
    c = MlflowClient()
    out = {}
    for name in ("history-tile-det", "history-tile-cls", "history-tile-roles"):
        e = c.get_experiment_by_name(name)
        for r in c.search_runs([e.experiment_id], max_results=5000):
            if "mlflow.parentRunId" not in r.data.tags:
                out[r.data.tags["source_key"]] = dict(run_id=r.info.run_id, experiment=name, start=r.info.start_time, end=r.info.end_time,
                                                      adopted=r.data.tags.get("adopted"), adopted_note=r.data.tags.get("adopted_note"),
                                                      tables=r.data.tags.get("metrics_tables"))
    return out


def gate_mod():
    sys.path.insert(0, str(SERVER_WT))
    from eval import gate, scoring

    return gate, scoring


def summ_of(rows: list[dict]) -> dict:
    _, scoring = gate_mod()
    return scoring.summary(rows)


def cmd_judge(a) -> None:
    gate, scoring = gate_mod()
    man = json.loads((EVALSET / "manifest.json").read_text(encoding="utf-8"))
    set_sha = man["set_sha256"]
    names = [s["name"] for s in man["scenes"]]
    hist = history_runs()
    idx = cache_index()
    results = []
    for c in sorted(CANDIDATES, key=lambda c: hist[c["history_key"]]["end"]):
        h = hist[c["history_key"]]
        base_env = era_env(c["era"])
        base = cached(base_env, names)
        r = dict(candidate=c["history_key"], label=c["label"], group=c["group"], slot=c["slot"], env=SLOTS[c["slot"]], era=c["era"],
                 era_models={k: v for k, v in ERAS[c["era"]]["slots"].items()}, era_basis=ERAS[c["era"]]["basis"], era_span=ERAS[c["era"]]["span"],
                 era_standin=ERAS[c["era"]].get("standin", []), human=h["adopted"], human_note=h["adopted_note"], history_run_id=h["run_id"],
                 history_experiment=h["experiment"], trained_end=datetime.fromtimestamp(h["end"] / 1000).astimezone().isoformat(timespec="seconds"),
                 trained_end_ms=h["end"], note=c.get("note"), metrics_tables=h["tables"])
        # ① 지금 게이트 그대로
        final = resolve(c["files"]["final"])
        g1 = None
        if base and final:
            cand = cached({**base_env, SLOTS[c["slot"]]: final}, names)
            if cand:
                bs, cs = summ_of(base["rows"]), summ_of(cand["rows"])
                probs = gate.model_problems(cand["models"])
                slot_key = c["slot"]
                dropped = [p for p in probs if p.startswith(f"{slot_key} 모델 ")]
                kept = [p for p in probs if p not in dropped]
                v = gate.verdict(cs, set_sha, {"summary": bs, "evalset_set_sha256": set_sha}, kept)
                g1 = dict(pass_=v["pass"], reasons=v["reasons"], registry_reason_dropped=dropped, cand=cs, base=bs,
                          cand_file=rel(final), cand_sha256=fsha(final), base_borrowed=base.get("borrowed_from"),
                          fails=[x["name"] for x in cand["rows"] if not x["ok"]], base_fails=[x["name"] for x in base["rows"] if not x["ok"]])
        r["gate"] = g1
        # ② 학습 안 본 장면
        inc_fam, inc_files, inc_note, inc_slot = incumbent(c)
        crow, irow, used, skipped = [], [], [], []
        for n in names:
            pc, pi = pick(c["fam"], c["files"], n), pick(inc_fam, inc_files, n)
            fc = resolve(pc[1]) if pc else None
            fi = resolve(pi[1]) if pi else None
            if not (fc and fi):
                skipped.append(n)
                continue
            jc = find_row(idx, {**base_env, SLOTS[c["slot"]]: fc}, n)
            ji = find_row(idx, {**base_env, SLOTS[inc_slot]: fi}, n)
            if jc is None or ji is None:
                skipped.append(n)
                continue
            crow.append(jc)
            irow.append(ji)
            used.append(dict(scene=n, cand=pc[0], inc=pi[0]))
        g2 = None
        if crow:
            cs2, is2 = scoring.summary(crow), scoring.summary(irow)
            ok, why = scoring.decide(cs2, is2, "same", "same")
            cr, ir = cs2["hit"] / cs2["want"], is2["hit"] / is2["want"]
            improved = ok and (cs2["ok"] > is2["ok"] or cr > ir or cs2["unsafe"] < is2["unsafe"] or cs2["bad_auto"] < is2["bad_auto"])
            g2 = dict(pass_=ok, reasons=why, improved=improved, n_scenes=len(crow), weight=cs2["n"], cand=cs2, inc=is2, inc_note=inc_note,
                      scenes=used, skipped=skipped, cand_fails=[x["name"] for x in crow if not x["ok"]], inc_fails=[x["name"] for x in irow if not x["ok"]])
        r["heldout"] = g2
        hd = {"yes": True, "no": False}.get(h["adopted"])
        r["agree_gate"] = None if hd is None or g1 is None else (g1["pass_"] == hd)
        r["agree_heldout"] = None if hd is None or g2 is None else (g2["pass_"] == hd)
        results.append(r)
    skipped = [dict(candidate=k, label=l, reason=why, human=(hist.get(k) or {}).get("adopted"),
                    trained_end=datetime.fromtimestamp(hist[k]["end"] / 1000).astimezone().isoformat(timespec="seconds") if k in hist else None)
               for k, l, why in SKIPPED]
    write_json(OUT / "results.json", {"made_at": datetime.now().astimezone().isoformat(timespec="seconds"), "evalset_set_sha256": set_sha,
                                      "server_worktree": str(SERVER_WT), "eras": ERAS, "results": results, "skipped": skipped})
    md = markdown(results, skipped)
    (OUT / "results.md").write_text(md, encoding="utf-8", newline="\n")
    print(md)


def cache_index() -> list[dict]:
    out = []
    for p in sorted(CACHE.glob("*.json")):
        if not p.name.endswith(".job.json"):
            out.append(json.loads(p.read_text(encoding="utf-8")))
    return out


def find_row(idx: list[dict], env: dict, name: str) -> dict | None:
    """장면 하나의 결과를 그 조합으로 잰 캐시(부분 집합 또는 전체) 어디서든 찾는다(조합은 파일 sha256 으로 맞춤)."""
    want = {k: fsha(v) for k, v in env.items()}
    for d in idx:
        if d.get("env_sha256") == want and name in d["names"]:
            return next(x for x in d["rows"] if x["name"] == name)
    return None


def fmt(s: dict | None) -> str:
    if not s:
        return "-"
    return f"{s['ok']}/{s['n']} · 패 {s['hit']}/{s['want']} · unsafe {s['unsafe']} · 틀린 자동 {s['bad_auto']}"


def markdown(results: list[dict], skipped: list[dict]) -> str:
    L = ["| 후보 | 학습 끝 | 슬롯 · 시점 | 사람 | ① 게이트(후보 / 시점 기준) | ② 안 본 장면(장면 · 후보 / 운영) | ① 일치 | ② 일치 |",
         "| --- | --- | --- | --- | --- | --- | --- | --- |"]
    for r in results:
        g, h = r["gate"], r["heldout"]
        gs = "-" if not g else f"{'통과' if g['pass_'] else '실패'} {g['cand']['ok']}/{g['cand']['n']} / {g['base']['ok']}/{g['base']['n']}" + (
            f" ({'; '.join(g['reasons'])})" if g["reasons"] else "")
        hs = "-" if not h else f"{'통과' if h['pass_'] else '실패'} {h['n_scenes']}장 · {fmt(h['cand'])} / {fmt(h['inc'])}"
        ag = lambda v: "-" if v is None else ("O" if v else "X")
        L.append(f"| {r['label']} | {r['trained_end'][5:16]} | {r['slot']} · {r['era']} | {r['human']} | {gs} | {hs} | {ag(r['agree_gate'])} | {ag(r['agree_heldout'])} |")
    L += ["", "재생 못 한 후보:"] + [f"- {s['label']}({s['candidate']}, 사람 {s['human']}): {s['reason']}" for s in skipped]
    return "\n".join(L) + "\n"


# ---------------------------------------------------------------- MLflow
def cmd_log(a) -> None:
    import mlflow
    from mlflow.entities import Metric, Param, RunTag, ViewType  # noqa: F401
    from mlflow.tracking import MlflowClient

    mlflow.set_tracking_uri(TRACKING)
    c = MlflowClient()
    e = c.get_experiment_by_name(EXP)
    eid = e.experiment_id if e else c.create_experiment(EXP, artifact_location=(ARTIFACTS / EXP).resolve().as_uri())
    c.set_experiment_tag(eid, "mlflow.note.content",
                         "과거 학습 후보를 그 시점 운영 조합과 지금 게이트로 다시 판정한 기록(replay, backfilled) — experiments/mlops/replay_history.py. "
                         "판정 ① = 지금 게이트 그대로(평가 세트 v1 전체), ② = 학습 안 본 장면(나눔 모델)끼리 비교. start_time = 원래 후보 학습 끝 시각.")
    c.set_experiment_tag(eid, "backfilled", "true")
    if a.reset:
        runs = c.search_runs([eid], run_view_type=ViewType.ALL, max_results=5000)
        for r in runs:
            if r.info.lifecycle_stage != "deleted":
                c.delete_run(r.info.run_id)
        if runs:
            subprocess.run([sys.executable, "-m", "mlflow", "gc", "--backend-store-uri", TRACKING, "--run-ids", ",".join(r.info.run_id for r in runs)],
                           check=True, capture_output=True)
        print(f"--reset: {EXP} run {len(runs)}개 지움")
    res = json.loads((OUT / "results.json").read_text(encoding="utf-8"))
    now = datetime.now().astimezone().isoformat(timespec="seconds")
    new = skip = 0
    v = lambda x: "pass" if x is True else "fail" if x is False else "n/a"
    for r in res["results"]:
        sk = "replay/" + r["candidate"]
        if c.search_runs([eid], filter_string=f"tags.source_key = '{sk}'", max_results=1):
            skip += 1
            continue
        g, h = r["gate"], r["heldout"]
        tags = {"replay": "true", "backfilled": "true", "backfilled_at": now, "source_key": sk, "candidate": r["candidate"], "label": r["label"],
                "slot": r["slot"], "slot_env": r["env"], "era": r["era"], "era_span": r["era_span"], "era_basis": r["era_basis"][:5000],
                "era_models": json.dumps(r["era_models"], ensure_ascii=False), "era_standin": ",".join(r["era_standin"]) or "-",
                "human_decision": r["human"], "human_note": (r["human_note"] or "")[:5000], "history_run_id": r["history_run_id"],
                "history_experiment": r["history_experiment"], "metrics_tables": r.get("metrics_tables") or "-",
                "gate_verdict": v(g["pass_"] if g else None), "heldout_verdict": v(h["pass_"] if h else None),
                "heldout_improved": v(h["improved"] if h else None),
                "agree": json.dumps({"gate": r["agree_gate"], "heldout": r["agree_heldout"]}), "agree_gate": v(r["agree_gate"]).replace("pass", "yes").replace("fail", "no"),
                "agree_heldout": v(r["agree_heldout"]).replace("pass", "yes").replace("fail", "no"),
                "evalset_set_sha256": res["evalset_set_sha256"], "server_worktree_sha": "0fe4784", "time_source": "history run end_time(원래 후보 학습 끝)",
                "note": (r.get("note") or "-")[:5000]}
        if g:
            tags.update({"gate_reasons": " | ".join(g["reasons"])[:5000] or "-", "gate_registry_reason_dropped": " | ".join(g["registry_reason_dropped"]) or "-",
                         "cand_file": g["cand_file"], "cand_sha256": g["cand_sha256"], "gate_cand_fails": ",".join(g["fails"]) or "-",
                         "gate_base_fails": ",".join(g["base_fails"]) or "-", "era_base_borrowed_from": g["base_borrowed"] or "-"})
        if h:
            tags.update({"heldout_reasons": " | ".join(h["reasons"])[:5000] or "-", "heldout_incumbent": h["inc_note"],
                         "heldout_scene_models": json.dumps(h["scenes"], ensure_ascii=False)[:5000], "heldout_skipped_scenes": ",".join(h["skipped"]) or "-",
                         "heldout_cand_fails": ",".join(h["cand_fails"]) or "-", "heldout_inc_fails": ",".join(h["inc_fails"]) or "-"})
        mets = {}
        keys = ("n", "ok", "hit", "want", "hit_rate", "unsafe", "bad_auto", "unsafe_app", "bad_auto_app", "err")
        if g:
            mets.update({f"gate.cand.{k}": g["cand"][k] for k in keys})
            mets.update({f"gate.era_base.{k}": g["base"][k] for k in keys})
        if h:
            mets.update({f"heldout.cand.{k}": h["cand"][k] for k in keys})
            mets.update({f"heldout.inc.{k}": h["inc"][k] for k in keys})
            mets["heldout.n_scenes"] = h["n_scenes"]
        t = r["trained_end_ms"]
        run = c.create_run(eid, start_time=t, tags=tags, run_name=f"replay {r['label']}")
        c.log_batch(run.info.run_id, metrics=[Metric(k, float(x), t, 0) for k, x in mets.items()])
        c.set_terminated(run.info.run_id, "FINISHED", end_time=t)
        new += 1
    for s in res["skipped"]:
        sk = "replay/" + s["candidate"]
        if c.search_runs([eid], filter_string=f"tags.source_key = '{sk}'", max_results=1):
            skip += 1
            continue
        t = int(datetime.fromisoformat(s["trained_end"]).timestamp() * 1000) if s["trained_end"] else None
        run = c.create_run(eid, start_time=t, run_name=f"replay {s['label']} (재생 불가)",
                           tags={"replay": "true", "backfilled": "true", "backfilled_at": now, "source_key": sk, "candidate": s["candidate"],
                                 "label": s["label"], "human_decision": s["human"] or "unknown", "gate_verdict": "n/a", "heldout_verdict": "n/a",
                                 "agree": "n/a", "replay_status": "skipped", "skip_reason": s["reason"]})
        c.set_terminated(run.info.run_id, "FINISHED", end_time=t)
        new += 1
    print(f"{EXP}: 새로 {new} · 건너뜀 {skip} · 전체 {len(c.search_runs([eid], max_results=5000))}")


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    if len(sys.argv) > 2 and sys.argv[1] == "_read":
        child_read(sys.argv[2])
        return
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["plan", "run", "judge", "log"])
    ap.add_argument("--only", help="det,cls,role 중 일부")
    ap.add_argument("--reset", action="store_true", help="log: replay-pipeline 실험의 run 만 지우고 다시")
    a = ap.parse_args()
    {"plan": cmd_plan, "run": cmd_run, "judge": cmd_judge, "log": cmd_log}[a.cmd](a)


if __name__ == "__main__":
    main()
