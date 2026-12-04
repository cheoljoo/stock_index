# 📊 Stock Index Dashboard

주식 투자에 필요한 다양한 지표를 매일 자동 수집하고, 수치와 그래프로 보여주는 오픈소스 대시보드.

## 데이터 저장소: market-data-hub

주식 관련 수치는 이 저장소가 아니라 **공용 DB `~/market-data-hub/data/hub.db`** 에 있습니다. 실행하려면 [market-data-hub](https://github.com/cheoljoo/market-data-hub)(비공개)를 `~/market-data-hub` 에 clone 해야 합니다 (다른 위치면 `MARKET_DATA_HUB_DIR`).

| 자료 | 받는 곳 | 저장 (hub 의 source) |
|---|---|---|
| 야후 지수·환율·선물, 주식·ETF | **hub** | `yahoo_index`, `yahoo` |
| FRED, 한국은행 ECOS | **hub** (`ECOS_API_KEY` 필요, FRED 는 키 불필요) | `fred`, `ecos` |
| ROIC, EPS 추정치, 삼성 전 기간 시세·배당 | **hub** | `yahoo_roic`, `yahoo_eps`, `yahoo_history` |
| KRX Open API 전종목 일별 시세·종목명 | **hub** (`KRX_OPENAPI_KEY` 필요, 호출 간격·하루 상한 포함) | `krx_openapi` |
| CoinGecko 코인 가격 | **hub** | `coingecko` |
| pykrx 로 받는 KRX 수급·지분율·공매도·PER·시세 | 이 저장소 (모든 요청이 hub 의 KRX 공용 관문을 지남) | `stock_index`, `pykrx` |
| 국민연금 자산배분 | 이 저장소 (매 수집마다 새로 받음) | `stock_index` |

hub 를 거치지 않고 직접 접속하는 것: 국민연금(기금운용본부·공공데이터포털), ROIC 화면의 S&P500 목록(Wikipedia), pykrx 가 수정주가를 네이버 금융에서 받는 경우.

**이미 받은 값이 있을 때**

| 자료 | 다시 받는 기준 |
|---|---|
| KRX Open API 일별 시세 / 종목명 | 저장된 날짜는 다시 받지 않음 / 7일 |
| KRX 웹 (pykrx) | 없는 구간만 받음 (오늘 값은 하루 한 번 다시 확인) |
| 야후 지수·환율, FRED, ECOS, CoinGecko | 1시간 안에 받았으면 받지 않음, 지나면 다시 받음 |
| 미국 종목 시세 / EPS / ROIC | 30분 / 12시간 / 7일 |
| 국민연금 | 항상 새로 받음 (검사를 통과한 값만 저장) |

- 코드는 `src/stockindex/storage/hub.py` 를 통해서만 hub 에 접근합니다. hub 가 받는 지표는 사본을 따로 저장하지 않습니다.
- 알림 이력·스크리너 결과·지표 목록은 지금처럼 `data/meta.db` 에 있습니다.
- KRX 웹의 차단 기록·호출 횟수는 `~/market-data-hub/data/krx/` 에 있고 hub 를 쓰는 모든 프로젝트가 함께 씁니다. 종목명(pykrx)·KOSPI200 목록 캐시만 `data/krx_cache/` 에 있습니다.
- `data/series/`, `data/krx_cache/*.parquet`, `data/krx_cache/openapi/`, `data/samsung/` 는 더 이상 읽거나 쓰지 않습니다.
- hub 를 읽지 못해도 일일 결과 메일은 나갑니다("실패"와 원인 줄, 로그 첨부).
- 테스트는 임시 DB 를 씁니다 (`tests/conftest.py`).

## 기능

- **Config 기반 지표 관리**: `config/indicators.yaml`에서 지표 이름 + on/off + provider 설정
- **임의 묶음 구성**: `config/groups.yaml`에서 지표 묶음을 자유롭게 정의 (개수 제한 없음)
- **추세 자동 분류**: 상향 / 하향 / 울퉁불퉁 / 일정 — 같은 방향 지표끼리 모아 비교
- **단계별 임계치 알림**: `config/thresholds.yaml`에서 단계별 조건 설정, 도달 시 HTML 메일 발송
- **대시보드**: Streamlit + Plotly 인터랙티브 차트
- **외국인 매매 시작점**: 외국인이 모으기·던지기 시작한 날과 누적 순매수 추이
- **삼성_본주.우선주_분석**: 보통주·우선주를 갈아타는 전략과 단순 보유 비교
- **국부펀드 포트폴리오**: 국민연금 자산배분 변화 추이 (표 + 스택 차트)
- **데드캣 바운스 분석**: 공매도·거래량·투자자별(외국인/기관/개인) 수급 + 글로벌 동조화 기준으로
  일시적 기술적 반등(데드캣 바운스)인지 진짜 추세 전환인지 판별하고, 어제 종가 기준 결론과 근거를 표시
- **상승 추세 전환 분석**: 이동평균 골든/데드크로스, RSI 50선, MACD, 가격 파동 패턴(N자/역N자),
  박스권 돌파, 거래량 급증, 외국인·기관 쌍끌이 매매 — 7가지 기준으로 상승/하락 추세 전환을 대칭적으로 판별
- **종목별 요약표**: 데드캣·상승추세 두 분석 페이지 모두, 선택 가능한 전체 종목을 한 번에 비교하는
  요약표를 페이지 하단에 제공
- **쉬운 설명 (초등학생도 이해하는 풀이)**: 두 분석 페이지 모두 "🧒 쉽게 설명해드릴게요!" 접이식(collapsed)
  섹션에서 각 지표를 비유로 풀어 설명하고, 상승 추세 분석 페이지는 5단계 결론("7명 친구에게 물어보기" 비유)도 함께 설명

데드캣 바운스 분석·상승 추세 전환 분석은 **사이드바 최상위 메뉴에서 서로 독립된 페이지**로 분리되어 있으며,
매일 수집되는 지표들과 달리 페이지를 열 때마다 KRX에서 실시간 조회합니다(자세한 구조는 [대시보드 페이지 구조](#대시보드-페이지-구조) 참고).

## 기본 지표

| 구분 | 지표 |
|---|---|
| 주가지수 | KOSPI200, KOSDAQ150, S&P500, NASDAQ100, CSI300, EuroStoxx50, Nikkei225 |
| ETF | 반도체 SOXX, SMH |
| 암호화폐 | 비트코인, 이더리움 |
| 원자재 | 금, 원유(WTI) |
| 변동성 | VIX |
| 환율 | USD/KRW, USD/JPY, USD/CNY, EUR/USD |
| 금리 | 미국 기준금리·2년·10년, 일본·유럽 10년, 한국 기준금리 |
| 거시지표 | 미국 CPI·실업률·GDP·M2·가계부채 |
| 국부펀드 | 국민연금 포트폴리오 |

## 아키텍처

전체 흐름은 **"매일 수집(cron)"**과 **"대시보드"**로 나뉩니다. 지표 화면은 저장된 값만 읽고,
데드캣·상승추세처럼 종목을 직접 고르는 화면은 열 때 부족한 구간만 받아옵니다.

```mermaid
flowchart LR
    subgraph Daily["매일 04:00 (cron)"]
        RD["scripts/run_daily.py"] --> COL["collector.collect_all()"]
        COL -->|각 지표| PROV["Provider (yfinance/fred/ecos/coingecko/portfolio)"]
        RD --> ALERT["alerts.run_alerts() — thresholds.yaml 평가"]
        RD --> SCREEN["스크리너·외국인 매매·삼성 분석"]
        RD --> SQLITE[("SQLite: data/meta.db")]
        RD --> MAIL["결과 메일 1통"]
    end

    HUB[("market-data-hub: hub.db")]
    PROV -->|"요청 (hub 가 받음)"| HUB
    SCREEN -->|"pykrx — hub 관문 통과, hub 에 저장"| HUB
    MAIL --> INBOX(["수신자 메일함"])

    subgraph Live["대시보드"]
        APP["dashboard/app.py"] -->|"📊 주식 지표"| READ["collector.load_all_series() — 저장분만 읽음"]
        APP -->|"종목 분석 화면"| LIVE["부족한 구간만 조회"]
    end

    HUB --> READ
    SQLITE --> READ
    LIVE --> HUB
```

## 대시보드 페이지 구조

사이드바 메뉴는 9개 페이지입니다: 📊 주식 지표, 🐈‍⬛ 데드캣 바운스 분석, 📈 상승 추세 전환 분석, 🔬 반도체 산업 분석,
🏆 ROIC 분석, 💵 미국 물가·환율, 🦅 외국인·기관 수급 스크리너, 🌏 외국인 매매 시작점, ⚖️ 삼성_본주.우선주_분석.
"📊 주식 지표"만 조회 기간·정규화 컨트롤을 씁니다. 아래는 그중 처음 세 페이지의 구조입니다.

```mermaid
flowchart TD
    Menu(["사이드바: 메뉴"]) --> P1["📊 주식 지표"]
    Menu --> P2["🐈‍⬛ 데드캣 바운스 분석"]
    Menu --> P3["📈 상승 추세 전환 분석"]

    P1 --> V1["묶음별"] & V2["추세별"] & V3["포트폴리오"] & V4["알림 현황"]

    P2 --> D1["종목 선택 → 4개 신호(숏커버링·거래량패턴·투자자조합·글로벌동조화)"]
    D1 --> D2["결론 박스 (데드캣 vs 진짜반등)"]
    D2 --> D3["📋 종목별 요약표 (하단)"]

    P3 --> U1["종목 선택 → 7개 신호(골든/데드크로스·RSI·MACD·가격패턴·박스권·거래량·수급)"]
    U1 --> U2["결론 박스 (상승↔하락 5단계)"]
    U2 --> U3["📋 종목별 요약표 (하단)"]
```

## 빠른 시작 (Makefile)

```bash
make install          # 가상환경 생성 + 패키지 설치
make env              # .env 파일 생성 (API 키 입력 필요)
make nginx-install    # nginx 리버스 프록시 등록 (최초 1회, sudo 필요)
make service-install  # systemd 서비스 등록·자동시작 (최초 1회, sudo 필요)
make collect          # 데이터 수집
```

전체 타겟 목록은 `make help`로 확인할 수 있습니다.

---

## 설치 (수동)

```bash
git clone https://github.com/your-id/stock-index.git
cd stock-index
uv venv .venv && source .venv/bin/activate
uv pip install -e ".[dev]"
git clone https://github.com/cheoljoo/market-data-hub.git ~/market-data-hub   # 공용 DB (비공개 저장소)
cp .env.example .env   # API 키 설정
```

## API 키 설정

| 서비스 | 용도 | 발급처 |
|---|---|---|
| FRED | 미국 금리·거시지표 | 키 불필요 (hub 가 공개 CSV 로 받음) |
| 한국은행 ECOS | 한국 금리·거시지표 | https://ecos.bok.or.kr/api/ |
| SMTP | 임계치 알림 메일 | Gmail 앱 비밀번호 등 |
| CoinGecko | 코인 가격 | 무료 (키 없음, 최근 364일) |
| yfinance | 주가·ETF·환율·원자재 | 무료 (키 없음) |
| KRX (data.krx.co.kr) | 공매도·투자자별 수급 (데드캣·상승추세 분석) | 무료 회원가입 필요 (`KRX_ID`, `KRX_PW`). 미설정 시 주가·거래량 분석만 제공 |
| KRX Open API | 공식 경로 (전종목 일별 시세 등) | https://openapi.krx.co.kr 에서 신청 (`KRX_OPENAPI_KEY`) |

### 일일 결과 메일

메일 위쪽에는 **🏠 홈**과 **대시보드 열기** 링크가 있습니다. 대시보드 주소는 `STOCK_INDEX_SITE_URL`, 홈 주소는 `STOCK_INDEX_HOME_URL`이며, 홈 주소를 비우면 대시보드가 하위 경로(`…/stock_index/`)일 때 그 서버의 첫 화면을 씁니다.

`run_daily.py`는 실행이 끝나면(실패해도) `config/settings.yaml`의 `report.to`로 HTML 요약 메일을 보내고 이번 실행 로그를 첨부합니다. 지표 등락, 스크리너의 신규·이탈 종목, 오늘 알림, 커밋 변경을 담으며 다크/라이트 테마를 따릅니다. **메일은 이 한 통만 보냅니다** — 임계치 알림·수급 스크리너 개별 메일은 `report.enabled: false`(또는 `report.to` 비움)일 때만 나갑니다. `.env`의 비밀값은 `***`로 가립니다.

본문 맨 아래 **실행 환경** 칸에는 컴퓨터 이름·OS·Python, 역할(service/dev)과 판단 근거, 루프백을 뺀 모든 IP, 대시보드 주소 이름의 IP, 작업 폴더, 소스와 DB 백업(market-data-hub)의 git(브랜치·커밋·태그·원격·커밋하지 않은 수정 수), 실행 계정(id), 프로세스를 적습니다 (`notify/sysinfo.py`). 외부 서비스에는 묻지 않습니다. 이 칸에서는 계정 이름은 그대로 보이고 비밀번호·키·토큰만 가립니다. 역할은 환경변수 `STOCK_INDEX_ROLE`, 없으면 `config/settings.yaml`의 `report.service_hostnames`로 정합니다.

제목의 "성공/실패" 뒤에 상황이 덧붙습니다.

| 표시 | 뜻 |
|---|---|
| **KRX 차단** | KRX 웹(data.krx.co.kr)이 차단되어 수급·지분율 스크리너 등이 갱신되지 않음 (본문 제목에도 표시) |
| **코드 점검 필요** | 국민연금 자료의 형식이나 값이 이상해 저장하지 않음 |

```bash
python scripts/run_daily.py --report-only            # 수집 없이 마지막 실행 결과를 다시 보내기
python scripts/run_daily.py --report-only --dry-run  # logs/last_report.html 만 만들기
```

### 국민연금 자산배분 자료 검사

기금운용본부 화면과 공공데이터포털 CSV에서 받은 값은 다음 검사를 통과해야 저장합니다 (`providers/nps_check.py`).

| 검사 | 기준 |
|---|---|
| 형식 | 기준월·단위·열 이름·자산군 6종이 있고, 자산군 합계가 총액과 1% 이내 |
| 두 출처 | 같은 기준일의 비중 차이 0.3%p, 총액 1% 이내 |
| 과거 값 | 저장한 값과 비중 0.3%p, 총액 1% 이내 |
| 급변 | 직전 기준일 대비 비중 (5+경과 개월)%p, 총액 (15+3×개월)% 이내 |
| 오래된 자료 | 최신 기준일이 120일 이내 |

걸리면 값을 바꾸지 않고, 실행 로그·결과 메일 제목에 **코드 점검 필요**를 표시하며 `logs/data_check.log`에 이력을, `logs/nps_rejected/`에 원문을 남깁니다.

```bash
python scripts/check_nps.py            # 검사만
python scripts/check_nps.py --accept   # 바뀐 값이 맞다고 확인한 뒤 반영
```

### 외국인 매매 시작점

외국인이 모으기·던지기 시작한 시점을 찾습니다 ([hs](https://github.com/cheoljoo/hs)의 방법). 순매수가 같은 방향으로 `screener.foreign_start_days`(기본 3)거래일 이어지면 흐름으로 보고, 첫날을 시작일로 합니다. N번째 날에야 알 수 있습니다.

- **입력**: KRX 외국인 순매수 거래대금 (KOSPI 시장 전체 1년, KOSPI200 종목은 수급 스크리너가 받은 캐시 — 도입 시점에는 약 30일이며 매일 늘어납니다)
- **출력**: 현재 상태(모으는 중/던지는 중), 시작일, 누적 순매수 추이 — 대시보드 "🌏 외국인 매매 시작점"과 일일 결과 메일

### 삼성_본주.우선주_분석

보통주와 우선주 가운데 언제 어느 쪽이 유리한지 봅니다 ([stock_samsung](https://github.com/cheoljoo/stock_samsung)의 방법).

- **입력**: 두 주식의 과거 가격과 배당(Yahoo Finance, 우선주 자료가 있는 2005-09부터), 비교 window(2·3·5년)
- **출력**: 갈아타는 전략(기본·반대)과 단순 보유의 수익, 매매 횟수, 배당 기여, 매매 비용, 현재 신호
- 원본과 달리 window는 달력 기간이고, 배당은 보유한 주식의 것을 쓰며, 배당 조정 전 가격에 매매 비용(기본 0.2%)을 뺍니다.

### KRX 데이터 경로 (혼합)

| 데이터 | 경로 |
|---|---|
| 유가증권 시세·종목명 | Open API (`KRX_OPENAPI_KEY`) — 전 영업일까지, 수정주가로 환산. 처리 못 하면(코스닥 등) pykrx |
| 투자자별 수급, 외국인 지분율, 공매도 | pykrx (`KRX_ID`/`KRX_PW`, 없으면 해당 기능만 비활성) |
| PER/EPS, KOSPI200 구성종목 | pykrx |

Open API는 "유가증권 일별매매정보"와 "유가증권 종목기본정보" 서비스의 이용 승인이 필요합니다. 받기·저장·호출 제한은 hub(`market_data_hub.krx_openapi`)가 합니다. `run_daily.py`가 최근 400일 시세를 hub 에 미리 받아 두며(저장된 날짜는 건너뜀), 빈 DB 에서 처음 실행하면 몇 분 걸립니다. KRX 웹이 차단돼도 Open API 는 따로 동작합니다.

### KRX 호출 안전장치 (pykrx 경로)

KRX는 자동화 수단의 비정상 대량 조회를 감지하면 해당 IP를 1일간 차단합니다(이용약관 제10조 제2호). 구체적인 횟수 기준은 공개되어 있지 않습니다. data.krx.co.kr 로 가는 요청은 hub 의 공용 관문(`market_data_hub.krx`)을 지나며, 간격·상한·차단을 **모든 프로젝트가 합쳐서** 지킵니다.

- **호출 간격**: 호출 사이 최소 1.5초 + 0~0.5초 무작위 지연 (`KRX_MIN_INTERVAL`)
- **하루 상한**: 모든 프로젝트 합계 1500회 (`KRX_MAX_CALLS_PER_DAY`)
- **증분 캐시**: 종목별 시계열을 hub.db 에 저장하고 없는 구간만 요청
- **로그인 1회**: pykrx를 첫 호출 때 지연 import — 프로세스당 로그인 1번, 실패 시 재시도 안 함
- **차단 감지 시 중단**: HTML 에러 페이지나 403/429를 받으면 1시간(거절이 이어지면 6시간, 25시간) 동안 어느 프로젝트도 KRX 웹에 접속하지 않고 저장분만 사용, 이후 자동 재시도

차단 중에는 다른 프로젝트 때문에 생긴 차단이라도 이 프로젝트의 KRX 웹 조회가 멈춥니다. 대기가 끝나면 자동으로 다시 시도하므로 손으로 지울 파일은 없습니다.

`KRX_ID`/`KRX_PW`가 설정은 되어 있지만 값이 틀린 경우, `krx_provider.check_krx_login()`이
실제 로그인을 시도해 성공 여부를 확인합니다. 로그인 실패 시 두 분석 페이지 상단에
🚫 오류 메시지가 표시됩니다(콘솔 로그가 아니라 **화면에 직접** 표시됨).

## 사용법

### Makefile 타겟 전체 목록

| 타겟 | 설명 |
|---|---|
| `make install` | 가상환경 생성 + 런타임 패키지 설치 |
| `make install-dev` | 가상환경 생성 + dev(pytest 등) 포함 설치 |
| `make env` | `.env.example` → `.env` 복사 (이미 있으면 건너뜀) |
| `make collect` | 전체 지표 데이터 수집 |
| `make collect-dry` | 수집 테스트 (메일 미발송) |
| `make dashboard` | 대시보드 포그라운드 실행 (Ctrl+C로 종료) |
| `make stop` | 서비스 중지 |
| `make test` | pytest 실행 |
| `make lint` | ruff 코드 검사 |
| `make clean` | 캐시·빌드 산출물 삭제 |
| `make nginx-install` | nginx 리버스 프록시 등록 (최초 1회, sudo 필요) |
| `make nginx-reload` | nginx 설정 반영 (sudo 필요) |
| `make nginx-status` | nginx 상태 확인 |
| `make service-install` | systemd 서비스 등록·자동시작 (최초 1회, sudo 필요) |
| `make service-start` | 서비스 시작 |
| `make service-stop` | 서비스 중지 |
| `make service-restart` | 서비스 재시작 |
| `make service-status` | 서비스 상태 확인 |
| `make service-log` | 최근 로그 50줄 출력 |

### 데이터 수집
```bash
# Makefile 사용
make collect
make collect-dry   # 메일 미발송 테스트

# 직접 실행
python scripts/run_daily.py
python scripts/run_daily.py --keys sp500 vix gold bitcoin
python scripts/run_daily.py --dry-run
```

### 대시보드 실행

대시보드는 **systemd 서비스**로 관리합니다. 서버 재부팅 시 자동 시작되고, 비정상 종료 시 자동 재시작됩니다.

```bash
# 최초 1회 서비스 등록 (sudo 필요)
make service-install

# 이후 관리
make service-status   # 상태 확인
make service-restart  # 재시작
make service-log      # 로그 확인
make service-stop     # 중지
```

개발 중 포그라운드 실행이 필요한 경우:
```bash
make dashboard   # Ctrl+C로 종료
```

### 웹 접속

| 접속 경로 | URL |
|---|---|
| 외부 (인터넷, 홈페이지) | http://psncs.iptime.org/ |
| 외부 (인터넷, 대시보드) | http://psncs.iptime.org/stock_index/ |
| 로컬 | http://localhost:8501/stock_index |

외부 접속은 **nginx 리버스 프록시** (포트 80 `/stock_index/` → 8501) 를 통해 동작합니다.  
기존 서비스(`/`, `/stock_candle/`, `/infinite_buying/`, `/news/` 등)는 그대로 유지됩니다.  
포트 8501을 공유기에서 별도 포워딩할 필요 없습니다.

#### nginx 리버스 프록시 최초 설정 (1회)

기존 `/etc/nginx/conf.d/candle.conf` 에 `/stock_index` location 블록을 자동으로 추가합니다.

```bash
make nginx-install   # sudo 비밀번호 필요
```

설정 참고 파일: `nginx/stockindex.conf`  
패치 스크립트: `scripts/patch_nginx.py` (이미 추가된 경우 건너뜀)

#### systemd 서비스 파일

서비스 정의: `stockindex.service`  
로그 위치: `logs/dashboard.log`

서비스는 부팅 시 자동 시작(`WantedBy=multi-user.target`)되며,  
프로세스 종료 시 5초 후 자동 재시작(`Restart=always`)됩니다.

### 자동 수집 & 메일 내용을 매일 최신으로 유지하기

**이미 매일 자동으로 갱신되도록 설정되어 있습니다.** crontab에 아래 줄이 등록되어 있고,
매일 04:00에 `scripts/run_daily.py`가 실행되어 "수집 → 임계치 평가 → 결과 메일 1통 발송"까지
전부 자동으로 처리합니다. 즉 **별도 조치 없이도 메일 내용은 매일 최신 데이터를 기준으로 갱신됩니다.**

```
0 4 * * * cd /home/cheoljoo/code/stock_index && /home/cheoljoo/code/stock_index/.venv/bin/python /home/cheoljoo/code/stock_index/scripts/run_daily.py >> /home/cheoljoo/code/stock_index/logs/collect.log 2>&1
```

**동작 확인 방법**
```bash
crontab -l | grep stock_index     # 등록 여부 확인
tail -f logs/collect.log          # 실제 실행 로그 (매일 04시경 새 블록이 추가되는지)
```

**메일이 "매일 새 내용"으로 오는 이유**
- `collect_all()`이 매일 최신 시세를 다시 수집하므로 최신값(latest)이 갱신됩니다.
- `run_alerts()`는 그날 새로 임계치를 넘은 항목만 골라내고, **SQLite `alert_history`의
  UNIQUE(indicator, level, triggered_date) 제약**으로 같은 날 같은 단계는 중복 발송하지 않습니다.
  (`config/settings.yaml`의 `alert.suppress_duplicate_days`로 재발송 억제 기간 조정 가능)
- 도달 항목이 없는 날에도 결과 메일은 옵니다(알림 0건).

**메일 발송 조건/대상을 바꾸고 싶다면**
- 어떤 조건에서 메일을 보낼지 → `config/thresholds.yaml`의 `condition`/`notify` 수정
- 누구에게 보낼지 → `config/settings.yaml`의 `report.to` 수정 (개별 알림 메일을 쓸 때만 `config/thresholds.yaml`의 `recipients`)
- 발송 시각을 바꾸고 싶다면 → `crontab -e`로 `0 4 * * *` 부분만 수정 (예: 매일 18시 → `0 18 * * *`)
- 메일이 아예 안 보내진다면 → `.env`의 `SMTP_PASSWORD`가 비어있는지 확인 (비어있으면 발송을 건너뛰고
  콘솔에 "Would send to: ..."만 출력)

**주의**: 🐈‍⬛ 데드캣 바운스·📈 상승 추세 전환 분석 페이지는 이 cron 파이프라인과 **무관**합니다.
두 페이지는 대시보드를 열 때마다 KRX에서 실시간 조회하므로 항상 "그 순간" 기준으로 최신이며,
메일로는 발송되지 않습니다(원하면 향후 `run_daily.py`에 결과 요약을 추가해 메일에 포함시킬 수 있습니다).

수동으로 crontab을 등록하거나 수정하려면:
```bash
crontab -e
```

### 테스트
```bash
make test
# 또는
pytest tests/ -v
```

## 지표 추가 방법

`config/indicators.yaml`에 블록만 추가하면 코드 수정 없이 동작합니다:

```yaml
indicators:
  my_new_indicator:
    enabled: true
    display_name: "새 지표"
    provider: yfinance      # yfinance | fred | coingecko | ecos | portfolio
    symbol: "AAPL"
    unit: "USD"
    category: equity
    trend_window: 20
```

## 새 데이터 소스 추가 방법

```python
# src/stockindex/providers/my_provider.py
from stockindex.providers.base import Provider

class MyProvider(Provider):
    name = "my_source"  # 이름만 정하면 자동 등록

    def fetch(self, symbol, start, end):
        # ... 데이터 가져오는 로직 ...
        return pd.Series(...)
```

그런 다음 `src/stockindex/providers/__init__.py`에 import 추가, config에서 `provider: my_source` 사용.

## 데이터 소스 및 라이선스

| 소스 | 용도 | 라이선스/약관 |
|---|---|---|
| [yfinance](https://github.com/ranaroussi/yfinance) | 주가·ETF·환율·원자재 | Apache 2.0 (Yahoo Finance 약관 준수 필요) |
| [FRED (Federal Reserve)](https://fred.stlouisfed.org) | 미국 금리·거시지표 | Public domain, FRED ToS 준수 |
| [한국은행 ECOS](https://ecos.bok.or.kr/api/) | 한국 금리·거시지표 | 공공데이터 이용허락 |
| [CoinGecko](https://www.coingecko.com/en/api) | 코인 가격 | CoinGecko ToS 준수 |
| [KRX Open API](https://openapi.krx.co.kr) | 유가증권 일별 시세·종목명 | KRX 이용약관 준수, 인증키·서비스 승인 필요 |
| [국민연금 기금운용본부](https://fund.nps.or.kr) · [공공데이터포털](https://www.data.go.kr/data/15106894/fileData.do) | 포트폴리오(자산배분 비중) | 인증키 불필요. 월말 값은 잠정치 |
| [KRX 정보데이터시스템](https://data.krx.co.kr) ([pykrx](https://github.com/sharebook-kr/pykrx)) | 공매도·투자자별 수급 (데드캣·상승추세 분석) | KRX 이용약관 준수, 무료 회원 로그인 필요 |

> **면책조항**: 본 프로젝트는 투자 조언을 제공하지 않습니다. 데이터 정확성을 보장하지 않으며, 투자 결정에 대한 책임은 사용자에게 있습니다.

## 라이선스

MIT License — 자유롭게 사용, 수정, 배포 가능합니다.
