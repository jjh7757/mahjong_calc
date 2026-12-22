"""MLflow 실험 추적·모델 등록 되채우기(MLOps 3단계, 2026-12-21).

서버 모델 등록부(mahjong-recognizer models/registry.json)의 ONNX 마다 실험 "tile-models" 에 run 하나를 만들고
(params = 학습 스크립트·데이터·들어온 커밋, tags = sha256·파일·상태·표 번호, metrics = docs/metrics.md 에 실제로 적힌 값만),
ONNX 를 산출물로 올려 Model Registry 에 등록한다. 운영(active) 버전에는 alias "production", 옛 버전(rollback)은 alias 없음.
등록 결과(model_name, version)를 registry.json 의 mlflow 칸에 써 넣는다.
다시 돌려도 같은 sha256 의 run·버전은 새로 만들지 않는다(tag sha256 으로 찾음).

  python -X utf8 experiments/mlops/mlflow_backfill.py [--registry <registry.json>]
  python -X utf8 experiments/mlops/mlflow_backfill.py gate-report <eval-report.json>   게이트 보고서를 실험 "eval-gate" 에 기록
  mlflow ui --backend-store-uri sqlite:///C:/Users/jjh7757/dev/mahjong_calc/experiments/mlops/mlflow.db        보기

추적 저장소 mlflow.db · 산출물 mlartifacts/ 는 커밋하지 않는다(.gitignore). Claude API 등 외부 호출 없음.
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
DB = HERE / "mlflow.db"
TRACKING = "sqlite:///" + DB.as_posix()
ARTIFACTS = HERE / "mlartifacts"
DEFAULT_REGISTRY = Path("C:/Users/jjh7757/dev/mahjong-recognizer-mlops/models/registry.json")
EXP_MODELS, EXP_GATE = "tile-models", "eval-gate"

# 등록부 이름 → MLflow 등록 모델 이름(같은 일을 하는 모델의 판들이 한 이름 아래 버전으로)
FAMILY = {
    "tile-yolo26n": "tile-det",
    "tile-obb-r8": "tile-obb",
    "tile-cls-mnv3s": "tile-cls", "tile-cls-mnv3s-v2": "tile-cls", "tile-cls-mnv3s-v3": "tile-cls",
    "tile-cls-alt": "tile-cls-alt", "tile-cls-alt-v2": "tile-cls-alt", "tile-cls-alt-v3": "tile-cls-alt",
    "tile-roles": "tile-roles", "tile-roles-rot": "tile-roles", "tile-roles-v3r15d": "tile-roles",
    "mahjong-yolo11s": "river-yolo11s",
    "mortal-s42": "mortal-s42",
}

# docs/metrics.md 에 실제로 적힌 값만 옮김: (표 번호, 키, 값). 키 이름은 "t<표>.<키>" 로 기록된다.
# 모델 파일 자체로 잰 값이 아닌 경우(나눔 모델·같은 학습 설정 등)는 METRIC_NOTE 에 적는다.
_PAIR_1102 = [  # 표 1-26(+줄 행) · 1-28(t4g.small 통째 검출 1번) · 1-29(YOLO26 틀 + 분류기 2방향) — 2회차 검출기 + 분류기 한 벌
    ("1-26", "frame_ok", 22), ("1-26", "frame_n", 31), ("1-26", "solo_ok", 28), ("1-26", "solo_n", 37), ("1-26", "solo_bad_auto", 0),
    ("1-28", "t4g_single_total_median_s", 0.69), ("1-28", "t4g_single_total_p90_s", 0.91), ("1-28", "t4g_single_total_max_s", 1.02),
    ("1-29", "river_ok", 33), ("1-29", "river_n", 34),
]
_DEPLOY_1105 = [  # 표 1-71 운영 b57e2ce final(assets): 8회차 자리 검출기 + 역할 모델 9칸(tile-roles)
    ("1-71", "prod_localroles_hybrid_ok", 31), ("1-71", "prod_localroles_n", 32), ("1-71", "prod_localroles_bad_auto", 1),
    ("1-71", "prod_localseat_ok", 29), ("1-71", "prod_localseat_bad_auto", 2),
    ("1-71", "prod_localroles_median_s", 1.66), ("1-71", "prod_localroles_p90_s", 1.82), ("1-71", "prod_localroles_max_s", 2.15),
]
METRICS: dict[str, list[tuple[str, str, float]]] = {
    "tile-yolo26n": _PAIR_1102,
    "tile-cls-mnv3s": _PAIR_1102,
    "tile-cls-alt": [],
    "tile-cls-mnv3s-v2": [
        ("1-100", "holdout_upright_ok", 1168), ("1-100", "holdout_upright_n", 1168),
        ("1-100", "robust_orig_prod_scenes", 32), ("1-100", "robust_orig_prod_tiles", 421),
        ("1-100", "robust_orig_prod_unsafe", 0), ("1-100", "robust_orig_prod_unsafe_app", 0),
    ],
    "tile-cls-alt-v2": [("1-100", "holdout_upright_ok", 1167), ("1-100", "holdout_upright_n", 1168)],
    "tile-cls-mnv3s-v3": [
        ("1-118", "flip_upright_ok", 1164), ("1-118", "flip_r180_ok", 1164), ("1-118", "flip_read_any_ok", 1164), ("1-118", "flip_n", 1168),
        ("1-118", "upright_3m_wrong", 0), ("1-118", "upright_3m_n", 37),
        ("1-118", "holdout_axis_ok", 1328), ("1-118", "holdout_axis_n", 1329),
        ("1-118", "robust21_prod_scenes", 554), ("1-118", "robust21_prod_tiles", 8196),
        ("1-118", "robust21_prod_unsafe", 11), ("1-118", "robust21_prod_unsafe_app", 5),
        ("1-118", "field15_server_tiles", 189), ("1-118", "field15_server_tiles_n", 196),
        ("1-119", "prod_flow_ok", 31), ("1-119", "prod_flow_n", 32), ("1-119", "prod_flow_tiles", 435), ("1-119", "prod_flow_tiles_n", 436),
        ("1-119", "prod_flow_bad_auto_nowarn", 0),
        ("1-119", "prod_flow_total_median_s", 6.1), ("1-119", "prod_flow_total_p90_s", 6.8), ("1-119", "prod_flow_total_max_s", 8.3),
    ],
    "tile-cls-alt-v3": [("1-118", "holdout_axis_ok", 1328), ("1-118", "holdout_axis_n", 1329)],
    "tile-obb-r8": _DEPLOY_1105,
    "tile-roles": _DEPLOY_1105,
    "tile-roles-rot": [
        ("1-78", "cv_ok", 1026), ("1-78", "cv_n", 1046), ("1-78", "field15_boxes_ok", 705), ("1-78", "field15_boxes_n", 706),
        ("1-78", "bench_hybrid_ok", 32), ("1-78", "bench_n", 32), ("1-78", "bench_hybrid_bad_auto", 0), ("1-78", "bench_model_ok", 31),
        ("1-78", "bench_hybrid_median_s", 0.67), ("1-78", "bench_hybrid_p90_s", 0.74), ("1-78", "bench_hybrid_max_s", 0.80),
    ],
    "tile-roles-v3r15d": [
        ("1-139", "scenes26_ok", 23), ("1-139", "scenes26_n", 26), ("1-139", "boxes_ok", 1491), ("1-139", "boxes_n", 1509),
        ("1-139", "field15_boxes_ok", 705), ("1-139", "field15_boxes_n", 706),
        ("1-141", "robust19_fold_scenes", 513), ("1-141", "robust19_fold_scenes_n", 608),
        ("1-141", "robust19_fold_tiles", 7465), ("1-141", "robust19_fold_tiles_n", 7999),
        ("1-141", "robust19_fold_unsafe", 19), ("1-141", "robust19_fold_unsafe_app", 4),
        ("1-141", "robust19_prod_scenes", 528), ("1-141", "robust19_prod_tiles", 7520),
        ("1-141", "robust19_prod_unsafe", 10), ("1-141", "robust19_prod_unsafe_app", 4),
    ],
    "mahjong-yolo11s": [("3", "river_ron_ok", 60), ("3", "river_ron_n", 60), ("3", "river_seat_ok", 180), ("3", "river_seat_n", 180),
                        ("3", "river_median_s", 4.4)],
    "mortal-s42": [("16-22", "prod_decisions_same", 371), ("16-22", "prod_decisions_n", 371),
                   ("16-22", "prod_roundtrip_median_s", 0.88), ("16-22", "prod_roundtrip_p90_s", 1.27), ("16-22", "prod_roundtrip_max_s", 1.29)],
}
METRIC_NOTE = {
    "tile-yolo26n": "표 1-26·1-28·1-29 는 같은 2회차 학습의 나눔 모델(그 사진을 안 배운 것)과 분류기 한 벌로 잰 값 — 운영 파일(전부 학습)로 잰 것 아님",
    "tile-cls-mnv3s": "표 1-26·1-28·1-29 는 2회차 검출기 + 분류기 나눔 모델 한 벌로 잰 값 — 운영 파일(전부 학습)로 잰 것 아님",
    "tile-cls-alt": "표 1-93 은 신호 문턱 고르기 표라 이 파일 하나로 잰 숫자를 옮기지 않음",
    "tile-cls-mnv3s-v2": "holdout = 나눔 모델 cls4_*(씨드 10), robust orig prod = 이 파일(26장 세트 /32·/421, 이 사진을 배움)",
    "tile-cls-alt-v2": "holdout = 나눔 모델 씨드 11",
    "tile-cls-mnv3s-v3": "flip·holdout = 나눔 모델 cls6_*, robust prod·테스트 15장(평가 밖)·1-119 앱 흐름 = 이 파일(1-119 는 이 사진을 배운 운영 모델이라 평가 아님)",
    "tile-cls-alt-v3": "표 1-118 '(s1 같음)' — 나눔 모델 씨드 11",
    "tile-obb-r8": "표 1-71 운영 b57e2ce 배포 확인(final 파일, 개발 /32, 역할 모델 9칸 tile-roles 와 한 벌)",
    "tile-roles": "표 1-71 운영 b57e2ce 배포 확인(final 파일, 개발 /32, 8회차 검출기 tile-obb-r8 와 한 벌)",
    "tile-roles-rot": "표 1-78: 교차 검증(라벨 수정 뒤 /1,046)·테스트 15장 상자(평가 밖)·자리 판독 벤치(개발 25장 전부로 미세 조정해 낙관적)",
    "tile-roles-v3r15d": "표 1-139(1단계 교차 검증)·1-141(회귀 19변형) — 테스트 15장은 평가 밖",
    "mahjong-yolo11s": "표 3 '강 끝 판독' YOLO11 s 틀 + 조각 행(B·C·D 60장면), p90·최대는 동시 측정 API 대기라 옮기지 않음",
    "mortal-s42": "표 16-22 운영 9d2a4f6 배포 확인(운영 응답 = 노트북 녹음, 21판)",
}


def mlflow_setup():
    os.environ.setdefault("MLFLOW_DISABLE_AGENT_HINT", "1")
    import mlflow
    from mlflow.tracking import MlflowClient

    mlflow.set_tracking_uri(TRACKING)
    client = MlflowClient()
    for name in (EXP_MODELS, EXP_GATE):
        if client.get_experiment_by_name(name) is None:
            client.create_experiment(name, artifact_location=(ARTIFACTS / name).resolve().as_uri())
    return mlflow, client


def family(m: dict) -> str:
    """등록 모델 이름 — FAMILY 에 없는 새 이름(retrain.py 가 더한 항목)은 등록부 mlflow.model_name 을 따른다."""
    return FAMILY.get(m["name"]) or m["mlflow"]["model_name"]


def commit_date(server: Path, sha: str | None) -> str:
    if not sha:  # retrain.py 가 더한 항목은 병합 전까지 introduced_commit 이 null — 맨 뒤로
        return "9999"
    r = subprocess.run(["git", "-C", str(server), "show", "-s", "--format=%cI", sha], capture_output=True, text=True)
    return r.stdout.strip() or "9999"


def find_run(client, exp_id: str, sha256: str):
    runs = client.search_runs([exp_id], filter_string=f"tags.sha256 = '{sha256}'", max_results=5)
    return runs[0] if runs else None


def find_version(client, model_name: str, sha256: str):
    from mlflow.exceptions import MlflowException

    try:
        client.get_registered_model(model_name)
    except MlflowException:
        client.create_registered_model(model_name, description=f"mahjong-recognizer {model_name} (models/registry.json)")
        return None
    for v in client.search_model_versions(f"name = '{model_name}'"):
        if v.tags.get("sha256") == sha256:
            return v
    return None


def write_json(p: Path, obj) -> None:
    with open(p, "w", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps(obj, ensure_ascii=False, indent=1) + "\n")


def backfill(reg_path: Path) -> None:
    mlflow, client = mlflow_setup()
    server = reg_path.resolve().parents[1]
    reg = json.loads(reg_path.read_text(encoding="utf-8"))
    exp = client.get_experiment_by_name(EXP_MODELS)
    # 들어온 커밋 순서로 등록해 버전 번호가 시간 순이 되게
    models = sorted(reg["models"], key=lambda m: (commit_date(server, m["provenance"]["introduced_commit"]), m["name"]))
    for m in models:
        onnx = server / m["file"]
        model_name = family(m)
        pv = m["provenance"]
        run = find_run(client, exp.experiment_id, m["sha256"])
        if run is None:
            with mlflow.start_run(experiment_id=exp.experiment_id, run_name=m["name"]) as r:
                mlflow.log_params({
                    "train_script": pv.get("train_script") or "null", "export_script": pv.get("export_script") or "null",
                    "data": pv.get("data") or "null", "introduced_commit": (pv["introduced_commit"] or "null"), "last_commit": pv.get("last_commit") or "null",
                })
                tags = {"sha256": m["sha256"], "file": m["file"], "status": m["status"], "bytes": str(m["bytes"]), "env": m.get("env") or "null",
                        "role": m["role"], "metrics_tables": ",".join(pv.get("metrics_tables") or []) or "null", "registered_model": model_name}
                if m["name"] in METRIC_NOTE:
                    tags["metrics_note"] = METRIC_NOTE[m["name"]]
                mlflow.set_tags(tags)
                rows = METRICS.get(m["name"], [])
                if rows:
                    mlflow.log_metrics({f"t{t}.{k}": float(v) for t, k, v in rows})
                mlflow.log_artifact(str(onnx), artifact_path="model")
                run_id = r.info.run_id
            print("run 만듦", m["name"], run_id)
        else:
            run_id = run.info.run_id
            client.set_tag(run_id, "status", m["status"])  # 상태는 바뀔 수 있다(active ↔ rollback)
            print("run 있음", m["name"], run_id)
        v = find_version(client, model_name, m["sha256"])
        if v is None:
            v = client.create_model_version(model_name, source=f"runs:/{run_id}/model", run_id=run_id,
                                            tags={"sha256": m["sha256"], "file": m["file"], "status": m["status"],
                                                  "introduced_commit": (pv["introduced_commit"] or "null")},
                                            description=m["role"])
            print("  버전 등록", model_name, v.version)
        else:
            client.set_model_version_tag(model_name, v.version, "status", m["status"])
            print("  버전 있음", model_name, v.version)
        m["mlflow"] = {"model_name": model_name, "version": int(v.version)}
    # alias: 운영(active)이 있는 이름은 production 을 그 버전에, 없으면 지움
    for model_name in sorted(set(FAMILY.values())):
        act = [m for m in reg["models"] if family(m) == model_name and m["status"] == "active"]
        if len(act) > 1:
            raise SystemExit(f"{model_name} 에 active 가 둘 이상: {[m['name'] for m in act]}")
        if act:
            client.set_registered_model_alias(model_name, "production", str(act[0]["mlflow"]["version"]))
        else:
            try:
                client.delete_registered_model_alias(model_name, "production")
            except Exception:  # noqa: BLE001 — 없으면 그만
                pass
    write_json(reg_path, reg)
    print("registry.json mlflow 칸 갱신 →", reg_path)
    for model_name in sorted(set(FAMILY.values())):
        rm = client.get_registered_model(model_name)
        vers = sorted(client.search_model_versions(f"name = '{model_name}'"), key=lambda x: int(x.version))
        print(f"{model_name}: " + ", ".join(f"v{x.version} {x.tags.get('file', '').split('/')[-1]}" for x in vers)
              + f" · aliases {dict(rm.aliases)}")


def log_gate_report(report_path: Path) -> str:
    """eval/gate.py 보고서 하나를 실험 eval-gate 에 기록(게이트의 --mlflow 와 같은 내용). run id 를 돌려준다."""
    mlflow, client = mlflow_setup()
    rep = json.loads(report_path.read_text(encoding="utf-8"))
    exp = client.get_experiment_by_name(EXP_GATE)
    verdict = {True: "pass", False: "fail", None: "none"}[rep["verdict"]["pass"]]
    with mlflow.start_run(experiment_id=exp.experiment_id, run_name=f"gate {rep['git_sha'][:12]} {rep['measured_at']}") as r:
        mlflow.set_tags({"git_sha": rep["git_sha"], "evalset_version": rep["evalset"]["version"],
                         "evalset_set_sha256": rep["evalset"]["set_sha256"], "verdict": verdict,
                         **{f"model.{k}": f"{v['file']}:{v['sha256']}" for k, v in rep["models"].items() if v}})
        mlflow.log_params({k: rep["config"][k] for k in ("threads", "max_side", "mode")})
        mlflow.log_metrics({k: float(v) for k, v in rep["summary"].items() if isinstance(v, (int, float))})
        mlflow.log_artifact(str(report_path))
        return r.info.run_id


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", nargs="?", default="backfill", choices=["backfill", "gate-report"])
    ap.add_argument("report", nargs="?", help="gate-report: eval/gate.py 보고서 JSON")
    ap.add_argument("--registry", default=str(DEFAULT_REGISTRY))
    a = ap.parse_args()
    if a.cmd == "gate-report":
        if not a.report:
            raise SystemExit("gate-report <report.json>")
        print("eval-gate run", log_gate_report(Path(a.report)))
    else:
        backfill(Path(a.registry))


if __name__ == "__main__":
    main()
