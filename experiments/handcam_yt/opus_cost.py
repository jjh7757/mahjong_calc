"""Opus 하위 에이전트 기록(subagents/agent-*.jsonl)에서 사용량을 나눠 세고 API 값으로 환산(2026-11-24).
Opus 5.5: 100만 토큰당 입력 4 · 출력 20 · 캐시 읽기 0.20 · 캐시 쓰기 5(입력 × 1.25, 5분). 같은 message.id 줄은 한 번만 셈."""
import json, sys
from pathlib import Path
D = Path(r"C:/Users/jjh7757/.claude/projects/C--Users-jjh7757-dev-mahjong-calc/72d8acec-21d5-4dd7-bb37-ece2e11076be/subagents")
NAME = {"a7cc81b0f47a5bebf": "A", "a45f5af4da581767b": "B", "a4a1f315ff0bcd985": "C(모델 글)", "acb45c4d96824315e": "D(그림만)"}
for aid, nm in NAME.items():
    seen = {}
    for l in (D / f"agent-{aid}.jsonl").read_text(encoding="utf-8").splitlines():
        try: d = json.loads(l)
        except Exception: continue
        m = d.get("message") or {}
        u = m.get("usage")
        if d.get("type") != "assistant" or not u: continue
        seen[m.get("id") or len(seen)] = u
    i = sum(u.get("input_tokens", 0) for u in seen.values())
    cw = sum(u.get("cache_creation_input_tokens", 0) for u in seen.values())
    cr = sum(u.get("cache_read_input_tokens", 0) for u in seen.values())
    o = sum(u.get("output_tokens", 0) for u in seen.values())
    usd = (i * 4 + cw * 5 + cr * 0.20 + o * 20) / 1e6
    print(f"{nm}: 호출 {len(seen)} · 입력 {i:,} · 캐시쓰기 {cw:,} · 캐시읽기 {cr:,} · 출력 {o:,} → ${usd:.2f}")
