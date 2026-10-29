# 기능: 서버 함수 연결 (api-flow)

> 담당 이한솔(조각 11의 서버 쪽) · 2026-10-28 · 브랜치 `lhs/api-flow` · 화면 담당 송지현이 읽는 문서
> 확인 수준: **시험함**(가짜 응답 시험, 시험용 DB에서 진짜 로그인 사용자 토큰으로 끝까지) · **미확인**(Vercel 배포, 실제 LLM 호출, Google 로그인). 아래 "확인 수준" 참고.

## 1. 한 줄 요약
화면이 부를 서버 함수. 로그인한 사용자의 토큰을 서버가 확인하고(역할은 `profiles`), 업무 규칙 코드(접수→추출→검증→판정→질문 초안)와 Supabase 저장소를 이어 준다. 판단은 `src/vibecoding_project/entrypoints/`에 있고 `api/*.py`는 연결만 한다.

## 2. 공통

- **인증:** 모든 함수는 `Authorization: Bearer <Supabase 로그인 토큰>`이 필요하다. 서버가 `GET {SUPABASE_URL}/auth/v1/user`로 토큰을 확인하고 `profiles.role`을 읽는다. 토큰이 없거나 거부되면 `401`, 회원 표에 줄이 없으면 `403`, 역할이 맞지 않으면 `403`.
- **오류 모양:** `{"error": "위치·원인·해결 힌트 문장"}`. 그대로 화면에 보여 줘도 된다. 예상하지 못한 오류는 `500`과 일반 문구만 돌려주고 내부 문구(키·주소 가능성)는 남기지 않는다.
- **숫자·날짜:** 응답의 수량·단가·환산값은 **문자열**(소수 정밀도 보존), 날짜는 `YYYY-MM-DD`, 시각은 시간대가 붙은 ISO 문자열이다.
- **환경변수(서버 함수에만):** `NEXT_PUBLIC_SUPABASE_URL`, `NEXT_PUBLIC_SUPABASE_ANON_KEY`, `SUPABASE_SERVICE_ROLE_KEY`, `LLM_API_KEY`, `LLM_MODEL`. 빠지면 `500`과 빠진 **이름만** 알린다. 값은 어디에도 쓰지 않는다.

- **개별 접수함(마이그레이션 `…14`, 팀 합의 전 임시 기준):** 접수 건은 접수한 담당자(`owner_id`)의 것이다. 업로드하면 올린 사람이 소유자가 된다. 서버 키는 DB의 행 단위 권한(RLS)을 건너뛰므로 **서버가 사용자 대신 읽거나 처리하는 곳은 코드가 소유자를 직접 확인한다.** 남의 요청은 승인·등록 모두 `404`(있는지도 알리지 않음)이고, 같은 메일(Message-ID)을 다른 담당자가 이미 접수했으면 업로드는 `409`로 거절하며 그 건의 내용은 돌려주지 않는다. 챗봇 조회(조각 13)도 같은 규칙을 따른다.
- **Gmail 수신:** 받은 메일이 들어갈 담당자는 환경변수 `GMAIL_OWNER_PROFILE_ID`(Gmail을 연결한 사람의 회원 id)로 정한다. 없으면 접수하지 않고 "못 읽음"과 이 이름을 알린다.

## 3. `POST /api/mail_upload` — 메일 업로드(S-02)

| 항목 | 내용 |
|---|---|
| 누가 | 일반(영업지원팀)만. 관리자·경영은 `403` |
| 요청 | 본문 = `.eml` 원문 그대로(`Content-Type: message/rfc822`). 4MB 초과는 `413`, 비어 있으면 `400` |
| 하는 일 | 접수(같은 Message-ID는 새로 만들지 않음) → 첨부 읽기 → 추출 → 거래처 식별·상품 매칭·검증 → 신규·수정·중복 판정 → 신규일 때만 질문 초안을 보낼 메일함에 올림. 요청 상태는 `requested`(신청)에 둔다. 주문 등록·메일 발송은 하지 않는다 |
| 다른 담당자가 이미 접수한 메일 | `409`(내용은 알리지 않음) |
| 읽을 수 없는 메일 | `422` + 위치·원인·해결 힌트(발신 주소 없음, Message-ID 없음 등). 아무것도 저장하지 않는다 |

