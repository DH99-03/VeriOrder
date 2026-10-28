# 디버그 노트

머지 뒤에 드러난 오류와 QA에서 찾은 열린 결함을 남긴다(`CLAUDE.md` 7장). 한 건마다 증상, 원인, 고친 방법, 다시 생기지 않게 한 것, 확인하지 못한 것을 적는다. 예전 기록은 지우지 않는다.

## 1. 해결한 오류

### 2026-10-28 운영에서 서버 함수 6개가 404였다 (PR #100)

| 항목 | 내용 |
|---|---|
| 증상 | Vercel 운영 주소에서 `/api/mail_upload`, `request_decide`, `request_register`, `gmail_connect_start`가 404(동현 확인). 같은 방식인 `agreement_save`, `chat`도 해당. 같은 때 `health`는 200, `gmail_poll`·`collect_market`·`price_card`는 401, `gmail_connect_callback`은 302로 정상 |
| 원인 | Vercel은 소스에서 `class handler(BaseHTTPRequestHandler)`라는 선언을 글자 그대로 찾아 함수로 만든다. `handler = make_handler(...)`처럼 **대입한 파일은 조용히 건너뛴다**(오류 없이 배포는 되고 404만 난다). 로컬 시험과 단위 시험은 모두 통과해서 잡지 못했다 |
| 고친 방법 | `entrypoints/http.py`의 `make_handler`를 없애고 공용 `serve_request`를 두었다. 6개 `api/*.py`는 각 파일에 `class handler(BaseHTTPRequestHandler)`를 직접 쓰고 `serve_request`를 부른다 |
| 다시 생기지 않게 | `tests/test_api_functions.py`: 모든 `api/*.py`에 클래스 선언이 글자 그대로 있는지(AST) 확인하고, 실제로 서버를 띄워 GET이 404가 아닌 JSON(POST 전용은 405)인지 본다. `docs/decisions.md`에 결정 기록 |
| 확인하지 못한 것 | **Vercel이 실제로 6개를 함수로 인식하는지**는 배포해야 알 수 있다. 동현이 미리보기에서 `GET /api/mail_upload`가 405 JSON인지, 머지 뒤 운영에서 6개를 읽기 전용으로 확인하기로 했다(QA 사람 확인 H-2) |

## 2. 열린 결함 (QA에서 찾음, 고치지 않음)

출처: `docs/qa/QA_chatbot_20261028.xlsx`(챗봇, 2026-10-28). 아래는 모두 `Fail`로 기록했고 고치는 PR은 아직 없다.

| ID | 증상 | 원인(확인한 것) | 고칠 곳 | 상태 |
|---|---|---|---|---|
| D-1 | 패널을 Esc로 닫으면 포커스가 사라진다(`document.activeElement`가 body) | 닫을 때 열기 버튼으로 포커스를 돌려주지 않음 | `web/features/chat/ChatDrawer.tsx` | 해결(PR #118, 가짜 응답과 브라우저로 확인. QA 시트는 다음 재수행 때 갱신) |
| D-2 | 이전 값이 있는 답이 한 문단으로 붙어 읽기 어렵다 | 서버 답의 줄바꿈이 화면에서 접힌다 | `web/features/chat/chat.css`(`.chat-bot p`에 `white-space: pre-line`) | 해결(PR #118, 가짜 응답과 브라우저로 확인. QA 시트는 다음 재수행 때 갱신) |
| D-3 | 근거 링크 이름이 모두 "이전 합의 근거 메일"이라 서로 구분되지 않는다(스크린 리더·키보드) | 서버 `sources[].label`이 값과 상관없이 같은 문구 | 서버 라벨에 값·순번을 붙이거나 보여 줄 이전 합의 수를 제한(`api-flow.md` 5장). **결정 필요** | 열림 |
| D-4 | 같은 메일이 근거로 두 번 이상 나오면 React 중복 key 오류가 나고 항목이 빠지거나 겹칠 수 있다 | key를 `mail-<메일 id>`로 만들어 같은 메일이 겹침. 한 메일에 단가·수량 합의가 함께 있으면 실제로도 생긴다 | `ChatDrawer.tsx`의 key에 순번 포함 | 해결(PR #118, 가짜 응답과 브라우저로 확인. QA 시트는 다음 재수행 때 갱신) |
| D-5 | 새 문장 22개에서 실제 모델 정확도 18/22(`G3`, `G4`, `G6`, `G22`) | 분류 프롬프트가 "확정 여부", "납품 요일·주기", "기억형 과거형"을 잘못 나눔 | `claude_classifier.py` 프롬프트 | PR #111(머지 대기)에서 세 번째 새 세트 15~16 → 20/22. 품목 이름 오타("대팍")는 별개로 남음 |

D-1, D-2, D-4는 챗봇 화면(한솔) 코드의 작은 수정이라 한 PR로 묶어 고칠 수 있다. D-3은 서버 응답을 바꾸는 일이라 화면 담당(지현)과 함께 정한다.

## 3. 시험 환경에서 겪은 것 (제품 오류 아님)

- **개발 DB 시험 사용자 토큰:** `tests/live_supabase.py`의 `ensure_login`은 실행할 때마다 시험 사용자의 비밀번호를 새로 정한다. 같은 사용자로 서버 두 개를 거의 동시에 띄우면 앞의 토큰이 무효가 되어 401이 난다. 한 프로세스에서 필요한 서버를 모두 띄우면 피할 수 있다(2026-10-28 QA에서 겪음).
- **한솔의 PR에서 Vercel 체크가 빨간 것:** 코드 오류가 아니라 한솔 계정이 팀 Vercel 프로젝트에 접근 권한이 없어서다. 그래서 한솔의 PR은 배포 미리보기 확인이 없고 배포 확인은 동현이 한다(`decisions.md` 2026-10-28 항목).
