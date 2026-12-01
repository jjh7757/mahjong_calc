"""Gemini 도구 에이전트로 1국 촬영자 뽑기 · 버림 읽기(2026-11-24) — Opus 하위 에이전트와 같은 '행동'(모음판 → 원본 → 잘라 키우기)을 함수로.

동영상 통째(gemvid.py)는 프레임이 작게 줄어 0 ~ 2/8 이었다(metrics 표 12-119). 같은 재료(frames/r_0_156 의 1080p 프레임 · index 모음판)를 도구로 준다.
도구: sheet(i) · view(frames ≤ 4) · zoom(frame, x0, y0, x1, y1) · strip(start, end, step, x0, y0, x1, y1) · answer(answer_json)
  python -X utf8 gemagent.py run --tag gaf1 [--model gemini-3.8-flash] [--max-steps 80] [--think high] [--hint]
--hint 면 모델 손패 줄 글(work/det/r_0_156_hand.txt)을 첫 메시지에 붙임(Opus C 와 같은 조건).
결과 work/r1_<tag>/answer.json(score.py) + work/gem/<tag>.json(도구 기록 · 사용량 · 달러).
"""
from __future__ import annotations

import argparse
import io
import json
import time
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

import gemvid as gv

HERE = Path(__file__).resolve().parent
FR = HERE / "frames" / "r_0_156"
ROWS = [l.split("\t") for l in (FR / "frames.txt").read_text(encoding="utf-8").splitlines() if l]
SHEETS = sorted((FR / "index").glob("idx_*.jpg"))
MAX_VIEW = 4

SYS = gv.PROMPT.replace("유튜브 마작 영상의 한 국(0초 ~ 152초)을 동영상으로 준다.", "유튜브 마작 영상의 한 국(0초 ~ 156초)을 프레임으로 읽는다.") + f"""

## 재료와 도구
- 프레임 {len(ROWS)}장(번호 0 ~ {len(ROWS) - 1}, 초당 5장 — 프레임 k = k × 0.2초, 1920×1080).
- `sheet(i)`: 1초에 1장씩 축소한 모음판 i(0 ~ {len(SHEETS) - 1}, 한 장에 24칸, 각 칸에 `#프레임 초`). 어디서 무슨 일이 있었는지 찾는 데 쓴다.
- `view(frames)`: 원본 프레임 최대 {MAX_VIEW}장.
- `zoom(frame, x0, y0, x1, y1)`: 원본 프레임 일부를 잘라 키운다(좌표는 1920×1080 기준). 패 무늬는 잘라 키워야 잘 보인다.
- `strip(start, end, step, x0, y0, x1, y1)`: 같은 영역을 start ~ end 프레임에서 step 간격으로 잘라 시간순으로 쌓아 본다(최대 16칸).
- 다 읽었으면 `answer(answer_json)` 에 위 답 JSON 을 문자열로 넣는다(부르면 끝). "times" 대신 "frames" 로 프레임 번호를 적어도 된다.
"""


def jpg(im: Image.Image, q=88) -> bytes:
    b = io.BytesIO()
    im.convert("RGB").save(b, "JPEG", quality=q)
    return b.getvalue()


def frame(k: int) -> Image.Image:
    k = max(0, min(int(k), len(ROWS) - 1))
    return Image.open(FR / ROWS[k][2])


def crop(k, x0, y0, x1, y1):
    im = frame(k)
    x0, x1 = sorted([max(0, int(x0)), min(im.width, int(x1))])
    y0, y1 = sorted([max(0, int(y0)), min(im.height, int(y1))])
    return im.crop((x0, y0, max(x1, x0 + 8), max(y1, y0 + 8)))


def strip(a):
    s, e, st = int(a["start"]), int(a["end"]), max(1, int(a.get("step") or 1))
    ks = list(range(s, e + 1, st))[:16]
    cs = [crop(k, a["x0"], a["y0"], a["x1"], a["y1"]) for k in ks]
    w = max(c.width for c in cs)
    sc = min(2.0, 1400 / max(1, w))
    cs = [c.resize((int(c.width * sc), int(c.height * sc))) for c in cs]
    H = sum(c.height + 4 for c in cs)
    out = Image.new("RGB", (max(c.width for c in cs), H), (0, 0, 0))
    f = ImageFont.truetype("arial.ttf", 22)
    y = 0
    for k, c in zip(ks, cs):
        out.paste(c, (0, y))
        ImageDraw.Draw(out).text((4, y + 2), f"#{k}", fill=(255, 0, 0), font=f)
        y += c.height + 4
    return [(f"strip {ks[0]}~{ks[-1]} step {st}", jpg(out))]


