# ERD 규칙: 상태·권한·제약·미결정

> `docs/ERD.md`(원칙, 표 설명, 관계도)와 한 묶음이다. 파일 하나가 300줄을 넘지 않게 나누었다. 절 번호는 ERD.md에 이어서 5절부터다.
> 상태: **초안 (동현 작성, Claude 보조, 팀 검토 전)** · 작성일 2026-10-27 · `plan.md` #2
> **표기:** 확정(spec·PRD가 정함) · **제안**(이 문서가 정함, 팀 확인 필요) · **미결정**.

## 5. 요청 상태를 DB에서 막는 방법

상태 순서와 조건은 `spec.md` 3-5 표를 따른다. DB에서는 이렇게 지킨다(**제안**).

| 규칙 | 지키는 방법 |
|---|---|
| 다섯 가지 상태만 | `status`를 enum으로 둔다 |
| 정해진 순서로만 바뀜, 건너뛰기 거부 | 상태 변경은 **서버 함수(`transition_request`)로만** 한다. `requests`는 일반 계정이 직접 `update`하지 못하게 RLS로 막는다. 함수가 허용 전이표(신청→승인, 신청→반려, 승인→처리 중, 처리 중→완료)를 검사한다 |
| 반려는 사유 필수 | 함수가 `reject_reason`이 비면 거부, `check` 제약으로 이중 확인 |
| 한 건은 한 담당자만(spec Q-3) | 승인 때 `update ... where status = 'requested'`를 쓰고 바뀐 줄이 1이 아니면 두 번째 승인을 거부한다 |
| 결과 없이 완료 불가 | `done`으로 바꿀 때 `orders`가 있는지 함수가 확인 |
| 처리 중 등록 실패(spec Q-2) | **제안(한솔)**: 별도 함수 `record_processing_failure`가 맡는다. 상태는 `processing`에 그대로 두고 `requests.failure_reason`을 채우며, `request_events`에 `from_status = to_status = processing`, `reason`에 실패 사유로 한 줄을 더한다. 재시도는 같은 함수와 `transition_request`(처리 중→완료)로 한다. 허용 전이표(`transition_request`)에는 `processing→processing`을 넣지 않고 이 함수만 쓴다 |
| 반려·완료는 다시 열지 않음 | 두 상태에서 나가는 전이가 허용표에 없다 |
| 바뀔 때마다 기록 | 함수가 같은 거래 안에서 `request_events`에 한 줄을 더한다 |
| 기록은 추가만 | `request_events`에 `insert`만 허용하고 `update`·`delete` 정책을 만들지 않는다 |
| 같은 주문 요청을 두 번 보내도 한 건 | `orders.idempotency_key` 유일 제약. 중복 등록을 알아보고 기존 주문을 돌려주는 일은 **도메인 코드**가 하고 DB는 유일 제약으로 막기만 한다 |
| 주문은 한 번에 저장(**제안**, 한솔 조각 22) | 서버 키 전용 함수 3개. `next_order_no()`는 번호를 예약하고(`SO-000001`, 빈 번호 허용), `add_order(json)`은 주문+1번 버전+항목을 한 거래로 저장하며, `amend_order(주문 id, 읽은 버전, 새 버전 json)`는 주문 행을 잠그고 이전 유효 버전을 먼저 "대체됨"으로 바꾼 뒤 새 버전을 더한다. 읽은 뒤 바뀌었으면 거부한다. 오류 앞부분: `duplicate_order`, `concurrent_change`, `invalid_input`, `invalid_reference`, `not_found`, `forbidden` |
| 합의 사실은 값을 고칠 수 없다(**제안**, B-13) | `agreements`는 `record_agreement` 함수(일반만)로만 쓴다. 같은 거래처·상품·종류의 유효한 줄을 "대체됨"으로 바꾸고 새 줄을 더한다. 트리거가 값 수정·삭제·되살리기를 막고, 부분 유일 색인이 유효한 줄을 하나로 지킨다 |

## 6. 권한 (RLS)

역할은 PRD 10.1과 `spec.md` 3-6을 따른다. **쓰기는 서버 함수가 하고 화면은 읽기 위주**다. 칸의 `읽`은 읽기, `쓰`는 서버 함수를 거친 쓰기다. 관리자의 "점검용 읽기"는 spec의 제안이다.

| 표 | 일반(영업지원팀) | 관리자(서비스 개발자) | 경영(읽기 전용) |
|---|---|---|---|
| `profiles` | 본인 읽 | **전체 읽, 역할 쓰** | 본인 읽 |
| `mail_connections` | 본인 읽·쓰 | 읽(점검, 토큰 제외) | 없음 |
| `mail_connection_secrets` | **없음(서버만)** | 없음 | 없음 |
| `mail_messages`, `mail_attachments`, `requests`, `request_lines`, `extractions` | 읽·쓰 | 읽(점검) | 없음 |
| `request_events` | 읽 | 읽 | 없음 (**추가는 서버만, 수정·삭제 누구도 못 함**) |
| `orders`, `order_versions`, `order_items` | 읽·쓰 | 읽(점검) | 읽기 전용 뷰만 |
| `outbound_mails` | 읽·승인 | 읽(점검) | 없음 |
| `company_settings`, `customers`, `customer_senders`, `products`, `product_*` | 읽·쓰 | 읽 | 읽기 전용 뷰만 |
| `agreements` | 읽 (**쓰기는 `record_agreement`, 일반만**) | 읽(점검) | 없음 |
| `market_readings` | 읽 | 읽 | 읽 |

