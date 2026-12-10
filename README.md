# 📊 시장 지표 · 코스피 수급 대시보드 & 옵시디언 연동

`1. 지표확인`의 데일리 지표 추적 노트를 **GitHub Actions + GitHub Pages 모바일 웹 대시보드**로 확장한 개인 투자 자동화 프로젝트입니다.  
국내·미국 주요 지수, 환율·금리·원유, 코스피 주체별 순매수(키움 REST API `ka10051` + 18개월 누적 CSV), 월간 주요 경제일정 및 결과 분석을 매일 자동으로 수집하고, **PC와 모바일 어디서나 깨짐 없이 옵시디언으로 연동**할 수 있도록 설계했습니다.

---

## ✨ 핵심 기능

### 1. 주요 지표 요약 & 코스피 수급 통합
- **국내 지수 (20·60일선):** 코스피(`KS11`), 코스닥(`KQ11`)
- **미국 지수 (50·100일선):** 나스닥(`IXIC`), S&P 500(`US500`), 러셀2000(`RUT`)
- **환율·금리·원자재:** 원/달러 환율(`USD/KRW`, 거래량 포함), 미국 10년물 국채금리(`US10YT` / `DGS10`), WTI 원유(`CL=F`)
- **Kospi 주체별 순매수 통합:** 키움 API `ka10051`로 일별 수급을 `data/kospi_investor_daily.csv`에 누적하며, 주말·공휴일 실행 시 직전 실제 영업일 기준으로 자동 반영합니다.

### 2. 시장 · 수급 차트 보기 (1년 반 = 548일 기준, 1행 1차트 세로 배치)
- **고해상도 차트 모드 (PNG):** 기존 `chart.py`와 동일한 외인순매수(주)·주체별 순매수(주) 2종 + 8개 시장 차트 (탭하면 전체화면 확대)
- **인터랙티브 차트 모드 (Canvas):** 모바일/PC에서 손가락·마우스로 훑으며 날짜별 종가·이평선·주체별 누적 수급 수치를 실시간 확인

### 3. 월간 주요 경제일정 달력 & 지나간 일정 결과 분석
- `data/economic_calendar.json`에서 월간 일정(노란색: 미장·글로벌 / 초록색: 국장·리밸런싱)과 발표 완료된 지표의 **예상치 · 실제치 · 결론적 영향성**을 관리합니다.
- CLI 명령(`add-event`, `add-analysis`) 또는 JSON 직접 편집으로 간편하게 갱신할 수 있습니다.

### 4. PC ↔ 모바일 옵시디언 연동 해결 (4가지 방식 지원)
로컬 PC에서 만든 `![[charts/...]]` 노트를 모바일로 옮길 때 이미지가 깨지거나 동기화가 번거로운 문제를 해결했습니다:

1. **🌐 원격 이미지 URL 모드 (가장 간편 · 추천):**  
   웹 대시보드에서 **`[🟣 옵시디언 앱으로 바로 열기]`** 또는 **`[📋 마크다운 복사]`**를 누르면 차트가 `![코스피](https://<내-아이디>.github.io/market-indicator-dashboard/charts/...)` 형태로 들어갑니다.  
   → **이미지 파일을 따로 동기화하지 않아도 모바일·태블릿·PC 옵시디언에서 10장의 차트가 그대로 선명하게 보입니다!**
2. **📝 웹 내 메모 자동 저장 & 포함 전송:**  
   모바일 웹에서 차트를 보며 하단 `주간 체크 & 내 메모`에 바로 기록하면 날짜별 자동 저장되고, 옵시디언으로 넘길 때 메모까지 합쳐서 한 번에 전송됩니다.
3. **☁️ GitHub 볼트 클라우드 동기화 (무료 PC↔모바일 완전 자동화):**  
   GitHub Actions가 매일 `vault/지표노트/YYYY-MM-DD_지표추적.md`를 자동 생성하며(기존 `## 4. 주간 체크 & 내 메모` 보존), 웹 대시보드에서 `[☁️ GitHub 볼트에 바로 저장]`을 누르면 모바일에서 쓴 메모도 같은 파일에 직접 커밋됩니다.
4. **💻 로컬 PC 볼트 직접 동기화 (`--sync-obsidian`):**  
   기존 `chart.py`처럼 PC 로컬 `Obsidian Vault\지표노트`에 직접 `.md`와 `charts/*.png`를 저장하면서 기존 메모를 보존하는 모드도 그대로 지원합니다.

---

## 🚀 5분 배포 가이드 (GitHub Actions + GitHub Pages)

### 1. GitHub 저장소 생성 및 푸시
```bash
git init
git add .
git commit -m "init: market indicator & KOSPI investor dashboard"
git branch -M main
git remote add origin https://github.com/<내-아이디>/market-indicator-dashboard.git
git push -u origin main
```

