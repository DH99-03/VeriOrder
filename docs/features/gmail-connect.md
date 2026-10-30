# 기능: 사용자별 Gmail 연결 (조각 19 확장, F14a · S-11)

## 1. 한 줄 요약
로그인한 영업지원팀(일반) 사용자가 "Gmail 연결"을 누르면 구글 동의 화면을 거쳐 자기 Gmail이 연결되고, 5분마다 도는 수신 작업이 연결된 모든 사용자의 메일함을 각자 읽어 **그 사람의 접수함**에 넣는다. 구글 간편 로그인(앱에 들어오는 일)과 Gmail 읽기 권한(메일을 읽는 일)은 서로 다른 동의라서 **따로** 받는다.

## 2. 흐름
```
[S-11 화면] "Gmail 연결" 클릭
   → POST /api/gmail_connect_start   (Authorization: Bearer <로그인 토큰>)
   ← { "url": "https://accounts.google.com/..." }      화면이 이 주소로 이동한다
[구글 동의 화면] 사용자가 "메일 읽기"를 허락한다
   → GET /api/gmail_connect_callback?code=..&state=..  (구글이 부른다. 화면이 부르지 않는다)
   ← 302  /settings/mail?gmail=connected|denied|invalid|taken|failed
[수신] 5분마다 GET /api/gmail_poll (CRON_SECRET) → 연결마다 그 사람 열쇠로 읽고 owner_id=연결한 사람으로 접수
```

## 3. 화면이 할 일 (지현)
| 하는 일 | 호출 | 응답 |
|---|---|---|
| 연결 시작 | `POST /api/gmail_connect_start`, 머리글 `Authorization: Bearer <로그인 토큰>`, 본문 없음 | 200 `{ "url": ... }` 이 주소로 `window.location` 이동. 401 로그인 필요, 403 일반 역할이 아님 |
| 결과 안내 | 돌아온 주소의 `?gmail=` 값 | `connected` 연결됨 / `denied` 사용자가 취소함 / `invalid` 요청이 올바르지 않거나 10분이 지남 / `taken` 그 Gmail을 이미 다른 계정이 연결해 둠(연결하지 않음) / `failed` 구글 또는 서버 문제 |
| 연결 상태 보기 | `mail_connections`를 사용자 토큰으로 읽기(RLS가 본인 것만 보여 줌) | 열: `account_email`, `status`(connected·expired·revoked), `last_checked_at`. 열쇠는 읽을 수 없다 |
| 연결 해제 | `mail_connections` 줄 삭제(RLS가 본인 것만 허용) | 열쇠 줄도 함께 사라진다. Vault 비밀은 남을 수 있다(미확인, 4장) |

- `status=expired`면 "다시 연결해 주세요"를 보인다. 구글이 열쇠를 거부했다는 뜻이다.
- 화면 문구는 쉬운 한국어로, 영어 원문과 기술 용어는 보이지 않는다.
- **연결은 "VeriOrder" 라벨이 붙은 메일만 읽는다**고 화면에 알려 준다(5장).

## 4. 서버가 하는 일
| 파일 | 하는 일 |
|---|---|
| `supabase/migrations/…000015_mail_connect.sql` | `save_mail_connection`, `list_pollable_mail_connections`, `mark_mail_connection`. 열쇠는 Vault에 암호화하고 `mail_connection_secrets`에는 Vault 비밀 id만 둔다. 세 함수 모두 서버 키 전용 |
| `adapters/gmail_oauth.py` | 동의 화면 주소, 코드→열쇠 교환, 연결한 Gmail 주소 읽기, 서명한 state(10분, HMAC) |
| `adapters/supabase_mail_connections.py` | 위 DB 함수 호출 |
| `entrypoints/gmail_connect.py` | `start`(일반 역할만), `finish`(state 확인 → 저장 → 화면으로 되돌림) |
| `adapters/gmail_poll_all.py` | 연결된 모든 메일함 + 환경변수 메일함(시연용)을 한 번에 읽고 연결 상태(`connected`·`expired`)를 남김 |
| `routes/gmail_connect_start.py`, `routes/gmail_connect_callback.py`, `routes/gmail_poll.py`(길잡이 `api/index.py`가 넘긴다) | 연결만 한다 |