**응답 `200`**

```json
{
  "request": { "request_id": "...", "status": "requested", "status_label": "신청",
               "ai_stage": "extracted", "ai_stage_label": "추출됨", "sender_address": "...", "subject": "...",
               "accepted_at": "2026-10-28T01:00:00+00:00", "order_number": null },
  "duplicate": false, "notice": "",
  "customer": { "status": "matched | none | ambiguous", "id": "...", "name": "..." },
  "order": { "header": { "po_number": "...", "ship_to": "...", "desired_date": "2026-10-30", "currency": "원", "ambiguous_fields": [] },
             "lines": [ { "product_name": "양파", "quantity": "100", "unit": "kg", "unit_price": "1200", "price_currency": "원",
                          "ambiguous_fields": [], "product": { "id": "...", "name": "양파" },
                          "check": { "ok": true, "base_quantity": "100", "unit_price_per_base_krw": "1200", "deviation_pct": "0",
                                     "fx_as_of": null, "issues": [ { "code": "price_out_of_tolerance", "message": "…", "evidence": {} } ] } } ] },
  "judgement": { "verdict": "new | amendment | duplicate", "target_request_id": null, "via": null, "reasons": [],
                 "comparable": false, "similarity": null, "changes": [ { "scope": "line", "kind": "changed", "label": "…", "field": "quantity", "before": "100", "after": "150" } ] },
  "draft": { "outbound_id": "...", "status": "pending", "subject": "…" },
  "attachments": [ { "filename": "a.xlsx", "readable": true, "error": "" } ]
}
```

- **`trace`(선택):** 서버에 `MAIL_GRAPH=1`이 켜져 있을 때만 응답에 붙는다. `[ { "name", "started_at", "duration_ms", "summary" } ]`로 접수·처리·매칭·검증·판정·검토·초안·마무리 단계의 시각과 소요이고 메일 본문·키는 없다. 결과 값은 `trace`가 없을 때와 같다. 저장하지는 않는다.
- **같은 메일을 다시 올리면** `duplicate: true`와 `notice`("이미 접수된 메일입니다…")가 오고 새 건은 생기지 않는다. 이때 `order`·`judgement` 등은 `null`일 수 있다.
- `ai_stage`가 `needs_review`면 거래처를 못 찾았거나 검증 문제가 있다는 뜻이다. 화면은 `check.issues[].message`를 그대로 보여 준다.
- `customer.status`가 `matched`가 아니면 확인 화면에서 담당자가 거래처를 골라야 한다.

## 3-1. `POST /api/request_decide` — 승인·반려(S-03)

| 항목 | 내용 |
|---|---|
| 누가 | 일반만(관리자·경영은 `403`). 서버 코드가 한 번, DB 함수 `transition_request`가 **호출한 사람의 토큰으로** 한 번 더 막는다 |
| 요청 | JSON `{ "request_id": "...", "action": "approve" \| "reject", "reason": "반려 사유" }`. 반려는 `reason` 필수(없으면 `400`) |
| 응답 `200` | `{ "request": { …3장의 request 모양, status가 approved 또는 rejected } }` |
| 거부 | 없는 요청이거나 **남의 요청** `404`, 정해진 순서가 아니거나(이미 승인·반려·완료) 읽은 뒤 다른 사람이 먼저 바꿈 `409`(문장은 그대로 보여 줘도 됨), 형식 오류 `400` |

요청 기록에는 승인한 사람의 id와 역할(general)이 남는다.

## 3-2. `POST /api/request_register` — 주문 등록(S-03)

