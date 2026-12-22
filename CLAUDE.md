# 경제레이더 · 민홍 (EI 대시보드)

거시 경제지표 차트 사이트. 지표 하나 고르면 시계열 차트 + 이동평균 + 통계박스가 뜬다.

**배포:** GitHub Pages `hong2qqu-oss/-` → `dashboard.html`

---

## ⚠️ 제일 먼저 알아야 할 것 3가지

### 1. `index.html` 고쳤으면 `dashboard.html`로 반드시 복사

배포되는 파일은 `dashboard.html`이고, 작업하는 파일은 `index.html`이다. 둘은 **바이트 단위로 같아야** 한다.

```bash
cp index.html dashboard.html
```

PowerShell이면 `Copy-Item index.html dashboard.html -Force`.
이거 빼먹으면 "고쳤는데 사이트에 반영이 안 된다"가 된다. 매번 한다.

### 2. 빌드 시스템이 없다

`index.html` **한 파일**이 전부다. HTML + CSS + JS 약 2,300줄. npm도 번들러도 없다.
외부 의존성은 CDN 3개(Chart.js, chartjs-plugin-zoom, date-fns 어댑터)뿐.
그냥 파일 열어서 고치면 된다.

### 3. 서버가 없다 = 데이터는 브라우저가 직접 가져온다

백엔드가 없어서 모든 데이터를 브라우저에서 fetch한다. 그래서 **CORS가 항상 걸림돌**이다.
`https://corsproxy.io/?` 프록시를 경유하는 게 기본 패턴이고, 그게 막히는 소스는
파이썬으로 긁어서 JSON을 커밋해두고 동일출처로 읽는다(아래 참조).

---

## 로컬에서 띄우기

`file://`로 열면 JSON fetch가 CORS로 막힌다. 반드시 HTTP로:

```bash
python -m http.server 3000
```

그리고 `http://localhost:3000/index.html`.
(`.claude/launch.json`에 "EI Dashboard"로 등록돼 있음)

**FRED API 키는 localStorage에 있다.** 새 브라우저/시크릿창에서 열면 키가 없어서
FRED 지표가 전부 "API 키가 없습니다" 에러를 낸다. 코드 버그가 아니다.
우측 상단 ⚙ 버튼으로 입력한다. (키는 코드에 하드코딩하지 말 것)

---

## 데이터 소스

| `source` | 함수 | 출처 | 비고 |
|---|---|---|---|
| *(없음)* | `fetchFRED(id, freq)` | FRED | 기본값. **API 키 필요.** 원천이 BLS/BEA라 Investing과 수치 일치 |
| `price` | `fetchYahooWeekly(yf)` | Yahoo | 주식/ETF/지수/선물 가격 |
| `ratio` | `fetchRatio(yf, yfDenom)` | Yahoo | 두 티커 비율 (예: MTUM/SPY) |
| `cnn` | `fetchCNN(cnnKey)` | CNN Fear&Greed | **1년치만 줌.** localStorage에 누적 머지해서 점점 길어짐 |
| `cot` | `fetchCOT(cotName)` | CFTC | 선물 순포지션. 주간 |
| `tsa` | `fetchTSA()` | TSA + Wayback | 공항 검색대 인원 |
| `jpreal` | `fetchJPReal(jpField)` | `jp_real.json` | 일본 10년 실질금리/명목/BEI. 스크래퍼 산출물 |
| `spread` | `fetchUSJPRealSpread()` | FRED + `jp_real.json` | 미-일 실질금리차 |
| *(수급탭)* | `supply_data.json` | 키움 + KRX | 코스피 수급. 스크래퍼 산출물 |

### 파이썬 스크래퍼 (CORS로 못 뚫는 소스용)

| 스크립트 | 산출물 | 실행 |
|---|---|---|
| `fetch_supply.py` | `supply_data.json` | `python fetch_supply.py --push` |
| `fetch_jp_real.py` | `jp_real.json` | `python fetch_jp_real.py --push` |
| `fetch_jp_real_backfill.py` | `jp_real.json` (과거분) | **1회성.** 이미 실행됨 |

`--push`는 git add/commit/push까지 한다. 산출 JSON은 **커밋해야** 사이트가 읽는다.
두 갱신 스크립트는 **작업 스케줄러에 등록돼 있어 매일 자동 실행**된다(수급 21:21, 일본금리 21:40).
데이터가 안 바뀌면 커밋을 건너뛰므로 빈 커밋은 쌓이지 않는다.

