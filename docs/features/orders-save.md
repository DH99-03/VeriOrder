# 기능: 주문 저장 (DB 쪽, 조각 22의 짝)

> 담당 권동현(DB) · 연결 코드 이한솔 · 2026-10-28 · 마이그레이션 `20261028000008_orders_save.sql`, `…000009_orders_save_fixes.sql`
> 확인 수준: **시험함**(개발용 DB `VeriOrder`에서 SQL로 직접 실행, 롤백) · **미확인**.

## 1. 한 줄 요약
도메인이 정한 주문(`Order`)을 **그대로 받아 한 번에 저장**한다. 중복 등록 판단, 바뀐 곳 비교, 내용 검사는 도메인 코드가 하고, DB는 원자성·번호 유일·유효 버전 하나·읽은 뒤 바뀌었으면 거부만 지킨다. 서버 키 전용이다(사용자 토큰으로는 호출할 수 없다).

## 2. 도메인 약속과 DB 호출의 대응
| 도메인(`OrderRepository`) | DB 호출 (`SupabaseRest.rpc`, 서버 키) | 결과 |
|---|---|---|
| `new_order_number()` (`register_order`의 인자) | `next_order_no()` → `"SO-000001"` | 번호만 예약한다. 중간이 비어도 된다 |
| `add(order)` | `add_order({ order_id, order_no, idempotency_key, request_id, customer_id, version })` | 주문 한 줄(`orders`). 중복이면 `duplicate_order` |
| `save_amendment(before, after)` | `amend_order(order_id, before.current_version.version, after.current_version을 version 모양으로)` | 갱신된 주문 한 줄. 읽은 뒤 바뀌었으면 `concurrent_change` |
| `find_by_idempotency_key`, `find_by_request`, `get` | REST 읽기: `orders?select=*,order_versions(*,order_items(*))` 에 `idempotency_key=eq.…`, `request_id=eq.…`, `id=eq.…` | 읽기는 서버 키 또는 사용자 토큰 |

`version` 모양: `{ version, from_request_id, created_at, header{ po_number, ship_to, desired_date, currency }, items[ { product_id, quantity, unit, base_quantity, unit_price, unit_price_krw, fx_rate, fx_as_of, checks } ] }`. 항목의 순서가 줄 번호(`line_no`, 1부터)가 된다.

## 3. 어댑터가 지킬 것 (독립 검토에서 나온 위험)
- 항목은 **반드시 `order by line_no`로 읽는다.** 아니면 도메인의 순서 비교(`current.items == tuple(items)`)가 깨져 같은 내용도 "수정"으로 판정된다. 중첩 읽기는 `order_versions(order_items(...).order=line_no.asc)`.
- 숫자(`Decimal`)는 **문자열로** 보낸다. 부동소수(float)로 보내면 정밀도가 깨진다.
- 시각은 **시간대가 붙은 ISO 문자열**(UTC 권장)로 보낸다. 시간대가 없으면 DB 세션 시간대로 해석되어 밀리고, 읽을 때 시간대 없는 값과 있는 값을 비교하면 파이썬이 오류를 낸다.
- 날짜(`desired_date`, `fx_as_of`)는 `YYYY-MM-DD`만 보낸다.
- `order_id`, `customer_id`, `product_id`, `request_id`는 uuid 형식이어야 한다. `"o-1"` 같은 시험용 값은 `invalid_input`이 된다.
- 첫 버전의 `from_request_id`는 주문의 `request_id`와 같아야 한다(다르면 `invalid_input`). 거래처가 요청의 거래처와 같은지는 DB가 강제하지 않는다(요청의 거래처는 접수 뒤 담당자가 고르는 값이라 도메인이 검사한다).