- **경영은 분석 화면(S-09)만 본다**(FR-028). 단가 카드에 필요한 주문 이력과 상품 이름은 표를 직접 열지 않고 **읽기 전용 뷰**(예: `price_card_view`)로 준다. 주소를 직접 쳐도 다른 화면은 서버가 막는다.
- **비밀 키 규칙:** 브라우저에는 project URL과 publishable 키만 둔다. secret 키(옛 service_role)는 RLS를 건너뛰므로 서버 환경변수에만 둔다(`CLAUDE.md` 5장).
- **관리자의 메일 내용 열람 범위는 미결정**이다(`intent-gmail-connect.md` Q2). 위 표는 PRD 10.1대로 "점검용 읽기"로 두었다.

## 7. 제약과 색인 (제안)

| 대상 | 제약 |
|---|---|
| `mail_messages.message_id` | 유일 |
| `requests.mail_message_id` | 유일 |
| `orders.request_id`, `orders.order_no`, `orders.idempotency_key` | 각각 유일 |
| `(order_versions.order_id, version)`, `(request_lines.request_id, line_no)` | 유일 |
| `(market_readings.source, item_code, as_of)` | 유일 |
| `customer_senders.address`, `product_aliases.alias` | 유일 |
| `quantity`, `unit_price`, `contract_price`, `factor` | 0 이상(음수 거부) |
| `requests.reject_reason` | `status = 'rejected'`이면 비어 있지 않음 |
| `agreements` | 유효한 줄은 (거래처, 상품, 종류)마다 하나, 단가·수량 0 이상, 근거 메일 필수, 단가·수량·납기는 값 필수 |
| 색인 | `requests(status, created_at)`, `request_events(request_id, created_at)`, `market_readings(source, item_code, as_of desc)` |

## 8. 시작 자료와 이후 작업

- **관리자 첫 계정:** DB에 한 번 직접 넣고 절차를 README에 적는다(`spec.md` Q-10). 그 뒤 역할은 관리자만 바꾼다.
- **시험 자료:** `fixtures/catalog/`(상품 20개, 거래처 3곳), `fixtures/prices`, `fixtures/fx`, `fixtures/broken`을 DB에 넣는 시험 모드는 이후 조각에서 만든다.
- **메일 원문 저장소:** Storage 버킷 `mail-raw`(비공개, 사용자용 정책 없음, 서버 키만). 경로는 `{mail_message_id}/original.eml`, 첨부는 `{mail_message_id}/{파일이름}`.
- **다음:** 이 ERD가 합의되면 마이그레이션 SQL을 만들고 시험 프로젝트(운영이 아닌)에서 먼저 적용한다. 마이그레이션은 **적용한 뒤에는 고치지 않고** 새 파일로 더한다.

## 9. 미결정과 확인 필요

| # | 항목 | 지금의 가정 | 정할 사람 |
|---|---|---|---|
| 1 | 접수함이 회사 공용인지 사용자별인지 | **공용**(PRD "한 건을 한 담당자만"). 메일 연결자는 `mail_connections`로 추적 | 팀 |
| 2 | 관리자가 메일 내용을 볼 수 있나 | 점검용 읽기(PRD 10.1) | 팀 |
| 3 | 메일 토큰 암호화 방식 | 미결정(`mail_connection_secrets.refresh_token_encrypted`) | 동현 |
| 4 | 추출 JSON 형식 | **확정**(`fixtures/extraction/extraction.schema.json`, PR #47). `extractions.raw_json`에 그대로 보관, 헤더 값은 `requests.header`(제안), 줄은 `request_lines`와 칸별 근거 `evidence`에 둔다 | 동현·한솔 |
| 5 | 기준가 일수, 허용 오차 값 | 시험은 3일·10% 가정 | 팀 |
| 6 | 같은 날짜 시세가 두 번 올 때 | 한 줄만 남김(어느 값을 쓸지 미결정) | 팀 |
| 7 | 메일 원문을 Storage에 둘지 DB에 둘지 | Storage(`raw_path`) | 동현 |
| 8 | 챗봇 대화 저장 | 이번 범위 밖(`spec.md` 5장)이라 표 없음 | 팀 |
| 9 | 원문 보관 기간·삭제 정책 | 미정(NFR-005) | 팀 |
| 10 | 상태 값을 영어 코드로 저장하는 것 | 화면에서 한국어로 보임 | 팀 |
| 11 | 합의 사실을 저장하는 화면 위치와 AI의 "합의 후보 제안" | 화면은 S-03 안의 버튼(제안), 후보 제안은 범위 밖(`spec.md` Q-13) | 팀 |

## 10. 문서 연결

- `spec.md` 3-10(핵심 개체)의 개체를 모두 이 표로 옮겼다. 개체 → 표: 회원 `profiles`, 접수 건 `requests`, 요청 기록 `request_events`, 메일 원문·추출값 `mail_messages`·`extractions`·`request_lines`, 주문·항목·버전 `orders`·`order_versions`·`order_items`, 거래처·상품·별칭 `customers`·`products`·`product_aliases`, 회사 설정 `company_settings`, 시세 값 `market_readings`, 승인 대기 메일 `outbound_mails`.
- 이 ERD에서 새로 더한 표: `mail_connections`·`mail_connection_secrets`(Gmail 연결, B안 제안), `product_units`·`product_market_map`(단위 환산·시세 매핑, F10), `agreements`(합의 사실, B-13 제안).
- 합의되면 PRD 표 이름과 `spec.md` 3-10의 개체 이름을 이 문서에 맞춘다.
