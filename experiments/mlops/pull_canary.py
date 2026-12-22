"""운영 정기 점검(canary) 보고서를 MLflow 실험 "prod-canary" 로 끌어오기(MLOps 4단계, 2026-12-21).

서버 저장소(mahjong-recognizer)의 .github/workflows/canary.yml 이 매일 남기는 Actions 산출물(canary-report-<날짜>/canary-report.json)을
gh 로 받아, 같은 추적 저장소(mlflow.db)의 실험 "prod-canary" 에 보고서 하나 = run 하나로 기록한다.
  start_time = 보고서의 잰 시각(measured_at), tags = 운영 git_sha · 평가 세트 지문 · 판정 · gh run id · 대상 주소,
  metrics = summary(맞음 · 패 단위 · unsafe … · 응답 시간 중앙/p90/최대) + 서버 안 판독 시간 + 다시 보낸 횟수, 산출물 = 보고서 JSON.
같은 보고서는 두 번 넣지 않는다(tag dedup_key: gh run 이면 "gh:<run id>", --report 면 "file:<보고서 sha256>").

  python -X utf8 experiments/mlops/pull_canary.py                    최근 실행들(--limit 30)의 산출물을 받아 기록
  python -X utf8 experiments/mlops/pull_canary.py --report <json>    로컬 보고서 하나를 기록(eval.canary --out 으로 만든 것)
  mlflow ui --backend-store-uri sqlite:///C:/Users/jjh7757/dev/mahjong_calc/experiments/mlops/mlflow.db

다른 실험(tile-models · eval-gate · history-*)은 건드리지 않는다. Claude API 등 LLM 호출 없음(gh · 로컬 sqlite 만).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import subprocess
import sys
import tempfile
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
DB = HERE / "mlflow.db"
TRACKING = "sqlite:///" + DB.as_posix()
ARTIFACTS = HERE / "mlartifacts"
EXP = "prod-canary"
REPO = "jjh7757/mahjong-recognizer"
WORKFLOW = "canary.yml"


def mlflow_setup():
    """mlflow_backfill.mlflow_setup 과 같은 꼴 — 이 실험만 만든다."""
    os.environ.setdefault("MLFLOW_DISABLE_AGENT_HINT", "1")
    import mlflow
    from mlflow.tracking import MlflowClient

    mlflow.set_tracking_uri(TRACKING)
    client = MlflowClient()
    exp = client.get_experiment_by_name(EXP)
    exp_id = exp.experiment_id if exp else client.create_experiment(EXP, artifact_location=(ARTIFACTS / EXP).resolve().as_uri())
    return mlflow, client, exp_id


def gh(*args: str) -> str:
    r = subprocess.run(["gh", *args], capture_output=True, text=True, encoding="utf-8")
    if r.returncode != 0:
        raise RuntimeError(f"gh {' '.join(args)} 실패: {r.stderr.strip()[:300]}")
    return r.stdout


def epoch_ms(stamp: str) -> int:
    """'2026-12-21T21:42:30+0900' → 밀리초."""
    return int(datetime.strptime(stamp, "%Y-%m-%dT%H:%M:%S%z").timestamp() * 1000)


def already(client, exp_id: str, key: str) -> bool:
    return bool(client.search_runs([exp_id], filter_string=f"tags.dedup_key = '{key}'", max_results=1))


def log_report(mlflow, client, exp_id: str, path: Path, dedup_key: str, gh_run: dict | None = None) -> str | None:
    """보고서 하나 → run 하나. 이미 있으면 None."""
    if already(client, exp_id, dedup_key):
        print(f"  있음(건너뜀) {dedup_key}")
        return None
    rep = json.loads(path.read_text(encoding="utf-8"))
    if rep.get("kind") != "canary":
        raise SystemExit(f"정기 점검 보고서가 아님(kind={rep.get('kind')}): {path}")
    start = epoch_ms(rep["measured_at"])
    v = rep.get("verdict") or {}
    verdict = {True: "pass", False: "fail", None: "none"}[v.get("pass")]
    tags = {
        "dedup_key": dedup_key,
        "kind": "canary",
        "git_sha": str((rep.get("server") or {}).get("git_sha")),
        "evalset_version": rep["evalset"]["version"],
        "evalset_set_sha256": rep["evalset"]["set_sha256"],
        "verdict": verdict,
        "target": rep.get("target", ""),
        "measured_at": rep["measured_at"],
        "mlflow.runName": f"canary {str((rep.get('server') or {}).get('git_sha'))[:12]} {rep['measured_at']}",
    }
    if v.get("reasons"):
        tags["reasons"] = " | ".join(v["reasons"])[:4900]
    if gh_run:
        tags.update({"gh_run_id": str(gh_run["databaseId"]), "gh_event": gh_run.get("event", ""),
                     "gh_conclusion": gh_run.get("conclusion") or "", "gh_url": gh_run.get("url", "")})
    run = client.create_run(exp_id, start_time=start, tags=tags)
    rid = run.info.run_id
    metrics = {k: float(x) for k, x in rep["summary"].items() if isinstance(x, (int, float)) and not isinstance(x, bool)}
    for k, x in (rep.get("server_time_s") or {}).items():
        metrics[f"server_time_{k}_s"] = float(x)
    metrics["retries"] = float(rep.get("retries", 0))
    metrics["pass"] = 1.0 if v.get("pass") else 0.0
    if isinstance(rep.get("duration_s"), (int, float)):
        metrics["duration_s"] = float(rep["duration_s"])
    for k, x in metrics.items():
        client.log_metric(rid, k, x, timestamp=start, step=0)
    for k in ("time_factor", "grid_src", "route"):
        if (val := (rep.get("config") or {}).get(k)) is not None:
            client.log_param(rid, k, val)
    client.log_artifact(rid, str(path))
    end = start + int(1000 * float(rep.get("duration_s") or 0))
    client.set_terminated(rid, status="FINISHED", end_time=end)
    print(f"  기록 {dedup_key} → run {rid} ({verdict}, ok {rep['summary'].get('ok')}/{rep['summary'].get('n')}, "
          f"p90 {rep['summary'].get('time_p90_s')}s)")
    return rid


def pull_runs(mlflow, client, exp_id: str, limit: int) -> int:
    runs = json.loads(gh("run", "list", "-R", REPO, "--workflow", WORKFLOW, "--limit", str(limit),
                         "--json", "databaseId,status,conclusion,createdAt,event,url"))
    n = 0
    for r in runs:
        if r["status"] != "completed":
            print(f"  진행 중(건너뜀) gh:{r['databaseId']}")
            continue
        key = f"gh:{r['databaseId']}"
        if already(client, exp_id, key):
            print(f"  있음(건너뜀) {key}")
            continue
        with tempfile.TemporaryDirectory(prefix="canary-") as d:
            try:
                gh("run", "download", str(r["databaseId"]), "-R", REPO, "-p", "canary-report-*", "-D", d)
            except RuntimeError as e:  # 비밀값이 없어 건너뛴 실행 등은 산출물이 없다
                print(f"  산출물 없음 {key} ({r.get('conclusion')}): {str(e)[:120]}")
                continue
            files = sorted(Path(d).rglob("canary-report.json"))
            if not files:
                print(f"  산출물 없음 {key}")
                continue
            if log_report(mlflow, client, exp_id, files[0], key, r):
                n += 1
    return n


def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--report", default=None, help="로컬 보고서 JSON 하나를 기록")
    ap.add_argument("--gh-run-id", default=None, help="--report 가 어느 gh 실행의 것인지(주면 dedup_key 가 gh:<id>)")
    ap.add_argument("--limit", type=int, default=30, help="gh run list 개수")
    a = ap.parse_args(argv)
    mlflow, client, exp_id = mlflow_setup()
    if a.report:
        p = Path(a.report)
        key = f"gh:{a.gh_run_id}" if a.gh_run_id else "file:" + hashlib.sha256(p.read_bytes()).hexdigest()
        log_report(mlflow, client, exp_id, p, key, {"databaseId": a.gh_run_id} if a.gh_run_id else None)
        return 0
    try:
        n = pull_runs(mlflow, client, exp_id, a.limit)
    except RuntimeError as e:  # canary.yml 이 아직 master 에 없으면 gh 가 404
        print(e)
        return 1
    print(f"새로 기록 {n}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
