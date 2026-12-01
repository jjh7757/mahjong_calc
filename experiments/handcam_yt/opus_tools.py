import json, re
from collections import Counter
from pathlib import Path
D = Path(r"C:/Users/jjh7757/.claude/projects/C--Users-jjh7757-dev-mahjong-calc/72d8acec-21d5-4dd7-bb37-ece2e11076be/subagents")
NAME = {"a7cc81b0f47a5bebf": "A", "a45f5af4da581767b": "B", "a4a1f315ff0bcd985": "C", "acb45c4d96824315e": "D"}
for aid, nm in NAME.items():
    tools = Counter(); reads = Counter(); cmds = []; imports = Counter()
    for l in (D / f"agent-{aid}.jsonl").read_text(encoding="utf-8").splitlines():
        try: d = json.loads(l)
        except Exception: continue
        m = d.get("message") or {}
        if d.get("type") != "assistant": continue
        for c in m.get("content") or []:
            if c.get("type") != "tool_use": continue
            tools[c["name"]] += 1
            inp = c.get("input") or {}
            if c["name"] == "Read":
                p = inp.get("file_path", "")
                reads["프레임 원본" if "/r_0_156/f" in p.replace("\\", "/") else "모음판" if "index" in p else "TASK/글" if p.endswith((".md", ".txt")) else "자기가 만든 그림" if "/work/" in p.replace("\\", "/") else p[-40:]] += 1
            if c["name"] in ("Bash", "PowerShell"):
                s = inp.get("command", "")
                cmds.append(s)
                for mod in re.findall(r"(?:import|from)\s+([A-Za-z_][\w\.]*)", s): imports[mod.split('.')[0]] += 1
    print(f"{nm}: 도구 {dict(tools)}")
    print(f"   Read 대상 {dict(reads)}")
    print(f"   파이썬에서 쓴 모듈 {dict(imports)}")
    bad = [c for c in cmds if re.search(r"onnx|yolo|cv2\.dnn|torch|detread|handrow|mahjong-recognizer|genai|anthropic|work/(r1_[^" + nm.lower() + r"]|det)", c)]
    print(f"   금지 · 모델 의심 명령 {len(bad)}", [b[:120] for b in bad[:3]])
