# 패보 리뷰에 Mortal 붙이기 — 설계 (2026-12-01)

사용자 "딥러닝 마작 AI 를 우리가 쓰는 게 더 좋지 않니" → "Mortal 붙이기 시작".

## 1. 목표

패보 리뷰의 **등급 · 최선의 수는 Mortal-S42(딥러닝)** 가 정하고, **왜 그런지는 mahjong-helper 이식 엔진의 숫자**(유효패 · 화료율 · 타점 · 위험도)로 붙인다. Mortal 은 Q 값만 주고 이유를 말하지 않으므로 설명은 계산 엔진이 맡는다.

## 2. 지금

- 앱 `reviewPaifu(withEngine: true)`(`lib/paifu/paifu_review.dart`)가 태블릿 안에서 등급 5단계(best · good · inaccuracy · mistake · blunder)를 샹텐 · 유효패 손실로 매긴다.
- Mortal-S42 는 노트북 채점 도구로만 썼다(`experiments/paifu_review/mortal_local.py`, problem_log 71 · 72, metrics 표 16-1 ~ 16-3). 네 판 33차례에서 우리 "최선" 과 S42 첫 수가 23/33 같았고, 이식 엔진의 후퇴 권장 6차례는 S42 가 0/6 따랐다.
- 자료: `C:\Users\jjh7757\dev\mortal-s42` — 가중치 Apache-2.0(42MB, 1,083만 파라미터, 192채널 40블록 잔차망), 런타임(libriichi 인코더 · model.py) AGPL-3.0. 입력 (1012, 34), 행동 46개. 한 사람 시점(남의 패 `?`)을 공식 지원.

## 3. 제약

1. **라이선스:** 런타임이 AGPL — 네트워크로 쓰게 해도 소스 공개 의무. 앱(태블릿 안)에는 넣지 않는다.
2. **서버 자원:** 운영 EC2 t4g.small(2GB, ARM64, 2코어)을 여러 서비스가 같이 쓴다. PyTorch 를 올리면 메모리가 빠듯하다 → ONNX 로 바꿔 onnxruntime 으로 돌리는 쪽을 먼저 본다.
3. **입력 빈칸:** 매장 패보에 국 시작 점수 · 남의 쯔모기리 여부가 빠질 수 있다(problem_log 75 · 76). 쯔모기리 가정만 바꿔도 리치 확률 16.2 → 4.0%.
4. **강함 미검증:** S42 는 개인 학습 모델. 공식 Mortal 과 맞댄 것은 한 판 11차례(첫 수 10/11).
5. **Claude API 금지** — 이 작업은 API 를 쓰지 않는다.

## 4. 구조(권장안)

```
태블릿 앱 ── 패보(tenhou6, 기존 tenhou6_export.dart) ──▶ Mortal 서비스(별도 컨테이너, 공개 AGPL 저장소)
   ▲                                                        libriichi 인코더 + ONNX 모델
   └──────────── 결정마다 Q 값 · 순위 ◀──────────────────────┘
앱: Q 차이 → 등급 · 최선의 수 / 엔진 숫자 → 근거 / 서버 안 닿으면 지금 엔진 등급("엔진" 표시)
```

- Mortal 을 판독 서버 안에 넣지 않고 **따로 띄워** AGPL 범위를 그 서비스에만 가둔다. 앱 · 판독 서버는 HTTP 로만 부른다.
- 같은 EC2 에 컨테이너 하나 더(Caddy 경로 하나), 배포는 판독 서버와 같은 GitHub Actions(OIDC · ECR · SSM) 꼴.

## 5. 등급 규칙(재기 전에 정함)

Δ = Q(Mortal 1위) − Q(실제 수), p = softmax(Q/0.1) 의 실제 수 확률(지난 실험과 같은 τ).

| 등급 | 조건 |
|---|---|
| best | 실제 수가 1위 |
| good | p ≥ 10% |
| inaccuracy | p < 10% 이고 Δ < 0.5 |
| mistake | 0.5 ≤ Δ < 1.5 |
| blunder | Δ ≥ 1.5 |

