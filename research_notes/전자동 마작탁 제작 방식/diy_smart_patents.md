# 자작·스마트 마작탁 선행 사례와 특허 지형 (2026-12-20 조사)

> 법률 자문이 아님. 특허 상태는 대부분 Google Patents 표시값(구글 스스로 "가정이며 법적 결론 아님"이라고 적음)이고, J-PlatPat·KIPRIS·CNIPA 원부로 확인하지 않았다. 출원·제작 전에 변리사 FTO(실시 자유도) 검토가 필요하다.

## 1. 개인·메이커의 자동 마작탁 자작 사례

### Takeaway
처음부터 자동탁(섞기·패산 쌓기·올리기)을 끝까지 만든 공개 자작 기록은 거의 찾지 못했다. 찾은 것은 "해 봤더니 수고에 비해 가치가 없었다"는 Instructables 글, 해커스페이스(Nottinghack) 위키의 구상 페이지, 학생 과목 프로젝트 정도이고, 기구부를 자작한 성공 사례는 확인되지 않았다.

### Cited Findings
- Instructables "Automatic Mahjong Table"(8단계): 검색 요약상 작성자가 "들인 수고에 비해 가치가 없었다"고 적고 다른 사람에게 도전해 보라고 남김. 보이는 단계는 기본 탁자 구조뿐(본문은 직접 열람 실패 — 페이지 본문이 비어 옴) — [Instructables](https://instructables.com/Automatic-Mahjong-Table)
- 영국 해커스페이스 Nottinghack 위키에 "Automatic Mahjong Table" 페이지가 있으나 검색 요약상 상용 기구 작동 영상 링크 위주의 구상 단계로 보임(직접 열람은 봇 차단으로 실패) — [Nottinghack wiki](https://wiki.nottinghack.org.uk/wiki/Automatic_Mahjong_Table)
- Make: 매거진에 "Automatic Mahjong table" 기사가 있음(상용 기구 소개 성격으로 보이며 직접 열람하지 않음) — [Make:](https://makezine.com/article/home/fun-games/automatic-mahjong-table)
- 상용 자동탁 기구 설명(자작 설계 참고용): 펠트 아래 회전 드럼(턴테이블)이 패를 섞어 네 방향 램프로 보냄, 벨트·자석·센서로 패를 뒷면이 위로 오게 정렬하고 센서가 쌓인 장수를 셈, 두 번째 패 세트를 아래에 준비해 두는 2세트 교대 — [Hammacher Schlemmer 상품 설명](https://www.hammacher.com/product/automatic-tile-shuffling-mahjong-table), [The Men's Cave 설명](https://themenscave.sg/blog/how-does-an-automatic-mahjong-table-works)
- 일본어("全自動麻雀卓 自作", "自動配牌機 自作 電子工作")·중국어("自制麻将机") 검색에서 자작 기록은 나오지 않았고 시판품·특허·수리 글만 나옴. 가장 가까운 일본 사례는 실제 패를 버튼 위에 붙인 역 연습 기계 "一丁和了"(자동탁 아님) — [BuzzFeed Japan](https://www.buzzfeed.com/jp/masan2/yakuoboe-machine)
- 시판 자동탁 무게·조립 참고: 가정용 AMOS 계열 약 63kg, 혼자 조립 불가, 가격 약 23.6만 엔(2022-12) / 산코 접이식 6.98만 엔 — [マイナビニュース](https://news.mynavi.jp/article/20221226-2541369/), [ASCII](https://ascii.jp/elem/000/001/676/1676633/)
- 시판 자동탁 고장 1순위는 점봉 등 작은 물건이 기구에 끼는 막힘(수리 가이드) — [iFixit](https://zh.ifixit.com/Guide/How+to+Fix+a+Jammed+Mahjong+Table/172739?lang=en)
- 중국에서는 "操作盘(주사위 버튼판)" 교체·개조 같은 범용 부품 교체 영상이 흔함(대·소 두 규격, 원래 지름을 재고 사야 함) — [抖音](https://www.douyin.com/shipin/7299505243098908682)

### Inferences
- 자동탁 기구(섞기·자석 뒤집기·2단 쌓기·리프트)는 중국 제조사가 범용 부품으로 대량 생산하는 성숙한 기구라, 개인이 처음부터 다시 만드는 사례가 드문 것 자체가 신호다. 2천만 원 예산이면 기구부는 시판(또는 OEM) 자동탁 섀시·기구를 사서 상판·센서·디스플레이를 개조하는 쪽이 위험이 훨씬 작다.
- 기구를 새로 짠다면 고장 원인 1순위(이물 막힘)와 무게(60kg 대)·자석 패 규격(시판 기구는 자석 내장 패 전제)이 설계 제약이 된다.

### Gaps
- Bilibili·YouTube 영상 안의 자작 기록(비용·기간·실패)은 검색 결과에 잡히지 않았다. 영상 플랫폼 직접 검색이 필요.
- UC Berkeley ME102B(2020 가을) 학생 보고서 PDF는 받았으나 텍스트 추출이 안 되어(이미지 위주) 내용 미확인 — [Berkeley EDG PDF](https://edg.berkeley.edu/wp-content/uploads/2020/12/2020Fall_ME102B_cheunghenry.pdf)

## 2. 대학·학생 프로젝트와 논문

### Takeaway
카메라로 패를 읽어 점수·조언을 내는 학생·연구 시스템은 여럿 있다. 기구까지 넣은 것은 드물고, 공통 교훈은 "조명 민감도"와 "임베디드 연산 한계", "데이터 품질이 모델 선택보다 중요"다.

### Cited Findings
- Cornell ECE5725(2024 봄) "Embedded Mahjong Player": Raspberry Pi 4B + Pi Camera + PiTFT, YOLO v9를 ONNX로 바꿔 Pi에서 실행. 손으로 찍은 150장 → 증강으로 약 1,000장. 좋은 조건에서 거의 100% 인식이지만 한 차례 인식에 6~8초, 조명에 민감하고 화면 가장자리에서 오류가 많음. 계획한 로봇 팔은 못 만들고 서보 포인터로 끝남. 자비 35.95달러 — [Cornell 프로젝트 페이지](https://courses.ece.cornell.edu/ece5990/ECE5725_Spring2024_Projects/01%20Friday%20May%2010/04%20Embedded%20Mahjong%20Player/Monday_group3_rz367_sy625/website/index.html)
- "Projection Mahjong"(2026 MTAP 논문, 사용자 저장소 `docs/papers/Projection_Mahjong_2026_MTAP.pdf`에 이미 있음): 딥러닝 물체 검출로 손패를 인식해 점수를 자동 계산·관리하고 탁자에 영상·소리 효과를 투영. 손패 검출 정확도 99%, 숙련자 수동 계산보다 약 2배 빠르다고 보고 — [synapsesocial 요약](https://www.synapsesocial.com/papers/6987eb5df6bacdd2fe8fca7b)
- NVIDIA Jetson 커뮤니티 프로젝트 "Shanten Calculator"(Jetson에서 패 인식 → 샹텐 계산) — [NVIDIA Jetson Projects](https://developer.nvidia.com/embedded/community/jetson-projects/shanten_calculator)
- 공개 마작 패 검출 데이터셋/모델(Roboflow Universe) — [Roboflow](https://universe.roboflow.com/leaf-amkz3/mahjong-tile-detection-e629n). Cornell 팀은 사전학습 Roboflow 모델이 약 70%였다고 적음(위 Cornell 페이지)
- 한국 학술: 2011 한국컴퓨터정보학회 논문은 실감형 보드게임이 말 위치 인식에 고가 RFID를 쓰는 한계를 지적하고 비전 기반 대안을 제시, 증강현실 전자펜 마작(Szalavari 등) 선행 사례를 언급 — [KoreaScience](https://koreascience.kr/article/JAKO201110264495805.pdf)

### Inferences
- 조명 민감도는 학생 프로젝트의 공통 실패점이라, 탁자 내장 카메라라면 자체 조명(고정 광원·차광)을 하드웨어 요구사항으로 처음부터 넣는 편이 좋다.
- Pi 4급에서는 차례당 수 초 지연이 나므로, 실시간 좌석 디스플레이 목표면 NPU 달린 엣지 보드(Jetson·RK3588 등) 또는 서버 판독을 전제로 예산을 잡아야 한다.

### Gaps
- 기구(섞기·쌓기)까지 다룬 대학 졸업작품·논문은 찾지 못했다.

## 3. 스마트 마작탁 제품(카메라·RFID·디스플레이·자동 점수)

### Takeaway
"자동 점수·패보" 기술은 1990년대부터 IC태그(RFID) 패 방식으로 특허가 이어져 왔고, AMOS 제조사(大洋化学/TAIYO CHEMICALS)도 2019년 IC태그 패 전 과정 기록 탁자 특허를 등록했다. 그러나 패보 자동 기록을 하는 시판품은 확인되지 않았고, 시판 "스마트" 기능은 점수 표시·버튼식 점수 주고받기·음성 조작 수준에 머문다. 카메라로 패를 읽는 상용 탁자도 확인 못 했다.

### Cited Findings
- 점수 표시 자동탁: 산코 점수 표시 전자동탁(2019)은 버튼으로 점수를 주고받는 기능이 중심이고 패보 자동 기록 언급 없음 — [GDM 보도자료](https://gdm.or.jp/pressrelease/2019/0522/305912), [PC Watch](https://pc.watch.impress.co.jp/docs/news/yajiuma/1185920.html)
- M리그 사용 탁자 AMOS REXX III(大洋技研 판매) 세금 포함 121만 엔, 배패를 위아래 맞춰 올리는 기능 소개. 패 식별 방식 언급은 없음 — [Number Web](https://number.bunshun.jp/articles/-/852737)
- 遊研堂 "Retile"(가칭): 패마다 액정이 달려 받은 그림을 표시, 자이로 센서로 쯔모·버림·눕힘·울기를 판단, 탁자 가장자리 카메라가 각 패의 QR을 읽음, 대국 기록 자동 생성. 듀플리케이트 마작 대회·이벤트용이며 판매 계획 없음, 제조 원가가 과제 — [DIME](https://dime.jp/genre/2177434/)
- 중국 方和: 2025년 "智旋机" 출시, 2026년 7월 1세대 "AI 음성 마작기" 양산 예정(음성으로 예비 모드·부정 방지 모드 전환 등). 자동 판독·계산 언급 없음 — [中华网](https://m.tech.china.com/hea/articles/20260611/202606111890829.html), [知乎](https://www.zhihu.com/tardis/jm/art/2049890046887584508)
- 미국 소매 Verzey 탁자는 "내장 센서로 정확한 패 인식"을 내세우나 방식 설명 없음(검증 불가 마케팅 문구), Alibaba 상품의 "AI 정렬" 문구도 근거 없음 — [Wayfair Verzey](https://www.wayfair.com/brand/bnd/verzey-b62113.html), [Alibaba](https://www.alibaba.com/product-introduction/Automatic-Mahjong-Table_60022954816.html)
- 카메라 인식·점수 계산은 대부분 휴대폰 앱으로 존재(사진 찍어 역·점수 계산) — [App Store "Mahjong AI"](https://apps.apple.com/app/id6758575182), [App Store "麻小番"](https://apps.apple.com/cn/app/%E9%BA%BB%E5%B0%8F%E7%95%AA-%E8%83%A1%E7%89%8C%E5%88%86%E6%9E%90/id1506620807)

### Inferences
- 30년 가까이 RFID 패 방식 특허가 나왔는데도 시판 패보 탁자가 없다는 것은, 패마다 칩을 넣는 원가·패 교체 비용·안테나 간섭(옆 자리 오인식)이 상용화를 막아 왔다는 뜻으로 읽힌다(중국 CN108992920A도 옆 자리 안테나 오인식을 카메라로 보완한다고 적음, 4절). 카메라 방식은 일반 패를 그대로 쓸 수 있다는 점이 차별점이 될 수 있다.
- "점수 표시 + 버튼 주고받기"는 이미 시판 기능이라 신규성 주장 대상이 아니다.

### Gaps
- AMOS가 IC태그 패보 특허(JP6985351B2)를 실제 제품화했는지는 확인 못 함(제조사 문의 창구는 사용자 메모에 있음).
- 대만·중국 스타트업의 카메라식 AI 탁자 실제 출시·판매 성과 자료는 찾지 못함.

## 4. 특허 지형

### Takeaway
기구(턴테이블 섞기·2단 쌓기·리프트·2세트 교대) 핵심 특허는 1970~80년대 일본 출원이 다수이며, 특허 존속기간(출원 후 20년) 기준으로 2006년 이전 출원분은 만료로 보인다. 지금 살아 있는 위험은 "패 인식·패보·자동 점수·정보 제공" 쪽 2015년 이후 일본·중국·한국 특허다. 확인한 살아 있는 특허는 모두 IC태그(RFID)·자이로 기반이고 카메라 단독 방식은 아니지만, 청구항 범위는 원문으로 따로 봐야 한다.

### Cited Findings
**기구 특허(만료 추정)**
- JPS61244384A·JPS61244385A「自動麻雀卓」(우선일 1985-04-22·23), JPS61272076A(1985-05-27), JPS62254788A「天蓋制御機構」(1986-04-26) — [Google Patents JPS61244384A](https://patents.google.com/patent/JPS61244384A/ja), [JPS61272076A](https://patents.google.com/patent/JPS61272076A/GUID-C5D7CC26-194C-43D0-91A1-9AE8C70A9BFF.html), [JPS62254788A](https://patents.google.com/patent/JPS62254788A/GUID-C5D7CC26-194C-43D0-91A1-9AE8C70A9BFF.html). 인용 문헌 출원인으로 岡田精密工業, 松村製作所 등이 보임(같은 검색 결과)
- JPS54110034A(1978 우선): 탁자 위 패 자동 섞기·정렬 — JP6985351B2 인용 목록 — [Google Patents JP6985351B2](https://patents.google.com/patent/JP6985351B2/en)
- JP2555498B2 배경 설명: 종래 자동탁은 천판 네 변에 2단 패를 놓는 승강 팔레트를 두고, 2세트를 써서 한 세트로 대국하는 동안 다른 세트를 배패대에 정렬·대기시킴 — [Google Patents JP2555498B2](https://patents.google.com/patent/JP2555498B2)
- JPH0430880A「全自動麻雀卓用配牌装置」(교반 반송 기구에서 온 패를 상하 2단으로 쌓아 네 변 대기대로 나눔), JP2961399B2·JP2912200B2(반송 유도로·턴테이블 섞기 개량) — [JPH0430880A](https://patents.google.com/patent/JPH0430880A), [JP2961399B2](https://patents.google.com/patent/JP2961399B2), [JP2912200B2](https://patents.google.com/patent/JP2912200B2)

**인식·자동 점수·패보 특허**
- JP3153988B2「麻雀卓の自動点数計算」 개인 출원(奥野俊典 외), 1996-12-19 출원. 패마다 무전원 비접촉 데이터 캐리어, 자리별 안테나로 산·버림·손패·울기 영역 판독, 화료 시 규칙으로 점수 계산·자리별 표시. 리치·론·주사위는 버튼. **2004년 연차료 미납 소멸** — [Google Patents](https://patents.google.com/patent/JP3153988B2/en)
- JP2008-142452A: 특수 ID 패 + 카드 리더로 패 움직임 기록·점수 계산(화료 버튼 필요) — JP6564681B2 배경 설명에서 언급 — [Google Patents JP6564681B2](https://patents.google.com/patent/JP6564681B2/en)
- JP6564681B2(개인 출원, 中嶋武史·井上俊夫, 우선 2015-07-27, 등록 2019-08-21, 구글 표시 Active·예상 만료 2035-10-26): 패가 아니라 **점봉 상자**의 무게나 점봉 IC태그로 자리별 점수를 읽고, 국 사이 점수 변화로 화료자·쯔모/론·방총자·유국을 추정, 울기 영역 압전 센서·리치봉 무게 센서, 자리별 USB 저장 — 같은 링크
- JP7170302B2(株式会社エースプロ, 발명자 小林正志, 출원 2018-02-28, 등록 2022-11-14, 구글 표시 Active·예상 만료 2038-02-28): 패마다 비접촉 IC칩, 매트 아래 안테나로 판독, 모두에게 보이는 패만 골라 특정 플레이어에게 대기패·추천 수·위험패 등 정보를 디스플레이나 개인 단말로 제공, 앞면 판정은 광센서 또는 자이로, 여러 탁자를 서버로 연결해 점수 집계 — [Google Patents](https://patents.google.com/patent/JP7170302B2/en)
- **JP6985351B2(TAIYO CHEMICALS = AMOS 제조사 大洋化学, 발명자 古田晃基·美馬春彦, 출원 2019-09-30, 등록 결정 2021-11, 구글 표시 Active·예상 만료 2039-09-30)**: 자석·안테나·IC칩 내장 패, 턴테이블·컨베이어 통과 시 1차 판독(산 쌓기·배패 정보), 손패·버림·울기 영역 2~4차 판독부, 주사위 스위치 입력으로 친 판정과 도라 표시패 도출, 리치봉 감지(누가 언제 리치), 이를 합쳐 패보(점수 기록) 생성 — [Google Patents](https://patents.google.com/patent/JP6985351B2/en). 같은 페이지 유사 문헌: JP3802401B2(점수 계산 시스템·마작탁), JP2010-253015A, JP2013-146294A(자동탁·보조 정보 프로그램), CN107297071B, CN111790141B
- CN108992920A「智能麻将机」(成都博宇科技, 출원 2018-10-10): 패 RFID + 상부 카메라로 앞면 패·산 순서 인식, 둘을 대조해 옆 자리 안테나 오인식 방지, 치·펑·깡 기록·점수, 부정 감지, 여러 탁자에 같은 산 동기화. **2019-11 공개 후 취하 간주(Withdrawn)**. 다만 같은 우선권의 CN110478890A(2019-09 출원)가 있어 그 상태는 별도 확인 필요 — [Google Patents](https://patents.google.com/patent/CN108992920A/en)
- 그 밖에 JP7170302B2를 인용한 CN112016479B(重庆五诶科技 "棋牌游戏辅助系统", 우선 2020-08-31), CN112791412A(세부 미확인) — [Google Patents JP7170302B2](https://patents.google.com/patent/JP7170302B2/en)
- 미국: "gaming table and gaming system"(US 11,684,845) — 마작을 주 예시로 인식 영역·촬상 장치를 둔 게임 테이블에서 화료·패배·점수 등 게임 데이터를 추적한다고 검색 요약에 나옴(원문 미열람, 출원인 미확인) — [USPTO PDF](https://image-ppubs.uspto.gov/dirsearch-public/print/downloadPdf/11684845); "System and method for calculating values in tile games"(US 9,138,636 / 9,764,222, 원문 미열람) — [USPTO 9138636](https://image-ppubs.uspto.gov/dirsearch-public/print/downloadPdf/9138636), [USPTO 9764222](https://image-ppubs.uspto.gov/dirsearch-public/print/downloadPdf/9764222)
- 인접 분야: 카지노 Pai Gow 패 RFID 실시간 추적 US 9,299,222(Fortis LLC, 마작 언급 없음) — [Google Patents](https://patents.google.com/patent/US9299222); 카메라 + RFID 테이블 감시 US 7,719,424(IGT) — [Google Patents](https://patents.google.com/patent/US7719424)

**한국**
- KR102358201B1「마작 플레이 시스템」((주)셀빅, 발명자 이상노·동창환, 출원 2020-02-20, 등록 2022-02-07, 구글 표시 Active·5년차 연차료 납부·예상 만료 2040-02-20, 중국 패밀리 CN111790141B): 화면을 띄우는 플레이 테이블 + 신호를 받아 패 그림을 표시하는 **전자 마작패** + 테이블 상부 뎁스(적외선) 센서로 손 터치 동작 검출 + 제어 모듈. 종속항에 V·U자 홈 패 자리, 무선충전, 자이로·자기 위치 검출, HMD, 원격 다중 접속. 카메라로 실물 패를 읽는 방식은 아님 — [Google Patents](https://patents.google.com/patent/KR102358201B1/ko)
- 그 인용 목록의 한국 마작 특허는 온라인 마작(NHN 2006, 엔씨소프트 2010, CJ인터넷 2011)과 KR20110024738A「마작 게임의 패정보 출력장치」(동창환, 2011) — 같은 링크

### Inferences
- 기구: 1970~80년대 일본 출원은 20년 존속기간상 모두 만료로 보이므로 "턴테이블 섞기 + 자석 뒤집기 + 2단 쌓기 + 리프트 + 2세트 교대"라는 기본 구조 자체는 자유롭게 쓸 수 있을 가능성이 높다. 다만 중국·일본 제조사의 최근 개량(실용신안 포함)은 개별 구조마다 남아 있을 수 있으므로 구체 기구를 그대로 베끼면 위험이 남는다.
- 인식·패보: 살아 있는 주요 특허(JP6985351B2·JP7170302B2·KR102358201B1)는 각각 "IC태그 패 + 여러 판독부 + 주사위·리치봉 입력으로 패보 생성", "IC칩 패 + 보이는 패만 골라 개인 정보 제공", "전자 패 + 뎁스 센서 터치"가 핵심이다. 일반 패를 카메라로 읽는 방식은 문면상 다르지만, 청구항이 "패 식별 정보 판독부"처럼 넓게 쓰였다면 카메라도 걸릴 수 있으니 독립항 원문 확인이 필요하다. 특히 JP7170302B2의 "보이는 패 기반 대기패·위험패 표시"와 JP6985351B2의 "리치봉 감지·도라 도출로 패보 생성"은 좌석 디스플레이 기능 기획과 겹칠 수 있다.
- 이 특허들은 일본·한국 등록이다. 한국에서 제작·판매만 한다면 한국 등록 특허(KR102358201B1 등)가 직접 대상이고, 일본 특허는 일본 판매·수출 시 문제가 된다(속지주의). JP 특허의 한국 패밀리가 있는지는 확인하지 못했다.
- 반대로 사용자 쪽 카메라 판독·패보 복원 방식은 출원 가치가 있을 수 있다(지원사업 성과물로 특허 출원을 요구하는 경우가 많음 — 이 부분은 일반 관행이며 이번 조사에서 근거를 찾지 않음).

### Gaps
- KIPRIS에서 "마작", "麻雀", "마작탁", "자동 마작" 키워드로 한국 등록·출원 전체를 직접 검색하지 못했다(이번 검색에서 잡힌 한국 마작 하드웨어 특허는 셀빅 1건뿐).
- 중국 CNIPA의 자동 마작기 실용신안(제조사 개량 특허)은 양이 매우 많을 것으로 보이나 목록·상태를 확인하지 못했다.
- 최초 전자동 마작탁 발명자·최초 특허 번호(1970년대)는 확인하지 못했다.
- 미국 US 11,684,845의 출원인·청구항, JP6985351B2·JP7170302B2의 독립항 원문과 한국·중국 패밀리 여부, CN110478890A 현재 상태는 미확인.
- 모든 "Active/Expired" 상태는 Google Patents 추정값이며 J-PlatPat·KIPRIS 원부 확인 전이다.
