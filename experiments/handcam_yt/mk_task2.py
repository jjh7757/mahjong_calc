"""C(모델 줄 글 + 그림) · D(그림만) 시험용 TASK.md 만들기 — 둘 다 같은 '그림 아끼기' 지시(2026-11-24)."""
from pathlib import Path

h = Path(__file__).resolve().parent
base = (h / 'task_r1.md').read_text(encoding='utf-8')
econ = """
## 비용 아끼기(이번 시험의 핵심)
그림 한 장을 열 때마다 토큰이 든다. **그림은 꼭 필요할 때만 연다.** 모음판으로 순간을 좁힌 뒤, 확인에 필요한 프레임 · 잘라 키운 부분만 연다. 같은 그림을 여러 번 열지 말고, 크게 자른 그림보다 필요한 부분만 자른다.
"""
model = """
## 모델 판독 글(그림 대신 먼저 볼 것)
- `{det}` — 우리 패 검출기 + 분류기가 프레임마다 읽은 **화면 아래쪽 큰 패 줄(= 촬영자 손패 줄)**, 왼쪽부터. 줄이 바뀐 프레임만 적혀 있다.
  꼴: `#프레임 초 [잡은 장수 확신 높은 장수] 패 패 …`. `?` 가 붙은 패는 확신 0.8 미만(틀릴 수 있음). 확신 높은 패는 대체로 맞지만 틀릴 수도 있다.
- 약점: 손이 가린 패 · 화면 밖으로 나간 오른쪽 끝 · 손에 들린 패는 빠진다. 6p/7p · 발(F) 처럼 비슷한 패를 헷갈리기도 한다. 강(버린 패)은 이 글에 없다.
- 이 글로 손패가 바뀐 순간(장수 14 → 13, 새 패 등장)을 찾고, 글만으로 확실하지 않은 곳만 그림으로 확인한다.
"""
for s, extra in (('c', econ + model), ('d', econ)):
    w = h / 'work' / f'r1_{s}'
    w.mkdir(parents=True, exist_ok=True)
    t = base.replace('## 하는 법', extra.strip('\n').replace('{', '{{').replace('}', '}}').replace('{{det}}', '{det}') + '\n\n## 하는 법')
    (w / 'TASK.md').write_text(t.format(frames=(h / 'frames' / 'r_0_156').as_posix(), work=w.as_posix(),
                                        det=(h / 'work' / 'det' / 'r_0_156_hand.txt').as_posix()), encoding='utf-8')
print((h / 'work' / 'r1_c' / 'TASK.md').read_text(encoding='utf-8')[700:2200])