- "p < 10% = 틀림" 은 공식 리뷰 사이트(4.1b)의 표시 기준을 따른 것(우리 판에 맞춘 값 아님). Δ 0.5 · 1.5 는 이 문서에서 정하고, 측정 뒤 바꾸면 "본 판에 맞춘 값" 으로 따로 적는다.
- 리치 · 울기 · 패스 결정도 같은 규칙. 강제 수(합법수 1개)는 등급 없음(forced).

## 6. 평가(재기 전에 정함)

1. **변환 정확성:** 패보 있는 모든 판(11-14 2반장 9 · 3반장 11)에서 hero 결정마다 실제 수가 Mortal 합법수 안에 있음 **100%**. 안 되면 원인을 고치고 다시.
2. **ONNX = PyTorch:** 같은 입력에서 Q 최대 차 < 1e-3, 1위 일치 100%.
3. **운영:** t4g.small 에서 한 판 리뷰 왕복 중앙 ≤ 10초, 서비스 메모리 ≤ 400MB, 다른 서비스 영향 없음(판독 서버 응답 시간 전후 비교).
4. **품질(한계를 적는다):** 강함 검증은 못 한다. 대신 사용자가 blunder · mistake 표시 차례를 영상 · 패보로 보고 "납득 / 아님" 을 적는다(납득 비율을 그대로 metrics 에).

## 7. 단계

| 단계 | 내용 | 누가 |
|---|---|---|
| 0 | 이 설계의 결정(8절) | 사용자 |
| 1 | 노트북: ONNX 변환 · PyTorch 대조 · 20판 합법수 검사 | Opus 5.5 높음 하위 에이전트 → 세션 검토 |
| 2 | Mortal 서비스: arm64 Docker(libriichi 빌드) · `/review` API · pytest · 공개 저장소 | 같음 |
| 3 | 앱: 서비스 호출 · 등급 연결 · 오프라인 대체 · 화면(Mortal 판단 / 엔진 근거) | 같음 |
| 4 | 배포 · 운영 확인 측정(metrics · problem_log) | 세션(배포는 사용자 말할 때) |
| 5 | 포트폴리오 기능 3 · CLOSING · 첫 화면 부제 다시 쓰기 | 세션 |

## 8. 사용자가 정할 것 → 정함(12-01)

1. 어디서 돌리나 — **판독 서버 안**(사용자 선택, 권장안은 별도 공개 서비스였음). 4절 그림의 "Mortal 서비스" 는 판독 서버(mahjong-recognizer)의 라우트 하나가 된다. 선택지 설명에 "판독 서버 코드까지 AGPL 공개 의무가 걸릴 수 있다" 를 적어 보였다 — **운영 배포(4단계) 앞에서 한 번 더 묻는다.** 공개 저장소 만들기(질문 4)는 이 선택으로 지금은 필요 없음.
2. 화면 — **Mortal 등급 + 엔진 근거**(권장안 그대로).
3. 등급 규칙 — **5절 5단계 그대로**.

## 9. 1단계 결과에서 정한 것(12-01, 사용자 답 · metrics 표 16-17)

1. **h3_151410 후리텐 론** — 사용자 "후리텐 론이어서 벌금점수 냈어". 패보가 맞고 실제 규칙 위반이다. 실제 수가 Mortal 합법수 밖인 차례는 판 전체를 실패시키지 않고 그 차례만 **"규칙 위반(후리텐 론 등)"** 으로 표시, 등급 셈에서 뺀다.
2. **가깡 판(h3_144748)** — 사용자 "고쳐". `lib/paifu/tenhou6_export.dart` 에 안깡 · 가깡 · 대명깡 내보내기, 실험 mjai 변환에도 깡 처리(하위 에이전트).
3. **손패 없는 판(r20)** — 리뷰 대상 아님(설계대로).
4. **도라 표시패 없는 유국 4판**(L16 · r13 · r15 · r16) — 사용자 "영상으로 확인해서 기록에 도라 표시패 넣어". 11-14 헤드 녹화에서 표시패를 읽어(하위 에이전트, 근거 그림 · 영상) 세션 검토 뒤 `assets/paifu/*.json` 에 넣는다. 서버는 표시패가 없거나 5장째가 되는 표시패면 그 판을 "도라 모름" 으로 돌려주고 앱은 엔진 등급으로 대신한다(임시 표시패로 등급을 내지 않음). 유국 때도 앱이 도라를 기록하게 하는 것은 따로 할 일.