### 2. 키움 REST API 키 등록 (GitHub Secrets — 선택)
> **보안 주의:** API 키는 절대 코드에 직접 적지 말고 GitHub Secrets에만 등록하세요. (미등록 시에도 기존 누적 CSV 기준으로 모든 차트가 정상 생성됩니다.)

1. GitHub 저장소 → **Settings** → **Secrets and variables** → **Actions** → **New repository secret**
   - `KIWOOM_APP_KEY`: 키움 REST API App Key
   - `KIWOOM_SECRET_KEY`: 키움 REST API Secret Key

### 3. GitHub Pages 활성화 (모바일 웹 대시보드)
1. GitHub 저장소 → **Settings** → **Pages**
2. **Source:** `Deploy from a branch` → Branch: **`main`** / Folder: **`/docs`** → **Save**
3. 1~2분 뒤 `https://<내-아이디>.github.io/market-indicator-dashboard/` 로 접속!

### 4. (선택) 모바일에서 `[▶ 최신화]` & `[☁️ GitHub 볼트에 바로 저장]` 1클릭 연동
1. GitHub → Settings → Developer settings → Personal access tokens → **Fine-grained tokens** 생성
2. 대상 저장소를 이 저장소 1개로 제한
3. 권한 부여:
   - **Actions:** `Read and write` (모바일 1클릭 최신화 실행용)
   - **Contents:** `Read and write` (모바일 웹 메모 → GitHub `vault/지표노트` 저장용)
4. 웹 대시보드 상단 `[▶ 최신화]` 모달에 저장소(`owner/repo`)와 토큰 입력 (브라우저 `localStorage`에만 안전하게 보관)

---

## 💻 로컬 실행 및 경제일정 관리

```bash
# 1. 패키지 설치
pip install -r requirements.txt

# 2. 환경변수 설정 (선택)
copy .env.example .env

# 3. 데일리 파이프라인 실행 (수집 + 차트 10장 + 웹 JSON + vault 노트)
python -m src.pipeline run

# 3-1. 키움 API 없이 누적 CSV로만 빠르게 실행
python -m src.pipeline run --skip-kiwoom

# 3-2. 로컬 PC 옵시디언 볼트에도 함께 동기화 (기존 메모 자동 보존)
python -m src.pipeline run --sync-obsidian

# 4. 월간 경제일정 / 결과 분석 추가
python -m src.pipeline add-event --date 2026-12-18 --title "BOJ 금정위" --short "BOJ금리" --category global
python -m src.pipeline add-analysis --date 2026-12-10 --title "美 11월 CPI" --expected "전년비 2.7%" --actual "전년비 2.6%" --impact "물가 둔화 확인으로 금리 하방 압력"

# 5. 로컬에서 모바일 웹 대시보드 미리보기
python -m http.server 8000 -d docs
# 브라우저에서 http://localhost:8000 접속
```

---

## 📁 프로젝트 구조

```text
market-indicator-dashboard/
├── .github/workflows/
│   └── daily-indicators.yml     # 평일 한국/미국 장 마감 후 자동 수집·배포 워크플로우
├── src/
│   ├── config.py                # 8개 시장 지표 명세, 환경변수, 경로 설정
│   ├── kiwoom_investor.py       # 키움 REST API(ka10051), 휴장일 처리, 18M 주간 수급 집계
│   ├── market_fetcher.py        # FinanceDataReader 수집, 이평선/등락률/52주 고점 분석
│   ├── chart_renderer.py        # 한글 폰트 자동 감지 + 수급 2종·시장 8종 PNG 렌더링
│   ├── calendar_manager.py      # 월간 주요 경제일정 달력 & 지나간 일정 결과 분석
│   ├── obsidian_builder.py      # 옵시디언 마크다운 생성(원격/위키링크) & 하단 메모 보존
│   └── pipeline.py              # CLI 진입점 (run / build-web / add-event / add-analysis)
├── data/
│   ├── kospi_investor_daily.csv # 18개월 누적 코스피 수급 CSV
│   ├── economic_calendar.json   # 월간 경제일정 & 결과 분석 데이터
│   └── history/                 # 날짜별 원본 스냅샷 JSON
├── docs/                        # GitHub Pages 정적 모바일 웹 대시보드
│   ├── index.html
│   ├── styles.css
│   ├── app.js
│   ├── data/                    # manifest.json & 날짜별 대시보드 JSON
│   └── charts/                  # 날짜별 고해상도 PNG 차트
├── vault/지표노트/               # GitHub 자동 생성 옵시디언 데일리 노트 (메모 보존)
└── tests/
    └── test_pipeline.py         # 핵심 로직 단위 테스트
```
