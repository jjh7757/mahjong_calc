"""재학습 파이프라인(MLOps 5번, 2026-12-21) — 새 라벨 세트를 넣고 손으로 시작하면 학습 → 기록 → 게이트 → 등록 → PR 까지 이어 간다.

완전 자동 트리거는 없다(새 라벨이 저절로 생기지 않고, 학습 전 라벨 독립 검토 규칙이 있다 — prepare 가 --labels-reviewed 를 요구).
첫 대상은 자리 검출기(tile-obb 계열, 캐글 GPU) 하나. 대상별로 다른 것(데이터셋 만들기 · 커널 틀 · 후보 파일 · 등록부 칸 · 코드 기본 경로)은
TARGETS 의 어댑터(DetObb) 안에만 있고, 단계 함수는 어댑터 메서드만 부른다 — 분류기 · 역할 모델은 어댑터를 더해 붙인다.

실행 폴더 하나 = 실행 하나: experiments/mlops/retrain_runs/<run_id>/ (.gitignore — 커밋 안 함)
  state.json   단계 상태 기계. 단계마다 status = done | dry-run | failed | skipped 와 결과(지문 · 경로 · run id · 판정 …)
  dataset/     prepare 가 만든 데이터셋(det_build.py 출력)          build_checks/  det_build 의 확인 그림(원래 data/det 에 쓰던 것을 여기로 돌림)
  server_src/  prepare 가 쓰는 서버 app/ 깨끗한 사본(git archive)   kernel/  kaggle-push 가 만든 커널(train_det.py · kernel-metadata.json)
  kernel.diff  커널 vs 틀(train_det_r8.py)                          kaggle_out/  kaggle-pull 이 받은 출력(--from-dir 이면 그 폴더를 그대로 가리킴)
  gate.json · gate.md · gate.log   게이트 보고서                    pr_body.md  PR 본문
이미 done 인 단계는 다시 돌리지 않는다(결과 파일 재사용, --redo 로만 다시).

단계(서브커맨드)와 바깥 효과 — ★ 표시만 --execute 가 있어야 실제로 한다(없으면 만들 파일 · 부를 명령만 보여 주는 dry-run):
  1 prepare      det_build.py 를 운영 모델과 같은 옵션(등록부 provenance 에서 읽음 — r8: --rim-blank --neg --backs --obb --recolor)으로 불러
                 dataset/ 를 만든다. 라벨 원본 · 사진 · 데이터셋 지문(sha256) · 장 수 · 클래스 수를 state 에. --labels-reviewed "<메모>" 없으면 멈춤.
                 --dataset <폴더> 면 만들지 않고 있는 데이터셋의 지문만 잰다. 바깥 효과 없음(로컬 파일만).
  2 kaggle-push  kernel/ 를 만든다(틀 = 등록부 train_script, 바꾸는 것: 데이터셋 id · run_id · 데이터셋 대조(이미지 수 · 바이트 · 라벨 지문 —
                 다르면 커널이 바로 멈춤) · ultralytics 고정(8.4.202 = r8 로그의 판), --epochs 등 덮어쓰기. 하이퍼파라미터 기본은 틀 그대로).
                 ★ 캐글 데이터셋 새 버전 올리기(kaggle datasets version|create) → 처리 끝날 때까지 기다림(datasets status) → kaggle kernels push(GPU 시간 씀).
  3 kaggle-pull  ★ kaggle kernels status / output. --from-dir <폴더> 면 이미 받은 출력 폴더를 그대로 씀(바깥 효과 없음, 오프라인 시험용).
  4 log          MLflow 실험 "retrain-tile-det" 에 history-tile-det 와 같은 꼴(부모 + fold 자식 · 에폭 곡선 · summary · params · tags)로 기록.
                 final 자식에 ONNX 를 산출물(model/)로 — 6단계 등록 버전의 source. 로컬 추적 저장소만(바깥 효과 없음).
  5 gate         서버 시험 worktree(C:/Users/jjh7757/dev/mahjong-recognizer-retrain, 브랜치 retrain/<run_id>, origin/master 에서)를 만들거나 재사용,
                 후보 ONNX 를 app/assets/<새 이름>.onnx 로, models/registry.json 에 항목 추가(옛 active → rollback), 코드 기본 경로(app/local_read.py)를
                 새 파일로(docs/mlops.md 2단계), python -m eval.gate --baseline eval/baseline.json. 실패면 여기서 멈춤(등록 · PR 안 함).
                 후보 sha256 이 등록부에 이미 있으면(같은 파일 다시 학습 · 되돌리기): 운영(active)과 같으면 바꾸지 않고 그대로 게이트만,
                 rollback 판이면 상태만 바꿈(새 항목 · 새 S3 키 없음). git fetch · worktree add 외에 바깥 효과 없음.
  6 register     MLflow 등록 모델(tile-obb)에 새 버전(source = 4단계 final run 의 model/ 산출물, tags sha256 · run_id …). alias 는 안 건드림
                 (production 은 배포 확인 뒤 사람이 — 또는 mlflow_backfill.py 다시 돌림). 같은 sha256 버전이 있으면 그 버전을 씀.
                 ★ python scripts/models.py push (S3 쓰기 — MLOps 쓰기 자격 증명 필요).
  7 pr           시험 worktree 브랜치에 커밋(registry.json · 코드 기본값). PR 본문(pr_body.md)에 게이트 요약 · 데이터 지문 · MLflow run/버전.
                 ★ git push -u origin retrain/<run_id> + gh pr create. --execute 는 register 의 S3 push 가 끝났을 때만(아니면 CI fetch 가 실패).
                 바뀐 것이 없으면(후보 = 운영) 커밋 · PR 없음.
  run            다음 단계부터 끝까지(kaggle-push 가 dry-run 이면 거기서 멈춤 · 게이트 실패면 멈춤). --from-dir 를 주면 kaggle-push 는 skipped.
  status         state 요약

실행 예:
  python -X utf8 experiments/mlops/retrain.py prepare --run-id r10 --labels-reviewed "11-xx 새 세션 독립 검토, 고침 N건"
  python -X utf8 experiments/mlops/retrain.py kaggle-push --run-id r10                 # 만들 커널 · 명령만
  python -X utf8 experiments/mlops/retrain.py kaggle-push --run-id r10 --execute       # 실제 업로드 · 커널 실행(캐글 GPU)
  python -X utf8 experiments/mlops/retrain.py run --run-id r10 --execute                # 받기 → 기록 → 게이트 → 등록(S3) → PR
  python -X utf8 experiments/mlops/retrain.py run --run-id t-a --from-dir experiments/tile_classifier/data/det/kaggle_out_r8   # 오프라인 시험
  python -X utf8 experiments/mlops/retrain.py status --run-id r10

지키는 것: Claude API 등 LLM 호출 없음. 원래 서버 체크아웃(C:/Users/jjh7757/dev/mahjong-recognizer)의 작업 트리는 건드리지 않는다(worktree add · fetch ·
읽기만). experiments/mlops/mlflow_history.py 의 캐글 로그 파싱 함수를 import 해서 쓴다(그 파일은 고치지 않음).
"""
from __future__ import annotations

import argparse
import difflib
import hashlib
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tarfile
import time
from datetime import datetime, timedelta
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
TC = REPO / "experiments" / "tile_classifier"
DET = TC / "data" / "det"
RUNS = HERE / "retrain_runs"
EVALSET = HERE / "evalset_v1"
TRACKING = "sqlite:///" + (HERE / "mlflow.db").as_posix()
ARTIFACTS = HERE / "mlartifacts"
SERVER_MAIN = Path(os.environ.get("RETRAIN_SERVER_REPO", "C:/Users/jjh7757/dev/mahjong-recognizer"))
SERVER_WT = Path(os.environ.get("RETRAIN_SERVER_WORKTREE", "C:/Users/jjh7757/dev/mahjong-recognizer-retrain"))
BASE_REF = "origin/master"
GH_REPO = "jjh7757/mahjong-recognizer"
KAGGLE_USER = "jjh7757"
STEPS = ["prepare", "kaggle-push", "kaggle-pull", "log", "gate", "register", "pr"]
CO_AUTHOR = "Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
PR_FOOTER = "🤖 Generated with [Claude Code](https://claude.com/claude-code)"
RUN_ID_RE = re.compile(r"^[a-z0-9][a-z0-9-]{0,38}[a-z0-9]$")
os.environ.setdefault("MLFLOW_DISABLE_AGENT_HINT", "1")
MODEL_ENVS = ("LOCAL_DET_MODEL", "LOCAL_SEAT_MODEL", "LOCAL_CLS_MODEL", "LOCAL_ALT_CLS_MODEL", "LOCAL_ROLE_MODEL")


