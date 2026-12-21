"""과거 학습 실행을 MLflow 에 되살린다 — "처음부터 MLflow 추적을 켰다면 남았을 run" 을 실제 결과 파일로 되채움(2026-12-21).

mlflow_backfill.py 가 만든 실험 "tile-models"·"eval-gate" 는 건드리지 않는다. 같은 추적 저장소에 실험 넷을 더한다.

  history-tile-det    패 검출기(YOLO26n / OBB, 캐글 T4)  data/det/kaggle_out*/  — 회차 = 부모 run, fold_a·fold_b·final·fold_am… = 자식 run
                      (에폭별 곡선 = out/<fold>_results.csv, 끝 지표 = out/summary.json, 하이퍼파라미터 = 캐글 로그의 ultralytics "engine/trainer:" 줄)
  history-zone-pose   탁자 8점 자세 모델(YOLO26n-pose, 캐글)  data/zone_points/kaggle_out/  — 자식 = 설치 하나 빼기 9겹(args.yaml·results.csv)
  history-tile-cls    패 분류기(MobileNetV3 Small, 노트북 CPU)  data/results.json · harvest_obb/results.json · synth/results*.json
                      — 결과 파일 하나 = 부모, train 의 항목(나눔 × 씨드) = 자식, holdout 값은 그 나눔 모델 자식에·묶음 전체는 부모에
  history-tile-roles  역할 모델  data/role/cv.json · set_cv*.json · v2/cv_*.json · v2/kaggle_v3/out/cv_nostaged_v3pre.json — 파일 하나 = run 하나

정직성 규칙
  - 숫자는 결과 파일에 실제로 있는 값만 옮긴다(보간·추정·합산 없음). 없는 값은 적지 않는다.
  - 모든 run: tag backfilled=true, backfilled_at(이 스크립트 실행 시각), source_path(저장소 기준 상대 경로), source_mtime, source_key, time_source.
  - start/end 시각 = 원래 학습 시각. 근거는 tag time_source:
      kaggle_log_offsets+out_mtime_as_utc  캐글 로그 각 줄의 "time"(커널 시작부터 초) + 출력 파일 mtime.
          캐글에서 받은 out/ 파일의 mtime 은 UTC 벽시계가 로컬 시각으로 찍혀 9시간 이르다. 그래서 mtime 의 벽시계 값을 UTC 로 읽어 끝 시각으로 쓴다.
          근거: ① 모든 회차에서 그렇게 읽은 끝 시각이 로그 파일을 받은 시각(로그 mtime)보다 1~8분 앞섬(1회차·8회차는 다음 날 아침에 받음)
                ② metrics 표 1-67(6회차 16:26~17:35)·1-68(7회차 20:10~21:15) 의 적힌 시각과 분 단위로 같음
                ③ 역할 캐글 커널 log.txt 의 "시작 2026-11-08 15:02:00"(컨테이너 = UTC) + 3338초 = out mtime 15:57:50, 표 1-129 "00:02~00:58"(KST)
          커널 시작 = 끝 − 로그 마지막 줄 time, 자식 시작 = 커널 시작 + 로그의 "== <fold> …" 줄 time, 에폭 시각 = 자식 시작 + results.csv 의 time(누적 초).
      results_finished-secs   분류기 results*.json 의 finished(로컬 시각) − (pre_secs + secs)
      log_datestamps          역할 v2 log_train*.txt 안의 date 줄(로컬)
      kaggle_log_start_utc    역할 캐글 log.txt "시작 …"(UTC) + "끝 … N초"
      log_end_secs+log_mtime  역할 log_*.txt 의 "끝 N초"(시작부터 누적) + 로그 mtime(끝)
      train_log_cum_secs+mtime  역할 cv.json: train_log.txt 마지막 fold 누적 초 + mtime
      file_mtime_only         시작 시각을 알 근거가 없음 → start = end = 결과 파일 mtime
  - adopted(yes/no/unknown)·metrics_tables 는 docs/metrics.md·problem_log·README·운영 등록부(registry.json provenance)에서 분명할 때만(아래 표, 근거는 tag adopted_note).
    yes = 운영(서버·앱)에 들어간 설정/파일. 들어간 묶음의 나눔·사전학습 자식은 운영 파일이 아니므로 no. set_cv*.json 의 metrics_tables 는 파일 이름이 언급된 표를 자동으로 찾은 것(metrics_tables_source=auto-grep).
  - 하이퍼파라미터: 캐글 검출기는 로그에 찍힌 ultralytics 인자 전부, 자세 모델은 runs/<fold>/args.yaml 전부, 분류기·역할 모델은 결과 파일 안 args/cfg 키.
    커널 스크립트·kernel-metadata.json 은 그 파일의 mtime 이 커널 시작보다 앞설 때만(= 실행 당시와 같은 판) 산출물·param(dataset_source)으로 넣는다.
  - 가중치(.pt/.onnx)는 올리지 않는다. 산출물 = summary.json·results.csv·args.yaml·캐글 로그·커널 스크립트·결과 json(전부 수 MB 이하).
  - 다시 돌려도 tag source_key 로 찾아 있으면 건너뜀. --reset 이면 history-* 실험의 run 만 지우고(soft delete) 다시 만든다.

  python -X utf8 experiments/mlops/mlflow_history.py            되살리기(있는 run 은 건너뜀)
  python -X utf8 experiments/mlops/mlflow_history.py --reset    history-* run 지우고 다시
  python -X utf8 experiments/mlops/mlflow_history.py summary    실험별 run·부모·자식·지표 수
  mlflow ui --backend-store-uri sqlite:///C:/Users/jjh7757/dev/mahjong_calc/experiments/mlops/mlflow.db        보기

추적 저장소 mlflow.db · 산출물 mlartifacts/ 는 커밋하지 않는다(.gitignore). Claude API 등 외부 호출 없음.
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import re
import sys
from collections import Counter
from datetime import datetime, timedelta, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
DB = HERE / "mlflow.db"
TRACKING = "sqlite:///" + DB.as_posix()
ARTIFACTS = HERE / "mlartifacts"
TC = REPO / "experiments" / "tile_classifier"
DATA = TC / "data"
DET = DATA / "det"
ROLE = DATA / "role"
POSE_DIR = DATA / "zone_points" / "kaggle_out"
POSE_KERNEL = REPO / "experiments" / "zone_points" / "kernel"
METRICS_MD = REPO / "docs" / "metrics.md"
REGISTRY = Path("C:/Users/jjh7757/dev/mahjong-recognizer-mlops/models/registry.json")
LOCAL = datetime.now().astimezone().tzinfo
PROTECTED = ("tile-models", "eval-gate")
NOTE = "과거 결과 파일로 되채운 기록(backfilled) — experiments/mlops/mlflow_history.py. 숫자는 결과 파일에 있는 값만, 시각 근거는 run tag time_source."
EXPS = {
    "det": ("history-tile-det", "패 검출기(YOLO26n·OBB, 캐글 T4) 회차별 학습. " + NOTE),
    "pose": ("history-zone-pose", "탁자 8점 자세 모델(YOLO26n-pose, 캐글 T4). " + NOTE),
    "cls": ("history-tile-cls", "패 분류기(MobileNetV3 Small, 노트북 CPU) 학습 묶음. " + NOTE),
    "roles": ("history-tile-roles", "역할 모델(패치 분류기·상자 집합 Transformer) 교차 검증 실행. " + NOTE),
}

# ---------------------------------------------------------------- 채택 여부·근거 표(문서에서 분명한 것만)
DET_INFO = {  # 폴더: (이름, 표, adopted, 근거)
    "kaggle_out": ("1회차", "1-21", "unknown", "README '1회차 결과'(임시 라벨, 눈으로 안 고침) — 운영 등록부에 없고 채택 판정 문구 없음"),
    "kaggle_out_r2": ("2회차", "1-26,1-28,1-29,1-80", "yes", "registry tile-yolo26n provenance: kaggle_out_r2 의 final"),
    "kaggle_out_r3": ("3회차", "1-62,1-63", "no", "README 검출기 3회차 '채택 안 함'"),
    "kaggle_out_r4_stale": ("4회차 첫 제출(커널 v4)", "1-64", "no",
                            "표 1-64 머리: v4 는 데이터셋 새 버전이 처리되기 전에 올려 3회차 데이터로 돌아 버림(로그 train 263 = 3회차와 같음)"),
    "kaggle_out_r4": ("4회차(커널 v5)", "1-64", "no", "표 1-64·README '보류', 앱·서버 미반영"),
    "kaggle_out_r5": ("5회차", "1-65", "no", "README 검출기 5회차 '보류'"),
    "kaggle_out_r6": ("6회차", "1-67", "no", "README 검출기 6회차 '보류'"),
    "kaggle_out_r7": ("7회차(OBB)", "1-68", "no", "표 1-68 머리 '앱·서버 미반영'"),
    "kaggle_out_r8": ("8회차(OBB + 재색칠)", "1-69,1-70,1-71", "yes", "registry tile-obb-r8 provenance: det_kernel_r8, final"),
    "kaggle_out_r9": ("9회차(장면 합성 사전학습)", "1-97,1-98", "no", "표 1-98 '미채택'(기준 c)"),
    "kaggle_out_fb": ("앞면·뒷면 2종 1차", "1-51", "no", "표 1-51 머리 '앱·서버 미반영'"),
    "kaggle_out_fb2": ("앞면·뒷면 2종 2차", "1-54", "no", "표 1-54(앞면·뒷면 2종 2차, 같은 번호 표 둘 중 앞 것) '앱·서버 미반영'"),
    "kaggle_out_fb2_v1data": ("앞면·뒷면 2종 2차 첫 제출(무효)", "1-54", "no",
                              "표 1-54 본문: 새 데이터셋 버전 처리 전에 제출해 1차 데이터로 돌아 무효"),
}
POSE_INFO = ("탁자 8점 YOLO26n-pose", "1-39", "no", "표 1-39 채택 열 '모델 ✗', 앱·서버 미반영")
CLS_INFO = {  # data 기준 상대 경로: (이름, 표, adopted, 근거)
    "results.json": ("분류기 기준값(세트 분리·장면 분리)", "1-18", "no", "표 1-18 채택 열 ✗ — 나눔 평가 모델"),
    "harvest_obb/results.json": ("cls2 세운 크롭(7-1)", "1-95,1-96", "no", "표 1-96 '미채택'(기준 b)"),
    "synth/results.json": ("cls3 장면 합성 사전학습(7-2)", "1-97,1-98", "no", "표 1-98 '미채택'(기준 c)"),
    "synth/results_cls4.json": ("cls4 합성 사전학습 새 씨드(7-2a)", "1-99,1-100", "yes",
                                "표 1-100 '채택', registry tile-cls-mnv3s-v2 = cls4_all(씨드 10)·tile-cls-alt-v2 = cls4_all_s1"),
    "synth/results_cls5.json": ("cls5 180° 뒤집기", "1-116", "no", "표 1-116 판정: 7-2a 기준에 못 미침"),
    "synth/results_cls6.json": ("cls6 180° 뒤집기 + 라벨 고침", "1-116,1-118,1-119", "yes",
                                "registry tile-cls-mnv3s-v3 = cls6_all(씨드 10)·tile-cls-alt-v3 = cls6_all_s1"),
    "synth/results_cls7.json": ("cls7 매장 적5 크롭 더함", "1-149,1-150,1-151", "unknown",
                                "표 1-150 '채택 후보, 다만 달라진 게 거의 없음' — 운영 등록부에 없음"),
}
ROLE_INFO = {  # role 기준 상대 경로: (표, adopted, 근거)
    "cv.json": ("1-56", "no", "표 1-56 채택 열 ✗, 앱·서버 미반영"),
    "v2/cv_staged.json": ("1-124,1-125", "no", "표 1-125 '미채택'"),
    "v2/cv_nostaged.json": ("1-124,1-125", "no", "표 1-125 '미채택'"),
    "v2/cv_nostaged_syn5000.json": ("1-126,1-127", "no", "표 1-127 '미채택'"),
    "v2/kaggle_v3/out/cv_nostaged_v3pre.json": ("1-128,1-129,1-130,1-131", "no", "표 1-129 1단계 통과, 표 1-131 2단계 '미채택'"),
    "v2/cv_nostaged_v3r15.json": ("1-132,1-133", "no", "표 1-133 '2단계 미채택'"),
    "v2/cv_nostaged_v3r15b.json": ("1-134,1-135", "no", "표 1-135 '1단계 미채택'"),
    "v2/cv_nostaged_v3r15c.json": ("1-136,1-137", "no", "표 1-137 '1단계 미채택'"),
    "v2/cv_nostaged_v3r15d.json": ("1-138,1-139,1-140,1-141,1-145,1-146", "yes",
                                   "registry tile-roles-v3r15d provenance: role_v3r15d_run.py, 표 1-139 교차 검증 값(23/26·1491/1509)이 이 파일과 같음"),
    "v2/cv_nostaged_v3r15e.json": ("1-142,1-143", "no", "표 1-143 '1단계 미채택'"),
    "v2/cv_nostaged_v3r15d_s10.json": ("1-144", "unknown", "표 1-144 씨드 잡음 확인 — '판정 아님'"),
    "v2/cv_nostaged_v3r15d_s20.json": ("1-144", "unknown", "표 1-144 씨드 잡음 확인 — '판정 아님'"),
    "v2/cv_nostaged_v3r15dfix.json": ("1-157,1-158,1-168,1-169", "no", "표 1-169 '판정 보류 … 교체·배포 안 함. 운영 v3r15d 그대로'"),
    "v2/cv_nostaged_v3r15d_rerun1116.json": ("4-10,4-11", "unknown", "표 4-11 의 M0(v3r15d 를 지금 라벨로 다시 돌린 비교 기준)"),
    "v2/cv_nostaged_pairM1.json": ("4-11", "no", "표 4-11 'M1 ❌ 미채택'"),
    "v2/cv_nostaged_pairM2.json": ("4-11", "no", "표 4-11 M2 행 채택 ✗"),
}
ROLE_SKIP = {  # 학습이 아닌 파일
    "v2/cv_base.json": "cfg base = 운영 ONNX 를 같은 교차 검증으로 다시 채점한 것(학습 아님)",
    "v2/cv_base_shift.json": "cfg base = 운영 ONNX 재채점(학습 아님)",
    "v2/cv_base_shift.before144348.json": "cfg base = 운영 ONNX 재채점(학습 아님), 라벨 추가 전 사본",
}
# 운영 등록부에 들어간 실행: source_key → (registry 이름, provenance 에 있어야 할 문구)
REGISTERED = {
    "det/kaggle_out_r2/final": ("tile-yolo26n", "kaggle_out_r2"),
    "det/kaggle_out_r8/final": ("tile-obb-r8", "det_kernel_r8"),
    "cls/synth/results_cls4.json/cls4_all": ("tile-cls-mnv3s-v2", "cls4_all(씨드 10)"),
    "cls/synth/results_cls4.json/cls4_all_s1": ("tile-cls-alt-v2", "cls4_all_s1"),
    "cls/synth/results_cls6.json/cls6_all": ("tile-cls-mnv3s-v3", "cls6_all(씨드 10)"),
    "cls/synth/results_cls6.json/cls6_all_s1": ("tile-cls-alt-v3", "cls6_all_s1"),
    "roles/v2/cv_nostaged_v3r15d.json": ("tile-roles-v3r15d", "role_v3r15d_run.py"),
}


# ---------------------------------------------------------------- 도움 함수
def rel(p: Path) -> str:
    return p.resolve().relative_to(REPO).as_posix()


def mtime(p: Path) -> datetime:
    return datetime.fromtimestamp(p.stat().st_mtime, LOCAL)


def iso(dt: datetime) -> str:
    return dt.astimezone(LOCAL).isoformat(timespec="seconds")


def ms(dt: datetime) -> int:
    return int(round(dt.timestamp() * 1000))


def kaggle_end(out_dir: Path) -> datetime:
    """캐글 출력 mtime 의 벽시계 값을 UTC 로 읽는다(근거는 맨 위 docstring)."""
    mt = max(p.stat().st_mtime for p in out_dir.iterdir() if p.is_file())
    return datetime.fromtimestamp(mt).replace(tzinfo=timezone.utc).astimezone(LOCAL)


def mname(s: str) -> str:
    """MLflow 지표 이름에 못 쓰는 글자(괄호·화살표 등)를 _ 로. metrics/mAP50(B) → metrics/mAP50_B"""
    return re.sub(r"[^\w./\- :]", "_", s).strip("_")


def frac(v) -> tuple[int, int] | None:
    m = re.fullmatch(r"(\d+)/(\d+)", str(v))
    return (int(m.group(1)), int(m.group(2))) if m else None


def add_frac(out: dict, key: str, v) -> None:
    f = frac(v)
    if f:
        out[f"{key}.ok"], out[f"{key}.n"] = f


def num(v) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def read_csv(p: Path) -> list[dict[str, float]]:
    with open(p, encoding="utf-8", newline="") as f:
        return [{k.strip(): float(v) for k, v in row.items() if k and v not in (None, "")} for row in csv.DictReader(f)]


def load_kaggle_log(p: Path) -> list[dict]:
    return json.loads(p.read_text(encoding="utf-8"))


def parse_trainer_args(data: str) -> dict[str, str]:
    s = re.sub(r"\x1b\[[0-9;]*m", "", data.split("engine/trainer:", 1)[1]).strip()
    return dict(p.split("=", 1) for p in re.split(r", (?=[A-Za-z_]\w*=)", s) if "=" in p)


def parse_simple_yaml(p: Path) -> dict[str, str]:
    out = {}
    for line in p.read_text(encoding="utf-8").splitlines():
        if ":" in line and not line.startswith(" "):
            k, v = line.split(":", 1)
            out[k.strip()] = v.strip().strip('"')
    return out


_METRICS_LINES: list[str] | None = None


def tables_mentioning(name: str) -> str:
    """docs/metrics.md 에서 name 이 언급된 줄이 속한 표 번호들(set_cv*.json 용 자동 찾기)."""
    global _METRICS_LINES
    if _METRICS_LINES is None:
        _METRICS_LINES = METRICS_MD.read_text(encoding="utf-8").split("\n")
    pat = re.compile(re.escape(name) + r"(?!\w)")
    cur, found = None, []
    for line in _METRICS_LINES:
        m = re.match(r"### 표 ([0-9]+-[0-9]+)\.", line)
        if m:
            cur = m.group(1)
        if cur and pat.search(line) and cur not in found:
            found.append(cur)
    return ",".join(found)


# ---------------------------------------------------------------- 기록기
class Recorder:
    def __init__(self, reset: bool):
        os.environ.setdefault("MLFLOW_DISABLE_AGENT_HINT", "1")
        import mlflow
        from mlflow.entities import Metric, Param, RunTag
        from mlflow.tracking import MlflowClient

        mlflow.set_tracking_uri(TRACKING)
        self.client = MlflowClient()
        self.Metric, self.Param, self.RunTag = Metric, Param, RunTag
        self.now = iso(datetime.now(LOCAL))
        self.stats = Counter()
        self.exp_ids: dict[str, str] = {}
        sys.path.insert(0, str(HERE))
        from mlflow_backfill import FAMILY  # 등록 모델 이름(같은 이름 체계)

        self.family = FAMILY
        self.registry = {m["name"]: m for m in json.loads(REGISTRY.read_text(encoding="utf-8"))["models"]} if REGISTRY.exists() else {}
        tm = self.client.get_experiment_by_name("tile-models")
        self.tile_models = {}
        if tm is not None:
            for r in self.client.search_runs([tm.experiment_id], max_results=500):
                if r.data.tags.get("file"):
                    self.tile_models[r.data.tags["file"]] = r.info.run_id
        for key, (name, desc) in EXPS.items():
            assert name.startswith("history-") and name not in PROTECTED
            e = self.client.get_experiment_by_name(name)
            eid = e.experiment_id if e else self.client.create_experiment(name, artifact_location=(ARTIFACTS / name).resolve().as_uri())
            self.client.set_experiment_tag(eid, "mlflow.note.content", desc)
            self.client.set_experiment_tag(eid, "backfilled", "true")
            self.exp_ids[key] = eid
            if reset:
                from mlflow.entities import ViewType

                runs = self.client.search_runs([eid], run_view_type=ViewType.ALL, max_results=5000)
                for r in runs:
                    if r.info.lifecycle_stage != "deleted":
                        self.client.delete_run(r.info.run_id)
                if runs:  # 이 실험의 run 만 골라 영구 삭제(메타데이터·산출물) — 다른 실험의 지운 run 은 건드리지 않음
                    import subprocess

                    subprocess.run([sys.executable, "-m", "mlflow", "gc", "--backend-store-uri", TRACKING,
                                    "--run-ids", ",".join(r.info.run_id for r in runs)], check=True, capture_output=True)
                    for r in runs:  # gc 가 남긴 빈 run 폴더
                        d = ARTIFACTS / name / r.info.run_id
                        if d.is_dir() and not any(x.is_file() for x in d.rglob("*")):
                            import shutil

                            shutil.rmtree(d)
                print(f"--reset: {name} run {len(runs)}개 영구 삭제")

    def find(self, exp_key: str, source_key: str):
        runs = self.client.search_runs([self.exp_ids[exp_key]], filter_string=f"tags.source_key = '{source_key}'", max_results=2)
        return runs[0] if runs else None

    def registered_tags(self, source_key: str) -> dict[str, str]:
        if source_key not in REGISTERED:
            return {}
        reg_name, must = REGISTERED[source_key]
        m = self.registry.get(reg_name)
        if m is None:
            raise SystemExit(f"registry.json 에 {reg_name} 없음")
        pv = m["provenance"]
        text = json.dumps(pv, ensure_ascii=False)
        if must not in text:
            raise SystemExit(f"{reg_name} provenance 에 '{must}' 없음 — 연결 근거가 흔들림: {text}")
        tags = {"registered_model": self.family[reg_name], "registry_name": reg_name, "registry_status": m["status"],
                "registry_evidence": f"registry.json {reg_name} provenance 에 '{must}'"}
        rid = self.tile_models.get(m["file"])
        if rid:
            tags["tile_models_run_id"] = rid
        return tags

    def run(self, exp_key: str, source_key: str, name: str, start: datetime, end: datetime, src: Path, time_source: str, *,
            params: dict | None = None, metrics: dict | None = None, series: list | None = None, tags: dict | None = None,
            artifacts: list | None = None, parent: str | None = None) -> str:
        old = self.find(exp_key, source_key)
        if old is not None:
            self.stats["skip"] += 1
            return old.info.run_id
        t = {"backfilled": "true", "backfilled_at": self.now, "source_path": rel(src), "source_mtime": iso(mtime(src)),
             "source_key": source_key, "time_source": time_source, **{k: str(v) for k, v in (tags or {}).items() if v not in (None, "")},
             **self.registered_tags(source_key)}
        if parent:
            t["mlflow.parentRunId"] = parent
        r = self.client.create_run(self.exp_ids[exp_key], start_time=ms(start), tags=t, run_name=name)
        rid = r.info.run_id
        ps = [self.Param(k, str(v)[:6000]) for k, v in (params or {}).items() if v is not None]
        end_ms = ms(end)
        ms_ = [self.Metric(mname(k), float(v), end_ms, 0) for k, v in (metrics or {}).items() if num(v)]
        ms_ += [self.Metric(mname(k), float(v), int(ts), int(step)) for k, v, ts, step in (series or [])]
        for i in range(0, len(ps), 100):
            self.client.log_batch(rid, params=ps[i:i + 100])
        for i in range(0, len(ms_), 1000):
            self.client.log_batch(rid, metrics=ms_[i:i + 1000])
        for p, apath in artifacts or []:
            self.client.log_artifact(rid, str(p), apath)
        self.client.set_terminated(rid, "FINISHED", end_time=end_ms)
        self.stats["new"] += 1
        return rid


def child_adopted(parent_adopted: str, registered: bool) -> tuple[str, str | None]:
    if registered:
        return "yes", None
    if parent_adopted == "yes":
        return "no", "채택된 묶음이지만 이 자식은 나눔(홀드아웃)·사전학습 모델 — 운영 파일 아님"
    return parent_adopted, None


# ---------------------------------------------------------------- 캐글(검출기·자세) 공통
def kaggle_bundle(rec: Recorder, exp_key: str, out_root: Path, kernel_dir: Path, label: str, tables: str, adopted: str, note: str,
                  key_prefix: str, args_from: str) -> None:
    out = out_root / "out"
    logs = sorted(out_root.glob("*.log"))
    if len(logs) != 1 or not (out / "summary.json").exists():
        print("건너뜀(로그·summary 없음)", rel(out_root))
        return
    logp = logs[0]
    log = load_kaggle_log(logp)
    summary = json.loads((out / "summary.json").read_text(encoding="utf-8"))
    kend = kaggle_end(out)
    last_t = log[-1]["time"]
    kstart = kend - timedelta(seconds=last_t)
    tsrc = "kaggle_log_offsets+out_mtime_as_utc"
    slug = logp.stem
    params = {"kernel_slug": f"jjh7757/{slug}", "kernel_log_last_time_s": round(last_t, 1), "folds": ",".join(summary)}
    tags = {"label": label, "adopted": adopted, "adopted_note": note, "metrics_tables": tables,
            "out_mtime_raw": iso(mtime(out / "summary.json")), "log_mtime_raw_downloaded": iso(mtime(logp))}
    arts = [(out / "summary.json", "source"), (logp, "source")]
    script = next((p for p in kernel_dir.glob("*.py")), None)
    meta = kernel_dir / "kernel-metadata.json"
    if script and meta.exists() and mtime(script) <= kstart and mtime(meta) <= kstart:
        md = json.loads(meta.read_text(encoding="utf-8"))
        if md.get("id") == f"jjh7757/{slug}":
            params["kernel_script"] = rel(script)
            arts += [(script, "kernel"), (meta, "kernel")]
            tags["kernel_script_note"] = f"스크립트 mtime {iso(mtime(script))} ≤ 커널 시작 {iso(kstart)} — 실행 당시 판"
    else:
        tags["kernel_script_note"] = (f"커널 스크립트·메타데이터가 이 실행 시작({iso(kstart)}) 뒤에 고쳐져(스크립트 {iso(mtime(script)) if script else '없음'}) "
                                      "실행 당시 판과 같다고 볼 수 없어 넣지 않음 — 하이퍼파라미터는 로그의 ultralytics 인자로")
    if meta.exists() and mtime(meta) <= kstart:
        md = json.loads(meta.read_text(encoding="utf-8"))
        if md.get("id") == f"jjh7757/{slug}":
            params["dataset_source"] = ",".join(md.get("dataset_sources", []))
    pmetrics = {}
    for fold, s in summary.items():
        for k, v in s.items():
            if num(v):
                pmetrics[f"{fold}.{k}"] = v
            elif isinstance(v, list) and all(num(x) for x in v):
                for i, x in enumerate(v):
                    pmetrics[f"{fold}.{k}.{i}"] = x
    pkey = f"{key_prefix}/{out_root.name}"
    pid = rec.run(exp_key, pkey, f"{label} ({out_root.name})", kstart, kend, out / "summary.json", tsrc,
                  params=params, metrics=pmetrics, tags=tags, artifacts=arts)
    # 자식: out/<stem>_results.csv 하나씩, 로그의 "== <fold> …" 줄 순서대로
    csvs = {p.name[:-len("_results.csv")]: p for p in out.glob("*_results.csv")}
    order = []
    for stem, p in csvs.items():
        fold = stem[4:] if stem.startswith("pre_") else stem
        pat = re.compile(rf"^== {re.escape(fold)} 사전학습" if stem.startswith("pre_") else rf"^== {re.escape(fold)} train")
        idx = next((i for i, e in enumerate(log) if pat.match(e["data"])), None)
        if idx is None:
            print("  로그에 시작 줄 없음 — 건너뜀", rel(p))
            continue
        order.append((log[idx]["time"], idx, stem, fold, p))
    for t0, idx, stem, fold, p in sorted(order):
        rows = read_csv(p)
        cstart = kstart + timedelta(seconds=t0)
        cend = cstart + timedelta(seconds=rows[-1]["time"]) if rows and "time" in rows[-1] else cstart
        series = []
        for r in rows:
            ts = ms(cstart + timedelta(seconds=r.get("time", 0.0)))
            for k, v in r.items():
                if k != "epoch":
                    series.append((k, v, ts, int(r["epoch"])))
        cparams: dict = {"fold": fold, "stage": "pretrain" if stem.startswith("pre_") else "train"}
        marker = log[idx]["data"].strip()
        m = re.match(r"^== \S+ train (\d+) val (\d+)(?: test (\d+))?", marker)
        if m:
            cparams["log_n_train"], cparams["log_n_val"] = m.group(1), m.group(2)
            if m.group(3):
                cparams["log_n_test"] = m.group(3)
        ctags = {"log_marker": marker, "epochs_in_csv": len(rows)}
        targs = next((e for e in log[idx:] if "engine/trainer:" in e["data"]), None)
        if args_from == "log" and targs is not None:
            cparams.update({f"ultralytics.{k}": v for k, v in parse_trainer_args(targs["data"]).items()})
        elif args_from == "yaml" and (out_root / "runs" / stem / "args.yaml").exists():
            cparams.update({f"ultralytics.{k}": v for k, v in parse_simple_yaml(out_root / "runs" / stem / "args.yaml").items()})
        env = next((e["data"].strip() for e in log[idx:] if e["data"].startswith("Ultralytics ") and "Python-" in e["data"]), None)
        if env:
            ctags["env"] = re.sub(r"[^\x20-\x7e]", "", env).strip()
        cmetrics = {}
        s = summary.get(fold, {})
        if stem.startswith("pre_"):
            cparams.update({k: v for k, v in s.items() if k.startswith("pre_")})
        else:
            for k, v in s.items():
                if k.startswith("pre_"):
                    continue
                if k in ("train", "val", "test"):
                    cparams[f"summary_n_{k}"] = v
                elif num(v):
                    cmetrics[f"summary.{k}"] = v
                elif isinstance(v, list) and all(num(x) for x in v):
                    for i, x in enumerate(v):
                        cmetrics[f"summary.{k}.{i}"] = x
        ckey = f"{pkey}/{stem}"
        ad, ad_note = child_adopted(adopted, ckey in REGISTERED)
        ctags.update({"adopted": ad, "adopted_note": ad_note or note, "metrics_tables": tables})
        carts = [(p, "source")]
        if args_from == "yaml" and (out_root / "runs" / stem / "args.yaml").exists():
            carts.append((out_root / "runs" / stem / "args.yaml", "source"))
        rec.run(exp_key, ckey, stem, cstart, cend, p, tsrc, params=cparams, metrics=cmetrics, series=series, tags=ctags,
                artifacts=carts, parent=pid)


def kernel_dir_for(log_stem: str) -> Path:
    m = re.fullmatch(r"mahjong-tile-det(?:-(\w+))?", log_stem)
    suf = m.group(1) if m else None
    return TC / ("det_kernel" + (f"_{suf}" if suf else ""))


def do_det(rec: Recorder) -> None:
    for d in sorted(DET.glob("kaggle_out*"), key=lambda p: (p / "out" / "summary.json").stat().st_mtime if (p / "out" / "summary.json").exists() else 0):
        info = DET_INFO.get(d.name)
        if info is None:
            print("DET_INFO 에 없음 — 건너뜀", d.name)
            continue
        logs = list(d.glob("*.log"))
        kd = kernel_dir_for(logs[0].stem) if logs else TC / "det_kernel"
        kaggle_bundle(rec, "det", d, kd, *info, key_prefix="det", args_from="log")


def do_pose(rec: Recorder) -> None:
    kaggle_bundle(rec, "pose", POSE_DIR, POSE_KERNEL, *POSE_INFO, key_prefix="pose", args_from="yaml")


# ---------------------------------------------------------------- 분류기
def parse_local(s: str) -> datetime:
    return datetime.strptime(s, "%Y-%m-%d %H:%M:%S").replace(tzinfo=LOCAL)


def holdout_metrics(h: dict) -> dict:
    out = {}
    names = {"적5→5": "red5_to_5", "5→적5": "5_to_red5"}
    for key, v in h.items():  # "obb/cls6_s1" → holdout.obb.cls6_s1
        base = "holdout." + key.replace("/", ".")
        add_frac(out, base, v.get("패"))
        for part, pv in (v.get("나눔별") or {}).items():
            add_frac(out, f"{base}.{part}", pv)
        for kr, en in names.items():
            if num(v.get(kr)):
                out[f"{base}.{en}"] = v[kr]
    return out


def do_cls_train_file(rec: Recorder, relp: str) -> None:
    p = DATA / relp
    label, tables, adopted, note = CLS_INFO[relp]
    d = json.loads(p.read_text(encoding="utf-8"))
    train, hold = d.get("train", {}), d.get("holdout", {})
    tag = next(iter(train)).split("_")[0]
    kids = []
    for key, v in train.items():
        end = parse_local(v["finished"])
        dur = (v.get("pre_secs") or 0) + (v.get("secs") or 0)
        kids.append((end - timedelta(seconds=dur), end, key, v))
    pstart = min(k[0] for k in kids)
    pend = parse_local(d["holdout_at"]) if d.get("holdout_at") else max(k[1] for k in kids)
    pkey = f"cls/{relp}"
    ptags = {"label": label, "adopted": adopted, "adopted_note": note, "metrics_tables": tables, "tag": tag,
             "holdout_note": "holdout.<obb|axis>.<태그> = 그 태그의 나눔 모델 bcd·am·pm 을 각자 뺀 나눔에서 잰 값(train.holdout_eval). "
                             "태그 cls·cls_s1 은 같은 파일 안에서 함께 잰 비교용 기존 나눔 분류기"}
    pid = rec.run("cls", pkey, f"{tag} ({relp})", pstart, pend, p, "results_finished-secs(자식)·holdout_at(부모 끝)",
                  params={"train_script": "experiments/tile_classifier/train.py", "n_models": len(train)},
                  metrics=holdout_metrics(hold), tags=ptags, artifacts=[(p, "source")])
    for start, end, key, v in sorted(kids):
        params = {k: (json.dumps(x) if isinstance(x, list) else x) for k, x in v.items() if k not in ("secs", "pre_secs", "finished")}
        parts = key.split("_")
        part = parts[1]
        seed_tag = "_s1" if key.endswith("_s1") else ""
        params["part"] = part
        metrics = {k: v[k] for k in ("secs", "pre_secs") if num(v.get(k))}
        if part != "all":
            for crops in ("obb", "axis"):
                h = hold.get(f"{crops}/{tag}{seed_tag}")
                if h and part in (h.get("나눔별") or {}):
                    add_frac(metrics, f"holdout.{crops}", h["나눔별"][part])
        ckey = f"{pkey}/{key}"
        ad, ad_note = child_adopted(adopted, ckey in REGISTERED)
        tags = {"adopted": ad, "adopted_note": ad_note or note, "metrics_tables": tables, "finished": v["finished"]}
        rec.run("cls", ckey, key, start, end, p, "results_finished-secs", params=params, metrics=metrics, tags=tags, parent=pid)


def do_cls_v1(rec: Recorder) -> None:
    relp = "results.json"
    p = DATA / relp
    label, tables, adopted, note = CLS_INFO[relp]
    d = json.loads(p.read_text(encoding="utf-8"))
    end = mtime(p)
    pm = {}
    refs = {"YOLO11 s 패 종류": "ref_yolo11s_tiletype", "HaseLab ResNet-50": "ref_haselab_resnet50"}
    for kr, en in refs.items():
        for part, s in (d.get(kr) or {}).items():
            for k in ("n", "ok", "scenes", "scene_ok", "unseen", "unseen_ok"):
                if num(s.get(k)):
                    pm[f"{en}.{part}.{k}"] = s[k]
    pkey = f"cls/{relp}"
    tags = {"label": label, "adopted": adopted, "adopted_note": note, "metrics_tables": tables,
            "ref_note": "ref_* = 학습 없는 비교 모델(YOLO11 s 패 종류 출력·HaseLab ResNet-50)을 같은 크롭으로 잰 값"}
    pid = rec.run("cls", pkey, f"cls v1 기준값 ({relp})", end, end, p, "file_mtime_only",
                  params={"train_script": "experiments/tile_classifier/train.py", "model": "MobileNetV3 Small(ImageNet) 37종"},
                  metrics=pm, tags=tags, artifacts=[(p, "source")])
    for s in d.get("holdout", []):
        key = f"holdout/{s['part']}/seed{s['seed']}"
        m = {k: s[k] for k in ("n", "ok", "scenes", "scene_ok", "unseen", "unseen_ok", "secs") if num(s.get(k))}
        rec.run("cls", f"{pkey}/{key}", key, end, end, p, "file_mtime_only", params={"split": "세트 분리", "part": s["part"], "seed": s["seed"]},
                metrics=m, tags={"adopted": adopted, "adopted_note": note, "metrics_tables": tables}, parent=pid)
    for s in d.get("scene", []):
        key = f"scene/{s['group']}"
        m = {k: s[k] for k in ("n", "ok", "scenes", "scene_ok", "unseen", "unseen_ok") if num(s.get(k))}
        rec.run("cls", f"{pkey}/{key}", key, end, end, p, "file_mtime_only", params={"split": "장면 분리", "group": s["group"], "part": s["part"]},
                metrics=m, tags={"adopted": adopted, "adopted_note": note, "metrics_tables": tables}, parent=pid)


def do_cls(rec: Recorder) -> None:
    do_cls_v1(rec)
    for relp in CLS_INFO:
        if relp != "results.json":
            do_cls_train_file(rec, relp)


# ---------------------------------------------------------------- 역할 모델
_STAMP = re.compile(r"^\w{3} (\w{3})\s+(\d+) (\d\d:\d\d:\d\d)\s+(\d{4})\s*$")


def role_v2_time(cv: Path, cfg: str) -> tuple[datetime, datetime, str, Path | None]:
    """역할 v2 cv json 의 시작·끝. 로그에 그 cfg 의 결과 줄이 있을 때만 로그를 쓴다."""
    end_m = mtime(cv)
    short = cfg[len("nostaged_"):] if cfg.startswith("nostaged_") else cfg
    for logp in (cv.parent / f"log_{short}.txt", cv.parent / "log_train.txt", cv.parent / "log_train_syn.txt"):
        if not logp.exists():
            continue
        lines = logp.read_text(encoding="utf-8", errors="replace").splitlines()
        hit = next((i for i, l in enumerate(lines) if l.startswith(f"{cfg} {{")), None)
        if hit is None:
            continue
        stamps = [(i, _STAMP.match(l)) for i, l in enumerate(lines)]
        stamps = [(i, datetime.strptime(f"{m.group(1)} {m.group(2)} {m.group(3)} {m.group(4)}", "%b %d %H:%M:%S %Y").replace(tzinfo=LOCAL))
                  for i, m in stamps if m]
        before = [t for i, t in stamps if i < hit]
        after = [t for i, t in stamps if i > hit]
        if before and after:
            return before[-1], after[0], "log_datestamps", logp
        ends = [int(m.group(1)) for l in lines if (m := re.match(r"^끝 (\d+)초\s*$", l))]
        if ends:
            lend = mtime(logp)
            lstart = lend - timedelta(seconds=ends[-1])
            if lstart <= end_m <= lend + timedelta(seconds=5):
                return lstart, lend, "log_end_secs+log_mtime", logp
    return end_m, end_m, "file_mtime_only", None


def role_v2_metrics(d: dict) -> tuple[dict, dict]:
    m, tags = {}, {}
    cv = d.get("cv") or {}
    if num(cv.get("n_eval")):
        m["cv.n_eval"] = cv["n_eval"]
    for k in ("seat", "fair", "all", "winner"):
        add_frac(m, f"cv.{k}", cv.get(k))
    if cv.get("seat_bad"):
        tags["cv.seat_bad"] = ",".join(cv["seat_bad"])
    f = d.get("field") or {}
    if f:
        add_frac(m, "outside_eval.field15.total", f.get("total"))
        for r, v in (f.get("roles") or {}).items():
            add_frac(m, f"outside_eval.field15.{r}", v)
        tags["outside_eval_note"] = "field15 = 10-24 삼각대 테스트 15장 — 11-10 사용자 지침으로 채점에 안 쓰는 평가 밖 세트(파일에 있어 옮김)"
    return m, tags


def do_roles(rec: Recorder) -> None:
    # 1) 패치 분류기 cv.json(role_train.py)
    p = ROLE / "cv.json"
    tables, adopted, note = ROLE_INFO["cv.json"]
    d = json.loads(p.read_text(encoding="utf-8"))
    tl = ROLE / "train_log.txt"
    end = mtime(p)
    start, tsrc, arts = end, "file_mtime_only", [(p, "source")]
    if tl.exists() and abs((mtime(tl) - end).total_seconds()) < 5:
        secs = [int(m.group(1)) for l in tl.read_text(encoding="utf-8").splitlines() if (m := re.search(r"} (\d+)초$", l))]
        if secs:
            start, tsrc = end - timedelta(seconds=secs[-1]), "train_log_cum_secs+mtime"
            arts.append((tl, "source"))
    m = {"n": d["n"]} if num(d.get("n")) else {}
    for r, v in (d.get("total") or {}).items():
        add_frac(m, f"total.{r}", v)
    for fold, rv in (d.get("per_fold") or {}).items():
        for r, v in rv.items():
            add_frac(m, f"fold.{fold}.{r}", v)
    rec.run("roles", "roles/cv.json", "패치 역할 분류기 (cv.json)", start, end, p, tsrc,
            params={"train_script": "experiments/tile_classifier/role_train.py", **{f"args.{k}": v for k, v in (d.get("args") or {}).items()}},
            metrics=m, tags={"adopted": adopted, "adopted_note": note, "metrics_tables": tables}, artifacts=arts)
    # 2) 상자 집합 Transformer set_cv*.json(role_set.py) — 시각 근거 없음(mtime), 표는 파일 이름 자동 찾기
    for p in sorted(ROLE.glob("set_cv*.json"), key=lambda x: x.stat().st_mtime):
        d = json.loads(p.read_text(encoding="utf-8"))
        end = mtime(p)
        m = {}
        add_frac(m, "all", d.get("all"))
        add_frac(m, "rule.all", d.get("rule_all"))
        for r, v in (d.get("total") or {}).items():
            add_frac(m, f"total.{r}", v)
        for r, v in (d.get("rule_total") or {}).items():
            add_frac(m, f"rule.total.{r}", v)
        for fold, rv in (d.get("per_fold") or {}).items():
            for r, v in rv.items():
                add_frac(m, f"fold.{fold}.{r}", v)
        tables = tables_mentioning(p.stem)
        rec.run("roles", f"roles/{p.name}", f"집합 역할 모델 ({p.name})", end, end, p, "file_mtime_only",
                params={"train_script": "experiments/tile_classifier/role_set.py", **{f"args.{k}": v for k, v in (d.get("args") or {}).items()}},
                metrics=m, tags={"adopted": "unknown", "adopted_note": "set_cv 실행별 채택 판정은 이 스크립트가 확인하지 않음",
                                 "metrics_tables": tables, "metrics_tables_source": "auto-grep(파일 이름이 언급된 표)" if tables else None,
                                 "rule_note": "rule.* = 같은 파일 안 규칙 기준선(학습 없음)"},
                artifacts=[(p, "source")])
    # 3) v2 cv_*.json(role_v2_train.py · role_v3r15*_run.py) + 캐글 v3pre
    for p in sorted((ROLE / "v2").glob("cv_*.json"), key=lambda x: x.stat().st_mtime) + [ROLE / "v2/kaggle_v3/out/cv_nostaged_v3pre.json"]:
        relp = p.relative_to(ROLE).as_posix()
        if relp in ROLE_SKIP:
            print("건너뜀", relp, "—", ROLE_SKIP[relp])
            continue
        if relp not in ROLE_INFO:
            print("ROLE_INFO 에 없음 — 건너뜀", relp)
            continue
        tables, adopted, note = ROLE_INFO[relp]
        d = json.loads(p.read_text(encoding="utf-8"))
        cfg = d.get("cfg", p.stem)
        arts = [(p, "source")]
        if "kaggle_v3" in relp:
            lt = (p.parent / "log.txt").read_text(encoding="utf-8").splitlines()
            st = next(re.match(r"^시작 (\d{4}-\d\d-\d\d \d\d:\d\d:\d\d)", l) for l in lt if l.startswith("시작 "))
            secs = [int(m.group(1)) for l in lt if l.startswith("끝 ") and (m := re.search(r"(\d+)초\s*$", l))]
            start = datetime.strptime(st.group(1), "%Y-%m-%d %H:%M:%S").replace(tzinfo=timezone.utc).astimezone(LOCAL)
            end = start + timedelta(seconds=secs[-1])
            tsrc, logp = "kaggle_log_start_utc", p.parent / "log.txt"
            extra_tags = {"time_check": "표 1-129 '00:02~00:58(KST)·전체 3,338초' 와 같음", "kernel_slug": "jjh7757/mahjong-role-v3"}
            kernel = TC / "role_kernel_v3"
        else:
            start, end, tsrc, logp = role_v2_time(p, cfg)
            extra_tags, kernel = {}, None
        if logp:
            arts.append((logp, "source"))
        m, mtags = role_v2_metrics(d)
        params = {k: d[k] for k in ("cfg", "synth", "pre", "aug", "epochs", "n_train") if k in d}
        tags = {"adopted": adopted, "adopted_note": note, "metrics_tables": tables, **mtags, **extra_tags}
        if kernel and kernel.exists():
            scripts = [x for x in kernel.iterdir() if x.is_file() and x.suffix in (".py", ".json")]
            if scripts and all(mtime(x) <= start for x in scripts):
                arts += [(x, "kernel") for x in scripts]
            else:
                tags["kernel_script_note"] = "role_kernel_v3 파일이 실행 시작 뒤에 고쳐져 넣지 않음"
        rec.run("roles", f"roles/{relp}", f"{cfg} ({p.name})", start, end, p, tsrc, params=params, metrics=m, tags=tags, artifacts=arts)


# ---------------------------------------------------------------- 요약
def summary() -> None:
    os.environ.setdefault("MLFLOW_DISABLE_AGENT_HINT", "1")
    import mlflow
    from mlflow.tracking import MlflowClient

    mlflow.set_tracking_uri(TRACKING)
    c = MlflowClient()
    for key, (name, _) in EXPS.items():
        e = c.get_experiment_by_name(name)
        if e is None:
            print(name, "없음")
            continue
        runs = c.search_runs([e.experiment_id], max_results=5000)
        parents = [r for r in runs if "mlflow.parentRunId" not in r.data.tags]
        kids = [r for r in runs if "mlflow.parentRunId" in r.data.tags]
        n_keys = sum(len(r.data.metrics) for r in runs)
        n_points = 0
        for r in runs:
            for k in r.data.metrics:
                n_points += len(c.get_metric_history(r.info.run_id, k)) if key in ("det", "pose") else 1
        keys = Counter(r.data.tags.get("source_key") for r in runs)
        dup = [k for k, n in keys.items() if n > 1]
        ts = Counter(r.data.tags.get("time_source") for r in runs)
        print(f"{name}: run {len(runs)} (부모·단독 {len(parents)}, 자식 {len(kids)}) · 지표 이름 {n_keys} · 지표 값 {n_points} · "
              f"source_key 중복 {len(dup)} · time_source {dict(ts)}")
    for name in PROTECTED:
        e = c.get_experiment_by_name(name)
        if e:
            print(f"{name}: run {len(c.search_runs([e.experiment_id], max_results=5000))} (안 건드림)")


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", nargs="?", default="backfill", choices=["backfill", "summary"])
    ap.add_argument("--reset", action="store_true", help="history-* 실험의 run 만 지우고 다시(tile-models·eval-gate 는 안 건드림)")
    a = ap.parse_args()
    if a.cmd == "summary":
        summary()
        return
    rec = Recorder(a.reset)
    for name, fn in (("det", do_det), ("pose", do_pose), ("cls", do_cls), ("roles", do_roles)):
        before = dict(rec.stats)
        fn(rec)
        print(f"{EXPS[name][0]}: 새로 {rec.stats['new'] - before.get('new', 0)} · 건너뜀 {rec.stats['skip'] - before.get('skip', 0)}")
    print("합계", dict(rec.stats))
    summary()


if __name__ == "__main__":
    main()
