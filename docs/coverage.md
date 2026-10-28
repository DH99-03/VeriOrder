# 시험 범위 (`coverage.md`)

> 상태: **뼈대(2026-10-29)** · 담당: 동현, 협력 한솔 · 근거: `spec.md` 성공 기준(SC-001~017), `04-test-report.md` 5장
> **줄 단위 커버리지 퍼센트는 재지 않는다**(팀 규칙: 퍼센트 목표 없음, 성공 기준마다 시험 하나 이상, 핵심 규칙은 규칙을 망가뜨려 시험이 실패하는지 확인). 이 문서는 "무엇이 어떤 시험으로 어느 수준까지 확인됐고 무엇이 안 됐는지"를 적는다.
> 수준은 코드(메모리 저장소·가짜 응답), DB(개발 DB), 로컬(화면·서버 함수), 운영(Vercel 배포) 순서로 높다.

## 1. 성공 기준(SC)과 시험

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

## 2. 시험이 있는 곳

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

## 3. 규칙을 망가뜨려 시험이 실패하는지 확인한 것

| 규칙 | 한 일 | 결과 |
|---|---|---|
| 추출 JSON 검증 | 9가지로 망가뜨림(`test_extraction_json`) | 모두 거부 |
| Gmail 연결 | 5가지(state 서명, 유효시간, 라벨 검색어, 만료 표시, 연결 주인) | 시험이 실패함(`features/gmail-connect.md` 7장) |
| 스모크 점검 | 2가지(개발용 로그인 검사 제거, 챗봇 401 기대를 200 허용으로) | 시험이 실패함(PR #134) |

나머지 규칙의 변이 시험은 **미실행**이다.

## 4. 덮지 못하는 것 (미검증)

- 운영(Vercel) 배포 동작: 함수 12개 제한 통과, 크론, 5분 호출의 새 코드.
- 로그인한 사용자 토큰으로 챗봇이 화면에서 답하는 것, 화면의 두 계정 확인(화면 대부분이 아직 가짜 데이터).
- 실제 모델 추출 정확도, 375px·Tab 키·스크린리더.
- 사용자별 Gmail 연결의 실제 구글 동의 왕복.
- 실제 DB 시험(live)의 이번 실행: 시험용 프로젝트가 필요하고 이 저장소의 `.env`는 팀 DB를 가리켜 거부된다. 한솔의 실행 결과는 `features/agreement-screen.md`, `features/langgraph-plan.md`에 있고 재실행은 하지 않았다.

## 5. 갱신 방법

시험 개수는 위 명령의 출력(`Ran N tests ... OK`, `ℹ pass N`)을 그대로 옮기고, 바뀌면 이 문서와 `04-test-report.md`를 같이 고친다.