- 구글이 열쇠를 거부(400·401)하면 그 연결만 `expired`로 바꾸고 나머지는 계속 읽는다. 구글 5xx 같은 일시 오류는 만료로 보지 않는다.
- state는 **누가 시작했는지**를 서명해 구글을 왕복시킨다. 서명이 틀리거나 10분이 지나면 저장하지 않는다(남의 계정에 내 Gmail을 붙이는 요청 방지). 서명 비밀은 `CRON_SECRET`에 용도 이름표를 붙여 쓴다.
- 같은 사람이 같은 Gmail을 다시 연결하면 줄을 늘리지 않고 열쇠만 바꾼다.
- 오류 문구에는 키, 토큰, 주소를 넣지 않는다. 권한은 읽기(`gmail.readonly`)와 **보내기(`gmail.send`, 2026-10-29 추가)** 만 쓴다. 메일을 지우거나 고치는 권한은 요청하지 않는다.

## 5. 개인정보 규칙 (CLAUDE.md 5장)
- 외부 LLM으로는 가상 자료만 보낸다. 사용자별 연결은 **Gmail 라벨 `VeriOrder`가 붙은 최근 2일 메일만** 읽는다(`label:veriorder newer_than:2d`). 연결하는 계정은 **시험용 Gmail**이어야 하고, 사용자가 가상 주문 메일에만 라벨을 붙인다.
- **환경변수 메일함(시연용 한 개)도 같은 라벨 검색어를 쓴다.** 처음에는 예전 검색어(`in:inbox newer_than:2d`)를 그대로 두었다가, 2026-10-28에 동현의 실제 받은편지함 메일 8통(보안 알림, 가입 안내 등)이 접수되는 사고가 났다. 시연용이어도 실제 계정이면 라벨 없이 읽지 않는다.
- 같은 Message-ID는 DB 전체에서 유일하다. 같은 메일이 두 사람의 메일함에 있으면 먼저 읽은 쪽의 접수함에만 들어간다(알려진 한계).

## 6. 설정 (동현, 콘솔 작업이며 비밀은 채팅에 붙이지 않는다)
1. **구글 클라우드 콘솔**: 'OAuth 클라이언트 ID'를 **웹 애플리케이션** 유형으로 새로 만든다(로컬 토큰을 받던 데스크톱 클라이언트는 리디렉션 주소를 못 가진다).
   - 승인된 리디렉션 URI 두 개: `<APP_BASE_URL>/api/gmail_connect_callback`, 그리고 Supabase의 Google 로그인 콜백(`https://<프로젝트>.supabase.co/auth/v1/callback`).
   - 동의 화면에 범위 `gmail.readonly`와 **`gmail.send`(보내기, 2026-10-29 추가)** 추가, 게시 상태가 "테스트"면 **테스트 사용자**에 연결할 사람(팀원, 강사)의 Google 계정을 넣는다.
2. **Supabase → Authentication → Providers → Google**: 켜고 위 클라이언트 ID와 비밀을 넣는다. Site URL과 리디렉션 URL에 배포 주소를 넣는다.
3. **Vercel 환경변수**(production): `GOOGLE_OAUTH_CLIENT_ID`, `GOOGLE_OAUTH_CLIENT_SECRET`, `APP_BASE_URL`(끝에 `/` 없이). 실제로 보내려면 `OUTBOUND_SEND_ENABLED=1`도 넣는다(비우면 상태만 바뀐다). 넣은 뒤 Redeploy.
4. **5분 호출**: SQL 편집기에서 `select vault.create_secret('<CRON_SECRET 값>', 'cron_secret');`을 직접 실행한 뒤 `supabase/migrations/…000016_gmail_poll_cron.sql`을 실행한다(pg_cron과 pg_net을 켜고 예약 작업을 만든다).