# ---------------------------------------------------------------- 도움 함수
def now() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def sha256_file(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def write_json(p: Path, obj) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    with open(p, "w", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps(obj, ensure_ascii=False, indent=1) + "\n")


def write_text(p: Path, s: str) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    with open(p, "w", encoding="utf-8", newline="\n") as f:
        f.write(s)


def rel(p: Path) -> str:
    try:
        return Path(p).resolve().relative_to(REPO).as_posix()
    except ValueError:
        return Path(p).as_posix()


def show(cmd: list[str], cwd: Path | None = None) -> str:
    s = " ".join(f'"{c}"' if (" " in c or not c) else c for c in map(str, cmd))
    return f"(cd {Path(cwd).as_posix()} && {s})" if cwd else s


def sh(cmd: list[str], cwd: Path | None = None, env: dict | None = None, check: bool = True, quiet: bool = False,
       timeout: float | None = None) -> subprocess.CompletedProcess:
    if not quiet:
        print("  $", show(cmd, cwd), flush=True)
    r = subprocess.run([str(c) for c in cmd], cwd=cwd, env=env, capture_output=True, text=True, encoding="utf-8", errors="replace",
                       timeout=timeout)
    if check and r.returncode != 0:
        raise SystemExit(f"명령 실패({r.returncode}): {show(cmd, cwd)}\n{r.stdout[-3000:]}\n{r.stderr[-3000:]}")
    return r


def git(*args: str, cwd: Path = SERVER_MAIN, check: bool = True, quiet: bool = True) -> str:
    return sh(["git", "-C", str(cwd), *args], check=check, quiet=quiet).stdout.strip()


class Stop(Exception):
    """단계가 끝까지 못 감(dry-run · 실패 · 기다림) — run 을 멈춘다."""


# ---------------------------------------------------------------- 상태 기계
class State:
    def __init__(self, run_id: str):
        if not RUN_ID_RE.match(run_id):
            raise SystemExit(f"run_id '{run_id}' — 소문자 · 숫자 · '-' 2~40자(캐글 커널 slug · git 브랜치에 그대로 씀)")
        self.run_id = run_id
        self.dir = RUNS / run_id
        self.path = self.dir / "state.json"
        if self.path.exists():
            self.d = json.loads(self.path.read_text(encoding="utf-8"))
        else:
            self.d = {"run_id": run_id, "created": now(), "target": "tile-obb", "config": {}, "steps": {}}

    def save(self) -> None:
        self.d["updated"] = now()
        write_json(self.path, self.d)

    def step(self, name: str) -> dict:
        return self.d["steps"].get(name) or {}

    def done(self, name: str) -> bool:
        return self.step(name).get("status") in ("done", "skipped")

    def set(self, name: str, status: str, _replace: bool = False, **data) -> dict:
        s = dict({} if _replace else self.step(name), **data, status=status, at=now())
        self.d["steps"][name] = s
        self.save()
        return s

    def cfg(self, key: str, value=None, default=None):
        """설정: 이번에 주면 state 에 저장, 안 주면 저장된 값(없으면 default)."""
        if value is not None:
            self.d["config"][key] = value
            self.save()
            return value
        return self.d["config"].get(key, default)

    def need(self, *names: str) -> None:
        for n in names:
            if not self.done(n):
                raise SystemExit(f"'{n}' 단계가 먼저 끝나야 함(지금 {self.step(n).get('status', '안 함')})")


# ---------------------------------------------------------------- 데이터셋 지문
def fingerprint_dataset(ds: Path) -> dict:
    """라벨 · 이미지 파일 목록 지문. labels_sha256 = sha256("이름 sha256\\n" 을 이름 순으로 이은 것), images_sha256 도 같은 꼴."""
    labels = sorted((ds / "labels").glob("*.txt"))
    images = sorted((ds / "images").glob("*.jpg"))
    if not labels or not images:
        raise SystemExit(f"데이터셋 비어 있음: {ds}")
    lab_lines, cls = [], {}
    n_boxes = empty = 0
    for p in labels:
        b = p.read_bytes()
        lab_lines.append(f"{p.name} {hashlib.sha256(b).hexdigest()}\n")
        rows = [ln.split() for ln in b.decode("utf-8").splitlines() if ln.strip()]
        empty += not rows
        for r in rows:
            cls[r[0]] = cls.get(r[0], 0) + 1
            n_boxes += 1
    img_lines = [f"{p.name} {sha256_file(p)}\n" for p in images]
    aug = {}
    for p in images:
        m = re.search(r"__(\w+)__(\w+)$", p.stem)
        k = m.group(2) if m else ("whole" if p.stem.endswith("__w") else "tile")
        aug[k] = aug.get(k, 0) + 1
    photos = sorted({p.stem.split("__")[0] for p in images})
    meta = ds / "dataset-metadata.json"
    return {
        "dir": rel(ds),
        "labels_sha256": hashlib.sha256("".join(lab_lines).encode()).hexdigest(),
        "images_sha256": hashlib.sha256("".join(img_lines).encode()).hexdigest(),
        "n_labels": len(labels), "n_images": len(images), "images_bytes": sum(p.stat().st_size for p in images),
        "n_photos": len(photos), "n_boxes": n_boxes, "boxes_by_class": dict(sorted(cls.items())), "n_classes": len(cls),
        "empty_label_files": empty, "images_by_kind": dict(sorted(aug.items())),
        "kaggle_metadata": json.loads(meta.read_text(encoding="utf-8")) if meta.exists() else None,
    }


def files_fingerprint(paths: list[Path]) -> dict:
    out = {}
    for p in paths:
        if p.is_dir():
            fs = sorted(x for x in p.rglob("*") if x.is_file())
            out[rel(p) + "/"] = {"n": len(fs), "sha256": hashlib.sha256("".join(f"{x.relative_to(p).as_posix()} {sha256_file(x)}\n" for x in fs).encode()).hexdigest()}
        elif p.exists():
            out[rel(p)] = sha256_file(p)
        else:
            out[rel(p)] = None
    return out


# ---------------------------------------------------------------- 대상 어댑터: 자리 검출기(YOLO26n-OBB, 캐글)
class DetObb:
    key = "tile-obb"
    family = "tile-obb"  # MLflow 등록 모델 이름(mlflow_backfill.FAMILY 와 같은 체계)
    experiment = "retrain-tile-det"
    env = "LOCAL_SEAT_MODEL"
    code_file = "app/local_read.py"
    code_re = re.compile(r'(SEAT_MODEL = Path\(os\.environ\.get\("LOCAL_SEAT_MODEL"\) or Path\(__file__\)\.parent / "assets" / ")([^"]+)(")')
    candidate = "out/final.onnx"
    final_fold = "final"
    # det_build.py 가 읽는 라벨 원본(바뀌면 지문이 바뀜) — det_build.py 본문에서 읽는 파일 그대로
    sources = [DET / "boxes_final.json", DET / "blank" / "cands.json", DET / "blank" / "review.json", DET / "backs" / "r2" / "boxes_r2fb.json",
               DET / "obb" / "rects.json", TC / "data" / "zone_points" / "labels.json", DET / "backs" / "masks",
               TC / "det_build.py", TC / "det_backs.py", TC / "det_rim_aug.py", TC / "det_build_fb.py"]

    def current(self, reg: dict) -> dict:
        act = [m for m in reg["models"] if (m.get("mlflow") or {}).get("model_name") == self.family and m["status"] == "active"]
        if len(act) != 1:
            raise SystemExit(f"등록부에 {self.family} active 가 {len(act)}개")
        return act[0]

    def build_flags(self, entry: dict) -> list[str]:
        m = re.search(r"det_build\.py((?:\s+--[\w-]+)+)", entry["provenance"].get("data") or "")
        if not m:
            raise SystemExit(f"{entry['name']} provenance data 에 det_build.py 옵션이 없음")
        return m.group(1).split()

    def template(self, entry: dict) -> tuple[Path, Path]:
        script = REPO / entry["provenance"]["train_script"]
        return script, script.parent / "kernel-metadata.json"

    def photos(self) -> list[Path]:
        rows = json.loads((DET / "boxes_final.json").read_text(encoding="utf-8"))
        return [Path(r["path"]) for r in rows.values()]

    def build(self, st: State, flags: list[str], out: Path) -> None:
        """det_build.py 를 그대로 부르되 출력 폴더(DS)만 out 으로, 확인 그림은 build_checks/ 로 돌린다(det_build.py 는 안 고침)."""
        src = st.dir / "server_src"
        if not (src / "app" / "seat.py").exists():  # is_blank 가 서버 app.seat 를 import — 남의 변경이 있는 체크아웃 대신 origin/master 의 깨끗한 사본
            data = subprocess.run(["git", "-C", str(SERVER_MAIN), "archive", "--format=tar", BASE_REF, "app"], capture_output=True, check=True).stdout
            src.mkdir(parents=True, exist_ok=True)
            with tarfile.open(fileobj=io.BytesIO(data)) as t:
                t.extractall(src, filter="data")
        wrapper = st.dir / "build_wrapper.py"
        write_text(wrapper, f'''# retrain.py prepare 가 만든 감싸기 — det_build.py 를 고치지 않고 출력 폴더만 바꿔 부른다
import sys
from pathlib import Path
sys.argv = ["det_build.py", *{flags!r}]
sys.path.insert(0, {str(TC)!r})
from PIL import Image
OUT = Path({str(DET)!r})
REDIRECT = {{(OUT / "blank" / "rim_check").resolve(): "rim_check", (OUT / "obb" / "recolor_check").resolve(): "recolor_check"}}
CHECKS = Path({str(st.dir / "build_checks")!r})
_save = Image.Image.save
def save(self, fp, *a, **k):  # det_build 의 확인 그림(data/det/blank/rim_check · obb/recolor_check)을 실행 폴더로
    if isinstance(fp, (str, Path)) and Path(fp).resolve().parent in REDIRECT:
        d = CHECKS / REDIRECT[Path(fp).resolve().parent]
        d.mkdir(parents=True, exist_ok=True)
        fp = d / Path(fp).name
    return _save(self, fp, *a, **k)
Image.Image.save = save
import det_build
det_build.DS = Path({str(out)!r})
det_build.main()
''')
        env = dict(os.environ, RECOGNIZER_REPO=str(src), PYTHONIOENCODING="utf-8")
        log = st.dir / "build.log"
        print(f"  det_build.py {' '.join(flags)} → {rel(out)} (로그 {rel(log)})", flush=True)
        t0 = time.time()
        with open(log, "w", encoding="utf-8") as f:
            r = subprocess.run([sys.executable, "-I", "-X", "utf8", str(wrapper)], env=env, stdout=f, stderr=subprocess.STDOUT)
        if r.returncode != 0:
            raise SystemExit(f"det_build 실패(종료 {r.returncode}) — {log} 끝:\n" + log.read_text(encoding="utf-8")[-2000:])
        print(f"  {time.time() - t0:.0f}초", flush=True)

    def make_kernel(self, template_text: str, tpl_rel: str, run_id: str, dataset_id: str, expect: tuple[int, int, str], hp: dict, pin: str) -> str:
        s = template_text.replace("\r\n", "\n")
        changed = [f"데이터셋 {dataset_id}", f"ultralytics 고정 {pin}", f"데이터셋 대조 {expect[0]}장 · {expect[1]} 바이트 · 라벨 지문 {expect[2][:12]}"]
        if hp:
            changed.append("덮어쓴 값 " + ", ".join(f"{k}={v}" for k, v in hp.items()))
        s = s.replace('"""', f'"""[retrain {run_id}] experiments/mlops/retrain.py 가 {tpl_rel} 를 틀로 만든 커널. 바꾼 것: {" · ".join(changed)}.\n', 1)
        s, n = re.subn(r'"ultralytics>=8\.4"', f'"{pin}"', s)
        if n != 1:
            raise SystemExit("틀에서 ultralytics 설치 줄을 못 찾음")
        s, n = re.subn(r'^(OUT\.mkdir\(parents=True, exist_ok=True\)\n)',
                       r'\1(OUT / "retrain.json").write_text(json.dumps(' + repr({"run_id": run_id, "dataset": dataset_id, "template": tpl_rel, "pin": pin, "overrides": hp})
                       + ', ensure_ascii=False))\n', s, count=1, flags=re.M)
        if n != 1:
            raise SystemExit("틀에서 OUT.mkdir 줄을 못 찾음")
        s, n = re.subn(r'^(print\("이미지", len\(images\).*\n)',
                       r'\1EXPECT = (' + f'{expect[0]}, {expect[1]}, "{expect[2]}"' + ')  # retrain.py prepare 가 잰 로컬 데이터셋(이미지 수, 총 바이트, labels_sha256) — 다르면 이전 데이터셋 버전으로 도는 것(표 1-54·1-64)\n'
                       r'import hashlib\n'
                       r'LABELS_SHA = hashlib.sha256("".join(f"{p.name} {hashlib.sha256(p.read_bytes()).hexdigest()}\\n" for p in sorted((WORK / "labels").glob("*.txt"))).encode()).hexdigest()\n'
                       r'print("라벨 지문", LABELS_SHA, flush=True)\n'
                       r'if (len(images), sum(p.stat().st_size for p in images), LABELS_SHA) != EXPECT:  # 라벨만 바뀐 새 버전도 잡는다\n'
                       r'    raise SystemExit(f"데이터셋이 로컬과 다름: {len(images)}장 · 라벨 {LABELS_SHA[:12]} — 기대 {EXPECT}. 데이터셋 새 버전 처리가 끝난 뒤 다시 올릴 것")' + "\n", s, count=1, flags=re.M)
        if n != 1:
            raise SystemExit("틀에서 이미지 대조 print 줄을 못 찾음")
        for k, v in hp.items():
            if k == "imgsz":
                s = re.sub(r"\bimgsz=\d+", f"imgsz={v}", s)
                continue
            s, n = re.subn(rf"(model\.train\([^\n]*?\b{k}=)[^,)\n]+", rf"\g<1>{v}", s)
            if n != 1:
                raise SystemExit(f"model.train 줄에서 {k}= 를 못 찾음")
        return s


TARGETS = {"tile-obb": DetObb()}


def target(st: State) -> DetObb:
    return TARGETS[st.d["target"]]


def base_registry() -> dict:
    return json.loads(git("show", f"{BASE_REF}:models/registry.json"))


# ---------------------------------------------------------------- 1 prepare
def step_prepare(st: State, a) -> None:
    t = target(st)
    reviewed = st.cfg("labels_reviewed", a.labels_reviewed)
    if not reviewed:
        raise SystemExit("--labels-reviewed \"<메모>\" 가 없음 — 학습 전에 새 세션에서 라벨 독립 검토를 받고 그 메모를 적을 것(메모리 규칙)")
    reg = base_registry()
    cur = t.current(reg)
    flags = t.build_flags(cur)
    tpl, _ = t.template(cur)
    print(f"[prepare] 운영 {cur['name']} 의 provenance → det_build.py {' '.join(flags)} · 커널 틀 {rel(tpl)}")
    missing = [str(p) for p in t.photos() if not p.exists()]
    if missing:
        raise SystemExit(f"원본 사진 없음 {len(missing)}장: {missing[:5]} …")
    src_fp = files_fingerprint(t.sources)
    if a.dataset:
        ds = Path(a.dataset).resolve()
        built = False
        print(f"  만들지 않음 — 있는 데이터셋 {rel(ds)} 의 지문만")
    else:
        ds = st.dir / "dataset"
        t.build(st, flags, ds)
        built = True
    fp = fingerprint_dataset(ds)
    print(f"  라벨 {fp['n_labels']} · 이미지 {fp['n_images']} ({fp['images_bytes']:,} 바이트) · 사진 {fp['n_photos']} · 상자 {fp['n_boxes']} "
          f"{fp['boxes_by_class']} · 클래스 {fp['n_classes']} · 종류 {fp['images_by_kind']}")
    print(f"  labels_sha256 {fp['labels_sha256']}\n  images_sha256 {fp['images_sha256']}")
    write_json(st.dir / "dataset_fingerprint.json", {"dataset": fp, "sources": src_fp})
    st.set("prepare", "done", dataset_dir=str(ds), built=built, det_build_flags=flags, template=rel(tpl), base_entry=cur["name"],
           labels_reviewed=reviewed, fingerprint=fp, sources_sha256=hashlib.sha256(json.dumps(src_fp, sort_keys=True).encode()).hexdigest())


# ---------------------------------------------------------------- 2 kaggle-push
def kaggle(*args: str) -> list[str]:
    return [sys.executable, "-m", "kaggle", *args]


def step_kaggle_push(st: State, a) -> None:
    st.need("prepare")
    t = target(st)
    prep = st.step("prepare")
    fp = prep["fingerprint"]
    reg = base_registry()
    cur = t.current(reg)
    tpl, tpl_meta = t.template(cur)
    tpl_md = json.loads(tpl_meta.read_text(encoding="utf-8"))
    dataset_id = st.cfg("dataset_id", a.dataset_id, default=tpl_md["dataset_sources"][0])
    new_dataset = st.cfg("new_dataset", True if a.new_dataset else None, default=False)
    pin = st.cfg("ultralytics", a.ultralytics, default="ultralytics==8.4.202")
    hp = {k: v for k, v in (("epochs", a.epochs), ("patience", a.patience), ("batch", a.batch), ("imgsz", a.imgsz)) if v is not None}
    hp = st.cfg("overrides", hp or None, default={})
    slug = f"{KAGGLE_USER}/mahjong-tile-det-{st.run_id}"
    kdir = st.dir / "kernel"
    code = t.make_kernel(tpl.read_text(encoding="utf-8"), rel(tpl), st.run_id, dataset_id, (fp["n_images"], fp["images_bytes"], fp["labels_sha256"]), hp, pin)
    meta = dict(tpl_md, id=slug, title=f"mahjong tile det {st.run_id}", code_file="train_det.py", dataset_sources=[dataset_id])
    write_text(kdir / "train_det.py", code)
    write_json(kdir / "kernel-metadata.json", meta)
    diff = "".join(difflib.unified_diff(tpl.read_text(encoding="utf-8").replace("\r\n", "\n").splitlines(True), code.splitlines(True),
                                        fromfile=rel(tpl), tofile=rel(kdir / "train_det.py")))
    write_text(st.dir / "kernel.diff", diff)
    ds = Path(prep["dataset_dir"])
    dmeta = json.loads((ds / "dataset-metadata.json").read_text(encoding="utf-8"))
    if dmeta.get("id") != dataset_id:
        if not prep.get("built"):
            raise SystemExit(f"데이터셋 폴더 메타 id {dmeta.get('id')} ≠ {dataset_id} — prepare 로 새로 만든 폴더만 id 를 바꿔 올린다")
        dmeta = {"title": dataset_id.split("/")[1].replace("-", " "), "id": dataset_id, "licenses": [{"name": "unknown"}]}
        write_json(ds / "dataset-metadata.json", dmeta)
    msg = f"retrain {st.run_id}: labels {fp['labels_sha256'][:12]} images {fp['n_images']}"
    up = kaggle("datasets", "create" if new_dataset else "version", "-p", str(ds), *([] if new_dataset else ["-m", msg]), "--dir-mode", "zip")
    wait = kaggle("datasets", "status", dataset_id)
    push = kaggle("kernels", "push", "-p", str(kdir))
    print(f"[kaggle-push] 커널 {slug} · 데이터셋 {dataset_id}({'새로 만듦' if new_dataset else '새 버전'}) · 업로드 {fp['images_bytes'] / 2**20:.0f} MB")
    print(f"  만든 파일: {rel(kdir / 'train_det.py')} · {rel(kdir / 'kernel-metadata.json')} · diff {rel(st.dir / 'kernel.diff')} ({diff.count(chr(10))}줄)")
    print("  부를 명령:\n   1. " + show(up) + "\n   2. " + show(wait) + "   ← 'ready' 가 될 때까지 30초마다(먼저 올리면 이전 버전으로 돈다, 표 1-54·1-64)\n   3. " + show(push))
    plan = dict(kernel_slug=slug, kernel_dir=str(kdir), dataset_id=dataset_id, new_dataset=new_dataset, pin=pin, overrides=hp,
                commands=[show(up), show(wait), show(push)], expect=[fp["n_images"], fp["images_bytes"]])
    if not a.execute:
        st.set("kaggle-push", "dry-run", **plan)
        raise Stop("kaggle-push: dry-run(--execute 없음) — 캐글에 아무것도 안 올림")
    sh(up)
    t0 = time.time()
    while True:
        out = sh(wait, check=False).stdout.strip().lower()
        print("   datasets status:", out)
        if "ready" in out:
            break
        if time.time() - t0 > 3600:
            st.set("kaggle-push", "failed", **plan, reason="데이터셋 처리 1시간 넘음")
            raise Stop("데이터셋 처리가 1시간 안에 안 끝남")
        time.sleep(30)
    r = sh(push)
    st.set("kaggle-push", "done", **plan, pushed_at=now(), push_output=r.stdout.strip()[-500:])


# ---------------------------------------------------------------- 3 kaggle-pull
def check_out_dir(d: Path) -> dict:
    logs = sorted(d.glob("*.log"))
    out = d / "out"
    need = [out / "summary.json", out / "final.onnx"]
    miss = [rel(p) for p in need if not p.exists()]
    if len(logs) != 1 or miss or not list(out.glob("*_results.csv")):
        raise SystemExit(f"출력 폴더가 모자람: 로그 {len(logs)}개, 없는 파일 {miss}")
    return {"log": str(logs[0]), "kernel_slug": f"{KAGGLE_USER}/{logs[0].stem}"}


def log_dataset_line(logp: Path) -> tuple[int, int] | None:
    for e in json.loads(logp.read_text(encoding="utf-8")):
        m = re.match(r"^이미지 (\d+) 총 바이트 (\d+)", e["data"].strip())
        if m:
            return int(m.group(1)), int(m.group(2))
    return None


def step_kaggle_pull(st: State, a) -> None:
    from_dir = st.cfg("from_dir", a.from_dir)
    if from_dir:
        d = Path(from_dir)
        d = d if d.is_absolute() else (REPO / d)
        info = check_out_dir(d.resolve())
        if not st.done("kaggle-push"):
            st.set("kaggle-push", "skipped", _replace=True, reason=f"--from-dir {rel(d)} — 이미 받은 출력 사용")
        print(f"[kaggle-pull] --from-dir {rel(d)} (커널 {info['kernel_slug']}) — 캐글 호출 없음")
        mode = "from-dir"
    else:
        st.need("kaggle-push")
        slug = st.step("kaggle-push")["kernel_slug"]
        d = st.dir / "kaggle_out"
        status = kaggle("kernels", "status", slug)
        output = kaggle("kernels", "output", slug, "-p", str(d))
        if not a.execute:
            print("[kaggle-pull] 부를 명령:\n   1. " + show(status) + "   ← 'complete' 일 때만\n   2. " + show(output))
            st.set("kaggle-pull", "dry-run", commands=[show(status), show(output)])
            raise Stop("kaggle-pull: dry-run")
        s = sh(status, check=False).stdout.strip()
        print("   ", s)
        if "complete" not in s.lower():
            st.set("kaggle-pull", "dry-run", last_status=s)
            raise Stop(f"커널이 아직 안 끝남: {s}")
        sh(output)
        info = check_out_dir(d)
        mode = "kaggle"
    exp = st.step("prepare").get("fingerprint")
    got = log_dataset_line(Path(info["log"]))
    match = None
    if exp and got:
        match = "yes" if (exp["n_images"], exp["images_bytes"]) == got else "no"
    print(f"  커널 로그의 데이터셋 {got} vs prepare {(exp['n_images'], exp['images_bytes']) if exp else '없음'} → 같음 {match}")
    onnx = Path(d) / target(st).candidate
    st.set("kaggle-pull", "done", out_dir=str(Path(d).resolve()), mode=mode, log=info["log"], kernel_slug=info["kernel_slug"],
           log_dataset=list(got) if got else None, data_match=match, candidate=str(onnx), candidate_sha256=sha256_file(onnx),
           candidate_bytes=onnx.stat().st_size)


# ---------------------------------------------------------------- 4 log (MLflow)
def mlflow_client():
    os.environ.setdefault("MLFLOW_DISABLE_AGENT_HINT", "1")
    import mlflow
    from mlflow.tracking import MlflowClient

    mlflow.set_tracking_uri(TRACKING)
    return MlflowClient()


def step_log(st: State, a) -> None:
    st.need("kaggle-pull")
    sys.path.insert(0, str(HERE))
    import mlflow_history as mh  # 캐글 로그 · results.csv 파싱 함수 재사용(그 파일은 고치지 않음)
    from mlflow.entities import Metric, Param

    t = target(st)
    pull, prep = st.step("kaggle-pull"), st.step("prepare")
    root = Path(pull["out_dir"])
    out = root / "out"
    logp = Path(pull["log"])
    log = mh.load_kaggle_log(logp)
    summary = json.loads((out / "summary.json").read_text(encoding="utf-8"))
    kend = mh.kaggle_end(out)
    kstart = kend - timedelta(seconds=log[-1]["time"])
    c = mlflow_client()
    e = c.get_experiment_by_name(t.experiment)
    eid = e.experiment_id if e else c.create_experiment(t.experiment, artifact_location=(ARTIFACTS / t.experiment).resolve().as_uri())
    c.set_experiment_tag(eid, "mlflow.note.content", "experiments/mlops/retrain.py 재학습 실행(자리 검출기). 부모 = 실행 하나, 자식 = fold_a·fold_b·final. "
                                                     "꼴은 history-tile-det 와 같음, tags run_id · data_fingerprint · kernel_slug · source_path")
    if a.redo:  # 다시 기록: 이 run_id 의 run 을 영구 삭제(이 실험 안에서만)
        old = c.search_runs([eid], filter_string=f"tags.run_id = '{st.run_id}'", max_results=500)
        for r in old:
            c.delete_run(r.info.run_id)
        if old:
            sh([sys.executable, "-m", "mlflow", "gc", "--backend-store-uri", TRACKING, "--run-ids", ",".join(r.info.run_id for r in old)], quiet=True)
            print(f"  --redo: 앞선 run {len(old)}개 영구 삭제")
    note = st.cfg("note", a.note, default="")
    fp = (prep or {}).get("fingerprint") or {}
    kpush = st.step("kaggle-push") if st.step("kaggle-push").get("status") == "done" else {}  # from-dir 면 이 실행이 만든 커널이 아님
    slug = pull["kernel_slug"]
    params = {"kernel_slug": slug, "kernel_log_last_time_s": round(log[-1]["time"], 1), "folds": ",".join(summary),
              "det_build_flags": " ".join(prep.get("det_build_flags", [])) if prep else None, "template": (prep or {}).get("template") if kpush else None,
              "ultralytics_pin": kpush.get("pin"), "overrides": json.dumps(kpush.get("overrides") or {}),
              "dataset_source": kpush.get("dataset_id")}
    kd = st.dir / "kernel"
    if not (kd / "kernel-metadata.json").exists() or json.loads((kd / "kernel-metadata.json").read_text(encoding="utf-8")).get("id") != slug:
        kd = mh.kernel_dir_for(logp.stem)  # from-dir: 그 출력을 만든 원래 커널 폴더(메타 id 가 slug 와 같을 때만 씀)
    meta = kd / "kernel-metadata.json"
    kernel_files, knote = [], "커널 폴더 없음"
    if meta.exists() and json.loads(meta.read_text(encoding="utf-8")).get("id") == slug:
        md = json.loads(meta.read_text(encoding="utf-8"))
        params["dataset_source"] = params["dataset_source"] or ",".join(md.get("dataset_sources", []))
        files = [meta] + [p for p in kd.glob("*.py")]
        if all(mh.mtime(p) <= kstart for p in files):  # mlflow_history 와 같은 규칙: 실행 시작 전 판일 때만 "실행 당시 커널" 로 넣음
            kernel_files, knote = files, f"{rel(kd)} — 파일 mtime ≤ 커널 시작 {mh.iso(kstart)}(실행 당시 판)"
        else:
            knote = f"{rel(kd)} 가 실행 시작 뒤에 고쳐져 넣지 않음"
    tags = {"run_id": st.run_id, "retrain": "true", "target": t.key, "kernel_slug": slug, "source_path": rel(root), "pulled": pull["mode"],
            "data_fingerprint": fp.get("labels_sha256", ""), "images_fingerprint": fp.get("images_sha256", ""),
            "dataset_dir": rel(Path(prep["dataset_dir"])) if prep else "", "labels_reviewed": (prep or {}).get("labels_reviewed", ""),
            "data_match": pull.get("data_match") or "unknown",
            "data_match_note": f"커널 로그 '이미지 N 총 바이트 B' {pull.get('log_dataset')} vs prepare 지문 ({fp.get('n_images')}, {fp.get('images_bytes')})",
            "time_source": "kaggle_log_offsets+out_mtime_as_utc", "retrain_state": rel(st.path), "note": note,
            "candidate_sha256": pull["candidate_sha256"], "kernel_script_note": knote}

    def find(key: str):
        r = c.search_runs([eid], filter_string=f"tags.retrain_key = '{key}'", max_results=1)
        return r[0].info.run_id if r else None

    def make(key: str, name: str, start, end, params: dict, metrics: dict, series: list, tags: dict, arts: list, parent: str | None = None) -> str:
        old = find(key)
        if old:
            print("  있음", key, old)
            return old
        tg = {**{k: str(v) for k, v in tags.items() if v not in (None, "")}, "retrain_key": key}
        if parent:
            tg["mlflow.parentRunId"] = parent
        rid = c.create_run(eid, start_time=mh.ms(start), tags=tg, run_name=name).info.run_id
        ps = [Param(k, str(v)[:6000]) for k, v in params.items() if v is not None]
        endms = mh.ms(end)
        mt = [Metric(mh.mname(k), float(v), endms, 0) for k, v in metrics.items() if mh.num(v)]
        mt += [Metric(mh.mname(k), float(v), int(ts), int(s)) for k, v, ts, s in series]
        for i in range(0, len(ps), 100):
            c.log_batch(rid, params=ps[i:i + 100])
        for i in range(0, len(mt), 1000):
            c.log_batch(rid, metrics=mt[i:i + 1000])
        for p, ap in arts:
            c.log_artifact(rid, str(p), ap)
        c.set_terminated(rid, "FINISHED", end_time=endms)
        print("  만듦", key, rid)
        return rid

    pm = {}
    for fold, s in summary.items():
        for k, v in s.items():
            if mh.num(v):
                pm[f"{fold}.{k}"] = v
            elif isinstance(v, list) and all(mh.num(x) for x in v):
                pm.update({f"{fold}.{k}.{i}": x for i, x in enumerate(v)})
    arts = [(out / "summary.json", "source"), (logp, "source"), (st.path, "retrain")] + [(p, "kernel") for p in kernel_files]
    if (st.dir / "dataset_fingerprint.json").exists():
        arts.append((st.dir / "dataset_fingerprint.json", "retrain"))
    if (st.dir / "kernel.diff").exists():
        arts.append((st.dir / "kernel.diff", "retrain"))
    print(f"[log] MLflow 실험 {t.experiment} — 커널 {slug}, 시각 {kstart:%m-%d %H:%M} ~ {kend:%H:%M}")
    pid = make(st.run_id, f"{st.run_id} ({root.name})", kstart, kend, params, pm, [], tags, arts)
    kids = {}
    order = []
    for p in out.glob("*_results.csv"):
        stem = p.name[:-len("_results.csv")]
        fold = stem[4:] if stem.startswith("pre_") else stem
        pat = re.compile(rf"^== {re.escape(fold)} 사전학습" if stem.startswith("pre_") else rf"^== {re.escape(fold)} train")
        idx = next((i for i, x in enumerate(log) if pat.match(x["data"])), None)
        if idx is None:
            print("  로그에 시작 줄 없음 — 건너뜀", p.name)
            continue
        order.append((log[idx]["time"], idx, stem, fold, p))
    for t0, idx, stem, fold, p in sorted(order):
        rows = mh.read_csv(p)
        cs = kstart + timedelta(seconds=t0)
        ce = cs + timedelta(seconds=rows[-1]["time"]) if rows and "time" in rows[-1] else cs
        series = [(k, v, mh.ms(cs + timedelta(seconds=r.get("time", 0.0))), int(r["epoch"])) for r in rows for k, v in r.items() if k != "epoch"]
        cp = {"fold": fold, "stage": "pretrain" if stem.startswith("pre_") else "train"}
        marker = log[idx]["data"].strip()
        m = re.match(r"^== \S+ train (\d+) val (\d+)", marker)
        if m:
            cp["log_n_train"], cp["log_n_val"] = m.group(1), m.group(2)
        ta = next((x for x in log[idx:] if "engine/trainer:" in x["data"]), None)
        if ta is not None:
            cp.update({f"ultralytics.{k}": v for k, v in mh.parse_trainer_args(ta["data"]).items()})
        ct = {"run_id": st.run_id, "retrain": "true", "log_marker": marker, "epochs_in_csv": len(rows), "source_path": rel(p),
              "data_fingerprint": tags["data_fingerprint"]}
        envl = next((x["data"].strip() for x in log[idx:] if x["data"].startswith("Ultralytics ") and "Python-" in x["data"]), None)
        if envl:
            ct["env"] = re.sub(r"[^\x20-\x7e]", "", envl).strip()
        cm = {}
        s = summary.get(fold, {})
        if not stem.startswith("pre_"):
            for k, v in s.items():
                if k.startswith("pre_"):
                    continue
                if k in ("train", "val", "test"):
                    cp[f"summary_n_{k}"] = v
                elif mh.num(v):
                    cm[f"summary.{k}"] = v
                elif isinstance(v, list) and all(mh.num(x) for x in v):
                    cm.update({f"summary.{k}.{i}": x for i, x in enumerate(v)})
        carts = [(p, "source")]
        if stem == t.final_fold:
            carts.append((out / Path(t.candidate).name, "model"))  # 6단계 등록 버전의 source = runs:/<이 run>/model
            ct["candidate_sha256"] = pull["candidate_sha256"]
        kids[stem] = make(f"{st.run_id}/{stem}", stem, cs, ce, cp, cm, series, ct, carts, parent=pid)
    if t.final_fold not in kids:
        raise SystemExit("final 자식 run 이 없음")
    st.set("log", "done", experiment=t.experiment, experiment_id=eid, parent_run_id=pid, child_run_ids=kids, final_run_id=kids[t.final_fold],
           model_artifact=f"runs:/{kids[t.final_fold]}/model")


# ---------------------------------------------------------------- 5 gate (서버 시험 worktree)
def ensure_worktree(st: State) -> str:
    branch = f"retrain/{st.run_id}"
    sh(["git", "-C", str(SERVER_MAIN), "fetch", "-q", "origin"])
    if not (SERVER_WT / ".git").exists():
        exists = git("rev-parse", "--verify", "--quiet", f"refs/heads/{branch}", check=False)
        sh(["git", "-C", str(SERVER_MAIN), "worktree", "add", str(SERVER_WT), *([branch] if exists else ["-b", branch, BASE_REF])])
    cur = git("rev-parse", "--abbrev-ref", "HEAD", cwd=SERVER_WT)
    if cur != branch:
        dirty = git("status", "--porcelain", "--untracked-files=no", cwd=SERVER_WT)
        if dirty:
            raise SystemExit(f"시험 worktree 가 다른 브랜치({cur})에서 고친 채로 있음 — 정리한 뒤 다시:\n{dirty}")
        exists = git("rev-parse", "--verify", "--quiet", f"refs/heads/{branch}", check=False, cwd=SERVER_WT)
        sh(["git", "-C", str(SERVER_WT), "switch", *([branch] if exists else ["-c", branch, BASE_REF])])
    return branch


def asset_sources() -> list[Path]:
    dirs = [SERVER_MAIN / "app" / "assets"]
    dirs += sorted(p.parent for p in (ARTIFACTS / "tile-models").glob("*/artifacts/model/*.onnx"))
    return dirs


def sync_assets(reg: dict, entries: list[dict], skip: set[str] = frozenset()) -> list[str]:
    """등록부 항목 파일을 시험 worktree app/assets 에 둔다 — 로컬 사본(원래 체크아웃 · MLflow 산출물)에서 sha256 이 같은 것만 복사. 못 찾은 이름 목록."""
    missing = []
    srcs = asset_sources()
    for m in entries:
        if m["name"] in skip:
            continue
        dst = SERVER_WT / m["file"]
        if dst.exists() and dst.stat().st_size == m["bytes"] and sha256_file(dst) == m["sha256"]:
            continue
        name = Path(m["file"]).name
        hit = next((d / name for d in srcs if (d / name).exists() and (d / name).stat().st_size == m["bytes"] and sha256_file(d / name) == m["sha256"]), None)
        if hit is None:
            missing.append(m["name"])
            continue
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(hit, dst)
        print(f"  자산 {name} ← {hit.parent}")
    return missing


def source_kernel(st: State) -> tuple[str | None, str | None]:
    """(train_script, 캐글 데이터셋들) — 이 실행이 올린 커널이면 틀 경로(바꾼 것은 실행 폴더 kernel.diff), from-dir 면 그 출력을 만든 원래 커널 폴더."""
    kp, pull = st.step("kaggle-push"), st.step("kaggle-pull")
    if kp.get("status") == "done":
        return st.step("prepare").get("template"), kp.get("dataset_id")
    sys.path.insert(0, str(HERE))
    import mlflow_history as mh

    kd = mh.kernel_dir_for(Path(pull["log"]).stem)
    meta = kd / "kernel-metadata.json"
    if meta.exists():
        md = json.loads(meta.read_text(encoding="utf-8"))
        if md.get("id") == pull["kernel_slug"]:
            return rel(kd / md["code_file"]), ",".join(md.get("dataset_sources", []))
    return None, None


def edit_registry(st: State, t: DetObb, reg: dict, cand_sha: str, cand_bytes: int, model_name: str) -> tuple[dict, dict]:
    """(새 등록부, 바뀐 것 요약). 후보 sha256 이 이미 있으면 새 항목을 만들지 않는다."""
    cur = t.current(reg)
    same = next((m for m in reg["models"] if m["sha256"] == cand_sha), None)
    if same is not None and same["name"] == cur["name"]:
        return reg, {"kind": "same-as-active", "entry": cur["name"], "note": "후보 = 지금 운영 파일(sha256 같음) — 등록부 · 코드 · S3 바꿀 것 없음"}
    if same is not None:
        if (same.get("mlflow") or {}).get("model_name") != t.family:
            raise SystemExit(f"후보 sha256 이 다른 계열 항목 {same['name']} 과 같음")
        same["status"], cur["status"] = "active", "rollback"
        return reg, {"kind": "activate-existing", "entry": same["name"], "file": same["file"], "previous": cur["name"],
                     "note": f"후보 = 옛 판 {same['name']}(sha256 같음) — 새 항목 없이 상태만 바꿈"}
    if any(m["name"] == model_name for m in reg["models"]):
        raise SystemExit(f"등록부에 이름 {model_name} 이 이미 있음(sha256 다름) — --model-name 으로 다른 이름")
    prep, pull = st.step("prepare"), st.step("kaggle-pull")
    fp = (prep or {}).get("fingerprint") or {}
    flags = " ".join((prep or {}).get("det_build_flags", []))
    script, dsrc = source_kernel(st)
    role = re.sub(r"\(YOLO26n-OBB[^)]*\)", f"(YOLO26n-OBB 재학습 {st.run_id}, 회전 상자 앞면·뒷면)", cur["role"])
    entry = {
        "name": model_name, "file": f"app/assets/{model_name}.onnx", "sha256": cand_sha, "bytes": cand_bytes, "status": "active",
        "env": cur["env"], "role": role, "s3_key": f"models/{model_name}/{cand_sha[:12]}.onnx",
        "provenance": {
            "introduced_commit": None, "last_commit": None,
            "train_script": script, "export_script": None,
            "data": (f"det_build.py {flags} 데이터셋(라벨 지문 {fp.get('labels_sha256', '?')[:12]} · 이미지 {fp.get('n_images', '?')}장), "
                     f"캐글 커널 {pull['kernel_slug']}(데이터셋 {dsrc}), final = 전부로 학습 — experiments/mlops/retrain.py run {st.run_id}"),
            "run_id": st.run_id, "retrain_script": "experiments/mlops/retrain.py", "kaggle_kernel": pull["kernel_slug"],
            "dataset_fingerprint": fp.get("labels_sha256"), "labels_reviewed": (prep or {}).get("labels_reviewed"), "metrics_tables": None,
        },
        "mlflow": {"model_name": t.family, "version": None},
    }
    i = reg["models"].index(cur)
    cur["status"] = "rollback"
    reg["models"].insert(i, entry)
    return reg, {"kind": "new-entry", "entry": model_name, "file": entry["file"], "previous": cur["name"], "s3_key": entry["s3_key"]}


def set_code_default(t: DetObb, filename: str) -> bool:
    p = SERVER_WT / t.code_file
    s = p.read_bytes().decode("utf-8")  # 줄 끝을 그대로(바이트로 읽고 씀)
    m = t.code_re.search(s)
    if not m:
        raise SystemExit(f"{t.code_file} 에서 기본 경로 줄을 못 찾음")
    if m.group(2) == filename:
        return False
    p.write_bytes((s[:m.start(2)] + filename + s[m.end(2):]).encode("utf-8"))
    return True


def step_gate(st: State, a) -> None:
    st.need("kaggle-pull")
    t = target(st)
    pull = st.step("kaggle-pull")
    evalset = Path(st.cfg("evalset", a.evalset, default=str(EVALSET)))
    if not (evalset / "manifest.json").exists():
        raise SystemExit(f"평가 세트 없음: {evalset}")
    model_name = st.cfg("model_name", a.model_name, default=f"tile-obb-{st.run_id}")
    if st.done("pr") and st.step("pr").get("commit"):
        raise SystemExit("pr 단계가 이미 커밋함 — 게이트를 다시 돌리려면 --redo 와 함께 브랜치를 정리할 것")
    print(f"[gate] 서버 시험 worktree {SERVER_WT}")
    branch = ensure_worktree(st)
    git("checkout", "--", "models/registry.json", t.code_file, cwd=SERVER_WT)  # 다시 돌릴 때 앞선 편집을 지우고 처음부터
    reg_path = SERVER_WT / "models" / "registry.json"
    reg = json.loads(reg_path.read_text(encoding="utf-8"))
    reg, change = edit_registry(st, t, reg, pull["candidate_sha256"], pull["candidate_bytes"], model_name)
    print(f"  등록부: {change['kind']} — {change.get('note') or change}")
    if change["kind"] == "new-entry":
        dst = SERVER_WT / change["file"]
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(pull["candidate"], dst)
        print(f"  후보 {Path(pull['candidate']).name} → {change['file']}")
    if change["kind"] != "same-as-active":
        write_json(reg_path, reg)
        if set_code_default(t, Path(change["file"]).name):
            print(f"  {t.code_file} 기본 경로 → {Path(change['file']).name}")
    gate_entries = [m for m in reg["models"] if m["status"] == "active" and m.get("env") in MODEL_ENVS]
    miss = sync_assets(reg, gate_entries, skip={change["entry"]} if change["kind"] == "new-entry" else set())
    if miss:
        raise SystemExit(f"게이트에 필요한 모델 파일을 로컬에서 못 찾음: {miss} — 시험 worktree 에서 python scripts/models.py fetch (S3 읽기)")
    out, md, glog = st.dir / "gate.json", st.dir / "gate.md", st.dir / "gate.log"
    md.unlink(missing_ok=True)
    env = {k: v for k, v in os.environ.items() if k not in MODEL_ENVS and k != "MLFLOW_TRACKING_URI"}
    env["PYTHONIOENCODING"] = "utf-8"
    cmd = [sys.executable, "-X", "utf8", "-m", "eval.gate", "--evalset", str(evalset), "--baseline", "eval/baseline.json", "--out", str(out), "--md", str(md)]
    print("  $", show(cmd, SERVER_WT), flush=True)
    t0 = time.time()
    with open(glog, "w", encoding="utf-8") as f:
        r = subprocess.run(cmd, cwd=SERVER_WT, env=env, stdout=f, stderr=subprocess.STDOUT)
    rep = json.loads(out.read_text(encoding="utf-8")) if out.exists() else None
    if rep is None:
        st.set("gate", "failed", reason=f"게이트 보고서 없음(종료 {r.returncode}) — {glog}", branch=branch, change=change)
        raise Stop(f"게이트가 보고서를 못 냄 — {glog}")
    v = rep["verdict"]
    seat = rep["models"].get("seat") or {}
    print(f"  {time.time() - t0:.0f}초 · 판정 {'통과' if v['pass'] else '실패'} · 자리 검출기 {seat.get('file')} {str(seat.get('sha256'))[:12]} ({seat.get('registry')})")
    if seat.get("sha256") != pull["candidate_sha256"]:
        st.set("gate", "failed", reason=f"게이트가 후보가 아닌 파일로 읽음: {seat}", branch=branch, change=change)
        raise Stop("게이트가 후보 파일을 안 씀")
    base = (v.get("baseline") or {}).get("summary") or {}
    keys = ["n", "ok", "hit", "want", "hit_rate", "unsafe", "bad_auto", "unsafe_app", "bad_auto_app", "err", "time_median_s", "time_p90_s", "time_max_s"]
    for k in keys:
        print(f"   {k:14s} 후보 {rep['summary'].get(k)!s:>8} · 기준 {base.get(k)!s:>8}")
    for why in v["reasons"]:
        print("   실패 이유:", why)
    if st.done("log"):  # 기록 단계의 부모 run 에 게이트 결과를 덧붙임
        c = mlflow_client()
        pid = st.step("log")["parent_run_id"]
        c.set_tag(pid, "gate_verdict", "pass" if v["pass"] else "fail")
        c.set_tag(pid, "gate_reasons", " | ".join(v["reasons"])[:5000] or "-")
        c.set_tag(pid, "gate_evalset_sha256", rep["evalset"]["set_sha256"])
        c.set_tag(pid, "gate_server_sha", rep["git_sha"])
        from mlflow.entities import Metric

        ts = int(time.time() * 1000)
        c.log_batch(pid, metrics=[Metric(f"gate.{k}", float(x), ts, 0) for k, x in rep["summary"].items() if isinstance(x, (int, float))])
        c.log_artifact(pid, str(out), "gate")
    res = dict(branch=branch, worktree=str(SERVER_WT), change=change, model_name=model_name, evalset=str(evalset), report=str(out),
               summary=rep["summary"], baseline=base, reasons=v["reasons"], server_sha=rep["git_sha"], models={k: (x or {}).get("file") for k, x in rep["models"].items()})
    if not v["pass"]:
        st.set("gate", "failed", **res)
        raise Stop("게이트 실패 — 등록 · PR 안 함")
    st.set("gate", "done", **res)


# ---------------------------------------------------------------- 6 register
def step_register(st: State, a) -> None:
    st.need("log", "gate")
    t = target(st)
    gate, pull, lg = st.step("gate"), st.step("kaggle-pull"), st.step("log")
    change = gate["change"]
    c = mlflow_client()
    sha = pull["candidate_sha256"]
    from mlflow.exceptions import MlflowException

    try:
        c.get_registered_model(t.family)
    except MlflowException:
        c.create_registered_model(t.family, description=f"mahjong-recognizer {t.family} (models/registry.json)")
    ver = next((v for v in c.search_model_versions(f"name = '{t.family}'") if v.tags.get("sha256") == sha), None)
    if ver is not None:
        print(f"[register] MLflow {t.family} 에 같은 sha256 버전 v{ver.version} 이 있음 — 새로 안 만듦")
        made = False
    else:
        prep = st.step("prepare") or {}
        ver = c.create_model_version(
            t.family, source=lg["model_artifact"], run_id=lg["final_run_id"],
            tags={"sha256": sha, "file": change.get("file", ""), "status": "candidate", "run_id": st.run_id, "retrain": "true", "gate": "pass",
                  "data_fingerprint": (prep.get("fingerprint") or {}).get("labels_sha256", ""), "kernel_slug": pull["kernel_slug"],
                  "registry_name": change["entry"]},
            description=f"retrain.py {st.run_id} — 게이트 통과 후보(alias 없음: production 은 배포 확인 뒤)")
        print(f"[register] MLflow {t.family} v{ver.version} 만듦 (source {lg['model_artifact']}) — alias 안 건드림")
        made = True
    aliases = dict(c.get_registered_model(t.family).aliases)
    reg_path = SERVER_WT / "models" / "registry.json"
    if change["kind"] == "new-entry":
        reg = json.loads(reg_path.read_text(encoding="utf-8"))
        e = next(m for m in reg["models"] if m["name"] == change["entry"])
        if (e.get("mlflow") or {}).get("version") != int(ver.version):
            e["mlflow"] = {"model_name": t.family, "version": int(ver.version)}
            write_json(reg_path, reg)
            print(f"  registry.json {change['entry']} mlflow 칸 → v{ver.version}")
    push = [sys.executable, "scripts/models.py", "push"]
    res = dict(model_name=t.family, version=int(ver.version), created=made, aliases=aliases, push_command=show(push, SERVER_WT))
    if change["kind"] != "new-entry":
        print(f"  S3: 올릴 새 파일 없음({change['kind']})")
        st.set("register", "done", **res, push="불필요")
        return
    print(f"  S3: python scripts/models.py push 가 올릴 새 키 s3://{json.loads(reg_path.read_text(encoding='utf-8'))['bucket']}/{change['s3_key']} "
          f"(나머지는 이미 있음 — push 는 있는 키를 건너뜀)")
    if not a.execute:
        print("  부를 명령:", show(push, SERVER_WT), " ← --execute 때만(S3 쓰기 자격 증명)")
        st.set("register", "dry-run", **res, push="dry-run")
        raise Stop("register: S3 push 는 dry-run")
    reg = json.loads(reg_path.read_text(encoding="utf-8"))
    miss = sync_assets(reg, reg["models"], skip={change["entry"]})  # push 는 등록부 전부를 확인한다
    if miss:
        raise SystemExit(f"push 전에 모든 등록부 파일이 있어야 함 — 못 찾음 {miss}(python scripts/models.py fetch --all)")
    sh([sys.executable, "scripts/models.py", "verify", "--all"], cwd=SERVER_WT)
    r = sh(push, cwd=SERVER_WT)
    print(r.stdout)
    st.set("register", "done", **res, push="executed", push_output=r.stdout[-2000:])


# ---------------------------------------------------------------- 7 pr
def pr_body(st: State) -> str:
    gate, pull, lg, reg = st.step("gate"), st.step("kaggle-pull"), st.step("log"), st.step("register")
    prep = st.step("prepare") or {}
    fp = prep.get("fingerprint") or {}
    ch = gate["change"]
    md = (st.dir / "gate.md").read_text(encoding="utf-8") if (st.dir / "gate.md").exists() else ""
    lines = [
        f"자리 검출기(tile-obb) 재학습 `{st.run_id}` — `experiments/mlops/retrain.py` 가 만든 PR.", "",
        "## 바뀐 것",
        f"- `models/registry.json`: `{ch['entry']}` 추가(active), `{ch.get('previous')}` → rollback" if ch["kind"] == "new-entry" else
        f"- `models/registry.json`: `{ch['entry']}` active, `{ch.get('previous')}` → rollback(상태만)",
        f"- `app/local_read.py`: 자리 검출기 기본 경로 → `{Path(ch['file']).name}`", "",
        "## 출처",
        f"- 데이터셋: det_build.py {' '.join(prep.get('det_build_flags', []))} — 라벨 지문 `{fp.get('labels_sha256', '?')[:16]}` · 이미지 {fp.get('n_images')}장 · 상자 {fp.get('n_boxes')}",
        f"- 라벨 독립 검토: {prep.get('labels_reviewed', '-')}",
        f"- 캐글 커널: `{pull['kernel_slug']}` (커널 로그의 데이터셋 대조: {pull.get('data_match')})",
        f"- 후보 sha256 `{pull['candidate_sha256']}` · {pull['candidate_bytes']:,} 바이트 · S3 `{ch.get('s3_key', '-')}`",
        f"- MLflow(비공개 실험 저장소 로컬): 실험 `retrain-tile-det` 부모 run `{lg.get('parent_run_id')}` · final run `{lg.get('final_run_id')}` · "
        f"등록 모델 `{reg.get('model_name')}` v{reg.get('version')}(alias 없음)", "",
        "## 로컬 게이트", md.strip(), "",
        "## 병합 전 · 뒤",
        f"- [{'x' if reg.get('push') == 'executed' else ' '}] `python scripts/models.py push`(S3 에 새 ONNX — 없으면 CI test/eval 의 fetch 가 실패)",
        "- [ ] CI test + eval 통과",
        "- [ ] 병합 → 배포 → 운영 git_sha 확인",
        f"- [ ] 배포 확인 뒤 MLflow alias production → v{reg.get('version')} (또는 `mlflow_backfill.py --registry <병합된 registry.json>`)",
        "- 게이트는 나빠짐을 막는 장치이지 일반화 평가가 아니다(평가 세트 사진을 학습에 씀 — docs/mlops.md).", "",
        PR_FOOTER,
    ]
    return "\n".join(lines) + "\n"


def step_pr(st: State, a) -> None:
    st.need("gate")
    if not st.step("register").get("version"):
        raise SystemExit("register 단계가 먼저(MLflow 버전이 있어야 함)")
    t = target(st)
    gate = st.step("gate")
    ch = gate["change"]
    branch = gate["branch"]
    if ch["kind"] == "same-as-active":
        print(f"[pr] 바뀐 것 없음({ch['note']}) — 커밋 · PR 안 만듦")
        st.set("pr", "skipped", reason=ch["note"])
        return
    prs = st.step("pr")
    commit = prs.get("commit")
    if not commit:
        if git("rev-parse", "--abbrev-ref", "HEAD", cwd=SERVER_WT) != branch:
            raise SystemExit(f"시험 worktree 가 {branch} 이 아님 — gate 를 다시")
        files = ["models/registry.json", t.code_file]
        sh(["git", "-C", str(SERVER_WT), "add", *files])
        staged = git("diff", "--cached", "--name-only", cwd=SERVER_WT).split()
        if sorted(staged) != sorted(files):
            raise SystemExit(f"올린 파일이 예상과 다름: {staged}")
        s = gate["summary"]
        msg = (f"자리 검출기 교체: {ch['entry']} (재학습 {st.run_id})\n\n"
               f"experiments/mlops/retrain.py run {st.run_id}: 캐글 {st.step('kaggle-pull')['kernel_slug']} 의 final.onnx\n"
               f"(sha256 {st.step('kaggle-pull')['candidate_sha256'][:12]}) 를 등록부에 active 로, {ch.get('previous')} 는 rollback.\n"
               f"app/local_read.py 자리 검출기 기본 경로를 새 파일로(docs/mlops.md 모델 바꾸기 2단계).\n"
               f"로컬 게이트(evalset v1) 통과: 맞음 {s['ok']}/{s['n']} · 패 {s['hit']}/{s['want']} · unsafe {s['unsafe']} · 틀린 자동 {s['bad_auto']}.\n\n"
               f"{CO_AUTHOR}\n")
        write_text(st.dir / "commit_msg.txt", msg)
        sh(["git", "-C", str(SERVER_WT), "commit", "-q", "-F", str(st.dir / "commit_msg.txt")])
        commit = git("rev-parse", "HEAD", cwd=SERVER_WT)
        print(f"[pr] 커밋 {commit[:12]} on {branch} ({SERVER_WT})")
    body = pr_body(st)
    write_text(st.dir / "pr_body.md", body)
    title = f"자리 검출기 교체: {ch['entry']} (재학습 {st.run_id})"
    push = ["git", "-C", str(SERVER_WT), "push", "-u", "origin", branch]
    create = ["gh", "pr", "create", "--repo", GH_REPO, "--base", "master", "--head", branch, "--title", title, "--body-file", str(st.dir / "pr_body.md")]
    res = dict(commit=commit, branch=branch, title=title, body=str(st.dir / "pr_body.md"), commands=[show(push), show(create)])
    print(f"  PR 본문 {rel(st.dir / 'pr_body.md')}\n  부를 명령:\n   1. {show(push)}\n   2. {show(create)}")
    if not a.execute:
        st.set("pr", "dry-run", **res)
        raise Stop("pr: push · PR 은 dry-run")
    if st.step("register").get("push") != "executed" and not a.force:
        raise SystemExit("register 의 S3 push 가 아직 — 먼저 register --execute(아니면 CI 가 새 모델을 못 받음). 그래도 하려면 --force")
    sh(push)
    r = sh(create)
    st.set("pr", "done", **res, url=r.stdout.strip())
    print("  PR", r.stdout.strip())


# ---------------------------------------------------------------- 진입점
FUNCS = {"prepare": step_prepare, "kaggle-push": step_kaggle_push, "kaggle-pull": step_kaggle_pull, "log": step_log,
         "gate": step_gate, "register": step_register, "pr": step_pr}
CONTINUE_ON_DRY = {"register"}  # register 가 S3 push 만 dry-run 이면 pr(로컬 커밋 · 명령 보이기)까지는 간다


def do_step(st: State, name: str, a) -> None:
    if st.done(name) and not a.redo:
        print(f"[{name}] 이미 {st.step(name)['status']}({st.step(name).get('at')}) — 건너뜀(--redo 로 다시)")
        return
    FUNCS[name](st, a)


def status(st: State) -> None:
    print(f"run {st.run_id} · 대상 {st.d['target']} · 폴더 {rel(st.dir)}")
    for n in STEPS:
        s = st.step(n)
        extra = {k: s[k] for k in ("reason", "change", "version", "commit", "final_run_id", "data_match", "candidate_sha256") if k in s}
        print(f"  {n:12s} {s.get('status', '-'):8s} {s.get('at', '')} {json.dumps(extra, ensure_ascii=False)[:300] if extra else ''}")


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cmd", choices=STEPS + ["run", "status"])
    ap.add_argument("--run-id", required=True)
    ap.add_argument("--execute", action="store_true", help="바깥 효과(캐글 · S3 · git push · PR)를 실제로")
    ap.add_argument("--redo", action="store_true", help="done 인 단계도 다시")
    ap.add_argument("--force", action="store_true", help="pr --execute 를 S3 push 전에도")
    ap.add_argument("--labels-reviewed", help="prepare: 라벨 독립 검토 메모(없으면 멈춤)")
    ap.add_argument("--dataset", help="prepare: 만들지 않고 있는 데이터셋 폴더의 지문만")
    ap.add_argument("--dataset-id", help="kaggle-push: 캐글 데이터셋 id(기본 = 틀 커널의 dataset_sources[0])")
    ap.add_argument("--new-dataset", action="store_true", help="kaggle-push: 새 버전 대신 새 데이터셋(datasets create)")
    ap.add_argument("--ultralytics", help="kaggle-push: pip 설치 줄(기본 ultralytics==8.4.202 = r8 로그의 판)")
    ap.add_argument("--epochs", type=int)
    ap.add_argument("--patience", type=int)
    ap.add_argument("--batch", type=int)
    ap.add_argument("--imgsz", type=int)
    ap.add_argument("--from-dir", help="kaggle-pull: 이미 받은 캐글 출력 폴더(로그 + out/)")
    ap.add_argument("--note", help="log: MLflow 부모 run tag note")
    ap.add_argument("--evalset", help=f"gate: 평가 세트 폴더(기본 {rel(EVALSET)})")
    ap.add_argument("--model-name", help="gate: 등록부 새 이름(기본 tile-obb-<run_id>)")
    a = ap.parse_args()
    st = State(a.run_id)
    if a.cmd == "status":
        status(st)
        return
    st.save()
    try:
        if a.cmd == "run":
            if a.from_dir or st.cfg("from_dir"):
                st.cfg("from_dir", a.from_dir)
            for n in STEPS:
                if n == "kaggle-push" and st.cfg("from_dir") and not st.done(n):
                    st.set(n, "skipped", _replace=True, reason="--from-dir — 이미 받은 출력 사용")
                try:
                    do_step(st, n, a)
                except Stop as e:
                    if n in CONTINUE_ON_DRY and st.step(n).get("status") == "dry-run":
                        print(f"  ({e} — 다음 단계로)")
                        continue
                    raise
        else:
            do_step(st, a.cmd, a)
    except Stop as e:
        print(f"멈춤: {e}")
        status(st)
        raise SystemExit(0 if "dry-run" in str(e) else 2)
    status(st)


if __name__ == "__main__":
    main()