## 10. 2단계 명세 — 판독 서버 라우트(12-01, 사용자 "그렇게 시작해": 1단계 커밋 · 등급은 서버에서)

**사실 확인(12-01):** 판독 서버 `mahjong-recognizer` 는 이미 **AGPL-3.0 이고 GitHub 저장소가 공개(PUBLIC)** 다(Ultralytics 학습 모델 때문, README · `THIRD_PARTY_NOTICES.md` · `/` 응답의 `source`). Mortal 런타임(AGPL-3.0-or-later)을 넣어도 새 공개 의무는 없다 — 고지에 Mortal 런타임(커밋 0cff2b5 + Cargo 보충) · S42 가중치(Apache-2.0, NOTICE) 를 더한다. 8-1 의 "AGPL 다시 묻기" 는 이 사실을 사용자에게 알리는 것으로 바꾼다. 대신 **원격 브랜치 push = 공개** 이므로 push 는 사용자에게 묻고, 시험 자료에 실명 · 매장 정보를 넣지 않는다(패보 이름은 이미 "플레이어 N").

1. **작업 자리:** 서버 저장소의 새 worktree `C:\Users\jjh7757\dev\mahjong-recognizer-mortal`, 브랜치 `feat/mortal-review`, 기준 `origin/master`(9f2107f). 로컬 master 작업 트리(다른 세션의 커밋 안 된 `app/local_read.py` 등)는 건드리지 않는다. master push(= 자동 배포) 금지.
2. **라우트 `POST /v2/review/mortal`**(다른 라우트와 같은 키 인증):
   - 입력 JSON: `{"tenhou6": <tenhou.net/6 한 국>, "hero": <0~3>}`(앱 `tenhou6_export.dart` 출력 그대로, 남의 배패 · 뽑은 패는 서버가 `?` 로 가림 — `mortal_local.to_mjai` 방식).
   - 출력: `{"status": "ok"|"dora_unknown"|"unsupported", "reason": str|null, "model": "mortal-s42", "onnx_sha256": ..., "decisions": [ {"n", "trigger", "actual", "best", "top": [[행동, Q, p], …5], "delta", "p_actual", "grade"} ], "counts": {등급: 수}}`.
   - 등급은 서버가 매김(5절 규칙, τ = 0.1, 합법수 1개 = `forced`, 실제 수가 합법 밖 = `rule_violation`). 규칙 상수는 한 곳에.
   - 표시패가 없거나 libriichi 가 판을 거절(5장째 표시패 등)하면 `dora_unknown` / `unsupported` + 까닭(판 전체 500 이 아님). 창깡 등 변환 못 하는 것도 `unsupported`.
   - 입력 크기 · 사건 수 상한, 한 번에 한 요청만(잠금) — 2GB 서버를 지킨다. ONNX 세션은 첫 호출 때 읽고(`intra_op_num_threads` 1 ~ 2, 환경변수로), 다른 라우트 메모리에 영향 없게.
