# ERD: 주문 메일 처리 + 거래 메일 조회 챗봇

> 상태: **초안 (동현 작성, Claude 보조, 팀 검토 전)** · 작성일 2026-10-27 · `plan.md` #2(`kdh/db-order-api`)
> DB는 **Supabase(Postgres)**, 권한은 **RLS와 서버 함수 양쪽**(PRD 10.4, D15, `spec.md` FR-024).
> 기준: `prd.md` v0.4.5, `spec.md` 3-5·3-6·3-10, `IA.md`, 가이드 6장(표 여섯). 마이그레이션 SQL은 `supabase/migrations/`에 있고 개발용 프로젝트에 적용해 시험했다(PR #53). 시험 자료 투입은 `supabase/seed/catalog.sql`.
> **표기:** 확정(spec·PRD가 정함) · **제안**(이 문서가 정함, 팀 확인 필요) · **미결정**.

## 1. 설계 원칙

1. **상태·기록은 DB가 지킨다.** 요청 상태는 5가지뿐이고 정해진 순서로만 바뀐다. 화면만이 아니라 DB(RLS·서버 함수)에서도 막는다(FR-020~024).
2. **요청 기록은 추가만 한다.** 수정·삭제를 막는다(FR-023).
3. **바뀐 값은 지우지 않는다.** 이전 값은 "대체됨"으로 남긴다(FR-014). 주문은 버전으로 쌓는다.
4. **외부 값에는 받은 시각이 붙는다.** 시세와 환율은 기준 시각과 받은 시각을 따로 저장하고, 못 읽음·내용 없음도 행으로 남긴다(FR-033·034).
5. **키·토큰은 화면에서 읽을 수 없는 표에만 둔다.** 브라우저(publishable 키)로는 닿지 않게 RLS로 막는다.
6. **식별자는 영어(snake_case), 화면 문구는 한국어.** 상태 값은 영어 코드로 저장하고 화면에서 한국어로 보인다.

## 2. 가이드의 표 여섯과 우리 표

| 가이드의 표 | 한 줄이 뜻하는 것 | 우리 표 |
|---|---|---|
| 사람 | Google로 처음 들어온 한 사람 | `profiles` |
| 받은 데이터 | 서버가 바깥에서 한 번 읽은 값 | `mail_messages`(메일 원문), `market_readings`(시세·환율) |
| 회원 입력 | 회원이 직접 넣은 기록 | `company_settings`, `customers`, `products`, `product_aliases`, `product_units`, `product_market_map`, `request_lines`(담당자가 고친 값), `agreements`(담당자가 확인한 합의 사실) |
| 우리 업무 자료 | 팀이 만든 가상 업무 자료 | `customers`, `products`(+ 별칭·단위), 주문(`orders`, `order_versions`, `order_items`) |
| 요청 | 신청 한 건 | `requests`(주문 메일 한 통 = 요청 카드 한 건) |
| 요청 기록 | 상태가 한 번 바뀐 일 | `request_events` |

## 3. 관계도

```mermaid
erDiagram
  profiles ||--o{ mail_connections : "연결한다"
  mail_connections ||--|| mail_connection_secrets : "토큰"
  mail_connections |o--o{ mail_messages : "받아 온다"
  mail_messages ||--o{ mail_attachments : "첨부"
  mail_messages ||--|| requests : "접수 건"
  customers ||--o{ customer_senders : "발신 주소"
  customers |o--o{ requests : "식별"
  profiles |o--o{ requests : "승인한다"
  requests ||--o{ extractions : "추출 원본"
  requests ||--o{ request_lines : "줄"
  requests ||--o{ request_events : "기록"
  profiles |o--o{ request_events : "바꾼 사람"
  requests ||--o{ outbound_mails : "질문 초안"
  requests ||--o| orders : "등록 결과"
  orders ||--o{ order_versions : "버전"
  order_versions ||--o{ order_items : "항목"
  products ||--o{ order_items : "상품"
  products |o--o{ request_lines : "매칭"
  products ||--o{ product_aliases : "별칭"
  products ||--o{ product_units : "단위 환산"
  products ||--o{ product_market_map : "시세 연결"
  customers ||--o{ orders : "거래처"
  customers ||--o{ agreements : "합의"
  products |o--o{ agreements : "상품"
  mail_messages ||--o{ agreements : "근거 메일"
  profiles ||--o{ agreements : "기록한다"
  agreements |o--o| agreements : "대체한다"
```

`market_readings`와 `company_settings`는 다른 표와 외래 키로 잇지 않는다. `product_market_map`이 `(source, item_code)`로 시세를 가리킨다.

## 4. 표 설명

**표기:** PK 기본 키 · FK 외래 키 · U 유일 · N null 가능. 시각은 모두 `timestamptz`.

### 4-1. 사람과 권한
**`profiles`** (사람, 확정)

| 칸 | 형 | 뜻 |
|---|---|---|
| `id` | uuid PK, FK→`auth.users` | Supabase 로그인 사용자와 같은 id |
| `email`, `name` | text | 구글 계정 정보 |
| `role` | enum `general` `admin` `executive` | 일반(영업지원팀)·관리자(서비스 개발자)·경영(읽기 전용). 기본값 `general` |
| `created_at` | 시각 | 가입 시각. 같은 계정으로 다시 로그인해도 줄이 늘지 않는다(FR-025) |

### 4-2. 메일 연결과 원문 (받은 데이터)
**`mail_connections`** (Gmail 연결, **확정·구현**: B안, 마이그레이션 `…15`, PR #81)

| 칸 | 형 | 뜻 |
|---|---|---|
| `id` | uuid PK | |
| `profile_id` | FK→`profiles` | 연결한 사용자 |
| `provider` | text | 지금은 `gmail`만 |
| `account_email` | text | 연결한 메일 주소 |
| `status` | enum `connected` `expired` `revoked` | 토큰 만료·연결 해제 상태 |
| `history_id` | text N | 새 메일 감지 기준(Gmail `historyId`). 지금 구현은 이 칸 대신 라벨(`veriorder`)과 `newer_than:2d` 검색으로 읽고 Message-ID 유일 제약으로 중복을 막는다 |
| `connected_at`, `last_checked_at` | 시각 | 연결 시각, 마지막 확인 시각(S-11에 표시) |

**`mail_connection_secrets`** (토큰, **확정·구현**, 서버만 읽음)

| 칸 | 형 | 뜻 |
|---|---|---|
| `connection_id` | uuid PK, FK→`mail_connections` | |
| `refresh_token_encrypted` | text | 암호화한 토큰. **Supabase Vault**로 암호화해 `save_mail_connection`이 저장하고 `list_pollable_mail_connections`가 서버에만 풀어 준다(확인함: 마이그레이션 `…15`) |

**`mail_messages`** (메일 원문, 확정)

| 칸 | 형 | 뜻 |
|---|---|---|
| `id` | uuid PK | |
| `message_id` | text **U** | 메일의 `Message-ID`. 같은 메일을 두 번 접수하지 않는다(FR-002). **`<`와 `>`를 뗀 형태로 저장**한다(도메인 파서가 이렇게 읽는다) |
| `source` | enum `upload` `gmail` | `.eml` 업로드 또는 Gmail 수신 |
| `connection_id` | FK N | Gmail이면 어느 연결에서 왔는지 |
| `from_address`, `subject` | text | **메일 헤더에서** 읽은 값(추출 모델이 아니다) |
| `in_reply_to` | text N | 수정 메일 판정에 쓰는 회신 헤더(FR-016) |
| `body_text` | text | 화면에 보일 본문 텍스트 |
| `raw_path` | text | 원문 `.eml`을 둔 저장소 경로(Supabase Storage) |
| `received_at`, `created_at` | 시각 | `received_at`은 메일 `Date` 헤더의 시각(없거나 읽을 수 없으면 null), `created_at`은 우리가 접수한 시각 |

**`mail_attachments`** (첨부, 확정)

| 칸 | 형 | 뜻 |
|---|---|---|
| `id` | uuid PK | |
| `mail_message_id` | FK | |
| `filename`, `mime_type`, `size_bytes` | text, text, int | |
| `storage_path` | text | 첨부 파일 위치 |
| `readable` | boolean | 읽을 수 없으면 false(EC-7: 접수는 되고 "읽을 수 없음" 표시) |

### 4-3. 요청과 기록 (요청 카드)
**`requests`** (접수 건, 확정)

| 칸 | 형 | 뜻 |
|---|---|---|
| `id` | uuid PK | |
| `mail_message_id` | FK **U** | 메일 한 통 = 요청 한 건 |
| `customer_id` | FK N | 식별된 거래처. 식별 못 하면 null(담당자가 고름, EC-4) |
| `status` | enum `requested` `approved` `rejected` `processing` `done` | **신청·승인·반려·처리 중·완료.** 이 다섯 가지뿐(FR-020) |
| `ai_stage` | enum `classified` `extracted` `needs_review` `awaiting_reply` | AI 단계. **요청 상태와 별도 칸**(FR-023) |
| `approved_by` | FK→`profiles` N | 승인·반려한 사람(일반) |
| `reject_reason` | text N | 반려 사유. 반려이면 **필수**(FR-012) |
| `failure_reason` | text N | 처리 중 등록 실패 사유(상태는 `processing`에 둠, spec Q-2) |
| `header` | jsonb N | **제안(한솔)**: 확인 화면의 헤더 값 넷(`po_number`, `ship_to`, `desired_date`, `currency`). 추출 JSON의 헤더 칸과 **같은 모양** `{ value, source, ambiguous }`이고 값은 원문 그대로의 문자열이다. 승인 전에 담당자가 고치는 값이 들어갈 곳이 없어서 더한다. 고치기 전 값은 `extractions.raw_json`에 남는다. 날짜·통화 코드로 바꾼 값은 등록할 때 `orders`에 들어간다. 발신 주소는 `mail_messages.from_address`가 있어 넣지 않는다 |
| `header_edited_by` | FK→`profiles` N | **제안(한솔)**: 헤더 값을 고친 사람(`request_lines.edited_by`와 같은 뜻) |
| `created_at`, `updated_at` | 시각 | |

**`request_events`** (요청 기록, 확정, **추가만**)

| 칸 | 형 | 뜻 |
|---|---|---|
| `id` | uuid PK | |
| `request_id` | FK | |
| `from_status`, `to_status` | enum | 바뀌기 전과 후(처음 접수는 `from_status`가 null) |
| `actor_id` | FK→`profiles` N | 바꾼 사람. 시스템이 바꾸면 null |
| `actor_role` | enum `general` `admin` `executive` `system` | **제안(한솔, 우선순위 낮음)**: 바꾼 **당시의** 역할. 나중에 역할이 바뀌어도 그때 누가 했는지 남는다. 시스템이 바꾸면 `system`. spec이 요구한 것은 아니라서 필요 없다고 판단하면 뺀다 |
| `reason` | text N | 사유(반려 사유, 실패 사유) |
| `detail` | jsonb N | 주문 번호, 메일 ID 같은 부가 정보 |
| `created_at` | 시각 | |

### 4-4. 추출과 확인 (회원 입력)
**`extractions`** (추출 원본, **제안**)

| 칸 | 형 | 뜻 |
|---|---|---|
| `id` | uuid PK | |
| `request_id` | FK | 다시 추출하면 줄이 늘어난다(이력 보존) |
| `raw_json` | jsonb | **추출 JSON을 형식 그대로** 보관. 형식이 확정되기 전이라 원본을 지우거나 고치지 않는다 |
| `model`, `status` | text, enum `ok` `failed` | 사용한 모델, 성공·실패(FR-004: 실패하면 값을 비움) |
| `created_at` | 시각 | |

**`request_lines`** (확인 화면의 줄, **제안**)

| 칸 | 형 | 뜻 |
|---|---|---|
| `id` | uuid PK | |
| `request_id` | FK | |
| `line_no` | int | 줄 번호(1부터). `(request_id, line_no)` 유일 |
| `raw_name` | text | 원문 품명 |
| `quantity`, `unit_price` | numeric N | 비어 있으면 null. 자동으로 채우지 않는다(EC-3) |
| `unit` | text N | 원문 단위 표기 |
| `product_id` | FK→`products` N | 매칭된 상품. 후보가 없거나 여럿이면 null(담당자가 고름, EC-5) |
| `evidence` | jsonb | 칸별 근거 위치. 예: `{ "quantity": {"source":"body","location":"3번째 문장"} }` |
| `ambiguous_fields` | text[] | 모호하거나 빠진 칸 이름(예: `{unit}`) |
| `edited_by` | FK→`profiles` N | 담당자가 고쳤으면 그 사람. 고치기 전 값은 `extractions.raw_json`에 남는다 |

### 4-5. 주문 (우리 업무 자료)
**`orders`** (등록된 주문, 확정)

| 칸 | 형 | 뜻 |
|---|---|---|
| `id` | uuid PK | |
| `request_id` | FK **U** | 요청 한 건에서 주문은 0 또는 1건 |
| `order_no` | text **U** | 주문 번호. 있어야 요청이 `done`이 된다(FR-022) |
| `idempotency_key` | text **U** | 같은 등록 요청을 여러 번 보내도 한 건만 만든다(FR-013) |
| `customer_id` | FK | |
| `po_number`, `ship_to` | text N | 발주번호, 납품지 |
| `desired_date` | date N | 희망 납기 |
| `currency` | text | 통화 코드(`KRW`, `USD`) |
| `current_version` | int | 지금 유효한 버전 번호 |

**`order_versions`** (주문 버전, 확정)

| 칸 | 형 | 뜻 |
|---|---|---|
| `id` | uuid PK | |
| `order_id` | FK | |
| `version` | int | 1부터. `(order_id, version)` 유일 |
| `state` | enum `current` `superseded` | 유효·**대체됨**(FR-014). 대체된 버전은 지우지 않는다 |
| `from_request_id` | FK→`requests` | 이 버전을 만든 요청(수정 메일이면 다른 요청) |
| `header` | jsonb | 이 버전의 헤더 `{ po_number, ship_to, desired_date, currency }`(값은 문자열, 날짜는 ISO). 수정 메일로 납기·납품지가 바뀌어도 이전 값이 남는다. `orders`의 같은 칸은 **현재 버전의 사본**이고 저장 함수만 갱신한다 |
| `created_at` | 시각 | |

**`order_items`** (주문 항목, 확정)

| 칸 | 형 | 뜻 |
|---|---|---|
| `id` | uuid PK | |
| `order_version_id` | FK | |
| `line_no` | int | 항목 순서(1부터). `(order_version_id, line_no)` 유일. 도메인의 항목은 순서가 있는 목록이라 읽어도 같은 순서로 돌려준다 |
| `product_id` | FK→`products` | |
| `quantity`, `unit` | numeric, text | 원문 수량과 단위 |
| `base_quantity` | numeric | **기본 단위로 환산한 수량.** 계산은 코드가 한다 |
| `unit_price` | numeric N | 원문 통화 단위의 단가 |
| `unit_price_krw` | numeric N | 원화 환산 단가(외화 단가는 환율로 환산, EC-14) |
| `fx_rate`, `fx_as_of` | numeric N, date N | 환산에 쓴 환율과 **기준일** |
| `checks` | jsonb | 검증 결과(허용 오차 안/밖, 단위 불일치 등)와 근거 |

### 4-6. 설정과 기준 자료 (회원 입력)
**`company_settings`** (회사 설정, 확정, 한 줄)

| 칸 | 형 | 뜻 |
|---|---|---|
| `id` | int PK | 항상 1(한 회사 설정) |
| `tolerance_pct` | numeric | 단가 허용 오차(%). **값은 미결정**(시험은 10 가정) |
| `baseline_days` | int | 기준가 산정 일수. **값은 미결정** |
| `market_adapter` | text | 쓰는 시세 어댑터(`at`, `metalcharts` 등, F16·F19) |
| `updated_by`, `updated_at` | FK, 시각 | |

**`customers`**: `id`, `name`, `currency`(기본 통화), `delivery_address`, `order_format`(본문·엑셀·PDF).
**`customer_senders`**: `customer_id` FK, `address` **U**. 발신 주소가 **정확히 일치할 때만** 거래처로 식별한다(FR-006).
**`products`**: `id`, `name`, `category`, `base_unit`, `contract_price`(기본 단위당 원).
**`product_aliases`**: `product_id` FK, `alias` **U**. 원문 품명이 별칭과 일치하면 매칭한다. 담당자가 확정한 매칭이 여기에 쌓인다(FR-007).
**`product_units`**: `product_id` FK, `unit`, `factor`(기본 단위의 몇 배인지). `(product_id, unit)` 유일.
**`product_market_map`**: `product_id` FK, `source`, `item_code`, `market_unit`, `factor_to_base`. 상품을 시세 항목과 단위 환산으로 잇는다(F10의 시세 소스·단위 매핑).

예시 값은 `fixtures/catalog/`(상품 20개, 거래처 3곳)에 있다.

### 4-7. 시세·환율 (받은 데이터)
**`market_readings`** (확정, 서버가 쓰고 화면은 읽기만)

| 칸 | 형 | 뜻 |
|---|---|---|
| `id` | uuid PK | |
| `source` | text | `at`, `metalcharts`, `frankfurter` |
| `item_code` | text | 품목·통화쌍 코드(`HG`, `USD/KRW` 등) |
| `value` | numeric N | 값. 못 읽음·내용 없음이면 null |
| `unit` | text | 시세 단위(`USD/lb`, `원/kg` 등) |
| `as_of` | date | **기준일·기준 시각.** 요청한 날짜와 응답 기준일이 다를 수 있어 따로 둔다 |
| `fetched_at` | 시각 | **받은 시각**(우리가 호출한 시각) |
| `status` | enum `read` `empty` `failed` | 읽음·내용 없음·못 읽음(FR-034) |
| `raw` | jsonb N | 응답 원문 일부(확인용) |

- `(source, item_code, as_of)`가 유일하다. 같은 날짜가 두 번 오면 한 줄만 남긴다(시험 자료 `duplicate_date.json`, 처리 방식은 **미결정**).
- 화면에 보일 "지난 값"은 가장 최근의 `status = read` 줄이다.

### 4-8. 승인 대기 메일
**`outbound_mails`** (확정, 서버만 발송)

| 칸 | 형 | 뜻 |
|---|---|---|
| `id` | uuid PK | |
| `request_id` | FK | |
| `kind` | enum `question` `reply` | 질문 초안(FR-018) 등 |
| `to_address`, `subject`, `body` | text | |
| `created_by` | text | `ai`, `chatbot` 또는 사람 id |
| `status` | enum `pending` `approved` `sent` `failed` `rejected` | 승인 전에는 발송 0건(SC-007) |
| `approved_by`, `approved_at` | FK, 시각 N | 발송 승인(일반) |
| `sent_at`, `failure_reason` | 시각 N, text N | |

### 4-9. 합의 사실 (회원 입력)
**`agreements`** (**제안**, B-13, 담당자가 확인한 값만, 서버 함수로만 씀)

| 칸 | 형 | 뜻 |
|---|---|---|
| `id` | uuid PK | |
| `customer_id` | FK→`customers` | 합의한 거래처 |
| `product_id` | FK→`products` N | 합의 대상 상품. 상품과 무관한 합의(납기 조건 등)는 null |
| `kind` | enum `unit_price` `quantity` `delivery_date` `other` | 합의 종류 |
| `value_number`, `value_date` | numeric N, date N | 단가·수량 / 납기. `other`가 아니면 둘 중 하나는 필수. 챗봇은 AI 요약문이 아니라 이 값으로 답한다(FR-030) |
| `unit`, `currency` | text N | 단위, 통화 |
| `summary` | text | 담당자가 쓴 한 줄 설명(비면 안 됨) |
| `effective_from` | date N | 합의 효력 시작일 |
| `state` | enum `current` `superseded` | 유효·**대체됨**(주문 버전과 같은 enum) |
| `superseded_by` | FK→`agreements` N | 이 줄을 대체한 새 줄. `state = 'superseded'`일 때만 있음 |
| `source_mail_id` | FK→`mail_messages` | **근거 메일**(필수). 챗봇 답의 링크 |
| `request_id`, `evidence` | FK N, jsonb | 이어진 접수 건, 메일 안의 근거 위치 `{ source, location }` |
| `recorded_by`, `created_at` | FK→`profiles`, 시각 | 확인한 담당자(AI·챗봇은 못 씀) |

같은 `(거래처, 상품, 종류)`에서 유효한 줄은 하나뿐이다. 새 값을 저장하면 이전 유효 줄이 `superseded`가 되고 새 줄이 더해진다(`record_agreement`).

## 5. 이어지는 문서

상태 규칙, 권한, 제약, 미결정 사항은 파일 크기 때문에 **`docs/ERD-rules.md`**(5~10절)로 나눴다. 두 문서는 한 묶음이다.
