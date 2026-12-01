"""지시문 a8 대 a8c(문장마다 근거) 같은 시각 번갈아 비교 — 설계서 docs/review_agent_cite_design_1124.md 5절.
agent_questions_1123_a8.json 의 a8H 38개(표 15-13 의 H, 사실표는 질문의 facts 칸 = results/agent_1123a7/facts/ — a8 측정 때와
같음)를 서버 둘에 질문마다 1회씩 번갈아 부른다. 짝수 번째(a8H 목록 안 0부터 센 자리) 질문은 a8 → a8c, 홀수 번째는 a8c → a8.
질문마다 agent_run_1122_app.py 를 --questions agent_questions_1123_a8.json --only <id> --server <판 폴더> --out <판 폴더> 로
부른다(agent_run_1123_tone.py 와 같은 방식 — 이어 묻기 history 는 그 드라이버가 판마다의 결과 폴더에서 앞 질문 응답으로 만든다).

  python -X utf8 experiments/paifu_review/agent_run_1124_cite.py [--fake | --dry-run] [--only id,…]
                                                                [--qfile 질문 파일] [--set 묶음] [--tag 결과 폴더 앞부분]

--qfile(기본 agent_questions_1123_a8.json) · --set(기본 a8H) · --tag(기본 agent_1124cite): 새 묶음을 돌릴 때. 결과 폴더는
<tag>_a8{_fake} · <tag>_a8c{_fake}, 돈 순서는 <tag>{_fake}_runs.jsonl. 예(a8c2, 설계서 8절): --qfile agent_questions_1124_c2.json
--set c2 --tag agent_1124c2 → results/agent_1124c2_a8 · agent_1124c2_a8c. 판 이름 칸은 서버 폴더 그대로 "a8c"(지시문 판은
응답의 prompt_version 에 남는다).

서버: a8 = mahjong-recognizer-a8(9fe2d5e 그대로), a8c = mahjong-recognizer-cite(feat/review-cite).
결과: results/agent_1124cite_a8{_fake}/ · results/agent_1124cite_a8c{_fake}/ 에 <id>.json(응답 — a8c 는 sentences · cite 칸
포함) · .log · .history.json, 돌린 순서 · 시각 · rc 는 results/agent_1124cite{_fake}_runs.jsonl.
--fake: 두 서버의 review_ask.py --fake(대본 가짜 LLM, 키 없이 · 돈 0). --dry-run: 아무것도 부르지 않는다(자식도 --dry-run) —
질문마다 순서 · 사실표 유무를 찍고, 사실표가 없거나 서버 한도(200KB)를 넘으면 종료 코드 1.
모델 · 생각 수준은 서버 review_ask.py 의 기본값(이 드라이버는 정하지 않음 — 설계서 5절은 gemini-3.8-flash · 서버 기본).
실제 Gemini 호출은 사용자 허락 뒤에만(--fake · --dry-run 없이 돌리면 돈이 든다).
"""
import argparse
import json
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
QFILE = "agent_questions_1123_a8.json"
SET = "a8H"
SERVERS = {
    "a8": r"C:\Users\jjh7757\dev\mahjong-recognizer-a8",
    "a8c": r"C:\Users\jjh7757\dev\mahjong-recognizer-cite",
}
LIMIT = 200 * 1024  # 서버 사실표 한도(압축 JSON bytes)