3. **이미지:** 다단계 Dockerfile — builder 단계에서 libriichi(Rust, pyo3)를 python 3.12 · linux/arm64 용으로 빌드해 런타임 단계에 `.so` 만 복사. Rust 판 고정, 기반 이미지 digest 고정(기존 꼴). PyTorch 넣지 않음. 런타임 소스는 `third_party/mortal/`(libriichi · exe-wrapper · Cargo.toml/lock · LICENSE, mortal-s42/runtime 과 같은 내용 + 1단계에서 보충한 Cargo 두 파일). 모델 `app/assets/mortal-s42.onnx`(43,673,425 바이트, sha256 은 1단계 기록) — 저장소에 넣기 전 크기 · 라이선스 고지 확인.
4. **시험:** pytest — 등급 규칙 · 입력 검사 · 상태 셋 · 깡 · 후리텐(`rule_violation`) · 표시패 없음. libriichi 가 필요한 시험은 **CI 어딘가에서 반드시 돌아야 한다**(조용히 건너뛰기 금지): test job 에서 libriichi 를 빌드하거나, deploy job 의 이미지 안에서 돌리거나 — 구현자가 고르고 까닭을 적는다. 시험 자료는 이름 없는 tenhou6 몇 판(깡 판 h3_144748, 후리텐 h3_151410, 표시패 없는 꼴 하나 포함).
5. **같은 답 대조(합격 기준, 재기 전에 정함):** 1단계 22판(21 변환)을 서버 코드 경로로 돌려 `experiments/paifu_review/mortal_onnx/games/*.json` 과 hero 결정 수 · 1위 · 등급이 **100% 같음**, 후리텐 1건은 `rule_violation`, r20 은 거절.
6. **ARM 측정(참고값):** GitHub Actions `ubuntu-24.04-arm` 에서 이미지를 빌드하고 컨테이너를 `--cpus 2 --memory 2g` 로 띄워 22판 리뷰 시간(중앙 / p90 / 최대) · 컨테이너 메모리 증가를 잰다. 기준(6절): 한 판 중앙 ≤ 10초, 증가 ≤ 400MB. 운영 t4g.small 과 CPU 가 달라 참고값 — 운영 확인은 4단계. 이 측정용 workflow 는 `workflow_dispatch` 전용(배포 안 함). Actions 에서 돌리려면 브랜치를 공개 저장소에 push 해야 하므로, 구현자는 workflow 파일과 측정 스크립트까지만 만들고 push · 실행은 세션이 사용자에게 물은 뒤 한다.
7. **하지 않는 것:** master push · 운영 배포 · 앱 코드(3단계) · Claude API.

## 11. 3단계 명세 — 앱 연결(12-01 밤, 사용자 "3단계 시작")

2단계 결과: 서버 라우트 `POST /v2/review/mortal`(브랜치 `feat/mortal-review`, 운영 배포 전) — 같은 답 371/371, ARM 한 판 0.45초(metrics 16-19 · 16-20). 앱은 이 라우트를 불러 복기 화면에 **Mortal 등급 + 엔진 근거**(8-2)를 보인다.