## 3-1. 개별 접수함 계약 (마이그레이션 `…000014`, 팀 합의 전 임시 기준)
- **`requests.owner_id`가 필수(not null)다.** 접수 건을 만들 때(`.eml` 업로드의 올린 사람, Gmail의 연결한 사람) 담당자의 `profiles.id`를 반드시 넣는다. 안 넣으면 `not_null_violation`으로 거부된다.
- `add_request`의 `p_request`에 **`owner_id`(uuid)를 넣어야 한다.** 없으면 `invalid_input`, 없는 회원이면 `invalid_reference`다. 도메인의 `IntakeRequest`와 `SupabaseRequestRepository.add`(한솔의 조각)가 아직 담당자를 모른다. 담당자 개념을 도메인에 더하는 일은 한솔과 정한다(미결정).
- 서버 키로 저장하는 `add_order`, `amend_order`는 그대로 서버 키로 부른다. 대신 주문을 수정하는 요청(`from_request_id`)의 담당자가 그 주문을 처음 만든 요청의 담당자와 달라야 하는 경우는 없다. 다르면 `forbidden: 다른 담당자의 접수 건으로 주문을 바꿀 수 없습니다`가 난다(`order_versions` 삽입 트리거).
- 주문·합의·메일은 소유자 본인만 읽는다(사용자 토큰으로 읽을 때). 서버 키는 모든 줄을 읽으므로 **서버가 사용자 대신 읽어 줄 때는 `owner_id`로 직접 걸러야 한다.** 챗봇 조회가 여기에 해당한다.
- 접수 건의 `owner_id`는 바꿀 수 없다. 상태 변경(`transition_request`)은 사용자 토큰으로 부를 때 소유자 본인만 된다. 서버 키는 시스템으로 본다.
- 실제 DB 시험(`tests/test_supabase_live_orders.py`)처럼 `requests`를 직접 넣는 곳은 시험용 담당자(`profiles`)를 먼저 만들어 `owner_id`를 넘겨야 한다. 이 시험 파일은 한솔의 조각이라 고치지 않았다.
- 규칙 시험: `supabase/tests/owner_rls.sql`(끝에서 되돌아가므로 DB에 남지 않는다).

## 4. 오류 앞부분과 도메인 오류의 대응
| 오류 앞부분 | 뜻 | 도메인에서 |
|---|---|---|
| `duplicate_order` | 등록 키·요청·주문 번호·id 중 하나가 이미 있음(동시 요청 포함) | `DuplicateOrderError`(그러면 도메인이 키로 다시 조회해 기존 주문을 돌려줌) |
| `concurrent_change` | 읽은 뒤 다른 수정이 먼저 됨 | `ConcurrentChangeError` |
| `invalid_input` | 형식·내용이 맞지 않음(항목 없음, 음수, 날짜 형식, 버전 번호 등) | `OrderValidationError` |
| `invalid_reference` | 요청·거래처·상품이 없음 | `OrderValidationError` 또는 별도 종류(한솔이 정함) |
| `not_found` | 주문이 없음 | `KeyError` |
| `forbidden` | 사용자 토큰으로 불렀음 | 연결 설정 오류로 따로 처리(사용자에게 보이지 않음) |

## 5. 흐름과 멱등성
`승인 → 처리 중 → (next_order_no → add_order) → 완료`. `완료`는 주문이 있어야 한다(`transition_request`). 주문은 만들었는데 완료 처리가 실패해도 같은 등록 키로 다시 부르면 도메인이 기존 주문을 찾아 완료한다. 각 함수는 한 거래라 중간에 끊겨도 반쯤 쓴 주문이 남지 않는다.

## 6. 시험 (2026-10-28, 실제 DB, 롤백)
- 저장: 번호 예약, 주문+버전+항목 2개 저장, 항목 순서·`checks`·헤더 보존, 저장 뒤 요청 `완료`.
- 거부: 같은 키·같은 요청·같은 번호 중복, 빈 항목, 없는 거래처, 잘못된 날짜, 음수 수량, 첫 버전이 1이 아님, 주문 번호 누락, 첫 버전의 요청 불일치, 항목 `checks`가 객체가 아님, 읽은 버전 없음, 오래된 읽은 버전, 잘못된 다음 버전, 없는 주문, 같은 줄 번호 중복, 사용자 토큰으로 호출.
- 수정: 새 버전 저장, 이전 버전은 `대체됨`으로 남고 이전 헤더·항목 보존, `orders` 헤더 사본 갱신. 수정 중 실패하면 이전 버전이 그대로 유효(원자성).
- 권한: `authenticated`·`anon`은 실행 불가, `service_role`만 가능(함수를 바꿔 끼운 뒤에도 유지).
- 시험 뒤 주문·버전·항목 0줄, 시퀀스를 되돌림.

## 7. 확인하지 못한 것
- **진짜 동시 실행**(두 연결이 같은 순간에 부르는 경우)은 시험하지 못했다. 유일 제약과 행 잠금(`for update`)으로 설계했고 독립 검토도 같은 결론이지만 실제로 겨뤄 보지는 않았다.
- 어댑터를 거친 저장(한솔의 조각 22)과 도메인 시험을 DB에 겨루는 계약 시험은 아직 없다.
- 데이터가 있는 DB에는 8번을 적용하지 않는다(`line_no` 추가가 실패할 수 있음). 지금은 모든 DB가 비어 있다.