### 일본 실질금리 히스토리가 2016-12부터인 이유

JBTS BEI 페이지는 **최근 약 3년만 보여주는 롤링 윈도우**다. 그래서 Wayback 스냅샷
하나하나에 그 시점 기준 과거 3년치가 통째로 들어있고, 이걸 겹쳐 붙여 2016-12까지 늘렸다
(`fetch_jp_real_backfill.py`, 2,339일).

그 이전 스냅샷은 구 사이트의 다른 포맷(`_graph/js/graph_bei.js`)인데 **검증에서 탈락시켰다**:

- 2013년: 재무성 공식 명목금리와 상관계수 **-0.03** (사실상 무관)
- 2009~2012년: 편차가 -0.21 → -0.51%p로 계속 커짐 (정의 차이로 설명 안 됨)
- 구 포맷은 필드명도 뒤바뀌어 있음 (`BEI:` 키에 실질금리가 들어있음)

**다시 시도하지 마라.** 이미 확인하고 버린 것이다.

---

## 탭 구조

`currentCountry` 값으로 사이드바를 필터링한다. 지표의 `country` 필드가 이 값과 매칭된다.

`US` / `KR` / `JP` / `SENTI`(📐센티먼트) / `COT`(📊) / `SUPPLY`(💹수급, 별도 패널) / `EU`(미구현·비활성)

이 외에 **📋 보고서 탭**이 있다 — `reports/*.md`를 렌더하고 목록은 `reports/index.json`.

### 🧭 미국 경제 상황 (2026-11-03, `source:'situation'`, 사이드바 미국 지도 바로 아래)

지도 가운데 '미국 경제' 박스를 눌러도 들어온다. 화면 3개 — ① 경제 대시보드(과거 케이스 조사 PCE 대시보드 방식: 보조축·커브 국면 띠·고용/PMI 띠·QE 리본·＋지표 추가) ② 채권시장 × FOMC(2년·10년 괴리율 + 폴리마켓 실시간 확률 + 자동 요약 + 과거 같은 상황 표) ③ PMI 예측(ISM 세부지표 / 경기선행지수·화물·리치먼드 / 핵심 자본재·페덱스·러셀 2000, σ 단위). 코드는 `index.html` 의 `sit*` 함수·`SitChart`·`SitGroup`.

- **사용자 규칙: 모든 점은 '발표일'에 찍는다 · 값은 최신 수정치 · 수정 전 값은 클릭할 때만.** 발표일·수정 이력은 `reports/data/rel/<ID>.csv`(관측,첫 발표일,첫 발표치,e=추정) · `reports/data/vint/<ID>.csv`(관측,적용 시작일,값 — 주요 17종만) ← `reports/fetch_vintages.py`. 이 PC·에이전트는 ALFRED 웹 다운로드 양식(키 불필요, **User-Agent 를 바꾸면 ALFRED 가 응답을 안 줌**), GitHub 미러는 FRED API(`--backend api --changed`). FRED 밖 자료는 발표 규칙(ISM = 다음 달 첫 영업일, 리치먼드 = 그달 넷째 화요일, 컨퍼런스보드 = 마지막 화요일, 시세 = 그날).
- 경기 국면 요약·메모는 미국 지도와 **같은 저장 칸**(`fmLabels_v1`·`fmMemo_v1`, `fmEditCenterSummary`)을 쓴다. 보기 설정은 `sitView_v1`.
- 폴리마켓은 `gamma-api.polymarket.com`(CORS 허용) 직결, '연준 금리' 태그의 `Fed Decision in …` 이벤트(주소 꼬리가 무작위라 태그로 찾음). 칼시는 브라우저 요청을 403 으로 막음.
- 페덱스·러셀 2000 일간 = `yahoo_FDX_d.csv`·`yahoo_RUT_d.csv`(미러의 'Yahoo daily' 단계, `range=max` 는 일간을 띄엄띄엄 줘서 `period1/period2`).

---

## 📋 보고서 에이전트 (무인 자동화)

발표일마다 미국 지표 해부 보고서를 자동 작성하는 시스템. 부품:

- **교본** `reports/CHECKLIST.md` — 지표별 전수 해부 골조. 보고서 품질 기준은 여기가 정본
- **상태** `reports/state.json` — 지표별 마지막 보고 데이터월. 미러 CSV의 최신 관측월과 비교해 신규 발표를 감지
- **데이터** `reports/data/*.csv` — GitHub Actions(fred-mirror, 평일 23:05 KST)가 FRED를 미러. 에이전트는 외부망 불필요
  - ⏰ **예약은 23:05 인데 실제로는 다음 날 아침에 돈다** (2026-11-29 실행 기록으로 확인) — 깃허브가 예약 실행을 늦게 시작한다: 예정보다 늦은 시간 중간값이 8월 0.7 → 9월 3.9 → 10월 5.3 → 11월 8.0시간(11월 실제 시작 = 한국시간 05:46~10:36). 그래서 보고서 대상이 아닌 시리즈는 발표 다음 날 아침에야 사이트에 들어온다(보고서 대상은 에이전트가 발표 직후 `refresh_data.py --tag` 로 올림). 확인: `https://api.github.com/repos/hong2qqu-oss/-/actions/workflows/fred-mirror.yml/runs` 의 `run_started_at`. "미러가 23:05 에 돈다"고 사용자에게 말하지 말 것
  - 미러가 끝난 시각 = `reports/data/mirror_time.txt`(UTC) → 경제 상황 탭 머리에 한국시간으로 보임. **`reports/data` 에 밑줄(`_`)로 시작하는 이름을 쓰면 GitHub Pages 가 내주지 않는다(404)** — 옛 이름 `_mirror_time.txt` 는 로컬 미리보기에선 보이고 배포본에선 늘 비어 있었다(11-03~11-29). 사이트가 읽는 파일은 밑줄로 시작하지 않게. `rel/_manifest.json` 은 스크립트만 읽으므로 괜찮음