1. **클라이언트 `lib/services/mortal_review_client.dart`:** `review_ask_client.dart` 와 같은 꼴(웹 빌드 · `dart run` 둘 다 — `dart:io` · Flutter 안 씀, `ReviewConfig` 의 주소 · 키 그대로). 본문 `{"tenhou6": <tenhou6_export 출력>, "hero": <heroIndex>}`(남 쯔모기리 모름은 tedashi 가정 — 1 · 2단계와 같음). 시간 제한 · 오류 종류(설정 없음 · 네트워크 · 시간 초과 · 401 · 413 · 422 · 429(Retry-After) · 503 · 잘못된 답) · 응답 파싱(`status` ok / dora_unknown / unsupported, 결정 목록, `counts`, `grade_rule`, `onnx_sha256`).
2. **결정 ↔ 패보 사건 짝짓기(핵심):** 서버 결정(`n` · `trigger` 예 `tsumo:1:8p` · `dahai:0:5p`, `actual`)을 패보 사건에 하나씩 붙인다. hero 뽑기 뒤 결정 → 그 차례의 `TurnReview`(버림 · 리치 · 안깡 · 가깡 · 쯔모 화료), 남의 버림에 대한 결정 → 그 버림 사건(넘김 · 치 · 퐁 · 대명깡 · 론). `tenhou6_export` 가 녹화 전 순을 쯔모기리로 지어 채운 차례(`guessed`)도 표시. **21판(assets/paifu · paifu_h3, r20 빼고) 에서 hero 결정이 모두 짝지어지고(못 짝지은 0), 실제 수가 패보 사건과 같은지** 를 시험으로 지킨다 — 서버 응답은 녹음해 둔 파일(test/fixtures)로, 시험은 네트워크를 안 쓴다.
3. **자료형:** `TurnReview` 에 nullable `mortal`(등급 · 최선 · 실제 · top · Δ · p · `forced` · `rule_violation`), `PaifuReview` 에 남의 버림 결정 목록 + 서버 상태 · 판 등급 셈. Mortal 이 없을 때(서버 안 닿음 · 설정 없음 · dora_unknown · unsupported) 는 지금과 똑같이 동작(엔진 등급) — 기존 시험이 그대로 통과해야 한다.
4. **화면(`lib/ui/paifu/review_view.dart` · `review_summary_view.dart`):** 등급 배지 · "최선의 수" 는 Mortal 값을 쓰고 출처 표시(예 "Mortal" / 대체 때 "엔진"), 근거 줄은 지금 엔진 숫자(유효패 · 속도 · 위험) 그대로. `rule_violation` 차례는 "규칙 위반(후리텐 론 등)" 으로, 등급 셈에서 뺀다. 남의 버림 결정은 Mortal 최선과 실제가 다를 때만 목록에 보인다(넘겨야 했는데 울었다 / 울어야 했는데 넘겼다). 불러오는 중 · 실패 · 다시 불러오기 표시. 결과는 같은 패보(tenhou6 해시)면 메모리에 두어 다시 열 때 서버를 또 부르지 않는다.
5. **개발 확인 도구 `tool/mortal_review_try.dart`:** `dart run tool/mortal_review_try.dart <주소> <키 파일> [패보…]` — 실제 서버(노트북에서 띄운 2단계 worktree 서버)로 보내 짝짓기 · 등급 셈을 찍는다. 21판 전부 돌려 못 짝지은 결정 0 을 확인.
6. **하지 않는 것:** 서버 코드 수정(필요하면 보고만), 운영 배포, 기기 설치(`flutter install` · `flutter drive` 금지), 다른 세션의 커밋 안 된 파일(`lib/paifu/agent_facts.dart` · `review_chat.dart` · `tenpai_value.dart`, `test/push_fold_test.dart` · `review_chat_test.dart` · `agent_facts_test.dart` · `agent_value_test.dart`) 수정, 커밋(세션이 고른 파일만 커밋한다), Claude API.
7. **합격(재기 전에 정함):** analyze 0 · 전체 test 통과(기존 + 새 시험), 21판 짝짓기 못 짝지은 hero 결정 0 · 실제 수 일치 100%, 실제 서버 왕복으로도 같음, 대체(서버 없음) 때 화면이 지금과 같음.

## 12. 화면은 Mortal 만으로(12-01 밤, 사용자 "Mortal 만으로 바꿔")

근거: 천봉 400판(metrics 표 16-24 · problem_log 88) — 엔진 화면 숫자(샹텐 · 유효패)가 같은 차례에서도 Mortal 은 57% 를 실수 · 큰 실수로 매기고, Mortal 실수 · 큰 실수의 약 20% 는 엔진이 내 수를 최선으로 본다. 등급(Mortal)과 근거(엔진)를 한 칸에 두면 거꾸로 읽히는 일이 구조적으로 생긴다. 사용자는 Mortal 만 쓰는 쪽을 골랐다(절충안 "엔진 유효패를 접힌 참고 칸에" 는 고르지 않음).

1. **Mortal 결정이 붙은 차례(`TurnReview.mortal` 있음)에는 엔진 숫자를 보이지 않는다** — 유효패 · 샹텐 비교, 구석 "−5장 · 샹텐 후퇴", 방총 위험 %, 엔진 기대 타점(리치 / 다마). 대신 **Mortal 이 고를 확률**(서버 `top` 의 p · `p_actual`, 등급 규칙과 같은 τ 0.1 softmax)을 보인다.
   - 두 줄: "내 수 4만 버림 · 3%" / "Mortal 3만 버림 · 72%". 최선이면 첫 줄만(확률 붙임). 내 수가 top 5 밖이면 `p_actual`.
   - 구석: 최선이 아니면 "Mortal N위"(rank). rank 없으면 null.
   - 문장: "Mortal 은 3만을 골랐습니다. 차이가 큽니다. 고를 확률 3만 72% · 내 수 3%." 리치 여부 · 적5 여부만 갈린 문장은 지금 꼴을 두되 엔진 근거 꼬리를 확률 꼬리로 바꾼다.
   - 펼침 후보 순위에도 확률: "1 3만 72% · 2 4만(실제) 3% · …".
   - 1% 미만은 "1% 미만", 반올림 정수 %.