| 항목 | 내용 |
|---|---|
| 누가 | 일반만 |
| 요청 | JSON `{ "request_id", "customer_id", "header": { "po_number", "ship_to", "desired_date": "YYYY-MM-DD", "currency" }, "lines": [ { "product_id", "quantity": "문자열", "unit", "unit_price": "문자열 또는 null", "price_currency" } ] }` — 담당자가 확인 화면에서 **확정한 값** |
| 서버가 하는 일 | 환산 수량(`base_quantity`)과 원화 단가는 **서버가 계산**한다(화면이 보낸 값은 받지 않는다). 검증에서 걸린 문제는 항목의 `checks`에 기록으로 남는다. 승인된 요청을 처리 중으로 바꾸고 주문을 만들어 주문 번호와 함께 완료로 바꾼다 |
| 응답 `200` | `{ "order": { "order_id", "order_number", "version": 1, "header", "items": [ { "product_id", "quantity", "unit", "base_quantity", "unit_price", "unit_price_krw", "checks" } ] }, "request": { status: "done", order_number } }` |
| 같은 요청을 다시 보내면 | 주문은 한 건이다(등록 키는 요청마다 하나). 같은 주문이 `200`으로 돌아온다 |
| 거부 | 승인되지 않은 요청 `409`, 상품이 없거나 단위·수량을 환산할 수 없으면 `422`(상태는 승인에 그대로), 거래처 누락 등으로 등록이 실패하면 `422`(상태는 처리 중에 두고 사유가 요청 기록에 남음 → 고쳐서 같은 요청으로 다시 등록), 없는 요청이거나 **남의 요청** `404`, 형식 오류 `400`(숫자는 문자열로 보내야 함) |

## 3-3. `POST /api/agreement_save` — 합의 사실 저장(S-03, 조각 23 서버 쪽)

| 항목 | 내용 |
|---|---|
| 누가 | 일반만(관리자·경영은 `403`). **AI·챗봇은 이 길을 쓰지 않는다.** 호출한 사람의 토큰으로 DB 함수 `record_agreement`를 불러 DB가 역할을 한 번 더 확인한다 |
| 요청 | JSON `{ "customer_id", "product_id": null 가능, "kind": "unit_price \| quantity \| delivery_date \| other", "value_number": "문자열 또는 null", "value_date": "YYYY-MM-DD 또는 null", "unit", "currency", "summary": "한 줄 설명(필수, 300자 이하)", "effective_from": "YYYY-MM-DD", "source_mail_id", "request_id": null 가능, "evidence": { "source", "location" } }` |
| 규칙 | 단가·수량·납기는 값(숫자 또는 날짜)이 있어야 한다(기타는 설명만). 숫자는 문자열이고 0은 허용, 음수는 거부. **근거 메일은 본인 접수 건의 메일이어야 한다**(사용자 토큰으로 읽어 보이지 않으면 `404`). `request_id`를 보내면 그 메일의 접수 건이어야 한다(아니면 `422`) |
| 응답 `200` | `{ "agreement": { "id", "customer_id", "product_id", "kind", "value_number", "value_date", "unit", "currency", "summary", "state": "current", "source_mail_id", "request_id", "effective_from", "created_at" } }` |
| 같은 거래처·품목·종류를 다시 저장하면 | 이전 줄은 지우지 않고 `대체됨`으로 남고 유효한 줄은 하나뿐이다(DB가 처리). 값은 고치거나 지울 수 없다(서버 키로도) |
| 거부 | 일반이 아님 `403`, 본인 메일이 아님 `404`, 값·형식 오류 `400`, 거래처·상품 없음·값 조건 위반 `422` |

DB 쪽 메모(동현 확인 요청): `record_agreement`는 `source_mail_id`가 호출한 사람의 접수 건 메일인지 확인하지 않고(`request_id`만 `owns_request`로 확인), 값 조건 위반을 `agreement_has_value` 같은 원래 Postgres 오류로 돌려준다(메시지 앞부분 코드 없음). 서버 함수가 앞에서 메일 소유를 확인하고 SQLSTATE로 오류를 바꿔 주지만, DB에서도 막으려면 함수에 확인을 더하는 것이 좋다.