- **FRED 밖 서베이** `reports/fetch_surveys.py` (2026-10-28) — ISM 제조업(`ISMM_*`, PR Newswire 보도자료 표)·컨퍼런스보드 소비자신뢰(`CB_*`, 보도자료 본문)·리치먼드 연은(`RICH_*`, 연은 공개 엑셀)을 같은 CSV 형식으로. 에이전트가 매 실행 `all`로 부른다. **PR Newswire는 파이썬 urllib 기본 요청을 403으로 막고 curl은 받아줘서 curl 서브프로세스로 받는다**(브라우저 흉내 UA는 쓰지 말 것). 검산 실패 시 그 달은 안 쓴다. 원문은 `.claude/src_cache/`(로컬). 과거 이력은 `--backfill`(ISM 2022-02~, CB 2024-05~, 이미 실행됨)
- **ISM 보고서 필수 관점 7가지** (2026-12-02 사용자 지시: "ISM PMI 이런 관점 꼭 챙겨서 앞으로 보고서 업데이트해줘, 잊지말고") — 정본은 `reports/CHECKLIST.md` ISM 절의 「★ 필수 관점 7가지」, 숫자는 `python reports/ism_views.py`(50 기준 연속 개월 · 납기를 뺀 대체 지수 · 신규주문−재고/−생산 · 고용지수↔제조업 고용), 에이전트 지침(`.claude/report_agent_prompt.txt` 5단계)에도 박혀 있다. PMI 기여 분해만으로 "질적 후퇴"라고 쓰지 말 것(11월분 첫 판의 실수). 시장 예상·S&P 글로벌·증권사 견해는 에이전트가 웹 검색을 못 해 **사용자가 붙여 줄 때만** 출처를 달아 넣는다 — 지어내지 말 것
- **FOMC 보고서는 2단계 — 문답 녹취를 기다리지 않는다** (2026-12-10 사용자 질책: 성명 5시간 뒤 "어제 FOMC도 안오는데 뭐하자는거야"; 11-01 에도 나흘 늦어 질책) — 성명이 감지되면 그 실행에서 바로 성명문·이행 노트·경제전망·모두발언으로 쓰고(`state.FOMC`), 연준이 문답 포함 녹취를 올리면 `fetch_fomc.py check` 가 `FOMC_PC_READY` 를 내어 같은 보고서에 문답 표·전문 번역을 보강한다(`state.FOMC_PC`). "자료가 다 모일 때까지 보고서를 미루는" 규칙을 다시 만들지 말 것 — 있는 것으로 먼저 내고 보강한다(일본은행도 같은 방식). 성명은 한국시간 새벽 4시라 PC 가 꺼져 있으면 켜질 때 쓴다
- **실행기** `.claude/run_report.ps1` — 작업 스케줄러 "EI 보고서 에이전트"(평일 21:45·22:35·23:40)가 호출, `claude -p` 헤드리스로 작성→커밋→푸시
- **데이터 갱신·신규 발표 감지는 `reports/refresh_data.py` 한 곳에서 (2026-11-14~)** — 에이전트(2단계·`--tag <태그>`)와 텔레그램 할일봇 감시(`--detect`)가 같이 쓴다. **고용·CPI·PPI 는 노동부(BLS) 공개 API 에서 발표 시각에 바로 받는다**(키 불필요, 미등록 한도 하루 25회 → 일정표상 발표가 지났고 새 달이 아직 없을 때만 부르고 20회에서 멈춤, `.claude/bls_quota.json`). 이유: FRED 는 BLS 자료를 45분~2시간 넘게 늦게 올린다 — 2026-11-06 고용 00:43, 11-13 PPI 00:20 반영이라 22:35·23:40 실행이 '신규 없음'이었고 그 뒤 PC 가 꺼져 두 번 다 보고서가 다음 날로 밀렸다. FRED 이름 ↔ BLS 번호 대응 99종은 `--verify` 로 최근 3년 값이 같은지 검산했다(대응을 고치면 다시 돌릴 것 — `AWHI` 는 …034, …016 이 아님). 그 밖의 지표는 FRED(캐시 우회 `&_=시각`). **어느 원천이든 더 옛 자료로 덮어쓰지 않는다** — 미러 워크플로도 같은 가드(FRED 가 저장소보다 옛것이면 유지). fredgraph 를 curl 로 직접 받아 덮어쓰지 말 것. 실제 지연은 `.claude/release_lag.log` 에 쌓인다
- **FRED 가 이 PC 를 막을 때가 있다 (2026-12-19 09:52 ~ 12-22 01:20, `fredgraph.csv` 가 403 — 아카마이 차단)** — 그 사흘 동안 봇 감지(`--detect`)가 5분 시간 초과로 330번 실패했는데 텔레그램엔 아무 말도 안 갔고, 실패할 때마다 6분 간격으로 시리즈 12개를 3번씩 또 두드렸다(마침 발표가 없던 기간이라 놓친 보고서는 없음, PC 를 7시간 껐다 켜니 풀림). 12-22~: `refresh_data.py` 는 403·429 를 한 번 보거나 연달아 2개를 못 받으면 그 실행에선 FRED 를 더 부르지 않고 `FRED_DOWN <사유>` 줄을 낸다 → 봇(`detect_health`)이 10분 간격으로만 다시 보고, 40분 넘게 안 되면 텔레그램 경고(하루 한 번)·풀리면 한 번 알림. `FRED_DOWN` 이 보이면 FRED 로만 받는 지표(실업청구·소매·내구재·GDP·PCE·가동률·주택)는 감지가 안 되는 상태다 — 재시도 횟수를 다시 늘리지 말 것. **감지 스크립트를 시험할 땐 `write_csv` 를 막을 것** (12-22 가짜 응답 시험이 `reports/data` 11개 파일의 첫 줄을 지워 `git checkout` 으로 되돌림).
- **텔레그램 할일봇(`Trading/todo-bot/econ_alerts.py`)이 에이전트를 깨운다** — `reports/data/release_calendar.json`(← `reports/release_calendar.py`, 봇이 매일 06:20 갱신)의 발표 시각에 알림을 보내고, 발표 1·3·5·8·12·17·25·35·45·60분 뒤(그 지표만) + 30분마다·봇이 뜬 직후(전체) `refresh_data.py --detect` 를 돌려 `reports/state.json` 보다 새 관측이 보이면 `schtasks /run` 으로 에이전트를 돌린다(주말·새벽 포함, 에이전트가 도는 중이면 기다림, 같은 자료로 4번 돌려도 보고서가 없으면 텔레그램 경고). FRED·BLS 밖 지표(ISM·컨퍼런스보드·리치먼드·캐스·FOMC·일본은행·한국은행)는 발표 20·100분 뒤 두 번. 보고서가 사이트에 올라가면 제목 + `dashboard.html?report=파일` 링크를, 에이전트가 실패하면 경고를 보낸다. `state.json` 은 에이전트가 BOM 붙여 저장할 때가 있어 읽을 땐 utf-8-sig. **PC 가 꺼져 있으면 아무것도 못 돈다** — 켜지면 봇이 바로 훑어서 밀린 보고서를 쓴다
- **로그** `.claude/report_agent.log`