def decls(types):
    S, T = types.Schema, types.Type
    I = S(type=T.INTEGER)
    return [types.Tool(function_declarations=[
        types.FunctionDeclaration(name="sheet", description="1초 간격 축소 모음판 한 장", parameters=S(type=T.OBJECT, properties={"i": I}, required=["i"])),
        types.FunctionDeclaration(name="view", description="원본 프레임 여러 장(최대 4)", parameters=S(type=T.OBJECT, properties={"frames": S(type=T.ARRAY, items=I)}, required=["frames"])),
        types.FunctionDeclaration(name="zoom", description="원본 프레임 일부를 잘라 키움", parameters=S(type=T.OBJECT, properties={"frame": I, "x0": I, "y0": I, "x1": I, "y1": I}, required=["frame", "x0", "y0", "x1", "y1"])),
        types.FunctionDeclaration(name="strip", description="같은 영역을 여러 프레임에서 잘라 시간순으로 쌓음(최대 16칸)",
                                  parameters=S(type=T.OBJECT, properties={"start": I, "end": I, "step": I, "x0": I, "y0": I, "x1": I, "y1": I}, required=["start", "end", "step", "x0", "y0", "x1", "y1"])),
        types.FunctionDeclaration(name="answer", description="답 JSON 문자열을 낸다(부르면 끝)", parameters=S(type=T.OBJECT, properties={"answer_json": S(type=T.STRING)}, required=["answer_json"])),
    ])]