## 4. 이번에 하지 않은 것 (뒤 조각)

- 메일 발송(발송 도구는 Gmail 조각 19), 챗봇(조각 13), 환율을 읽어 외화 주문을 환산(없으면 `fx_missing` 문제로 "확인 필요")
- 업로드 중 LLM 호출이 Vercel 함수 제한시간 안에 끝나는지는 배포 뒤에 확인한다.

## 5. 확인 수준

| 확인한 것 | 방법 |
|---|---|
| 토큰·역할 규칙, 오류 상태 코드, 본문 크기, 중복 접수, 응답 모양 | 가짜 응답 시험 `tests/test_entrypoints.py` |
| 시험용 DB의 진짜 저장소로 접수·추출 저장·원문 보관, 거절된 토큰을 진짜 인증 서버가 401로 돌려주는 것 | `RUN_LIVE_SUPABASE=1 … tests/test_entrypoints_live.py` (추출 모델만 가짜) |
| 시험용 DB에서 시험 사용자(이메일·비밀번호 로그인, 가짜 주소)의 진짜 토큰으로 접수 → 승인 → 등록 → 완료, 요청 기록의 행위자(사람/시스템), 관리자 토큰을 DB가 거부, 같은 등록 재시도 | `tests/test_entrypoints_flow_live.py` |
| **미확인** | **Google 로그인**으로 들어온 사용자(시험은 이메일·비밀번호 사용자), 실제 LLM 호출, Vercel 배포, 환율 연결 |

## 5. `POST /api/chat` — 챗봇(S-06, 조각 13 서버 쪽)

| 항목 | 내용 |
|---|---|
| 누가 | 일반만(관리자·경영은 `403`). 챗봇은 **읽기 전용**이고 등록·발송·수정·합의 저장 호출이 이 길에 없다 |
| 요청 | JSON `{ "question": "가상식당 양파 지금 단가 얼마야?", "history": [ { "role": "user \| assistant", "text": "…" } ] }`. `history`는 선택이고 최근 대화를 **화면이 실어 보낸다**(서버는 대화를 저장하지 않는다). 40개 초과·형식 오류는 `400`, 서버는 그중 최근 6쌍만 쓴다 |
| 읽는 방식 | **로그인한 사용자의 토큰**으로 합의를 읽는다. DB의 행 단위 권한 때문에 본인이 기록한 합의만 보이고, 다른 일반 사용자 것은 "확인할 수 없음"과 같다 |
| 답에 들어가는 숫자 | 금액·수량·날짜는 **저장된 합의 값**으로만 만든 문형이고 모델이 쓴 문장은 들어가지 않는다. 모델은 질문의 종류와 거래처·품목 이름을 뽑는 데에만 쓴다 |

**응답 `200`**

```json
{ "answer": "가상식당 양파 현재 합의 단가: 1,400원",
  "intent": "current_value | evidence | status | action_request | draft_request | out_of_scope | unclear",
  "refused": false,
  "sources": [ { "kind": "mail", "id": "근거 메일 id", "request_id": "접수 건 id 또는 null", "label": "합의 근거 메일" } ],
  "clarification": null,
  "test_data": false }
```

