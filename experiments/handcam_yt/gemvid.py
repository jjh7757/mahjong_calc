"""Gemini 에 1국 동영상을 그대로 넣고 촬영자의 뽑기 · 버림을 한 번에 받기(2026-11-24, 사용자 "제미나이 api로 가능한지 재봐").

지시 내용 · 답 꼴은 Opus 하위 에이전트 TASK(task_r1.md)와 같게 — 도구 · 그림 고르기만 없음(동영상 한 덩어리).
  python -X utf8 gemvid.py count --model M --fps F [--res high|medium|low]
  python -X utf8 gemvid.py run   --model M --fps F --tag TAG [--res high] [--think high]
결과 work/r1_<TAG>/answer.json(score.py 로 채점) + work/gem/<TAG>.json(사용량 · 달러 · 원문). 정답은 안 넣음.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
CLIP = HERE / "video" / "r1_0_152.mp4"
GW = HERE / "work" / "gem"
GW.mkdir(parents=True, exist_ok=True)
# 100만 토큰당 달러 (입력, 출력·생각) — 프롬프트 20만 이하 / 초과. paifu_frames/handtrack/geminiagent.py 의 PRICE 그대로(11-19 확인값)
PRICE = {"gemini-3.8-flash": ((0.75, 3.75), (0.75, 3.75)),
         "gemini-3.1-pro-preview": ((2.0, 12.0), (4.0, 18.0))}

PROMPT = """# 손패 카메라 영상 — 촬영자가 뽑은 패 · 버린 패 읽기 (1국)

유튜브 마작 영상의 한 국(0초 ~ 152초)을 동영상으로 준다. 카메라는 한 사람(= **촬영자**, 화면 아래쪽에 손패를 세워 둔 사람) 뒤쪽 위에 있어 그 사람의 세운 손패 앞면이 보인다. 다른 세 사람 손패는 안 보인다.
**알아낼 것은 촬영자가 차례마다 무슨 패를 뽑았고(쯔모) 무슨 패를 버렸는가 뿐이다.** 다른 사람의 버림 · 점수는 필요 없다.

- 0초 무렵은 패를 가져오는 중이다. 150초 무렵 국이 끝나고 탁자가 정리된다.
- 카메라가 몸에 달려 있어 각도가 바뀌고, 손패 끝이 화면 밖으로 나가거나 손이 가리기도 한다. 가려진 순간은 앞뒤로 메운다.
- 패 이름: 만수 1m ~ 9m, 통수 1p ~ 9p, 삭수 1s ~ 9s, 자패 동 남 서 북 백 발 중 → `E S W N P F C` (예 `5p`, `C`). 적5 가 보이면 `0m/0p/0s`.
- 손패 장수는 버린 뒤 늘 13장(울기 한 번마다 손패에서 3장이 빠져 옆으로 드러남). 차례마다 "뽑기 전 손패 + 뽑은 패 − 버린 패 = 다음 손패" 를 맞춰 본다. 같은 패는 다 합쳐 4장을 넘을 수 없다.
- 뽑은 패는 패산에서 가져와 손패 끝(보통 오른쪽)에 두거나 바로 버린다(쯔모기리). 버린 패는 촬영자 앞 강(손패 너머 탁자 위)에 앞면으로 놓인다 — 강 줄로 버림 순서를 맞춰 보면 좋다.
- 울기(퐁 · 치 · 깡) · 리치 · 화료 · 유국이 있으면 적는다. 울어서 가져온 패는 `draw` 대신 `call` 로 적는다.

## 답 — JSON 하나만
{"start_hand": ["13장, 왼쪽부터 보이는 순서대로"], "start_time": 시작 손패를 확인한 초,
 "turns": [{"n": 1, "draw": "뽑은 패 또는 null(울기 차례)", "call": null 또는 {"type": "pon/chi/kan", "tile": "가져온 패", "meld": ["드러낸 패"]},
            "discard": "버린 패", "tsumogiri": true/false, "riichi": false, "times": [뽑기 초, 버리기 초], "unsure": false, "note": "근거 한 줄"}],
 "end": {"how": "화료/유국/남이 화료 등", "who": "촬영자/다른 사람/모름", "time": 초, "final_hand": ["끝 손패"]},
 "unsure_notes": "확신 없는 곳 정리"}
