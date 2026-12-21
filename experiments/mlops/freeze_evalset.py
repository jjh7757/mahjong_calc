"""고정 평가 세트 얼리기(MLOps 1단계, 2026-12-21).

`experiments/speed/seat_grow.eval_scenes()`(테스트 세트 = 원본 B·C·D + 10-31 + 11-07, EXCLUDED 제외 — 2026-11-10 사용자 지침)를
`experiments/mlops/evalset_v1/` 에 얼린다.
  images/<name>.jpg  원본 파일을 바이트 그대로 복사(다시 저장하지 않음)
  manifest.json      장면별 정답·격자·자리·무게 + 사진 sha256, 세트 전체 지문 set_sha256

사진은 커밋하지 않는다(.gitignore 의 /experiments/**/*.jpg). manifest.json 은 정답이 들어 있으므로 비공개 저장소(mahjong_calc)에만 둔다 —
공개 서버 저장소(mahjong-recognizer)에는 넣지 않는다. 서버의 평가 게이트(eval/gate.py)는 이 폴더를 --evalset 으로 받아 읽는다.

  python -X utf8 experiments/mlops/freeze_evalset.py [--out experiments/mlops/evalset_v1] [--check]

--check: 다시 복사하지 않고 지금 폴더의 사진 sha256 이 manifest 와 같은지만 본다.
세트를 바꿀 때는 이 폴더를 고치지 말고 새 버전(evalset_v2)으로 얼린 뒤 서버 eval/baseline.json 을 다시 만든다(docs/mlops.md).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "experiments" / "speed"))
import seat_grow as sg  # noqa: E402

VERSION = "v1"
RULE = "원본 B·C·D + 10-31 + 11-07, EXCLUDED 제외 — 2026-11-10 사용자 지침"
SOURCE = ("experiments/speed/seat_grow.py eval_scenes() — B·C·D: experiments/field_20261024/kakao_photos/k*.jpg(격자·정답 seat_grow.BCD), "
          "10-31: experiments/visit_20261031/captures/<name>/original.jpg(정답 truth.json 또는 label.json), "
          "11-07: experiments/visit_20261107/captures/<name>/original.jpg(정답 label.json + LABEL_FIX_1107, 격자 grids.json). "
          "무게 w = 이름이 2026 으로 시작하면 1, 아니면(B·C·D) 2 — robust_suite.scenes 와 같음")


def sha256_file(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def set_sha256(scenes: list[dict]) -> str:
    """장면 sha256 들을 이름 순으로 이은 것(구분자 없음, 16진 소문자)의 sha256."""
    return hashlib.sha256("".join(s["sha256"] for s in sorted(scenes, key=lambda s: s["name"])).encode("ascii")).hexdigest()


def write_json(p: Path, obj) -> None:
    # Windows 에서도 LF 로(newline="\n")
    with open(p, "w", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps(obj, ensure_ascii=False, indent=1) + "\n")


def freeze(out: Path) -> dict:
    img_dir = out / "images"
    img_dir.mkdir(parents=True, exist_ok=True)
    rows = []
    for s in sg.eval_scenes():
        src = Path(s["path"])
        dst = img_dir / f"{s['name']}.jpg"
        shutil.copyfile(src, dst)  # 바이트 그대로
        digest = sha256_file(dst)
        if digest != sha256_file(src):
            raise SystemExit(f"복사본이 원본과 다름: {s['name']}")
        rows.append({
            "name": s["name"], "set": s["set"], "w": 1 if s["name"].startswith("2026") else 2,
            "side": s["side"], "grid": s["grid"], "hand": list(s["hand"]), "melds": list(s["melds"]),
            "file": f"images/{s['name']}.jpg", "sha256": digest, "bytes": dst.stat().st_size,
            "source": src.relative_to(ROOT).as_posix(),
        })
    rows.sort(key=lambda r: r["name"])
    names = {r["name"] for r in rows}
    stale = [p for p in img_dir.glob("*.jpg") if p.stem not in names]
    for p in stale:  # 예전 얼림에 있던 사진(세트가 바뀐 경우) — 지우지 않고 알림만
        print("manifest 에 없는 사진(그대로 둠):", p.name)
    digest = set_sha256(rows)
    mp = out / "manifest.json"
    created = time.strftime("%Y-%m-%dT%H:%M:%S%z")
    if mp.exists():
        old = json.loads(mp.read_text(encoding="utf-8"))
        if old.get("set_sha256") == digest:
            created = old.get("created", created)  # 같은 세트면 얼린 시각을 바꾸지 않는다
    manifest = {"version": VERSION, "created": created, "source": SOURCE, "rule": RULE,
                "excluded": sorted(sg.EXCLUDED), "n_scenes": len(rows), "set_sha256": digest, "scenes": rows}
    write_json(mp, manifest)
    return manifest


def check(out: Path) -> bool:
    m = json.loads((out / "manifest.json").read_text(encoding="utf-8"))
    bad = [s["name"] for s in m["scenes"] if not (out / s["file"]).exists() or sha256_file(out / s["file"]) != s["sha256"]]
    ok = not bad and set_sha256(m["scenes"]) == m["set_sha256"]
    print("확인", "통과" if ok else f"실패 {bad}", m["set_sha256"])
    return ok


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(HERE / f"evalset_{VERSION}"))
    ap.add_argument("--check", action="store_true")
    a = ap.parse_args()
    out = Path(a.out)
    if a.check:
        raise SystemExit(0 if check(out) else 1)
    m = freeze(out)
    by_set: dict[str, int] = {}
    for s in m["scenes"]:
        by_set[s["set"]] = by_set.get(s["set"], 0) + 1
    print(f"장면 {m['n_scenes']} {by_set} · 무게 합 {sum(s['w'] for s in m['scenes'])} · "
          f"바이트 {sum(s['bytes'] for s in m['scenes']):,} · set_sha256 {m['set_sha256']}")
    print("→", out / "manifest.json")


if __name__ == "__main__":
    main()