2. **엔진은 Mortal 을 못 쓸 때만**: 서버 안 닿음 · 키 없음 · 판 미지원 · 짝짓기 실패 · 짐작 손패 등 지금의 대신 길(엔진 등급 + 엔진 숫자)은 그대로. Mortal 결정이 없는 차례도 그대로.
3. 같은 화면의 다른 엔진 유래 표시(밀기 · 접기 문장 · 최선 보기 막대 · 요약 등)는 Mortal 이 붙은 차례에서 보이는지 하나씩 목록으로 적고, 보이면 같은 원칙(빼거나 Mortal 값으로)으로 처리한다 — 목록은 이 절 아래 "처리 목록" 에 적는다.
4. 서버는 바꾸지 않는다(`top` 에 p 가 이미 있음).
5. 시험: 문장 · 두 줄 · 구석 · 후보 순위의 확률 꼴, Mortal 차례에 엔진 숫자 글(유효패 · 샹텐 · 위험 · 점)이 없음, 대신 길에서는 지금 글 그대로. 21판 녹음 응답으로 모든 Mortal 차례 글에서 "유효패" · "샹텐" · "방총" · "점" 이 안 나오는지 훑기.

**처리 목록(12-01 밤 구현 · 커밋 전):** Opus 높음 하위 에이전트 구현, 세션 검토 · 웹 화면 확인.
- Mortal 차례 말풍선: 두 줄 끝에 고를 확률("내 수 4만 버림 · 1% 미만" / "Mortal 1만 버림 · 100%"), 구석 "2위"(출처 표시가 이미 "Mortal"), 문장은 판단만("Mortal 은 1만을 골랐습니다. 차이가 아주 큽니다.") — 처음엔 문장에도 확률을 붙였으나 말풍선 높이(문장 2줄)에서 잘려 뺌(웹 화면에서 찾음). 후보 펼침은 Mortal 후보 순위 + 확률만(엔진 후보 칸 없음).
- Mortal 차례에서 뺀 엔진 표시: 밀기 · 접기 줄, 최선 보기 막대 · 설명(누르면 "Mortal 등급 차례에는 최선 보기가 없습니다"), 참고값 펼침(같은 꼴 안내). Mortal 을 쓰는 판(ready): 요약 패효율 큰 숫자 · 평가 줄 · "유효패 수만 본 값", 끝 단계 "이 판 패효율 N", 남의 리치 단계 "수비 판단은 평가하지 않습니다"(엔진 등급의 말). 요약 출처 줄 "등급: Mortal-S42(딥러닝 마작 AI) · 숫자: Mortal 이 그 수를 고를 확률".
- 남의 버림 결정 두 줄에도 확률. 배패 "N샹텐이었습니다" 는 판정이 아닌 사실이라 둠.
- 대신 길(Mortal 없음 · 못 씀 · 불러오는 중)은 바뀌기 전과 같음 — 고치기 전 코드로 만든 기준 글(`test/fixtures/mortal_fallback_bubbles.json`)과 21판 모든 차례 비교.
- 시험: `test/mortal_only_text_test.dart` 새로(21판 Mortal 차례 275개에 유효패 · 샹텐 · 방총 · 위험 · 점 · "N장" · 문장 % 0건, 구석 "N위" 꼴), UI 시험 더함. analyze lib test 0, 전체 test 1902 통과(세션이 따로 돌려 같음).
- 웹 확인: 로컬 Mortal 서버(서버 worktree `scripts/review_dev_server.py --fake`, launch `mortal-review-dev` 8794) + `web`(build/web = `REVIEW_URL=http://127.0.0.1:8794 REVIEW_API_KEY=dev-key`). 2반장 동1국 요약 · 9순(리치 선언 뒤) · 3순 말풍선 · 후보 · 최선 보기, 서버를 끈 대신 길 화면.
- 남은 것: 리치 선언 차례 제목("4만 버림 · 리치 · 큰 실수")이 말풍선 폭에서 끝이 조금 잘림(등급 아이콘은 보임 — 전에도 같은 꼴). 앱 새 빌드 · 태블릿 설치 · 커밋은 사용자 결정.