- `sources[].id`는 메일(또는 주문)의 id이고 화면이 링크(원문 S-03, 주문 S-10)를 만든다. 질문 2(근거·이전 값)는 현재 값의 근거 뒤에 이전 값(대체됨)의 근거가 이어진다.
- `clarification`이 있으면 되묻는 질문이다(거래처·품목이 하나로 정해지지 않았거나 모자람). 화면은 그 문장을 보여 주고 사용자의 답을 `history`에 실어 다시 보낸다.
- 근거를 못 찾으면 `answer`가 "확인할 수 없음…"이고 `sources`는 비어 있으며 숫자가 없다.
- 시키는 말(등록·발송·수정·합의 저장)은 `refused: true`와 안내 문장이다. 조회와 섞이면 조회 답 뒤에 거부 안내가 붙는다.
- `test_data: true`면 화면에 "시험 자료"를 표시한다(환경변수 `TEST_DATA_MODE=1`).
- 챗봇 범위 밖이지만 **다른 화면에 있는 정보**(승인 대기, 접수, 주문 목록, 시세·환율·편차, 회사 설정, 메일 연결)를 물으면 되묻지 않고 그 화면 이름을 알려 준다. `answer`는 "챗봇은 거래처와 합의한 단가·수량·납기만 조회합니다. 이 내용은 보낼 메일함에서 확인해 주세요."처럼 나오고 `sources`는 비어 있으며 `refused`는 `false`다. `intent`는 모델이 정한 값(`out_of_scope`, `status`)이다. 질문 속 말을 표(`chat_rules.py`의 `_SCREENS`)로 대조해서 정하므로 표에 없는 표현은 기존 문구("업무와 관련 없는 질문…", 또는 되묻기)로 나간다. 화면 주소(링크)는 붙이지 않는다.

**거부·오류:** 토큰 없음·거부 `401`, 일반이 아님 `403`, 형식·빈 질문·너무 긴 질문(500자 초과) `400`, 분류 모델을 쓸 수 없음 `503`(`{"error": 안내 문장}`, 저장된 값은 바뀌지 않음. 단, 질문에 시키는 말이 있으면 모델 없이도 `200`으로 거부한다).

**환경변수(서버에만):** 기존 3개 + `LLM_API_KEY`, `LLM_MODEL`(강사님 키, 코드에 모델 이름을 두지 않음), 선택 `TEST_DATA_MODE`.

### 5-1. 질문 메일 초안 요청 (F13, Could)

- **요청에 `request_id`(선택)를 더 보낸다.** 챗봇 패널을 연 접수 건의 id이고, 초안 요청("가상식당에 양파 단가 확인 메일 초안 써줘")일 때만 쓴다. 없으면 `clarification`으로 "초안을 올릴 접수 건을 알 수 없습니다…"를 되묻는다. 문자열이 아니면 `400`.
- 서버가 하는 일: 그 접수 건이 **본인 것인지 사용자 토큰으로 확인**(남의 것이면 "접수 건을 찾을 수 없습니다") → 초안 작성 → 검토 → 통과하지 못하면 검토 의견을 반영해 다시 쓰기(최대 2번) → **보낼 메일함에 `pending`으로 올림**(`created_by` = `chatbot`, 받는 사람은 그 접수 건의 발신 주소). **발송은 하지 않는다.** 발송은 일반 사용자가 보낼 메일함(S-05)에서 승인한 뒤에만 일어난다.
- 응답: `intent: "draft_request"`, `answer`에 "질문 메일 초안을 만들었습니다(제목: …). 아래에서 저장하면 보낼 메일함에 올라가고…", `draft`에 `{request_id, subject, body, problems}`. **초안은 저장되지 않는다.** 저장은 담당자가 "저장"을 누를 때 `POST /api/outbound_save`가 한다(`outbox-flow.md`). `sources`는 비어 있다. 검토에서 끝내 고치지 못한 점이 있으면 `answer`에 "검토에서 확인이 필요한 점: …"이 붙는다(초안 본문에는 표시를 넣지 않는다. 거래처에 나갈 글이라서).
- 초안에는 숫자(금액·수량·날짜)와 약속·확정 표현, 링크를 쓰지 못하게 하고 검토 규칙이 한 번 더 막는다. 모델은 질문 분류 1번 + 초안 작성 최대 3번(처음 1번 + 다시 쓰기 2번)까지 부른다.
- 챗봇 경로(`/api/chat`)는 이제 **DB에 쓰지 않는다**(읽기 전용으로 돌아감). 주문 등록·합의 저장·발송·수정도 여전히 없다. 초안 저장은 챗봇이 아니라 사용자가 누르는 버튼이 부르는 `/api/outbound_save`다.

