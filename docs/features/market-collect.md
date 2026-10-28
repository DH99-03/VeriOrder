# 기능: 시세·환율 수집과 저장 (조각 16, `kdh/market-collect`)

> 담당 권동현 · 2026-10-28 · 요구사항 F14b·F17(PRD), FR-033~036·039(spec). 기능 파일은 코드와 같이 고친다.
> 확인 수준: **시험함**(직접 실행) · **코드 있음**(단위 시험만) · **미확인**.

## 1. 무엇을 하나
서버가 하루 1회 환율(Frankfurter), 금속 시세(metalcharts), 식자재 도매 시세(KAMIS)를 받아 `market_readings`에 저장한다. 화면은 저장된 값만 읽는다. 값마다 받은 시각을 붙이고 **읽음 / 내용 없음 / 못 읽음**을 구분한다(`CLAUDE.md` 6-1).

## 2. 구조 (의존은 안쪽으로만)
| 층 | 파일 | 역할 |
|---|---|---|
| 규칙 | `domain/market.py` | 시세 값 객체(`MarketReading`), 세 경우 판정(`describe`) |
| 규칙 | `domain/market_collect.py` | 출처·저장소 약속(Protocol), 수집 유스케이스(`collect`) |
| 연결 | `adapters/kamis_source.py` | KAMIS 16번(일별 품목별 도매) |
| 연결 | `adapters/fx_metal_sources.py` | Frankfurter(USD→KRW v2), metalcharts(구리·알루미늄) |
| 연결 | `adapters/supabase_rest.py`, `supabase_market_store.py` | Supabase REST·RPC 호출, 시세 저장소 |
| 연결 | `adapters/market_job.py` | 조립(출처 만들기, 동시 호출, 크론 인증) |
| 실행 | `scripts/collect_market.py`, `api/collect_market.py`, `vercel.json` | 로컬 실행, Vercel 크론(하루 1회) |
| DB | `supabase/migrations/..._market_upsert.sql`, `seed/market_map.sql` | 저장 함수, KAMIS 상품 매핑 16줄 |

## 3. 규칙
- **읽음에는 양수만** 허용한다. 0·음수·숫자가 아닌 가격은 그 날짜를 `못 읽음`으로 저장한다(0원이 "자료 없음"과 섞이지 않게).
- **못 읽음·내용 없음은 이미 읽은 값을 지우지 못한다**(같은 날짜 기준). DB 함수와 메모리 저장소가 같은 규칙이다.
- **판정은 "가장 최근에 받은 시도"(받은 시각) 기준이다.** 실패 줄은 오늘 날짜로 남는데 바깥 서비스가 전날까지만 줄 때가 많아서, 기준일이 가장 늦은 줄로 판단하면 나중에 성공해도 낡은 실패 표시가 남는다(실제로 겪어서 고침).
- 한 출처나 한 품목이 실패해도 나머지는 계속한다. 오류 사유에는 키·주소를 넣지 않는다.
- 응답 원문은 저장하지 않는다. KAMIS 응답은 **내 키와 요청자 ID를 되돌려 보내기** 때문이다. `raw`에는 시장명·품종명만 둔다.
- 같은 날 시장이 여럿이면 대표 시장(가락도매)을 우선한다. 날짜당 한 줄(`(source, item_code, as_of)` 유일).

## 4. 결정 (팀 확인 대기)
| 항목 | 결정 | 이유 |
|---|---|---|
| 수집 주기 | Vercel 크론 하루 1회(`30 0 * * *` = 한국 시각 오전 9시 30분 무렵) | 일 단위 값이고 푸시가 없으며 요구 주기가 하루 1회다. Gmail처럼 푸시·화면 호출이 필요한 1분 주기가 아니다 |
| DB 접속 | **Supabase REST + DB 함수(RPC), 표준 라이브러리** | 새 라이브러리·DB 비밀번호·연결 관리가 필요 없다. 로그인 사용자 토큰을 그대로 넘겨 DB가 역할로 판단하게 할 수 있다 |
| 키 사용 | 서버 자동 작업은 서버 키, **챗봇 조회·승인·합의 저장은 사용자 토큰** | 챗봇이 서버 키를 쓰면 RLS를 건너뛰어 쓰기도 가능해진다. 사용자 토큰이면 DB 권한이 막는다(FR-031) |
| 쓰기 | DB 함수로 묶는다(`transition_request`, `record_agreement`, `upsert_market_reading`) | 여러 표를 한 번에 바꿀 때 원자적이다 |
| 지역·등급 | 서울 1101, 등급 04(상품), kg 환산 | 시장 이름이 분명하고 단순하다 |
| 배추·무 | 지금 계절(가을 03). 계절이 바뀌면 `product_market_map`을 바꾼다 | 계절 품종이 4개씩이다 |

## 5. 시험 (2026-10-28)
- 단위 시험 310개 통과(이 조각은 `test_market`, `test_market_collect`, `test_kamis_source`, `test_fx_metal_sources`, `test_supabase_adapters`, `test_market_job`). 핵심 규칙은 일부러 망가뜨려 시험이 실패하는지 확인했다.
- 실제 호출: KAMIS 16품목 74줄 + 환율 + 금속 2줄 = 77줄 저장, 약 6초, 두 번 실행해도 77줄. KAMIS 서버 오류를 흉내 내면 16품목이 `못 읽음`, 읽은 값은 유지. 공개 키로는 표 읽기·시세 저장 함수 호출이 거부된다. 자세한 표는 `04-test-report.md` T18~T22.

## 6. 확인하지 못한 것
- **Vercel 배포 후 크론이 실제로 도는지.** 함수 제한시간(Hobby 기본값은 문서 검색에서 못 찾음)과 배포 보호(SSO)가 크론을 막는지 확인 못 함. 로컬에서는 약 6초.
- `api/collect_market.py`를 로컬에서 직접 호출해 보지 않았다(인증 로직은 단위 시험). `requirements.txt`의 `scikit-learn`이 번들 크기에 영향을 줄 수 있다.
- KAMIS: 호출 한도, 이용 조건, 중도매 가격의 뜻, 값이 며칠 같은 이유. 키 값이 검증되지 않아 인증 만료를 감지할 수 없다.
- 오이(개 단위, 개당 무게 없음)와 계란·두부·콩나물은 시세가 없다. 애호박의 환산 8kg은 카탈로그 가정이다.
- 화면(분석 카드)의 표시, 시험 모드의 "시험 자료" 표시는 이 조각 범위 밖이다(조각 17·18).

## 7. 환경변수
`NEXT_PUBLIC_SUPABASE_URL`, `SUPABASE_SERVICE_ROLE_KEY`(서버만), `KAMIS_CERT_KEY`, `KAMIS_CERT_ID`, `METALCHARTS_API_KEY`, `CRON_SECRET`. 값에는 **따옴표를 붙이지 않는다**(Vercel). 새 형식 서버 키(`sb_secret_...`)는 `apikey` 머리글만으로 동작한다.
