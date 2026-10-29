# 배운 것 점검표와 시험 범위 (`coverage.md`)

> 상태: **초안(2026-10-29)** · 담당: 동현, 협력 한솔. 1장은 교안 8절 "배운 것 다 쓰기 점검표"(영역마다 보여 줄 것과 증거), 2장 이후는 시험이 어디까지 덮는지다(`spec.md` 성공 기준 SC-001~017, `04-test-report.md` 5장).
> **증거는 저장소에 있는 파일과 위치만 적었다.** 캡처가 필요하거나 직접 돌려 보지 못한 것은 "미검증"이다(지어내지 않는다). 상태: ✅ 증거 있음 / △ 일부 / ✖ 아직 없음.

## 1. 배운 것 다 쓰기 점검표 (교안 8절)

| 영역 | 보여 줄 것 | 증거 | 상태 |
|---|---|---|---|
| 07 가짜 데이터 | 검증용·망가뜨린 자료, 시험 모드 | `fixtures/`(`mail/`, `catalog/`, `chat/`, `prices/`, `broken/`의 빈 값·음수·단위 불일치·API 실패·경계값 7개), `docs/test-data.md`, 시험 모드 `TEST_DATA_MODE` | △ 자료는 있고 `test-data.md`의 실제 결과 22건이 "미실행" |
| 08 문제 정의 | 리서치, AI 고객 인터뷰, 패턴 표, 문제 문장, 5 Whys | `docs/research.md`, `docs/interview.md`(패턴 표 8장), `docs/interviews/`(사람별 6개), `docs/prd.md`(3장) | △ 문제 순위·인터뷰 후 문장이 "초안, 팀 합의 필요", 실제 사람 인터뷰는 없음 |
| 09 요구서 | 인터뷰로 만든 요구서와 용어집, 조각별 기능 파일 | `docs/prd.md`, `docs/GLOSSARY.md`, `docs/features/`(기능 파일 23개) | ✅ |
| 10 여정·IA | 일을 끝내기까지의 화면 순서 | `docs/IA.md`, `docs/uj.md` | ✅ |
| 11 Git과 GitHub | 팀 비공개 저장소, 초대·클론, 잘게 나눈 커밋, 강사 collaborator | GitHub PR 190건(머지 185건), `docs/collab.md` | △ 비공개 저장소·강사 collaborator는 저장소 설정에서만 확인 가능(미검증) |
| 12 데이터 설계 | 받은 데이터, 업무 자료, 요청, 요청 기록, 사람 표의 관계 그림 | `docs/ERD.md`(mermaid `erDiagram`), `supabase/migrations/` | △ 발표 ERD 장은 발표 자료와 함께 |
| 13 저장 | 새로고침해도 남는 데이터 | 요청·주문·합의·보낼 메일을 DB에 저장(`supabase/migrations/`, `docs/features/orders-save.md`) | △ 새로고침 전후 캡처 없음(미검증) |
| 14 GitHub와 Vercel | main 머지 시 재배포 | 배포 주소 `https://veriorder.vercel.app`(`README.md`), `scripts/smoke_check.py` | △ **재배포는 동현이 수동**(`vercel --prod`, `docs/decisions.md` 2026-10-29)이라 "머지하면 자동 재배포"는 아님 |
| 15 바깥 자료와 API | 실시간 API, 세 경우 표시, 서버 함수 | `docs/data-source.md`, `api/index.py`와 `src/vibecoding_project/routes/`(`gmail_poll`, `collect_market` 등), `docs/03-data-or-automation.md`(읽음·내용 없음·못 읽음) | ✅ |
| 16 잘못된 입력·동시 요청 | 같은 요청 두 번, 한도 초과, 경계값 | `tests/test_workflow.py`, `tests/test_gmail_job.py`(같은 Message-ID 중복), `fixtures/broken/boundary_flat_1200.json`, `docs/04-test-report.md` | ✅ |
| 17 로그인·역할·내 것만·비밀 키 | Google 로그인, 세 역할, RLS, 서버에만 있는 키 | Google 로그인(`docs/features/auth-layout.md`), `supabase/migrations/…owner_rls.sql`, `supabase/tests/owner_rls.sql`·`screen_read_rls.sql`, 키 검사 결과 `docs/retro.md`, `.env.example` | △ 역할별 화면 캡처 없음(미검증) |
| 18 운영 화면·숫자 | 지표 하나의 분모를 정하고 손으로 센 값과 맞춤 | 관리자 집계 `supabase/tests/admin_summary.sql`, `docs/features/admin-db.md`, 규칙 `docs/spec.md` NFR-004 | △ 손으로 센 값과 맞춘 기록은 아직 없음 |
| 19 AI 붙이기 | AI 판단에 근거와 한계 | `docs/03-data-or-automation.md`, 챗봇 평가 `scripts/run_chat_eval.py`(기존 20개 20/20, 새 문장 22개 20/22, `docs/decisions.md`), 챗봇 답의 근거 링크와 "확인할 수 없음" | ✅ (가상 자료로 잰 값이며 실제 현업 성과가 아님) |
| 20 하네스·자동 검사 | 프로젝트 전용 하네스, 수업 밖 규칙, 팀 스킬, 코드 리뷰 스킬, Ponytail | `CLAUDE.md`, `.claude/skills/`(팀 스킬 6개), `docs/harness.md`, `docs/review.md`, `docs/skills.md` | △ 코드 리뷰 스킬·Ponytail을 쓴 PR 번호 기록 없음, 수업 밖 규칙은 `references.md` 2장이 "빈칸" |
| 21 버그 재현·고장 기록 | 머지 뒤 오류를 Debug Note로 | `docs/debug-note.md`(4-4 등) | ✅ |
| 22 화면·휴대폰·접근성 | 375px, Tab 키만으로 끝까지 | 반응형 규칙은 코드에 있음, 직접 확인은 `docs/04-test-report.md` 6장 H1·H2 | ✖ **미실행**(미검증) |
| 23 Git·배포·출시·듣기 | 뼈대, 브랜치, 푸시, PR, 리뷰, 머지, 새 세션 | PR 기록, `docs/collab.md`, `docs/review.md`, `docs/02-plan.md` | △ 정식 리뷰는 지현 3건뿐(`review.md` 1장) |
| Day 8 도구 | 터미널 Claude Code, ego lite QA | 터미널 Claude Code로 작업, `docs/04-test-report.md` 6장 | △ ego lite 직접 확인 미실행 |
| Day 8 발표·레퍼런스 | Claude Design 디자인 시스템, ls-slide-skill HTML 발표 | `docs/references.md`(R1~R6) | ✖ `발표/index.html` 없음(지현 진행 중) |
| 스킬 | 배운 스킬과 새로 찾은 스킬 | `docs/skills.md`(팀 스킬 6개) | △ "써 본 PR"·쓰기 전후가 6개 중 2개만 채워짐 |
| 24 앱 모양(선택) | PWA 설치 같은 앱 모양 | — | ✖ 하지 않음(선택 항목) |