**보고서가 안 올라오면 제일 먼저 로그를 봐라.** 2026-08-17~28에 열 번 연속 exit 255로
전패한 적이 있는데 원인은 **Claude CLI OAuth 만료**였다("Failed to authenticate" — 헤드리스는
로그인을 못 하므로 사용자가 터미널에서 `claude`를 열어 재로그인해야 풀린다).
스케줄러의 result=0은 ps1 껍데기 종료코드일 뿐이니 믿지 마라.

**로그인은 정해진 날 끝난다 — 쓰는 동안 늘어나지 않는다 (2026-11-29 확인).** `claude auth status --text` 의
`Sign-in ends: between A and B` 가 그 날짜다(11/4 에 로그인한 것이 11/30~12/3 종료 = 4주쯤). 11/3~4 의 10월 ISM 누락이
바로 이것이었고, 다음 만료 경고가 11/25 부터 `claude -p` 출력에 찍히고 있었는데 '완료' 때의 출력 머리에만 섞여서 아무도 못 봤다.
지금은 `run_report.ps1` 이 매 실행마다 `! 로그인 만료 예고 A~B` 줄을 따로 남기고, 할일봇(`econ_alerts.py` `login_notice`)이
텔레그램으로 미리 알린다(기간마다 처음 한 번 + 이르면 내일일 때 한 번 — 그 이상은 안 보냄). 만료 뒤 CLI 문구
"Login reached its time limit"·"Login expired" 도 `인증 만료`로 분류한다. **풀 수 있는 건 사용자뿐**(터미널에서
`claude auth login`) — 경고를 보면 그 자리에서 사용자에게 알릴 것. 무인 작업용 1년 토큰(`claude setup-token` →
`CLAUDE_CODE_OAUTH_TOKEN`)도 있지만 토큰을 어디 둘지는 사용자가 정할 일이라 아직 안 쓴다.

**같은 증상의 다른 원인 두 가지 (2026-10-05):**
- **CLI 실행 파일 경로 깨짐** — 데스크톱 앱이 Claude Code를 업데이트하면서 설치 구조가 `claude-code\버전\해시\claude.exe`로 바뀌어 `claude.cmd`가 깨졌다(로그: "내부 또는 외부 명령이 아님"). 지금 `run_report.ps1`은 최신 `claude.exe`를 재귀로 직접 찾는다.
- **한글 지침이 '?'로 깨져 전달** — Windows PowerShell 5.1은 외부 프로그램에 파이프할 때 기본 ASCII로 인코딩한다. 8월 말부터 10/5까지 에이전트는 프롬프트의 한글을 전혀 못 받고 경로·명령어만 보고 일했다(교본 파일은 직접 읽어서 무사). `run_report.ps1`에서 `$OutputEncoding`·`[Console]::OutputEncoding`을 UTF-8로 설정해 고침. 프롬프트 전달 방식을 바꿀 땐 이 설정을 지우지 말 것.

밀린 보고서를 세션에서 수동 보충할 때: 보고서 .md 작성 → `index.json` 맨 앞에 항목 추가 →
`state.json` 갱신 → 커밋. 파일명은 `YYYY-MM-DD_태그.md` (날짜 = **발표일**, 작성일 아님).
숫자는 반드시 `reports/data/*.csv`와 교차검증하고, 직전 같은 태그 보고서와 판정 연속성을 유지하라.

---

## 지표 하나 추가하는 법 (제일 흔한 작업)

`INDICATORS` 배열(파일 상단, 700줄 근처)에 객체 하나 넣으면 끝이다.
사이드바 등록·차트·이동평균·줌은 전부 자동으로 붙는다.

**FRED 지표라면 이 한 줄이 전부:**