def run(a):
    from google.genai import types
    c = gv.client()
    kw = {"thinking_config": types.ThinkingConfig(thinking_level=a.think)} if a.think else {}
    cfg = types.GenerateContentConfig(system_instruction=SYS, tools=decls(types), media_resolution="MEDIA_RESOLUTION_HIGH", **kw)
    last = types.GenerateContentConfig(system_instruction=SYS, tools=decls(types), media_resolution="MEDIA_RESOLUTION_HIGH", **kw,
                                       tool_config=types.ToolConfig(function_calling_config=types.FunctionCallingConfig(mode="ANY", allowed_function_names=["answer"])))
    first = "프레임 목록은 0 ~ 780(초당 5장). 모음판부터 보며 읽어라."
    if a.hint:
        first += ("\n\n## 모델 판독 글(우리 패 검출기 + 분류기)\n프레임마다 읽은 화면 아래쪽 큰 패 줄(= 촬영자 손패 줄), 왼쪽부터. 줄이 바뀐 프레임만. "
                  "꼴 `#프레임 초 [잡은 장수 확신 높은 장수] 패 …`, `?` = 확신 0.8 미만. 약점: 손이 가린 패 · 화면 밖 오른쪽 끝 · 손에 든 패는 빠지고, 6p/7p · 발을 헷갈림. 강(버린 패)은 없음.\n"
                  + (HERE / "work" / "det" / "r_0_156_hand.txt").read_text(encoding="utf-8"))
    contents = [types.Content(role="user", parts=[types.Part(text=first)])]
    log, usage, ans, usd, nud = [], {"in": 0, "cached": 0, "out": 0, "think": 0, "calls": 0, "max_prompt": 0, "images": 0}, None, 0.0, 0
    p_lo, p_hi = gv.PRICE[a.model]
    t0 = time.perf_counter()
    for step in range(a.max_steps):
        final = step == a.max_steps - 1
        if final:
            contents.append(types.Content(role="user", parts=[types.Part(text="볼 수 있는 단계를 다 썼다. 지금까지 본 것으로 answer 를 불러라.")]))
        for attempt in range(4):
            try:
                r = c.models.generate_content(model=a.model, contents=contents, config=last if final else cfg)
                break
            except Exception as e:  # noqa: BLE001
                err = f"{type(e).__name__}: {e}"[:300]
                time.sleep(10 * (attempt + 1))
        else:
            log.append({"step": step, "error": err})
            break
        um = r.usage_metadata
        pin, cin = um.prompt_token_count or 0, getattr(um, "cached_content_token_count", 0) or 0
        out, th = um.candidates_token_count or 0, getattr(um, "thoughts_token_count", 0) or 0
        usage["in"] += pin; usage["cached"] += cin; usage["out"] += out; usage["think"] += th; usage["calls"] += 1
        usage["max_prompt"] = max(usage["max_prompt"], pin)
        pi, po = p_hi if pin > 200_000 else p_lo
        usd += ((pin - cin) * pi + cin * pi / 4 + (out + th) * po) * 1e-6
        if not r.candidates or not r.candidates[0].content:
            log.append({"step": step, "empty": True})
            nud += 1
            if nud > 3:
                break
            continue
        cand = r.candidates[0].content
        contents.append(cand)
        fcs = [p.function_call for p in (cand.parts or []) if p.function_call]
        if not fcs:
            nud += 1
            log.append({"step": step, "text": (r.text or "")[:300]})
            if nud > 3:
                break
            contents.append(types.Content(role="user", parts=[types.Part(text="도구로 더 보거나, 다 봤으면 answer 를 불러라.")]))
            continue
        resp = []
        for fc in fcs:
            args = dict(fc.args or {})
            log.append({"step": step, "tool": fc.name, "args": {k: v for k, v in args.items() if k != "answer_json"}})
            if fc.name == "answer":
                ans = args.get("answer_json")
                resp.append(types.Part(function_response=types.FunctionResponse(name="answer", id=fc.id, response={"result": "받음"})))
                continue
            try:
                if fc.name == "sheet":
                    p = SHEETS[max(0, min(int(args["i"]), len(SHEETS) - 1))]
                    imgs = [(p.name, p.read_bytes())]
                elif fc.name == "view":
                    imgs = [(f"프레임 {int(k)} {ROWS[max(0, min(int(k), len(ROWS) - 1))][1]}초", jpg(frame(k))) for k in (args.get("frames") or [])[:MAX_VIEW]]
                elif fc.name == "zoom":
                    cr = crop(args["frame"], args["x0"], args["y0"], args["x1"], args["y1"])
                    sc = min(3.0, 1600 / max(1, cr.width))
                    cr = cr.resize((int(cr.width * sc), int(cr.height * sc)), Image.LANCZOS)
                    imgs = [(f"프레임 {int(args['frame'])} 확대", jpg(cr))]
                elif fc.name == "strip":
                    imgs = strip(args)
                else:
                    raise ValueError(f"모르는 도구 {fc.name}")
            except Exception as e:  # noqa: BLE001
                resp.append(types.Part(function_response=types.FunctionResponse(name=fc.name, id=fc.id, response={"error": str(e)[:200]})))
                continue
            usage["images"] += len(imgs)
            parts = []
            for _, b in imgs:
                fp = types.FunctionResponsePart(inline_data=types.FunctionResponseBlob(mime_type="image/jpeg", data=b))
                parts.append(fp)
            resp.append(types.Part(function_response=types.FunctionResponse(name=fc.name, id=fc.id, response={"result": " | ".join(t for t, _ in imgs)}, parts=parts)))
        contents.append(types.Content(role="user", parts=resp))
        if ans is not None:
            break
    rec = {"tag": a.tag, "model": a.model, "think": a.think, "hint": a.hint, "sec": round(time.perf_counter() - t0, 1), "usage": usage, "usd": round(usd, 3), "log": log, "answer_text": ans}
    (gv.GW / f"{a.tag}.json").write_text(json.dumps(rec, ensure_ascii=False, indent=1), encoding="utf-8")
    ok = "답 없음"
    if ans:
        try:
            d = json.loads(ans)
            w = HERE / "work" / f"r1_{a.tag}"
            w.mkdir(parents=True, exist_ok=True)
            (w / "answer.json").write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
            ok = "답 저장"
        except Exception as e:  # noqa: BLE001
            ok = f"JSON 아님 {e}"
    print(f"{a.tag}: {a.model} hint {a.hint} · 단계 {usage['calls']} · 그림 {usage['images']} · {rec['sec']:.0f}초 · 입력 {usage['in']:,}(캐시 {usage['cached']:,}) 출력 {usage['out']:,} 생각 {usage['think']:,} · ${usd:.2f} · {ok}", flush=True)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    sp = p.add_subparsers(dest="cmd", required=True)
    q = sp.add_parser("run")
    q.add_argument("--tag", required=True)
    q.add_argument("--model", default="gemini-3.8-flash", choices=sorted(gv.PRICE))
    q.add_argument("--max-steps", type=int, default=80)
    q.add_argument("--think", default="high")
    q.add_argument("--hint", action="store_true")
    a = p.parse_args()
    run(a)