## 7. 시험 (2026-10-28)
- `tests/test_gmail_oauth.py` 13개, `tests/test_gmail_connect.py` 7개, `tests/test_gmail_poll_all.py` 9개, `tests/test_supabase_mail_connections.py` 4개. 구글과 DB를 부르지 않는 가짜를 쓴다.
- 변이 시험 5개(state 서명 확인 제거, 유효 시간 제거, 라벨 검색어 제거, 만료 표시 제거, 연결 주인을 state가 아닌 값으로)에서 시험이 실패함을 확인했다.
- DB 규칙 시험 `supabase/tests/mail_connect.sql`(롤백)을 개발 DB(VeriOrder)에서 실행해 기대값과 일치함을 확인했다: 연결 1, 목록 1, 열쇠 복호화 맞음, 다시 연결해도 줄 1개, 열쇠 교체 맞음, 저장 표에 평문 열쇠 없음, 사용자 토큰으로는 목록 읽기 막힘, expired 뒤 목록 0.

## 8. 아직 하지 못한 것 (미확인)
- **실제 구글 동의 화면을 거친 연결은 한 번도 돌려 보지 못했다.** 웹 OAuth 클라이언트와 리디렉션 설정이 아직 없다.
- 로그인 화면과 S-11 화면(지현)이 없어서 `gmail_connect_start`를 부르는 쪽이 없다.
- 구글 동의 화면이 "테스트" 상태면 갱신 토큰이 약 7일 뒤 만료되고, 연결 가능한 사람은 테스트 사용자로 등록한 사람뿐이다(구글 정책, 이번에 새로 확인하지 않음).
- 연결을 해제(`mail_connections` 삭제)해도 Vault 비밀이 남는지는 확인하지 못했다(정리 트리거 없음).
- 5분 호출은 마이그레이션 16을 DB에 적용해야 시작한다(자동 권한 검사가 거부해 동현이 직접 적용한다).

## 8. 보내기 (2026-10-29, 한솔)

보낼 메일함의 "보내기"가 같은 연결(같은 갱신 토큰)로 Gmail에서 메일을 보낸다. 결정과 이유는 `decisions.md` 2026-10-29 "보내기를 Gmail로 실제 보낸다".

- **부품:** `adapters/gmail_sender.py`의 `GmailSender`(약속 `MailSender`의 구현). 갱신 토큰으로 접근 토큰을 받고 `POST /gmail/v1/users/me/messages/send`에 UTF-8 메일(받는 사람, 보내는 사람, 제목, 본문)을 보낸다.
- **누가 보내나:** 그 접수 건의 담당자가 연결한 Gmail(`for_profile`). 연결이 없거나 설정이 빠졌으면 `412`와 "Gmail을 연결해 주세요" 안내를 하고 **메일은 승인도 되지 않는다**.
- **받는 사람:** 저장할 때 서버가 정한 접수 건 메일의 발신 주소뿐이다. 사용자가 바꿀 수 없다. 제목·주소에 줄바꿈이 있으면 거절한다.
- **예시 주소는 보내지 않는다:** `.example`, `example.com`, `.test`, `localhost` 등 예약된 도메인은 받을 수 없어 반송만 되므로 "예시용 주소라 보낼 수 없어요"로 거절한다. 시험은 **실제로 받을 수 있는 주소**(본인 다른 Gmail)에서 온 메일로 한다.
- **스위치:** `OUTBOUND_SEND_ENABLED=1`일 때만 실제로 보낸다. 꺼져 있으면 지금까지처럼 "보내기 승인됨"으로 상태만 바뀐다.
- **결과:** 성공 `보냄`(보낸 시각 기록, 질문 메일이면 접수 건의 AI 단계가 "보완 질문 대기"), 실패 `보내기 실패`와 이유(화면 카드에 표시, "다시 보내기"로 승인은 건너뛰고 보내기만 다시), 두 번 눌러도 한 번만 나간다.
- **재연결이 필요하다:** 전에 연결한 계정의 열쇠는 읽기 권한뿐이라 보내기가 `Gmail이 메일 보내기를 거부했습니다. … 다시 연결해 주세요`로 실패한다. 연결 화면에서 **다시 연결**(동의 화면에서 "메일 보내기"를 허용)해야 한다.
- **한계:** 답장 스레드(In-Reply-To)로 묶지 않고 새 메일로 보낸다. 첨부는 없다. 구글이 동의 화면 검증을 요구하는 범위라 게시 상태가 "테스트"면 테스트 사용자만 연결·발송할 수 있다.