```js
{ id:'DGS5', name:'5년물 국채금리', unit:'%', category:'금리 & 스프레드', country:'US', freq:'w', noStats:true },
```

**Yahoo 가격이라면:**

```js
{ id:'SENTI_HYG', name:'HYG (하이일드 ETF)', unit:'$', category:'신용 / CREDIT',
  country:'SENTI', source:'price', yf:'HYG', lineRaw:true },
```

### 필드 의미

| 필드 | 뜻 |
|---|---|
| `id` | FRED 시리즈 ID (FRED 소스일 때) 또는 임의 고유키 |
| `category` | 사이드바 그룹 헤더. 같은 문자열끼리 묶인다 |
| `country` | 어느 탭에 나올지 |
| `source` | 위 표 참조. 생략하면 FRED |
| `transform:'yoy'` | 지수 레벨 → 전년동기비로 변환해서 표시 |
| `freq:'w'` \| `'m'` | FRED에서 주간/월간으로 집계해 받음(일간 데이터 축소용) |
| `diffMode:true` | MoM 대신 절대 증감으로 (비농업고용용) |
| `noStats:true` | YoY/MoM 통계박스 숨김 (금리·비율처럼 무의미한 지표) |
| `lineRaw:true` | 막대 대신 라인으로 |
| `refLines:[{y,color,label}]` | 수평 기준선 (풋콜 0.7/1.0 같은) |

### 새로운 종류의 소스를 추가할 때

1. `fetchXxx()` 작성 → `[{x:'YYYY-MM-DD', y:숫자}, ...]` 반환
2. `LINE_SOURCES` 맵에 등록 → 라인 차트로 그려지고 **오버레이도 자동 지원**
3. `SOURCE_LABEL` 맵에 출처 이름 추가 (차트 부제목에 표시됨)

---

## 밟으면 아픈 지뢰들 (전부 실제로 밟아봄)

**시계열은 반드시 날짜 정렬 + 중복 제거.**
COT는 CFTC 응답이 순서가 뒤섞여 오고, 일본 JBTS는 원본 HTML에 같은 날짜가
두 번 들어있었다(2026/05 18건). 안 걸러내면 차트가 톱니/계단으로 망가진다.

**CORS 프록시는 아무 데나 안 통한다.**
`bb.jbts.co.jp`는 corsproxy.io(403), allorigins(520), codetabs(522) 전부 막혔다.
새 소스 붙이기 전에 프록시로 실제 받아지는지 **먼저** 확인하고, 막히면 파이썬 스크래퍼 패턴으로 간다.

**FRED 시리즈 고를 때 Investing 수치와 맞는지 확인.**
PPI는 `PPIACO`(All Commodities)가 아니라 `PPIFIS`(Final Demand)여야 일반적으로 말하는 PPI와 맞는다.

**서로 다른 시장의 일간 시계열을 뺄 땐 `spreadAsOf()`를 쓴다.**
미국·일본은 휴장일이 다르다. 그냥 인덱스로 빼면 날짜가 어긋난다.
그리고 한쪽 데이터가 끊긴 뒤 마지막 값이 옆으로 끌려가 **가짜 스프레드**가 그려지지 않도록
staleness 가드(기본 7일)가 들어있다. 건드리지 말 것.

**윈도우 콘솔은 cp949라 `✓` 같은 문자에서 죽는다.**
파이썬 스크립트 상단에 `sys.stdout.reconfigure(encoding="utf-8")` 넣어둘 것.

**KRX 조회는 반드시 `https://`.**
KRX는 `JSESSIONID`에 **Secure 플래그**를 붙인다. `http://`로 조회하면 세션 쿠키가 아예 실리지
않아 서버가 익명으로 보고 **전부 `400 LOGOUT`**을 뱉고, 게다가 그 평문 응답이 새 익명
JSESSIONID를 내려보내 **인증 쿠키까지 덮어쓴다**. 2026-09-17에 파생 4종이 통째로 멈춘 원인.
헷갈리는 이유는 **로그인은 CD001로 성공하고 페이지도 로그인 상태로 열린다**는 것 — 조회만
죽어서 세션 문제로 안 보인다. 진단할 땐 `s.cookies` 의 `secure` 플래그와, 요청에 실제로
`Cookie: JSESSIONID`가 실렸는지(`r.request.headers`)를 먼저 확인할 것.

