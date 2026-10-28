# 기능: 서버 함수 연결 (api-flow)

> 담당 이한솔(조각 11의 서버 쪽) · 2026-10-28 · 브랜치 `lhs/api-flow` · 화면 담당 송지현이 읽는 문서
> 확인 수준: **시험함**(가짜 응답 시험, 시험용 DB의 진짜 저장소 시험) · **미확인**(진짜 로그인 사용자 토큰, Vercel 배포, 실제 LLM 호출). 아래 "확인 수준" 참고.

## 1. 한 줄 요약
화면이 부를 서버 함수. 로그인한 사용자의 토큰을 서버가 확인하고(역할은 `profiles`), 업무 규칙 코드(접수→추출→검증→판정→질문 초안)와 Supabase 저장소를 이어 준다. 판단은 `src/vibecoding_project/entrypoints/`에 있고 `api/*.py`는 연결만 한다.

## 2. 공통

- **인증:** 모든 함수는 `Authorization: Bearer <Supabase 로그인 토큰>`이 필요하다. 서버가 `GET {SUPABASE_URL}/auth/v1/user`로 토큰을 확인하고 `profiles.role`을 읽는다. 토큰이 없거나 거부되면 `401`, 회원 표에 줄이 없으면 `403`, 역할이 맞지 않으면 `403`.
- **오류 모양:** `{"error": "위치·원인·해결 힌트 문장"}`. 그대로 화면에 보여 줘도 된다. 예상하지 못한 오류는 `500`과 일반 문구만 돌려주고 내부 문구(키·주소 가능성)는 남기지 않는다.
- **숫자·날짜:** 응답의 수량·단가·환산값은 **문자열**(소수 정밀도 보존), 날짜는 `YYYY-MM-DD`, 시각은 시간대가 붙은 ISO 문자열이다.
- **환경변수(서버 함수에만):** `NEXT_PUBLIC_SUPABASE_URL`, `NEXT_PUBLIC_SUPABASE_ANON_KEY`, `SUPABASE_SERVICE_ROLE_KEY`, `LLM_API_KEY`, `LLM_MODEL`. 빠지면 `500`과 빠진 **이름만** 알린다. 값은 어디에도 쓰지 않는다.

## 3. `POST /api/mail_upload` — 메일 업로드(S-02)

| 항목 | 내용 |
|---|---|
| 누가 | 일반(영업지원팀)만. 관리자·경영은 `403` |
| 요청 | 본문 = `.eml` 원문 그대로(`Content-Type: message/rfc822`). 4MB 초과는 `413`, 비어 있으면 `400` |
| 하는 일 | 접수(같은 Message-ID는 새로 만들지 않음) → 첨부 읽기 → 추출 → 거래처 식별·상품 매칭·검증 → 신규·수정·중복 판정 → 신규일 때만 질문 초안을 승인 대기함에 올림. 요청 상태는 `requested`(신청)에 둔다. 주문 등록·메일 발송은 하지 않는다 |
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

- **같은 메일을 다시 올리면** `duplicate: true`와 `notice`("이미 접수된 메일입니다…")가 오고 새 건은 생기지 않는다. 이때 `order`·`judgement` 등은 `null`일 수 있다.
- `ai_stage`가 `needs_review`면 거래처를 못 찾았거나 검증 문제가 있다는 뜻이다. 화면은 `check.issues[].message`를 그대로 보여 준다.
- `customer.status`가 `matched`가 아니면 확인 화면에서 담당자가 거래처를 골라야 한다.

## 4. 이번에 하지 않은 것 (뒤 조각)

- 승인·반려, 주문 등록 함수(이 브랜치의 다음 PR)
- 메일 발송(발송 도구는 Gmail 조각 19), 챗봇(조각 13), 환율을 읽어 외화 주문을 환산(없으면 `fx_missing` 문제로 "확인 필요")
- 업로드 중 LLM 호출이 Vercel 함수 제한시간 안에 끝나는지는 배포 뒤에 확인한다.

## 5. 확인 수준

| 확인한 것 | 방법 |
|---|---|
| 토큰·역할 규칙, 오류 상태 코드, 본문 크기, 중복 접수, 응답 모양 | 가짜 응답 시험 `tests/test_entrypoints.py` |
| 시험용 DB의 진짜 저장소로 접수·추출 저장·원문 보관, 거절된 토큰을 진짜 인증 서버가 401로 돌려주는 것 | `RUN_LIVE_SUPABASE=1 … tests/test_entrypoints_live.py` (추출 모델만 가짜) |
| **미확인** | 진짜 로그인 사용자 토큰으로 통과하는 경로(다음 PR에서 시험 사용자로 확인), 실제 LLM 호출, Vercel 배포 |