## 9. 수신에 AI 추출 붙이기 (2026-10-29, 한솔)

**문제:** Gmail로 받은 메일이 접수함에는 뜨는데 품목·수량이 비어 있었다. 수신(`poll_inbox`)이 `receive_mail`만 불러 **접수까지만** 했고, 업로드(`handle_incoming_mail`)가 하는 추출·매칭·검증·판정·질문 초안을 하지 않았기 때문이다. 그래서 확인 → 승인 → 주문 → 챗봇으로 이어지지 않았다.

- **고친 것:** `poll_inbox`가 새 메일마다 업로드와 **같은 함수**(`handle_incoming_mail`)를 부른다(`process` 매개변수, 서버 함수 `routes/gmail_poll.py`가 `composition.gmail_process`로 만들어 넘김). 새 추출 코드는 없다.
- **오류 격리:** 추출이 실패한 메일은 접수만 된 채(`분류됨`) 남고 사유에는 오류 **종류**만 적는다(비밀 방지). 나머지 메일은 계속 처리한다.
- **이어서 처리:** 접수만 된 기존 Gmail 메일(이번 수정 전에 받은 것 포함)은 다음 수신(5분 뒤)에서 자동으로 추출한다. 이미 추출된 메일은 모델을 다시 부르지 않는다.
- **한도:** 한 번의 수신에서 메일함당 최대 5통만 추출한다(`MAX_EXTRACT`). 모델 호출이 느려 예약의 55초 제한을 넘지 않게 하려는 것이고, 남은 메일은 응답에 "추출 대기 N통"으로 나오며 다음 수신에서 처리한다.
- **설정이 없을 때:** `LLM_API_KEY`·`LLM_MODEL` 등이 서버에 없으면 예전처럼 접수만 하고 응답의 `problems`에 "추출 설정이 없어 접수만 했습니다"를 남긴다(조용히 넘기지 않는다).
- **비용:** 라벨 `VeriOrder`가 붙은 최근 2일 메일 중 아직 추출하지 않은 것에만 모델을 부른다(가상 자료만).
- **한계:** `MAIL_GRAPH=1` 단계형 그래프는 쓰지 않고 직선 흐름(`handle_incoming_mail`)을 쓴다. 이미 받은 기존 메일의 추출은 배포 뒤 첫 수신들에 나뉘어(5통씩) 처리된다.
- **읽은 품목이 없는 메일(2026-10-29):** 인사말만 있는 메일처럼 추출은 성공했는데 품목이 0개면 단계는 "확인 필요"이고, 접수함 카드에는 "품목 없음", 이유는 "읽은 품목 없음"으로 보인다("추출 전"은 아직 읽지 않은 메일만). 거래처가 맞아도 같다.

## 10. `+order` 보낸 사람을 거래처로 (2026-10-29, 한솔)

- 처음 보는 보낸 사람의 `+order` 메일이 오면 추출 전에 거래처 한 줄과 발신 주소 한 줄을 만든다(`register_new_sender`). 그 뒤는 업로드와 같은 코드가 돈다: 거래처 식별, 합의 저장, 접수함 표시, 챗봇.
- 챗봇은 거래처를 이름·별칭과 함께 **발신 주소**로도 찾는다. 접수 건 화면에서 열면 그 메일의 보낸 주소가 기본 거래처다.
- 결정과 한계는 `decisions.md` 2026-10-29 항목.
