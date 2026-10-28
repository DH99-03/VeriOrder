# 04. 시험 보고서 (`04-test-report.md`)

> 상태: **초안** · 작성일 2026-10-27 · 작성: 동현(Claude 보조) · 평가표 제출 파일 (없으면 테스트가 최대 3점으로 제한됨)
> 근거: `spec.md` 성공 기준 SC-001~017·예외 EC-1~14, `test-data.md`, `data-source.md`, `03-data-or-automation.md`.
> **"실제 결과"는 실행해서 본 것만 적는다.** 실행하지 않은 것은 **미실행**, 할 수 없었던 것은 **미검증**이다. 가상 자료로 잰 값은 실제 현업 성과가 아니다(`CLAUDE.md` 6-3).

## 1. 요약

| 항목 | 결과 |
|---|---|
| 단위 시험(파이썬 `unittest`) | **331개 실행, 331개 통과, 실패 0** (1.4초, 2026-10-28, `kdh/market-history`에 최신 `main`(#69까지)을 합친 상태. 처음 `bb9ca2a` 기준 85개 → 조각이 머지될 때마다 늘었다) |
| 외부 API 직접 시험 | Frankfurter·metalcharts·Gmail **시험함**(3장). aT는 키 승인 대기라 **미실행** |
| 평가표 5종(정상·경계값·데이터 오류·저장·권한) | 5종 모두 시험 항목이 있음. **저장과 권한은 메모리 저장소 단위 시험까지만 통과, DB(Supabase)·서버 권한은 미검증** (2장) |
| 화면 시험(브라우저, 375px, Tab) | **미실행**(화면 구현 전) |
| 추출 정확도(실제 Claude 호출) | **미검증**(호출한 적 없음) |

**실행 명령:** `uv sync` 뒤 `uv run python -m unittest discover tests -v`. 통과 개수는 출력의 `Ran 331 tests ... OK`를 그대로 옮겼다.

## 2. 평가표 5종 시험

종류마다 한 개 이상 실제로 돌린 시험이 있는지 본다. "실행"은 위 명령으로 통과를 본 것이다.

| # | 종류 | 시험 | 기대 결과 | 실제 결과 | 근거 |
|---|---|---|---|---|---|
| T01 | 정상 | 정상 메일을 읽어 값마다 근거 위치가 붙는다 (`test_maps_values_with_their_source_locations`, `test_every_example_round_trips_unchanged`) | 값과 위치(쪽·셀·문장)가 같이 나온다. 예시 JSON 3개가 형식을 통과한다 | **통과**(실행) | SC-002, FR-003 |
| T02 | 정상 | 새 메일이 접수되어 '신청' 상태가 된다 (`test_new_mail_becomes_request_in_application_status`) | 요청 상태 '신청', 접수 건 1건 | **통과**(실행) | FR-001 |
| T03 | 정상 | 정상 시세가 읽히고 시계열로 보인다 (`fixtures/prices/onion_series_normal.json`, P1) | 상태 `읽음`, 받은 시각, 7일치 날짜순, "시험 자료" 표시 | **일부 통과**: 수집·저장은 실제 호출(KAMIS 16품목·환율·금속 77줄 저장)과 단위 시험으로 확인함. 화면의 7일치 표시와 "시험 자료" 표시는 **미실행** | F17 |
| T04 | 경계값 | 단가가 허용 오차와 정확히 같은 값 (`fixtures/broken/boundary_flat_1200.json`, B6) | 기준가 1,200원, ±10% → 1,320원 **정상**, 1,321원 **경고** | **통과**(실행, 코드 수준: `test_exactly_on_the_boundary_is_normal` 1,320·1,080 정상, `test_just_outside_the_boundary_is_flagged_with_evidence` 1,321·1,079 경고+근거. 시험은 코드 안의 값을 쓰며 `boundary_flat_1200.json` 파일을 읽지는 않음) | SC-013, EC-13, Q-4 |
| T05 | 경계값 | 빈 본문 메일, 빈 값 (`test_empty_body_mail_is_still_received`, `test_empty_mail_does_not_call_model`) | 빈 본문 메일도 접수된다. 내용이 없으면 모델을 부르지 않는다 | **통과**(실행) | EC-7 |
| T06 | 데이터 오류 | 발신자 없는 메일, 깨진 바이트 (`test_missing_sender_raises_error_with_cause_and_hint`, `test_garbage_bytes_raise_parse_error`, `test_unreadable_mail_raises_and_stores_nothing`) | 원인과 해결 힌트가 있는 오류. **아무것도 저장하지 않는다** | **통과**(실행) | EC-7 |
| T07 | 데이터 오류 | 모델 실패·엉뚱한 답이 빈 등록으로 이어지지 않는다 (`test_model_failure_returns_empty_order_needing_review`, `test_malformed_answer_is_treated_like_failure`, `test_unknown_source_id_marks_value_ambiguous_without_source`) | 빈 주문 + "확인 필요". 없는 번호는 `ambiguous`로 표시 | **통과**(실행) | SC-014, EC-2 |
| T08 | 데이터 오류 | 잘못된 추출 JSON 거부(9개: 헤더 칸 빠짐, 값은 없는데 근거 있음, 모르는 종류, 숫자 값 등) | 모두 거부된다 | **통과**(실행) | `extraction.schema.json` |
| T09 | 데이터 오류 | 시세 내용 없음·못 읽음 (`fixtures/broken/empty.json` B1, `api_failure.json` B2) | "자료가 없습니다"(0 아님) / 지난 값 + "못 읽었습니다" | **통과**(코드·DB 수준, 실제 응답 `001`과 서버 오류 실제 시험). 화면 표시는 **미실행** | SC-012, EC-12 |
| T10 | 저장 | 같은 Message-ID는 한 건만 남는다 (`test_same_message_id_creates_no_new_request`, `test_concurrent_duplicate_is_reported_as_duplicate`) | 새 접수 없음, "이미 접수된 메일" | **통과**(실행, **메모리 저장소**) | SC-001, EC-1 |
| T11 | 저장 | 상태 변경마다 요청 기록이 한 줄 추가되고 고칠 수 없다 (`test_full_flow_records_one_history_line_per_change`, `test_history_returned_to_callers_cannot_change_the_record`) | 변경 수만큼 줄이 늘고, 돌려받은 기록을 바꿔도 원본이 안 변한다 | **통과**(실행, **메모리 저장소**) | FR-023 |
| T12 | 저장 | 읽은 뒤 다른 쪽이 먼저 바꾸면 쓰기를 거부한다 (`test_stale_write_is_refused`, `test_second_approval_is_refused_and_leaves_one_approval_line`) | 거부되고 승인 줄은 하나 | **통과**(실행, **메모리 저장소**) | EC-9 |
| T13 | 저장 | Supabase에 접수·상태·기록이 저장되고 유일 제약이 걸린다 | 같은 Message-ID가 DB에서도 한 건 | **일부 통과**: 개발용 DB(`VeriOrder`)에서 SQL로 직접 실행해 같은 Message-ID 거부, 접수 시 기록 첫 줄 자동 생성, 기록 수정·삭제 거부를 확인함(2026-10-27, PR #53, 시험 데이터는 롤백). **앱 코드(어댑터 #22)를 거친 저장은 미검증** | FR-001·002 |
| T17 | 저장 | 같은 등록 요청을 같은 키로 다시 보내도 주문은 한 건이다 (`test_calling_again_with_the_same_key_changes_nothing`, `test_success_creates_the_order_and_completes_the_request_with_its_number`, `test_invalid_input_keeps_processing_and_records_the_failure`, `test_retry_after_a_failure_can_still_complete`) | 주문 1건, 실패하면 '처리 중'에 두고 사유 기록, 재시도로 완료 가능 | **통과**(실행, **메모리 저장소**) | FR-013, 022 |
| T18 | 정상 | 시세 수집을 실제로 호출해 DB에 저장한다 (`scripts/collect_market.py`) | KAMIS 16품목 74줄 + 환율 1줄 + 금속 2줄, 약 6초 | **통과**(실행 2026-10-28, 개발용 DB `VeriOrder`. 서울 가락도매 양파 1,253원/kg 등) | F14b, F17, FR-033·036 |
| T19 | 저장 | 같은 수집을 두 번 실행한다 | 줄 수가 77줄 그대로이고 받은 시각만 갱신된다 | **통과**(실제 실행, 77줄 → 77줄) | FR-036 |
| T20 | 데이터 오류 | KAMIS가 서버 오류일 때 (오류는 코드로 흉내, DB는 실제) | 16품목이 `못 읽음`(사유 기록)으로 남고 읽은 값 74줄은 그대로. 이후 수집이 성공하면 판정이 다시 `읽음`으로 돌아온다 | **통과**(실제 실행. 낡은 실패 표시가 남는 결함을 이 시험에서 발견해 고침) | SC-012, FR-034 |
| T21 | 데이터 오류 | 자료 없음 `001` (감자 00, 당근 00, 깐마늘 258/01, 오이 가시계통) | `내용 없음`으로 저장, 0원으로 보이지 않음 | **통과**(실제 응답 4건 확인, 단위 시험) | FR-034 |
| T22 | 권한 | 공개 키로 `products` 읽기와 시세 저장 함수 호출 | 둘 다 거부(401) | **통과**(실제 호출) | FR-024 |
| T23 | 정상 | 과거 시세 채우기를 실제로 실행한다 (`scripts/backfill_market.py`) | 환율 1년, 금속 30일, KAMIS 16품목 90일이 저장된다 | **통과**(실행 2026-10-28, 개발용 DB `VeriOrder`: 총 1,804줄, 읽음 아닌 줄 0). KAMIS는 218초 | F14b, F17, FR-036 |
| T24 | 저장 | 채우기를 두 번 중단하고 다시 실행한다 (멱등) | 이어서 채워지고 줄이 중복되지 않는다 | **통과**(실제 실행: 1,804줄 = 서로 다른 키 1,804개) | FR-036 |
| T14 | 권한 | 일반만 승인·반려, 시스템만 처리 중→완료 (`test_only_general_can_approve_or_reject`, `test_system_moves_approved_to_processing_but_general_cannot`) | 다른 역할은 거부 | **통과**(실행, 코드 수준) | FR-011, 024 |
| T15 | 권한 | 신청→완료 건너뛰기, 사유 없는 반려, 완료·반려 다시 열기 (`test_skipping_steps_is_refused`, `test_reject_requires_reason`, `test_rejected_and_completed_requests_are_never_reopened`, `test_complete_requires_order_number`) | 모두 거부 | **통과**(실행, 코드 수준) | SC-008, SC-015, EC-8 |
| T16 | 권한 | 일반 계정이 `/admin`, 경영 계정이 `/inbox`를 주소로 직접 입력 | 서버가 **내용을 보내지 않는다** | **일부 통과**: DB 수준만 확인함 — `VeriOrder`에서 경영 역할로 요청 표 조회 0줄, 익명(공개 키) 조회 거부, 일반이 요청 상태를 직접 수정 거부, 관리자·경영의 승인 거부(2026-10-27, SQL로 역할을 흉내 내 실행). **`/admin`·`/inbox` 주소를 직접 입력하는 화면 시험은 미실행**(로그인·화면 구현 전) | SC-009, EC-11 |

- **5종 점검:** 정상(T01·T02), 경계값(T04·T05), 데이터 오류(T06~T09), 저장(T10~T13), 권한(T14~T16). 실행해서 통과한 것은 종류마다 있다. 다만 DB 저장(T13), 서버 권한(T16)은 아직 **일부만 확인**이라 "5종 모두 통과"라고 쓰지 않는다.
- 위 "통과(실행)"는 **코드 수준·메모리 저장소**다. "화면과 DB 양쪽에서 막는다"(FR-024)는 DB·화면이 생긴 뒤 다시 시험해야 한다.
- 핵심 규칙은 규칙을 망가뜨려 시험이 실패하는지 확인한다(변이 시험). 추출 JSON 검증은 9가지(`test_extraction_json`)로 망가뜨려 **모두 거부**됨을 확인했다(T08). 나머지 규칙의 변이 시험은 **미실행**.

## 3. 외부 API 직접 시험 (2026-10-27, 시험용 계정·가상 자료)

| # | 대상 | 한 일 | 결과 |
|---|---|---|---|
| A1 | Frankfurter | v1·v2 최신 환율, 일요일 요청 | v1 기준일 10-26 = 1,325.28, v2 기준일 10-27 = 1,324.74. **둘이 달랐다.** 일요일은 직전 영업일 값. 틀린 통화는 v1 404, v2 422 |
| A2 | metalcharts | 가격 조회 3회(월 200회 중) | `User-Agent` 없으면 403(1010), 넣으면 정상. 구리 `HG` USD/lb, 알루미늄 `ALI` USD/mt. 틀린 키 401. 429·빈 응답은 **미실행** |
| A3 | Gmail 읽기 | 로그인·허용 뒤 목록·본문·첨부 | 성공(`gmail.readonly`) |
| A4 | Gmail 감지 | 다른 계정에서 가상 메일 발송(CSV 첨부) | **10초 간격 확인의 첫 확인에 감지**(17:58:21 → 17:58:31), 첨부 크기 일치 |
| A5 | Gmail 형식 | 엑셀 + PDF 첨부 한 통 | 10초 안에 감지, 두 첨부 크기 일치, 저장한 `.eml`에서 꺼낸 첨부는 원본과 **해시 일치** |
| A6 | Gmail 스크립트 자체 시험 | `scripts/selftest_gmail_fetch.py` | 다시 돌려 **종료 코드 0**(출력 없음, 개수 표시가 없어 통과 개수는 **미확인**) |
| A7 | aT | — | **미실행**(키 승인 대기) |

**아직 못 한 시험:** 구글 푸시(Pub/Sub), 1분 간격 장시간 감시, 토큰 7일 만료, euc-kr 메일, 한글 PDF, 큰 첨부, 기준 historyId 만료(404) 재현.

## 4. 시험 자료와 기대 결과 (`test-data.md` 연결)

| 자료 | 종류 | 시험 번호 | 실제 결과 |
|---|---|---|---|
| P1 `onion_series_normal` | 정상 | T03 | 파일은 미사용. 같은 규칙을 실제 호출로 확인(T18) |
| P2 `onion_series_spike` | 정상(위험 상황) | — | 미실행 |
| P3 `metals_normal` | 정상(단위 환산) | — | 미실행 |
| X1 `usd_krw_normal` | 정상 | — | 미실행 |
| B6 `boundary_flat_1200` | 경계값 | T04 | 같은 값을 코드 안에서 시험해 통과(파일 자체는 미사용) |
| B1 `empty`, B2 `api_failure`, B3 `unit_mismatch` | 데이터 오류 | T09 | B1·B2는 같은 상황을 코드로 시험해 통과(파일은 미사용), B3는 미실행 |
| B4 `negative_price`, B5 `duplicate_date`, B7 `metals_stale` | 데이터 오류 | — | 기대 결과 **미결정** |
| `fixtures/mail/*.eml` 6개 | 정상·누락·수정·중복·깨짐 | T02·T05·T06·T10 | 일부 단위 시험에서 사용됨(위 표) |

## 5. 성공 기준(SC) 상태

| SC | 상태 | 비고 |
|---|---|---|
| 001 같은 메일 한 번만 | 코드 통과(T10), DB 미검증 | |
| 002 값마다 근거 | 코드 통과(T01), 실제 모델 미검증 | |
| 003 단위 누락 안 채움 | 코드 통과(`test_missing_unit_is_flagged_not_filled`, `test_missing_unit_is_not_filled_and_needs_review`) | 화면 확인은 미실행 |
| 004 같은 입력 같은 결과 | 코드 통과(`test_same_input_gives_same_result` 두 곳) | 검증 코드는 #7 |
| 005·006 수정·중복 | 코드 통과(`test_amendment`, `test_comparable`, 판정만 하고 새 버전은 담당자 승인) | 화면·DB 미검증 |
| 007 승인 전 발송 0건 | 코드 통과(`test_nothing_is_sent_before_approval`, `test_rejected_mail_is_never_sent`, `test_whole_flow_sends_nothing_until_a_person_approves`) | 실제 메일 발송은 안 함(가짜 발송기). 화면 미검증 |
| 008 반려·완료 규칙 | 코드 통과(T15) | |
| 009 서버 권한 | **미실행**(T16) | |
| 010·011 챗봇 | **미실행** | |
| 012 외부 값 실패 표시 | 코드·DB 수준 통과(T09, T20, T21). 화면 미실행 | |
| 013 허용 오차 경계 | 코드 통과(T04) | 허용 오차 값(10%)은 시험용 가정 |
| 014 LLM 실패 ≠ 빈 등록 | 코드 통과(T07) | |
| 015 상태 규칙 | 코드 통과(T15), 화면·DB 미검증 | |
| 016 375px·Tab | **미실행**(직접 시험, 화면 구현 전) | |
| 017 기존 기능 유지 | 해당 없음(첫 구현). 조각마다 이전 시험이 계속 통과해야 함 | 지금 331개 통과가 기준선 |

## 6. 직접 확인 기록 (ego lite 브라우저, 화면 구현 뒤)

| # | 확인 | 기기·폭 | 결과 | 확인한 사람·날짜 |
|---|---|---|---|---|
| H1 | 375px 폭에서 가로 스크롤 없음 | 375px | 미실행 | |
| H2 | Tab 키만으로 업로드 → 확인 → 승인 | 데스크톱 | 미실행 | |
| H3 | 일반 계정 `/admin`, 경영 계정 `/inbox` 직접 입력 | 데스크톱 | 미실행 | |
| H4 | 시험 자료 표시와 세 경우 표시 | 데스크톱·375px | 미실행 | |
| H5 | 스크린리더 | — | **미검증**(기기 없음) | |

## 7. 실패 → 수정 → 재시험 기록

지금까지 **시험 실패 기록 없음**(331개 모두 통과). 실패가 나면 아래 표에 한 줄씩 **추가만** 한다(예전 줄은 지우지 않는다). 머지 뒤 생긴 오류는 `docs/debug-note.md`에도 남긴다.

| 날짜 | 시험 | 실패 내용 | 고친 것 | 재시험 결과 |
|---|---|---|---|---|
| | | | | |

개발 중에 겪은 문제 중 시험이 아니라 시험 **준비**에서 나온 것: metalcharts `403 1010`(→ `User-Agent` 추가), Gmail `400 redirect_uri_mismatch`(→ 웹 앱 유형, 등록한 포트 사용). 둘 다 재호출로 해결을 확인했다.

## 8. QA 시트와 제출 전 점검

- QA List 시트 링크: **미정**(강사 질문 10번 답 후 기록). Claude가 직접 한 QA와 사람이 한 번 더 확인할 목록은 구현이 끝난 뒤 `qa-sheet`로 만든다.
- 제출 전 다시 돌릴 것: 331개 단위 시험(개수 변화 확인), T09·T13·T16, 화면 직접 확인 H1~H4.
- 평가표 `04-test-report` 점검: 시험 5개 이상(이 문서 T01~T24), 종류 5종, 실제 결과 칸, 미검증 명시 — 충족. **실제로 통과한 시험이 늘어야** 점수에 도움이 된다.