> **줄 단위 커버리지 퍼센트는 재지 않는다**(팀 규칙: 퍼센트 목표 없음, 성공 기준마다 시험 하나 이상, 핵심 규칙은 규칙을 망가뜨려 시험이 실패하는지 확인). 이 문서는 "무엇이 어떤 시험으로 어느 수준까지 확인됐고 무엇이 안 됐는지"를 적는다.
> 수준은 코드(메모리 저장소·가짜 응답), DB(개발 DB), 로컬(화면·서버 함수), 운영(Vercel 배포) 순서로 높다.

## 2. 성공 기준(SC)과 시험

| SC | 내용 | 시험(대표) | 확인한 수준 | 빈 곳 |
|---|---|---|---|---|
| 001 | 같은 메일은 한 번만 접수 | `test_same_message_id_creates_no_new_request`, `test_concurrent_duplicate_is_reported_as_duplicate` | 코드, DB 일부(T13) | 화면의 중복 안내(409)는 미확인 |
| 002 | 값마다 근거 위치 | `test_maps_values_with_their_source_locations`, `test_every_example_round_trips_unchanged` | 코드 | **실제 모델 추출 정확도 미검증** |
| 003 | 단위 누락을 채우지 않음 | `test_missing_unit_is_flagged_not_filled`, `test_missing_unit_is_not_filled_and_needs_review` | 코드 | 화면 확인 미실행 |
| 004 | 같은 입력 같은 결과 | `test_same_input_gives_same_result` | 코드 | |
| 005·006 | 수정·중복 판정 | `test_amendment`, `test_comparable` | 코드 | 화면·DB 미검증 |
| 007 | 승인 전 발송 0건 | `test_nothing_is_sent_before_approval`, `test_rejected_mail_is_never_sent` | 코드(가짜 발송기) | 실제 메일 발송은 하지 않음 |
| 008 | 반려·완료 규칙 | `test_rejected_and_completed_requests_are_never_reopened`, `test_complete_requires_order_number` | 코드, DB 일부 | |
| 009 | 서버 권한 | `supabase/tests/owner_rls.sql`, `screen_read_rls.sql`, `scripts/smoke_check.py`(PR #134) | DB, 로컬 서버 함수의 인증 거절 | **운영 확인 미실행**, 화면의 두 계정 확인 미검증. 서버 키로 읽는 곳의 남의 건 시험은 이미 있다(단위 `test_entrypoints_decide.OtherOwnerTest`, `test_entrypoints`의 업로드 409, 시험용 DB `test_entrypoints_flow_live`). 이번 세션에서는 단위만 실행했고 live는 건너뜀 30개에 들어 있어 **실행 결과는 미확인**(한솔이 통과했다고 기능 문서에 기록) |
| 010·011 | 챗봇 조회·근거·거부 | `test_chat_rules`, `test_chat_graph`, `test_claude_classifier`, `scripts/run_chat_eval.py` | 코드, 로컬 일부(서버 키 경로) | **로그인 토큰으로 화면에서 답이 나오는지 미확인**, 분류 정확도는 `decisions.md` 2026-10-28 |
| 012 | 외부 값 실패 표시(읽음·내용 없음·못 읽음) | `test_kamis_source`, `test_fx_metal_sources`, `test_market_collect` | 코드, DB(T18~T21) | 화면 확인 미실행 |
| 013 | 허용 오차 경계 | `test_exactly_on_the_boundary_is_no…`(T04), `test_price_card` | 코드 | 허용 오차 값(10%)은 시험용 가정 |
| 014 | LLM 실패가 빈 등록으로 이어지지 않음 | `test_model_failure_returns_empty_order_needing_review`, `test_malformed_answer_is_treated_like_failure` | 코드 | |
| 015 | 요청 상태 규칙 | `test_only_general_can_approve_or_reject`, `test_skipping_steps_is_refused` | 코드, DB 일부 | 화면 미검증 |
| 016 | 375px·Tab 키 | — | **미실행** | 직접 확인 H1~H4 |
| 017 | 기존 기능 유지 | 전체 시험이 계속 통과 | 코드 | 기준선은 파이썬 758개, 화면 84개(2026-10-29) |

## 3. 시험이 있는 곳

| 종류 | 위치 | 실행 |
|---|---|---|
| 파이썬 단위 시험 | `tests/` | `.venv/Scripts/python.exe -m unittest discover -s tests -q`(758개 통과, 건너뜀 30) |
| 화면 시험 | `web/**/*.test.ts` | `npm test`(84개 통과) |
| 타입·린트·빌드 | — | `npx tsc --noEmit`, `npm run lint`, `npm run build` |
| DB 규칙 시험(롤백) | `supabase/tests/*.sql` | SQL Editor에서 직접. 끝에서 일부러 오류를 내 시험 자료를 되돌린다 |
| 배포 스모크 점검 | `scripts/smoke_check.py`(PR #134) | `py scripts/smoke_check.py [주소]` |
| 실제 DB 시험(live) | `tests/*_live*.py` 10개 파일 | `RUN_LIVE_SUPABASE=1`. **한솔의 시험용 프로젝트 `order-mail-dev`에서만 돈다**(팀 DB VeriOrder에는 시험 자료를 쓰지 못하게 막혀 있다) |
| 챗봇 평가 | `scripts/run_chat_eval.py` | 질문 20~22개. 질문·정답은 가정이라 낙관적인 값이다 |

건너뛴 30개는 `RUN_LIVE_SUPABASE=1`이 필요한 실제 DB 시험이 대부분인 것으로 보인다(위 10개 파일이 이 조건을 쓴다). 정확히 30개가 그것인지는 **미확인**이다.

## 4. 규칙을 망가뜨려 시험이 실패하는지 확인한 것

| 규칙 | 한 일 | 결과 |
|---|---|---|
| 추출 JSON 검증 | 9가지로 망가뜨림(`test_extraction_json`) | 모두 거부 |
| Gmail 연결 | 5가지(state 서명, 유효시간, 라벨 검색어, 만료 표시, 연결 주인) | 시험이 실패함(`features/gmail-connect.md` 7장) |
| 스모크 점검 | 2가지(개발용 로그인 검사 제거, 챗봇 401 기대를 200 허용으로) | 시험이 실패함(PR #134) |

나머지 규칙의 변이 시험은 **미실행**이다.

## 5. 덮지 못하는 것 (미검증)

- 운영(Vercel) 배포 동작: 함수 12개 제한 통과, 크론, 5분 호출의 새 코드.
- 로그인한 사용자 토큰으로 챗봇이 화면에서 답하는 것, 화면의 두 계정 확인(화면 대부분이 아직 가짜 데이터).
- 실제 모델 추출 정확도, 375px·Tab 키·스크린리더.
- 사용자별 Gmail 연결의 실제 구글 동의 왕복.
- 실제 DB 시험(live)의 이번 실행: 시험용 프로젝트가 필요하고 이 저장소의 `.env`는 팀 DB를 가리켜 거부된다. 한솔의 실행 결과는 `features/agreement-screen.md`, `features/langgraph-plan.md`에 있고 재실행은 하지 않았다.

## 6. 갱신 방법

시험 개수는 위 명령의 출력(`Ran N tests ... OK`, `ℹ pass N`)을 그대로 옮기고, 바뀌면 이 문서와 `04-test-report.md`를 같이 고친다.