"""


def client():
    from dotenv import load_dotenv
    from google import genai
    load_dotenv("C:/Users/jjh7757/Downloads/부트캠프/.env")
    return genai.Client(api_key=os.environ["GEMINI_API_KEY"])


def upload(c):
    """올린 파일 이름을 기억해 다시 씀(48시간 보관). 없거나 만료면 새로 올림."""
    rec = GW / "upload.json"
    if rec.exists():
        d = json.loads(rec.read_text(encoding="utf-8"))
        try:
            f = c.files.get(name=d["name"])
            if f.state.name == "ACTIVE":
                return f
        except Exception:  # noqa: BLE001
            pass
    f = c.files.upload(file=str(CLIP), config={"mime_type": "video/mp4"})
    while f.state.name == "PROCESSING":
        time.sleep(5)
        f = c.files.get(name=f.name)
    if f.state.name != "ACTIVE":
        raise SystemExit(f"업로드 실패: {f.state}")
    rec.write_text(json.dumps({"name": f.name, "uri": f.uri}), encoding="utf-8")
    return f


def parts(types, f, fps):
    v = types.Part(file_data=types.FileData(file_uri=f.uri, mime_type="video/mp4"),
                   video_metadata=types.VideoMetadata(fps=fps))
    return [types.Content(role="user", parts=[v, types.Part(text=PROMPT)])]


RES = {"high": "MEDIA_RESOLUTION_HIGH", "medium": "MEDIA_RESOLUTION_MEDIUM", "low": "MEDIA_RESOLUTION_LOW"}


def cfg(types, a):
    kw = {"thinking_config": types.ThinkingConfig(thinking_level=a.think)} if a.think else {}
    return types.GenerateContentConfig(media_resolution=RES[a.res], response_mime_type="application/json", **kw)


def cmd_count(a):
    from google.genai import types
    c = client()
    f = upload(c)
    r = c.models.count_tokens(model=a.model, contents=parts(types, f, a.fps))
    print(a.model, a.fps, a.res, r.total_tokens)


def cmd_run(a):
    from google.genai import types
    c = client()
    f = upload(c)
    t0 = time.perf_counter()
    err = None
    for attempt in range(3):
        try:
            r = c.models.generate_content(model=a.model, contents=parts(types, f, a.fps), config=cfg(types, a))
            break
        except Exception as e:  # noqa: BLE001
            err = f"{type(e).__name__}: {e}"[:400]
            time.sleep(10 * (attempt + 1))
    else:
        raise SystemExit(err)
    dt = time.perf_counter() - t0
    um = r.usage_metadata
    pin, out, think = um.prompt_token_count or 0, um.candidates_token_count or 0, getattr(um, "thoughts_token_count", 0) or 0
    pi, po = PRICE[a.model][1] if pin > 200_000 else PRICE[a.model][0]
    usd = (pin * pi + (out + think) * po) * 1e-6
    txt = r.text or ""
    rec = {"tag": a.tag, "model": a.model, "fps": a.fps, "res": a.res, "think": a.think, "sec": round(dt, 1),
           "usage": {"in": pin, "out": out, "think": think}, "usd": round(usd, 4), "text": txt}
    (GW / f"{a.tag}.json").write_text(json.dumps(rec, ensure_ascii=False, indent=1), encoding="utf-8")
    try:
        ans = json.loads(txt)
        if isinstance(ans, list):
            ans = ans[0]
        w = HERE / "work" / f"r1_{a.tag}"
        w.mkdir(parents=True, exist_ok=True)
        (w / "answer.json").write_text(json.dumps(ans, ensure_ascii=False, indent=1), encoding="utf-8")
        ok = "답 저장"
    except Exception as e:  # noqa: BLE001
        ok = f"JSON 아님: {e}"
    print(f"{a.tag}: {a.model} fps {a.fps} {a.res} think {a.think} · {dt:.0f}초 · 입력 {pin:,} 출력 {out:,} 생각 {think:,} · ${usd:.3f} · {ok}")


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    sp = p.add_subparsers(dest="cmd", required=True)
    for name in ("count", "run"):
        q = sp.add_parser(name)
        q.add_argument("--model", default="gemini-3.8-flash", choices=sorted(PRICE))
        q.add_argument("--fps", type=float, default=2)
        q.add_argument("--res", default="high", choices=sorted(RES))
        q.add_argument("--think", default="high")
        if name == "run":
            q.add_argument("--tag", required=True)
    a = p.parse_args()
    {"count": cmd_count, "run": cmd_run}[a.cmd](a)