**KRX 로그인이 `CD010 패스워드 변경 필요`를 내면 비번이 틀린 게 아니다.**
틀리면 `CD006 패스워드 불일치`가 온다. CD010은 "비번은 맞는데 변경해야 통과"라는 뜻이고,
**네이버 SNS 연동 로그인은 이 관문을 안 거치므로 멀쩡히 들어가진다**(그래서 더 헷갈린다).
KRX 화면의 "나중에" 버튼이 호출하는 `/contents/MDC/COMS/client/postponePasswordChange.cmd`
로 연기할 수 있지만 임시방편이다. 근본 해결은 비번 변경 + 레지스트리 `KRX_PW` 갱신.

**JSON 산출물은 데이터가 바뀔 때만 써라.**
`updated` 타임스탬프만 갱신해도 git은 변경으로 보고 매일 빈 커밋을 만든다.
`fetch_jp_real.py`는 `days` 배열을 기존 파일과 비교해 같으면 파일을 아예 안 쓴다.

**데이터 검증용 정답지: 재무성 국채금리 전체 히스토리**
`https://www.mof.go.jp/jgbs/reference/interest_rate/data/jgbcm_all.csv`
1974년~현재, 일별, 1~40년 명목, cp932 인코딩, 화력(和暦) 날짜(S/H/R + 년.월.일).
일본 금리 데이터를 새로 붙일 때 **반드시 이걸로 대조**하고, JGB 영업일 캘린더로도 쓸 수 있다.

주의: JBTS 명목은 **10년 벤치마크 종목**의 복리이율이고 재무성 `10年`은 **보간된
constant maturity**다. 그래서 JBTS가 체계적으로 약 **-0.04~-0.07%p 낮게** 나오는 게 정상이다.
검증할 때 '편차의 절대값'이 아니라 **상관계수(0.999)와 편차의 안정성(표준편차 0.03%p)**으로
판정해야 한다. 이 기준이 `fetch_jp_real_backfill.py`의 `verify()`에 내장돼 있다.

**`BEI = 명목 − 실질` 항등식은 실질↔BEI 뒤바뀜을 못 잡는다.**
둘을 맞바꿔도 항등식이 그대로 성립하기 때문이다. 라벨이 맞는지는 경제 사실로 판별해야 한다
(예: 디플레기의 BEI는 음수여야 하고, 그때 실질금리는 명목보다 높다).

**`.claude/`, `_*.py`, `*.log`는 gitignore 대상.** 커밋 안 된다.

---

## 알려진 한계 / 막힌 것

- **일본 실질금리는 2016-12부터**(그 이전은 위 "히스토리" 절 참조), 그리고 원본이 월 단위로
  갱신돼 **약 1개월 지연**된다. 따라서 미-일 실질금리차도 같은 제약을 받는다.
- **풋콜 장기 히스토리**: CBOE 유료. CNN 1년치 + localStorage 누적이 유일한 공짜 방법.
  브라우저별로 쌓이므로 기기 간 공유 안 됨.
- **원화/코스피/JGB COT 없음**: CFTC는 미국 시장만. KRX/JPX 별도 소스 필요.
- **ISM 제조업 PMI**: ISM 원계열(NAPM)은 FRED에서 2019년 삭제. 대신 OECD 경유 `BSCICP02USM460S`를 `PMI = 50 + 값/2`로 환산(`source:'fredlin'`, 2026-10-02 추가, ISM 공표치와 일치). OECD 갱신이 매달 중순이라 ISM 발표보다 약 2주 늦다. 서비스 PMI는 무료 원천 없음.
- **한국 기준금리**: 한국은행 ECOS API 키 필요 (미발급).
- **일본 CPI/PPI가 2021~22에서 끊김**: e-Stat API 키 필요 (미발급).
- **EU 탭 미구현**: ECB API 붙이면 됨.

---

## 배포

```bash
cp index.html dashboard.html
git add -A && git commit -m "설명" && git push
```

GitHub Pages가 `dashboard.html`을 서빙한다.
**지표 데이터 자체는 사이트가 열릴 때마다 실시간으로 받아오므로 재배포가 필요 없다.**
재배포가 필요한 건 코드를 고쳤을 때, 그리고 스크래퍼 JSON(`supply_data.json`,
`jp_real.json`)을 갱신했을 때뿐이다.
