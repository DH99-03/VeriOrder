# 기능: 단가 카드 조회 서버 (조각 18의 서버 쪽, F18 · S-09)

## 1. 한 줄 요약
경영·일반 사용자가 거래처와 품목을 고르면, 서버가 가장 최근 합의 단가를 시장 도매 기준가와 견줘 편차, 권장 범위, 근거, "알 수 없는 것", 받은 시각을 돌려준다. 계산은 조각 17의 `domain/price_card.py`가 한다. 화면(S-09)은 지현 몫이다.

## 2. 호출과 상태 코드
`GET /api/price_card?customer_id=<uuid>&product_id=<uuid>` (`Authorization: Bearer <로그인 토큰>`)

| 상태 | 뜻 |
|---|---|
| 200 | 카드. 시세가 없거나 비교할 수 없어도 200이고 이유는 `unknown`에 적힌다 |
| 400 | 거래처나 상품 값이 없거나 uuid가 아님 |
| 401 | 로그인 토큰이 없거나 틀림 |
| 403 | 관리자 역할(IA: 관리자는 S-08만 본다). 관리자일 때는 DB를 읽지 않는다 |
| 404 | 그 거래처·상품의 등록된 주문이 없음 |
| 405 | GET이 아님 |
| 422 | 합의 단가를 기본 단위당으로 바꿀 수 없음(수량 0, 단가 없음 등) |

## 3. 응답 모양
`customer`, `product`, `basis`("시장 도매 기준가(참고)"), `agreed`, `baseline`, `assessment`, `trend`, `market`, `unknown`, `note`. 금액은 소수 둘째 자리 문자열, 편차는 소수 첫째 자리 `%` 문자열이다. `market`에는 읽음·내용 없음·못 읽음(`status_label`)과 받은 시각(`fetched_at`)이 들어 있고, 판정은 색이 아니라 글자(`verdict_label`: 정상·경고)로도 준다.

## 4. 규칙과 구조
- 합의 단가는 그 거래처·품목의 **가장 최근 등록 주문**이다. 기본 단위당 단가 = 단가 × 수량 ÷ 기본 단위 수량.
- 기준가·판정은 `build_price_card`가 한다. 허용 오차나 기준 일수가 비어 있으면 비교하지 않고 이유를 알 수 없는 것에 적는다. 시세 단위가 `product_market_map.market_unit`과 다르면 "단위 불일치"다.
- 합의 단가는 **사용자 토큰으로** `price_card_view`에서 읽고, 회사 설정·시세 연결·시세는 서버 키로 읽는다. 뷰가 안에서 역할과 소유자를 검사한다.
- 파일: `domain/price_card_lookup.py`(환산, 카드 조립), `adapters/supabase_price_card_source.py`(읽기), `entrypoints/price_card.py`(권한·파라미터·응답), `entrypoints/price_card_wiring.py`(조립), `routes/price_card.py`(Vercel 연결). `HttpRequest`에 쿼리가 없어 `api/price_card.py`는 공용 `serve_request` 대신 같은 모양의 처리기를 직접 둔다.
- **마이그레이션 `…000017_price_card_view_cols.sql`**: 뷰 끝에 `quantity`, `unit`을 더하고, 읽는 조건을 "경영은 전체, 일반은 본인 접수 건의 주문만(`owns_order`), 관리자는 못 봄"으로 좁힌다. 이전 조건은 일반·관리자·경영 모두에게 전체를 열어 개별 접수함(IA 8장)과 어긋났다.

## 5. 시험 (2026-10-28)
- `tests/test_price_card_entrypoint.py` 19개, `tests/test_supabase_price_card_source.py` 7개. 전체 `uv run python -m unittest discover tests`는 490개 통과, 14개 건너뜀(이 시험은 PR #81 이전 기준).
- 변이 시험 7개(권한 검사 제거, 관리자 허용, 기본 단위 환산 제거, 시세 단위 환산 제거, 허용 오차 경계 포함 제거, 단위 불일치 감지 제거, 주문 없음 처리 제거)에서 시험이 실패함을 확인했다.

## 6. 아직 하지 못한 것 (미확인)
- 마이그레이션 17은 개발 DB(VeriOrder)에 적용했다. 뷰의 읽는 조건은 `supabase/tests/price_card_view.sql`(롤백)로 시험했고 기대값과 일치했다: 일반 A 1건(본인 것만), 일반 B 1건, 경영 2건(전체), 관리자 0건, 새 열 `quantity`·`unit` 읽힘.
- 시세 줄의 `unit`과 `product_market_map.market_unit`이 같은 글자로 저장되는지 확인하지 못했다. 다르면 모든 카드가 "단위 불일치"로 나온다.
- 실제 주문과 시세로 이 API를 끝까지 불러 보지 못했고(주문 0건), Vercel 배포 환경에서도 호출하지 못했다.
- 화면의 "시험 자료" 표시(FR-039)는 이번 범위 밖이다(미결정).
- 경영이 모든 거래처 단가를 보는 것은 IA의 "경영 읽기 전용" 해석이다. 팀이 다르게 정하면 뷰 조건만 고치면 된다.