def out_dir(tag: str, ver: str, fake: bool) -> str:
    return f"{tag}_{ver}" + ("_fake" if fake else "")


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("--fake", action="store_true")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--only", default="")
    ap.add_argument("--qfile", default=QFILE, help="질문 파일(이 폴더 기준 상대 경로 또는 절대 경로)")
    ap.add_argument("--set", default=SET, help="질문의 set 칸이 이 값인 것만")
    ap.add_argument("--tag", default="agent_1124cite", help="결과 폴더 이름 앞부분")
    args = ap.parse_args()
    qpath = HERE / args.qfile
    if not qpath.exists():
        print(f"질문 파일 없음: {qpath}", file=sys.stderr)
        return 1
    qs = [q for q in json.loads(qpath.read_text(encoding="utf-8"))["questions"] if q.get("set") == args.set]
    if not qs:
        print(f"묶음 {args.set} 질문이 없음: {qpath}", file=sys.stderr)
        return 1
    only = {s for s in args.only.split(",") if s}
    log = HERE / "results" / (f"{args.tag}{'_fake' if args.fake else ''}_runs.jsonl")
    if not args.dry_run:
        log.parent.mkdir(parents=True, exist_ok=True)
    for ver, path in SERVERS.items():
        if not (Path(path) / "scripts" / "review_ask.py").exists():
            print(f"서버 폴더에 scripts/review_ask.py 가 없음: {ver} {path}", file=sys.stderr)
            return 1
    bad = 0
    n = 0
    for i, q in enumerate(qs):  # i: 묶음 목록 안 자리(--only 로 걸러도 순서가 바뀌지 않게)
        if only and q["id"] not in only:
            continue
        n += 1
        order = ["a8", "a8c"] if i % 2 == 0 else ["a8c", "a8"]
        for ver in order:
            cmd = [sys.executable, "-X", "utf8", str(HERE / "agent_run_1122_app.py"), "--questions", args.qfile,
                   "--only", q["id"], "--server", SERVERS[ver], "--out", out_dir(args.tag, ver, args.fake)]
            if args.fake:
                cmd.append("--fake")
            if args.dry_run:
                cmd.append("--dry-run")
            t0 = time.time()
            p = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8")
            row = {"i": i, "id": q["id"], "ver": ver, "rc": p.returncode,
                   "start": time.strftime("%H:%M:%S", time.localtime(t0)), "wall_s": round(time.time() - t0, 2)}
            if args.dry_run:
                try:
                    child = json.loads(p.stdout.strip().splitlines()[-1])
                except (ValueError, IndexError):
                    child = {}
                ok = bool(child.get("facts_exists")) and p.returncode == 0
                bad += 0 if ok else 1
                print(json.dumps(dict(row, facts=q["facts"], facts_exists=child.get("facts_exists"),
                                      history=child.get("history"), after=q.get("after") or None, q=q["q"]),
                                 ensure_ascii=False), flush=True)
                if p.returncode != 0:
                    print("  자식 stderr:", p.stderr.strip()[-400:])
                continue
            # 자식 summary 의 행(prompt_version · outcome · retries …)을 같이 남긴다.
            try:
                child = json.loads(p.stdout.strip().splitlines()[-1])
                row.update({k: child.get(k) for k in ("prompt_version", "outcome", "retries", "tools", "elapsed")})
            except (ValueError, IndexError):
                pass
            print(json.dumps(row, ensure_ascii=False), flush=True)
            if p.returncode != 0:
                row["stderr"] = p.stderr[-800:]
            with log.open("a", encoding="utf-8", newline="\n") as f:
                f.write(json.dumps(row, ensure_ascii=False) + "\n")
    if args.dry_run:
        files = sorted({q["facts"] for q in qs if not only or q["id"] in only})
        print(f"\n질문 {n}개 × 서버 2 = {2 * n}회. 사실표 {len(files)}개(파일 bytes · 압축 JSON bytes · 한도 {LIMIT} 안):")
        for rel in files:
            fp = ROOT / rel
            if not fp.exists():
                print(f"  {rel}: 없음")
                bad += 1
                continue
            d = json.loads(fp.read_text(encoding="utf-8"))
            comp = len(json.dumps(d, ensure_ascii=False, separators=(",", ":")).encode("utf-8"))
            ok = comp <= LIMIT and fp.stat().st_size <= LIMIT
            bad += 0 if ok else 1
            print(f"  {rel}: {fp.stat().st_size} · {comp} · version {d.get('version')} · {'안' if ok else '넘음'}")
        print("확인:", "통과" if bad == 0 else f"문제 {bad}")
        return 0 if bad == 0 else 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
